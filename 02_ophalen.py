#!/usr/bin/env python3
"""
02_ophalen.py - fetch ERA5 (Open-Meteo, era5_seamless) for the THALASSA
stations, exactly as the Thermopoulos suite fetches it, and store everything
as plain CSV (no pickle files).

Per station and season (thalassa/seizoen.py: May-September in the north,
November-March in the south as one summer, the whole year in the tropics,
Koppen A): the site cell (cell_selection=land:
temperature, solar radiation, cloud cover, wind 10 m in m/s, wind direction)
and every land cell within 30 km (suite: land_cellen, haal_periode). Cached
per station and period; at the Open-Meteo daily limit the script stops
cleanly and continues where it stopped on the next run.

When all periods of a station are in, one file is written (with
station_<ICAO>.json listing the periods; a station file made for other
periods, e.g. by version 1.2 or earlier, is rebuilt from the cache, and only
the missing periods are fetched):
  <werk>/stations/station_<ICAO>.csv.gz  per UTC hour: T_obs (NOAA ISD-Lite),
      T_cel, ghi, bewolking, wind10, windrichting, T_land_<lat>_<lon> ...
  <werk>/stations/cellen_<ICAO>.csv      land cells: lat, lon, height,
      site-cell height, distance, damping D

Use:
  python 02_ophalen.py
  (station list: <werk>/selectie/thalassa_stations.csv, or --stations;
  --suite only to use another copy of the suite)
"""
from __future__ import annotations

import argparse
import json
import sys
import time
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent))
from thalassa import noaa, seizoen  # noqa: E402
from thalassa.config import CONFIG, laad_suite, werkmap  # noqa: E402

SITE_VARS = ["temperature_2m", "shortwave_radiation", "cloud_cover", "wind_speed_10m", "wind_direction_10m"]


def alle_perioden(jaren, soort):
    return [p for j in jaren for p in seizoen.perioden(j, soort)]


