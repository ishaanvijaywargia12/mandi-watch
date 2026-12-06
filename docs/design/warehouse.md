# Design note: warehouse (M2)

## Shape
DuckDB file `warehouse/mandi.duckdb`, built by dbt (`make warehouse`).

```
            dim_date ─┐
           dim_crop ──┼── fct_daily_price ── dim_market ── dim_state
          dim_state ──┘        (grain: market × crop × variety × grade × day)
            dim_date ── fct_daily_rainfall (grain: district × day)

marts on top:  mart_weekly_market_price      (DiD panel)
               mart_national_weekly_price    (forecast target, BI headline)
               mart_monthly_rainfall_anomaly (rainfall → price test)
```

- **Staging** (`stg_prices`, `stg_rainfall`) are views over the Parquet lake. `stg_prices` unions the
  Spark history with the daily DAG output and drops rows flagged by the shared DQ rules. Where the same
  grain appears in both feeds, the daily feed wins.
- **Keys**: `md5` of the natural key (e.g. state|district|market_key). These are deterministic, so a
  rebuild gives the same ids and nothing needs a sequence.
- **Outliers** are flagged in the fact (`is_outlier`, the pre-registered 10× weekly-median rule), not
  deleted. Marts exclude them.
- **Why DuckDB rather than Postgres**: it's a single file, needs no server, reads Parquet directly, and is
  free. The models are plain SQL, so moving to Postgres or Databricks means changing the profile plus a
  few DuckDB-only functions (`arg_max`, `glob`, `qualify`).

## Tests (dbt)
- `unique` / `not_null` on every key; `relationships` from the fact to every dimension.
- A custom generic `unique_combination` test on each declared grain, written locally instead of pulling
  in dbt_utils, so the project has no package downloads.
- A custom generic `positive` test on prices.
- Singular tests: no modal price outside [min, max] reaches the fact; no future dates.

## Missing inputs don't break the build
`parquet_or_empty` checks with `glob()` whether any file matches. If none does (for example, the daily
DAG hasn't run yet), it returns a typed empty relation, so `dbt build` still works on day one.

## Tested
`tests/test_warehouse.py` runs the Spark load and the daily DQ step on synthetic fixtures, then
`dbt build`. All dbt tests must pass, and it checks row counts by hand (5 fact rows; Bangalore and
"Bengaluru APMC" merged into one market).
