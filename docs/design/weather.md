# Design note: rainfall source

## Choice: Open-Meteo historical archive (ERA5 reanalysis)
- Licence: data CC BY 4.0. Attribution: "Weather data by Open-Meteo.com", ERA5 from ECMWF/Copernicus.
- No API key; free for non-commercial use under 10,000 calls a day. A full history load is 8 calls (one
  per district), and the daily DAG makes 8 more.

## Alternatives considered
- **IMD gridded rainfall on data.gov.in (GODL):** published as one resource per month, and many say
  "the API for this resource does not exist". Not usable for a daily pipeline without hundreds of manual
  downloads.
- **IMD district tables on mausam.imd.gov.in:** HTML pages, no documented API; would mean scraping.
- **NASA POWER:** its `robots.txt` disallows `/api/`, the same issue as below, so no gain.

## robots.txt note (for the owner to review)
`archive-api.open-meteo.com/robots.txt` says `Disallow: /`. robots.txt tells **crawlers** what not to
index. Open-Meteo's documentation offers this endpoint for scripted use, and we make a handful of
documented API calls; we don't crawl. We think that respects the intent. If the owner prefers a strict
reading, the swap-in is CHIRPS monthly rainfall (public domain, bulk file downloads). Only
`mandi/weather.py` would change.

## Limitations
- One grid point per district (the HQ town's coordinates), not an area average over cropped land.
- ERA5 is a reanalysis model, not rain-gauge data. It is fine for monthly anomalies, but weak for
  local daily totals.
