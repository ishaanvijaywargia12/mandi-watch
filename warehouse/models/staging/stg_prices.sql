-- All price rows from the Spark-loaded history and the daily DAG, as one clean set.
-- Rows flagged by the shared DQ rules (mandi/dq.py ROW_RULES) are dropped here, and
-- the same grain reported by both feeds is kept once (daily feed wins: it is newer).
{% set cols = {
  'arrival_date': 'date', 'state': 'varchar', 'district': 'varchar', 'market': 'varchar',
  'market_key': 'varchar', 'commodity': 'varchar', 'variety': 'varchar', 'grade': 'varchar',
  'min_price': 'double', 'max_price': 'double', 'modal_price': 'double', 'dq_bad': 'boolean'} %}

with history as (
    select {{ cols.keys() | join(', ') }}, 1 as feed_rank
    from {{ parquet_or_empty(var('lake') ~ '/prices_history/*/*.parquet', cols) }}
),
daily as (
    select {{ cols.keys() | join(', ') }}, 0 as feed_rank
    from {{ parquet_or_empty(var('lake') ~ '/daily/*/prices.parquet', cols) }}
),
unioned as (
    select * from history union all select * from daily
)
select
    cast(arrival_date as date) as arrival_date,
    state, district, market, market_key, commodity,
    coalesce(variety, '') as variety,
    coalesce(grade, '') as grade,
    min_price, max_price, modal_price
from unioned
where not dq_bad
qualify row_number() over (
    partition by arrival_date, state, district, market_key, commodity, variety, grade
    order by feed_rank, modal_price desc) = 1
