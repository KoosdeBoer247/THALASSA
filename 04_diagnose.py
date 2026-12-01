#!/usr/bin/env python3
"""
04_diagnose.py - split the current suite correction into its parts per
station (afternoon and night, local solar time):
  error of the site cell (T_cel) and of the land reference (T_land) against
  the observation, f_land, mixing weight w, land fetch F, landterm,
  eilandterm, total correction and the error that remains;
plus the spread ratio of ERA5 (uncorrected and corrected).

Use:  python 04_diagnose.py --suite C:/pad/thermopoulos
Output: <werk>/resultaten/diagnose_per_station.csv
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent))
from thalassa import maten, model, seizoen, werk as wk  # noqa: E402
from thalassa.config import CONFIG, laad_suite, werkmap  # noqa: E402


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--suite")
    ap.add_argument("--werk")
    ap.add_argument("--stations")
    a = ap.parse_args()
    werk = werkmap(a.werk)
    ek = laad_suite(a.suite, werk / "suite_cache")
    _, sts = wk.stations(werk, a.stations)
    rijen = []
    for st in sts:
        corr, d = model.correctie(ek, st, model.Keuze(), delen=True)
        x = st.x
        lok = x.index + pd.to_timedelta(st.lon / 15.0, unit="h")
        uur = lok.hour
        # same hours as the measures: inside the station's seasons of the study years (thalassa/seizoen.py)
        jaren = list(range(CONFIG["jaren"][0], CONFIG["jaren"][1] + 1))
        binnen = seizoen.in_seizoen(lok.floor("D"), seizoen.soort(st.lat, st.info.get("koppen")), jaren)
        geo_ = model.geometrie(ek, st)
        rij = dict(icao=st.icao, zone=st.zone, type=st.info.get("type"), rol=wk.rol(st),
                   kust=bool(geo_["kust"]), eiland=bool(geo_["eiland"]["eiland"]), n_landcellen=len(st.cellen),
                   spreiding_ruw=maten.maten(st, corr, reeks="ruw")["spreiding"],
                   spreiding_suite=maten.maten(st, corr)["spreiding"])
        ok = x.T_obs.notna() & binnen
        for naam, uren in (("middag", maten.MIDDAG), ("nacht", maten.NACHT)):
            q = ok & np.isin(uur, uren)
            act = q & (d.get("dag_gewicht", pd.Series(0, index=x.index)) > 0) if len(d.columns) else q
            rij.update({
                f"{naam}_fout_Tcel": float((x.T_cel - x.T_obs)[q].mean()),
                f"{naam}_fout_Tland": float((d.T_land - x.T_obs)[q].mean()) if "T_land" in d else np.nan,
                f"{naam}_f_land": float(d.f_land[act].mean()) if "f_land" in d else np.nan,
                f"{naam}_w": float(d.w[act].mean()) if "w" in d else np.nan,
                f"{naam}_F_km": float(d.F_km[q].median()) if "F_km" in d else np.nan,
                f"{naam}_landterm": float(d.landterm[q].mean()) if "landterm" in d else 0.0,
                f"{naam}_eilandterm": float(d.eilandterm[q].mean()) if "eilandterm" in d else 0.0,
                f"{naam}_correctie": float(corr[q].mean()),
                f"{naam}_fout_na": float((x.T_cel + corr - x.T_obs)[q].mean()),
            })
        rijen.append(rij)
    df = pd.DataFrame(rijen)
    res = werk / "resultaten"
    res.mkdir(exist_ok=True)
    df.round(3).to_csv(res / "diagnose_per_station.csv", index=False)
    print(df.groupby("zone")[["spreiding_ruw", "spreiding_suite", "middag_fout_Tcel", "middag_fout_Tland",
                              "middag_landterm", "middag_eilandterm", "nacht_landterm"]].mean().round(2).to_string())


if __name__ == "__main__":
    main()
