#!/usr/bin/env python3
"""
11_indices.py - exploratory: how large is the ERA5 error in heat-stress
indices at the coast, and how much of it remains after the suite's
temperature correction? (ANALYSIS_PLAN.md section 6c; no decision about the
suite form rests on this script.)

Per station, every hour with a station observation of temperature, dew point
and wind (NOAA ISD-Lite):
  Tw      psychrometric wet-bulb temperature (solved exactly, pressure from
          the station height)
  WBGTs   WBGT in the shade, approximated as 0.7*Tw + 0.3*T
  UTCIs   UTCI in the shade (mean radiant temperature = air temperature,
          wind at 10 m, pythermalcomfort)
  MRT     mean radiant temperature in the sun, exactly as the Thermopoulos
          Data Engine computes it (suite/thermal_env.py, unchanged copy):
          globe temperature after Liljegren et al. (2008) from global
          radiation, sun elevation (pvlib), cloud, humidity and wind at 1.5 m
          (log profile from 10 m, z0 = 0.03 m, open terrain), then ISO 7726
  WBGTz   WBGT in the sun, the suite's formula 0.7*Tw + 0.2*Tglobe + 0.1*T
  UTCIz   UTCI in the sun (MRT above, wind at 10 m)
The radiation (global radiation and cloud) comes from ERA5 for the station
values as well: ISD-Lite has no radiation. The sun indices therefore show how
the errors in temperature, dew point and wind work out in the sun, through the
globe and MRT; the error in the ERA5 radiation itself is not measured here.
computed four times from ERA5 and once from the station:
  ruw     ERA5 temperature, ERA5 dew point, ERA5 wind           (raw ERA5)
  cor     suite-corrected temperature, ERA5 dew point, ERA5 wind (what the
          suite gives today when the index is computed from its output)
  cor_td  corrected temperature, STATION dew point, ERA5 wind   (what is left
          is the wind error)
  cor_v   corrected temperature, ERA5 dew point, STATION wind   (what is left
          is the dew-point error)
The ERA5 dew point is never set above the temperature it is paired with.

Days and seasons as in thalassa/maten.py (local solar day, seasons of
seizoen.py, a day counts with >= 20 hours that have all station values).
Per day the highest value of each index, for ERA5 and station separately.
Hot day = station daily maximum temperature at or above the station's own
90th percentile of its daily maxima in the study seasons.

Wind class (part B), at the hour of the station's daily maximum temperature on
hot days, from the suite's own table of km of land against the wind (F):
  sea  F <= 1 km,  land  F >= 10 km,  mixed in between.
Compared between the station wind direction (ISD-Lite) and the ERA5 wind
direction the correction uses. Calm hours (station speed 0) have no class.

The ERA5 dew point is fetched once per station and season (Open-Meteo,
era5_seamless, cell_selection=land, the same cell as the temperature) and
cached in <werk>/ruw_indices. At the daily limit the script stops fetching,
computes with the stations that are complete, and continues on the next run.

Output in <werk>/indices:
  indices_per_station.csv   station x index x variant: days, mean error and
                            MAE of the daily maximum, all days and hot days
  indices_per_zone.csv      the same averaged per zone and type
  dauwpunt_wind.csv         per station: dew-point and wind error (ERA5 -
                            station) at the hour of the station's maximum Tw
                            on hot days
  windklasse.csv            per station: agreement of the wind class, and the
                            cor error of Tw on hot days per station class
  verslag_11.txt            summary

Use:
  python 11_indices.py                 (fetch what is missing, then compute)
  python 11_indices.py --alleen-cache  (no network; compute with the cache)
  python 11_indices.py --zelftest      (check the formulas, no data needed)
"""
from __future__ import annotations

import argparse
import gzip
import io
import sys
import time
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent))
from thalassa import model, noaa, seizoen, werk as wk  # noqa: E402
from thalassa.config import CONFIG, laad_suite, werkmap  # noqa: E402

