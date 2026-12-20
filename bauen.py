"""Seite bauen, Suche erzeugen und auf den Webspace laden.

Aufruf:
  .venv/bin/python bauen.py              baut nach DATEN/seite/
  .venv/bin/python bauen.py --vorschau   lokale Vorschau unter http://localhost:1313/ (ohne Suche)
  .venv/bin/python bauen.py --hochladen  baut und lädt per FTPS hoch
  .venv/bin/python bauen.py --hochladen --frist 2026-12-04T17:10
                                         wie oben, das Hochladen muss bis zu diesem Zeitpunkt fertig sein
  .venv/bin/python bauen.py --hochladen --alles
                                         alle Dateien der Seite neu hochladen, etwa nach einem Fehler
  .venv/bin/python bauen.py --hochladen --vollstaendig
                                         Webspace mit lftp mirror komplett abgleichen, langsam

Exit-Codes: 0 fertig, 3 gebaut, aber das Hochladen ist gescheitert (Netz oder Webspace),
sonst ist das Bauen gescheitert.

Aus der .env im Projektordner:
  FTP_HOST, FTP_BENUTZER, FTP_PASSWORT, GEHEIMER_PFAD

Auf dem Webspace entsteht:
  /index.html          leere Seite
  /robots.txt          sperrt Suchmaschinen aus
  /.htaccess           antwortet auf fehlende Dateien mit 410 und /404.html
  /404.html            schlichte Seite „Nicht gefunden“, ohne Link auf den geheimen Pfad
  /GEHEIMER_PFAD/      die eigentliche Seite

Hugo baut jedes Mal komplett neu nach DATEN/seite_bau/GEHEIMER_PFAD/. Hugos
--cleanDestinationDir räumt ohne Ordner für statische Dateien nicht auf, deshalb wird
dieser Ordner vorher gelöscht. Danach wird DATEN/seite/ mit dem frischen Bau abgeglichen:
Nur Dateien mit anderem Inhalt werden neu geschrieben, Dateien ohne Gegenstück gelöscht.
Jede solche Änderung wird in DATEN/seite_ausstehend.json vorgemerkt, bis sie hochgeladen ist.

Hochgeladen werden nur die vorgemerkten Dateien, in Stapeln von STAPEL Dateien je lftp-Aufruf,
danach werden die vorgemerkten Löschungen ausgeführt. Nach jedem Stapel wird der Stand
gespeichert, ein Abbruch verliert nichts. Die Ordner auf dem Webspace werden dabei nicht
aufgelistet: Über FTPS kostet das je Ordner etwa 0,3 Sekunden, bei über 3.000 Ordnern fast
20 Minuten, eine Datei hochzuladen dagegen etwa 0,2 Sekunden (gemessen am 18.12.2026). Bis dahin
lief lftp mirror, das bei jedem Hochladen alle Ordner auflistet. Mit --vollstaendig läuft es
weiterhin, falls der Webspace einmal vom lokalen Stand abweicht, etwa nach Änderungen von Hand.

Der Webspace bei All-inkl lässt von einer Adresse nur 10 gleichzeitige Verbindungen zu und
weist weitere mit „530 … maximum number of connections“ ab. Scheitert lftp, folgt ein zweiter Versuch, nach einer 530 nach 3 Minuten, sonst nach
1 Minute, solange die Frist reicht. Spätestens nach [seite] hochladen_hoechstens_minuten
(Vorgabe 20) endet das Hochladen mit Exit-Code 3.

Mit --frist endet es außerdem spätestens zu diesem Zeitpunkt. So ruft die Aufarbeitung bauen.py
auf, damit ein Block des Dirigenten nicht mitten im Hochladen abgebrochen wird. Bleiben bis zur
Frist weniger als HOCHLADEN_MINDESTENS_MINUTEN, wird gar nicht erst hochgeladen (Exit-Code 3):
Ein ausgelassenes Hochladen holt der nächste Lauf nach, ein abgebrochenes lässt den Webspace
bis dahin halb aktualisiert zurück.

Gelesen-Haken: gelesen.php (aus seite/static) speichert auf dem Webspace, welche Notizen gelesen
sind, in /GEHEIMER_PFAD/lesehaken.json. Das Hochladen lässt alle Dateien lesehaken.* dort stehen.
Nach dem Hochladen holt bauen.py eine Kopie nach DATEN/lesehaken.json, als Sicherung.
"""

