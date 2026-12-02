"""Step 1c - homogeneity check of the selected stations (quality check, not
part of the frozen analysis; it flags, the author decides).

Four checks per station, over the seasons of the study years:

  A  metadata   NOAA isd-history: other station IDs with the same ICAO code
                or within 2 km that were active in the study years (a new ID
                usually means a move or a new instrument), and stations
                whose record ends before the last study year.
  B  reporting  from the ISD-Lite observations in the cache: hours with an
                observation per day and the share of values with tenths of a
                degree, per 6-month block. A sudden change means the reports
                came from another source (e.g. METAR in whole C instead of
                SYNOP in tenths). Flag: share of tenths changes by >= 0.4, or
                hours per day halve or double.
  C  break test relative to ERA5 (needs step 2): monthly mean of station -
                ERA5 (uncorrected) for the daily maximum, the daily minimum
                and the daily range (maximum - minimum), seasonal cycle
                removed. A new screen or a move changes the maximum, the
                minimum and the range differently, so each is tested on its
                own. SNHT (Alexandersson) for one step, no break in the first
                and last 6 months (the test favours the ends), critical
                value (95 %) by Monte Carlo with AR(1) noise of the series'
                own month-to-month correlation. Flag: T above it and a step
                of >= 0.5 C in at least one of the three.
  D  pairs      station - station, no ERA5 involved (works after step 1):
                for every two stations within 75 km, the monthly mean
                difference of their daily maximum, minimum and range, tested
                as in C. A step there is a change at one of the two stations.
                For a station flagged in C the script then judges the cause:
                  station    the difference with a neighbour steps at the
                             same time (within 3 months);
                  ERA5/weer  a neighbour steps the same way in station -
                             ERA5 at the same time, and their difference
                             does not;
                  open       no neighbour, or neither of the above.

A step in station - ERA5 can be a change of the station, a local shift of
ERA5, or a season with other weather (the coastal error depends on the
wind). Only a change of the station is a reason to drop it.

Use:  python 10_homogeniteit.py          (A, B, D after step 1; C after step 2)
      python 10_homogeniteit.py --zelftest
Output in <werk>/homogeniteit: homogeniteit.csv, homogeniteit_paren.csv,
homogeniteit_verslag.txt and a figure per station or pair with a flag in C or D.
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent))
from thalassa import noaa, seizoen  # noqa: E402
from thalassa.config import CONFIG, werkmap  # noqa: E402

C = CONFIG
STAP_C = 0.5          # minimum step size for a flag in parts C and D (C)
TIENDEN_SPRONG = 0.4  # change of the share of tenths for a flag in part B
STRAAL_KM = 2.0       # part A: other station IDs within this distance
RAND = 6              # parts C, D: no break in the first and last 6 months
PAAR_KM = 75.0        # part D: pairs of stations within this distance
SAMEN_MND = 3         # part D: breaks within this many months count as the same time
REEKSEN = (("max", "daily maximum"), ("min", "daily minimum"), ("bereik", "daily range"))


# ------------------------------------------------------------------ helpers
def km(lat1, lon1, lat2, lon2):
    dlon = (np.asarray(lon2) - lon1 + 180) % 360 - 180
    return 111.2 * np.hypot(np.asarray(lat2) - lat1, dlon * np.cos(np.radians((lat1 + np.asarray(lat2)) / 2)))


def _snht_rijen(x: np.ndarray, rand: int):
    """SNHT statistic for every row of x (2-D); breaks only between `rand`
    values from each end. Returns (T_max per row, index after the break)."""
    n = x.shape[1]
    z = (x - x.mean(axis=1, keepdims=True)) / x.std(axis=1, ddof=1, keepdims=True)
    c = np.cumsum(z, axis=1)
    k = np.arange(1, n)
    t = k * (c[:, :-1] / k) ** 2 + (n - k) * ((c[:, -1:] - c[:, :-1]) / (n - k)) ** 2
    t[:, : max(rand - 1, 0)] = -np.inf
    t[:, n - rand:] = -np.inf
    i = np.argmax(t, axis=1)
    return t[np.arange(len(t)), i], i + 1


def snht(x: np.ndarray, rand: int = RAND):
    """Standard normal homogeneity test (Alexandersson 1986) for one shift.
    Returns (T_max, index of the first value after the break)."""
    x = np.asarray(x, float)
    if len(x) < 2 * rand + 2 or np.std(x) == 0:
        return 0.0, None
    t, i = _snht_rijen(x[None, :], rand)
    return float(t[0]), int(i[0])


def ar1(an: pd.Series) -> float:
    """Month-to-month correlation, only over months that follow each other
    (the gap between two northern seasons does not count)."""
    idx = an.index.to_period("M")
    volgt = np.asarray((idx[1:] - idx[:-1]).map(lambda d: d.n)) == 1
    if volgt.sum() < 8:
        return 0.0
    a, b = an.to_numpy()[:-1][volgt], an.to_numpy()[1:][volgt]
    r = np.corrcoef(a, b)[0, 1]
    return float(np.clip(np.nan_to_num(r), 0.0, 0.9))


_KRIT: dict = {}


def snht_kritiek(n: int, phi: float = 0.0, p=0.95, herhaal=2000, rand: int = RAND) -> float:
    """95 % critical value of SNHT for length n and AR(1) noise with
    correlation phi (Monte Carlo, fixed seed: reproducible)."""
    phi = round(phi / 0.05) * 0.05
    sleutel = (n, phi, rand)
    if sleutel not in _KRIT:
        rng = np.random.default_rng(12345 + n + int(phi * 100))
        e = rng.standard_normal((herhaal, n))
        x = np.empty_like(e)
        x[:, 0] = e[:, 0]
        for j in range(1, n):
            x[:, j] = phi * x[:, j - 1] + np.sqrt(1 - phi ** 2) * e[:, j]
        _KRIT[sleutel] = float(np.quantile(_snht_rijen(x, rand)[0], p))
    return _KRIT[sleutel]


def breuktest(maand: pd.Series) -> dict:
    """SNHT on a monthly series (seasonal cycle removed)."""
    m = maand.dropna()
    leeg = dict(n=len(m), phi=np.nan, T=np.nan, krit=np.nan, breuk=None, stap=np.nan, vlag=False)
    if len(m) < 24:
        return leeg
    an = m - m.groupby(m.index.month).transform("mean")
    t, i = snht(an.to_numpy())
    if i is None:
        return leeg
    rest = an.copy()                     # correlation of the series without the step itself:
    rest.iloc[:i] -= an.iloc[:i].mean()   # a real step would otherwise look like correlated
    rest.iloc[i:] -= an.iloc[i:].mean()   # noise and raise its own threshold
    phi = ar1(rest)
    krit = snht_kritiek(len(an), phi)
    stap = float(an.iloc[i:].mean() - an.iloc[:i].mean())
    return dict(n=len(an), phi=round(phi, 2), T=round(t, 1), krit=round(krit, 1),
                breuk=an.index[i].strftime("%Y-%m"), stap=round(stap, 2),
                vlag=bool(t > krit and abs(stap) >= STAP_C))


def dagwaarden(uur: pd.Series, lon: float, soort: str, jaren) -> pd.DataFrame:
    """Daily maximum and minimum in local solar time, days with >= 20 hours,
    inside the station's seasons of the study years."""
    uur = uur.dropna()
    if uur.empty:
        return pd.DataFrame(columns=["max", "min"])
    dag = (uur.index + pd.to_timedelta(lon / 15.0, unit="h")).floor("D")
    g = uur.groupby(dag)
    d = pd.DataFrame({"n": g.size(), "max": g.max(), "min": g.min()})
    d = d[(d.n >= 20) & seizoen.in_seizoen(d.index, soort, jaren)]
    return d[["max", "min"]]


