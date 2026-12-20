"""Equity Analysis: share prices, returns, volatility and rankings for the tracked companies."""

import pandas as pd
import plotly.graph_objects as go
import streamlit as st

from src import analytics, charts, config, ui

ui.page_header(
    "Equity performance tracker",
    "Listed companies across the ten markets",
    "Total returns (dividends reinvested) from adjusted closing prices. Rank companies in their own currency or "
    "translated into sterling to see the effect of currency moves on a UK investor.",
)

securities = ui.load_securities()
equities = securities[securities["security_type"] == "equity"].copy()
adj = ui.load_prices_wide("adj_close")
close = ui.load_prices_wide("close")
fx_wide = ui.load_fx_wide()


def to_gbp(prices: pd.DataFrame) -> pd.DataFrame:
    """Divide each price series by its currency's GBP rate (forward-filled across FX holidays)."""
    out = {}
    for t in prices.columns:
        ccy = securities.set_index("ticker").at[t, "currency"]
        if ccy == "GBP":
            out[t] = prices[t]
        elif ccy in fx_wide:
            fx = fx_wide[ccy].reindex(prices.index.union(fx_wide.index)).ffill().reindex(prices.index)
            out[t] = prices[t] / fx
    return pd.DataFrame(out)


# ------------------------------------------------------------------ filters
f1, f2, f3 = st.columns([1.6, 1.6, 1])
with f1:
    markets = st.multiselect("Markets", list(config.COUNTRY_NAMES), format_func=config.COUNTRY_NAMES.get,
                             placeholder="All markets")
with f2:
    sectors = st.multiselect("Sectors", sorted(equities["sector"].unique()), placeholder="All sectors")
with f3:
    basis = st.radio("Return basis", ["Local currency", "GBP"], horizontal=True,
                     help="GBP: each price is converted at the daily exchange rate, as experienced by a UK investor.")

universe = equities
if markets:
    universe = universe[universe["iso3"].isin(markets)]
if sectors:
    universe = universe[universe["sector"].isin(sectors)]
tickers = [t for t in universe["ticker"] if t in adj.columns]
if not tickers:
    st.info("No companies match these filters.")
    st.stop()

series = adj[tickers] if basis == "Local currency" else to_gbp(adj[tickers])

# ------------------------------------------------------------------ performance table + ranking
perf = analytics.performance_table(series).merge(
    universe[["ticker", "name", "country", "iso3", "sector", "currency", "market_cap_usd"]], on="ticker")

st.markdown("### Ranking")
r1, r2 = st.columns([1, 2.2])
with r1:
    period = st.radio("Rank by return over", ["1M", "3M", "6M", "YTD", "1Y", "3Y", "5Y"], index=4, horizontal=True)
    ui.note("3Y and 5Y returns are annualised (compound annual growth rate). Others are cumulative.")
    top = perf.dropna(subset=[period]).sort_values(period, ascending=False)
    if not top.empty:
        best, worst = top.iloc[0], top.iloc[-1]
        ui.kpi_row([
            {"label": f"Best · {period}", "value": ui.pct(best[period]), "tone": ui.tone(best[period]), "sub": best["name"]},
            {"label": f"Worst · {period}", "value": ui.pct(worst[period]), "tone": ui.tone(worst[period]), "sub": worst["name"]},
        ])
        ui.kpi_row([
            {"label": "Median", "value": ui.pct(top[period].median()), "tone": ui.tone(top[period].median()),
             "sub": f"{len(top)} companies"},
            {"label": "Positive", "value": f"{(top[period] > 0).sum()} / {len(top)}", "sub": f"basis: {basis}"},
        ])
with r2:
    st.plotly_chart(
        charts.ranking_bars(perf.assign(label=perf["name"]), period, "label", "country",
                            f"{period} {'annualised ' if period in ('3Y', '5Y') else ''}total return, {basis}",
                            height=max(320, 32 * len(perf) + 60)),
        use_container_width=True, config={"displayModeBar": False})

table = perf.sort_values(period, ascending=False)[
    ["name", "ticker", "country", "sector", "currency", "market_cap_usd", "last_price", "1M", "3M", "YTD", "1Y",
     "3Y", "5Y", "Vol 1Y", "Max DD"]].copy()
for c in ["1M", "3M", "YTD", "1Y", "3Y", "5Y", "Vol 1Y", "Max DD"]:
    table[c] = table[c] * 100
table["market_cap_usd"] = table["market_cap_usd"] / 1e9
table.columns = ["Company", "Ticker", "Market", "Sector", "Ccy", "Mkt cap US$bn",
                 "Last (adj.)" + (" £" if basis == "GBP" else ""), "1M %", "3M %", "YTD %", "1Y %", "3Y % p.a.",
                 "5Y % p.a.", "Volatility 1Y %", "Max drawdown 5Y %"]
