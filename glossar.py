"""Glossar aus eigenen Mitschriften: welche Fachbegriffe im Lehrgang vorkommen, für finanzpresse.py.

Aufruf:
  .venv/bin/python glossar.py --aufbauen    neue Kandidaten aus den Mitschriften sammeln und vom Modell einordnen
  .venv/bin/python glossar.py --zeigen      Zahl der Einträge und eine Stichprobe der Fachbegriffe

Quelle sind Markdown-Mitschriften in [finanzpresse] mitschriften (Ordner, rekursiv), deren Dateiname auf
[finanzpresse] mitschriften_muster passt, etwa „2026-10-01_Finanzmanagement_Finanzplanung-Kapitalbedarf.md“.
Kandidat ist, was dort fett gesetzt ist (**…**): ohne Ziffern, Rechen- und Währungszeichen, mit großem
Anfangsbuchstaben, höchstens drei Wörter, nicht mit einem Füllwort am Anfang oder Ende, ein Doppelpunkt am
Ende fällt weg.

Das Glossar liefert keine Erklärungen. Es sagt, welche Begriffe im Lehrgang zählen und in welcher Mitschrift
ein Begriff zuerst fett steht; die Erklärung kommt in finanzpresse.py wörtlich aus der Wikipedia. Die Zeile
aus der Mitschrift dient nur dem Modell beim Einordnen.

Das Modell ordnet Kandidaten einmalig ein: Fachbegriff mit fester Bedeutung oder nicht (Merksätze,
Zwischenüberschriften wie „Wichtig“, „Nächster Termin“). finanzpresse.py lässt nur die Kandidaten einordnen,
die in einer Ausgabe vorkommen, --aufbauen alle auf einmal. Das Ergebnis steht in DATEN/finanzpresse/glossar.tsv
mit den Spalten Begriff, Fachbegriff (ja/nein), Mitschrift, Zeile (in älteren Dateien heißt die letzte Spalte
„erklaerung“). Die Datei darf von Hand geändert werden: Vorhandene Zeilen überschreibt das Programm nie, es
hängt nur neue an. Sie kommt in kein Repository, weil die Zeilen aus persönlichem Kursmaterial stammen.
"""

import argparse
import csv
import json
import random
import re
import tomllib
from pathlib import Path

from auswerten import PROJEKT, frage_modell, vergleichsform

STAPEL = 60
KURZ_HOECHSTENS = 1500
ZEICHEN_ZEILE = 200
FETT = re.compile(r"\*\*([^*]{3,40})\*\*")
UNGEEIGNET = re.compile(r"[\d=€$%≈+×÷/()\[\]<>|]")
BUCHSTABE = r"[\wÄÖÜäöüß]"
STOPPWOERTER = set("""der die das den dem des ein eine einer eines einem einen und oder aber mit nach von vom zu zum zur
für bei aus auf an in im am ist sind war wird werden welche welcher welches welchen was wie wo wenn dann nicht kein
keine keinen auch nur noch schon so sehr es er sie wir ihr ich du dass als um über unter vor durch gegen ohne bis
seit doch ja nein mehr weniger hier dort heute immer alle alles jeder jede jedes man sein seine ihre unser
dieser diese dieses diesen begriff begriffe beispiel beispiele""".split())
ENDUNG = r"(?:e|en|n|s|es|er|ern)?"


def ist_kandidat(text):
    """Fett gesetzte Stelle, die ein Begriff sein kann: großer Anfangsbuchstabe, keine Ziffern und Zeichen,
    höchstens drei Wörter, nicht mit einem Füllwort am Anfang oder Ende wie „Die“, „Nach den“ oder
    „Unternehmen mit“ (aber „Geld und Brief“), kein kurzes Wort
    außer Abkürzungen wie IPO."""
    woerter = text.split()
    return (bool(text) and text[:1].isupper() and not UNGEEIGNET.search(text) and len(woerter) <= 3
            and not text.endswith(("?", ".", "!"))
            and woerter[0].lower() not in STOPPWOERTER and woerter[-1].lower() not in STOPPWOERTER
            and (len(text) >= 4 or text.isupper()))


def saeubern(zeile):
    """Markdown-Zeile zu schlichtem Text: Spiegelstrich, Fett, Formeln und Tabellenstriche weg."""
    z = zeile.strip()
    if z.startswith("|"):
        zellen = [c.strip() for c in z.strip("|").split("|") if c.strip() and not set(c.strip()) <= set("-: ")]
        z = (zellen[0] + ": " + "; ".join(zellen[1:])) if len(zellen) > 1 else (zellen[0] if zellen else "")
    z = re.sub(r"^[-*+]\s+|^#+\s+|^>\s*", "", z)
    z = re.sub(r"\$([^$]*)\$", lambda m: re.sub(r"[\\{}_^]|dfrac|frac|cdot", " ", m.group(1)), z)
    z = z.replace("**", "").replace("__", "")
    z = re.sub(r"\s+", " ", z).replace(" :", ":").strip()
    return z


