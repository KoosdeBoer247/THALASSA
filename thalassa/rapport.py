"""Word report (Dutch and English) built from the THALASSA results.

Every number in the report comes from the result files; a section whose
results are not there yet says so, and the title page then reads 'Concept'.
"""
from __future__ import annotations

import datetime as dt
import json
from pathlib import Path

import numpy as np
import pandas as pd
from scipy.stats import norm

from .config import CONFIG

ZONE_EN = {"Tropen": "Tropical", "Subtropen": "Subtropical", "Mediterraan": "Mediterranean",
           "Droog": "Arid", "Koude kust": "Cold (upwelling) coast", "Gematigd": "Temperate",
           "Woestijnkust": "Arid"}
ROL_EN = {"fit": "fit", "toets": "test", "controle": "inland control", "meer": "lake"}


def z(zone, taal):
    return zone if taal == "nl" else ZONE_EN.get(zone, zone)


def f2(v, n=2):
    try:
        if v is None or (isinstance(v, float) and not np.isfinite(v)):
            return "–"
        s = f"{float(v):+.{n}f}" if n else f"{float(v):.0f}"
        return s
    except (TypeError, ValueError):
        return str(v)


def g2(v, n=2):
    try:
        return f"{float(v):.{n}f}"
    except (TypeError, ValueError):
        return "–"


class Bron:
    """Loads whatever results exist."""

    def __init__(self, werk: Path):
        r = werk / "resultaten"
        self.werk = werk

        def lees(p):
            return pd.read_csv(p) if p.exists() else None
        self.stations = lees(werk / "selectie" / "thalassa_stations.csv")
        self.kaart = werk / "selectie" / "kaart_wereld.png"
        self.basis = lees(r / "basis_per_station.csv")
        self.stap1 = lees(r / "toets_stap1.csv")
        self.diag = lees(r / "diagnose_per_station.csv")
        self.fit = lees(r / "fit_per_zone.csv")
        self.meren = lees(r / "meren_per_station.csv")
        self.knmi = lees(r / "knmi_per_station.csv")
        p = werk / "thalassa_correctiefactoren.json"
        self.factoren = json.loads(p.read_text(encoding="utf-8")) if p.exists() else None
        self.knmi_fig = sorted(r.glob("knmi_txx_*.png"))
        self.compleet = all(v is not None for v in (self.basis, self.fit, self.factoren, self.knmi, self.meren))


T = {
    "titel": {"nl": "ERA5 aan de kust", "en": "ERA5 at the coast"},
    "ondertitel": {"nl": "Onderzoek naar de vorm van de kustcorrectie per klimaatzone, met gevolgen voor de Thermopoulos-suite",
                   "en": "A study of the form of the coastal correction per climate zone, with consequences for the Thermopoulos suite"},
    "concept": {"nl": "CONCEPT – nog niet alle uitkomsten zijn beschikbaar; secties zonder uitkomsten zijn gemarkeerd.",
                "en": "DRAFT – not all results are available yet; sections without results are marked."},
    "nog_niet": {"nl": "Nog niet beschikbaar: deze stap is nog niet gedraaid.",
                 "en": "Not yet available: this step has not been run yet."},
}


def _normaal_voorbeeld():
    s_w, s_e, mu, d, thr = 3.0, 2.0, 24.0, 1.0, 30.0
    out = {}
    for naam, s in (("w", s_w), ("e", s_e)):
        p0, p1 = norm.sf(thr, mu, s), norm.sf(thr, mu + d, s)
        out[naam] = (p0 * 100, p1 * 100, p1 / p0, mu + norm.isf(0.01) * s)
    return out


def formule_png(pad: Path):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    fig = plt.figure(figsize=(9, 1.1))
    fig.text(0.02, 0.35, r"$T = T_{cel} + g_d\,\left[\,w(F)\,\left(T_{land} + f_{land} - T_{cel}\right) + c\,G\,\right]$",
             fontsize=24)
    fig.savefig(pad, dpi=200, bbox_inches="tight")
    plt.close(fig)


