#!/usr/bin/env python3
"""Lädt ein fertiges Short direkt über die YouTube Data API hoch – Ersatz für den vidIQ-Upload.

Läuft in der GitHub Action „YouTube posten“ (youtube-posten.yml), kann aber auch lokal laufen.

Zugang: Umgebungsvariable YT_TOKEN = Inhalt der Datei youtube_token_<kanal>.json aus dem Ordner
C:\\Users\\Luca\\dev\\YT-Agenten\\config (als GitHub-Secret YT_TOKEN_<KANAL> hinterlegt). Das Skript prüft vor dem
Upload die Kanal-ID und bricht ab, wenn der Token zu einem anderen Kanal gehört.

Aufruf:
  python3 tools/youtube_posten.py --kanal klartech --video pfad.mp4 --titel "…" \
      --beschreibung-datei beschreibung.txt --tags "Klartech,Technik erklärt" --kategorie 28 \
      --publish-at 2026-12-21T13:00:00+01:00 [--ki] [--test] [--ergebnis ergebnis.json]

  --publish-at  geplante Veröffentlichung (ISO 8601 mit Offset). Ohne: sofort öffentlich.
  --test        immer privat, ohne Termin (zum Prüfen der Strecke).
Solange das Google-Projekt die YouTube-Prüfung nicht bestanden hat, sperrt YouTube jeden API-Upload auf
„privat“ – das Skript meldet das im Ergebnis (privacy_locked).
"""
from __future__ import annotations

import argparse
import datetime as dt
import json
import os
import sys
import time

SCOPES = ["https://www.googleapis.com/auth/youtube.upload", "https://www.googleapis.com/auth/youtube.readonly"]
KANAL_IDS = {
    "hirnalarm": "UCmLDHEd4GKLvHuW58FarfCQ",
    "klartech": "UCQiba-OwgVh3-WhBSZLNWKQ",
    "gruselgeschichten": "UCe8czUmLaiCYtg-YAw7Z3pw",
}


def fehler(msg: str, code: int = 1) -> None:
    print(f"FEHLER: {msg}", file=sys.stderr)
    sys.exit(code)


def dienst():
    from google.auth.transport.requests import Request
    from google.oauth2.credentials import Credentials
    from googleapiclient.discovery import build

    roh = os.environ.get("YT_TOKEN", "").strip()
    if not roh:
        fehler("YT_TOKEN fehlt – GitHub-Secret YT_TOKEN_<KANAL> anlegen (siehe Anleitung in YT-Agenten/ANLEITUNG.md)")
    try:
        info = json.loads(roh)
    except json.JSONDecodeError:
        fehler("YT_TOKEN ist kein gültiges JSON – den kompletten Inhalt der Token-Datei als Secret einfügen")
    creds = Credentials.from_authorized_user_info(info, SCOPES)
    if not creds.valid:
        try:
            creds.refresh(Request())
        except Exception as exc:
            fehler(f"Anmeldung abgelaufen oder widerrufen ({exc.__class__.__name__}) – auf dem PC neu anmelden "
                   "(py scripts\\youtube_upload.py --anmelden <kanal>) und das Secret erneuern")
    return build("youtube", "v3", credentials=creds, cache_discovery=False)


