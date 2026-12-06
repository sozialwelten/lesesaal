"""Fachbegriffe in der deutschsprachigen Wikipedia nachschlagen, für finanzpresse.py.

Für einen Begriff sucht das Programm bis zu TREFFER Artikel über die Suche der Wikipedia und holt von jedem
die Zusammenfassung (REST-Schnittstelle /page/summary). Begriffsklärungen fallen weg. Welcher Artikel den
Begriff in der Bedeutung des Zeitungsartikels erklärt, entscheidet das Modell in finanzpresse.py. Übernommen
wird dann wörtlich der Anfang der Zusammenfassung, nicht eine Umformulierung des Modells. Die Texte stehen
unter CC BY-SA, deshalb gehört der Link zum Artikel immer dazu.

Ergebnisse stehen in DATEN/finanzpresse/wikipedia.json, damit derselbe Begriff nicht jedes Mal neu gesucht
wird. Ist die Wikipedia nicht erreichbar, gibt suche() eine leere Liste zurück.
"""

import json
import re
import urllib.parse
from pathlib import Path

import requests

API = "https://de.wikipedia.org/w/api.php"
REST = "https://de.wikipedia.org/api/rest_v1/page/summary/"
KENNUNG = "lesesaal/0.1 (https://github.com/sozialwelten/lesesaal)"
TREFFER = 3
ZEICHEN = 260


def anfang(text, zeichen=ZEICHEN):
    """Die ersten ganzen Sätze, die in zeichen passen, mindestens der erste."""
    saetze = re.split(r"(?<=[.!?])\s+(?=[A-ZÄÖÜ])", " ".join(text.split()))
    ergebnis = ""
    for satz in saetze:
        if ergebnis and len(ergebnis) + 1 + len(satz) > zeichen:
            break
        ergebnis = f"{ergebnis} {satz}".strip()
    return ergebnis


def suche(begriff, cache_pfad):
    """[{"titel", "url", "text"}] für bis zu TREFFER passende Artikel, ohne Begriffsklärungen."""
    cache = json.loads(cache_pfad.read_text(encoding="utf-8")) if cache_pfad.exists() else {}
    if begriff in cache:
        return cache[begriff]
    kopf = {"User-Agent": KENNUNG}
    try:
        antwort = requests.get(API, params={"action": "query", "list": "search", "srsearch": begriff,
                                            "srlimit": TREFFER, "format": "json"}, headers=kopf, timeout=20)
        antwort.raise_for_status()
        titel = [t["title"] for t in antwort.json().get("query", {}).get("search", [])]
        ergebnis = []
        for t in titel:
            z = requests.get(REST + urllib.parse.quote(t.replace(" ", "_")), headers=kopf, timeout=20)
            if z.status_code != 200:
                continue
            daten = z.json()
            if daten.get("type") == "disambiguation" or not daten.get("extract"):
                continue
            ergebnis.append({"titel": daten.get("title", t),
                             "url": daten.get("content_urls", {}).get("desktop", {}).get("page", ""),
                             "text": " ".join(daten["extract"].split())})
    except (requests.RequestException, ValueError):
        return []
    cache[begriff] = ergebnis
    cache_pfad.parent.mkdir(parents=True, exist_ok=True)
    cache_pfad.write_text(json.dumps(cache, ensure_ascii=False, indent=1), encoding="utf-8")
    return ergebnis


def pfad(daten):
    return Path(daten) / "finanzpresse" / "wikipedia.json"
