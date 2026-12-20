"""
Bank for International Settlements (BIS) central bank policy rates collector.

Dataset WS_CBPOL, monthly, end-of-period. No API key is needed. Example:
https://stats.bis.org/api/v1/data/WS_CBPOL/M.BR+IN/all?format=csv&startPeriod=2015-01

Coverage note: the BIS does not publish policy rates for Nigeria, Egypt or
Taiwan, so those countries are flagged as unavailable for this indicator.
"""

import io

import pandas as pd
import requests

from src import config

URL = "https://stats.bis.org/api/v1/data/WS_CBPOL/M.{areas}/all"


def fetch_policy_rates(bis_to_iso3: dict[str, str]) -> pd.DataFrame:
    """Return columns: iso3, date, value, source, source_code."""
    params = {"format": "csv", "startPeriod": config.START_DATE[:7]}
    response = requests.get(URL.format(areas="+".join(bis_to_iso3)), params=params, timeout=config.HTTP_TIMEOUT)
    response.raise_for_status()

    raw = pd.read_csv(io.StringIO(response.text), usecols=["REF_AREA", "TIME_PERIOD", "OBS_VALUE"])
    raw = raw.dropna(subset=["OBS_VALUE"])

    return pd.DataFrame({
        "iso3": raw["REF_AREA"].map(bis_to_iso3),
        # '2024-10' (end of period) -> last calendar day of that month
        "date": (pd.PeriodIndex(raw["TIME_PERIOD"], freq="M").to_timestamp(how="end")
                 .strftime("%Y-%m-%d")),
        "value": raw["OBS_VALUE"].astype(float),
        "source": "BIS",
        "source_code": "WS_CBPOL",
    })
