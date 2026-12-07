#!/usr/bin/env python3
"""
End-to-end test of THALASSA with made-up data (no network): a fake NOAA
station list and hourly files, a fake Koppen map, a fake Open-Meteo archive
and a fake KNMI file. It runs steps 01 to 08 and checks:
  1. the THALASSA core reproduces the suite's own corrigeer_dataframe;
  2. every step produces its output files;
  3. the selection respects the rules (zones, roles, block split).
The numbers themselves mean nothing: the data are made up.

Use:  python tests/test_thalassa.py   (--suite <folder> only to use another copy of the suite)
"""
from __future__ import annotations

import argparse
import gzip
import json
import os
import runpy
import shutil
import sys
import tempfile
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parent.parent


def nep_vraag_maker(ek):
    def nep(p):
        la = [float(x) for x in str(p["latitude"]).split(",")]
        lo = [float(x) for x in str(p["longitude"]).split(",")]
        out = []
        if "daily" in p:
            t = pd.date_range(p["start_date"], p["end_date"], freq="D")
            for a, b in zip(la, lo):
                rng = np.random.default_rng(int(abs(a * 100 + b * 7)) + t[0].year)
                T = 20 + 6 * np.sin((t.dayofyear - 110) / 365 * 2 * np.pi) + 0.02 * (t.year - 1950) + rng.normal(0, 2.5, len(t))
                out.append({"latitude": a, "longitude": b, "elevation": 3,
                            "daily": {"time": [x.strftime("%Y-%m-%d") for x in t],
                                      "temperature_2m_max": T.round(2).tolist()}})
            return out
        t = pd.date_range(p["start_date"], pd.Timestamp(p["end_date"]) + pd.Timedelta(hours=23), freq="h")
        for a, b in zip(la, lo):
            rng = np.random.default_rng(int(abs(a * 1000 + b * 7)) % 2**31)
            amp = 4 + 6 * rng.random()
            T = 22 + 4 * np.cos(np.radians(a)) + amp * np.sin((t.hour + b / 15 - 9) / 24 * 2 * np.pi) \
                + 3 * np.sin(t.dayofyear / 58) + 0.3 * np.sin(t.asi8 / 3.6e12 * 1.7 + a)
            h = {"time": [x.strftime("%Y-%m-%dT%H:%M") for x in t]}
            for v in str(p["hourly"]).split(","):
                h[v] = {"temperature_2m": T,
                        "shortwave_radiation": np.clip(800 * np.sin((t.hour + b / 15 - 6) / 12 * np.pi), 0, None),
                        "cloud_cover": np.full(len(t), 30.0), "wind_speed_10m": np.full(len(t), 4.0),
                        "wind_direction_10m": (200 + 40 * np.sin(t.hour / 24 * 2 * np.pi)) % 360}[v].round(2).tolist()
            out.append({"latitude": a, "longitude": b, "elevation": float(rng.integers(0, 60)), "hourly": h})
        return out
    return nep


