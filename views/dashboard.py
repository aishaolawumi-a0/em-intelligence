"""Dashboard: market overview of the ten markets."""

import pandas as pd
import streamlit as st

from src import analytics, charts, config, ui

ui.page_header(
    "Market overview",
    "Ten emerging and frontier markets",
    "Latest macroeconomic readings, currency performance against sterling and local equity market returns, "
    "side by side. Every figure links back to its source on the Methodology page.",
)

countries = pd.DataFrame(config.COUNTRIES, columns=["iso3", "country", "region", "currency", "bis", "classification"])
fx_wide = ui.load_fx_wide()
prices = ui.load_prices_wide("close")          # price index levels for the benchmark indices
securities = ui.load_securities()


def latest(indicator: str) -> pd.DataFrame:
    """Most recent value per country, with the year/month it refers to."""
    df = ui.load_macro(indicator)
    if df.empty:
        return pd.DataFrame(columns=["iso3", indicator, f"{indicator}_date"])
    last = df.sort_values("date").groupby("iso3").tail(1)
    return last[["iso3", "value", "date"]].rename(columns={"value": indicator, "date": f"{indicator}_date"})


# ------------------------------------------------------------------ build the comparison table
table = countries[["iso3", "country", "classification", "currency"]].copy()
for ind in ["gdp_growth", "inflation", "policy_rate", "gov_debt", "fx_reserves"]:
    table = table.merge(latest(ind), on="iso3", how="left")

fx_end = fx_wide.index.max()
for label, offset in [("fx_1y", pd.DateOffset(years=1)), ("fx_5y", pd.DateOffset(years=5))]:
    # Change in the value of the local currency measured in GBP: S0/S1 - 1
    table[label] = [
        (1 / (1 + analytics.period_return(fx_wide[c], fx_end - offset)) - 1) if c in fx_wide else None
        for c in table["currency"]
    ]

index_map = securities[securities["security_type"] == "index"].set_index("iso3")["ticker"].to_dict()
table["index_1y"] = [
    analytics.period_return(prices[index_map[i]], prices[index_map[i]].dropna().index[-1] - pd.DateOffset(years=1))
    if i in index_map else None
    for i in table["iso3"]
]

# ------------------------------------------------------------------ KPI tiles
fx_1y = table.dropna(subset=["fx_1y"]).sort_values("fx_1y")
gdp = table.dropna(subset=["gdp_growth"]).sort_values("gdp_growth")
infl = table.dropna(subset=["inflation"]).sort_values("inflation")
ui.kpi_row([
    {"label": "Markets covered", "value": "10", "sub": f"{len(securities[securities.security_type == 'equity'])} companies · {len(index_map)} indices"},
    {"label": "Fastest growth", "value": f"{gdp.iloc[-1]['gdp_growth']:.1f}%",
     "sub": f"{gdp.iloc[-1]['country']}, real GDP {gdp.iloc[-1]['gdp_growth_date'].year}"},
    {"label": "Highest inflation", "value": f"{infl.iloc[-1]['inflation']:.1f}%",
     "sub": f"{infl.iloc[-1]['country']}, CPI {infl.iloc[-1]['inflation_date'].year}"},
    {"label": "Strongest currency, 1Y vs GBP", "value": ui.pct(fx_1y.iloc[-1]["fx_1y"]), "tone": ui.tone(fx_1y.iloc[-1]["fx_1y"]),
     "sub": f"{fx_1y.iloc[-1]['country']} ({fx_1y.iloc[-1]['currency']})"},
    {"label": "Weakest currency, 1Y vs GBP", "value": ui.pct(fx_1y.iloc[0]["fx_1y"]), "tone": ui.tone(fx_1y.iloc[0]["fx_1y"]),
     "sub": f"{fx_1y.iloc[0]['country']} ({fx_1y.iloc[0]['currency']})"},
])

# ------------------------------------------------------------------ map
st.markdown("### Market map")
map_options = {
    "Real GDP growth (latest year, %)": ("gdp_growth", "%", True),
    "CPI inflation (latest year, %)": ("inflation", "%", False),
    "Policy rate (latest, %)": ("policy_rate", "%", False),
    "Government debt (% of GDP)": ("gov_debt", "% GDP", False),
    "Currency vs GBP, 1 year (%)": ("fx_1y_pct", "%", True),
    "Equity index, 1 year local (%)": ("index_1y_pct", "%", True),
}
table["fx_1y_pct"] = table["fx_1y"] * 100
table["index_1y_pct"] = table["index_1y"] * 100

