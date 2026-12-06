-- Forecasting target and BI headline series: one national median per crop per week,
-- with the number of markets behind it (thin weeks are less reliable).
select
    c.commodity,
    c.crop_name_hi,
    d.week_start,
    median(f.modal_price) as modal_price,
    quantile_cont(f.modal_price, 0.25) as p25_price,
    quantile_cont(f.modal_price, 0.75) as p75_price,
    count(distinct f.market_id) as n_markets,
    count(*) as n_reports
from {{ ref('fct_daily_price') }} f
join {{ ref('dim_crop') }} c using (crop_id)
join {{ ref('dim_date') }} d using (date_key)
where not f.is_outlier
group by all
