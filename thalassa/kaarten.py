"""World and regional maps of the THALASSA stations (large fonts)."""
from __future__ import annotations

from pathlib import Path

import numpy as np
import pandas as pd

LAND, WATER = "#e9e4d4", "#cfe2f0"
KLEUR_ZONE = {"Tropen": "#1b9e77", "Subtropen": "#d95f02", "Mediterraan": "#7570b3",
              "Droog": "#e6ab02", "Koude kust": "#1f78b4", "Gematigd": "#66a61e",
              "Meer": "#a6761d", "Arctisch": "#999999"}
VORM_ROL = {"fit": "o", "toets": "^", "controle": "s", "meer": "D"}
REGIOS = {
    "Europa": (-25, 45, 30, 72), "Middellandse_Zee_Midden-Oosten": (-10, 62, 10, 46),
    "Afrika": (-25, 55, -38, 20), "Azie_Oceanie": (60, 180, -48, 50),
    "Noord-Amerika": (-170, -50, 10, 72), "Zuid-Amerika": (-90, -30, -56, 15),
}


def _plt():
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    plt.rcParams.update({"font.size": 15})
    return plt


def achtergrond(ax, box, n=1200, meren=None):
    from matplotlib.colors import ListedColormap
    from global_land_mask import globe
    lon0, lon1, lat0, lat1 = box
    stap = max(lon1 - lon0, lat1 - lat0) / n
    lats = np.arange(lat1 - stap / 2, lat0, -stap)
    lons = np.arange(lon0 + stap / 2, lon1, stap)
    LA, LO = np.meshgrid(lats, lons, indexing="ij")
    m = globe.is_land(LA, LO)
    if meren is not None:
        m = m & ~meren.in_meer(LA, LO)
    ax.imshow(m, extent=(lon0, lon1, lat0, lat1), cmap=ListedColormap([WATER, LAND]),
              vmin=0, vmax=1, interpolation="nearest", origin="upper")
    ax.set_xlim(lon0, lon1)
    ax.set_ylim(lat0, lat1)


def _rol_basis(rol: str) -> str:
    return rol.split(" ")[0] if isinstance(rol, str) else "fit"


def punten(ax, df, labels=False, kleur_kolom="zone"):
    for _, r in df.iterrows():
        z = "Meer" if r.get("type") == "meer" else r[kleur_kolom]
        ax.plot(r.lon, r.lat, marker=VORM_ROL.get(_rol_basis(r.rol), "o"), ls="",
                color=KLEUR_ZONE.get(z, "#444"), mec="black", mew=0.7, markersize=11, zorder=3)
        if labels:
            ax.annotate(r.icao, (r.lon, r.lat), xytext=(6, 4), textcoords="offset points",
                        fontsize=12, weight="bold", zorder=4,
                        bbox=dict(boxstyle="round,pad=0.12", fc="white", ec="none", alpha=0.7))


def legenda(ax, zones, buiten=False):
    from matplotlib.lines import Line2D
    h = [Line2D([], [], marker="o", ls="", color=KLEUR_ZONE[z], mec="black", markersize=11, label=z)
         for z in zones if z in KLEUR_ZONE]
    h += [Line2D([], [], marker=v, ls="", color="white", mec="black", markersize=11, label=r)
          for r, v in VORM_ROL.items()]
    if buiten:      # beside the map, so no station is hidden behind it
        ax.legend(handles=h, loc="upper left", bbox_to_anchor=(1.01, 1.0), fontsize=12, framealpha=0.92)
    else:
        ax.legend(handles=h, loc="lower left", fontsize=12, framealpha=0.92, ncol=2)


def wereldkaart(df: pd.DataFrame, pad: Path, titel: str, meren=None):
    plt = _plt()
    fig, ax = plt.subplots(figsize=(22, 11.5))
    achtergrond(ax, (-180, 180, -58, 80), n=1800, meren=meren)
    punten(ax, df)
    zones = sorted(set(df.zone.dropna())) + (["Meer"] if (df.get("type") == "meer").any() else [])
    legenda(ax, zones)
    ax.set_title(titel, fontsize=20)
    ax.set_xlabel("lengtegraad / longitude")
    ax.set_ylabel("breedtegraad / latitude")
    fig.tight_layout()
    fig.savefig(pad, dpi=110)
    plt.close(fig)


def regiokaarten(df: pd.DataFrame, map_: Path, meren=None):
    plt = _plt()
    uit = []
    for naam, box in REGIOS.items():
        a, b, c, d = box
        sel = df[(df.lon >= a) & (df.lon <= b) & (df.lat >= c) & (df.lat <= d)]
        if sel.empty:
            continue
        fig, ax = plt.subplots(figsize=(16, 12))
        achtergrond(ax, box, meren=meren)
        punten(ax, sel, labels=True)
        zones = sorted(set(sel[sel.get("type") != "meer"].zone.dropna()))
        legenda(ax, zones + (["Meer"] if (sel.get("type") == "meer").any() else []), buiten=True)
        ax.set_title(naam.replace("_", " "), fontsize=20)
        fig.tight_layout()
        p = map_ / f"kaart_{naam}.png"
        fig.savefig(p, dpi=100)
        plt.close(fig)
        uit.append(p)
    return uit


