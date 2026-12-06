# Design note: forecasting (M3)

**Target:** the weekly national median modal price for onion and tomato (`mart_national_weekly_price`),
1–4 weeks ahead. A week built from fewer than 20 markets counts as missing. Gaps of up to 2 weeks are
interpolated in log space; longer gaps are left open, and a model only trains on the gap-free stretch
that ends at its origin.

**Models** (`forecasting/models.py`), from simplest up:
| Model | Idea | Why it's there |
|-------|------|----------------|
| last_value | tomorrow = today | the bar every model must clear |
| seasonal_naive | same week last year × (last 4 weeks ÷ same 4 weeks last year) | onion and tomato prices are strongly seasonal; pre-registered baseline |
| ets | Holt-Winters on log price, damped trend + 52-week additive season | standard statistical model |
| gbm | gradient boosting, one model per horizon, predicts log(y[t+h]/y[t]) from momentum, volatility, level-vs-last-year and week-of-year | ML option that can use more signals |

**Evaluation** (fixed in the pre-registration before any data): rolling origin. Every week from
2024-01-01 is an origin; every model is refit on data up to that origin only and scored on the next 4
unseen weeks. Metrics are MAE (₹/quintal), MAPE and MASE (scaled by the seasonal-naive in-sample error).
A spike means price[t+4] ≥ 1.3 × price[t]. The hit rate is reported with a Wilson 95% interval, because
there are few spikes.

**Leakage guard:** `tests/test_forecasting.py::test_no_lookahead_leakage` multiplies every price after
a cut-off by 10 and checks that no forecast whose target window ends before the cut-off changes.

**Performance note:** HistGradientBoosting's OpenMP threads made each fit 33× slower on these tiny
training sets (20 s vs 0.6 s per call, measured on this laptop). The model now runs single-threaded
through `threadpoolctl`.

## What the real data said (2026-12-07, 149 origins)
Gradient boosting beat last-value at 4 weeks by 8.2% (onion) and 13.1% (tomato) in MAE; ETS was better for
onion at 1 week but worse than last-value for tomato beyond 1 week. Spike recall: tomato 10/30 (GBM),
onion at most 2/12, so onion alerts are not reliable. Tables: `results/forecast/`, summary in `README.md`.
