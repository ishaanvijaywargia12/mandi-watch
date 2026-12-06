"""Difference-in-differences exactly as pre-registered (docs/PREREGISTRATION.md, section A).

The pre-registered model is
    log p[m,c,w] = a[m,c] + g[m,w] + beta * treated[c] * post[w] + e
With two crops per market, the market-week effect g[m,w] cancels when you subtract one
crop from the other in the same market and week, so this is identical to
    gap[m,w] = log p[m,treated,w] - log p[m,control,w] = a[m] + beta * post[w] + u
which is what we estimate (tests/test_analysis.py checks the two give the same beta).
Standard errors are clustered by market.
"""
from __future__ import annotations

from dataclasses import dataclass

import numpy as np
import pandas as pd
import statsmodels.formula.api as smf

PRE_WEEKS, POST_WEEKS = 8, 8
MIN_WEEKS_BOTH = 12   # market must report both crops in >= 12 of the 16 window weeks


@dataclass
class Event:
    id: str
    treated: str
    control: str
    date: str
    expected_sign: int = -1
    primary: bool = True


PRIMARY = [
    Event("H1", "Onion", "Potato", "2019-09-29"),
    Event("H2", "Onion", "Potato", "2020-09-14"),
    Event("H3", "Onion", "Potato", "2023-12-08"),
    Event("H4", "Wheat", "Bengal Gram(Gram)(Whole)", "2022-05-13"),
]

# Every known export-policy change per crop, used to reject placebo dates that fall
# within 16 weeks of one. Onion list includes MEP and duty changes, not just bans.
POLICY_CHANGES = {
    "Onion": ["2019-09-13", "2019-09-29", "2020-03-15", "2020-09-14", "2021-01-01",
              "2023-08-19", "2023-10-28", "2023-12-08", "2024-03-22", "2024-05-04",
              "2024-09-13", "2025-04-01"],
    "Wheat": ["2022-05-13"],
}


def week_of(date: str | pd.Timestamp) -> pd.Timestamp:
    d = pd.Timestamp(date)
    return d - pd.Timedelta(days=d.weekday())   # Monday of that ISO week