def maandreeks(dag: pd.Series) -> pd.Series:
    m = dag.groupby(dag.index.to_period("M")).agg(["mean", "size"])
    r = m["mean"].where(m["size"] >= 15)
    r.index = r.index.to_timestamp()
    return r


def maanden_tussen(a: str | None, b: str | None) -> float:
    if not a or not b:
        return np.inf
    pa, pb = pd.Period(a, "M"), pd.Period(b, "M")
    return abs((pa - pb).n)


# ------------------------------------------------------------------ part A
def deel_a(r, hist: pd.DataFrame | None, j0: int, j1: int) -> dict:
    if hist is None:
        return dict(a_opmerking="isd-history not in the cache", a_vlag=False, a_wissel="")
    begin, eind = j0 * 10000 + 101, j1 * 10000 + 1231
    actief = hist[(hist.BEGIN <= eind) & (hist.END >= begin) & hist.LAT.notna()]
    zelf = (actief.USAF == r.usaf) & (actief.WBAN == r.wban)
    zelfde_icao = actief[(actief.ICAO.fillna("") == r.icao) & ~zelf]
    d = km(r.lat, r.lon, actief.LAT.to_numpy(float), actief.LON.to_numpy(float))
    dichtbij = actief[(d <= STRAAL_KM) & ~zelf & (actief.ICAO.fillna("") != r.icao)]
    eigen = hist[(hist.USAF == r.usaf) & (hist.WBAN == r.wban)]
    opm, wissel = [], []
    for _, h in pd.concat([zelfde_icao, dichtbij]).iterrows():
        for datum in (int(h.BEGIN), int(h.END)):
            if begin < datum < eind:
                wissel.append(f"{datum // 10000}-{datum // 100 % 100:02d}")
        opm.append(f"{h.USAF}-{h.WBAN} {str(h['STATION NAME']).strip()} {int(h.BEGIN)}-{int(h.END)} "
                   f"({km(r.lat, r.lon, h.LAT, h.LON):.1f} km, {h['ELEV(M)']} m)")
    if not eigen.empty and eigen.END.max() < eind:
        opm.append(f"record of this ID ends {int(eigen.END.max())}")
    return dict(a_opmerking="; ".join(opm), a_vlag=bool(opm), a_wissel=";".join(sorted(set(wissel))))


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
def deel_c(werk: Path, r, soort: str, jaren, figmap: Path | None) -> tuple[dict, dict]:
    p = werk / "stations" / f"station_{r.icao}.csv.gz"
    if not p.exists():
        return dict(c_opmerking="no ERA5 yet (step 2)", c_vlag=False), {}
    x = pd.read_csv(p, parse_dates=["tijd_utc"], index_col="tijd_utc", usecols=["tijd_utc", "T_obs", "T_cel"])
    x = x[x.T_obs.notna() & x.T_cel.notna()]
    o, e = dagwaarden(x.T_obs, r.lon, soort, jaren), dagwaarden(x.T_cel, r.lon, soort, jaren)
    v = o.join(e, lsuffix="_o", rsuffix="_e", how="inner")
    dagreeks = {"max": v.max_o - v.max_e, "min": v.min_o - v.min_e,
                "bereik": (v.max_o - v.min_o) - (v.max_e - v.min_e)}
    uit, reeksen = {}, {}
    for naam, _ in REEKSEN:
        reeksen[naam] = maandreeks(dagreeks[naam])
        uit.update({f"c_{naam}_{k}": w for k, w in breuktest(reeksen[naam]).items()})
    vlag = any(uit[f"c_{n}_vlag"] for n, _ in REEKSEN)
    opm = [f"{tekst}: step {uit[f'c_{n}_stap']:+.2f} C from {uit[f'c_{n}_breuk']} "
           f"(T {uit[f'c_{n}_T']} > {uit[f'c_{n}_krit']})" for n, tekst in REEKSEN if uit[f"c_{n}_vlag"]]
    if uit["c_max_vlag"] and uit["c_min_vlag"] and np.sign(uit["c_max_stap"]) == np.sign(uit["c_min_stap"]) \
            and maanden_tussen(uit["c_max_breuk"], uit["c_min_breuk"]) <= SAMEN_MND:
        opm.append("maximum and minimum step together, the same way (typical of a new sensor)")
    uit.update(c_vlag=vlag, c_opmerking="; ".join(opm))
    if vlag and figmap is not None:
        teken(f"{r.icao} {r.naam} - station minus ERA5", reeksen, uit, "c", figmap / f"homogeniteit_{r.icao}.png")
    return uit, reeksen


