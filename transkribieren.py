"""Eine Audiodatei mit faster-whisper transkribieren.

Aufruf:
  .venv/bin/python transkribieren.py DATEI          Sprache aus der Quelle in config.toml
  .venv/bin/python transkribieren.py DATEI --neu    vorhandenes Transkript überschreiben

Ergebnis unter DATEN/transkripte/<quelle>/:
  <name>.json  alle Abschnitte mit Start, Ende und Text
  <name>.txt   Text mit Zeitmarken zum Lesen

Das Audio dekodiert ffmpeg aus dem System, nicht PyAV.

Mit --stoppdatei prüft das Skript laufend, ob das Stoppsignal gesetzt ist. Dann schätzt es
die restliche Dauer. Passt sie in --hoechstens Minuten, macht es fertig, sonst bricht es mit
Exit-Code 3 ab. So nutzt es tagesbetrieb.py.

Steht bei der Quelle `transkription = "noscribe"`, transkribiert noScribe ohne Oberfläche aus seiner
eigenen Installation ([noscribe] ordner, mit venv). Seine WebVTT-Ausgabe wird in dasselbe Format
umgewandelt, mit dem Sprecher je Abschnitt, wenn die Sprechererkennung einen erkannt hat. Den
Fortschritt liest das Skript aus dem Protokoll von noScribe (~/.config/noScribe/log). Die Sprache
kommt aus den Metadaten der Folge, sonst aus der Quelle.
"""

import os
import sys
from pathlib import Path


def sorge_fuer_cuda():
    """Startet das Skript einmal neu, damit CUDA-Bibliotheken aus der .venv gefunden werden."""
    os.environ.setdefault("CUDA_DEVICE_ORDER", "PCI_BUS_ID")
    pfade = sorted(str(p) for p in Path(sys.prefix).glob("lib/python3.*/site-packages/nvidia/*/lib"))
    if not pfade:
        return
    bisher = os.environ.get("LD_LIBRARY_PATH", "")
    if all(p in bisher.split(":") for p in pfade):
        return
    os.environ["LD_LIBRARY_PATH"] = ":".join(pfade + ([bisher] if bisher else []))
    os.execv(sys.executable, [sys.executable] + sys.argv)


sorge_fuer_cuda()

import argparse  # noqa: E402
import html  # noqa: E402
import json  # noqa: E402
import re  # noqa: E402
import signal  # noqa: E402
import tempfile  # noqa: E402
import subprocess  # noqa: E402
import time  # noqa: E402
import tomllib  # noqa: E402

import numpy as np  # noqa: E402
from faster_whisper import WhisperModel  # noqa: E402

PROJEKT = Path(__file__).resolve().parent
ABTASTRATE = 16000
ABGEBROCHEN = 3


def zeitmarke(sekunden):
    s = int(sekunden)
    return f"{s // 3600:02d}:{s % 3600 // 60:02d}:{s % 60:02d}"


def lies_audio(pfad):
    """Dekodiert eine Audio- oder Videodatei mit ffmpeg zu Mono, 16 kHz, als Gleitkommawerte."""
    befehl = [
        "ffmpeg", "-nostdin", "-loglevel", "error", "-i", str(pfad),
        "-f", "s16le", "-ac", "1", "-ar", str(ABTASTRATE), "-",
    ]
    roh = subprocess.run(befehl, capture_output=True, check=True).stdout
    return np.frombuffer(roh, np.int16).astype(np.float32) / 32768.0


NOSCRIBE_VORGABEN = {"ordner": "~/opt/noScribe", "modell": "precise", "sprecher": "auto", "fuellwoerter": False}
NOSCRIBE_PROTOKOLLE = Path.home() / ".config" / "noScribe" / "log"
VTT_ZEIT = re.compile(r"^(\d+):(\d\d):(\d\d)\.(\d{3}) --> (\d+):(\d\d):(\d\d)\.(\d{3})")
STIMME = re.compile(r"^<v ([^>]*)>")


