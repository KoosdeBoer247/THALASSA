"""THALASSA reckoning core: the Thermopoulos coastal correction rebuilt from
the suite's own building blocks (f_land, w_van_F, ramp_gewicht, land_tabel,
eiland_info, settings S and parameters P), with switchable design choices.

With the default choices the result equals the suite's corrigeer_dataframe;
tests/test_thalassa.py checks that against the suite itself.

Design choices (see the design document "Ontwerp ERA5-kustcorrectie per
klimaatzone"):
  cellen   'alle' (suite) | 'hoogte100' (within 100 m, no lapse) |
           'hoogte300' (within 300 m, with lapse) | 'nabij15' (within 15 km)
  f_modus  'nl' (Dutch regression, suite) | 'uit' | number: the Dutch
           regression plus this offset in C (fitted per zone)
  c        island coefficient per 100 W/m2 (suite: 0.6785)
  nacht    'suite' | 'kust_uit' (D1: no correction at night at the coast;
           'coast' as THALASSA defines it: sea within 10 km, station type
           kust or eiland, or the suite's own coast flag; version 1.9.1)
           | 'overal_uit' (version 1.13: no correction at night anywhere,
           coast, inland and lakes; used outside the zones in
           nachtterm_zones, see ANALYSIS_PLAN 5b point 8)
  drempel  'suite' (20-24 C ramp) | 'klimaat' (E1: 60th-80th percentile of
           the station's own daily land maximum) | 'hard' (24 C switch, the
           version before 27 November 2026)
  geen     True: no correction at all (K)
Hour of day (version 1.10, suite commit e9bcdf2): f_land and the day of the day
maximum and day mean use the hour of the Dutch fit at the same local time,
shift = round((lon - 5) / 15) whole hours (the suite's uur_verschuiving); 0 in
the Netherlands. Until version 1.9.2 the UTC hour was used everywhere.
  meren    True: geometry with large lakes as water
"""
from __future__ import annotations

from dataclasses import dataclass, field, asdict, replace
from pathlib import Path

import numpy as np
import pandas as pd

from . import geo


@dataclass
class Keuze:
    cellen: str = "alle"
    f_modus: object = "nl"
    c: float | None = None
    nacht: str = "suite"
    drempel: str = "suite"
    geen: bool = False
    meren: bool = False
    fase: str = "klok"              # version 1.16 (exploratory, ANALYSIS_PLAN 6d): 'klok' | 'zon'
    nacht_factor: float | None = None   # version 1.16: share of the correction kept at night (0..1)

    def label(self) -> str:
        if self.geen:
            return "geen correctie"
        d = asdict(self)
        std = asdict(Keuze())
        delen = [f"{k}={v}" for k, v in d.items() if v != std[k]]
        return "suite" if not delen else ", ".join(delen)


@dataclass
class Station:
    icao: str
    lat: float
    lon: float
    zone: str
    x: pd.DataFrame                 # hourly: T_obs, T_cel, ghi, ..., T_land_*
    cellen: pd.DataFrame            # land cells
    info: dict = field(default_factory=dict)
    _geo: dict = field(default_factory=dict)


def laad_station(map_: Path, rij) -> Station | None:
    p = map_ / f"station_{rij.icao}.csv.gz"
    if not p.exists():
        return None
    x = pd.read_csv(p, parse_dates=["tijd_utc"], index_col="tijd_utc")
    pc = map_ / f"cellen_{rij.icao}.csv"
    c = pd.read_csv(pc) if pc.exists() else pd.DataFrame(columns=["lat", "lon", "hoogte_m", "hoogte_sitecel_m"])
    c["kol"] = [f"T_land_{a:.2f}_{b:.2f}" for a, b in zip(c.lat, c.lon)]
    c = c[c.kol.isin(x.columns)]
    return Station(rij.icao, float(rij.lat), float(rij.lon), rij.zone, x, c, rij.to_dict())


def geometrie(ek, st: Station, meren_obj=None, met_meren=False) -> dict:
    sleutel = "meren" if met_meren else "kaart"
    if sleutel not in st._geo:
        def bereken():
            return dict(kust=ek.landdeel(st.lat, st.lon, ek.S["grid_deg"]) < ek.S["inland_land_fraction"],
                        eiland=ek.eiland_info(st.lat, st.lon), tabel=ek.land_tabel(st.lat, st.lon))
        if met_meren:
            with geo.met_meren(ek, meren_obj or geo.Meren()):
                st._geo[sleutel] = bereken()
        else:
            st._geo[sleutel] = bereken()
    return st._geo[sleutel]


