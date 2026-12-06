"""Tableau Public extract + Hindi alerts.

Tableau Public (free) reads CSV, so everything is exported as flat CSVs in results/bi/:
  weekly_market_prices.csv  market x crop x week, with state/district (map + filters)
  national_weekly.csv       national median + IQR + n_markets per crop-week
  forecast_backtest.csv     rolling-origin predictions vs actuals (from make forecast)
  latest_forecast.csv       today's 1-4 week forecast per crop + Hindi alert text
  rainfall_monthly.csv      district monthly rainfall and anomaly
"""
from __future__ import annotations

import json
from pathlib import Path

import duckdb
import pandas as pd

from bi.alerts import alert_text, calm_text
from forecasting import evaluate, models
from mandi import config

OUT = config.RESULTS / "bi"


def best_model(crop: str) -> str:
    """Lowest 4-week-ahead MAE in the backtest (a non-naive model must earn its place)."""
    acc = pd.read_csv(config.RESULTS / "forecast" / f"accuracy_{crop.lower()}.csv")
    return acc[acc["h"] == 4].sort_values("mae").iloc[0]["model"]


def latest_forecasts(db: Path) -> pd.DataFrame:
    con = duckdb.connect(str(db), read_only=True)
    hindi = dict(con.execute("select commodity, crop_name_hi from dim_crop").fetchall())
    rows = []
    for crop in evaluate.CROPS:
        y = evaluate.contiguous_tail(evaluate.load_series(db, crop).dropna())
        name = best_model(crop)
        fc = models.MODELS[name](y, evaluate.HORIZONS)
        spikes = pd.read_csv(config.RESULTS / "forecast" / f"spikes_{crop.lower()}.csv").set_index("model")
        hits, n_sp = int(spikes.loc[name, "hits"]), int(spikes.loc[name, "actual_spikes"])
        now = float(y.iloc[-1])
        alert = alert_text(hindi[crop], now, fc[-1], hits, n_sp)
        for h, v in enumerate(fc, 1):
            rows.append({"crop": crop, "crop_hi": hindi[crop], "model": name,
                         "as_of_week": y.index[-1].date(), "h_weeks": h,
                         "target_week": (y.index[-1] + pd.Timedelta(weeks=h)).date(),
                         "price_now": round(now), "forecast": round(float(v)),
                         "spike_alert": alert is not None,
                         "alert_hi": alert or calm_text(hindi[crop], now, fc[-1])})
    return pd.DataFrame(rows)


def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    db = config.WAREHOUSE
    con = duckdb.connect(str(db), read_only=True)
    con.execute("select * from mart_weekly_market_price").df().to_csv(OUT / "weekly_market_prices.csv", index=False)
    con.execute("select * from mart_national_weekly_price").df().to_csv(OUT / "national_weekly.csv", index=False)
    con.execute("select * from mart_monthly_rainfall_anomaly").df().to_csv(OUT / "rainfall_monthly.csv", index=False)
    preds = pd.concat(pd.read_csv(p) for p in (config.RESULTS / "forecast").glob("predictions_*.csv"))
    preds.to_csv(OUT / "forecast_backtest.csv", index=False)
    latest = latest_forecasts(db)
    latest.to_csv(OUT / "latest_forecast.csv", index=False)
    alerts = latest[latest["h_weeks"] == 4][["crop", "as_of_week", "spike_alert", "alert_hi"]]
    (OUT / "alerts_hi.json").write_text(json.dumps(alerts.assign(as_of_week=alerts["as_of_week"].astype(str),
                                                                 spike_alert=alerts["spike_alert"].astype(bool)).to_dict("records"),
                                                   ensure_ascii=False, indent=2))
    print(alerts.to_string(index=False))


if __name__ == "__main__":
    main()
