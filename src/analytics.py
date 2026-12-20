"""
Financial calculations: returns, volatility and currency-adjusted returns.

All functions are pure (data in, numbers out, no database or Streamlit calls),
which makes them easy to test - see tests/test_analytics.py.

Key conventions
---------------
* Returns are simple (arithmetic) returns: R = P_end / P_start - 1.
* Multi-period returns are compounded, never added: (1 + R1) x (1 + R2) - 1.
* Annualised return (CAGR) = (1 + R) ** (365.25 / calendar days) - 1.
* Volatility = standard deviation of daily log returns x sqrt(252), the
  usual convention for annualising daily volatility (≈252 trading days a year).
* FX rates are stored as units of local currency per 1 GBP. If the rate rises,
  the local currency has *weakened* against sterling.
"""

from dataclasses import dataclass

import numpy as np
import pandas as pd

TRADING_DAYS = 252

PERIODS = {            # label -> calendar offset used for "trailing" returns
    "1M": pd.DateOffset(months=1),
    "3M": pd.DateOffset(months=3),
    "6M": pd.DateOffset(months=6),
    "1Y": pd.DateOffset(years=1),
    "3Y": pd.DateOffset(years=3),
    "5Y": pd.DateOffset(years=5),
}


# ------------------------------------------------------------------ basics

def value_on_or_before(series: pd.Series, when: pd.Timestamp) -> tuple[pd.Timestamp, float] | None:
    """Last available observation on or before a date (e.g. a weekend falls back to Friday)."""
    s = series.loc[:when].dropna()
    if s.empty:
        return None
    return s.index[-1], float(s.iloc[-1])


def period_return(series: pd.Series, start: pd.Timestamp, end: pd.Timestamp | None = None) -> float:
    """Simple return between two dates; NaN if the series does not cover the start date."""
    series = series.dropna()
    if series.empty or series.index[0] > start:
        return np.nan
    end = end or series.index[-1]
    p0, p1 = value_on_or_before(series, start), value_on_or_before(series, end)
    if p0 is None or p1 is None:
        return np.nan
    return p1[1] / p0[1] - 1


def annualise(total_return: float, days: float) -> float:
    """Convert a total return over `days` calendar days into a compound annual rate."""
    if days <= 0 or np.isnan(total_return):
        return np.nan
    return (1 + total_return) ** (365.25 / days) - 1


def annualised_volatility(series: pd.Series, lookback_days: int | None = TRADING_DAYS) -> float:
    """Annualised volatility of daily log returns over the most recent `lookback_days` observations."""
    log_ret = np.log(series.dropna()).diff().dropna()
    if lookback_days:
        log_ret = log_ret.iloc[-lookback_days:]
    if len(log_ret) < 20:
        return np.nan
    return float(log_ret.std() * np.sqrt(TRADING_DAYS))


def max_drawdown(series: pd.Series) -> float:
    """Largest peak-to-trough fall, e.g. -0.35 = a 35% fall from a previous high."""
    s = series.dropna()
    return float((s / s.cummax() - 1).min()) if not s.empty else np.nan


def performance_table(prices_wide: pd.DataFrame) -> pd.DataFrame:
    """
    One row per security with trailing returns, YTD, volatility and drawdown.
    `prices_wide`: index = date, columns = tickers, values = adjusted close.
    """
    rows = []
    for ticker in prices_wide.columns:
        s = prices_wide[ticker].dropna()
        if s.empty:
            continue
        last_date = s.index[-1]
        row = {"ticker": ticker, "last_date": last_date, "last_price": s.iloc[-1]}
        for label, offset in PERIODS.items():
            r = period_return(s, last_date - offset)
            # Returns over more than a year are shown annualised, as is market convention
            row[label] = annualise(r, (offset.kwds.get("years", 0) * 365.25)) if label in ("3Y", "5Y") else r
        row["YTD"] = period_return(s, pd.Timestamp(year=last_date.year - 1, month=12, day=31))
        row["Vol 1Y"] = annualised_volatility(s)
        row["Max DD"] = max_drawdown(s.loc[last_date - pd.DateOffset(years=5):])
        rows.append(row)
    return pd.DataFrame(rows)