import argparse
import json
import os
import shutil
import subprocess
import sys
import time
from datetime import datetime
from pathlib import Path

from einstellungen import lade_konfiguration

PROJEKT = Path(__file__).resolve().parent
HAKEN = "lesehaken"  # Gelesen-Haken von gelesen.php auf dem Webspace, beim Hochladen ausgenommen
HOCHLADEN_GESCHEITERT = 3
# Dateien in der Wurzel des Webspace. Fehlende Dateien beantwortet der Webspace sonst mit 500: Apache liefert
# 404, der vorgeschaltete nginx fängt das ab, auch mit eigener ErrorDocument-Seite (geprüft am 20.12.2026).
# 410 lässt nginx durch, deshalb leitet die .htaccess fehlende Dateien und Ordner darauf um.
WURZEL_DATEIEN = (
    ("index.html", "<!doctype html><title></title>\n"),
    ("robots.txt", "User-agent: *\nDisallow: /\n"),
    (".htaccess", "ErrorDocument 410 /404.html\n"
                  "RewriteEngine On\n"
                  "RewriteCond %{REQUEST_FILENAME} !-f\n"
                  "RewriteCond %{REQUEST_FILENAME} !-d\n"
                  "RewriteRule ^ - [R=410,L]\n"),
    ("404.html", "<!doctype html><html lang=de><meta charset=utf-8><title>Nicht gefunden</title>"
                 "<p>Diese Seite gibt es nicht.</p>\n"),
)
STAPEL = 300  # Dateien je lftp-Aufruf beim Hochladen der vorgemerkten Änderungen
SEKUNDEN_JE_DATEI = 0.5  # gemessen am 18.12.2026: etwa 0,2 s je Datei, mit Reserve
HOCHLADEN_HOECHSTENS_MINUTEN = 20
HOCHLADEN_MINDESTENS_MINUTEN = 5
PAUSE_NACH_530 = 180
PAUSE_SONST = 60


def lies_env():
    werte = {}
    pfad = PROJEKT / ".env"
    if not pfad.exists():
        raise SystemExit("Keine .env im Projektordner.")
    for zeile in pfad.read_text(encoding="utf-8").splitlines():
        zeile = zeile.strip()
        if zeile and not zeile.startswith("#") and "=" in zeile:
            schluessel, wert = zeile.split("=", 1)
            werte[schluessel.strip()] = wert.strip()
    return werte


def abgleichen(neu, ziel):
    """Bringt ziel auf den Inhalt von neu. Schreibt nur Dateien mit anderem Inhalt neu.

    Gibt (geschrieben, geloescht, ordner_weg) als Listen der Pfade relativ zu ziel zurück."""
    geschrieben, geloescht, ordner_weg = [], [], []
    ziel.mkdir(parents=True, exist_ok=True)
    vorhanden = set()
    for datei in sorted(neu.rglob("*")):
        relativ = datei.relative_to(neu)
        vorhanden.add(relativ)
        dort = ziel / relativ
        if datei.is_dir():
            if dort.exists() and not dort.is_dir():
                dort.unlink()
            dort.mkdir(exist_ok=True)
            continue
        if dort.is_dir():
            shutil.rmtree(dort)
        if dort.exists() and dort.stat().st_size == datei.stat().st_size and dort.read_bytes() == datei.read_bytes():
            continue
        shutil.copyfile(datei, dort)
        geschrieben.append(str(relativ))
    for datei in sorted(ziel.rglob("*"), reverse=True):
        relativ = datei.relative_to(ziel)
        if relativ in vorhanden:
            continue
        if datei.is_dir():
            shutil.rmtree(datei)
            ordner_weg.append(str(relativ))
        else:
            datei.unlink()
            geloescht.append(str(relativ))
    return geschrieben, geloescht, ordner_weg


def lies_ausstehend(pfad):
    if pfad.exists():
        return json.loads(pfad.read_text(encoding="utf-8"))
    return {"hoch": [], "weg": [], "ordner_weg": []}


def schreibe_ausstehend(pfad, stand):
    neu = pfad.with_suffix(".json.neu")
    neu.write_text(json.dumps(stand, ensure_ascii=False, indent=0), encoding="utf-8")
    neu.replace(pfad)


