#!/usr/bin/env python3
"""
verken_varianten.py - exploration (in-sample, not a test) of design choices for
the ERA5 coastal correction outside the temperate zone. Reads the CSV export
(export_ruw.py) and the era5_<ICAO>.csv files (observations), recomputes the
correction with the suite's building blocks and switches parts on or off.

Options (see the design document):
  A0/A1/A1b/A2/A3  land cells: as now / height within 100 m, no lapse correction /
               height within 300 m, with lapse correction /
               only within 15 km / cell at least half land in the mask
  B0/B1        f_land: Dutch regression / off
  C0/C9        island term: as now / off (only to see its share)
  D0/D1        night: as now / at the coast no correction at night
  E0/E1        threshold: 20-24 C / relative to the station climate
  T0           f_land without the 'heat of the day' term (tlev = 0)
  H            hard switch at 24 C (the version Koos's files were made with;
               used only to check this script against the stored correction)

Nothing here is fitted: every option is a fixed rule.
"""
from __future__ import annotations

import sys
from pathlib import Path

import numpy as np
import pandas as pd

import os


def _zoek_suite():
    for p in (os.environ.get("THERMOPOULOS_SUITE"), str(Path(__file__).resolve().parent),
              os.getcwd(), "/home/claude/thermopoulos"):
        if p and (Path(p) / "era5_kustcorrectie.py").exists():
            sys.path.insert(0, p)
            return
    sys.exit("era5_kustcorrectie.py not found: set THERMOPOULOS_SUITE or use --suite.")


_zoek_suite()
import era5_kustcorrectie as ek  # noqa: E402

S, P = ek.S, ek.PARAMS
MIDDAG, NACHT = range(12, 18), range(0, 6)


def laad(export: Path, era5: Path, tab: pd.DataFrame):
    cel = pd.read_csv(export / "export_cellen.csv")
    data = {}
    for _, s in tab.iterrows():
        p = export / f"export_{s.icao}.csv.gz"
        if not p.exists():
            continue
        x = pd.read_csv(p, parse_dates=["tijd_utc"]).set_index("tijd_utc")
        o = pd.read_csv(era5 / f"era5_{s.icao}.csv", parse_dates=["tijd_utc"]).set_index("tijd_utc")
        c = cel[cel.icao == s.icao].copy()
        c["kol"] = [f"T_land_{a:.2f}_{b:.2f}" for a, b in zip(c.lat, c.lon)]
        c["afstand_km"] = [ek.km(s.lat, s.lon, a, b) for a, b in zip(c.lat, c.lon)]
        c["landdeel"] = [ek.landdeel(a, b, S["grid_deg"]) for a, b in zip(c.lat, c.lon)]
        data[s.icao] = dict(s=s, x=x, obs=o, cel=c)
    return data


def t_land(x, c, s, A):
    sel = c.copy()
    lapse = S["lapse_C_per_m"]
    if A == "A1":
        sel = sel[(sel.hoogte_m - sel.hoogte_sitecel_m).abs() <= 100]
        lapse = 0.0
    elif A == "A1b":
        sel = sel[(sel.hoogte_m - sel.hoogte_sitecel_m).abs() <= 300]
    elif A == "A2":
        sel = sel[sel.afstand_km <= 15]
    elif A == "A3":
        sel = sel[sel.landdeel >= 0.5]
    if sel.empty:
        return None
    r = [x[k] + lapse * (h - hs) for k, h, hs in zip(sel.kol, sel.hoogte_m, sel.hoogte_sitecel_m)]
    return pd.concat(r, axis=1).mean(axis=1)


