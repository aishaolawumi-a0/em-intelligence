"""
EM Intelligence: entry point.

Run locally with:   streamlit run app.py

This file sets up the page, draws the sidebar (navigation, refresh button,
timestamps) and hands over to the selected page in the views/ folder.
"""

import streamlit as st

from src import database, pipeline, ui

st.set_page_config(page_title="EM Intelligence", page_icon="◆", layout="wide")
ui.inject_css()

# First run on a fresh server with no database file: build it from the sources.
if not database.database_ready():
    database.init_db()
    with st.spinner("Building the database from public sources for the first time (about 1 minute)…"):
        pipeline.run_refresh()
    st.cache_data.clear()

pages = [
    st.Page("views/dashboard.py", title="Dashboard", icon=":material/public:", default=True),
    st.Page("views/macro.py", title="Macroeconomic Data", icon=":material/monitoring:"),
    st.Page("views/equities.py", title="Equity Analysis", icon=":material/candlestick_chart:"),
    st.Page("views/fx_calculator.py", title="FX Returns Calculator", icon=":material/currency_exchange:"),
    st.Page("views/methodology.py", title="Methodology", icon=":material/menu_book:"),
]

st.logo("assets/logo.svg", size="large")
nav = st.navigation(pages, position="sidebar")

with st.sidebar:
    stamps = ui.load_last_updated()
    rows = "".join(
        f"<div><span>{label}</span>{stamps.get(key, 'not yet loaded').replace(' UTC', '')}</div>"
        for label, key in [("Macro", "macro:gdp_growth"), ("Policy rates", "macro:policy_rate"),
                           ("FX", "fx"), ("Equities", "prices")]
    )
    st.markdown(f'<div class="status"><div class="status-title">Last updated (UTC)</div>{rows}</div>',
                unsafe_allow_html=True)

    if st.button("Refresh data", icon=":material/refresh:", use_container_width=True,
                 help="Re-download every dataset from its source, validate it and update the database."):
        bar = st.progress(0.0, text="Starting…")
        report = pipeline.run_refresh(lambda f, label: bar.progress(f, text=label))
        st.cache_data.clear()
        failed = [r[0] for r in report if r[1] == "failed"]
        # Keep the message across the rerun that redraws the page with the new data
        st.session_state["refresh_message"] = (
            ("warning", "Refreshed with issues: " + ", ".join(failed) + ". See Methodology → Refresh log.")
            if failed else ("success", "All datasets refreshed."))
        st.rerun()

    if "refresh_message" in st.session_state:
        kind, text = st.session_state.pop("refresh_message")
        (st.warning if kind == "warning" else st.success)(text)

    st.caption("Built with Python, SQLite, pandas, Plotly and Streamlit. Not investment advice.")

nav.run()
