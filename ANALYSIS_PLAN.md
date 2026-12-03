# THALASSA analysis plan

Status: **frozen on 29 November 2026, before any new data was fetched.**
Author: Koos de Boer. This plan extends the earlier plans ("Analyseplan:
ERA5-kustcorrectie buiten de gematigde zone" and "Ontwerp ERA5-kustcorrectie
per klimaatzone"); the step-1 test fixed there stays valid and is run unchanged.

## 1. Question

How should the ERA5 coastal correction of the Thermopoulos suite be shaped
per climate zone outside the Netherlands, and what does the behaviour of ERA5
at the hot end mean for HESTIA/PYROX and Klimatos?

## 2. What stays fixed

- The Dutch correction (frozen 19 November 2026, gradual transition 27
  November 2026). THALASSA does not change the suite.
- The model and its parameters as in `era5_kustcorrectie.py` /
  `era5_kustcorrectie_params.json` of the suite version used.
- Study period: five seasons 2018–2022 (see section 4: May–September north, November–March south as one
  summer, the whole year in the tropics; version 1.3).

## 3. Stations (step 1, `01_selectie.py`)

Rules as in the script header and `thalassa_config.json`:
- candidates: NOAA ISD with ICAO code, active over the whole period, not in the Netherlands, on land in the mask;
- type: coast (sea ≤ 10 km), lake (large Natural Earth lake ≤ 10 km, sea ≥ 30 km), inland control (sea 15–60 km);
- zone: Köppen class (Beck et al. 2023) → Tropen, Subtropen, Mediterraan, Droog, Gematigd (temperate, outside the
  Netherlands; included now by the author's decision of 29 November 2026), Arctisch (not studied); coastal stations
  in an upwelling box (California, Humboldt, Benguela, Canary current) are "Koude kust";
- 20 stations per zone (15 % inland controls), spread by farthest-point order, at most 3 per 30° block, data
  complete enough (≥ 75 % of hours in the whole year and the warm half, in ≥ 4 of 5 years);
- 10 lake stations;
- fit/test: the 28 stations of phase 4 and step 1 are fit; new coastal stations go to fit or test by whole 30° blocks
  (seed 2026) so that about half of each zone is test.

The station list is frozen after step 1 by recording its checksum here:
`selectie/thalassa_stations.csv` sha256: **(to be filled in after step 1)**.

## 4. Measures

Seasons (version 1.3, 30 November 2026, before step 2): May–September in the north; November–March in the south as
one summer, named after the year it ends in (season 2018 = November 2017 – March 2018); the whole year in the tropics
(Köppen A: Af, Am, Aw), because the hottest months there do not follow the hemisphere. Five whole seasons 2018–2022
per station (`thalassa/seizoen.py`). Until version 1.2 the southern half years were cut by calendar year (January–March
and November–December of the same year, two different summers) and the tropics used the hemisphere's half year. The
station selection of step 1 was made with the old windows; its data check also required ≥ 75 % over the whole year.

Error = ERA5 − observation. TXx error (highest value per season); mean and MAE of the daily maximum (all days with ≥ 20 observed hours,
local solar time); afternoon (12–17 h) and night (0–5 h) MAE; spread = day-to-day spread of the daily maximum
(ERA5 / observation, after removing the monthly mean).

## 5. Decisions

- **Phase-4 rule:** a form *works* when |TXx error| drops by ≥ 0.3 °C and the daily-maximum MAE does not grow;
  *does not work* when either grows by ≥ 0.3 °C; otherwise *undecided*.
- **Step 1** (frozen 28 November 2026): unchanged, official result from `toets_stap1.py`.
- **Form per zone** (`05_fit.py`): candidates V0–V6; score = mean daily-maximum MAE on fit stations; simplest
  candidate wins unless a more complex one lowers the score by ≥ 0.05 °C. Judged once on the test stations: phase-4
  rule against uncorrected ERA5, and better than the current suite when its MAE is lower. Inland controls: not worse
  than the suite by more than 0.05 °C.
- **Lakes** (`06_meren.py`): the lake mask helps when the daily-maximum MAE is lower and |TXx error| at most 0.3 °C
  larger than with the suite's mask.
- **KNMI** (`07_knmi.py`): behaviour A when the 95 % interval of the trend of (P95 ERA5 − P95 station) contains 0 and
  not the value expected under B ((k − 1) × trend of the station's P95); B in the opposite case; otherwise undecided.
  GEV mapping fitted on 1951–1990, judged on 1991–2025 (MAE of TXx, 20-year return level, trend).

## 6. Not part of this plan

Changing the suite; fitting new Dutch parameters; urban heat; the Arctic zone; the data of Warren Lewis (expected
January 2027), which will be an independent comparison afterwards.

## 6b. Homogeneity of the stations (version 1.5, 2 December 2026, before step 3)

`10_homogeniteit.py` checks every station for a change in the study years and gives one word per station:

- **SUSPECT** – a change at the station itself is shown: the neighbours within 75 km put a step at this station
  (station − station, no ERA5 involved), or a step in station − ERA5 falls within 6 months of another station ID at
  the same place starting or ending.
- **CHECK** – a step in station − ERA5 whose cause is open, or a step against a neighbour where it cannot be told
  which station changed.
- **OK** – no step; only a change in reporting or another ID at the same place; or a step that the neighbours put
  on ERA5 or the weather.
- **WAIT** – nothing found so far, but the test against ERA5 could not run yet (step 2 not complete). Decisions are
  taken only on a run without WAIT stations.

Rule:

1. A station is never dropped because station and ERA5 differ much, or because that difference varies: that
   difference is what THALASSA measures, and dropping on it would make ERA5 look better than it is.
2. A station is dropped only for a shown change at the station itself: SUSPECT, or CHECK where the station history
   (NOAA isd-history, WMO OSCAR/Surface, the national service) confirms a move or a new screen or sensor in the
   study years.
3. CHECK stations without such confirmation stay in.
4. The decision per station is recorded here, with its reason, after the last run of `10_homogeniteit.py` and before
   step 3 (`03_toets.py`). After that the station list is frozen with its checksum.

Stations dropped: (to be filled in before step 3)

## 6c. Heat-stress indices at the coast (exploratory, version 1.6, 3 December 2026, before step 3)

Why: the literature review (3 December 2026) shows that recomputing humidity with a corrected temperature is right
only when the ERA5 dew point is right, and that the ERA5 dew point at coasts can be too dry (Dry and Mediterranean
zones, Lewis et al. EGU 2026) or too moist (the Dutch result). Wind speed and wind direction of ERA5 are also least
reliable at the coast. Whether the suite's corrected temperature gives a reliable wet-bulb temperature, WBGT or UTCI
at the coast is therefore an open question.

Status: **exploratory.** No rule of sections 3–6b changes. No decision about the form of the correction per zone
rests on this analysis, and its results are not used to choose or drop stations. The measures below are fixed now,
before any ERA5 dew point has been fetched, so that the analysis cannot be shaped by its results.

Script: `11_indices.py`. Data: the station files of step 2 (ERA5 temperature, wind speed and wind direction of the
site cell), the station's own temperature, dew point, wind direction and wind speed (ISD-Lite), and one extra ERA5
variable, the dew point of the same site cell (`dew_point_2m`, era5_seamless, cell_selection=land). Corrected
temperature: the suite as it is (`model.correctie`, default choices).

Indices, hourly: Tw = psychrometric wet-bulb temperature (solved exactly, pressure from the station height);
WBGTs = WBGT in the shade, approximated as 0.7·Tw + 0.3·T; UTCIs = UTCI in the shade (mean radiant temperature =
air temperature, wind at 10 m limited to 0.5–17 m/s, pythermalcomfort). WBGT and UTCI in the sun are left out: airports
do not measure radiation or globe temperature, so there is no station value to compare with.

Variants from ERA5: `ruw` (ERA5 temperature, dew point, wind); `cor` (corrected temperature, ERA5 dew point and
wind); `cor_td` (corrected temperature, station dew point, ERA5 wind: the wind error remains); `cor_v` (corrected
temperature, ERA5 dew point, station wind: the dew-point error remains). The ERA5 dew point is never above the
temperature it is paired with.

Measures (error = ERA5 − station): per index and variant, the mean error and the MAE of the daily maximum, on all
days and on hot days. Days, seasons and the 20-hour rule as in section 4; a day counts when 20 hours have station
temperature, dew point and wind. Hot day = station daily maximum temperature at or above the station's own 90th
percentile in the study seasons. Also, on hot days at the hour of the station's highest Tw: the dew-point error and
the wind-speed error. Wind class at the hour of the station's maximum temperature on hot days, from the suite's own
table of km of land against the wind (F): sea F ≤ 1 km, land F ≥ 10 km, mixed in between; the share of hot days on
which the ERA5 wind direction gives the same class as the station's, and the `cor` error of Tw per station class.
Calm hours have no class. Results are reported per station and per zone and type.

Reading, fixed now: the index error that remains after the temperature correction (`cor`) is judged against the
spread of the index categories in use (WBGT categories a few degrees apart, UTCI categories about 6 °C apart).
`cor_td` and `cor_v` show which input causes what remains. The station dew point needs its own homogeneity check
before any later use beyond this exploration.

Cost: about one Open-Meteo request per station and season (one variable); this runs after step 2 is complete, so
that it does not take quota from step 2.

Addition (version 1.7, 3 December 2026, still before any ERA5 dew point was fetched and before `11_indices.py` was
ever run on real data): three sun indices are added, computed exactly as the Thermopoulos Data Engine does, with the
suite's own `thermal_env.py` (unchanged copy in `suite/`): MRT = mean radiant temperature (globe temperature after
Liljegren et al. 2008 from global radiation, sun elevation via pvlib, cloud, humidity and the wind at 1.5 m from a
log profile with z0 = 0.03 m, then ISO 7726); WBGTz = 0.7·Tw + 0.2·Tglobe + 0.1·T (the suite's formula); UTCIz = UTCI
with that MRT and the wind at 10 m. Global radiation and cloud come from ERA5 for the station values too (ISD-Lite has
no radiation), so these sun indices show how the errors in temperature, dew point and wind work out in the sun through
globe and MRT; the error in the ERA5 radiation itself is not measured. Measures, variants, days and reading as above.

## 7. Frozen files (sha256, first 16 characters)

| File | sha256 |
|---|---|
| `01_selectie.py` | da11d5fec7b0546d (version 1.1) |
| `02_ophalen.py` | d9d5e768913626e6 (version 1.3) |
| `03_toets.py` | f663732054999e01 (version 1.4) |
| `04_diagnose.py` | 7c6e7dfd4222602c (version 1.4) |
| `05_fit.py` | 75c4437f4ff66264 |
| `06_meren.py` | c920bfda4ddde461 |
| `07_knmi.py` | d55b9a007782b005 (version 1.4) |
| `08_rapport.py` | 80f635e265cd1020 |
| `09_oude_data_omzetten.py` | e7e7bd6146f70ce0 |
| `10_homogeniteit.py` | 43ce1ce89b4e7d1f (version 1.6.1; quality check, flags only) |
| `11_indices.py` | c9f8e7089d66d77d (version 1.7; exploratory, section 6c) |
| `suite/thermal_env.py` | 6bb9343bcc7d866e (version 1.7, unchanged copy, commit 4c03733) |
| `tests/test_indices.py` | 2badaa07d0dfba89 (version 1.6, new) |
| `thalassa_config.json` | 71b802760f56f96e (version 1.3) |
| `tests/test_thalassa.py` | ae86c4a287a6e3d8 (version 1.3) |
| `thalassa/__init__.py` | e3b0c44298fc1c14 |
| `thalassa/config.py` | 026de5d175b979e2 (version 1.4) |
| `thalassa/geo.py` | d232c3d4d6b4325d (version 1.4) |
| `thalassa/kaarten.py` | b8f70ff2e691675a (version 1.4) |
| `thalassa/maten.py` | d1b0e08d50105a90 (version 1.3) |
| `thalassa/model.py` | c5e610cc914d25ff |
| `thalassa/noaa.py` | 03df0b6cbb8a355b |
| `thalassa/rapport.py` | f727ddf10ee4a662 (version 1.4) |
| `thalassa/seizoen.py` | ccd95cc550d15de9 (version 1.3, new) |
| `thalassa/werk.py` | 4cae793dda19fd3e |
| `docs/bevroren_stap1/era5_ophalen.py` | 65c2add1449f7b10 |
| `docs/bevroren_stap1/export_ruw.py` | db3d1fc69b9a144b |
| `docs/bevroren_stap1/toets_stap1.py` | a1eff6a9085b5463 |
| `docs/bevroren_stap1/verken_varianten.py` | 406083cf4736a0f7 |

The step-1 files in `docs/bevroren_stap1` keep the checksums recorded on 28 November 2026.

Note (version 1.1, 29 November 2026, before step 1 was run): `01_selectie.py` changed only in how the Köppen map is
found: `--koppen` now defaults to the included `data/koppen_geiger_0p1.tif` instead of being required. The selection
rules are unchanged (previous sha256 251ac310362c15de). The suite's correction module is now included unchanged in
`suite/` (see `suite/BRON.md`: commit 4c03733, sha256 `era5_kustcorrectie.py` bb62c1352436b6e8,
`era5_kustcorrectie_params.json` d1db5f07598dc1ca).

Note (version 1.4, 1 December 2026, review before step 3): no rule, measure or decision changed. Corrections: the suite
correction is loaded from exactly the intended file and its path and checksum are printed (an earlier import in the same
Python session could otherwise be reused); distance to water also correct across the 180th meridian (no selected
station is affected); `04_diagnose.py` uses the same season hours as the measures; `07_knmi.py` fetches ERA5 per UTC day,
as KNMI's daily maximum is over 0–24 UT; `03_toets.py` states that its step-1 cross-check uses the version 1.3 seasons;
report text and maps clarified (seven candidates, absolute TXx error, larger type in the Dutch report, map legend beside
the map). The table above had not been updated in versions 1.0.1–1.3 for seven files; it now lists the current
checksums of all frozen files.
