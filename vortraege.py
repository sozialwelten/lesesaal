#!/usr/bin/env python3
"""Vorträge: den Bestand von media.ccc.de sichten und Funde zur Auswahl in eine Vault-Notiz schreiben.

Aufruf:
  .venv/bin/python vortraege.py holen [--alle]       Verzeichnis aller Vorträge laden oder ergänzen (ohne Grafikkarte);
                                                    --alle ruft jede Konferenz neu ab
  .venv/bin/python vortraege.py sichten --minuten N Verzeichnis auffrischen, Vorträge bewerten, solange Zeit ist,
                                                    danach die Fundliste pflegen
  .venv/bin/python vortraege.py fundliste           nur die Fundliste pflegen: Auswahl lesen, Funde nachtragen
  .venv/bin/python vortraege.py pflegen             Verzeichnis auffrischen, wenn älter als [vortraege] holen_alle_stunden,
                                                    und die Fundliste pflegen (ohne Grafikkarte, für den Dirigenten)
  .venv/bin/python vortraege.py --stand             Zählung, etwa für den Dirigenten

Holen: Die öffentliche Schnittstelle von media.ccc.de (api.media.ccc.de/public) liefert je Konferenz die
Vorträge mit Titel, Beschreibung, Sprache, Länge, Personen und Schlagworten. Eine Konferenz wird nur neu
abgerufen, wenn sich ihr event_last_released_at geändert hat. Der Stand liegt in DATEN/vortraege/.

Sichten: Das Modell aus [ollama] bewertet je Anfrage [vortraege] je_anfrage Vorträge gegen das
Interessenprofil (alle Abschnitte), Relevanz 1 bis 5 mit einem Satz Begründung. Vorträge, bei denen
eines der [vortraege] stichworte am Wortanfang in Titel, Untertitel oder Schlagworten steht, kommen
zuerst dran, jeweils die neuesten zuerst. Die Beschreibung zählt dafür nicht, weil dort Textbausteine
wie Lizenz- und Förderhinweise stehen. Nur Sprachen aus [vortraege] sprachen. Zwischen zwei Anfragen
prüft das Programm Stoppsignal, Frist und Temperatur. Ist die Zeit um, endet es mit Exit-Code 0, beim
Stoppsignal mit 3, bei belegter Sperre mit 5, mit derselben Sperre DATEN/tagesbetrieb.lock wie
finanzpresse.py.

Fundliste: Die Notiz [vortraege] fundliste im Vault zeigt höchstens [vortraege] offen_hoechstens offene
Funde ab Relevanz [vortraege] fundliste_ab, die besten zuerst. Jeder Fund hat ein Kästchen und darunter
zwei: „auch in den Zettelkasten“ und „nicht interessant“. Haken am Fund heißt auswerten für den Lesesaal,
dazu „auch in den Zettelkasten“ zusätzlich eine Notiz im Zettelkasten-Vault (beides), nur dieser Haken
allein den Zettelkasten-Vault, Haken bei „nicht interessant“ nein. So reicht Antippen, auch in der
Leseansicht. Entschiedene Funde verschwinden aus der Liste, ihre Entscheidung
steht in DATEN/vortraege/bestand.json. Aus leeren Kästchen oder einer fehlenden Zeile folgt nichts: Der Fund bleibt offen und steht beim nächsten Durchgang wieder da. Die Notiz
wird nur geschrieben, wenn sie sich seit dem Lesen nicht verändert hat.
"""

import argparse
import fcntl
import json
import os
import re
import subprocess
import sys
import time
import urllib.request
from datetime import datetime, timedelta
from pathlib import Path

import requests

from auswerten import frage_modell, profil_auszug
from holen import lade_konfiguration

