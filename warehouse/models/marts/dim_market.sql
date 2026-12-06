-- One row per normalised market. `market_name` is the spelling reported most often;
-- `n_spellings` shows how many raw names were merged into this key.
with spellings as (
    select state, district, market_key, market, count(*) as n
    from {{ ref('stg_prices') }}
    group by all
)
select
    md5(state || '|' || district || '|' || market_key) as market_id,
    md5(state) as state_id,
    state,
    district,
    market_key,
    arg_max(market, n) as market_name,
    count(*) as n_spellings,
    sum(n) as n_price_rows
from spellings
group by state, district, market_key
