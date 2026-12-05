#!/usr/bin/env python3
"""Check that the stations dropped for homogeneity (thalassa_config.json,
uitgesloten_homogeniteit; ANALYSIS_PLAN section 6b) are left out by
thalassa/werk.py, and that the list holds exactly the decided stations.

Use:  python tests/test_uitsluiten.py
"""
from __future__ import annotations

import sys
import tempfile
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from thalassa import werk  # noqa: E402

BESLOTEN = {"LIRF", "LCLK", "KDXR"}     # decided 5 December 2026


def main():
    fouten = []
    weg = werk.uitgesloten()
    if set(weg) != BESLOTEN:
        fouten.append(f"exclusion list {sorted(weg)} differs from the decision {sorted(BESLOTEN)}")
    tmp = Path(tempfile.mkdtemp(prefix="thalassa_uit_"))
    (tmp / "selectie").mkdir()
    (tmp / "stations").mkdir()
    pd.DataFrame({"icao": ["LIRF", "LIRA", "LCLK", "LCRA", "KDXR", "KHPN"], "usaf": ["1"] * 6, "wban": ["99999"] * 6,
                  "lat": [0.0] * 6, "lon": [0.0] * 6}).to_csv(tmp / "selectie" / "thalassa_stations.csv", index=False)
    tab, _ = werk.stations(tmp)
    if set(tab.icao) != {"LIRA", "LCRA", "KHPN"}:
        fouten.append(f"station list after exclusion: {sorted(tab.icao)}")
    print("EXCLUSION CHECK " + ("PASSED" if not fouten else "FAILED:\n  " + "\n  ".join(fouten)))
    sys.exit(1 if fouten else 0)


if __name__ == "__main__":
    main()
