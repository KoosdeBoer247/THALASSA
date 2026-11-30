"""Step 1c - homogeneity check of the selected stations (quality check, not
part of the frozen analysis; it flags, the author decides).

Three independent checks per station, over the study years:

  A  metadata   NOAA isd-history: other station IDs with the same ICAO code
                or within 2 km that were active in the study years (a new ID
                usually means a move or a new instrument), and stations
                whose record ends before the last study year.
  B  reporting  from the ISD-Lite observations already in the cache: hours
                with an observation per day and the share of values with
                tenths of a degree, per month. A sudden change means the
                reports came from another source (e.g. METAR in whole C
                instead of SYNOP in tenths), often with a move or a new
                instrument. Flag: share of tenths changes by >= 0.4, or
                hours per day halve or double, between two 6-month blocks.
  C  break test relative to ERA5 (needs step 2): monthly mean of (station
                daily maximum - ERA5 daily maximum, uncorrected), seasonal
                cycle removed; SNHT (Alexandersson) for one step change,
                critical value by Monte Carlo for the series length. Same
                for the daily minimum. ERA5 is the reference series: a
                constant coastal error does not give a step, a move or new
                instrument does. Flag: T above the 95 % critical value and
                a step of >= 0.5 C.

Use:  python 10_homogeniteit.py          (after step 1; part C after step 2)
      python 10_homogeniteit.py --zelftest
Output in <werk>/homogeniteit: homogeniteit.csv, homogeniteit_verslag.txt
and a figure per station with a flag in part C.
"""
from __future__ import annotations

import argparse
import math
import sys
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent))
from thalassa import noaa  # noqa: E402
from thalassa.config import CONFIG, werkmap  # noqa: E402

C = CONFIG
STAP_C = 0.5          # minimum step size for a flag in part C (C)
TIENDEN_SPRONG = 0.4  # change of the share of tenths for a flag in part B
STRAAL_KM = 2.0


# ------------------------------------------------------------------ helpers
def km(lat1, lon1, lat2, lon2):
    return 111.2 * np.hypot(lat2 - lat1, (lon2 - lon1) * np.cos(np.radians((lat1 + lat2) / 2)))


def snht(x: np.ndarray):
    """Standard normal homogeneity test (Alexandersson 1986) for one shift.
    Returns (T_max, index of the first value after the break)."""
    x = np.asarray(x, float)
    n = len(x)
    if n < 10 or np.nanstd(x) == 0:
        return 0.0, None
    z = (x - x.mean()) / x.std(ddof=1)
    c = np.cumsum(z)
    k = np.arange(1, n)
    z1 = c[:-1] / k
    z2 = (c[-1] - c[:-1]) / (n - k)
    t = k * z1 ** 2 + (n - k) * z2 ** 2
    i = int(np.argmax(t))
    return float(t[i]), i + 1


_KRIT: dict[int, float] = {}


def snht_kritiek(n: int, p=0.95, herhaal=2000) -> float:
    """95 % critical value of SNHT for series length n (Monte Carlo, white
    noise, fixed seed so the result is reproducible)."""
    if n not in _KRIT:
        rng = np.random.default_rng(12345 + n)
        _KRIT[n] = float(np.quantile([snht(rng.standard_normal(n))[0] for _ in range(herhaal)], p))
    return _KRIT[n]


def breuktest(maand: pd.Series):
    """SNHT on a monthly series (seasonal cycle removed). Returns dict."""
    m = maand.dropna()
    if len(m) < 24:
        return dict(n=len(m), T=np.nan, krit=np.nan, breuk=None, stap=np.nan, vlag=False)
    an = m - m.groupby(m.index.month).transform("mean")
    t, i = snht(an.to_numpy())
    krit = snht_kritiek(len(an))
    stap = float(an.iloc[i:].mean() - an.iloc[:i].mean()) if i else np.nan
    return dict(n=len(an), T=round(t, 1), krit=round(krit, 1), breuk=str(an.index[i].strftime("%Y-%m")) if i else None,
                stap=round(stap, 2), vlag=bool(t > krit and abs(stap) >= STAP_C))


