"""Shared helpers for the analysis steps: load the station list and the
stations that have been fetched."""
from __future__ import annotations

from pathlib import Path

import pandas as pd

from . import model
from .config import CONFIG


def uitgesloten() -> dict:
    """Stations dropped for homogeneity (ANALYSIS_PLAN section 6b): ICAO -> reason."""
    return {k: v for k, v in CONFIG.get("uitgesloten_homogeniteit", {}).items() if not k.startswith("_")}


def stations(werk: Path, lijst: str | None = None):
    """Station list and loaded stations. Stations dropped for homogeneity
    (thalassa_config.json, uitgesloten_homogeniteit) are left out of both."""
    tab = pd.read_csv(lijst or werk / "selectie" / "thalassa_stations.csv", dtype={"usaf": str, "wban": str})
    weg = uitgesloten()
    if weg:
        gevonden = sorted(set(tab.icao) & set(weg))
        if gevonden:
            print(f"Dropped for homogeneity (ANALYSIS_PLAN 6b): {', '.join(gevonden)}")
        tab = tab[~tab.icao.isin(weg)].reset_index(drop=True)
    uit = []
    for _, r in tab.iterrows():
        st = model.laad_station(werk / "stations", r)
        if st is not None:
            uit.append(st)
    return tab, uit


def rol(st) -> str:
    r = str(st.info.get("rol", "fit"))
    return r.split(" ")[0]
