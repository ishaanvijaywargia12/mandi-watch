"""Download AGMARKNET history from data.gov.in, one (commodity, state) slice at a time.

Resumable: each slice is a folder of page files; rerunning skips finished pages.
Usage: python scripts/backfill_prices.py [--commodity Onion] [--delay 1.0]
"""
import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from mandi import config, datagov  # noqa: E402

STATES = [
    "Maharashtra", "Karnataka", "Madhya Pradesh", "Gujarat", "Rajasthan", "Uttar Pradesh",
    "Andhra Pradesh", "Telangana", "Tamil Nadu", "Kerala", "West Bengal", "Odisha",
    "Bihar", "Punjab", "Haryana", "NCT of Delhi", "Himachal Pradesh", "Uttarakhand",
    "Chattisgarh", "Jharkhand", "Assam", "Tripura", "Jammu and Kashmir", "Goa",
]


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--commodity", action="append", help="default: all in config")
    ap.add_argument("--state", action="append", help="default: STATES")
    ap.add_argument("--delay", type=float, default=1.0, help="seconds between pages")
    args = ap.parse_args()
    key = config.api_key()
    for commodity in args.commodity or config.COMMODITIES:
        for state in args.state or STATES:
            out = config.RAW / "historical" / f"commodity={commodity}" / f"state={state}"
            n = datagov.land_pages(config.RESOURCE_HISTORICAL,
                                   {"Commodity": commodity, "State": state},
                                   out, key, delay=args.delay)
            print(f"{commodity:>28} | {state:<20} +{n} records", flush=True)


if __name__ == "__main__":
    main()