def vormerken(stand, hoch=(), weg=(), ordner_weg=()):
    """Merkt Änderungen für das nächste Hochladen vor. Was hochgeht, wird nicht gelöscht, und umgekehrt."""
    hoch, weg, ordner_weg = set(hoch), set(weg), set(ordner_weg)
    stand["hoch"] = sorted((set(stand["hoch"]) - weg) | hoch)
    stand["weg"] = sorted((set(stand["weg"]) - hoch) | weg)
    behalten = {str(Path(p).parent) for p in stand["hoch"]}
    stand["ordner_weg"] = sorted((set(stand["ordner_weg"]) | ordner_weg) - behalten)


def lftp_pfad(pfad):
    if '"' in pfad or "\\" in pfad:
        raise SystemExit(f"Dateiname mit Anführungszeichen oder Backslash, so nicht hochladbar: {pfad}")
    return f'"{pfad}"'


def schreibe_wenn_anders(pfad, text):
    if not pfad.exists() or pfad.read_text(encoding="utf-8") != text:
        pfad.write_text(text, encoding="utf-8")
        return True
    return False


def main():
    parser = argparse.ArgumentParser(description="Lesesaal-Seite bauen und hochladen")
    parser.add_argument("--vorschau", action="store_true", help="lokale Vorschau starten")
    parser.add_argument("--hochladen", action="store_true", help="nach dem Bauen hochladen")
    parser.add_argument("--alles", action="store_true",
                        help="mit --hochladen: alle Dateien der Seite neu hochladen, etwa nach einem Fehler")
    parser.add_argument("--vollstaendig", action="store_true",
                        help="mit --hochladen: Webspace komplett abgleichen (lftp mirror, listet alle Ordner, langsam)")
    parser.add_argument("--frist", metavar="JJJJ-MM-TTTHH:MM",
                        help="Hochladen spätestens zu diesem Zeitpunkt beenden, bei zu wenig Zeit auslassen")
    args = parser.parse_args()
    try:
        frist = datetime.fromisoformat(args.frist) if args.frist else None
    except ValueError:
        parser.error(f"--frist {args.frist}: kein Zeitpunkt im Format JJJJ-MM-TTTHH:MM")

    konfiguration = lade_konfiguration()
    inhalt = Path(konfiguration["pfade"]["notizen"]) / "inhalt"
    quelle = PROJEKT / "seite"

    if args.vorschau:
        try:
            subprocess.run(
                ["hugo", "server", "--source", str(quelle), "--contentDir", str(inhalt),
                 "--baseURL", "http://localhost:1313/"],
                check=False,
            )
        except KeyboardInterrupt:
            print("\nVorschau beendet.")
        return

    env = lies_env()
    geheim = env["GEHEIMER_PFAD"]
    adresse = f"{konfiguration['seite']['adresse'].rstrip('/')}/{geheim}/"
    daten = Path(konfiguration["pfade"]["daten"])
    wurzel = daten / "seite"
    ziel = wurzel / geheim
    neu = daten / "seite_bau" / geheim
    if not geheim.replace("-", "").replace("_", "").isalnum():
        raise SystemExit("GEHEIMER_PFAD in der .env fehlt oder ist kein einfacher Ordnername.")
    if neu.exists():
        shutil.rmtree(neu)

    subprocess.run(
        ["hugo", "--source", str(quelle), "--contentDir", str(inhalt), "--destination", str(neu),
         "--baseURL", adresse, "--minify", "--quiet"],
        check=True,
    )
    subprocess.run(["pagefind", "--site", str(neu), "--silent"], check=True)
    geschrieben, geloescht, ordner_weg = abgleichen(neu, ziel)
    wurzel_neu = [n for n, text in WURZEL_DATEIEN if schreibe_wenn_anders(wurzel / n, text)]
    # Was sich lokal geändert hat, wird bis zum erfolgreichen Hochladen vorgemerkt
    ausstehend_pfad = daten / "seite_ausstehend.json"
    ausstehend = lies_ausstehend(ausstehend_pfad)
    vormerken(ausstehend, [f"{geheim}/{p}" for p in geschrieben] + wurzel_neu,
              [f"{geheim}/{p}" for p in geloescht], [f"{geheim}/{p}" for p in ordner_weg])
    schreibe_ausstehend(ausstehend_pfad, ausstehend)
    seiten = len(list(ziel.rglob("*.html")))
    print(f"Gebaut: {ziel} ({seiten} HTML-Seiten, geändert {len(geschrieben)}, gelöscht {len(geloescht)})")

    if not args.hochladen:
        return

    grund = ("set ftp:ssl-force true; set ftp:ssl-protect-data true; set ssl:verify-certificate true; set net:timeout 30; "
             "set net:max-retries 3; set net:reconnect-interval-base 10; set net:reconnect-interval-max 60; set net:connection-limit 3; ")
    umgebung = dict(os.environ, LFTP_PASSWORD=env["FTP_PASSWORT"])
    minuten = float(konfiguration.get("seite", {}).get("hochladen_hoechstens_minuten", HOCHLADEN_HOECHSTENS_MINUTEN))
    sekunden = minuten * 60
    if frist is not None:
        bis_frist = (frist - datetime.now()).total_seconds()
        if bis_frist < HOCHLADEN_MINDESTENS_MINUTEN * 60:
            print(f"Hochladen ausgelassen: bis zur Frist {frist:%H:%M} bleiben weniger als "
                  f"{HOCHLADEN_MINDESTENS_MINUTEN} min, der nächste Lauf lädt nach", file=sys.stderr)
            sys.exit(HOCHLADEN_GESCHEITERT)
        sekunden = min(sekunden, bis_frist)
    ende = time.monotonic() + sekunden
    lftp = ["lftp", "--env-password", "-u", env["FTP_BENUTZER"], env["FTP_HOST"], "-e"]
    if args.vollstaendig:
        befehle = grund + (f"mirror --reverse --delete --only-newer --parallel=2 --verbose=1 "
                           f"--exclude-glob '*{HAKEN}.*' '{wurzel}/' /; quit")
        if not hochladen(lftp + [befehle], umgebung, ende):
            sys.exit(HOCHLADEN_GESCHEITERT)
        schreibe_ausstehend(ausstehend_pfad, {"hoch": [], "weg": [], "ordner_weg": []})
    else:
        if args.alles:
            vormerken(ausstehend, [str(p.relative_to(wurzel)) for p in wurzel.rglob("*")
                                   if p.is_file() and not p.name.startswith(HAKEN)])
            schreibe_ausstehend(ausstehend_pfad, ausstehend)
        if not ausstehend_hochladen(lftp, grund, umgebung, wurzel, ausstehend, ausstehend_pfad, ende):
            sys.exit(HOCHLADEN_GESCHEITERT)
    print(f"Hochgeladen: {adresse}")
    if frist is None or (frist - datetime.now()).total_seconds() > 180:
        haken_sichern(env, geheim, daten, umgebung)