def pruefe_termin(wert: str) -> str:
    try:
        zeit = dt.datetime.fromisoformat(wert)
    except ValueError:
        fehler(f"--publish-at ist kein gültiger Zeitpunkt: {wert}")
    if zeit.tzinfo is None:
        fehler("--publish-at braucht einen Offset, z. B. +01:00 (Winter) oder +02:00 (Sommer)")
    if zeit <= dt.datetime.now(dt.timezone.utc) + dt.timedelta(minutes=15):
        fehler("--publish-at muss mindestens 15 Minuten in der Zukunft liegen")
    return zeit.astimezone(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--kanal", required=True, choices=sorted(KANAL_IDS))
    ap.add_argument("--video", required=True)
    ap.add_argument("--titel", required=True)
    ap.add_argument("--beschreibung", default="")
    ap.add_argument("--beschreibung-datei")
    ap.add_argument("--tags", default="")
    ap.add_argument("--kategorie", default="24")
    ap.add_argument("--publish-at", default="")
    ap.add_argument("--ki", action="store_true", help="Inhalt als KI-generiert/verändert kennzeichnen")
    ap.add_argument("--test", action="store_true")
    ap.add_argument("--ergebnis", default="")
    a = ap.parse_args()

    if not os.path.isfile(a.video) or os.path.getsize(a.video) < 10_000:
        fehler(f"Video fehlt oder ist zu klein: {a.video}")
    beschreibung = a.beschreibung
    if a.beschreibung_datei:
        with open(a.beschreibung_datei, encoding="utf-8") as fh:
            beschreibung = fh.read()
    if len(a.titel) > 100:
        fehler("Titel ist länger als 100 Zeichen")
    if "<" in a.titel or ">" in a.titel:
        fehler("Titel darf keine spitzen Klammern enthalten")

    status = {"selfDeclaredMadeForKids": False, "containsSyntheticMedia": bool(a.ki)}
    if a.test:
        status["privacyStatus"] = "private"
    elif a.publish_at:
        status["privacyStatus"] = "private"
        status["publishAt"] = pruefe_termin(a.publish_at)
    else:
        status["privacyStatus"] = "public"

    yt = dienst()
    kanal = yt.channels().list(part="snippet", mine=True).execute().get("items", [])
    if not kanal:
        fehler("Der Token gehört zu keinem YouTube-Kanal")
    if kanal[0]["id"] != KANAL_IDS[a.kanal]:
        fehler(f"Falscher Kanal: Token gehört zu „{kanal[0]['snippet']['title']}“ ({kanal[0]['id']}), "
               f"erwartet {a.kanal} ({KANAL_IDS[a.kanal]}). Nichts hochgeladen.")

    from googleapiclient.errors import HttpError
    from googleapiclient.http import MediaFileUpload

    tags = [t.strip().lstrip("#") for t in a.tags.split(",") if t.strip()][:30]
    body = {
        "snippet": {
            "title": a.titel,
            "description": beschreibung[:4900],
            "tags": tags,
            "categoryId": str(a.kategorie),
            "defaultLanguage": "de",
            "defaultAudioLanguage": "de",
        },
        "status": status,
    }
    media = MediaFileUpload(a.video, mimetype="video/mp4", chunksize=8 * 1024 * 1024, resumable=True)
    anfrage = yt.videos().insert(part="snippet,status", body=body, media_body=media)
    antwort, versuche = None, 0
    while antwort is None:
        try:
            fortschritt, antwort = anfrage.next_chunk()
            if fortschritt:
                print(f"Upload {int(fortschritt.progress() * 100)} %")
        except HttpError as exc:
            if exc.resp.status in (500, 502, 503, 504) and versuche < 5:
                versuche += 1
                time.sleep(2 ** versuche)
                continue
            fehler(f"YouTube lehnte den Upload ab: {exc}")

    vid = antwort["id"]
    st = antwort.get("status", {})
    ergebnis = {
        "kanal": a.kanal,
        "video_id": vid,
        "url": f"https://youtube.com/shorts/{vid}",
        "titel": a.titel,
        "privacy": st.get("privacyStatus"),
        "publish_at": st.get("publishAt"),
        "upload_status": st.get("uploadStatus"),
        "test": a.test,
        "zeit": dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
    }
    # Ungeprüfte Projekte: YouTube sperrt das Video auf privat, auch wenn public/publishAt angefordert war.
    if not a.test and (st.get("privacyStatus") == "private" and not st.get("publishAt")):
        ergebnis["privacy_locked"] = True
    print(json.dumps(ergebnis, ensure_ascii=False, indent=2))
    if a.ergebnis:
        with open(a.ergebnis, "w", encoding="utf-8") as fh:
            json.dump(ergebnis, fh, ensure_ascii=False, indent=2)
    out = os.environ.get("GITHUB_OUTPUT")
    if out:
        with open(out, "a", encoding="utf-8") as fh:
            fh.write(f"video_id={vid}\n")


if __name__ == "__main__":
    main()
