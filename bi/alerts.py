"""Plain-Hindi spike alerts.

An alert fires when the latest 4-week-ahead forecast is >= 30% above the current
price (the same spike rule used in the backtest). Every alert states the model's
measured backtest hit rate, so a reader knows how far to trust it.
"""
from __future__ import annotations

SPIKE_RATIO = 1.30


def inr(x: float) -> str:
    """Indian digit grouping: 123456 -> '1,23,456'."""
    s = f"{int(round(x))}"
    if len(s) <= 3:
        return s
    head, tail = s[:-3], s[-3:]
    groups = []
    while len(head) > 2:
        groups.insert(0, head[-2:])
        head = head[:-2]
    if head:
        groups.insert(0, head)
    return ",".join(groups) + "," + tail


def alert_text(crop_hi: str, price_now: float, forecast_4w: float,
               hits: int, spikes: int) -> str | None:
    """Return the Hindi alert, or None when no spike is forecast."""
    if forecast_4w < SPIKE_RATIO * price_now:
        return None
    pct = round(100 * (forecast_4w / price_now - 1))
    trust = (f"पिछली जाँच में यह मॉडल {spikes} में से {hits} उछाल पहले से पकड़ पाया था।"
             if spikes else "पिछली जाँच में कोई उछाल नहीं था, इसलिए इस चेतावनी की विश्वसनीयता अभी मापी नहीं जा सकी।")
    return (f"चेतावनी: {crop_hi} का थोक भाव अगले 4 हफ़्तों में लगभग {pct}% बढ़ सकता है "
            f"(अभी ₹{inr(price_now)} प्रति क्विंटल, अनुमान ₹{inr(forecast_4w)} प्रति क्विंटल)। "
            f"यह सिर्फ़ अनुमान है, पक्का नहीं। {trust}")


def calm_text(crop_hi: str, price_now: float, forecast_4w: float) -> str:
    pct = round(100 * (forecast_4w / price_now - 1))
    direction = "बढ़ सकता है" if pct > 0 else ("घट सकता है" if pct < 0 else "लगभग वैसा ही रह सकता है")
    return (f"{crop_hi}: अगले 4 हफ़्तों में बड़े उछाल का अनुमान नहीं है। भाव लगभग {abs(pct)}% "
            f"{direction} (अभी ₹{inr(price_now)}, अनुमान ₹{inr(forecast_4w)} प्रति क्विंटल)।")
