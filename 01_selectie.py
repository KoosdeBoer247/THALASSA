#!/usr/bin/env python3
"""
01_selectie.py - objective, stratified selection of the THALASSA stations.

Rules (fixed in ANALYSIS_PLAN.md; settings in thalassa_config.json):
  candidates   NOAA ISD stations with an ICAO code, active over the whole
               study period, not in the Netherlands, on land in the mask
  type         kust (coast): sea within 10 km
               meer (lake): a large lake (Natural Earth, scalerank <= 5)
                            within 10 km and the sea at least 30 km away
               landinwaarts (inland control): sea 15-60 km away, no lake
  zone         Koppen class (Beck et al. 2023 map) -> THALASSA zone; coastal
               stations inside an upwelling box are 'Koude kust'
  per zone     20 stations: the stations already used (phase 4 and step 1)
               first, then coastal stations in an order that spreads them
               over the globe (farthest point first, at most 3 per 30-degree
               block), each kept only if its hourly data are complete enough;
               15% inland controls, each next to a selected coastal station
  lakes        10 lake stations, spread the same way
  fit / test   new coastal stations: whole 30-degree blocks go to fit or to
               test (random order, seed 2026), so that about half of each
               zone is test; stations of phase 4 and step 1 are fit
               (as stated in the design document, test plan step 2)

Nothing is compared with ERA5 here: the selection uses geography and data
availability only.

Use:
  python 01_selectie.py
  (uses the included suite copy and data/koppen_geiger_0p1.tif; --suite and
  --koppen point elsewhere; add --offline to use only what is in the cache)
Output in <werk>/selectie: thalassa_stations.csv, kaart_wereld.png,
regional maps and selectie_verslag.txt.
"""
from __future__ import annotations

import argparse
import math
import random
import sys
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent))
from thalassa import geo, kaarten, noaa  # noqa: E402
from thalassa.config import CONFIG, DATA, KOPPEN, laad_suite, werkmap  # noqa: E402

C = CONFIG


def kandidaten(hist: pd.DataFrame) -> pd.DataFrame:
    j0, j1 = C["jaren"]
    h = hist[hist.ICAO.fillna("").str.fullmatch(r"[A-Z0-9]{4}")
             & (hist.BEGIN <= j0 * 10000 + 101) & (hist.END >= j1 * 10000 + 1201)
             & hist.LAT.notna() & hist.LON.notna() & (hist.LAT.abs() > 0.001)
             & ~hist.CTRY.isin(C["uitsluiten_landen_fips"])].copy()
    return h.sort_values("END", ascending=False).drop_duplicates("ICAO")


def afstand(lat1, lon1, lat2, lon2):
    return 111.2 * math.hypot(lat2 - lat1, (lon2 - lon1) * math.cos(math.radians((lat1 + lat2) / 2)))


