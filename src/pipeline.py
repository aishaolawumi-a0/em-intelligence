"""
The data pipeline: collect -> clean/validate -> store.

Run it from the command line:      python -m src.pipeline
or from the app's "Refresh data" button (which calls run_refresh()).

Each dataset is refreshed independently. If one source is down, the others
still update, and the failure is written to the refresh_log table.
"""

import pandas as pd

from src import cleaning, config, database
from src.collectors import bis, fred, imf, worldbank, yahoo

WORLD_BANK_UNSUPPORTED = {"TWN"}   # the World Bank does not publish data for Taiwan


def _step(name: str, source: str, func, report: list) -> None:
    """Run one refresh step, record the outcome, and never let one failure stop the rest."""
    try:
        rows, message, status = func()
        database.log_refresh(name, source, status, rows, message)
        report.append((name, status, rows, message))
    except Exception as exc:   # network errors, API changes, etc.
        database.log_refresh(name, source, "failed", 0, str(exc)[:300])
        report.append((name, "failed", 0, str(exc)[:300]))


# ------------------------------------------------------------------ macro

def refresh_indicator(code: str) -> tuple[int, str, str]:
    """Fetch one indicator, trying each configured source for countries still missing."""
    spec = config.INDICATORS[code]
    countries = list(config.COUNTRY_NAMES)
    frames, used = [], []

    for source, source_code in spec["sources"]:
        have = set(pd.concat(frames)["iso3"]) if frames else set()
        missing = [c for c in countries if c not in have]
        if not missing:
            break
        if source == "World Bank":
            todo = [c for c in missing if c not in WORLD_BANK_UNSUPPORTED]
            df = worldbank.fetch_indicator(source_code, todo) if todo else pd.DataFrame()
        elif source == "IMF WEO":
            df = imf.fetch_indicator(source_code, missing)
        elif source == "BIS":
            bis_codes = {c[4]: c[0] for c in config.COUNTRIES if c[0] in missing}
            df = bis.fetch_policy_rates(bis_codes)
        else:
            continue
        if not df.empty:
            frames.append(df)
            used.append(f"{source} ({df['iso3'].nunique()} countries)")

    data = pd.concat(frames, ignore_index=True) if frames else pd.DataFrame()
    data, issues = cleaning.clean_macro(data, code)
    database.log_quality_issues(f"macro:{code}", issues)
    if data.empty:
        return 0, "No data returned", "failed"

    data["indicator"] = code
    # Replace the indicator's stored history so revised figures overwrite old ones
    with database.get_connection() as conn:
        conn.execute("DELETE FROM macro_data WHERE indicator = ?", (code,))
    rows = database.upsert("macro_data", data[["iso3", "indicator", "date", "value", "source", "source_code"]])
    n_countries = data["iso3"].nunique()
    status = "ok" if n_countries == len(countries) else "partial"
    return rows, f"{n_countries}/{len(countries)} countries; " + "; ".join(used), status


# ------------------------------------------------------------------ FX

def refresh_fx() -> tuple[int, str, str]:
    raw = yahoo.fetch_fx(config.CURRENCIES)
    data, issues = cleaning.clean_fx(raw)
    database.log_quality_issues("fx", issues)
    if data.empty:
        return 0, "No FX data returned", "failed"
    # Full reload: history is re-downloaded each time, so any corrected values replace old ones
    database.delete_rows("fx_rates", "currency", list(data["currency"].unique()))
    rows = database.upsert("fx_rates", data[["currency", "date", "per_gbp", "source"]])
    n = data["currency"].nunique()
    return rows, f"{n}/{len(config.CURRENCIES)} currencies", "ok" if n == len(config.CURRENCIES) else "partial"


