{#- Like dbt_utils.unique_combination_of_columns, written here so the
    project has no package dependency. -#}
{% test unique_combination(model, columns) %}
select {{ columns | join(', ') }}, count(*) as n
from {{ model }}
group by {{ columns | join(', ') }}
having count(*) > 1
{% endtest %}
