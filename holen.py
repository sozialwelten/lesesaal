"""Feeds abfragen und Folgen herunterladen.

Aufruf:
  .venv/bin/python holen.py QUELLE            zeigt die neuesten Folgen
  .venv/bin/python holen.py QUELLE --laden 3  lädt Folge Nr. 3 der Liste

Neben jede Audiodatei kommt <name>.meta.json mit Titel, Datum, Folgenseite und Quelle.

Quellen mit typ = "youtube" und kanal_id lesen den RSS-Feed des Kanals. Shorts werden
übersprungen. Geladen wird nur die Tonspur, mit yt-dlp. Vorher prüft yt-dlp, ob das Video
gerade live oder angekündigt ist (dann später erneut versuchen), ob es ein aufgezeichneter
Livestream ist (überspringen bei ohne_livestreams = true) und ob es länger ist als
hoechstdauer_minuten (überspringen).

Für die Aufarbeitung älterer Videos listet lies_youtube_alle den Kanal über yt-dlp, weil der
RSS-Feed nur die letzten 15 Videos enthält.

Quellen mit typ = "tiktok" und konto listen die neuesten Videos über yt-dlp, weil TikTok keinen
Feed hat. Geladen wird wie bei YouTube. Bei Videos bleibt die Angabe url
leer, damit die Notiz keinen Audio-Player bekommt. Die Zeitmarken verlinken dann über
sprunglink auf das Video.

Quellen mit typ = "ordner" lesen einen Eingangsordner (`ordner`, sonst `[eingang] ordner` aus
config.lokal.toml) mit gespeicherten Vorträgen, Video oder Ton. Titel und Vortragende kommen aus dem
Dateinamen nach dem Muster „Person - Titel“, ein vorangestelltes Datum „JJJJ-MM-TT “ gilt als Datum,
sonst das Änderungsdatum der Datei. Versteckte Dateien, etwa halbe Downloads der Nextcloud, bleiben
liegen. Beim Laden zieht ffmpeg die Tonspur als Opus heraus, danach wird die Datei im Eingang gelöscht.
"""

import argparse
import json
import re
import subprocess
import time
from pathlib import Path

import feedparser
import requests

from einstellungen import lade_konfiguration

PROJEKT = Path(__file__).resolve().parent
KENNUNG_PROGRAMM = "lesesaal/0.1"
ZEITGRENZEN = (10, 60)      # Sekunden je Adresse für den Verbindungsaufbau, dann für jede Antwort
MINDESTTEMPO = 30_000       # Byte je Sekunde; darunter bricht ein Download ab (64 kBit/s sind 8.000)
TEMPO_SEKUNDEN = 60         # so lange wird das Tempo jeweils gemessen
VIDEO_HOECHSTENS = 1800     # Sekunden für einen Download mit yt-dlp


def finde_quelle(konfiguration, kennung):
    for quelle in konfiguration["quelle"]:
        if quelle["kennung"] == kennung:
            return quelle
    bekannte = ", ".join(q["kennung"] for q in konfiguration["quelle"])
    raise SystemExit(f"Quelle '{kennung}' fehlt in config.toml. Bekannt: {bekannte}")


class NochNichtFertig(Exception):
    """Das Video läuft gerade live oder ist angekündigt. Später erneut versuchen."""


class NetzLangsam(Exception):
    """Der Download kommt kaum voran, etwa weil ein Mobilfunktarif gedrosselt ist. Später erneut versuchen."""


class Uebersprungen(Exception):
    """Das Video passt nach den Regeln der Quelle nicht und wird dauerhaft übersprungen."""


def feed_adresse(quelle):
    if quelle.get("typ") == "youtube":
        return f"https://www.youtube.com/feeds/videos.xml?channel_id={quelle['kanal_id']}"
    return quelle["feed"]


def lies_feed(quelle):
    if quelle.get("typ") == "vortraege":
        return lies_vortraege(quelle)
    if quelle.get("typ") == "youtube":
        return lies_youtube(quelle)
    if quelle.get("typ") == "tiktok":
        return lies_tiktok(quelle)
    if quelle.get("typ") == "ordner":
        return lies_ordner(quelle)
    feed = feedparser.parse(quelle["feed"], agent=KENNUNG_PROGRAMM)
    if not feed.entries:
        raise SystemExit(f"Feed leer oder nicht lesbar: {quelle['feed']}")
    folgen = []
    for eintrag in feed.entries:
        audio = next((l for l in eintrag.get("links", []) if l.get("rel") == "enclosure"), None)
        if audio is None:
            continue
        datum = eintrag.get("published_parsed")
        folgen.append({
            "titel": eintrag.get("title", "ohne Titel"),
            "datum": time.strftime("%Y-%m-%d", datum) if datum else "",
            "dauer": eintrag.get("itunes_duration", ""),
            "bytes": int(audio.get("length") or 0),
            "url": audio["href"],
            "seite": eintrag.get("link", ""),
        })
    return folgen