col_map, col_side = st.columns([3, 1.1])
with col_side:
    choice = st.radio("Shade the map by", list(map_options), label_visibility="visible")
    col, unit, diverging = map_options[choice]
    shown = table.dropna(subset=[col])
    gaps = [c for c in table["country"] if c not in set(shown["country"])]
    st.dataframe(
        shown.sort_values(col, ascending=False)[["country", col]].rename(columns={"country": "Market", col: unit}),
        hide_index=True, use_container_width=True,
        column_config={unit: st.column_config.NumberColumn(format="%.1f")},
    )
    if gaps:
        ui.flag(f"No data for {', '.join(gaps)}; shown in grey.")
with col_map:
    st.plotly_chart(charts.world_map(shown, col, choice, unit, diverging=diverging), use_container_width=True,
                    config={"displayModeBar": False})

# ------------------------------------------------------------------ comparison table
st.markdown("### Market comparison")
display = table.assign(
    gdp_year=table["gdp_growth_date"].dt.year,
    rate_date=table["policy_rate_date"].dt.strftime("%b %Y"),
    fx_1y=table["fx_1y"] * 100, fx_5y=table["fx_5y"] * 100, index_1y=table["index_1y"] * 100,
)[["country", "classification", "currency", "gdp_growth", "gdp_year", "inflation", "policy_rate", "rate_date",
   "gov_debt", "fx_reserves", "fx_1y", "fx_5y", "index_1y"]]

display.columns = ["Market", "Class", "Ccy", "GDP growth %", "Year", "CPI %", "Policy rate %", "As of",
                   "Debt % GDP", "Reserves US$bn", "Ccy vs £ 1Y %", "Ccy vs £ 5Y %", "Equity index 1Y % (local)"]
st.dataframe(
    ui.styled(display, {"GDP growth %": "{:.1f}", "Year": "{:.0f}", "CPI %": "{:.1f}", "Policy rate %": "{:.2f}",
                        "Debt % GDP": "{:.1f}", "Reserves US$bn": "{:,.0f}", "Ccy vs £ 1Y %": "{:+.1f}",
                        "Ccy vs £ 5Y %": "{:+.1f}", "Equity index 1Y % (local)": "{:+.1f}"}),
    hide_index=True, use_container_width=True, height=400,
)
ui.note("— = no data published by the configured sources (see Methodology → Data coverage). "
        "GDP, CPI, debt and reserves are annual; the latest year can be an estimate. "
        "Currency change = change in the value of the local currency measured in sterling; negative = depreciation. "
        "Equity index returns are price returns in local currency. Nigeria and Egypt have no index history available.")
ui.source_line(["World Bank", "IMF WEO", "BIS", "Yahoo Finance"], ["macro:gdp_growth", "macro:policy_rate", "fx", "prices"])

# ------------------------------------------------------------------ currency performance
st.markdown("### Currency performance against sterling")
c1, c2 = st.columns([1, 2])
with c1:
    bar_df = table.dropna(subset=["fx_1y"]).assign(fx=lambda d: d["fx_1y"] * 100)
    st.plotly_chart(charts.bar_by_country(bar_df, "fx", "Change vs GBP, last 12 months", "%", fmt="+.1f"),
                    use_container_width=True, config={"displayModeBar": False})
with c2:
    start_year = st.select_slider("From", options=list(range(config.START_YEAR, fx_end.year + 1)), value=config.START_YEAR)
    fx = ui.load_fx()
    fx = fx[(fx["date"] >= f"{start_year}-01-01") & fx["iso3"].notna()].sort_values("date")
    # value of 1 unit of local currency in GBP, rebased to 100
    fx["index"] = fx.groupby("iso3")["per_gbp"].transform(lambda s: s.iloc[0] / s * 100)
    st.plotly_chart(charts.fx_line(fx, f"Value of each currency in GBP, rebased to 100 at {start_year}"),
                    use_container_width=True)
ui.note("A reading of 50 means the currency buys half as many pounds as at the start date. "
        "Large steps reflect devaluations, e.g. Egypt (2016, 2022–24) and Nigeria (2023–24).")
ui.source_line(["Yahoo Finance"], ["fx"])