def maak_wereld(map_: Path, globe):
    rng = np.random.default_rng(7)
    cache = map_ / "noaa_cache"
    (cache / "isd-lite").mkdir(parents=True)
    vast = pd.read_csv(ROOT / "data" / "stations_vast.csv")
    bekend = {"WIII": (-6.126, 106.656), "KEYW": (24.557, -81.755), "RJTT": (35.552, 139.78), "KGLS": (29.27, -94.864),
              "LEPA": (39.55, 2.733), "LEBL": (41.297, 2.078), "OTHH": (25.267, 51.6), "OOMS": (23.593, 58.284),
              "KLAX": (33.938, -118.387), "KSFO": (37.62, -122.366), "YPDN": (-12.415, 130.877), "DGAA": (5.605, -0.167),
              "WMKK": (2.746, 101.71), "ZSPD": (31.143, 121.805), "YBBN": (-27.379, 153.12), "SABE": (-34.559, -58.416),
              "KMSY": (29.998, -90.278), "LFML": (43.436, 5.214), "LIRF": (41.804, 12.251), "LCLK": (34.875, 33.625),
              "YPPH": (-31.94, 115.967), "LGAV": (37.936, 23.944), "OMDB": (25.255, 55.364), "OMAA": (24.433, 54.651),
              "OEJN": (21.68, 39.157), "SPJC": (-12.022, -77.114), "FYWB": (-22.98, 14.645), "FACT": (-33.965, 18.602),
              "HUEN": (0.042, 32.444), "KMKE": (42.955, -87.905), "EGLL": (51.47, -0.45), "EKCH": (55.62, 12.65),
              "EDDH": (53.63, 9.99), "LFRB": (48.45, -4.42), "EGPF": (55.87, -4.43), "EIDW": (53.42, -6.27)}
    # extra random coastal points
    n = 0
    while n < 160:
        a, b = rng.uniform(-40, 62), rng.uniform(-170, 175)
        if globe.is_land(a, b) and not globe.is_land(a + 0.06, b) or (globe.is_land(a, b) and not globe.is_land(a, b + 0.07)):
            bekend[f"X{n:03d}"] = (round(a, 3), round(b, 3))
            n += 1
    rows = []
    for i, (k, (a, b)) in enumerate(bekend.items()):
        rows.append(dict(USAF=f"{100000 + i:06d}", WBAN="99999", **{"STATION NAME": k, "CTRY": "XX", "STATE": "",
                         "ICAO": k, "LAT": a, "LON": b, "ELEV(M)": 5, "BEGIN": 19730101, "END": 20261120}))
    pd.DataFrame(rows).to_csv(cache / "isd-history.csv", index=False)
    for r in rows:
        if rng.random() < 0.12 and r["ICAO"] not in set(vast.icao):
            continue                      # some stations without data
        for j in (2020, 2021):            # 2020: November-December for the southern summer 2021
            t = pd.date_range(f"{j}-01-01", f"{j}-12-31 23:00", freq="h")
            a, b = r["LAT"], r["LON"]
            T = 24 + 5 * np.cos(np.radians(a)) + 7 * np.sin((t.hour + b / 15 - 9) / 24 * 2 * np.pi) + rng.normal(0, 1, len(t))
            txt = "\n".join(f"{x.year} {x.month:02d} {x.day:02d} {x.hour:02d} {int(v * 10):5d} -9999" for x, v in zip(t, T))
            p = cache / "isd-lite" / str(j) / f"{r['USAF']}-99999-{j}.gz"
            p.parent.mkdir(parents=True, exist_ok=True)
            p.write_bytes(gzip.compress(txt.encode()))
    # fake Koppen map: bands by latitude
    from PIL import Image
    h, w = 180, 360
    lat = 89.5 - np.arange(h)
    arr = np.zeros((h, w), dtype=np.uint8)
    for i, la in enumerate(lat):
        arr[i] = 3 if abs(la) < 15 else 4 if abs(la) < 26 else 14 if abs(la) < 33 else 8 if abs(la) < 45 else 15 if abs(la) < 60 else 29
    Image.fromarray(arr).save(map_ / "koppen_nep.tif")
    # fake KNMI file
    kn = map_ / "knmi"
    kn.mkdir()
    t = pd.date_range("1951-01-01", "2025-12-31", freq="D")
    rr = np.random.default_rng(3)
    tx = 20 + 7 * np.sin((t.dayofyear - 110) / 365 * 2 * np.pi) + 0.025 * (t.year - 1950) + rr.normal(0, 3, len(t))
    kop = ["BRON: KNMI (test)", "STN      LON(east)   LAT(north)     ALT(m)  NAME",
           "235:         4.781       52.928       1.20  De Kooy", "",
           "STN,YYYYMMDD,   TG,   TN,   TX"]
    regels = [f"  235,{d:%Y%m%d},  150,  100, {int(v * 10):4d}" for d, v in zip(t, tx)]
    (kn / "etmgeg_235.txt").write_text("\n".join(kop + regels), encoding="latin-1")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--suite", default=os.environ.get("THERMOPOULOS_SUITE"))
    ap.add_argument("--houd", action="store_true", help="keep the temporary folder")
    a = ap.parse_args()
    tmp = Path(tempfile.mkdtemp(prefix="thalassa_test_"))
    cfg = json.loads((ROOT / "thalassa_config.json").read_text(encoding="utf-8"))
    cfg.update(jaren=[2021, 2021], doel_per_zone=4, doel_meren=2, min_jaren=1, aandeel_landinwaarts=0.25)
    cfg["uitgesloten_homogeniteit"] = {}   # fake stations reuse real ICAO codes; exclusion tested separately
    cfg["fit"].update(delta_f_land_grid=[-1.0, 1.0, 1.0], c_eiland_grid=[0.0, 0.6, 0.3])
    (tmp / "cfg.json").write_text(json.dumps(cfg), encoding="utf-8")
    os.environ["THALASSA_CONFIG"] = str(tmp / "cfg.json")
    os.environ["THALASSA_WERK"] = str(tmp / "werk")
    os.environ["ERA5_KUST_CACHE"] = str(tmp / "werk" / "suite_cache")
    sys.path.insert(0, str(ROOT))
    from thalassa.config import laad_suite
    ek = laad_suite(a.suite)
    ek._vraag = nep_vraag_maker(ek)
    ek.PAUSE_S = 0
    werk = tmp / "werk"
    werk.mkdir()
    maak_wereld(werk, ek._globe())
    shutil.move(str(werk / "knmi"), str(werk / "knmi"))

    def draai(script, *args):
        sys.argv = [script, "--suite", str(Path(ek.__file__).parent), *args]
        runpy.run_path(str(ROOT / script), run_name="__main__")

    fouten = []
    draai("01_selectie.py", "--koppen", str(werk / "koppen_nep.tif"), "--offline")
    st = pd.read_csv(werk / "selectie" / "thalassa_stations.csv")
    if not (werk / "selectie" / "kaart_wereld.png").exists():
        fouten.append("no world map")
    if st.empty:
        fouten.append("no stations selected")
    rol = st.rol.astype(str).str.split(" ").str[0]
    # the split is per zone (ANALYSIS_PLAN: "about half of each zone is test"; 05_fit fits per zone),
    # so a block may be test in one zone and fit in another, but never both within one zone
    for (zone, blok), g in st[rol.isin(["fit", "toets"]) & st.rol.astype(str).str.len().lt(6)].groupby(["zone", "blok"]):
        if g.rol.nunique() > 1:
            fouten.append(f"block {blok} split over fit and test within zone {zone}")
    draai("02_ophalen.py")
    # seasons: south = one summer November-March, tropics = whole year
    from thalassa import seizoen, maten
    if seizoen.perioden(2021, "zuid") != [("2020-11-01", "2021-03-31")] or \
            seizoen.perioden(2021, "tropen") != [("2021-01-01", "2021-12-31")] or \
            seizoen.perioden(2021, "noord") != [("2021-05-01", "2021-09-30")]:
        fouten.append("season periods wrong")
    from thalassa import model as _m
    for soort in ("zuid", "tropen", "noord"):
        kies = [r for _, r in st.iterrows() if seizoen.soort(r.lat, r.koppen) == soort]
        if not kies:
            continue
        sx = _m.laad_station(werk / "stations", kies[0])
        if sx is None:
            fouten.append(f"no station file for a {soort} station")
            continue
        t = maten.tabel(sx, pd.Series(0.0, index=sx.x.index))
        mnd = set(t.dag.dt.month)
        if set(t.jaar) != {2021} or not mnd <= set(seizoen.maanden(soort)) or \
                (soort == "zuid" and not {11, 12, 1}.issubset(mnd)) or (soort == "tropen" and len(mnd) < 12):
            fouten.append(f"season for {soort} station {sx.icao}: years {sorted(set(t.jaar))}, months {sorted(mnd)}")
        else:
            print(f"CHECK season {soort} ({sx.icao}): months {sorted(mnd)}, season year 2021")
    # 1. core against the suite itself, on the first station
    from thalassa import model
    r = st[(st.lat > 5) & (st.type == "kust")].iloc[0]
    sta = model.laad_station(werk / "stations", r)
    x = sta.x.loc["2021-06-01":"2021-06-30 23:00"]
    df = pd.DataFrame({"T_air_rural": x.T_cel.to_numpy(), "solar_radiation": x.ghi.to_numpy(),
                       "cloud_cover": x.bewolking.to_numpy(), "wind_10m": x.wind10.to_numpy()},
                      index=x.index.tz_localize("UTC"))
    ref, _ = ek.corrigeer_dataframe(df, sta.lat, sta.lon)
    sta.x = x
    eigen = model.correctie(ek, sta, model.Keuze())
    # compare on whole local days only: the suite takes its day maximum over the fetched range (one extra
    # day each side), the core over this June slice; with the local-hour shift (version 1.10) the first
    # and last local day of the slice are incomplete for the core
    sv = ek.uur_verschuiving(sta.lon)
    lokaal_dag = (x.index + pd.Timedelta(hours=sv)).normalize()
    heel = (lokaal_dag > lokaal_dag.min()) & (lokaal_dag < lokaal_dag.max())
    verschil = float(np.nanmax(np.abs(eigen.to_numpy()[heel] - ref.to_numpy()[heel])))
    print(f"\nCHECK core vs suite corrigeer_dataframe ({sta.icao}, lon {sta.lon:.1f}, shift {sv:+d} h, "
          f"whole local days): max difference {verschil:.4f} C")
    if sv == 0:
        fouten.append("core-vs-suite check uses a station without local-hour shift; pick one far from 5 E")
    echt = ek.uur_verschuiving
    ek.uur_verschuiving = lambda lon: 0           # the UTC-hour behaviour of version 1.9.2 and earlier
    oud = model.correctie(ek, sta, model.Keuze())
    ek.uur_verschuiving = echt
    d_oud = float(np.nanmax(np.abs(oud.to_numpy()[heel] - ref.to_numpy()[heel])))
    print(f"CHECK the old UTC-hour core differs from the suite here: max {d_oud:.2f} C")
    if d_oud < 0.1:
        fouten.append("local-hour check cannot tell the old UTC-hour behaviour apart")
    if verschil > 0.02:
        fouten.append(f"core differs from the suite by {verschil:.3f} C")
    # 2. night rule (version 1.9.1): under nacht='kust_uit' every THALASSA coast station (sea within
    #    10 km) gets no correction at night, also where the suite's own coast flag says inland
    nacht_fout = []
    for _, rr in st[st.type.isin(["kust", "eiland"])].iterrows():
        sx = model.laad_station(werk / "stations", rr)
        if sx is None:
            continue
        cz = model.correctie(ek, sx, model.Keuze(nacht="kust_uit", f_modus=1.0))
        nacht = sx.x.ghi.fillna(0).to_numpy() <= ek.S["day_ghi_Wm2"]
        if np.nanmax(np.abs(cz.to_numpy()[nacht]), initial=0.0) > 1e-9:
            nacht_fout.append(f"{sx.icao} (suite coast flag {model.geometrie(ek, sx)['kust']})")
    print(f"CHECK night rule at THALASSA coast stations: {'OK' if not nacht_fout else ', '.join(nacht_fout)}")
    # 2b. version 1.13: 'overal_uit' gives no correction at night at every station (also inland and lakes), and at
    #     coast stations it equals 'kust_uit' exactly (so fit and test results cannot change)
    fout_b, gelijk = [], 0
    for _, rr in st.iterrows():
        sx = model.laad_station(werk / "stations", rr)
        if sx is None:
            continue
        ko = model.correctie(ek, sx, model.Keuze(nacht="overal_uit", f_modus=1.0))
        nacht = sx.x.ghi.fillna(0).to_numpy() <= ek.S["day_ghi_Wm2"]
        if np.nanmax(np.abs(ko.to_numpy()[nacht]), initial=0.0) > 1e-9:
            fout_b.append(f"{sx.icao} night correction left on")
        if rr.type in ("kust", "eiland"):
            kk = model.correctie(ek, sx, model.Keuze(nacht="kust_uit", f_modus=1.0))
            if np.nanmax(np.abs(ko.to_numpy() - kk.to_numpy()), initial=0.0) > 1e-12:
                fout_b.append(f"{sx.icao} overal_uit differs from kust_uit at a coast station")
            else:
                gelijk += 1
    print(f"CHECK night off everywhere (1.13): {'OK' if not fout_b else ', '.join(fout_b)}; "
          f"equal to kust_uit at {gelijk} coast stations")
    fouten += fout_b
    # 2c. version 1.16: night factor 0 equals 'overal_uit', night factor 1 equals no factor; default unchanged
    fout_c = []
    for _, rr in st.head(6).iterrows():
        sx = model.laad_station(werk / "stations", rr)
        if sx is None:
            continue
        a0 = model.correctie(ek, sx, model.Keuze(nacht_factor=0.0, f_modus=1.0)).to_numpy()
        b0 = model.correctie(ek, sx, model.Keuze(nacht="overal_uit", f_modus=1.0)).to_numpy()
        a1 = model.correctie(ek, sx, model.Keuze(nacht_factor=1.0)).to_numpy()
        b1 = model.correctie(ek, sx, model.Keuze()).to_numpy()
        if np.nanmax(np.abs(a0 - b0), initial=0) > 1e-12 or np.nanmax(np.abs(a1 - b1), initial=0) > 1e-12:
            fout_c.append(sx.icao)
    print(f"CHECK night factor 0/1 (1.16): {'OK' if not fout_c else ', '.join(fout_c)}")
    fouten += [f"night factor check failed at {i}" for i in fout_c]
    if nacht_fout:
        fouten.append("night correction left on at coast stations: " + ", ".join(nacht_fout))
    for s in ("03_toets.py", "04_diagnose.py", "05_fit.py", "06_meren.py", "07_knmi.py"):
        draai(s, *(["--stations", "235"] if s == "07_knmi.py" else []))
    sys.argv = ["08_rapport.py"]
    runpy.run_path(str(ROOT / "08_rapport.py"), run_name="__main__")
    for f in ("resultaten/basis_per_station.csv", "resultaten/diagnose_per_station.csv", "resultaten/fit_per_zone.csv",
              "thalassa_correctiefactoren.json", "resultaten/knmi_per_station.csv",
              "rapport/THALASSA_rapport_NL.docx", "rapport/THALASSA_report_EN.docx"):
        if not (werk / f).exists():
            fouten.append(f"missing output {f}")
    print("\n" + ("ALL CHECKS PASSED" if not fouten else "FAILED:\n  " + "\n  ".join(fouten)))
    if not a.houd:
        shutil.rmtree(tmp, ignore_errors=True)
    else:
        print(f"kept: {tmp}")
    sys.exit(1 if fouten else 0)


if __name__ == "__main__":
    main()
