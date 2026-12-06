"""Smoke test: both analysis phases run end-to-end on a SYNTHETIC warehouse."""
import json

import duckdb
import numpy as np
import pandas as pd

from analysis import run_all
from mandi import weather


def make_db(path):
    rng = np.random.default_rng(0)
    weeks = pd.date_range("2018-01-01", "2026-06-29", freq="W-MON")
    rows = []
    for m in range(12):
        for c, base in (("Onion", 7.3), ("Potato", 7.0), ("Wheat", 7.6), ("Bengal Gram(Gram)(Whole)", 8.4)):
            lp = base + rng.normal(0, 0.03, len(weeks)).cumsum() * 0.3
            rows.append(pd.DataFrame({"market_id": f"m{m}", "state": "Maharashtra" if m < 4 else "Gujarat",
                                      "commodity": c, "week_start": weeks, "modal_price": np.exp(lp)}))
    panel = pd.concat(rows)
    days = pd.date_range("2018-01-01", "2026-06-30", freq="D")
    fct = pd.DataFrame({"crop_id": np.repeat(["on", "to"], len(days)), "market_id": "m0",
                        "arrival_date": np.tile(days, 2), "is_outlier": False,
                        "modal_price": np.exp(7 + rng.normal(0, 0.02, 2 * len(days)).cumsum() * 0.1)})
    crop = pd.DataFrame({"crop_id": ["on", "to"], "commodity": ["Onion", "Tomato"]})
    months = pd.date_range("2018-01-01", "2026-06-01", freq="MS")
    dists = sorted({d for ds in weather.CROP_DISTRICTS.values() for d in ds})
    rain = pd.DataFrame([{"district": d, "month_start": mo, "rain_mm": float(rng.gamma(2, 30)),
                          "anomaly": float(rng.normal(0, 0.5))} for d in dists for mo in months])
    con = duckdb.connect(str(path))
    for name, df in (("mart_weekly_market_price", panel), ("fct_daily_price", fct),
                     ("dim_crop", crop), ("mart_monthly_rainfall_anomaly", rain)):
        con.register("df", df)
        con.execute(f"create table {name} as select * from df")
        con.unregister("df")
    con.close()


def test_runner_both_phases(tmp_path, monkeypatch):
    db = tmp_path / "w.duckdb"
    make_db(db)
    monkeypatch.setattr(run_all, "OUT", tmp_path / "out")
    for phase in ("power", "main"):
        monkeypatch.setattr("sys.argv", ["x", "--phase", phase, "--db", str(db)])
        run_all.main()
    power = json.loads((tmp_path / "out/power.json").read_text())
    assert power["Onion"]["n_placebos"] >= 4 and power["Wheat"]["n_placebos"] >= 2
    res = json.loads((tmp_path / "out/results.json").read_text())
    assert set(res["primary"]) == {"H1", "H2", "H3", "H4"}
    assert all(v["n_markets"] == 12 for v in res["primary"].values())
    assert set(res["rainfall"]) == {"Onion", "Tomato"}
    report = (tmp_path / "out/REPORT.md").read_text()
    assert "H3" in report and (tmp_path / "out/event_study_H1.png").exists()
