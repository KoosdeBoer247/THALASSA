"""Shared helpers for the analysis steps: load the station list and the
stations that have been fetched."""
from __future__ import annotations

from pathlib import Path

import pandas as pd

from . import model


def stations(werk: Path, lijst: str | None = None):
    tab = pd.read_csv(lijst or werk / "selectie" / "thalassa_stations.csv", dtype={"usaf": str, "wban": str})
    uit = []
    for _, r in tab.iterrows():
        st = model.laad_station(werk / "stations", r)
        if st is not None:
            uit.append(st)
    return tab, uit


def rol(st) -> str:
    r = str(st.info.get("rol", "fit"))
    return r.split(" ")[0]