VORTRAG_ZIELE = ("lesesaal", "beides")  # „zettelkasten“ ist vorläufig zurückgestellt
SPRACHCODES = {"deu": "de", "eng": "en"}


def lies_vortraege(quelle):
    """Vorträge aus dem Bestand von vortraege.py: alle mit einer Relevanz ab `auswerten_ab` der Quelle,
    außer denen mit der Entscheidung „nein“, dazu alle mit der Entscheidung lesesaal oder beides.

    Die Entscheidungen stammen aus der früheren Fundliste. Der Zettelkasten-Vault als Ziel ist
    vorläufig zurückgestellt: „beides“ zählt wie Lesesaal, „zettelkasten“ bleibt liegen. Die
    Aufzeichnung sucht erst lade() über die API des Vortrags. Konferenz und Vortragende gehen über
    schreibe_meta() in die Metadaten der Folge."""
    bestand = json.loads(Path(quelle["bestand"]).read_text(encoding="utf-8"))
    ab = quelle.get("auswerten_ab")
    folgen = []
    for guid, v in bestand.items():
        entscheidung = v.get("entscheidung")
        automatisch = ab is not None and not entscheidung and int(v.get("relevanz") or 0) >= int(ab)
        if not v.get("api") or not (entscheidung in VORTRAG_ZIELE or automatisch):
            continue
        folgen.append({
            "titel": v["titel"],
            "datum": v.get("datum", ""),
            "dauer": str(int(v.get("minuten") or 0) * 60),
            "bytes": 0,
            "url": "",
            "seite": v.get("link", ""),
            "api": v["api"],
            "guid": guid,
            "sprache": SPRACHCODES.get(v.get("sprache", ""), ""),
            "originalsprache": v.get("sprache", ""),
            "quelle_name": v.get("konferenz", ""),
            "personen": v.get("personen", []),
            "ziel": entscheidung or "lesesaal",
            "einheit": "Vortrag",
            "relevanz": int(v.get("relevanz") or 0),
        })
    return folgen


def aufzeichnung(folge):
    """Adresse der Aufzeichnung eines Vortrags bei media.ccc.de: MP3 in der Originalsprache,
    sonst Opus, sonst das kleinste MP4."""
    antwort = requests.get(folge["api"], timeout=ZEITGRENZEN, headers={"User-Agent": KENNUNG_PROGRAMM})
    antwort.raise_for_status()
    aufnahmen = antwort.json().get("recordings", [])
    for art in ("audio/mpeg", "audio/opus", "video/mp4"):
        passend = [r for r in aufnahmen if (r.get("mime_type") or "").startswith(art) and r.get("recording_url")]
        if passend:
            gleiche_sprache = [r for r in passend if r.get("language") == folge.get("originalsprache")]
            return min(gleiche_sprache or passend, key=lambda r: r.get("size") or 0)["recording_url"]
    raise RuntimeError("keine Aufzeichnung mit Ton bei media.ccc.de")


def lies_youtube(quelle):
    adresse = feed_adresse(quelle)
    feed = feedparser.parse(adresse, agent=KENNUNG_PROGRAMM)
    if not feed.entries:
        raise SystemExit(f"Feed leer oder nicht lesbar: {adresse}")
    folgen = []
    for eintrag in feed.entries:
        seite = eintrag.get("link", "")
        if "/shorts/" in seite:
            continue
        datum = eintrag.get("published_parsed")
        folgen.append({
            "titel": eintrag.get("title", "ohne Titel"),
            "datum": time.strftime("%Y-%m-%d", datum) if datum else "",
            "dauer": "",
            "bytes": 0,
            "url": "",
            "seite": seite,
            "video": True,
            "endung": ".m4a",
        })
    return folgen


