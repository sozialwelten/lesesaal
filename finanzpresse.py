"""Finanzpresse: Zeitungsausgaben als PDF auswerten, zuerst das Handelsblatt.

Aufruf:
  .venv/bin/python finanzpresse.py                 neue Ausgaben aus dem Eingang verarbeiten
  .venv/bin/python finanzpresse.py --bis 17:30     ab dieser Uhrzeit keinen neuen Abschnitt beginnen
  .venv/bin/python finanzpresse.py --stand         zeigen, was offen ist (so fragt der Dirigent)
  .venv/bin/python finanzpresse.py --nur-zeigen    Seiten und Abschnitte zeigen, ohne Modell, ohne zu verschieben
  .venv/bin/python finanzpresse.py --probe 2       die ersten 2 Abschnitte auswerten und das Ergebnis samt
                                                   Zetteln zeigen, ohne etwas zu schreiben oder zu senden
  .venv/bin/python finanzpresse.py --probe 2 --ab 30
                                                   dasselbe ab Seite 30
  .venv/bin/python finanzpresse.py --ohne-senden   bis zur Notiz auf der Seite, dann anhalten; ein Lauf ohne den
                                                   Schalter verschickt danach Direktnachricht und Zettel
  .venv/bin/python finanzpresse.py --neu-ab notiz --ohne-senden
                                                   offene Ausgaben ab der Notiz neu durchlaufen, etwa nach einer
                                                   Änderung an Auswahl oder Zetteln; gespeicherte Antworten des
                                                   Modells werden wiederverwendet

Eingang: Für jede Zeitung aus [[finanzpresse.zeitung]] sucht das Programm in [finanzpresse] eingang
nach Dateien zum Muster der Zeitung, etwa HB_HEFTE_HB_*.pdf. Das Datum der Ausgabe steht im Dateinamen
(TTMMJJJJ vor .pdf). Eine neue Ausgabe kommt in den Ordner [finanzpresse] ablage (ohne diese Einstellung
nach DATEN/finanzpresse/<kennung>/) und in den Stand
DATEN/finanzpresse/stand.json. Liegt dieselbe Datei noch einmal im Eingang, wird sie dort gelöscht.
Heruntergeladen wird immer von Hand: keine automatischen Downloads aus Bibliotheksangeboten.

Ablauf je Ausgabe, jeder Schritt wird im Stand vermerkt, ein neuer Lauf macht dort weiter:
  1. auswerten: Text Seite für Seite (pdf_text.py), Kurs- und Anzeigenseiten fallen weg. Das Ressort einer
     Seite steht in ihrem ersten Wort ([finanzpresse] ressorts). Die Titelseite (nur Anreißer) und die
     Ressorts aus ressorts_aus fallen weg. Abschnitte von höchstens WOERTER_PRO_ABSCHNITT Wörtern gehen an das
     Modell. Es liefert Themen (je Artikel Seite, Titel, zwei Sätze, Fach aus [finanzpresse] faecher), in den
     begriffe_ressorts außerdem höchstens zwei Fachbegriffe je Abschnitt, ohne Erklärung, nur mit dem, was
     der Artikel dazu sagt. Für sie sucht wikipedia.py Artikel in der Wikipedia, das Modell wählt den
     passenden aus, und der Anfang seiner Zusammenfassung wird wörtlich übernommen. Ohne passenden Artikel
     kommt der Begriff nur unter „Zum Nachschlagen“ in die Notiz. Zu jedem Eintrag nennt das Modell eine
     wörtliche Belegstelle. Der Code sucht sie auf der angegebenen Seite; fehlt sie, fällt der Eintrag weg,
     ebenso ein Begriff, der nicht auf der Seite und in seiner Belegstelle steht, ein Begriff unter
     Relevanz 4 und einer mit leerem Kontext („Der Begriff wird … verwendet“). Themen, die denselben Artikel meinen (Anreißer auf
     der Titelseite und Artikel im Heft), werden zusammengefasst. Jede Antwort wird sofort unter
     DATEN/finanzpresse/auswertungen/ gespeichert. Nach einem Abbruch geht es beim nächsten
     Abschnitt weiter.
     Danach die Begriffe aus den eigenen Mitschriften (glossar.py): Der Code sucht sie ohne Modell als ganze
     Wörter. Was auf mehr als glossar_hoechstens_seiten Seiten vorkommt, ist hier Alltagssprache und fällt weg.
     Noch nicht eingeordnete Kandidaten ordnet das Modell einmalig ein. Für die besten Treffer, bevorzugt aus
     begriffe_ressorts, prüft es, ob der Begriff an der Fundstelle fachlich gemeint ist, und schreibt einen
     Satz, was der Artikel dazu sagt. Dann die Wikipedia, für diese Begriffe und für die vom Modell
     gefundenen: wikipedia.py sucht bis zu drei Artikel, das Modell wählt den passenden oder keinen.

     Erklärungen kommen nur aus der Wikipedia, wörtlich und mit Link. Das Modell erklärt keine Begriffe,
     und aus den Mitschriften wird nichts zitiert: Sie bestimmen, welche Begriffe zählen, und der Zettel
     nennt die Mitschrift, in der ein Begriff zuerst fett steht. Ohne passenden Artikel kommt ein Begriff
     unter „Zum Nachschlagen“, nie mit einer Erklärung aus anderer Quelle auf einen Zettel.
  2. notiz: Auswahl im Code nach Relevanz, Notiz „Handelsblatt vom TT.MM.JJJJ“ nach
     NOTIZEN/inhalt/notizen/ mit den Teilen „Finanzwissen“, „Themen nach Ressort“, „Begriffe“ und
     „Zum Nachschlagen“,
     dazu eine kurze Zusammenfassung für die Direktnachricht und die Quellenseite.
  3. hochladen: bauen.py --hochladen
  4. committen: Notiz und Quellenseite im Notizen-Repository committen und pushen
  5. nachricht: Zusammenfassung mit Link zur Notiz als Direktnachricht über nachricht.py
  6. zettel: bis zu glossar_je_ausgabe Begriffe aus den Mitschriften und bis zu neue_je_ausgabe weitere
     Begriffe, jeweils mit Wikipedia-Artikel (Vermerk #Wikipedia, bei Begriffen aus dem Lehrgang dazu
     #Mitschrift und die Zeile „Im Lehrgang: Mitschrift … vom …“), als Zettel über
     zettel-posten in das Konto [finanzpresse] zettel_konto (nur für Follower). Gepostete Begriffe stehen in
     DATEN/finanzpresse/begriffe.json und kommen frühestens nach wiederholung_tage wieder, dann mit dem
     neuen Artikel.

Kein Thread auf @lesesaal: Die Ausgaben kommen über eine Bibliothekslizenz, deshalb nur die Notiz auf der
Seite, die Direktnachricht und die Zettel im eigenen, nicht öffentlichen Konto. Die PDFs bleiben in der eigenen
Infrastruktur: lokal oder in der privaten Nextcloud, nie in einem Repository oder einer öffentlichen Ablage.

Stopp und Frist: Vor jedem Abschnitt prüft das Programm DATEN/stopp und --bis. Ist eines erreicht,
endet es mit Exit-Code 3, der Stand bleibt, der nächste Lauf macht weiter. Es nutzt dieselbe Sperre wie
der Tagesbetrieb (DATEN/tagesbetrieb.lock), damit beide nicht gleichzeitig das Modell und die Seite
nutzen. Ist sie belegt, endet es mit Exit-Code 5. --stand, --nur-zeigen und --probe kommen ohne Sperre aus. Nach [betrieb] fehlversuche Fehlern bleibt eine
Ausgabe liegen, bis ihr Zähler in stand.json zurückgesetzt wird.

Exit-Codes: 0 fertig oder nichts zu tun, 1 Fehler, 3 abgebrochen (Stopp oder Frist), 5 Sperre belegt.
"""

import argparse
import fcntl
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import time
import tomllib
from collections import Counter
from datetime import date, datetime, timedelta
from pathlib import Path

import requests

from auswerten import (PROJEKT, bericht, frage_modell, gleiche_an, profil_auszug, sauberer_hashtag,
                       vergib_hashtags, vergleichsform, vorhandene_hashtags, woerter, zu_voll)
from bauen import HOCHLADEN_GESCHEITERT, lies_env
import glossar
import wikipedia
from pdf_text import KOPF, ausgabennummer, lies_pdf

WOERTER_PRO_ABSCHNITT = 2400  # mit Interessenprofil und Aufgabe rund 5.000 Token Eingabe
ABSCHNITT_HOECHSTENS = 2500   # Antwort je Abschnitt; mit rund 3.500 Token Eingabe bleibt das im Kontext von 8.192
KURZ_HOECHSTENS = 600
MIN_RELEVANZ = 3
MIN_RELEVANZ_BEGRIFFE = 4
ALLTAGSWOERTER = {"investition", "investitionen", "kosten", "kostenentwicklung", "ausgaben", "einnahmen",
                  "huerden", "regulativehuerden", "oekosystem", "wachstum", "kontrolle", "finanzkontrolle",
                  "umsatz", "gewinn", "verlust", "preis", "preise", "unternehmen", "markt", "wirtschaft"}
AEHNLICH = 0.4                # Themen mit so viel gemeinsamem Wortschatz gelten als derselbe Artikel (Anreißer und Artikel)
AEHNLICH_SEITE = 0.2          # auf derselben Seite reicht weniger
WIKI_MINDESTENS = 80          # Zeichen, die vom Wikipedia-Satz beim Kürzen mindestens bleiben
KONTEXT_MINDESTENS = 100      # so viel Kontext muss bleiben, bevor statt seiner das Wikipedia-Zitat gekürzt wird
URL_ZEICHEN = 23              # so viele Zeichen zählt Mastodon für jeden Link
LEHRGANG_HOECHSTENS = 6
ROLLE = re.compile(r"(vorstand|vorständin|chef|chefin|direktor|direktorin|leiter|leiterin|manager|managerin|berater|"
                   r"beraterin|analyst|analystin|minister|ministerin|präsident|präsidentin|officer)$", re.I)
BEGRIFFE_IN_NOTIZ = 12
GLOSSAR_PRUEFEN = 2           # je gewünschtem Glossar-Zettel so viele Kandidaten prüfen lassen
BELEG_ANTEIL = 0.6
ZEICHEN_ZETTEL = 500
ZEICHEN_NACHRICHT = 470       # nachricht.py setzt „@konto “ davor und schneidet nach 490 Zeichen ab
ABGEBROCHEN = 3
BELEGT = 5
SCHRITTE = ["auswerten", "notiz", "hochladen", "committen", "nachricht", "zettel"]
PROFIL = ["Finanzen", "Lernstoff"]
KEINS = "keins"