# ------------------------------------------------------------------ part D
def deel_d(st: pd.DataFrame, obs: dict, soorten: dict, jaren, figmap: Path | None) -> pd.DataFrame:
    rijen = []
    dag = {i: dagwaarden(obs[i], st.loc[i, "lon"], soorten[i], jaren) for i in st.index}
    for ia in st.index:
        for ib in st.index:
            if ib <= ia:
                continue
            a, b = st.loc[ia], st.loc[ib]
            afst = float(km(a.lat, a.lon, b.lat, b.lon))
            if afst > PAAR_KM:
                continue
            v = dag[ia].join(dag[ib], lsuffix="_a", rsuffix="_b", how="inner")
            rij = dict(a=a.icao, b=b.icao, km=round(afst, 1), type_a=a.type, type_b=b.type, dagen=len(v))
            reeksen = {}
            v["bereik_a"], v["bereik_b"] = v.max_a - v.min_a, v.max_b - v.min_b
            for naam, _ in REEKSEN:
                reeksen[naam] = maandreeks(v[f"{naam}_a"] - v[f"{naam}_b"]) if len(v) else pd.Series(dtype=float)
                rij.update({f"d_{naam}_{k}": w for k, w in breuktest(reeksen[naam]).items()})
            rij["d_vlag"] = any(rij[f"d_{n}_vlag"] for n, _ in REEKSEN)
            rijen.append(rij)
            if rij["d_vlag"] and figmap is not None:
                teken(f"{a.icao} minus {b.icao} ({afst:.0f} km) - station minus station", reeksen, rij, "d",
                      figmap / f"homogeniteit_paar_{a.icao}_{b.icao}.png")
    return pd.DataFrame(rijen)


