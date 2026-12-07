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

from .config import CONFIG, KOPPEN
from .werk import uitgesloten as _uitgesloten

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
            if not p.exists() or p.stat().st_size == 0:
                return None
            try:
                return pd.read_csv(p)
            except pd.errors.EmptyDataError:
                return None
        self.stations_alle = lees(werk / "selectie" / "thalassa_stations.csv")
        self.uitgesloten = _uitgesloten()
        self.stations = (None if self.stations_alle is None else
                         self.stations_alle[~self.stations_alle.icao.isin(self.uitgesloten)].reset_index(drop=True))
        self.homog = lees(werk / "homogeniteit" / "homogeniteit.csv")
        self.toets = lees(r / "toets_per_station.csv")
        self.gekozen = lees(r / "gekozen_per_station.csv")
        self.kaart = werk / "selectie" / "kaart_wereld.png"
        self.basis = lees(r / "basis_per_station.csv")
        self.stap1 = lees(r / "toets_stap1.csv")
        self.diag = lees(r / "diagnose_per_station.csv")
        self.fit = lees(r / "fit_per_zone.csv")
        self.meren = lees(r / "meren_per_station.csv")
        self.knmi_alle = lees(r / "knmi_per_station.csv")
        self.knmi = self.knmi_alle
        if self.knmi is not None and "voldoende_data" in self.knmi:
            self.knmi = self.knmi[self.knmi.voldoende_data.astype(bool)].reset_index(drop=True)
        p = werk / "thalassa_correctiefactoren.json"
        self.factoren = json.loads(p.read_text(encoding="utf-8")) if p.exists() else None
        self.knmi_fig = sorted(r.glob("knmi_txx_*.png"))
        if self.knmi is not None:
            bruikbaar = set(self.knmi.stn[self.knmi.get("trend_bruikbaar", pd.Series(True, index=self.knmi.index))
                                          .astype(bool)].astype(int))
            self.knmi_fig = [f for f in self.knmi_fig if int(f.stem.split("_")[-1]) in bruikbaar]
        self.namen = ({} if self.stations_alle is None else
                      dict(zip(self.stations_alle.icao, self.stations_alle.get("naam", self.stations_alle.icao))))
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

    def tabel(kop_, rijen, breedtes=None, groepen=None):
        """groepen: optional list of (label, number of columns) for an extra header row above kop_,
        with merged cells, so that e.g. three columns 'zonder / suite / gekozen' sit under one label."""
        n0 = 2 if groepen else 1
        t = d.add_table(rows=n0, cols=len(kop_))
        t.style = "Light Grid Accent 1"
        if groepen:
            i = 0
            for label, span in groepen:
                c = t.rows[0].cells[i]
                if span > 1:
                    c = c.merge(t.rows[0].cells[i + span - 1])
                c.text = ""
                c.paragraphs[0].add_run(str(label)).bold = True
                c.paragraphs[0].alignment = WD_ALIGN_PARAGRAPH.CENTER
                i += span
        for i, k in enumerate(kop_):
            c = t.rows[n0 - 1].cells[i]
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
            t.autofit = False
            grid = t._tbl.tblGrid
            for i, gc in enumerate(grid.findall(qn("w:gridCol"))):
                if i < len(breedtes):
                    gc.set(qn("w:w"), str(int(Cm(breedtes[i]).twips)))
            for row in t.rows[n0 - 1:]:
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
                L("Fit- en toetsstations: de nieuwe kuststations gaan per heel regioblok naar de fit- of de toetsgroep. De vaste "
                  "stations uit stap 1 zijn altijd fitstations, ongeacht hun blok; daardoor kan een toetsstation in hetzelfde "
                  "blok liggen als een vast fitstation (zie hieronder).",
                  "Fit and test stations: the new coastal stations go to the fit or the test group by whole region block. The "
                  "fixed stations of step 1 are always fit stations, whatever their block; a test station can therefore lie in "
                  "the same block as a fixed fit station (see below).")):
        punt(zin)
    if b.stations is not None and {"blok", "rol", "zone"} <= set(b.stations.columns):
        # version 1.17 (independent review): say where fit and test share a region block within a zone
        s0 = b.stations.assign(rk=b.stations.rol.astype(str).str.split(" ").str[0])
        s0 = s0[s0.rk.isin(["fit", "toets"])]
        gedeeld = [(zn, bl) for (zn, bl), g in s0.groupby(["zone", "blok"]) if g.rk.nunique() > 1]
        if gedeeld:
            p(L("Zones waar fit- en toetsstations in hetzelfde regioblok liggen: "
                + "; ".join(f"{z(zn, taal)} (blok {bl})" for zn, bl in gedeeld)
                + ". Daar is de toets minder onafhankelijk dan bedoeld.",
                "Zones where fit and test stations share a region block: "
                + "; ".join(f"{z(zn, taal)} (block {bl})" for zn, bl in gedeeld)
                + ". There the test is less independent than intended."), cursief=True)
        else:
            p(L("In geen enkele zone liggen fit- en toetsstations in hetzelfde regioblok.",
                "In no zone do fit and test stations share a region block."), cursief=True)
    if b.stations is not None:
        s = b.stations.copy()
        s["rol_k"] = s.rol.astype(str).str.split(" ").str[0]
        ct = pd.crosstab(s.zone.fillna("-"), s.rol_k)
        tabel([L("Zone", "Zone")] + [r if nl else ROL_EN.get(r, r) for r in ct.columns],
              [[z(i, taal)] + [int(v) for v in ct.loc[i]] for i in ct.index])
    figuur(b.kaart, L("Figuur 1. Stations (kleur = zone, vorm = rol), zoals gekozen in stap 1.",
                      "Figure 1. Stations (colour = zone, shape = role), as selected in step 1."))
    if b.uitgesloten:
        p(L(f"Van de {len(b.stations_alle) if b.stations_alle is not None else '–'} gekozen stations zijn er "
            f"{len(b.uitgesloten)} uitgesloten om een aangetoonde breuk in de meetreeks ({', '.join(sorted(b.uitgesloten))}; "
            f"zie Homogeniteit). De tabel hierboven en alle uitkomsten gaan over de overige "
            f"{len(b.stations) if b.stations is not None else '–'} stations. Bijlage D toont alle stations op de "
            "Köppen-Geigerkaart.",
            f"Of the {len(b.stations_alle) if b.stations_alle is not None else '–'} selected stations, "
            f"{len(b.uitgesloten)} were dropped for a shown break in the record ({', '.join(sorted(b.uitgesloten))}; see "
            f"Homogeneity). The table above and all results cover the other {len(b.stations) if b.stations is not None else '–'} "
            "stations. Appendix D shows all stations on the Köppen-Geiger map."))

    # ------------------------------------------------------------ methods
    kop(L("Werkwijze", "Methods"))
    for zin in (L("Maten (fout = ERA5 − meting): TXx-fout (hoogste temperatuur per seizoen), gemiddelde en gemiddelde "
                  "absolute fout (MAE) van het dagmaximum, MAE 's middags (12–17 uur) en 's nachts (0–5 uur) in lokale "
                  "zonnetijd, en de spreiding (dag-op-dagspreiding van het dagmaximum, ERA5 gedeeld door meting).",
                  "Measures (error = ERA5 − observation): TXx error (highest temperature per season), mean and mean "
                  "absolute error (MAE) of the daily maximum, MAE in the afternoon (12–17 h) and at night (0–5 h) in local "
                  "solar time, and the spread (day-to-day spread of the daily maximum, ERA5 divided by observation)."),
                L("Twee betekenissen van ‘nacht’. De nachtregel van de kandidaten (‘’s nachts geen correctie aan de kust’) "
                  "noemt het nacht zodra er geen zon is: instraling hoogstens 10 W/m², dezelfde grens als de suite. De maat "
                  "‘MAE ’s nachts’ kijkt naar de vaste uren 0–5 lokale zonnetijd. Meestal vallen die samen. Maar boven "
                  "ongeveer 50° breedte komt de zon in de zomer al vóór 5 uur zonnetijd op; die vroege uren zijn voor de "
                  "regel dag (de correctie mag aan) en tellen toch mee in de nachtfout. Bij zulke stations kan de nachtfout "
                  "van een vorm met nachtregel dus iets afwijken van die zonder correctie, zonder dat de regel faalt.",
                  "Two meanings of 'night'. The candidates' night rule ('no correction at night at the coast') calls it "
                  "night as soon as there is no sun: irradiance at most 10 W/m², the same limit as the suite. The measure "
                  "'MAE at night' uses the fixed hours 0–5 local solar time. Mostly the two coincide. But above about 50° "
                  "latitude the sun rises before 5 h solar time in summer; those early hours are day for the rule (the "
                  "correction may be on) and still count in the night error. At such stations the night error of a form with "
                  "the night rule can therefore differ a little from that without correction, without the rule failing."),
                L("Uur van de dag: de uurcorrectie van de landreferentie (f_land) is in Nederland gefit per UTC-uur, dat "
                  "daar vrijwel gelijk is aan de zonnetijd. Elders gebruikt de suite het getal van hetzelfde lokale uur: het "
                  "UTC-uur plus een verschuiving van round((lengte − 5°)/15) hele uren. Ook het dagmaximum en het daggemiddelde "
                  "van de landreferentie worden over die lokale dag genomen. In Nederland is de verschuiving 0.",
                  "Hour of day: the hourly correction of the land reference (f_land) was fitted in the Netherlands per UTC "
                  "hour, which there is close to solar time. Elsewhere the suite uses the value of the same local hour: the "
                  "UTC hour plus a shift of round((longitude − 5°)/15) whole hours. The day maximum and day mean of the land "
                  "reference are also taken over that local day. In the Netherlands the shift is 0."),
                L("Kust voor de nachtregel: een station geldt als kust wanneer de zee binnen 10 km ligt (de definitie van "
                  "THALASSA, type kust of eiland) of wanneer de suite de plek zelf kust noemt (klein aandeel land in de "
                  "rastercel). Een test controleert dat geen kuststation onder de nachtregel een correctie krijgt op uren "
                  "zonder zon; die test is gedraaid op een nagebootste wereld, niet op de echte stations.",
                  "Coast for the night rule: a station counts as coast when the sea is within 10 km (THALASSA's definition, "
                  "type kust or eiland) or when the suite itself calls the place coast (small land share in the grid cell). "
                  "A test checks that no coast station gets a correction under the night rule in hours without sun; that "
                  "test runs on a simulated world, not on the real stations."),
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
                L("De regels voor selectie, maten, kandidaten en beslissingen zijn vastgelegd, met checksums, voordat de "
                  "gegevens werden opgehaald (29 november 2026). Twee aanvullingen kwamen later, maar vóór de analyse "
                  "(stap 3): de homogeniteitsregel (2 december) en de verkennende vergelijking van hittestress-indices "
                  "(3 december).",
                  "The rules for selection, measures, candidates and decisions were fixed, with checksums, before the data "
                  "were fetched (29 November 2026). Two additions came later, but before the analysis (step 3): the "
                  "homogeneity rule (2 December) and the exploratory comparison of heat-stress indices (3 December)."),
                L("Wat in de suite komt: HESTIA is een hittewaarschuwingsmodel, dus de warmste dag beslist. Per zone wordt de "
                  "beslisregel van het analyseplan toegepast tegenover de huidige suite, op de toetsstations: een optie "
                  "(de gekozen vorm of geen correctie) vervangt de suite alleen als de gemiddelde absolute fout op de "
                  "warmste dag (|TXx|) minstens 0,3 °C kleiner is én de MAE van het dagmaximum niet groter; de gekozen vorm "
                  "moet ook de binnenlandcontrole halen. Anders blijft de suite. Zones waar ook de beste optie op de "
                  "warmste dag gemiddeld meer dan 3 °C naast zit, krijgen een waarschuwing. Deze regel is vastgelegd op "
                  "7 december 2026, nadat de uitkomsten bekend waren; hij vervangt een eerdere regel die alleen naar de MAE "
                  "over alle dagen keek en daardoor in twee zones de warmste dag slechter maakte.",
                  "What goes into the suite: HESTIA is a heat-warning model, so the warmest day decides. Per zone the "
                  "decision rule of the analysis plan is applied against the current suite, on the test stations: an option "
                  "(the chosen form or no correction) replaces the suite only when the mean absolute error on the warmest "
                  "day (|TXx|) is at least 0.3 °C smaller and the daily-maximum MAE is not larger; the chosen form must also "
                  "pass the inland controls. Otherwise the suite stays. Zones where even the best option is on average more "
                  "than 3 °C off on the warmest day get a warning. This rule was fixed on 7 December 2026, after the results "
                  "were known; it replaces an earlier rule that looked only at the MAE over all days and therefore made the "
                  "warmest day worse in two zones.")):
        punt(zin)

    # -------------------------------------------------------- homogeneity
    kop(L("Homogeniteit van de stations", "Homogeneity of the stations"))
    p(L("Elk station is getoetst op een verandering in de meetreeks tijdens de studiejaren: andere stations-ID's op "
        "dezelfde plek, veranderingen in de rapportage, een sprong in het verschil met ERA5 (SNHT met AR(1)-kritieke "
        "waarden) en een sprong ten opzichte van buurstations binnen 75 km. Een station valt alleen af bij een aangetoonde "
        "verandering aan het station zelf, nooit omdat station en ERA5 veel verschillen: dat verschil is wat dit onderzoek "
        "meet.",
        "Every station was checked for a change in its record during the study years: other station IDs at the same "
        "place, changes in reporting, a step in the difference with ERA5 (SNHT with AR(1) critical values) and a step "
        "against neighbouring stations within 75 km. A station is dropped only for a shown change at the station itself, "
        "never because station and ERA5 differ much: that difference is what this study measures."))
    if b.homog is not None and "oordeel" in b.homog:
        n = b.homog.oordeel.value_counts()
        p(L(f"Uitkomst (alle {len(b.homog)} stations): verdacht {n.get('SUSPECT', 0)}, nakijken {n.get('CHECK', 0)}, "
            f"in orde {n.get('OK', 0)}.",
            f"Result (all {len(b.homog)} stations): suspect {n.get('SUSPECT', 0)}, check {n.get('CHECK', 0)}, "
            f"OK {n.get('OK', 0)}."))
    if b.uitgesloten:
        tabel([L("Station", "Station"), L("Naam", "Name"), L("Reden", "Reason")],
              [[k, str(b.namen.get(k, "")).title(), v] for k, v in sorted(b.uitgesloten.items())], breedtes=[2, 4, 10])
    for zin in (L("De acht Amerikaanse stations met een sprong waarvan de oorzaak open bleef, zijn nagekeken in NOAA's "
                  "stationsgeschiedenis (HOMR). Bij geen van hen staat een verplaatsing of nieuwe sensor in de maand van de "
                  "sprong; ze blijven erin. HOMR legt niet elke sensorwissel vast, dus dat is geen bewijs dat er niets "
                  "veranderde. Voor de andere stations met een open oorzaak was geen stationsgeschiedenis per maand te vinden.",
                  "The eight US stations with a step of open cause were checked in NOAA's station history (HOMR). None "
                  "records a move or new sensor in the month of the step; they stay in. HOMR does not record every "
                  "sensor exchange, so this is no proof that nothing changed. For the other stations with an open cause no "
                  "monthly station history could be found."),
                L("Bij zeven stations sprongen dagmaximum en dagminimum tegelijk en in dezelfde richting, het patroon van "
                  "een nieuwe sensor. Ongeveer de helft van de sprongen ten opzichte van ERA5 valt tussen de seizoenen "
                  "2019 en 2020. Dat kan deels komen doordat de toets het gevoeligst is in het midden van een reeks; "
                  "mogelijke gemeenschappelijke oorzaken zijn het wegvallen van vliegtuigwaarnemingen in ERA5 in het voorjaar "
                  "van 2020 en de wisselvalligheid van de kustfout zelf van jaar tot jaar.",
                  "At seven stations the daily maximum and minimum stepped together and the same way, the pattern of a new "
                  "sensor. About half of the steps against ERA5 fall between the 2019 and 2020 seasons. Part of this may "
                  "come from the test being most sensitive in the middle of a series; possible common causes are the loss of "
                  "aircraft observations in ERA5 in spring 2020 and the year-to-year variability of the coastal error "
                  "itself.")):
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
        tabel([L("Zone", "Zone"), "n", L("zonder", "without"), L("huidige suite", "current suite"), L("zonder", "without"), L("huidige suite", "current suite"), L("zonder", "without"), L("huidige suite", "current suite"), L("zonder", "without")], rijen,
              groepen=[("", 2), (L("Fout warmste dag (TXx)", "Error warmest day (TXx)"), 2),
                       (L("Fout dagmaximum (MAE)", "Error daily maximum (MAE)"), 2),
                       (L("Fout ’s nachts (MAE)", "Error at night (MAE)"), 2), (L("Spreiding", "Spread"), 1)],
              breedtes=[2.7, 0.8] + [1.7] * 6 + [2.3])
        p(L("Gemiddelden per zone in °C. ‘Zonder’ = ERA5 zonder correctie, ‘huidige suite’ = met de huidige "
            "kustcorrectie. Fout warmste dag (TXx): hoogste dagmaximum van ERA5 min het hoogste gemeten dagmaximum, per "
            "seizoen, gemiddeld over vijf seizoenen (negatief = ERA5 te koel). MAE: gemiddelde absolute fout. Spreiding: "
            "dag-op-dagspreiding van ERA5 zonder correctie gedeeld door die van de meting (1 = gelijk).",
            "Means per zone in °C. 'Without' = ERA5 without correction, 'current suite' = with the current coastal "
            "correction. Error warmest day (TXx): highest daily maximum of ERA5 minus the highest observed daily maximum, "
            "per season, averaged over five seasons (negative = ERA5 too cool). MAE: mean absolute error. Spread: "
            "day-to-day spread of uncorrected ERA5 divided by that of the observation (1 = equal)."), cursief=True)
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
        p(L("Herberekening ter controle, met de seizoensindeling van versie 1.3 en zonder de uitgesloten stations. De "
            "officiële uitkomst van stap 1 blijft die van het bevroren script toets_stap1.py.",
            "Recomputed as a check, with the season windows of version 1.3 and without the dropped stations. The official "
            "result of step 1 remains that of the frozen script toets_stap1.py."), cursief=True)
    else:
        p(T["nog_niet"][taal], cursief=True)

    kop(L("Waar de afwijkingen vandaan komen", "Where the deviations come from"), 2)
    if b.diag is not None:
        g = b.diag.groupby("zone").mean(numeric_only=True)
        rijen = [[z(i, taal), g2(r.spreiding_ruw), g2(r.spreiding_suite), f2(r.middag_fout_Tcel), f2(r.middag_fout_Tland),
                  f2(r.middag_landterm), f2(r.middag_eilandterm), f2(r.nacht_landterm)] for i, r in g.iterrows()]
        tabel([L("Zone", "Zone"), L("Spreiding zonder", "Spread without"), L("Spreiding huidige suite", "Spread current suite"),
               L("Middag fout T_cel", "Afternoon error T_cel"), L("Middag fout T_land", "Afternoon error T_land"),
               L("Landterm", "Land term"), L("Eilandterm", "Island term"), L("Nacht landterm", "Night land term")], rijen)
        p(L("Gemiddelden in °C, lokale zonnetijd. Een grote fout van T_land wijst op landcellen in een ander klimaat of op "
            "een andere hoogte dan het station.",
            "Means in °C, local solar time. A large error of T_land points to land cells in a different climate or at a "
            "different height than the station."), cursief=True)
    else:
        p(T["nog_niet"][taal], cursief=True)

    kop(L("De nachtterm buiten Nederland", "The night term outside the Netherlands"), 2)
    nt = nachtterm_tabel(b)
    if nt is None:
        p(T["nog_niet"][taal], cursief=True)
    else:
        p(L("De uurcorrectie van de landreferentie (f_land) koelt ’s nachts vrijwel altijd ongeveer 1,5 tot 2,5 °C af: "
            "het grootste deel is een vaste term, de afkoeling is het sterkst bij helder weer en windstilte en wordt "
            "kleiner bij wind. Dat is het kenmerk van een bekende fout van het ECMWF-model, waarop ERA5 en ERA5-Land "
            "berusten: in een stabiele nachtgrenslaag mengt het model te veel warmte naar de grond (Sandu e.a., 2013). "
            "Boven open grasland, zoals bij KNMI-stations, is ERA5-Land op heldere, windstille nachten daardoor te warm; "
            "de Nederlandse fit heeft die fout geleerd.",
            "The hourly correction of the land reference (f_land) almost always cools by about 1.5 to 2.5 °C at night: "
            "most of it is a fixed term, the cooling is strongest in clear, calm weather and smaller with wind. That is "
            "the signature of a known error of the ECMWF model on which ERA5 and ERA5-Land rest: in a stable night "
            "boundary layer the model mixes too much heat down to the ground (Sandu et al., 2013). Over open grassland, "
            "as at KNMI stations, ERA5-Land is therefore too warm on clear, calm nights; the Dutch fit learned that "
            "error."))
        tabel([L("Breedte", "Latitude"), L("Stations met nachtcorrectie", "Stations with night correction"),
               L("Waarvan slechter", "Of which worse"), L("Nachtfout zonder", "Night error without"),
               L("Nachtfout suite", "Night error suite"), L("Verschil", "Difference")], nt)
        p(L("Alle stations waar de huidige suite ’s nachts corrigeert (nachtfout met en zonder correctie verschilt "
            "meer dan 0,02 °C); MAE ’s nachts in °C, 0–5 uur zonnetijd.",
            "All stations where the current suite corrects at night (night error with and without correction differs by "
            "more than 0.02 °C); night MAE in °C, 0–5 h solar time."), cursief=True)
        p(L("Hoe dichter bij de evenaar, hoe meer de nachtterm schaadt; op Nederlandse breedtes is hij neutraal. In "
            "vochtige tropische nachten, bij warm zeewater en op vliegvelden in warme steden ontstaat geen koude "
            "grondlaag zoals boven een weiland, dus is er weinig van deze fout om te corrigeren, en komt de afkoeling "
            "vrijwel geheel als fout bij. Dit is een verklaring die bij de getallen past, geen bewijs: het teken van de "
            "nachtfout per station is niet gemeten. Gevolg: buiten de zone Gematigd krijgt elke correctie ’s nachts "
            "geen correctie meer, ook in het binnenland en bij meren. Fit- en toetsuitslagen veranderen daardoor niet "
            "(daar staat de nachtcorrectie aan de kust al uit); het dagmaximum evenmin. Bij de twee tropische meren "
            "gaat het voordeel van de nachtcorrectie verloren.",
            "The closer to the equator, the more the night term harms; at Dutch latitudes it is neutral. In humid "
            "tropical nights, over warm sea water and at airports in warm cities no cold ground layer forms as over a "
            "meadow, so there is little of this error to correct, and the cooling is added almost entirely as error. "
            "This is an explanation that fits the numbers, not proof: the sign of the night error per station was not "
            "measured. Consequence: outside the temperate zone every correction is off at night, also inland and at "
            "lakes. Fit and test results do not change (the night correction at the coast is already off there); "
            "neither does the daily maximum. At the two tropical lakes the benefit of the night correction is lost."))

    kop(L("De vorm van de correctie per zone", "The form of the correction per zone"), 2)
    if b.factoren is not None:
        ja, nee = L("ja", "yes"), L("nee", "no")
        rij_a, rij_b = [], []
        for zone, u in b.factoren["zones"].items():
            a = u.get("abs_txx_toets") or {}
            tg, ts, t0 = u.get("toets_gekozen", {}), u.get("toets_suite", {}), u.get("toets_ongecorrigeerd", {})
            rij_a.append([z(zone, taal), u["variant"], u["n_fit"], u["n_toets"], g2(a.get("ongecorrigeerd")),
                          g2(a.get("suite")), g2(a.get("gekozen")), g2(t0.get("dagmax_mae")), g2(ts.get("dagmax_mae")),
                          g2(tg.get("dagmax_mae"))])
            jn = lambda v: "–" if v is None else (ja if v else nee)
            rij_b.append([z(zone, taal), vorm_tekst(u, taal), jn(u.get("gekozen_txx_beter")),
                          jn(u.get("gekozen_mae_niet_slechter")), {True: ja, False: nee, None: "–"}[u.get("controle_ok")],
                          jn(u.get("ongecorrigeerd_txx_beter")), in_suite_tekst(u, taal),
                          ja if u.get("waarschuwing") else nee])
        p(L("Uitkomst op de toetsstations:", "Result on the test stations:"))
        tabel([L("Zone", "Zone"), L("Vorm", "Form"), "fit", L("toets", "test"), L("zonder", "without"),
               L("huidige suite", "current suite"), L("gekozen vorm", "chosen form"), L("zonder", "without"),
               L("huidige suite", "current suite"), L("gekozen vorm", "chosen form")], rij_a,
              groepen=[("", 2), (L("Stations", "Stations"), 2),
                       (L("Absolute fout warmste dag (|TXx|)", "Absolute error warmest day (|TXx|)"), 3),
                       (L("Fout dagmaximum (MAE)", "Error daily maximum (MAE)"), 3)],
              breedtes=[2.4, 1.3, 0.9, 1.1, 1.5, 1.7, 1.7, 1.5, 1.7, 1.7])
        p(L("|TXx|: per toetsstation de absolute fout op de warmste dag, gemiddeld over de stations (zonder plus- en "
            "minteken, zodat te warme en te koele stations niet tegen elkaar wegvallen).",
            "|TXx|: per test station the absolute error on the warmest day, averaged over the stations (without sign, so "
            "that too warm and too cool stations do not cancel)."), cursief=True)
        p(L("Beslisregel en wat in de suite komt:", "Decision rule and what goes into the suite:"))
        tabel([L("Zone", "Zone"), L("Gekozen vorm", "Chosen form"), L("≥ 0,3 °C beter op warmste dag", "≥ 0.3 °C better on warmest day"),
               L("MAE niet slechter", "MAE not worse"), L("controle", "controls"),
               L("geen correctie ≥ 0,3 °C beter", "no correction ≥ 0.3 °C better"), L("In de suite", "In the suite"),
               L("Waarschuwing", "Warning")], rij_b,
              groepen=[("", 2), (L("Gekozen vorm tegen de suite", "Chosen form against the suite"), 3), ("", 1), ("", 1), ("", 1)],
              breedtes=[2.1, 3.4, 1.7, 1.5, 1.5, 1.8, 2.7, 1.6])
        p(L("Alle getallen voor de toetsstations. Die stations telden niet mee bij het fitten van de vormen, maar de "
            "besluitregels van het analyseplan §5b (punten 1, 6, 7, 8 en 9) zijn gekozen toen hun uitkomsten al bekend "
            "waren. De toetsstations zijn daardoor niet meer onafhankelijk; een controle met andere stations (§6d) is "
            "nodig voordat de keuzes als getoetst gelden. 'Geen correctie' is gelijk aan ERA5 zonder correctie.",
            "All numbers for the test stations. These stations played no part in fitting the forms, but the decision "
            "rules of analysis plan §5b (points 1, 6, 7, 8 and 9) were chosen when their results were already known. "
            "The test stations are therefore no longer independent; a check with other stations (§6d) is needed before "
            "the choices count as tested. 'No correction' equals uncorrected ERA5."), cursief=True)
        # version 1.17 (independent review of 7 December 2026): the form that actually goes into the suite, the
        # station-level uncertainty, and the plan's own section-5 verdict of the current suite against raw ERA5
        rij_c = []
        for zone, u in b.factoren["zones"].items():
            o = u.get("onzekerheid") or {}
            og = o.get("gekozen") or {}
            ci = og.get("ci95") or [None, None]
            vt_ = {"werkt": L("werkt", "works"), "werkt niet": L("werkt niet", "does not work"),
                   "onbeslist": L("onbeslist", "undecided")}
            rij_c.append([z(zone, taal), str(u.get("ingevoerde_variant", "–")),
                          g2(u.get("abs_txx_toets_ingevoerd")),
                          g2((u.get("toets_ingevoerd") or {}).get("dagmax_mae")),
                          (f"{og['verschil_txx']:+.2f}".replace(".", "," if taal == "nl" else ".")
                           if og.get("verschil_txx") is not None else "–"),
                          (f"{ci[0]:+.2f} .. {ci[1]:+.2f}".replace(".", "," if taal == "nl" else ".")
                           if ci[0] is not None and ci[0] == ci[0] else "–"),
                          g2(og.get("kleinst_aantoonbaar")),
                          ", ".join(o.get("loo_wisselt") or []) or "–",
                          vt_.get(u.get("oordeel_suite_fase4"), "–")])
        if any(r[1] != "–" for r in rij_c):
            p(L("Ingevoerde vorm en onzekerheid (versie 1.17):", "Deployed form and uncertainty (version 1.17):"))
            tabel([L("Zone", "Zone"), L("Ingevoerd", "Deployed"), "|TXx|", "MAE",
                   L("gekozen − suite", "chosen − suite"), L("95%-interval", "95% interval"),
                   L("kleinst aantoonbaar", "smallest detectable"), L("besluit wisselt zonder", "decision changes without"),
                   L("suite tegen ruw (§5)", "suite vs raw (§5)")], rij_c,
                  groepen=[("", 2), (L("Ingevoerde vorm", "Deployed form"), 2),
                           (L("|TXx| per station, gekozen vorm tegen suite", "|TXx| per station, chosen form vs suite"), 3),
                           ("", 1), ("", 1)],
                  breedtes=[2.1, 1.6, 1.1, 1.1, 1.5, 2.2, 1.5, 2.6, 1.8])
            p(L("Ingevoerd: de vorm die in de suite komt; 'suite_dag' is de huidige suite overdag zonder correctie 's nachts, "
                "die buiten Gematigd wordt ingevoerd en tot versie 1.16 niet als zodanig was doorgerekend. Het interval is een "
                "bootstrap over de toetsstations; 'kleinst aantoonbaar' is het verschil dat met dit aantal stations met 80 % "
                "kans wordt gevonden (tweezijdig 5 %). 'Suite tegen ruw (§5)' is het oordeel van de oorspronkelijke "
                "beslisregel van §5 over de huidige suite tegen ERA5 zonder correctie.",
                "Deployed: the form that goes into the suite; 'suite_dag' is the current suite by day without correction at "
                "night, deployed outside the temperate zone and not evaluated as such up to version 1.16. The interval is a "
                "bootstrap over the test stations; 'smallest detectable' is the difference these stations find with 80 % "
                "power (two-sided 5 %). 'Suite vs raw (§5)' is the verdict of the original decision rule of §5 on the "
                "current suite against uncorrected ERA5."), cursief=True)
        for zone, u in b.factoren["zones"].items():
            if u.get("controle_ok") is False:
                punt(L(f"{zone}: de gekozen vorm maakt de binnenlandcontroles meer dan 0,05 °C slechter dan de suite "
                       f"(n = {u.get('n_controle')}).",
                       f"{ZONE_EN.get(zone, zone)}: the chosen form makes the inland controls more than 0.05 °C worse than "
                       f"the suite (n = {u.get('n_controle')})."))
            tg, t0 = u.get("toets_gekozen", {}), u.get("toets_ongecorrigeerd", {})
            if u.get("variant") != "V3" and tg and t0 and tg.get("dagmax_mae", 0) > t0.get("dagmax_mae", 0):
                punt(L(f"{zone}: de gekozen vorm is op de toetsstations slechter dan ERA5 zonder correctie "
                       f"(MAE {g2(tg.get('dagmax_mae'))} tegen {g2(t0.get('dagmax_mae'))} °C).",
                       f"{ZONE_EN.get(zone, zone)}: on the test stations the chosen form is worse than uncorrected ERA5 "
                       f"(MAE {g2(tg.get('dagmax_mae'))} against {g2(t0.get('dagmax_mae'))} °C)."))

    kop(L("Bevindingen per station", "Findings per station"), 2)
    for zin in bevindingen(b, taal):
        punt(zin)

    kop(L("Grote binnenmeren", "Large inland lakes"), 2)
    if b.meren is not None:
        g = b.meren.groupby("variant").mean(numeric_only=True)
        tabel([L("Variant", "Variant"), "TXx", "MAE", L("Nacht", "Night")],
              [[i, f2(r.txx), g2(r.dagmax_mae), g2(r.nacht_mae)] for i, r in g.iterrows()])
        met = [i for i in g.index if "met meren" in str(i)]
        zonder = [i for i in g.index if "zonder meren" in str(i)]
        if met and zonder:
            m, zz = g.loc[met[0]], g.loc[zonder[0]]
            helpt = m.dagmax_mae < zz.dagmax_mae and abs(m.txx) <= abs(zz.txx) + 0.3
            p(L(f"Oordeel (n = {b.meren.icao.nunique()}): het meermasker {'helpt' if helpt else 'helpt niet'} "
                f"(MAE {g2(m.dagmax_mae)} tegen {g2(zz.dagmax_mae)} °C; regel: lagere MAE en een TXx-fout hooguit 0,3 °C "
                "groter). Het effect verschilt sterk per meer; een hooggelegen meer als Lake Tahoe heeft 's nachts een grote "
                "fout die geen kustcorrectie oplost.",
                f"Verdict (n = {b.meren.icao.nunique()}): the lake mask {'helps' if helpt else 'does not help'} "
                f"(MAE {g2(m.dagmax_mae)} against {g2(zz.dagmax_mae)} °C; rule: lower MAE and a TXx error at most 0.3 °C "
                "larger). The effect differs strongly per lake; a high lake such as Lake Tahoe has a large night error that "
                "no coastal correction solves."))
    else:
        p(T["nog_niet"][taal], cursief=True)

    kop(L("Lange reeksen: ERA5 tegen KNMI", "Long series: ERA5 against KNMI"), 2)
    if b.knmi_alle is not None and "voldoende_data" not in b.knmi_alle.columns:
        p(L("Let op: knmi_per_station.csv komt van een versie vóór 1.9 (zonder de kolommen voor aantal zomers en "
            "homogenisatie). Draai 07_knmi.py opnieuw; tot dan zijn de kolommen ‘Zomers’ en ‘Gehomog.’ niet ingevuld en "
            "is IJmuiden niet uitgesloten.",
            "Note: knmi_per_station.csv comes from a version before 1.9 (without the columns for number of summers and "
            "homogenisation). Run 07_knmi.py again; until then the columns 'Summers' and 'Homog.' are not filled in and "
            "IJmuiden is not excluded."), cursief=True)
    if b.knmi is not None:
        ja, nee = L("ja", "yes"), L("nee", "no")
        tabel([L("Station", "Station"), L("Zomers", "Summers"), L("Gehomog.", "Homog."), L("Spreiding", "Spread"),
               L("Trend TXx station", "TXx trend station"), L("Trend TXx ERA5", "TXx trend ERA5"), L("Gedrag", "Behaviour"),
               L("MAE ruw", "MAE raw"), "MAE QM", "MAE QDM"],
              [[r.naam, f"{int(r.get('zomers_1951_1990', 0))}+{int(r.get('zomers_1991_2025', 0))}" if "zomers_1951_1990" in r else "–",
                ja if r.get("gehomogeniseerd", False) else nee, g2(r.spreiding), f2(r.trend_txx_obs), f2(r.trend_txx_era5),
                r.gedrag, g2(r.ruw_mae), g2(r.qm_mae), g2(r.qdm_mae)] for _, r in b.knmi.iterrows()])
        weg = b.knmi_alle[~b.knmi_alle.stn.isin(b.knmi.stn)] if b.knmi_alle is not None else None
        if weg is not None and len(weg):
            for _, r in weg.iterrows():
                punt(L(f"{r.naam} is niet gebruikt: te weinig zomers met een dagmaximum ({int(r.get('zomers_1951_1990', 0))} in "
                       f"1951–1990, {int(r.get('zomers_1991_2025', 0))} in 1991–2025; gegevens "
                       f"{int(r.get('eerste_zomer', 0))}–{int(r.get('laatste_zomer', 0))}).",
                       f"{r.naam} was not used: too few summers with a daily maximum ({int(r.get('zomers_1951_1990', 0))} in "
                       f"1951–1990, {int(r.get('zomers_1991_2025', 0))} in 1991–2025; data "
                       f"{int(r.get('eerste_zomer', 0))}–{int(r.get('laatste_zomer', 0))})."))
        punt(L("Het KNMI noemt zijn daggegevens mogelijk inhomogeen; van deze stations zijn alleen de temperatuurreeksen "
               "van De Kooy, De Bilt en Vlissingen gehomogeniseerd. Alleen voor die drie zijn de trends betrouwbaar; voor de "
               "andere zijn ze een aanwijzing.",
               "KNMI calls its daily data possibly inhomogeneous; of these stations only the temperature series of De Kooy, De "
               "Bilt and Vlissingen are homogenised. Only for those three are the trends reliable; for the others they are an "
               "indication."))
        punt(L("De GEV-koppeling moet buiten het bereik van de leerperiode extrapoleren en kan daardoor de recentste "
               "uitschieters overschatten (zie De Kooy).",
               "The GEV mapping has to extrapolate beyond the range of the training period and can therefore overestimate the "
               "most recent extremes (see De Kooy)."))
        p(L("Trends in °C per decennium (Theil-Sen, mei–september 1951–2025). MAE: TXx 1991–2025 na GEV-mapping "
            "gefit op 1951–1990 (QM: gewone mapping, QDM: trendbehoudend).",
            "Trends in °C per decade (Theil-Sen, May–September 1951–2025). MAE: TXx 1991–2025 after GEV mapping "
            "fitted on 1951–1990 (QM: standard mapping, QDM: trend-preserving)."), cursief=True)
        for f in b.knmi_fig[:2]:
            stn = int(f.stem.split("_")[-1])
            naam = b.knmi.loc[b.knmi.stn == stn, "naam"]
            naam = naam.iloc[0] if len(naam) else str(stn)
            figuur(f, L(f"Figuur: hoogste dagmaximum per zomer, {naam}.", f"Figure: highest daily maximum per summer, {naam}."))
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
            over = u.get("overnemen", u.get("beter_dan_suite"))
            if k.get("geen"):
                rijen.append([z(zone, taal), u["variant"], "–", "–", "–", "–", ja, ja if over else nee])
            else:
                fm = k.get("f_modus")
                rijen.append([z(zone, taal), u["variant"],
                              {"kust_uit": L("aan de kust", "at the coast"), "overal_uit": L("overal", "everywhere")}
                              .get(k.get("nacht"), nee),
                              k.get("drempel"), "NL" if fm == "nl" else f2(fm, 1),
                              "suite" if k.get("c") is None else g2(k.get("c")), nee, ja if over else nee])
        tabel([L("Zone", "Zone"), "", L("’s nachts uit", "Off at night"), L("Drempel", "Threshold"),
               L("f_land-verschuiving", "f_land offset"), L("Eiland c", "Island c"), L("Geen correctie", "No correction"),
               L("Overgenomen", "Adopted")], rijen)
        p(L("Niet overgenomen betekent: die zone krijgt de beste van de huidige suite en geen correctie op de "
            "toetsstations (zie de kolom ‘In de suite’ in de vorige tabel).",
            "Not adopted means: that zone gets the better of the current suite and no correction on the test stations "
            "(see the column 'In the suite' in the previous table)."), cursief=True)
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
                L("De nachtfout (0–5 uur zonnetijd) en de nachtregel (geen zon) gebruiken niet precies dezelfde nacht. Boven "
                  "ongeveer 50° breedte tellen in de zomer enkele zonnige ochtenduren mee in de nachtfout; zie Werkwijze.",
                  "The night error (0–5 h solar time) and the night rule (no sun) do not use exactly the same night. Above "
                  "about 50° latitude a few sunny morning hours count in the night error in summer; see Methods."),
                L("Vliegvelden zijn niet altijd representatief voor de plek waar mensen hitte ondervinden (stad, strand).",
                  "Airports are not always representative of where people experience heat (city, beach)."),
                L("De land-zeekaart van de suite kent geen binnenmeren; de merenvariant is apart getoetst.",
                  "The suite's land-sea mask has no inland lakes; the lake variant was tested separately."),
                L("Het gedrag van de fout (A of B) is alleen met lange reeksen te bepalen; hier alleen voor Nederland, en "
                  "betrouwbaar alleen voor de drie gehomogeniseerde KNMI-reeksen.",
                  "The behaviour of the error (A or B) can only be determined with long series; here only for the "
                  "Netherlands, and reliably only for the three homogenised KNMI series."),
                L("Zonegrenzen volgen vaste regels (Köppen-klasse en de vakken voor koude kusten). Brookings, Monte Real en "
                  "Geraldton gedragen zich als koude kust maar vallen volgens die regels onder Mediterraan; ze zijn bewust "
                  "niet achteraf verplaatst.",
                  "Zone borders follow fixed rules (Köppen class and the cold-coast boxes). Brookings, Monte Real and "
                  "Geraldton behave like cold coasts but fall under Mediterranean by those rules; they were deliberately not "
                  "moved afterwards."),
                L("De zone Koude kust heeft geen binnenlandcontroles: de koude vakken liggen vrijwel alleen langs de kust.",
                  "The cold-coast zone has no inland controls: the cold boxes lie almost only along the coast."),
                L("De homogeniteitstoets kon de oorzaak van een sprong vaak niet vaststellen; stations zonder bevestigde "
                  "verandering zijn erin gebleven.",
                  "The homogeneity check often could not establish the cause of a step; stations without a confirmed change "
                  "stayed in."),
                L("Het principe voor overname per zone is vastgelegd nadat de uitkomsten bekend waren. Bij 8 tot 9 "
                  "toetsstations per zone kan een klein verschil met de suite toeval zijn.",
                  "The principle for adoption per zone was fixed after the results were known. With 8 to 9 test stations "
                  "per zone a small difference with the suite can be chance."),
                L("Vocht, wind en straling zijn niet gecorrigeerd; WBGT en UTCI aan de kust erven die fouten (zie het "
                  "literatuuroverzicht en de verkennende analyse 6c van het analyseplan).",
                  "Humidity, wind and radiation are not corrected; WBGT and UTCI at the coast inherit those errors (see the "
                  "literature review and the exploratory analysis 6c of the analysis plan).")):
        punt(zin)

    kop(L("Conclusies", "Conclusions"))
    for zin in conclusies(b, taal):
        punt(zin)

    kop(L("Bronnen", "References"))
    for ref in BRONNEN:
        p(ref if nl else ref.replace(" e.a.", " et al."))
    bijlagen(d, b, taal, werk, kop, p, tabel, figuur, groot)
    d.save(uit)
    return b.compleet


