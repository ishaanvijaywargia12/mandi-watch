-- Grain: one market x crop x variety x grade x day. Prices are Rs per quintal.
-- is_outlier applies the pre-registered rule (>10x or <1/10 of the crop's
-- national median in that ISO week); rows are kept and flagged, marts exclude them.
with p as (
    select *, cast(date_trunc('week', arrival_date) as date) as week_start
    from {{ ref('stg_prices') }}
),
weekly_median as (
    select commodity, week_start, median(modal_price) as nat_week_median
    from p group by all
)
select
    md5(p.state || '|' || p.district || '|' || p.market_key || '|' || p.commodity || '|'
        || p.variety || '|' || p.grade || '|' || cast(p.arrival_date as varchar)) as price_id,
    cast(strftime(p.arrival_date, '%Y%m%d') as integer) as date_key,
    md5(p.state || '|' || p.district || '|' || p.market_key) as market_id,
    md5(p.state) as state_id,
    md5(p.commodity) as crop_id,
    p.arrival_date,
    p.variety,
    p.grade,
    p.min_price,
    p.max_price,
    p.modal_price,
    (p.modal_price > {{ var('outlier_ratio') }} * w.nat_week_median
     or p.modal_price < w.nat_week_median / {{ var('outlier_ratio') }}) as is_outlier
from p
join weekly_median w using (commodity, week_start)
where p.commodity in (select commodity from {{ ref('crops') }})
