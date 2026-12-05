#!/usr/bin/env python3
"""
07_knmi.py - long-term comparison of ERA5 with KNMI stations (measurement
only; the Dutch correction in the suite does not change).

Questions (fixed in ANALYSIS_PLAN.md):
 1. Spread: how much of the day-to-day spread of the daily maximum does ERA5
    have at the Dutch coast and inland (May-September, 1951-2025)?
 2. Behaviour of the error: does the ERA5 error at the hot end shift along
    with the warming (behaviour A: trends right, ratios too large) or does it
    grow with the heat (behaviour B: trends too weak by the spread factor)?
    Test: the trend of (P95 of ERA5 - P95 of the station) per summer. Under A
    it is 0; under B it is (k - 1) x the trend of the station's P95.
 3. GEV quantile mapping for Klimatos: fit GEVs on 1951-1990, correct the
    ERA5 annual maxima of 1991-2025 two ways (standard mapping; trend-
    preserving mapping, QDM) and compare with the station's own 1991-2025
    annual maxima, 20-year return level and trend.

Data: KNMI daily data (etmgeg_<STN>.zip/.txt; downloaded automatically when
possible, otherwise put them in <werk>/knmi), ERA5 daily maximum from
Open-Meteo (era5_seamless, cell_selection=land, as Klimatos uses it), per UTC day
like the KNMI daily maximum (0-24 UT).

Use:  python 07_knmi.py --suite C:/pad/thermopoulos
Output: <werk>/resultaten/knmi_per_station.csv, knmi_txx_<STN>.png, verslag_07.txt
"""
from __future__ import annotations

import argparse
import io
import re
import sys
import zipfile
from pathlib import Path

import numpy as np
import pandas as pd
from scipy import stats

sys.path.insert(0, str(Path(__file__).resolve().parent))
from thalassa import noaa  # noqa: E402
from thalassa.config import laad_suite, werkmap  # noqa: E402

STATIONS = {235: "De Kooy", 310: "Vlissingen", 330: "Hoek van Holland", 225: "IJmuiden",
            240: "Schiphol", 260: "De Bilt"}
KNMI_URL = "https://cdn.knmi.nl/knmi/map/page/klimatologie/gegevens/daggegevens/etmgeg_{stn}.zip"
MAANDEN = [5, 6, 7, 8, 9]
J0, J1, SPLIT = 1951, 2025, 1990
MIN_ZOMERS = 15            # summers needed in each period (1951-1990 and 1991-2025); version 1.9
HOMOGEEN = {235, 260, 310}  # KNMI homogenised temperature series among these stations (De Kooy, De Bilt, Vlissingen)
# Station coordinates (lat, lon). The KNMI etmgeg files carry no coordinates (checked 5 December 2026), so they
# come from NOAA isd-history (USAF 06xxx0, WBAN 99999), the same station list THALASSA uses elsewhere.
KNMI_COORD = {235: (52.923, 4.781), 310: (51.450, 3.600), 330: (51.983, 4.100), 225: (52.467, 4.567),
              240: (52.309, 4.764), 260: (52.100, 5.183)}


def lees_knmi(tekst: str):
    """(daily maximum Series in C, lat, lon) from a KNMI etmgeg file."""
    lat = lon = None
    for r in tekst.splitlines()[:80]:
        m = re.match(r"^\s*#?\s*(\d{3}):?\s+([\d.]+)\s+([\d.]+)\s+([-\d.]+)\s+(.*)$", r)
        if m:
            lon, lat = float(m.group(2)), float(m.group(3))
            break
    regels = tekst.splitlines()
    kop = next(i for i, r in enumerate(regels) if "YYYYMMDD" in r and "," in r and "STN" in r)
    kolommen = [c.strip().lstrip("#").strip() for c in regels[kop].split(",")]
    df = pd.read_csv(io.StringIO("\n".join(regels[kop + 1:])), header=None, names=kolommen,
                     skipinitialspace=True, na_values=["", " "], comment="#")
    df = df[pd.to_numeric(df.YYYYMMDD, errors="coerce").notna()]
    t = pd.to_datetime(df.YYYYMMDD.astype(int).astype(str), format="%Y%m%d")
    tx = pd.to_numeric(df.TX, errors="coerce").to_numpy() / 10.0
    return pd.Series(tx, index=t).dropna(), lat, lon


def plaats(stn: int, lat=None, lon=None):
    """Station coordinates: from NOAA isd-history (KNMI_COORD). A coordinate line
    in the KNMI file, should one ever appear again, is only reported, not used."""
    if stn not in KNMI_COORD:
        raise ValueError(f"No coordinates for KNMI station {stn}")
    la, lo = KNMI_COORD[stn]
    if lat is not None and lon is not None and (abs(lat - la) > 0.02 or abs(lon - lo) > 0.02):
        print(f"   {stn}: KNMI file gives {lat}, {lon}; isd-history {la}, {lo} is used")
    return la, lo