def t_land(ek, st: Station, cellen: str):
    sel = st.cellen.copy()
    lapse = ek.S["lapse_C_per_m"]
    if cellen == "hoogte100":
        sel = sel[(sel.hoogte_m - sel.hoogte_sitecel_m).abs() <= 100]
        lapse = 0.0
    elif cellen == "hoogte300":
        sel = sel[(sel.hoogte_m - sel.hoogte_sitecel_m).abs() <= 300]
    elif cellen == "nabij15":
        sel = sel[[ek.km(st.lat, st.lon, a, b) <= 15 for a, b in zip(sel.lat, sel.lon)]]
    if sel.empty:
        return None
    r = [st.x[k] + lapse * (h - hs) for k, h, hs in zip(sel.kol, sel.hoogte_m, sel.hoogte_sitecel_m)]
    return pd.concat(r, axis=1).mean(axis=1)


def kust_thalassa(st: Station, g: dict) -> bool:
    """Coast for the night rule (version 1.9.1): THALASSA's own definition (sea within
    10 km; station type kust or eiland) or the suite's coast flag (land share of the
    cell). Before 1.9.1 only the suite's flag was used, so stations within 10 km of the
    sea in a mostly-land cell still got the night correction under 'kust_uit'."""
    typ = str(st.info.get("type", ""))
    d = st.info.get("dist_zee_km")
    try:
        dicht = d is not None and np.isfinite(float(d)) and float(d) <= 10.0
    except (TypeError, ValueError):
        dicht = False
    return bool(g["kust"]) or typ in ("kust", "eiland") or dicht


# ---- sun phase (version 1.16, exploratory; ANALYSIS_PLAN section 6d) ---------------------------------
NL_REF_LAT, NL_REF_LON = 52.1, 5.0          # reference of the Dutch f_land fit (inland stations)
NL_REF_MAANDEN = (5, 9)                      # fit months May-September (suite parameter file)


def _zon_dag(doy, lat):
    """Equation of time (h) and half day length (h) per day of year, NOAA approximation,
    sunrise/sunset at -0.833 degrees. Half day NaN where the sun does not rise or set."""
    g = 2 * np.pi / 365.0 * (np.asarray(doy, float) - 1)
    eot = 229.18 * (0.000075 + 0.001868 * np.cos(g) - 0.032077 * np.sin(g) - 0.014615 * np.cos(2 * g)
                    - 0.040849 * np.sin(2 * g)) / 60.0
    dec = (0.006918 - 0.399912 * np.cos(g) + 0.070257 * np.sin(g) - 0.006758 * np.cos(2 * g)
           + 0.000907 * np.sin(2 * g) - 0.002697 * np.cos(3 * g) + 0.00148 * np.sin(3 * g))
    phi = np.radians(lat)
    cosh = (np.sin(np.radians(-0.833)) - np.sin(phi) * np.sin(dec)) / (np.cos(phi) * np.cos(dec))
    half = np.where(np.abs(cosh) <= 1, np.degrees(np.arccos(np.clip(cosh, -1, 1))) / 15.0, np.nan)
    return eot, half


def _nl_half_dag():
    """Mean half day length (h) at the Dutch reference over the fit months."""
    doy = np.arange(1, 366)
    maand = (pd.Timestamp("2021-01-01") + pd.to_timedelta(doy - 1, unit="D")).month
    _, half = _zon_dag(doy, NL_REF_LAT)
    sel = (maand >= NL_REF_MAANDEN[0]) & (maand <= NL_REF_MAANDEN[1])
    return float(np.nanmean(half[sel]))


def zon_uur_nl(index_utc, lat, lon):
    """Dutch-equivalent UTC hour (float) for each UTC timestamp: the hour at which the Dutch reference
    (52.1 N, 5 E, mean day of May-September) has the same sun phase. By day the phase is the share of
    the day elapsed since sunrise, at night the share of the night elapsed since sunset. NaN where the
    sun does not rise or set (polar day or night)."""
    idx = pd.DatetimeIndex(index_utc)
    utc = idx.hour + idx.minute / 60.0
    eot, half = _zon_dag(idx.dayofyear, lat)
    tau = np.mod(utc + lon / 15.0 + eot, 24.0)           # local apparent solar time
    hn = _nl_half_dag()
    noon_nl = 12.0 - NL_REF_LON / 15.0                    # Dutch solar noon in UTC (mean)
    dag = np.abs(tau - 12.0) < half
    phi_d = (tau - (12.0 - half)) / (2 * half)
    phi_n = np.mod(tau - (12.0 + half), 24.0) / (24.0 - 2 * half)
    h = np.where(dag, noon_nl - hn + phi_d * 2 * hn, noon_nl + hn + phi_n * (24.0 - 2 * hn))
    return np.where(np.isfinite(half), np.mod(h, 24.0), np.nan)


def f_land_zon(ek, uur_f, helder, lw, tlev, e_land):
    """f_land at a fractional Dutch hour: linear interpolation between the coefficients of the two
    neighbouring hours."""
    h0 = np.floor(uur_f).astype(int) % 24
    h1 = (h0 + 1) % 24
    a = uur_f - np.floor(uur_f)
    return (1 - a) * ek.f_land(h0, helder, lw, tlev, e_land) + a * ek.f_land(h1, helder, lw, tlev, e_land)