API = "https://api.media.ccc.de/public"
ABGEBROCHEN = 3
BELEGT = 5
VORGABEN = {
    "sprachen": ["deu", "eng"],
    "je_anfrage": 15,
    "beschreibung_zeichen": 400,
    "fundliste_ab": 4,
    "offen_hoechstens": 40,
    "holen_alle_stunden": 24,
    "fehlversuche": 3,
    "fundliste": "",
    "stichworte": [],
}
BETRIEB = {"temperatur_pause": 83, "temperatur_weiter": 70, "temperatur_abfrage_sekunden": 15}
PROFIL = ["Tech", "Lernstoff", "Theorie", "Finanzen", "Netzwerk und Andocken"]
ZEICHEN = {"x": "lesesaal", "z": "zettelkasten", "n": "nein", "b": "beides"}
ZEILE = re.compile(r"^- \[(.)\] .*`id:([0-9a-f]{8})`")
UNTERPUNKT = re.compile(r"^\s+- \[(.)\] (auch in den Zettelkasten|lieber Zettelkasten|nicht interessant)")
SPRACHEN = {"deu": "Deutsch", "eng": "Englisch"}


def log(text):
    print(f"{datetime.now():%H:%M:%S} {text}", flush=True)


def hol(url):
    anfrage = urllib.request.Request(url, headers={"User-Agent": "lesesaal-vortraege (privat, nicht kommerziell)"})
    with urllib.request.urlopen(anfrage, timeout=120) as antwort:
        return json.load(antwort)


