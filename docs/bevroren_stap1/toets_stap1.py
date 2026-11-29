#!/usr/bin/env python3
"""
toets_stap1.py - step 1 of the test plan in "Ontwerp ERA5-kustcorrectie per
klimaatzone": the three fixed rules, chosen on the 10 stations of phase 4,
tested once on 18 stations that were not used for that choice.

The three rules (frozen 28 November 2026, implemented in verken_varianten.py):
  R1  outside the temperate zone, at the coast: no correction at night (D1)
  R2  desert coast: correct only on the warmest days of the station's own
      climate, weight from 0 at the 60th to 1 at the 80th percentile of the
      daily land maximum (E1), plus R1
  R3  cold coast: no correction (K)
Tropics, subtropics, Mediterranean: current correction + R1.

Compared: uncorrected, the current suite (gradual transition 20-24 C) and the
proposal. All corrections are recomputed from the export (export_ruw.py); the
correction stored in era5_<ICAO>.csv is not used.

Decision rules per zone (stations averaged with equal weight), proposal
against the current suite:
  R1 zones   passes if the night MAE is smaller and the daily-maximum MAE is
             at most 0.05 C larger
  desert     passes if the daily-maximum MAE is at least 0.3 C smaller and
             |TXx error| at most 0.3 C larger
  cold coast passes if the daily-maximum MAE is smaller
For information also the phase-4 rule against uncorrected.

Use:
  python toets_stap1.py --suite C:/pad/naar/nieuwe/suite --export era5_stap1/export --era5 era5_stap1 \
      --stations stations_resultaat/stations_beschikbaarheid.csv
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent))
v = None

VOORSTEL = {"Tropen": dict(D="D1"), "Subtropen": dict(D="D1"), "Mediterraan": dict(D="D1"),
            "Woestijnkust": dict(D="D1", E="E1"), "Koude kust": None}


def oordeel(zone, z):
    s, p, r = z.loc["suite nu"], z.loc["voorstel"], z.loc["ongecorrigeerd"]
    if zone == "Woestijnkust":
        ok = (p.dagmax_mae <= s.dagmax_mae - 0.3) and (abs(p.txx) <= abs(s.txx) + 0.3)
    elif zone == "Koude kust":
        ok = p.dagmax_mae < s.dagmax_mae
    else:
        ok = (p.nacht_mae < s.nacht_mae) and (p.dagmax_mae <= s.dagmax_mae + 0.05)
    d_txx, d_mae = abs(p.txx) - abs(r.txx), p.dagmax_mae - r.dagmax_mae
    f4 = ("werkt" if d_txx <= -0.3 and d_mae <= 0 else
          "werkt niet" if d_txx >= 0.3 or d_mae >= 0.3 else "onbeslist")
    return ("geslaagd" if ok else "niet geslaagd"), f4


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--export", required=True)
    ap.add_argument("--era5", required=True)
    ap.add_argument("--stations", required=True)
    ap.add_argument("--suite", help="folder with era5_kustcorrectie.py (version with the gradual transition)")
    a = ap.parse_args()
    import os
    if a.suite:
        os.environ["THERMOPOULOS_SUITE"] = a.suite
    global v
    import verken_varianten as v
    if not hasattr(v.ek, "ramp_gewicht"):
        sys.exit("This test needs the suite version with the gradual transition (ramp_gewicht).")
    tab = pd.read_csv(a.stations)
    data = v.laad(Path(a.export), Path(a.era5), tab)
    rows = []
    for icao, d in data.items():
        z = d["s"].groep
        for naam, o in (("ongecorrigeerd", None), ("suite nu", {}), ("voorstel", VOORSTEL[z])):
            corr = pd.Series(0.0, index=d["x"].index) if o is None else v.variant(d, **o)
            m = v.maten(d, corr)
            m.update(icao=icao, zone=z, variant=naam)
            rows.append(m)
    r = pd.DataFrame(rows)
    uit = Path(a.era5) / "toets_stap1"
    uit.mkdir(exist_ok=True)
    r.round(3).to_csv(uit / "per_station.csv", index=False)
    zt = r.groupby(["zone", "variant"])[["txx", "dagmax_gem", "dagmax_mae", "middag_mae", "nacht_mae"]].mean()
    regels = ["Toets stap 1: drie vaste regels op stations die niet in fase 4 zaten", ""]
    oord = []
    for zone in zt.index.get_level_values(0).unique():
        o, f4 = oordeel(zone, zt.loc[zone])
        oord.append(dict(zone=zone, stations=", ".join(sorted(r[r.zone == zone].icao.unique())),
                         oordeel_tegen_suite=o, fase4_regel_tegen_ongecorrigeerd=f4))
    od = pd.DataFrame(oord)
    od.to_csv(uit / "oordeel.csv", index=False)
    zt.round(3).to_csv(uit / "per_zone.csv")
    regels += ["Per zone:", zt.round(2).to_string(), "", "Oordeel:", od.to_string(index=False), "",
               "Per station:", r.pivot_table(index=["zone", "icao"], columns="variant",
                                             values=["txx", "dagmax_mae", "nacht_mae"]).round(2).to_string()]
    tekst = "\n".join(regels)
    (uit / "verslag.txt").write_text(tekst, encoding="utf-8")
    print(tekst)


if __name__ == "__main__":
    main()
