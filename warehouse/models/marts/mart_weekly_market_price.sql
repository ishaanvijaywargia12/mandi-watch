-- Analysis-ready panel (pre-registration section A): market x crop x ISO week,
-- median modal price across that market's non-outlier reports that week.
select
    f.market_id,
    m.state,
    m.district,
    m.market_name,
    c.commodity,
    d.week_start,
    median(f.modal_price) as modal_price,
    count(*) as n_reports
from {{ ref('fct_daily_price') }} f
join {{ ref('dim_market') }} m using (market_id)
join {{ ref('dim_crop') }} c using (crop_id)
join {{ ref('dim_date') }} d using (date_key)
where not f.is_outlier
group by all
