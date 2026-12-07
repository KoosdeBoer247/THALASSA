# Changelog

## 1.17 – 7 December 2026
- After an independent review (a separate agent that had not seen the project). No decision changes.
- `ANALYSIS_PLAN.md`: section 5b point 9 no longer calls its rule "the decision rule of section 5, fixed before the
  data": it borrows that rule's threshold and measures but judges against the current suite, uses the mean of |TXx|
  per station and has no "does not work" branch. New point 10 records the limits found (test stations used up by the
  later rules, low power, the deployed "suite by day, night off" never evaluated, fit and test sharing a region block
  where fixed step-1 stations lie, the tropical offset applied far inland in the suite). Status line: "frozen"
  refers to the version of 29 November only.
- `05_fit.py`: evaluates the deployed form `suite_dag` (suite by day, no correction at night) on the test stations
  and reports the numbers of the form that actually goes into the suite (`ingevoerde_variant`,
  `abs_txx_toets_ingevoerd`, `toets_ingevoerd`); per zone the paired |TXx| difference per station with a bootstrap
  95 % interval, the smallest detectable difference and the stations whose removal changes the decision
  (`onzekerheid`, also as columns in `fit_per_zone.csv`); the section-5 verdict of the current suite against raw ERA5
  (`oordeel_suite_fase4`).
- New `thalassa/besluit.py` (the adoption rule, unchanged, moved out of `05_fit.main()`) and `tests/test_besluit.py`.
- Report: the sentence that the test stations "played no part in the choice" is corrected; new table "Deployed form
  and uncertainty"; the statement on region blocks now says where fit and test share a block, from the station list.
- Run: `05_fit.py` and `08_rapport.py` (uses the data on disk; no download).

## 1.16 – 7 December 2026
- Author's idea: make the correction depend on the sun being up or down. Fixed as `ANALYSIS_PLAN.md` section 6d
  before any run: (1) f_land on the sun phase instead of the clock (share of day or night elapsed, mapped onto the
  Dutch reference day), (2) a day factor and a night factor per zone. Includes the rules of the later independent
  test.
- `thalassa/model.py`: `Keuze(fase='zon')`, `Keuze(nacht_factor=n)`, `zon_uur_nl`, `f_land_zon`. Defaults unchanged.
- New `12_zonnefase.py` (exploratory; changes no decision): B (now in the suite), Z1 (B on the sun phase), Z2 (sun
  phase with day and night factor fitted on the fit stations), judged on the test stations and inland controls.
- New `tests/test_zonnefase.py`; `tests/test_thalassa.py` checks night factor 0 = `overal_uit` and 1 = suite.
- Run: `12_zonnefase.py` (uses the data on disk; no download).

