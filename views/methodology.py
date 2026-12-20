"""Methodology: sources, definitions, calculations, data quality and refresh log."""

import pandas as pd
import streamlit as st

from src import config, database, ui

ui.page_header(
    "Methodology",
    "Sources, definitions and data quality",
    "How every figure in EM Intelligence is collected, checked and calculated, and where data is missing.",
)

tab_src, tab_calc, tab_cov, tab_qual, tab_log = st.tabs(
    ["Data sources", "Calculations", "Data coverage", "Validation checks", "Refresh log"])

with tab_src:
    st.markdown("### Sources")
    st.dataframe(pd.DataFrame([{"Source": k, "Used for": v["description"], "Link": v["url"]}
                               for k, v in config.SOURCES.items()]),
                 hide_index=True, use_container_width=True,
                 column_config={"Link": st.column_config.LinkColumn()})

    st.markdown("### Indicators")
    st.dataframe(pd.DataFrame([{
        "Indicator": spec["name"], "Unit": spec["unit"], "Frequency": spec["frequency"],
        "Sources (in order of preference)": " → ".join(f"{s} [{c}]" for s, c in spec["sources"]),
    } for spec in config.INDICATORS.values()] + [{
        "Indicator": "Exchange rates", "Unit": "local currency per £1", "Frequency": "Daily",
        "Sources (in order of preference)": "Yahoo Finance [GBPxxx=X], cross-checked against FRED H.10 [DEXxxUS]",
    }, {
        "Indicator": "Share prices and index levels", "Unit": "trading currency", "Frequency": "Daily",
        "Sources (in order of preference)": "Yahoo Finance (close and dividend-adjusted close)",
    }]), hide_index=True, use_container_width=True)

    st.markdown("### Tracked securities")
    sec = database.get_securities()[["name", "ticker", "country", "sector", "security_type", "currency", "exchange"]]
    st.dataframe(sec, hide_index=True, use_container_width=True)

with tab_calc:
    st.markdown("### Returns")
    st.markdown("- **Simple return** between two dates: the last available price on or before each date.")
    st.latex(r"R = \frac{P_{end}}{P_{start}} - 1")
    st.markdown("- **Total return** uses Yahoo's *adjusted close*, which is adjusted for splits and assumes dividends "
                "are reinvested (gross of withholding tax). Benchmark indices are price indices (no dividends).\n"
                "- **Annualised return (CAGR)** is used for periods over one year:")
    st.latex(r"CAGR = (1 + R)^{365.25 / days} - 1")
    st.markdown("### Volatility and drawdown")
    st.latex(r"\sigma_{annual} = \text{stdev}\left(\ln\frac{P_t}{P_{t-1}}\right) \times \sqrt{252}")
    st.markdown("Measured on the last 252 daily observations. **Maximum drawdown** is the largest fall from a running "
                "peak over five years: min(P<sub>t</sub> / max(P<sub>≤t</sub>) − 1).", unsafe_allow_html=True)
    st.markdown("### Currency-adjusted returns")
    st.markdown("Exchange rates are stored as **S = units of local currency per £1**. For a UK investor:")
    st.latex(r"1 + R_{GBP} = (1 + R_{local}) \times \frac{S_0}{S_1}")
    st.markdown("Equivalently, each price is translated into sterling (P / S) and the return is computed on that series. "
                "Returns compound: they are multiplied, never added. Where the stock exchange and the FX market have "
                "different holidays, the latest earlier FX rate is used (forward fill). Hong Kong-listed Chinese shares "
                "use HKD, and Seplat's London line is already in GBP (no FX effect).")
    st.markdown("### Market capitalisation")
    st.markdown("Shares outstanding (Yahoo Finance) × latest close, converted to US$ through the GBP cross rates. "
                "It is a current snapshot, not a historical series.")

with tab_cov:
    st.markdown("### Known gaps and the alternatives used")
    st.markdown("""
| Gap | Reason | What the platform does |
|---|---|---|
| Taiwan: World Bank data | Taiwan is not a World Bank member economy | GDP growth and inflation come from the IMF WEO. FX reserves are shown as unavailable. |
| Policy rates: Nigeria, Egypt, Taiwan | Not in the BIS central bank policy rate dataset | Flagged as unavailable. The World Bank commercial lending rate is offered as an alternative where published (Nigeria, Egypt). |
| Nigerian equities (NGX) | Yahoo Finance and other free APIs do not carry NGX price history | Seplat Energy's London line is used as the Nigerian company; the calculator offers a *currency only* NGN option. |
| Egypt and Nigeria equity indices | EGX 30 and NGX All-Share have no history on Yahoo Finance | Excluded from index comparisons; the currency effect is still shown. |
| Government debt | World Bank coverage of central government debt is sparse | IMF WEO general government gross debt is used for all ten markets. |
| IMF estimates | WEO series contain projections | Only years before the current year are kept; the latest year may still be an IMF estimate. |
| FRED cross-check | FRED can refuse requests from some cloud servers | The check is skipped and logged; set a free `FRED_API_KEY` to use the official API instead. |
""")
    st.markdown("### Latest observation by country and indicator")
    cov = database.query("""SELECT c.name AS country, i.name AS indicator, MAX(m.date) AS latest, COUNT(*) AS obs
                            FROM countries c CROSS JOIN indicators i
                            LEFT JOIN macro_data m ON m.iso3 = c.iso3 AND m.indicator = i.code
                            GROUP BY c.name, i.name""")
    cov["latest"] = cov["latest"].str[:7].fillna("— unavailable")
    st.dataframe(cov.pivot(index="country", columns="indicator", values="latest"), use_container_width=True)

with tab_qual:
    st.markdown("### Validation rules")
    st.markdown("""
1. **Type and completeness**: non-numeric and empty values are dropped; one value per country, indicator and date.
2. **Plausibility ranges**: e.g. GDP growth between −30% and +30%, inflation between −10% and 200%. Values outside are excluded and listed below.
3. **Bad-tick filter**: a value more than 15% (FX) or 50% (equities) away from the median of the surrounding 21 trading days is removed (25% for FX was tested to keep genuine episodes such as the Turkish lira crises of August 2018 and December 2021). Yahoo FX history contains decimal-place errors (e.g. IDR 20,000 → 2,011 → 20,018 for three days in March 2021). A genuine devaluation is a permanent step, so the median moves with it and the move is kept. Smaller errors can remain: e.g. Yahoo's NGN rate sits ~16% too low for one week in June 2019.
4. **Staleness**: securities with no price for more than 10 days are flagged.
5. **Cross-source check**: Yahoo FX rates are compared with the Federal Reserve's H.10 rates on FRED (median absolute difference).
6. **Coverage**: every country with no data for an indicator is listed.
""")
    st.markdown("### Issues found at the last refresh")
    q = ui.load_quality()
    if q.empty:
        st.success("No issues recorded.")
    else:
        st.dataframe(q, hide_index=True, use_container_width=True, height=420)

with tab_log:
    st.markdown("### Refresh log")
    st.dataframe(database.get_refresh_log(100), hide_index=True, use_container_width=True, height=480)
    st.caption(f"Database file: data/{config.DB_PATH.name}. All timestamps are UTC.")
