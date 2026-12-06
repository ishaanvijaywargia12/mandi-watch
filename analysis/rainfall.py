"""Does a rainfall shortfall lead prices? (pre-registration section B)

dlogP[t] = c + sum_k a_k dlogP[t-k] + sum_k b_k anomaly[t-k] + month dummies + u,  k = 1..3
Granger-style Wald test of b_1 = b_2 = b_3 = 0 with Newey-West (HAC, 3 lags) errors.
This tests whether past rainfall improves the prediction of price changes.
It is NOT a test of causation.
"""
from __future__ import annotations

import numpy as np
import pandas as pd
import statsmodels.formula.api as smf

LAGS = 3


def build_frame(monthly_price: pd.Series, anomaly: pd.Series) -> pd.DataFrame:
    """monthly_price, anomaly: indexed by month start."""
    df = pd.DataFrame({"price": monthly_price, "anom": anomaly}).sort_index()
    df = df.asfreq("MS")
    df["dlogp"] = np.log(df["price"]).diff()
    for k in range(1, LAGS + 1):
        df[f"dlogp_l{k}"] = df["dlogp"].shift(k)
        df[f"anom_l{k}"] = df["anom"].shift(k)
    df["month"] = df.index.month
    return df.dropna()


def granger(df: pd.DataFrame) -> dict:
    own = " + ".join(f"dlogp_l{k}" for k in range(1, LAGS + 1))
    rain = " + ".join(f"anom_l{k}" for k in range(1, LAGS + 1))
    fit = smf.ols(f"dlogp ~ {own} + {rain} + C(month)", data=df).fit(
        cov_type="HAC", cov_kwds={"maxlags": 3})
    test = fit.wald_test(", ".join(f"anom_l{k} = 0" for k in range(1, LAGS + 1)),
                         scalar=True)
    names = [f"anom_l{k}" for k in range(1, LAGS + 1)]
    sum_b = fit.params[names].sum()
    # SE of the sum of coefficients: sqrt(1' V 1) over the rain-lag block
    v = fit.cov_params().loc[names, names].to_numpy()
    se_sum = float(np.sqrt(np.ones(LAGS) @ v @ np.ones(LAGS)))
    return {"n_months": int(fit.nobs), "wald_chi2": float(test.statistic), "p": float(test.pvalue),
            "sum_b": float(sum_b), "sum_b_se": se_sum,
            "sum_b_ci": [float(sum_b - 1.96 * se_sum), float(sum_b + 1.96 * se_sum)],
            "coefs": {n: float(fit.params[n]) for n in names}, "r2": float(fit.rsquared)}