def schuldige(paren: pd.DataFrame, alle_c: dict) -> pd.DataFrame:
    """Per pair with a step: which of the two stations changed. The station
    that steps against more of its neighbours at the same time; else the one
    that also steps in station - ERA5 then; else unknown (one of the two)."""
    if paren.empty:
        return paren
    paren = paren.copy()
    for naam, _ in REEKSEN:
        wie = []
        for _, p in paren.iterrows():
            if not p[f"d_{naam}_vlag"]:
                wie.append("")
                continue
            tel = {}
            for x in (p.a, p.b):
                q = paren[((paren.a == x) | (paren.b == x)) & paren[f"d_{naam}_vlag"]]
                tel[x] = int(sum(maanden_tussen(b, p[f"d_{naam}_breuk"]) <= SAMEN_MND for b in q[f"d_{naam}_breuk"]))
            if tel[p.a] != tel[p.b]:
                wie.append(max(tel, key=tel.get))
                continue
            c = {x: bool(alle_c.get(x, {}).get(f"c_{naam}_vlag")) and
                 maanden_tussen(alle_c[x].get(f"c_{naam}_breuk"), p[f"d_{naam}_breuk"]) <= SAMEN_MND for x in (p.a, p.b)}
            wie.append(p.a if c[p.a] and not c[p.b] else p.b if c[p.b] and not c[p.a] else "?")
        paren[f"d_{naam}_wie"] = wie
    return paren


