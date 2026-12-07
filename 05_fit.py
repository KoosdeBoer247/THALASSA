#!/usr/bin/env python3
"""
05_fit.py - choose the form of the coastal correction per zone on the FIT
stations, and judge it once on the TEST stations (which play no part in the
choice). The Netherlands are not part of this: there the suite stays as it is.

Candidates per zone (rules fixed in ANALYSIS_PLAN.md):
  V0 suite                     current Thermopoulos correction
  V1 suite + D1                no correction at night at the coast
  V2 V1 + E1                   only the warmest days of the own climate
  V3 K                         no correction
  V4 V1 + f_land offset        offset fitted on a grid (thalassa_config)
  V5 V1 + island coefficient   fitted on a grid, only with islands in the fit set
  V6 V1 + offset + coefficient
Score J = mean absolute error of the daily maximum over the fit stations.
The simplest candidate wins unless a more complex one lowers J by at least
0.05 C (complexity: V0, V3 < V1 < V2 < V4, V5 < V6).

Test (test stations, coastal and island only): the chosen form against
uncorrected ERA5 with the phase-4 rule, and against the current suite
(better when its daily-maximum MAE is lower). Inland controls: the chosen
form must not make them worse than the suite by more than 0.05 C.

Use:  python 05_fit.py --suite C:/pad/thermopoulos
What goes into the suite (version 1.15, ANALYSIS_PLAN section 5b point 9):
the decision rule of the plan against the current suite on the test stations,
mean absolute TXx error at least 0.3 C smaller and daily-maximum MAE not larger
(chosen form also passes the inland controls); otherwise the suite stays.
Earlier rule, replaced: adoption ("overnemen"; ANALYSIS_PLAN section 5b point 1,
tightened in version 1.11 on 6 December 2026): the suite changes in a zone only
when, on the test stations, the chosen form (1) has a lower daily-maximum MAE
than the current suite, (2) has a daily-maximum MAE not higher than uncorrected
ERA5, and (3) passes the inland-control rule where the zone has controls.
When it is not adopted, the zone gets the better of the current suite and no
correction on the test stations (section 5b point 7, 6 December 2026); the
result is "in_suite" in the parameter file.

Output: <werk>/resultaten/fit_per_zone.csv, toets_per_station.csv,
gekozen_per_station.csv (chosen form on every coastal, island and inland
station of the zone) and <werk>/thalassa_correctiefactoren.json.
"""
from __future__ import annotations

import argparse
import datetime as dt
import hashlib
import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent))
from thalassa import besluit, maten, model, werk as wk  # noqa: E402
from thalassa.config import CONFIG, ROOT, laad_suite, werkmap  # noqa: E402

RANG = {"V0": 0, "V3": 0, "V1": 1, "V2": 2, "V4": 3, "V5": 3, "V6": 4}


def raster(a, b, s):
    return [round(v, 3) for v in np.arange(a, b + s / 2, s)]


def score(ek, stations, k):
    return float(np.mean([maten.maten(st, model.correctie(ek, st, k))["dagmax_mae"] for st in stations]))


def kies(ek, fit):
    cfg = CONFIG["fit"]
    kand = {"V0": model.Keuze(), "V1": model.Keuze(nacht="kust_uit"),
            "V2": model.Keuze(nacht="kust_uit", drempel="klimaat"), "V3": model.Keuze(geen=True)}
    J = {n: score(ek, fit, k) for n, k in kand.items()}
    deltas = raster(*cfg["delta_f_land_grid"])
    jd = {d: score(ek, fit, model.Keuze(nacht="kust_uit", f_modus=d)) for d in deltas}
    d_best = min(jd, key=jd.get)
    kand["V4"], J["V4"] = model.Keuze(nacht="kust_uit", f_modus=d_best), jd[d_best]
    eilanden = [st for st in fit if model.geometrie(ek, st)["eiland"]["eiland"]]
    if eilanden:
        cs = raster(*cfg["c_eiland_grid"])
        jc = {c: score(ek, fit, model.Keuze(nacht="kust_uit", c=c)) for c in cs}
        c_best = min(jc, key=jc.get)
        kand["V5"], J["V5"] = model.Keuze(nacht="kust_uit", c=c_best), jc[c_best]
        jdc = {(d, c): score(ek, fit, model.Keuze(nacht="kust_uit", f_modus=d, c=c))
               for d in deltas[::2] for c in cs[::2]}
        dc = min(jdc, key=jdc.get)
        kand["V6"], J["V6"] = model.Keuze(nacht="kust_uit", f_modus=dc[0], c=dc[1]), jdc[dc]
    volgorde = sorted(J, key=lambda n: (RANG[n], J[n]))
    best = volgorde[0]
    for n in volgorde[1:]:
        if RANG[n] > RANG[best] and J[n] < J[best] - cfg["complexiteit_drempel_C"]:
            best = n
        elif RANG[n] == RANG[best] and J[n] < J[best]:
            best = n
    return best, kand[best], J


