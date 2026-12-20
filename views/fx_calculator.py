"""FX Returns Calculator: what a UK investor actually earns once currency moves are included."""

import pandas as pd
import streamlit as st

from src import analytics, charts, config, ui

ui.page_header(
    "Currency-adjusted returns",
    "FX returns calculator",
    "An investment can do well in its home market yet lose money for a UK investor if the local currency falls "
    "against sterling. Enter an amount and a period to see the local return, the currency effect and what you "
    "would have ended up with in pounds.",
)

securities = ui.load_securities()
adj = ui.load_prices_wide("adj_close")
fx_wide = ui.load_fx_wide()

# ------------------------------------------------------------------ inputs
i1, i2, i3 = st.columns([1, 1.1, 2])
with i1:
    amount = st.number_input("Initial investment (£)", min_value=100.0, max_value=100_000_000.0,
                             value=10_000.0, step=1_000.0, format="%.0f")
with i2:
    kind = st.radio("Invest in", ["Company", "Market index", "Currency only"], horizontal=False,
                    help="Currency only: hold local currency cash (no interest) to isolate the pure FX effect.")
with i3:
    if kind == "Company":
        eq = securities[securities["security_type"] == "equity"]
        ticker = st.selectbox("Company", eq["ticker"],
                              format_func=lambda t: f"{eq.set_index('ticker').at[t, 'name']}  ·  {eq.set_index('ticker').at[t, 'country']}",
                              index=list(eq["ticker"]).index("COMI.CA") if "COMI.CA" in list(eq["ticker"]) else 0)
    elif kind == "Market index":
        ix = securities[securities["security_type"] == "index"]
        ticker = st.selectbox("Market", ix["ticker"],
                              format_func=lambda t: f"{ix.set_index('ticker').at[t, 'country']}  ·  {ix.set_index('ticker').at[t, 'name']}",
                              index=list(ix["ticker"]).index("XU100.IS") if "XU100.IS" in list(ix["ticker"]) else 0)
        ui.note("Nigeria (NGX All-Share) and Egypt (EGX 30) have no index history from free sources: "
                "use a company or 'Currency only' for these markets.")
    else:
        ticker = None
        ccy_choice = st.selectbox("Currency", [c for c in config.CURRENCIES if c != "USD"] + ["USD"],
                                  format_func=lambda c: f"{c}  ·  " + next((n for i, n in config.COUNTRY_NAMES.items()
                                                                           if config.COUNTRY_CURRENCY[i] == c), "Hong Kong" if c == "HKD" else "United States"))

# Resolve the price series and the currency it trades in
if ticker:
    row = securities.set_index("ticker").loc[ticker]
    currency, asset_name = row["currency"], row["name"]
    prices = adj[ticker].dropna()
else:
    currency, asset_name = ccy_choice, f"{ccy_choice} cash"
    prices = pd.Series(1.0, index=fx_wide[ccy_choice].dropna().index)   # constant local value: pure FX effect

fx = None if currency == "GBP" else fx_wide[currency]
first_date = max(prices.index.min(), fx.dropna().index.min() if fx is not None else prices.index.min())
last_date = prices.index.max()

p1, p2, p3 = st.columns([1.6, 1, 1])
with p1:
    preset = st.radio("Period", ["1Y", "3Y", "5Y", "Since 2015", "Custom"], index=2, horizontal=True)
offsets = {"1Y": 1, "3Y": 3, "5Y": 5}
default_start = (last_date - pd.DateOffset(years=offsets[preset])) if preset in offsets else first_date
default_start = max(default_start, first_date)
with p2:
    start = st.date_input("Start", value=default_start.date(), min_value=first_date.date(),
                          max_value=last_date.date(), disabled=preset != "Custom")
with p3:
    end = st.date_input("End", value=last_date.date(), min_value=first_date.date(),
                        max_value=last_date.date(), disabled=preset != "Custom")
if preset != "Custom":
    start, end = default_start.date(), last_date.date()
if start >= end:
    st.error("The start date must be before the end date.")
    st.stop()

try:
    res = analytics.currency_adjusted_return(prices, fx, pd.Timestamp(start), pd.Timestamp(end), amount)
except ValueError as e:
    st.error(str(e))
    st.stop()

# ------------------------------------------------------------------ results
years = (res.end_date - res.start_date).days / 365.25
st.markdown(f"### Result · {asset_name} · {res.start_date:%d %b %Y} → {res.end_date:%d %b %Y} ({years:.1f} years)")
ui.kpi_row([
    {"label": f"Local return ({currency})", "value": ui.pct(res.local_return), "tone": ui.tone(res.local_return),
     "sub": f"{ui.pct(res.local_cagr)} a year"},
    {"label": "Currency effect vs £", "value": ui.pct(res.fx_return), "tone": ui.tone(res.fx_return),
     "sub": f"{res.fx_start:,.2f} → {res.fx_end:,.2f} {currency} per £" if currency != "GBP" else "trades in GBP"},
    {"label": "GBP-adjusted return", "value": ui.pct(res.gbp_return), "tone": ui.tone(res.gbp_return),
     "sub": f"{ui.pct(res.gbp_cagr)} a year"},
    {"label": "Profit / loss", "value": charts.money(res.profit_gbp), "tone": ui.tone(res.profit_gbp),
     "sub": f"on £{amount:,.0f} invested"},
    {"label": "Final value", "value": f"£{res.final_value_gbp:,.0f}",
     "sub": f"vs £{amount * (1 + res.local_return):,.0f} with no currency move"},
])

