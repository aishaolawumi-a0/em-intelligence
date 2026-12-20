"""
Yahoo Finance collector (via the open-source yfinance library).

Provides daily share prices, index levels, FX rates and market capitalisation.
Yahoo Finance is not an official data provider; it is used here because it is
the only free source with daily prices for every market in scope. The cleaning
step (src/cleaning.py) checks the data for obvious errors before it is saved.
"""

import warnings

import pandas as pd
import yfinance as yf

from src import config

warnings.filterwarnings("ignore", category=DeprecationWarning)

# Some exchanges quote prices in the minor currency unit (pence, cents).
# They are converted to major units so that every price is comparable.
MINOR_UNITS = {"GBp": ("GBP", 100), "GBX": ("GBP", 100), "ZAc": ("ZAR", 100), "ILA": ("ILS", 100)}


def _download_close(tickers: list[str], start: str) -> dict[str, pd.DataFrame]:
    """Download daily OHLC data and split it into one DataFrame per ticker."""
    data = yf.download(
        tickers, start=start, auto_adjust=False, group_by="ticker",
        progress=False, threads=True,
    )
    out = {}
    for t in tickers:
        if t not in data.columns.get_level_values(0):
            continue
        df = data[t].dropna(subset=["Close"])
        if not df.empty:
            df.index = pd.to_datetime(df.index).tz_localize(None).normalize()
            out[t] = df
    return out


def get_quote_info(ticker: str) -> dict:
    """Trading currency, exchange and shares outstanding for one ticker."""
    info = yf.Ticker(ticker).fast_info
    def safe(key):
        try:
            return info[key]
        except Exception:
            return None
    return {"currency": safe("currency"), "exchange": safe("exchange"), "shares": safe("shares")}


def fetch_prices(tickers: list[str], start: str = config.START_DATE) -> tuple[pd.DataFrame, dict]:
    """
    Returns
    -------
    prices : DataFrame with columns ticker, date, close, adj_close, volume
             (prices converted to major currency units)
    meta   : {ticker: {"currency": ..., "exchange": ..., "shares": ...}}
    """
    frames, meta = [], {}
    for ticker, df in _download_close(tickers, start).items():
        info = get_quote_info(ticker)
        divisor = 1
        if info["currency"] in MINOR_UNITS:
            info["currency"], divisor = MINOR_UNITS[info["currency"]]
        meta[ticker] = info
        frames.append(pd.DataFrame({
            "ticker": ticker,
            "date": df.index.strftime("%Y-%m-%d"),
            "close": df["Close"].values / divisor,
            "adj_close": df["Adj Close"].values / divisor,
            "volume": df["Volume"].values,
        }))
    prices = pd.concat(frames, ignore_index=True) if frames else pd.DataFrame()
    return prices, meta


def fetch_fx(currencies: list[str], start: str = config.START_DATE) -> pd.DataFrame:
    """
    Daily FX rates expressed as units of local currency per 1 GBP.
    Yahoo ticker format: 'GBPBRL=X' = Brazilian reais per pound.
    """
    tickers = {f"GBP{ccy}=X": ccy for ccy in currencies}
    frames = []
    for ticker, df in _download_close(list(tickers), start).items():
        frames.append(pd.DataFrame({
            "currency": tickers[ticker],
            "date": df.index.strftime("%Y-%m-%d"),
            "per_gbp": df["Close"].values,
            "source": "Yahoo Finance",
        }))
    return pd.concat(frames, ignore_index=True) if frames else pd.DataFrame()
