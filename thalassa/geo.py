"""Geography: Koppen class, THALASSA zone, distance to sea and lake, lake
mask, cold-coast boxes and region blocks for the fit/test split."""
from __future__ import annotations

import json
import math
from contextlib import contextmanager
from pathlib import Path

import numpy as np

from .config import CONFIG, DATA

KOPPEN = {1: "Af", 2: "Am", 3: "Aw", 4: "BWh", 5: "BWk", 6: "BSh", 7: "BSk",
          8: "Csa", 9: "Csb", 10: "Csc", 11: "Cwa", 12: "Cwb", 13: "Cwc",
          14: "Cfa", 15: "Cfb", 16: "Cfc", 17: "Dsa", 18: "Dsb", 19: "Dsc",
          20: "Dsd", 21: "Dwa", 22: "Dwb", 23: "Dwc", 24: "Dwd", 25: "Dfa",
          26: "Dfb", 27: "Dfc", 28: "Dfd", 29: "ET", 30: "EF"}


# ----------------------------------------------------------------- Koppen
def koppen_lezer(pad: str):
    """Function (lat, lon) -> Koppen class from a Beck et al. (2023) GeoTIFF
    (global, -180..180, -90..90). Nearest land pixel within 3 pixels when the
    site pixel is water (0). Uses rasterio when present, otherwise Pillow."""
    try:
        import rasterio
        ds = rasterio.open(pad)

        def venster(lat, lon):
            r, c = ds.index(lon, lat)
            return ds.read(1, window=((r - 3, r + 4), (c - 3, c + 4)), boundless=True, fill_value=0)
    except ImportError:
        from PIL import Image
        Image.MAX_IMAGE_PIXELS = None
        arr = np.array(Image.open(pad))
        h, w = arr.shape[:2]

        def venster(lat, lon):
            r, c = int((90 - lat) / 180 * h), int((lon + 180) / 360 * w)
            rr = np.clip(np.arange(r - 3, r + 4), 0, h - 1)
            return arr[np.ix_(rr, np.arange(c - 3, c + 4) % w)]

    def klasse(lat, lon):
        v = np.asarray(venster(lat, lon))
        if v[3, 3] > 0:
            return KOPPEN.get(int(v[3, 3]))
        ii, jj = np.nonzero(v)
        if len(ii) == 0:
            return None
        k = np.argmin((ii - 3) ** 2 + (jj - 3) ** 2)
        return KOPPEN.get(int(v[ii[k], jj[k]]))
    return klasse


def zone_van(koppen: str | None, lat: float, lon: float, kust: bool) -> str | None:
    """THALASSA zone: a coastal station inside a cold-coast box is 'Koude
    kust'; otherwise the zone follows the Koppen class."""
    if kust:
        for naam, box in CONFIG["koude_kust_gebieden"].items():
            if naam.startswith("_"):
                continue
            a, b, c, d = box
            if a <= lat <= b and c <= lon <= d:
                return "Koude kust"
    return CONFIG["koppen_naar_zone"].get(koppen) if koppen else None


