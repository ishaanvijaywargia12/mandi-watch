"""Daily rainfall for the producing districts (Open-Meteo ERA5 archive, CC BY 4.0).

The archive lags real time by a few days, so each run re-fetches the last 10 days
and overwrites them; the result is idempotent.
"""
import sys
from datetime import date, datetime, timedelta
from pathlib import Path

from airflow.sdk import dag, task

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))


@dag(schedule="0 6 * * *", start_date=datetime(2026, 12, 1), catchup=False,
     default_args={"retries": 2}, tags=["mandi-watch"])
def weather_daily():

    @task
    def fetch_and_write(ds: str = None) -> dict:
        import json
        from mandi import config, weather
        end = date.fromisoformat(ds) - timedelta(days=5)
        df = weather.fetch_all(end - timedelta(days=10), end)
        report = weather.check_rainfall(df)
        if report["negative_rain"] or report["duplicate_days"]:
            raise ValueError(f"rainfall DQ failed: {report}")
        out = config.LAKE / "rainfall_daily" / f"run={ds}"
        out.mkdir(parents=True, exist_ok=True)
        df.to_parquet(out / "rainfall.parquet", index=False)
        config.DQ_REPORTS.mkdir(parents=True, exist_ok=True)
        (config.DQ_REPORTS / f"rainfall_{ds}.json").write_text(json.dumps(report))
        return report

    fetch_and_write()


weather_daily()
