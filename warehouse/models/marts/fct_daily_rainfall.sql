select
    cast(strftime(obs_date, '%Y%m%d') as integer) as date_key,
    md5(state) as state_id,
    state,
    district,
    obs_date,
    rain_mm,
    source
from {{ ref('stg_rainfall') }}
