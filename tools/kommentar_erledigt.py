#!/usr/bin/env python3
"""Merkt Kommentare, die der Kommentar-Agent bewusst NICHT beantwortet (ignoriert oder an Luca gemeldet),
damit sie nicht bei jedem Lauf wieder als „offen“ auftauchen und nicht doppelt gemeldet werden.

Datei: kanaele/<kanal>/erledigt.json auf dem Branch „daten“ (wird von tools/kanal_daten.py beim
Berechnen von offen.json berücksichtigt). Einträge älter als 60 Tage werden automatisch entfernt.

Aufruf (im ausgecheckten Branch „daten“):
  echo '[{"id": "Ugx...", "grund": "ignoriert"}, {"id": "Ugy...", "grund": "gemeldet"}]' \
    | python3 tools/kommentar_erledigt.py --daten <ordner-des-daten-branch> --kanal hirnalarm
grund: "ignoriert" oder "gemeldet".
"""
from __future__ import annotations

import argparse
import json
import os
import sys
from datetime import datetime, timedelta, timezone

KANAELE = ("hirnalarm", "klartech", "gruselgeschichten")
GRUENDE = ("ignoriert", "gemeldet")
AUFBEWAHREN_TAGE = 60


def laden(pfad: str) -> dict:
    if not os.path.exists(pfad):
        return {}
    try:
        with open(pfad, encoding="utf-8") as fh:
            daten = json.load(fh)
    except (OSError, json.JSONDecodeError):
        return {}
    return daten if isinstance(daten, dict) else {}


def aufraeumen(eintraege: dict, jetzt: datetime) -> dict:
    grenze = jetzt - timedelta(days=AUFBEWAHREN_TAGE)
    behalten = {}
    for cid, e in eintraege.items():
        try:
            zeit = datetime.fromisoformat(str(e.get("zeit", "")).replace("Z", "+00:00"))
        except ValueError:
            continue
        if zeit >= grenze:
            behalten[cid] = e
    return behalten


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--daten", required=True, help="Ordner, in dem der Branch „daten“ ausgecheckt ist")
    ap.add_argument("--kanal", required=True, choices=KANAELE)
    a = ap.parse_args()

    try:
        neu = json.load(sys.stdin)
    except json.JSONDecodeError:
        sys.exit("FEHLER: Eingabe ist kein gültiges JSON")
    if not isinstance(neu, list):
        sys.exit("FEHLER: Eingabe muss eine JSON-Liste sein")

    jetzt = datetime.now(timezone.utc)
    pfad = os.path.join(a.daten, "kanaele", a.kanal, "erledigt.json")
    eintraege = aufraeumen(laden(pfad), jetzt)

    gezaehlt = 0
    for e in neu:
        cid = str((e or {}).get("id", "")).strip()
        grund = str((e or {}).get("grund", "")).strip()
        if not cid or grund not in GRUENDE:
            print(f"übersprungen (ungültig): {e}", file=sys.stderr)
            continue
        eintraege[cid] = {"grund": grund, "zeit": jetzt.isoformat(timespec="minutes")}
        gezaehlt += 1

    os.makedirs(os.path.dirname(pfad), exist_ok=True)
    with open(pfad, "w", encoding="utf-8") as fh:
        json.dump(eintraege, fh, ensure_ascii=False, indent=1, sort_keys=True)
    print(f"{a.kanal}: {gezaehlt} eingetragen, {len(eintraege)} insgesamt in erledigt.json")


if __name__ == "__main__":
    main()