VORGABEN = {
    "aktiv": True,
    "eingang": str(Path.home() / "Downloads"),
    "ablage": "",                     # Ordner für die PDFs; leer heißt DATEN/finanzpresse/<kennung>
    "zettel_konto": "hotelfachwesen",
    "zettel_posten": "",
    "glossar_je_ausgabe": 4,          # Begriffe aus den eigenen Mitschriften je Ausgabe als Zettel
    "neue_je_ausgabe": 3,             # vom Modell gefundene Begriffe mit Wikipedia-Erklärung je Ausgabe als Zettel
    "themen_hoechstens": 12,          # weitere Themen in der Notiz, nach Relevanz
    "themen_je_ressort": 3,           # davon höchstens so viele aus einem Ressort
    "glossar_hoechstens_seiten": 5,   # kommt ein Begriff auf mehr Seiten vor, ist er hier Alltagssprache
    "wiederholung_tage": 28,          # frühestens nach so vielen Tagen derselbe Begriff noch einmal
    "direktnachricht": True,
    "zettel_kopf": "==Finanzpresse==",
    "vermerk_wikipedia": "#Wikipedia",  # jeder Zettel: Erklärung wörtlich aus der Wikipedia, mit Link
    "vermerk_mitschrift": "#Mitschrift",  # zusätzlich, wenn der Begriff in den eigenen Mitschriften steht
    "faecher": ["Finanzmanagement", "Kosten- und Leistungsrechnung", "Jahresabschluss", "Steuern"],
    "ressorts": ["Inhalt", "Editorial", "Schwerpunkt", "Politik", "Politiker:in des Tages", "Meinung & Analyse",
                 "Unternehmen", "Unternehmer:in des Tages", "Wochenende", "Report", "Management", "Literatur",
                 "Kunstmarkt", "Finanzen", "Immobilien", "Märkte"],
    "ressorts_aus": ["Inhalt", "Literatur", "Kunstmarkt"],
    "begriffe_ressorts": ["Finanzen", "Märkte", "Unternehmen", "Immobilien"],
}
BETRIEB = {"fehlversuche": 3, "temperatur_pause": 83, "temperatur_weiter": 70, "temperatur_abfrage_sekunden": 15}


def log(text):
    print(f"{datetime.now():%H:%M:%S} {text}", flush=True)


def modell_bereitstellen(konf, nur_pruefen=False):
    """Sorgt dafür, dass das Modell ganz auf den Grafikkarten liegt. Liegt ein Teil auf dem Prozessor, weil
    beim Laden noch ein anderes Modell Grafikspeicher belegte, wird jede Anfrage drei- bis fünfmal langsamer
    (am 05.12.2026: 538 statt 110 Sekunden je Abschnitt bei 11 % auf dem Prozessor). Dann werden alle
    geladenen Modelle entladen und das eigene neu geladen. Gibt den Anteil auf den Grafikkarten zurück."""
    adresse, modell = konf["ollama"]["adresse"], konf["ollama"]["modell"]

    def anteil():
        for m in requests.get(f"{adresse}/api/ps", timeout=30).json().get("models", []):
            if modell in (m.get("name"), m.get("model")):
                return round(100 * m.get("size_vram", 0) / max(m.get("size", 1), 1))
        return None

    try:
        vorher = anteil()
        if vorher == 100:
            return 100
        if nur_pruefen:
            if vorher is not None:
                log(f"  ACHTUNG: Modell liegt nur zu {vorher} % auf den Grafikkarten. Die Probe lädt es nicht neu, "
                    "um laufende Aufgaben nicht zu stören, und wird langsamer")
            return vorher
        for m in requests.get(f"{adresse}/api/ps", timeout=30).json().get("models", []):
            requests.post(f"{adresse}/api/generate", json={"model": m["name"], "keep_alive": 0}, timeout=120)
        requests.post(f"{adresse}/api/generate", json={"model": modell, "prompt": "", "keep_alive": "15m"}, timeout=600)
        nachher = anteil()
    except (requests.RequestException, ValueError) as fehler:
        log(f"  Ollama nicht erreichbar: {fehler}")
        return None
    if vorher is not None:
        log(f"  Modell lag nur zu {vorher} % auf den Grafikkarten, neu geladen: jetzt {nachher} %")
    elif nachher is not None and nachher < 100:
        log(f"  ACHTUNG: Modell liegt nur zu {nachher} % auf den Grafikkarten, die Auswertung wird langsamer")
    return nachher


# Konfiguration und Stand

class Finanzpresse:
    def __init__(self, konf):
        self.konf = konf
        self.einst = {**VORGABEN, **konf.get("finanzpresse", {})}
        self.betrieb = {**BETRIEB, **konf.get("betrieb", {})}
        self.zeitungen = [z for z in self.einst.get("zeitung", []) if z.get("aktiv", True) is not False]
        self.daten = Path(konf["pfade"]["daten"])
        self.ordner = self.daten / "finanzpresse"
        self.notizen_repo = Path(konf["pfade"]["notizen"])
        self.notizordner = self.notizen_repo / "inhalt" / "notizen"
        self.stoppdatei = self.daten / "stopp"
        self.stand_pfad = self.ordner / "stand.json"
        self.begriffe_pfad = self.ordner / "begriffe.json"
        self.stand = self.lies(self.stand_pfad)
        self.bis = None

    @staticmethod
    def lies(pfad):
        return json.loads(pfad.read_text(encoding="utf-8")) if pfad.exists() else {}

    @staticmethod
    def schreib(pfad, daten):
        pfad.parent.mkdir(parents=True, exist_ok=True)
        tmp = pfad.with_suffix(".tmp")
        tmp.write_text(json.dumps(daten, ensure_ascii=False, indent=1), encoding="utf-8")
        tmp.replace(pfad)

    def speichere(self):
        self.schreib(self.stand_pfad, self.stand)

    def zeitung(self, kennung):
        return next((z for z in self.zeitungen if z["kennung"] == kennung), {"kennung": kennung, "name": kennung})

    def liegt(self, eintrag):
        return eintrag.get("versuche", 0) >= int(self.betrieb["fehlversuche"])

    def offene(self):
        return [(stem, e) for stem, e in sorted(self.stand.items()) if e["stufe"] != "fertig" and not self.liegt(e)]

    # Eingang

    @staticmethod
    def datum_aus_name(name, muster):
        treffer = re.search(muster or r"(\d{2})(\d{2})(\d{4})\.pdf$", name)
        if not treffer:
            return None
        tag, monat, jahr = (int(t) for t in treffer.groups()[:3])
        try:
            return date(jahr, monat, tag)
        except ValueError:
            return None

    def eingang(self):
        """[(zeitung, pfad, datum)] für alle passenden Dateien im Eingang."""
        ordner = Path(self.einst["eingang"]).expanduser()
        funde = []
        for zeitung in self.zeitungen:
            for pfad in sorted(ordner.glob(zeitung["muster"])):
                datum = self.datum_aus_name(pfad.name, zeitung.get("datum_muster"))
                if datum is None:
                    log(f"  {pfad.name}: kein Datum im Dateinamen, bleibt liegen")
                    continue
                funde.append((zeitung, pfad, datum))
        return funde

    @staticmethod
    def pruefsumme(pfad):
        h = hashlib.sha256()
        with open(pfad, "rb") as datei:
            while block := datei.read(8 * 1024 * 1024):
                h.update(block)
        return h.hexdigest()

    def ablage(self, zeitung):
        """Ordner, in den die PDFs einer Zeitung einsortiert werden."""
        if self.einst.get("ablage"):
            return Path(self.einst["ablage"]).expanduser()
        return self.ordner / zeitung["kennung"]

    def pdf_finden(self, stem):
        """Pfad der PDF zu einer Ausgabe. Liegt sie nicht mehr dort, wo der Stand sie vermerkt (etwa nach einem
        Wechsel der Ablage), wird in der Ablage nach demselben Dateinamen gesucht und der Stand berichtigt."""
        eintrag = self.stand[stem]
        pfad = Path(eintrag["datei"])
        if pfad.exists():
            return pfad
        zeitung = next((z for z in self.zeitungen if z["kennung"] == eintrag["zeitung"]), None)
        if zeitung:
            neu = self.ablage(zeitung) / pfad.name
            if neu.exists():
                eintrag["datei"] = str(neu)
                self.speichere()
                log(f"  {pfad.name}: liegt jetzt in der Ablage, Stand berichtigt")
                return neu
        return pfad

    def einsortieren(self):
        """Neue Ausgaben aus dem Eingang in die Ablage und in den Stand."""
        for zeitung, pfad, datum in self.eingang():
            stem = f"{datum:%Y-%m-%d}_{zeitung['kennung']}"
            ziel = self.ablage(zeitung) / pfad.name
            if stem in self.stand:
                if ziel.exists() and self.pruefsumme(ziel) == self.pruefsumme(pfad):
                    pfad.unlink()
                    log(f"  {pfad.name} liegt schon in der Ablage, Kopie im Eingang gelöscht")
                else:
                    log(f"  {pfad.name}: Ausgabe vom {datum:%d.%m.%Y} ist schon im Stand, Datei bleibt im Eingang")
                continue
            ziel.parent.mkdir(parents=True, exist_ok=True)
            shutil.move(str(pfad), ziel)
            self.stand[stem] = {"zeitung": zeitung["kennung"], "datei": str(ziel), "datum": f"{datum:%Y-%m-%d}",
                                "stufe": "auswerten", "versuche": 0, "fehler": "",
                                "eingang": datetime.now().isoformat(timespec="seconds")}
            self.speichere()
            log(f"  neu: {zeitung['name']} vom {datum:%d.%m.%Y} ({pfad.name})")

    # Lehrgang und gepostete Begriffe

    def faecher(self):
        return list(self.einst.get("faecher", []))

    def kuerzlich(self, begriff, ausser=None):
        """Wurde der Begriff innerhalb von wiederholung_tage gepostet oder ist er für eine andere offene
        Ausgabe vorgemerkt?"""
        schluessel = vergleichsform(begriff)
        grenze = (date.today() - timedelta(days=int(self.einst["wiederholung_tage"]))).isoformat()
        posts = self.lies(self.begriffe_pfad).get(schluessel, {}).get("posts", [])
        if any(p.get("datum", "") >= grenze for p in posts):
            return True
        return any(schluessel == vergleichsform(z["begriff"]) for stem, e in self.stand.items() if stem != ausser
                   and e["stufe"] != "fertig" for z in e.get("zettel", []))

    def gepostet_vermerken(self, begriff, ausgabe, adresse):
        daten = self.lies(self.begriffe_pfad)
        eintrag = daten.setdefault(vergleichsform(begriff), {"begriff": begriff, "posts": []})
        if not any(p.get("adresse") == adresse for p in eintrag["posts"]):
            eintrag["posts"].append({"datum": date.today().isoformat(), "ausgabe": ausgabe, "adresse": adresse})
        self.schreib(self.begriffe_pfad, daten)

    # Stopp, Frist, Temperatur

    def anhalten(self):
        if self.stoppdatei.exists():
            log("Stoppsignal erkannt.")
            return True
        if self.bis is not None and datetime.now() >= self.bis:
            log(f"Frist {self.bis:%H:%M} erreicht.")
            return True
        return False

    def temperatur(self):
        try:
            ausgabe = subprocess.run(["nvidia-smi", "--query-gpu=temperature.gpu", "--format=csv,noheader,nounits"],
                                     capture_output=True, text=True, timeout=20, check=True).stdout
            return max(int(z) for z in ausgabe.split() if z.strip().isdigit())
        except (OSError, subprocess.SubprocessError, ValueError):
            return None

    def abkuehlen(self):
        grad = self.temperatur()
        if grad is None or grad < self.betrieb["temperatur_pause"]:
            return
        beginn = time.monotonic()
        log(f"  Temperaturpause: {grad} °C, warte bis unter {self.betrieb['temperatur_weiter']} °C")
        while grad is not None and grad >= self.betrieb["temperatur_weiter"]:
            time.sleep(self.betrieb["temperatur_abfrage_sekunden"])
            grad = self.temperatur()
        log(f"  Pause beendet nach {(time.monotonic() - beginn) / 60:.1f} Minuten")