def kandidaten(ordner, muster):
    """{Begriff: [(Mitschrift, Zeile), ...]} aus allen passenden Mitschriften."""
    ergebnis = {}
    if not ordner.exists():
        return ergebnis
    for pfad in sorted(ordner.rglob("*.md")):
        if not re.search(muster, pfad.name):
            continue
        for zeile in pfad.read_text(encoding="utf-8").splitlines():
            for treffer in FETT.finditer(zeile):
                begriff = treffer.group(1).strip().rstrip(":").strip()
                if ist_kandidat(begriff):
                    ergebnis.setdefault(begriff, []).append((pfad.stem, zeile))
    return ergebnis


def erste_fundstelle(fundstellen):
    """(Mitschrift, Zeile) der ersten Fundstelle. Die Mitschriften sind nach Dateinamen sortiert, die mit dem
    Datum beginnen: Das ist die Stunde, in der der Begriff zuerst fett steht."""
    mitschrift, zeile = fundstellen[0]
    return mitschrift, saeubern(zeile)[:ZEICHEN_ZEILE]


def lade(pfad):
    """{Begriff: {"fachbegriff": bool, "mitschrift": …, "zeile": …}} aus der TSV-Datei."""
    eintraege = {}
    if not pfad.exists():
        return eintraege
    with open(pfad, encoding="utf-8", newline="") as datei:
        for zeile in csv.DictReader(datei, delimiter="\t"):
            if zeile.get("begriff"):
                eintraege[zeile["begriff"]] = {"fachbegriff": zeile.get("fachbegriff", "").strip() == "ja",
                                               "mitschrift": zeile.get("mitschrift", ""),
                                               "zeile": zeile.get("zeile", zeile.get("erklaerung", ""))}
    return eintraege


def anhaengen(pfad, neue):
    pfad.parent.mkdir(parents=True, exist_ok=True)
    neu_angelegt = not pfad.exists()
    with open(pfad, "a", encoding="utf-8", newline="") as datei:
        schreiber = csv.writer(datei, delimiter="\t", lineterminator="\n")
        if neu_angelegt:
            schreiber.writerow(["begriff", "fachbegriff", "mitschrift", "zeile"])
        for begriff, e in neue:
            schreiber.writerow([begriff, "ja" if e["fachbegriff"] else "nein", e["mitschrift"], e["zeile"]])


def einordnen(konf, stapel):
    """[(Begriff, Zeile)] -> {Begriff: bool}; True heißt Fachbegriff."""
    zeilen = "\n".join(f"{nr}. {b} | {e[:140]}" for nr, (b, e) in enumerate(stapel, 1))
    inhalt = (
        "Fett gesetzte Stellen aus Mitschriften eines Lehrgangs zum Geprüften Bilanzbuchhalter "
        "(Finanzmanagement, Kosten- und Leistungsrechnung), jeweils mit der Zeile, in der sie stehen:\n\n"
        f"{zeilen}\n\n---\n\n"
        "Aufgabe: Entscheide für jede Nummer, ob die fett gesetzte Stelle ein Fachbegriff ist: ein Wort oder "
        "eine feste Wendung mit fester Bedeutung in Finanzierung, Investition, Bankwesen, Kapitalmarkt, "
        "Außenhandel, Rechnungswesen, Kostenrechnung oder Steuern, wie es in einem Glossar stünde, etwa "
        "Factoring, Zession, Barwert, Gemeinkosten, Rating, Akkreditiv oder Lohmann-Ruchti-Effekt. Kein "
        "Fachbegriff sind Merksätze, Hinweise, Zwischenüberschriften, Satzanfänge, Bewertungen und "
        "Alltagswörter, etwa Wichtig, Beispiel, Lösung, Nächster Termin, Das ist richtig, Euro, Vertrag, "
        "Kunden, Planung oder Kritik. Auch einzelne Wörter der Alltagssprache wie Kunden, Material, Umsatz, "
        "Kurs, Rate, Recht, Quelle, Einsatz oder Management sind kein Fachbegriff, selbst wenn sie im Lehrgang "
        "fett gesetzt sind. Ein Fachbegriff hat eine Bedeutung, die über die Alltagssprache hinausgeht und "
        "erklärt werden muss. Im Zweifel: kein Fachbegriff."
    )
    schema = {"type": "object", "properties": {"bewertungen": {"type": "array", "items": {
        "type": "object", "properties": {"nr": {"type": "integer"}, "fachbegriff": {"type": "boolean"}},
        "required": ["nr", "fachbegriff"]}}}, "required": ["bewertungen"]}
    roh, statistik = frage_modell(konf, inhalt, schema, hoechstens_token=KURZ_HOECHSTENS)
    try:
        werte = {b["nr"]: bool(b["fachbegriff"]) for b in json.loads(roh).get("bewertungen", [])}
    except (json.JSONDecodeError, KeyError, TypeError):
        werte = {}
    return {b: werte.get(nr, False) for nr, (b, _) in enumerate(stapel, 1)}, statistik


def einstellungen(konf):
    fp = konf.get("finanzpresse", {})
    ordner = fp.get("mitschriften")
    return (Path(ordner) if ordner else None, fp.get("mitschriften_muster", r"_(Finanzmanagement|KLR)_"),
            Path(konf["pfade"]["daten"]) / "finanzpresse" / "glossar.tsv")


