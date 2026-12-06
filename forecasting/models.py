"""Forecast models. Each takes the weekly history up to (and including) the origin and
returns forecasts for horizons 1..H as a numpy array. Nothing may look past the origin.
"""
from __future__ import annotations

import warnings

import numpy as np
import pandas as pd
from sklearn.ensemble import HistGradientBoostingRegressor
from threadpoolctl import threadpool_limits

SEASON = 52


def last_value(y: pd.Series, horizons: int) -> np.ndarray:
    return np.repeat(y.iloc[-1], horizons)


def seasonal_naive(y: pd.Series, horizons: int) -> np.ndarray:
    """Same week last year, scaled by how this year's last 4 weeks compare with
    the same 4 weeks last year (pre-registered definition)."""
    if len(y) < SEASON + 4:
        return last_value(y, horizons)
    recent = y.iloc[-4:].mean()
    last_year = y.iloc[-SEASON - 4:-SEASON].mean()
    scale = recent / last_year if last_year > 0 else 1.0
    # y.iloc[-SEASON] is week t+1-52, i.e. "same week last year" for horizon 1.
    return y.iloc[-SEASON:-SEASON + horizons].to_numpy() * scale


def ets(y: pd.Series, horizons: int) -> np.ndarray:
    """Holt-Winters on log price: damped additive trend + additive yearly seasonality."""
    from statsmodels.tsa.holtwinters import ExponentialSmoothing
    logy = np.log(y.to_numpy())
    seasonal = "add" if len(y) >= 2 * SEASON else None
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        fit = ExponentialSmoothing(logy, trend="add", damped_trend=True, seasonal=seasonal,
                                   seasonal_periods=SEASON if seasonal else None,
                                   initialization_method="estimated").fit()
    return np.exp(fit.forecast(horizons))


def make_features(y: pd.Series) -> pd.DataFrame:
    """Features known at week t (only past and current values)."""
    logy = np.log(y)
    f = pd.DataFrame(index=y.index)
    for k in (1, 2, 3, 4, 8, 12):
        f[f"ret_{k}"] = logy - logy.shift(k)              # momentum over k weeks
    f["vs_last_year"] = logy - logy.shift(SEASON)          # level vs same week last year
    f["vol_8"] = logy.diff().rolling(8).std()              # recent volatility
    f["level_vs_26w_mean"] = logy - logy.rolling(26).mean()
    woy = y.index.isocalendar().week.astype(float).to_numpy()
    f["woy_sin"], f["woy_cos"] = np.sin(2 * np.pi * woy / 52), np.cos(2 * np.pi * woy / 52)
    return f


def gbm(y: pd.Series, horizons: int, seed: int = 0) -> np.ndarray:
    """Direct strategy: one gradient-boosting model per horizon, predicting the
    log change from the origin, log(y[t+h] / y[t])."""
    feats = make_features(y)
    logy = np.log(y)
    # Training sets here are a few hundred rows; OpenMP threads cost far more than they
    # save (measured: 20 s vs 0.6 s per call on this laptop), so use one thread.
    with threadpool_limits(1):
        return _gbm_fit_predict(y, feats, logy, horizons, seed)


def _gbm_fit_predict(y, feats, logy, horizons, seed) -> np.ndarray:
    out = []
    for h in range(1, horizons + 1):
        target = logy.shift(-h) - logy
        train = feats.assign(target=target).dropna()
        model = HistGradientBoostingRegressor(max_iter=200, learning_rate=0.05,
                                              max_leaf_nodes=15, min_samples_leaf=10,
                                              l2_regularization=1.0, random_state=seed)
        model.fit(train.drop(columns="target"), train["target"])
        x_now = feats.iloc[[-1]].fillna(0.0)
        out.append(y.iloc[-1] * np.exp(model.predict(x_now)[0]))
    return np.array(out)


MODELS = {
    "last_value": last_value,
    "seasonal_naive": seasonal_naive,
    "ets": ets,
    "gbm": gbm,
}
