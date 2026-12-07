"""Checks of the sun-phase timing and the night factor (version 1.16, ANALYSIS_PLAN 6d). Offline."""
import sys
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from thalassa import model as m  # noqa: E402

fout = []


def check(naam, ok, info=""):
    print(f"{'OK  ' if ok else 'FAIL'} {naam} {info}")
    if not ok:
        fout.append(naam)


hn = m._nl_half_dag()
noon_nl = 12.0 - m.NL_REF_LON / 15.0
check("Dutch mean half day 7-8.5 h (May-Sep, 52.1 N)", 7.0 < hn < 8.5, f"{hn:.2f} h")
# local solar noon maps to Dutch solar noon; sunrise to Dutch sunrise; midnight-between to Dutch night middle
for lat, lon, dag in [(3.1, 101.5, "2021-07-01"), (-33.9, 151.2, "2021-01-15"), (37.6, -122.4, "2021-08-01"),
                      (52.1, 5.0, "2021-06-21"), (-23.0, -43.2, "2021-12-01")]:
    d = pd.Timestamp(dag)
    eot, half = m._zon_dag([d.dayofyear], lat)
    noon_utc = 12.0 - lon / 15.0 - eot[0]
    for naam, t, verwacht in (("noon", noon_utc, noon_nl), ("sunrise+1min", noon_utc - half[0] + 1 / 60, noon_nl - hn),
                              ("sunset+1min", noon_utc + half[0] + 1 / 60, noon_nl + hn)):
        ts = d + pd.Timedelta(hours=float(t))
        u = m.zon_uur_nl(pd.DatetimeIndex([ts]), lat, lon)[0]
        dif = (u - verwacht + 12) % 24 - 12
        check(f"{naam} {lat},{lon} {dag}", abs(dif) < 0.15, f"{u:.2f} vs {verwacht:.2f}")
# polar night gives NaN (falls back to the clock hour in the model)
u = m.zon_uur_nl(pd.DatetimeIndex([pd.Timestamp("2021-12-21 12:00")]), 75.0, 15.0)[0]
check("polar night NaN", np.isnan(u))
# default Keuze unchanged
k = m.Keuze()
check("default fase 'klok', nacht_factor None", k.fase == "klok" and k.nacht_factor is None and k.label() == "suite")
print("ALL ZONNEFASE CHECKS PASSED" if not fout else f"FAILED: {fout}")
sys.exit(1 if fout else 0)