class Vortraege:
    def __init__(self, konf):
        self.konf = konf
        self.einst = {**VORGABEN, **konf.get("vortraege", {})}
        self.betrieb = {**BETRIEB, **konf.get("betrieb", {})}
        self.daten = Path(konf["pfade"]["daten"])
        self.ordner = self.daten / "vortraege"
        self.ordner.mkdir(parents=True, exist_ok=True)
        self.stoppdatei = self.daten / "stopp"
        self.bestand_pfad = self.ordner / "bestand.json"
        self.konferenzen_pfad = self.ordner / "konferenzen.json"
        self.bestand = self.lies(self.bestand_pfad)
        self.bis = None
        worte = self.einst["stichworte"]  # reguläre Ausdrücke, gesucht am Wortanfang
        self.stichwort = re.compile(r"\b(?:" + "|".join(worte) + ")", re.I) if worte else None

    @staticmethod
    def lies(pfad):
        return json.loads(pfad.read_text(encoding="utf-8")) if pfad.exists() else {}

    @staticmethod
    def schreib(pfad, daten):
        tmp = pfad.with_suffix(".tmp")
        tmp.write_text(json.dumps(daten, ensure_ascii=False, indent=1), encoding="utf-8")
        os.replace(tmp, pfad)

    def speichere(self):
        self.schreib(self.bestand_pfad, self.bestand)

    # Holen

    def holen(self, nur_wenn_alt=False, alle=False):
        """Verzeichnis von media.ccc.de laden; je Konferenz nur, wenn dort Neues erschienen ist (alle: jede)."""
        stand = {} if alle else self.lies(self.konferenzen_pfad)
        if nur_wenn_alt and stand.get("_geholt"):
            alt = datetime.now() - datetime.fromisoformat(stand["_geholt"])
            if alt < timedelta(hours=float(self.einst["holen_alle_stunden"])):
                return
        log("Verzeichnis von media.ccc.de holen")
        konferenzen = hol(f"{API}/conferences")["conferences"]
        neu_k, neu_v = 0, 0
        for k in konferenzen:
            if self.anhalten():
                break
            kennung = k.get("acronym") or k.get("slug")
            if stand.get(kennung) == k.get("event_last_released_at"):
                continue
            try:
                daten = hol(k["url"])
            except (OSError, ValueError) as fehler:
                log(f"  {kennung}: nicht abrufbar ({fehler})")
                continue
            for e in daten.get("events", []):
                if e["guid"] not in self.bestand:
                    neu_v += 1
                self.bestand.setdefault(e["guid"], {}).update(self.eintrag(e, daten))
            stand[kennung] = k.get("event_last_released_at")
            neu_k += 1
            time.sleep(0.2)
        stand["_geholt"] = datetime.now().isoformat(timespec="seconds")
        self.speichere()
        self.schreib(self.konferenzen_pfad, stand)
        log(f"  {neu_k} Konferenzen abgerufen, {neu_v} neue Vorträge, zusammen {len(self.bestand)}")

    def eintrag(self, e, konferenz):
        return {
            "titel": (e.get("title") or "").strip(),
            "untertitel": (e.get("subtitle") or "").strip(),
            "beschreibung": re.sub(r"\s+", " ", e.get("description") or "").strip()[:1500],
            "sprache": e.get("original_language") or "",
            "minuten": round((e.get("length") or e.get("duration") or 0) / 60),
            "personen": e.get("persons") or [],
            "konferenz": konferenz.get("title") or "",
            "datum": (e.get("date") or e.get("release_date") or "")[:10],
            "link": e.get("frontend_link") or "",
            "api": e.get("url") or "",
            "schlagworte": [str(s) for s in (e.get("tags") or []) if s],
        }

    def treffer(self, v):
        text = " ".join([v.get("titel", ""), v.get("untertitel", ""), *v.get("schlagworte", [])])
        return bool(self.stichwort and self.stichwort.search(text))

    # Sichten

    def zu_bewerten(self):
        sprachen = set(self.einst["sprachen"])
        return [(g, v) for g, v in self.bestand.items()
                if "relevanz" not in v and v.get("sprache") in sprachen
                and v.get("fehler", 0) < int(self.einst["fehlversuche"])]

    def reihenfolge(self):
        """Stichworttreffer zuerst, innerhalb davon die neuesten zuerst."""
        offen = sorted(self.zu_bewerten(), key=lambda gv: gv[1].get("datum", ""), reverse=True)
        return [gv for gv in offen if self.treffer(gv[1])] + [gv for gv in offen if not self.treffer(gv[1])]

    def profil(self):
        text = (Path(self.konf["pfade"]["notizen"]) / "interessenprofil.md").read_text(encoding="utf-8")
        return profil_auszug(text, PROFIL)

    def bewerte(self, gruppe, profil):
        zeichen = int(self.einst["beschreibung_zeichen"])
        teile = []
        for nr, (_, v) in enumerate(gruppe, 1):
            kopf = v["titel"] + (f": {v['untertitel']}" if v.get("untertitel") else "")
            teile.append(f"{nr}. {kopf}\n   {v['konferenz']}, {v['datum'][:4]}, {v['minuten']} min, "
                         f"{SPRACHEN.get(v['sprache'], v['sprache'])}\n   {v['beschreibung'][:zeichen]}")
        inhalt = (
            "Vorträge von media.ccc.de:\n\n" + "\n\n".join(teile)
            + f"\n\n---\n\nInteressenprofil:\n\n{profil}\n\n---\n\n"
            "Aufgabe: Bewerte für jeden Vortrag, wie gut er zum Interessenprofil passt, von 1 (gar nicht) bis 5 "
            "(sehr gut). Was die Ausrichtung berührt, ist besonders relevant. Begründe jede Bewertung in einem "
            "kurzen deutschen Satz, der sagt, worum es im Vortrag geht und was davon zum Profil passt. "
            "Gib für jede Nummer genau eine Bewertung zurück."
        )
        schema = {
            "type": "object",
            "properties": {"bewertungen": {"type": "array", "items": {
                "type": "object",
                "properties": {"nr": {"type": "integer"},
                               "relevanz": {"type": "integer", "minimum": 1, "maximum": 5},
                               "grund": {"type": "string"}},
                "required": ["nr", "relevanz", "grund"],
            }}},
            "required": ["bewertungen"],
        }
        roh, statistik = frage_modell(self.konf, inhalt, schema)
        werte = {b["nr"]: b for b in json.loads(roh).get("bewertungen", [])}
        heute = datetime.now().isoformat(timespec="seconds")
        fertig = 0
        for nr, (guid, v) in enumerate(gruppe, 1):
            b = werte.get(nr)
            if b and 1 <= int(b.get("relevanz", 0)) <= 5:
                v.update(relevanz=int(b["relevanz"]), grund=str(b.get("grund", "")).strip(), bewertet=heute)
                v.pop("fehler", None)
                fertig += 1
            else:
                v["fehler"] = v.get("fehler", 0) + 1
        return fertig, statistik

    def sichten(self, minuten):
        self.bis = datetime.now() + timedelta(minutes=minuten)
        self.holen(nur_wenn_alt=True)
        profil = self.profil()
        je = int(self.einst["je_anfrage"])
        dauer = 0.0
        code = 0
        while True:
            if self.anhalten():
                code = ABGEBROCHEN if self.stoppdatei.exists() else 0
                break
            if dauer and datetime.now() + timedelta(seconds=dauer) > self.bis:
                log("Die Zeit reicht nicht für eine weitere Anfrage.")
                break
            gruppe = self.reihenfolge()[:je]
            if not gruppe:
                log("Alles bewertet.")
                break
            self.abkuehlen()
            beginn = time.monotonic()
            try:
                fertig, statistik = self.bewerte(gruppe, profil)
            except (requests.RequestException, ValueError, KeyError, TypeError) as fehler:
                log(f"  Anfrage fehlgeschlagen: {fehler}")
                for _, v in gruppe:
                    v["fehler"] = v.get("fehler", 0) + 1
                fertig, statistik = 0, {}
            dauer = time.monotonic() - beginn
            self.speichere()
            hoch = sum(1 for _, v in gruppe if v.get("relevanz", 0) >= int(self.einst["fundliste_ab"]))
            log(f"  {fertig} von {len(gruppe)} bewertet, davon {hoch} ab Relevanz {self.einst['fundliste_ab']}, "
                f"{dauer:.0f} s, {statistik.get('eingabe_token', '?')} Token Eingabe")
            if statistik.get("eingabe_token", 0) > 7000:
                log("  Achtung: Eingabe nahe am Kontext von 8.192 Token, [vortraege] je_anfrage verkleinern")
        self.fundliste()
        return code

    # Fundliste

    def fundliste(self):
        pfad = Path(self.einst["fundliste"]) if self.einst["fundliste"] else None
        if not pfad:
            log("Keine Fundliste eingestellt ([vortraege] fundliste).")
            return
        alt = pfad.read_text(encoding="utf-8") if pfad.exists() else ""
        gelesen = pfad.stat().st_mtime_ns if pfad.exists() else None
        nach_id = {g[:8]: g for g in self.bestand}
        entschieden = self.auswahl(alt, nach_id)
        heute = datetime.now().isoformat(timespec="seconds")
        for guid, wahl in entschieden.items():
            self.bestand[guid].update(entscheidung=wahl, entschieden=heute)
        ab = int(self.einst["fundliste_ab"])
        offen = sorted((v.get("relevanz", 0), v.get("datum", ""), g) for g, v in self.bestand.items()
                       if v.get("relevanz", 0) >= ab and not v.get("entscheidung"))
        offen.reverse()
        zeigen = [g for _, _, g in offen[:int(self.einst["offen_hoechstens"])]]
        text = self.notiz(zeigen, len(offen))
        ohne_stand = lambda s: [z for z in s.splitlines() if not z.startswith("Stand ")]  # noqa: E731
        if ohne_stand(text) == ohne_stand(alt) and not entschieden:
            return
        if pfad.exists() and pfad.stat().st_mtime_ns != gelesen:
            log("Fundliste wurde gerade bearbeitet, diesmal nicht geschrieben.")
            return
        if entschieden:
            self.speichere()
        tmp = pfad.with_name(f".{pfad.name}.tmp")
        tmp.write_text(text, encoding="utf-8")
        os.replace(tmp, pfad)
        zahl = {w: sum(1 for x in entschieden.values() if x == w) for w in ZEICHEN.values()}
        log(f"Fundliste: {len(zeigen)} offen gezeigt, übernommen {zahl['lesesaal']} Lesesaal, "
            f"{zahl['beides']} beides, {zahl['zettelkasten']} Zettelkasten, {zahl['nein']} nein")

    @staticmethod
    def auswahl(text, nach_id):
        """Entscheidungen aus der Notiz: Haken am Fund heißt Lesesaal, Haken bei „auch in den Zettelkasten“
        zusätzlich Zettelkasten-Vault (beides), nur dieser Haken Zettelkasten-Vault allein, Haken bei
        „nicht interessant“ nein. Ein Buchstabe z oder n im Kästchen des Fundes gilt wie die Unterpunkte,
        „lieber Zettelkasten“ wie „auch in den Zettelkasten“ (frühere Beschriftung)."""
        haken = {}
        aktuell = None
        for zeile in text.splitlines():
            treffer = ZEILE.match(zeile)
            if treffer:
                aktuell = nach_id.get(treffer.group(2))
                if aktuell:
                    haken[aktuell] = {"fund": treffer.group(1).lower()}
                continue
            unter = UNTERPUNKT.match(zeile)
            if unter and aktuell and unter.group(1).lower() != " ":
                haken[aktuell]["nein" if unter.group(2) == "nicht interessant" else "zettelkasten"] = True
            elif not zeile.startswith((" ", "\t")):
                aktuell = None
        entschieden = {}
        for guid, h in haken.items():
            fund = h["fund"] not in (" ", "", "n", "z")
            if h.get("nein") or h["fund"] == "n":
                entschieden[guid] = "nein"
            elif (h.get("zettelkasten") or h["fund"] == "z") and fund:
                entschieden[guid] = "beides"
            elif h.get("zettelkasten") or h["fund"] == "z":
                entschieden[guid] = "zettelkasten"
            elif fund:
                entschieden[guid] = "lesesaal"
        return entschieden

    def notiz(self, zeigen, alle_offen):
        kopf = [
            "Diese Liste pflegt `vortraege.py` im Lesesaal. Sie zeigt Vorträge von media.ccc.de, die das lokale "
            "Modell als passend zum Interessenprofil bewertet hat, die besten zuerst. Eigene Notizen bitte "
            "nicht hier, das Programm schreibt die Liste neu. Zum Projekt: [[Projekt Vorlesungen und Vorträge]].",
            "",
            "> [!tip] So wählst Du aus",
            "> | Haken bei | heißt |",
            "> |---|---|",
            "> | dem Fund | auswerten, Notiz in den Lesesaal |",
            "> | auch in den Zettelkasten | Notiz zusätzlich in den Zettelkasten-Vault, ohne Haken am Fund nur dorthin |",
            "> | nicht interessant | nicht auswerten |",
            "> | nichts | bleibt stehen, bis Du entscheidest |",
            ">",
            "> Entschiedene Funde verschwinden beim nächsten Durchgang aus der Liste. Eine gelöschte Zeile kommt "
            "wieder, nur „nicht interessant“ ist ein Nein.",
            "",
            "## Funde",
            "",
        ]
        zeilen = []
        for g in zeigen:
            v = self.bestand[g]
            titel = v["titel"].replace("[", "(").replace("]", ")")
            angaben = ", ".join(filter(None, [f"{v['konferenz']}", v["datum"][:4], f"{v['minuten']} min",
                                              SPRACHEN.get(v["sprache"], v["sprache"])]))
            personen = ", ".join(v.get("personen", [])[:3])
            zeilen.append(f"- [ ] **{titel}**{' · ' + personen if personen else ''} ({angaben}) · "
                          f"Relevanz {v['relevanz']}: {v.get('grund', '')} [ansehen]({v['link']}) `id:{g[:8]}`")
            zeilen.append("\t- [ ] auch in den Zettelkasten")
            zeilen.append("\t- [ ] nicht interessant")
        if not zeilen:
            zeilen.append("Noch keine Funde. Die Sichtung läuft über den Dirigenten.")
        fuss = ["", f"Stand {datetime.now():%d.%m.%Y %H:%M}: {self.stand_text()}"]
        if alle_offen > len(zeigen):
            fuss.append(f"Weitere {alle_offen - len(zeigen)} passende Funde rücken nach, wenn hier entschieden ist.")
        return "\n".join(kopf + zeilen + fuss + ["", "#Vorträge #Assistenz", ""])

    # Betrieb

    def stand_text(self):
        sprachen = set(self.einst["sprachen"])
        im_bestand = [v for v in self.bestand.values() if v.get("sprache") in sprachen]
        bewertet = sum(1 for v in im_bestand if "relevanz" in v)
        offen = len(self.zu_bewerten())
        hoch = sum(1 for v in im_bestand if v.get("relevanz", 0) >= int(self.einst["fundliste_ab"]))
        treffer = sum(1 for v in im_bestand if self.treffer(v))
        return (f"Sichtung: {len(im_bestand)} Vorträge, {bewertet} bewertet, {offen} offen, "
                f"{hoch} ab Relevanz {self.einst['fundliste_ab']}, {treffer} mit Stichwort")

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
        while grad is not None and grad >= self.betrieb["temperatur_weiter"] and not self.stoppdatei.exists():
            time.sleep(self.betrieb["temperatur_abfrage_sekunden"])
            grad = self.temperatur()
        log(f"  Pause beendet nach {(time.monotonic() - beginn) / 60:.1f} Minuten")