# Ressorts und Abschnitte

def ressorts_zuordnen(seiten, einst):
    """Ressort je Seite aus dem ersten Wort der Seite, sonst das der Seite davor. Die Titelseite (Kopfzeile mit
    Ausgabennummer am Anfang) und Ressorts aus ressorts_aus werden ausgelassen."""
    nach_wort = {name.split()[0]: name for name in einst.get("ressorts", [])}
    aus = set(einst.get("ressorts_aus", []))
    aktuell = ""
    for s in seiten:
        erstes = s["text"].split()[0] if s["text"].split() else ""
        aktuell = nach_wort.get(erstes, aktuell)
        s["ressort"] = aktuell
        if s["grund"]:
            continue
        if KOPF.search(s["text"][:200]):
            s["grund"] = "Titelseite"
        elif aktuell in aus:
            s["grund"] = f"Ressort {aktuell}"
    return seiten


def einheiten(seiten, mit_begriffen):
    """Ausgewertete Seiten als Einheiten (Seitennummer, Text, mit Begriffen); zu lange Seiten an Absätzen geteilt."""
    ergebnis = []
    for s in seiten:
        if s["grund"]:
            continue
        flag = s.get("ressort", "") in mit_begriffen
        if s["woerter"] <= WOERTER_PRO_ABSCHNITT:
            ergebnis.append((s["nr"], s["text"], flag))
            continue
        teil, n = [], 0
        for absatz in s["text"].split("\n\n"):
            k = len(absatz.split())
            if teil and n + k > WOERTER_PRO_ABSCHNITT:
                ergebnis.append((s["nr"], "\n\n".join(teil), flag))
                teil, n = [], 0
            teil.append(absatz)
            n += k
        if teil:
            ergebnis.append((s["nr"], "\n\n".join(teil), flag))
    return ergebnis


def abschnitte(einh):
    """Aufeinanderfolgende Einheiten zu Abschnitten von höchstens WOERTER_PRO_ABSCHNITT Wörtern. Ein neuer
    Abschnitt beginnt auch, wo Seiten mit und ohne Begriffssuche aneinanderstoßen."""
    gruppen, aktuell, n = [], [], 0
    for e in einh:
        k = len(e[1].split())
        if aktuell and (n + k > WOERTER_PRO_ABSCHNITT or e[2] != aktuell[-1][2]):
            gruppen.append(aktuell)
            aktuell, n = [], 0
        aktuell.append(e)
        n += k
    if aktuell:
        gruppen.append(aktuell)
    return gruppen


def teile(roh, gruppe, fertig):
    """Ein Abschnitt, der für das Modell zu lang war, steht im Zwischenstand als {"geteilt": true}; seine
    Hälften stehen unter eigenen Schlüsseln, geteilt wird immer in der Mitte. fertig=True liefert
    [(Eintrag, Teilgruppe)] der ausgewerteten Teile, fertig=False die Teilgruppen, die noch fehlen."""
    eintrag = roh.get("abschnitte", {}).get(schluessel(gruppe))
    if eintrag is None:
        return [] if fertig else [gruppe]
    if eintrag.get("geteilt") and len(gruppe) > 1:
        mitte = len(gruppe) // 2
        return teile(roh, gruppe[:mitte], fertig) + teile(roh, gruppe[mitte:], fertig)
    return [(eintrag, gruppe)] if fertig and "antwort" in eintrag else []


def schluessel(gruppe):
    """Feste Kennung eines Abschnitts für den Zwischenstand, etwa „5:0|6:0“."""
    zaehler, teile = {}, []
    for nr, *_ in gruppe:
        zaehler[nr] = zaehler.get(nr, -1) + 1
        teile.append(f"{nr}:{zaehler[nr]}")
    return "|".join(teile)


def seitenbereich(gruppe):
    von, bis = gruppe[0][0], gruppe[-1][0]
    return f"S. {von}" if von == bis else f"S. {von} bis {bis}"


def aufgabe(faecher, mit_begriffen):
    liste = ", ".join(faecher) if faecher else "keine Angabe"
    text = (
        "Lehrgang: Michael bereitet sich auf die Prüfung zum Geprüften Bilanzbuchhalter vor. "
        f"Fächer: {liste}.\n\n"
        + ("Aufgabe: Lies die Seiten oben und fülle zwei Listen.\n\n" if mit_begriffen
           else "Aufgabe: Lies die Seiten oben und fülle die Liste themen.\n\n")
        + ("themen: die Artikel dieser Seiten, je Artikel ein Eintrag, höchstens fünf, die relevantesten. "
        "Werbung, Anzeigen, Impressum, Leserbriefe, Wetter und Kurstabellen weglassen, ebenso kurze Anreißer, "
        "die nur auf einen Artikel an anderer Stelle im Heft verweisen.\n"
        "- seite: die Zahl aus [Seite N], auf der der Artikel steht.\n"
        "- titel: worum es geht, höchstens acht Wörter, auf Deutsch.\n"
        "- zusammenfassung: zwei Sätze, nur was im Artikel steht, mit den wichtigsten Zahlen. "
        "Kein eigenes Wissen ergänzen.\n"
        "- beleg: ein wörtliches Stück aus dem Artikel, fünf bis acht Wörter, genau so, wie es dasteht.\n"
        f"- fach: das Fach aus dem Lehrgang, dessen Prüfungsstoff der Artikel behandelt, sonst {KEINS}. Nur wenn "
        "der Artikel ein Verfahren oder Instrument aus diesem Fach erklärt oder anwendet, etwa eine Anleihe, einen "
        "Kredit, Leasing, Factoring, eine Kapitalerhöhung, Abschreibungen, Rückstellungen, eine Kalkulation oder "
        f"eine Steuerregel. Dass es um Geld, Preise, Kurse oder Kosten geht, reicht nicht: dann {KEINS}.\n"
        "- kursthema: wenn fach nicht keins ist, das Fachthema in wenigen Worten, etwa Anleihen oder "
        "Zinsrisiko, sonst leer.\n"
        "- relevanz: 1 bis 5, wie gut der Artikel zum Interessenprofil und zum Lehrgang passt.\n")
    )
    if not mit_begriffen:
        return text
    return text + (
        "\nbegriffe: Fachbegriffe, die wörtlich auf diesen Seiten stehen und in der Fachsprache von Finanzierung, "
        "Kapitalmarkt, Bankwesen, Rechnungswesen, Bilanzierung, Controlling oder Steuern eine feste Bedeutung "
        "haben, so wie sie in einem Lehrbuch oder Glossar für Bilanzbuchhalter stehen. Beispiele für solche "
        "Begriffe: Disagio, Wechsel, Rating, Leitzins, Rendite, Anleihe, Dividende, Abschreibung, Rückstellung, "
        "EBITDA, Eigenkapitalquote, Liquidität, Bürgschaft, Factoring, Leverage, Spread. Keine Wörter der "
        "Alltagssprache wie Investition, Kosten, Kostenentwicklung, Ausgaben, Hürden, Ökosystem, Wachstum oder "
        "Kontrolle, keine Namen von Firmen, Personen, Behörden oder Gesetzen. Höchstens zwei. Steht kein solcher "
        "Begriff auf den Seiten, bleibt die Liste leer.\n"
        "- begriff: der Fachbegriff in der Grundform, so wie er im Text vorkommt.\n"
        "- seite: die Zahl aus [Seite N], auf der er vorkommt.\n"
        "- beleg: ein wörtliches Stück aus dem Text, das den Begriff enthält, fünf bis acht Wörter, genau so, wie "
        "es dasteht.\n"
        "- kontext: ein Satz über den Sachverhalt im Artikel, mit Namen und Zahlen, etwa „Drei KI-Konzerne sind "
        "dieses Jahr an die Börse gegangen oder planen ihren IPO für 2027.“ Der Satz beginnt nicht mit „Der "
        "Begriff“, sagt nicht, dass der Begriff verwendet wird, und hat höchstens 160 Zeichen.\n"
        f"- fach: das Fach aus dem Lehrgang, zu dem der Begriff gehört, sonst {KEINS}.\n"
        "- hashtags: ein bis zwei deutsche Schlagwörter zum Sachgebiet, ohne Raute, zusammengeschrieben mit "
        "großem Anfangsbuchstaben, etwa Finanzierung oder Kapitalmarkt.\n"
        "- relevanz: 1 bis 5, wie wichtig der Begriff für den Lehrgang ist."
    )


def schema(faecher, mit_begriffen):
    fach = {"type": "string", "enum": list(faecher) + [KEINS]}
    thema = {"type": "object", "properties": {
        "seite": {"type": "integer"}, "titel": {"type": "string"}, "zusammenfassung": {"type": "string"},
        "beleg": {"type": "string"}, "fach": fach, "kursthema": {"type": "string"},
        "relevanz": {"type": "integer", "minimum": 1, "maximum": 5}},
        "required": ["seite", "titel", "zusammenfassung", "beleg", "fach", "kursthema", "relevanz"]}
    begriff = {"type": "object", "properties": {
        "begriff": {"type": "string"}, "seite": {"type": "integer"}, "beleg": {"type": "string"},
        "kontext": {"type": "string"}, "fach": fach,
        "hashtags": {"type": "array", "items": {"type": "string"}},
        "relevanz": {"type": "integer", "minimum": 1, "maximum": 5}},
        "required": ["begriff", "seite", "beleg", "kontext", "fach", "hashtags", "relevanz"]}
    if not mit_begriffen:
        return {"type": "object", "properties": {"themen": {"type": "array", "items": thema}}, "required": ["themen"]}
    return {"type": "object", "properties": {"themen": {"type": "array", "items": thema},
                                             "begriffe": {"type": "array", "items": begriff}},
            "required": ["themen", "begriffe"]}


