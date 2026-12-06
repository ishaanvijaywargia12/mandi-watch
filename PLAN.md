# Mandi Watch — plan

Data-engineering and statistics project on Indian mandi (wholesale market) crop prices.
It extends the earlier crop-recommendation project from "what to grow" to "what it sells for".

Ground rules: zero spend (local or free tier only), no fabricated or unmeasured numbers,
negative or inconclusive results get reported as they are, and nothing is pushed or deployed
without the owner's go-ahead.

## Milestones

| # | Milestone | Done when |
|---|-----------|-----------|
| M0 | Plan, scaffold, pre-registration | `PLAN.md`, `docs/PREREGISTRATION.md` committed **before any price data is downloaded** |
| M1 | Ingestion + data quality | API client with retries, raw landing zone, DQ checks (missing markets, impossible prices, duplicate days, market-name normalisation), Airflow DAGs (daily prices, weather), PySpark historical load to Parquet; unit tests |
| M2 | Warehouse | dbt project on DuckDB: staging → star schema (`fct_daily_price`, `dim_crop`, `dim_market`, `dim_state`, `dim_date`, plus `fct_daily_rainfall`); dbt tests; `dbt docs generate` |
| M3 | Forecasting | Onion and tomato, weekly, 1–4 weeks ahead: seasonal-naive vs ETS/SARIMA vs gradient boosting. Rolling-origin evaluation on unseen dates; MAE / MAPE / MASE and spike hit-rate |
| M4 | Causal + statistics | Difference-in-differences on export-restriction events exactly as pre-registered: CIs, MDE from placebo-based power analysis, Holm correction across the family; rainfall → price lagged regression / Granger test |
| M5 | BI + alerts | Tableau Public extract (CSV) + step-by-step workbook guide; plain-Hindi spike alert text generated from forecasts |
| M6 | Docs | README (architecture, measured results, limitations), `RESUME_NOTES.md` (only claims backed by numbers in `results/`), one design note per component in `docs/` |
| M7 (optional) | Databricks Free Edition | Run the dbt models once there, only if it needs no payment; the owner creates the account |

Each milestone ends with tests passing and a local git commit.

## Architecture (target)

```
data.gov.in Open Data API ──► Airflow DAG `mandi_daily` ──► data/raw/prices/date=YYYY-MM-DD/*.json
   (AGMARKNET daily prices)           │  DQ checks → data/dq/<date>.json (fails the run on hard errors)
                                      ▼
historical backfill (API, paged) ─► PySpark `spark/historical_load.py` ─► data/lake/prices/ (Parquet, partitioned by year)
weather API ──► Airflow DAG `weather_daily` ──► data/lake/rainfall/
                                      ▼
                         dbt (DuckDB, `warehouse/mandi.duckdb`)
            staging → fct_daily_price, fct_daily_rainfall, dim_crop/market/state/date
                                      ▼
      forecasting/ (M3)      analysis/ (M4: DiD, power, Granger)      bi/ (M5: Tableau extract, Hindi alerts)
```

## Data sources and licences

| Source | Use | Licence / terms | Access notes |
|--------|-----|-----------------|--------------|
| data.gov.in — "Current Daily Price of Various Commodities from Various Markets (Mandi)" (resource `9ef84268-d588-465a-a308-a864a43d0070`, AGMARKNET) | daily DAG | Government Open Data License – India (GODL), attribution required | Needs a personal API key (owner registers; key lives in `.env`, never committed). `api.data.gov.in/robots.txt` is 404 (no restrictions); the `www.data.gov.in` website disallows crawling, so we use only the documented API, never the website. |
| data.gov.in — "Variety-wise Daily Market Prices Data of Commodity" (resource `35985678-0d79-46b4-9ed6-6f13308a1d24`, AGMARKNET) | historical backfill | GODL-India | Same key; paged requests with a polite delay. |
| Rainfall: IMD district rainfall on data.gov.in if a daily series is available there (GODL); otherwise Open-Meteo historical archive (ERA5 reanalysis) | weather DAG, rainfall analysis | GODL / Open-Meteo data CC BY 4.0, free non-commercial API | Open-Meteo's API host has `robots.txt: Disallow: /`, which is aimed at crawlers; its terms explicitly offer the API for scripted non-commercial use (<10k calls/day). We would make a few dozen documented API calls, not crawl. Decision recorded in `docs/design/weather.md` once chosen. |

Fixtures in `tests/fixtures/` are hand-written in the API's documented shape. They are labelled synthetic and are never used for any reported number.

### Third-party code (all installed from PyPI, nothing vendored)

| Package | Licence |
|---------|---------|
| apache-airflow | Apache-2.0 |
| pyspark | Apache-2.0 |
| dbt-core, dbt-duckdb | Apache-2.0 |
| duckdb | MIT |
| pandas, statsmodels, scikit-learn, matplotlib | BSD-3-Clause (matplotlib: PSF-style) |
| requests, python-dotenv, pytest | Apache-2.0 / BSD-3 / MIT |

## Environment

- `.venv` (Python 3.11 via uv): Spark, dbt, analysis, tests.
- `.venv-airflow` (Python 3.11): Airflow only, kept apart so its version pins don't fight dbt's.
- Java: local Temurin JDK for Spark.
- Everything runs on a laptop. Nothing paid.

## Open decisions / needs from the owner

1. **data.gov.in API key**: register at data.gov.in (the owner accepts the terms themselves), then add `DATA_GOV_IN_API_KEY=...` to `.env`.
2. Tableau Public publishing needs the owner's Tableau account; we prepare the extract and the steps.
3. Databricks Free Edition (optional): the owner creates the account.