INDICES = ["Tw", "WBGTs", "UTCIs", "MRT", "WBGTz", "UTCIz"]
VARIANTEN = ["ruw", "cor", "cor_td", "cor_v"]
HEET_PERCENTIEL = 90
ZEE_KM, LAND_KM = 1.0, 10.0
MIN_UREN = 20
Z0_M = 0.03          # roughness length for the 10 m -> 1.5 m wind (suite choice 2: open terrain)


# ---------------------------------------------------------------- formulas
def e_sat(t):
    """Saturation vapour pressure over water (hPa), Magnus (WMO 2008)."""
    return 6.112 * np.exp(17.62 * t / (243.12 + t))


def druk(hoogte_m: float) -> float:
    """Standard-atmosphere pressure (hPa) at the station height."""
    h = 0.0 if not np.isfinite(hoogte_m) else float(hoogte_m)
    return 1013.25 * (1 - 2.25577e-5 * h) ** 5.25588


def rv(t, td):
    return np.clip(100 * e_sat(td) / e_sat(t), 0, 100)


def natte_bol(t, td, p=1013.25):
    """Psychrometric wet-bulb temperature (C): solves
    e_sat(Tw) - gamma*p*(T - Tw) = e(Td) by bisection (vectorised)."""
    t, td = np.asarray(t, float), np.asarray(td, float)
    ea = e_sat(np.minimum(td, t))
    gamma = 6.62e-4
    lo, hi = np.minimum(td, t) - 1.0, t.copy()
    for _ in range(50):
        mid = (lo + hi) / 2
        f = e_sat(mid) - gamma * p * (t - mid) - ea
        hi = np.where(f > 0, mid, hi)
        lo = np.where(f > 0, lo, mid)
    return (lo + hi) / 2


def wbgt_schaduw(t, tw):
    return 0.7 * tw + 0.3 * t


def utci_schaduw(t, td, v):
    from pythermalcomfort.models import utci
    t, td, v = (np.asarray(a, float) for a in (t, td, v))
    uit = np.full(t.shape, np.nan)
    ok = np.isfinite(t) & np.isfinite(td) & np.isfinite(v)
    if ok.any():
        r = utci(tdb=t[ok], tr=t[ok], v=np.clip(v[ok], 0.5, 17.0), rh=rv(t[ok], td[ok]),
                 limit_inputs=True)
        uit[ok] = np.asarray(r.utci, float)
    return uit


def laad_thermal_env(ek=None):
    """The suite's thermal_env.py: next to the correction module in use when
    it has one, otherwise the unchanged copy in suite/. Prints path and checksum."""
    import hashlib
    import importlib.util
    kandidaten = []
    if ek is not None and getattr(ek, "__file__", None):
        kandidaten.append(Path(ek.__file__).resolve().parent / "thermal_env.py")
    kandidaten.append(Path(__file__).resolve().parent / "suite" / "thermal_env.py")
    pad = next(p for p in kandidaten if p.exists())
    spec = importlib.util.spec_from_file_location("thalassa_thermal_env", pad)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    print(f"Suite thermal_env: {pad} (sha256 {hashlib.sha256(pad.read_bytes()).hexdigest()[:16]})")
    return mod


def zonnestand(index_utc, lat, lon):
    """Sun elevation in degrees (clipped at 0), via pvlib as in the suite."""
    import pvlib
    tijd = pd.DatetimeIndex(index_utc)
    tijd = tijd.tz_localize("UTC") if tijd.tz is None else tijd
    return pvlib.solarposition.get_solarposition(tijd, lat, lon)["elevation"].clip(lower=0).to_numpy()