def resultaatkaart(df: pd.DataFrame, kolom: str, pad: Path, titel: str, eenheid="°C"):
    """Stations coloured by a result (e.g. change in daily-maximum error)."""
    plt = _plt()
    fig, ax = plt.subplots(figsize=(22, 11.5))
    achtergrond(ax, (-180, 180, -58, 80), n=1800)
    v = df[kolom].astype(float)
    lim = max(0.5, float(np.nanpercentile(np.abs(v), 95)))
    sc = ax.scatter(df.lon, df.lat, c=v, cmap="RdBu_r", vmin=-lim, vmax=lim, s=130,
                    edgecolors="black", linewidths=0.7, zorder=3)
    cb = fig.colorbar(sc, ax=ax, shrink=0.7)
    cb.set_label(eenheid)
    ax.set_title(titel, fontsize=20)
    fig.tight_layout()
    fig.savefig(pad, dpi=110)
    plt.close(fig)


# Köppen-Geiger colours as in the legend of Beck et al. (2018, 2023), classes 1-30
KOPPEN_RGB = [(0, 0, 255), (0, 120, 255), (70, 170, 250), (255, 0, 0), (255, 150, 150), (245, 165, 0),
              (255, 220, 100), (255, 255, 0), (200, 200, 0), (150, 150, 0), (150, 255, 150), (100, 200, 100),
              (50, 150, 50), (200, 255, 80), (100, 255, 80), (50, 200, 0), (255, 0, 255), (200, 0, 200),
              (150, 50, 150), (150, 100, 150), (170, 175, 255), (90, 120, 220), (75, 80, 180), (50, 0, 135),
              (0, 255, 255), (55, 200, 255), (0, 125, 125), (0, 70, 95), (178, 178, 178), (102, 102, 102)]


def koppen_raster(pad: Path, stap: int = 2):
    """Köppen classes (0 = water, 1-30) of the Beck et al. GeoTIFF, every
    `stap`-th pixel (0.1° map -> 0.2° with stap=2), rows from 90 N to 90 S."""
    try:
        import rasterio
        with rasterio.open(pad) as ds:
            arr = ds.read(1)
    except ImportError:
        from PIL import Image
        Image.MAX_IMAGE_PIXELS = None
        arr = np.array(Image.open(pad))
    return np.asarray(arr)[::stap, ::stap]


def koppenkaart(df: pd.DataFrame, pad: Path, koppen_tif: Path, titel: str, uitgesloten=None, taal="nl"):
    """World map of the Köppen-Geiger classes (Beck et al. 2023, 1991-2020)
    with the analysed stations on top: shape = role, white = analysed,
    red cross = dropped for homogeneity."""
    from matplotlib.colors import ListedColormap, BoundaryNorm
    from matplotlib.lines import Line2D
    from matplotlib.patches import Patch
    from .geo import KOPPEN
    plt = _plt()
    arr = koppen_raster(koppen_tif)
    kleuren = [WATER] + ["#%02x%02x%02x" % c for c in KOPPEN_RGB]
    cmap = ListedColormap(kleuren)
    norm = BoundaryNorm(np.arange(-0.5, 31.5, 1), cmap.N)
    fig = plt.figure(figsize=(24, 12.5))
    ax = fig.add_axes([0.04, 0.08, 0.74, 0.84])
    ax.imshow(arr, extent=(-180, 180, -90, 90), cmap=cmap, norm=norm, interpolation="nearest", origin="upper")
    ax.set_xlim(-180, 180)
    ax.set_ylim(-58, 80)
    weg = set(uitgesloten or [])
    for _, r in df.iterrows():
        if r.icao in weg:
            ax.plot(r.lon, r.lat, marker="X", ls="", color="#d62728", mec="black", mew=0.9, markersize=15, zorder=4)
        else:
            ax.plot(r.lon, r.lat, marker=VORM_ROL.get(_rol_basis(r.rol), "o"), ls="", color="white",
                    mec="black", mew=1.4, markersize=11, zorder=3)
    ax.set_title(titel, fontsize=20)
    ax.set_xlabel("lengtegraad" if taal == "nl" else "longitude")
    ax.set_ylabel("breedtegraad" if taal == "nl" else "latitude")
    namen_rol = ({"fit": "fit", "toets": "toets", "controle": "controle (landinwaarts)", "meer": "meer"} if taal == "nl"
                 else {"fit": "fit", "toets": "test", "controle": "inland control", "meer": "lake"})
    h = [Line2D([], [], marker=v, ls="", color="white", mec="black", mew=1.4, markersize=11, label=namen_rol[r])
         for r, v in VORM_ROL.items()]
    h.append(Line2D([], [], marker="X", ls="", color="#d62728", mec="black", markersize=14,
                    label="uitgesloten (homogeniteit)" if taal == "nl" else "dropped (homogeneity)"))
    ax.legend(handles=h, loc="lower left", fontsize=12, framealpha=0.92)
    lax = fig.add_axes([0.79, 0.08, 0.2, 0.84])
    lax.axis("off")
    patches = [Patch(facecolor=kleuren[i], edgecolor="#555", label=KOPPEN[i]) for i in range(1, 31)]
    lax.legend(handles=patches, loc="upper left", ncol=2, fontsize=12, frameon=False,
               title="Köppen-Geiger (Beck e.a. 2023)" if taal == "nl" else "Köppen-Geiger (Beck et al. 2023)",
               title_fontsize=13)
    fig.savefig(pad, dpi=100, bbox_inches="tight")
    plt.close(fig)
    return pad
