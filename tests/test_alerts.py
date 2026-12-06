from bi.alerts import alert_text, calm_text, inr


def test_indian_grouping():
    assert inr(999) == "999"
    assert inr(1234) == "1,234"
    assert inr(123456) == "1,23,456"
    assert inr(12345678) == "1,23,45,678"


def test_alert_fires_only_at_30_percent():
    assert alert_text("प्याज़", 2000, 2590, 3, 5) is None
    msg = alert_text("प्याज़", 2000, 2600, 3, 5)
    assert msg.startswith("चेतावनी: प्याज़")
    assert "30%" in msg and "₹2,000" in msg and "₹2,600" in msg
    assert "5 में से 3" in msg          # measured hit rate is always stated


def test_alert_with_no_backtest_spikes_says_so():
    assert "मापी नहीं जा सकी" in alert_text("टमाटर", 1000, 1500, 0, 0)


def test_calm_text_direction():
    assert "घट सकता है" in calm_text("टमाटर", 1000, 900)
    assert "बढ़ सकता है" in calm_text("टमाटर", 1000, 1100)