def beleg_passt(beleg, text):
    gesucht = [w for w in woerter(beleg) if len(w) > 2]
    if len(gesucht) < 3:
        return False
    vorhanden = set(woerter(text))
    return sum(w in vorhanden for w in gesucht) / len(gesucht) >= BELEG_ANTEIL


def stamm(wort):
    """Wort ohne die letzten zwei Buchstaben bei langen Wörtern, damit Beugungen passen."""
    w = vergleichsform(wort)
    return w[: max(5, len(w) - 2)] if len(w) > 6 else w


def begriff_im_text(begriff, text):
    """Steht der Begriff (jedes Wort ab vier Buchstaben fast ganz, gebeugt erlaubt) im Text?"""
    teile = [stamm(w) for w in woerter(begriff) if len(w) >= 4] or [vergleichsform(begriff.strip())]
    klein = vergleichsform(text)
    return all(t and t in klein for t in teile)


def ist_meta(kontext):
    """Sagt der Satz nur, dass ein Begriff vorkommt („Der Begriff IPO wird im Kontext … verwendet“)?"""
    k = kontext.strip().lower()
    return not k or bool(re.search(r"^(der|dieser|den) (fach)?begriff\b|\bim kontext\b|\bwird [^.]{0,40}\b(verwendet|genannt|erwähnt)\b", k))


def pruefe(antwort, gruppe, gruende):
    """Behält nur Einträge mit gültiger Seite und gefundener Belegstelle."""
    texte = {}
    for nr, text, *_ in gruppe:
        texte[nr] = texte.get(nr, "") + "\n" + text
    themen, begriffe = [], []
    for t in antwort.get("themen", []):
        text = texte.get(t.get("seite"))
        if text is None:
            gruende["Seite falsch"] += 1
        elif not beleg_passt(t.get("beleg", ""), text):
            gruende["kein Beleg"] += 1
        elif t.get("relevanz", 0) < MIN_RELEVANZ:
            gruende["Relevanz"] += 1
        else:
            themen.append(t)
    for b in antwort.get("begriffe", []):
        text = texte.get(b.get("seite"))
        if text is None:
            gruende["Seite falsch"] += 1
        elif not begriff_im_text(b.get("begriff", ""), text):
            gruende["Begriff nicht im Text"] += 1
        elif not begriff_im_text(b.get("begriff", ""), b.get("beleg", "")):
            gruende["Begriff nicht im Beleg"] += 1
        elif vergleichsform(re.sub(r"\W+", "", b.get("begriff", ""))) in ALLTAGSWOERTER:
            gruende["Alltagswort"] += 1
        elif not beleg_passt(b.get("beleg", ""), text):
            gruende["kein Beleg"] += 1
        elif b.get("relevanz", 0) < MIN_RELEVANZ_BEGRIFFE:
            gruende["Relevanz"] += 1
        elif ist_meta(b.get("kontext", "")):
            gruende["Kontext leer"] += 1
        else:
            begriffe.append(b)
    return themen, begriffe


# Auswahl, Notiz, Zettel

def einmalig(eintraege, feld):
    """Je Titel oder Begriff der relevanteste Eintrag."""
    beste = {}
    for e in eintraege:
        k = vergleichsform(re.sub(r"\W+", "", e.get(feld, "")))
        if k and (k not in beste or e["relevanz"] > beste[k]["relevanz"]):
            beste[k] = e
    return list(beste.values())


def ohne_dubletten(themen):
    """Fasst Themen zusammen, die denselben Artikel meinen, etwa den Anreißer auf der Titelseite und den
    Artikel im Heft. Behalten wird der relevantere, bei Gleichstand der auf der späteren Seite."""
    def wortschatz(t):
        return {w for w in woerter(f"{t['titel']} {t['zusammenfassung']}") if len(w) > 3}
    behalten = []
    for t in sorted(themen, key=lambda t: (-t["relevanz"], -t["seite"])):
        w = wortschatz(t)
        if any(len(w & wortschatz(b)) / max(1, len(w | wortschatz(b)))
               >= (AEHNLICH_SEITE if b["seite"] == t["seite"] else AEHNLICH) for b in behalten):
            continue
        behalten.append(t)
    return behalten


def erste_saetze(text, zeichen):
    """So viele ganze Sätze, wie in zeichen passen; mindestens der erste, notfalls gekürzt."""
    saetze = re.split(r"(?<=[.!?])\s+", text.strip())
    ergebnis = ""
    for satz in saetze:
        kandidat = f"{ergebnis} {satz}".strip()
        if len(kandidat) > zeichen:
            break
        ergebnis = kandidat
    if not ergebnis:
        ergebnis = saetze[0][: max(0, zeichen - 1)].rstrip() + "…"
    return ergebnis


def hashtag(wort):
    """Begriff als Hashtag: Wörter zusammengeschrieben, jedes mit großem Anfangsbuchstaben."""
    teile = re.findall(r"[\wÄÖÜäöüß]+", wort)
    return "".join(t[:1].upper() + t[1:] for t in teile)


ADJEKTIV = re.compile(r"(isch|lich|ig|al|iv|ell|är|bar|ant|ent)e[nrs]?$")


def mitschrift_angaben(stem):
    """Aus „2026-10-01_Finanzmanagement_Finanzplanung-Kapitalbedarf“: Bezeichnung, Fach und Themenwörter."""
    teile = stem.split("_")
    try:
        datum = date.fromisoformat(teile[0]).strftime("%d.%m.%Y")
    except ValueError:
        datum = ""
    fach = teile[1] if len(teile) > 1 else ""
    woerter = [w for w in re.split(r"[-_]", teile[2]) if w] if len(teile) > 2 else []
    themen, vorne = [], ""
    for w in woerter:
        if ADJEKTIV.search(w):           # „Dynamische-Investitionsrechnung“ ergibt einen Hashtag, nicht zwei
            vorne += w
            continue
        w, vorne = vorne + w, ""
        if len(w) > 3 and w.lower() not in ("und", "oder"):
            themen.append(w)
    return f"Mitschrift {fach}" + (f" vom {datum}" if datum else ""), fach, themen


def mastodon_laenge(text):
    """Zeichen, wie Mastodon sie zählt: jeder Link als URL_ZEICHEN."""
    return len(re.sub(r"https?://\S+", "x" * URL_ZEICHEN, text))


def zetteltext(z, zeitung, nr, datum, fusszeile, kopfzeile=""):
    """Ein Zettel nach den Konventionen der Zettelkasten-Konten: oben die Kennzeichnung (etwa ==Finanzpresse==)
    und die Hashtags als Überschrift, dann die Erklärung mit ihrer Herkunft, was der Artikel sagt, die
    Fundstelle und als eigener letzter Absatz die Sammel-Hashtags mit dem Vermerk. Kein Markdown, höchstens
    500 Zeichen, gezählt wie bei Mastodon. Wird es eng, fallen zuerst die zusätzlichen Hashtags der Überschrift
    weg, dann wird an Satzgrenzen gekürzt, zuerst der Kontext, dann die Erklärung. Reicht das nicht, wird der
    Kontext an einer Wortgrenze gekürzt, solange KONTEXT_MINDESTENS Zeichen bleiben; sonst das Wikipedia-Zitat
    (der Link führt zum ganzen Satz)."""
    def grundform(h):
        return re.sub(r"(en|es|e|n|s)$", "", h.lower().lstrip("#"))
    gesehen = {grundform(hashtag(z["begriff"]))}
    zusatz = []
    for h in (sauberer_hashtag(h) for h in z["kopf_tags"]):
        if h and grundform(h) not in gesehen:       # nicht #Geschäftsmodell und #Geschäftsmodelle
            gesehen.add(grundform(h))
            zusatz.append(h)
    zusatz = zusatz[:2]
    tags = fusszeile.split() + [("#" + hashtag(z["fach"])) for _ in [0] if z.get("fach") and z["fach"] != KEINS]
    tags = list(dict.fromkeys(tags + z["vermerk"].split()))
    quelle = f"{zeitung['name']}" + (f" Nr. {nr}" if nr else "") + f" vom {datum:%d.%m.%Y}, S. {z['seite']}"
    voll_e, voll_k = z["erklaerung"].strip(), z["kontext"].strip()
    kurz_e = re.split(r"(?<=[.!?])\s+", voll_e, maxsplit=1)[0]
    kurz_k = re.split(r"(?<=[.!?])\s+", voll_k, maxsplit=1)[0]

    def bauen(kopf_zusatz, erklaerung, kontext):
        kopf = list(dict.fromkeys(h for h in [hashtag(z["begriff"])] + kopf_zusatz if h))
        rahmen = ([kopfzeile] if kopfzeile else []) + ["#" + " #".join(kopf), "", erklaerung] \
            + ([z["herkunft"]] if z.get("herkunft") else []) \
            + ([z["lehrgang"]] if z.get("lehrgang") else []) \
            + ["", f"Im Artikel: {kontext}", "", quelle, "", " ".join(tags)]
        return "\n".join(rahmen)

    for kopf_zusatz in (zusatz, []):
        for erklaerung, kontext in ((voll_e, voll_k), (voll_e, kurz_k), (kurz_e, kurz_k)):
            text = bauen(kopf_zusatz, erklaerung, kontext)
            if mastodon_laenge(text) <= ZEICHEN_ZETTEL:
                return text
    # Kontext an einer Wortgrenze kürzen, solange genug davon bleibt; sonst bei Wikipedia-Zetteln das Zitat
    # kürzen, der Link führt zum ganzen Text
    text = bauen([], kurz_e, "")
    platz = ZEICHEN_ZETTEL - mastodon_laenge(text) - 1
    if z.get("art") == "wikipedia" and platz < KONTEXT_MINDESTENS:
        platz_e = ZEICHEN_ZETTEL - mastodon_laenge(bauen([], "", kurz_k)) - 1
        if platz_e >= WIKI_MINDESTENS:
            return bauen([], kurz_e[:platz_e].rsplit(" ", 1)[0].rstrip(",;:") + "…", kurz_k)
    kontext = kurz_k if len(kurz_k) <= platz else kurz_k[:platz].rsplit(" ", 1)[0] + "…"
    return bauen([], kurz_e, kontext)