def nachtterm_tabel(b: Bron):
    """Night error with and without the suite's night correction, per latitude band (version 1.13)."""
    if b.basis is None or b.stations is None:
        return None
    w = b.basis.pivot_table(index="icao", columns="variant", values="nacht_mae")
    if not {"ongecorrigeerd", "suite nu"} <= set(w.columns):
        return None
    w = w.join(b.stations.set_index("icao")[["lat"]], how="inner")
    w["d"] = w["suite nu"] - w["ongecorrigeerd"]
    a = w[w.d.abs() > 0.02].copy()
    a["band"] = pd.cut(a.lat.abs(), [0, 23.5, 35, 45, 90], labels=["0–23,5°", "23,5–35°", "35–45°", "> 45°"])
    rijen = []
    for band, g in a.groupby("band", observed=True):
        rijen.append([str(band), len(g), int((g.d > 0).sum()), g2(g["ongecorrigeerd"].mean()), g2(g["suite nu"].mean()),
                      f2(g.d.mean())])
    return rijen or None


def vorm_tekst(u, taal):
    """Readable description of a chosen form."""
    nl = taal == "nl"
    k = u.get("keuze", {})
    if k.get("geen"):
        return "geen correctie" if nl else "no correction"
    delen = []
    if k.get("nacht") == "kust_uit":
        delen.append("geen nachtcorrectie aan de kust" if nl else "no night correction at the coast")
    elif k.get("nacht") == "overal_uit":
        delen.append("’s nachts geen correctie (kust, binnenland en meren)" if nl else
                     "no correction at night (coast, inland and lakes)")
    fm = k.get("f_modus")
    if isinstance(fm, (int, float)) and not isinstance(fm, bool):
        delen.append((f"landreferentie {fm:+.1f} °C".replace(".", ",") if nl else f"land reference {fm:+.1f} °C"))
    if k.get("c") is not None:
        delen.append((f"eilandterm {k['c']:.1f}".replace(".", ",") if nl else f"island term {k['c']:.1f}"))
    if k.get("drempel") == "klimaat":
        delen.append("alleen de warmste dagen van het eigen klimaat" if nl else "only the warmest days of the own climate")
    return ("huidige suite" if nl else "current suite") if not delen else "; ".join(delen)


