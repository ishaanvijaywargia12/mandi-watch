"""Turn raw API records into one clean row shape, and normalise market names.

The two AGMARKNET resources spell their fields differently ("market" vs "Market"),
and dates arrive as dd/mm/yyyy text. Everything downstream sees CLEAN_COLUMNS.
"""
from __future__ import annotations

import re
from datetime import date, datetime

CLEAN_COLUMNS = ["arrival_date", "state", "district", "market", "market_key",
                 "commodity", "variety", "grade", "min_price", "max_price", "modal_price"]

# Official renames and common spelling variants seen in AGMARKNET market names.
# Key and value are both already lower-cased and stripped of noise words.
ALIASES = {
    "bangalore": "bengaluru",
    "mysore": "mysuru",
    "gurgaon": "gurugram",
    "belgaum": "belagavi",
    "hubli": "hubballi",
    "shimoga": "shivamogga",
    "gulbarga": "kalaburagi",
    "bellary": "ballari",
    "tumkur": "tumakuru",
    "ahmednagar": "ahilyanagar",
    "allahabad": "prayagraj",
}

# Words that vary between reports of the same market but don't identify it.
NOISE = {"apmc", "f&v", "fv", "f v", "vegetable", "veg", "fruit", "and", "yard",
         "mandi", "market", "sabzi", "mkt", "grain"}


def market_key(name: str) -> str:
    """Canonical market key: 'Lasalgaon(Niphad) APMC' -> 'lasalgaon niphad'.

    Rules: lower-case, '&' kept only inside 'f&v', punctuation becomes a space,
    noise words dropped, known renames mapped. If dropping noise words would
    leave nothing (e.g. 'New Market'), the cleaned name is kept as it is.
    """
    s = name.lower().strip()
    s = s.replace("f&v", " fv ")
    s = re.sub(r"[^a-z0-9 ]+", " ", s)
    tokens = s.split()
    kept = [t for t in tokens if t not in NOISE]
    tokens = kept or tokens
    tokens = [ALIASES.get(t, t) for t in tokens]
    return " ".join(tokens)


# State spellings that differ between feeds or over time -> one canonical name.
STATE_ALIASES = {
    "keralam": "Kerala",
    "uttrakhand": "Uttarakhand",
    "chattisgarh": "Chhattisgarh",
    "orissa": "Odisha",
    "pondicherry": "Puducherry",
    "nct of delhi": "Delhi",
    "delhi": "Delhi",
    "andaman and nicobar": "Andaman and Nicobar Islands",
}


def canonical_state(name: str) -> str:
    s = " ".join(str(name).split())
    return STATE_ALIASES.get(s.lower(), s.title().replace(" And ", " and "))


def canonical_district(name: str) -> str:
    """'Ahmednagar' and 'Ahilyanagar' (renamed 2024) become one district."""
    tokens = re.sub(r"[^a-z0-9 ]+", " ", str(name).lower()).split()
    return " ".join(ALIASES.get(t, t) for t in tokens).title()


def _price(value) -> float | None:
    if value is None or str(value).strip() in ("", "NA", "-"):
        return None
    try:
        return float(str(value).replace(",", ""))
    except ValueError:
        return None


def _date(value: str) -> date:
    value = value.strip()
    for fmt in ("%d/%m/%Y", "%Y-%m-%d", "%d-%m-%Y"):
        try:
            return datetime.strptime(value, fmt).date()
        except ValueError:
            continue
    raise ValueError(f"unrecognised date: {value!r}")


def clean_record(rec: dict) -> dict:
    """One raw record (either resource's spelling) -> one clean row."""
    r = {k.lower(): v for k, v in rec.items()}
    market = str(r["market"]).strip()
    return {
        "arrival_date": _date(str(r["arrival_date"])),
        "state": canonical_state(r["state"]),
        "district": canonical_district(r["district"]),
        "market": market,
        "market_key": market_key(market),
        "commodity": str(r["commodity"]).strip(),
        "variety": str(r.get("variety") or "").strip(),
        "grade": str(r.get("grade") or "").strip(),
        "min_price": _price(r.get("min_price")),
        "max_price": _price(r.get("max_price")),
        "modal_price": _price(r.get("modal_price")),
    }