fmt = {c: "{:+.1f}" for c in ["1M %", "3M %", "YTD %", "1Y %", "3Y % p.a.", "5Y % p.a."]}
fmt.update({"Mkt cap US$bn": "{:,.1f}", table.columns[6]: "{:,.2f}", "Volatility 1Y %": "{:.1f}",
            "Max drawdown 5Y %": "{:.1f}"})
st.dataframe(ui.styled(table, fmt), hide_index=True, use_container_width=True)
no_cap = table[table["Mkt cap US$bn"].isna()]["Company"].tolist()
ui.note("Volatility = annualised standard deviation of daily log returns over the last 252 trading days. "
        "Max drawdown = largest peak-to-trough fall over five years. Market cap = shares outstanding × latest close, "
        "converted to US$ at the latest exchange rate."
        + (f" Market cap unavailable for: {', '.join(no_cap)}." if no_cap else ""))
st.download_button("Download table (CSV)", table.to_csv(index=False).encode(), "em_intelligence_equities.csv",
                   "text/csv", icon=":material/download:")

# ------------------------------------------------------------------ comparison chart
st.markdown("### Performance comparison")
names = universe.set_index("ticker")["name"].to_dict()
c1, c2 = st.columns([2.4, 1])
with c1:
    default = [t for t in ["2330.TW", "RELIANCE.NS", "ITUB4.SA", "NPN.JO"] if t in tickers][:4] or tickers[:3]
    chosen = st.multiselect("Companies (max 6)", tickers, default=default, format_func=names.get, max_selections=6)
with c2:
    start_year = st.select_slider("From", options=list(range(config.START_YEAR, pd.Timestamp.today().year + 1)),
                                  value=pd.Timestamp.today().year - 5)
if chosen:
    rebased = analytics.rebase(series[chosen], pd.Timestamp(f"{start_year}-01-01"))
    colours = dict(zip(chosen, ["#338ced", "#e76624", "#00a888", "#d28e05", "#e24d8b", "#9887ef"]))
    st.plotly_chart(charts.indexed_lines(rebased, names, colours,
                                         f"Total return since {start_year}, {basis} (rebased to 100)"),
                    use_container_width=True)

# ------------------------------------------------------------------ single company
st.markdown("### Company detail")
pick = st.selectbox("Company", tickers, format_func=lambda t: f"{names[t]} ({t})")
info = universe.set_index("ticker").loc[pick]
px = close[pick].dropna()
s_local = adj[pick].dropna()
ui.kpi_row([
    {"label": "Market / sector", "value": info["country"], "sub": info["sector"]},
    {"label": "Last close", "value": f"{px.iloc[-1]:,.2f}", "sub": f"{info['currency']} · {px.index[-1].date()}"},
    {"label": "Market cap", "value": ui.big_number(info["market_cap_usd"], "US$"),
     "sub": ui.big_number(info["market_cap"], info["currency"] + " ") if pd.notna(info["market_cap"]) else "unavailable"},
    {"label": "1Y total return (local)", "value": ui.pct(analytics.period_return(s_local, s_local.index[-1] - pd.DateOffset(years=1))),
     "tone": ui.tone(analytics.period_return(s_local, s_local.index[-1] - pd.DateOffset(years=1)))},
    {"label": "Volatility 1Y", "value": ui.pct(analytics.annualised_volatility(s_local), signed=False)},
])
fig = go.Figure(go.Scatter(x=px.index, y=px, mode="lines", line=dict(color=charts.ACCENT, width=1.6),
                           name="Close", hovertemplate="%{y:,.2f} " + info["currency"]))
fig.update_layout(title=f"{names[pick]}: closing price ({info['currency']}, not dividend-adjusted)", height=360,
                  yaxis_title=info["currency"], showlegend=False)
st.plotly_chart(fig, use_container_width=True)
if pick == "SEPL.L":
    ui.flag("Nigerian Exchange (NGX) listings are not available from free data sources. Seplat Energy is a Nigerian "
            "producer dual-listed in Lagos and London; its London line, quoted in sterling, is shown.")
if info["currency"] != config.COUNTRY_CURRENCY[info["iso3"]]:
    ui.note(f"Trades in {info['currency']}, not the domestic currency ({config.COUNTRY_CURRENCY[info['iso3']]}). "
            "Currency-adjusted returns use the trading currency.")
ui.source_line(["Yahoo Finance"], ["prices"])
