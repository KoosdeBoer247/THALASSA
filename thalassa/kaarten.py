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
