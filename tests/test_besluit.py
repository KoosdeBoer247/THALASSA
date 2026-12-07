"""Unit test of the adoption rule and the uncertainty numbers (thalassa/besluit.py, version 1.17).

Run: python tests/test_besluit.py
"""
import sys
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from thalassa import besluit as B  # noqa: E402

fouten = []


def check(naam, ok, info=""):
    print(("CHECK ok    " if ok else "CHECK FOUT  ") + naam + (f"  ({info})" if info else ""))
    if not ok:
        fouten.append(naam)


D, W = 0.3, 3.0
# 1. chosen form clearly better on the warmest day, MAE not worse, controls pass -> chosen
r = B.besluit({"ongecorrigeerd": 2.5, "suite": 2.2, "gekozen": 1.6}, {"ongecorrigeerd": 1.6, "suite": 1.5, "gekozen": 1.4},
              True, False, D, W)
check("chosen form adopted", r["in_suite_vorm"] == "gekozen" and not r["waarschuwing"], r)
# 2. better by less than the threshold -> suite, with reason
r = B.besluit({"ongecorrigeerd": 2.5, "suite": 1.35, "gekozen": 1.29}, {"ongecorrigeerd": 1.6, "suite": 1.5, "gekozen": 1.4},
              True, False, D, W)
check("not 0.3 C better -> suite", r["in_suite_vorm"] == "suite" and "0.3 C" in r["reden_niet_overnemen"])
# 3. controls fail -> suite
r = B.besluit({"ongecorrigeerd": 2.5, "suite": 2.2, "gekozen": 1.6}, {"ongecorrigeerd": 1.6, "suite": 1.5, "gekozen": 1.4},
              False, False, D, W)
check("controls fail -> suite", r["in_suite_vorm"] == "suite" and "controls" in r["reden_niet_overnemen"])
# 4. no controls do not block
r = B.besluit({"ongecorrigeerd": 2.5, "suite": 2.2, "gekozen": 1.6}, {"ongecorrigeerd": 1.6, "suite": 1.5, "gekozen": 1.4},
              None, False, D, W)
check("no controls -> not blocked", r["in_suite_vorm"] == "gekozen")
# 5. MAE worse -> suite
r = B.besluit({"ongecorrigeerd": 2.5, "suite": 2.2, "gekozen": 1.6}, {"ongecorrigeerd": 1.6, "suite": 1.5, "gekozen": 1.6},
              True, False, D, W)
check("MAE worse -> suite", r["in_suite_vorm"] == "suite" and "MAE" in r["reden_niet_overnemen"])
# 6. no correction best, with warning (cold coast)
r = B.besluit({"ongecorrigeerd": 5.55, "suite": 5.91, "gekozen": 5.80}, {"ongecorrigeerd": 2.0, "suite": 2.3, "gekozen": 2.2},
              None, False, D, W)
check("no correction wins, warning", r["in_suite_vorm"] == "geen" and r["waarschuwing"], r)
# 7. both qualify -> lower |TXx| wins
r = B.besluit({"ongecorrigeerd": 1.0, "suite": 2.0, "gekozen": 1.2}, {"ongecorrigeerd": 1.0, "suite": 1.5, "gekozen": 1.1},
              True, False, D, W)
check("both qualify, lower |TXx| wins", r["in_suite_vorm"] == "geen")

# 8. uncertainty: paired differences, CI, detectable difference, leave-one-out
rij = []
for i, (a0, a1, a2) in enumerate([(2.0, 2.0, 1.0), (3.0, 2.5, 2.4), (2.5, 2.4, 1.8), (1.0, 1.2, 1.5), (2.2, 2.0, 1.2)]):
    for v, a in (("ongecorrigeerd", a0), ("suite", a1), ("gekozen", a2)):
        rij.append(dict(icao=f"S{i}", variant=v, txx=-a, dagmax_mae=1.0 if v != "ongecorrigeerd" else 1.2))
o = B.onzekerheid(pd.DataFrame(rij), pd.DataFrame(rij), True, False, D, W)
d = np.array([1.0 - 2.0, 2.4 - 2.5, 1.8 - 2.4, 1.5 - 1.2, 1.2 - 2.0])
check("mean paired difference", abs(o["gekozen"]["verschil_txx"] - d.mean()) < 1e-12, o["gekozen"])
check("CI contains the mean and is ordered", o["gekozen"]["ci95"][0] <= d.mean() <= o["gekozen"]["ci95"][1])
check("detectable difference = 2.8 sd / sqrt(n)",
      abs(o["gekozen"]["kleinst_aantoonbaar"] - 2.8 * d.std(ddof=1) / np.sqrt(5)) < 1e-12)
check("leave-one-out list present", isinstance(o.get("loo_wisselt"), list), o.get("loo_wisselt"))

print()
if fouten:
    print(f"FAILED: {fouten}")
    sys.exit(1)
print("ALL CHECKS PASSED")
