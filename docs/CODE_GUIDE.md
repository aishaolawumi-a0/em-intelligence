# How EM Intelligence works: a plain-English guide

This guide explains the code so that you can maintain it yourself and talk about it confidently in interviews.
Read it with the code open beside you.

---

## 1. The big picture

The project has two halves:

1. **A data pipeline** (`src/pipeline.py`), which downloads data, checks it and saves it to a database.
2. **A dashboard** (`app.py` + `views/`), which reads from the database and draws charts and tables.

They only meet at the database. The dashboard never calls an external website itself, except when you press
**Refresh data**, which simply runs the pipeline. This separation is the single most important design decision:

- the app is fast, because reading a local SQLite file takes milliseconds while calling five websites takes a minute;
- the app still works if a website is down;
- every number shown can be traced to a stored row with its source.

---

## 2. Following one number from the internet to the screen

Take **Brazil's 2024 GDP growth**.

1. **Configuration.** `src/config.py` says the indicator `gdp_growth` comes first from the World Bank (code
   `NY.GDP.MKTP.KD.ZG`) and second from the IMF (`NGDP_RPCH`).
2. **Collection.** `pipeline.refresh_indicator("gdp_growth")` calls `worldbank.fetch_indicator(...)`, which sends one
   web request: `https://api.worldbank.org/v2/country/NGA;ZAF;...;TUR/indicator/NY.GDP.MKTP.KD.ZG?format=json`.
   The World Bank replies with JSON, a list of records. The collector turns them into a pandas DataFrame with
   columns `iso3, date, value, source, source_code`.
3. **Fallback.** Taiwan is missing (the World Bank does not cover it), so the pipeline asks the IMF for the missing
   countries only.
4. **Cleaning.** `cleaning.clean_macro()` removes blanks and duplicates, rejects impossible values, and records any
   country with no data in a list of issues.
5. **Storage.** `database.upsert("macro_data", df)` writes the rows with `INSERT OR REPLACE`. Because the table's primary
   key is `(iso3, indicator, date)`, running the refresh twice never creates duplicates.
6. **Display.** On the Macro page, `ui.load_macro("gdp_growth")` runs a SQL query, returns a DataFrame and caches it.
   `charts.line_by_country()` turns that DataFrame into a Plotly chart, and Streamlit puts it on the page.

Every dataset follows this same path: **config → collector → cleaning → database → loader → chart**.

---

## 3. File by file

### `src/config.py`: what to collect
A plain list of countries, indicators, tickers and sources. No logic. To extend the project you mostly edit this
file. Keeping it separate means you never have to search through code to change a ticker.

### `sql/schema.sql` + `src/database.py`: storage
- **Reference tables** (`countries`, `indicators`, `securities`) describe *what* exists.
- **Fact tables** (`macro_data`, `fx_rates`, `prices`) hold the time series, in *long* format: one row per
  country/indicator/date rather than one column per country. Long format suits databases because adding a country
  adds rows, never columns.
- **Housekeeping tables** (`refresh_log`, `data_quality`) record what happened at each refresh.

`database.py` contains every SQL statement, so the rest of the code only sees DataFrames.

*Why SQLite?* It is a database stored in a single file, needs no server, is built into Python and handles millions of rows.
For a single-user research tool it is the right size; at a firm the same schema would move to PostgreSQL or a warehouse.

### `src/collectors/`: one file per source
Each collector does one job: fetch and reshape. Points worth knowing:
- **World Bank:** a successful reply is `[metadata, records]`; `null` values mean "not published" and are dropped.
- **IMF:** the WEO contains *forecasts*. Only years before the current year are kept, so no projection is presented as data.
- **BIS:** returns CSV. Monthly periods like `2024-10` are converted to the last day of the month.
- **Yahoo (yfinance):** some exchanges quote in minor units (pence `GBp`, South African cents `ZAc`). Prices are divided by 100
  so that everything is in major units, which matters for market cap.
- **FRED:** a second, independent source used only to check Yahoo's FX rates.

### `src/cleaning.py`: trust but verify
The interesting function is `remove_spikes()`. Yahoo's FX history contains errors such as the Indonesian rupiah
reading 2,011 per pound for three days when the true rate was ~20,000 (a slipped decimal place). The function compares
each value with the **median of the surrounding 21 days**: a value more than 25% away is removed.

*Why a median and not an average?* An average is dragged around by the error itself; a median ignores it.
*Why doesn't this delete real devaluations?* A devaluation (Egypt, March 2024) is a *permanent step*, so from the day of the step
most neighbouring values are also high and the median moves with it. A bad tick is a temporary spike that the median ignores.
The 25% threshold was chosen by testing: 15% wrongly removed the Turkish lira's genuine crises of 2018 and 2021.
This is a real trade-off worth mentioning in an interview.