def drie(t, td, v, p, zon=None, te=None):
    """Indices for one set of inputs. zon = dict(ghi, elev, cloud) arrays from
    ERA5; without zon or te only the shade indices."""
    t, td, v = (np.asarray(a, float) for a in (t, td, v))
    td = np.minimum(td, t)
    tw = natte_bol(t, td, p)
    uit = {"Tw": tw, "WBGTs": wbgt_schaduw(t, tw), "UTCIs": utci_schaduw(t, td, v)}
    if zon is not None and te is not None:
        rh = rv(t, td)
        v15 = te.wind_speed_at_height(v, 10.0, 1.5, z0=Z0_M)
        pa = np.full(t.shape, float(p))
        tg = te.calculate_globe_vectorized(t, zon["ghi"], v15, zon["elev"], pa, zon["cloud"], 1, rh=rh)
        mrt = te.calculate_mrt_vectorized(tg, t, v15, zon["ghi"], zon["elev"])
        uit["MRT"] = np.asarray(mrt, float)
        uit["WBGTz"] = 0.7 * tw + 0.2 * np.asarray(tg, float) + 0.1 * t
        uit["UTCIz"] = utci_zon(t, td, v, uit["MRT"])
    return uit


def utci_zon(t, td, v, mrt):
    from pythermalcomfort.models import utci
    uit = np.full(t.shape, np.nan)
    ok = np.isfinite(t) & np.isfinite(td) & np.isfinite(v) & np.isfinite(mrt)
    if ok.any():
        r = utci(tdb=t[ok], tr=mrt[ok], v=np.clip(v[ok], 0.5, 17.0), rh=rv(t[ok], td[ok]), limit_inputs=True)
        uit[ok] = np.asarray(r.utci, float)
    return uit


def klasse(F):
    F = np.asarray(F, float)
    return np.where(~np.isfinite(F), "", np.where(F <= ZEE_KM, "sea", np.where(F >= LAND_KM, "land", "mixed")))


# ---------------------------------------------------------------- station data
def lees_isd_volledig(data: bytes) -> pd.DataFrame:
    """Temperature, dew point (C), wind direction (deg), wind speed (m/s) per UTC hour."""
    tekst = gzip.decompress(data).decode("ascii", "replace")
    d = pd.read_csv(io.StringIO(tekst), sep=r"\s+", header=None, usecols=range(9),
                    names=["j", "m", "d", "u", "t", "td", "slp", "dd", "ff"])
    d = d.drop_duplicates(["j", "m", "d", "u"])
    idx = pd.to_datetime(dict(year=d.j, month=d.m, day=d.d, hour=d.u))
    uit = pd.DataFrame({"t": d.t.where(d.t != -9999) / 10.0, "td": d.td.where(d.td != -9999) / 10.0,
                        "dd": d.dd.where(d.dd != -9999).astype(float), "ff": d.ff.where(d.ff != -9999) / 10.0})
    uit.index = idx
    uit.loc[uit.ff == 0, "dd"] = np.nan          # calm: no direction
    return uit


def station_waarnemingen(usaf, wban, jaren, cache: Path) -> pd.DataFrame:
    delen = []
    for j in jaren:
        p = noaa.isd_lite_bestand(cache, usaf, wban, j)
        if p.exists() and p.read_bytes()[:2] == noaa.GZIP_MAGIC:
            delen.append(lees_isd_volledig(p.read_bytes()))
    if not delen:
        return pd.DataFrame(columns=["t", "td", "dd", "ff"])
    x = pd.concat(delen)
    return x[~x.index.duplicated()].sort_index()


def haal_dauwpunt(ek, rij, perioden, map_: Path, offline: bool):
    """ERA5 dew point (C) per UTC hour for all periods, or None when not complete."""
    delen = []
    for d0, d1 in perioden:
        p = map_ / rij.icao / f"{d0}_{d1}.csv"
        if not p.exists():
            if offline:
                return None
            a0 = (pd.Timestamp(d0) - pd.Timedelta(days=1)).strftime("%Y-%m-%d")
            a1 = (pd.Timestamp(d1) + pd.Timedelta(days=1)).strftime("%Y-%m-%d")
            j = ek._vraag(dict(latitude=f"{float(rij.lat)}", longitude=f"{float(rij.lon)}", start_date=a0,
                               end_date=a1, hourly="dew_point_2m", models="era5_seamless",
                               cell_selection="land", timezone="GMT"))[0]
            h = j["hourly"]
            s = pd.DataFrame({"td_era5": pd.to_numeric(pd.Series(h["dew_point_2m"]), errors="coerce").to_numpy()},
                             index=pd.to_datetime(h["time"]))
            s.index.name = "tijd_utc"
            p.parent.mkdir(parents=True, exist_ok=True)
            s[~s.index.duplicated()].to_csv(p, float_format="%.2f")
            time.sleep(ek.PAUSE_S)
        delen.append(pd.read_csv(p, parse_dates=["tijd_utc"], index_col="tijd_utc").td_era5)
    s = pd.concat(delen)
    return s[~s.index.duplicated()].sort_index()


