import numpy as np
import pandas as pd
import pytest

from forecasting import evaluate, models


def synthetic(weeks=260, seed=0):
    """Seasonal series with noise (synthetic; only for testing the code paths)."""
    rng = np.random.default_rng(seed)
    idx = pd.date_range("2019-01-07", periods=weeks, freq="W-MON")
    t = np.arange(weeks)
    logp = 7.5 + 0.3 * np.sin(2 * np.pi * t / 52) + rng.normal(0, 0.03, weeks)
    return pd.Series(np.exp(logp), index=idx)


def test_seasonal_naive_uses_same_week_last_year():
    y = pd.Series(np.arange(1, 121, dtype=float),
                  index=pd.date_range("2020-01-06", periods=120, freq="W-MON"))
    f = models.seasonal_naive(y, 4)
    scale = y.iloc[-4:].mean() / y.iloc[-56:-52].mean()
    expected = y.iloc[-52:-48].to_numpy() * scale     # weeks t+1-52 .. t+4-52
    np.testing.assert_allclose(f, expected)


@pytest.mark.slow
def test_no_lookahead_leakage():
    """Corrupting prices from week 126 on must not change forecasts made at origins whose
    4-week target window ends before week 126."""
    y = synthetic(weeks=134)
    corrupted = y.copy()
    corrupted.iloc[126:] *= 10
    first = y.index[120]
    a = evaluate.backtest(y, first_origin=first)
    b = evaluate.backtest(corrupted, first_origin=first)
    safe = a["origin"] + pd.Timedelta(weeks=4) < y.index[126]
    merged = a[safe].merge(b, on=["origin", "model", "h"], suffixes=("_a", "_b"))
    assert len(merged) == safe.sum() > 0
    np.testing.assert_allclose(merged["forecast_a"], merged["forecast_b"])
    assert set(merged["model"]) == set(models.MODELS)


def test_backtest_only_scores_unseen_weeks():
    y = synthetic()
    preds = evaluate.backtest(y, first_origin=y.index[200],
                              models={"last_value": models.last_value})
    assert (preds["origin"] >= y.index[200]).all()
    row = preds[(preds["origin"] == y.index[200]) & (preds["h"] == 3)].iloc[0]
    assert row["actual"] == y.iloc[203] and row["forecast"] == y.iloc[200]


def test_seasonal_models_beat_last_value_on_seasonal_series():
    y = synthetic()
    preds = evaluate.backtest(y, first_origin=y.index[160],
                              models={k: models.MODELS[k] for k in ("last_value", "ets")})
    acc, _ = evaluate.summarise(preds, evaluate.seasonal_scale(y, y.index[160]))
    h4 = acc[acc["h"] == 4].set_index("model")["mae"]
    assert h4["ets"] < h4["last_value"]


def test_spike_metrics():
    preds = pd.DataFrame({
        "origin": pd.date_range("2024-01-01", periods=4, freq="W-MON"), "model": "m", "h": 4,
        "y_origin": [100.0] * 4, "actual": [140.0, 135.0, 100.0, 90.0],
        "forecast": [131.0, 110.0, 150.0, 95.0]})
    _, spikes = evaluate.summarise(preds, scale=10.0)
    s = spikes.iloc[0]
    assert s["actual_spikes"] == 2 and s["hits"] == 1 and s["alarms"] == 2
    assert s["hit_rate"] == 0.5 and s["precision"] == 0.5


def test_to_weekly_marks_thin_weeks_and_fills_short_gaps():
    df = pd.DataFrame({"week_start": pd.date_range("2024-01-01", periods=6, freq="W-MON"),
                       "modal_price": [100, 110, 999, 130, 140, 150],
                       "n_markets": [50, 50, 3, 50, 50, 50]})
    s = evaluate.to_weekly(df)
    assert s.iloc[2] == pytest.approx(np.sqrt(110 * 130))   # thin week replaced, log-interpolated


def test_wilson_interval():
    lo, hi = evaluate.wilson(5, 10)
    assert 0.23 < lo < 0.24 and 0.76 < hi < 0.77