def lies_vtt(text):
    """WebVTT von noScribe zu Abschnitten mit Start, Ende, Text und gegebenenfalls Sprecher."""
    abschnitte, aktuell = [], None
    for zeile in text.splitlines():
        zeit = VTT_ZEIT.match(zeile.strip())
        if zeit:
            w = [int(x) for x in zeit.groups()]
            aktuell = {"start": round(w[0] * 3600 + w[1] * 60 + w[2] + w[3] / 1000, 2),
                       "ende": round(w[4] * 3600 + w[5] * 60 + w[6] + w[7] / 1000, 2), "text": ""}
            abschnitte.append(aktuell)
            continue
        if aktuell is None:
            continue
        if not zeile.strip():
            aktuell = None
            continue
        stimme = STIMME.match(zeile)
        if stimme:
            aktuell["sprecher"] = stimme.group(1)
            zeile = zeile[stimme.end():]
        zeile = html.unescape(zeile.replace("</v>", "")).strip()
        aktuell["text"] = f"{aktuell['text']} {zeile}".strip()
    return [a for a in abschnitte if a["text"]]


def audio_dauer(pfad):
    try:
        ausgabe = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0",
                                  str(pfad)], capture_output=True, text=True, timeout=60, check=True).stdout
        return float(ausgabe.strip())
    except (OSError, subprocess.SubprocessError, ValueError):
        return None


def noscribe_stelle(seit):
    """Letzte Stelle „start=hh:mm:ss“ im jüngsten noScribe-Protokoll, das seit dem Start geschrieben wurde."""
    try:
        protokolle = [p for p in NOSCRIBE_PROTOKOLLE.glob("*.log") if p.stat().st_mtime >= seit]
        if not protokolle:
            return None
        text = max(protokolle, key=lambda p: p.stat().st_mtime).read_text(encoding="utf-8", errors="replace")
    except OSError:
        return None
    treffer = re.findall(r"start=(\d+):(\d\d):(\d\d)", text)
    if not treffer:
        return None
    h, m, s = (int(x) for x in treffer[-1])
    return h * 3600 + m * 60 + s


def nachkommen(pid):
    kinder = []
    for aufgabe in Path(f"/proc/{pid}/task").glob("*"):
        try:
            kinder += [int(k) for k in (aufgabe / "children").read_text().split()]
        except OSError:
            pass
    return [n for k in kinder for n in [k, *nachkommen(k)]]


def beenden(prozess):
    """noScribe samt seinen Arbeitsprozessen beenden, erst freundlich, dann hart."""
    for sig in (signal.SIGTERM, signal.SIGKILL):
        for pid in [prozess.pid, *nachkommen(prozess.pid)]:
            try:
                os.kill(pid, sig)
            except ProcessLookupError:
                pass
        try:
            prozess.wait(timeout=15)
            return
        except subprocess.TimeoutExpired:
            continue


