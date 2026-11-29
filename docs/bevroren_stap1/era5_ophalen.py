#!/usr/bin/env python3
"""
era5_ophalen.py - fetch ERA5 (Open-Meteo, era5_seamless) for a SHORT list of
stations, apply the suite's frozen coastal correction, and put it next to the
NOAA hourly observations. Built to live with the free daily request limit:
everything is cached per station and period, and when the daily limit is hit
the script stops cleanly. Run it again the next day and it carries on where it
stopped.

Input
  stations_kort.csv            column 'icao'; when absent it is written with
                               the 10 chosen stations (GEKOZEN) and fetching
                               starts straight away
  stations_beschikbaarheid.csv from stations_beschikbaarheid.py (coordinates,
                               USAF/WBAN); its noaa_cache folder holds the
                               ISD-Lite files that are used as observations

What is fetched per station and year (ERA5 exactly as the suite does it):
  - once per station: the land cells within 30 km (suite: land_cellen)
  - the site cell (cell_selection=land): temperature, solar radiation (GHI),
    cloud cover, wind speed 10 m (m/s), wind direction 10 m
  - the land cells: temperature (suite: haal_periode)
The correction itself is computed by the suite's corrigeer_dataframe, so the
numbers are the ones the Data Engine would produce.

By default only the warm half year is fetched (May-Sep north, Nov-Mar south):
the correction only works on warm days, and it saves well over half the
requests. Use --heel-jaar for whole years.

Output, per station: era5_<ICAO>.csv with per UTC hour
  T_obs (NOAA), T_era5 (uncorrected), correctie, reden, ghi, bewolking,
  wind10, windrichting, T_era5_gecorr
No statistics yet: this script only fetches and lines up.

Use:
  python era5_ophalen.py --suite C:/pad/naar/thermopoulos --beschikbaarheid stations_resultaat
"""
from __future__ import annotations

import argparse
import gzip
import io
import os
import pickle
import sys
import time
from pathlib import Path

import numpy as np
import pandas as pd

# Definitive short list (analysis plan, 28 November 2026): per category the
# 1-2 usable stations on land with the most water in the 0.1-degree cell.
GEKOZEN = ["KEYW", "WIII",      # Tropen
           "RJTT", "KGLS",      # Subtropen
           "LEPA", "LEBL",      # Mediterraan
           "OTHH", "OOMS",      # Woestijnkust
           "KLAX", "KSFO"]      # Koude kust
SITE_VARS = ["temperature_2m", "shortwave_radiation", "cloud_cover",
             "wind_speed_10m", "wind_direction_10m"]


def laad_suite(pad, cache: Path):
    os.environ.setdefault("ERA5_KUST_CACHE", str(cache / "suite_cache"))
    for p in ([Path(pad)] if pad else []) + [Path(__file__).resolve().parent, Path.cwd()]:
        if (p / "era5_kustcorrectie.py").exists():
            sys.path.insert(0, str(p))
            import era5_kustcorrectie as ek
            return ek
    sys.exit("era5_kustcorrectie.py not found. Give the suite folder with --suite.")


def perioden(jaar: int, zuid: bool, heel: bool) -> list:
    if heel:
        return [(f"{jaar}-01-01", f"{jaar}-12-31")]
    if zuid:
        return [(f"{jaar}-01-01", f"{jaar}-03-31"), (f"{jaar}-11-01", f"{jaar}-12-31")]
    return [(f"{jaar}-05-01", f"{jaar}-09-30")]


def bewaar(pad: Path, obj):
    pad.parent.mkdir(parents=True, exist_ok=True)
    tmp = pad.with_suffix(".tmp")
    with open(tmp, "wb") as f:
        pickle.dump(obj, f)
    tmp.replace(pad)


def laad(pad: Path):
    with open(pad, "rb") as f:
        return pickle.load(f)


def haal_site(ek, lat, lon, d0, d1, pad: Path) -> pd.DataFrame:
    """Site cell as the Data Engine fetches it, in UTC. Cached."""
    if pad.exists():
        return laad(pad)
    params = dict(latitude=f"{lat}", longitude=f"{lon}", start_date=d0, end_date=d1,
                  hourly=",".join(SITE_VARS), models="era5_seamless", cell_selection="land",
                  timezone="GMT", wind_speed_unit="ms")
    j = ek._vraag(params)[0]
    h = j["hourly"]
    df = pd.DataFrame({v: pd.to_numeric(pd.Series(h[v]), errors="coerce").to_numpy()
                       for v in SITE_VARS}, index=pd.to_datetime(h["time"]))
    df = df[~df.index.duplicated()]
    df.attrs["elev"] = float(j.get("elevation", np.nan))
    bewaar(pad, df)
    time.sleep(ek.PAUSE_S)
    return df


