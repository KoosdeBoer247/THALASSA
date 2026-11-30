"""Measures, as fixed in the analysis plan (error = ERA5 - observation, C).

  txx         TXx error: highest temperature per season, averaged
  dagmax_gem  mean error of the daily maximum
  dagmax_mae  mean absolute error of the daily maximum
  middag_mae  hourly MAE, local solar hours 12-17
  nacht_mae   hourly MAE, local solar hours 0-5
  spreiding   ratio of the day-to-day spread of the daily maximum
              (ERA5 / observation, after removing each month's mean)
Days in local solar time (UTC + longitude/15); a day counts with >= 20
hours with an observation. Only hours with both values count. Seasons as in
seizoen.py: May-September (north), November-March as one summer named after
the year it ends in (south), the whole year (tropics, Koppen A); only hours
inside the seasons of the study years count.
"""
from __future__ import annotations

import numpy as np
import pandas as pd

from . import seizoen
from .config import CONFIG

MIDDAG, NACHT = range(12, 18), range(0, 6)


def tabel(st, corr: pd.Series) -> pd.DataFrame:
    x = st.x
    t = pd.DataFrame({"obs": x.T_obs, "ruw": x.T_cel})
    t["cor"] = t.ruw + corr.reindex(t.index).fillna(0.0)
    t = t[t.obs.notna() & t.ruw.notna()]
    lok = t.index + pd.to_timedelta(st.lon / 15.0, unit="h")
    soort = seizoen.soort(st.lat, st.info.get("koppen"))
    jaren = list(range(CONFIG["jaren"][0], CONFIG["jaren"][1] + 1))
    dagen = lok.floor("D")
    binnen = seizoen.in_seizoen(dagen, soort, jaren)
    t, lok, dagen = t[binnen], lok[binnen], dagen[binnen]
    t["dag"], t["uur"], t["jaar"] = dagen, lok.hour, seizoen.seizoensjaar(dagen, soort)
    return t


def maten(st, corr: pd.Series, reeks="cor") -> dict:
    t = tabel(st, corr)
    j = t.groupby("jaar")[["obs", reeks]].max()
    g = t.groupby("dag")
    dm = pd.DataFrame({"n": g.size(), "obs": g.obs.max(), "e": g[reeks].max()})
    dm = dm[dm.n >= 20]
    nacht, mid = t[t.uur.isin(NACHT)], t[t.uur.isin(MIDDAG)]
    an = dm[["obs", "e"]] - dm.groupby(dm.index.to_period("M"))[["obs", "e"]].transform("mean")
    return dict(txx=float((j[reeks] - j.obs).mean()),
                dagmax_gem=float((dm.e - dm.obs).mean()),
                dagmax_mae=float((dm.e - dm.obs).abs().mean()),
                middag_mae=float((mid[reeks] - mid.obs).abs().mean()),
                nacht_mae=float((nacht[reeks] - nacht.obs).abs().mean()),
                spreiding=float(an.e.std() / an.obs.std()) if an.obs.std() > 0 else np.nan,
                dagen=int(len(dm)))


def beslis_fase4(r_ruw: dict, r_v: dict, drempel=0.3) -> str:
    d_txx = abs(r_v["txx"]) - abs(r_ruw["txx"])
    d_mae = r_v["dagmax_mae"] - r_ruw["dagmax_mae"]
    if d_txx <= -drempel and d_mae <= 0:
        return "werkt"
    if d_txx >= drempel or d_mae >= drempel:
        return "werkt niet"
    return "onbeslist"
