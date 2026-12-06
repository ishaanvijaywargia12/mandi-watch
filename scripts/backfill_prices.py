"""Download AGMARKNET history from data.gov.in, one commodity at a time (10,000-row pages).

Resumable: each slice is a folder of page files; rerunning skips finished pages.
Usage: python scripts/backfill_prices.py [--commodity Onion] [--delay 1.0]
"""
import argparse
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from mandi import config, datagov  # noqa: E402


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--commodity", action="append", help="default: all in config")
    ap.add_argument("--delay", type=float, default=2.0, help="seconds between pages")
    ap.add_argument("--limit", type=int, default=10000, help="records per page")
    ap.add_argument("--outage-wait", type=int, default=600, help="seconds to pause after repeated failures")
    ap.add_argument("--max-outages", type=int, default=12)
    args = ap.parse_args()
    key = config.api_key()
    for commodity in args.commodity or config.COMMODITIES:
        # One slice per commodity, no state filter: state names change over time
        # (e.g. "Keralam" in the current feed), and a filter would silently miss rows.
        out = config.RAW / "historical" / f"commodity={commodity}"
        for outage in range(args.max_outages + 1):
            try:
                n = datagov.land_pages(config.RESOURCE_HISTORICAL, {"Commodity": commodity},
                                       out, key, limit=args.limit, delay=args.delay, compress=True)
                print(f"{commodity:>28} +{n} records", flush=True)
                break
            except datagov.ApiError as exc:
                # The API is down for longer than fetch_page's retries cover: pause, then
                # resume from the last page on disk.
                print(f"{commodity}: {exc}; pausing {args.outage_wait}s "
                      f"({outage + 1}/{args.max_outages})", flush=True)
                time.sleep(args.outage_wait)
        else:
            sys.exit(f"{commodity}: API still failing after {args.max_outages} pauses")


if __name__ == "__main__":
    main()
