import json
from datetime import date
from pathlib import Path

import pandas as pd
import pytest

from mandi import datagov, dq, ingest
from mandi.normalise import canonical_district, canonical_state, clean_record, market_key

FIX = Path(__file__).parent / "fixtures"


# ---------- market-name normalisation ----------
@pytest.mark.parametrize("raw,expected", [
    ("Lasalgaon APMC", "lasalgaon"),
    ("Lasalgaon(Niphad)", "lasalgaon niphad"),
    ("Bangalore", "bengaluru"),
    ("Bengaluru APMC", "bengaluru"),
    ("Azadpur F&V Market", "azadpur"),
    ("Mysore (Bandipalya)", "mysuru bandipalya"),
    ("Market Yard", "market yard"),  # all-noise names are kept, not emptied
])
def test_market_key(raw, expected):
    assert market_key(raw) == expected


def test_clean_record_handles_both_spellings():
    upper = {"State": "maharashtra", "District": "nashik", "Market": "Lasalgaon",
             "Commodity": "Onion", "Variety": "Red", "Grade": "FAQ",
             "Arrival_Date": "02/01/2024", "Min_Price": "1,500", "Max_Price": "2100",
             "Modal_Price": "1900"}
    lower = {k.lower(): v for k, v in upper.items()}
    a, b = clean_record(upper), clean_record(lower)
    assert a == b
    assert a["arrival_date"] == date(2024, 1, 2)
    assert a["min_price"] == 1500.0 and a["state"] == "Maharashtra"


@pytest.mark.parametrize("raw,expected", [
    ("Keralam", "Kerala"), ("Kerala", "Kerala"), ("Uttrakhand", "Uttarakhand"),
    ("NCT of Delhi", "Delhi"), ("jammu and kashmir", "Jammu and Kashmir"),
    ("  Tamil   Nadu ", "Tamil Nadu"),
])
def test_canonical_state(raw, expected):
    assert canonical_state(raw) == expected


def test_canonical_district():
    assert canonical_district("Ahmednagar") == canonical_district("AHILYANAGAR") == "Ahilyanagar"
    assert canonical_district("Bangalore") == "Bengaluru"


def test_clean_record_blank_price_is_none():
    rec = {"state": "X", "district": "Y", "market": "Z", "commodity": "Onion",
           "arrival_date": "2024-01-02", "modal_price": "NA"}
    assert clean_record(rec)["modal_price"] is None


# ---------- data-quality checks ----------
def _batch():
    return ingest.read_raw(FIX / "daily")


def test_dq_counts_on_fixture():
    report = dq.run_checks(_batch())
    c = report["checks"]
    assert report["rows"] == 5
    assert c["modal_implausibly_high"] == 1          # Mysore 1,50,000
    assert c["modal_outside_min_max"] == 1           # same row
    assert c["conflicting_duplicates"] == 1          # Kolar 1200 vs 1250 same grain
    assert c["market_names_merged"] == 1             # Bangalore + Bengaluru APMC
    assert c["price_outliers_vs_daily_median"] == 1


def test_dq_missing_markets():
    expected = pd.DataFrame({"state": ["Karnataka", "Karnataka"],
                             "market_key": ["kolar", "chintamani"],
                             "commodity": ["Tomato", "Tomato"]})
    report = dq.run_checks(_batch(), expected)
    assert report["checks"]["missing_markets"] == 1
    assert report["missing_markets_sample"][0]["market_key"] == "chintamani"


def test_dq_errors_fail_the_run():
    with pytest.raises(dq.DataQualityError):
        dq.run_checks(_batch().iloc[0:0])
    bad = _batch().assign(modal_price=0.0)
    with pytest.raises(dq.DataQualityError):
        dq.run_checks(bad)


def test_process_writes_parquet_and_report(tmp_path, monkeypatch):
    from mandi import config
    monkeypatch.setattr(config, "LAKE", tmp_path / "lake")
    monkeypatch.setattr(config, "DQ_REPORTS", tmp_path / "dq")
    report = ingest.process(date(2026, 12, 5), FIX / "daily")
    out = pd.read_parquet(tmp_path / "lake/daily/date=2026-12-05/prices.parquet")
    assert len(out) == 5 and out["dq_bad"].sum() == 1
    assert (tmp_path / "dq/prices_2026-12-05.json").exists()
    assert report["rows"] == 5


# ---------- API client (no network: fake session) ----------
class FakeResp:
    def __init__(self, status, body):
        self.status_code, self._body, self.text = status, body, json.dumps(body)

    def json(self):
        return self._body


class FakeSession:
    """Serves `total` records in pages; the first call returns 429 once."""
    def __init__(self, total):
        self.total, self.calls, self.throttled = total, [], False

    def get(self, url, params, headers, timeout):
        self.calls.append(params)
        if not self.throttled:
            self.throttled = True
            return FakeResp(429, {"error": "Rate limit exceeded"})
        off, lim = params["offset"], params["limit"]
        recs = [{"i": i} for i in range(off, min(off + lim, self.total))]
        return FakeResp(200, {"records": recs})

    def __enter__(self):
        return self

    def __exit__(self, *a):
        pass


def test_pagination_retry_and_resume(tmp_path, monkeypatch):
    fake = FakeSession(total=25)
    monkeypatch.setattr(datagov.requests, "Session", lambda: fake)
    monkeypatch.setattr(datagov.time, "sleep", lambda s: None)
    n = datagov.land_pages("res", {"Commodity": "Onion"}, tmp_path, "k", limit=10, delay=0)
    assert n == 25
    assert sorted(p.name for p in tmp_path.iterdir()) == [
        "offset=00000000.json", "offset=00000010.json", "offset=00000020.json"]
    assert fake.calls[0]["filters[Commodity]"] == "Onion"
    # second run: last page was short, so nothing more is fetched
    calls_before = len(fake.calls)
    assert datagov.land_pages("res", {}, tmp_path, "k", limit=10, delay=0) == 0
    assert len(fake.calls) == calls_before


def test_resume_after_interruption(tmp_path, monkeypatch):
    fake = FakeSession(total=25)
    fake.throttled = True
    monkeypatch.setattr(datagov.requests, "Session", lambda: fake)
    (tmp_path / "offset=0000000.json").write_text(json.dumps([{"i": i} for i in range(10)]))
    n = datagov.land_pages("res", {}, tmp_path, "k", limit=10, delay=0)
    assert n == 15 and fake.calls[0]["offset"] == 10


def test_retries_gateway_503_wrapped_in_200(monkeypatch):
    class S(FakeSession):
        def get(self, url, params, headers, timeout):
            self.calls.append(params)
            if len(self.calls) == 1:
                return FakeResp(200, {"status": "error", "message": "<h1>503 Service Unavailable</h1>"})
            return FakeResp(200, {"records": [{"i": 1}]})
    monkeypatch.setattr(datagov.time, "sleep", lambda s: None)
    s = S(0)
    assert datagov.fetch_page("res", {}, 0, 10, "k", session=s)["records"] == [{"i": 1}]
    assert len(s.calls) == 2


def test_rejects_error_body(monkeypatch):
    class S(FakeSession):
        def get(self, *a, **k):
            return FakeResp(200, {"error": "Invalid key"})
    with pytest.raises(datagov.ApiError):
        datagov.fetch_page("res", {}, 0, 10, "k", session=S(0))