def schreibe_notiz(pfad, titel, datum, zeitung, nr, kopfzeile, tags, lehrgang, themen, glossar_treffer,
                   wiki_treffer, nachschlagen, seiten):
    ausgelassen = [s for s in seiten if s["grund"]]
    tabellen = sum(1 for s in ausgelassen if s["grund"].startswith("Tabellen"))
    zeilen = [
        "---",
        f"title: {json.dumps(titel, ensure_ascii=False)}",
        f"date: {datum:%Y-%m-%d}",
        f"quelle: {json.dumps(zeitung['kennung'])}",
        f"quelle_name: {json.dumps(zeitung['name'], ensure_ascii=False)}",
        'zweck: "finanzen"',
        'format: "zeitung"',
        f"tags: {json.dumps(tags, ensure_ascii=False)}",
        'status: "ungeprüft"',
        'folgenseite: ""',
        'audio: ""',
        "---",
        "",
        "Notiz zur Ausgabe" + (f" Nr. {nr}" if nr else "") + f" vom {datum:%d.%m.%Y}"
        + (f" ({kopfzeile.split(',')[0].strip().title()})" if kopfzeile and "WOCHENENDE" in kopfzeile else "")
        + f": {len(seiten)} Seiten, davon {len(seiten) - len(ausgelassen)} ausgewertet"
        + (f", {tabellen} {'Kurs- oder Tabellenseite' if tabellen == 1 else 'Kurs- und Tabellenseiten'} ausgelassen"
           if tabellen else "") + ".",
    ]
    if lehrgang:
        zeilen += ["", "## Finanzwissen", ""]
        for t in lehrgang:
            thema = f", {t['kursthema']}" if t.get("kursthema") else ""
            ort = (t["ressort"] + ", " if t.get("ressort") else "") + f"S. {t['seite']}"
            zeilen.append(f"- **{t['titel']}** ({ort}{thema}): {t['zusammenfassung']}")
    if themen:
        zeilen += ["", "## Weitere Themen nach Ressort" if lehrgang else "## Themen nach Ressort"]
        ressort = None
        for t in themen:
            if t.get("ressort", "") != ressort:
                ressort = t.get("ressort", "")
                zeilen += ["", f"### {ressort or 'Ohne Ressort'}", ""]
            zeilen.append(f"- **{t['titel']}** (S. {t['seite']}): {t['zusammenfassung']}")
    if glossar_treffer or wiki_treffer:
        zeilen += ["", "## Begriffe", ""]
        for z in glossar_treffer + wiki_treffer:
            lehrgang = f", im Lehrgang: {z['lehrgang']}" if z.get("lehrgang") else ""
            zeilen.append(f"- **{z['begriff']}** (S. {z['seite']}{lehrgang}): {z['kontext']} "
                          f"Erklärung in der Wikipedia: [{z['wiki_titel']}]({z['wiki_url']})")
    if nachschlagen:
        zeilen += ["", "## Zum Nachschlagen", ""]
        for b in nachschlagen:
            lehrgang = f", im Lehrgang: {b['lehrgang']}" if b.get("lehrgang") else ""
            zeilen.append(f"- **{b['begriff']}** (S. {b['seite']}{lehrgang}): {b['kontext'].strip()}")
    pfad.parent.mkdir(parents=True, exist_ok=True)
    pfad.write_text("\n".join(zeilen) + "\n", encoding="utf-8")


def schreibe_quellenseite(pfad, zeitung):
    if pfad.exists():
        return False
    pfad.parent.mkdir(parents=True, exist_ok=True)
    pfad.write_text(
        "---\n"
        f"title: {json.dumps(zeitung['name'], ensure_ascii=False)}\n"
        "---\n\n"
        f"Notizen zu einzelnen Ausgaben der Zeitung {zeitung['name']}. Jede Ausgabe wird als PDF über die Bibliothek geladen, "
        "ein lokales Sprachmodell wählt Themen nach dem Interessenprofil und dem Bilanzbuchhalter-Lehrgang aus "
        "und sucht Fachbegriffe aus dem Lehrgang. Erklärungen stammen aus den eigenen Mitschriften oder wörtlich "
        "aus der Wikipedia, nie vom Modell. Kurs- und Tabellenseiten werden ausgelassen.\n",
        encoding="utf-8")
    return True


# Ablauf