def oordeel(icao: str, c: dict, paren: pd.DataFrame, alle_c: dict) -> str:
    """Cause of a part-C flag, from the neighbours (part D)."""
    if not c.get("c_vlag"):
        return ""
    if paren.empty:
        return "open: no neighbour within 75 km"
    mijn = paren[(paren.a == icao) | (paren.b == icao)]
    if mijn.empty:
        return "open: no neighbour within 75 km"
    uit = []
    for naam, _ in REEKSEN:
        if not c.get(f"c_{naam}_vlag"):
            continue
        breuk, stap = c[f"c_{naam}_breuk"], c[f"c_{naam}_stap"]
        station, era5 = [], []
        for _, p in mijn.iterrows():
            buur = p.b if p.a == icao else p.a
            if p[f"d_{naam}_vlag"] and maanden_tussen(p[f"d_{naam}_breuk"], breuk) <= SAMEN_MND:
                station.append(buur)
                continue
            cb = alle_c.get(buur, {})
            if cb.get(f"c_{naam}_vlag") and maanden_tussen(cb.get(f"c_{naam}_breuk"), breuk) <= SAMEN_MND \
                    and np.sign(cb.get(f"c_{naam}_stap", 0)) == np.sign(stap):
                era5.append(buur)
        tekst = dict(REEKSEN)[naam]
        if station:
            uit.append(f"{tekst}: station (difference with {', '.join(station)} steps at the same time)")
        elif era5:
            uit.append(f"{tekst}: ERA5/weather ({', '.join(era5)} steps the same way, their difference does not)")
        else:
            uit.append(f"{tekst}: open")
    return "; ".join(uit)


def eindoordeel(rij: dict, c: dict, paren: pd.DataFrame) -> tuple[str, str]:
    """One word per station (ANALYSIS_PLAN, homogeneity rule):
      SUSPECT  a change at the station itself is shown: the neighbours put a
               step at this station (part D), or a step in C falls within 6
               months of another station ID at the same place starting or
               ending (part A);
      CHECK    a step in C whose cause is open, or a step against a neighbour
               where it cannot be told which of the two changed: look at the
               figure and the station history, then decide;
      OK       no step, only a change in reporting (B) or another ID (A), or
               a step that the neighbours put on ERA5/weather;
      WAIT     nothing found so far, but part C could not run yet (no ERA5
               from step 2): not yet fully checked.
    A large difference between station and ERA5 is never a reason: that is
    what THALASSA measures."""
    icao, waarom = rij["icao"], []
    mijn = paren[(paren.a == icao) | (paren.b == icao)] if not paren.empty else paren
    for _, p in mijn.iterrows():
        for n, tekst in REEKSEN:
            if p[f"d_{n}_vlag"] and p[f"d_{n}_wie"] == icao:
                waarom.append(f"neighbours put a step in the {tekst} at this station ({p[f'd_{n}_breuk']})")
    for d in [w for w in str(rij.get("a_wissel") or "").split(";") if w]:
        for n, tekst in REEKSEN:
            if c.get(f"c_{n}_vlag") and maanden_tussen(c.get(f"c_{n}_breuk"), d) <= 6:
                waarom.append(f"step in the {tekst} ({c[f'c_{n}_breuk']}) when another station ID here starts/ends ({d})")
    if waarom:
        return "SUSPECT", "; ".join(dict.fromkeys(waarom))
    open_ = [t for n, t in REEKSEN if c.get(f"c_{n}_vlag")
             and f"{t}: ERA5/weather" not in str(rij.get("oorzaak"))]
    vraag = list(dict.fromkeys(f"{p.a}-{p.b} {t}" for _, p in mijn.iterrows() for n, t in REEKSEN
                               if p[f"d_{n}_vlag"] and p[f"d_{n}_wie"] == "?"))
    if open_ or vraag:
        return "CHECK", "; ".join([f"step in station - ERA5 ({', '.join(open_)}), cause open"] * bool(open_)
                                  + [f"step against a neighbour, not known which changed: {', '.join(vraag)}"] * bool(vraag))
    if c.get("c_vlag"):
        return "OK", "step in station - ERA5 that the neighbours put on ERA5/weather"
    if str(c.get("c_opmerking", "")).startswith("no ERA5"):
        return "WAIT", "part C not yet possible (no ERA5 from step 2)"
    return "OK", ""