def lies_youtube_alle(quelle, cache_pfad, hoechstens=None):
    """Listet die Videos eines Kanals über yt-dlp, auch ältere als die 15 des RSS-Feeds.

    Das genaue Datum kennt die flache Liste nicht. Es wird je Video einmal abgefragt und in
    cache_pfad gespeichert, damit spätere Läufe nur noch neue Videos nachschlagen.
    """
    adresse = f"https://www.youtube.com/channel/{quelle['kanal_id']}/videos"
    befehl = ["yt-dlp", "--quiet", "--no-warnings", "--flat-playlist",
              "--print", "%(id)s\t%(duration)s\t%(title)s", adresse]
    if hoechstens:
        befehl[4:4] = ["--playlist-items", f"1:{hoechstens}"]
    ergebnis = subprocess.run(befehl, capture_output=True, text=True, timeout=600)
    liste = []
    for zeile in ergebnis.stdout.splitlines():
        teile = zeile.split("\t", 2)
        if len(teile) == 3 and teile[0]:
            liste.append(teile)
    if not liste:
        fehler = (ergebnis.stderr or "keine Videos gefunden").strip()[-300:]
        raise SystemExit(f"YouTube-Liste {quelle['kennung']}: {fehler}")

    cache = json.loads(cache_pfad.read_text(encoding="utf-8")) if cache_pfad.exists() else {}
    fehlen = [i for i, _, _ in liste if i not in cache]
    for start in range(0, len(fehlen), 40):
        stapel = fehlen[start:start + 40]
        antwort = subprocess.run(
            ["yt-dlp", "--quiet", "--no-warnings", "--ignore-errors", "--skip-download",
             "--print", "%(id)s\t%(upload_date)s",
             *[f"https://www.youtube.com/watch?v={i}" for i in stapel]],
            capture_output=True, text=True, timeout=1800,
        )
        for zeile in antwort.stdout.splitlines():
            vid, _, tag = zeile.partition("\t")
            if len(tag) == 8 and tag.isdigit():
                cache[vid] = f"{tag[:4]}-{tag[4:6]}-{tag[6:]}"
        cache_pfad.parent.mkdir(parents=True, exist_ok=True)
        cache_pfad.write_text(json.dumps(cache, indent=1), encoding="utf-8")

    folgen = []
    for vid, dauer, titel in liste:
        if vid not in cache:
            continue
        folgen.append({
            "titel": titel or "ohne Titel",
            "datum": cache[vid],
            "dauer": dauer if dauer not in ("NA", "None") else "",
            "bytes": 0,
            "url": "",
            "seite": f"https://www.youtube.com/watch?v={vid}",
            "video": True,
            "endung": ".m4a",
        })
    return folgen


def lies_tiktok(quelle, anzahl=30):
    adresse = f"https://www.tiktok.com/@{quelle['konto']}"
    ergebnis = subprocess.run(
        ["yt-dlp", "--quiet", "--no-warnings", "--flat-playlist", "--playlist-items", f"1:{anzahl}",
         "--print", "%(timestamp)s\t%(duration)s\t%(webpage_url)s\t%(title)s", adresse],
        capture_output=True, text=True, timeout=300,
    )
    folgen = []
    for zeile in ergebnis.stdout.splitlines():
        teile = zeile.split("\t", 3)
        if len(teile) < 4 or not teile[0].isdigit():
            continue
        stempel, dauer, seite, titel = teile
        folgen.append({
            "titel": " ".join(titel.split())[:150] or "ohne Titel",
            "datum": time.strftime("%Y-%m-%d", time.gmtime(int(stempel))),
            "dauer": dauer if dauer != "NA" else "",
            "bytes": 0,
            "url": "",
            "seite": seite,
            "video": True,
            "endung": ".mp4",
        })
    if not folgen:
        fehler = (ergebnis.stderr or "keine Videos gefunden").strip()[-300:]
        raise SystemExit(f"TikTok {quelle['konto']}: {fehler}")
    return folgen


MEDIEN_ENDUNGEN = {".mp4", ".mkv", ".webm", ".mov", ".m4v", ".avi",
                   ".mp3", ".m4a", ".aac", ".opus", ".ogg", ".oga", ".wav", ".flac"}
DATUM_VORN = re.compile(r"^(\d{4}-\d{2}-\d{2})[ _]+")