def rebase(prices_wide: pd.DataFrame, start: pd.Timestamp) -> pd.DataFrame:
    """Index every series to 100 at the first available date on/after `start`."""
    sub = prices_wide.loc[start:].ffill()
    first = sub.bfill().iloc[0]
    return sub / first * 100


# ------------------------------------------------------------------ the FX calculator

@dataclass
class FXResult:
    start_date: pd.Timestamp
    end_date: pd.Timestamp
    amount_gbp: float
    price_start: float
    price_end: float
    fx_start: float                 # local currency per GBP at start
    fx_end: float                   # local currency per GBP at end
    local_return: float             # return in the asset's own currency
    fx_return: float                # return from the currency alone, for a GBP investor
    gbp_return: float               # what the UK investor actually earned
    interaction: float              # local_return x fx_return (the cross term)
    final_value_gbp: float
    profit_gbp: float
    local_cagr: float
    gbp_cagr: float
    path: pd.DataFrame              # daily value of the investment, local vs GBP


def currency_adjusted_return(
    prices: pd.Series,
    fx_per_gbp: pd.Series | None,
    start: pd.Timestamp,
    end: pd.Timestamp,
    amount_gbp: float,
) -> FXResult:
    """
    Simulate a UK investor who, on `start`, converts `amount_gbp` into local
    currency, buys the asset, holds it, then sells on `end` and converts back.

        local amount invested  = A x S0
        units bought           = A x S0 / P0
        local value at end     = A x S0 x P1 / P0
        GBP value at end       = A x S0 x P1 / (P0 x S1)

    so   1 + R_gbp = (1 + R_local) x (1 + R_fx)
    with R_local = P1/P0 - 1  and  R_fx = S0/S1 - 1.

    `fx_per_gbp` = None means the asset already trades in GBP (no FX effect).
    """
    prices = prices.dropna().sort_index()
    prices = prices.loc[start:end]
    if len(prices) < 2:
        raise ValueError("Not enough price data in the selected period.")

    if fx_per_gbp is None:
        fx = pd.Series(1.0, index=prices.index)
    else:
        # Use the FX rate on the same day, or the most recent earlier quote
        # (markets have different holidays, so dates do not always line up).
        fx = fx_per_gbp.dropna().sort_index().reindex(prices.index, method="ffill")
        valid = fx.notna()
        prices, fx = prices[valid], fx[valid]
        if len(prices) < 2:
            raise ValueError("No overlapping FX data for the selected period.")

    p0, p1, s0, s1 = prices.iloc[0], prices.iloc[-1], fx.iloc[0], fx.iloc[-1]
    local_return = p1 / p0 - 1
    fx_return = s0 / s1 - 1
    gbp_return = (1 + local_return) * (1 + fx_return) - 1

    days = (prices.index[-1] - prices.index[0]).days
    path = pd.DataFrame({
        "Local currency": amount_gbp * prices / p0,          # GBP amount grown at the local return
        "GBP-adjusted": amount_gbp * (prices / fx) / (p0 / s0),
        "fx_per_gbp": fx,
    })

    return FXResult(
        start_date=prices.index[0], end_date=prices.index[-1], amount_gbp=amount_gbp,
        price_start=p0, price_end=p1, fx_start=s0, fx_end=s1,
        local_return=local_return, fx_return=fx_return, gbp_return=gbp_return,
        interaction=local_return * fx_return,
        final_value_gbp=amount_gbp * (1 + gbp_return),
        profit_gbp=amount_gbp * gbp_return,
        local_cagr=annualise(local_return, days), gbp_cagr=annualise(gbp_return, days),
        path=path,
    )