def knmi_bestand(werk: Path, stn: int) -> str:
    map_ = werk / "knmi"
    map_.mkdir(exist_ok=True)
    for p in (map_ / f"etmgeg_{stn}.txt", map_ / f"etmgeg_{stn}.zip"):
        if p.exists():
            break
    else:
        data = noaa.haal(KNMI_URL.format(stn=stn), map_ / f"etmgeg_{stn}.zip", offline=False)
        if data is None:
            raise FileNotFoundError(f"KNMI file for {stn} not found; put etmgeg_{stn}.zip in {map_}")
        p = map_ / f"etmgeg_{stn}.zip"
    if p.suffix == ".zip":
        with zipfile.ZipFile(p) as z:
            return z.read(z.namelist()[0]).decode("latin-1")
    return p.read_text(encoding="latin-1")


def era5_dagmax(ek, werk: Path, stn: int, lat: float, lon: float) -> pd.Series:
    # KNMI's TX is the maximum over the day 0-24 UT, so ERA5 is fetched per UTC day as well
    # (until version 1.3 per local day, Europe/Amsterdam; that cache file is not reused).
    # Since version 1.8.2 the coordinates are those of isd-history; caches from earlier runs are not reused.
    p = werk / "knmi" / f"era5_dagmax_{stn}_utc_isd.csv"
    if p.exists():
        s = pd.read_csv(p, parse_dates=["datum"], index_col="datum").iloc[:, 0]
        return s
    delen = []
    for a in range(J0, J1 + 1, 10):
        b = min(a + 9, J1)
        j = ek._vraag(dict(latitude=f"{lat}", longitude=f"{lon}", start_date=f"{a}-01-01", end_date=f"{b}-12-31",
                           daily="temperature_2m_max", models="era5_seamless", cell_selection="land",
                           timezone="GMT"))[0]
        d = j["daily"]
        delen.append(pd.Series(pd.to_numeric(pd.Series(d["temperature_2m_max"]), errors="coerce").to_numpy(),
                               index=pd.to_datetime(d["time"])))
    s = pd.concat(delen)
    s.index.name = "datum"
    s.rename("era5_tmax").to_csv(p)
    return s


def theil(j, v):
    ok = np.isfinite(v)
    r = stats.theilslopes(v[ok], j[ok], alpha=0.95)
    return r[0] * 10, r[2] * 10, r[3] * 10      # per decade, low, high