def lees_obs(cache_noaa: Path, usaf, wban, jaren) -> pd.Series:
    """NOAA ISD-Lite air temperature per UTC hour (C)."""
    delen = []
    for j in jaren:
        p = cache_noaa / "isd-lite" / str(j) / f"{usaf}-{wban}-{j}.gz"
        if not p.exists() or p.read_bytes()[:2] != b"\x1f\x8b":
            continue
        tekst = gzip.decompress(p.read_bytes()).decode("ascii", "replace")
        d = pd.read_csv(io.StringIO(tekst), sep=r"\s+", header=None, usecols=range(5),
                        names=["j", "m", "d", "u", "t"])
        d = d[d.t != -9999]
        idx = pd.to_datetime(dict(year=d.j, month=d.m, day=d.d, hour=d.u))
        delen.append(pd.Series(d.t.to_numpy() / 10.0, index=idx))
    if not delen:
        return pd.Series(dtype=float)
    s = pd.concat(delen)
    return s[~s.index.duplicated()].sort_index()


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--suite", help="folder with era5_kustcorrectie.py")
    ap.add_argument("--beschikbaarheid", default="stations_resultaat",
                    help="output folder of stations_beschikbaarheid.py")
    ap.add_argument("--uit", default="era5_resultaat", help="output folder")
    ap.add_argument("--lijst", help="short list (default <uit>/stations_kort.csv)")
    ap.add_argument("--jaren", nargs=2, type=int, default=[2018, 2022], metavar=("VAN", "TOT"))
    ap.add_argument("--heel-jaar", action="store_true", help="whole years instead of the warm half")
    a = ap.parse_args()

    uit = Path(a.uit)
    uit.mkdir(parents=True, exist_ok=True)
    ek = laad_suite(a.suite, uit)
    bes = Path(a.beschikbaarheid)
    tabel = pd.read_csv(bes / "stations_beschikbaarheid.csv", dtype={"usaf": str, "wban": str})
    lijst = Path(a.lijst) if a.lijst else uit / "stations_kort.csv"
    if not lijst.exists():
        pd.DataFrame(dict(icao=GEKOZEN)).to_csv(lijst, index=False)
        print(f"Short list written with the chosen stations: {lijst}")
    kort = [s.strip().upper() for s in pd.read_csv(lijst, dtype=str).icao.dropna()]
    jaren = list(range(a.jaren[0], a.jaren[1] + 1))
    ruw = uit / "ruw"

    echte_haal_periode = ek.haal_periode
    klaar, open_ = [], []
    try:
        for icao in kort:
            rij = tabel[tabel.icao == icao]
            if rij.empty or pd.isna(rij.iloc[0].get("lat")):
                print(f"{icao}: not in stations_beschikbaarheid.csv (or no coordinates); skipped")
                continue
            r = rij.iloc[0]
            if r.status != "bruikbaar":
                print(f"{icao}: note, availability status is '{r.status}'")
            lat, lon = float(r.lat), float(r.lon)
            print(f"{icao} ({r.naam}) {lat:.3f}, {lon:.3f}")
            L = ek.land_cellen(lat, lon)                       # cached by the suite
            print(f"   {len(L['land'])} land cells within 30 km")
            delen = []
            for j in jaren:
                for d0, d1 in perioden(j, lat < 0, a.heel_jaar):
                    sleutel = f"{icao}_{d0}_{d1}"
                    p_site = ruw / f"site_{sleutel}.pkl"
                    p_land = ruw / f"land_{sleutel}.pkl"
                    # Fetch (or read from the cache) the land cells as the suite does.
                    # The day before and after are included by haal_periode itself.
                    if p_land.exists():
                        T_l, dd, elev = laad(p_land)
                    else:
                        T_l, dd, elev = echte_haal_periode(lat, lon, L["land"], d0, d1)
                        bewaar(p_land, (T_l, dd, elev))
                        time.sleep(ek.PAUSE_S)
                    a0 = (pd.Timestamp(d0) - pd.Timedelta(days=1)).strftime("%Y-%m-%d")
                    a1 = (pd.Timestamp(d1) + pd.Timedelta(days=1)).strftime("%Y-%m-%d")
                    site = haal_site(ek, lat, lon, a0, a1, p_site)
                    site = site.loc[d0:f"{d1} 23:00"]
                    df = pd.DataFrame({"T_air_rural": site.temperature_2m,
                                       "solar_radiation": site.shortwave_radiation,
                                       "cloud_cover": site.cloud_cover,
                                       "wind_10m": site.wind_speed_10m})
                    df.index = df.index.tz_localize("UTC")
                    # Let the suite compute the correction, with haal_periode served
                    # from what was just fetched, so no extra request is made.
                    ek.haal_periode = lambda *x, _c=(T_l, dd, elev): _c
                    corr, info = ek.corrigeer_dataframe(df, lat, lon)
                    ek.haal_periode = echte_haal_periode
                    if "not applied" in info.get("melding", ""):
                        print(f"   {d0}..{d1}: {info['melding']}")
                    reden = info.get("reden", pd.Series("niet toegepast", index=df.index))
                    deel = pd.DataFrame({"T_era5": df.T_air_rural.to_numpy(),
                                         "correctie": corr.to_numpy(),
                                         "reden": np.asarray(reden),
                                         "ghi": df.solar_radiation.to_numpy(),
                                         "bewolking": df.cloud_cover.to_numpy(),
                                         "wind10": df.wind_10m.to_numpy(),
                                         "windrichting": site.wind_direction_10m.to_numpy()},
                                        index=site.index)
                    deel["T_era5_gecorr"] = deel.T_era5 + deel.correctie
                    delen.append(deel)
                    print(f"   {d0}..{d1}: ok, {int((deel.reden == 'applied').sum())} hours corrected")
            uitk = pd.concat(delen)
            obs = lees_obs(bes / "noaa_cache", r.usaf, r.wban, jaren)
            uitk.insert(0, "T_obs", obs.reindex(uitk.index).to_numpy())
            uitk.index.name = "tijd_utc"
            uitk.to_csv(uit / f"era5_{icao}.csv", float_format="%.2f")
            print(f"   -> era5_{icao}.csv ({uitk.T_obs.notna().sum()} hours with an observation)")
            klaar.append(icao)
    except ek.ArchiefFout as e:
        ek.haal_periode = echte_haal_periode
        open_ = [s for s in kort if s not in klaar]
        print(f"\nStopped: {e}")
        print("Everything fetched so far is kept. Run the script again tomorrow; "
              "it continues where it stopped.")
    print(f"\nReady: {', '.join(klaar) or '-'}")
    if open_:
        print(f"Still to do: {', '.join(open_)}")


if __name__ == "__main__":
    main()
