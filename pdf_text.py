"""Text aus Zeitungs-PDFs lesen, Seite für Seite.

Gebraucht von finanzpresse.py, gedacht auch für spätere Programme, die andere Zeitungen anders auswerten.

Gelesen wird mit pdftotext (poppler-utils) ohne Spaltenlayout. So kommt der Text Artikel für Artikel
in Lesereihenfolge, getrennte Wörter am Zeilenende sind meist schon zusammengefügt. Danach:

- Zeilen, die auf mindestens der Hälfte der Seiten gleich wiederkehren, fallen weg: Lizenzvermerk,
  Copyright, Downloadvermerk, Kopfzeile mit Datum und Ausgabe. Lizenz-, Copyright- und Rechtezeilen
  fallen auch weg, wenn sie seltener vorkommen, weil darin Kennungen des Bibliothekszugangs stehen
  können, die in keiner Notiz landen dürfen.
- Seiten mit mehr als ZIFFERN_HOECHSTENS Ziffern sind Kurs- und Tabellenseiten und werden ausgelassen.
  Solcher Inhalt bringt dem Sprachmodell nichts und kann es in Wiederholungsschleifen treiben.
- Seiten mit weniger als WOERTER_MINDESTENS Wörtern (Titel, ganzseitige Anzeigen) werden ausgelassen.
- Zeilen mit Zeichensalat fallen weg. Manche Schriften im PDF (beim Handelsblatt etwa die Überschriften- und
  Kastenschriften) haben keine Zuordnung zu Buchstaben (pdffonts: uni = no). pdftotext liefert dafür interne
  Zeichennummern wie „0>$ A0) !*.$,!*$8“. Erkannt wird das an Zeichen wie $ ! * > #, die in echtem Text kaum
  vorkommen, zusammen mit einem geringen Anteil an Buchstaben. Außerdem fällt jede Zeile ohne ein Wort aus
  mindestens zwei lateinischen Buchstaben, denn der Salat besteht oft aus nicht druckbaren Zeichen oder Resten
  wie „0D“ und „A/4%“. Der Fließtext bleibt, Überschriften fehlen dann. Gezählt werden nur echte Wörter.
- Zeilenumbrüche innerhalb eines Absatzes werden zu Leerzeichen, ein Trennstrich am Zeilenende vor
  einem Kleinbuchstaben verschwindet.
- Absätze aus dem Impressum fallen weg: Absätze, in denen mindestens zwei verschiedene Wörter aus
  IMPRESSUM vorkommen (Bezugspreis, Abonnement, Leserservice und ähnliche). Sonst hält das Modell die
  Abopreise der Zeitung für einen Artikel über Bezugspreise.
"""

import re
import subprocess
from collections import Counter

ZIFFERN_HOECHSTENS = 0.30
WOERTER_MINDESTENS = 150
WIEDERKEHREND_ANTEIL = 0.5
IMMER_WEG = (
    re.compile(r"^Dieses Dokument ist lizenziert", re.I),
    re.compile(r"^©"),
    re.compile(r"^Alle Rechte vorbehalten", re.I),
    re.compile(r"^Download vom ", re.I),
)
IMPRESSUM = re.compile(r"\b(Impressum|Bezugspreis\w*|Abonnement\w*|Abo-?Service|Leserservice|Anzeigenpreis\w*|"
                       r"Chefredakt\w*|Herausgeber\w*|Verlagsleitung|Postfach|Gerichtsstand|Druck:|"
                       r"Erscheinungsweise|Kundenservice|Handelsblatt GmbH)", re.I)
IMPRESSUM_MINDESTENS = 2
IMPRESSUM_KURZ = 60          # Wörter: kürzere Absätze mit einem Impressumwort gelten auf einer Impressumseite als Impressum
KOPF = re.compile(r"\bNR\.\s*(\d+)\b")
SALAT_ZEICHEN = re.compile(r"[$!*>#]")
WORT = re.compile(r"[A-Za-zÄÖÜäöüßÀ-ÿ]{2,}")
ECHTES_WORT = re.compile(r"[A-Za-zÄÖÜäöüßÀ-ÿ]{2,}")


def seitenzahl(pfad):
    ausgabe = subprocess.run(["pdfinfo", str(pfad)], capture_output=True, text=True, check=True).stdout
    treffer = re.search(r"^Pages:\s+(\d+)", ausgabe, re.M)
    return int(treffer.group(1)) if treffer else 0


def seite_lesen(pfad, nr):
    return subprocess.run(["pdftotext", "-f", str(nr), "-l", str(nr), "-enc", "UTF-8", str(pfad), "-"],
                          capture_output=True, text=True, check=True).stdout


