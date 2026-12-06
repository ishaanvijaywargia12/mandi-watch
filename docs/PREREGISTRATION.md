# Pre-registered analysis plan

**Written 2026-12-06, before any mandi price or rainfall data was downloaded.** The git commit that adds this
file comes before the commit that adds any data or results, and that order is the evidence. Any change
after that point goes in the "Deviations" section at the bottom, with its date and reason. The original
text above it stays as it is.

## A. Export restrictions and domestic prices (difference-in-differences)

### Question
When India prohibits exports of a crop, does its domestic wholesale price fall relative to a comparable
crop in the same markets that had no export change?

### Events (primary family, 4 hypotheses)

| ID | Crop (treated) | Control crop | Event date (effective) | Source |
|----|----------------|--------------|------------------------|--------|
| H1 | Onion | Potato | 2019-09-29 | DGFT Notification 21/2015-2020 |
| H2 | Onion | Potato | 2020-09-14 | DGFT notification, 14 Sep 2020 (press reports) |
| H3 | Onion | Potato | 2023-12-08 | DGFT Notification 49/2023 (dated 7 Dec 2023) |
| H4 | Wheat | Gram (Bengal gram / chana) | 2022-05-13 | DGFT Notification 06/2015-2020 |

Why these controls: potato is a storable vegetable sold through the same mandis and supply chains as onion,
and it had no export restriction in these windows. Gram is a rabi crop harvested and marketed in the same
March–May season as wheat. Neither is a perfect control (see threats below).

### Secondary, exploratory (reported, not part of the corrected family)
- E1–E3: onion ban lifts, effective 2020-03-15, 2021-01-01 and early May 2024 (exact date to be confirmed
  from the DGFT notification before analysis). Expected sign is positive.
- E4: heterogeneity by state, Maharashtra (the main exporting belt) vs all other states, for H1–H3.
- E5: triple difference (robustness for H1–H4): the same DiD in the same calendar weeks one year earlier,
  subtracted out, to remove crop-specific seasonality such as kharif onion arrivals.

### Data and unit of analysis
- Source: AGMARKNET daily prices via the data.gov.in Open Data API (GODL-India).
- Unit: market × crop × ISO week. Outcome = log of the median modal price (Rs/quintal) across that
  market's reports in that week, all varieties pooled.
- Window: 8 weeks before the event week (weeks −8…−1) and 8 weeks from it (weeks 0…7).
- Markets kept: those that report **both** crops in at least 12 of the 16 window weeks.
- Exclusions (applied by the M1 data-quality layer, decided now): modal price ≤ 0; modal outside
  [min, max] when both are present; modal more than 10× or less than 1/10× the crop's national median for
  that week; exact duplicate rows (one kept).

### Model
`log p[m,c,w] = a[m,c] + g[m,w] + beta * (treated[c] * post[w]) + e[m,c,w]`

- `a[m,c]`: market × crop fixed effects. `g[m,w]`: market × week fixed effects, which absorb everything
  common to both crops in a market that week. With two crops per market this is the same as regressing
  the treated-minus-control log price gap on `post` with market fixed effects.
- Standard errors are clustered by market. Report beta, its 95% CI, and exp(beta) − 1 as a % effect.
- Test: two-sided, H0: beta = 0. Expected sign under the hypothesis: negative.

### Parallel trends check
Event study with leads −8…−2 and lags 0…7, with −1 as the reference week. Report the joint F-test of the
leads. If p < 0.05, the DiD estimate is flagged **"pre-trend violated — not credible as causal"** in every
table and text where it appears. It is still reported.

### Power analysis (done before estimating H1–H4)
- Placebo dates: for each event, the same calendar date 1 and 2 years earlier and later, kept only if no
  export-policy change for that crop falls within ±16 weeks. Run the identical specification at each placebo
  date. The SD of the placebo betas is the empirical noise level.
- MDE at 80% power = (z[1 − α/2] + z[0.80]) × SD_placebo, reported both at α = 0.05 and at the strictest
  Holm level α = 0.05/4 = 0.0125. If an observed effect is smaller than the MDE, we say the study is
  underpowered for it rather than "no effect".

### Multiple testing
Holm–Bonferroni across H1–H4, family-wise α = 0.05. We report raw and Holm-adjusted p-values.

### Known threats (written now, so they cannot be explained away later)
1. **Endogenous timing / mean reversion.** Bans are imposed *because* onion prices spiked. A fall after the
   ban could be the spike reverting (new harvest arriving) and not the ban itself. We expect the lead test
   to fail for at least some onion events. E5 (triple difference) partly addresses this.
2. **Spillovers.** National markets are linked by arbitrage, and potato demand may shift when onion is
   expensive. This could bias beta in either direction.
