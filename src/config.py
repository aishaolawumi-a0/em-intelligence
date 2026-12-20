"""
Central configuration for EM Intelligence.

Everything the rest of the code needs to know about *what* to collect lives here:
the countries, the indicators, the listed companies and the data sources.
To add a company or a country, edit this file and run the data refresh.
"""

from pathlib import Path

# --------------------------------------------------------------------------
# File locations
# --------------------------------------------------------------------------
PROJECT_ROOT = Path(__file__).resolve().parent.parent
DB_PATH = PROJECT_ROOT / "data" / "em_intelligence.db"
SCHEMA_PATH = PROJECT_ROOT / "sql" / "schema.sql"

START_DATE = "2015-01-01"   # historical data is collected from this date onwards
START_YEAR = 2015
BASE_CURRENCY = "GBP"        # the investor's home currency for the calculator

# --------------------------------------------------------------------------
# Countries
# iso3 = ISO 3166 alpha-3 code (used by the World Bank, IMF and the map)
# bis_code = two-letter code used by the Bank for International Settlements
# --------------------------------------------------------------------------
COUNTRIES = [
    # iso3,  name,           region,                      currency, bis_code, classification
    ("NGA", "Nigeria",       "Sub-Saharan Africa",         "NGN", "NG", "Frontier"),
    ("ZAF", "South Africa",  "Sub-Saharan Africa",         "ZAR", "ZA", "Emerging"),
    ("EGY", "Egypt",         "Middle East & North Africa", "EGP", "EG", "Emerging"),
    ("IND", "India",         "South Asia",                 "INR", "IN", "Emerging"),
    ("CHN", "China",         "East Asia",                  "CNY", "CN", "Emerging"),
    ("TWN", "Taiwan",        "East Asia",                  "TWD", "TW", "Emerging"),
    ("IDN", "Indonesia",     "South-East Asia",            "IDR", "ID", "Emerging"),
    ("BRA", "Brazil",        "Latin America",              "BRL", "BR", "Emerging"),
    ("MEX", "Mexico",        "Latin America",              "MXN", "MX", "Emerging"),
    ("TUR", "Turkey",        "Europe & Central Asia",      "TRY", "TR", "Emerging"),
]

COUNTRY_NAMES = {c[0]: c[1] for c in COUNTRIES}
COUNTRY_CURRENCY = {c[0]: c[3] for c in COUNTRIES}

# Fixed colour per country so that a country keeps its colour on every chart,
# whatever else is selected. The first eight are a colour-blind-checked
# categorical palette; comparisons are capped at six countries at a time.
COUNTRY_COLOURS = {
    "IND": "#338ced", "BRA": "#e76624", "ZAF": "#00a888", "MEX": "#d28e05",
    "TUR": "#e24d8b", "NGA": "#0aac23", "CHN": "#9887ef", "EGY": "#eb6263",
    "IDN": "#8fa3b8", "TWN": "#c4a77d",
}

# --------------------------------------------------------------------------
# Currencies collected for the FX table (local currency per 1 GBP).
# HKD is included because Hong Kong-listed Chinese shares trade in HKD.
# --------------------------------------------------------------------------
CURRENCIES = ["NGN", "ZAR", "EGP", "INR", "CNY", "HKD", "TWD", "IDR", "BRL", "MXN", "TRY", "USD"]

# FRED publishes noon-buying rates (local currency per USD) for some of these
# currencies. They are used only to cross-check the Yahoo Finance FX data.
FRED_FX_SERIES = {
    "INR": "DEXINUS", "CNY": "DEXCHUS", "TWD": "DEXTAUS", "BRL": "DEXBZUS",
    "MXN": "DEXMXUS", "ZAR": "DEXSFUS", "HKD": "DEXHKUS",
}
FRED_GBPUSD_SERIES = "DEXUSUK"   # USD per 1 GBP

# --------------------------------------------------------------------------
# Macroeconomic indicators.
# Each indicator lists its sources in order of preference. If the first
# source has no data for a country, the next one is tried. The source of
# every value is stored alongside it in the database.
# --------------------------------------------------------------------------
INDICATORS = {
    "gdp_growth": {
        "name": "Real GDP growth",
        "unit": "% y/y",
        "frequency": "Annual",
        "sources": [("World Bank", "NY.GDP.MKTP.KD.ZG"), ("IMF WEO", "NGDP_RPCH")],
    },
    "inflation": {
        "name": "CPI inflation",
        "unit": "% y/y",
        "frequency": "Annual",
        "sources": [("World Bank", "FP.CPI.TOTL.ZG"), ("IMF WEO", "PCPIPCH")],
    },
    "policy_rate": {
        "name": "Central bank policy rate",
        "unit": "%",
        "frequency": "Monthly",
        "sources": [("BIS", "WS_CBPOL")],
    },
    "lending_rate": {
        "name": "Commercial bank lending rate",
        "unit": "%",
        "frequency": "Annual",
        "sources": [("World Bank", "FR.INR.LEND")],
    },
    "gov_debt": {
        "name": "General government gross debt",
        "unit": "% of GDP",
        "frequency": "Annual",
        "sources": [("IMF WEO", "GGXWDG_NGDP")],
    },
    "fx_reserves": {
        "name": "Total reserves incl. gold",
        "unit": "US$ bn",
        "frequency": "Annual",
        "sources": [("World Bank", "FI.RES.TOTL.CD")],
    },
}