def correctie(ek, st: Station, k: Keuze = Keuze(), meren_obj=None, delen=False):
    """Hourly correction (C) for station st with design choice k. With
    delen=True also returns a DataFrame with landterm, eilandterm, T_land,
    f_land, w, F_km and dag_gewicht."""
    x = st.x
    nul = pd.Series(0.0, index=x.index)
    if k.geen:
        return (nul, pd.DataFrame(index=x.index)) if delen else nul
    S, P = ek.S, ek.PARAMS
    g = geometrie(ek, st, meren_obj, k.meren)
    kust, eil, tabel = g["kust"], g["eiland"], g["tabel"]
    T_cel = x.T_cel
    TL = t_land(ek, st, k.cellen)
    if TL is None:
        if not eil["eiland"]:
            return (nul, pd.DataFrame(index=x.index)) if delen else nul
        TL = T_cel.copy()
    sv = ek.uur_verschuiving(st.lon)        # suite commit e9bcdf2 or later (suite/BRON.md)
    lokaal = x.index + pd.Timedelta(hours=sv)
    datum = lokaal.date
    dagmax = TL.groupby(datum).transform("max")
    if k.drempel == "hard":
        gd = (dagmax >= S["hot_day_T_land_max_C"]).astype(float).to_numpy()
        tlev = (dagmax - S["hot_day_T_land_max_C"]).clip(0, S["tlev_clip_C"]).to_numpy()
    elif k.drempel == "klimaat":
        dm = TL.groupby(datum).max()
        p60, p80 = np.nanpercentile(dm, 60), np.nanpercentile(dm, 80)
        gd = ((dagmax - p60) / max(p80 - p60, 0.1)).clip(0, 1).to_numpy()
        tlev = np.zeros(len(x))
    else:
        gd = ek.ramp_gewicht(dagmax).to_numpy()
        tlev = (dagmax - S["hot_day_T_land_max_C"]).clip(0.0, S["tlev_clip_C"]).to_numpy()
    e_land = (TL - TL.groupby(datum).transform("mean")).to_numpy()
    helder = (1 - x.bewolking / 100)
    helder = helder.fillna(helder.mean()).to_numpy()
    lw = np.log1p(x.wind10.fillna(x.wind10.mean())).to_numpy()
    zon = x.ghi.fillna(0).clip(lower=0).to_numpy()
    f = ek.f_land(lokaal.hour.to_numpy(), helder, lw, tlev, e_land)
    if k.fase == "zon":
        uz = zon_uur_nl(x.index, st.lat, st.lon)
        ok_z = np.isfinite(uz)
        if ok_z.any():
            fz = f_land_zon(ek, np.where(ok_z, uz, 0.0), helder, lw, tlev, e_land)
            f = np.where(ok_z, fz, f)                     # polar day/night: clock hour as before
    if k.f_modus == "uit":
        f = np.zeros(len(x))
    elif isinstance(k.f_modus, (int, float)) and not isinstance(k.f_modus, bool):
        f = f + float(k.f_modus)
    dag = zon > S["day_ghi_Wm2"]
    f = np.where(dag | (not kust), f, 0.0)
    dd = x.windrichting.to_numpy(dtype=float)
    i = np.nan_to_num(np.round(dd), nan=0.0).astype(int) % 360
    F = np.where(np.isfinite(dd), tabel[i], np.median(tabel))
    G = np.where(eil["eiland"] & (zon > S["island_min_ghi_Wm2"]),
                 zon / 100 * (1 - (eil.get("landdeel_cel") or 0.0)), 0.0)
    c = P["c_island_per_100Wm2"] if k.c is None else float(k.c)
    w = ek.w_van_F(F)
    land = gd * w * (TL.to_numpy() + f - T_cel.to_numpy())
    eilt = gd * c * G
    corr = land + eilt
    if k.nacht == "overal_uit" or (k.nacht == "kust_uit" and kust_thalassa(st, g)):
        corr = np.where(dag, corr, 0.0)
        land = np.where(dag, land, 0.0)
        eilt = np.where(dag, eilt, 0.0)
    if k.nacht_factor is not None:
        n = float(k.nacht_factor)
        corr = np.where(dag, corr, n * corr)
        land = np.where(dag, land, n * land)
        eilt = np.where(dag, eilt, n * eilt)
    ok = (gd > 0) & np.isfinite(corr)
    corr = np.where(ok, corr, 0.0)
    s = pd.Series(corr, index=x.index)
    if not delen:
        return s
    d = pd.DataFrame({"landterm": np.where(ok, land, 0.0), "eilandterm": np.where(ok, eilt, 0.0),
                      "T_land": TL.to_numpy(), "f_land": f, "w": w, "F_km": F, "dag_gewicht": gd},
                     index=x.index)
    return s, d