# ------------------------------------------------------------------ part A
def deel_a(r, hist: pd.DataFrame | None, j0: int, j1: int) -> dict:
    if hist is None:
        return dict(a_opmerking="isd-history not in the cache", a_vlag=False)
    begin, eind = j0 * 10000 + 101, j1 * 10000 + 1231
    actief = hist[(hist.BEGIN <= eind) & (hist.END >= begin) & hist.LAT.notna()]
    zelf = (actief.USAF == r.usaf) & (actief.WBAN == r.wban)
    zelfde_icao = actief[(actief.ICAO.fillna("") == r.icao) & ~zelf]
    d = km(r.lat, r.lon, actief.LAT.to_numpy(float), actief.LON.to_numpy(float))
    dichtbij = actief[(d <= STRAAL_KM) & ~zelf & (actief.ICAO.fillna("") != r.icao)]
    eigen = hist[(hist.USAF == r.usaf) & (hist.WBAN == r.wban)]
    opm = []
    for _, h in pd.concat([zelfde_icao, dichtbij]).iterrows():
        opm.append(f"{h.USAF}-{h.WBAN} {str(h['STATION NAME']).strip()} {int(h.BEGIN)}-{int(h.END)} "
                   f"({km(r.lat, r.lon, h.LAT, h.LON):.1f} km, {h['ELEV(M)']} m)")
    if not eigen.empty and eigen.END.max() < eind:
        opm.append(f"record of this ID ends {int(eigen.END.max())}")
    return dict(a_opmerking="; ".join(opm), a_vlag=bool(opm))