def refresh_fx_crosscheck() -> tuple[int, str, str]:
    fx = database.get_fx()
    fx["date"] = fx["date"].dt.strftime("%Y-%m-%d")
    # Try GBP/USD first: if FRED is unreachable, skip the rest rather than wait on every request
    try:
        gbpusd = fred.fetch_series(config.FRED_GBPUSD_SERIES)
    except Exception as exc:
        raise RuntimeError(f"FRED unreachable from this server; FX cross-check skipped ({type(exc).__name__})")
    series, failures = {}, []
    for ccy, sid in config.FRED_FX_SERIES.items():
        try:
            series[ccy] = fred.fetch_series(sid)
        except Exception:
            failures.append(sid)
    results = cleaning.cross_check_fx(fx, series, gbpusd)
    database.log_quality_issues("fx_crosscheck", results)
    msg = f"{len(results)} currencies checked"
    if failures:
        msg += f"; unavailable: {', '.join(failures)}"
    return len(results), msg, "ok" if not failures else "partial"


# ------------------------------------------------------------------ equities

def refresh_prices() -> tuple[int, str, str]:
    tickers = [s[0] for s in config.SECURITIES]
    raw, meta = yahoo.fetch_prices(tickers)
    data, issues = cleaning.clean_prices(raw)
    missing = [t for t in tickers if t not in meta]
    issues += [(t, "No price data returned by Yahoo Finance") for t in missing]
    database.log_quality_issues("prices", issues)
    if data.empty:
        return 0, "No prices returned", "failed"

    # Full reload: adjusted closes are revised after every dividend, so history is replaced
    database.delete_rows("prices", "ticker", list(data["ticker"].unique()))
    rows = database.upsert("prices", data[["ticker", "date", "close", "adj_close", "volume"]])
    for ticker, info in meta.items():
        database.update_security_currency(ticker, info["currency"], info["exchange"])
    _store_market_caps(data, meta)
    msg = f"{len(meta)}/{len(tickers)} securities"
    if missing:
        msg += f"; missing: {', '.join(missing)}"
    return rows, msg, "ok" if not missing else "partial"


def _store_market_caps(prices: pd.DataFrame, meta: dict) -> None:
    """Market cap = shares outstanding x latest close, also converted to USD."""
    fx = database.get_fx()
    latest_fx = fx.sort_values("date").groupby("currency")["per_gbp"].last()
    latest_fx["GBP"] = 1.0
    rows = []
    for ticker, info in meta.items():
        if not info.get("shares") or config_type(ticker) != "equity":
            continue
        last = prices[prices["ticker"] == ticker].sort_values("date").iloc[-1]
        cap = info["shares"] * last["close"]
        ccy = info["currency"]
        cap_usd = cap / latest_fx[ccy] * latest_fx["USD"] if ccy in latest_fx and "USD" in latest_fx else None
        rows.append({"ticker": ticker, "market_cap": cap, "market_cap_usd": cap_usd, "as_of": last["date"]})
    database.upsert("market_caps", pd.DataFrame(rows))


def config_type(ticker: str) -> str:
    return {s[0]: s[4] for s in config.SECURITIES}[ticker]


# ------------------------------------------------------------------ orchestration

def run_refresh(progress=None) -> list:
    """
    Refresh every dataset. `progress` is an optional function(fraction, label)
    used by the Streamlit app to drive a progress bar.
    """
    database.init_db()
    report = []
    steps = [(f"macro:{code}", ", ".join(s for s, _ in spec["sources"]), lambda c=code: refresh_indicator(c))
             for code, spec in config.INDICATORS.items()]
    steps += [
        ("fx", "Yahoo Finance", refresh_fx),
        ("fx_crosscheck", "FRED", refresh_fx_crosscheck),
        ("prices", "Yahoo Finance", refresh_prices),
    ]
    for i, (name, source, func) in enumerate(steps):
        if progress:
            progress(i / len(steps), f"Updating {name}…")
        _step(name, source, func, report)
    if progress:
        progress(1.0, "Done")
    return report


if __name__ == "__main__":
    for name, status, rows, message in run_refresh(lambda f, label: print(f"[{f:4.0%}] {label}")):
        print(f"{name:<22} {status:<8} {rows:>7,} rows  {message}")
