# THALASSA analysis plan

Status: **frozen on 29 November 2026, before any new data was fetched; amended since.** Sections 1–5 are the
frozen plan. Every later change is recorded in section 5b (points 1–10) and 6d with its date and with whether it
was made before or after results were known; most were made after. "Frozen" in this document refers to the
version of 29 November 2026 only.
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
  From version 1.10 the suite version is commit e9bcdf2 (6 December 2026): the fitted parameters are unchanged, but
  f_land uses the local hour instead of the UTC hour (section 5b point 5).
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
`selectie/thalassa_stations.csv` sha256: **006be87edda04e6c4f64c7cb07aa800aeb87b79feff86830e58816ef3a543215**
(118 stations; computed on the author's machine on 5 December 2026, after step 2 and the homogeneity decision of
section 6b, before step 3. The three stations dropped in section 6b stay in this file and are left out by
`thalassa/werk.py`.)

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

## 5b. Decisions after the results (versions 1.9–1.15, 5–7 December 2026)

These decisions were taken **after** steps 3–7 had produced their results. They are recorded as such; none of
them changes a rule, measure, candidate, threshold or zone assignment of section 5, and none changes a number in the
results.

1. **Adoption into the suite.** Section 5 judged the chosen form against the current suite on the test stations but did
   not say what follows from that judgement. Decision: per zone the suite changes only when the chosen form has a lower
   daily-maximum MAE on the test stations than the current suite (`beter_dan_suite`); otherwise the suite stays
   unchanged in that zone. `05_fit.py` writes this as `overnemen` per zone. On the results of 5 December this means:
   adopted in Tropen, Subtropen, Mediterraan, Koude kust and Droog; Gematigd stays the current suite. For Droog the
   inland-control rule failed (the chosen form is more than 0.05 °C worse than the suite at the inland controls); this
   is reported, and the zone warning applies.
2. **KNMI: enough data.** A station is used for the long-series comparison only with at least 15 summers in both
   periods (1951–1990 and 1991–2025; `MIN_ZOMERS = 15` in `07_knmi.py`). IJmuiden (225) does not meet this and is left
   out of the conclusions; it stays visible in `knmi_per_station.csv` with `voldoende_data = False`. Trends are
   called reliable only for the homogenised series of De Kooy (235), De Bilt (260) and Vlissingen (310)
   (`trend_bruikbaar`); for the other stations they are shown as an indication only.
3. **Zone borders.** Brookings (KBOK), Monte Real (LPMR) and Geraldton (YGEL) behave like cold coasts but fall under
   Mediterraan by the fixed rules of section 3. They stay in Mediterraan; moving them after seeing the results would
   be a post-hoc change. The report names this as a limitation.
4. **Coast for the night rule (version 1.9.1).** Candidates V1, V2 and V4–V6 and the step-1 proposals switch the
   correction off at night "at the coast". Up to version 1.9 the code decided "coast" with the suite's own flag (land
   share of the 0.25° cell below the inland threshold), not with THALASSA's definition of section 3 (sea within
   10 km). Stations within 10 km of the sea in a mostly-land cell therefore kept the night correction, plus the fitted
   offset, and their night error grew (found in the per-station results of 5 December). This was an implementation
   error, not a choice: the night rule now uses THALASSA's coast (station type kust or eiland, or sea within 10 km) as
   well as the suite's flag (`model.kust_thalassa`). The current suite (V0), the measures, candidates, grids and
   thresholds are unchanged. Steps 3 and 5 must be run again; their earlier results for the candidates with the
   night rule are void. The suite will need the same coast definition when the factors are built in.