def _breed(b: Bron):
    """Per station: raw, suite and chosen form side by side (from the result files)."""
    if b.basis is None:
        return None
    w = b.basis.pivot_table(index=["icao", "zone", "type", "rol"], columns="variant",
                            values=["txx", "dagmax_gem", "dagmax_mae", "nacht_mae", "spreiding"]).reset_index()
    w.columns = ["_".join(str(x) for x in c if x) for c in w.columns]
    w = w.rename(columns=lambda c: c.replace("_ongecorrigeerd", "_ruw").replace("_suite nu", "_suite"))
    if b.gekozen is not None:
        g = b.gekozen[["icao", "txx", "dagmax_gem", "dagmax_mae", "nacht_mae"]].add_suffix("_nieuw")
        w = w.merge(g.rename(columns={"icao_nieuw": "icao"}), on="icao", how="left")
    return w


def bevindingen(b: Bron, taal):
    """Patterns found per station, each with the stations concerned (from the result files)."""
    nl = taal == "nl"
    w = _breed(b)
    uit = []
    if w is None:
        return [T["nog_niet"][taal]]

    def lijst(df):
        return ", ".join(f"{r.icao} ({r.zone})" for _, r in df.iterrows())
    warm = w[w.dagmax_gem_ruw > 1.0].sort_values("dagmax_gem_ruw", ascending=False)
    if len(warm):
        uit.append((f"ERA5 zonder correctie is gemiddeld al meer dan 1 °C te warm bij {len(warm)} stations: {lijst(warm)}. "
                    "Vooral op koude kusten mist ERA5 de koele zeelaag en mengt het hete binnenland mee; een correctie die "
                    "naar de landcellen trekt, kan dat niet herstellen." if nl else
                    f"Uncorrected ERA5 is already more than 1 °C too warm on average at {len(warm)} stations: {lijst(warm)}. "
                    "Especially on cold coasts ERA5 misses the cool marine layer and mixes in the hot interior; a correction "
                    "that pulls towards the land cells cannot repair that."))
    zee = w[(w.spreiding_ruw < 0.45) & (w.dagmax_gem_ruw < -2.0)]
    if len(zee):
        uit.append((f"ERA5 gedraagt zich als zee (spreiding onder 0,45 en gemiddeld meer dan 2 °C te koel) bij: {lijst(zee)}. "
                    "Op zulke plekken is ERA5 zonder waarschuwing onbruikbaar voor hitte." if nl else
                    f"ERA5 behaves like sea (spread below 0.45 and on average more than 2 °C too cool) at: {lijst(zee)}. At "
                    "such places ERA5 is unusable for heat without a warning."))
    over = w[(w.dagmax_mae_suite - w.dagmax_mae_ruw) > 1.0].sort_values("dagmax_mae_suite", ascending=False)
    if len(over):
        uit.append((f"De huidige suite maakt de MAE van het dagmaximum meer dan 1 °C slechter bij: {lijst(over)}. Meestal "
                    "liggen de landcellen dan in een heter binnenland (woestijn, hoogvlakte) dan het kuststation." if nl else
                    f"The current suite makes the daily-maximum MAE more than 1 °C worse at: {lijst(over)}. Usually the land "
                    "cells then lie in a hotter interior (desert, plateau) than the coastal station."))
    bin_ = w[(w.type == "landinwaarts") & (w.dagmax_gem_suite < w.dagmax_gem_ruw - 0.3)]
    if len(bin_):
        uit.append((f"Bij binnenlandcontroles koelt de huidige suite het dagmaximum af: {lijst(bin_)}." if nl else
                    f"At inland controls the current suite cools the daily maximum: {lijst(bin_)}."))
    if "nacht_mae_nieuw" in w:
        kust = w[w.type.isin(["kust", "eiland"])]
        nacht = kust[(kust.nacht_mae_nieuw - kust.nacht_mae_ruw) > 1.0]
        if len(nacht):
            uit.append((f"Met de gekozen vorm wordt de nachtfout meer dan 1 °C groter bij: {lijst(nacht)}. De nachtregel "
                        "gebruikt de kustdefinitie van THALASSA (zee binnen 10 km), dus de oorzaak ligt "
                        "hier niet in de kustdefinitie; dit verdient nader onderzoek." if nl else
                        f"With the chosen form the night error grows by more than 1 °C at: {lijst(nacht)}. The night rule "
                        "uses THALASSA's coast definition (sea within 10 km), so the cause here is not "
                        "the coast definition; this needs further study."))
        if len(nacht) and b.stations is not None:
            lat = dict(zip(b.stations.icao, b.stations.lat.abs()))
            hoog = [i for i in nacht.icao if lat.get(i, 0) > 50]
            if hoog:
                uit.append((f"Daarvan liggen boven 50° breedte: {', '.join(hoog)}. Daar kan een deel van het verschil "
                            "komen uit zonnige ochtenduren vóór 5 uur zonnetijd, die wel in de nachtfout tellen maar voor "
                            "de nachtregel dag zijn (zie Werkwijze)." if nl else
                            f"Of these, above 50° latitude: {', '.join(hoog)}. There part of the difference can come from "
                            "sunny morning hours before 5 h solar time, which count in the night error but are day for the "
                            "night rule (see Methods)."))
    uit.append(("Brookings (KBOK), Monte Real (LPMR) en Geraldton (YGEL) gedragen zich als koude kust, maar vallen volgens de "
                "vastgelegde regels onder Mediterraan; zie Beperkingen." if nl else
                "Brookings (KBOK), Monte Real (LPMR) and Geraldton (YGEL) behave like cold coasts but fall under Mediterranean "
                "by the fixed rules; see Limitations."))
    return uit


