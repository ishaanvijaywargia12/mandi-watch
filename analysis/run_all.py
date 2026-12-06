"""Run the pre-registered analysis against the warehouse.

  python -m analysis.run_all --phase power   # placebos + MDE only (commit this first)
  python -m analysis.run_all --phase main    # H1-H4, event studies, Holm, E1-E5, rainfall test

Outputs go to results/analysis/.
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path

import duckdb
import numpy as np
import pandas as pd

from analysis import did, rainfall
from mandi import config, weather

OUT = config.RESULTS / "analysis"
ALPHA, M = 0.05, len(did.PRIMARY)

EXPLORATORY = [
    did.Event("E1", "Onion", "Potato", "2020-03-15", expected_sign=+1, primary=False),
    did.Event("E2", "Onion", "Potato", "2021-01-01", expected_sign=+1, primary=False),
    did.Event("E3", "Onion", "Potato", "2024-05-04", expected_sign=+1, primary=False),
]


def load_panel(db: Path) -> pd.DataFrame:
    con = duckdb.connect(str(db), read_only=True)
    df = con.execute("select market_id, state, commodity, week_start, modal_price "
                     "from mart_weekly_market_price").df()
    df["week_start"] = pd.to_datetime(df["week_start"])
    return df


def jsonable(x):
    if isinstance(x, dict):
        return {str(k): jsonable(v) for k, v in x.items()}
    if isinstance(x, (list, tuple)):
        return [jsonable(v) for v in x]
    if isinstance(x, (np.bool_, bool)):
        return bool(x)
    if isinstance(x, (np.floating, float)):
        return None if np.isnan(x) else round(float(x), 6)
    if isinstance(x, (np.integer,)):
        return int(x)
    if isinstance(x, pd.Timestamp):
        return str(x.date())
    return x


def phase_power(panel: pd.DataFrame) -> dict:
    data_end = panel["week_start"].max()
    by_crop: dict[str, list] = {}
    for ev in did.PRIMARY:
        for d in did.placebo_dates(ev, data_end=data_end):
            r = did.estimate(did.window_gap(panel, ev, did.week_of(d)))
            by_crop.setdefault(ev.treated, []).append({"event": ev.id, "placebo_date": d, **r})
    out = {}
    for crop, rows in by_crop.items():
        betas = np.array([r["beta"] for r in rows if not np.isnan(r["beta"])])
        sd = float(np.std(betas, ddof=1)) if len(betas) >= 2 else np.nan
        out[crop] = {
            "placebos": rows, "n_placebos": len(betas), "sd_placebo_beta": sd,
            "median_model_se": float(np.nanmedian([r["se"] for r in rows])),
            "mde_log_alpha_0.05": did.mde(sd, 0.05), "mde_log_alpha_holm": did.mde(sd, ALPHA / M),
            "mde_pct_alpha_0.05": float(np.expm1(did.mde(sd, 0.05))),
            "mde_pct_alpha_holm": float(np.expm1(did.mde(sd, ALPHA / M))),
        }
    return out


def phase_main(panel: pd.DataFrame, power: dict, db: Path) -> dict:
    res: dict = {"primary": {}, "exploratory": {}}
    for ev in did.PRIMARY:
        g = did.window_gap(panel, ev)
        est, es = did.estimate(g), did.event_study(g)
        crop_mde = power.get(ev.treated, {}).get("mde_log_alpha_holm", np.nan)
        res["primary"][ev.id] = {
            "event": vars(ev), **est, "lead_F_p": es["lead_F_p"],
            "pretrend_violated": bool(es["lead_F_p"] < 0.05) if not np.isnan(es["lead_F_p"]) else None,
            "below_mde": bool(abs(est["beta"]) < crop_mde) if not np.isnan(est["beta"]) else None,
            "event_study": es["coefs"],
            "E4_maharashtra": did.estimate(did.window_gap(panel, ev, state_filter=lambda s: s == "Maharashtra")),
            "E4_other_states": did.estimate(did.window_gap(panel, ev, state_filter=lambda s: s != "Maharashtra")),
            "E5_triple_difference": did.triple_difference(panel, ev),
        }
    adj = did.holm({k: v["p"] for k, v in res["primary"].items()}, ALPHA)
    for k, v in adj.items():
        res["primary"][k].update(p_holm=v["p_holm"], reject_holm=v["reject"])
    for ev in EXPLORATORY:
        g = did.window_gap(panel, ev)
        res["exploratory"][ev.id] = {"event": vars(ev), **did.estimate(g),
                                     "lead_F_p": did.event_study(g)["lead_F_p"]}
    res["rainfall"] = rainfall_tests(db)
    return res


def rainfall_tests(db: Path) -> dict:
    con = duckdb.connect(str(db), read_only=True)
    prices = con.execute("""
        select c.commodity, date_trunc('month', f.arrival_date)::date as month_start,
               median(f.modal_price) as price, count(distinct f.market_id) as n_markets
        from fct_daily_price f join dim_crop c using (crop_id)
        where not f.is_outlier and c.commodity in ('Onion', 'Tomato')
        group by all""").df()
    rain = con.execute("select district, month_start, rain_mm, anomaly from mart_monthly_rainfall_anomaly").df()
    rain["month_start"] = pd.to_datetime(rain["month_start"])
    # standardised anomaly (deviation 1): z-score within district x calendar month
    grp = rain.groupby([rain["district"], rain["month_start"].dt.month])["rain_mm"]
    rain["z"] = (rain["rain_mm"] - grp.transform("mean")) / grp.transform("std")
    out, pvals = {}, {}
    for crop, districts in weather.CROP_DISTRICTS.items():
        p = prices[prices["commodity"] == crop].set_index(pd.to_datetime(prices.loc[prices["commodity"] == crop, "month_start"]))["price"]
        r = rain[rain["district"].isin(districts)].groupby("month_start")
        primary = rainfall.granger(rainfall.build_frame(p, r["anomaly"].mean()))
        robust = rainfall.granger(rainfall.build_frame(p, r["z"].mean()))
        out[crop] = {"primary_pct_anomaly": primary, "robust_z_anomaly": robust}
        pvals[crop] = primary["p"]
    for crop, v in did.holm(pvals, ALPHA).items():
        out[crop]["primary_pct_anomaly"].update(p_holm=v["p_holm"], reject_holm=v["reject"])
    return out


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--phase", choices=["power", "main"], required=True)
    ap.add_argument("--db", type=Path, default=config.WAREHOUSE)
    args = ap.parse_args()
    OUT.mkdir(parents=True, exist_ok=True)
    panel = load_panel(args.db)
    if args.phase == "power":
        power = phase_power(panel)
        (OUT / "power.json").write_text(json.dumps(jsonable(power), indent=2))
        for crop, v in power.items():
            print(crop, {k: v[k] for k in v if k != "placebos"})
        return
    power = json.loads((OUT / "power.json").read_text())
    res = phase_main(panel, power, args.db)
    (OUT / "results.json").write_text(json.dumps(jsonable(res), indent=2))
    from analysis.report import write_report
    write_report(res, power, OUT)


if __name__ == "__main__":
    main()
