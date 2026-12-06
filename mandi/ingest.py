"""Daily ingestion step, called by the Airflow DAG (and runnable by hand).

fetch today's AGMARKNET prices -> land raw JSON -> clean -> DQ checks -> write Parquet.
"""
from __future__ import annotations

import json
from datetime import date, timedelta
from pathlib import Path

import duckdb
import pandas as pd

from mandi import config, datagov, dq
from mandi.normalise import CLEAN_COLUMNS, clean_record


def land_today(run_date: date, key: str | None = None) -> Path:
    """Download the 'current daily price' resource for each tracked commodity."""
    key = key or config.api_key()
    out = config.RAW / "daily" / f"date={run_date.isoformat()}"
    for commodity in config.COMMODITIES:
        datagov.land_pages(config.RESOURCE_CURRENT, {"commodity": commodity},
                           out / f"commodity={commodity}", key)
    return out


def read_raw(folder: Path) -> pd.DataFrame:
    rows = []
    for page in sorted(folder.rglob("offset=*.json")):
        rows.extend(clean_record(r) for r in json.loads(page.read_text()))
    return pd.DataFrame(rows, columns=CLEAN_COLUMNS)


def expected_markets(lake_daily: Path, run_date: date, lookback: int = 14,
                     min_share: float = 0.5) -> pd.DataFrame:
    """Markets that reported a commodity on at least half of the previous `lookback` days."""
    frames = []
    for i in range(1, lookback + 1):
        f = lake_daily / f"date={(run_date - timedelta(days=i)).isoformat()}" / "prices.parquet"
        if f.exists():
            frames.append(pd.read_parquet(f, columns=["arrival_date", "state",
                                                      "market_key", "commodity"]))
    if not frames:
        return pd.DataFrame(columns=["state", "market_key", "commodity"])
    hist = pd.concat(frames).drop_duplicates()
    days = hist.groupby(["state", "market_key", "commodity"])["arrival_date"].nunique()
    keep = days[days >= min_share * len(frames)].reset_index()
    return keep[["state", "market_key", "commodity"]]


def process(run_date: date, raw_folder: Path) -> dict:
    """Clean + check + write. Returns the DQ report (also written to data/dq/)."""
    batch = read_raw(raw_folder)
    lake_daily = config.LAKE / "daily"
    report = dq.run_checks(batch, expected_markets(lake_daily, run_date))
    batch = duckdb.sql(f"SELECT *, ({dq.bad_row_sql()}) AS dq_bad FROM batch").df()
    out = lake_daily / f"date={run_date.isoformat()}"
    out.mkdir(parents=True, exist_ok=True)
    batch.to_parquet(out / "prices.parquet", index=False)
    dq.write_report(report, run_date)
    return report