def window_gap(panel: pd.DataFrame, ev: Event, event_week: pd.Timestamp | None = None,
               state_filter=None) -> pd.DataFrame:
    """Market x week log-price gap (treated - control) in the 16-week window,
    balanced-market rule applied. `panel` = mart_weekly_market_price rows."""
    ew = event_week if event_week is not None else week_of(ev.date)
    lo, hi = ew - pd.Timedelta(weeks=PRE_WEEKS), ew + pd.Timedelta(weeks=POST_WEEKS - 1)
    p = panel[(panel["week_start"] >= lo) & (panel["week_start"] <= hi)
              & panel["commodity"].isin([ev.treated, ev.control])]
    if state_filter is not None:
        p = p[state_filter(p["state"])]
    wide = (p.assign(logp=np.log(p["modal_price"]))
            .pivot_table(index=["market_id", "state", "week_start"], columns="commodity",
                         values="logp").dropna())
    if wide.empty or ev.treated not in wide or ev.control not in wide:
        return pd.DataFrame(columns=["market_id", "state", "week_start", "gap", "rel_week", "post"])
    g = (wide[ev.treated] - wide[ev.control]).rename("gap").reset_index()
    n_weeks = g.groupby("market_id")["week_start"].transform("nunique")
    g = g[n_weeks >= MIN_WEEKS_BOTH].copy()
    g["rel_week"] = ((g["week_start"] - ew).dt.days // 7).astype(int)
    g["post"] = (g["rel_week"] >= 0).astype(int)
    return g


def estimate(gap: pd.DataFrame) -> dict:
    """beta (log points), clustered SE, 95% CI, p-value, % effect."""
    n_markets = gap["market_id"].nunique() if len(gap) else 0
    if n_markets < 5:
        return {"n_markets": n_markets, "n_obs": len(gap), "beta": np.nan, "se": np.nan,
                "ci_low": np.nan, "ci_high": np.nan, "p": np.nan, "pct_effect": np.nan}
    fit = smf.ols("gap ~ post + C(market_id)", data=gap).fit(
        cov_type="cluster", cov_kwds={"groups": pd.factorize(gap["market_id"])[0]})
    b, se = fit.params["post"], fit.bse["post"]
    lo, hi = fit.conf_int().loc["post"]
    return {"n_markets": n_markets, "n_obs": len(gap), "beta": b, "se": se,
            "ci_low": lo, "ci_high": hi, "p": fit.pvalues["post"],
            "pct_effect": np.expm1(b), "pct_ci": [np.expm1(lo), np.expm1(hi)]}


def event_study(gap: pd.DataFrame) -> dict:
    """Leads/lags relative to week -1; joint F-test that leads -8..-2 are all zero."""
    if gap["market_id"].nunique() < 5:
        return {"lead_F_p": np.nan, "coefs": {}}
    d = gap.copy()
    rel = [k for k in range(-PRE_WEEKS, POST_WEEKS) if k != -1]
    for k in rel:
        d[f"w{k:+d}".replace("+", "p").replace("-", "m")] = (d["rel_week"] == k).astype(int)
    names = [f"w{k:+d}".replace("+", "p").replace("-", "m") for k in rel]
    fit = smf.ols("gap ~ " + " + ".join(names) + " + C(market_id)", data=d).fit(
        cov_type="cluster", cov_kwds={"groups": pd.factorize(d["market_id"])[0]})
    leads = [n for n, k in zip(names, rel) if k <= -2]
    test = fit.f_test(", ".join(f"{n} = 0" for n in leads))
    coefs = {k: (fit.params[n], *fit.conf_int().loc[n]) for n, k in zip(names, rel)}
    coefs[-1] = (0.0, 0.0, 0.0)
    return {"lead_F_p": float(test.pvalue), "coefs": dict(sorted(coefs.items()))}


def placebo_dates(ev: Event, years=(-2, -1, 1, 2), data_end: pd.Timestamp | None = None) -> list[pd.Timestamp]:
    """Same calendar date +-1, 2 years, kept only if no policy change for the crop
    falls within 16 weeks and the full window is inside the data."""
    changes = [pd.Timestamp(c) for c in POLICY_CHANGES.get(ev.treated, [])]
    out = []
    for y in years:
        d = pd.Timestamp(ev.date) + pd.DateOffset(years=y)
        if any(abs((d - c).days) <= 16 * 7 for c in changes):
            continue
        if data_end is not None and d + pd.Timedelta(weeks=POST_WEEKS) > data_end:
            continue
        out.append(d)
    return out


def holm(pvalues: dict[str, float], alpha: float = 0.05) -> dict[str, dict]:
    """Holm-Bonferroni step-down. Returns adjusted p and reject flag per hypothesis."""
    items = sorted((p, k) for k, p in pvalues.items() if not np.isnan(p))
    m = len(items)
    out, running = {}, 0.0
    for i, (p, k) in enumerate(items):
        adj = min(1.0, (m - i) * p)
        running = max(running, adj)          # adjusted p-values must be monotone
        out[k] = {"p_raw": p, "p_holm": running, "reject": running < alpha}
    for k, p in pvalues.items():
        if np.isnan(p):
            out[k] = {"p_raw": p, "p_holm": np.nan, "reject": False}
    return out


def mde(sd: float, alpha: float, power: float = 0.80) -> float:
    """Minimum detectable effect (log points) for a two-sided test."""
    from scipy.stats import norm
    return (norm.ppf(1 - alpha / 2) + norm.ppf(power)) * sd


def triple_difference(panel: pd.DataFrame, ev: Event) -> dict:
    """E5: event-year DiD minus the same calendar window one year earlier, estimated
    jointly (stacked) so markets in both years share a cluster."""
    now = window_gap(panel, ev).assign(event_year=1)
    before = window_gap(panel, ev, week_of(pd.Timestamp(ev.date) - pd.DateOffset(years=1))).assign(event_year=0)
    both = pd.concat([now, before])
    if now["market_id"].nunique() < 5 or before["market_id"].nunique() < 5:
        return {"beta_ddd": np.nan, "se": np.nan, "p": np.nan, "n_markets": both["market_id"].nunique()}
    both["mkt_year"] = both["market_id"] + "_" + both["event_year"].astype(str)
    both["post_x_year"] = both["post"] * both["event_year"]
    b, se = fe_ols_cluster(both, "gap", ["post", "post_x_year"], fe="mkt_year", cluster="market_id")
    from scipy.stats import norm
    return {"beta_ddd": b[1], "se": se[1], "ci_low": b[1] - 1.96 * se[1], "ci_high": b[1] + 1.96 * se[1],
            "p": 2 * norm.sf(abs(b[1] / se[1])), "n_markets": both["market_id"].nunique()}


def fe_ols_cluster(d: pd.DataFrame, y: str, xs: list[str], fe: str, cluster: str):
    """OLS with one set of fixed effects absorbed by demeaning (Frisch-Waugh-Lovell), and
    market-clustered SEs. Gives the same numbers as `y ~ xs + C(fe)` with statsmodels'
    cluster covariance (same small-sample correction, counting the absorbed effects), but
    without building ~1,000 dummy columns, where numpy's SVD can fail to converge."""
    cols = [y] + xs
    dm = d[cols] - d.groupby(fe)[cols].transform("mean")
    X, Y = dm[xs].to_numpy(float), dm[y].to_numpy(float)
    xtx_inv = np.linalg.inv(X.T @ X)
    beta = xtx_inv @ X.T @ Y
    u = Y - X @ beta
    groups = pd.factorize(d[cluster])[0]
    scores = np.zeros((groups.max() + 1, len(xs)))
    np.add.at(scores, groups, X * u[:, None])
    n, k, g = len(Y), len(xs) + d[fe].nunique(), groups.max() + 1
    meat = scores.T @ scores * (g / (g - 1)) * ((n - 1) / (n - k))
    return beta, np.sqrt(np.diag(xtx_inv @ meat @ xtx_inv))