def maak(werk: Path, taal: str, uit: Path):
    from docx import Document
    from docx.enum.text import WD_ALIGN_PARAGRAPH
    from docx.oxml.ns import qn
    from docx.shared import Cm, Pt, RGBColor

    b = Bron(werk)
    d = Document()
    st = d.styles["Normal"]
    groot = taal == "nl"           # the Dutch report is the author's own reading copy: larger type
    st.font.name, st.font.size = "Calibri", Pt(14 if groot else 12)
    st.element.rPr.rFonts.set(qn("w:eastAsia"), "Calibri")
    for lvl, size in (((1, 20), (2, 16), (3, 14.5)) if groot else ((1, 18), (2, 14), (3, 12.5))):
        h = d.styles[f"Heading {lvl}"]
        h.font.name, h.font.size, h.font.bold = "Calibri", Pt(size), True
        h.font.color.rgb = RGBColor(0x1F, 0x3A, 0x5F)
        h.paragraph_format.keep_with_next = True
        h.paragraph_format.space_before, h.paragraph_format.space_after = Pt(14 if lvl == 1 else 10), Pt(6)
    for s in d.sections:
        s.left_margin = s.right_margin = Cm(2.3)
        s.top_margin = s.bottom_margin = Cm(2.2)

    nl = taal == "nl"

    def L(n, e):
        return n if nl else e

    def kop(t, n=1):
        d.add_heading(t, level=n)

    def p(t, vet=False, cursief=False):
        par = d.add_paragraph()
        r = par.add_run(t)
        r.bold, r.italic = vet, cursief
        return par

    def punt(t):
        d.add_paragraph(t, style="List Bullet")

    def tabel(kop_, rijen, breedtes=None):
        t = d.add_table(rows=1, cols=len(kop_))
        t.style = "Light Grid Accent 1"
        for i, k in enumerate(kop_):
            c = t.rows[0].cells[i]
            c.text = ""
            c.paragraphs[0].add_run(str(k)).bold = True
        for r in rijen:
            cells = t.add_row().cells
            for i, v in enumerate(r):
                cells[i].text = str(v)
        for row in t.rows:
            for c in row.cells:
                for par in c.paragraphs:
                    for run in par.runs:
                        run.font.size = Pt(12 if groot else 10.5)
        if breedtes:
            for row in t.rows:
                for i, w in enumerate(breedtes):
                    row.cells[i].width = Cm(w)
        d.add_paragraph()
        return t

    def figuur(pad: Path, onderschrift: str, breedte=16):
        if pad and Path(pad).exists():
            d.add_picture(str(pad), width=Cm(breedte))
            d.paragraphs[-1].alignment = WD_ALIGN_PARAGRAPH.CENTER
            c = p(onderschrift, cursief=True)
            c.alignment = WD_ALIGN_PARAGRAPH.CENTER

    # ---------------------------------------------------------- title page
    t = d.add_paragraph()
    t.alignment = WD_ALIGN_PARAGRAPH.CENTER
    r = t.add_run("THALASSA")
    r.bold, r.font.size = True, Pt(30)
    r.font.color.rgb = RGBColor(0x1F, 0x3A, 0x5F)
    t = d.add_paragraph()
    t.alignment = WD_ALIGN_PARAGRAPH.CENTER
    t.add_run("Temperature & Heat Accuracy at Lakes And Seashores: Station Assessment").italic = True
    t = d.add_paragraph()
    t.alignment = WD_ALIGN_PARAGRAPH.CENTER
    r = t.add_run(T["titel"][taal])
    r.bold, r.font.size = True, Pt(22)
    t = d.add_paragraph()
    t.alignment = WD_ALIGN_PARAGRAPH.CENTER
    t.add_run(T["ondertitel"][taal]).font.size = Pt(14)
    t = d.add_paragraph()
    t.alignment = WD_ALIGN_PARAGRAPH.CENTER
    t.add_run(f"Koos de Boer – {dt.date.today():%d-%m-%Y}").font.size = Pt(13)
    if not b.compleet:
        t = d.add_paragraph()
        t.alignment = WD_ALIGN_PARAGRAPH.CENTER
        r = t.add_run(T["concept"][taal])
        r.bold, r.font.color.rgb = True, RGBColor(0xB0, 0x30, 0x30)
    d.add_page_break()

    # ------------------------------------------------------------- summary
    kop(L("Samenvatting", "Summary"))
    for zin in samenvatting(b, taal):
        punt(zin)

    # ---------------------------------------------------------- background
    kop(L("Aanleiding", "Background"))
    p(L("ERA5 is de meest gebruikte reanalyse van het weer. Een rastercel van ongeveer 10 tot 30 km middelt land en zee. "
        "Aan de kust is ERA5 daardoor op hete dagen vaak te koel: de zee dempt de dagelijkse opwarming in de cel, terwijl "
        "een weerstation aan de kust de hitte van het land wel meet. Voor de Thermopoulos-suite, die de hittebelasting van "
        "mensen berekent, telt juist het niveau van de hitte.",
        "ERA5 is the most widely used weather reanalysis. A grid cell of roughly 10 to 30 km averages land and sea. "
        "At the coast ERA5 is therefore often too cool on hot days: the sea damps the daily warming in the cell, while a "
        "coastal weather station does measure the heat of the land. For the Thermopoulos suite, which computes human heat "
        "strain, it is precisely the level of the heat that matters."))
    p(L("De suite bevat sinds november 2026 een kustcorrectie, gefit op Nederlandse stations. Dit onderzoek toetst die "
        "correctie wereldwijd en zoekt per klimaatzone de beste vorm. Voor Nederland blijft de correctie ongewijzigd.",
        "Since November 2026 the suite contains a coastal correction fitted on Dutch stations. This study tests that "
        "correction worldwide and looks for the best form per climate zone. For the Netherlands the correction stays as it is."))

    # --------------------------------------------------------------- model
    kop(L("Het model", "The model"))
    fp = werk / "resultaten" / "_formule.png"
    fp.parent.mkdir(parents=True, exist_ok=True)
    formule_png(fp)
    d.add_picture(str(fp), width=Cm(14))
    d.paragraphs[-1].alignment = WD_ALIGN_PARAGRAPH.CENTER
    for zin in (L("T_cel: ERA5-temperatuur van de cel bij het station; T_land: gemiddelde van de landcellen binnen 30 km, "
                  "op de hoogte van de stationscel gebracht.",
                  "T_cel: ERA5 temperature of the station's cell; T_land: mean of the land cells within 30 km, brought "
                  "to the height of the station's cell."),
                L("w(F): mengfactor, groeit met de afstand F die de lucht over land aflegt voordat ze het station bereikt.",
                  "w(F): mixing weight, growing with the distance F the air travels over land before it reaches the station."),
                L("f_land: uurlijkse correctie van de landcellen zelf (regressie op Nederlandse stations).",
                  "f_land: hourly correction of the land cells themselves (regression on Dutch stations)."),
                L("c·G: eilandterm, alleen op smalle eilanden, evenredig met de zonnestraling.",
                  "c·G: island term, only on narrow islands, proportional to solar radiation."),
                L("g_d: daggewicht, van 0 bij een daglandmaximum van 20 °C naar 1 bij 24 °C.",
                  "g_d: day weight, from 0 at a daily land maximum of 20 °C to 1 at 24 °C.")):
        punt(zin)

    # ----------------------------------------------------------- stations
    kop(L("Data en stationsselectie", "Data and station selection"))
    p(L("Waarnemingen: uurdata van NOAA (ISD-Lite) van vliegveldstations, vijf seizoenen 2018–2022: mei–september "
        "op het noordelijk halfrond; november–maart op het zuidelijk, als één zomer (seizoen 2018 = november 2017 – maart "
        "2018); het hele jaar in de tropen (Köppen A). ERA5: Open-Meteo, era5_seamless, opgehaald zoals de "
        "suite dat doet.",
        "Observations: hourly NOAA data (ISD-Lite) from airport stations, five seasons 2018–2022: May–September in "
        "the northern hemisphere; November–March in the southern, as one summer (season 2018 = November 2017 – March "
        "2018); the whole year in the tropics (Köppen A). ERA5: Open-Meteo, era5_seamless, fetched the way the "
        "suite fetches it."))
    for zin in (L("Kandidaten: alle NOAA-stations met een ICAO-code die de hele periode actief zijn, buiten Nederland.",
                  "Candidates: all NOAA stations with an ICAO code, active over the whole period, outside the Netherlands."),
                L(f"Type: kust (zee binnen {CONFIG['kust_max_km']:.0f} km), meer (groot meer binnen {CONFIG['meer_max_km']:.0f} km, "
                  f"zee verder dan {CONFIG['meer_min_zee_km']:.0f} km), landinwaarts (zee op {CONFIG['landinwaarts_km'][0]:.0f}–"
                  f"{CONFIG['landinwaarts_km'][1]:.0f} km).",
                  f"Type: coast (sea within {CONFIG['kust_max_km']:.0f} km), lake (large lake within {CONFIG['meer_max_km']:.0f} km, "
                  f"sea farther than {CONFIG['meer_min_zee_km']:.0f} km), inland (sea at {CONFIG['landinwaarts_km'][0]:.0f}–"
                  f"{CONFIG['landinwaarts_km'][1]:.0f} km)."),
                L("Zone: Köppen-klasse uit de kaart van Beck e.a. (2023); kuststations in een gebied met koud opwellend "
                  "zeewater (Californië, Humboldt, Benguela, Canarische stroom) vormen de zone koude kust.",
                  "Zone: Köppen class from the map of Beck et al. (2023); coastal stations in an area of cold upwelling "
                  "water (California, Humboldt, Benguela, Canary current) form the cold-coast zone."),
                L(f"Per zone {CONFIG['doel_per_zone']} stations, zo verspreid mogelijk over de wereld (telkens het station het verst "
                  f"van de al gekozen stations, hoogstens {CONFIG['max_per_regioblok']} per blok van {CONFIG['regioblok_graden']}°), "
                  "alleen als de uurdata compleet genoeg zijn.",
                  f"Per zone {CONFIG['doel_per_zone']} stations, spread over the world as far as possible (each time the station "
                  f"farthest from those already chosen, at most {CONFIG['max_per_regioblok']} per {CONFIG['regioblok_graden']}° "
                  "block), only when the hourly data are complete enough."),
                L("Fit- en toetsstations: hele regioblokken gaan naar de fit- of de toetsgroep, zodat toetsstations niet naast "
                  "fitstations liggen.",
                  "Fit and test stations: whole region blocks go to the fit or the test group, so test stations do not lie next "
                  "to fit stations.")):
        punt(zin)
    if b.stations is not None:
        s = b.stations.copy()
        s["rol_k"] = s.rol.astype(str).str.split(" ").str[0]
        ct = pd.crosstab(s.zone.fillna("-"), s.rol_k)
        tabel([L("Zone", "Zone")] + [r if nl else ROL_EN.get(r, r) for r in ct.columns],
              [[z(i, taal)] + [int(v) for v in ct.loc[i]] for i in ct.index])
    figuur(b.kaart, L("Figuur 1. Stations (kleur = zone, vorm = rol).", "Figure 1. Stations (colour = zone, shape = role)."))

    # ------------------------------------------------------------ methods
    kop(L("Werkwijze", "Methods"))
    for zin in (L("Maten (fout = ERA5 − meting): TXx-fout (hoogste temperatuur per seizoen), gemiddelde en gemiddelde "
                  "absolute fout (MAE) van het dagmaximum, MAE 's middags (12–17 uur) en 's nachts (0–5 uur) in lokale "
                  "zonnetijd, en de spreiding (dag-op-dagspreiding van het dagmaximum, ERA5 gedeeld door meting).",
                  "Measures (error = ERA5 − observation): TXx error (highest temperature per season), mean and mean "
                  "absolute error (MAE) of the daily maximum, MAE in the afternoon (12–17 h) and at night (0–5 h) in local "
                  "solar time, and the spread (day-to-day spread of the daily maximum, ERA5 divided by observation)."),
                L("Beslisregel: een correctie werkt als de absolute TXx-fout minstens 0,3 °C kleiner wordt en de MAE van het "
                  "dagmaximum niet groter (0,3 °C is de helft van de Nederlandse ruisvloer).",
                  "Decision rule: a correction works when the absolute TXx error becomes at least 0.3 °C smaller and the MAE of the "
                  "daily maximum does not grow (0.3 °C is half the Dutch noise floor)."),
                L("Vorm per zone: gekozen op de fitstations uit zeven kandidaten (huidige suite; 's nachts geen correctie aan de "
                  "kust; alleen de warmste dagen van het eigen klimaat; geen correctie; een verschuiving van f_land; een eigen "
                  "eilandcoëfficiënt; die twee samen), daarna één keer beoordeeld op de toetsstations.",
                  "Form per zone: chosen on the fit stations from seven candidates (current suite; no correction at night at the "
                  "coast; only the warmest days of the own climate; no correction; an offset of f_land; an own island "
                  "coefficient; those two together), then judged once on the test stations."),
                L("Alle regels zijn vastgelegd, met checksums, voordat de gegevens werden opgehaald.",
                  "All rules were fixed, with checksums, before the data were fetched.")):
        punt(zin)

    # ------------------------------------------------------------ results
    kop(L("Resultaten", "Results"))
    kop(L("De huidige correctie per zone", "The current correction per zone"), 2)
    if b.basis is not None:
        g = b.basis.groupby(["zone", "variant"]).mean(numeric_only=True)
        rijen = []
        for zone in g.index.get_level_values(0).unique():
            r0, r1 = g.loc[(zone, "ongecorrigeerd")], g.loc[(zone, "suite nu")]
            n = b.basis[b.basis.zone == zone].icao.nunique()
            rijen.append([z(zone, taal), n, f2(r0.txx), f2(r1.txx), g2(r0.dagmax_mae), g2(r1.dagmax_mae),
                          g2(r0.nacht_mae), g2(r1.nacht_mae), g2(r0.spreiding)])
        tabel([L("Zone", "Zone"), "n", L("TXx ruw", "TXx raw"), "TXx suite", L("MAE ruw", "MAE raw"), "MAE suite",
               L("Nacht ruw", "Night raw"), L("Nacht suite", "Night suite"), L("Spreiding", "Spread")], rijen)
        p(L("Gemiddelden per zone in °C; spreiding: ERA5 ongecorrigeerd gedeeld door meting (1 = gelijk).",
            "Means per zone in °C; spread: uncorrected ERA5 divided by observation (1 = equal)."), cursief=True)
    else:
        p(T["nog_niet"][taal], cursief=True)

    kop(L("Toets van de drie vaste regels (stap 1)", "Test of the three fixed rules (step 1)"), 2)
    if b.stap1 is not None:
        g = b.stap1.groupby(["zone", "variant"]).mean(numeric_only=True)
        rijen = [[z(zone, taal), g2(g.loc[(zone, "suite nu")].dagmax_mae), g2(g.loc[(zone, "voorstel")].dagmax_mae),
                  g2(g.loc[(zone, "suite nu")].nacht_mae), g2(g.loc[(zone, "voorstel")].nacht_mae)]
                 for zone in g.index.get_level_values(0).unique()]
        tabel([L("Zone", "Zone"), "MAE suite", L("MAE voorstel", "MAE proposal"), L("Nacht suite", "Night suite"),
               L("Nacht voorstel", "Night proposal")], rijen)
    else:
        p(T["nog_niet"][taal], cursief=True)

    kop(L("Waar de afwijkingen vandaan komen", "Where the deviations come from"), 2)
    if b.diag is not None:
        g = b.diag.groupby("zone").mean(numeric_only=True)
        rijen = [[z(i, taal), g2(r.spreiding_ruw), g2(r.spreiding_suite), f2(r.middag_fout_Tcel), f2(r.middag_fout_Tland),
                  f2(r.middag_landterm), f2(r.middag_eilandterm), f2(r.nacht_landterm)] for i, r in g.iterrows()]
        tabel([L("Zone", "Zone"), L("Spreiding ruw", "Spread raw"), L("Spreiding suite", "Spread suite"),
               L("Middag fout T_cel", "Afternoon error T_cel"), L("Middag fout T_land", "Afternoon error T_land"),
               L("Landterm", "Land term"), L("Eilandterm", "Island term"), L("Nacht landterm", "Night land term")], rijen)
        p(L("Gemiddelden in °C, lokale zonnetijd. Een grote fout van T_land wijst op landcellen in een ander klimaat of op "
            "een andere hoogte dan het station.",
            "Means in °C, local solar time. A large error of T_land points to land cells in a different climate or at a "
            "different height than the station."), cursief=True)
    else:
        p(T["nog_niet"][taal], cursief=True)

    kop(L("De vorm van de correctie per zone", "The form of the correction per zone"), 2)
    if b.factoren is not None:
        rijen = []
        for zone, u in b.factoren["zones"].items():
            tg, ts, t0 = u.get("toets_gekozen", {}), u.get("toets_suite", {}), u.get("toets_ongecorrigeerd", {})
            rijen.append([z(zone, taal), u["variant"], u["label"], u["n_fit"], u["n_toets"], f2(t0.get("txx")),
                          f2(tg.get("txx")), g2(ts.get("dagmax_mae")), g2(tg.get("dagmax_mae")),
                          u.get("oordeel_fase4", "–")])
        tabel([L("Zone", "Zone"), "", L("Vorm", "Form"), "fit", L("toets", "test"), L("TXx ruw", "TXx raw"),
               L("TXx gekozen", "TXx chosen"), "MAE suite", L("MAE gekozen", "MAE chosen"), L("Oordeel", "Verdict")], rijen)
        p(L("Alle getallen voor de toetsstations, die niet meetelden bij de keuze.",
            "All numbers for the test stations, which played no part in the choice."), cursief=True)
    else:
        p(T["nog_niet"][taal], cursief=True)

    kop(L("Grote binnenmeren", "Large inland lakes"), 2)
    if b.meren is not None:
        g = b.meren.groupby("variant").mean(numeric_only=True)
        tabel([L("Variant", "Variant"), "TXx", "MAE", L("Nacht", "Night")],
              [[i, f2(r.txx), g2(r.dagmax_mae), g2(r.nacht_mae)] for i, r in g.iterrows()])
    else:
        p(T["nog_niet"][taal], cursief=True)

    kop(L("Lange reeksen: ERA5 tegen KNMI", "Long series: ERA5 against KNMI"), 2)
    if b.knmi is not None:
        tabel([L("Station", "Station"), L("Spreiding", "Spread"), L("Trend TXx station", "TXx trend station"),
               L("Trend TXx ERA5", "TXx trend ERA5"), L("Gedrag", "Behaviour"), L("MAE ruw", "MAE raw"),
               "MAE QM", "MAE QDM"],
              [[r.naam, g2(r.spreiding), f2(r.trend_txx_obs), f2(r.trend_txx_era5), r.gedrag, g2(r.ruw_mae),
                g2(r.qm_mae), g2(r.qdm_mae)] for _, r in b.knmi.iterrows()])
        p(L("Trends in °C per decennium (Theil-Sen, mei–september 1951–2025). MAE: TXx 1991–2025 na GEV-mapping "
            "gefit op 1951–1990 (QM: gewone mapping, QDM: trendbehoudend).",
            "Trends in °C per decade (Theil-Sen, May–September 1951–2025). MAE: TXx 1991–2025 after GEV mapping "
            "fitted on 1951–1990 (QM: standard mapping, QDM: trend-preserving)."), cursief=True)
        for f in b.knmi_fig[:2]:
            figuur(f, f.stem.replace("knmi_txx_", L("Figuur: TXx per zomer, station ", "Figure: TXx per summer, station ")))
    else:
        p(T["nog_niet"][taal], cursief=True)

    # ------------------------------------------------------- factor table
    kop(L("Correctiefactoren", "Correction factors"))
    p(L("Het parameterbestand thalassa_correctiefactoren.json bevat per zone de gekozen vorm. De suite gebruikt het pas na "
        "goedkeuring van de auteur. Nederland: ongewijzigd (huidige suite).",
        "The parameter file thalassa_correctiefactoren.json holds the chosen form per zone. The suite uses it only after the "
        "author approves. The Netherlands: unchanged (current suite)."))
    if b.factoren is not None:
        rijen = []
        for zone, u in b.factoren["zones"].items():
            k = u["keuze"]
            ja, nee = L("ja", "yes"), L("nee", "no")
            rijen.append([z(zone, taal), u["variant"], ja if k.get("nacht") == "kust_uit" else nee,
                          k.get("drempel"), str(k.get("f_modus")), "suite" if k.get("c") is None else g2(k.get("c")),
                          ja if k.get("geen") else nee])
        tabel([L("Zone", "Zone"), "", L("Nacht uit (kust)", "Night off (coast)"), L("Drempel", "Threshold"),
               "f_land", L("Eiland c", "Island c"), L("Geen correctie", "No correction")], rijen)
    else:
        p(T["nog_niet"][taal], cursief=True)

    # ---------------------------------------------------- narrow spread
    kop(L("Wat een te smalle verdeling betekent", "What a too narrow distribution means"))
    v = _normaal_voorbeeld()
    p(L("ERA5 heeft bij hitte minder spreiding dan de metingen. Rekenvoorbeeld met een normale verdeling: gemiddeld "
        "dagmaximum 24 °C, drempel 30 °C, 1 °C opwarming.",
        "ERA5 has less spread in heat than the observations. Worked example with a normal distribution: mean daily maximum "
        "24 °C, threshold 30 °C, 1 °C warming."))
    tabel(["", L("Werkelijk (spreiding 3 °C)", "Real (spread 3 °C)"), L("ERA5 (spreiding 2 °C)", "ERA5 (spread 2 °C)")],
          [[L("Kans > 30 °C nu", "Chance > 30 °C now"), f"{v['w'][0]:.2f}%", f"{v['e'][0]:.2f}%"],
           [L("Kans na 1 °C opwarming", "Chance after 1 °C warming"), f"{v['w'][1]:.2f}%", f"{v['e'][1]:.2f}%"],
           [L("Kansverhouding", "Probability ratio"), f"{v['w'][2]:.1f}×", f"{v['e'][2]:.1f}×"],
           [L("1-op-100-dag", "1-in-100 day"), f"{v['w'][3]:.1f} °C", f"{v['e'][3]:.1f} °C"]])
    for zin in (L("Het aantal hittedagen boven een vaste grens en de toename daarvan zijn in ERA5 altijd te laag.",
                  "The number of hot days above a fixed limit, and its increase, are always too low in ERA5."),
                L("De relatieve toename (‘x keer zo vaak’) valt juist te hoog uit.",
                  "The relative increase ('x times as often') comes out too high."),
                L("Of ook de trend te zwak is, hangt af van het gedrag van de fout: schuift ze mee met de opwarming (A), dan "
                  "klopt de trend; groeit ze met de hitte (B), dan is de trend te zwak met dezelfde factor als de spreiding.",
                  "Whether the trend is too weak as well depends on how the error behaves: if it shifts along with the "
                  "warming (A) the trend is right; if it grows with the heat (B) the trend is too weak by the same factor as "
                  "the spread.")):
        punt(zin)

    # -------------------------------------------------- consequences
    kop(L("Gevolgen voor Thermopoulos", "Consequences for Thermopoulos"))
    for zin in gevolgen(b, taal):
        punt(zin)

    kop(L("Beperkingen", "Limitations"))
    for zin in (L("Vijf seizoenen per station; de waarnemingen buiten de VS zijn meestal afgerond op hele graden.",
                  "Five seasons per station; observations outside the US are mostly rounded to whole degrees."),
                L("Vliegvelden zijn niet altijd representatief voor de plek waar mensen hitte ondervinden (stad, strand).",
                  "Airports are not always representative of where people experience heat (city, beach)."),
                L("De land-zeekaart van de suite kent geen binnenmeren; de merenvariant is apart getoetst.",
                  "The suite's land-sea mask has no inland lakes; the lake variant was tested separately."),
                L("Het gedrag van de fout (A of B) is alleen met lange reeksen te bepalen; hier alleen voor Nederland.",
                  "The behaviour of the error (A or B) can only be determined with long series; here only for the Netherlands.")):
        punt(zin)

    kop(L("Conclusies", "Conclusions"))
    for zin in conclusies(b, taal):
        punt(zin)

    kop(L("Bronnen", "References"))
    for ref in BRONNEN:
        p(ref if nl else ref.replace(" e.a.", " et al."))
    d.save(uit)
    return b.compleet


