"""Rolling-origin evaluation (protocol fixed in docs/PREREGISTRATION.md section C).

For every weekly origin from FIRST_ORIGIN until 4 weeks before the data ends, each model
sees only the history up to the origin and forecasts 1-4 weeks ahead. Errors are measured
on those unseen weeks.

Usage: python -m forecasting.evaluate [--db warehouse/mandi.duckdb] [--out results/forecast]
"""
from __future__ import annotations

import argparse
import json
import time
from pathlib import Path

import duckdb
import numpy as np
import pandas as pd

from forecasting.models import MODELS, SEASON
from mandi import config

CROPS = ["Onion", "Tomato"]
HORIZONS = 4
FIRST_ORIGIN = pd.Timestamp("2024-01-01")
SPIKE_RATIO = 1.30   # price[t+4] >= 1.30 * price[t]
MIN_MARKETS = 20     # a week built from fewer markets is treated as missing


def load_series(db: Path, crop: str) -> pd.Series:
    con = duckdb.connect(str(db), read_only=True)
    df = con.execute("""select week_start, modal_price, n_markets
                        from mart_national_weekly_price where commodity = ?
                        order by week_start""", [crop]).df()
    return to_weekly(df)


def to_weekly(df: pd.DataFrame) -> pd.Series:
    """Regular Monday-weekly series. Thin weeks become gaps; gaps up to 2 weeks are
    interpolated in log space; longer gaps are not filled (and stay visible)."""
    df = df.copy()
    df.loc[df["n_markets"] < MIN_MARKETS, "modal_price"] = np.nan
    s = df.set_index(pd.to_datetime(df["week_start"]))["modal_price"].asfreq("W-MON")
    s = np.exp(np.log(s).interpolate(limit=2, limit_area="inside"))
    s.name = "price"
    return s


def contiguous_tail(s: pd.Series) -> pd.Series:
    """The longest gap-free stretch ending at the last observation."""
    gaps = s.isna()
    if not gaps.any():
        return s
    last_gap = gaps[gaps].index.max()
    return s[s.index > last_gap]


def wilson(k: int, n: int, z: float = 1.96) -> tuple[float, float]:
    if n == 0:
        return (float("nan"), float("nan"))
    p = k / n
    centre = (p + z * z / (2 * n)) / (1 + z * z / n)
    half = z * np.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / (1 + z * z / n)
    return (float(max(0.0, centre - half)), float(min(1.0, centre + half)))


def backtest(y: pd.Series, first_origin: pd.Timestamp = FIRST_ORIGIN,
             models: dict = MODELS) -> pd.DataFrame:
    rows = []
    origins = [t for t in y.index if t >= first_origin and t + pd.Timedelta(weeks=HORIZONS) <= y.index[-1]]
    for t in origins:
        hist = contiguous_tail(y[:t])
        if len(hist) < SEASON + 12 or hist.index[-1] != t:
            continue  # not enough clean history at this origin
        actual = y[t + pd.Timedelta(weeks=1): t + pd.Timedelta(weeks=HORIZONS)].to_numpy()
        for name, fn in models.items():
            pred = fn(hist, HORIZONS)
            for h in range(HORIZONS):
                rows.append({"origin": t, "model": name, "h": h + 1, "y_origin": hist.iloc[-1],
                             "actual": actual[h], "forecast": float(pred[h])})
    return pd.DataFrame(rows).dropna(subset=["actual"])


def seasonal_scale(y: pd.Series, before: pd.Timestamp) -> float:
    """MASE denominator: mean |y[t] - y[t-52]| on data before the first origin."""
    train = y[y.index < before]
    return float((train - train.shift(SEASON)).abs().mean())


def summarise(preds: pd.DataFrame, scale: float) -> tuple[pd.DataFrame, pd.DataFrame]:
    p = preds.assign(abs_err=(preds["forecast"] - preds["actual"]).abs())
    p["ape"] = p["abs_err"] / p["actual"]
    acc = (p.groupby(["model", "h"])
           .agg(n=("abs_err", "size"), mae=("abs_err", "mean"), mape=("ape", "mean"))
           .reset_index())
    acc["mase"] = acc["mae"] / scale

    h4 = p[p["h"] == HORIZONS].copy()
    h4["spike_actual"] = h4["actual"] >= SPIKE_RATIO * h4["y_origin"]
    h4["spike_pred"] = h4["forecast"] >= SPIKE_RATIO * h4["y_origin"]
    spikes = []
    for model, g in h4.groupby("model"):
        n_sp = int(g["spike_actual"].sum())
        hits = int((g["spike_actual"] & g["spike_pred"]).sum())
        alarms = int(g["spike_pred"].sum())
        lo, hi = wilson(hits, n_sp)
        spikes.append({"model": model, "origins": len(g), "actual_spikes": n_sp, "hits": hits,
                       "hit_rate": hits / n_sp if n_sp else np.nan, "hit_rate_ci95": [lo, hi],
                       "alarms": alarms, "precision": hits / alarms if alarms else np.nan})
    return acc, pd.DataFrame(spikes)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--db", type=Path, default=config.WAREHOUSE)
    ap.add_argument("--out", type=Path, default=config.RESULTS / "forecast")
    args = ap.parse_args()
    args.out.mkdir(parents=True, exist_ok=True)

    summary = {}
    for crop in CROPS:
        y = load_series(args.db, crop)
        t0 = time.time()
        preds = backtest(y)
        acc, spikes = summarise(preds, seasonal_scale(y, FIRST_ORIGIN))
        preds.assign(crop=crop).to_csv(args.out / f"predictions_{crop.lower()}.csv", index=False)
        acc.to_csv(args.out / f"accuracy_{crop.lower()}.csv", index=False)
        spikes.to_csv(args.out / f"spikes_{crop.lower()}.csv", index=False)
        summary[crop] = {
            "series_start": str(y.first_valid_index().date()), "series_end": str(y.index[-1].date()),
            "weeks_missing": int(y.isna().sum()), "origins": int(preds["origin"].nunique()),
            "runtime_s": round(time.time() - t0, 1),
            "accuracy": acc.round(4).to_dict("records"),
            "spikes": spikes.round(4).to_dict("records"),
        }
        print(crop, "\n", acc.round(3).to_string(index=False), "\n", spikes.to_string(index=False))
    (args.out / "summary.json").write_text(json.dumps(summary, indent=2, default=str))


if __name__ == "__main__":
    main()