def haal_site(ek, lat, lon, d0, d1) -> pd.DataFrame:
    a0 = (pd.Timestamp(d0) - pd.Timedelta(days=1)).strftime("%Y-%m-%d")
    a1 = (pd.Timestamp(d1) + pd.Timedelta(days=1)).strftime("%Y-%m-%d")
    j = ek._vraag(dict(latitude=f"{lat}", longitude=f"{lon}", start_date=a0, end_date=a1,
                       hourly=",".join(SITE_VARS), models="era5_seamless", cell_selection="land",
                       timezone="GMT", wind_speed_unit="ms"))[0]
    h = j["hourly"]
    df = pd.DataFrame({v: pd.to_numeric(pd.Series(h[v]), errors="coerce").to_numpy() for v in SITE_VARS},
                      index=pd.to_datetime(h["time"]))
    df.index.name = "tijd_utc"
    return df[~df.index.duplicated()], float(j.get("elevation", np.nan))


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--suite")
    ap.add_argument("--werk")
    ap.add_argument("--stations", help="station list (default <werk>/selectie/thalassa_stations.csv)")
    a = ap.parse_args()
    werk = werkmap(a.werk)
    ek = laad_suite(a.suite, werk / "suite_cache")
    tab = pd.read_csv(a.stations or werk / "selectie" / "thalassa_stations.csv",
                      dtype={"usaf": str, "wban": str})
    ruw, uit = werk / "ruw", werk / "stations"
    uit.mkdir(exist_ok=True)
    jaren = list(range(CONFIG["jaren"][0], CONFIG["jaren"][1] + 1))
    klaar, open_ = [], []
    try:
        for _, s in tab.iterrows():
            doel = uit / f"station_{s.icao}.csv.gz"
            lat, lon = float(s.lat), float(s.lon)
            soort = seizoen.soort(lat, s.koppen)
            per = alle_perioden(jaren, soort)
            kenmerk = dict(soort=soort, perioden=[list(p) for p in per])
            p_kenmerk = uit / f"station_{s.icao}.json"
            if doel.exists() and p_kenmerk.exists() and json.loads(p_kenmerk.read_text(encoding="utf-8")) == kenmerk:
                klaar.append(s.icao)
                continue
            print(f"{s.icao} ({s.naam}) {lat:.3f}, {lon:.3f}  season: {soort}")
            L = ek.land_cellen(lat, lon)
            delen, hoogte_site = [], None
            for d0, d1 in per:
                m = ruw / s.icao / f"{d0}_{d1}"
                p_site, p_land, p_meta = m / "site.csv", m / "land.csv", m / "meta.json"
                if not p_meta.exists():
                    m.mkdir(parents=True, exist_ok=True)
                    T_l, dd, elev = ek.haal_periode(lat, lon, L["land"], d0, d1)
                    time.sleep(ek.PAUSE_S)
                    site, elev_site_cel = haal_site(ek, lat, lon, d0, d1)
                    time.sleep(ek.PAUSE_S)
                    site["windrichting_land"] = dd.reindex(site.index)
                    site.to_csv(p_site, float_format="%.2f")
                    land = pd.DataFrame({f"T_land_{c['lat']:.2f}_{c['lon']:.2f}": c["T"] for c in (T_l or [])})
                    land.index.name = "tijd_utc"
                    land.to_csv(p_land, float_format="%.2f")
                    p_meta.write_text(json.dumps(dict(
                        hoogte_sitecel_m=elev, hoogte_sitecel_eigen_m=elev_site_cel,
                        cellen=[dict(lat=c["lat"], lon=c["lon"], hoogte_m=c["elev"]) for c in (T_l or [])])),
                        encoding="utf-8")
                site = pd.read_csv(p_site, parse_dates=["tijd_utc"], index_col="tijd_utc")
                land = pd.read_csv(p_land, parse_dates=["tijd_utc"], index_col="tijd_utc")
                meta = json.loads(p_meta.read_text(encoding="utf-8"))
                hoogte_site = meta["hoogte_sitecel_m"]
                x = pd.DataFrame({"T_cel": site.temperature_2m, "ghi": site.shortwave_radiation,
                                  "bewolking": site.cloud_cover, "wind10": site.wind_speed_10m,
                                  # the suite takes the wind direction from its own request
                                  "windrichting": site.windrichting_land.fillna(site.wind_direction_10m)})
                x = x.join(land, how="left")
                delen.append(x)
                print(f"   {d0}..{d1}: ok")
            x = pd.concat(delen)
            x = x[~x.index.duplicated()].sort_index()
            kj = seizoen.kalenderjaren(jaren, soort)
            for j in kj:                       # e.g. November-December 2017 for the southern summer 2018
                if not noaa.isd_lite_bestand(werk / "noaa_cache", s.usaf, s.wban, j).exists():
                    noaa.haal_isd_lite(s.usaf, s.wban, j, werk / "noaa_cache", False)
            obs = noaa.waarnemingen(s.usaf, s.wban, kj, werk / "noaa_cache")
            x.insert(0, "T_obs", obs.reindex(x.index).to_numpy())
            x.to_csv(doel, float_format="%.2f")
            cel = pd.DataFrame(L["cellen"])
            cel = cel[cel.D < ek.S["land_D_max"]].rename(columns={"elev": "hoogte_m"})
            cel = cel[["lat", "lon", "afstand_km", "D", "hoogte_m"]]
            cel["hoogte_sitecel_m"] = hoogte_site
            cel.to_csv(uit / f"cellen_{s.icao}.csv", index=False)
            p_kenmerk.write_text(json.dumps(kenmerk), encoding="utf-8")
            print(f"   -> {doel.name} ({int(x.T_obs.notna().sum())} hours with an observation)")
            klaar.append(s.icao)
    except ek.ArchiefFout as e:
        print(f"\nStopped: {e}\nEverything fetched so far is kept. Run again tomorrow; it continues.")
    open_ = [i for i in tab.icao if i not in klaar]
    print(f"\nReady: {len(klaar)} stations. Still to do: {len(open_)}"
          + (f" ({', '.join(open_[:15])}{' ...' if len(open_) > 15 else ''})" if open_ else ""))


if __name__ == "__main__":
    main()
