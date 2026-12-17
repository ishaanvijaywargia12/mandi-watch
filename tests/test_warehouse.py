"""End-to-end on synthetic fixtures: Spark load + daily DQ step -> dbt build (all dbt tests)."""
import os
import subprocess
import sys
from datetime import date
from pathlib import Path

import duckdb
import pandas as pd
import pytest

ROOT = Path(__file__).resolve().parents[1]
DBT = Path(sys.executable).with_name("dbt")


@pytest.mark.slow
def test_fixture_pipeline_builds_warehouse(tmp_path, monkeypatch):
    lake = tmp_path / "lake"
    subprocess.run([sys.executable, str(ROOT / "spark/historical_load.py"),
                    "--raw", str(ROOT / "tests/fixtures/historical"),
                    "--out", str(lake / "prices_history"),
                    "--report", str(tmp_path / "r.json")], check=True, capture_output=True)

    from mandi import config, ingest
    monkeypatch.setattr(config, "LAKE", lake)
    monkeypatch.setattr(config, "DQ_REPORTS", tmp_path / "dq")
    ingest.process(date(2026, 12, 5), ROOT / "tests/fixtures/daily")

    (lake / "rainfall_history").mkdir()
    days = pd.date_range("2024-01-01", "2024-02-29").date
    pd.DataFrame({"obs_date": days, "state": "Maharashtra", "district": "Nashik",
                  "rain_mm": 1.0, "source": "fixture"}).to_parquet(
        lake / "rainfall_history" / "rainfall.parquet")

    db = tmp_path / "w.duckdb"
    env = {**os.environ, "MANDI_DUCKDB": str(db)}
    run = subprocess.run([str(DBT), "--no-use-colors", "build", "--project-dir", "warehouse",
                          "--profiles-dir", "warehouse", "--vars", f"{{lake: {lake}}}"],
                         cwd=ROOT, env=env, capture_output=True, text=True)
    assert run.returncode == 0, run.stdout[-3000:]
    assert "ERROR=0" in run.stdout

    con = duckdb.connect(str(db), read_only=True)
    q = lambda sql: con.execute(sql).fetchall()  # noqa: E731
    assert q("select count(*) from fct_daily_price") == [(6,)]   # 6 rows the Spark fixture load writes
    assert q("select n_spellings from dim_market where market_key = 'bengaluru'") == [(2,)]
    assert q("select count(*) from mart_monthly_rainfall_anomaly") == [(2,)]
