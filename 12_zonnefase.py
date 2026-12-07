"""
12_zonnefase.py - EXPLORATORY (ANALYSIS_PLAN section 6d, version 1.16). Changes no decision.

Question: does the coastal correction get better when
  (1) the hourly correction of the land reference (f_land) follows the phase of the sun
      instead of the clock (by day the share of the day elapsed since sunrise, at night the
      share of the night elapsed since sunset, mapped to the Dutch hour with the same phase), and
  (2) each zone gets a day factor (offset of f_land while the sun is up) and a night factor
      (share of the correction kept at night, 0..1)?

Variants per zone (all on the stations of the current run, so NOT an independent test):
  B   what goes into the suite now (thalassa_correctiefactoren.json, version 1.15)
  Z1  B with f_land on the sun phase (same factors)
  Z2  sun phase + day factor and night factor fitted on the FIT stations:
      day factor  f in the f_land offset grid; lowest mean |TXx|, with daily-maximum MAE not
                  larger than that of B on the fit stations (none: B's day factor stays)
      night factor n in nacht_factor_raster; lowest night MAE on the fit stations
  Judged on the TEST stations and the inland controls: mean |TXx|, daily-maximum MAE, night MAE.

The independent test is on other stations (Lewis, DWD/DMI), with the rules of section 6d.

Output: <werk>/resultaten/zonnefase/zonnefase_per_zone.csv, zonnefase_per_station.csv, verslag_12.txt
Use:  python 12_zonnefase.py --suite C:/pad/thermopoulos
"""
from __future__ import annotations

import argparse
import json
import sys
from dataclasses import replace
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent))
from thalassa import maten, model, werk as wk  # noqa: E402
from thalassa.config import CONFIG, laad_suite, werkmap  # noqa: E402

KOP = "VERKENNEND (ANALYSIS_PLAN 6d) - verandert geen besluit; geen onafhankelijke toets"


def raster(a, b, s):
    return [round(float(v), 4) for v in np.arange(a, b + s / 2, s)]


def basis_keuze(zone, u):
    """What goes into the suite now for a zone (version 1.15)."""
    nacht_zone = zone in CONFIG.get("nachtterm_zones", ["Gematigd"])
    v = (u or {}).get("in_suite_vorm", "suite")
    if v == "geen":
        return model.Keuze(geen=True)
    if v == "gekozen":
        k = dict(u["keuze"])
        return model.Keuze(**{f: k[f] for f in ("cellen", "f_modus", "c", "nacht", "drempel", "geen", "meren") if f in k})
    return model.Keuze() if nacht_zone else model.Keuze(nacht="overal_uit")


def maat(ek, stations, k):
    rij = []
    for st in stations:
        m = maten.maten(st, model.correctie(ek, st, k))
        rij.append(dict(icao=st.icao, abs_txx=abs(m["txx"]), txx=m["txx"], dagmax_mae=m["dagmax_mae"],
                        nacht_mae=m["nacht_mae"]))
    return pd.DataFrame(rij)


