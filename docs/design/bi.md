# Design note: BI and Hindi alerts (M5)

- **Tableau Public** (free, works on Mac; Power BI Desktop is Windows-only). It reads flat CSVs, so
  `bi/export.py` writes one CSV per grain and they're used as separate data sources, not joined.
  Building and publishing is a manual step for the owner: `docs/TABLEAU.md`.
- **Hindi alerts** (`bi/alerts.py`): the model with the lowest 4-week MAE in the backtest forecasts from
  the latest week. If the 4-week forecast is ≥ 30% above today's price, which is the same spike rule as
  the backtest, a plain-Hindi warning is produced. Otherwise a calm one-line summary is produced.
  - Every warning states the model's **measured** backtest hit rate ("5 में से 3 उछाल पहले से पकड़े"), so a
    farmer or trader knows how much to trust it. With no spikes in the backtest, it says reliability
    couldn't be measured.
  - Prices use Indian digit grouping (₹1,23,456) and say "per quintal" (प्रति क्विंटल), the unit mandis
    use.
  - The text is template-based, not machine-translated, so it is predictable and testable.
