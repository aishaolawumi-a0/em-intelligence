"""
FRED (Federal Reserve Bank of St. Louis) collector.

Used as an independent second source to cross-check the Yahoo Finance FX
rates. FRED publishes the Federal Reserve H.10 noon buying rates in New York.

Two access routes are supported:
  * with a free API key (set the environment variable FRED_API_KEY): the official API
  * without a key: the public CSV download link used by the FRED website

If FRED cannot be reached, the cross-check is skipped and the refresh log says so.
The rest of the database is unaffected.
"""

import io
import os

import pandas as pd
import requests

from src import config

API_URL = "https://api.stlouisfed.org/fred/series/observations"
CSV_URL = "https://fred.stlouisfed.org/graph/fredgraph.csv"


def fetch_series(series_id: str, start: str = config.START_DATE) -> pd.Series:
    """Return a daily series indexed by date (missing days dropped)."""
    api_key = os.environ.get("FRED_API_KEY")
    if api_key:
        params = {"series_id": series_id, "api_key": api_key, "file_type": "json", "observation_start": start}
        r = requests.get(API_URL, params=params, timeout=15)
        r.raise_for_status()
        obs = pd.DataFrame(r.json()["observations"])
        s = pd.Series(pd.to_numeric(obs["value"], errors="coerce").values, index=pd.to_datetime(obs["date"]))
    else:
        r = requests.get(CSV_URL, params={"id": series_id, "cosd": start}, timeout=15,
                         headers={"User-Agent": "Mozilla/5.0 (research dashboard)"})
        r.raise_for_status()
        df = pd.read_csv(io.StringIO(r.text))
        s = pd.Series(pd.to_numeric(df.iloc[:, 1], errors="coerce").values, index=pd.to_datetime(df.iloc[:, 0]))
    return s.dropna().rename(series_id)
