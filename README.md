# Mandi Watch

An end-to-end data project on Indian wholesale (mandi) crop prices. It covers ingestion with data-quality
checks, a dimensional warehouse, forecasting, and a pre-registered causal analysis of export bans.
Everything runs locally on a laptop at zero cost.

All numbers below come from files in `results/`, produced by the `make` targets on the full AGMARKNET
history (15.1M rows, 2001-01 to 2026-12) downloaded from data.gov.in on 2026-12-06/07.

## Architecture

```
data.gov.in API (AGMARKNET)                         Open-Meteo archive (ERA5 rainfall)
   │ daily: Airflow DAG mandi_daily                    │ daily: Airflow DAG weather_daily
   │ history: scripts/backfill_prices.py (paged,       │ history: scripts/backfill_weather.py
   │          resumable, retries, key never logged)    │
   ▼                                                    ▼
data/raw/  (JSON pages, gzip)                       data/lake/rainfall_history/
   │ PySpark spark/historical_load.py: parse, normalise market/state/district names,
   │ shared DQ rules (mandi/dq.py), de-duplicate on the grain, flag bad rows
   ▼
data/lake/prices_history/  (Parquet, partitioned by year)  +  data/lake/daily/
   ▼
dbt on DuckDB (warehouse/): staging → star schema
   fct_daily_price, fct_daily_rainfall, dim_crop / dim_market / dim_state / dim_date
   marts: weekly market price, national weekly price, monthly rainfall anomaly   (39 dbt tests)
   ▼
forecasting/  rolling-origin backtest (4 models, 1–4 weeks ahead, spike hit rate)
analysis/     pre-registered DiD on export bans + placebo power + Holm; rainfall Granger test
bi/           Tableau Public extract (CSV) + plain-Hindi spike alerts
```

One design note per component is in `docs/design/`. The analysis plan, `docs/PREREGISTRATION.md`, was
committed before any price data was downloaded; deviations are logged at its end.

## How to run