def in_suite(u):
    """What goes into the suite for a zone: 'gekozen', 'geen' or 'suite' (05_fit.py, version 1.12)."""
    v = u.get("in_suite_vorm")
    if v:
        return v
    return "gekozen" if u.get("overnemen", u.get("beter_dan_suite")) else "suite"


def in_suite_tekst(u, taal):
    nl = taal == "nl"
    v = in_suite(u)
    if v == "gekozen":
        return vorm_tekst(u, taal)
    if v == "geen":
        return "geen correctie" if nl else "no correction"
    if "overal_uit" in str(u.get("in_suite", "")):
        return "huidige suite overdag, ’s nachts geen correctie" if nl else "current suite by day, no correction at night"
    return "huidige suite" if nl else "current suite"


def _reden_nl(r):
    """Dutch text for the reason a zone was not adopted (05_fit.py writes English)."""
    return (r or "").replace("not better than the suite", "niet beter dan de suite") \
        .replace("worse than no correction", "slechter dan geen correctie") \
        .replace("inland controls fail", "binnenlandcontrole faalt").replace("no test stations", "geen toetsstations")


def samenvatting(b: Bron, taal):
    nl = taal == "nl"
    uit = []
    if b.stations is not None:
        n, nz = len(b.stations), b.stations.zone.nunique()
        weg = f" ({len(b.uitgesloten)} uitgesloten om een breuk in de meetreeks: {', '.join(sorted(b.uitgesloten))})" \
            if b.uitgesloten and nl else (f" ({len(b.uitgesloten)} dropped for a break in the record: "
                                          f"{', '.join(sorted(b.uitgesloten))})" if b.uitgesloten else "")
        uit.append(f"{n} stations geanalyseerd in {nz} zones, objectief gekozen{weg}." if nl else
                   f"{n} stations analysed in {nz} zones, chosen objectively{weg}.")
    if b.basis is not None:
        g = b.basis.groupby("variant").mean(numeric_only=True)
        uit.append((f"ERA5 zonder correctie is aan de kust op de warmste dag gemiddeld {f2(g.loc['ongecorrigeerd'].txx)} °C "
                    f"te koel; met de huidige correctie {f2(g.loc['suite nu'].txx)} °C." if nl else
                    f"Uncorrected ERA5 is on average {f2(g.loc['ongecorrigeerd'].txx)} °C off on the warmest day at the coast; "
                    f"with the current correction {f2(g.loc['suite nu'].txx)} °C."))
    if b.diag is not None:
        k, ks = b.diag.spreiding_ruw.mean(), b.diag.spreiding_suite.mean()
        uit.append((f"ERA5 heeft gemiddeld {k*100:.0f}% van de werkelijke dag-op-dagspreiding van het dagmaximum; met de "
                    f"kustcorrectie van de suite {ks*100:.0f}%." if nl else
                    f"ERA5 has on average {k*100:.0f}% of the real day-to-day spread of the daily maximum; with the suite's "
                    f"coastal correction {ks*100:.0f}%."))
    if b.factoren is not None:
        for zone, u in b.factoren["zones"].items():
            a = u.get("abs_txx_toets") or {}
            tg, ts, t0 = u.get("toets_gekozen", {}), u.get("toets_suite", {}), u.get("toets_ongecorrigeerd", {})
            w = u.get("waarschuwing")
            uit.append((f"{zone} – in de suite: {in_suite_tekst(u, taal)}. Op de toetsstations is de gemiddelde absolute fout op "
                        f"de warmste dag {g2(a.get('ongecorrigeerd'))} °C zonder correctie, {g2(a.get('suite'))} met de suite "
                        f"en {g2(a.get('gekozen'))} met de gekozen vorm ({vorm_tekst(u, taal)}); MAE van het dagmaximum "
                        f"{g2(t0.get('dagmax_mae'))}, {g2(ts.get('dagmax_mae'))} en {g2(tg.get('dagmax_mae'))}."
                        + (" Waarschuwing: ERA5 is hier op de warmste dag onbetrouwbaar." if w else "") if nl else
                        f"{ZONE_EN.get(zone, zone)} – in the suite: {in_suite_tekst(u, taal)}. On the test stations the mean "
                        f"absolute error on the warmest day is {g2(a.get('ongecorrigeerd'))} °C without correction, "
                        f"{g2(a.get('suite'))} with the suite and {g2(a.get('gekozen'))} with the chosen form "
                        f"({vorm_tekst(u, taal)}); daily-maximum MAE {g2(t0.get('dagmax_mae'))}, {g2(ts.get('dagmax_mae'))} "
                        f"and {g2(tg.get('dagmax_mae'))}."
                        + (" Warning: ERA5 is unreliable on the warmest day here." if w else "")))
        uit.append(("Buiten de zone Gematigd staat elke correctie ’s nachts uit: de Nederlandse nachtterm maakt de nachtfout "
                    "daar bij de meeste stations groter, het sterkst in de tropen." if nl else
                    "Outside the temperate zone every correction is off at night: the Dutch night term makes the night "
                    "error larger at most stations there, most of all in the tropics."))
    if b.meren is not None:
        g = b.meren.groupby("variant").mean(numeric_only=True)
        met = [i for i in g.index if "met meren" in str(i)]
        zonder = [i for i in g.index if "zonder meren" in str(i)]
        if met and zonder:
            helpt = g.loc[met[0]].dagmax_mae < g.loc[zonder[0]].dagmax_mae and \
                abs(g.loc[met[0]].txx) <= abs(g.loc[zonder[0]].txx) + 0.3
            uit.append((f"Grote binnenmeren: het meermasker {'helpt' if helpt else 'helpt niet'} (n = {b.meren.icao.nunique()})."
                        if nl else f"Large inland lakes: the lake mask {'helps' if helpt else 'does not help'} "
                        f"(n = {b.meren.icao.nunique()})."))
    if b.knmi is not None and len(b.knmi):
        gedrag = ", ".join(f"{r.naam}: {r.gedrag}" for _, r in b.knmi.iterrows())
        uit.append((f"Gedrag van de ERA5-fout aan de Nederlandse kust (A = schuift mee, B = groeit met hitte): {gedrag}; "
                    "betrouwbaar alleen voor de gehomogeniseerde reeksen van De Kooy, De Bilt en Vlissingen." if nl else
                    f"Behaviour of the ERA5 error at the Dutch coast (A = shifts along, B = grows with heat): {gedrag}; reliable "
                    "only for the homogenised series of De Kooy, De Bilt and Vlissingen."))
    uit.append("Voor Nederland blijft de correctie ongewijzigd." if nl else "For the Netherlands the correction stays unchanged.")
    return uit


