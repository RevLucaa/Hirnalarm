#!/usr/bin/env python3
"""Veröffentlicht vom Kommentar-Agenten freigegebene Antworten auf YouTube-Kommentare (eigene Kanäle).

Läuft in der GitHub Action „Kommentare beantworten“ (kommentare-antworten.yml).
Zugang: YT_TOKEN = Token des Kanals (GitHub-Secret YT_TOKEN_<KANAL>), mit Berechtigung youtube.force-ssl.
Eingabe: ANTWORTEN = JSON-Liste [{"comment_id": "...", "text": "..."}] (max. 25 pro Lauf).

Sicherheit: prüft die Kanal-ID, antwortet nie zweimal auf denselben Kommentar (prüft vorhandene Antworten des Kanals),
max. 500 Zeichen pro Antwort, keine Links.
"""
from __future__ import annotations

import argparse
import datetime as dt
import json
import os
import re
import sys

SCOPES = ["https://www.googleapis.com/auth/youtube.force-ssl"]
KANAL_IDS = {
    "hirnalarm": "UCmLDHEd4GKLvHuW58FarfCQ",
    "klartech": "UCQiba-OwgVh3-WhBSZLNWKQ",
    "gruselgeschichten": "UCe8czUmLaiCYtg-YAw7Z3pw",
}


def fehler(msg: str) -> None:
    print(f"FEHLER: {msg}", file=sys.stderr)
    sys.exit(1)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--kanal", required=True, choices=sorted(KANAL_IDS))
    ap.add_argument("--ergebnis", default="ergebnis.json")
    a = ap.parse_args()

    try:
        antworten = json.loads(os.environ.get("ANTWORTEN", "[]"))
    except json.JSONDecodeError:
        fehler("ANTWORTEN ist kein gültiges JSON")
    if not isinstance(antworten, list) or not antworten:
        fehler("Keine Antworten übergeben")
    if len(antworten) > 25:
        fehler("Maximal 25 Antworten pro Lauf")

    from google.auth.transport.requests import Request
    from google.oauth2.credentials import Credentials
    from googleapiclient.discovery import build
    from googleapiclient.errors import HttpError

    roh = os.environ.get("YT_TOKEN", "").strip()
    if not roh:
        fehler("YT_TOKEN fehlt – GitHub-Secret YT_TOKEN_<KANAL> anlegen")
    info = json.loads(roh)
    if "https://www.googleapis.com/auth/youtube.force-ssl" not in (info.get("scopes") or []):
        fehler("Der Token hat noch keine Kommentar-Berechtigung (youtube.force-ssl). Auf dem PC neu anmelden "
               "(py scripts\\youtube_upload.py --anmelden <kanal>) und das GitHub-Secret erneuern – siehe YT-Agenten/ANLEITUNG.md")
    creds = Credentials.from_authorized_user_info(info, info.get("scopes"))
    if not creds.valid:
        creds.refresh(Request())
    yt = build("youtube", "v3", credentials=creds, cache_discovery=False)

    eigen = KANAL_IDS[a.kanal]
    mine = yt.channels().list(part="id", mine=True).execute().get("items", [])
    if not mine or mine[0]["id"] != eigen:
        fehler(f"Token gehört nicht zum Kanal {a.kanal} – nichts veröffentlicht")

    ergebnisse = []
    for eintrag in antworten:
        cid = str(eintrag.get("comment_id", "")).strip()
        text = str(eintrag.get("text", "")).strip()
        res = {"comment_id": cid, "text": text}
        if not cid or not text:
            res["status"] = "übersprungen: leer"
        elif len(text) > 500:
            res["status"] = "übersprungen: länger als 500 Zeichen"
        elif re.search(r"https?://|www\.", text, re.I):
            res["status"] = "übersprungen: enthält Link"
        else:
            try:
                vorhanden = yt.comments().list(part="snippet", parentId=cid, maxResults=100).execute().get("items", [])
                if any(c["snippet"].get("authorChannelId", {}).get("value") == eigen for c in vorhanden):
                    res["status"] = "übersprungen: schon beantwortet"
                else:
                    neu = yt.comments().insert(part="snippet",
                                               body={"snippet": {"parentId": cid, "textOriginal": text}}).execute()
                    res["status"] = "veröffentlicht"
                    res["antwort_id"] = neu.get("id")
            except HttpError as exc:
                res["status"] = f"Fehler: {exc.resp.status} {str(exc)[:200]}"
        print(f"{cid}: {res['status']}")
        ergebnisse.append(res)

    with open(a.ergebnis, "w", encoding="utf-8") as fh:
        json.dump({"kanal": a.kanal, "zeit": dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds"),
                   "ergebnisse": ergebnisse}, fh, ensure_ascii=False, indent=2)
    if not any(r["status"] == "veröffentlicht" or r["status"].startswith("übersprungen") for r in ergebnisse):
        sys.exit(1)


if __name__ == "__main__":
    main()
