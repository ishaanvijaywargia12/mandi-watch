# Résumé notes: claims backed by measured numbers

Every line below points at the file that backs it. If a number isn't in this repo, it doesn't go on the
résumé. Re-check these after any re-run, because the numbers will shift a little as the data grows.

## Suggested bullets

**Mandi Watch: Indian crop-price data platform** (Python, PySpark, Airflow, dbt, DuckDB, statsmodels,
scikit-learn, Tableau)

- Built a batch pipeline that ingests **15.1M** AGMARKNET price records from the data.gov.in API
  (resumable, rate-limited, retries) and cleans them in **PySpark** in **50 s** on a laptop. It removes
  **354K** duplicate rows, flags **17.7K** rows that fail shared data-quality rules, and merges **2,839**
  market-name spellings.
  *Source: `results/pipeline/historical_load.json`; timing from `make spark-load`.*
- Modelled the data as a **dbt** star schema on DuckDB (price and rainfall facts; crop, market, state and
  date dimensions; weekly marts) with **39 dbt tests**, all passing on **14.8M** fact rows. Scheduled daily
  ingestion with **Airflow 3** DAGs that fail the run on hard data-quality errors.
  *Source: `results/pipeline/dbt_build.json`, `results/pipeline/daily_dq_2026-12-06.json`.*
- Backtested 4 forecasting models on **149** weekly rolling origins. Gradient boosting cut 4-week-ahead
  error vs a last-value baseline by **13.1%** for tomato and **8.2%** for onion. It caught **10 of 30**
  tomato price spikes (≥30% in 4 weeks) at **48%** precision.
  *Source: `results/forecast/accuracy_*.csv`, `results/forecast/spikes_tomato.csv`.*
- **Pre-registered** a difference-in-differences study of 4 export bans before downloading any data, with
  placebo-based power analysis (MDE), Holm correction and event-study pre-trend tests. Reported the result
  honestly as **inconclusive**: all 4 estimates failed the parallel-trends test, because bans follow price
  surges.
  *Source: `docs/PREREGISTRATION.md` (commit 2ac123a, before data), `results/analysis/REPORT.md`.*
- Tested whether rainfall anomalies lead onion and tomato prices (Granger-style, HAC errors, 140 months)
  and found **no evidence** (p = 0.82, 0.88).
  *Source: `results/analysis/results.json` → `rainfall`.*

## Interview talking points (all backed by the same files)
- Why the DiD is not causal: the event studies show the onion–potato gap rising for 8 weeks before the 2019
  and 2020 bans (`results/analysis/event_study_H1.png`, `H2.png`).
- Why model p-values overstate certainty: the clustered SE (0.007) is about 20× smaller than the SD of the
  same estimator at placebo dates (0.152) (`results/analysis/power.json`).
- Why onion spike alerts are not shipped as reliable: only 12 onion spikes in the test period, and the best
  model caught 2 (`results/forecast/spikes_onion.csv`).
- Why the gateway's "HTTP 200 with a 503 inside" mattered: the first backfill died after 960K rows; the
  client now retries it, and resuming from the last page cost no re-downloads (`mandi/datagov.py`, tests).

## Do NOT claim
- Any causal effect of export bans (the pre-registered tests reject it as credible).
- That rainfall predicts prices.
- Onion spike detection, a deployed dashboard, or production use. Tableau publishing and any Databricks run
  have not happened yet.
- Statistical significance of the forecast improvements (not tested).