5. **Local hour in the suite (version 1.10, 6 December 2026).** An independent review of THALASSA (a separate
   Claude session that had not seen the development, with the code and the results of the earlier run) found that
   the suite applies the f_land coefficients per UTC hour everywhere. They were fitted on Dutch stations, where the
   UTC hour is close to local solar time; far from the Netherlands the coefficients of the Dutch night were therefore
   used in the afternoon (on a hot clear afternoon f_land +0.9 °C in the Netherlands, −0.5 °C at 120° E, −2.4 °C at
   150° E, −3.4 °C at 120° W). The review also found that the gain of the chosen form per test station follows the
   longitude, so the zone factors partly compensated this error. This is an error in the suite, not a choice of
   THALASSA. The author corrected it in the suite (Thermopoulos commit e9bcdf2): the hour of f_land and the day of the
   day maximum and day mean of T_land are shifted by round((lon − 5)/15) whole hours; the shift is 0 between 2.5° W
   and 12.5° E, so the Netherlands are unchanged (checked on the suite's reference set, difference 0.0 °C).
   `thalassa/model.py` uses the same shift; the fake-world test checks the core against the corrected suite at a
   station with a shift of +11 h (difference 0.0000 °C) and that the old behaviour differs there. Consequence: every
   result that uses the current suite or a candidate form outside the Netherlands changes. Steps 3, 4, 5 and 6 (and
   the exploratory step 11) must be run again; their earlier results are void. Steps 1, 2, 7 and 10 do not use the
   correction. The adoption rule of point 1 is not changed here; the review's remarks on it are open.
6. **Adoption rule tightened (version 1.11, 6 December 2026).** Point 1 is replaced by: per zone the suite changes
   only when the chosen form, on the test stations, (1) has a lower daily-maximum MAE than the current suite,
   (2) has a daily-maximum MAE not higher than uncorrected ERA5, and (3) passes the inland-control rule of section 5
   where the zone has inland controls (a zone without controls is not blocked by (3); this is reported). Otherwise the
   suite stays in that zone. Timing, stated plainly: the independent review and the author's assistant proposed (2)
   and (3) on 6 December, after the 1.9 results had shown that in Droog the chosen form was worse than no correction
   and failed the controls. The author decided to adopt the rule after the 1.10 run of `05_fit.py` had printed the
   chosen form per zone and whether it beat the suite, but before the MAE numbers per zone of that run and before
   its comparison with uncorrected ERA5 were seen. The rule is therefore not blind to earlier results; it was chosen
   because a form that is worse than no correction, or that harms the inland controls, should not go into the suite.
   `05_fit.py` writes `niet_slechter_dan_ruw`, `controle_getoetst` and `reden_niet_overnemen` per zone and prints
   the test MAE of raw, suite and chosen form.
7. **Fallback when the chosen form is not adopted (version 1.12, 6 December 2026).** Author's decision, taken after
   the 1.11 results were known: when a zone's chosen form does not pass the rule of point 6, the zone gets the better
   of the current suite and no correction on the test stations (lower daily-maximum MAE; a tie keeps the suite). The
   author's reason: the results must be as good as possible, and the agreed rules must not keep a correction that
   is worse than none. On the 1.11 results this changes one zone: Droog gets no correction (test MAE 1.54 °C without
   correction against 2.00 with the suite; the chosen form 1.72 failed the rule). Gematigd keeps the suite (1.40
   against 1.51). Consequence, stated in the report: for a zone decided by this fallback the choice is made on the
   test stations themselves, so the test is no longer independent there; a check with other stations is needed
   before the factors go into the suite. `05_fit.py` writes `in_suite_vorm` (gekozen / geen / suite) and `in_suite`.
8. **Night term only in the temperate zone (version 1.13, 6 December 2026).** Author's decision after the 1.12
   results. The report of 1.12 showed that the suite's night correction makes the night error larger at most stations
   outside the Netherlands (inland controls such as Kuala Lumpur 0.77 → 3.20 °C, Al Udeid 1.44 → 3.15 °C). Analysis
   of the 84 stations where the current suite corrects at night (night MAE with and without correction differs by
   more than 0.02 °C): worse at 59; by latitude 18 of 20 worse in 0–23.5° (+0.75 °C on average), 21 of 30 in
   23.5–35°, 15 of 23 in 35–45°, 5 of 11 above 45° (−0.06 °C); Spearman correlation of the change with |latitude|
   −0.36 (p < 0.001); per zone neutral only in Gematigd (6 of 14 worse, +0.04 °C). The night values of f_land are
   about −1.5 to −2.6 °C in all typical situations, mostly a fixed term, strongest in clear calm weather and smaller
   with wind. Explanation (fits the numbers, not proven, because the sign of the night error per station is not in
   the result files): the night term corrects the known warm bias of the ECMWF model in stable night boundary layers
   (too much turbulent mixing; Sandu et al. 2013, J. Adv. Model. Earth Syst. 5, 117–133), which is large over open
   Dutch grassland on clear, calm nights but small in humid tropical nights, over warm sea water and at airports in
   warm cities. Decision: outside the zones listed in `nachtterm_zones` (config; only Gematigd) every correction is
   off at night everywhere, coast, inland and lakes (`nacht='overal_uit'` in `thalassa/model.py`). The Netherlands are
   unchanged. All fit and test stations are THALASSA coast stations where `kust_uit` already switches the night off,
   so fit and test results do not change (checked in the fake-world test: `overal_uit` equals `kust_uit` exactly at
   every coast station); the daily maximum does not change either. What changes: inland and lake sites in the zones
   with a correction (now Tropen and Subtropen). Cost: the two tropical lake stations lose the benefit of the night
   correction. A finer rule (night term only in stable conditions, clear and calm, in any zone) fits the physics
   better but needs hourly data with the sign of the night error; left for later.
9. **The warmest day decides what goes into the suite (version 1.15, 7 December 2026).** Author's decision after the
   1.14 results, with his reason: HESTIA is a heat-warning model, so it must get the daily maxima on hot days right.
   The adoption rules of points 6 and 7 looked only at the daily-maximum MAE over all days. A check of the mean
   absolute TXx error per test station (from Appendix A of the 1.14 report; without sign, so that too warm and too
   cool stations do not cancel) showed that those rules made the warmest day worse in two zones: Mediterraan 1.19 °C
   with the suite against 2.62 without correction (5 of 8 test stations more than 2 °C too cool without correction,
   none with the suite), Droog 1.19 against 2.00. Points 6 and 7 are replaced by a new rule that borrows the
   threshold and the two measures of the decision rule of section 5 but is **not** that rule [wording corrected in
   version 1.17 after an independent review; until then this point called it "the decision rule of section 5 of this
   plan (fixed before the data were fetched)", which was wrong]. It differs from section 5 in three ways: it judges
   against the current suite instead of uncorrected ERA5; it uses the mean over stations of the absolute TXx error
   instead of the absolute value of the mean TXx error; and it has no "does not work" branch. Under the rule of
   section 5 itself the current suite "does not work" against uncorrected ERA5 in Droog and Mediterraan on the
   daily-maximum MAE, yet it is kept there because it is clearly better on the warmest day. The new rule: an option
   (the chosen form or no correction) replaces the suite only when its mean absolute TXx error is at least
   `beslis_drempel_C` (0.3 °C) smaller and its daily-maximum MAE is not larger; the chosen form must also pass the
   inland controls; if both options qualify, the lower absolute TXx error wins. Zones whose best mean absolute TXx
   error stays above `waarschuwing_txx_C` (3.0 °C, new config key) get a warning that ERA5 is unreliable on the
   warmest day. Expected on the 1.14 numbers: Tropen the chosen form (2.25 → 1.63); Subtropen the suite (the chosen
   form is only 0.06 °C better on the warmest day); Mediterraan and Droog the suite; Koude kust no correction
   (5.91 → 5.55) with a warning; Gematigd the suite. Point 8 (night term only in Gematigd) stays: outside Gematigd
   the suite is used by day only. Timing, stated plainly: the rule was chosen after all results were known; it uses
   the plan's own thresholds and measures, and it changes from the current suite only where the change is clearly
   better on the warmest day and not worse on the daily maximum. `05_fit.py` writes `abs_txx_toets`,
   `gekozen_txx_beter`, `gekozen_mae_niet_slechter`, `ongecorrigeerd_txx_beter`, `waarschuwing`, `in_suite_vorm` and
   `in_suite` per zone.
10. **Honest limits of the test, and what was added (version 1.17, 7 December 2026).** An independent review (a
   separate agent that had not seen the project) found, and the author accepted (points (b) to (d) were computed by
   the reviewer from the 1.14 results; the 1.17 run of `05_fit.py` and the report print them from the data): (a) the test stations were used to
   choose the decision rules of points 1, 6, 7, 8 and 9, so they are no longer an independent test of the choices;
   the report said they "played no part in the choice", which is no longer true and has been corrected; (b) with
   8–9 test stations per zone the smallest difference that can be detected is about 1 °C, against a threshold of
   0.3 °C, so most zone decisions are not statistically secure, and the Koude kust choice changes when one of three
   stations is left out; (c) the deployed form "current suite by day, no correction at night" (Subtropen,
   Mediterraan, Droog) was never evaluated as such: at 7 of 26 test stations the suite's own coast flag says inland,
   so the suite kept its night term there in the test; (d) in Koude kust and Subtropen a test station lies in the
   same region block as a fixed fit station from step 1 (the fixed stations are always fit stations, whatever their
   block; section 3's "whole region blocks" applies to the new stations only); (e) in the suite the tropical offset
   was applied at every tropical site, also far inland, while THALASSA tested it at coastal stations and one inland
   control 17 km from the sea. Changes, none of which alters a decision: `05_fit.py` now also evaluates the
   deployed form `suite_dag` on the test stations and reports its numbers as those of the deployed form; it reports
   per zone the paired difference of |TXx| per station (chosen form or no correction minus the suite) with a
   bootstrap 95 % interval, the smallest detectable difference (80 % power, two-sided 5 %), the stations whose
   removal changes the decision, and the section-5 verdict of the current suite against uncorrected ERA5; the
   adoption rule moved into `thalassa/besluit.py` with a unit test (`tests/test_besluit.py`); the report states where
   fit and test share a region block; and the suite limits the tropical terms to sites with sea within 10 km
   (Thermopoulos, `era5_zoneregels.json`). The zone rules count as hypotheses until the independent test of
   section 6d.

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

### Decision (5 December 2026, before step 3)

Basis: the final run of `10_homogeniteit.py` (version 1.6.1) on 5 December 2026, after step 2 was complete for all
118 stations: SUSPECT 3, CHECK 35, OK 80, WAIT 0. Output in `<werk>/homogeniteit` (`homogeniteit.csv`, figures,
`verslag_10.txt`). An earlier run that day still showed 21 stations as WAIT; the cause was that step 2 had been
finished in the work folder of version 1.5 while the check ran in that of version 1.7. The complete work folder was
copied over (118 station files) before the final run. Decided by the author on 5 December 2026.

**Stations dropped (rule 2, SUSPECT): 3**

| Station | Zone, role | Reason |
|---|---|---|
| LIRF Fiumicino | Mediterraan, fit (step 1) | Pair LIRF–LIRA (Ciampino, 28.5 km): daily minimum step −1.03 °C from 2019-08, LIRF named as the station that changed. Also against ERA5: daily minimum −0.50 °C and daily range +0.62 °C from 2019-06. The daily maximum of the same pair steps −0.77 °C from 2019-06 without telling which station changed. Separately, the share of tenths changes 0.46 → 0.88 around 2022-07 |
| LCLK Larnaka | Droog, fit (step 1) | Pair LCRA (Akrotiri, 66.3 km)–LCLK: daily maximum step −0.57 °C from 2019-07, LCLK named as the station that changed; against ERA5 daily maximum +0.59 °C from 2019-07. The daily range of the pair steps −0.53 °C without telling which station changed |
| KDXR Danbury | Gematigd, inland control | Pair KHPN (Westchester, 39.2 km)–KDXR: daily maximum step −1.03 °C from 2021-05, KDXR named as the station that changed. Against ERA5 the daily maximum steps +1.50 °C from 2021-05 and the daily minimum +1.36 °C from 2021-06, together and the same way (typical of a new sensor). The clearest break in the set |

The partner stations LIRA, LCRA and KHPN stay in: the test names the other station as the one that changed. Earlier
searches (2 December 2026) found no published station history confirming a change at LIRF or LCLK; the decision rests
on the neighbour comparison, as rule 2 allows. Consequences: Mediterraan and Droog lose one fit station each, Gematigd
one inland control. LIRF and LCLK are step-1 stations: the official step-1 result stays that of the frozen
`toets_stap1.py` (section 5); the recomputation of step 1 in `03_toets.py` part A runs without these two stations.

The dropped stations are listed in `thalassa_config.json` (`uitgesloten_homogeniteit`, with the reason per station).
`thalassa/werk.py` leaves them out of every analysis step (03–06, 11) and prints that it does so;
`10_homogeniteit.py` keeps checking all 118 stations. The report must name the three dropped stations and the reason.

**CHECK stations: all 35 stay in (rule 3)**

No station history confirmed a move, a new screen or a new sensor in the month of a step.

*NOAA HOMR check (5 December 2026)* of the eight US CHECK stations, via the HOMR web services
(`https://www.ncei.noaa.gov/access/homr/services/station/<ncdcStnId>`), all entries 2017–2023:

| Station (HOMR ncdcStnId) | Step found | What HOMR records |
|---|---|---|
| KEYW Key West (10002101) | daily max −0.57 °C from 2020-10, min −0.54 °C from 2020-11, together | No relocation since 0.25 mi NW on 2010-01-20; equipment lines (ASOS hygrothermometer, sonic anemometer, AWPAG gauge) begin 2018-07-30, two years before the step |
| PHBK Barking Sands (20023714; 30106282 is the old upper-air record, 1942–1975) | daily max +1.16 °C and min +0.92 °C from 2018-07, together; range −0.62 °C from 2021-11 | Only 2021-11-22 (sonic anemometer) and 2021-12-30 (ASOS bulk update of coordinates); no temperature sensor entry, nothing 2016–2020 |
| KGLS Galveston Scholes (20024352) | daily max +0.74 °C and min +0.87 °C from 2019-07, together | No location, equipment or remark entry 2017–2023 (only a backup-station update 2022-03-26). The station was closed on 2024-02-15, after the study period |
| KMLB Melbourne (30015673; 30001891 is the NEXRAD site) | daily max −0.81 °C and min −0.89 °C from 2020-05, together | Only 2023-06-15 configuration entries; the NEXRAD record has a precision update of coordinates and height for the whole period of record (2021-05-14), a paper correction, not a move |
| KLAX Los Angeles (20001642; 30105696 is the old upper-air record, 1926–1979) | daily max −0.94 °C from 2020-07, min −0.63 °C from 2020-05, together | Equipment lines (ASOS hygrothermometer 4 ft at 090°, AWPAG, sonic anemometer) begin 2022-03-12, after the step |
| KLVJ Houston Clover Field (30000786) | daily max +0.56 °C from 2020-05 | Only the ASOS bulk update entered 2021-12-30 |
| KUIL Quillayute (20027854) | daily max +0.77 °C from 2019-06 | Nothing 2017–2020; equipment lines begin 2021-12-19 (precipitation system replaced, AWPAG) |
| PACV Cordova (20021988) | daily min +0.79 °C from 2020-08 | Equipment lines (ASOS hygrothermometer, AHTB, sonic anemometer) begin 2019-05-30, more than a year before the step; last relocation 1999-12-13 |

Caveats on this check: HOMR does not record every sensor exchange, and the begin dates of equipment lines are often
administrative start dates rather than a physical replacement; no entry is therefore no proof that nothing changed.
Rule 2 asks for a confirmed change, and there is none. A step dated "from YYYY-05" (north) or the first month of a
season lies between two seasons: the change can have happened at any time in the winter before, so such a date cannot
be matched to one month of station history.

*Stations outside the USA:* most CHECK stations outside the USA have no neighbour within 75 km and no public station
history at the level of single months; nothing could be confirmed, so they stay in.

**Observations for the report (no decision rests on them)**

- Seven stations show daily maximum and minimum stepping together and the same way against ERA5 (KEYW, PHBK, PTYA,
  KGLS, KMLB, KLAX, and the dropped KDXR), the pattern of a new sensor. For six of them no neighbour or station history
  could confirm it.
- About half of the steps in station − ERA5 fall between the 2019 and 2020 seasons. Part of this is expected: SNHT is
  most sensitive in the middle of a series and 2020 is the middle season, while the 6-month edge rule excludes the
  first and last season's interior. Common causes are also possible: in spring 2020 most of the aircraft observations
  assimilated by ERA5 fell away (COVID-19) and airports had almost no traffic; and the coastal error itself varies from
  year to year with the weather (wind direction, sea breeze), which a break test on station − ERA5 can mistake for a
  break. This is why a step against ERA5 alone never drops a station (rule 1).
- Pairs within 75 km: 12, of which 4 with a step (LIRF–LIRA, LCRA–LCLK, KHPN–KDXR, KGLS–KLVJ). In KGLS–KLVJ (daily
  minimum +0.93 °C from 2021-09) the test could not tell which station changed; both stay in.

Stations dropped: **LIRF, LCLK, KDXR** (decided 5 December 2026). 115 stations remain for steps 3–6.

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

## 6d. Sun phase and day/night factors (version 1.16, 7 December 2026; fixed before the exploratory run and before the independent test)

Author's idea (7 December 2026): make the correction depend on whether the sun is up or down, in two parts.

**Model.** (1) *Sun phase.* The hourly correction of the land reference, f_land, has one coefficient set per hour,
fitted per UTC hour on Dutch inland stations in May–September 2018–2022. Up to version 1.15 the hour is the local
clock hour (UTC + round((lon − 5)/15)). In the sun-phase variant the hour is the Dutch hour with the same sun phase:
by day the share of the day elapsed since sunrise, at night the share of the night elapsed since sunset, mapped onto
the Dutch reference day (52.1° N, 5° E, mean half day of May–September, 7.6 h; Dutch solar noon 11.67 UTC); f_land
is interpolated linearly between the two neighbouring hours. Sunrise and sunset per day and place from the NOAA
approximation (sun at −0.833°). Where the sun does not rise or set the clock hour is kept. Code:
`model.zon_uur_nl`, `model.f_land_zon`, `Keuze(fase='zon')`. (2) *Day and night factor per zone.* The day factor
is the offset of f_land (as candidate V4, grid `fit.delta_f_land_grid`, −3 to 3 °C in steps of 0.25). The night
factor n is the share of the correction kept at night (sun at most 10 W/m²), grid `nacht_factor_raster`
(0, 0.25, 0.5, 0.75, 1); n = 0 equals `nacht='overal_uit'`, n = 1 the suite (checked in the fake-world test).
Code: `Keuze(nacht_factor=n)`. The defaults (`fase='klok'`, no night factor) leave every earlier result unchanged.

**Variants per zone.** B = what goes into the suite now (version 1.15). Z1 = B with the sun phase, same factors.
Z2 = sun phase with day factor and night factor fitted on the fit stations: the day factor with the lowest mean
|TXx| whose daily-maximum MAE is not larger than that of B on the fit stations (none: B's day factor); then the
night factor with the lowest night MAE (0–5 h solar time) at that day factor.

**Exploratory run (now, `12_zonnefase.py`).** On the stations of the current run. This is not an independent test:
the test stations have been looked at in earlier rounds. It changes no decision and no parameter file; it only
shows whether the difference is large enough to test further.

**Independent test (later, fixed now).** On stations not used by THALASSA so far (the data of Lewis et al. and
DWD/DMI coastal stations), selected and split with the rules of section 3. Measures as section 4. Decision, per
zone, in this order: (a) Z2 or Z1 replaces B only when its mean absolute TXx error is at least 0.3 °C smaller and
its daily-maximum MAE not larger (the rule of section 5b point 9); (b) the night factor is kept only when the night
MAE is at least 0.3 °C smaller than with B's night setting and the daily maximum does not change by more than
0.05 °C; (c) the inland controls may not become more than 0.05 °C worse on the daily-maximum MAE. The Netherlands
stay on the clock hour and the current suite in any case.

## 7. Frozen files (sha256, first 16 characters)

| File | sha256 |
|---|---|
| `01_selectie.py` | da11d5fec7b0546d (version 1.1) |
| `02_ophalen.py` | d9d5e768913626e6 (version 1.3) |
| `03_toets.py` | f663732054999e01 (version 1.4) |
| `04_diagnose.py` | 7c6e7dfd4222602c (version 1.4) |
| `05_fit.py` | c42e0a2f8a1689d9 (version 1.17; deployed form, uncertainty, rule in thalassa/besluit.py) |
| `06_meren.py` | c920bfda4ddde461 |
| `07_knmi.py` | 9b990efad54bb310 (version 1.9; at least 15 summers per period, homogenised series marked) |
| `08_rapport.py` | 80f635e265cd1020 |
| `09_oude_data_omzetten.py` | e7e7bd6146f70ce0 |
| `10_homogeniteit.py` | 43ce1ce89b4e7d1f (version 1.6.1; quality check, flags only) |
| `11_indices.py` | c9f8e7089d66d77d (version 1.7; exploratory, section 6c) |
| `12_zonnefase.py` | 6f2234e42febf13d (version 1.16; exploratory, section 6d) |
| `tests/test_zonnefase.py` | b602649973499fb0 (version 1.16) |
| `suite/era5_kustcorrectie.py` | f136a1f501818c4d (version 1.10, suite commit e9bcdf2; params unchanged) |
| `suite/thermal_env.py` | 6bb9343bcc7d866e (version 1.7, unchanged copy, commit 4c03733) |
| `tests/test_indices.py` | d2beb98051944fad (version 1.8; empty exclusion list for the fake world) |
| `thalassa_config.json` | 06de2dedd372fdc3 (version 1.16; nacht_factor_raster) |
| `tests/test_thalassa.py` | 891fb0ec4cc1d396 (version 1.16; night factor check) |
| `thalassa/__init__.py` | e3b0c44298fc1c14 |
| `thalassa/config.py` | 026de5d175b979e2 (version 1.4) |
| `thalassa/geo.py` | d232c3d4d6b4325d (version 1.4) |
| `thalassa/kaarten.py` | 46db67c099e38fe4 (version 1.9; Köppen map with the stations) |
| `thalassa/maten.py` | d1b0e08d50105a90 (version 1.3) |
| `thalassa/model.py` | 6ab3ec09a48b25e1 (version 1.16; fase='zon', nacht_factor (defaults unchanged)) |
| `thalassa/noaa.py` | 03df0b6cbb8a355b |
| `thalassa/rapport.py` | b224ea1da0ad4fcd (version 1.17; corrected test-station sentence, uncertainty table, region blocks) |
| `thalassa/besluit.py` | e58843a3ff3b1dd2 (version 1.17, new; adoption rule unchanged) |
| `tests/test_besluit.py` | 136ea48acda9b0e4 (version 1.17, new) |
| `thalassa/seizoen.py` | ccd95cc550d15de9 (version 1.3, new) |
| `tests/test_uitsluiten.py` | 649d54897b718c4f (version 1.8, new) |
| `thalassa/werk.py` | cf201bcac3543d23 (version 1.8; leaves the dropped stations out) |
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

Note (version 1.8, 5 December 2026, before step 3): the homogeneity decision of section 6b is recorded. Three stations
(LIRF, LCLK, KDXR) are listed in `thalassa_config.json` under `uitgesloten_homogeniteit`; `thalassa/werk.py` leaves
them out of the analysis steps. No rule, measure, candidate or threshold changed. The station list itself
(`selectie/thalassa_stations.csv`, 118 stations, section 3) is unchanged; its checksum is recorded in section 3 (5 December 2026).

Note (version 1.8.1, 5 December 2026, before step 7 had produced any result): `07_knmi.py` did not read the station
coordinates from the current KNMI file header (the colon after the station number is no longer there), so the ERA5
request went out without coordinates and was refused. The header pattern now accepts both forms; if a header still
cannot be read, the KNMI coordinates of the six stations are used and printed. No measure or decision changed.

Note (version 1.8.2, 5 December 2026, before the KNMI result was used): the KNMI etmgeg files carry no station
coordinates at all (header checked on the author's machine), so the run of version 1.8.1 used coordinates typed in
the script. They are now taken from NOAA isd-history (USAF 06xxx0): De Kooy 52.923/4.781, Vlissingen 51.450/3.600,
Hoek van Holland 51.983/4.100, IJmuiden 52.467/4.567, Schiphol 52.309/4.764, De Bilt 52.100/5.183 (the 1.8.1 values
differed by at most 0.03°). ERA5 is fetched again for these coordinates (new cache name); the result of the 1.8.1 run
is not used.

Note (version 1.9, 5 December 2026, after steps 3–7): the three decisions of section 5b are recorded. `05_fit.py`
writes `overnemen` per zone and the chosen form for every station of the zone (`resultaten/gekozen_per_station.csv`,
for the report's appendix); the fitting itself is unchanged. `07_knmi.py` marks stations with too few summers and the
homogenised series; its numbers are unchanged. The report gains a section on findings per station and appendices with
all stations (without, with the current and with the chosen correction), the lake stations, the dropped stations and
the Köppen map with the stations.

Note (version 1.9.1, 5 December 2026): the night rule is corrected as described in section 5b point 4. Steps 3, 5
and 8 are run again; steps 1, 2, 4, 6, 7, 10 and 11 do not use the night rule and keep their results.

Note (version 1.9.2, 6 December 2026): report text only. The report now explains that the night rule calls it night
when there is no sun (irradiance at most 10 W/m², as in the suite), while the measure `nacht_mae` uses the fixed hours
0–5 local solar time; above about 50° latitude a few sunny summer hours fall in the measure's night, so a form with the
night rule can differ a little from no correction there. Also stated: the night-rule test runs on the simulated world.
No calculation changed; only `08_rapport.py` needs to be run again.

Note (version 1.10, 6 December 2026): the suite copy in `suite/` is replaced by Thermopoulos commit e9bcdf2 (f_land at
local hour; section 5b point 5). Previous `era5_kustcorrectie.py` sha256 bb62c1352436b6e8; the parameter file and
`thermal_env.py` are unchanged. Steps 3, 4, 5, 6 and 8 (and 11) are run again; steps 1, 2, 7 and 10 keep their results.

Note (version 1.11, 6 December 2026): adoption rule tightened as in section 5b point 6. Only the adoption changes;
the fit and the chosen forms are unchanged. Steps 5 and 8 are run again.

Note (version 1.12, 6 December 2026): fallback as in section 5b point 7. Fit, chosen forms and adoption are
unchanged; only what goes into the suite for a zone that is not adopted. Steps 5 and 8 are run again.

Note (version 1.13, 6 December 2026): night term only in the temperate zone, section 5b point 8. Fit, test and
adoption unchanged; inland and lake sites in Tropen and Subtropen get no correction at night. Also fixed in the
report: a stray "not yet available" line under the findings per station, an outdated sentence under the
consequences, and a warning when `knmi_per_station.csv` is older than version 1.9. Steps 5 and 8 are run again
(and 7 if its result file is older than 1.9).

Note (version 1.14, 6 December 2026): report layout only. Tables with errors without, with the current and with the
chosen correction get a two-level header (measure above, variant below: "zonder / huidige suite / gekozen vorm"), with
the measures explained in the caption; the form table is split into a result table and an adoption table; Appendix B
also shows the night error; the column "off at night" shows "at the coast" or "everywhere". No calculation changed;
only `08_rapport.py` needs to be run again.

Note (version 1.15, 7 December 2026): what goes into the suite is decided on the warmest day, section 5b point 9.
Fit and chosen forms unchanged. Steps 5 and 8 are run again.

Note (version 1.16, 7 December 2026): section 6d fixed (sun phase and day/night factors) before the exploratory
run of `12_zonnefase.py`. No earlier result changes; the defaults of the model are unchanged.