def gevolgen(b: Bron, taal):
    nl = taal == "nl"
    uit = [
        ("HESTIA en PYROX (terugblik op een evenement): het niveau van de hitte telt. Buiten Nederland krijgt elke zone "
         "wat in het parameterbestand onder ‘in de suite’ staat: de nieuwe vorm, geen correctie of de huidige suite. "
         "Buiten de zone Gematigd staat de correctie ’s nachts overal uit." if nl else
         "HESTIA and PYROX (hindcast of an event): the level of the heat matters. Outside the Netherlands each zone gets "
         "what the parameter file lists under 'in the suite': the new form, no correction or the current suite. Outside "
         "the temperate zone the correction is off at night everywhere."),
        ("Voor de inbouw moet de suite voor de nachtregel dezelfde kustdefinitie gebruiken als THALASSA (zee binnen "
         "10 km, naast het eigen kustkenmerk), en moet de suite de zone van een plek kennen (Köppen-kaart en de vakken "
         "voor koude kusten, met controlesom)." if nl else
         "Before building it in, the suite must use the same coast definition for the night rule as THALASSA (sea "
         "within 10 km, besides its own coast flag), and the suite must know the zone of a place (Köppen map and "
         "cold-coast boxes, with checksum)."),
        ("Waarschuwing nodig: op koude kusten is ERA5 vaak te warm, en op kleine eilanden in koude zeestromen gedraagt ERA5 "
         "zich als zee. Daar helpt geen kustcorrectie." if nl else
         "Warning needed: on cold coasts ERA5 is often too warm, and on small islands in cold currents ERA5 behaves like sea. "
         "No coastal correction helps there."),
        ("Klimatos (zonder correctie, met waarschuwing): absolute getallen aan de kust (HEAT-Lim-uren, kans op 35 °C, EHS "
         "per 1000 deelnemers) zijn te gunstig. De gemeten onderschatting van de warmste dag per zone kan in die "
         "waarschuwing worden genoemd." if nl else
         "Klimatos (no correction, with a warning): absolute numbers at the coast (HEAT-Lim hours, chance of 35 °C, EHS "
         "per 1000 participants) are too favourable. The measured underestimation of the warmest day per zone can be "
         "named in that warning."),
        ("Klimatos, EHS-verhouding: een vaste kalibratiefout valt weg in de verhouding, een te smalle verdeling niet. De "
         "verhouding kan aan de kust te hoog uitvallen; de tekst in de suite die haar ‘robuust’ noemt, verdient "
         "deze kanttekening." if nl else
         "Klimatos, EHS ratio: a fixed calibration error cancels in the ratio, a too narrow distribution does not. The "
         "ratio can come out too high at the coast; the suite's text that calls it 'robust' deserves this caveat."),
    ]
    if b.factoren is not None:
        waar = [z_ for z_, u in b.factoren["zones"].items() if u.get("waarschuwing")]
        if waar:
            uit.append((f"Waarschuwing nodig in: {', '.join(waar)}. Daar zit ook de beste optie op de warmste dag gemiddeld meer "
                        "dan 3 °C naast; HESTIA moet daar melden dat ERA5 voor hitte onbetrouwbaar is." if nl else
                        f"Warning needed in: {', '.join(ZONE_EN.get(x, x) for x in waar)}. There even the best option is on "
                        "average more than 3 °C off on the warmest day; HESTIA must report there that ERA5 is unreliable "
                        "for heat."))
        dubbel = [z_ for z_, u in b.factoren["zones"].items() if in_suite(u) == "suite" and u.get("toets_suite")
                  and u.get("toets_ongecorrigeerd") and (u.get("abs_txx_toets") or {}).get("suite") is not None
                  and u["toets_suite"]["dagmax_mae"] > u["toets_ongecorrigeerd"]["dagmax_mae"]
                  and u["abs_txx_toets"]["suite"] < u["abs_txx_toets"]["ongecorrigeerd"]]
        if dubbel:
            uit.append((f"In {', '.join(dubbel)} maakt de huidige suite gewone dagen te warm (hogere MAE dan zonder correctie), "
                        "maar zit hij op de warmste dag dichter bij de meting. Voor een hittewaarschuwing weegt de warmste dag "
                        "zwaarder; daarom blijft daar de suite." if nl else
                        f"In {', '.join(ZONE_EN.get(x, x) for x in dubbel)} the current suite makes ordinary days too warm "
                        "(higher MAE than without correction), but on the warmest day it is closer to the observation. For a "
                        "heat warning the warmest day weighs more; that is why the suite stays there."))
    if b.knmi is not None and len(b.knmi):
        if (b.knmi.qm_mae < b.knmi.ruw_mae).mean() >= 0.5:
            uit.append("GEV-quantile mapping met een KNMI-station verbetert de jaarmaxima van ERA5; geschikt als optie voor "
                       "Klimatos waar een lange, homogene stationsreeks bestaat." if nl else
                       "GEV quantile mapping with a KNMI station improves the ERA5 annual maxima; suitable as an option for "
                       "Klimatos where a long, homogeneous station series exists.")
    return uit