def samenvatting(b: Bron, taal):
    nl = taal == "nl"
    uit = []
    if b.stations is not None:
        rollen = set(b.stations.rol.astype(str).str.split(" ").str[0])
        objectief = bool(rollen & {"toets", "controle", "meer"})
        n, nz = len(b.stations), b.stations.zone.nunique()
        if objectief:
            uit.append(f"{n} stations in {nz} zones, objectief gekozen." if nl else
                       f"{n} stations in {nz} zones, chosen objectively.")
        else:
            uit.append(f"{n} stations in {nz} zones; nog alleen de ontwerpstations, nog niet de wereldwijde selectie." if nl
                       else f"{n} stations in {nz} zones; so far only the design stations, not yet the worldwide selection.")
    if b.diag is not None:
        k = b.diag.spreiding_ruw.mean()
        ks = b.diag.spreiding_suite.mean()
        uit.append((f"ERA5 heeft gemiddeld {k*100:.0f}% van de werkelijke dag-op-dagspreiding van het dagmaximum; met de "
                    f"kustcorrectie van de suite {ks*100:.0f}%." if nl else
                    f"ERA5 has on average {k*100:.0f}% of the real day-to-day spread of the daily maximum; with the suite's "
                    f"coastal correction {ks*100:.0f}%."))
    if b.basis is not None:
        g = b.basis.groupby("variant").mean(numeric_only=True)
        uit.append((f"Ongecorrigeerd is de TXx-fout gemiddeld {f2(g.loc['ongecorrigeerd'].txx)} °C; met de huidige "
                    f"correctie {f2(g.loc['suite nu'].txx)} °C." if nl else
                    f"Uncorrected, the TXx error averages {f2(g.loc['ongecorrigeerd'].txx)} °C; with the current "
                    f"correction {f2(g.loc['suite nu'].txx)} °C."))
    if b.factoren is not None:
        for zone, u in b.factoren["zones"].items():
            uit.append((f"{zone}: gekozen vorm ‘{u['label']}’; op de toetsstations: {u.get('oordeel_fase4', 'n.v.t.')}."
                        if nl else f"{ZONE_EN.get(zone, zone)}: chosen form '{u['label']}'; on the test stations: "
                        f"{ {'werkt': 'works', 'werkt niet': 'does not work', 'onbeslist': 'undecided'}.get(u.get('oordeel_fase4'), 'n/a') }."))
    if b.knmi is not None:
        gedrag = ", ".join(f"{r.naam}: {r.gedrag}" for _, r in b.knmi.iterrows())
        uit.append((f"Gedrag van de ERA5-fout aan de Nederlandse kust (A = schuift mee, B = groeit met hitte): {gedrag}."
                    if nl else f"Behaviour of the ERA5 error at the Dutch coast (A = shifts along, B = grows with heat): {gedrag}."))
    uit.append("Voor Nederland blijft de correctie ongewijzigd." if nl else "For the Netherlands the correction stays unchanged.")
    return uit


