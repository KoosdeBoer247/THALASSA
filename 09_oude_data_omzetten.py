#!/usr/bin/env python3
"""
09_oude_data_omzetten.py - bring stations fetched earlier with era5_ophalen.py
(phase 4 and step 1) into THALASSA, so they need not be fetched again.

First run export_ruw.py on the old folder (it turns the cached pickle files
into CSV); then:
  python 09_oude_data_omzetten.py --export era5_resultaat/export --era5 era5_resultaat
  python 09_oude_data_omzetten.py --export era5_stap1/export --era5 era5_stap1
Writes station_<ICAO>.csv.gz and cellen_<ICAO>.csv into <werk>/stations.
The observations come from the era5_<ICAO>.csv files (column T_obs).
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent))
from thalassa.config import werkmap  # noqa: E402


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--export", required=True)
    ap.add_argument("--era5", required=True)
    ap.add_argument("--werk")
    a = ap.parse_args()
    exp, era5 = Path(a.export), Path(a.era5)
    uit = werkmap(a.werk) / "stations"
    uit.mkdir(exist_ok=True)
    cel = pd.read_csv(exp / "export_cellen.csv")
    alle = pd.read_csv(exp / "export_alle_cellen.csv") if (exp / "export_alle_cellen.csv").exists() else None
    for p in sorted(exp.glob("export_*.csv.gz")):
        icao = p.name[len("export_"):-len(".csv.gz")]
        x = pd.read_csv(p, parse_dates=["tijd_utc"], index_col="tijd_utc")
        o = pd.read_csv(era5 / f"era5_{icao}.csv", parse_dates=["tijd_utc"], index_col="tijd_utc")
        x.insert(0, "T_obs", o.T_obs.reindex(x.index).to_numpy())
        x.to_csv(uit / f"station_{icao}.csv.gz", float_format="%.2f")
        c = cel[cel.icao == icao][["lat", "lon", "hoogte_m", "hoogte_sitecel_m"]].copy()
        c["lat"], c["lon"] = c.lat.round(3), c.lon.round(3)
        if alle is not None:
            m = alle[["lat", "lon", "afstand_km", "D"]].copy()
            m["lat"], m["lon"] = m.lat.round(3), m.lon.round(3)
            c = c.merge(m.drop_duplicates(["lat", "lon"]), on=["lat", "lon"], how="left")
        c.to_csv(uit / f"cellen_{icao}.csv", index=False)
        print(f"{icao}: {len(x)} hours, {len(c)} land cells")
    print(f"Done: {uit.resolve()}")


if __name__ == "__main__":
    main()
