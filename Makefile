PY      := .venv/bin/python
AFPY    := .venv-airflow/bin
DBT     := .venv/bin/dbt --no-use-colors
DBTARGS := --project-dir warehouse --profiles-dir warehouse
UV      ?= uv
export AIRFLOW_HOME := $(CURDIR)/airflow_home
export AIRFLOW__CORE__DAGS_FOLDER := $(CURDIR)/dags
export AIRFLOW__CORE__LOAD_EXAMPLES := False

.PHONY: help setup test test-fast dags-check weather-history prices-history spark-load \
        warehouse docs forecast analysis-power analysis bi all

help:            ## list targets
	@grep -E '^[a-z-]+:.*##' $(MAKEFILE_LIST) | sed 's/:.*##/ —/'

setup:           ## create both venvs (needs uv) and the Airflow metadata DB
	$(UV) venv --python 3.11 .venv && $(UV) pip install --python $(PY) -r requirements.txt
	$(UV) venv --python 3.11 .venv-airflow && $(UV) pip install --python $(AFPY)/python -r requirements-airflow.txt
	$(AFPY)/airflow db migrate

test:            ## all unit tests (includes a ~20 s local Spark job)
	$(PY) -m pytest -q

test-fast:       ## unit tests without Spark
	$(PY) -m pytest -q -m "not slow"

dags-check:      ## DAGs import without errors
	$(AFPY)/airflow dags reserialize && $(AFPY)/airflow dags list-import-errors

weather-history: ## rainfall 2015→now for the producing districts (8 API calls)
	$(PY) scripts/backfill_weather.py

prices-history:  ## AGMARKNET history from data.gov.in (needs DATA_GOV_IN_API_KEY; resumable)
	$(PY) scripts/backfill_prices.py

spark-load:      ## PySpark: raw JSON pages -> cleaned, de-duplicated Parquet lake
	$(PY) spark/historical_load.py

warehouse:       ## dbt build (models + tests) into warehouse/mandi.duckdb
	$(DBT) build $(DBTARGS)

docs:            ## dbt docs
	$(DBT) docs generate $(DBTARGS)

forecast:        ## rolling-origin forecast evaluation -> results/forecast/
	$(PY) -m forecasting.evaluate

analysis-power:  ## step 1: placebo power analysis only (commit before running `analysis`)
	$(PY) -m analysis.run_all --phase power

analysis:        ## step 2: pre-registered DiD, Holm, exploratory, Granger -> results/analysis/
	$(PY) -m analysis.run_all --phase main

bi:              ## Tableau extract + Hindi alerts -> results/bi/
	$(PY) -m bi.export

all: weather-history prices-history spark-load warehouse forecast analysis-power analysis bi test