# ------------------------------------------------------------------ lakes
class Meren:
    """Natural Earth lakes (scalerank <= 5) as polygons, with a fast
    point-in-lake test (matplotlib Path, bounding-box prefilter)."""

    def __init__(self, pad: Path | None = None):
        from matplotlib.path import Path as MPath
        js = json.loads((pad or DATA / "meren_ne10m_r5.geojson").read_text(encoding="utf-8"))
        self.ringen = []          # (name, bbox, Path)
        for f in js["features"]:
            g = f["geometry"]
            polys = [g["coordinates"]] if g["type"] == "Polygon" else g["coordinates"]
            for poly in polys:
                buiten = np.asarray(poly[0], dtype=float)
                pad_ = MPath(buiten)
                gaten = [MPath(np.asarray(r, dtype=float)) for r in poly[1:]]
                bb = (buiten[:, 0].min(), buiten[:, 0].max(), buiten[:, 1].min(), buiten[:, 1].max())
                self.ringen.append((f["properties"].get("name"), bb, pad_, gaten))

    def in_meer(self, lat, lon) -> np.ndarray:
        la, lo = np.broadcast_arrays(np.asarray(lat, dtype=float), np.asarray(lon, dtype=float))
        vorm = la.shape
        pts = np.column_stack([lo.ravel(), la.ravel()])
        uit = np.zeros(len(pts), dtype=bool)
        if len(pts) == 0:
            return uit.reshape(vorm)
        x0, x1, y0, y1 = pts[:, 0].min(), pts[:, 0].max(), pts[:, 1].min(), pts[:, 1].max()
        for _, (a, b, c, d), p, gaten in self.ringen:
            if b < x0 or a > x1 or d < y0 or c > y1:
                continue
            sel = (pts[:, 0] >= a) & (pts[:, 0] <= b) & (pts[:, 1] >= c) & (pts[:, 1] <= d)
            if not sel.any():
                continue
            binnen = p.contains_points(pts[sel])
            for gat in gaten:
                binnen &= ~gat.contains_points(pts[sel])
            uit[np.flatnonzero(sel)[binnen]] = True
        return uit.reshape(vorm)

    def naam_bij(self, lat, lon, km=10.0):
        best = None
        for naam, (a, b, c, d), p, _ in self.ringen:
            m = km / 111.0
            if a - m <= lon <= b + m and c - m <= lat <= d + m:
                best = naam
        return best


class _GlobeMetMeren:
    """Stand-in for global_land_mask.globe in which lakes are water."""

    def __init__(self, globe, meren: Meren):
        self._g, self._m = globe, meren

    def is_land(self, lat, lon):
        land = np.asarray(self._g.is_land(lat, lon))
        if land.ndim == 0:
            return bool(land) and not bool(self._m.in_meer(lat, lon))
        return land & ~self._m.in_meer(lat, lon)

    def is_ocean(self, lat, lon):
        return ~np.asarray(self.is_land(lat, lon))


@contextmanager
def met_meren(ek, meren: Meren):
    """Within this block the suite's own geometry functions (landdeel,
    land_tegen_wind, land_tabel, eiland_info) see large lakes as water. The
    suite file is not changed; only the in-memory reference to the mask."""
    oud = ek._globe
    g = oud()
    ek._globe = lambda: _GlobeMetMeren(g, meren)
    try:
        yield
    finally:
        ek._globe = oud


# --------------------------------------------------------------- distances
def afstand_tot_water(globe, lat, lon, meren: Meren | None = None, straal_km=70.0, stap=0.01):
    """(km to the nearest sea pixel, km to the nearest lake pixel) on a local
    grid; inf when none within the radius."""
    dl = straal_km / 111.0
    dlo = dl / max(math.cos(math.radians(lat)), 0.05)
    la = np.arange(lat - dl, lat + dl + stap / 2, stap)
    la = la[(la >= -90.0) & (la <= 90.0)]  # stations near a pole: grid may not pass it
    lo = np.arange(lon - dlo, lon + dlo + stap / 2, stap / max(math.cos(math.radians(lat)), 0.05))
    LA, LO = np.meshgrid(la, lo, indexing="ij")
    LO = (LO + 180) % 360 - 180
    dlon = (LO - lon + 180) % 360 - 180     # also correct across the 180th meridian
    afst = np.hypot((LA - lat) * 111.0, dlon * 111.0 * math.cos(math.radians(lat)))
    zee = ~np.asarray(globe.is_land(LA, LO))
    d_zee = float(afst[zee].min()) if zee.any() else math.inf
    d_meer = math.inf
    if meren is not None:
        meer = meren.in_meer(LA, LO)
        if meer.any():
            d_meer = float(afst[meer].min())
    return d_zee, d_meer


def regioblok(lat: float, lon: float) -> str:
    g = CONFIG["regioblok_graden"]
    return f"{int(math.floor(lat / g))}_{int(math.floor(lon / g))}"