# ---------------------------------------------------------------- per station
def analyseer(ek, st, obs: pd.DataFrame, td_era5: pd.Series, te=None):
    x = st.x
    corr = model.correctie(ek, st)
    h = pd.DataFrame({"T_cel": x.T_cel, "T_cor": x.T_cel + corr.reindex(x.index).fillna(0.0),
                      "v_era": x.wind10, "dd_era": x.windrichting, "ghi": x.ghi,
                      "wolk": x.bewolking}, index=x.index)
    h["td_era"] = td_era5.reindex(h.index)
    h = h.join(obs.rename(columns={"t": "T_obs", "td": "td_obs", "dd": "dd_obs", "ff": "v_obs"}), how="inner")
    h = h.dropna(subset=["T_cel", "T_obs", "td_obs", "v_obs", "td_era", "v_era"])
    lok = h.index + pd.to_timedelta(st.lon / 15.0, unit="h")
    soort = seizoen.soort(st.lat, st.info.get("koppen"))
    jaren = list(range(CONFIG["jaren"][0], CONFIG["jaren"][1] + 1))
    dagen = lok.floor("D")
    binnen = seizoen.in_seizoen(dagen, soort, jaren)
    h, dagen = h[binnen], dagen[binnen]
    if h.empty:
        return None
    h["dag"] = dagen
    p = druk(float(st.info.get("hoogte_m", np.nan)))

    zon = None
    if te is not None:
        zon = dict(ghi=h.ghi.fillna(0.0).clip(lower=0).to_numpy(),
                   elev=zonnestand(h.index, st.lat, st.lon),
                   cloud=h.wolk.fillna(h.wolk.mean() if h.wolk.notna().any() else 50.0).to_numpy())
    rek = {"obs": drie(h.T_obs, h.td_obs, h.v_obs, p, zon, te),
           "ruw": drie(h.T_cel, h.td_era, h.v_era, p, zon, te),
           "cor": drie(h.T_cor, h.td_era, h.v_era, p, zon, te),
           "cor_td": drie(h.T_cor, h.td_obs, h.v_era, p, zon, te),
           "cor_v": drie(h.T_cor, h.td_era, h.v_obs, p, zon, te)}
    indices = [i for i in INDICES if i in rek["obs"]]
    for var, d in rek.items():
        for i in indices:
            h[f"{i}_{var}"] = d[i]

    g = h.groupby("dag")
    n = g.size()
    goed = n[n >= MIN_UREN].index
    if len(goed) == 0:
        return None
    dmax = g.max(numeric_only=True).loc[goed]
    drempel = np.nanpercentile(dmax.T_obs, HEET_PERCENTIEL)
    heet = dmax.index[dmax.T_obs >= drempel]

    rijen = []
    for i in indices:
        for var in VARIANTEN:
            e = dmax[f"{i}_{var}"] - dmax[f"{i}_obs"]
            eh = e.loc[heet]
            rijen.append(dict(icao=st.icao, zone=st.zone, type=st.info.get("type", ""), index=i, variant=var,
                              dagen=int(e.notna().sum()), gem=float(e.mean()), mae=float(e.abs().mean()),
                              hete_dagen=int(eh.notna().sum()), gem_heet=float(eh.mean()),
                              mae_heet=float(eh.abs().mean())))

    # dew point and wind at the hour of the station's highest Tw on hot days
    hh = h[h.dag.isin(heet)]
    uur_tw = hh.groupby("dag")["Tw_obs"].idxmax().dropna()
    a = hh.loc[uur_tw]
    dw = dict(icao=st.icao, zone=st.zone, type=st.info.get("type", ""), hete_dagen=len(a),
              td_fout=float((np.minimum(a.td_era, a.T_cor) - a.td_obs).mean()),
              td_fout_mae=float((np.minimum(a.td_era, a.T_cor) - a.td_obs).abs().mean()),
              t_fout_ruw=float((a.T_cel - a.T_obs).mean()), t_fout_cor=float((a.T_cor - a.T_obs).mean()),
              v_fout=float((a.v_era - a.v_obs).mean()), v_obs=float(a.v_obs.mean()))

    # wind class at the hour of the station's maximum temperature on hot days
    uur_t = hh.groupby("dag")["T_obs"].idxmax().dropna()
    b = hh.loc[uur_t]
    tabel = model.geometrie(ek, st)["tabel"]
    def F_van(dd):
        dd = np.asarray(dd, float)
        i = np.nan_to_num(np.round(dd), nan=0).astype(int) % 360
        return np.where(np.isfinite(dd), tabel[i], np.nan)
    k_obs, k_era = klasse(F_van(b.dd_obs)), klasse(F_van(b.dd_era))
    beide = (k_obs != "") & (k_era != "")
    fout_tw = (b.Tw_cor - b.Tw_obs).to_numpy()
    wk_rij = dict(icao=st.icao, zone=st.zone, type=st.info.get("type", ""), hete_dagen=len(b),
                  met_klasse=int(beide.sum()),
                  overeenkomst=float((k_obs[beide] == k_era[beide]).mean()) if beide.any() else np.nan)
    for kl in ("sea", "mixed", "land"):
        m = k_obs == kl
        wk_rij[f"dagen_{kl}"] = int(m.sum())
        wk_rij[f"Tw_cor_fout_{kl}"] = float(np.nanmean(fout_tw[m])) if m.any() else np.nan
        wk_rij[f"era5_ook_{kl}"] = float((k_era[m & beide] == kl).mean()) if (m & beide).any() else np.nan
    return rijen, dw, wk_rij


