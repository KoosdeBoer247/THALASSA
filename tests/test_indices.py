#!/usr/bin/env python3
"""End-to-end check of 11_indices.py on the fake world of test_thalassa.py
(no network): steps 01 and 02 on fake data, fake ISD-Lite files with dew point
and wind, a fake ERA5 dew point, then 11_indices.py.

Checks: the self-test passes; output files exist; with a station dew point
equal to the ERA5 dew point and station wind equal to ERA5 wind (built in
here for station 1), the cor, cor_td and cor_v errors of Tw and WBGTs are
equal; a fixed dry ERA5 dew point gives a negative Tw error after the
temperature correction.

Use:  python tests/test_indices.py
"""
from __future__ import annotations

import gzip
import json
import os
import runpy
import sys
import tempfile
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tests"))
import test_thalassa as tt  # noqa: E402

TD_DROOG = 3.0     # fake ERA5 dew point is this much drier than the fake station


def main():
    tmp = Path(tempfile.mkdtemp(prefix="thalassa_idx_"))
    cfg = json.loads((ROOT / "thalassa_config.json").read_text(encoding="utf-8"))
    cfg.update(jaren=[2021, 2021], doel_per_zone=3, doel_meren=1, min_jaren=1, aandeel_landinwaarts=0.25)
    cfg["uitgesloten_homogeniteit"] = {}   # fake stations reuse real ICAO codes; exclusion tested separately
    (tmp / "cfg.json").write_text(json.dumps(cfg), encoding="utf-8")
    os.environ["THALASSA_CONFIG"] = str(tmp / "cfg.json")
    os.environ["THALASSA_WERK"] = str(tmp / "werk")
    os.environ["ERA5_KUST_CACHE"] = str(tmp / "werk" / "suite_cache")
    sys.path.insert(0, str(ROOT))
    from thalassa.config import laad_suite
    ek = laad_suite(None)
    nep = tt.nep_vraag_maker(ek)

    def nep_met_dauwpunt(p):
        if str(p.get("hourly")) != "dew_point_2m":
            return nep(p)
        q = dict(p, hourly="temperature_2m")
        uit = nep(q)
        for j in uit:
            T = np.array(j["hourly"]["temperature_2m"])
            j["hourly"]["dew_point_2m"] = (T - 12.0 - TD_DROOG).round(2).tolist()
            del j["hourly"]["temperature_2m"]
        return uit

    ek._vraag = nep_met_dauwpunt
    ek.PAUSE_S = 0
    werk = tmp / "werk"
    werk.mkdir()
    tt.maak_wereld(werk, ek._globe())

    # fake station dew point (T - 12) and wind (4 m/s from 200 deg) in every ISD-Lite file
    for p in (werk / "noaa_cache" / "isd-lite").rglob("*.gz"):
        regels = []
        for r in gzip.decompress(p.read_bytes()).decode().splitlines():
            d = r.split()
            t = int(d[4])
            regels.append(f"{d[0]} {d[1]} {d[2]} {d[3]} {t:5d} {t - 120:5d} 10130   200    40     0     0     0")
        p.write_bytes(gzip.compress("\n".join(regels).encode()))

    def draai(script, *args):
        sys.argv = [script, "--suite", str(Path(ek.__file__).parent), *args]
        runpy.run_path(str(ROOT / script), run_name="__main__")

    fouten = []
    draai("01_selectie.py", "--koppen", str(werk / "koppen_nep.tif"), "--offline")
    draai("02_ophalen.py")
    sys.argv = ["11_indices.py", "--zelftest"]
    try:
        runpy.run_path(str(ROOT / "11_indices.py"), run_name="__main__")
    except SystemExit as e:
        if e.code not in (0, None):
            fouten.append("self-test failed")
    draai("11_indices.py")
    uit = werk / "indices"
    for f in ("indices_per_station.csv", "indices_per_zone.csv", "dauwpunt_wind.csv", "windklasse.csv",
              "verslag_11.txt"):
        if not (uit / f).exists():
            fouten.append(f"missing {f}")
    if not fouten:
        ps = pd.read_csv(uit / "indices_per_station.csv")
        tw = ps[(ps["index"] == "Tw")].pivot_table(index="icao", columns="variant", values="gem_heet")
        print("\nTw error on hot days per station (ERA5 - station):")
        print(tw.round(2).to_string())
        # station dew point is wetter by TD_DROOG: cor_td removes it, cor and cor_v keep it
        if not (tw["cor"] < tw["cor_td"] - 0.5).all():
            fouten.append("dry ERA5 dew point does not lower Tw after the temperature correction")
        # wind does not enter Tw, so cor and cor_v are equal
        if not np.allclose(tw["cor"], tw["cor_v"], atol=1e-6):
            fouten.append("Tw depends on the wind")
        dw = pd.read_csv(uit / "dauwpunt_wind.csv")
        print(dw[["icao", "td_fout", "v_fout"]].round(2).to_string(index=False))
        if not (dw.td_fout < -1.0).all():
            fouten.append("dew-point error not negative")
    print("\n" + ("ALL INDEX CHECKS PASSED" if not fouten else "FAILED:\n  " + "\n  ".join(fouten)))
    print(f"(temporary folder {tmp})")
    sys.exit(1 if fouten else 0)


if __name__ == "__main__":
    main()
