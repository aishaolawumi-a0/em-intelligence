"""
Database helpers: create the SQLite database, write data into it and read it back.

All SQL lives either here or in sql/schema.sql, so the rest of the app only
deals with pandas DataFrames.
"""

import sqlite3
from datetime import datetime, timezone

import pandas as pd

from src import config


def get_connection() -> sqlite3.Connection:
    """Open a connection to the SQLite database file (created if missing)."""
    config.DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(config.DB_PATH)
    conn.execute("PRAGMA foreign_keys = ON")
    return conn


def utc_now() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC")


def init_db() -> None:
    """Create the tables and load the reference data from config.py."""
    with get_connection() as conn:
        conn.executescript(config.SCHEMA_PATH.read_text())

        conn.executemany(
            """INSERT INTO countries (iso3, name, region, currency, classification)
               VALUES (?, ?, ?, ?, ?)
               ON CONFLICT(iso3) DO UPDATE SET name=excluded.name, region=excluded.region,
                   currency=excluded.currency, classification=excluded.classification""",
            [(c[0], c[1], c[2], c[3], c[5]) for c in config.COUNTRIES],
        )
        conn.executemany(
            """INSERT INTO indicators (code, name, unit, frequency) VALUES (?, ?, ?, ?)
               ON CONFLICT(code) DO UPDATE SET name=excluded.name, unit=excluded.unit,
                   frequency=excluded.frequency""",
            [(k, v["name"], v["unit"], v["frequency"]) for k, v in config.INDICATORS.items()],
        )
        conn.executemany(
            """INSERT INTO securities (ticker, name, iso3, sector, security_type)
               VALUES (?, ?, ?, ?, ?)
               ON CONFLICT(ticker) DO UPDATE SET name=excluded.name, iso3=excluded.iso3,
                   sector=excluded.sector, security_type=excluded.security_type""",
            config.SECURITIES,
        )


# ---------------------------------------------------------------- writing

def upsert(table: str, df: pd.DataFrame) -> int:
    """
    Insert rows into a table, replacing any existing row with the same primary key.
    This makes refreshes safe to repeat: re-running never creates duplicates.
    """
    if df is None or df.empty:
        return 0
    columns = list(df.columns)
    placeholders = ", ".join("?" for _ in columns)
    sql = f"INSERT OR REPLACE INTO {table} ({', '.join(columns)}) VALUES ({placeholders})"
    rows = df.astype(object).where(df.notna(), None).values.tolist()
    with get_connection() as conn:
        conn.executemany(sql, rows)
    return len(rows)


def delete_rows(table: str, column: str, values: list) -> None:
    """Delete all rows whose `column` is in `values` (used before a full reload)."""
    marks = ", ".join("?" for _ in values)
    with get_connection() as conn:
        conn.execute(f"DELETE FROM {table} WHERE {column} IN ({marks})", tuple(values))


def log_refresh(dataset: str, source: str, status: str, rows: int, message: str = "") -> None:
    with get_connection() as conn:
        conn.execute(
            "INSERT INTO refresh_log (run_at, dataset, source, status, rows, message) VALUES (?, ?, ?, ?, ?, ?)",
            (utc_now(), dataset, source, status, rows, message),
        )


def log_quality_issues(dataset: str, issues: list[tuple[str, str]]) -> None:
    """Replace the stored quality issues for one dataset with the latest findings."""
    with get_connection() as conn:
        conn.execute("DELETE FROM data_quality WHERE dataset = ?", (dataset,))
        conn.executemany(
            "INSERT INTO data_quality (checked_at, dataset, item, issue) VALUES (?, ?, ?, ?)",
            [(utc_now(), dataset, item, issue) for item, issue in issues],
        )


def update_security_currency(ticker: str, currency: str, exchange: str | None) -> None:
    with get_connection() as conn:
        conn.execute(
            "UPDATE securities SET currency = ?, exchange = ? WHERE ticker = ?",
            (currency, exchange, ticker),
        )


# ---------------------------------------------------------------- reading

def query(sql: str, params: tuple = ()) -> pd.DataFrame:
    with get_connection() as conn:
        return pd.read_sql_query(sql, conn, params=params)


def get_countries() -> pd.DataFrame:
    return query("SELECT * FROM countries ORDER BY name")


def get_indicators() -> pd.DataFrame:
    return query("SELECT * FROM indicators")


def get_macro(indicator: str) -> pd.DataFrame:
    df = query(
        """SELECT m.iso3, c.name AS country, m.date, m.value, m.source, m.source_code
           FROM macro_data m JOIN countries c USING (iso3)
           WHERE m.indicator = ? ORDER BY c.name, m.date""",
        (indicator,),
    )
    df["date"] = pd.to_datetime(df["date"])
    return df


def get_securities(security_type: str | None = None) -> pd.DataFrame:
    sql = """SELECT s.*, c.name AS country, mc.market_cap, mc.market_cap_usd, mc.as_of AS market_cap_as_of
             FROM securities s JOIN countries c USING (iso3)
             LEFT JOIN market_caps mc USING (ticker)"""
    if security_type:
        return query(sql + " WHERE s.security_type = ? ORDER BY c.name, s.name", (security_type,))
    return query(sql + " ORDER BY c.name, s.name")


def get_prices(tickers: list[str] | None = None) -> pd.DataFrame:
    """Return prices in long format: one row per ticker per day."""
    if tickers:
        marks = ", ".join("?" for _ in tickers)
        df = query(f"SELECT * FROM prices WHERE ticker IN ({marks}) ORDER BY date", tuple(tickers))
    else:
        df = query("SELECT * FROM prices ORDER BY date")
    df["date"] = pd.to_datetime(df["date"])
    return df


def get_fx(currencies: list[str] | None = None) -> pd.DataFrame:
    if currencies:
        marks = ", ".join("?" for _ in currencies)
        df = query(f"SELECT * FROM fx_rates WHERE currency IN ({marks}) ORDER BY date", tuple(currencies))
    else:
        df = query("SELECT * FROM fx_rates ORDER BY date")
    df["date"] = pd.to_datetime(df["date"])
    return df


def get_refresh_log(limit: int = 50) -> pd.DataFrame:
    return query("SELECT run_at, dataset, source, status, rows, message FROM refresh_log ORDER BY id DESC LIMIT ?", (limit,))


def get_last_updated() -> dict[str, str]:
    """Most recent successful refresh time for each dataset."""
    df = query(
        "SELECT dataset, MAX(run_at) AS run_at FROM refresh_log WHERE status IN ('ok', 'partial') GROUP BY dataset"
    )
    return dict(zip(df["dataset"], df["run_at"]))


def get_quality_issues() -> pd.DataFrame:
    return query("SELECT dataset, item, issue, checked_at FROM data_quality ORDER BY dataset, item")


def database_ready() -> bool:
    """True if the database exists and holds at least some data."""
    if not config.DB_PATH.exists():
        return False
    try:
        return query("SELECT COUNT(*) AS n FROM prices")["n"].iloc[0] > 0
    except Exception:
        return False
