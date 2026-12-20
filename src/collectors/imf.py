"""
IMF World Economic Outlook collector, via the public IMF DataMapper API.

Used for government debt (which the World Bank does not publish consistently)
and as a fallback for Taiwan, which the World Bank does not cover.
Example request: https://www.imf.org/external/datamapper/api/v1/GGXWDG_NGDP

Important: WEO series include IMF *projections* for future years. Only years
before the current calendar year are kept, so no forecast is presented as data.
The most recent year kept can still be an IMF estimate rather than a final
outturn; this is stated on the Methodology page.
"""

from datetime import date

import pandas as pd
import requests

from src import config

BASE_URL = "https://www.imf.org/external/datamapper/api/v1/{code}"


def fetch_indicator(code: str, iso3_list: list[str]) -> pd.DataFrame:
    """Return columns: iso3, date, value, source, source_code."""
    response = requests.get(BASE_URL.format(code=code), timeout=config.HTTP_TIMEOUT)
    response.raise_for_status()
    by_country = response.json().get("values", {}).get(code, {})

    last_year = date.today().year - 1   # drop the current year and all projections
    rows = []
    for iso3 in iso3_list:
        for year, value in by_country.get(iso3, {}).items():
            if value is None or not (config.START_YEAR <= int(year) <= last_year):
                continue
            rows.append({
                "iso3": iso3,
                "date": f"{year}-12-31",
                "value": float(value),
                "source": "IMF WEO",
                "source_code": code,
            })
    return pd.DataFrame(rows, columns=["iso3", "date", "value", "source", "source_code"])
