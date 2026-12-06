"""One-off rainfall history for the producing districts (Open-Meteo ERA5, ~8 requests)."""
import json
import sys
from datetime import date
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from mandi import config, weather  # noqa: E402

START = date(2015, 1, 1)


def main() -> None:
    end = date.today().replace(day=1)  # whole months only
    df = weather.fetch_all(START, end)
    report = weather.check_rainfall(df)
    print(report)
    out = config.LAKE / "rainfall_history"
    out.mkdir(parents=True, exist_ok=True)
    df.to_parquet(out / "rainfall.parquet", index=False)
    config.DQ_REPORTS.mkdir(parents=True, exist_ok=True)
    (config.DQ_REPORTS / "rainfall_history.json").write_text(json.dumps(report))


if __name__ == "__main__":
    main()
