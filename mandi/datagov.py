"""Small client for the data.gov.in Open Data API.

Only the documented API host (api.data.gov.in) is used, never the website.
Requests are paged, retried with backoff on 429/5xx, and spaced out by a polite delay.
"""
from __future__ import annotations

import json
import time
from pathlib import Path
from typing import Iterator

import requests

from mandi import config

USER_AGENT = "mandi-watch/0.1 (portfolio data project)"


class ApiError(RuntimeError):
    pass


def fetch_page(resource: str, filters: dict[str, str], offset: int, limit: int,
               key: str, session: requests.Session | None = None,
               retries: int = 5, backoff: float = 5.0) -> dict:
    """Fetch one page. Returns the parsed JSON body (with a `records` list)."""
    params = {"api-key": key, "format": "json", "offset": offset, "limit": limit}
    for field, value in filters.items():
        params[f"filters[{field}]"] = value
    http = session or requests.Session()
    for attempt in range(retries):
        resp = http.get(f"{config.API_BASE}/{resource}", params=params,
                        headers={"User-Agent": USER_AGENT}, timeout=60)
        if resp.status_code == 200:
            body = resp.json()
            if "records" not in body:
                raise ApiError(f"unexpected body: {str(body)[:200]}")
            return body
        if resp.status_code in (429, 500, 502, 503, 504):
            time.sleep(backoff * 2 ** attempt)
            continue
        raise ApiError(f"HTTP {resp.status_code}: {resp.text[:200]}")
    raise ApiError(f"gave up after {retries} attempts (offset={offset})")


def iter_pages(resource: str, filters: dict[str, str], key: str, limit: int = 1000,
               delay: float = 1.0, start_offset: int = 0) -> Iterator[tuple[int, dict]]:
    """Yield (offset, page) until a short page signals the end."""
    offset = start_offset
    with requests.Session() as http:
        while True:
            page = fetch_page(resource, filters, offset, limit, key, session=http)
            yield offset, page
            if len(page["records"]) < limit:
                return
            offset += limit
            time.sleep(delay)


def land_pages(resource: str, filters: dict[str, str], out_dir: Path, key: str,
               limit: int = 1000, delay: float = 1.0) -> int:
    """Write each page to out_dir/offset=NNNNNNN.json. Resumable: pages already
    on disk are skipped. Returns the number of records landed in this call."""
    out_dir.mkdir(parents=True, exist_ok=True)
    done = sorted(out_dir.glob("offset=*.json"))
    start = 0
    if done:
        last_records = json.loads(done[-1].read_text())
        if len(last_records) < limit:
            return 0  # this slice was already fully downloaded
        start = int(done[-1].stem.split("=")[1]) + limit
    n = 0
    for offset, page in iter_pages(resource, filters, key, limit, delay, start):
        (out_dir / f"offset={offset:07d}.json").write_text(json.dumps(page["records"]))
        n += len(page["records"])
    return n
