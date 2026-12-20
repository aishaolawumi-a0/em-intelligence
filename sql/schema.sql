-- EM Intelligence: SQLite schema
-- Reference tables describe *what* is tracked; fact tables hold the time series.
-- Every fact row records its source so that any number can be traced back.

-- ---------------------------------------------------------------- reference
CREATE TABLE IF NOT EXISTS countries (
    iso3            TEXT PRIMARY KEY,         -- e.g. 'BRA'
    name            TEXT NOT NULL,
    region          TEXT,
    currency        TEXT NOT NULL,            -- ISO 4217, e.g. 'BRL'
    classification  TEXT                      -- 'Emerging' / 'Frontier'
);

CREATE TABLE IF NOT EXISTS indicators (
    code        TEXT PRIMARY KEY,             -- e.g. 'gdp_growth'
    name        TEXT NOT NULL,
    unit        TEXT,
    frequency   TEXT
);

CREATE TABLE IF NOT EXISTS securities (
    ticker          TEXT PRIMARY KEY,         -- Yahoo Finance ticker
    name            TEXT NOT NULL,
    iso3            TEXT REFERENCES countries(iso3),
    sector          TEXT,
    security_type   TEXT CHECK (security_type IN ('equity', 'index')),
    currency        TEXT,                     -- trading currency, filled in by the pipeline
    exchange        TEXT
);

-- ---------------------------------------------------------------- facts
CREATE TABLE IF NOT EXISTS macro_data (
    iso3        TEXT NOT NULL REFERENCES countries(iso3),
    indicator   TEXT NOT NULL REFERENCES indicators(code),
    date        TEXT NOT NULL,                -- ISO date; annual data uses YYYY-12-31
    value       REAL NOT NULL,
    source      TEXT NOT NULL,                -- 'World Bank', 'IMF WEO', 'BIS'
    source_code TEXT,                         -- the provider's own series code
    PRIMARY KEY (iso3, indicator, date)
);

CREATE TABLE IF NOT EXISTS fx_rates (
    currency    TEXT NOT NULL,                -- e.g. 'NGN'
    date        TEXT NOT NULL,
    per_gbp     REAL NOT NULL,                -- units of local currency per 1 GBP
    source      TEXT NOT NULL,
    PRIMARY KEY (currency, date)
);

CREATE TABLE IF NOT EXISTS prices (
    ticker      TEXT NOT NULL REFERENCES securities(ticker),
    date        TEXT NOT NULL,
    close       REAL,                         -- closing price, major currency units
    adj_close   REAL,                         -- adjusted for splits and dividends
    volume      REAL,
    PRIMARY KEY (ticker, date)
);

CREATE TABLE IF NOT EXISTS market_caps (
    ticker          TEXT PRIMARY KEY REFERENCES securities(ticker),
    market_cap      REAL,                     -- trading currency
    market_cap_usd  REAL,
    as_of           TEXT
);

-- ---------------------------------------------------------------- housekeeping
CREATE TABLE IF NOT EXISTS refresh_log (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    run_at      TEXT NOT NULL,                -- UTC timestamp
    dataset     TEXT NOT NULL,
    source      TEXT NOT NULL,
    status      TEXT NOT NULL,                -- 'ok', 'partial', 'failed'
    rows        INTEGER,
    message     TEXT
);

CREATE TABLE IF NOT EXISTS data_quality (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    checked_at  TEXT NOT NULL,
    dataset     TEXT NOT NULL,
    item        TEXT NOT NULL,                -- country, ticker or currency affected
    issue       TEXT NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_macro_indicator ON macro_data (indicator, iso3);
CREATE INDEX IF NOT EXISTS idx_prices_ticker   ON prices (ticker, date);
CREATE INDEX IF NOT EXISTS idx_fx_currency     ON fx_rates (currency, date);
