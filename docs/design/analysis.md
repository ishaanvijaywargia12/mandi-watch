# Design note: causal and statistical analysis (M4)

Everything here follows `docs/PREREGISTRATION.md`, which was committed before any data was downloaded.
Read that first; this note explains the code.

## Difference-in-differences (`analysis/did.py`)
- Pre-registered model: `log p = market×crop FE + market×week FE + β·treated×post`.
- With two crops per market, the market×week effect cancels when you take the onion-minus-potato log
  price gap within each market-week. So the code regresses `gap ~ post + market FE` with SEs clustered by
  market. `tests/test_analysis.py` proves the two give the same β to 1e-8, which makes the simpler form
  easy to explain.
- Event study: weekly leads and lags with −1 as the reference, plus a joint F-test that the leads are
  zero (the parallel-trends check).
- Power: the same regression at placebo dates (±1, ±2 years, at least 16 weeks from any export-policy
  change). The SD of the placebo βs gives MDE = (z₁₋α/₂ + z₀.₈) × SD. Run as a separate phase
  (`make analysis-power`) and committed before the real estimates.
- Multiple testing: Holm–Bonferroni step-down across H1–H4 (adjusted p-values kept monotone).
- E5 triple difference: stacks the event-year window with the same window a year earlier, so a gap
  change that happens every year at that date (seasonality) cancels. A test plants such a seasonal drop
  and checks that the triple difference removes it while plain DiD is fooled. Its ~1,000 market×year
  fixed effects are absorbed by within-demeaning (Frisch–Waugh–Lovell) rather than dummy columns, because
  numpy's SVD failed to converge on the dummy version for H1. A test shows both give identical β and SE.

## Rainfall → price (`analysis/rainfall.py`)
Monthly Δlog national price on 3 of its own lags, 3 lags of the rainfall anomaly and month dummies,
with Newey–West SEs. Wald χ²(3) test (HAC covariance) that the rainfall lags are all 0 (Granger-style), and Σb with its CI.
This is predictive precedence only; it says nothing on its own about causation.

## Synthetic checks
The tests plant known effects: the code must recover a −20% effect inside its CI, give an insignificant
result when there is no effect, flag a planted pre-trend, and detect a planted rainfall lead but not noise.

## What the real data said (2026-12-07)
All four primary DiD estimates failed the pre-trend test; the study is inconclusive on the causal effect of
export bans. The placebo SD was ~20× the clustered model SE, so a β ÷ placebo-SD table was added (logged as
Deviation 2). Rainfall showed no Granger-style lead on prices. Full tables: `results/analysis/REPORT.md`.
