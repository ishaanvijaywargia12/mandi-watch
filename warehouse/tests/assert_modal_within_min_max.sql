-- Staging removes rows whose modal price lies outside [min, max]; none may reach the fact.
select * from {{ ref('fct_daily_price') }}
where min_price > 0 and max_price > 0
  and (modal_price < min_price or modal_price > max_price)