# ------------------------------------------------------------------ figure
def teken(titel, reeksen, uit, deel, pad: Path):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    namen = [n for n, _ in REEKSEN if n in reeksen]
    tekst = dict(REEKSEN)
    fig, ax = plt.subplots(len(namen), 1, figsize=(11, 3.1 * len(namen)), sharex=True, squeeze=False)
    for a, naam in zip(ax[:, 0], namen):
        s = reeksen[naam].dropna()
        an = s - s.groupby(s.index.month).transform("mean")
        gat = an.index.to_period("M").to_series().diff().map(lambda d: getattr(d, "n", 1)).to_numpy() > 1
        for stuk in np.split(np.arange(len(an)), np.flatnonzero(gat)):    # one line per season
            a.plot(an.index[stuk], an.values[stuk], "o-", ms=3, lw=1, color="#3b6ea5")
        a.axhline(0, color="grey", lw=0.6)
        b, vl = uit.get(f"{deel}_{naam}_breuk"), uit.get(f"{deel}_{naam}_vlag")
        if b:
            bt = pd.Timestamp(b)
            kleur = "#c0392b" if vl else "#999999"
            a.axvline(bt, color=kleur, ls="--")
            for stuk in (an[an.index < bt], an[an.index >= bt]):
                if len(stuk):
                    a.hlines(stuk.mean(), stuk.index[0], stuk.index[-1], color=kleur, lw=2)
        a.set_ylabel(f"{tekst[naam]} (C)", fontsize=12)
        a.set_title(f"{tekst[naam]}: T = {uit.get(f'{deel}_{naam}_T')} (95 %: {uit.get(f'{deel}_{naam}_krit')}), "
                    f"step {uit.get(f'{deel}_{naam}_stap', float('nan')):+.2f} C", fontsize=12)
    fig.suptitle(titel + " - monthly mean, seasonal cycle removed", fontsize=14)
    fig.tight_layout()
    fig.savefig(pad, dpi=110)
    plt.close(fig)


