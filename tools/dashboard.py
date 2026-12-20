#!/usr/bin/env python3
"""Baut das Kanal-Dashboard (eine HTML-Seite) aus den Daten auf dem Branch „daten“.

Aufruf: DATEN_DIR=<ordner mit Branch daten> python3 tools/dashboard.py site/index.html
Inhalt: pro Kanal Kennzahlen, Verlauf (Abonnenten/Aufrufe), letzte Videos, offene Kommentare, Trend-Treffer
und der Fortschritt zum YouTube-Partnerprogramm. Läuft in der Action „Dashboard“ und wird über GitHub Pages veröffentlicht.
"""
import csv
import html
import json
import os
import re
import statistics
import sys
from datetime import datetime, timedelta, timezone

D = os.environ.get("DATEN_DIR", "daten")
JETZT = datetime.now(timezone.utc)
KANAELE = [("hirnalarm", "Hirnalarm", "#ff7a1a"), ("klartech", "Klartech", "#2f80ed"), ("gruselgeschichten", "Gruselgeschichten", "#c1121f")]
# YouTube-Partnerprogramm (Stand Dez. 2026; ab 1.2.2027 gelten für Werbeeinnahmen 20 Mio. Shorts-Aufrufe)
STUFE1 = {"abos": 500, "shorts90": 3_000_000}
STUFE2 = {"abos": 1000, "shorts90": 10_000_000}


def lade(pfad, standard=None):
    try:
        with open(os.path.join(D, pfad), encoding="utf-8") as fh:
            return json.load(fh)
    except (OSError, json.JSONDecodeError):
        return standard


def verlauf(kanal):
    zeilen = []
    try:
        with open(os.path.join(D, "kanaele", kanal, "verlauf.csv"), encoding="utf-8") as fh:
            for r in csv.DictReader(fh):
                zeilen.append((r["zeit"][:10], int(r["abonnenten"] or 0), int(r["aufrufe"] or 0)))
    except OSError:
        pass
    tage = {}
    for tag, abo, auf in zeilen:
        tage[tag] = (abo, auf)  # letzter Stand pro Tag
    return sorted(tage.items())[-30:]


def alter_tage(iso):
    return (JETZT - datetime.fromisoformat(iso.replace("Z", "+00:00"))).days


def zahl(n):
    return f"{n:,}".replace(",", ".")


def balken(wert, ziel, farbe):
    pct = min(100, 100 * wert / ziel) if ziel else 0
    return (f'<div class="bar"><span style="width:{max(pct, 0.6):.1f}%;background:{farbe}"></span></div>'
            f'<small>{zahl(wert)} von {zahl(ziel)} ({pct:.1f} %)</small>')


def linie(punkte, farbe):
    if len(punkte) < 2:
        return '<p class="leer">Verlauf erscheint nach ein paar Tagen.</p>'
    w, h = 300, 70
    lo, hi = min(punkte), max(punkte)
    span = (hi - lo) or 1
    xy = " ".join(f"{i * w / (len(punkte) - 1):.1f},{h - 6 - (p - lo) * (h - 12) / span:.1f}" for i, p in enumerate(punkte))
    return (f'<svg viewBox="0 0 {w} {h}" preserveAspectRatio="none" class="spark"><polyline points="{xy}" '
            f'fill="none" stroke="{farbe}" stroke-width="2.5" vector-effect="non-scaling-stroke"/></svg>')


def karte(kanal, name, farbe, trends):
    st = lade(f"kanaele/{kanal}/statistik.json")
    if not st:
        return f'<section class="kanal"><h2>{name}</h2><p class="leer">Noch keine Daten.</p></section>'
    k, videos = st["kanal"], st["videos"]
    abos, gesamt = int(k.get("subscriberCount", 0)), int(k.get("viewCount", 0))
    median = statistics.median([v["aufrufe"] for v in videos]) if videos else 0
    v7 = [v for v in videos if alter_tage(v["veroeffentlicht"]) < 7]
    v90 = sum(v["aufrufe"] for v in videos if alter_tage(v["veroeffentlicht"]) <= 90)
    likes = sum(v["likes"] for v in videos)
    offen = len((lade(f"kanaele/{kanal}/offen.json", {}) or {}).get("offen", []))
    vl = verlauf(kanal)
    zeilen = "".join(
        f'<tr><td><a href="https://youtube.com/shorts/{html.escape(v["id"])}">{html.escape(v["titel"][:60])}</a></td>'
        f'<td>{v["veroeffentlicht"][:10]}</td><td class="r">{zahl(v["aufrufe"])}</td>'
        f'<td class="r {"gut" if v["aufrufe"] >= 1.5 * median else ("schwach" if v["aufrufe"] < 0.7 * median and alter_tage(v["veroeffentlicht"]) >= 2 else "")}">'
        f'{(100 * v["aufrufe"] / median if median else 0):.0f} %</td></tr>'
        for v in sorted(videos, key=lambda x: x["veroeffentlicht"], reverse=True)[:8])
    tr = (trends.get("kanaele", {}).get(kanal, {}) or {}).get("hype", [])[:3]
    trend_html = "".join(
        f'<li><a href="{html.escape(t["url"])}">{html.escape(t["titel"][:70])}</a> <small>{zahl(t["aufrufe"])} Aufrufe · '
        f'{t["ausreisser"] if t["ausreisser"] is not None else "–"}× Ausreißer</small></li>' for t in tr) or "<li class='leer'>keine Treffer</li>"
    return f'''<section class="kanal" style="--c:{farbe}">
<h2>{name}</h2>
<div class="kpis">
<div><b>{zahl(abos)}</b><span>Abonnenten</span></div>
<div><b>{zahl(gesamt)}</b><span>Aufrufe gesamt</span></div>
<div><b>{zahl(int(median))}</b><span>Median pro Video</span></div>
<div><b>{zahl(sum(v["aufrufe"] for v in v7))}</b><span>Aufrufe Videos der letzten 7 Tage ({len(v7)})</span></div>
<div><b>{(100 * likes / gesamt if gesamt else 0):.1f} %</b><span>Likes pro Aufruf</span></div>
<div><b>{offen}</b><span>offene Kommentare</span></div>
</div>
<div class="zwei">
<div><h3>Abonnenten (30 Tage)</h3>{linie([a for _, (a, _) in vl], farbe)}</div>
<div><h3>Aufrufe gesamt (30 Tage)</h3>{linie([b for _, (_, b) in vl], farbe)}</div>
</div>
<h3>Partnerprogramm</h3>
<div class="ypp"><div><p>Stufe 1 (Fan-Funding): Abonnenten</p>{balken(abos, STUFE1["abos"], farbe)}</div>
<div><p>Stufe 1: Shorts-Aufrufe in 90 Tagen (ca.)</p>{balken(v90, STUFE1["shorts90"], farbe)}</div>
<div><p>Stufe 2 (Werbung): Abonnenten</p>{balken(abos, STUFE2["abos"], farbe)}</div>
<div><p>Stufe 2: Shorts-Aufrufe in 90 Tagen (ca.)</p>{balken(v90, STUFE2["shorts90"], farbe)}</div></div>
<h3>Letzte Videos</h3>
<div class="scroll"><table><thead><tr><th>Titel</th><th>Datum</th><th class="r">Aufrufe</th><th class="r">vs. Median</th></tr></thead><tbody>{zeilen}</tbody></table></div>
<h3>Im Trend (Trend-Radar)</h3><ul class="trends">{trend_html}</ul>
</section>'''


