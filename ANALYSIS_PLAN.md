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
- Study period: warm half of 2018–2022 (May–September north, November–March south).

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

## 7. Frozen files (sha256, first 16 characters)

| File | sha256 |
|---|---|
| `01_selectie.py` | da11d5fec7b0546d (version 1.1; see note) |
| `02_ophalen.py` | d9d5e768913626e6 (version 1.3, seasons) |
| `03_toets.py` | 4c39d703a917496a |
| `04_diagnose.py` | fd2db0e48ae30449 |
| `05_fit.py` | 75c4437f4ff66264 |
| `06_meren.py` | c920bfda4ddde461 |
| `07_knmi.py` | 17bca239ecb5140b |
| `08_rapport.py` | 80f635e265cd1020 |
| `09_oude_data_omzetten.py` | e7e7bd6146f70ce0 |
| `docs/bevroren_stap1/era5_ophalen.py` | 65c2add1449f7b10 |
| `docs/bevroren_stap1/export_ruw.py` | db3d1fc69b9a144b |
| `docs/bevroren_stap1/toets_stap1.py` | a1eff6a9085b5463 |
| `docs/bevroren_stap1/verken_varianten.py` | 406083cf4736a0f7 |
| `tests/test_thalassa.py` | c7dcc592e601ab63 |
| `thalassa/__init__.py` | e3b0c44298fc1c14 |
| `thalassa/config.py` | c061759d680fc094 |
| `thalassa/geo.py` | 2ec289e9e0af8c7b |
| `thalassa/kaarten.py` | 5ce885fabcb1a144 |
| `thalassa/maten.py` | 201c87084cb7c391 |
| `thalassa/model.py` | c5e610cc914d25ff |
| `thalassa/noaa.py` | 03df0b6cbb8a355b |
| `thalassa/rapport.py` | 5057fe63559c0de6 |
| `thalassa/werk.py` | 4cae793dda19fd3e |
| `thalassa_config.json` | 006cb5d42ec353a1 |

The step-1 files in `docs/bevroren_stap1` keep the checksums recorded on 28 November 2026.

Note (version 1.1, 29 November 2026, before step 1 was run): `01_selectie.py` changed only in how the Köppen map is
found: `--koppen` now defaults to the included `data/koppen_geiger_0p1.tif` instead of being required. The selection
rules are unchanged (previous sha256 251ac310362c15de). The suite's correction module is now included unchanged in
`suite/` (see `suite/BRON.md`: commit 4c03733, sha256 `era5_kustcorrectie.py` bb62c1352436b6e8,
`era5_kustcorrectie_params.json` d1db5f07598dc1ca).