def conclusies(b: Bron, taal):
    nl = taal == "nl"
    uit = []
    if b.basis is not None:
        uit.append(("ERA5 is aan de kust op de warmste dag wereldwijd te koel, en schommelt van dag tot dag te weinig." if nl
                    else "At the coast ERA5 is too cool on the warmest day worldwide, and varies too little from day to day."))
    if b.factoren is not None:
        zs = b.factoren["zones"].items()
        geen = [z_ for z_, u in zs if in_suite(u) == "geen" or (in_suite(u) == "gekozen" and u.get("keuze", {}).get("geen"))]
        over = [z_ for z_, u in zs if in_suite(u) == "gekozen" and not u.get("keuze", {}).get("geen")]
        niet = [z_ for z_, u in zs if in_suite(u) == "suite"]
        waar = [z_ for z_, u in zs if u.get("waarschuwing")]
        uit.append((f"De Nederlandse correctie past niet overal: de vorm verschilt per klimaatzone. Een nieuwe vorm in: "
                    f"{', '.join(over) or 'geen zone'}; geen correctie in: {', '.join(geen) or 'geen zone'}. De huidige "
                    f"suite blijft in: {', '.join(niet) or 'geen zone'} (buiten Gematigd alleen overdag)." if nl else
                    f"The Dutch correction does not fit everywhere: the form differs per climate zone. A new form in: "
                    f"{', '.join(ZONE_EN.get(x, x) for x in over) or 'no zone'}; no correction in: "
                    f"{', '.join(ZONE_EN.get(x, x) for x in geen) or 'no zone'}. The current suite stays in: "
                    f"{', '.join(ZONE_EN.get(x, x) for x in niet) or 'no zone'} (outside the temperate zone by day only)."))
        uit.append(("Voor een hittewaarschuwing beslist de warmste dag. Een correctie die gewone dagen beter maakt, kan de "
                    "warmste dag slechter maken; daarom is per zone gekozen op de absolute fout op de warmste dag, met de MAE "
                    "als tweede voorwaarde." if nl else
                    "For a heat warning the warmest day decides. A correction that improves ordinary days can make the "
                    "warmest day worse; therefore the choice per zone was made on the absolute error on the warmest day, "
                    "with the MAE as second condition."))
        uit.append(("De Nederlandse nachtterm corrigeert een fout die vooral boven open grasland op heldere, windstille "
                    "nachten optreedt; buiten het gematigde klimaat maakt hij de nacht meestal slechter en staat hij uit."
                    if nl else
                    "The Dutch night term corrects an error that occurs mainly over open grassland on clear, calm nights; "
                    "outside the temperate climate it usually makes the night worse and is switched off."))
        if waar:
            uit.append((f"In {', '.join(waar)} is ERA5 op de warmste dag met of zonder correctie onbetrouwbaar." if nl else
                        f"In {', '.join(ZONE_EN.get(x, x) for x in waar)} ERA5 is unreliable on the warmest day, with or "
                        "without correction."))
    if b.diag is not None:
        uit.append(("Waar de correctie misgaat, ligt de oorzaak in de referentie: de landcellen zijn in droge, mediterrane en "
                    "koude-kustzones 's middags warmer dan het kuststation." if nl else
                    "Where the correction fails, the cause lies in the reference: in arid, Mediterranean and cold-coast zones "
                    "the land cells are warmer than the coastal station in the afternoon."))
    uit.append(("Het aantal hittedagen uit ERA5 is te laag; verhoudingen (‘x keer zo vaak’) kunnen te hoog zijn." if nl else
                "The number of hot days from ERA5 is too low; ratios ('x times as often') can be too high."))
    if not b.compleet:
        uit.append("Deze conclusies zijn voorlopig: nog niet alle stappen zijn gedraaid." if nl else
                   "These conclusions are preliminary: not all steps have been run.")
    return uit