### `src/pipeline.py`: orchestration
`run_refresh()` runs each step inside `_step()`, which catches errors. If the BIS is down, policy rates fail, the
failure is logged, and everything else still updates. Each refresh re-downloads full history rather than just new days,
because providers revise data (dividend adjustments, GDP revisions). With this little data it takes about a minute.

### `src/analytics.py`: the financial maths
Pure functions with no database and no Streamlit, which is why they are easy to test (`tests/test_analytics.py`).

- **Simple return:** `P_end / P_start − 1`.
- **Total return:** uses the *adjusted close*, which treats dividends as reinvested.
- **Annualised return (CAGR):** `(1 + R) ^ (365.25 / days) − 1`. It answers "what constant yearly rate gives the same result?"
- **Volatility:** standard deviation of daily *log* returns × √252. Log returns add up over time, and √252 scales daily to
  annual because variance grows with time (≈252 trading days a year).
- **Max drawdown:** the worst fall from a previous peak, a measure of pain.

**Currency-adjusted return** (`currency_adjusted_return`), step by step for £A:
1. Convert pounds to local currency at rate S₀ (local per £): you have `A × S₀`.
2. Buy units at price P₀: `A × S₀ / P₀` units.
3. Sell at P₁: `A × S₀ × P₁ / P₀` in local currency.
4. Convert back at S₁: `A × S₀ × P₁ / (P₀ × S₁)` pounds.

So `1 + R_GBP = (P₁/P₀) × (S₀/S₁) = (1 + R_local) × (1 + R_FX)`. The returns multiply. Adding them is a common
mistake: +50% locally with a −40% currency move is **−10%**, not +10%. The difference is the cross term
`R_local × R_FX`.

*Practical detail:* stock markets and FX markets have different holidays. When there is a price but no FX quote, the most
recent earlier FX rate is used (`reindex(..., method="ffill")`), never a future one, which would be look-ahead bias.

### `src/charts.py` and `src/ui.py`: presentation
All Plotly styling lives in one template (`pio.templates["em"]`), so every chart matches. Each country has a fixed
colour, so India is always the same blue on every page. `ui.py` holds the CSS and the *cached loaders*:
`@st.cache_data` keeps query results in memory so that clicking a filter does not re-read the database. After a refresh,
`st.cache_data.clear()` throws the cache away.

### `app.py` and `views/`: the pages
Streamlit re-runs the page script from top to bottom every time a user changes a widget. That is why each page reads like
a simple script: read inputs → filter data → draw. `st.navigation` builds the sidebar from the five page files.

---

## 4. Common maintenance tasks

| Task | What to do |
|---|---|
| Update data | Press **Refresh data**, or run `python -m src.pipeline`, or let the weekly GitHub Action do it |
| A ticker stops working | Check it on finance.yahoo.com, update `SECURITIES` in `config.py`, refresh |
| A source changes its format | The refresh log shows `failed` for that dataset; fix the matching file in `src/collectors/` |
| Check the maths after a change | `python -m pytest` |
| Inspect the database directly | Open `data/em_intelligence.db` with *DB Browser for SQLite* (free) or `sqlite3` |

Useful query to try:

```sql
SELECT c.name, m.date, m.value, m.source
FROM macro_data m JOIN countries c USING (iso3)
WHERE m.indicator = 'inflation' AND m.date >= '2022-01-01'
ORDER BY m.value DESC;
```

---

## 5. Questions you may be asked, and short answers

**Why not just use Bloomberg?** A terminal costs roughly $25,000+ a year per seat. The point was to build the pipeline, and to show how
far free sources go and exactly where they fall short.

**How do you know the data is right?** Plausibility ranges, the bad-tick filter, staleness checks, a cross-check of FX
against Federal Reserve data, and every value stored with its source. Issues are shown in the app, not hidden.

**What was the hardest problem?** Data quality in frontier markets. Yahoo's NGN and IDR histories contain decimal errors,
Taiwan is missing from the World Bank, Nigerian stocks are not on free APIs at all, and the bad-tick filter has to tell an
error apart from a real devaluation.

**What would you do next?** Add dividend withholding tax by market, a currency-hedged return option using
forward points, an inflation-adjusted (real) return view, and move from SQLite to PostgreSQL if several users needed to
write at once.

**Why compound rather than add returns?** Because the currency move applies to the *whole* value, including the local
gains. The investor's pounds go through both changes one after the other.
