"""Write docs/data.json for the static price explorer (docs/index.html) from the committed CSVs in results/."""
from __future__ import annotations

import csv
import json
from collections import defaultdict
from datetime import date, timedelta
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
BI = ROOT / "results" / "bi"
NAMES = {"Bengal Gram(Gram)(Whole)": "Gram"}
MODEL = "gbm"


def rows(path: Path) -> list[dict]:
    with path.open() as f:
        return list(csv.DictReader(f))


def main() -> None:
    crops: dict[str, dict] = defaultdict(lambda: {"weeks": []})
    for r in sorted(rows(BI / "national_weekly.csv"), key=lambda r: r["week_start"]):
        c = crops[NAMES.get(r["commodity"], r["commodity"])]
        c["hi"] = r["crop_name_hi"]
        c["weeks"].append([r["week_start"], *(round(float(r[k])) for k in ("modal_price", "p25_price", "p75_price")), int(r["n_markets"])])
    for r in rows(BI / "latest_forecast.csv"):
        crops[r["crop"]].setdefault("forecast", []).append([r["target_week"], int(r["forecast"])])
        crops[r["crop"]]["alert_hi"] = r["alert_hi"]
    for r in rows(BI / "forecast_backtest.csv"):
        if r["model"] == MODEL and r["h"] == "4":
            week = (date.fromisoformat(r["origin"]) + timedelta(weeks=4)).isoformat()
            crops[r["crop"]].setdefault("backtest", []).append([week, round(float(r["actual"])), round(float(r["forecast"]))])
    for crop in ("onion", "tomato"):
        acc = {r["model"]: float(r["mae"]) for r in rows(ROOT / "results" / "forecast" / f"accuracy_{crop}.csv") if r["h"] == "4"}
        crops[crop.title()]["mae4"] = {k: round(v) for k, v in acc.items()}
    out = ROOT / "docs" / "data.json"
    out.write_text(json.dumps(crops, ensure_ascii=False, separators=(",", ":")))
    print(f"{out.relative_to(ROOT)}: {len(crops)} crops, {out.stat().st_size / 1e3:.0f} KB")


if __name__ == "__main__":
    main()
