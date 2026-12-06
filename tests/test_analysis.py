"""Analysis code checked on SYNTHETIC panels where the true effect is known."""
import numpy as np
import pandas as pd
import pytest
import statsmodels.formula.api as smf

from analysis import did, rainfall


def synthetic_panel(effect=-0.20, n_markets=40, seed=1, event="2023-12-08", pretrend=0.0):
    rng = np.random.default_rng(seed)
    ew = did.week_of(event)
    weeks = pd.date_range(ew - pd.Timedelta(weeks=70), ew + pd.Timedelta(weeks=20), freq="W-MON")
    rows = []
    for m in range(n_markets):
        mk = rng.normal(0, 0.2)
        for w in weeks:
            rel = (w - ew).days // 7
            common = 0.1 * np.sin(rel / 5) + rng.normal(0, 0.05)     # hits both crops
            post = rel >= 0
            onion = 7.5 + mk + common + (effect if post else 0) + pretrend * min(rel, 0) + rng.normal(0, 0.05)
            potato = 7.0 + mk + common + rng.normal(0, 0.05)
            for c, lp in (("Onion", onion), ("Potato", potato)):
                rows.append({"market_id": f"m{m}", "state": "Maharashtra" if m < 10 else "Other",
                             "commodity": c, "week_start": w, "modal_price": np.exp(lp)})
    return pd.DataFrame(rows)


EV = did.Event("T", "Onion", "Potato", "2023-12-08")


def test_recovers_known_effect():
    r = did.estimate(did.window_gap(synthetic_panel(effect=-0.20), EV))
    assert r["ci_low"] < -0.20 < r["ci_high"]
    assert r["p"] < 0.001 and r["n_markets"] == 40


def test_gap_regression_equals_full_fixed_effects_model():
    """The pre-registered two-way FE model and the gap regression give the same beta."""
    panel = synthetic_panel(effect=-0.1, n_markets=8)
    g = did.window_gap(panel, EV)
    gap_beta = did.estimate(g)["beta"]
    ew = did.week_of(EV.date)
    p = panel[(panel["week_start"] >= ew - pd.Timedelta(weeks=8))
              & (panel["week_start"] < ew + pd.Timedelta(weeks=8))].copy()
    p["logp"] = np.log(p["modal_price"])
    p["treat_post"] = ((p["commodity"] == "Onion") & (p["week_start"] >= ew)).astype(int)
    p["mc"] = p["market_id"] + p["commodity"]
    p["mw"] = p["market_id"] + p["week_start"].astype(str)
    full = smf.ols("logp ~ treat_post + C(mc) + C(mw)", data=p).fit()
    assert full.params["treat_post"] == pytest.approx(gap_beta, abs=1e-8)


def test_no_effect_is_not_significant_and_pretrend_is_caught():
    flat = did.window_gap(synthetic_panel(effect=0.0, seed=3), EV)
    assert did.estimate(flat)["p"] > 0.01
    assert did.event_study(flat)["lead_F_p"] > 0.01
    trending = did.window_gap(synthetic_panel(effect=0.0, pretrend=0.03, seed=3), EV)
    assert did.event_study(trending)["lead_F_p"] < 0.001


def test_balanced_market_rule():
    panel = synthetic_panel(n_markets=6)
    ew = did.week_of(EV.date)
    # market m0 loses potato for 6 of the 16 window weeks -> only 10 weeks with both
    drop = (panel["market_id"] == "m0") & (panel["commodity"] == "Potato") & \
           (panel["week_start"] >= ew) & (panel["week_start"] < ew + pd.Timedelta(weeks=6))
    g = did.window_gap(panel[~drop], EV)
    assert "m0" not in set(g["market_id"]) and g["market_id"].nunique() == 5


def test_holm():
    r = did.holm({"a": 0.01, "b": 0.04, "c": 0.03, "d": 0.5})
    assert r["a"]["p_holm"] == pytest.approx(0.04)
    assert r["c"]["p_holm"] == pytest.approx(0.09)
    assert r["b"]["p_holm"] == pytest.approx(0.09)   # monotone: max(0.08, 0.09)
    assert r["d"]["p_holm"] == 0.5
    assert [k for k, v in r.items() if v["reject"]] == ["a"]


def test_mde():
    assert did.mde(0.05, 0.05) == pytest.approx((1.959964 + 0.841621) * 0.05, rel=1e-5)


def test_placebo_dates_skip_policy_changes():
    h3 = did.PRIMARY[2]          # onion 2023-12-08
    dates = did.placebo_dates(h3, data_end=pd.Timestamp("2026-12-01"))
    # 2022-12-08 and 2021-12-08 are clean; 2024-12-08 is 12 weeks after the Sep-2024
    # change; 2025-12-08 is clean.
    assert [d.year for d in dates] == [2021, 2022, 2025]


def test_triple_difference_removes_recurring_seasonal_gap():
    """A gap drop that happens every year at this date is seasonal, not the event."""
    panel = synthetic_panel(effect=0.0, seed=5)
    ew = did.week_of(EV.date)
    rel = (panel["week_start"] - ew).dt.days // 7
    last_year_rel = (panel["week_start"] - (ew - pd.Timedelta(weeks=52))).dt.days // 7
    seasonal = ((rel >= 0) | ((last_year_rel >= 0) & (last_year_rel < 8))) & (panel["commodity"] == "Onion")
    panel.loc[seasonal, "modal_price"] *= np.exp(-0.15)
    plain = did.estimate(did.window_gap(panel, EV))
    ddd = did.triple_difference(panel, EV)
    assert plain["beta"] < -0.1                      # plain DiD is fooled by seasonality
    assert abs(ddd["beta_ddd"]) < 0.05               # triple difference is not


def test_granger_detects_planted_lead_and_not_noise():
    rng = np.random.default_rng(0)
    idx = pd.date_range("2015-01-01", periods=140, freq="MS")
    anom = pd.Series(rng.normal(0, 0.5, len(idx)), index=idx)
    d = -0.15 * anom.shift(2).fillna(0) + rng.normal(0, 0.05, len(idx))
    price = pd.Series(1000 * np.exp(d.cumsum()), index=idx)
    r = rainfall.granger(rainfall.build_frame(price, anom))
    assert r["p"] < 0.001 and r["sum_b"] < 0
    noise_price = pd.Series(1000 * np.exp(rng.normal(0, 0.05, len(idx)).cumsum()), index=idx)
    assert rainfall.granger(rainfall.build_frame(noise_price, anom))["p"] > 0.01


def test_fe_ols_cluster_matches_dummy_regression():
    import statsmodels.formula.api as smf
    from analysis.did import fe_ols_cluster
    rng = np.random.default_rng(3)
    d = pd.DataFrame({"m": np.repeat([f"m{i}" for i in range(30)], 20)})
    d["fe"] = d["m"] + "_" + (np.arange(len(d)) % 2).astype(str)
    d["x1"] = rng.integers(0, 2, len(d))
    d["x2"] = d["x1"] * (np.arange(len(d)) % 2)
    d["y"] = 0.3 * d["x1"] - 0.2 * d["x2"] + d["fe"].map(hash).mod(7) + rng.normal(size=len(d))
    fit = smf.ols("y ~ x1 + x2 + C(fe)", data=d).fit(
        cov_type="cluster", cov_kwds={"groups": pd.factorize(d["m"])[0]})
    b, se = fe_ols_cluster(d, "y", ["x1", "x2"], fe="fe", cluster="m")
    assert np.allclose(b, fit.params[["x1", "x2"]]) and np.allclose(se, fit.bse[["x1", "x2"]])