Needs [uv](https://github.com/astral-sh/uv), Java 17+ (for Spark), and a free data.gov.in API key in
`.env` as `DATA_GOV_IN_API_KEY=...` (gitignored).

```bash
make setup             # two venvs: .venv (Spark, dbt, stats) and .venv-airflow (Airflow 3)
make test              # 48 tests, ~30 s, synthetic fixtures only
make weather-history   # 8 API calls
make prices-history    # ~1,500 pages of 10k rows, polite delay, resumable (several hours)
make spark-load        # ~50 s on a laptop
make warehouse         # dbt build + tests
make analysis-power    # placebo power analysis only; commit it before the next step
make analysis          # H1–H4, Holm, exploratory, Granger → results/analysis/REPORT.md
make forecast          # rolling-origin backtest → results/forecast/
make bi                # Tableau extract + Hindi alerts → results/bi/
```

Daily runs: `AIRFLOW_HOME=$PWD/airflow_home .venv-airflow/bin/airflow dags test mandi_daily` (and
`weather_daily`). Tableau steps are in `docs/TABLEAU.md`; publishing needs your own Tableau Public account.

## Measured results

### Pipeline (`results/pipeline/`)
- Spark historical load: 15,128,666 rows read, 0 unparseable, 354,401 duplicates dropped (offset paging
  over a live dataset returns some rows twice), 17,699 rows flagged by DQ rules, 2,839 market spellings
  merged, 14,774,265 rows written. Wall time 50 s.
- dbt build on the real data: 11 models + 1 seed + 39 tests, all passing; `fct_daily_price` has
  14,757,211 rows, 16,327 marked as outliers (>10× or <1/10× the national weekly median).
- Live Airflow run for 2026-12-06: 891 rows landed, 3 flagged as price outliers, dbt passed.
- Rainfall history: 34,824 district-days, 0 DQ failures.

### Forecasting (`results/forecast/`): 149 weekly origins, Jan 2024 – Nov 2026
MAE of the weekly national median price, Rs/quintal, compared with "last value":

| Crop | Horizon | Last value | Seasonal naive | ETS | Gradient boosting |
|---|---|---|---|---|---|
| Onion | 1 week | 110.6 | 288.4 | **99.5** (−10.0%) | 101.1 (−8.6%) |
| Onion | 4 weeks | 354.1 | 556.4 | 329.4 (−7.0%) | **324.9** (−8.2%) |
| Tomato | 1 week | 221.5 | 640.9 | 217.9 (−1.6%) | **193.8** (−12.5%) |
| Tomato | 4 weeks | 638.3 | 1,263.7 | 733.2 (+14.9%) | **554.9** (−13.1%) |

Spike detection (price up ≥30% in 4 weeks), best model per crop:
- Tomato: 30 spikes. Gradient boosting caught 10 (hit rate 33%, 95% Wilson CI 19–51%), and 10 of its 21
  alarms were right (precision 48%).
- Onion: only 12 spikes. The best model (ETS) caught 2 (17%, CI 5–45%), so **onion spike detection does
  not work** at this horizon.

The models beat the naive baseline modestly. No significance test of the MAE differences was
pre-registered, and the 149 origins overlap, so treat the gaps as indicative.

### Export bans: pre-registered difference-in-differences (`results/analysis/REPORT.md`)
Treated crop vs control crop in the same markets, 8 weeks either side of the ban:

| ID | Event | Estimate | Pre-trend test | β ÷ placebo SD |
|---|---|---|---|---|
| H1 | Onion ban, Sep 2019 (vs potato) | +60.8% | **violated** (p<0.001) | +3.1 |
| H2 | Onion ban, Sep 2020 | +89.3% | **violated** | +4.2 |
| H3 | Onion ban, Dec 2023 | −8.2% | **violated** | −0.6 |
| H4 | Wheat ban, May 2022 (vs gram) | +2.8% | **violated** | +0.7 |

**Result: inconclusive. None of the four estimates can be read as the causal effect of a ban.**
- All four fail the pre-registered parallel-trends test, so each is flagged "not credible as causal".
- H1 and H2: onion prices were already surging for 8 weeks before each ban. Bans are imposed *because*
  prices spike, so the before/after comparison picks up the surge, not the ban.
- H3: the gap is flat from week −5 to −1, then falls steadily from week 2 to about −0.3 log points (≈ −26%)
  by week 4 (event-study plot in `results/analysis/`). That is suggestive, but an earlier policy change (Oct 2023) sits in the pre-window.
- H4: the gap is close to flat; +2.8% is the opposite sign to the hypothesis and well below the 15% MDE.
- Exploratory ban *lifts* (E1–E3) point in inconsistent directions (−50%, +96%, −20%) and also fail the
  pre-trend test.
- Power: the same estimator at placebo dates varies a lot (SD 0.15 log points for onion). The minimum
  detectable effect at the Holm level is 66% for onion and 15% for wheat. The clustered model SEs are about
  20× smaller than that spread, so the Holm-adjusted p<0.001 values overstate certainty.

### Rainfall → price (Granger-style, 140 months, 2015–2026)
No evidence that rainfall anomalies in the main producing districts lead national onion or tomato price
changes. Onion: Wald χ²(3)=0.91, p=0.82. Tomato: χ²(3)=0.66, p=0.88 (Holm p=1.0 for both). The
standardised-anomaly robustness check agrees (p=0.48, 0.90).

## Limitations
- AGMARKNET reports are uneven: coverage before about 2005 is thin, and markets come and go. Offset paging
  over a live dataset can duplicate rows (Spark removes them) and could in principle skip some.
- Prices are modal prices across all varieties pooled. A national median hides big regional differences.
- DiD controls (potato for onion, gram for wheat) are imperfect, and export bans are timed in response to
  prices. That endogeneity is exactly what the pre-trend tests detected.
- Two dates in the placebo exclusion list (Sep 2024, Apr 2025) are from press reports, not checked against
  DGFT notifications. They only remove placebo dates.
- Rainfall is ERA5 reanalysis at 8 district centroids, not IMD station data.
- Forecast spike results rest on 12 (onion) and 30 (tomato) events, so their CIs are wide.

## Data and licences
- Prices: AGMARKNET, via the data.gov.in Open Data API, under the Government Open Data License – India
  (GODL). Source: Directorate of Marketing & Inspection, Ministry of Agriculture & Farmers Welfare.
- Rainfall: Open-Meteo historical weather API (ERA5 reanalysis, Copernicus), CC BY 4.0.
- Code dependencies and their licences are listed in `PLAN.md`. No third-party code is vendored.
- The raw data and the lake are not committed (`data/` is gitignored); `make` targets rebuild them.