def spreiding(df):
    an = df[["obs", "era"]] - df.groupby(df.index.to_period("M"))[["obs", "era"]].transform("mean")
    return float(an.era.std() / an.obs.std())


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--suite")
    ap.add_argument("--werk")
    ap.add_argument("--stations", nargs="*", type=int, default=list(STATIONS))
    a = ap.parse_args()
    werk = werkmap(a.werk)
    ek = laad_suite(a.suite, werk / "suite_cache")
    res = werk / "resultaten"
    res.mkdir(exist_ok=True)
    rijen, regels = [], []
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    plt.rcParams.update({"font.size": 15})
    for stn in a.stations:
        try:
            obs, lat, lon = lees_knmi(knmi_bestand(werk, stn))
            lat, lon = plaats(stn, lat, lon)
            era = era5_dagmax(ek, werk, stn, lat, lon)
        except ek.ArchiefFout as e:
            print(f"Stopped at the Open-Meteo limit ({e}); run again tomorrow.")
            break
        except Exception as e:  # noqa: BLE001
            print(f"{stn}: skipped ({e})")
            continue
        df = pd.DataFrame({"obs": obs, "era": era}).dropna()
        df = df[(df.index.year >= J0) & (df.index.year <= J1) & df.index.month.isin(MAANDEN)]
        jaar = df.groupby(df.index.year)
        txx = jaar.max()
        p95 = jaar.quantile(0.95)
        jr = txx.index.to_numpy(float)
        k_tot = spreiding(df)
        k_vroeg, k_laat = spreiding(df[df.index.year <= SPLIT]), spreiding(df[df.index.year > SPLIT])
        tr_obs = theil(jr, txx.obs.to_numpy())
        tr_era = theil(jr, txx.era.to_numpy())
        tr_dif = theil(jr, (txx.era - txx.obs).to_numpy())
        tr_p95 = theil(jr, p95.obs.to_numpy())
        e95 = theil(jr, (p95.era - p95.obs).to_numpy())
        verw_B = (k_tot - 1) * tr_p95[0]
        bevat0, bevatB = e95[1] <= 0 <= e95[2], e95[1] <= verw_B <= e95[2]
        gedrag = "A" if (bevat0 and not bevatB) else "B" if (bevatB and not bevat0) else "onbeslist"
        # GEV quantile mapping, split sample
        h, f = txx[txx.index <= SPLIT], txx[txx.index > SPLIT]
        go, ge, gf = stats.genextreme.fit(h.obs), stats.genextreme.fit(h.era), stats.genextreme.fit(f.era)
        tau_h = stats.genextreme.cdf(f.era, *ge)
        qm = stats.genextreme.ppf(np.clip(tau_h, 1e-6, 1 - 1e-6), *go)
        tau_f = stats.genextreme.cdf(f.era, *gf)
        qdm = stats.genextreme.ppf(np.clip(tau_f, 1e-6, 1 - 1e-6), *go) + \
            (f.era - stats.genextreme.ppf(np.clip(tau_f, 1e-6, 1 - 1e-6), *ge))
        jf = f.index.to_numpy(float)

        def oordeel(v):
            e = v - f.obs.to_numpy()
            rl = stats.genextreme.ppf(0.95, *stats.genextreme.fit(v))
            return float(np.mean(e)), float(np.mean(np.abs(e))), float(rl), theil(jf, np.asarray(v))[0]
        rl_obs = float(stats.genextreme.ppf(0.95, *stats.genextreme.fit(f.obs)))
        o_raw, o_qm, o_qdm = oordeel(f.era.to_numpy()), oordeel(np.asarray(qm)), oordeel(np.asarray(qdm))
        rij = dict(stn=stn, naam=STATIONS.get(stn, str(stn)), lat=lat, lon=lon, jaren=len(txx),
                   spreiding=k_tot, spreiding_1951_1990=k_vroeg, spreiding_1991_2025=k_laat,
                   txx_fout_gem=float((txx.era - txx.obs).mean()),
                   trend_txx_obs=tr_obs[0], trend_txx_era5=tr_era[0],
                   trend_verschil=tr_dif[0], trend_verschil_lo=tr_dif[1], trend_verschil_hi=tr_dif[2],
                   trend_fout_p95=e95[0], trend_fout_p95_lo=e95[1], trend_fout_p95_hi=e95[2],
                   trend_fout_p95_verwacht_B=verw_B, gedrag=gedrag, trend_obs_1991_2025=theil(jf, f.obs.to_numpy())[0],
                   rl20_obs_1991_2025=rl_obs)
        for naam, o in (("ruw", o_raw), ("qm", o_qm), ("qdm", o_qdm)):
            rij.update({f"{naam}_fout_gem": o[0], f"{naam}_mae": o[1], f"{naam}_rl20": o[2], f"{naam}_trend": o[3]})
        n_h, n_f = int(len(h)), int(len(f))
        voldoende = n_h >= MIN_ZOMERS and n_f >= MIN_ZOMERS
        rij.update(zomers_1951_1990=n_h, zomers_1991_2025=n_f, voldoende_data=voldoende,
                   gehomogeniseerd=stn in HOMOGEEN, trend_bruikbaar=voldoende and stn in HOMOGEEN,
                   eerste_zomer=int(txx.index.min()), laatste_zomer=int(txx.index.max()))
        if not voldoende:
            rij["gedrag"] = "onvoldoende data"
        rijen.append(rij)
        fig, ax = plt.subplots(figsize=(14, 7))
        ax.plot(txx.index, txx.obs, "k-", lw=2, label=f"KNMI {STATIONS.get(stn, stn)}")
        ax.plot(txx.index, txx.era, color="#1f78b4", lw=1.5, label="ERA5 (ongecorrigeerd)")
        ax.plot(f.index, qm, color="#d95f02", lw=1.5, ls="--", label="ERA5 + GEV-mapping (fit 1951-1990)")
        ax.axvline(SPLIT + 0.5, color="#888", ls=":")
        ax.set_ylabel("TXx (\u00b0C), mei-september")
        ax.legend(loc="upper left", fontsize=13)
        ax.set_title(f"Hoogste dagmaximum per zomer \u2013 {STATIONS.get(stn, stn)}")
        fig.tight_layout()
        fig.savefig(res / f"knmi_txx_{stn}.png", dpi=110)
        plt.close(fig)
        if not voldoende:
            regels.append(f"{stn} {STATIONS.get(stn, '')}: NOT USED - too few summers with a daily maximum "
                          f"({n_h} in 1951-1990, {n_f} in 1991-2025; at least {MIN_ZOMERS} each needed; "
                          f"data {int(txx.index.min())}-{int(txx.index.max())})")
            continue
        noot = "" if stn in HOMOGEEN else " (series not homogenised: trend only indicative)"
        regels.append(f"{stn} {STATIONS.get(stn, '')}: {n_h}+{n_f} summers, spread {k_tot:.2f}, TXx trend station "
                      f"{tr_obs[0]:.2f} / ERA5 {tr_era[0]:.2f} C/decade{noot}, behaviour {gedrag}; 1991-2025 MAE raw "
                      f"{o_raw[1]:.2f}, QM {o_qm[1]:.2f}, QDM {o_qdm[1]:.2f}")
    if rijen:
        pd.DataFrame(rijen).round(3).to_csv(res / "knmi_per_station.csv", index=False)
    (res / "verslag_07.txt").write_text("\n".join(regels), encoding="utf-8")
    print("\n".join(regels))


if __name__ == "__main__":
    main()
