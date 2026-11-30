# Changelog

## 1.2 – 30 November 2026
- New `10_homogeniteit.py`: homogeneity check of the selected stations. A: other NOAA station IDs with the same ICAO
  code or within 2 km in the study years, record ending early; B: change in reporting (share of values in tenths,
  hours per day) per 6-month block; C (after step 2): SNHT step test on the monthly station − ERA5 difference of the
  daily maximum and minimum, Monte Carlo 95 % critical value, flag at a step ≥ 0.5 °C. It flags only; it is not part
  of the frozen analysis. `--zelftest` checks it on synthetic data.

## 1.1 – 29 November 2026
- Self-contained: the suite's correction module (`era5_kustcorrectie.py` + params, commit 4c03733, unchanged) is
  included in `suite/`, and the Köppen–Geiger map (Beck et al. 2023, 1991–2020, 0.1°) in `data/`. No other part of
  the Thermopoulos suite is needed. `--suite` and `--koppen` are only needed to use another copy or map.
- Suite search order: `--suite`, `THERMOPOULOS_SUITE`, the included copy (no longer the parent folder or cwd, so an
  unintended copy is never picked up).
- Test: the fit/test block check is per zone, as the analysis plan and `05_fit.py` work (it failed in 1.0 when one
  block was test in one zone and fit in another).

## 1.0.1 – 29 November 2026
- `geo.afstand_tot_water`: the local grid no longer runs past the pole (crash 'latitude must be >= -90'
  for a station near the South Pole in step 1). No effect on stations elsewhere.

## 1.0 – 29 November 2026
- First version: objective worldwide station selection (Köppen, coast, lakes, cold-coast boxes, fit/test by
  region blocks), ERA5 fetch in CSV, the suite's correction rebuilt with switchable design choices (checked
  identical to the suite), step-1 cross-check, diagnosis, fit per zone with parameter file, lake-mask test,
  KNMI long-series comparison with GEV quantile mapping, Word report in Dutch and English.
