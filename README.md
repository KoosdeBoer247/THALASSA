# THALASSA

**Temperature & Heat Accuracy at Lakes And Seashores: Station Assessment**

A research suite that tests how ERA5 (Open-Meteo, `era5_seamless`) represents
heat at coastal weather stations worldwide, and how the ERA5 coastal correction
of the Thermopoulos suite (HESTIA / PYROX / Klimatos) should be shaped per
climate zone. Author: Koos de Boer.

THALASSA **never changes the Thermopoulos suite**. It uses the suite's
correction module (`era5_kustcorrectie.py`) read-only, so every number is the
suite's own. An unchanged copy of that module is included in `suite/`, so
THALASSA runs on its own, without the rest of the suite. Its end product is a parameter file with correction factors per
zone (`thalassa_correctiefactoren.json`) and a research report in Dutch and
English; the suite uses the factors only after the author approves.
The Netherlands are outside the study's changes: there the correction stays as it is.


## About the name

*Thalassa* is the Greek word for "sea" and, in Greek mythology, the primordial
goddess who was the sea itself; one classical dictionary calls her a
personification of the Mediterranean. Greco-Roman mosaics show her as a woman
half-submerged in the sea, half in the water and half on land, which is
exactly the situation of an ERA5 coastal grid cell. In one of Aesop's fables
the sea defends herself after a shipwreck: but for the winds, she says, she is
by nature as calm and safe as the land. The coastal correction in this suite
likewise depends on the wind: whether it blows from the sea or from the land.
In another fable the rivers complain that the sea turns their sweet water salt;
THALASSA treats inland lakes separately from the sea.

Sources: theoi.com (Thalassa); Aesop, Fables (Perry 168, 412).

## Requirements

Python 3.10+, `numpy`, `pandas`, `scipy`, `matplotlib`, `global-land-mask`,
`python-docx`, `Pillow`, `rasterio` (see `requirements.txt`):

    pip install -r requirements.txt

Everything else is included:
- `suite/`: the three files THALASSA needs from the Thermopoulos suite
  (`era5_kustcorrectie.py` from commit e9bcdf2 with f_land at local hour, its parameter file, unchanged;
  origin and checksums in `suite/BRON.md`);
- `data/koppen_geiger_0p1.tif`: the Köppen–Geiger map of Beck et al. (2023),
  1991–2020, 0.1° (from gloh2o.org/koppen, CC BY 4.0).

NOAA, Open-Meteo and KNMI data are fetched by the scripts (KNMI files can also
be put by hand in `<werk>/knmi`).

## Run order

All steps write into one working folder (`thalassa_werk`, or `--werk`, or the
`THALASSA_WERK` environment variable). No arguments are needed: the scripts use
the included suite copy and Köppen map. `--suite <folder>` (or `THERMOPOULOS_SUITE`)
only to test another copy of the suite; `--koppen <map.tif>` only for another map.

In Spyder: open the script and press F5, or in the console
`runfile('01_selectie.py', wdir='<THALASSA folder>')`.

| Step | Script | What | Network |
|---|---|---|---|
| 0 | `tests/test_thalassa.py` | end-to-end test with made-up data; checks the core against the suite | none |
| 0 | `tests/test_besluit.py` | unit test of the adoption rule and the uncertainty numbers (version 1.17) | none |
| 1 | `01_selectie.py` | objective station selection, fit/test split, world map | NOAA |
| – | *freeze* | record the checksum of `selectie/thalassa_stations.csv` in `ANALYSIS_PLAN.md` | – |
| 1c | `10_homogeniteit.py` | homogeneity check: A other station IDs nearby, B change in reporting, C step in station − ERA5 for daily max, min and range (after step 2), D step in station − station for neighbours within 75 km, with the likely cause; flags only | none |
| 1d | `11_indices.py` | exploratory: wet-bulb temperature, WBGT and UTCI (shade and sun, with the suite's MRT) from ERA5 against the station, raw and after the temperature correction, with dew-point and wind error separated (after step 2; ANALYSIS_PLAN 6c) | one extra ERA5 variable per station and season |
| 1b | `09_oude_data_omzetten.py` | bring in stations fetched earlier (phase 4, step 1); not since version 1.3 (old season windows) | none |
| 2 | `02_ophalen.py` | ERA5 per station, resumable; stops at the Open-Meteo daily limit | Open-Meteo |
| 3 | `03_toets.py` | frozen step-1 test (cross-check) and the current suite per zone | none |
| 4 | `04_diagnose.py` | where the deviations come from (T_cel, T_land, land term, island term, spread) | none |
| 5 | `05_fit.py` | form per zone on fit stations, judged on test stations; writes the parameter file | none |
| 6 | `06_meren.py` | lake stations: suite mask against a mask with large lakes | none |
| 7 | `07_knmi.py` | ERA5 against KNMI 1951–2025: spread, error behaviour A/B, GEV quantile mapping | KNMI, Open-Meteo |
| 8 | `08_rapport.py` | report in Dutch and English (Word), from whatever results exist | none |

Seasons (`thalassa/seizoen.py`): May–September in the north; November–March in
the south as one summer, named after the year it ends in (season 2018 =
November 2017 – March 2018); the whole year in the tropics (Köppen A).

Step 2 and 7 may need several days because of the Open-Meteo daily limit; just
run them again the next day.

## Layout

```
thalassa/            core package
  config.py          settings (thalassa_config.json), suite import
  noaa.py            NOAA station list and ISD-Lite (NODD locations)
  geo.py             Köppen, zones, cold-coast boxes, lakes, distances
  model.py           the suite's correction rebuilt with switchable choices
  maten.py           measures and the decision rule
  kaarten.py         world, regional and result maps
  rapport.py         Word report (NL/EN)
suite/               unchanged copy of era5_kustcorrectie.py + params (see BRON.md)
data/                Köppen map (Beck et al. 2023), Natural Earth lakes, stations used earlier
tests/               end-to-end test
ANALYSIS_PLAN.md     frozen plan: rules, measures, decisions
```

## Data storage

Everything is plain CSV/JSON; no pickle files. Per station:
`stations/station_<ICAO>.csv.gz` (per UTC hour: T_obs, T_cel, ghi, bewolking,
wind10, windrichting and every land cell `T_land_<lat>_<lon>`) and
`stations/cellen_<ICAO>.csv` (land cells: position, height, distance, damping D).

## Licences and sources

NOAA ISD (public), KNMI daily data (open data), Open-Meteo (CC BY 4.0, ERA5 by
ECMWF/Copernicus), Natural Earth (public domain), Köppen–Geiger map of Beck et al.
(2023, CC BY 4.0).

`12_zonnefase.py` (exploratory, version 1.16): sun phase and day/night factors per zone; see ANALYSIS_PLAN section 6d. Changes no decision.

Version 1.17 (after an independent review): `05_fit.py` also reports the deployed form and the uncertainty per zone; ANALYSIS_PLAN section 5b points 9 and 10 state the limits of the test honestly. The zone rules count as hypotheses until the independent test of section 6d.