def bijlagen(d, b: Bron, taal, werk: Path, kop, p, tabel, figuur, groot):
    """Appendices: all stations with results without, with the current and with the chosen
    correction; lake stations; dropped stations; the Köppen map with the stations."""
    from docx.enum.section import WD_ORIENT, WD_SECTION
    from docx.shared import Pt
    nl = taal == "nl"

    def L(n, e):
        return n if nl else e

    sec = d.add_section(WD_SECTION.NEW_PAGE)
    sec.orientation = WD_ORIENT.LANDSCAPE
    sec.page_width, sec.page_height = sec.page_height, sec.page_width
    w = _breed(b)
    kop(L("Bijlage A. Alle stations: zonder, met de huidige en met de gekozen correctie",
          "Appendix A. All stations: without, with the current and with the chosen correction"))
    p(L("Fouten in °C (ERA5 − meting), over vijf seizoenen 2018–2022. Elke maat staat er drie keer: ‘zonder’ = ERA5 "
        "zonder correctie; ‘huidige suite’ = met de huidige kustcorrectie; ‘gekozen vorm’ = met de vorm die de fit voor "
        "de zone koos (ook waar die niet is overgenomen; wat werkelijk in de suite komt, staat in de kop van elke zone). "
        "Fout warmste dag (TXx): hoogste dagmaximum van ERA5 min het hoogste gemeten dagmaximum, per seizoen, gemiddeld "
        "over vijf seizoenen; negatief = ERA5 te koel. Fout dagmaximum (MAE): gemiddelde absolute fout van het "
        "dagmaximum over alle dagen. Fout ’s nachts (MAE): gemiddelde absolute fout over 0–5 uur zonnetijd; boven "
        "ongeveer 50° breedte vallen daar in de zomer enkele uren met zon in (zie Werkwijze). Spreiding: dag-op-"
        "dagspreiding van ERA5 zonder correctie gedeeld door die van de meting. Lettergrootte in deze bijlage kleiner om "
        "de tabel leesbaar op één regel per station te houden.",
        "Errors in °C (ERA5 − observation), over five seasons 2018–2022. Each measure appears three times: 'without' = "
        "ERA5 without correction; 'current suite' = with the current coastal correction; 'chosen form' = with the form "
        "the fit chose for the zone (also where it was not adopted; what actually goes into the suite is in the heading "
        "of each zone). Error warmest day (TXx): highest daily maximum of ERA5 minus the highest observed daily maximum, "
        "per season, averaged over five seasons; negative = ERA5 too cool. Error daily maximum (MAE): mean absolute "
        "error of the daily maximum over all days. Error at night (MAE): mean absolute error over 0–5 h solar time; above "
        "about 50° latitude this includes a few sunny hours in summer (see Methods). Spread: day-to-day spread of "
        "uncorrected ERA5 divided by that of the observation."))
    if w is None:
        p(T["nog_niet"][taal], cursief=True)
    else:
        for zone in [z_ for z_ in CONFIG["zones_in_onderzoek"] if z_ in set(w.zone)]:
            u = (b.factoren or {}).get("zones", {}).get(zone, {})
            over = u.get("overnemen", u.get("beter_dan_suite"))
            kop(f"{z(zone, taal)}: {vorm_tekst(u, taal) if u else '–'}"
                + ((L(" (in de suite)", " (in the suite)") if in_suite(u) == "gekozen" else
                    L(f" (in de suite: {in_suite_tekst(u, taal)})", f" (in the suite: {in_suite_tekst(u, taal)})"))
                   if u else ""), 2)
            sel = w[(w.zone == zone) & (w.type != "meer")].sort_values(["type", "icao"])
            rijen = [[r.icao, str(b.namen.get(r.icao, ""))[:24].title(), r.type, str(r.rol).split(" ")[0],
                      f2(r.txx_ruw), f2(r.txx_suite), f2(r.get("txx_nieuw")),
                      g2(r.dagmax_mae_ruw), g2(r.dagmax_mae_suite), g2(r.get("dagmax_mae_nieuw")),
                      g2(r.nacht_mae_ruw), g2(r.nacht_mae_suite), g2(r.get("nacht_mae_nieuw")), g2(r.spreiding_ruw)]
                     for _, r in sel.iterrows()]
            t = tabel(["ICAO", L("Naam", "Name"), "Type", L("Rol", "Role"), L("zonder", "without"), L("huidige suite", "current suite"), L("gekozen vorm", "chosen form"), L("zonder", "without"), L("huidige suite", "current suite"), L("gekozen vorm", "chosen form"), L("zonder", "without"), L("huidige suite", "current suite"), L("gekozen vorm", "chosen form"),
                       L("zonder", "without")], rijen,
                      groepen=[("", 4), (L("Fout warmste dag (TXx)", "Error warmest day (TXx)"), 3),
                               (L("Fout dagmaximum (MAE)", "Error daily maximum (MAE)"), 3),
                               (L("Fout ’s nachts (MAE)", "Error at night (MAE)"), 3), (L("Spreiding", "Spread"), 1)],
                      breedtes=[1.4, 3.6, 1.9, 1.4] + [1.65] * 9 + [1.9])
            for row in t.rows:
                for c in row.cells:
                    for par in c.paragraphs:
                        for run in par.runs:
                            run.font.size = Pt(10 if groot else 9)
    kop(L("Bijlage B. Meerstations", "Appendix B. Lake stations"))
    if b.meren is not None:
        m = b.meren.pivot_table(index="icao", columns="variant", values=["txx", "dagmax_mae", "nacht_mae"])
        var = list(dict.fromkeys(b.meren.variant))
        rijen = [[i, str(b.namen.get(i, ""))[:24].title()] + [f2(m.loc[i, ("txx", v)]) for v in var]
                 + [g2(m.loc[i, ("dagmax_mae", v)]) for v in var]
                 + [g2(m.loc[i, ("nacht_mae", v)]) for v in var] for i in m.index]

        def _kort(v):
            v = str(v)
            if "zonder meren" in v:
                return L("suite, kaart zonder meren", "suite, map without lakes")
            if "met meren" in v:
                return L("suite, kaart met meren", "suite, map with lakes")
            return L("zonder", "without")
        kk = [_kort(v) for v in var]
        tabel(["ICAO", L("Naam", "Name")] + kk * 3, rijen,
              groepen=[("", 2), (L("Fout warmste dag (TXx)", "Error warmest day (TXx)"), len(var)),
                       (L("Fout dagmaximum (MAE)", "Error daily maximum (MAE)"), len(var)),
                       (L("Fout ’s nachts (MAE)", "Error at night (MAE)"), len(var))])
        p(L("In °C. ‘Zonder’ = ERA5 zonder correctie; de twee suitevarianten verschillen alleen in de land-zeekaart.",
            "In °C. 'Without' = ERA5 without correction; the two suite variants differ only in the land-sea map."),
          cursief=True)
    else:
        p(T["nog_niet"][taal], cursief=True)
    kop(L("Bijlage C. Uitgesloten stations", "Appendix C. Dropped stations"))
    if b.uitgesloten:
        tabel([L("Station", "Station"), L("Naam", "Name"), L("Reden", "Reason")],
              [[k, str(b.namen.get(k, "")).title(), v] for k, v in sorted(b.uitgesloten.items())])
    else:
        p(L("Geen.", "None."))
    kop(L("Bijlage D. Köppen-Geigerkaart met de stations", "Appendix D. Köppen-Geiger map with the stations"))
    if KOPPEN.exists() and b.stations_alle is not None:
        from .kaarten import koppenkaart
        kp = werk / "resultaten" / f"_koppen_kaart_{taal}.png"
        try:
            koppenkaart(b.stations_alle, kp, KOPPEN,
                        L("THALASSA – stations op de Köppen-Geigerkaart (1991–2020)",
                          "THALASSA – stations on the Köppen-Geiger map (1991–2020)"),
                        uitgesloten=list(b.uitgesloten), taal=taal)
            figuur(kp, L("Köppen-Geigerklassen volgens Beck e.a. (2023), 1991–2020, 0,1°. Wit = geanalyseerd station "
                         "(vorm = rol), rood kruis = uitgesloten om homogeniteit.",
                         "Köppen-Geiger classes after Beck et al. (2023), 1991–2020, 0.1°. White = analysed station "
                         "(shape = role), red cross = dropped for homogeneity."), breedte=24)
        except Exception as e:  # noqa: BLE001 - the report must still be written
            p(L(f"Kaart niet gemaakt: {e}", f"Map not made: {e}"), cursief=True)
    else:
        p(L("Köppen-kaart niet gevonden (data/koppen_geiger_0p1.tif).", "Köppen map not found (data/koppen_geiger_0p1.tif)."),
          cursief=True)


