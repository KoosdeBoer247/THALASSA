"""THALASSA settings, paths and the link to the Thermopoulos suite.

THALASSA - Temperature & Heat Accuracy at Lakes And Seashores: Station Assessment.
A research suite that tests how ERA5 (Open-Meteo, era5_seamless) represents
heat at coastal weather stations worldwide, and how the coastal correction of
the Thermopoulos suite should be shaped per climate zone.

THALASSA never changes the Thermopoulos suite. It imports its correction
module (era5_kustcorrectie.py) read-only, so the numbers are the suite's own.
"""
from __future__ import annotations

import json
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DATA = ROOT / "data"
SUITE = ROOT / "suite"                       # included copy of era5_kustcorrectie (see suite/BRON.md)
KOPPEN = DATA / "koppen_geiger_0p1.tif"      # Beck et al. (2023), 1991-2020, 0.1 degree
CONFIG = json.loads(Path(os.environ.get("THALASSA_CONFIG", ROOT / "thalassa_config.json")).read_text(encoding="utf-8"))


def werkmap(pad: str | None = None) -> Path:
    """Folder for everything THALASSA fetches and produces (default
    ./thalassa_werk, or the THALASSA_WERK environment variable)."""
    p = Path(pad or os.environ.get("THALASSA_WERK", "thalassa_werk"))
    p.mkdir(parents=True, exist_ok=True)
    return p


def laad_suite(pad: str | None = None, cache: Path | None = None):
    """Import era5_kustcorrectie from the Thermopoulos suite (read-only).
    Search order: argument, THERMOPOULOS_SUITE, the copy included in
    THALASSA (folder suite/, see suite/BRON.md)."""
    if cache is not None:
        os.environ.setdefault("ERA5_KUST_CACHE", str(cache))
    kandidaten = [pad, os.environ.get("THERMOPOULOS_SUITE"), str(SUITE)]
    for p in kandidaten:
        bestand = Path(p) / "era5_kustcorrectie.py" if p else None
        if bestand and bestand.exists():
            # load exactly this file, also when another era5_kustcorrectie was imported
            # earlier in the same Python session (e.g. Spyder with Thermopoulos open)
            import hashlib
            import importlib.util
            oud = sys.modules.get("era5_kustcorrectie")
            if oud is not None and Path(getattr(oud, "__file__", "")).resolve() == bestand.resolve():
                ek = oud
            else:
                spec = importlib.util.spec_from_file_location("era5_kustcorrectie", bestand)
                ek = importlib.util.module_from_spec(spec)
                sys.modules["era5_kustcorrectie"] = ek
                spec.loader.exec_module(ek)
            if ek._globe() is None:
                sys.exit("global-land-mask is not installed: pip install global-land-mask")
            sha = hashlib.sha256(bestand.read_bytes()).hexdigest()[:16]
            print(f"Suite correction: {bestand.resolve()} (sha256 {sha})")
            return ek
    sys.exit("era5_kustcorrectie.py (Thermopoulos suite) not found. Use --suite or set THERMOPOULOS_SUITE.")
