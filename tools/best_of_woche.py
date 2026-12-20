#!/usr/bin/env python3
"""Hirnalarm: baut das wöchentliche „Best of“ aus den letzten 7 Folgen (Release-Videos FNN.mp4).

Aufruf (in der Action best-of.yml): DATEN_DIR=daten-zweig python3 tools/best_of_woche.py
Ergebnis: bestof/bestof.mp4, bestof/beschreibung.txt, bestof/meta.json (titel, kw)
Die Titel kommen aus der Statistik (echte YouTube-Titel), sonst aus liga.json.
"""
import datetime as dt
import json
import os
import re
import subprocess
import sys
import urllib.request

ROOT = os.path.join(os.path.dirname(__file__), "..")
D = os.environ.get("DATEN_DIR", "daten")
OUT = os.path.join(ROOT, "bestof")


def main():
    os.makedirs(OUT, exist_ok=True)
    liga = json.load(open(os.path.join(ROOT, "liga.json"), encoding="utf-8"))
    try:
        st = json.load(open(os.path.join(D, "kanaele", "hirnalarm", "statistik.json"), encoding="utf-8"))
        titel_von = {v["id"]: v["titel"] for v in st["videos"]}
    except OSError:
        titel_von = {}
    folgen = [f for f in liga["folgen"] if isinstance(f.get("nr"), int)][-7:]
    liste = []
    for f in folgen:
        url = f"https://github.com/RevLucaa/Hirnalarm/releases/download/F{f['nr']:02d}/F{f['nr']:02d}.mp4"
        ziel = os.path.join(OUT, f"F{f['nr']:02d}.mp4")
        try:
            urllib.request.urlretrieve(url, ziel)
        except Exception as exc:
            print(f"F{f['nr']:02d} übersprungen ({exc})")
            continue
        titel = titel_von.get(f.get("youtube", ""), "") or f.get("duell", f"Folge {f['nr']}").split("–")[0]
        titel = re.sub(r"\s*#\w+", "", titel).strip()
        liste.append({"video": ziel, "titel": titel})
    if len(liste) < 3:
        sys.exit("Weniger als 3 Folgen verfügbar – kein Best of diese Woche")
    kw = dt.date.today().isocalendar()[1]
    json.dump(liste, open(os.path.join(OUT, "liste.json"), "w", encoding="utf-8"), ensure_ascii=False)
    subprocess.run([sys.executable, os.path.join(ROOT, "tools", "best_of.py"), "--liste", os.path.join(OUT, "liste.json"),
                    "--aus", os.path.join(OUT, "bestof.mp4"), "--kapitel", os.path.join(OUT, "kapitel.txt"),
                    "--titel", "Die besten Obst-Duelle der Woche", "--untertitel", f"Hirnalarm · KW {kw}",
                    "--farbe", "#ff7a1a", "--abspann", "Jeden Tag ein neues Obst-Duell – abonnieren!"], check=True)
    kapitel = open(os.path.join(OUT, "kapitel.txt"), encoding="utf-8").read()
    beschreibung = (f"Alle Obst-Duelle der Woche am Stück! Wer ist dein Favorit? Schreib's in die Kommentare 🍌🥥\n\n"
                    f"Kapitel:\n{kapitel}\n#hirnalarm #obstkampf #brainrot #lustig #comedy #animation")
    open(os.path.join(OUT, "beschreibung.txt"), "w", encoding="utf-8").write(beschreibung)
    json.dump({"titel": f"Die besten Obst-Duelle der Woche 🍌🥥🍍 (KW {kw})", "kw": kw},
              open(os.path.join(OUT, "meta.json"), "w", encoding="utf-8"), ensure_ascii=False)
    print("fertig")


if __name__ == "__main__":
    main()
