# Optional: run the dbt models on Databricks Free Edition

Do this only if Free Edition still needs **no payment method**; check when signing up. The owner creates
the account and accepts its terms. Nothing here has been run yet.

1. Sign up for Databricks Free Edition. Create a SQL warehouse (the free serverless starter warehouse)
   and a personal access token (User settings → Developer → Access tokens).
2. Upload the Parquet lake (`data/lake/prices_history/`, `data/lake/rainfall_history/`) to a Unity
   Catalog volume, e.g. `/Volumes/workspace/mandi/lake/`.
3. Install the adapter in the main venv: `uv pip install --python .venv/bin/python dbt-databricks`.
4. Add a target to `warehouse/profiles.yml`. The token goes in an environment variable and is never
   committed:
   ```yaml
       databricks:
         type: databricks
         catalog: workspace
         schema: mandi
         host: <your-workspace>.cloud.databricks.com
         http_path: /sql/1.0/warehouses/<id>
         token: "{{ env_var('DATABRICKS_TOKEN') }}"
   ```
5. Port the DuckDB-only bits. `macros/parquet_or_empty.sql` would read with
   `read_files('<path>', format => 'parquet')`. `arg_max` → `max_by`; `median` → `percentile_approx(x, 0.5)`;
   `glob()` has no equivalent, so point the macro at the volume path and drop the empty-check.
   `qualify` works on Databricks SQL as is.
6. `dbt build --target databricks --vars '{lake: /Volumes/workspace/mandi/lake}'`, then record the run
   time and test results in `results/databricks.md`.