class Spreider:
    """Farthest-point order over a pool: volgende() gives the station farthest
    from all stations accepted so far (the fixed ones included); akkoord()
    marks it as accepted. A station that is offered but not accepted (data
    incomplete, block full) does not push the others away. The pool is
    shuffled first (seeded) so ties are broken at random."""

    def __init__(self, pool: pd.DataFrame, vast, rng: random.Random):
        self.idx = list(pool.index)
        rng.shuffle(self.idx)
        self.pool = pool
        self.la = np.radians(pool.loc[self.idx, "lat"].to_numpy(float)) if self.idx else np.array([])
        self.lo = np.radians(pool.loc[self.idx, "lon"].to_numpy(float)) if self.idx else np.array([])
        self.mind = np.full(len(self.idx), np.inf)
        self.over = np.ones(len(self.idx), dtype=bool)
        for a, b in vast:
            self._voeg(a, b)

    def _voeg(self, a, b):
        a, b = math.radians(a), math.radians(b)
        c = np.sin(self.la) * math.sin(a) + np.cos(self.la) * math.cos(a) * np.cos(self.lo - b)
        self.mind = np.minimum(self.mind, 6371.0 * np.arccos(np.clip(c, -1, 1)))

    def volgende(self):
        if not self.over.any():
            return None
        w = np.where(self.over, np.where(np.isfinite(self.mind), self.mind, 1e9), -1.0)
        k = int(np.argmax(w))
        self.over[k] = False
        return self.idx[k]

    def akkoord(self, i):
        self._voeg(self.pool.at[i, "lat"], self.pool.at[i, "lon"])


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--suite")
    ap.add_argument("--koppen", default=str(KOPPEN), help="Beck et al. (2023) Koppen-Geiger GeoTIFF, 1991-2020, 0.1 degree")
    ap.add_argument("--werk")
    ap.add_argument("--offline", action="store_true")
    a = ap.parse_args()
    if not Path(a.koppen).exists():
        sys.exit(f"Koppen map not found: {a.koppen}")
    werk = werkmap(a.werk)
    uit = werk / "selectie"
    uit.mkdir(exist_ok=True)
    cache = werk / "noaa_cache"
    ek = laad_suite(a.suite, werk / "suite_cache")
    globe = ek._globe()
    meren = geo.Meren()
    kop = geo.koppen_lezer(a.koppen)
    rng = random.Random(C["seed"])
    jaren = list(range(C["jaren"][0], C["jaren"][1] + 1))
    log = []

    def schrijf(t):
        print(t)
        log.append(t)

    schrijf("1. NOAA station list")
    hist = noaa.stationslijst(cache, a.offline)
    kand = kandidaten(hist)
    schrijf(f"   {len(kand)} candidate stations (ICAO, active {jaren[0]}-{jaren[-1]}, not NL)")

    schrijf("2. Geography of every candidate (distance to sea and lake, Koppen class)")
    rijen = []
    for n, (_, s) in enumerate(kand.iterrows()):
        lat, lon = float(s.LAT), float(s.LON)
        if not bool(globe.is_land(lat, lon)):
            continue
        d_zee, d_meer = geo.afstand_tot_water(globe, lat, lon, meren, straal_km=65.0, stap=0.02)
        if d_zee <= C["kust_max_km"]:
            typ = "kust"
        elif d_meer <= C["meer_max_km"] and d_zee >= C["meer_min_zee_km"]:
            typ = "meer"
        elif C["landinwaarts_km"][0] <= d_zee <= C["landinwaarts_km"][1] and d_meer > C["meer_max_km"]:
            typ = "landinwaarts"
        else:
            continue
        k = kop(lat, lon)
        rijen.append(dict(icao=s.ICAO, usaf=s.USAF, wban=s.WBAN, naam=s["STATION NAME"], land=s.CTRY,
                          lat=lat, lon=lon, hoogte_m=s["ELEV(M)"], koppen=k,
                          zone=geo.zone_van(k, lat, lon, typ == "kust"), type=typ,
                          dist_zee_km=round(d_zee, 1), dist_meer_km=round(d_meer, 1) if np.isfinite(d_meer) else None,
                          blok=geo.regioblok(lat, lon)))
        if n % 500 == 0:
            print(f"   {n}/{len(kand)}")
    pool = pd.DataFrame(rijen)
    schrijf("   pool per zone and type:\n" + pd.crosstab(pool.zone, pool.type).to_string())

    beschikbaar = {}

    def bruikbaar(r) -> bool:
        if r.icao in beschikbaar:
            return beschikbaar[r.icao][0]
        d = noaa.dekking(r.usaf, r.wban, jaren, cache, a.offline, r.lat < 0, C["warme_helft_maanden"])
        ok = sum(1 for v in d.values() if v and v[0] >= C["min_dekking"] and v[1] >= C["min_dekking"])
        beschikbaar[r.icao] = (ok >= C["min_jaren"], ok, d)
        return ok >= C["min_jaren"]

    vast = pd.read_csv(DATA / "stations_vast.csv")
    gekozen = []

    schrijf("3. Selection per zone")
    for zone in C["zones_in_onderzoek"]:
        doel = C["doel_per_zone"]
        n_land = int(round(C["aandeel_landinwaarts"] * doel))
        kustpool = pool[(pool.zone == zone) & (pool.type == "kust")]
        vaste = kustpool[kustpool.icao.isin(vast.icao)]
        vaste_land = pool[(pool.zone == zone) & (pool.type == "landinwaarts") & pool.icao.isin(vast.icao)]
        sel = []
        for _, r in pd.concat([vaste, vaste_land]).iterrows():
            herk = vast.set_index("icao").at[r.icao, "herkomst"]
            if bruikbaar(r):
                sel.append({**r.to_dict(), "rol": "controle" if r.type == "landinwaarts" else f"fit ({herk})"})
        per_blok = {}
        for x in sel:
            per_blok[x["blok"]] = per_blok.get(x["blok"], 0) + 1
        n_kust_doel = doel - n_land
        sp = Spreider(kustpool[~kustpool.icao.isin(vast.icao)], [(x["lat"], x["lon"]) for x in sel], rng)
        while sum(1 for x in sel if x["type"] == "kust") < n_kust_doel:
            i = sp.volgende()
            if i is None:
                break
            r = kustpool.loc[i]
            if per_blok.get(r.blok, 0) >= C["max_per_regioblok"]:
                continue
            if bruikbaar(r):
                sel.append({**r.to_dict(), "rol": "nieuw"})
                per_blok[r.blok] = per_blok.get(r.blok, 0) + 1
                sp.akkoord(i)
        # inland controls next to the selected coastal stations
        landpool = pool[(pool.zone == zone) & (pool.type == "landinwaarts") & ~pool.icao.isin(vast.icao)]
        for x in [y for y in sel if y["type"] == "kust"]:
            if sum(1 for y in sel if y["type"] == "landinwaarts") >= n_land:
                break
            if landpool.empty:
                break
            d = landpool.apply(lambda r: afstand(x["lat"], x["lon"], r.lat, r.lon), axis=1)
            for i in d[d <= 60].sort_values().index:
                r = landpool.loc[i]
                if r.icao not in [y["icao"] for y in sel] and bruikbaar(r):
                    sel.append({**r.to_dict(), "rol": "controle"})
                    break
        # fit / test for the new coastal stations, by whole region blocks
        nieuw = [x for x in sel if x["rol"] == "nieuw"]
        blokken = sorted({x["blok"] for x in nieuw})
        rng.shuffle(blokken)
        n_zone = sum(1 for x in sel if x["type"] == "kust")
        n_toets = 0
        for b in blokken:
            leden = [x for x in nieuw if x["blok"] == b]
            rol = "toets" if n_toets < n_zone / 2 else "fit"
            for x in leden:
                x["rol"] = rol
            n_toets += len(leden) if rol == "toets" else 0
        gekozen += sel
        schrijf(f"   {zone}: {n_zone} coastal ({sum(1 for x in sel if x['rol']=='toets')} test), "
                f"{sum(1 for x in sel if x['type']=='landinwaarts')} inland controls"
                + ("   NOTE: fewer than the target" if len(sel) < doel else ""))

    meerpool = pool[(pool.type == "meer") & (pool.zone != "Arctisch")]
    sp = Spreider(meerpool, [], rng)
    n = 0
    while n < C["doel_meren"]:
        i = sp.volgende()
        if i is None:
            break
        r = meerpool.loc[i]
        if bruikbaar(r):
            gekozen.append({**r.to_dict(), "rol": "meer"})
            sp.akkoord(i)
            n += 1
    schrijf(f"   lakes: {n} stations")

    schrijf("4. Geometry per selected station (suite functions; lakes also with lake mask)")
    df = pd.DataFrame(gekozen)
    extra = []
    for _, r in df.iterrows():
        ei = ek.eiland_info(r.lat, r.lon)
        e = dict(landdeel_cel=round(ei["landdeel_cel"], 3), eiland=ei["eiland"],
                 jaren_ok=beschikbaar[r.icao][1])
        if r.type == "kust" and ei["eiland"]:
            e["type"] = "eiland"
        if r.type == "meer":
            with geo.met_meren(ek, meren):
                em = ek.eiland_info(r.lat, r.lon)
            e.update(landdeel_cel_meren=round(em["landdeel_cel"], 3), eiland_meren=em["eiland"],
                     meer=meren.naam_bij(r.lat, r.lon))
        extra.append(e)
    df = df.reset_index(drop=True)
    ex = pd.DataFrame(extra)
    if "type" in ex:
        df.loc[ex["type"].notna(), "type"] = ex.loc[ex["type"].notna(), "type"]
        ex = ex.drop(columns="type")
    df = pd.concat([df, ex], axis=1)
    df.to_csv(uit / "thalassa_stations.csv", index=False)
    schrijf("\nSummary (zone x role):\n" + pd.crosstab(df.zone.fillna("-"), df.rol).to_string())

    kaarten.wereldkaart(df, uit / "kaart_wereld.png",
                        f"THALASSA \u2013 {len(df)} stations (kleur = zone, vorm = rol)", meren=meren)
    kaarten.regiokaarten(df, uit, meren=meren)
    (uit / "selectie_verslag.txt").write_text("\n".join(log), encoding="utf-8")
    print(f"\nResults in {uit.resolve()}")


if __name__ == "__main__":
    main()
