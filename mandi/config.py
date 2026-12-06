"""Paths and settings shared by every component."""
import os
from pathlib import Path

from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parents[1]
load_dotenv(ROOT / ".env")

DATA = Path(os.environ.get("MANDI_DATA_DIR", ROOT / "data"))
RAW = DATA / "raw"            # API responses exactly as received (JSON pages)
LAKE = DATA / "lake"          # cleaned Parquet written by Spark / the DAGs
DQ_REPORTS = DATA / "dq"      # one JSON data-quality report per run
WAREHOUSE = ROOT / "warehouse" / "mandi.duckdb"
RESULTS = ROOT / "results"

API_BASE = "https://api.data.gov.in/resource"
# AGMARKNET datasets published on data.gov.in (licence: GODL-India)
RESOURCE_CURRENT = "9ef84268-d588-465a-a308-a864a43d0070"     # today's prices only
RESOURCE_HISTORICAL = "35985678-0d79-46b4-9ed6-6f13308a1d24"  # variety-wise daily history

# Crops the project tracks: forecast targets, DiD treated crops and their controls.
COMMODITIES = ["Onion", "Tomato", "Potato", "Wheat", "Bengal Gram(Gram)(Whole)"]


def api_key() -> str:
    key = os.environ.get("DATA_GOV_IN_API_KEY", "").strip()
    if not key:
        raise RuntimeError(
            "DATA_GOV_IN_API_KEY is not set. Register at data.gov.in and add it to .env"
        )
    return key
