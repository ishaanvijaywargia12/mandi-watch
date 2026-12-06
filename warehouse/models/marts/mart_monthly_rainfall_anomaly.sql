-- Pre-registration section B: monthly rainfall per district and its anomaly
-- = (month total - mean for that calendar month over all years) / that mean.
-- Only complete months are kept.
with monthly as (
    select state, district, date_trunc('month', obs_date)::date as month_start,
           sum(rain_mm) as rain_mm, count(*) as n_days
    from {{ ref('fct_daily_rainfall') }}
    group by all
    having count(*) = day(last_day(min(obs_date)))
),
clim as (
    select district, month(month_start) as m, avg(rain_mm) as clim_mm
    from monthly group by all
)
select
    monthly.state, monthly.district, monthly.month_start, monthly.rain_mm,
    clim.clim_mm,
    case when clim.clim_mm > 0 then (monthly.rain_mm - clim.clim_mm) / clim.clim_mm end as anomaly
from monthly
join clim on clim.district = monthly.district and clim.m = month(monthly.month_start)
