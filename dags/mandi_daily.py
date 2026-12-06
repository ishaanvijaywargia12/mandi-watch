"""Daily AGMARKNET price ingestion.

land (API -> raw JSON) >> check_and_write (clean, DQ, Parquet) >> dbt_build (warehouse)

A DQ *error* (empty batch, schema change, every price invalid) fails the run, so
nothing bad reaches the warehouse. Warnings are written to data/dq/ and the run continues.
"""
import subprocess
import sys
from datetime import date, datetime
from pathlib import Path

from airflow.sdk import dag, task

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))


@dag(schedule="30 20 * * *",  # 20:30 IST-ish; markets finish reporting by evening
     start_date=datetime(2026, 12, 1), catchup=False, max_active_runs=1,
     default_args={"retries": 2}, tags=["mandi-watch"])
def mandi_daily():

    @task
    def land(ds: str = None) -> str:
        from mandi import ingest
        return str(ingest.land_today(date.fromisoformat(ds)))

    @task
    def check_and_write(raw_folder: str, ds: str = None) -> dict:
        from mandi import ingest
        report = ingest.process(date.fromisoformat(ds), Path(raw_folder))
        print("DQ report:", report["checks"])
        return report["checks"]

    @task
    def dbt_build() -> None:
        dbt = ROOT / ".venv" / "bin" / "dbt"  # dbt lives in the main venv
        subprocess.run([str(dbt), "build", "--project-dir", str(ROOT / "warehouse"),
                        "--profiles-dir", str(ROOT / "warehouse")], check=True, cwd=ROOT)

    check_and_write(land()) >> dbt_build()


mandi_daily()
