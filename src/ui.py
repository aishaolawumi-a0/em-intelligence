"""
Shared page elements: CSS, page headers, KPI tiles, notes and the data
loaders used by every page (cached so the database is not re-read on every click).
"""

import html

import pandas as pd
import streamlit as st

from src import config, database

CSS = """
<style>
@import url('https://fonts.googleapis.com/css2?family=Inter:wght@400;500;600&family=IBM+Plex+Mono:wght@400;500&display=swap');

html, body, [class*="css"], .stMarkdown, .stText, p, li, label, input, button, textarea {
    font-family: 'Inter', -apple-system, 'Segoe UI', sans-serif;
}
.block-container { padding-top: 2.2rem; padding-bottom: 3rem; max-width: 1400px; }
h1, h2, h3 { font-weight: 500 !important; letter-spacing: -0.01em; color: #E8E6E1; }
h3 { font-size: 1.02rem !important; text-transform: uppercase; letter-spacing: 0.06em; color: #B9B7B0 !important;
     border-bottom: 1px solid #33373B; padding-bottom: 0.4rem; margin-top: 1.4rem !important; }

/* Sidebar */
section[data-testid="stSidebar"] { background: #141618; border-right: 1px solid #2A2D31; }
section[data-testid="stSidebar"] .brand { font-size: 1.05rem; font-weight: 600; letter-spacing: 0.02em;
    color: #E8E6E1; padding: 0.2rem 0 0 0; }
section[data-testid="stSidebar"] .brand span { color: #7FA889; }
[data-testid="stSidebarHeader"] img, [data-testid="stLogo"] { height: 2.2rem !important; }
section[data-testid="stSidebar"] .tagline { font-size: 0.72rem; color: #8C9196; text-transform: uppercase;
    letter-spacing: 0.08em; margin-bottom: 0.6rem; }

/* Page header */
.page-header { border-bottom: 1px solid #33373B; padding-bottom: 0.7rem; margin-bottom: 1.2rem; }
.page-header .eyebrow { font-size: 0.72rem; text-transform: uppercase; letter-spacing: 0.12em; color: #7FA889; }
.page-header .title { font-size: 1.75rem; font-weight: 500; color: #E8E6E1; margin: 0.1rem 0; }
.page-header .subtitle { font-size: 0.9rem; color: #9A9A93; max-width: 900px; }

/* KPI tiles */
.kpi-row { display: grid; gap: 1px; background: #33373B; border: 1px solid #33373B; margin-bottom: 1rem; }
.kpi { background: #1F2224; padding: 0.85rem 1rem; }
.kpi .label { font-size: 0.7rem; text-transform: uppercase; letter-spacing: 0.08em; color: #8C9196; }
.kpi .value { font-family: 'IBM Plex Mono', monospace; font-size: 1.35rem; color: #E8E6E1; margin-top: 0.2rem; }
.kpi .sub { font-size: 0.75rem; color: #8C9196; margin-top: 0.15rem; }
.pos { color: #7FA889 !important; } .neg { color: #D98474 !important; }

/* Notes */
.note { font-size: 0.78rem; color: #8C9196; border-left: 2px solid #3A3F44; padding: 0.1rem 0 0.1rem 0.7rem; margin: 0.4rem 0 1rem 0; }
.status { font-size: 0.74rem; color: #B9B7B0; margin: 0.2rem 0 0.6rem 0; font-family: 'IBM Plex Mono', monospace; }
.status .status-title { font-family: 'Inter', sans-serif; text-transform: uppercase; letter-spacing: 0.08em;
    color: #8C9196; font-size: 0.68rem; margin-bottom: 0.35rem; }
.status div span { display: inline-block; width: 6.4rem; color: #8C9196; font-family: 'Inter', sans-serif; }
[data-testid="stSidebar"] [data-testid="stCaptionContainer"] p { font-size: 0.72rem; color: #6F757A; }
.flag { font-size: 0.8rem; color: #D9C08A; background: rgba(217,192,138,0.06); border-left: 2px solid #B39A5E;
        padding: 0.45rem 0.8rem; margin: 0.4rem 0 1rem 0; }

/* Tables */
[data-testid="stDataFrame"] { border: 1px solid #2E3236; }
div[data-testid="stMetric"] { background: #1F2224; border: 1px solid #2E3236; padding: 0.6rem 0.8rem; }
.stTabs [data-baseweb="tab-list"] { gap: 1.5rem; border-bottom: 1px solid #33373B; }
.stTabs [data-baseweb="tab"] { padding-left: 0; padding-right: 0; color: #9A9A93; }
.stTabs [aria-selected="true"] { color: #E8E6E1; }
footer, #MainMenu { visibility: hidden; }
</style>
"""


