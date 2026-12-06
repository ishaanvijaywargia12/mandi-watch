"""Download AGMARKNET history from data.gov.in, one commodity at a time (10,000-row pages).

Resumable: each slice is a folder of page files; rerunning skips finished pages.
Usage: python scripts/backfill_prices.py [--commodity Onion] [--delay 1.0]
"""
import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from mandi import config, datagov  # noqa: E402



def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--commodity", action="append", help="default: all in config")
    ap.add_argument("--delay", type=float, default=2.0, help="seconds between pages")
    ap.add_argument("--limit", type=int, default=10000, help="records per page")
    args = ap.parse_args()
    key = config.api_key()
    for commodity in args.commodity or config.COMMODITIES:
        # One slice per commodity, no state filter: state names change over time
        # (e.g. "Keralam" in the current feed), and a filter would silently miss rows.
        out = config.RAW / "historical" / f"commodity={commodity}"
        n = datagov.land_pages(config.RESOURCE_HISTORICAL, {"Commodity": commodity},
                               out, key, limit=args.limit, delay=args.delay, compress=True)
        print(f"{commodity:>28} +{n} records", flush=True)


if __name__ == "__main__":
    main()