# ------------------------------------------------------------------ main
def controleer(werk: Path, lijst: Path, offline: bool = True):
    uit = werk / "homogeniteit"
    uit.mkdir(exist_ok=True)
    for oud in uit.glob("homogeniteit_*.png"):      # figures of an earlier run must not stay behind
        oud.unlink()
    cache = werk / "noaa_cache"
    j0, j1 = C["jaren"]
    jaren = list(range(j0, j1 + 1))
    try:
        hist = noaa.stationslijst(cache, offline)
    except SystemExit:
        hist = None
    st = pd.read_csv(lijst, dtype={"usaf": str, "wban": str})
    rijen, obs, soorten, alle_c = [], {}, {}, {}
    for i, r in st.iterrows():
        soorten[i] = seizoen.soort(r.lat, r.koppen)
        kj = seizoen.kalenderjaren(jaren, soorten[i])
        obs[i] = noaa.waarnemingen(r.usaf, r.wban, kj, cache)
        rij = dict(icao=r.icao, naam=r.naam, zone=r.zone, type=r.type, rol=r.rol)
        rij.update(deel_a(r, hist, j0, j1))
        rij.update(deel_b(obs[i][obs[i].index.year.isin(jaren)]))
        c, _ = deel_c(werk, r, soorten[i], jaren, uit)
        rij.update(c)
        alle_c[r.icao] = c
        rijen.append(rij)
    print("   part D: pairs of stations within 75 km ...")
    paren = schuldige(deel_d(st, obs, soorten, jaren, uit), alle_c)
    paren.to_csv(uit / "homogeniteit_paren.csv", index=False)
    for rij in rijen:
        rij["oorzaak"] = oordeel(rij["icao"], alle_c[rij["icao"]], paren, alle_c)
        # D flag only for the station that changed, or when it cannot be told which of the two
        rij["d_vlag"] = bool(not paren.empty and any(
            p[f"d_{n}_vlag"] and p[f"d_{n}_wie"] in (rij["icao"], "?")
            for _, p in paren[(paren.a == rij["icao"]) | (paren.b == rij["icao"])].iterrows() for n, _ in REEKSEN))
        rij["vlaggen"] = "".join(k for k in "abcd" if rij.get(f"{k}_vlag"))
        rij["oordeel"], rij["oordeel_waarom"] = eindoordeel(rij, alle_c[rij["icao"]], paren)
        print(f"   {rij['icao']:5} {rij['oordeel']:8} {rij['vlaggen'] or '-'}")
    df = pd.DataFrame(rijen)
    df.to_csv(uit / "homogeniteit.csv", index=False)

    regels = [f"THALASSA - homogeneity check, {len(df)} stations, seasons {j0}-{j1}", ""]
    for woord, uitleg in (("SUSPECT", "a change at the station itself is shown"),
                          ("CHECK", "look at the figure and the station history, then decide"),
                          ("OK", ""),
                          ("WAIT", "nothing found so far, but not yet fully checked: no ERA5 yet (step 2)")):
        g = df[df.oordeel == woord]
        regels.append(f"{woord} ({len(g)})" + (f" - {uitleg}" if uitleg else "") + ":")
        if woord in ("OK", "WAIT"):
            regels.append("   " + (", ".join(g.icao) or "-"))
        else:
            regels += [f"   {r.icao:5} {r.naam} ({r.zone}, {r.rol}): {r.oordeel_waarom}" for _, r in g.iterrows()] or ["   -"]
        regels.append("")
    if (df.oordeel == "WAIT").any():
        regels += ["PROVISIONAL: run this check again when step 2 is complete; decide only after that run.", ""]
    regels += ["Rule (ANALYSIS_PLAN): a station is dropped only for a shown change at the station itself, never because",
               "station and ERA5 differ much. CHECK stations stay in unless the author finds such a change.", "",
               "Details per station", "-------------------",
              "A = other station ID nearby / record ends early (isd-history)",
              "B = change in reporting (share of tenths, hours per day)",
              f"C = step in station - ERA5, daily max, min or range (SNHT, AR(1), 95 %, step >= {STAP_C} C,",
              f"    no break in the first/last {RAND} months)",
              f"D = step in station - station for a neighbour within {PAAR_KM:.0f} km", ""]
    for _, r in df[df.vlaggen != ""].iterrows():
        regels.append(f"{r.icao} {r.naam} ({r.zone}, {r.type}, {r.rol}) - flags {r.vlaggen.upper()}")
        for k in "abc":
            if r.get(f"{k}_vlag"):
                regels.append(f"   {k.upper()}: {r[f'{k}_opmerking']}")
        if r.get("d_vlag"):
            for _, p in paren[((paren.a == r.icao) | (paren.b == r.icao)) & paren.d_vlag].iterrows():
                deel = "; ".join(f"{t}: step {p[f'd_{n}_stap']:+.2f} C from {p[f'd_{n}_breuk']}, changed: "
                                 + ("one of the two" if p[f"d_{n}_wie"] == "?" else p[f"d_{n}_wie"])
                                 for n, t in REEKSEN if p[f"d_{n}_vlag"])
                regels.append(f"   D: {p.a} - {p.b} ({p.km} km): {deel}")
        if r.get("oorzaak"):
            regels.append(f"   Cause: {r.oorzaak}")
        regels.append("")
    zonder = df[df.vlaggen == ""].icao.tolist()
    regels.append(f"No flags at all ({len(zonder)}): " + ", ".join(zonder))
    regels.append(f"Pairs within {PAAR_KM:.0f} km: {len(paren)}, of which with a step: "
                  f"{int(paren.d_vlag.sum()) if not paren.empty else 0}.")
    nog = df[df.get("c_opmerking", pd.Series("", index=df.index)).astype(str).str.startswith("no ERA5")].icao.tolist()
    if nog:
        regels.append(f"Part C not yet possible (no ERA5, step 2) for {len(nog)} stations.")
    (uit / "homogeniteit_verslag.txt").write_text("\n".join(regels), encoding="utf-8")
    print("\n" + "\n".join(regels))
    print(f"\nOutput: {uit}")
    return df, paren


