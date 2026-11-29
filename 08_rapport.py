#!/usr/bin/env python3
"""
08_rapport.py - make the THALASSA research report in Dutch and English
(Word), from whatever results are present in the working folder. Sections
without results are marked, and the title page then says 'Concept/Draft'.

Use:  python 08_rapport.py
Output: <werk>/rapport/THALASSA_rapport_NL.docx and THALASSA_report_EN.docx
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from thalassa import rapport  # noqa: E402
from thalassa.config import werkmap  # noqa: E402


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--werk")
    a = ap.parse_args()
    werk = werkmap(a.werk)
    uit = werk / "rapport"
    uit.mkdir(exist_ok=True)
    for taal, naam in (("nl", "THALASSA_rapport_NL.docx"), ("en", "THALASSA_report_EN.docx")):
        compleet = rapport.maak(werk, taal, uit / naam)
        print(f"{naam}: {'complete' if compleet else 'draft (not all results present)'}")


if __name__ == "__main__":
    main()
