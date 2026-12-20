"""Macroeconomic Data: compare indicators across countries, filter by date, download CSV."""

import pandas as pd
import streamlit as st

from src import charts, config, database, ui

ui.page_header(
    "Macroeconomic database",
    "Macroeconomic indicators, 2015 onwards",
    "Compare up to six markets at once. Choose an indicator and a date range, then download exactly what is "
    "shown as a CSV file.",
)

INDICATOR_SOURCES = {
    "gdp_growth": ["World Bank", "IMF WEO"], "inflation": ["World Bank", "IMF WEO"],
    "policy_rate": ["BIS"], "lending_rate": ["World Bank"], "gov_debt": ["IMF WEO"],
    "fx_reserves": ["World Bank"], "fx_market": ["Yahoo Finance"],
}
options = {code: f"{spec['name']} ({spec['unit']})" for code, spec in config.INDICATORS.items()}
options["fx_market"] = "Exchange rate vs GBP (daily market rate)"

# ------------------------------------------------------------------ filters (one row)
f1, f2, f3 = st.columns([1.3, 2.2, 1.4])
with f1:
    indicator = st.selectbox("Indicator", list(options), format_func=options.get, index=0)
with f2:
    selected = st.multiselect(
        "Markets (max 6)", list(config.COUNTRY_NAMES), default=["BRA", "IND", "ZAF", "TUR"],
        format_func=config.COUNTRY_NAMES.get, max_selections=6,
    )
with f3:
    years = st.slider("Years", config.START_YEAR, pd.Timestamp.today().year,
                      (config.START_YEAR, pd.Timestamp.today().year))

if not selected:
    st.info("Select at least one market.")
    st.stop()
start, end = pd.Timestamp(f"{years[0]}-01-01"), pd.Timestamp(f"{years[1]}-12-31")

# ------------------------------------------------------------------ data
if indicator == "fx_market":
    fx = ui.load_fx()
    fx = fx[fx["iso3"].isin(selected)]
    fx_mode = st.radio("Show as", ["Rebased to 100 (value of currency in GBP)", "Units of local currency per £1"],
                       horizontal=True)
    data = fx[(fx["date"] >= start) & (fx["date"] <= end)].sort_values("date").copy()
    if fx_mode.startswith("Rebased"):
        data["value"] = data.groupby("iso3")["per_gbp"].transform(lambda s: s.iloc[0] / s * 100)
        unit, title = "Index", "Value of each currency in GBP (start of period = 100)"
    else:
        data["value"] = data["per_gbp"]
        unit, title = "LCU per GBP", "Local currency units per £1 (higher = weaker local currency)"
    data["source"] = "Yahoo Finance"
    fig = charts.line_by_country(data, "value", title, unit, height=440)
    if not fx_mode.startswith("Rebased"):
        fig.update_yaxes(type="log")
        ui.note("Log scale, so that currencies trading at 7 and at 20,000 per pound can share one chart; "
                "equal vertical distances are equal percentage moves.")
else:
    spec = config.INDICATORS[indicator]
    unit = spec["unit"]
    all_data = ui.load_macro(indicator)
    data = all_data[all_data["iso3"].isin(selected) & (all_data["date"] >= start) & (all_data["date"] <= end)]
    is_monthly = spec["frequency"] == "Monthly"
    # Annual values are stored at 31 December; plot them against the year itself
    plot_data = data if is_monthly else data.assign(date=data["date"].dt.year)
    fig = charts.line_by_country(plot_data, "value", f"{spec['name']} ({spec['frequency'].lower()})", unit,
                                 step=is_monthly, height=440)
    if not is_monthly:
        fig.update_traces(mode="lines+markers", marker=dict(size=7, line=dict(color=charts.BG, width=2)))
        fig.update_xaxes(dtick=1, tickformat="d")

missing = ui.missing_countries(data, selected)
if missing:
    msg = f"No {options[indicator].split(' (')[0].lower()} data is available for {', '.join(missing)} from the configured sources."
    if indicator == "policy_rate" and {"Nigeria", "Egypt"} & set(missing):
        msg += " The BIS does not publish policy rates for Nigeria, Egypt or Taiwan; select 'Commercial bank lending rate' for a World Bank alternative (Nigeria, Egypt)."
    if indicator == "fx_reserves" and "Taiwan" in missing:
        msg += " Taiwan is not a World Bank member economy, so World Bank data is not published for it."
    ui.flag(msg)

st.plotly_chart(fig, use_container_width=True)

# ------------------------------------------------------------------ latest values + table
c1, c2 = st.columns([1, 1.6])
with c1:
    latest = data.sort_values("date").groupby("iso3").tail(1)
    if not latest.empty:
        st.plotly_chart(charts.bar_by_country(latest, "value", "Latest observation", unit,
                                              height=60 + 45 * len(latest), fmt=",.2f"),
                        use_container_width=True, config={"displayModeBar": False})
with c2:
    table = data.assign(date=data["date"].dt.date if indicator == "fx_market" or is_monthly else data["date"].dt.year)
    if indicator == "fx_market":
        table = table[["country", "currency", "date", "per_gbp", "value", "source"]]
    else:
        table = table[["country", "date", "value", "source", "source_code"]]
    st.dataframe(table.sort_values(["country", "date"], ascending=[True, False]), hide_index=True,
                 use_container_width=True, height=330)

# ------------------------------------------------------------------ downloads
d1, d2, _ = st.columns([1, 1, 2])
with d1:
    st.download_button("Download selection (CSV)", table.to_csv(index=False).encode(),
                       file_name=f"em_intelligence_{indicator}_{years[0]}_{years[1]}.csv", mime="text/csv",
                       icon=":material/download:", use_container_width=True)
with d2:
    full = database.query("""SELECT c.name AS country, m.iso3, i.name AS indicator, i.unit, m.date, m.value,
                                    m.source, m.source_code
                             FROM macro_data m JOIN countries c USING (iso3) JOIN indicators i ON i.code = m.indicator
                             ORDER BY indicator, country, date""")
    st.download_button("Download full macro database (CSV)", full.to_csv(index=False).encode(),
                       file_name="em_intelligence_macro_all.csv", mime="text/csv",
                       icon=":material/database:", use_container_width=True)

ui.source_line(INDICATOR_SOURCES[indicator],
               ["fx"] if indicator == "fx_market" else [f"macro:{indicator}"])
if indicator in ("gdp_growth", "inflation"):
    ui.note("Taiwan values come from the IMF World Economic Outlook because the World Bank does not cover Taiwan. "
            "The 'source' column shows the provider of every individual value.")
if indicator == "gov_debt":
    ui.note("IMF WEO general government gross debt. Only years before the current year are kept, so IMF projections "
            "are excluded; the most recent year may still be an IMF estimate.")
