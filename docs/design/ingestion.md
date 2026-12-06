# Design note: ingestion and data quality (M1)

## What it does
- `mandi/datagov.py` is a small client for the data.gov.in API. It pages through results with
  `offset`/`limit`, retries 429 and 5xx responses with exponential backoff, and waits between pages.
  `land_pages` writes every page as received to `data/raw/.../offset=NNNNNNN.json`, so a crashed backfill
  resumes from the last page instead of starting over.
- `mandi/normalise.py` maps both resources' field spellings (`Market` vs `market`) to one row shape and
  builds a `market_key`. The key is lower-cased with punctuation removed, noise words such as "APMC" and
  "F&V" dropped, and official renames mapped (Bangalore → Bengaluru, Mysore → Mysuru …).
- `mandi/dq.py` checks every batch:

| Check | Why | Severity |
|-------|-----|----------|
| empty batch, missing columns | the API changed or returned nothing | **error: run fails** |
| every modal price missing/≤0 | broken feed | **error** |
| modal ≤ 0 or missing | impossible price | warning, row flagged `dq_bad` |
| min > max, modal outside [min, max] | internally inconsistent row | warning, flagged |
| modal > ₹1,00,000/quintal | impossible for tracked crops | warning, flagged |
| > 10× or < 1/10 of the crop's daily median | outlier (pre-registered rule) | warning, counted |
| duplicate rows on the grain | duplicate days / repeated pages | warning, de-duplicated |
| same grain, different prices | conflicting duplicates | warning |
| markets that usually report but are absent | missing markets | warning, listed |
| raw spellings merged into one key | normalisation audit | info |

Rows are **flagged, not deleted**: the lake keeps them so a rule can be changed later without
re-downloading. The warehouse staging model filters them out.

## Why the rules are SQL strings
The same rules have to run in three engines: DuckDB (daily DAG), Spark (historical load) and dbt.
Keeping them as SQL text in `ROW_RULES` means one definition. `spark/historical_load.py` applies
them with `F.expr`, `dq.run_checks` runs them in DuckDB, and the dbt staging model uses the same conditions.

## Airflow
- `mandi_daily`: `land → check_and_write → dbt_build`, daily. A DQ error raises, so the run goes red and
  dbt doesn't run on bad data.
- `weather_daily`: re-fetches the last ~10 days and overwrites them, so reruns are safe (idempotent).
- Airflow has its own venv (`.venv-airflow`) because its pinned dependencies conflict with dbt's.
  The `dbt_build` task calls the main venv's `dbt` binary.

## Spark historical load
The history comes as many JSON page files. Spark reads them all as strings (prices sometimes arrive as
text, sometimes as numbers). It then parses dates with `try_to_date`, so a bad date is counted rather than
crashing the job, applies the shared rules, and de-duplicates on the grain with `row_number()`. The output
is Parquet partitioned by year. `recursiveFileLookup` is on because the folder names (`commodity=Onion`)
would otherwise become partition columns that clash with the record's own `commodity` field.

Honest scale note: the history fits on a laptop. Spark is used because the JD asks for it and the job
is written so it would scale unchanged, not because pandas would fail at this size.

## Tested
`tests/test_ingestion.py` covers normalisation cases, every DQ check on a synthetic fixture, and
pagination, retry and resume with a fake HTTP session. `tests/test_spark_load.py` runs the real Spark job
on a fixture and checks row counts, de-duplication, flags and the unparsed-date count.