def mit_noscribe(konfiguration, args, audio_pfad, kennung, sprache, ziel, ziel_json, ziel_txt):
    ns = {**NOSCRIBE_VORGABEN, **konfiguration.get("noscribe", {})}
    ordner = Path(ns["ordner"]).expanduser()
    python = ordner / "venv" / "bin" / "python"
    if not python.exists():
        print(f"noScribe nicht gefunden: {python}")
        return 1
    ziel.mkdir(parents=True, exist_ok=True)
    vtt = ziel / f"{audio_pfad.stem}.noscribe.vtt"
    vtt.unlink(missing_ok=True)
    befehl = [str(python), "-m", "noScribe", str(audio_pfad), str(vtt), "--no-gui",
              "--language", sprache or "auto", "--model", ns["modell"], "--speaker-detection", str(ns["sprecher"]),
              "--no-overlapping", "--no-timestamps", "--pause", "none",
              "--disfluencies" if ns["fuellwoerter"] else "--no-disfluencies"]
    # Die CUDA-Bibliotheken dieser .venv (sorge_fuer_cuda) gehören nicht in die Umgebung von noScribe
    eigene = str(Path(sys.prefix))
    umgebung = {k: v for k, v in os.environ.items() if k not in ("VIRTUAL_ENV", "PYTHONHOME")}
    umgebung["LD_LIBRARY_PATH"] = ":".join(p for p in umgebung.get("LD_LIBRARY_PATH", "").split(":")
                                           if p and not p.startswith(eigene))
    umgebung["PYTHONPATH"] = str(ordner)
    dauer = audio_dauer(audio_pfad)
    print(f"noScribe: Modell {ns['modell']}, Sprache {sprache or 'auto'}, Sprechererkennung {ns['sprecher']}, "
          f"Dauer {zeitmarke(dauer) if dauer else 'unbekannt'}", flush=True)
    beginn, seit = time.monotonic(), time.time()
    with tempfile.TemporaryFile() as ausgabe:
        prozess = subprocess.Popen(befehl, cwd=ordner, env=umgebung, stdout=ausgabe, stderr=subprocess.STDOUT)
        naechste_meldung, fertig_machen = 300, False
        while prozess.poll() is None:
            time.sleep(10)
            stelle = noscribe_stelle(seit)
            if stelle and dauer and stelle >= naechste_meldung:
                print(f"  {zeitmarke(stelle)} von {zeitmarke(dauer)}", flush=True)
                naechste_meldung = (stelle // 300 + 1) * 300
            if args.stoppdatei and not fertig_machen and args.stoppdatei.exists():
                verstrichen = time.monotonic() - beginn
                rest = verstrichen * (dauer - stelle) / stelle if stelle and dauer else None
                if rest is None or rest > args.hoechstens * 60:
                    schaetzung = f"noch etwa {rest / 60:.0f} Minuten" if rest is not None else "Rest unbekannt"
                    print(f"Stoppsignal: {schaetzung}, Transkription wird abgebrochen.", flush=True)
                    beenden(prozess)
                    vtt.unlink(missing_ok=True)
                    return ABGEBROCHEN
                print(f"Stoppsignal: noch etwa {rest / 60:.0f} Minuten, Transkription wird fertig gemacht.", flush=True)
                fertig_machen = True
        laufzeit = time.monotonic() - beginn
        if prozess.returncode != 0 or not vtt.exists():
            ausgabe.seek(0)
            ende = ausgabe.read().decode(errors="replace").strip().splitlines()[-5:]
            print(f"noScribe mit Exit-Code {prozess.returncode}: {' | '.join(ende)[-500:]}")
            vtt.unlink(missing_ok=True)
            return 1
    abschnitte = lies_vtt(vtt.read_text(encoding="utf-8"))
    if not abschnitte:
        print("noScribe hat keinen Text geliefert.")
        return 1
    dauer = dauer or abschnitte[-1]["ende"]
    ergebnis = {
        "audio": str(audio_pfad),
        "quelle": kennung,
        "sprache": sprache or "auto",
        "modell": f"noScribe {ns['modell']}",
        "dauer": round(dauer, 1),
        "laufzeit": round(laufzeit, 1),
        "abschnitte": abschnitte,
    }
    ziel_json.write_text(json.dumps(ergebnis, ensure_ascii=False, indent=1), encoding="utf-8")
    with open(ziel_txt, "w", encoding="utf-8") as text:
        for a in abschnitte:
            wer = f"{a['sprecher']}: " if a.get("sprecher") else ""
            text.write(f"[{zeitmarke(a['start'])}] {wer}{a['text']}\n")
    vtt.unlink(missing_ok=True)
    woerter = sum(len(a["text"].split()) for a in abschnitte)
    sprecher = len({a["sprecher"] for a in abschnitte if a.get("sprecher")})
    print(f"Fertig in {zeitmarke(laufzeit)}, {dauer / laufzeit:.1f}-fache Echtzeit, {woerter} Wörter, "
          f"{len(abschnitte)} Abschnitte, {sprecher} Sprecher")
    print(f"Gespeichert: {ziel_txt}")
    return 0


def main():
    parser = argparse.ArgumentParser(description="Audiodatei transkribieren")
    parser.add_argument("datei", type=Path, help="Audiodatei unter DATEN/audio/<quelle>/")
    parser.add_argument("--sprache", help="Sprache erzwingen, etwa de oder en")
    parser.add_argument("--neu", action="store_true", help="vorhandenes Transkript überschreiben")
    parser.add_argument("--stoppdatei", type=Path, help="bei gesetztem Stoppsignal fertig machen oder abbrechen")
    parser.add_argument("--hoechstens", type=float, default=10, help="Minuten, die nach dem Stoppsignal noch erlaubt sind")
    args = parser.parse_args()

    with open(PROJEKT / "config.toml", "rb") as datei:
        konfiguration = tomllib.load(datei)

    audio_pfad = args.datei.resolve()
    if not audio_pfad.exists():
        raise SystemExit(f"Datei nicht gefunden: {audio_pfad}")
    kennung = audio_pfad.parent.name
    quelle = next((q for q in konfiguration["quelle"] if q["kennung"] == kennung), {})
    meta_pfad = audio_pfad.with_name(audio_pfad.stem + ".meta.json")
    meta = json.loads(meta_pfad.read_text(encoding="utf-8")) if meta_pfad.exists() else {}
    sprache = args.sprache or meta.get("sprache") or quelle.get("sprache") or None

    ziel = Path(konfiguration["pfade"]["daten"]) / "transkripte" / kennung
    ziel_json = ziel / f"{audio_pfad.stem}.json"
    ziel_txt = ziel / f"{audio_pfad.stem}.txt"
    if ziel_json.exists() and not args.neu:
        print(f"Schon vorhanden: {ziel_json}")
        return
    if quelle.get("transkription") == "noscribe":
        sys.exit(mit_noscribe(konfiguration, args, audio_pfad, kennung, sprache, ziel, ziel_json, ziel_txt))

    beginn = time.monotonic()
    print("Dekodiere Audio ...")
    audio = lies_audio(audio_pfad)
    dauer = len(audio) / ABTASTRATE

    whisper = konfiguration["whisper"]
    print(f"Lade Modell auf Karte {whisper['karte']} ...")
    modell = WhisperModel(
        konfiguration["pfade"]["whisper_modell"],
        device="cuda",
        device_index=whisper["karte"],
        compute_type=whisper["rechenart"],
    )
    abschnitte_roh, info = modell.transcribe(audio, language=sprache, vad_filter=True, beam_size=5)
    print(f"Sprache {info.language}, Dauer {zeitmarke(dauer)}")

    abschnitte = []
    naechste_meldung = 0
    fertig_machen = False
    for abschnitt in abschnitte_roh:
        abschnitte.append({
            "start": round(abschnitt.start, 2),
            "ende": round(abschnitt.end, 2),
            "text": abschnitt.text.strip(),
        })
        if abschnitt.end >= naechste_meldung:
            print(f"  {zeitmarke(abschnitt.end)} von {zeitmarke(dauer)}", flush=True)
            naechste_meldung += 300
        if args.stoppdatei and not fertig_machen and args.stoppdatei.exists() and abschnitt.end > 0:
            verstrichen = time.monotonic() - beginn
            rest = verstrichen * (dauer - abschnitt.end) / abschnitt.end
            if rest > args.hoechstens * 60:
                print(f"Stoppsignal: noch etwa {rest / 60:.0f} Minuten, Transkription wird abgebrochen.", flush=True)
                sys.exit(ABGEBROCHEN)
            print(f"Stoppsignal: noch etwa {rest / 60:.0f} Minuten, Transkription wird fertig gemacht.", flush=True)
            fertig_machen = True
    laufzeit = time.monotonic() - beginn

    ziel.mkdir(parents=True, exist_ok=True)
    ergebnis = {
        "audio": str(audio_pfad),
        "quelle": kennung,
        "sprache": info.language,
        "modell": konfiguration["pfade"]["whisper_modell"],
        "dauer": round(dauer, 1),
        "laufzeit": round(laufzeit, 1),
        "abschnitte": abschnitte,
    }
    ziel_json.write_text(json.dumps(ergebnis, ensure_ascii=False, indent=1), encoding="utf-8")
    with open(ziel_txt, "w", encoding="utf-8") as text:
        for a in abschnitte:
            text.write(f"[{zeitmarke(a['start'])}] {a['text']}\n")

    woerter = sum(len(a["text"].split()) for a in abschnitte)
    print(f"Fertig in {zeitmarke(laufzeit)}, {dauer / laufzeit:.1f}-fache Echtzeit, {woerter} Wörter")
    print(f"Gespeichert: {ziel_txt}")


if __name__ == "__main__":
    main()
