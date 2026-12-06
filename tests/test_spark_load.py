"""Runs the real PySpark job on the fixture (local mode, ~20 s)."""
import json
import subprocess
import sys
from pathlib import Path

import pandas as pd
import pytest

ROOT = Path(__file__).resolve().parents[1]


@pytest.mark.slow
def test_historical_load_on_fixture(tmp_path):
    out, report = tmp_path / "lake", tmp_path / "report.json"
    subprocess.run([sys.executable, str(ROOT / "spark/historical_load.py"),
                    "--raw", str(ROOT / "tests/fixtures/historical"),
                    "--out", str(out), "--report", str(report)],
                   check=True, capture_output=True)
    r = json.loads(report.read_text())
    assert r["rows_read"] == 8
    assert r["rows_unparseable"] == 1
    assert r["duplicate_rows_dropped"] == 1           # repeated Lasalgaon 03/01 row
    assert r["rows_written"] == 6
    assert r["market_spellings_merged"] == 1          # "Lasalgaon APMC" + "Lasalgaon"
    df = pd.read_parquet(out)
    assert set(df["market_key"]) == {"lasalgaon", "pune", "pune moshi"}
    bad = df[df["dq_bad"]].set_index("modal_price")["dq_reasons"].to_dict()
    assert bad[0.0].startswith("modal_missing_or_nonpositive")
    assert "min_gt_max" in bad[2200.0]
    assert bad[2600.0] == "modal_outside_min_max"
    na = df[df["modal_price"] == 1750.0].iloc[0]   # real feed sends "NA" for missing prices
    assert pd.isna(na["min_price"]) and not na["dq_bad"]
    assert "commodity" in df.columns and set(df["commodity"]) == {"Onion"}