def gevolgen(b: Bron, taal):
    nl = taal == "nl"
    uit = [
        ("HESTIA en PYROX (terugblik op een evenement): het niveau van de hitte telt. De kustcorrectie herstelt aan de kust "
         "het niveau en de spreiding; buiten Nederland wordt de vorm per zone zoals in het parameterbestand, na goedkeuring."
         if nl else
         "HESTIA and PYROX (hindcast of an event): the level of the heat matters. The coastal correction restores level and "
         "spread at the coast; outside the Netherlands the form per zone follows the parameter file, after approval."),
        ("Klimatos (zonder correctie, met waarschuwing): absolute getallen aan de kust (HEAT-Lim-uren, kans op 35 °C, EHS "
         "per 1000 deelnemers) zijn te gunstig." if nl else
         "Klimatos (no correction, with a warning): absolute numbers at the coast (HEAT-Lim hours, chance of 35 °C, EHS "
         "per 1000 participants) are too favourable."),
        ("Klimatos, EHS-verhouding: een vaste kalibratiefout valt weg in de verhouding, een te smalle verdeling niet. De "
         "verhouding kan aan de kust te hoog uitvallen; de tekst in de suite die haar ‘robuust’ noemt, verdient "
         "deze kanttekening." if nl else
         "Klimatos, EHS ratio: a fixed calibration error cancels in the ratio, a too narrow distribution does not. The "
         "ratio can come out too high at the coast; the suite's text that calls it 'robust' deserves this caveat."),
    ]
    if b.knmi is not None:
        gedr = set(b.knmi.gedrag)
        if gedr == {"A"}:
            uit.append("Klimatos-trends aan de Nederlandse kust: de ERA5-fout schuift mee; trends zijn bruikbaar." if nl else
                       "Klimatos trends at the Dutch coast: the ERA5 error shifts along; trends are usable.")
        elif "B" in gedr:
            uit.append("Klimatos-trends: bij een of meer stations groeit de ERA5-fout met de hitte; trends kunnen daar te zwak zijn."
                       if nl else "Klimatos trends: at one or more stations the ERA5 error grows with the heat; trends can be too weak there.")
        if (b.knmi.qm_mae < b.knmi.ruw_mae).mean() >= 0.5:
            uit.append("GEV-quantile mapping met een KNMI-station verbetert de jaarmaxima van ERA5; geschikt als optie voor Klimatos waar een lange stationsreeks bestaat."
                       if nl else "GEV quantile mapping with a KNMI station improves the ERA5 annual maxima; suitable as an option for Klimatos where a long station series exists.")
    else:
        uit.append("Of Klimatos-trends aan de kust kloppen, beslist de KNMI-vergelijking (nog niet gedraaid)." if nl else
                   "Whether Klimatos trends at the coast are right is decided by the KNMI comparison (not yet run).")
    return uit