class Lauf:
    def __init__(self, fp, stem, eintrag, probe=0, ab=0):
        self.fp, self.stem, self.eintrag, self.probe, self.ab = fp, stem, eintrag, probe, ab
        self.zeitung = fp.zeitung(eintrag["zeitung"])
        self.datum = date.fromisoformat(eintrag["datum"])
        self.pdf = fp.pdf_finden(stem) if stem in fp.stand else Path(eintrag["datei"])
        self.roh_pfad = fp.ordner / "auswertungen" / f"{stem}.json"
        self.titel = f"{self.zeitung['name']} vom {self.datum:%d.%m.%Y}"

    def setze(self, stufe, **mehr):
        self.eintrag.update(stufe=stufe, versuche=0, fehler="", **mehr)
        self.eintrag["geaendert"] = datetime.now().isoformat(timespec="seconds")
        self.fp.speichere()

    def scheitert(self, text):
        self.eintrag["versuche"] = self.eintrag.get("versuche", 0) + 1
        self.eintrag["fehler"] = text
        self.fp.speichere()
        log(f"  FEHLER ({self.eintrag['versuche']}. Versuch, {self.eintrag['stufe']}): {text}")

    def seiten(self):
        seiten, kopf = lies_pdf(self.pdf)
        return ressorts_zuordnen(seiten, self.fp.einst), kopf, ausgabennummer(kopf)

    def auswerten(self):
        """Schritt 1. Gibt True zurück, wenn alle Abschnitte ausgewertet sind."""
        seiten, kopf, nr = self.seiten()
        faecher = self.fp.faecher()
        gruppen = abschnitte(einheiten(seiten, set(self.fp.einst.get("begriffe_ressorts", []))))
        roh = self.fp.lies(self.roh_pfad) if not self.probe else {}
        roh.setdefault("abschnitte", {})
        roh.update(kopf=kopf, nr=nr, faecher=faecher)
        if self.probe:
            gruppen = [g for g in gruppen if g[0][0] >= self.ab][: self.probe]
        offen = [t for g in gruppen for t in teile(roh, g, fertig=False)]
        log(f"{self.titel}: {len(seiten)} Seiten, {sum(1 for s in seiten if not s['grund'])} ausgewertet, "
            f"{len(gruppen)} Abschnitte, davon {len(offen)} offen; Fächer: {', '.join(faecher) or 'keine'}")
        if offen:
            modell_bereitstellen(self.fp.konf, nur_pruefen=bool(self.probe))
            notizen = self.fp.notizen_repo
            profil = profil_auszug((notizen / "interessenprofil.md").read_text(encoding="utf-8"), PROFIL)
        warteschlange = list(offen)
        while warteschlange:
            if self.fp.anhalten():
                if not self.probe:
                    self.fp.schreib(self.roh_pfad, roh)
                return False
            self.fp.abkuehlen()
            gruppe = warteschlange.pop(0)
            mit_begriffen = gruppe[0][2]
            text = "\n\n".join(f"[Seite {s}]\n{t}" for s, t, _ in gruppe)
            inhalt = (f"{seitenbereich(gruppe)} aus {self.zeitung['name']}" + (f" Nr. {nr}" if nr else "")
                      + f" vom {self.datum:%d.%m.%Y}:\n\n{text}\n\n---\n\nInteressenprofil:\n\n{profil}\n\n---\n\n"
                      + aufgabe(faecher, mit_begriffen))
            antwort_roh, statistik = frage_modell(self.fp.konf, inhalt, schema(faecher, mit_begriffen),
                                                  hoechstens_token=ABSCHNITT_HOECHSTENS)
            abgeschnitten = statistik["ausgabe_token"] >= ABSCHNITT_HOECHSTENS
            if (zu_voll(statistik) or abgeschnitten) and len(gruppe) > 1:
                mitte = len(gruppe) // 2
                warteschlange[:0] = [gruppe[:mitte], gruppe[mitte:]]
                roh["abschnitte"][schluessel(gruppe)] = {"geteilt": True}  # Hälften kommen unter eigenen Schlüsseln
                if not self.probe:
                    self.fp.schreib(self.roh_pfad, roh)
                log(f"  {seitenbereich(gruppe)}: {'abgeschnitten' if abgeschnitten else 'zu lang'} "
                    f"({bericht(statistik)}), wird geteilt")
                continue
            try:
                antwort = json.loads(antwort_roh)
            except json.JSONDecodeError:
                antwort = {"themen": [], "begriffe": [], "nicht_lesbar": True}
            roh["abschnitte"][schluessel(gruppe)] = {"antwort": antwort, **statistik}
            if not self.probe:
                self.fp.schreib(self.roh_pfad, roh)
            gruende = Counter()
            themen, begriffe = pruefe(antwort, gruppe, gruende)
            weg = ", ".join(f"{n} {g}" for g, n in gruende.items()) or "keine"
            log(f"  {seitenbereich(gruppe)}: {len(themen)} Themen, {len(begriffe)} Begriffe"
                + (", Antwort nicht lesbar" if antwort.get("nicht_lesbar") else "")
                + f", aussortiert: {weg}; {bericht(statistik)}")
        self.roh = roh
        self.gruppen = gruppen
        self.seiten_liste = seiten
        return self.glossar_pruefen() and self.wikipedia_pruefen()

    # Begriffe aus den eigenen Mitschriften

    def glossar_frage(self, begriff, eintrag, nr, text):
        """Fragt, ob der Begriff an der Fundstelle fachlich gemeint ist und was der Artikel dazu sagt."""
        stelle = glossar.umfeld(begriff, text)
        inhalt = (
            f"Fachbegriff aus dem Lehrgang: {begriff}\nZeile aus der Mitschrift: {eintrag['zeile']}\n\n"
            f"Textstelle aus {self.zeitung['name']} vom {self.datum:%d.%m.%Y}, Seite {nr}:\n{stelle}\n\n---\n\n"
            "Aufgabe:\n"
            "- fachlich: true, wenn der Begriff in der Textstelle in seiner fachlichen Bedeutung gebraucht wird, "
            "nicht in einer Alltagsbedeutung (etwa Wechsel im Sinn von Veränderung oder Garantie im Sinn von "
            "Versprechen).\n"
            "- kontext: ein Satz über den Sachverhalt in der Textstelle, mit Namen und Zahlen, etwa „Drei "
            "KI-Konzerne sind dieses Jahr an die Börse gegangen oder planen ihren IPO für 2027.“ Der Satz beginnt "
            "nicht mit „Der Begriff“, sagt nicht, dass der Begriff verwendet wird, und hat höchstens 160 Zeichen.\n"
            "- beleg: ein wörtliches Stück aus der Textstelle, fünf bis acht Wörter, das den Begriff enthält."
        )
        schema_frage = {"type": "object", "properties": {"fachlich": {"type": "boolean"}, "kontext": {"type": "string"},
                                                         "beleg": {"type": "string"}},
                        "required": ["fachlich", "kontext", "beleg"]}
        for versuch in (1, 2):
            roh, statistik = frage_modell(self.fp.konf, inhalt, schema_frage, hoechstens_token=KURZ_HOECHSTENS)
            try:
                antwort = json.loads(roh)
            except json.JSONDecodeError:
                antwort = {"fachlich": False, "kontext": "", "beleg": ""}
            if not (antwort.get("fachlich") and ist_meta(antwort.get("kontext", ""))) or versuch == 2:
                break
            inhalt += ("\n\nDein letzter Satz sagte nur, dass der Begriff vorkommt. Schreib stattdessen, was in der "
                       "Textstelle passiert, mit Namen und Zahlen.")
        gueltig = (antwort.get("fachlich") is True and bool(glossar.muster_fuer(begriff).search(antwort.get("beleg", "")))
                   and beleg_passt(antwort.get("beleg", ""), text) and not ist_meta(antwort.get("kontext", "")))
        log(f"  Glossar {begriff} (S. {nr}): {'passt' if gueltig else 'passt nicht'}; {statistik['sekunden']:.0f} s")
        return {"seite": nr, "gueltig": gueltig, **antwort}

    def wiki_wahl(self, b, artikel):
        """Lässt das Modell den Wikipedia-Artikel wählen, der den Begriff in der Bedeutung des Zeitungsartikels
        erklärt. Gibt den Artikel zurück oder None."""
        liste = "\n\n".join(f"{nr}. {a['titel']}: {a['text'][:450]}" for nr, a in enumerate(artikel, 1))
        inhalt = (
            f"Begriff aus {self.zeitung['name']} vom {self.datum:%d.%m.%Y}: {b['begriff']}\n"
            f"So steht er dort: {b['beleg']}\nWorum es geht: {b['kontext']}\n\n"
            f"Artikel aus der Wikipedia:\n\n{liste}\n\n---\n\n"
            "Aufgabe: Gib die Nummer des Wikipedia-Artikels zurück, der genau diesen Begriff in der Bedeutung "
            "erklärt, in der er in der Zeitung gebraucht wird. Erklärt keiner der Artikel den Begriff selbst, "
            "sondern nur etwas Verwandtes, gib 0 zurück."
        )
        schema_wahl = {"type": "object", "properties": {"nr": {"type": "integer"}}, "required": ["nr"]}
        roh, statistik = frage_modell(self.fp.konf, inhalt, schema_wahl, hoechstens_token=200)
        try:
            nr = int(json.loads(roh).get("nr", 0))
        except (json.JSONDecodeError, TypeError, ValueError):
            nr = 0
        gewaehlt = artikel[nr - 1] if 1 <= nr <= len(artikel) else None
        log(f"  Wikipedia {b['begriff']}: {gewaehlt['titel'] if gewaehlt else 'kein passender Artikel'}; "
            f"{statistik['sekunden']:.0f} s")
        return gewaehlt

    def wiki_artikel(self, begriff, beleg, kontext):
        """Passender Wikipedia-Artikel für einen Begriff, aus dem Zwischenspeicher oder neu gesucht und vom
        Modell gewählt. Gibt (weiter, artikel) zurück; weiter ist False, wenn Stopp oder Frist dazwischenkam."""
        cache = self.roh.setdefault("wikipedia", {})
        if begriff not in cache:
            if self.fp.anhalten():
                if not self.probe:
                    self.fp.schreib(self.roh_pfad, self.roh)
                return False, None
            artikel = wikipedia.suche(begriff, wikipedia.pfad(self.fp.daten))
            if artikel:
                cache[begriff] = self.wiki_wahl({"begriff": begriff, "beleg": beleg, "kontext": kontext}, artikel)
            else:
                cache[begriff] = None
                log(f"  Wikipedia {begriff}: nichts gefunden")
            if not self.probe:
                self.fp.schreib(self.roh_pfad, self.roh)
        return True, cache[begriff]

    def zettel_eintrag(self, begriff, seite, kontext, artikel, kopf_tags, fach, lehrgang):
        """Ein Begriff mit Wikipedia-Artikel als Zettel. lehrgang ist die Bezeichnung der Mitschrift oder leer."""
        einst = self.fp.einst
        vermerk = einst.get("vermerk_wikipedia", "#Wikipedia")
        if lehrgang:
            vermerk += " " + einst.get("vermerk_mitschrift", "#Mitschrift")
        return {"art": "wikipedia", "begriff": begriff, "seite": seite, "kontext": kontext,
                "erklaerung": wikipedia.anfang(artikel["text"]), "herkunft": f"Wikipedia: {artikel['url']}",
                "wiki_titel": artikel["titel"], "wiki_url": artikel["url"], "lehrgang": lehrgang,
                "kopf_tags": kopf_tags, "fach": fach, "vermerk": vermerk}

    def wikipedia_pruefen(self):
        """Für die vom Modell gefundenen Begriffe einen Wikipedia-Artikel suchen, bis neue_je_ausgabe Zettel
        zusammen sind. Begriffe, die schon über das Glossar kamen, fallen weg; steht ein Begriff in den
        Mitschriften, bekommt er den Verweis darauf. Gibt False zurück, wenn Stopp oder Frist dazwischenkam."""
        anzahl = int(self.fp.einst["neue_je_ausgabe"])
        self.wiki_treffer = []
        _, begriffe = self.gesammelt()
        schon = {vergleichsform(z["begriff"]) for z in self.glossar_treffer + self.nachschlagen}
        mitschriften = {vergleichsform(b): e["mitschrift"] for b, e in glossar.alle(self.fp.konf).items()
                        if e["fachbegriff"]}
        # Fachbegriffe vor Rollen wie Finanzvorstand, dann nach Relevanz
        neue = sorted((b for b in begriffe if vergleichsform(b["begriff"]) not in schon),
                      key=lambda b: (bool(ROLLE.search(b["begriff"])), -b["relevanz"]))[:BEGRIFFE_IN_NOTIZ]
        for b in neue:
            lehrgang = ""
            if vergleichsform(b["begriff"]) in mitschriften:
                lehrgang = mitschrift_angaben(mitschriften[vergleichsform(b["begriff"])])[0]
            if len(self.wiki_treffer) >= anzahl or self.fp.kuerzlich(b["begriff"], self.stem):
                self.nachschlagen.append({**b, "lehrgang": lehrgang})
                continue
            weiter, artikel = self.wiki_artikel(b["begriff"], b["beleg"], b["kontext"])
            if not weiter:
                return False
            if not artikel:
                self.nachschlagen.append({**b, "lehrgang": lehrgang})
                continue
            self.wiki_treffer.append(self.zettel_eintrag(b["begriff"], b["seite"], b["kontext"], artikel,
                                                         b.get("hashtags", []), b.get("fach"), lehrgang))
        self.nachschlagen.sort(key=lambda b: b["seite"])
        return True

    def glossar_pruefen(self):
        """Begriffe aus den eigenen Mitschriften in der Ausgabe finden, an der Fundstelle prüfen lassen und in
        der Wikipedia nachsehen. Mit Artikel wird ein Zettel daraus (bis glossar_je_ausgabe), ohne Artikel kommt
        der Begriff unter „Zum Nachschlagen“. Gibt False zurück, wenn Stopp oder Frist dazwischenkam."""
        einst = self.fp.einst
        anzahl = int(einst["glossar_je_ausgabe"])
        self.glossar_treffer, self.nachschlagen = [], []
        if anzahl <= 0:
            return True
        # Häufigkeit über die ganze Ausgabe, auch bei einer Probe über wenige Seiten
        seiten_nr = {nr for g in self.gruppen for nr, *_ in g}
        alle_seiten = [s for s in self.seiten_liste if not s["grund"]]
        texte = {s["nr"]: s["text"] for s in alle_seiten}
        ressort = {s["nr"]: s.get("ressort", "") for s in self.seiten_liste}
        eintraege = glossar.alle(self.fp.konf)
        bevorzugt = set(einst.get("begriffe_ressorts", []))
        treffer = {}
        for b, nrs in glossar.finde(eintraege, alle_seiten).items():
            hier = [n for n in nrs if n in seiten_nr]
            if hier and len(nrs) <= int(einst["glossar_hoechstens_seiten"]) and not self.fp.kuerzlich(b, self.stem):
                treffer[b] = hier
        glossar.einordnen_fehlende(self.fp.konf, eintraege, list(treffer), log=log)
        kandidaten = []
        for begriff, nrs in treffer.items():
            if not eintraege[begriff]["fachbegriff"]:
                continue
            nr = next((n for n in nrs if ressort[n] in bevorzugt), nrs[0])
            kandidaten.append((ressort[nr] not in bevorzugt, len(nrs), begriff, nr))
        kandidaten.sort()
        log(f"  Glossar: {len(treffer)} Kandidaten in der Ausgabe, {len(kandidaten)} davon Fachbegriffe")
        cache = self.roh.setdefault("glossar", {})
        for _, _, begriff, nr in kandidaten[: anzahl * GLOSSAR_PRUEFEN]:
            if len(self.glossar_treffer) >= anzahl:
                break
            if begriff not in cache:
                if self.fp.anhalten():
                    if not self.probe:
                        self.fp.schreib(self.roh_pfad, self.roh)
                    return False
                cache[begriff] = self.glossar_frage(begriff, eintraege[begriff], nr, texte[nr])
                if not self.probe:
                    self.fp.schreib(self.roh_pfad, self.roh)
            e = cache[begriff]
            if not e.get("gueltig"):
                continue
            lehrgang, fach, themen = mitschrift_angaben(eintraege[begriff]["mitschrift"])
            weiter, artikel = self.wiki_artikel(begriff, e.get("beleg", ""), e.get("kontext", ""))
            if not weiter:
                return False
            if artikel:
                self.glossar_treffer.append(self.zettel_eintrag(begriff, e["seite"], e["kontext"], artikel, themen,
                                                                fach, lehrgang))
            else:
                self.nachschlagen.append({"begriff": begriff, "seite": e["seite"], "kontext": e["kontext"],
                                          "lehrgang": lehrgang})
        return True

    def gesammelt(self):
        """Alle geprüften Themen und Begriffe aus den gespeicherten Antworten."""
        themen, begriffe = [], []
        for eintrag, gruppe in (t for g in self.gruppen for t in teile(self.roh, g, fertig=True)):
            t, b = pruefe(eintrag["antwort"], gruppe, Counter())
            themen += t
            begriffe += b
        ressort = {s["nr"]: s.get("ressort", "") for s in self.seiten_liste}
        for t in themen:
            t["ressort"] = ressort.get(t["seite"], "")
        return ohne_dubletten(einmalig(themen, "titel")), einmalig(begriffe, "begriff")

    def auswahl(self):
        """(Themen für Finanzwissen, übrige Themen nach Seite, Zettel)."""
        themen, _ = self.gesammelt()
        lehrgang = sorted((t for t in themen if t.get("fach", KEINS) != KEINS),
                          key=lambda t: -t["relevanz"])[:LEHRGANG_HOECHSTENS]
        hoechstens, je_ressort = int(self.fp.einst["themen_hoechstens"]), int(self.fp.einst["themen_je_ressort"])
        rest, zaehler = [], Counter()
        for t in sorted((t for t in themen if t not in lehrgang), key=lambda t: -t["relevanz"]):
            if len(rest) >= hoechstens:
                break
            if zaehler[t.get("ressort", "")] < je_ressort:
                zaehler[t.get("ressort", "")] += 1
                rest.append(t)
        lehrgang.sort(key=lambda t: t["seite"])
        rest.sort(key=lambda t: t["seite"])  # nach Seite, damit die Ressorts in Heftreihenfolge stehen
        return lehrgang, rest, list(self.glossar_treffer) + list(self.wiki_treffer)

    def zusammenfassung(self, themen):
        """Kurze Zusammenfassung für die Direktnachricht, aus den ausgewählten Themen."""
        if not themen:
            return ""
        liste = "\n".join(f"- {t['titel']}: {t['zusammenfassung']}" for t in themen)
        inhalt = (f"Die wichtigsten Themen aus {self.titel}:\n\n{liste}\n\n---\n\n"
                  "Aufgabe: Fasse die Ausgabe für eine kurze Nachricht zusammen: drei Sätze auf Deutsch, "
                  "zusammen höchstens 280 Zeichen, sachlich, nur was oben steht.")
        schema_text = {"type": "object", "properties": {"text": {"type": "string"}}, "required": ["text"]}
        try:
            roh, _ = frage_modell(self.fp.konf, inhalt, schema_text, hoechstens_token=KURZ_HOECHSTENS)
            return erste_saetze(json.loads(roh).get("text", ""), 300)
        except (requests.RequestException, json.JSONDecodeError):
            return ""

    def hashtags(self, themen):
        funde = [{"titel": t["titel"], "art": "Artikel", "beschreibung": t["zusammenfassung"]} for t in themen]
        if not funde:
            return ["Finanzen"]
        vorgeschlagen, _ = vergib_hashtags(self.fp.konf, {"titel": self.titel}, funde)
        bekannt = vorhandene_hashtags(self.fp.notizordner, self.stem)
        schreibweise = {vergleichsform(t): t for t in reversed(bekannt)}
        tags, kandidaten = ["Finanzen"], []
        for h in vorgeschlagen:
            h = schreibweise.get(vergleichsform(sauberer_hashtag(h)), sauberer_hashtag(h))
            if h and vergleichsform(h) not in {vergleichsform(t) for t in tags}:
                tags.append(h)
                if vergleichsform(h) not in schreibweise:
                    kandidaten.append(h)
        zuordnung, _ = gleiche_an(self.fp.konf, kandidaten,
                                  [t for t in bekannt if vergleichsform(t) != "finanzen"][:300])
        return list(dict.fromkeys(zuordnung.get(t, t) for t in tags))

    def zettel(self, zettel):
        fusszeile = self.zeitung.get("fusszeile", f"#{hashtag(self.zeitung['name'])} #Fachbegriff #Bilanzbuchhalter")
        return [zetteltext(z, self.zeitung, self.roh.get("nr"), self.datum, fusszeile,
                           self.fp.einst.get("zettel_kopf", "")) for z in zettel]

    def notiz(self):
        """Schritt 2."""
        lehrgang, rest, zettel = self.auswahl()
        tags = self.hashtags(lehrgang + rest)
        pfad = self.fp.notizordner / f"{self.stem}.md"
        schreibe_notiz(pfad, self.titel, self.datum, self.zeitung, self.roh.get("nr"), self.roh.get("kopf", ""),
                       tags, lehrgang, rest, self.glossar_treffer, self.wiki_treffer, self.nachschlagen,
                       self.seiten_liste)
        quelle = self.fp.notizen_repo / "inhalt" / "quelle" / self.zeitung["kennung"] / "_index.md"
        schreibe_quellenseite(quelle, self.zeitung)
        kurz = self.zusammenfassung(lehrgang + rest)
        texte = self.zettel(zettel)
        zettelordner = self.fp.ordner / "zettel" / self.stem
        if zettelordner.exists():
            shutil.rmtree(zettelordner)
        zuordnung = []
        for i, (z, text) in enumerate(zip(zettel, texte), 1):
            ordner = zettelordner / f"{i}-{vergleichsform(hashtag(z['begriff']))[:40]}"
            ordner.mkdir(parents=True)
            (ordner / "text.txt").write_text(text, encoding="utf-8")
            zuordnung.append({"begriff": z["begriff"], "art": z["art"], "ordner": str(ordner)})
        log(f"  Notiz: {pfad.name}, {len(lehrgang)} Finanzwissen, {len(rest)} weitere Themen, "
            f"{len(self.glossar_treffer)} Begriffe aus den Mitschriften und {len(self.wiki_treffer)} weitere mit Wikipedia-Artikel, "
            f"{len(self.nachschlagen)} zum Nachschlagen, {len(zettel)} Zettel; Hashtags: {' '.join('#' + t for t in tags)}")
        self.setze("hochladen", notiz=str(pfad), quellenseite=str(quelle), kurz=kurz,
                   themen=[t["titel"] for t in lehrgang + rest][:6],
                   zettel_begriffe=[z["begriff"] for z in zettel], zettel=zuordnung, zettelordner=str(zettelordner))

    def link(self):
        """Adresse der Notiz auf der Seite, sonst der Startseite."""
        try:
            geheim = lies_env()["GEHEIMER_PFAD"]
        except (KeyError, SystemExit):
            return ""
        wurzel = f"{self.fp.konf['seite']['adresse'].rstrip('/')}/{geheim}/"
        gebaut = self.fp.daten / "seite" / geheim
        for seite in gebaut.rglob("index.html"):
            if seite.parent.name.lower() == self.stem.lower():
                return wurzel + str(seite.parent.relative_to(gebaut)) + "/"
        return wurzel

    def hochladen(self):
        """Schritt 3."""
        erg = subprocess.run([sys.executable, "bauen.py", "--hochladen"], cwd=PROJEKT, capture_output=True, text=True)
        code = erg.returncode
        # Die Ausgabe nennt jede Datei mit dem geheimen Pfad: ganz ins eigene Protokoll, ins Terminal nur die
        # Zusammenfassung und auch die ohne den Pfad.
        protokoll = self.fp.ordner / "hochladen.log"
        with open(protokoll, "a", encoding="utf-8") as datei:
            datei.write(f"===== {datetime.now():%Y-%m-%d %H:%M:%S} {self.stem}\n{erg.stdout}{erg.stderr}\n")
        try:
            geheim = lies_env().get("GEHEIMER_PFAD", "")
        except SystemExit:
            geheim = ""
        for zeile in (erg.stdout + erg.stderr).splitlines():
            if re.match(r"(Gebaut|Hochgeladen|Neu|Verändert|Gelöscht|Gesamt|Fehler|FEHLER)\b", zeile.strip()):
                log("  " + (zeile.replace(geheim, "…") if geheim else zeile).strip())
        if code == 0:
            self.setze("committen", link=self.link())
        elif code == HOCHLADEN_GESCHEITERT:
            self.scheitert("Hochladen gescheitert, der nächste Lauf lädt nach")
        else:
            self.scheitert(f"Bauen mit Exit-Code {code}")

    def committen(self):
        """Schritt 4."""
        repo = self.fp.notizen_repo
        dateien = [str(Path(self.eintrag["notiz"]).relative_to(repo))]
        if Path(self.eintrag["quellenseite"]).exists():
            dateien.append(str(Path(self.eintrag["quellenseite"]).relative_to(repo)))
        nachricht = f"Finanzpresse: {self.titel}"
        try:
            subprocess.run(["git", "-C", str(repo), "add", "--", *dateien], check=True, capture_output=True)
            if subprocess.run(["git", "-C", str(repo), "diff", "--cached", "--quiet", "--", *dateien]).returncode:
                subprocess.run(["git", "-C", str(repo), "commit", "-m", nachricht, "--", *dateien],
                               check=True, capture_output=True)
                log(f"  committet: {nachricht}")
        except subprocess.CalledProcessError as fehler:
            self.scheitert(f"Commit: {fehler.stderr.decode(errors='replace').strip()[:200]}")
            return
        try:
            subprocess.run(["git", "-C", str(repo), "push", "-q"], check=True, capture_output=True, timeout=120)
            log("  gepusht")
        except (subprocess.CalledProcessError, subprocess.TimeoutExpired):
            log("  Push fehlgeschlagen, der Commit bleibt lokal bis zum nächsten Push")
        self.setze("nachricht")

    def nachricht(self, senden):
        """Schritt 5: Titel, Zusammenfassung, Begriffe und Link, zusammen höchstens ZEICHEN_NACHRICHT Zeichen."""
        if not self.fp.einst.get("direktnachricht", True):
            self.setze("zettel")
            return
        link = self.eintrag.get("link", "")
        platz = ZEICHEN_NACHRICHT - (len(link) + 2 if link else 0)
        nr = self.roh.get("nr")
        text = self.titel + (f", Nr. {nr}" if nr else "")
        kurz = self.eintrag.get("kurz", "")
        if kurz:
            text += "\n\n" + erste_saetze(kurz, max(40, platz - len(text) - 2))
        begriffe = self.eintrag.get("zettel_begriffe", [])
        if begriffe:  # noqa: SIM102
            zeile = "Begriffe für Hauptbuch: " + ", ".join(begriffe)
            if len(text) + 2 + len(zeile) <= platz:
                text += "\n\n" + zeile
        text = text[:platz]
        if link:
            text += f"\n\n{link}"
        erg = subprocess.run([sys.executable, "nachricht.py", "--kennung", f"finanzpresse-{self.stem}"],
                             cwd=PROJEKT, input=text, capture_output=True, text=True)
        meldung = (erg.stdout + erg.stderr).strip().splitlines()
        if erg.returncode == 0:
            log(f"  {meldung[-1] if meldung else 'Direktnachricht verschickt.'}")
            self.setze("zettel")
        else:
            self.scheitert(f"Direktnachricht: {meldung[-1] if meldung else f'Exit-Code {erg.returncode}'}")

    def zettel_posten(self, senden):
        """Schritt 6."""
        konto = self.fp.einst.get("zettel_konto")
        ordner = Path(self.eintrag.get("zettelordner", ""))
        if not konto or not ordner.exists() or not any(ordner.iterdir()):
            self.setze("fertig")
            return
        befehl = self.fp.einst.get("zettel_posten") or shutil.which("zettel-posten") \
            or str(Path.home() / "bin" / "zettel-posten")
        erg = subprocess.run([befehl, konto, str(ordner), "--senden"], capture_output=True, text=True)
        for zeile in (erg.stdout + erg.stderr).strip().splitlines()[-6:]:
            log(f"  zettel-posten: {zeile}")
        for z in self.eintrag.get("zettel", []):
            marke = Path(z["ordner"]) / ".gepostet"
            if marke.exists():
                self.fp.gepostet_vermerken(z["begriff"], self.stem, marke.read_text(encoding="utf-8").strip())
        if erg.returncode == 0:
            self.setze("fertig")
        else:
            self.scheitert(f"zettel-posten mit Exit-Code {erg.returncode}")

    def weiter(self, senden):
        """Arbeitet die Schritte ab, solange keiner scheitert. Gibt False bei Abbruch durch Stopp oder Frist zurück."""
        if not self.auswerten():
            return False
        if self.eintrag["stufe"] == "auswerten":
            self.setze("notiz")
        for schritt in SCHRITTE[1:]:
            if self.eintrag["stufe"] != schritt:
                continue
            if not senden and schritt in ("nachricht", "zettel"):
                log(f"  ohne Senden: angehalten vor „{schritt}“, ein Lauf ohne --ohne-senden verschickt den Rest")
                break
            if self.fp.anhalten():
                return False
            vorher = self.eintrag.get("versuche", 0)
            {"notiz": self.notiz, "hochladen": self.hochladen, "committen": self.committen,
             "nachricht": lambda: self.nachricht(senden), "zettel": lambda: self.zettel_posten(senden)}[schritt]()
            if self.eintrag.get("versuche", 0) > vorher:
                break
        return True


