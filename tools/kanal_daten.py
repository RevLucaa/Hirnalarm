#!/usr/bin/env python3
"""Holt für alle drei Kanäle (Hirnalarm, Klartech, Gruselgeschichten) kostenlos Statistik und Kommentare
über die YouTube Data API (API-Schlüssel) – Grundlage für Kommentar-Agent und Lern-Agent.

Aufruf: YT_API_KEY=... DATEN_DIR=<ordner> python3 tools/kanal_daten.py
Ergebnis je Kanal in <DATEN_DIR>/kanaele/<kanal>/:
  statistik.json  – Kanalzahlen + die letzten 50 Videos (Aufrufe, Likes, Kommentare, Dauer)
  kommentare.json – die neuesten Kommentar-Threads (bis 200) mit Antworten
  offen.json      – Kommentare der letzten 14 Tage, auf die der Kanal noch nicht geantwortet hat
                    (ohne die in erledigt.json vom Kommentar-Agenten als ignoriert/gemeldet markierten)
Kontingent: ca. 10–20 Einheiten pro Lauf.
"""
import json
import os
import sys
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime, timedelta, timezone

API = "https://www.googleapis.com/youtube/v3/"
OUT = os.environ.get("DATEN_DIR") or os.path.join(os.path.dirname(__file__), "..", "daten")
KANAELE = {
    "hirnalarm": "UCmLDHEd4GKLvHuW58FarfCQ",
    "klartech": "UCQiba-OwgVh3-WhBSZLNWKQ",
    "gruselgeschichten": "UCe8czUmLaiCYtg-YAw7Z3pw",
}
JETZT = datetime.now(timezone.utc)


def get(endpoint, **params):
    params["key"] = os.environ["YT_API_KEY"]
    url = API + endpoint + "?" + urllib.parse.urlencode(params)
    try:
        with urllib.request.urlopen(url, timeout=30) as r:
            return json.load(r)
    except urllib.error.HTTPError as e:
        print(f"Fehler {e.code} bei {endpoint}: {e.read().decode()[:300]}", file=sys.stderr)
        return {}


def statistik(cid):
    ch = get("channels", part="contentDetails,statistics", id=cid).get("items", [])
    if not ch:
        return None
    playlist = ch[0]["contentDetails"]["relatedPlaylists"]["uploads"]
    ids = [i["contentDetails"]["videoId"] for i in
           get("playlistItems", part="contentDetails", playlistId=playlist, maxResults=50).get("items", [])]
    videos = []
    if ids:
        for v in get("videos", part="snippet,statistics,contentDetails", id=",".join(ids)).get("items", []):
            s = v["statistics"]
            videos.append({
                "id": v["id"], "titel": v["snippet"]["title"], "veroeffentlicht": v["snippet"]["publishedAt"],
                "dauer": v["contentDetails"]["duration"], "aufrufe": int(s.get("viewCount", 0)),
                "likes": int(s.get("likeCount", 0)), "kommentare": int(s.get("commentCount", 0)),
            })
    return {"stand": JETZT.isoformat(timespec="minutes"), "kanal": ch[0]["statistics"], "videos": videos}


def kommentare(cid):
    threads, token = [], None
    while len(threads) < 200:
        p = {"part": "snippet,replies", "allThreadsRelatedToChannelId": cid, "maxResults": 100, "order": "time", "textFormat": "plainText"}
        if token:
            p["pageToken"] = token
        page = get("commentThreads", **p)
        for t in page.get("items", []):
            top = t["snippet"]["topLevelComment"]["snippet"]
            antworten = [{
                "id": r["id"], "autor_kanal": r["snippet"].get("authorChannelId", {}).get("value"),
                "autor": r["snippet"].get("authorDisplayName"), "text": r["snippet"].get("textDisplay", ""),
                "zeit": r["snippet"].get("publishedAt"),
            } for r in t.get("replies", {}).get("comments", [])]
            threads.append({
                "id": t["id"], "video_id": top.get("videoId"), "autor": top.get("authorDisplayName"),
                "autor_kanal": top.get("authorChannelId", {}).get("value"), "text": top.get("textDisplay", ""),
                "likes": top.get("likeCount", 0), "zeit": top.get("publishedAt"),
                "antworten_gesamt": t["snippet"].get("totalReplyCount", 0), "antworten": antworten,
                "kann_antworten": t["snippet"].get("canReply", True),
            })
        token = page.get("nextPageToken")
        if not token:
            break
    return threads


def erledigt(ordner):
    """IDs, die der Kommentar-Agent bewusst nicht beantwortet hat (ignoriert/gemeldet) – siehe tools/kommentar_erledigt.py."""
    try:
        with open(os.path.join(ordner, "erledigt.json"), encoding="utf-8") as fh:
            daten = json.load(fh)
        return set(daten) if isinstance(daten, dict) else set()
    except (OSError, ValueError):
        return set()


def offen(threads, cid, ausnahmen=frozenset()):
    grenze = JETZT - timedelta(days=14)
    erg = []
    for t in threads:
        if t["autor_kanal"] == cid or not t.get("kann_antworten", True):
            continue
        if t["id"] in ausnahmen:
            continue
        if any(a["autor_kanal"] == cid for a in t["antworten"]):
            continue
        if t["antworten_gesamt"] > len(t["antworten"]):
            continue  # nicht alle Antworten sichtbar – sicherheitshalber auslassen
        zeit = datetime.fromisoformat(t["zeit"].replace("Z", "+00:00"))
        if zeit >= grenze:
            erg.append({k: t[k] for k in ("id", "video_id", "autor", "text", "likes", "zeit")})
    return erg


def main():
    if not os.environ.get("YT_API_KEY"):
        sys.exit("YT_API_KEY fehlt")
    for name, cid in KANAELE.items():
        ordner = os.path.join(OUT, "kanaele", name)
        os.makedirs(ordner, exist_ok=True)
        st = statistik(cid)
        if st:
            json.dump(st, open(os.path.join(ordner, "statistik.json"), "w", encoding="utf-8"), ensure_ascii=False, indent=1)
            verlauf = os.path.join(ordner, "verlauf.csv")
            neu = not os.path.exists(verlauf)
            with open(verlauf, "a", encoding="utf-8") as fh:
                if neu:
                    fh.write("zeit,abonnenten,aufrufe,videos\n")
                k = st["kanal"]
                fh.write(f"{JETZT.isoformat(timespec='minutes')},{k.get('subscriberCount', 0)},{k.get('viewCount', 0)},{k.get('videoCount', 0)}\n")
        th = kommentare(cid)
        json.dump(th, open(os.path.join(ordner, "kommentare.json"), "w", encoding="utf-8"), ensure_ascii=False, indent=1)
        of = offen(th, cid, erledigt(ordner))
        json.dump({"stand": JETZT.isoformat(timespec="minutes"), "kanal_id": cid, "offen": of},
                  open(os.path.join(ordner, "offen.json"), "w", encoding="utf-8"), ensure_ascii=False, indent=1)
        print(f"{name}: {len(st['videos']) if st else 0} Videos, {len(th)} Kommentar-Threads, {len(of)} offen")


if __name__ == "__main__":
    main()
