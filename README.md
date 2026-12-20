# EM Intelligence

**An emerging markets research database and dashboard, built with Python, SQLite, pandas, Plotly and Streamlit.**

Emerging market data is scattered across the World Bank, the IMF, central banks and market data providers, each
with its own format, frequency and gaps. EM Intelligence collects it automatically, cleans and validates it, stores
it in one SQLite database and presents it in an interactive research dashboard covering ten markets:

Nigeria · South Africa · Egypt · India · China · Taiwan · Indonesia · Brazil · Mexico · Turkey

**Live app:** [em-intelligence.streamlit.app](https://em-intelligence-pjadfozcuvbagp4uihqgbs.streamlit.app/)

![FX returns calculator](docs/images/fx_calculator.png)

| Equity Analysis | Macroeconomic Data |
|---|---|
| ![Equity analysis](docs/images/equities.png) | ![Macro data](docs/images/macro.png) |

---

## What it does

| Section | Contents |
|---|---|
| **Dashboard** | World map shaded by any key metric; headline KPIs; market comparison table (growth, inflation, policy rate, debt, reserves, currency and equity performance); currency performance against sterling |
| **Macroeconomic Data** | GDP growth, CPI inflation, policy rates, lending rates, government debt/GDP, FX reserves and daily exchange rates from 2015. Compare up to six countries, filter by date, download CSV |
| **Equity Analysis** | 20 listed companies and 8 benchmark indices: prices, total returns, market cap, sector, trading currency, volatility, drawdown. Rank by 1M–5Y returns in local currency **or in GBP** |
| **FX Returns Calculator** | The core feature. Enter a £ amount, a company, index or currency, and a period, and see the local return, the currency effect, the GBP-adjusted return, profit/loss and final value, with a chart and a waterfall decomposition |
| **Methodology** | Sources, formulas, known data gaps, validation results and the refresh log |

### Why the FX calculator matters

A UK investor in an emerging market earns two returns: the asset's return in local currency, and the change in that
currency against sterling. They **compound**:

```
1 + R_GBP = (1 + R_local) × (S_start / S_end)        S = local currency per £1
```

Example from the data at the time of writing (Dec 2021 to Dec 2026): Commercial International Bank (Egypt) returned **+322% in Egyptian
pounds**, but the EGP lost **70%** against sterling over the same period, so a UK investor made **+28%**:
£10,000 became £12,768, not £42,160.

---

## Data sources

All sources are free and public. No figures are typed in by hand or estimated by the app.

| Data | Source | Notes |
|---|---|---|
| GDP growth, CPI inflation | World Bank WDI API | IMF WEO used for Taiwan (not covered by the World Bank) |
| Government gross debt, % GDP | IMF World Economic Outlook (DataMapper API) | Projections excluded |
| Policy rates (monthly) | BIS central bank policy rates (WS_CBPOL) | Not published for Nigeria, Egypt, Taiwan |
| Lending rates, FX reserves | World Bank WDI API | |
| Daily FX, share prices, indices, market cap | Yahoo Finance (yfinance) | Validated, cross-checked against FRED |
| FX cross-check | FRED (Federal Reserve H.10 rates) | Optional; skipped if unreachable |

### Data limitations, stated plainly

- **Taiwan** is not a World Bank member economy: GDP and inflation come from the IMF; FX reserves are shown as unavailable.
- **Policy rates** for Nigeria, Egypt and Taiwan are not in the BIS dataset. They are flagged, and the World Bank
  lending rate is offered as an alternative where published.
- **Nigerian Exchange (NGX)** stocks and the **NGX/EGX 30 indices** have no history on free APIs. Seplat Energy's London
  line represents Nigeria, and the calculator offers a *currency only* option for NGN and EGP.
- **Yahoo Finance** is not an official source. It is the only free source of daily prices for all ten markets, which is why the
  pipeline validates it (see below).
- The most recent year of annual macro data can be a provisional estimate.

Missing data is always shown as missing (—), with a note explaining why.

---

## How it works

```
 World Bank ─┐
 IMF WEO ────┤                ┌─────────────┐     ┌──────────┐     ┌────────────┐
 BIS ────────┼─► collectors ─►│  cleaning   │────►│  SQLite  │────►│ Streamlit  │
 Yahoo ──────┤   (fetch)      │ (validate)  │     │ database │     │ dashboard  │
 FRED ───────┘                └─────────────┘     └──────────┘     └────────────┘
                     ▲                                                  │
                     └──── "Refresh data" button / weekly GitHub Action ┘
```

### Validation and cleaning

1. Non-numeric, empty and duplicate values are removed.
2. Plausibility ranges reject impossible values (e.g. GDP growth outside ±30%).
3. A **bad-tick filter** removes short-lived spikes: values more than 25% (FX) or 50% (equities) away from the median of the
   surrounding 21 days. This catches Yahoo's decimal errors (e.g. IDR 20,000 → 2,011 → 20,018 in March 2021) while
   keeping genuine devaluations, which are permanent steps rather than spikes.
4. Stale price series and countries with no data are flagged.
5. Yahoo FX rates are cross-checked against Federal Reserve rates on FRED.

Every issue is stored in the `data_quality` table and shown on the Methodology page.

### Project structure

```
em-intelligence/
├── app.py                    # entry point: page setup, sidebar, navigation, refresh button
├── views/                    # one file per page
│   ├── dashboard.py
│   ├── macro.py
│   ├── equities.py
│   ├── fx_calculator.py
│   └── methodology.py
├── src/
│   ├── config.py             # countries, indicators, companies, sources: edit this to extend
│   ├── database.py           # all reading/writing of the SQLite database
│   ├── collectors/           # one module per data source
│   │   ├── worldbank.py
│   │   ├── imf.py
│   │   ├── bis.py
│   │   ├── yahoo.py
│   │   └── fred.py
│   ├── cleaning.py           # validation and standardisation rules
│   ├── pipeline.py           # collect → clean → store; also runnable from the command line
│   ├── analytics.py          # returns, volatility, drawdown, currency-adjusted returns
│   ├── charts.py             # every Plotly chart, in one house style
│   └── ui.py                 # CSS, page headers, KPI tiles, cached data loaders
├── sql/schema.sql            # database schema
├── data/em_intelligence.db   # the database (committed, so the app starts instantly)
├── tests/test_analytics.py   # tests for the financial maths
├── docs/CODE_GUIDE.md        # plain-English guide to the code, for maintenance and interviews
├── .github/workflows/refresh-data.yml   # weekly automatic data refresh
├── .streamlit/config.toml    # dark theme
└── requirements.txt
```

### Database schema

| Table | One row per | Key columns |
|---|---|---|
| `countries` | market | iso3, name, currency, classification |
| `indicators` | macro indicator | code, name, unit, frequency |
| `securities` | company or index | ticker, name, iso3, sector, type, currency |
| `macro_data` | country × indicator × date | value, **source**, source_code |
| `fx_rates` | currency × day | per_gbp (local currency per £1), source |
| `prices` | security × day | close, adj_close, volume |
| `market_caps` | company | market_cap, market_cap_usd, as_of |
| `refresh_log` | refresh step | run_at, dataset, status, rows, message |
| `data_quality` | issue found | dataset, item, issue |

---

## Run it locally

Requires Python 3.10 or later.

```bash
git clone https://github.com/aishaolawumi-a0/em-intelligence.git
```

```bash
cd em-intelligence
```

```bash
python -m venv .venv
```

```bash
source .venv/bin/activate        # Windows: .venv\Scripts\activate
```

```bash
pip install -r requirements.txt
```

```bash
streamlit run app.py
```

The app opens at http://localhost:8501. The repository includes a populated database. To rebuild it from the sources:

```bash
python -m src.pipeline
```

Run the tests:

```bash
pip install pytest && python -m pytest
```

**Optional:** FRED sometimes refuses its public download link from cloud servers. A free API key from
https://fred.stlouisfed.org/docs/api/api_key.html, set as the environment variable `FRED_API_KEY`, makes the FX
cross-check use the official API instead.

---

## Deploy publicly on Streamlit Community Cloud (free)

1. **Put the project on GitHub.** Create a public repository (e.g. `em-intelligence`) and push this folder to it.
2. Go to **https://share.streamlit.io** and sign in with your GitHub account.
3. Click **Create app** → **Deploy a public app from GitHub**.
4. Fill in:
   - **Repository:** `aishaolawumi-a0/em-intelligence`
   - **Branch:** `main`
   - **Main file path:** `app.py`
   - **App URL:** choose something memorable, e.g. `em-intelligence`
5. Under **Advanced settings**, choose Python 3.12. Optionally add `FRED_API_KEY = "your-key"` under *Secrets*.
6. Click **Deploy**. The first build takes 2–3 minutes. Your link will look like
   `https://em-intelligence.streamlit.app`. Add it to the top of this README and your CV.

**Keeping the data fresh:** the included GitHub Action (`.github/workflows/refresh-data.yml`) re-runs the pipeline every
Monday and commits the updated database. Streamlit Cloud picks up the change automatically. To enable it, open the repository's
**Settings → Actions → General → Workflow permissions** and select **Read and write permissions**. You can
also run it on demand from the **Actions** tab. The in-app **Refresh data** button updates the running app immediately.

> Free Streamlit apps go to sleep after several days without visitors; the first visitor then waits about 30 seconds while it wakes.

---

## Extending it

- **Add a company:** add a line to `SECURITIES` in `src/config.py` (Yahoo ticker, name, country, sector), then refresh.
- **Add an indicator:** add an entry to `INDICATORS` in `src/config.py` with its World Bank or IMF code and a plausibility
  range in `src/cleaning.py`, then refresh.
- **Add a country:** add a line to `COUNTRIES` and its currency to `CURRENCIES` in `src/config.py`.

---

*Built as an independent portfolio project. Data is provided for research and educational purposes only and is not investment advice.*
