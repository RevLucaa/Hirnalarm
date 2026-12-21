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
  --nur-pruefen nur Anmeldung und Doppel-Schutz prüfen, nichts hochladen (--video entfällt).

Doppel-Schutz: Vor jedem echten Upload werden die letzten 50 Uploads des Kanals direkt bei YouTube gelesen (auch die
von vidIQ). Gibt es dort schon denselben Titel oder ein Video mit Termin ±30 Minuten, bricht das Skript ab.
Seit 02.11.2026 sperrt YouTube Uploads ungeprüfter Projekte nicht mehr auf „privat“. Bleibt ein Video trotzdem
privat ohne Termin, meldet das Skript das im Ergebnis (privacy_locked).
"""
from __future__ import annotations

import argparse
import datetime as dt
import json
import os
import re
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


def norm_titel(titel: str) -> str:
    """Titel ohne Hashtags, Emojis, Satzzeichen und Groß-/Kleinschreibung."""
    return re.sub(r"[\W_]+", " ", re.sub(r"#\w+", " ", titel.lower())).strip()


def finde_doppelte(videos: list[dict], titel: str, termin: dt.datetime) -> list[str]:
    """Gründe, warum der Upload ein Doppel wäre. videos = Antwort von videos.list (snippet,status)."""
    gruende = []
    for v in videos:
        sn, st = v["snippet"], v["status"]
        if st.get("uploadStatus") in ("failed", "rejected", "deleted"):
            continue
        if norm_titel(sn["title"]) and norm_titel(sn["title"]) == norm_titel(titel):
            gruende.append(f"gleicher Titel: {v['id']} „{sn['title']}“ ({st.get('privacyStatus')})")
            continue
        wann = st.get("publishAt") or (sn.get("publishedAt") if st.get("privacyStatus") == "public" else None)
        if wann and abs(dt.datetime.fromisoformat(wann.replace("Z", "+00:00")) - termin) <= dt.timedelta(minutes=30):
            gruende.append(f"Termin schon belegt: {v['id']} „{sn['title']}“ ({wann})")
    return gruende


def letzte_uploads(yt, kanal: dict) -> list[dict]:
    liste = kanal["contentDetails"]["relatedPlaylists"]["uploads"]
    eintraege = yt.playlistItems().list(part="contentDetails", playlistId=liste, maxResults=50).execute().get("items", [])
    ids = [e["contentDetails"]["videoId"] for e in eintraege]
    return yt.videos().list(part="snippet,status", id=",".join(ids)).execute().get("items", []) if ids else []


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--kanal", required=True, choices=sorted(KANAL_IDS))
    ap.add_argument("--video", default="")
    ap.add_argument("--titel", required=True)
    ap.add_argument("--beschreibung", default="")
    ap.add_argument("--beschreibung-datei")
    ap.add_argument("--tags", default="")
    ap.add_argument("--kategorie", default="24")
    ap.add_argument("--publish-at", default="")
    ap.add_argument("--ki", action="store_true", help="Inhalt als KI-generiert/verändert kennzeichnen")
    ap.add_argument("--test", action="store_true")
    ap.add_argument("--nur-pruefen", action="store_true")
    ap.add_argument("--ergebnis", default="")
    a = ap.parse_args()

    if not a.nur_pruefen and (not os.path.isfile(a.video) or os.path.getsize(a.video) < 10_000):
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
    kanal = yt.channels().list(part="snippet,contentDetails", mine=True).execute().get("items", [])
    if not kanal:
        fehler("Der Token gehört zu keinem YouTube-Kanal")
    if kanal[0]["id"] != KANAL_IDS[a.kanal]:
        fehler(f"Falscher Kanal: Token gehört zu „{kanal[0]['snippet']['title']}“ ({kanal[0]['id']}), "
               f"erwartet {a.kanal} ({KANAL_IDS[a.kanal]}). Nichts hochgeladen.")

    if not a.test:
        termin = (dt.datetime.fromisoformat(status["publishAt"].replace("Z", "+00:00")) if status.get("publishAt")
                  else dt.datetime.now(dt.timezone.utc))
        try:
            uploads = letzte_uploads(yt, kanal[0])
        except Exception as exc:
            fehler(f"Doppel-Schutz: letzte Uploads nicht lesbar ({exc}). Nichts hochgeladen.")
        doppelt = finde_doppelte(uploads, a.titel, termin)
        if doppelt:
            fehler("DOPPELT – nichts hochgeladen. " + " | ".join(doppelt))
        print(f"Doppel-Schutz: {len(uploads)} Uploads geprüft, frei.")
    if a.nur_pruefen:
        print(f"Nur geprüft: Anmeldung für {a.kanal} gültig, nichts hochgeladen.")
        return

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
    # Sollte öffentlich/geplant sein, ist aber privat ohne Termin (z. B. Kontoeinstellung oder Einschränkung).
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
