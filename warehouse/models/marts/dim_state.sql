select
    md5(state) as state_id,
    state,
    count(distinct market_key) as n_markets
from {{ ref('stg_prices') }}
group by state
