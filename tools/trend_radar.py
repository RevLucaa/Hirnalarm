#!/usr/bin/env python3
"""Trend-Radar: sucht täglich auf YouTube nach Shorts, die gerade „durch die Decke gehen“ –
für Hirnalarm, Klartech und Gruselgeschichten. Kostenlos über die YouTube Data API (API-Schlüssel).

Bewertet jedes gefundene Short nach
  • Aufrufe pro Stunde seit Veröffentlichung (Tempo),
  • Ausreißer-Faktor = Aufrufe / Abonnenten des Kanals (kleiner Kanal, riesige Reichweite = echtes Format-Signal),
und schreibt eine Übersicht pro Kanal plus Wörter, die in den Hype-Titeln gerade gehäuft vorkommen.

Aufruf: YT_API_KEY=... DATEN_DIR=<ordner> python3 tools/trend_radar.py
Einstellungen (Suchbegriffe pro Kanal): trend_radar.json im Repo.
Ergebnis: <DATEN_DIR>/trends/aktuell.md, trends/aktuell.json, trends/archiv/<datum>.json
Kontingent: ca. 15–20 Suchen + wenige Listenabrufe pro Lauf – weit unter dem Tageslimit.
"""
import json
import os
import re
import sys
import urllib.error
import urllib.parse
import urllib.request
from collections import Counter
from datetime import datetime, timedelta, timezone

API = "https://www.googleapis.com/youtube/v3/"
ROOT = os.path.join(os.path.dirname(__file__), "..")
OUT = os.environ.get("DATEN_DIR") or os.path.join(ROOT, "daten")
JETZT = datetime.now(timezone.utc)

STOPP = set("""der die das und oder ein eine einer eines den dem des mit von zu im in ist sind war auf für nicht so wie was wer
wenn dann du ich er sie es wir ihr man mal noch nur auch aber als bei aus an am um bis vom zum zur über unter nach vor
the a an and or of to in on for with is are this that you your my i it at by be how what why when who from vs shorts
short shortvideo shortsvideo viral fyp foryou trending video videos neu new teil part""".split())


def get(endpoint, **params):
    params["key"] = os.environ["YT_API_KEY"]
    url = API + endpoint + "?" + urllib.parse.urlencode(params)
    try:
        with urllib.request.urlopen(url, timeout=30) as r:
            return json.load(r)
    except urllib.error.HTTPError as e:
        print(f"Fehler {e.code} bei {endpoint}: {e.read().decode()[:300]}", file=sys.stderr)
        return {}


def sekunden(iso):
    m = re.fullmatch(r"P(?:(\d+)D)?T?(?:(\d+)H)?(?:(\d+)M)?(?:(\d+)S)?", iso or "")
    if not m:
        return 0
    d, h, mi, s = (int(x or 0) for x in m.groups())
    return d * 86400 + h * 3600 + mi * 60 + s


def details(ids):
    videos = []
    for i in range(0, len(ids), 50):
        videos += get("videos", part="snippet,statistics,contentDetails", id=",".join(ids[i:i + 50])).get("items", [])
    kanaele = list({v["snippet"]["channelId"] for v in videos})
    abos = {}
    for i in range(0, len(kanaele), 50):
        for c in get("channels", part="statistics", id=",".join(kanaele[i:i + 50])).get("items", []):
            st = c.get("statistics", {})
            abos[c["id"]] = None if st.get("hiddenSubscriberCount") else int(st.get("subscriberCount", 0) or 0)
    ergebnis = []
    for v in videos:
        dauer = sekunden(v["contentDetails"].get("duration"))
        if not dauer or dauer > 180:
            continue  # nur Shorts
        veroeff = datetime.fromisoformat(v["snippet"]["publishedAt"].replace("Z", "+00:00"))
        stunden = max((JETZT - veroeff).total_seconds() / 3600, 1)
        aufrufe = int(v["statistics"].get("viewCount", 0) or 0)
        abo = abos.get(v["snippet"]["channelId"])
        ergebnis.append({
            "id": v["id"],
            "titel": v["snippet"]["title"],
            "kanal": v["snippet"]["channelTitle"],
            "url": f"https://youtube.com/shorts/{v['id']}",
            "veroeffentlicht": v["snippet"]["publishedAt"][:16].replace("T", " "),
            "alter_h": round(stunden),
            "sekunden": dauer,
            "aufrufe": aufrufe,
            "likes": int(v["statistics"].get("likeCount", 0) or 0),
            "kommentare": int(v["statistics"].get("commentCount", 0) or 0),
            "abonnenten": abo,
            "pro_stunde": round(aufrufe / stunden),
            "ausreisser": round(aufrufe / max(abo, 100), 1) if abo is not None else None,
            "deutsch": ist_deutsch(v["snippet"]),
        })
    return ergebnis


DE_WOERTER = set("der die das und nicht ist ein eine mit auf für dich du wenn wer wie was nie niemals mama papa schule handy"
                 " geschichte gruselig unheimlich wieder einfach sofort deutsch kein keine immer".split())


def ist_deutsch(sn):
    sprache = (sn.get("defaultAudioLanguage") or sn.get("defaultLanguage") or "").lower()
    if sprache:
        return sprache.startswith("de")
    titel = sn.get("title", "").lower()
    worte = set(re.findall(r"[a-zäöüß]+", titel))
    return bool(re.search(r"[äöüß]", titel)) or len(worte & DE_WOERTER) >= 2


def suche(begriff, tage, region, sprache):
    nach = (JETZT - timedelta(days=tage)).strftime("%Y-%m-%dT%H:%M:%SZ")
    r = get("search", part="id", q=begriff, type="video", videoDuration="short", order="viewCount",
            publishedAfter=nach, regionCode=region, relevanceLanguage=sprache, maxResults=25)
    return [i["id"]["videoId"] for i in r.get("items", []) if i.get("id", {}).get("videoId")]


