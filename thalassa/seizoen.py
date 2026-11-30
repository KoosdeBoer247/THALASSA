"""Which months and which season year count for a station.

Three kinds of station (version 1.3, 30 November 2026):
  noord   northern hemisphere, not tropical: May-September; season year =
          calendar year.
  zuid    southern hemisphere, not tropical: November-March, one summer as
          one season; the season is named after the year in which it ends
          (season 2018 = November 2017 - March 2018).
  tropen  Koppen class A (Af, Am, Aw), either hemisphere: the whole year,
          because the hottest months there do not follow the hemisphere
          (pre-monsoon April-May in Mumbai, October-November in Darwin);
          season year = calendar year.

So for the study years 2018-2022 every station has five whole seasons.
"""
from __future__ import annotations

import numpy as np
import pandas as pd

from .config import CONFIG

TROPEN = ("Af", "Am", "Aw", "As")


def soort(lat: float, koppen) -> str:
    if str(koppen) in TROPEN:
        return "tropen"
    return "zuid" if float(lat) < 0 else "noord"


def maanden(s: str) -> list[int]:
    if s == "tropen":
        return list(range(1, 13))
    return list(CONFIG["warme_helft_maanden"][s])


def perioden(jaar: int, s: str) -> list[tuple[str, str]]:
    """Date ranges (inclusive) that make up season `jaar`."""
    if s == "tropen":
        return [(f"{jaar}-01-01", f"{jaar}-12-31")]
    m = maanden(s)
    if s == "zuid":
        begin = m[0]                                   # 11
        eind = m[-1]                                   # 3
        laatste = pd.Period(f"{jaar}-{eind:02d}").days_in_month
        return [(f"{jaar - 1}-{begin:02d}-01", f"{jaar}-{eind:02d}-{laatste}")]
    laatste = pd.Period(f"{jaar}-{m[-1]:02d}").days_in_month
    return [(f"{jaar}-{m[0]:02d}-01", f"{jaar}-{m[-1]:02d}-{laatste}")]


def seizoensjaar(tijd: pd.DatetimeIndex, s: str) -> np.ndarray:
    """Season year per time stamp (use local time for days)."""
    j = np.asarray(tijd.year)
    if s == "zuid":
        return np.where(np.asarray(tijd.month) >= 7, j + 1, j)
    return j


def in_seizoen(tijd: pd.DatetimeIndex, s: str, jaren: list[int] | None = None) -> np.ndarray:
    ok = np.isin(np.asarray(tijd.month), maanden(s))
    if jaren is not None:
        ok &= np.isin(seizoensjaar(tijd, s), jaren)
    return ok


def kalenderjaren(jaren: list[int], s: str) -> list[int]:
    """Calendar years of observations needed for these seasons."""
    return sorted(set(jaren) | ({min(jaren) - 1} if s == "zuid" else set()))
