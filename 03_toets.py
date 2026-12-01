#!/usr/bin/env python3
"""
03_toets.py - two tests, both with rules fixed before the data came in.

A. Step 1 of the design document (frozen 28 November 2026): the three fixed
   rules (no correction at night at the coast; desert coast only on the
   warmest days of its own climate; cold coast no correction), on the 18
   step-1 stations, against the current suite. The official result is the
   one of the frozen toets_stap1.py; this script recomputes it with the
   THALASSA core (which reproduces the suite exactly) as a cross-check.
B. The current suite against uncorrected ERA5 on ALL stations, per zone and
   type (the phase-4 rule), as the baseline for the rest of the study.

Use:  python 03_toets.py --suite C:/pad/thermopoulos
Output in <werk>/resultaten: toets_stap1.csv, basis_per_station.csv,
basis_per_zone.csv, verslag_03.txt
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent))
from thalassa import maten, model, werk as wk  # noqa: E402
from thalassa.config import CONFIG, laad_suite, werkmap  # noqa: E402

STAP1 = {"Tropen": model.Keuze(nacht="kust_uit"), "Subtropen": model.Keuze(nacht="kust_uit"),
         "Mediterraan": model.Keuze(nacht="kust_uit"),
         "Droog": model.Keuze(nacht="kust_uit", drempel="klimaat"),
         "Koude kust": model.Keuze(geen=True)}


def oordeel_stap1(zone, s, p):
    if zone == "Droog":
        return (p.dagmax_mae <= s.dagmax_mae - 0.3) and (abs(p.txx) <= abs(s.txx) + 0.3)
    if zone == "Koude kust":
        return p.dagmax_mae < s.dagmax_mae
    return (p.nacht_mae < s.nacht_mae) and (p.dagmax_mae <= s.dagmax_mae + 0.05)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--suite")
    ap.add_argument("--werk")
    ap.add_argument("--stations")
    a = ap.parse_args()
    werk = werkmap(a.werk)
    ek = laad_suite(a.suite, werk / "suite_cache")
    tab, sts = wk.stations(werk, a.stations)
    res = werk / "resultaten"
    res.mkdir(exist_ok=True)
    regels = []

    rijen = []
    for st in sts:
        if "stap1" not in str(st.info.get("rol", "")) and st.info.get("herkomst") != "stap1":
            continue
        k = STAP1.get(st.zone)
        if k is None:
            continue
        for naam, kz in (("ongecorrigeerd", model.Keuze(geen=True)), ("suite nu", model.Keuze()), ("voorstel", k)):
            m = maten.maten(st, model.correctie(ek, st, kz))
            rijen.append(dict(icao=st.icao, zone=st.zone, variant=naam, **m))
    if rijen:
        r = pd.DataFrame(rijen)
        r.to_csv(res / "toets_stap1.csv", index=False)
        z = r.groupby(["zone", "variant"]).mean(numeric_only=True)
        regels += ["A. Step 1 (three fixed rules) on the step-1 stations",
                   "   Recomputed with the seasons of version 1.3 (thalassa/seizoen.py). For southern and tropical",
                   "   stations these differ from the windows of the frozen toets_stap1.py; the official step-1",
                   "   result stays the one of the frozen script.", z.round(2).to_string(), ""]
        for zone in z.index.get_level_values(0).unique():
            ok = oordeel_stap1(zone, z.loc[(zone, "suite nu")], z.loc[(zone, "voorstel")])
            regels.append(f"   {zone}: {'geslaagd' if ok else 'niet geslaagd'}")
        regels.append("")

    rijen = []
    for st in sts:
        typ = st.info.get("type", "kust")
        for naam, kz in (("ongecorrigeerd", model.Keuze(geen=True)), ("suite nu", model.Keuze())):
            m = maten.maten(st, model.correctie(ek, st, kz))
            rijen.append(dict(icao=st.icao, zone=st.zone, type=typ, rol=wk.rol(st), variant=naam, **m))
    b = pd.DataFrame(rijen)
    b.to_csv(res / "basis_per_station.csv", index=False)
    z = b.groupby(["zone", "type", "variant"]).mean(numeric_only=True).round(3)
    z.to_csv(res / "basis_per_zone.csv")
    regels += ["B. Current suite against uncorrected ERA5, all stations", z.round(2).to_string(), ""]
    for (zone, typ), g in b.groupby(["zone", "type"]):
        r0 = g[g.variant == "ongecorrigeerd"].mean(numeric_only=True)
        r1 = g[g.variant == "suite nu"].mean(numeric_only=True)
        regels.append(f"   {zone} / {typ}: {maten.beslis_fase4(r0, r1, CONFIG['beslis_drempel_C'])}"
                      f" (n={g.icao.nunique()})")
    tekst = "\n".join(regels)
    (res / "verslag_03.txt").write_text(tekst, encoding="utf-8")
    print(tekst)


if __name__ == "__main__":
    main()