def conclusies(b: Bron, taal):
    nl = taal == "nl"
    uit = []
    if b.factoren is not None:
        werkt = [z_ for z_, u in b.factoren["zones"].items() if u.get("oordeel_fase4") == "werkt"]
        uit.append((f"Op de toetsstations werkt de gekozen vorm in: {', '.join(werkt) or 'geen zone'}." if nl else
                    f"On the test stations the chosen form works in: {', '.join(ZONE_EN.get(x, x) for x in werkt) or 'no zone'}."))
    if b.diag is not None:
        uit.append(("ERA5 is aan de kust bij hitte te vlak; de kustcorrectie herstelt gemiddeld de spreiding." if nl else
                    "ERA5 is too flat in heat at the coast; the coastal correction restores the spread on average."))
    uit.append(("Het aantal hittedagen uit ERA5 is te laag; verhoudingen (‘x keer zo vaak’) kunnen te hoog zijn." if nl else
                "The number of hot days from ERA5 is too low; ratios ('x times as often') can be too high."))
    if not b.compleet:
        uit.append("Deze conclusies zijn voorlopig: nog niet alle stappen zijn gedraaid." if nl else
                   "These conclusions are preliminary: not all steps have been run.")
    return uit


BRONNEN = [
    "Beck, H.E. e.a. (2023). High-resolution (1 km) Köppen-Geiger maps for 1901–2099. Scientific Data 10, 724.",
    "Hersbach, H. e.a. (2020). The ERA5 global reanalysis. Q. J. R. Meteorol. Soc. 146, 1999–2049.",
    "Katz, R.W. & Brown, B.G. (1992). Extreme events in a changing climate: variability is more important than averages. Climatic Change 21, 289–302.",
    "Lange, S. (2019). Trend-preserving bias adjustment and statistical downscaling with ISIMIP3BASD. Geosci. Model Dev. 12, 3055–3070.",
    "Lewis, W., Yuter, S. & Miller, M. (2026). Is ERA5 fit for purpose? EGU General Assembly 2026, EGU26-15265.",
    "Raymond, C., Matthews, T. & Horton, R.M. (2020). The emergence of heat and humidity too severe for human tolerance. Science Advances 6, eaaw1838.",
    "Iqbal e.a. (2026). ERA5 can overstate changes in the frequency of extreme heat: a New Zealand case study. Int. J. Climatol.",
    "Natural Earth (10m lakes, public domain); NOAA Integrated Surface Database (ISD-Lite); KNMI daggegevens; Open-Meteo (era5_seamless).",
]