def alle(konf):
    """Alle Einträge: die eingeordneten aus der TSV-Datei (Handänderungen gelten) und die noch nicht
    eingeordneten Kandidaten aus den Mitschriften mit fachbegriff None."""
    ordner, muster, pfad = einstellungen(konf)
    eintraege = lade(pfad)
    if ordner is None or not ordner.exists():
        return eintraege
    bekannt = {vergleichsform(b) for b in eintraege}
    for begriff, fundstellen in kandidaten(ordner, muster).items():
        if vergleichsform(begriff) in bekannt:
            continue
        bekannt.add(vergleichsform(begriff))
        mitschrift, zeile = erste_fundstelle(fundstellen)
        eintraege[begriff] = {"fachbegriff": None, "mitschrift": mitschrift, "zeile": zeile}
    return eintraege


def einordnen_fehlende(konf, eintraege, begriffe=None, log=print):
    """Noch nicht eingeordnete Einträge (nur die aus begriffe, sonst alle) vom Modell einordnen lassen und an
    die TSV-Datei anhängen. Ändert eintraege an Ort und Stelle."""
    pfad = einstellungen(konf)[2]
    offen = [b for b in (begriffe if begriffe is not None else eintraege) if eintraege[b]["fachbegriff"] is None]
    if not offen:
        return
    log(f"  Glossar: {len(offen)} neue Kandidaten einordnen, {(len(offen) + STAPEL - 1) // STAPEL} Stapel")
    for start in range(0, len(offen), STAPEL):
        stapel = offen[start:start + STAPEL]
        urteil, statistik = einordnen(konf, [(b, eintraege[b]["zeile"]) for b in stapel])
        for b in stapel:
            eintraege[b]["fachbegriff"] = urteil[b]
        anhaengen(pfad, [(b, eintraege[b]) for b in stapel])
        log(f"    Stapel {start // STAPEL + 1}: {sum(urteil.values())} von {len(stapel)} Fachbegriffe, "
            f"{statistik['sekunden']:.0f} s")


def aufbauen(konf, log=print):
    """Alle Kandidaten einordnen. Gibt das ganze Glossar zurück."""
    eintraege = alle(konf)
    einordnen_fehlende(konf, eintraege, log=log)
    return eintraege


def muster_fuer(begriff):
    """Regulärer Ausdruck für den Begriff als ganzes Wort, gebeugt erlaubt. Kurze Abkürzungen genau so."""
    teile = [re.escape(t) for t in begriff.split()]
    kern = r"\s+".join(teile)
    if len(begriff) <= 4 and begriff.isupper():
        return re.compile(rf"(?<!{BUCHSTABE}){kern}(?!{BUCHSTABE})")
    return re.compile(rf"(?<!{BUCHSTABE}){kern}{ENDUNG}(?!{BUCHSTABE})", re.I)


def finde(glossar, seiten):
    """{Begriff: [Seitennummer, ...]} für alle Einträge, die nicht als „kein Fachbegriff“ eingeordnet sind."""
    treffer = {}
    for begriff, e in glossar.items():
        if e["fachbegriff"] is False or not ist_kandidat(begriff):  # ältere Zeilen vor neuen Stoppwörtern
            continue
        muster = muster_fuer(begriff)
        for s in seiten:
            if not s.get("grund") and muster.search(s["text"]):
                treffer.setdefault(begriff, []).append(s["nr"])
    return treffer


def umfeld(begriff, text, zeichen=700):
    """Der Text um die erste Fundstelle, an Satzgrenzen ausgerichtet."""
    m = muster_fuer(begriff).search(text)
    if not m:
        return ""
    anfang = max(0, m.start() - zeichen // 2)
    ende = min(len(text), m.end() + zeichen // 2)
    stueck = text[anfang:ende]
    if anfang:
        stueck = stueck[stueck.find(". ") + 2:] if ". " in stueck[:200] else stueck
    return " ".join(stueck.split())


def main():
    parser = argparse.ArgumentParser(description="Glossar aus eigenen Mitschriften")
    parser.add_argument("--aufbauen", action="store_true", help="neue Kandidaten einordnen und anhängen")
    parser.add_argument("--zeigen", action="store_true", help="Zahl der Einträge und eine Stichprobe zeigen")
    args = parser.parse_args()
    with open(PROJEKT / "config.toml", "rb") as datei:
        konf = tomllib.load(datei)
    glossar = aufbauen(konf) if args.aufbauen else {b: e for b, e in alle(konf).items() if e["fachbegriff"] is not None}
    ja = sorted(b for b, e in glossar.items() if e["fachbegriff"])
    print(f"Glossar: {len(glossar)} Einträge, davon {len(ja)} Fachbegriffe ({einstellungen(konf)[2]})")
    if args.zeigen or args.aufbauen:
        random.seed(1)
        for b in sorted(random.sample(ja, min(25, len(ja)))):
            print(f"  {b} ({glossar[b]['mitschrift'][:40]}): {glossar[b]['zeile'][:110]}")


if __name__ == "__main__":
    main()
