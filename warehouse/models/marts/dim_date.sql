-- One row per calendar day covering all price and rainfall data.
with bounds as (
    select least(min_p, min_r) as d0, greatest(max_p, max_r) as d1 from (
        select (select min(arrival_date) from {{ ref('stg_prices') }}) as min_p,
               (select max(arrival_date) from {{ ref('stg_prices') }}) as max_p,
               (select min(obs_date) from {{ ref('stg_rainfall') }}) as min_r,
               (select max(obs_date) from {{ ref('stg_rainfall') }}) as max_r)
),
days as (
    select cast(unnest(generate_series(d0, d1, interval 1 day)) as date) as date_day from bounds
)
select
    cast(strftime(date_day, '%Y%m%d') as integer) as date_key,
    date_day,
    year(date_day) as year,
    month(date_day) as month,
    strftime(date_day, '%b') as month_name,
    cast(date_trunc('week', date_day) as date) as week_start,   -- ISO week, Monday start
    isoyear(date_day) as iso_year,
    week(date_day) as iso_week,
    dayofweek(date_day) as day_of_week,                          -- 0 = Sunday
    case when month(date_day) between 6 and 9 then 'monsoon (Jun-Sep)'
         when month(date_day) between 10 and 11 then 'post-monsoon'
         when month(date_day) in (12, 1, 2) then 'winter'
         else 'summer' end as season
from days