def gem(ek, stations, k):
    return pd.DataFrame([maten.maten(st, model.correctie(ek, st, k)) for st in stations]).mean().to_dict()


def _onz_kolommen(o):
    """Uncertainty columns for fit_per_zone.csv (version 1.17)."""
    if not o:
        return {}
    uit = {"n_toets_onz": o.get("n_toets"), "loo_wisselt": "; ".join(o.get("loo_wisselt") or [])}
    for opt in besluit.OPTIES:
        if opt in o:
            uit[f"d_txx_{opt}"] = o[opt]["verschil_txx"]
            uit[f"d_txx_{opt}_ci_lo"], uit[f"d_txx_{opt}_ci_hi"] = o[opt]["ci95"]
            uit[f"mdd_{opt}"] = o[opt]["kleinst_aantoonbaar"]
    return uit


def _onz_tekst(u):
    o = u.get("onzekerheid")
    if not o:
        return ""
    delen = []
    for opt, naam in (("gekozen", "chosen"), ("ongecorrigeerd", "raw")):
        if opt in o:
            v = o[opt]
            delen.append(f"{naam} - suite |TXx| {v['verschil_txx']:+.2f} C (95% CI {v['ci95'][0]:+.2f} .. "
                         f"{v['ci95'][1]:+.2f}; detectable {v['kleinst_aantoonbaar']:.2f})")
    t = "\n   uncertainty (n=" + str(o.get("n_toets")) + "): " + "; ".join(delen)
    if o.get("loo_wisselt"):
        t += "\n   decision changes when leaving out: " + ", ".join(o["loo_wisselt"])
    if u.get("abs_txx_toets_ingevoerd") is not None:
        t += (f"\n   deployed form ({u.get('ingevoerde_variant')}): |TXx| {u['abs_txx_toets_ingevoerd']:.2f}; "
              f"section-5 verdict of the current suite against raw ERA5: {u.get('oordeel_suite_fase4')}")
    return t


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--suite")
    ap.add_argument("--werk")
    ap.add_argument("--stations")
    a = ap.parse_args()
    werk = werkmap(a.werk)
    ek = laad_suite(a.suite, werk / "suite_cache")
    _, sts = wk.stations(werk, a.stations)
    res = werk / "resultaten"
    res.mkdir(exist_ok=True)
    zones, rijen, per_st, alle = {}, [], [], []
    for zone in CONFIG["zones_in_onderzoek"]:
        kust = [s for s in sts if s.zone == zone and s.info.get("type") in ("kust", "eiland")]
        fit = [s for s in kust if wk.rol(s) == "fit"]
        toets = [s for s in kust if wk.rol(s) == "toets"]
        ctrl = [s for s in sts if s.zone == zone and wk.rol(s) == "controle"]
        if len(fit) < 2:
            print(f"{zone}: too few fit stations ({len(fit)}); skipped")
            continue
        naam, k_fit, J = kies(ek, fit)
        # night term (ANALYSIS_PLAN section 5b point 8, version 1.13): outside the zones in nachtterm_zones the
        # deployed form has no correction at night anywhere. All fit and test stations are THALASSA coast
        # stations, where 'kust_uit' already switches the night off, so fit and test results are unchanged;
        # only inland and lake sites differ.
        nacht_zone = zone in CONFIG.get("nachtterm_zones", ["Gematigd"])
        k = k_fit if (k_fit.geen or nacht_zone) else model.replace(k_fit, nacht="overal_uit")
        uitslag = dict(variant=naam, keuze=model.asdict(k) if hasattr(model, "asdict") else k.__dict__,
                       keuze_fit=model.asdict(k_fit), label=k.label(), J_fit=J, n_fit=len(fit), n_toets=len(toets), n_controle=len(ctrl),
                       stations_fit=[s.icao for s in fit], stations_toets=[s.icao for s in toets])
        if toets:
            r0 = gem(ek, toets, model.Keuze(geen=True))
            r1 = gem(ek, toets, model.Keuze())
            r2 = gem(ek, toets, k)
            uitslag.update(toets_ongecorrigeerd=r0, toets_suite=r1, toets_gekozen=r2,
                           oordeel_fase4=maten.beslis_fase4(r0, r2, CONFIG["beslis_drempel_C"]),
                           beter_dan_suite=bool(r2["dagmax_mae"] < r1["dagmax_mae"]))
            # version 1.17: also the deployed form 'suite by day, no correction at night' (suite_dag), which
            # goes into the suite outside the night-term zones but was never evaluated as such; and the plan's
            # own section-5 verdict of the current suite against uncorrected ERA5 (independent review, 7-12-2026)
            r1d = gem(ek, toets, model.Keuze(nacht="overal_uit"))
            uitslag.update(toets_suite_dag=r1d, oordeel_suite_fase4=maten.beslis_fase4(r0, r1, CONFIG["beslis_drempel_C"]),
                           oordeel_suite_dag_fase4=maten.beslis_fase4(r0, r1d, CONFIG["beslis_drempel_C"]))
            for st in toets:
                for vn, kz in (("ongecorrigeerd", model.Keuze(geen=True)), ("suite", model.Keuze()), ("gekozen", k),
                               ("suite_dag", model.Keuze(nacht="overal_uit"))):
                    per_st.append(dict(icao=st.icao, zone=zone, variant=vn, **maten.maten(st, model.correctie(ek, st, kz))))
        for st in [s for s in sts if s.zone == zone and s.info.get("type") in ("kust", "eiland", "landinwaarts")]:
            alle.append(dict(icao=st.icao, zone=zone, type=st.info.get("type"), rol=wk.rol(st), variant="gekozen",
                             **maten.maten(st, model.correctie(ek, st, k))))
        if ctrl:
            c1, c2 = gem(ek, ctrl, model.Keuze()), gem(ek, ctrl, k)
            uitslag.update(controle_suite=c1, controle_gekozen=c2,
                           controle_ok=bool(c2["dagmax_mae"] <= c1["dagmax_mae"] + 0.05))
        # what goes into the suite (ANALYSIS_PLAN section 5b point 9, version 1.15, author's decision of
        # 7 December 2026 after the results were known): HESTIA is a heat-warning model, so the warmest day
        # decides. The decision rule of the analysis plan (section 5) is applied against the current suite on the
        # test stations: an option replaces the suite only when its mean absolute TXx error is at least
        # beslis_drempel_C (0.3 C) smaller AND its daily-maximum MAE is not larger; the chosen form must also pass
        # the inland controls. If both the chosen form and no correction qualify, the lower absolute TXx error
        # wins. Zones whose best mean absolute TXx error stays above waarschuwing_txx_C get a warning.
        drempel = CONFIG["beslis_drempel_C"]
        ok_ctrl = uitslag.get("controle_ok")
        uitslag["controle_getoetst"] = ok_ctrl is not None
        if toets:
            t = pd.DataFrame([r for r in per_st if r["zone"] == zone])
            atx = t.assign(a=t.txx.abs()).groupby("variant").a.mean().to_dict()
            uitslag["abs_txx_toets"] = {"ongecorrigeerd": atx.get("ongecorrigeerd"), "suite": atx.get("suite"),
                                        "gekozen": atx.get("gekozen")}
            mae = {"ongecorrigeerd": r0["dagmax_mae"], "suite": r1["dagmax_mae"], "gekozen": r2["dagmax_mae"]}
            uitslag.update(besluit.besluit(atx, mae, ok_ctrl, k.geen, drempel,
                                           CONFIG.get("waarschuwing_txx_C", 3.0)))
            uitslag["abs_txx_toets"]["suite_dag"] = atx.get("suite_dag")
            uitslag["onzekerheid"] = besluit.onzekerheid(t[t.variant != "suite_dag"], t[t.variant != "suite_dag"],
                                                         ok_ctrl, k.geen, drempel,
                                                         CONFIG.get("waarschuwing_txx_C", 3.0))
        else:
            uitslag.update(in_suite_vorm="suite", waarschuwing=False, reden_niet_overnemen="no test stations")
        # the chosen form counts as adopted also when it is 'no correction' (V3) and no correction goes in
        uitslag["overnemen"] = uitslag["in_suite_vorm"] == "gekozen" or (k.geen and uitslag["in_suite_vorm"] == "geen")
        uitslag["in_suite"] = {"gekozen": uitslag["label"], "geen": "geen correctie",
                               "suite": "suite (ongewijzigd)"}[uitslag["in_suite_vorm"]]
        if uitslag["in_suite_vorm"] == "suite" and not nacht_zone:
            uitslag["in_suite"] = "suite overdag, 's nachts geen correctie (nacht=overal_uit)"
        # version 1.17: the numbers of the form that actually goes into the suite
        ingevoerd = {"gekozen": "gekozen", "geen": "ongecorrigeerd",
                     "suite": "suite" if nacht_zone else "suite_dag"}[uitslag["in_suite_vorm"]]
        uitslag["ingevoerde_variant"] = ingevoerd
        if toets:
            uitslag["abs_txx_toets_ingevoerd"] = (uitslag.get("abs_txx_toets") or {}).get(ingevoerd)
            uitslag["toets_ingevoerd"] = {"gekozen": uitslag.get("toets_gekozen"),
                                          "ongecorrigeerd": uitslag.get("toets_ongecorrigeerd"),
                                          "suite": uitslag.get("toets_suite"),
                                          "suite_dag": uitslag.get("toets_suite_dag")}[ingevoerd]
        zones[zone] = uitslag
        rijen.append(dict(zone=zone, variant=naam, label=k.label(), **{f"J_{n}": v for n, v in J.items()},
                          oordeel_fase4=uitslag.get("oordeel_fase4"), beter_dan_suite=uitslag.get("beter_dan_suite"),
                          controle_ok=uitslag.get("controle_ok"), overnemen=uitslag.get("overnemen"),
                          abs_txx_toets_ruw=(uitslag.get("abs_txx_toets") or {}).get("ongecorrigeerd"),
                          abs_txx_toets_suite=(uitslag.get("abs_txx_toets") or {}).get("suite"),
                          abs_txx_toets_gekozen=(uitslag.get("abs_txx_toets") or {}).get("gekozen"),
                          waarschuwing=uitslag.get("waarschuwing"),
                          mae_toets_ruw=(uitslag.get("toets_ongecorrigeerd") or {}).get("dagmax_mae"),
                          mae_toets_suite=(uitslag.get("toets_suite") or {}).get("dagmax_mae"),
                          mae_toets_gekozen=(uitslag.get("toets_gekozen") or {}).get("dagmax_mae"),
                          reden_niet_overnemen=uitslag.get("reden_niet_overnemen"),
                          in_suite=uitslag.get("in_suite"),
                          abs_txx_toets_ingevoerd=uitslag.get("abs_txx_toets_ingevoerd"),
                          mae_toets_ingevoerd=(uitslag.get("toets_ingevoerd") or {}).get("dagmax_mae"),
                          oordeel_suite_fase4=uitslag.get("oordeel_suite_fase4"),
                          **_onz_kolommen(uitslag.get("onzekerheid"))))
        def _m(x):
            return f"{x['dagmax_mae']:.2f}" if x else "-"
        ctrl_txt = {True: "pass", False: "FAIL", None: "no controls"}[ok_ctrl]
        a = uitslag.get("abs_txx_toets") or {}

        def _a(v):
            return f"{a[v]:.2f}" if a.get(v) is not None else "-"
        print(f"{zone}: {naam} ({k.label()})\n   test |TXx| raw {_a('ongecorrigeerd')} / suite {_a('suite')} / chosen "
              f"{_a('gekozen')}; MAE raw {_m(uitslag.get('toets_ongecorrigeerd'))} / suite "
              f"{_m(uitslag.get('toets_suite'))} / chosen {_m(uitslag.get('toets_gekozen'))}; inland controls: {ctrl_txt}"
              + ("; WARNING: ERA5 unreliable on the warmest day" if uitslag.get("waarschuwing") else "")
              + f"\n   adopted: {uitslag.get('overnemen')}"
              + (f" ({uitslag['reden_niet_overnemen']})" if uitslag.get("reden_niet_overnemen") else "")
              + f"\n   in the suite: {uitslag['in_suite']}"
              + _onz_tekst(uitslag))
    pd.DataFrame(rijen).round(3).to_csv(res / "fit_per_zone.csv", index=False)
    pd.DataFrame(per_st).round(3).to_csv(res / "toets_per_station.csv", index=False)
    pd.DataFrame(alle).round(3).to_csv(res / "gekozen_per_station.csv", index=False)
    sha = hashlib.sha256((ROOT / "thalassa" / "model.py").read_bytes()).hexdigest()[:16]
    pakket = dict(
        _beschrijving=("THALASSA correction factors per climate zone for the ERA5 coastal correction of the "
                       "Thermopoulos suite. Not used by the suite until the author approves. "
                       "The Netherlands: unchanged (current suite)."),
        gemaakt=dt.datetime.now().isoformat(timespec="seconds"), model_sha256=sha,
        suite_params_sha256=hashlib.sha256(json.dumps(ek.PARAMS, sort_keys=True, default=str).encode()).hexdigest()[:16],
        Nederland=dict(variant="suite", label="suite (ongewijzigd)"),
        zones=zones)
    (werk / "thalassa_correctiefactoren.json").write_text(json.dumps(pakket, indent=2, default=float), encoding="utf-8")
    print(f"\nParameter file: {(werk / 'thalassa_correctiefactoren.json').resolve()}")


if __name__ == "__main__":
    main()