# Plain-English narrative
gap = res.gbp_return - res.local_return
if currency == "GBP":
    story = f"{asset_name} trades in sterling, so there is no currency effect for a UK investor."
else:
    direction = "fell" if res.fx_return < 0 else "rose"
    story = (f"In {currency} terms the investment returned <b>{ui.pct(res.local_return)}</b>. Over the same period the "
             f"{currency} {direction} <b>{abs(res.fx_return) * 100:.1f}%</b> against sterling "
             f"(from {res.fx_start:,.2f} to {res.fx_end:,.2f} per £). Compounding the two, "
             f"(1 {ui.signed(res.local_return)}) × (1 {ui.signed(res.fx_return)}) − 1 = <b>{ui.pct(res.gbp_return)}</b> for a UK investor, "
             f"{abs(gap) * 100:.1f} percentage points {'below' if gap < 0 else 'above'} the local-currency result.")
    if res.local_return > 0 > res.gbp_return:
        story += " <b>A positive local return became a loss in sterling.</b>"
st.markdown(f'<div class="note" style="font-size:0.9rem;color:#C9C7C0;">{story}</div>', unsafe_allow_html=True)

c1, c2 = st.columns([2, 1])
with c1:
    st.plotly_chart(charts.fx_calculator_chart(res.path, currency), use_container_width=True)
with c2:
    st.plotly_chart(charts.decomposition_chart(res), use_container_width=True, config={"displayModeBar": False})
ui.note("Dotted line = amount invested. Shaded gap = the cumulative currency effect. 'Local currency' shows the £ amount grown at the local return, "
        "i.e. what the investor would have if the exchange rate had not moved. Company returns include reinvested "
        "dividends (gross, before withholding tax); index returns are price-only. No dealing costs or FX spreads.")

# ------------------------------------------------------------------ same period, every market
st.markdown("### Same period, every market")
rows = []
for _, s in securities[securities["security_type"] == "index"].iterrows():
    try:
        r = analytics.currency_adjusted_return(adj[s["ticker"]], fx_wide[s["currency"]], res.start_date, res.end_date, amount)
        rows.append({"Market": s["country"], "Index": s["name"], "Ccy": s["currency"], "Local %": r.local_return * 100,
                     "FX vs £ %": r.fx_return * 100, "GBP %": r.gbp_return * 100, "Final value £": r.final_value_gbp})
    except (ValueError, KeyError):
        continue
for iso3, ccy in [("NGA", "NGN"), ("EGY", "EGP")]:
    r = analytics.currency_adjusted_return(pd.Series(1.0, index=fx_wide[ccy].dropna().index), fx_wide[ccy],
                                           res.start_date, res.end_date, amount)
    rows.append({"Market": config.COUNTRY_NAMES[iso3], "Index": "n/a: currency only", "Ccy": ccy, "Local %": None,
                 "FX vs £ %": r.fx_return * 100, "GBP %": None, "Final value £": None})
comp = pd.DataFrame(rows).sort_values("GBP %", ascending=False, na_position="last")
st.dataframe(ui.styled(comp, {"Local %": "{:+.1f}", "FX vs £ %": "{:+.1f}", "GBP %": "{:+.1f}",
                              "Final value £": "£{:,.0f}"}),
             hide_index=True, use_container_width=True)
ui.note("Benchmark price indices over the dates above. For Nigeria and Egypt only the currency move is shown, "
        "as no index history is available.")

with st.expander("Daily values (download)"):
    out = res.path.rename(columns={"Local currency": "value_if_no_fx_move_gbp", "GBP-adjusted": "value_gbp",
                                   "fx_per_gbp": f"{currency}_per_gbp"})
    st.dataframe(out, use_container_width=True, height=260)
    st.download_button("Download (CSV)", out.to_csv().encode(), f"fx_calculator_{ticker or currency}.csv", "text/csv",
                       icon=":material/download:")

with st.expander("Methodology: how the calculation works"):
    st.markdown("A UK investor converts pounds into the local currency, buys the asset, then sells it and converts back. "
                "With **P** the price (local currency) and **S** the exchange rate (local currency per £1):")
    st.latex(r"R_{local} = \frac{P_1}{P_0} - 1 \qquad R_{FX} = \frac{S_0}{S_1} - 1")
    st.latex(r"1 + R_{GBP} = (1 + R_{local}) \times (1 + R_{FX})")
    st.markdown("The two returns are **multiplied, not added**. A 50% local gain and a 40% currency fall give "
                "1.5 × 0.6 − 1 = **−10%**, not +10%. The difference is the interaction term "
                f"R<sub>local</sub> × R<sub>FX</sub> (here {res.interaction * 100:+.1f} pp).", unsafe_allow_html=True)
    st.latex(r"\text{Annualised (CAGR)} = (1 + R)^{365.25/\text{days}} - 1")
    st.markdown("When a market is closed but FX trades (or the reverse), the most recent earlier FX rate is used.")

ui.source_line(["Yahoo Finance"], ["prices", "fx"])
