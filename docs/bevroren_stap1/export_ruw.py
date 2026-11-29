#!/usr/bin/env python3
"""
export_ruw.py - turn the cached ERA5 fetch of era5_ophalen.py (pickle files in
era5_resultaat/ruw) into plain CSV files, so they can be shared and analysed
elsewhere without opening pickle files. No requests, no changes to the suite.

Per station one file export_<ICAO>.csv.gz with per UTC hour:
  T_cel, ghi, bewolking, wind10, windrichting   site cell (as the suite uses it)
  T_land_<lat>_<lon>                            each land cell, raw (no lapse
                                                correction), C
and one file export_cellen.csv with per land cell: station, lat, lon, height,
site-cell height, distance (km) and damping D.

Use:
  python export_ruw.py --era5 era5_resultaat
Then send the folder era5_resultaat/export (about 1-3 MB per station).
"""
from __future__ import annotations

import argparse
import json
import pickle
from pathlib import Path

import pandas as pd


def laad(p: Path):
    with open(p, "rb") as f:
        return pickle.load(f)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--era5", default="era5_resultaat")
    a = ap.parse_args()
    era5 = Path(a.era5)
    ruw, uit = era5 / "ruw", era5 / "export"
    uit.mkdir(exist_ok=True)
    stations = sorted({p.stem.split("_")[1] for p in ruw.glob("land_*.pkl")})
    cellen = []
    for icao in stations:
        delen, hoogte_site = [], None
        for p_land in sorted(ruw.glob(f"land_{icao}_*.pkl")):
            sleutel = p_land.stem[len("land_"):]
            _, d0, d1 = sleutel.split("_")
            T_l, dd, hoogte_site = laad(p_land)
            site = laad(ruw / f"site_{sleutel}.pkl")
            df = pd.DataFrame({"T_cel": site.temperature_2m, "ghi": site.shortwave_radiation,
                               "bewolking": site.cloud_cover, "wind10": site.wind_speed_10m})
            df["windrichting"] = dd.reindex(df.index)
            for c in (T_l or []):
                df[f"T_land_{c['lat']:.2f}_{c['lon']:.2f}"] = c["T"].reindex(df.index)
                cellen.append(dict(icao=icao, lat=c["lat"], lon=c["lon"], hoogte_m=c["elev"],
                                   hoogte_sitecel_m=hoogte_site))
            # keep the day before and after: the suite uses whole UTC days
            delen.append(df)
        x = pd.concat(delen)
        x = x[~x.index.duplicated()].sort_index()
        x.index.name = "tijd_utc"
        x.to_csv(uit / f"export_{icao}.csv.gz", float_format="%.2f")
        print(f"{icao}: {len(x)} hours, {sum(c.startswith('T_land_') for c in x.columns)} land cells")
    # add distance and D from the suite cache (landcellen_*.json), if present
    cache = era5 / "suite_cache"
    meta = []
    for p in cache.glob("landcellen_*.json"):
        js = json.loads(p.read_text(encoding="utf-8"))
        for c in js["cellen"]:
            meta.append(dict(lat_site=js["lat"], lon_site=js["lon"], lat=round(c["lat"], 3),
                             lon=round(c["lon"], 3), afstand_km=round(c["afstand_km"], 2),
                             D=round(c["D"], 4), A=round(c["A"], 3), A_ref=round(js["A_ref"], 3)))
    pd.DataFrame(cellen).drop_duplicates().to_csv(uit / "export_cellen.csv", index=False)
    pd.DataFrame(meta).to_csv(uit / "export_alle_cellen.csv", index=False)
    print(f"Done: {uit.resolve()}")


if __name__ == "__main__":
    main()
