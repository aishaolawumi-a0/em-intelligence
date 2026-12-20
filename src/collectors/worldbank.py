"""
World Bank World Development Indicators (WDI) collector.

API documentation: https://datahelpdesk.worldbank.org/knowledgebase/articles/889392
No API key is needed. Example request:
https://api.worldbank.org/v2/country/BRA;IND/indicator/NY.GDP.MKTP.KD.ZG?format=json&date=2015:2026
"""

from datetime import date

import pandas as pd
import requests

from src import config

BASE_URL = "https://api.worldbank.org/v2/country/{countries}/indicator/{code}"


def fetch_indicator(code: str, iso3_list: list[str]) -> pd.DataFrame:
    """
    Download one indicator for several countries.

    Returns columns: iso3, date, value, source, source_code
    Years with no published value are simply absent (the API returns null).
    """
    url = BASE_URL.format(countries=";".join(iso3_list), code=code)
    params = {
        "format": "json",
        "date": f"{config.START_YEAR}:{date.today().year}",
        "per_page": 1000,
    }
    response = requests.get(url, params=params, timeout=config.HTTP_TIMEOUT)
    response.raise_for_status()
    payload = response.json()

    # A successful response is a two-item list: [metadata, records].
    # An error (e.g. unknown country such as Taiwan) comes back as a single message item.
    if len(payload) < 2 or payload[1] is None:
        return pd.DataFrame(columns=["iso3", "date", "value", "source", "source_code"])

    rows = [
        {
            "iso3": rec["countryiso3code"],
            "date": f"{rec['date']}-12-31",   # annual data stored at year end
            "value": rec["value"],
            "source": "World Bank",
            "source_code": code,
        }
        for rec in payload[1]
        if rec["value"] is not None
    ]
    return pd.DataFrame(rows)
