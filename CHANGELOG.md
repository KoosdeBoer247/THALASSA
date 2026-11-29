# Changelog

## 1.0.1 – 29 November 2026
- `geo.afstand_tot_water`: the local grid no longer runs past the pole (crash 'latitude must be >= -90'
  for a station near the South Pole in step 1). No effect on stations elsewhere.

## 1.0 – 29 November 2026
- First version: objective worldwide station selection (Köppen, coast, lakes, cold-coast boxes, fit/test by
  region blocks), ERA5 fetch in CSV, the suite's correction rebuilt with switchable design choices (checked
  identical to the suite), step-1 cross-check, diagnosis, fit per zone with parameter file, lake-mask test,
  KNMI long-series comparison with GEV quantile mapping, Word report in Dutch and English.