def zeige(fp):
    for zeitung, pfad, datum in fp.eingang():
        stem = f"{datum:%Y-%m-%d}_{zeitung['kennung']}"
        print(f"Eingang: {pfad.name} ({zeitung['name']} vom {datum:%d.%m.%Y})"
              + (", schon im Stand" if stem in fp.stand else ", neu"))
        zeige_pdf(pfad, fp.einst)
    for stem, e in fp.offene():
        print(f"Offen: {stem}, Schritt {e['stufe']}")
        if e["stufe"] == "auswerten":
            zeige_pdf(fp.pdf_finden(stem), fp.einst)


def zeige_pdf(pfad, einst):
    seiten, kopf = lies_pdf(pfad)
    seiten = ressorts_zuordnen(seiten, einst)
    print(f"  Kopfzeile: {kopf or 'keine gefunden'}")
    for s in seiten:
        print(f"  S. {s['nr']:>3}: {s['ressort'][:18]:<18} {s['woerter']:>5} Wörter, {s['ziffern']:>4.0%} Ziffern, "
              f"{s['salat']:>3} Zeilen Salat" + (f"  AUSGELASSEN: {s['grund']}" if s["grund"] else ""))
    gruppen = abschnitte(einheiten(seiten, set(einst.get("begriffe_ressorts", []))))
    print(f"  {sum(s['salat'] for s in seiten)} Zeilen Zeichensalat verworfen")
    print(f"  {len(gruppen)} Abschnitte (* mit Begriffssuche): "
          + ", ".join(seitenbereich(g) + ("*" if g[0][2] else "") for g in gruppen))
    erster = next((s for s in seiten if not s["grund"]), None)
    if erster:
        print(f"  Anfang S. {erster['nr']}: {erster['text'][:300]}")