def inject_css() -> None:
    st.markdown(CSS, unsafe_allow_html=True)


def page_header(eyebrow: str, title: str, subtitle: str = "") -> None:
    st.markdown(
        f"""<div class="page-header"><div class="eyebrow">{eyebrow}</div>
        <div class="title">{title}</div><div class="subtitle">{subtitle}</div></div>""",
        unsafe_allow_html=True,
    )


def kpi_row(items: list[dict]) -> None:
    """items: [{"label":..., "value":..., "sub":..., "tone": "pos"|"neg"|None}]"""
    cells = "".join(
        f"""<div class="kpi"><div class="label">{html.escape(i['label'])}</div>
        <div class="value {i.get('tone') or ''}">{i['value']}</div>
        <div class="sub">{html.escape(i.get('sub', ''))}</div></div>"""
        for i in items
    )
    st.markdown(
        f'<div class="kpi-row" style="grid-template-columns: repeat({len(items)}, 1fr);">{cells}</div>',
        unsafe_allow_html=True,
    )


def note(text: str) -> None:
    st.markdown(f'<div class="note">{text}</div>', unsafe_allow_html=True)


def flag(text: str) -> None:
    """Highlighted notice for missing or unavailable data."""
    st.markdown(f'<div class="flag">⚠ {text}</div>', unsafe_allow_html=True)


def tone(x: float) -> str | None:
    if x is None or pd.isna(x):
        return None
    return "pos" if x >= 0 else "neg"


def pct(x: float, signed: bool = True, dp: int = 1) -> str:
    if x is None or pd.isna(x):
        return "n/a"
    return f"{x * 100:+.{dp}f}%" if signed else f"{x * 100:.{dp}f}%"


def big_number(x: float, prefix: str = "") -> str:
    if x is None or pd.isna(x):
        return "n/a"
    for div, suffix in ((1e12, "tn"), (1e9, "bn"), (1e6, "m")):
        if abs(x) >= div:
            return f"{prefix}{x / div:,.1f}{suffix}"
    return f"{prefix}{x:,.0f}"


def styled(df: pd.DataFrame, formats: dict):
    """Format numbers for display and show missing values as an em dash instead of 'None'."""
    return df.style.format(formats, na_rep="—")


def signed(x: float, dp: int = 3) -> str:
    """'+ 0.123' / '− 0.123' for use inside a formula."""
    return f"{'+' if x >= 0 else '−'} {abs(x):.{dp}f}"


def missing_countries(df: pd.DataFrame, selected: list[str]) -> list[str]:
    have = set(df["iso3"]) if not df.empty else set()
    return [config.COUNTRY_NAMES[c] for c in selected if c not in have]


# ------------------------------------------------------------------ cached loaders
# Cached results are cleared after a data refresh (see app.py).

@st.cache_data(show_spinner=False)
def load_macro(indicator: str) -> pd.DataFrame:
    return database.get_macro(indicator)


@st.cache_data(show_spinner=False)
def load_fx() -> pd.DataFrame:
    fx = database.get_fx()
    countries = database.get_countries()[["iso3", "name", "currency"]]
    return fx.merge(countries, on="currency", how="left").rename(columns={"name": "country"})


@st.cache_data(show_spinner=False)
def load_fx_wide() -> pd.DataFrame:
    """index = date, columns = currency, values = local currency per GBP."""
    return database.get_fx().pivot(index="date", columns="currency", values="per_gbp").sort_index()


@st.cache_data(show_spinner=False)
def load_securities() -> pd.DataFrame:
    return database.get_securities()


@st.cache_data(show_spinner=False)
def load_prices_wide(field: str = "adj_close") -> pd.DataFrame:
    return database.get_prices().pivot(index="date", columns="ticker", values=field).sort_index()


@st.cache_data(show_spinner=False)
def load_last_updated() -> dict:
    return database.get_last_updated()


@st.cache_data(show_spinner=False)
def load_quality() -> pd.DataFrame:
    return database.get_quality_issues()


def last_updated_text(*datasets: str) -> str:
    stamps = load_last_updated()
    found = [stamps[d] for d in datasets if d in stamps]
    return f"Last updated {max(found)}" if found else "Not yet refreshed"


def source_line(sources: list[str], datasets: list[str]) -> None:
    refs = " · ".join(
        f'<a href="{config.SOURCES[s]["url"]}" target="_blank" style="color:#8C9196;">{s}</a>' for s in sources
    )
    note(f"Source: {refs} &nbsp;|&nbsp; {last_updated_text(*datasets)}")
