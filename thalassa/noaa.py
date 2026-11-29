"""NOAA station list and ISD-Lite hourly observations.

NOAA stopped the direct ISD-Lite download at ncei.noaa.gov (planned 31 July
2026); the files remain on NOAA's open-data store on Amazon (NODD, bucket
noaa-isd-pds). Several locations are tried; only a real gzip file is
accepted, and a web page that ended up in the cache is thrown away.
"""
from __future__ import annotations

import gzip
import io
import time
import urllib.error
import urllib.request
from pathlib import Path

import pandas as pd

HISTORY_URLS = ["https://www.ncei.noaa.gov/pub/data/noaa/isd-history.csv",
                "https://noaa-isd-pds.s3.amazonaws.com/isd-history.csv"]
ISDLITE_URLS = [
    "https://noaa-isd-pds.s3.amazonaws.com/isd-lite/data/{jaar}/{usaf}-{wban}-{jaar}.gz",
    "https://noaa-isd-pds.s3.amazonaws.com/isd-lite/{jaar}/{usaf}-{wban}-{jaar}.gz",
    "https://www.ncei.noaa.gov/pub/data/noaa/isd-lite/{jaar}/{usaf}-{wban}-{jaar}.gz",
]
GZIP_MAGIC = b"\x1f\x8b"
_bron = {"isd": None}


def _geldig(data: bytes, gz: bool) -> bool:
    if gz:
        return data[:2] == GZIP_MAGIC
    kop = data[:200].lstrip().lower()
    return not (kop.startswith(b"<!") or kop.startswith(b"<html"))


def haal(url: str, doel: Path, offline: bool, gz: bool = False) -> bytes | None:
    """Fetch url into cache file doel; None when absent, invalid or offline."""
    if doel.exists():
        data = doel.read_bytes()
        if _geldig(data, gz):
            return data
        doel.unlink()
    if offline:
        return None
    fout = None
    for poging in range(3):
        try:
            req = urllib.request.Request(url, headers={"User-Agent": "THALASSA/1.0"})
            with urllib.request.urlopen(req, timeout=90) as r:
                data = r.read()
            if not _geldig(data, gz):
                return None
            doel.parent.mkdir(parents=True, exist_ok=True)
            doel.write_bytes(data)
            return data
        except urllib.error.HTTPError as e:
            if e.code in (403, 404):
                return None
            fout = e
        except (urllib.error.URLError, TimeoutError, ConnectionError) as e:
            fout = e
        time.sleep(5 * (poging + 1))
    print(f"   download failed: {url} ({fout})")
    return None


def stationslijst(cache: Path, offline: bool) -> pd.DataFrame:
    data = None
    for u in HISTORY_URLS:
        data = haal(u, cache / "isd-history.csv", offline)
        if data is not None:
            break
    if data is None:
        raise SystemExit("isd-history.csv not available (offline and not in the cache).")
    h = pd.read_csv(io.BytesIO(data), dtype=str)
    h.columns = [c.strip().upper() for c in h.columns]
    for c in ("LAT", "LON", "ELEV(M)", "BEGIN", "END"):
        h[c] = pd.to_numeric(h[c], errors="coerce")
    return h


def isd_lite_bestand(cache: Path, usaf, wban, jaar) -> Path:
    return cache / "isd-lite" / str(jaar) / f"{usaf}-{wban}-{jaar}.gz"


def haal_isd_lite(usaf, wban, jaar, cache: Path, offline: bool) -> bytes | None:
    doel = isd_lite_bestand(cache, usaf, wban, jaar)
    urls = ([_bron["isd"]] if _bron["isd"] else []) + [u for u in ISDLITE_URLS if u != _bron["isd"]]
    for u in urls:
        data = haal(u.format(jaar=jaar, usaf=usaf, wban=wban), doel, offline, gz=True)
        if data is not None:
            if _bron["isd"] != u and not offline:
                _bron["isd"] = u
                print(f"   ISD-Lite source: {u.split('{')[0]}")
            return data
        if offline:
            return None
    return None


def lees_isd_lite(data: bytes) -> pd.Series:
    """Air temperature (C) per UTC hour from one ISD-Lite file."""
    tekst = gzip.decompress(data).decode("ascii", "replace")
    d = pd.read_csv(io.StringIO(tekst), sep=r"\s+", header=None, usecols=range(5),
                    names=["j", "m", "d", "u", "t"])
    d = d[d.t != -9999].drop_duplicates(["j", "m", "d", "u"])
    idx = pd.to_datetime(dict(year=d.j, month=d.m, day=d.d, hour=d.u))
    return pd.Series(d.t.to_numpy() / 10.0, index=idx)


def dekking(usaf, wban, jaren, cache: Path, offline: bool, zuid: bool, warm: dict) -> dict:
    """Per year: (fraction of hours with a temperature, same in the warm half
    year), or None when the year could not be read."""
    maanden = warm["zuid"] if zuid else warm["noord"]
    uit = {}
    for j in jaren:
        data = haal_isd_lite(usaf, wban, j, cache, offline)
        if data is None:
            uit[j] = None
            continue
        s = lees_isd_lite(data)
        uren = 8784 if j % 4 == 0 else 8760
        dagen_warm = sum(pd.Period(f"{j}-{m:02d}").days_in_month for m in maanden)
        uit[j] = (len(s) / uren, s.index.month.isin(maanden).sum() / (24 * dagen_warm))
    return uit


def waarnemingen(usaf, wban, jaren, cache: Path) -> pd.Series:
    delen = []
    for j in jaren:
        p = isd_lite_bestand(cache, usaf, wban, j)
        if p.exists() and p.read_bytes()[:2] == GZIP_MAGIC:
            delen.append(lees_isd_lite(p.read_bytes()))
    if not delen:
        return pd.Series(dtype=float)
    s = pd.concat(delen)
    return s[~s.index.duplicated()].sort_index()
