"""What goes into the suite per zone, and how sure that is (version 1.17).

besluit(): the adoption rule of ANALYSIS_PLAN section 5b point 9 (version 1.15),
moved out of 05_fit.main() so that it can be unit-tested (independent review
of 7 December 2026). The rule itself is unchanged.

onzekerheid(): station-level uncertainty of the comparison on the test
stations, added in version 1.17 after the same review: paired differences of
the absolute TXx error per station (option minus current suite), their mean
with a bootstrap 95 % interval, the smallest difference the test stations can
detect (80 % power, two-sided 5 %), and whether the decision changes when any
one test station is left out. These numbers describe the decision; they do
not change it.
"""
from __future__ import annotations

import numpy as np
import pandas as pd

OPTIES = ("gekozen", "ongecorrigeerd")


def besluit(atx: dict, mae: dict, controle_ok, gekozen_is_geen: bool, drempel: float,
            waarschuwing_txx: float) -> dict:
    """atx: mean absolute TXx error per variant ('ongecorrigeerd', 'suite',
    'gekozen') on the test stations; mae: daily-maximum MAE per variant;
    controle_ok: True / False / None (no inland controls). An option replaces
    the suite only when its mean |TXx| is at least `drempel` smaller and its MAE
    not larger; the chosen form must also pass the inland controls; of two
    qualifying options the lower |TXx| wins. Warning when the best |TXx| stays
    above waarschuwing_txx."""
    uit, kand = {}, {}
    for opt in OPTIES:
        beter_txx = atx[opt] <= atx["suite"] - drempel
        mae_ok = mae[opt] <= mae["suite"]
        ctrl_ok = (controle_ok is not False) if (opt == "gekozen" and not gekozen_is_geen) else True
        uit[f"{opt}_txx_beter"] = bool(beter_txx)
        uit[f"{opt}_mae_niet_slechter"] = bool(mae_ok)
        if beter_txx and mae_ok and ctrl_ok:
            kand[opt] = atx[opt]
    if kand:
        best = min(kand, key=kand.get)
        uit["in_suite_vorm"] = "geen" if (best == "ongecorrigeerd" or gekozen_is_geen) else "gekozen"
    else:
        uit["in_suite_vorm"] = "suite"
    uit["waarschuwing"] = bool(min(atx[o] for o in ("ongecorrigeerd", "suite", "gekozen")) > waarschuwing_txx)
    reden = []
    if uit["in_suite_vorm"] == "suite":
        if not uit["gekozen_txx_beter"]:
            reden.append("chosen form not 0.3 C better than the suite on the warmest day")
        elif not uit["gekozen_mae_niet_slechter"]:
            reden.append("chosen form worse than the suite on the daily-maximum MAE")
        elif controle_ok is False:
            reden.append("inland controls fail")
    uit["reden_niet_overnemen"] = "; ".join(reden)
    return uit


def _bootstrap_ci(d: np.ndarray, n: int = 4000, seed: int = 2026) -> tuple:
    rng = np.random.default_rng(seed)
    if len(d) < 2:
        return (float("nan"), float("nan"))
    m = rng.choice(d, size=(n, len(d)), replace=True).mean(axis=1)
    return (float(np.percentile(m, 2.5)), float(np.percentile(m, 97.5)))


def onzekerheid(per_st: pd.DataFrame, mae_per_st: pd.DataFrame | None, controle_ok, gekozen_is_geen: bool,
                drempel: float, waarschuwing_txx: float) -> dict:
    """per_st: rows icao, variant, txx (test stations of one zone).
    mae_per_st: rows icao, variant, dagmax_mae (for the leave-one-out check;
    None skips it). Returns per option the mean paired difference of |TXx|
    against the suite, its bootstrap 95 % interval, the minimal detectable
    difference and the number of test stations; plus 'loo_wisselt': the
    stations whose removal changes in_suite_vorm."""
    t = per_st.assign(a=per_st.txx.abs()).pivot_table(index="icao", columns="variant", values="a")
    uit = {"n_toets": int(len(t))}
    for opt in OPTIES:
        if opt not in t or "suite" not in t:
            continue
        d = (t[opt] - t["suite"]).dropna().to_numpy()
        lo, hi = _bootstrap_ci(d)
        sd = float(np.std(d, ddof=1)) if len(d) > 1 else float("nan")
        uit[opt] = dict(verschil_txx=float(np.mean(d)) if len(d) else float("nan"), ci95=[lo, hi],
                        kleinst_aantoonbaar=float(2.8 * sd / np.sqrt(len(d))) if len(d) > 1 else float("nan"),
                        n=int(len(d)))
    if mae_per_st is not None and len(t) > 2:
        m = mae_per_st.pivot_table(index="icao", columns="variant", values="dagmax_mae")
        heel = besluit(t.mean().to_dict(), m.mean().to_dict(), controle_ok, gekozen_is_geen, drempel,
                       waarschuwing_txx)["in_suite_vorm"]
        wisselt = []
        for st in t.index:
            b = besluit(t.drop(index=st).mean().to_dict(), m.drop(index=st).mean().to_dict(), controle_ok,
                        gekozen_is_geen, drempel, waarschuwing_txx)["in_suite_vorm"]
            if b != heel:
                wisselt.append(f"{st} -> {b}")
        uit["loo_wisselt"] = wisselt
    return uit
