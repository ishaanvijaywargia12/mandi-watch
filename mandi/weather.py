"""Daily rainfall for the producing districts named in docs/PREREGISTRATION.md (section B).

Source: Open-Meteo historical weather API (ERA5 reanalysis), data licence CC BY 4.0.
One request per district covers the whole date range, so a full load is ~8 calls.
See docs/design/weather.md for why this source was chosen and the robots.txt note.
"""
from __future__ import annotations

from datetime import date

import pandas as pd
import requests

ARCHIVE_URL = "https://archive-api.open-meteo.com/v1/archive"

# (state, district) -> (lat, lon) of the district headquarters town (approximate, 2 d.p.).
DISTRICTS = {
    ("Maharashtra", "Nashik"): (20.00, 73.79),
    ("Maharashtra", "Pune"): (18.52, 73.86),
    ("Maharashtra", "Ahmednagar"): (19.09, 74.74),
    ("Andhra Pradesh", "Kurnool"): (15.83, 78.04),
    ("Karnataka", "Chitradurga"): (14.23, 76.40),
    ("Karnataka", "Kolar"): (13.14, 78.13),
    ("Andhra Pradesh", "Chittoor"): (13.22, 79.10),
    ("Karnataka", "Mysuru"): (12.30, 76.64),
}

# Which districts feed each crop's rainfall anomaly (pre-registered).
CROP_DISTRICTS = {
    "Onion": ["Nashik", "Pune", "Ahmednagar", "Kurnool", "Chitradurga"],
    "Tomato": ["Kolar", "Chittoor", "Nashik", "Pune", "Mysuru"],
}


def fetch_district(state: str, district: str, start: date, end: date) -> pd.DataFrame:
    lat, lon = DISTRICTS[(state, district)]
    resp = requests.get(ARCHIVE_URL, timeout=120, params={
        "latitude": lat, "longitude": lon,
        "start_date": start.isoformat(), "end_date": end.isoformat(),
        "daily": "precipitation_sum", "timezone": "Asia/Kolkata",
    })
    resp.raise_for_status()
    daily = resp.json()["daily"]
    return pd.DataFrame({
        "obs_date": pd.to_datetime(daily["time"]).date,
        "state": state, "district": district,
        "rain_mm": daily["precipitation_sum"],
        "source": "open-meteo-era5",
    })


def fetch_all(start: date, end: date) -> pd.DataFrame:
    frames = [fetch_district(s, d, start, end) for (s, d) in DISTRICTS]
    return pd.concat(frames, ignore_index=True)


def check_rainfall(df: pd.DataFrame) -> dict:
    """Weather DQ: negative or absurd values, gaps, duplicate days."""
    return {
        "rows": len(df),
        "null_rain": int(df["rain_mm"].isna().sum()),
        "negative_rain": int((df["rain_mm"] < 0).sum()),
        "over_500mm_day": int((df["rain_mm"] > 500).sum()),
        "duplicate_days": int(df.duplicated(["obs_date", "state", "district"]).sum()),
    }