3. **Reporting changes.** AGMARKNET coverage changes over time; the balanced-market rule limits this.
4. Four events is a small family. Results are case studies, not a general law.

## B. Does a rainfall shortfall lead prices? (lagged regression / Granger-style)

- Rainfall: daily precipitation for the main producing districts. Onion: Nashik, Pune and Ahmednagar
  (Maharashtra), plus Kurnool (AP) and Chitradurga (KA). Tomato: Kolar (KA), Chittoor (AP), Nashik (MH),
  Pune (MH) and Mysuru (KA). The source is recorded in `docs/design/weather.md`.
- Monthly rainfall anomaly = (month total − mean of that calendar month over the available years) /
  that mean, averaged across the crop's districts.
- Price: monthly national median modal price; outcome is the monthly change in log price.
- Model: `dlogP[t] = c + sum_{k=1..3} a_k dlogP[t−k] + sum_{k=1..3} b_k anomaly[t−k] + month dummies + u[t]`,
  with HAC (Newey–West, 3 lags) standard errors.
- Test: Wald / F-test of b_1 = b_2 = b_3 = 0 (Granger-style). Two tests (onion, tomato) with Holm
  correction at α = 0.05. Also report the sign of sum(b_k); a shortfall leading to higher prices predicts a negative sum.
- Caveats, fixed now: Granger causality means predictive precedence, not causation. There are only ~100
  monthly observations. Reanalysis or district rainfall is a proxy for crop-area rainfall. Irrigation and
  storage weaken the link.

## C. Forecast evaluation protocol (fixed now, before any model is fit)

- Series: weekly national median modal price, onion and tomato.
- Horizons: 1, 2, 3 and 4 weeks ahead.
- Rolling origin: every week from 2024-01-01 to the last week with 4 weeks of actuals after it. Models are
  refit (or updated) using only data up to the origin.
- Models: seasonal naive (same week last year, scaled by the ratio of the last 4 weeks to the same 4 weeks
  last year); last-value naive; ETS or SARIMA (statsmodels); gradient boosting on lag and calendar
  features (direct, one model per horizon).
- Metrics: MAE (Rs/quintal), MAPE, and MASE scaled by the in-sample seasonal-naive error.
- Spike: at origin t, an actual spike exists if price[t+4] ≥ 1.30 × price[t]. A model predicts a spike if
  forecast[t+4] ≥ 1.30 × price[t]. Report hit rate (recall), precision, and the number of spikes, since few
  spikes means wide uncertainty.

## Deviations
1. **2026-12-06, still before any price data was downloaded. Clarification and one added robustness check.**
   - Section A power analysis: placebo betas are **pooled per treated crop** (onion: placebos around H1–H3;
     wheat: around H4). This is because one event has at most 4 placebo dates, too few for a stable SD.
     The model-based clustered SE is reported alongside.
   - The placebo exclusion list (`analysis/did.py: POLICY_CHANGES`) includes onion MEP and export-duty
     changes as well as bans, so placebos avoid any export-policy change. The Sep-2024 and Apr-2025 dates in
     that list are from memory of press reports and were not checked against DGFT notifications. They only
     remove placebo dates, never add treated events.
   - Section B robustness (added): the same test using a **standardised** anomaly, (month total − calendar
     month mean) / calendar-month SD. The pre-registered "/ mean" anomaly explodes in dry months
     (Jan–Apr rainfall is near 0 mm in these districts). The pre-registered version stays primary.
   - Run order is enforced by `make analysis-power` (placebos only), then `make analysis`, with a commit
     between them.
2. **2026-12-07, after the main results were first computed.** Implementation and reporting only; no
   hypothesis, window, sample rule, model or test was changed.
   - E5 (triple difference): the stacked model with ~1,140 market×year dummies made numpy's SVD fail to
     converge for H1. It is now estimated by absorbing those fixed effects (within-demeaning, Frisch–Waugh–
     Lovell) with the same clustered SE and small-sample correction. On H2–H4, which ran either way, the two
     give identical β and SE (to ~12 digits); `tests/test_analysis.py` checks the equivalence.
   - Section B: the reported statistic is a Wald χ²(3) (statsmodels returns χ² when the covariance is HAC),
     not an F. The p-values were always computed from the χ² and are unchanged; only the label was wrong.
   - Added, post hoc and descriptive only: each primary β divided by the placebo SD, and the count of
     placebos at least as large. Added because the clustered model SEs (median 0.007 for onion) turned out
     ~20× smaller than the placebo SD (0.152), so Holm-adjusted model p-values overstate certainty. The
     pre-registered inference (model p, Holm, pre-trend flag, MDE flag) is still reported unchanged.
