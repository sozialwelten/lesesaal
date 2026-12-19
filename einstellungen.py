"""Einstellungen des Lesesaals laden: config.toml aus dem Repository, darüber die optionale config.lokal.toml.

In config.lokal.toml stehen Einstellungen, die nicht ins Repository gehören, etwa Pfade zu persönlichen
Ordnern. Die Datei steht in der .gitignore. Abschnitte der lokalen Datei ergänzen die der config.toml,
gleiche Schlüssel überschreiben sie. Unterabschnitte wie [finanzpresse] werden ebenso zusammengeführt,
Listen wie [[quelle]] ersetzt die lokale Datei vollständig, wenn sie sie enthält.

Eine Quelle mit typ = "ordner" ohne eigenen Schlüssel `ordner` bekommt den Pfad aus `[eingang] ordner`,
damit der persönliche Pfad in config.lokal.toml stehen kann.
"""

import tomllib
from pathlib import Path

PROJEKT = Path(__file__).resolve().parent


def zusammenfuehren(basis, lokal):
    for schluessel, wert in lokal.items():
        if isinstance(wert, dict) and isinstance(basis.get(schluessel), dict):
            zusammenfuehren(basis[schluessel], wert)
        else:
            basis[schluessel] = wert
    return basis


def lade_konfiguration(projekt=PROJEKT):
    with open(projekt / "config.toml", "rb") as datei:
        konfiguration = tomllib.load(datei)
    lokal = projekt / "config.lokal.toml"
    if lokal.exists():
        with open(lokal, "rb") as datei:
            zusammenfuehren(konfiguration, tomllib.load(datei))
    eingang = konfiguration.get("eingang", {}).get("ordner", "")
    for quelle in konfiguration.get("quelle", []):
        if quelle.get("typ") == "ordner" and not quelle.get("ordner"):
            quelle["ordner"] = eingang
    return konfiguration