# ---------------------------------------------------------------- self-test
def zelftest():
    fouten = []
    def check(naam, ok):
        print(f"   {'ok ' if ok else 'FOUT'} {naam}")
        if not ok:
            fouten.append(naam)
    # wet bulb: saturated air -> Tw = T; reference values (psychrometric, 1013 hPa)
    check("Tw = T at saturation", abs(natte_bol(np.array([30.0]), np.array([30.0]))[0] - 30.0) < 0.01)
    tw = natte_bol(np.array([30.0]), np.array([18.44]))[0]          # RH 50 %
    check(f"Tw(30 C, RH 50 %) = {tw:.2f}, expected 22.0-22.3", 21.9 < tw < 22.4)
    tw2 = natte_bol(np.array([35.0]), np.array([20.0]))[0]
    check(f"Tw lower at 2000 m: {tw2:.2f} > {natte_bol(np.array([35.0]), np.array([20.0]), druk(2000))[0]:.2f}",
          tw2 > natte_bol(np.array([35.0]), np.array([20.0]), druk(2000))[0])
    check("Td above T is clipped", abs(drie(np.array([25.0]), np.array([27.0]), np.array([2.0]), 1013.25)["Tw"][0]
                                        - 25.0) < 0.01)
    check("WBGTs = 0.7 Tw + 0.3 T", abs(wbgt_schaduw(30.0, 20.0) - 23.0) < 1e-9)
    u = utci_schaduw(np.array([25.0]), np.array([13.86]), np.array([1.0]))[0]   # RH ~ 50 %
    check(f"UTCI(25 C, RH 50 %, 1 m/s, shade) = {u:.1f}, expected ~24.5-25", 24.0 < u < 25.5)
    u_w = utci_schaduw(np.array([34.0, 34.0]), np.array([16.0, 16.0]), np.array([2.0, 4.0]))
    check(f"UTCI falls with wind at 34 C: {u_w[0]:.1f} > {u_w[1]:.1f}", u_w[0] > u_w[1])
    check("wind class", list(klasse([0.0, 5.0, 20.0, np.nan])) == ["sea", "mixed", "land", ""])
    # sun indices with the suite's own globe/MRT (strong sun, 30 C, RH ~50 %, 3 m/s)
    te = laad_thermal_env()
    one = lambda x: np.array([x], float)
    zon = dict(ghi=one(800.0), elev=one(60.0), cloud=one(10.0))
    d = drie(one(30.0), one(18.44), one(3.0), 1013.25, zon, te)
    tg = (d["WBGTz"][0] - 0.7 * d["Tw"][0] - 3.0) / 0.2
    check(f"sun: globe {tg:.1f} > air 30, MRT {d['MRT'][0]:.1f} > globe", tg > 30.0 and d["MRT"][0] > tg)
    check(f"sun: WBGTz {d['WBGTz'][0]:.1f} > WBGTs {d['WBGTs'][0]:.1f}, UTCIz {d['UTCIz'][0]:.1f} > "
          f"UTCIs {d['UTCIs'][0]:.1f}", d["WBGTz"][0] > d["WBGTs"][0] and d["UTCIz"][0] > d["UTCIs"][0])
    nacht = drie(one(25.0), one(15.0), one(2.0), 1013.25, dict(ghi=one(0.0), elev=one(0.0), cloud=one(50.0)), te)
    check(f"night: MRT {nacht['MRT'][0]:.1f} at or below air 25 + 3", nacht["MRT"][0] <= 28.0)
    el = zonnestand(pd.DatetimeIndex(["2021-06-21 12:00"]), 52.0, 0.0)[0]
    check(f"sun elevation at noon 21 June, 52 N: {el:.1f} (expected ~61.4)", 60.5 < el < 62.0)
    # ISD-Lite parser: calm hour loses its direction, missing values become NaN
    regels = ("2020 07 01 12   305   180 10132   270    45     0     0     0\n"
              "2020 07 01 13   310 -9999 10130     0     0     0     0     0\n")
    d = lees_isd_volledig(gzip.compress(regels.encode()))
    check("ISD-Lite: values and units", abs(d.t.iloc[0] - 30.5) < 1e-9 and abs(d.td.iloc[0] - 18.0) < 1e-9
          and abs(d.ff.iloc[0] - 4.5) < 1e-9 and d.dd.iloc[0] == 270)
    check("ISD-Lite: missing dew point and calm wind", np.isnan(d.td.iloc[1]) and np.isnan(d.dd.iloc[1]))
    print("SELF-TEST " + ("PASSED" if not fouten else f"FAILED ({len(fouten)})"))
    return not fouten