def ausstehend_hochladen(lftp, grund, umgebung, wurzel, stand, pfad, ende):
    """Lädt die vorgemerkten Dateien in Stapeln hoch und löscht danach, was weg soll. Ohne die Ordner
    des Webspace aufzulisten: Das kostet bei FTPS etwa 0,3 Sekunden je Ordner, bei über 3.000 Ordnern
    fast 20 Minuten. Nach jedem Stapel wird der Stand gespeichert, ein Abbruch verliert nichts."""
    gesamt_hoch, gesamt_weg = len(stand["hoch"]), len(stand["weg"]) + len(stand["ordner_weg"])
    if not gesamt_hoch and not gesamt_weg:
        print("Hochladen: nichts vorgemerkt")
        return True
    while stand["hoch"]:
        teil = stand["hoch"][:STAPEL]
        if ende - time.monotonic() < len(teil) * SEKUNDEN_JE_DATEI + 30:
            print(f"Hochladen: Zeit reicht nicht für den nächsten Stapel, noch {len(stand['hoch'])} Dateien vorgemerkt",
                  file=sys.stderr)
            return False
        ordner = sorted({str(Path(p).parent) for p in teil if str(Path(p).parent) != "."})
        befehle = [f"mkdir -p -f {lftp_pfad('/' + o)}" for o in ordner]
        befehle += [f"put {lftp_pfad(str(wurzel / p))} -o {lftp_pfad('/' + p)}" for p in teil]
        if not hochladen(lftp + [grund + "; ".join(befehle) + "; quit"], umgebung, ende):
            return False
        stand["hoch"] = stand["hoch"][len(teil):]
        schreibe_ausstehend(pfad, stand)
    while stand["weg"] or stand["ordner_weg"]:
        teil = stand["weg"][:STAPEL]
        ordner = [] if teil else sorted(stand["ordner_weg"], key=lambda o: -o.count("/"))[:STAPEL]
        befehle = [f"rm -f {lftp_pfad('/' + p)}" for p in teil] + [f"rm -r -f {lftp_pfad('/' + o)}" for o in ordner]
        if not hochladen(lftp + [grund + "; ".join(befehle) + "; quit"], umgebung, ende):
            return False
        stand["weg"] = stand["weg"][len(teil):]
        stand["ordner_weg"] = [o for o in stand["ordner_weg"] if o not in ordner]
        schreibe_ausstehend(pfad, stand)
    print(f"Hochgeladen: {gesamt_hoch} Dateien, gelöscht: {gesamt_weg}")
    return True