def variant(d, A="A0", B="B0", C="C0", D="D0", E="E0", H=False, T0=False):
    s, x = d["s"], d["x"]
    lat, lon = s.lat, s.lon
    kust = ek.landdeel(lat, lon, S["grid_deg"]) < S["inland_land_fraction"]
    eil = ek.eiland_info(lat, lon)
    tabel = ek.land_tabel(lat, lon)
    T_cel = x.T_cel
    TL = t_land(x, d["cel"], s, A)
    if TL is None:
        if not eil["eiland"]:
            return pd.Series(0.0, index=x.index)
        TL = T_cel.copy()
    datum = x.index.date
    dagmax = TL.groupby(datum).transform("max")
    if H:
        g = (dagmax >= S["hot_day_T_land_max_C"]).astype(float).to_numpy()
        tlev = (dagmax - S["hot_day_T_land_max_C"]).clip(0, S["tlev_clip_C"]).to_numpy()
    elif E == "E1":
        dm = TL.groupby(datum).max()
        p60, p80 = np.nanpercentile(dm, 60), np.nanpercentile(dm, 80)
        g = ((dagmax - p60) / max(p80 - p60, 0.1)).clip(0, 1).to_numpy()
        tlev = np.zeros(len(x))
    else:
        g = ek.ramp_gewicht(dagmax).to_numpy()
        tlev = (dagmax - S["hot_day_T_land_max_C"]).clip(0.0, S["tlev_clip_C"]).to_numpy()
    if T0:
        tlev = np.zeros(len(x))
    e_land = (TL - TL.groupby(datum).transform("mean")).to_numpy()
    helder = (1 - x.bewolking / 100)
    helder = helder.fillna(helder.mean()).to_numpy()
    lw = np.log1p(x.wind10.fillna(x.wind10.mean())).to_numpy()
    zon = x.ghi.fillna(0).clip(lower=0).to_numpy()
    f = ek.f_land(x.index.hour.to_numpy(), helder, lw, tlev, e_land)
    if B == "B1":
        f = np.zeros(len(x))
    dag = zon > S["day_ghi_Wm2"]
    f = np.where(dag | (not kust), f, 0.0)
    dd = x.windrichting.to_numpy(dtype=float)
    i = np.nan_to_num(np.round(dd), nan=0.0).astype(int) % 360
    F = np.where(np.isfinite(dd), tabel[i], np.median(tabel))
    G = np.where(eil["eiland"] & (zon > S["island_min_ghi_Wm2"]),
                 zon / 100 * (1 - (eil.get("landdeel_cel") or 0.0)), 0.0)
    if C == "C9":
        G = np.zeros(len(x))
    corr = ek.w_van_F(F) * (TL.to_numpy() + f - T_cel.to_numpy()) + P["c_island_per_100Wm2"] * G
    corr = g * corr
    if D == "D1" and kust:
        corr = np.where(dag, corr, 0.0)
    corr = np.where((g > 0) & np.isfinite(corr), corr, 0.0)
    return pd.Series(corr, index=x.index)


def maten(d, corr):
    s, o = d["s"], d["obs"]
    t = pd.DataFrame({"obs": o.T_obs, "ruw": o.T_era5})
    t["cor"] = t.ruw + corr.reindex(t.index).fillna(0.0)
    t = t[t.obs.notna() & t.ruw.notna()]
    lok = t.index + pd.to_timedelta(s.lon / 15.0, unit="h")
    t["dag"], t["uur"], t["jaar"] = lok.floor("D"), lok.hour, t.index.year
    j = t.groupby("jaar")[["obs", "cor"]].max()
    g = t.groupby("dag")
    dm = pd.DataFrame({"n": g.size(), "obs": g.obs.max(), "cor": g.cor.max()})
    dm = dm[dm.n >= 20]
    nacht = t[t.uur.isin(NACHT)]
    mid = t[t.uur.isin(MIDDAG)]
    return dict(txx=(j.cor - j.obs).mean(), dagmax_gem=(dm.cor - dm.obs).mean(),
                dagmax_mae=(dm.cor - dm.obs).abs().mean(),
                middag_mae=(mid.cor - mid.obs).abs().mean(),
                nacht_mae=(nacht.cor - nacht.obs).abs().mean())


if __name__ == "__main__":
    import argparse
    ap = argparse.ArgumentParser()
    ap.add_argument("--export", required=True)
    ap.add_argument("--era5", required=True)
    ap.add_argument("--stations", required=True)
    a = ap.parse_args()
    tab = pd.read_csv(a.stations)
    data = laad(Path(a.export), Path(a.era5), tab)
    # 1. check: the hard-switch version must reproduce the stored correction
    for icao, d in data.items():
        c = variant(d, H=True).reindex(d["obs"].index)
        print(f"check {icao}: max |diff| = {(c - d['obs'].correctie).abs().max():.3f}")