def ziffernanteil(text):
    zeichen = re.sub(r"\s", "", text)
    return sum(c.isdigit() for c in zeichen) / len(zeichen) if zeichen else 0.0


def salat(zeile):
    """Zeichensalat aus einer Schrift ohne Zuordnung zu Buchstaben?"""
    z = re.sub(r"\s", "", zeile)
    if not z:
        return False
    if not WORT.search(z):
        return True
    treffer = len(SALAT_ZEICHEN.findall(z))
    buchstaben = sum(c.isalpha() for c in z) / len(z)
    return treffer >= 2 or (treffer and buchstaben < 0.5)


def absaetze(zeilen):
    """Zeilen zu Fließtext: Absätze bleiben getrennt, Umbrüche innerhalb eines Absatzes werden Leerzeichen."""
    text = "\n".join(zeilen)
    text = re.sub(r"(\w)-\n([a-zäöüß])", r"\1\2", text)
    text = re.sub(r"(?<!\n)\n(?!\n)", " ", text)
    text = re.sub(r"\n{3,}", "\n\n", text)
    return re.sub(r"[ \t]{2,}", " ", text).strip()


def ohne_impressum(text):
    """Text ohne die Absätze, die nach Impressum aussehen. Ein Absatz mit mindestens IMPRESSUM_MINDESTENS
    verschiedenen Impressumwörtern fällt weg. Gibt es einen solchen Absatz auf der Seite, fallen auch die kurzen
    Absätze mit nur einem Impressumwort weg, weil pdftotext ein Impressum oft in viele kleine Absätze zerlegt."""
    absaetze_ = text.split("\n\n")
    funde = [{m.group(1).lower().rstrip(":")[:8] for m in IMPRESSUM.finditer(a)} for a in absaetze_]
    seite_mit_impressum = any(len(f) >= IMPRESSUM_MINDESTENS or "impressu" in f for f in funde)
    behalten = []
    for absatz, f in zip(absaetze_, funde):
        if len(f) >= IMPRESSUM_MINDESTENS:
            continue
        if seite_mit_impressum and f and len(absatz.split()) < IMPRESSUM_KURZ:
            continue
        behalten.append(absatz)
    return "\n\n".join(behalten)


def lies_pdf(pfad):
    """Liest alle Seiten. Gibt (seiten, kopfzeile) zurück.

    seiten: je Seite ein Wörterbuch mit nr, text, woerter, ziffern, salat (Zahl der verworfenen Zeilen) und grund. grund ist None für
    Seiten, die ausgewertet werden, sonst der Grund für das Auslassen.
    kopfzeile: die wiederkehrende Zeile mit „NR. …“, etwa „WOCHENENDE 4./5./6. DEZEMBER 2026, NR. 235“,
    oder ein leerer Text."""
    anzahl = seitenzahl(pfad)
    roh = [seite_lesen(pfad, nr) for nr in range(1, anzahl + 1)]
    zaehler = Counter()
    for text in roh:
        zaehler.update({z.strip() for z in text.splitlines() if z.strip()})
    schwelle = max(3, anzahl * WIEDERKEHREND_ANTEIL)
    wiederkehrend = {z for z, k in zaehler.items() if k >= schwelle}
    kopf = next((z for z in sorted(wiederkehrend, key=lambda z: -zaehler[z]) if KOPF.search(z)), "")
    seiten = []
    for nr, text in enumerate(roh, 1):
        zeilen, verworfen, alle = [], 0, []
        for zeile in text.splitlines():
            z = zeile.strip()
            if z in wiederkehrend or any(m.match(z) for m in IMMER_WEG):
                continue
            alle.append(z)
            if salat(z):
                verworfen += 1
                zeilen.append("")
                continue
            zeilen.append(z)
        sauber = ohne_impressum(absaetze(zeilen))
        woerter = len(ECHTES_WORT.findall(sauber))
        ziffern = ziffernanteil("\n".join(alle))  # vor dem Filtern, sonst verschwinden die Kurstabellen
        grund = None
        if ziffern > ZIFFERN_HOECHSTENS:
            grund = f"Tabellen, {ziffern:.0%} Ziffern"
        elif woerter < WOERTER_MINDESTENS:
            grund = f"fast leer, {woerter} Wörter"
        seiten.append({"nr": nr, "text": sauber, "woerter": woerter, "ziffern": ziffern, "salat": verworfen,
                       "grund": grund})
    return seiten, kopf


def ausgabennummer(kopfzeile):
    treffer = KOPF.search(kopfzeile or "")
    return int(treffer.group(1)) if treffer else None