def lies_ordner(quelle):
    """Gespeicherte Vorträge aus dem Eingangsordner der Quelle. Ohne eingestellten Ordner gibt es nichts."""
    if not quelle.get("ordner"):
        return []
    ordner = Path(quelle["ordner"]).expanduser()
    if not ordner.is_dir():
        raise SystemExit(f"Eingangsordner fehlt: {ordner}")
    folgen = []
    for pfad in sorted(ordner.iterdir()):
        if pfad.name.startswith(".") or not pfad.is_file() or pfad.suffix.lower() not in MEDIEN_ENDUNGEN:
            continue
        name = pfad.stem.strip()
        treffer = DATUM_VORN.match(name)
        if treffer:
            datum, name = treffer.group(1), name[treffer.end():].strip()
        else:
            datum = time.strftime("%Y-%m-%d", time.localtime(pfad.stat().st_mtime))
        person, trenner, titel = name.partition(" - ")
        if not trenner or not titel.strip():
            person, titel = "", name
        folgen.append({
            "titel": titel.strip(),
            "datum": datum,
            "dauer": "",
            "bytes": pfad.stat().st_size,
            "url": "",
            "seite": "",
            "pfad": str(pfad),
            "endung": ".opus",
            "personen": [person.strip()] if person.strip() else [],
            "quelle_name": person.strip(),  # „… von Paige Saunders“, ohne Person der Name der Quelle
            "einheit": "Vortrag",
        })
    return folgen


def dateiname(folge):
    titel = folge["titel"].lower()
    for alt, neu in {"ä": "ae", "ö": "oe", "ü": "ue", "ß": "ss"}.items():
        titel = titel.replace(alt, neu)
    kurz = re.sub(r"[^a-z0-9]+", "-", titel).strip("-")[:60]
    endung = folge.get("endung") or Path(folge["url"].split("?")[0]).suffix or ".mp3"
    return f"{folge['datum']}_{kurz}{endung}"


SPIEGEL_VERSUCHE = 4


def lade_datei(folge, ziel):
    """Tonspur einer Datei aus dem Eingang als Opus speichern, danach die Datei im Eingang löschen."""
    quelle = Path(folge["pfad"])
    if not quelle.exists():
        raise RuntimeError(f"nicht mehr im Eingang: {quelle.name}")
    ziel.parent.mkdir(parents=True, exist_ok=True)
    teil = ziel.with_suffix(ziel.suffix + ".teil")
    ergebnis = subprocess.run(
        ["ffmpeg", "-nostdin", "-v", "error", "-y", "-i", str(quelle), "-map", "0:a:0", "-vn",
         "-ac", "1", "-c:a", "libopus", "-b:a", "48k", "-f", "ogg", str(teil)],
        capture_output=True, text=True, timeout=1800,
    )
    if ergebnis.returncode != 0 or not teil.exists() or teil.stat().st_size == 0:
        teil.unlink(missing_ok=True)
        raise RuntimeError(f"ffmpeg: {(ergebnis.stderr or 'keine Tonspur').strip()[-300:]}")
    teil.rename(ziel)
    quelle.unlink()


def lade(folge, ziel, quelle=None):
    if folge.get("pfad"):
        return lade_datei(folge, ziel)
    if folge.get("api"):
        folge = dict(folge, url=aufzeichnung(folge))
    if folge.get("video"):
        return lade_video(folge, ziel, quelle or {})
    ziel.parent.mkdir(parents=True, exist_ok=True)
    teil = ziel.with_suffix(ziel.suffix + ".teil")
    kopf = {"User-Agent": KENNUNG_PROGRAMM}
    # cdn.media.ccc.de leitet jede Anfrage an einen der Spiegelserver weiter. Ist der gerade
    # gewählte nicht erreichbar, wählt eine neue Anfrage meist einen anderen.
    versuche = SPIEGEL_VERSUCHE if "://cdn.media.ccc.de/" in folge["url"] else 1
    for versuch in range(1, versuche + 1):
        try:
            with requests.get(folge["url"], stream=True, timeout=ZEITGRENZEN, headers=kopf) as antwort:
                antwort.raise_for_status()
                seit, menge = time.monotonic(), 0
                with open(teil, "wb") as datei:
                    for stueck in antwort.iter_content(chunk_size=1 << 17):
                        datei.write(stueck)
                        menge += len(stueck)
                        dauer = time.monotonic() - seit
                        if dauer >= TEMPO_SEKUNDEN:
                            if menge / dauer < MINDESTTEMPO:
                                raise NetzLangsam(f"nur {menge / dauer / 1000:.0f} kB/s")
                            seit, menge = time.monotonic(), 0
            break
        except (requests.ConnectionError, requests.Timeout, requests.exceptions.ChunkedEncodingError) as fehler:
            if versuch == versuche:
                raise
            spiegel = getattr(getattr(fehler, "request", None), "url", "") or ""
            print(f"  Spiegelserver {spiegel.split('/')[2] if '://' in spiegel else '?'} nicht erreichbar, "
                  f"neue Anfrage über cdn.media.ccc.de ({versuch + 1}. von {versuche})", flush=True)
            time.sleep(5)
    teil.rename(ziel)