# --------------------------------------------------------------------------
# Listed companies and benchmark indices (Yahoo Finance tickers).
# Sector = GICS sector. Index rows are used as the "market" option in the
# FX returns calculator.
# --------------------------------------------------------------------------
SECURITIES = [
    # ticker,        name,                            iso3,  sector,                    type
    # Nigerian Exchange (NGX) listings are not covered by Yahoo Finance. Seplat Energy is a
    # Nigerian oil & gas producer dual-listed in Lagos and London; its London line (GBp) is used.
    ("SEPL.L",      "Seplat Energy (London line)",    "NGA", "Energy",                  "equity"),
    ("NPN.JO",      "Naspers",                        "ZAF", "Consumer Discretionary",  "equity"),
    ("SBK.JO",      "Standard Bank Group",            "ZAF", "Financials",              "equity"),
    ("COMI.CA",     "Commercial International Bank",  "EGY", "Financials",              "equity"),
    ("RELIANCE.NS", "Reliance Industries",            "IND", "Energy",                  "equity"),
    ("HDFCBANK.NS", "HDFC Bank",                      "IND", "Financials",              "equity"),
    ("INFY.NS",     "Infosys",                        "IND", "Information Technology",  "equity"),
    ("0700.HK",     "Tencent Holdings",               "CHN", "Communication Services",  "equity"),
    ("600519.SS",   "Kweichow Moutai",                "CHN", "Consumer Staples",        "equity"),
    ("2330.TW",     "Taiwan Semiconductor (TSMC)",    "TWN", "Information Technology",  "equity"),
    ("2454.TW",     "MediaTek",                       "TWN", "Information Technology",  "equity"),
    ("BBCA.JK",     "Bank Central Asia",              "IDN", "Financials",              "equity"),
    ("TLKM.JK",     "Telkom Indonesia",               "IDN", "Communication Services",  "equity"),
    ("PETR4.SA",    "Petrobras (pref.)",              "BRA", "Energy",                  "equity"),
    ("ITUB4.SA",    "Itaú Unibanco (pref.)",          "BRA", "Financials",              "equity"),
    ("VALE3.SA",    "Vale",                           "BRA", "Materials",               "equity"),
    ("WALMEX.MX",   "Walmart de México",              "MEX", "Consumer Staples",        "equity"),
    ("GFNORTEO.MX", "Grupo Financiero Banorte",       "MEX", "Financials",              "equity"),
    ("BIMAS.IS",    "BIM Birleşik Mağazalar",         "TUR", "Consumer Staples",        "equity"),
    ("THYAO.IS",    "Turkish Airlines",               "TUR", "Industrials",             "equity"),
    # Benchmark equity indices (price indices)
    ("^J200.JO",    "FTSE/JSE Top 40",                "ZAF", "Index",                   "index"),
    # EGX 30 (Egypt) and NGX All-Share (Nigeria) have no usable history on Yahoo Finance.
    ("^NSEI",       "Nifty 50",                       "IND", "Index",                   "index"),
    ("000001.SS",   "SSE Composite",                  "CHN", "Index",                   "index"),
    ("^TWII",       "TAIEX",                          "TWN", "Index",                   "index"),
    ("^JKSE",       "Jakarta Composite",              "IDN", "Index",                   "index"),
    ("^BVSP",       "Ibovespa",                       "BRA", "Index",                   "index"),
    ("^MXX",        "S&P/BMV IPC",                    "MEX", "Index",                   "index"),
    ("XU100.IS",    "BIST 100",                       "TUR", "Index",                   "index"),
]

# --------------------------------------------------------------------------
# Data source references shown in the app
# --------------------------------------------------------------------------
SOURCES = {
    "World Bank": {
        "description": "World Development Indicators via the World Bank API v2",
        "url": "https://data.worldbank.org",
    },
    "IMF WEO": {
        "description": "IMF World Economic Outlook via the IMF DataMapper API",
        "url": "https://www.imf.org/external/datamapper",
    },
    "BIS": {
        "description": "Bank for International Settlements central bank policy rates (WS_CBPOL)",
        "url": "https://data.bis.org/topics/CBPOL",
    },
    "Yahoo Finance": {
        "description": "Daily share prices, index levels, FX rates and market capitalisation via the yfinance library",
        "url": "https://finance.yahoo.com",
    },
    "FRED": {
        "description": "Federal Reserve Bank of St. Louis; H.10 noon buying rates used to cross-check FX data",
        "url": "https://fred.stlouisfed.org",
    },
}

HTTP_TIMEOUT = 30  # seconds to wait for any single web request