# ---------------------------------------------------------------- main
def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--suite")
    ap.add_argument("--werk")
    ap.add_argument("--stations")
    ap.add_argument("--alleen-cache", action="store_true", help="no network; use only cached ERA5 dew points")
    ap.add_argument("--zelftest", action="store_true")
    a = ap.parse_args()
    if a.zelftest:
        sys.exit(0 if zelftest() else 1)
    try:
        import pythermalcomfort  # noqa: F401
        import pvlib  # noqa: F401
    except ImportError:
        raise SystemExit("pythermalcomfort and pvlib are needed: pip install pythermalcomfort pvlib")
    werk = werkmap(a.werk)
    ek = laad_suite(a.suite, werk / "suite_cache")
    te = laad_thermal_env(ek)
    tab, sts = wk.stations(werk, a.stations)
    per_icao = {r.icao: r for r in tab.itertuples()}
    ruw, uit = werk / "ruw_indices", werk / "indices"
    uit.mkdir(exist_ok=True)
    jaren = list(range(CONFIG["jaren"][0], CONFIG["jaren"][1] + 1))
    offline = a.alleen_cache
    alle, dws, wks, zonder = [], [], [], []
    for st in sts:
        rij = per_icao[st.icao]
        soort = seizoen.soort(st.lat, st.info.get("koppen"))
        per = [p for j in jaren for p in seizoen.perioden(j, soort)]
        try:
            td = haal_dauwpunt(ek, rij, per, ruw, offline)
        except ek.ArchiefFout as e:
            print(f"\nStopped fetching: {e}\nComputing with the stations that are complete; run again tomorrow.")
            offline = True
            td = haal_dauwpunt(ek, rij, per, ruw, True)
        if td is None:
            zonder.append(st.icao)
            continue
        obs = station_waarnemingen(rij.usaf, rij.wban, seizoen.kalenderjaren(jaren, soort), werk / "noaa_cache")
        r = analyseer(ek, st, obs, td, te)
        if r is None:
            zonder.append(st.icao)
            continue
        rijen, dw, wkr = r
        alle += rijen
        dws.append(dw)
        wks.append(wkr)
        tw = next(x for x in rijen if x["index"] == "Tw" and x["variant"] == "cor")
        print(f"{st.icao:5} {st.zone:12} hot days {tw['hete_dagen']:3}  Tw error after T correction "
              f"{tw['gem_heet']:+.2f} C  dew point {dw['td_fout']:+.2f} C  wind {dw['v_fout']:+.2f} m/s")

    if not alle:
        raise SystemExit("No station complete yet (station files of step 2 and ERA5 dew points needed).")
    ps = pd.DataFrame(alle)
    ps.to_csv(uit / "indices_per_station.csv", index=False, float_format="%.3f")
    pz = (ps.groupby(["zone", "type", "index", "variant"])
          .agg(stations=("icao", "nunique"), hete_dagen=("hete_dagen", "sum"),
               gem_heet=("gem_heet", "mean"), mae_heet=("mae_heet", "mean"),
               gem=("gem", "mean"), mae=("mae", "mean")).reset_index())
    pz.to_csv(uit / "indices_per_zone.csv", index=False, float_format="%.3f")
    dw = pd.DataFrame(dws)
    dw.to_csv(uit / "dauwpunt_wind.csv", index=False, float_format="%.3f")
    wkt = pd.DataFrame(wks)
    wkt.to_csv(uit / "windklasse.csv", index=False, float_format="%.3f")

    regels = ["THALASSA 11_indices - exploratory (ANALYSIS_PLAN section 6c); no decision rests on this.",
              f"Stations computed: {ps.icao.nunique()}; not yet possible: {len(zonder)}"
              + (f" ({', '.join(zonder)})" if zonder else ""), "",
              "Mean error of the daily maximum on hot days (ERA5 - station, C), per zone:",
              "  ruw = raw ERA5; cor = suite-corrected T; cor_td = also station dew point (wind error left);",
              "  cor_v = also station wind (dew-point error left)",
              "  MRT, WBGTz, UTCIz in the sun: radiation from ERA5 on both sides (ISD-Lite has none)", ""]
    kop = pz[pz.type != "landinwaarts"]
    for i in [i for i in INDICES if i in set(ps["index"])]:
        regels.append(i)
        t = kop[kop["index"] == i].pivot_table(index="zone", columns="variant", values="gem_heet")
        regels.append(t.reindex(columns=VARIANTEN).round(2).to_string())
        regels.append("")
    regels.append("Dew-point and wind error at the hour of the station's highest Tw on hot days, per zone:")
    regels.append(dw.groupby("zone")[["td_fout", "td_fout_mae", "t_fout_cor", "v_fout"]].mean().round(2).to_string())
    regels.append("")
    regels.append("Wind class at the hour of the station maximum on hot days: share where ERA5 gives the same class:")
    regels.append(wkt.groupby("zone")[["overeenkomst", "era5_ook_sea", "era5_ook_land"]].mean().round(2).to_string())
    (uit / "verslag_11.txt").write_text("\n".join(regels) + "\n", encoding="utf-8")
    print("\n" + "\n".join(regels))
    print(f"\nOutput: {uit}")


if __name__ == "__main__":
    main()