BRONNEN = [
    "Beck, H.E. e.a. (2023). High-resolution (1 km) Köppen-Geiger maps for 1901–2099. Scientific Data 10, 724.",
    "Hersbach, H. e.a. (2020). The ERA5 global reanalysis. Q. J. R. Meteorol. Soc. 146, 1999–2049.",
    "Katz, R.W. & Brown, B.G. (1992). Extreme events in a changing climate: variability is more important than averages. Climatic Change 21, 289–302.",
    "Lange, S. (2019). Trend-preserving bias adjustment and statistical downscaling with ISIMIP3BASD. Geosci. Model Dev. 12, 3055–3070.",
    "Lewis, W., Yuter, S. & Miller, M. (2026). Is ERA5 fit for purpose? EGU General Assembly 2026, EGU26-15265 (congresbijdrage).",
    "Venema, V.K.C. e.a. (2012). Benchmarking homogenization algorithms for monthly data. Climate of the Past 8, 89–115.",
    "Alexandersson, H. (1986). A homogeneity test applied to precipitation data. Journal of Climatology 6, 661–675.",
    "Sandu, I., Beljaars, A., Bechtold, P., Mauritsen, T. & Balsamo, G. (2013). Why is it so difficult to represent stably stratified conditions in numerical weather prediction (NWP) models? J. Adv. Model. Earth Syst. 5, 117–133. https://doi.org/10.1002/jame.20013",
    "Raymond, C., Matthews, T. & Horton, R.M. (2020). The emergence of heat and humidity too severe for human tolerance. Science Advances 6, eaaw1838.",
    "Iqbal e.a. (2026). ERA5 can overstate changes in the frequency of extreme heat: a New Zealand case study. Int. J. Climatol.",
    "Natural Earth (10m lakes, public domain); NOAA Integrated Surface Database (ISD-Lite) en stationslijst isd-history; NOAA Historical Observing Metadata Repository (HOMR); KNMI daggegevens; Open-Meteo (era5_seamless).",
]