def main():
    parser = argparse.ArgumentParser(description="Vorträge von media.ccc.de sichten und zur Auswahl stellen")
    parser.add_argument("befehl", nargs="?", choices=["holen", "sichten", "fundliste", "pflegen"])
    parser.add_argument("--minuten", type=float, default=60, help="sichten: so lange arbeiten (Vorgabe 60)")
    parser.add_argument("--alle", action="store_true", help="holen: jede Konferenz neu abrufen")
    parser.add_argument("--stand", action="store_true", help="nur zählen")
    args = parser.parse_args()
    v = Vortraege(lade_konfiguration())
    if args.stand or not args.befehl:
        print(v.stand_text())
        return
    # Eigene Sperre für den Stand der Vorträge; holen und fundliste brauchen keine Grafikkarte und laufen
    # deshalb auch, während der Tagesbetrieb oder die Aufarbeitung die Sperre des Lesesaals hält.
    eigene = open(v.ordner / "vortraege.lock", "w")  # noqa: SIM115
    try:
        fcntl.flock(eigene, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except BlockingIOError:
        log("vortraege.py läuft schon.")
        sys.exit(BELEGT)
    if args.befehl == "holen":
        v.holen(alle=args.alle)
        print(v.stand_text())
        return
    if args.befehl == "fundliste":
        v.fundliste()
        return
    if args.befehl == "pflegen":
        try:
            v.holen(nur_wenn_alt=True)
        except (OSError, ValueError) as fehler:
            log(f"Verzeichnis nicht abrufbar ({fehler}), Fundliste trotzdem")
        v.fundliste()
        print(v.stand_text())
        return
    sperre = open(v.daten / "tagesbetrieb.lock", "w")  # noqa: SIM115
    try:
        fcntl.flock(sperre, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except BlockingIOError:
        log("Sperre des Lesesaals belegt: Tagesbetrieb, Aufarbeitung, Finanzpresse oder Abschrift läuft.")
        sys.exit(BELEGT)
    v.stoppdatei.unlink(missing_ok=True)
    try:
        code = v.sichten(args.minuten)
    finally:
        v.stoppdatei.unlink(missing_ok=True)
    print(v.stand_text())
    sys.exit(code)


if __name__ == "__main__":
    main()