def stand_anzeigen(fp):
    eingang = [p for z, p, d in fp.eingang() if f"{d:%Y-%m-%d}_{z['kennung']}" not in fp.stand]
    offen = fp.offene()
    liegen = [(s, e) for s, e in fp.stand.items() if e["stufe"] != "fertig" and fp.liegt(e)]
    print(f"Finanzpresse: {len(eingang) + len(offen)} offen, {len(liegen)} liegen")
    for p in eingang:
        print(f"  Eingang: {p.name}")
    for stem, e in offen:
        print(f"  {stem}: Schritt {e['stufe']}" + (f" ({e['fehler']})" if e.get("fehler") else ""))
    for stem, e in liegen:
        print(f"  {stem}: LIEGT bei {e['stufe']} ({e.get('fehler', '')})")


def main():
    parser = argparse.ArgumentParser(description="Zeitungsausgaben als PDF auswerten (Finanzpresse)")
    parser.add_argument("--bis", metavar="HH:MM", help="ab dieser Uhrzeit keinen neuen Abschnitt beginnen, "
                        "auch als Datum und Uhrzeit wie 2026-12-14T01:30")
    parser.add_argument("--stand", action="store_true", help="zeigen, was offen ist")
    parser.add_argument("--nur-zeigen", action="store_true", help="Seiten und Abschnitte zeigen, ohne Modell")
    parser.add_argument("--probe", type=int, metavar="N", help="die ersten N Abschnitte auswerten und nur zeigen")
    parser.add_argument("--ab", type=int, metavar="SEITE", default=0, help="bei --probe: erst ab dieser Seite")
    parser.add_argument("--ohne-senden", action="store_true", help="ohne Direktnachricht und Zettel")
    parser.add_argument("--neu-ab", choices=["auswerten", "notiz"], metavar="SCHRITT",
                        help="offene Ausgaben ab diesem Schritt (auswerten oder notiz) neu durchlaufen; die "
                             "gespeicherten Antworten des Modells bleiben und werden wiederverwendet")
    args = parser.parse_args()

    with open(PROJEKT / "config.toml", "rb") as datei:
        konf = tomllib.load(datei)
    fp = Finanzpresse(konf)
    if not fp.zeitungen:
        raise SystemExit("Keine Zeitung in [[finanzpresse.zeitung]] der config.toml.")
    if args.stand:
        stand_anzeigen(fp)
        return
    if args.nur_zeigen:
        zeige(fp)
        return
    if not fp.einst.get("aktiv", True):
        print("Finanzpresse ist in der config.toml abgeschaltet.")
        return

    if args.probe:
        # Die Probe schreibt nichts und braucht deshalb die Sperre nicht.
        kandidaten = [(s, e) for s, e in fp.offene() if e["stufe"] == "auswerten"]
        if not kandidaten:
            eingang = fp.eingang()
            if not eingang:
                print("Nichts zum Probieren: keine offene Ausgabe und nichts im Eingang.")
                return
            zeitung, pfad, datum = eingang[0]
            kandidaten = [(f"{datum:%Y-%m-%d}_{zeitung['kennung']}",
                           {"zeitung": zeitung["kennung"], "datei": str(pfad), "datum": f"{datum:%Y-%m-%d}",
                            "stufe": "auswerten"})]
        stem, eintrag = kandidaten[0]
        lauf = Lauf(fp, stem, dict(eintrag), probe=args.probe, ab=args.ab)
        fp.speichere = lambda: None
        if not lauf.auswerten():
            return
        lehrgang, rest, zettel = lauf.auswahl()
        print("\nFinanzwissen:")
        for t in lehrgang:
            print(f"- {t['titel']} ({t['ressort']}, S. {t['seite']}, {t.get('kursthema', '')}, "
                  f"Relevanz {t['relevanz']}): {t['zusammenfassung']}")
        print("\nWeitere Themen:")
        for t in rest:
            print(f"- {t['titel']} ({t['ressort']}, S. {t['seite']}, Relevanz {t['relevanz']}): {t['zusammenfassung']}")
        print("\nBegriffe aus den Mitschriften, mit Wikipedia-Artikel:")
        for z in lauf.glossar_treffer:
            print(f"- {z['begriff']} (S. {z['seite']}, {z['lehrgang']}, {z['wiki_titel']}): {z['kontext']}")
        print("\nWeitere Begriffe mit Wikipedia-Artikel:")
        for z in lauf.wiki_treffer:
            print(f"- {z['begriff']} (S. {z['seite']}, {z['wiki_titel']}): {z['kontext']}")
        print("\nZum Nachschlagen:")
        for b in lauf.nachschlagen:
            print(f"- {b['begriff']} (S. {b['seite']}" + (f", {b['lehrgang']}" if b.get("lehrgang") else "")
                  + f"): {b['kontext']}")
        for text in lauf.zettel(zettel):
            print(f"\n----- Zettel, {mastodon_laenge(text)} Zeichen -----\n{text}")
        print("\nProbe: keine Notiz, nichts hochgeladen, nichts gesendet. Neu eingeordnete Glossarbegriffe stehen in glossar.tsv.")
        return

    sperre = open(fp.daten / "tagesbetrieb.lock", "w")  # noqa: SIM115
    try:
        fcntl.flock(sperre, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except BlockingIOError:
        print("Die Sperre des Lesesaals ist belegt (Tagesbetrieb, Finanzpresse oder ein anderes Programm, "
              "das dieselbe Sperre nutzt). Später noch einmal.")
        sys.exit(BELEGT)
    if args.bis and "T" in args.bis:  # Datum mit Uhrzeit, so übergibt der Dirigent Grenzen, auch über Mitternacht
        fp.bis = datetime.fromisoformat(args.bis)
    elif args.bis:
        stunde, _, minute = args.bis.partition(":")
        fp.bis = datetime.now().replace(hour=int(stunde), minute=int(minute or 0), second=0, microsecond=0)

    if args.neu_ab:
        for stem, eintrag in fp.stand.items():
            if eintrag["stufe"] == "zettel":
                log(f"  {stem}: Zettel werden schon verschickt, bleibt bei Schritt zettel")
            elif eintrag["stufe"] in SCHRITTE and SCHRITTE.index(eintrag["stufe"]) > SCHRITTE.index(args.neu_ab):
                eintrag.update(stufe=args.neu_ab, versuche=0, fehler="")
                log(f"  {stem}: zurück auf Schritt {args.neu_ab}")
        fp.speichere()

    fp.stoppdatei.unlink(missing_ok=True)
    code = 0
    try:
        fp.einsortieren()
        for stem, eintrag in fp.offene():
            lauf = Lauf(fp, stem, eintrag)
            try:
                if not lauf.weiter(senden=not args.ohne_senden):
                    code = ABGEBROCHEN
                    break
            except requests.RequestException as fehler:
                lauf.scheitert(f"Ollama: {fehler}")
                code = 1
            except Exception as fehler:  # noqa: BLE001
                lauf.scheitert(f"Programmfehler: {fehler!r}")
                code = 1
            if eintrag.get("versuche", 0):
                code = code or 1
        if not fp.offene() and code == 0:
            log("Finanzpresse: nichts mehr offen.")
    finally:
        fp.stoppdatei.unlink(missing_ok=True)
    sys.exit(code)


if __name__ == "__main__":
    main()