## 1.15 – 7 December 2026
- What goes into the suite is decided on the warmest day (author's decision; `ANALYSIS_PLAN.md` section 5b point 9):
  HESTIA is a heat-warning model. The plan's decision rule is applied against the current suite on the test stations:
  an option (chosen form or no correction) replaces the suite only when its mean absolute TXx error is at least 0.3 °C
  smaller and its daily-maximum MAE not larger (chosen form also passes the inland controls). Replaces the MAE-only
  adoption rule and the fallback of 1.11/1.12, which made the warmest day worse in Mediterraan and Droog. Zones whose
  best mean absolute TXx error stays above 3 °C get a warning (`waarschuwing_txx_C`).
- `05_fit.py`: mean absolute TXx error per option on the test stations (`abs_txx_toets`), the decision per criterion,
  `waarschuwing`; the log prints |TXx| and MAE for raw, suite and chosen form.
- `thalassa/rapport.py`: result table with the absolute warmest-day error of all three options; decision table with
  the criteria, "in the suite" and the warning; summary per zone leads with what goes into the suite; new
  conclusions on the warmest day and the night term; warning zones under the consequences; appendix headings name
  what goes into the suite.
- Run again: `05_fit.py`, `08_rapport.py`.

## 1.14 – 6 December 2026
- Report: clearer column names (author's remark that the three TXx columns were unclear). Tables with errors without,
  with the current and with the chosen correction get a two-level header: the measure on top ("Error warmest day
  (TXx)", "Error daily maximum (MAE)", "Error at night (MAE)"), the variant below ("without", "current suite",
  "chosen form"); captions explain each measure. Applies to the table per zone, the form table (now split into
  "result on the test stations" and "adoption rule and what goes into the suite"), Appendix A and Appendix B (which
  now also shows the night error). Table 5 says "without" instead of "raw". The night column of the factor table
  shows "at the coast" or "everywhere" (it showed "no" for `overal_uit`). Fixed column widths. No calculation changed.
- Run again: `08_rapport.py`.

## 1.13 – 6 December 2026
- Night term only in the temperate zone (author's decision after the 1.12 results; `ANALYSIS_PLAN.md` section 5b
  point 8): the Dutch night term of f_land corrects the ECMWF warm bias in stable night boundary layers and harms at
  59 of 84 stations outside the Netherlands, most in the tropics. Outside `nachtterm_zones` (only Gematigd) every
  correction is off at night everywhere: new `nacht='overal_uit'` in `thalassa/model.py`, new config key
  `nachtterm_zones`. `05_fit.py` deploys the chosen form with `overal_uit` outside those zones (`keuze`; the fitted
  form stays in `keuze_fit`). Fit, test and adoption unchanged.
- `tests/test_thalassa.py`: `overal_uit` gives no correction at night at any station and equals `kust_uit` at every
  coast station.
- `thalassa/rapport.py`: new section "The night term outside the Netherlands" (table per latitude band, explanation,
  Sandu et al. 2013 in the sources); form label for `overal_uit`; fixed the stray "not yet available" line under the
  findings per station and the outdated first sentence under the consequences; warning when the KNMI result file is
  older than version 1.9.
- Run again: `05_fit.py`, `08_rapport.py` (and `07_knmi.py` if not yet run in 1.9 or later).

## 1.12 – 6 December 2026
- Fallback (author's decision after the 1.11 results; `ANALYSIS_PLAN.md` section 5b point 7): a zone whose chosen
  form is not adopted gets the better of the current suite and no correction on the test stations. On the 1.11
  results: Droog no correction, Gematigd keeps the suite.
- `05_fit.py`: `in_suite_vorm` and `in_suite` per zone; the log prints "in the suite"; `fit_per_zone.csv` has an
  `in_suite` column.
- `thalassa/rapport.py`: column "In the suite" in the form table; summary, conclusions and Appendix A name what goes
  into the suite; consequences name zones decided by the fallback (test not independent there) and zones adopted
  with a negligible gain over the suite (< 0.05 °C MAE).
- Run again: `05_fit.py`, `08_rapport.py`.

## 1.11 – 6 December 2026
- Adoption rule tightened (author's decision; `ANALYSIS_PLAN.md` section 5b point 6): a zone's chosen form goes into
  the suite only when on the test stations it beats the current suite, is not worse than uncorrected ERA5, and passes
  the inland controls where the zone has them.
- `05_fit.py`: new fields `niet_slechter_dan_ruw`, `controle_getoetst`, `reden_niet_overnemen`; `fit_per_zone.csv` also
  holds the test MAE of raw, suite and chosen form; the log prints these numbers and the reason when a zone is not
  adopted. Fit and chosen forms unchanged.
- `thalassa/rapport.py`: form table with the columns "Not worse than raw" and "Controls"; method text and limitation
  describe the rule, its timing and the small number of test stations; the summary gives the reason for non-adoption.
- Run again: `05_fit.py`, `08_rapport.py`.

## 1.10 – 6 December 2026
- The suite applied the f_land coefficients (fitted per UTC hour in the Netherlands) per UTC hour everywhere, so far
  from the Netherlands the Dutch night coefficients were used in the afternoon. Found by an independent review;
  corrected in Thermopoulos (commit e9bcdf2): hour of f_land and day of the T_land day maximum and day mean shifted by
  round((lon − 5)/15) whole hours, 0 in the Netherlands. `suite/era5_kustcorrectie.py` replaced by that version
  (`suite/BRON.md`); parameter file unchanged.
- `thalassa/model.py`: the same local-hour shift (via the suite's `uur_verschuiving`).
- `tests/test_thalassa.py`: the core equals the corrected suite at a station with a shift of +11 h (whole local
  days), and the old UTC-hour behaviour differs there (3.1 °C in the test).
- `thalassa/rapport.py`: Methods explains the hour of day.
- `ANALYSIS_PLAN.md` section 5b point 5. Run again: `03_toets.py`, `04_diagnose.py`, `05_fit.py`, `06_meren.py`,
  `08_rapport.py` (and `11_indices.py` if wanted). Steps 1, 2, 7 and 10 keep their results.

## 1.9.2 – 6 December 2026
- `thalassa/rapport.py`: explains the two meanings of "night" (night rule: no sun, at most 10 W/m²; measure: 0–5 h
  solar time, which above about 50° latitude includes a few sunny summer hours) in Methods, Limitations, the
  findings per station and Appendix A; states the coast definition of the night rule and that its test runs on the
  simulated world. Dutch numbers in form labels with a decimal comma. No calculation changed.

## 1.9.1 – 5 December 2026
- `thalassa/model.py`: the night rule (`nacht="kust_uit"`, candidates V1, V2, V4–V6 and the step-1 proposals) now
  switches the correction off at night at every THALASSA coast station (type kust or eiland, sea within 10 km), not
  only where the suite's own coast flag says coast. Before, stations near the sea in a mostly-land cell kept the night
  correction plus the fitted offset, and their night error grew. Recorded in `ANALYSIS_PLAN.md` section 5b point 4.
  The current suite (V0) is unchanged.
- `tests/test_thalassa.py`: checks that no coast station gets a night correction under the night rule.
- `thalassa/rapport.py`: texts on the coast definition follow the fix.
- Run again: `03_toets.py`, `05_fit.py`, `08_rapport.py` (and `07_knmi.py` if not yet run in 1.9).

## 1.9 – 5 December 2026
- Three decisions taken after the results, recorded as such in `ANALYSIS_PLAN.md` section 5b: (1) the suite changes
  per zone only when the chosen form beats the current suite on the test stations; (2) KNMI stations need at least 15
  summers in both periods, so IJmuiden is left out, and trends are reliable only for the homogenised series of De Kooy,
  De Bilt and Vlissingen; (3) Brookings, Monte Real and Geraldton stay in Mediterraan and are named as a limitation.
- `05_fit.py`: `overnemen` per zone; the chosen form is also computed for every station of the zone
  (`resultaten/gekozen_per_station.csv`). Fitting unchanged.
- `07_knmi.py`: new columns `zomers_1951_1990`, `zomers_1991_2025`, `voldoende_data`, `gehomogeniseerd`,
  `trend_bruikbaar`, `eerste_zomer`, `laatste_zomer`. Numbers unchanged.
- `thalassa/kaarten.py`: Köppen-Geiger map (Beck et al. 2023 colours) with the analysed stations and the dropped ones.
- `thalassa/rapport.py`: homogeneity section, findings per station, adoption column, KNMI only for usable stations,
  extended limitations and sources; appendices A (all stations: raw, suite, chosen form), B (lake stations),
  C (dropped stations) and D (Köppen map with the stations), in landscape. Empty result files no longer stop the report.

## 1.8.2 – 5 December 2026
- `07_knmi.py`: the KNMI etmgeg files contain no station coordinates, so the 1.8.1 run used typed-in values. The
  coordinates now come from NOAA isd-history, the station list THALASSA uses elsewhere (differences up to 0.03°).
  ERA5 is fetched again under a new cache name (`era5_dagmax_<stn>_utc_isd.csv`); the coordinates used are in
  `knmi_per_station.csv`.

## 1.8.1 – 5 December 2026
- `07_knmi.py`: reads the station coordinates from the current KNMI file header (`# 235   4.781  52.928 ...`, without
  the colon of older files). Before, the coordinates stayed empty, Open-Meteo refused the request ("Cannot initialize
  Float from invalid String value None") and the script wrongly reported the daily limit. Fallback: the KNMI
  coordinates of the six stations, printed when used.

## 1.8 – 5 December 2026
- Homogeneity decision recorded in `ANALYSIS_PLAN.md` section 6b, on the final run of `10_homogeniteit.py` (all 118
  stations with ERA5): LIRF, LCLK and KDXR dropped (SUSPECT, a step at the station shown by a neighbour); all 35 CHECK
  stations stay in. The eight US CHECK stations were checked in NOAA HOMR: no confirmed move or sensor change in the
  month of a step (details and caveats in section 6b).
- `thalassa_config.json`: new `uitgesloten_homogeniteit` (dropped stations with reason). `thalassa/werk.py` leaves
  them out of steps 03–06 and 11 and prints so; `10_homogeniteit.py` still checks all stations.
- New `tests/test_uitsluiten.py`; the fake-world tests use an empty exclusion list (their fake stations reuse real
  ICAO codes).
- No rule, measure, candidate or threshold changed.

## 1.7 – 3 December 2026
- `11_indices.py` also computes the mean radiant temperature (MRT), WBGT in the sun and UTCI in the sun, exactly as
  the Thermopoulos Data Engine does (Liljegren globe, ISO 7726 MRT, wind at 1.5 m with z0 = 0.03 m), with the suite's
  `thermal_env.py`, now included unchanged in `suite/` (commit 4c03733, see `suite/BRON.md`). Radiation comes from
  ERA5 for the station values too, as ISD-Lite has none (ANALYSIS_PLAN section 6c, addition 1.7). Self-test extended.
- `requirements.txt`: pvlib (sun elevation, as in the suite).
- No frozen script, rule, measure or decision changed; `11_indices.py` has not yet been run on real data.

## 1.6.1 – 3 December 2026
- `10_homogeniteit.py`: months that follow each other are now found from month numbers instead of pandas Period
  arithmetic. Older pandas versions printed many "overflow encountered in scalar multiply" warnings at the first month
  of each series; the results are the same (self-test unchanged).

## 1.6 – 3 December 2026
- New `11_indices.py` (exploratory, `ANALYSIS_PLAN.md` section 6c): wet-bulb temperature, WBGT in the shade and UTCI
  in the shade from ERA5 against the station (ISD-Lite temperature, dew point and wind), raw and with the suite's
  corrected temperature, with the dew-point and wind error separated; wind class (sea/mixed/land) from the station
  against ERA5 on hot days. Fetches one extra ERA5 variable (dew point) per station and season, cached; run it after
  step 2 is complete. `--zelftest` checks the formulas and the ISD-Lite reader; `--alleen-cache` works offline.
- New `tests/test_indices.py`: end-to-end check on fake data.
- `requirements.txt`: pythermalcomfort (only for `11_indices.py`).
- No frozen script, rule, measure or decision changed.

## 1.5 – 2 December 2026
- `10_homogeniteit.py`, part C: the daily maximum, minimum and range (max - min) are each tested on their own (a new
  screen or a move changes them differently); no break in the first and last 6 months (the SNHT favours the ends);
  critical value by Monte Carlo with AR(1) noise of the series' own month-to-month correlation, estimated without the
  step itself; seasons as in `thalassa/seizoen.py`.
- New part D: station - station for every two stations within 75 km (no ERA5 involved, works after step 1). Per
  flagged pair it says which station changed where that can be told, and per station flagged in C the likely cause:
  station, ERA5/weather (a neighbour steps the same way, their difference does not) or open.
- `--zelftest` also checks the edge rule, correlated noise and a pair with one moved station.
- One word per station, at the top of the report: SUSPECT, CHECK, OK or WAIT (part C not yet possible) (see ANALYSIS_PLAN section 6b).
- Figures of an earlier run are removed at the start; no line drawn across the months between two seasons;
  readable names in the cause line.
- `ANALYSIS_PLAN.md` section 6b: the homogeneity rule. A station is never dropped because station and ERA5 differ
  much; only for a shown change at the station itself. Decisions are recorded there before step 3.

## 1.4 – 1 December 2026 (review)
No rule, measure or decision changed.
- `config.laad_suite`: loads exactly the intended `era5_kustcorrectie.py` and prints its path and checksum. Before, a
  module of that name imported earlier in the same Python session (e.g. Spyder with the Thermopoulos suite open) could
  silently be reused.
- `geo.afstand_tot_water`: distance also correct across the 180th meridian (no selected station is affected).
- `04_diagnose.py`: uses the same season hours as the measures (version 1.3 seasons).
- `07_knmi.py`: ERA5 daily maximum per UTC day, as KNMI's TX is over 0-24 UT (before: per local day); new cache file name.
- `03_toets.py`: the step-1 cross-check states that it uses the version 1.3 seasons; the official result stays the frozen one.
- Report: seven candidates (V6 was missing in the text), "absolute TXx error", larger type in the Dutch report (14 pt).
- Regional maps: legend beside the map (it hid stations, e.g. Madeira) and lakes in the legend.
- `ANALYSIS_PLAN.md`: the table of frozen files had not been updated in 1.0.1-1.3 for seven files; now current, plus
  `thalassa/seizoen.py` and `10_homogeniteit.py`; study period in section 2 matches the seasons.

## 1.3 – 30 November 2026
- Seasons (new `thalassa/seizoen.py`): the southern summer November–March is now one season, named after the year it
  ends in (season 2018 = November 2017 – March 2018); before, a calendar year held January–March and November–December,
  parts of two different summers. Stations with Köppen class A (tropics) use the whole year, because their hottest
  months do not follow the hemisphere (Mumbai April–May, Darwin October–November).
- `02_ophalen.py` fetches per season, also ISD-Lite for 2017 where needed, and writes `station_<ICAO>.json` with the
  periods; a station file made for other periods is rebuilt (cached periods are reused, only missing ones fetched).
- `maten.py`: TXx per season; only hours inside the seasons of the study years count.
- Analysis plan, README and report text updated. `09_oude_data_omzetten.py` should not be used any more: old data has
  the old windows.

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
