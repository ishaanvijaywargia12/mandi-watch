{#- Read Parquet files matching `pattern`. If no file matches yet (e.g. the daily DAG
    has not run), return zero rows with the given column types instead of failing.
    with_filename=true adds a `filename` column (the source file path). -#}
{% macro parquet_or_empty(pattern, columns, with_filename=false) %}
  {%- set n = 0 -%}
  {%- if execute -%}
    {%- set n = run_query("select count(*) from glob('" ~ pattern ~ "')").columns[0].values()[0] -%}
  {%- endif -%}
  {%- if n > 0 -%}
    (select * from read_parquet('{{ pattern }}', union_by_name = true,
                                hive_partitioning = false, filename = {{ with_filename }}))
  {%- else -%}
    (select {% for name, type in columns.items() %}cast(null as {{ type }}) as {{ name }}, {% endfor %}
            cast(null as varchar) as filename
     where false)
  {%- endif -%}
{% endmacro %}
