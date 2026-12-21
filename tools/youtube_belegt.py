#!/usr/bin/env python3
"""Zeigt, welche Videos über die Action „YouTube posten“ für einen Tag eingeplant sind (Branch posten-log, kostenlos).

Aufruf: python3 tools/youtube_belegt.py --kanal hirnalarm --datum 2026-12-23
Ausgabe: eine Zeile je Video: Uhrzeit (Berlin), Video-ID, Titel – oder „frei“. Test-Uploads zählen nicht.
"""
import argparse
import datetime as dt
import json
import subprocess
from zoneinfo import ZoneInfo


def git(*args):
    return subprocess.run(["git", *args], check=True, capture_output=True, text=True).stdout


ap = argparse.ArgumentParser()
ap.add_argument("--kanal", required=True)
ap.add_argument("--datum", required=True, help="Tag in Europe/Berlin, JJJJ-MM-TT")
a = ap.parse_args()
git("fetch", "-q", "--depth", "1", "origin", "posten-log")
treffer = []
for datei in git("ls-tree", "-r", "--name-only", "FETCH_HEAD", "youtube/").splitlines():
    if f"_{a.kanal}_" not in datei:
        continue
    e = json.loads(git("show", f"FETCH_HEAD:{datei}"))
    if e.get("test"):
        continue
    zeit = dt.datetime.fromisoformat((e.get("publish_at") or e["zeit"]).replace("Z", "+00:00")).astimezone(ZoneInfo("Europe/Berlin"))
    if zeit.date().isoformat() == a.datum:
        treffer.append(f"{zeit:%H:%M}\t{e['video_id']}\t{e['titel']}" + ("\tACHTUNG: privat ohne Termin" if e.get("privacy_locked") else ""))
print("\n".join(sorted(treffer)) or "frei")
