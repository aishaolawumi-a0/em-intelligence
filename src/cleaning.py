"""
Cleaning, validation and standardisation.

Every dataset passes through these functions before it is saved. Each function
returns the cleaned data *and* a list of issues found, as (item, description)
pairs. The issues are stored in the data_quality table and shown in the app,
so nothing is silently changed.

Rules applied:
  * values must be numeric and not missing
  * duplicates are removed (one value per country/indicator/date)
  * values outside a wide plausibility range are rejected
  * short-lived price/FX spikes that reverse are treated as bad ticks
  * stale series (no recent data) and coverage gaps are flagged
"""

import numpy as np
import pandas as pd

from src import config

# Plausibility bounds. Deliberately wide: Turkey's 2022 inflation (~72%) and
# Nigeria's 2024 devaluation must pass, but a typo such as 7,200% must not.
MACRO_BOUNDS = {
    "gdp_growth": (-30, 30),
    "inflation": (-10, 200),
    "policy_rate": (-1, 100),
    "lending_rate": (0, 100),
    "gov_debt": (0, 300),
    "fx_reserves": (0, 5000),   # US$ bn (China is ~3,500)
}

# A value more than the threshold away (in log terms) from the rolling median of
# the surrounding 21 observations is treated as a bad tick.
#   FX 25%: removes Yahoo's misplaced-decimal errors (e.g. IDR 20,000 -> 2,011)
#           but keeps the Turkish lira's genuine swings of Aug 2018 and Dec 2021
#           (a 15% threshold was tested and wrongly removed them).
#   Equities 50%: genuine crash-and-rebound days (Ibovespa -15% on 12 March 2020)
#           must survive; only gross errors (e.g. a price quoted in the wrong unit) go.
FX_SPIKE_THRESHOLD = 0.25
EQUITY_SPIKE_THRESHOLD = 0.50
SPIKE_WINDOW = 21
STALE_DAYS = 10             # no new price for 10 days = flagged as stale


def clean_macro(df: pd.DataFrame, indicator: str) -> tuple[pd.DataFrame, list]:
    issues = []
    if df.empty:
        return df, issues
    df = df.copy()
    df["value"] = pd.to_numeric(df["value"], errors="coerce")
    df = df.dropna(subset=["value"]).drop_duplicates(subset=["iso3", "date"], keep="first")

    # Standardise units: reserves arrive in US$, stored in US$ billions
    if indicator == "fx_reserves":
        df["value"] = df["value"] / 1e9

    low, high = MACRO_BOUNDS[indicator]
    bad = (df["value"] < low) | (df["value"] > high)
    for _, r in df[bad].iterrows():
        issues.append((r["iso3"], f"{indicator} {r['date'][:4]}: value {r['value']:.2f} outside plausible range, excluded"))
    df = df[~bad]

    # Coverage: which countries have no data at all, or nothing in the last three years
    latest_year = pd.Timestamp.today().year - 1
    for iso3, name in config.COUNTRY_NAMES.items():
        sub = df[df["iso3"] == iso3]
        if sub.empty:
            issues.append((iso3, f"No {indicator} data available from any configured source"))
        elif int(sub["date"].max()[:4]) < latest_year - 2:
            issues.append((iso3, f"{indicator}: latest observation is {sub['date'].max()[:4]}"))
    return df, issues


def remove_spikes(series: pd.Series, threshold: float) -> tuple[pd.Series, list]:
    """
    Remove short-lived spikes: values far from the median of the surrounding
    21 observations (10 either side). A bad print lasting a few days, e.g.
    IDR 20,000 -> 2,011 -> 20,018, sits far from that median and is removed.
    A genuine devaluation is a permanent step: from the day of the step the
    median moves with it, so the move is kept.
    """
    median = series.rolling(SPIKE_WINDOW, center=True, min_periods=1).median()
    spike = np.log(series / median).abs() > threshold
    return series[~spike], list(series.index[spike])


def clean_prices(df: pd.DataFrame) -> tuple[pd.DataFrame, list]:
    issues = []
    if df.empty:
        return df, issues
    df = df.drop_duplicates(subset=["ticker", "date"]).copy()
    df = df[(df["close"] > 0) & (df["adj_close"] > 0)]

    cleaned = []
    for ticker, sub in df.groupby("ticker"):
        sub = sub.sort_values("date").set_index("date")
        _, spikes = remove_spikes(sub["adj_close"], EQUITY_SPIKE_THRESHOLD)
        if spikes:
            issues.append((ticker, f"{len(spikes)} short-lived price spike(s) removed as bad ticks: "
                                   + ", ".join(spikes[:5]) + ("…" if len(spikes) > 5 else "")))
            sub = sub.drop(index=spikes)
        last = pd.Timestamp(sub.index.max())
        if (pd.Timestamp.today() - last).days > STALE_DAYS:
            issues.append((ticker, f"Stale: last price is {last.date()}"))
        cleaned.append(sub.reset_index())
    return pd.concat(cleaned, ignore_index=True), issues


def clean_fx(df: pd.DataFrame) -> tuple[pd.DataFrame, list]:
    issues = []
    if df.empty:
        return df, issues
    df = df.drop_duplicates(subset=["currency", "date"]).copy()
    df = df[df["per_gbp"] > 0]

    cleaned = []
    for ccy, sub in df.groupby("currency"):
        sub = sub.sort_values("date").set_index("date")
        _, spikes = remove_spikes(sub["per_gbp"], FX_SPIKE_THRESHOLD)
        if spikes:
            issues.append((ccy, f"{len(spikes)} short-lived FX spike(s) removed as bad ticks: "
                                + ", ".join(spikes[:5]) + ("…" if len(spikes) > 5 else "")))
            sub = sub.drop(index=spikes)
        cleaned.append(sub.reset_index())
    for ccy in config.CURRENCIES:
        if ccy not in df["currency"].unique():
            issues.append((ccy, "No FX data returned"))
    return pd.concat(cleaned, ignore_index=True), issues


def cross_check_fx(fx: pd.DataFrame, fred: dict[str, pd.Series], gbpusd_fred: pd.Series | None) -> list:
    """
    Compare Yahoo FX against FRED. Yahoo rates are per GBP; FRED rates are per USD,
    so Yahoo's local-per-USD rate is derived as (local per GBP) / (USD per GBP).
    Reports the median absolute difference on dates both sources share.
    """
    results = []
    wide = fx.pivot(index="date", columns="currency", values="per_gbp")
    wide.index = pd.to_datetime(wide.index)
    if "USD" not in wide:
        return [("FX", "Cross-check skipped: no GBP/USD series")]

    def compare(label, yahoo: pd.Series, reference: pd.Series):
        both = pd.concat([yahoo, reference], axis=1, join="inner").dropna()
        if both.empty:
            return
        diff = (both.iloc[:, 0] / both.iloc[:, 1] - 1).abs()
        median = diff.median() * 100
        status = "OK" if median < 1 else "CHECK"
        results.append((label, f"[{status}] vs FRED: median abs. difference {median:.2f}% over {len(both):,} days"))

    if gbpusd_fred is not None:
        compare("USD", wide["USD"], gbpusd_fred)
    for ccy, series in fred.items():
        if ccy in wide:
            compare(ccy, wide[ccy] / wide["USD"], series)
    return results
