"""Data-quality checks, run on every ingestion batch.

The row-level rules are SQL expressions so the same text runs in DuckDB (daily DAG),
in Spark (historical load, via F.expr) and in dbt staging, so there is one source of truth.

Severity:
  * error   -> the run fails (empty batch, missing columns, every row invalid)
  * warning -> recorded in the report; bad rows are flagged, not silently dropped
"""
from __future__ import annotations

import json
from datetime import date
from pathlib import Path

import duckdb
import pandas as pd

from mandi.normalise import CLEAN_COLUMNS

# Row-level validity rules: name -> SQL boolean that is TRUE when the row is BAD.
ROW_RULES = {
    "modal_missing_or_nonpositive": "modal_price IS NULL OR modal_price <= 0",
    "min_gt_max": "min_price IS NOT NULL AND max_price IS NOT NULL AND min_price > max_price",
    "modal_outside_min_max": (
        "min_price IS NOT NULL AND max_price IS NOT NULL AND min_price > 0 "
        "AND (modal_price < min_price OR modal_price > max_price)"
    ),
    # Above Rs 1,00,000 per quintal is not plausible for any tracked crop.
    "modal_implausibly_high": "modal_price > 100000",
}

# The grain of one price observation. Two rows sharing it are duplicates.
GRAIN = ["arrival_date", "state", "district", "market_key", "commodity", "variety", "grade"]

# A row whose price is >10x or <1/10 of that crop's median on the same day is an outlier
# (matches the pre-registered exclusion rule, which uses the weekly median in dbt).
OUTLIER_RATIO = 10.0


def bad_row_sql() -> str:
    """SQL boolean that is TRUE when any row rule fails."""
    return " OR ".join(f"({rule})" for rule in ROW_RULES.values())


class DataQualityError(RuntimeError):
    pass


def run_checks(batch: pd.DataFrame, expected_markets: pd.DataFrame | None = None) -> dict:
    """Check one batch of clean rows. `expected_markets` (columns state, market_key,
    commodity) lists markets that normally report; those absent today are 'missing'."""
    missing_cols = sorted(set(CLEAN_COLUMNS) - set(batch.columns))
    if missing_cols:
        raise DataQualityError(f"missing columns: {missing_cols}")
    if batch.empty:
        raise DataQualityError("empty batch")

    con = duckdb.connect()
    con.register("batch", batch)

    def scalar(sql: str) -> int:
        return int(con.execute(sql).fetchall()[0][0])

    report: dict = {"rows": len(batch), "checks": {}}

    for name, rule in ROW_RULES.items():
        report["checks"][name] = scalar(f"SELECT count(*) FROM batch WHERE {rule}")

    grain = ", ".join(GRAIN)
    report["checks"]["duplicate_rows"] = scalar(f"SELECT coalesce(sum(n - 1), 0) FROM "
        f"(SELECT count(*) n FROM batch GROUP BY {grain}) WHERE n > 1")

    # Same market reporting different prices for the same grain = conflicting duplicates.
    report["checks"]["conflicting_duplicates"] = scalar(f"SELECT count(*) FROM (SELECT {grain} FROM batch GROUP BY {grain} "
        f"HAVING count(DISTINCT modal_price) > 1)")

    report["checks"]["price_outliers_vs_daily_median"] = scalar(f"""
        WITH m AS (SELECT arrival_date, commodity, median(modal_price) med
                   FROM batch WHERE modal_price > 0 GROUP BY ALL)
        SELECT count(*) FROM batch b JOIN m USING (arrival_date, commodity)
        WHERE b.modal_price > {OUTLIER_RATIO} * m.med OR b.modal_price < m.med / {OUTLIER_RATIO}
    """)

    # Normalisation: how many raw spellings collapsed onto the same key.
    report["checks"]["market_names_merged"] = scalar("SELECT coalesce(sum(n - 1), 0) FROM (SELECT count(DISTINCT market) n "
        "FROM batch GROUP BY state, district, market_key)")

    if expected_markets is not None and not expected_markets.empty:
        con.register("expected", expected_markets)
        missing = con.execute("""
            SELECT e.state, e.market_key, e.commodity FROM expected e
            ANTI JOIN batch b USING (state, market_key, commodity)
            ORDER BY ALL""").fetchdf()
        report["checks"]["missing_markets"] = len(missing)
        report["missing_markets_sample"] = missing.head(20).to_dict("records")

    dates = sorted({str(d) for d in batch["arrival_date"]})
    report["arrival_dates"] = dates

    bad = report["checks"]["modal_missing_or_nonpositive"]
    if bad == len(batch):
        raise DataQualityError("every row has a missing or non-positive modal price")
    return report


def write_report(report: dict, run_date: date, name: str = "prices") -> Path:
    from mandi import config
    config.DQ_REPORTS.mkdir(parents=True, exist_ok=True)
    path = config.DQ_REPORTS / f"{name}_{run_date.isoformat()}.json"
    path.write_text(json.dumps(report, indent=2, default=str))
    return path