def haken_sichern(env, geheim, daten, umgebung):
    """Die Gelesen-Haken (gelesen.php) liegen nur auf dem Webspace. Eine Kopie nach DATEN/, damit
    daten-sichern sie mitnimmt. Scheitert das, bleibt die vorige Kopie und das Hochladen gilt trotzdem."""
    ziel = daten / f"{HAKEN}.json"
    neu = ziel.with_suffix(".json.neu")
    befehle = ("set ftp:ssl-force true; set ftp:ssl-protect-data true; set ssl:verify-certificate true; "
               f"set net:timeout 30; set net:max-retries 2; set xfer:clobber on; get '/{geheim}/{HAKEN}.json' -o '{neu}'; quit")
    try:
        subprocess.run(["lftp", "--env-password", "-u", env["FTP_BENUTZER"], env["FTP_HOST"], "-e", befehle],
                       env=umgebung, capture_output=True, timeout=120)
        haken = json.loads(neu.read_text(encoding="utf-8")) if neu.exists() else None
    except (OSError, subprocess.TimeoutExpired, ValueError):
        haken = None
    if isinstance(haken, dict):
        neu.replace(ziel)
        print(f"Gelesen-Haken gesichert: {len(haken)}")
    else:
        neu.unlink(missing_ok=True)
        print("Gelesen-Haken: noch keine oder nicht abrufbar, vorige Kopie bleibt")


def hochladen(befehl, umgebung, frist):
    """lftp aufrufen, bei einem Fehler höchstens einmal neu versuchen. True, wenn es geklappt hat.

    Die Meldungen von lftp erscheinen wie gewohnt. In eigenen Meldungen steht nie der Aufruf,
    weil er Benutzer und Server des Webspace enthält."""
    for versuch in (1, 2):
        rest = frist - time.monotonic()
        if rest <= 0:
            print("Hochladen gescheitert: Frist abgelaufen", file=sys.stderr)
            return False
        try:
            erg = subprocess.run(befehl, env=umgebung, timeout=rest, stderr=subprocess.PIPE, text=True)
        except subprocess.TimeoutExpired as fehler:
            sys.stderr.write(fehler.stderr.decode(errors="replace") if isinstance(fehler.stderr, bytes) else (fehler.stderr or ""))
            print("Hochladen gescheitert: Frist abgelaufen", file=sys.stderr)
            return False
        except OSError as fehler:
            print(f"Hochladen gescheitert: lftp nicht startbar ({fehler.strerror})", file=sys.stderr)
            return False
        sys.stderr.write(erg.stderr)
        if erg.returncode == 0:
            return True
        zu_viele = "530" in erg.stderr or "maximum number of connections" in erg.stderr
        pause = PAUSE_NACH_530 if zu_viele else PAUSE_SONST
        grund = "zu viele Verbindungen" if zu_viele else f"lftp mit Exit-Code {erg.returncode}"
        if versuch == 2 or frist - time.monotonic() < pause + 60:
            print(f"Hochladen gescheitert: {grund}", file=sys.stderr)
            return False
        print(f"Hochladen: {grund}, neuer Versuch in {pause // 60} min", file=sys.stderr, flush=True)
        time.sleep(pause)
    return False


if __name__ == "__main__":
    main()