def pruefe_video(folge, quelle):
    """Fragt bei YouTube Status und Dauer ab, ohne zu laden. Wirft NochNichtFertig oder Uebersprungen."""
    ergebnis = subprocess.run(
        ["yt-dlp", "--quiet", "--no-warnings", "--no-playlist", "--skip-download",
         "--print", "%(live_status)s|%(duration)s", folge["seite"]],
        capture_output=True, text=True, timeout=120,
    )
    if ergebnis.returncode != 0:
        fehler = (ergebnis.stderr or ergebnis.stdout).strip()
        if "live event" in fehler.lower() or "premiere" in fehler.lower():
            raise NochNichtFertig("noch nicht erschienen")
        raise RuntimeError(f"yt-dlp: {fehler[-300:]}")
    status, _, dauer = ergebnis.stdout.strip().splitlines()[-1].partition("|")
    if status in ("is_live", "is_upcoming", "post_live"):
        raise NochNichtFertig(f"Status {status}")
    if status == "was_live" and quelle.get("ohne_livestreams"):
        raise Uebersprungen("aufgezeichneter Livestream")
    grenze = quelle.get("hoechstdauer_minuten")
    if grenze and dauer.replace(".", "", 1).isdigit() and float(dauer) > grenze * 60:
        raise Uebersprungen(f"{float(dauer) / 60:.0f} Minuten, länger als {grenze}")


def lade_video(folge, ziel, quelle):
    """Lädt nur die Tonspur eines Videos mit yt-dlp, nach der Prüfung."""
    pruefe_video(folge, quelle)
    ziel.parent.mkdir(parents=True, exist_ok=True)
    teil = ziel.with_suffix(ziel.suffix + ".teil")
    ergebnis = subprocess.run(
        ["yt-dlp", "--quiet", "--no-warnings", "--no-playlist", "--match-filter", "!is_live",
         "-f", "bestaudio[ext=m4a]/bestaudio/best",
         "--force-overwrites", "-o", str(teil), folge["seite"]],
        capture_output=True, text=True, timeout=VIDEO_HOECHSTENS,
    )
    if ergebnis.returncode != 0 or not teil.exists():
        raise RuntimeError(f"yt-dlp: {(ergebnis.stderr or ergebnis.stdout).strip()[-300:]}")
    teil.rename(ziel)


def schreibe_meta(folge, quelle, ziel):
    meta = dict(folge)
    meta.update({
        "quelle": quelle["kennung"],
        "quelle_name": folge.get("quelle_name") or quelle["name"],
        "zweck": quelle["zweck"],
        "sprache": folge.get("sprache") or quelle.get("sprache", ""),
    })
    pfad = ziel.with_name(ziel.stem + ".meta.json")
    pfad.write_text(json.dumps(meta, ensure_ascii=False, indent=1), encoding="utf-8")
    return pfad


def main():
    parser = argparse.ArgumentParser(description="Feed abfragen und Folgen laden")
    parser.add_argument("quelle", help="Kennung der Quelle aus config.toml")
    parser.add_argument("--anzahl", type=int, default=10, help="wie viele Folgen anzeigen")
    parser.add_argument("--laden", type=int, metavar="NR", help="Folge mit dieser Nummer laden")
    args = parser.parse_args()

    konfiguration = lade_konfiguration()
    quelle = finde_quelle(konfiguration, args.quelle)
    folgen = lies_feed(quelle)

    if args.laden is None:
        for nr, folge in enumerate(folgen[: args.anzahl], start=1):
            mb = folge["bytes"] / 1_000_000
            print(f"{nr:>3}  {folge['datum']}  {folge['dauer']:>8}  {mb:6.1f} MB  {folge['titel']}")
        return

    if not 1 <= args.laden <= len(folgen):
        raise SystemExit(f"Nummer {args.laden} gibt es nicht, der Feed hat {len(folgen)} Folgen.")
    folge = folgen[args.laden - 1]
    ziel = Path(konfiguration["pfade"]["daten"]) / "audio" / quelle["kennung"] / dateiname(folge)
    if ziel.exists():
        print(f"Schon vorhanden: {ziel}")
    else:
        print(f"Lade {folge['titel']} ...")
        try:
            lade(folge, ziel, quelle)
        except (NochNichtFertig, Uebersprungen) as grund:
            raise SystemExit(f"Nicht geladen: {grund}") from None
        print(f"Gespeichert: {ziel} ({ziel.stat().st_size / 1_000_000:.1f} MB)")
    print(f"Angaben: {schreibe_meta(folge, quelle, ziel)}")


if __name__ == "__main__":
    main()
