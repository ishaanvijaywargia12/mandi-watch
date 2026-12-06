"""Small client for the data.gov.in Open Data API.

Only the documented API host (api.data.gov.in) is used, never the website.
Requests are paged, retried with backoff on 429/5xx, and spaced out by a polite delay.
"""
from __future__ import annotations

import gzip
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
               retries: int = 5, backoff: float = 5.0, timeout: float = 180) -> dict:
    """Fetch one page. Returns the parsed JSON body (with a `records` list)."""
    last = "none"
    params = {"api-key": key, "format": "json", "offset": offset, "limit": limit}
    for field, value in filters.items():
        params[f"filters[{field}]"] = value
    http = session or requests.Session()
    for attempt in range(retries):
        try:
            resp = http.get(f"{config.API_BASE}/{resource}", params=params,
                            headers={"User-Agent": USER_AGENT}, timeout=timeout)
        except requests.RequestException as exc:
            # requests/urllib3 error messages can contain the full URL, and the URL
            # contains the API key. Log only the exception type, never its text.
            last = type(exc).__name__
            time.sleep(backoff * 2 ** attempt)
            continue
        if resp.status_code == 200:
            try:
                body = resp.json()
            except ValueError:
                body = {}
            if "records" in body:
                return body
            # The gateway sometimes wraps an upstream 503 in an HTTP 200 body
            # ({"status": "error", "message": "...503 Service Unavailable..."}): retry it.
            last = f"error body: {str(body.get('message', body))[:80]}"
            if "503" in last or "Service Unavailable" in last or not body:
                time.sleep(backoff * 2 ** attempt)
                continue
            raise ApiError(f"unexpected body: {str(body)[:200].replace(key, '***')}")
        if resp.status_code in (429, 500, 502, 503, 504):
            last = f"HTTP {resp.status_code}"
            time.sleep(backoff * 2 ** attempt)
            continue
        raise ApiError(f"HTTP {resp.status_code}: {resp.text[:200].replace(key, '***')}")
    raise ApiError(f"gave up after {retries} attempts (offset={offset}, last: {last})")


def iter_pages(resource: str, filters: dict[str, str], key: str, limit: int = 1000,
               delay: float = 1.0, start_offset: int = 0) -> Iterator[tuple[int, dict]]:
    """Yield (offset, page) until a short page signals the end."""
    offset = start_offset
    with requests.Session() as http:
        while True:
            page = fetch_page(resource, filters, offset, limit, key, session=http)
            yield offset, page
            total = int(page.get("total") or 0)
            if len(page["records"]) < limit and (not total or offset + len(page["records"]) >= total):
                return
            if not page["records"]:
                raise ApiError(f"empty page at offset {offset} but total={total}")
            offset += limit
            time.sleep(delay)


def _read_page(path: Path) -> list:
    if path.suffix == ".gz":
        with gzip.open(path, "rt") as f:
            return json.load(f)
    return json.loads(path.read_text())


def land_pages(resource: str, filters: dict[str, str], out_dir: Path, key: str,
               limit: int = 1000, delay: float = 1.0, compress: bool = False) -> int:
    """Write each page to out_dir/offset=NNNNNNNN.json[.gz]. Resumable: pages already
    on disk are skipped. Returns the number of records landed in this call."""
    out_dir.mkdir(parents=True, exist_ok=True)
    done = sorted(out_dir.glob("offset=*.json*"))
    start = 0
    if done:
        if len(_read_page(done[-1])) < limit:
            return 0  # this slice was already fully downloaded
        start = int(done[-1].name.split("=")[1].split(".")[0]) + limit
    n = 0
    for offset, page in iter_pages(resource, filters, key, limit, delay, start):
        name = out_dir / f"offset={offset:08d}.json"
        if compress:
            with gzip.open(f"{name}.gz", "wt") as f:
                json.dump(page["records"], f)
        else:
            name.write_text(json.dumps(page["records"]))
        n += len(page["records"])
        if n % (limit * 20) == 0:
            print(f"  {filters} offset={offset + limit}", flush=True)
    return n