# ------------------------------------------------------------------ part B
def deel_b(s: pd.Series) -> dict:
    """s: hourly observations (C) over the study years."""
    if s.empty:
        return dict(b_opmerking="no observations in the cache", b_vlag=False)
    tienden = (np.abs(np.round(s * 10) % 10) > 0).astype(float)
    m = pd.DataFrame({"tienden": tienden.groupby(s.index.to_period("M")).mean(),
                      "uren_per_dag": s.groupby(s.index.to_period("M")).size()
                      / s.index.to_period("M").unique().days_in_month.to_series(index=s.index.to_period("M").unique())})
    h = m.groupby(np.arange(len(m)) // 6).agg(lambda v: v.median())
    opm = []
    for i in range(1, len(h)):
        a, b = h.iloc[i - 1], h.iloc[i]
        tijd = str(m.index[min(i * 6, len(m) - 1)])
        if abs(b.tienden - a.tienden) >= TIENDEN_SPRONG:
            opm.append(f"share of tenths {a.tienden:.2f} -> {b.tienden:.2f} around {tijd}")
        if a.uren_per_dag > 0 and not 0.5 < b.uren_per_dag / a.uren_per_dag < 2.0:
            opm.append(f"hours per day {a.uren_per_dag:.0f} -> {b.uren_per_dag:.0f} around {tijd}")
    return dict(b_tienden=round(float(tienden.mean()), 2), b_uren_per_dag=round(float(m.uren_per_dag.median()), 1),
                b_opmerking="; ".join(opm), b_vlag=bool(opm))


# ------------------------------------------------------------------ part C
def deel_c(werk: Path, r, figmap: Path | None) -> dict:
    p = werk / "stations" / f"station_{r.icao}.csv.gz"
    if not p.exists():
        return dict(c_opmerking="no ERA5 yet (step 2)", c_vlag=False)
    x = pd.read_csv(p, parse_dates=["tijd_utc"], index_col="tijd_utc", usecols=["tijd_utc", "T_obs", "T_cel"])
    x = x[x.T_obs.notna() & x.T_cel.notna()]
    dag = (x.index + pd.to_timedelta(float(r.lon) / 15.0, unit="h")).floor("D")
    g = x.groupby(dag)
    dm = pd.DataFrame({"n": g.size(), "obs_max": g.T_obs.max(), "era_max": g.T_cel.max(),
                       "obs_min": g.T_obs.min(), "era_min": g.T_cel.min()})
    dm = dm[dm.n >= 20]
    uit, reeksen = {}, {}
    for naam in ("max", "min"):
        d = dm[f"obs_{naam}"] - dm[f"era_{naam}"]
        mnd = d.groupby(d.index.to_period("M")).agg(["mean", "size"])
        reeks = mnd["mean"].where(mnd["size"] >= 15)
        reeks.index = reeks.index.to_timestamp()
        reeksen[naam] = reeks
        b = breuktest(reeks)
        uit.update({f"c_{naam}_{k}": v for k, v in b.items()})
    vlag = bool(uit["c_max_vlag"] or uit["c_min_vlag"])
    uit["c_vlag"] = vlag
    uit["c_opmerking"] = "; ".join(f"daily {n}: step {uit[f'c_{n}_stap']:+.2f} C from {uit[f'c_{n}_breuk']} "
                                   f"(T {uit[f'c_{n}_T']} > {uit[f'c_{n}_krit']})"
                                   for n in ("max", "min") if uit[f"c_{n}_vlag"])
    if vlag and figmap is not None:
        teken(r, reeksen, uit, figmap / f"homogeniteit_{r.icao}.png")
    return uit


def teken(r, reeksen, uit, pad: Path):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    fig, ax = plt.subplots(2, 1, figsize=(11, 6.5), sharex=True)
    for a, naam in zip(ax, ("max", "min")):
        s = reeksen[naam]
        an = s - s.groupby(s.index.month).transform("mean")
        a.plot(an.index, an.values, "o-", ms=3, lw=1, color="#3b6ea5")
        a.axhline(0, color="grey", lw=0.6)
        if uit[f"c_{naam}_breuk"]:
            b = pd.Timestamp(uit[f"c_{naam}_breuk"])
            a.axvline(b, color="#c0392b" if uit[f"c_{naam}_vlag"] else "#999999", ls="--")
            for deel, kl in ((an[an.index < b], "#c0392b"), (an[an.index >= b], "#c0392b")):
                if len(deel):
                    a.hlines(deel.mean(), deel.index[0], deel.index[-1], color=kl, lw=2)
        a.set_ylabel(f"station - ERA5\ndaily {naam} (C)", fontsize=12)
        a.set_title(f"daily {naam}: T = {uit[f'c_{naam}_T']} (95 %: {uit[f'c_{naam}_krit']}), "
                    f"step {uit[f'c_{naam}_stap']:+.2f} C", fontsize=12)
    fig.suptitle(f"{r.icao} {r.naam} - monthly mean, seasonal cycle removed", fontsize=14)
    fig.tight_layout()
    fig.savefig(pad, dpi=110)
    plt.close(fig)


# ------------------------------------------------------------------ main
def controleer(werk: Path, lijst: Path, offline: bool = True):
    uit = werk / "homogeniteit"
    uit.mkdir(exist_ok=True)
    cache = werk / "noaa_cache"
    j0, j1 = C["jaren"]
    jaren = list(range(j0, j1 + 1))
    try:
        hist = noaa.stationslijst(cache, offline)
    except SystemExit:
        hist = None
    st = pd.read_csv(lijst, dtype={"usaf": str, "wban": str})
    rijen = []
    for _, r in st.iterrows():
        s = noaa.waarnemingen(r.usaf, r.wban, jaren, cache)
        rij = dict(icao=r.icao, naam=r.naam, zone=r.zone, type=r.type, rol=r.rol)
        rij.update(deel_a(r, hist, j0, j1))
        rij.update(deel_b(s))
        rij.update(deel_c(werk, r, uit))
        rij["vlaggen"] = "".join(k for k in "abc" if rij.get(f"{k}_vlag"))
        rijen.append(rij)
        print(f"   {r.icao:5} {rij['vlaggen'] or '-'}")
    df = pd.DataFrame(rijen)
    df.to_csv(uit / "homogeniteit.csv", index=False)

    regels = [f"THALASSA - homogeneity check, {len(df)} stations, {j0}-{j1}",
              "A = other station ID nearby / record ends early (isd-history)",
              "B = change in reporting (share of tenths, hours per day)",
              f"C = step in station - ERA5 (SNHT, 95 %, step >= {STAP_C} C)", ""]
    for _, r in df[df.vlaggen != ""].iterrows():
        regels.append(f"{r.icao} {r.naam} ({r.zone}, {r.type}, {r.rol}) - flags {r.vlaggen.upper()}")
        for k in "abc":
            if r.get(f"{k}_vlag"):
                regels.append(f"   {k.upper()}: {r[f'{k}_opmerking']}")
        regels.append("")
    zonder = df[df.vlaggen == ""].icao.tolist()
    regels.append(f"No flags ({len(zonder)}): " + ", ".join(zonder))
    nog = df[df.get("c_opmerking", pd.Series("", index=df.index)).astype(str).str.startswith("no ERA5")].icao.tolist()
    if nog:
        regels.append(f"Part C not yet possible (no ERA5, step 2) for {len(nog)} stations.")
    (uit / "homogeniteit_verslag.txt").write_text("\n".join(regels), encoding="utf-8")
    print("\n" + "\n".join(regels))
    print(f"\nOutput: {uit}")
    return df


def zelftest():
    """Synthetic check: a station with a 1.0 C step must be flagged, one
    without a step not; a switch from tenths to whole degrees must be seen."""
    rng = np.random.default_rng(1)
    idx = pd.date_range("2018-01-01", "2022-12-01", freq="MS")
    seizoen = 0.8 * np.sin(2 * np.pi * idx.month / 12)
    schoon = pd.Series(-0.6 + seizoen + rng.normal(0, 0.3, len(idx)), index=idx)
    stap = schoon.copy()
    stap[stap.index >= "2020-07-01"] += 1.0
    a, b = breuktest(schoon), breuktest(stap)
    uren = pd.date_range("2018-01-01", "2022-12-31 23:00", freq="h")
    t = pd.Series(15 + rng.normal(0, 3, len(uren)), index=uren).round(1)
    t[t.index >= "2021-08-12"] = t[t.index >= "2021-08-12"].round(0)
    c = deel_b(t)
    ok = (not a["vlag"]) and b["vlag"] and b["breuk"] in ("2020-06", "2020-07", "2020-08") and c["b_vlag"]
    print(f"without step: T {a['T']} (95 % {a['krit']}), flag {a['vlag']}")
    print(f"with 1.0 C step from 2020-07: T {b['T']}, break {b['breuk']}, step {b['stap']}, flag {b['vlag']}")
    print(f"tenths -> whole degrees from 2021-08: {c['b_opmerking']}")
    print("SELF-TEST " + ("PASSED" if ok else "FAILED"))
    return ok


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--werk")
    ap.add_argument("--lijst", help="station list (default <werk>/selectie/thalassa_stations.csv)")
    ap.add_argument("--online", action="store_true", help="download what is missing from NOAA")
    ap.add_argument("--zelftest", action="store_true")
    a = ap.parse_args()
    if a.zelftest:
        sys.exit(0 if zelftest() else 1)
    werk = werkmap(a.werk)
    lijst = Path(a.lijst) if a.lijst else werk / "selectie" / "thalassa_stations.csv"
    if not lijst.exists():
        sys.exit(f"station list not found: {lijst}")
    controleer(werk, lijst, offline=not a.online)


if __name__ == "__main__":
    main()
