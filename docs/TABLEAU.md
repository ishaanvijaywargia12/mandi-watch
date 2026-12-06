# Building and publishing the Tableau Public dashboard

Publishing needs the owner's own free Tableau Public account, so this part is manual.
Power BI Desktop is Windows-only, and this project is built on a Mac.

## 1. Make the extract
```bash
make warehouse forecast bi
```
This writes the CSVs in `results/bi/` (described in `bi/export.py`).

## 2. Connect (Tableau Public desktop app, free)
1. Open Tableau Public → Connect → **Text file** → `results/bi/weekly_market_prices.csv` (about 290 MB and 3.2M rows; not committed, so run `make bi` first).
2. In the data-source pane, add the other CSVs as **separate data sources** (not joins). Their grains
   differ, and joining them would duplicate rows.
3. Check the data types: `week_start` is Date, `modal_price` is Number (decimal), and `state` gets the
   geographic role State/Province (Country = India).

## 3. Sheets
| Sheet | Source | Build |
|-------|--------|-------|
| **National price** | national_weekly | Columns `week_start` (continuous week), Rows `modal_price`; band = `p25_price`–`p75_price` (dual axis, area); Filter `commodity` (single-value dropdown) |
| **Export-ban timeline** | national_weekly | Same line chart plus reference lines at 2019-09-29, 2020-09-14, 2022-05-13 and 2023-12-08 (labelled "export ban") |
| **State map** | weekly_market_prices | Filled map by `state`, colour = MEDIAN(`modal_price`), filters `commodity`, `week_start` (range) |
| **Market table** | weekly_market_prices | `state` › `district` › `market_name`, median price, SUM(`n_reports`) |
| **Forecast vs actual** | forecast_backtest | Columns `origin`; Rows `actual` and `forecast` (dual axis); filters `crop`, `model`, `h` |
| **Next 4 weeks + Hindi alert** | latest_forecast | Bars `forecast` by `h_weeks`, reference line `price_now`; a text tile showing `alert_hi` for `h_weeks` = 4 |
| **Rainfall** | rainfall_monthly | `month_start` × `anomaly`, colour by sign, filter `district` |

Hindi text renders correctly in Tableau Public (Unicode). If any glyph shows as a box, set the text
font to *Noto Sans Devanagari* or *Kohinoor Devanagari* (built into macOS).

## 4. Dashboard
Size 1200×900. Top: crop selector, the national price chart, and the Hindi alert tile. Middle: the state
map and the forecast-vs-actual chart. Bottom: the market table. Put a caption on the forecast chart giving
the measured backtest MAE and spike hit rate from `results/forecast/summary.json`. Never quote a number
that isn't in that file.

## 5. Publish (owner does this)
File → Save to Tableau Public → sign in with your own account. Tableau Public dashboards are **public**,
and AGMARKNET data under GODL-India may be republished with attribution. Add this to the dashboard:
*"Source: AGMARKNET via data.gov.in (GODL-India). Rainfall: Open-Meteo / ERA5 (CC BY 4.0)."*