def samen(df):
    if df is None or not len(df):
        return dict(abs_txx=np.nan, dagmax_mae=np.nan, nacht_mae=np.nan, n=0)
    return dict(abs_txx=df.abs_txx.mean(), dagmax_mae=df.dagmax_mae.mean(), nacht_mae=df.nacht_mae.mean(), n=len(df))


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--suite")
    ap.add_argument("--werk")
    ap.add_argument("--stations")
    a = ap.parse_args()
    werk = werkmap(a.werk)
    ek = laad_suite(a.suite, werk / "suite_cache")
    _, sts = wk.stations(werk, a.stations)
    fpad = werk / "thalassa_correctiefactoren.json"
    factoren = json.loads(fpad.read_text(encoding="utf-8"))["zones"] if fpad.exists() else {}
    if not factoren:
        print("Note: thalassa_correctiefactoren.json not found; B = current suite in every zone.")
    uit = werk / "resultaten" / "zonnefase"
    uit.mkdir(parents=True, exist_ok=True)
    f_rast = raster(*CONFIG["fit"]["delta_f_land_grid"])
    n_rast = CONFIG.get("nacht_factor_raster", [0.0, 0.25, 0.5, 0.75, 1.0])
    rijen, per_st = [], []
    print(KOP)
    for zone in CONFIG["zones_in_onderzoek"]:
        kust = [s for s in sts if s.zone == zone and s.info.get("type") in ("kust", "eiland")]
        fit = [s for s in kust if wk.rol(s) == "fit"]
        toets = [s for s in kust if wk.rol(s) == "toets"]
        ctrl = [s for s in sts if s.zone == zone and wk.rol(s) == "controle"]
        B = basis_keuze(zone, factoren.get(zone))
        Z1 = B if B.geen else replace(B, fase="zon")
        # Z2: day factor and night factor on the fit stations, sun phase
        z2_basis = model.Keuze(fase="zon") if B.geen else replace(B, fase="zon")
        b_fit = samen(maat(ek, fit, B))
        f0 = B.f_modus if isinstance(B.f_modus, (int, float)) and not isinstance(B.f_modus, bool) else 0.0
        beste_f, beste_txx = None, np.inf
        for fv in f_rast:
            m = samen(maat(ek, fit, replace(z2_basis, f_modus=fv, nacht_factor=None)))
            if m["dagmax_mae"] <= b_fit["dagmax_mae"] + 1e-9 and m["abs_txx"] < beste_txx:
                beste_f, beste_txx = fv, m["abs_txx"]
        dagfactor = beste_f if beste_f is not None else f0
        beste_n, beste_nm = None, np.inf
        for nv in n_rast:
            m = samen(maat(ek, fit, replace(z2_basis, f_modus=dagfactor, nacht="suite", nacht_factor=nv)))
            if m["nacht_mae"] < beste_nm:
                beste_n, beste_nm = nv, m["nacht_mae"]
        Z2 = replace(z2_basis, f_modus=dagfactor, nacht="suite", nacht_factor=beste_n) if fit else Z1
        for naam, k in (("B", B), ("Z1", Z1), ("Z2", Z2)):
            t = maat(ek, toets, k)
            c = maat(ek, ctrl, k) if ctrl else None
            st_, sc_ = samen(t), samen(c)
            rijen.append(dict(zone=zone, variant=naam, keuze=k.label(), dagfactor=k.f_modus if not k.geen else None,
                              nachtfactor=k.nacht_factor, n_fit=len(fit), n_toets=st_["n"],
                              toets_abs_txx=st_["abs_txx"], toets_dagmax_mae=st_["dagmax_mae"],
                              toets_nacht_mae=st_["nacht_mae"], n_controle=sc_["n"], controle_dagmax_mae=sc_["dagmax_mae"],
                              controle_nacht_mae=sc_["nacht_mae"]))
            for rol, df in (("toets", t), ("controle", c)):
                if df is not None and len(df):
                    per_st += [dict(zone=zone, variant=naam, rol=rol, **r) for r in df.to_dict("records")]
        r = pd.DataFrame([x for x in rijen if x["zone"] == zone]).set_index("variant")
        print(f"{zone}: day factor {dagfactor}, night factor {beste_n}  |  test |TXx| B {r.loc['B','toets_abs_txx']:.2f} / "
              f"Z1 {r.loc['Z1','toets_abs_txx']:.2f} / Z2 {r.loc['Z2','toets_abs_txx']:.2f};  MAE "
              f"{r.loc['B','toets_dagmax_mae']:.2f} / {r.loc['Z1','toets_dagmax_mae']:.2f} / {r.loc['Z2','toets_dagmax_mae']:.2f};"
              f"  night {r.loc['B','toets_nacht_mae']:.2f} / {r.loc['Z1','toets_nacht_mae']:.2f} / "
              f"{r.loc['Z2','toets_nacht_mae']:.2f}")
    df = pd.DataFrame(rijen).round(3)
    df.to_csv(uit / "zonnefase_per_zone.csv", index=False)
    pd.DataFrame(per_st).round(3).to_csv(uit / "zonnefase_per_station.csv", index=False)
    with open(uit / "verslag_12.txt", "w", encoding="utf-8") as fh:
        fh.write(KOP + "\n\n")
        fh.write("B = what goes into the suite now (1.15); Z1 = B with f_land on the sun phase; Z2 = sun phase with day\n"
                 "and night factor fitted on the fit stations. Numbers on the test stations (mean |TXx|, daily-maximum\n"
                 "MAE, night MAE 0-5 h solar time) and the inland controls. Same stations as the earlier rounds.\n\n")
        fh.write(df.to_string(index=False))
    print(f"\nWritten: {uit.resolve()}")


if __name__ == "__main__":
    main()
