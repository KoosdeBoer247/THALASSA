#!/usr/bin/env python3
"""
06_meren.py - does a land-sea mask with large lakes improve the correction
at lake stations? The suite's mask (global-land-mask) sees Lake Michigan,
Lake Victoria and other large inland lakes as land. Here the same suite
correction is computed twice: with the suite's mask, and with Natural Earth
lakes (scalerank <= 5) added as water, which changes the land fetch F, the
land fraction of the cell and the island test.

Decision (fixed in ANALYSIS_PLAN.md): the lake mask "helps" when, averaged
over the lake stations, the daily-maximum MAE is lower and the TXx error is
not more than 0.3 C larger than with the suite's mask.

Use:  python 06_meren.py --suite C:/pad/thermopoulos
Output: <werk>/resultaten/meren_per_station.csv, verslag_06.txt
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent))
from thalassa import geo, maten, model, werk as wk  # noqa: E402
from thalassa.config import laad_suite, werkmap  # noqa: E402


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--suite")
    ap.add_argument("--werk")
    ap.add_argument("--stations")
    a = ap.parse_args()
    werk = werkmap(a.werk)
    ek = laad_suite(a.suite, werk / "suite_cache")
    _, sts = wk.stations(werk, a.stations)
    meren = geo.Meren()
    rijen = []
    for st in [s for s in sts if s.info.get("type") == "meer"]:
        for naam, k in (("ongecorrigeerd", model.Keuze(geen=True)), ("suite, kaart zonder meren", model.Keuze()),
                        ("suite, kaart met meren", model.Keuze(meren=True))):
            m = maten.maten(st, model.correctie(ek, st, k, meren_obj=meren))
            rijen.append(dict(icao=st.icao, meer=st.info.get("meer"), variant=naam, **m))
    res = werk / "resultaten"
    res.mkdir(exist_ok=True)
    if not rijen:
        print("No lake stations fetched.")
        return
    df = pd.DataFrame(rijen)
    df.round(3).to_csv(res / "meren_per_station.csv", index=False)
    z = df.groupby("variant").mean(numeric_only=True)
    a_, b_ = z.loc["suite, kaart zonder meren"], z.loc["suite, kaart met meren"]
    helpt = (b_.dagmax_mae < a_.dagmax_mae) and (abs(b_.txx) <= abs(a_.txx) + 0.3)
    tekst = (z.round(2).to_string() + f"\n\nLake mask helps: {'yes' if helpt else 'no'} "
             f"(n={df.icao.nunique()} lake stations)")
    (res / "verslag_06.txt").write_text(tekst, encoding="utf-8")
    print(tekst)


if __name__ == "__main__":
    main()