def hype_score(v):
    # Tempo zählt am meisten; kleine Kanäle mit großem Ausreißer bekommen einen Bonus (echtes Format-Signal)
    bonus = min(v["ausreisser"] or 1, 50) ** 0.5
    return v["pro_stunde"] * bonus


def woerter(videos):
    zaehler = Counter()
    for v in videos:
        gesehen = set()
        for w in re.findall(r"[#\wäöüÄÖÜß]+", v["titel"].lower()):
            w = w.lstrip("#")
            if len(w) > 2 and w not in STOPP and not w.isdigit() and w not in gesehen:
                zaehler[w] += 1
                gesehen.add(w)
    return [w for w, n in zaehler.most_common(12) if n >= 2]


def main():
    if not os.environ.get("YT_API_KEY"):
        sys.exit("YT_API_KEY fehlt")
    with open(os.path.join(ROOT, "trend_radar.json"), encoding="utf-8") as fh:
        cfg = json.load(fh)
    tage = cfg.get("tage", 3)
    bericht = {"stand": JETZT.isoformat(timespec="minutes"), "kanaele": {}}

    for name, k in cfg["kanaele"].items():
        ids = []
        for begriff in k["suchbegriffe"]:
            ids += suche(begriff, tage, k.get("region", "DE"), k.get("sprache", "de"))
        videos = {v["id"]: v for v in details(list(dict.fromkeys(ids)))}.values()
        videos = sorted(videos, key=hype_score, reverse=True)
        de = [v for v in videos if v["deutsch"]][:cfg.get("top", 10)]
        welt = [v for v in videos if not v["deutsch"]][:cfg.get("top_international", 6)]
        bericht["kanaele"][name] = {"suchbegriffe": k["suchbegriffe"], "hype": de, "international": welt,
                                    "trend_woerter": woerter(de or videos[:30])}

    # Allgemeine Charts (kostet je 1 Einheit): was in DE und den USA gerade an Shorts beliebt ist
    for region in cfg.get("chart_regionen", ["DE", "US"]):
        ids = [v["id"] for v in get("videos", part="id", chart="mostPopular", regionCode=region, maxResults=50).get("items", [])]
        bericht.setdefault("charts", {})[region] = sorted(details(ids), key=lambda v: v["pro_stunde"], reverse=True)[:10]

    os.makedirs(os.path.join(OUT, "trends", "archiv"), exist_ok=True)
    with open(os.path.join(OUT, "trends", "aktuell.json"), "w", encoding="utf-8") as fh:
        json.dump(bericht, fh, ensure_ascii=False, indent=1)
    with open(os.path.join(OUT, "trends", "archiv", JETZT.strftime("%Y-%m-%d") + ".json"), "w", encoding="utf-8") as fh:
        json.dump(bericht, fh, ensure_ascii=False)
    with open(os.path.join(OUT, "trends", "aktuell.md"), "w", encoding="utf-8") as fh:
        fh.write(markdown(bericht, tage))
    print(f"Trend-Radar fertig: {sum(len(k['hype']) for k in bericht['kanaele'].values())} Hype-Shorts")


def zahl(n):
    if n is None:
        return "–"
    return f"{n / 1e6:.1f} Mio." if n >= 1e6 else (f"{n / 1e3:.0f}k" if n >= 1e4 else f"{n:,}".replace(",", "."))


def markdown(b, tage):
    z = [f"# Trend-Radar – {b['stand'][:10]}", "",
         f"Shorts der letzten {tage} Tage, sortiert nach Hype (Aufrufe pro Stunde, Bonus für kleine Kanäle mit riesiger Reichweite).",
         "**Nur als Anregung nutzen: Format, Thema oder Hook übernehmen – nie Inhalte kopieren.**", ""]
    for name, k in b["kanaele"].items():
        z += [f"## {name.capitalize()}", "", "Suchbegriffe: " + ", ".join(k["suchbegriffe"]), ""]
        if k["trend_woerter"]:
            z += ["Häufige Wörter in Hype-Titeln: **" + ", ".join(k["trend_woerter"]) + "**", ""]
        for titel, liste in (("Deutschsprachig", k["hype"]), ("International (Format-Ideen, kommt oft später nach DE)", k["international"])):
            z += [f"**{titel}**", ""]
            if not liste:
                z += ["_keine Treffer_", ""]
                continue
            z += ["| # | Titel | Kanal | Aufrufe | pro Std. | Ausreißer | Alter |", "|---|---|---|---|---|---|---|"]
            for i, v in enumerate(liste, 1):
                t = v["titel"].replace("|", "/")[:70]
                aus = f"{v['ausreisser']}×" if v["ausreisser"] is not None else "–"
                z.append(f"| {i} | [{t}]({v['url']}) | {v['kanal'][:24]} | {zahl(v['aufrufe'])} | {zahl(v['pro_stunde'])} | {aus} | {v['alter_h']} h |")
            z.append("")
    for region, liste in b.get("charts", {}).items():
        z += [f"## Allgemeine Shorts-Charts {region}", "", "| Titel | Kanal | Aufrufe | pro Std. |", "|---|---|---|---|"]
        for v in liste:
            z.append(f"| [{v['titel'].replace('|', '/')[:70]}]({v['url']}) | {v['kanal'][:24]} | {zahl(v['aufrufe'])} | {zahl(v['pro_stunde'])} |")
        z.append("")
    z.append("_Automatisch erstellt aus der YouTube Data API (kostenlos, ohne vidIQ)._")
    return "\n".join(z) + "\n"


if __name__ == "__main__":
    main()
