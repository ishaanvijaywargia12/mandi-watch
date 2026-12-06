-- Daily rainfall per district: the one-off history plus the daily DAG's overlapping
-- windows. Later DAG runs overwrite earlier values for the same day.
{% set cols = {'obs_date': 'date', 'state': 'varchar', 'district': 'varchar',
               'rain_mm': 'double', 'source': 'varchar'} %}
with history as (
    select *, '0000' as run from {{ parquet_or_empty(var('lake') ~ '/rainfall_history/*.parquet', cols) }}
),
daily as (
    select *, regexp_extract(filename, 'run=([0-9-]+)', 1) as run
    from {{ parquet_or_empty(var('lake') ~ '/rainfall_daily/*/rainfall.parquet', cols, with_filename=true) }}
)
select cast(obs_date as date) as obs_date, state, district, rain_mm, source
from (
    select obs_date, state, district, rain_mm, source, run from history
    union all
    select obs_date, state, district, rain_mm, source, run from daily
)
where rain_mm is not null and rain_mm >= 0
qualify row_number() over (partition by obs_date, district order by run desc) = 1