def zelftest():
    """Synthetic checks: a 1.0 C step is found, white noise and correlated
    noise without a step are not flagged, a step in the first months is not
    taken, a switch from tenths to whole degrees is seen, and a pair whose
    one station moves is flagged in D."""
    rng = np.random.default_rng(1)
    idx = pd.date_range("2018-01-01", "2022-12-01", freq="MS")
    golf = 0.8 * np.sin(2 * np.pi * idx.month / 12)
    schoon = pd.Series(-0.6 + golf + rng.normal(0, 0.3, len(idx)), index=idx)
    stap = schoon.copy()
    stap[stap.index >= "2020-07-01"] += 1.0
    rand = schoon.copy()
    rand[rand.index >= "2018-04-01"] += 1.0          # step after 3 months: at the edge
    rood = np.zeros(len(idx))
    for j in range(1, len(idx)):
        rood[j] = 0.7 * rood[j - 1] + rng.normal(0, 0.3)
    rood = pd.Series(golf + rood, index=idx)
    a, b, e, f = breuktest(schoon), breuktest(stap), breuktest(rand), breuktest(rood)
    uren = pd.date_range("2018-01-01", "2022-12-31 23:00", freq="h")
    t = pd.Series(15 + rng.normal(0, 3, len(uren)), index=uren).round(1)
    t[t.index >= "2021-08-12"] = t[t.index >= "2021-08-12"].round(0)
    c = deel_b(t)
    # pair: same weather, station B moves 0.9 C warmer at night from 2020-05
    weer = 20 + 5 * np.sin(2 * np.pi * (uren.hour - 9) / 24) + np.repeat(rng.normal(0, 2, len(uren) // 24), 24)
    ta = pd.Series(weer + rng.normal(0, 0.4, len(uren)), index=uren)
    tb = pd.Series(weer + rng.normal(0, 0.4, len(uren)) - 0.5, index=uren)
    nacht = (uren >= "2020-05-01") & ((uren.hour < 6) | (uren.hour > 20))
    tb[nacht] += 1.2
    st = pd.DataFrame({"icao": ["AAAA", "BBBB"], "lat": [10.0, 10.2], "lon": [0.0, 0.1],
                       "type": ["kust", "landinwaarts"]})
    paren = deel_d(st, {0: ta, 1: tb}, {0: "tropen", 1: "tropen"}, list(range(2018, 2023)), None)
    d = paren.iloc[0]
    ok = ((not a["vlag"]) and b["vlag"] and b["breuk"] in ("2020-06", "2020-07", "2020-08") and not e["vlag"]
          and not f["vlag"] and c["b_vlag"] and d.d_min_vlag and not d.d_max_vlag
          and maanden_tussen(d.d_min_breuk, "2020-05") <= 1)
    print(f"white noise, no step: T {a['T']} (95 % {a['krit']}), flag {a['vlag']}")
    print(f"1.0 C step from 2020-07: T {b['T']}, break {b['breuk']}, step {b['stap']}, flag {b['vlag']}")
    print(f"1.0 C step after 3 months (edge): flag {e['vlag']}")
    print(f"AR(1) noise phi 0.7, no step: T {f['T']} (95 % {f['krit']}, phi {f['phi']}), flag {f['vlag']}")
    print(f"tenths -> whole degrees from 2021-08: {c['b_opmerking']}")
    print(f"pair, station B warmer at night from 2020-05: min flag {d.d_min_vlag} ({d.d_min_breuk}, "
          f"{d.d_min_stap:+.2f} C), max flag {d.d_max_vlag}")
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