def main():
    ziel = sys.argv[1] if len(sys.argv) > 1 else "site/index.html"
    trends = lade("trends/aktuell.json", {}) or {}
    stand = (JETZT + timedelta(hours=1)).strftime("%d.%m.%Y %H:%M")
    karten = "\n".join(karte(k, n, f, trends) for k, n, f in KANAELE)
    seite = f'''<!DOCTYPE html><html lang="de"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1"><title>Kanal-Dashboard</title>
<style>
:root{{color-scheme:light dark;--bg:light-dark(#ffffff,#0f1419);--ink:light-dark(#10223a,#e8edf3);--mute:light-dark(#5a6b80,#9aa8b8);--line:light-dark(#dfe5ec,#26313d);--card:light-dark(#f5f8fb,#161e27)}}
*{{box-sizing:border-box;min-width:0}}body{{margin:0;background:var(--bg);color:var(--ink);font:15px/1.5 system-ui,-apple-system,Segoe UI,sans-serif}}
header{{background:#10223a;color:#fff;padding:28px 20px}}header div,main{{max-width:1100px;margin:0 auto}}header h1{{margin:0;font-size:32px}}header p{{margin:4px 0 0;opacity:.8}}
main{{padding:20px}}.kanal{{background:var(--card);border-top:6px solid var(--c);border-radius:12px;padding:18px 20px;margin-bottom:22px}}
h2{{margin:0 0 12px;font-size:24px}}h3{{font-size:14px;margin:18px 0 6px;color:var(--mute);font-weight:600}}
.kpis{{display:grid;grid-template-columns:repeat(auto-fit,minmax(150px,1fr));gap:10px}}.kpis div{{background:var(--bg);border-radius:10px;padding:10px 12px}}
.kpis b{{display:block;font-size:24px}}.kpis span{{font-size:12.5px;color:var(--mute)}}
.zwei,.ypp{{display:grid;grid-template-columns:repeat(auto-fit,minmax(260px,1fr));gap:14px}}.spark{{width:100%;height:70px;background:var(--bg);border-radius:8px}}
.ypp p{{margin:0 0 4px;font-size:13px}}.bar{{height:10px;background:var(--line);border-radius:6px;overflow:hidden}}.bar span{{display:block;height:100%}}small{{color:var(--mute);font-size:12.5px}}
table{{width:100%;border-collapse:collapse;font-size:13.5px}}th,td{{text-align:left;padding:6px 8px;border-bottom:1px solid var(--line)}}.r{{text-align:right;white-space:nowrap}}
.scroll{{overflow-x:auto}}a{{color:inherit}}.gut{{color:#1d8a4a;font-weight:600}}.schwach{{color:#c1121f}}.trends{{margin:0;padding-left:18px}}.leer{{color:var(--mute)}}
footer{{max-width:1100px;margin:0 auto;padding:0 20px 30px;color:var(--mute);font-size:12.5px}}
</style></head><body>
<header><div><h1>Kanal-Dashboard</h1><p>Hirnalarm · Klartech · Gruselgeschichten – Stand {stand} Uhr (aktualisiert alle 3 Stunden)</p></div></header>
<main>{karten}</main>
<footer>Daten: YouTube Data API (öffentliche Zahlen, kostenlos). „Shorts-Aufrufe in 90 Tagen“ ist eine Näherung aus den letzten 50 Videos.
Partnerprogramm-Schwellen Stand Dezember 2026: Stufe 1 = 500 Abos + 3 Mio. Shorts-Aufrufe in 90 Tagen, Stufe 2 = 1.000 Abos + 10 Mio.
(ab 1. Februar 2027: 20 Mio.). Die offiziellen Werte stehen in YouTube Studio unter „Verdienen“.</footer>
</body></html>'''
    os.makedirs(os.path.dirname(ziel) or ".", exist_ok=True)
    with open(ziel, "w", encoding="utf-8") as fh:
        fh.write(seite)
    print(f"Dashboard geschrieben: {ziel}")


if __name__ == "__main__":
    main()
