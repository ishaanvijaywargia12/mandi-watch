# Mandi Watch

A crop-price data platform for Indian wholesale markets (mandis): 15.1M AGMARKNET price records ingested,
cleaned in PySpark, modelled in dbt on DuckDB, scheduled with Airflow, then used for forecasting backtests
and a pre-registered study of export bans whose answer turned out to be "inconclusive".

![Python](https://img.shields.io/badge/python-3.11-blue)
![PySpark](https://img.shields.io/badge/PySpark-4.3-orange)
![dbt](https://img.shields.io/badge/dbt-DuckDB-yellow)
![Airflow](https://img.shields.io/badge/Airflow-3-lightgrey)
[![ci](https://github.com/ishaanvijaywargia12/mandi-watch/actions/workflows/ci.yml/badge.svg)](https://github.com/ishaanvijaywargia12/mandi-watch/actions/workflows/ci.yml)
![tests](https://img.shields.io/badge/pytest-48%20tests-green)

**Try it: https://ishaanvijaywargia12.github.io/mandi-watch/**

## Highlights

- **15,128,666** price rows from the data.gov.in API (2001-01 to 2026-12) cleaned in PySpark: **354,401**
  duplicates dropped, **17,699** rows flagged by data-quality rules, **2,839** market spellings merged.
- **dbt star schema on DuckDB** with **39 dbt tests** passing on **14.8M** fact rows; Airflow 3 DAGs fail
  the run on hard data-quality errors.
- **Forecasting backtest on 149 weekly origins:** gradient boosting cut 4-week-ahead error against a
  last-value baseline by **13.1%** for tomato and **8.2%** for onion (not significance-tested).
- **Pre-registered difference-in-differences study** of 4 export bans, committed before any data was
  downloaded. Result: **inconclusive**. All 4 estimates fail the parallel-trends test, because bans
  follow price surges.
- **No evidence** that rainfall anomalies lead onion or tomato prices (p = 0.82, 0.88 over 140 months).

## What it does

- **Ingests** daily AGMARKNET prices (onion, tomato, potato, wheat, gram) from the data.gov.in Open Data
  API, plus district rainfall from the Open-Meteo archive. The client pages, retries, waits between
  pages and resumes from the last saved page.
- **Cleans** the full history in PySpark with the same data-quality rules the daily DAG and dbt use:
  normalises market, state and district names, de-duplicates on the grain, and flags (does not delete)
  bad rows.
- **Models** a star schema in dbt on DuckDB, with weekly marts for forecasting and the causal panel.
- **Forecasts** weekly national onion and tomato prices 1 to 4 weeks ahead and scores price-spike alerts.
- **Tests** whether export bans lowered domestic prices, using an analysis plan written before the data.
- **Exports** CSVs for a Tableau Public dashboard and writes plain-Hindi price alerts that state the
  model's measured hit rate.

## Architecture

```mermaid
flowchart LR
  subgraph sources ["Sources"]
    API["data.gov.in API<br/>AGMARKNET prices"]
    OM["Open-Meteo archive<br/>ERA5 rainfall"]
  end
  API -->|"history: backfill_prices.py"| RAW["Raw JSON pages<br/>data/raw, gzip"]
  API -->|"daily: Airflow mandi_daily"| DAILY["Daily DQ + Parquet<br/>mandi/ingest.py on DuckDB"]
  RAW --> SPARK["PySpark historical_load.py<br/>normalise, DQ flags, de-duplicate"]
  SPARK --> LAKE["Parquet lake<br/>partitioned by year"]
  DAILY --> LAKE
  OM -->|"weather_daily + backfill"| RAIN["Rainfall lake<br/>8 districts"]
  LAKE --> DBT["dbt on DuckDB<br/>star schema, 39 tests"]
  RAIN --> DBT
  DBT --> FC["forecasting/<br/>rolling-origin backtest"]
  DBT --> AN["analysis/<br/>DiD, placebo power, Granger"]
  PRE["docs/PREREGISTRATION.md<br/>committed before data"] --> AN
  FC --> BI["bi/<br/>Tableau CSVs, Hindi alerts"]
  DBT --> BI
```

- **One set of DQ rules, three engines.** The rules in `mandi/dq.py` are SQL strings so DuckDB (daily
  DAG), Spark (history) and dbt apply the same checks. Rows are flagged, not deleted, so a rule can change
  without re-downloading. See [docs/design/ingestion.md](docs/design/ingestion.md).
- **Resumable, key-safe ingestion.** Every API page is written as received, so a crashed backfill resumes
  from the last page. The client retries 429/5xx, and also the gateway's 503 wrapped in an HTTP 200 body,
  which killed the first backfill (`mandi/datagov.py`, tested in `tests/test_ingestion.py`). Error
  messages are redacted because the key sits in the URL.
- **Two virtualenvs.** Airflow 3 lives in `.venv-airflow` so its pins do not fight dbt's; the DAG calls
  dbt from the main venv.
- **Pre-registration enforced by run order.** `make analysis-power` (placebos only) was committed in
  `f079d5a` before `make analysis` estimated H1-H4 in `92793cc`. Both deviations are logged at the end of
  [docs/PREREGISTRATION.md](docs/PREREGISTRATION.md).
- **Placebo-based power instead of trusting model SEs.** The same estimator is run at placebo dates; its
  spread sets the minimum detectable effect.

One design note per component: [ingestion](docs/design/ingestion.md),
[warehouse](docs/design/warehouse.md), [forecasting](docs/design/forecasting.md),
[analysis](docs/design/analysis.md), [BI and alerts](docs/design/bi.md), [rainfall source](docs/design/weather.md).

## Results

All numbers come from the `make` targets run once on the full AGMARKNET history, downloaded 2026-12-06/07.

### Pipeline

| Result | How measured | Evidence |
|---|---|---|
| 15,128,666 rows read, 0 unparseable, 354,401 duplicates dropped, 17,699 flagged, 2,839 spellings merged, 14,774,265 written | `make spark-load` on the full history, dates 2001-01-10 to 2026-12-05 | [results/pipeline/historical_load.json](results/pipeline/historical_load.json) |
| Spark load wall time about 50 s | one `make spark-load` run on a laptop (timed from the shell, not stored in `results/`) | local run log |
| dbt: 11 models, 1 seed, 39 tests, all passing; `fct_daily_price` 14,757,211 rows, 16,327 marked as outliers | `make warehouse` | [results/pipeline/dbt_build.json](results/pipeline/dbt_build.json) |
| Daily DAG run for 2026-12-06: 891 rows, 3 price outliers, 0 hard errors | `airflow dags test mandi_daily` | [results/pipeline/daily_dq_2026-12-06.json](results/pipeline/daily_dq_2026-12-06.json) |
| Rainfall: 34,824 district-days, 0 DQ failures | `make weather-history` | [results/pipeline/rainfall_history.json](results/pipeline/rainfall_history.json) |

Duplicates come from offset paging over a live dataset, which returns some rows twice.

### Forecasting

Weekly national median modal price, 149 rolling weekly origins (2024-01-01 to 2026-11-02), models refit
at each origin using only past data, as fixed in section C of the pre-registration. MAE in Rs/quintal:

| Crop | Horizon | Last value | Seasonal naive | ETS | Gradient boosting |
|---|---|---|---|---|---|
| Onion | 1 week | 110.6 | 288.4 | **99.5** (−10.0%) | 101.1 (−8.6%) |
| Onion | 4 weeks | 354.1 | 556.4 | 329.4 (−7.0%) | **324.9** (−8.2%) |
| Tomato | 1 week | 221.5 | 640.9 | 217.9 (−1.6%) | **193.8** (−12.5%) |
| Tomato | 4 weeks | 638.3 | 1,263.7 | 733.2 (+14.9%) | **554.9** (−13.1%) |

Spike alerts (price up at least 30% in 4 weeks):
- **Tomato, 30 spikes:** gradient boosting caught 10 (33%, 95% Wilson CI 19-51%) and 10 of its 21 alarms
  were right (precision 48%). Seasonal naive caught more (12) but at 29% precision.
- **Onion, 12 spikes:** the best model caught 2. **Onion spike detection does not work** at this horizon.

No significance test of the MAE gaps was pre-registered, and the 149 origins overlap, so treat the gaps
as indicative. Evidence: [summary.json](results/forecast/summary.json),
[accuracy_onion.csv](results/forecast/accuracy_onion.csv), [accuracy_tomato.csv](results/forecast/accuracy_tomato.csv),
[spikes_onion.csv](results/forecast/spikes_onion.csv), [spikes_tomato.csv](results/forecast/spikes_tomato.csv).

### Export bans: pre-registered difference-in-differences

Treated crop vs a control crop in the same markets, 8 weeks either side of the ban, SEs clustered by
market, Holm correction across H1-H4. Full report: [results/analysis/REPORT.md](results/analysis/REPORT.md).

| ID | Event | Estimate | Pre-trend test | β ÷ placebo SD |
|---|---|---|---|---|
| H1 | Onion ban, Sep 2019 (vs potato) | +60.8% | **violated** | +3.1 |
| H2 | Onion ban, Sep 2020 (vs potato) | +89.3% | **violated** | +4.2 |
| H3 | Onion ban, Dec 2023 (vs potato) | −8.2% | **violated** | −0.6 |
| H4 | Wheat ban, May 2022 (vs gram) | +2.8% | **violated** | +0.7 |

**Inconclusive. None of the four estimates can be read as the causal effect of a ban.**
- All four fail the pre-registered parallel-trends test and carry the "not credible as causal" flag.
  The event studies show onion prices already surging for 8 weeks before the 2019 and 2020 bans
  ([H1](results/analysis/event_study_H1.png), [H2](results/analysis/event_study_H2.png)).
- H4 has the wrong sign for the hypothesis and is below the 15% minimum detectable effect.
- Power: the estimator's SD at placebo dates is 0.152 log points for onion, about 20× the median clustered
  SE (0.007). The MDE at the Holm level is 66% for onion and 15% for wheat, so the model's p < 0.001
  values overstate certainty ([power.json](results/analysis/power.json)). The β ÷ placebo-SD column was
  added post hoc and is logged as Deviation 2.
- Exploratory ban lifts (E1-E3) point in inconsistent directions and also fail the pre-trend test.

### Rainfall and prices (Granger-style)

140 months (2015-2026), HAC errors, Holm across the two crops. Onion: Wald χ²(3) = 0.91, p = 0.82.
Tomato: χ²(3) = 0.66, p = 0.88. Holm p = 1.0 for both, and the standardised-anomaly robustness check
agrees (p = 0.48, 0.90). **No evidence that rainfall leads prices.** Evidence:
[results/analysis/results.json](results/analysis/results.json) (`rainfall`).

## Quickstart

Needs [uv](https://github.com/astral-sh/uv), Java 17+ for Spark, and a free data.gov.in API key in a
gitignored `.env` as `DATA_GOV_IN_API_KEY`. `MANDI_DATA_DIR` optionally moves the data folder.

```bash
make setup             # two venvs: .venv (Spark, dbt, stats) and .venv-airflow (Airflow 3)
make test              # 48 tests, synthetic fixtures only
make weather-history   # 8 API calls
make prices-history    # full AGMARKNET history, paged and resumable (several hours)
make spark-load        # raw JSON -> cleaned Parquet lake
make warehouse         # dbt build + tests into warehouse/mandi.duckdb
make analysis-power    # placebo power analysis only; commit before the next step
make analysis          # H1-H4, Holm, exploratory, Granger -> results/analysis/
make forecast          # rolling-origin backtest -> results/forecast/
make bi                # Tableau CSVs + Hindi alerts -> results/bi/
make help              # list all targets
```

Daily runs: `AIRFLOW_HOME=$PWD/airflow_home .venv-airflow/bin/airflow dags test mandi_daily` (and
`weather_daily`). `make dags-check` checks that both DAGs import. Dashboard steps are in
[docs/TABLEAU.md](docs/TABLEAU.md); an optional Databricks run is described in
[docs/DATABRICKS.md](docs/DATABRICKS.md) but has not been done.

## Tests

```bash
make test        # all tests, includes a ~20 s local Spark job
make test-fast   # skips the tests marked slow (Spark, dbt, forecasting)
```

48 tests pass in about 35 s on a laptop. They use hand-written synthetic fixtures, never the real data,
and cover name normalisation, the DQ rules, pagination with retry and resume, the 503-inside-200
gateway case, the Spark load, a dbt build, the forecasting models, the equivalence of the gap regression
and the full fixed-effects DiD model, and the Hindi alert text.

## Tech stack

| Area | Tools |
|---|---|
| Ingestion and orchestration | Python 3.11, requests, Apache Airflow 3 |
| Processing | PySpark 4, DuckDB, pandas, pyarrow |
| Warehouse | dbt-core with dbt-duckdb |
| Forecasting and statistics | statsmodels (damped-trend ETS, OLS with clustered and HAC errors), scikit-learn (HistGradientBoosting) |
| BI | CSV extract for Tableau Public, matplotlib event-study plots |
| Tooling | uv, Make, pytest |

## Limitations

- **Only a static price explorer is hosted** (`docs/`, data written by `scripts/export_web.py`). The pipeline
  runs locally, and the hosted prices are a snapshot. There is no published Tableau dashboard (the extract and
  steps are ready) and no Databricks run.
- **Forecast gains are not significance-tested**, and the 149 origins overlap. Spike results rest on 12
  (onion) and 30 (tomato) events, so their CIs are wide.
- **The DiD does not identify a causal effect.** The controls (potato for onion, gram for wheat) are
  imperfect, and bans are timed in response to prices; the pre-trend tests detected exactly that.
- Two dates in the placebo exclusion list (Sep 2024, Apr 2025) come from press reports, not DGFT
  notifications. They only remove placebo dates.
- AGMARKNET coverage before about 2005 is thin and markets come and go. Offset paging over a live dataset
  can duplicate rows (removed) and could in principle skip some. Prices are modal prices with all
  varieties pooled; a national median hides regional differences.
- Rainfall is ERA5 reanalysis at 8 district centroids, not IMD station data.
- Every result is from one run on the data as downloaded on 2026-12-06/07; numbers will shift a little
  as the data grows.

## Repository layout

```
mandi/           API client, name normalisation, DQ rules, daily ingest, weather
scripts/         history backfills (prices, rainfall)
spark/           PySpark historical load
dags/            Airflow DAGs: mandi_daily, weather_daily
warehouse/       dbt project (staging, marts, seeds, tests)
forecasting/     models and rolling-origin evaluation
analysis/        DiD, event study, placebo power, Holm, Granger, report
bi/              Tableau extract and Hindi alerts
results/         committed outputs: pipeline/, forecast/, analysis/, bi/
docs/            PREREGISTRATION.md, design notes, Tableau and Databricks guides
tests/           pytest suite with synthetic fixtures
```

Project plan and milestones: [PLAN.md](PLAN.md). Claims checklist: [RESUME_NOTES.md](RESUME_NOTES.md).

## Data and licences

- Prices: AGMARKNET via the data.gov.in Open Data API, under the Government Open Data License - India
  (GODL). Source: Directorate of Marketing & Inspection, Ministry of Agriculture & Farmers Welfare.
- Rainfall: Open-Meteo historical weather API (ERA5 reanalysis, Copernicus), CC BY 4.0.
- Raw data and the lake are not committed (`data/` is gitignored); the `make` targets rebuild them.
  Dependencies and their licences are listed in [PLAN.md](PLAN.md). No third-party code is vendored.
- The repository has no LICENSE file.
