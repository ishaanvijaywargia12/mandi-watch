select * from {{ ref('fct_daily_price') }} where arrival_date > current_date + 1
