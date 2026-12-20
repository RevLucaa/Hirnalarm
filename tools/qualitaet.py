#!/usr/bin/env python3
"""Qualitäts-Prüfer (mechanischer Teil) für eine Hirnalarm-Folge – läuft VOR dem Erzeugen der Stimmen.

Aufruf: python3 tools/qualitaet.py episodes/FNN_slug --titel "Banane vs. Kokosnuss 🍌🥥 Der Schwindel-Trick! #shorts" [--kurz]

Prüft:
  • Länge des gesprochenen Texts (Standard 720–860 Zeichen inkl. Toleranz, mit --kurz 420–580 für den Längen-Test)
  • Hook: erster Satz kurz, mitten im Konflikt, keine Begrüßung
  • Neueinsteiger-Regel: keine Insider-Bezüge in Hook und Titel (verständlich ohne frühere Folgen)
  • Schluss: einfache Abstimmungsfrage (A oder B?) und Loop-Ende
  • Titel-Formel: „Obst vs. Obst + Emoji + Einsatz“, max. 70 Zeichen, #shorts
  • Ähnlichkeit zu allen bisherigen Folgen (YouTube „inauthentic content“)
Exit 0 = BESTANDEN (Warnungen erlaubt), Exit 1 = DURCHGEFALLEN.
Den inhaltlichen Teil (lustig? klare Story? Neueinsteiger verstehen es?) macht zusätzlich ein unabhängiger Prüfer-Durchlauf laut CLAUDE.md.
"""
import argparse
import difflib
import glob
import os
import re
import sys

ROOT = os.path.join(os.path.dirname(__file__), "..")
INSIDER = ["omas geld", "schon wieder", "wie letztes mal", "letzte folge", "letztes mal", "seit folge", "rache für",
           "erinnert ihr", "wisst ihr noch", "pokal verkauft", "wie immer", "die echte oma", "folge "]
BEGRUESSUNG = ("hallo", "hi ", "willkommen", "neu in", "heute zeigen", "hey leute", "servus")
OBST = ["banane", "melone", "ananas", "kokos", "zitrone", "erdbeer", "gurke", "kiwi", "birke", "apfel", "katze", "baum",
        "bernd", "manni", "anton", "kalle", "zora", "emma", "gustav", "rudi", "kevin"]


def gesprochen(pfad):
    zeilen = []
    for z in open(pfad, encoding="utf-8"):
        z = z.strip()
        if not z or z.startswith("#") or ":" not in z:
            continue
        sprecher, text = z.split(":", 1)
        text = re.sub(r"\[[a-z ]+\]", "", text).strip()
        if text:
            zeilen.append((sprecher.strip(), text))
    return zeilen


def saetze(text):
    return [s.strip() for s in re.split(r"(?<=[.!?])\s+", text) if s.strip()]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("ordner")
    ap.add_argument("--titel", default="")
    ap.add_argument("--kurz", action="store_true", help="Längen-Test-Folge (30–40 s)")
    a = ap.parse_args()

    skript = os.path.join(a.ordner, "skript.txt")
    if not os.path.isfile(skript):
        sys.exit(f"skript.txt fehlt in {a.ordner}")
    zeilen = gesprochen(skript)
    text = " ".join(t for _, t in zeilen)
    fehler, warn = [], []

    # Länge
    lo, hi = (420, 580) if a.kurz else (720, 860)
    if not lo <= len(text) <= hi:
        fehler.append(f"Länge {len(text)} Zeichen – erlaubt {lo}–{hi}")

    # Hook
    erster = saetze(zeilen[0][1])[0] if zeilen else ""
    if len(erster.split()) > 14:
        warn.append(f"Erster Satz hat {len(erster.split())} Wörter – Hook kürzer machen (max. ~12): „{erster}“")
    if erster.lower().startswith(BEGRUESSUNG):
        fehler.append(f"Hook ist eine Begrüßung/Vorstellung statt Konflikt: „{erster}“")
    hook = " ".join(t for _, t in zeilen[:2]).lower()
    treffer = [w.strip() for w in INSIDER if w in hook]
    if treffer:
        fehler.append(f"Neueinsteiger-Regel: Insider-Bezug im Hook ({', '.join(treffer)}) – die ersten 3 Sekunden müssen ohne Vorwissen verständlich sein")

    # Schluss: Abstimmung + Loop
    schluss = " ".join(t for _, t in zeilen[-3:])
    if not re.search(r"\boder\b[^?]*\?", schluss, re.I):
        warn.append("Keine einfache Abstimmungsfrage am Ende (Muster: „Banane oder Kokosnuss?“)")
    if zeilen and not zeilen[-1][1].rstrip().endswith(("?", "…", "...")):
        warn.append("Letzter Satz endet nicht offen – Loop-Ende prüfen (soll in den ersten Satz übergehen)")

    # Titel
    if a.titel:
        t = a.titel.lower()
        if len(a.titel) > 70:
            fehler.append(f"Titel {len(a.titel)} Zeichen – max. 70")
        if " vs. " not in t and " vs " not in t:
            fehler.append("Titel-Formel: „X vs. Y“ fehlt")
        if not re.search(r"[\U0001F300-\U0001FAFF]", a.titel):
            warn.append("Titel ohne Emoji")
        if "#shorts" not in t:
            warn.append("Titel ohne #shorts")
        ins = [w.strip() for w in INSIDER if w in t]
        if ins:
            fehler.append(f"Titel braucht Vorwissen ({', '.join(ins)}) – nur sichtbarer Einsatz, keine Story-Bezüge")
        if not any(o in t for o in OBST):
            warn.append("Titel nennt keine Figur/Obstsorte")
    else:
        warn.append("Kein Titel übergeben (--titel) – Titel-Formel nicht geprüft")

    # Ähnlichkeit
    eigen = os.path.realpath(a.ordner)
    hoechst, wer = 0.0, ""
    for anderes in glob.glob(os.path.join(ROOT, "episodes", "*", "skript.txt")):
        if os.path.realpath(os.path.dirname(anderes)) == eigen:
            continue
        alt = " ".join(t for _, t in gesprochen(anderes))
        r = difflib.SequenceMatcher(None, text.lower(), alt.lower(), autojunk=False).ratio()
        if r > hoechst:
            hoechst, wer = r, os.path.basename(os.path.dirname(anderes))
    if hoechst >= 0.65:
        fehler.append(f"Zu ähnlich zu {wer} ({hoechst:.0%}) – eigene Story und Gags schreiben")
    elif hoechst >= 0.55:
        warn.append(f"Recht ähnlich zu {wer} ({hoechst:.0%}) – Gags/Sätze variieren")

    print(f"Qualitäts-Prüfer {os.path.basename(a.ordner)}: {len(text)} Zeichen, ähnlichste Folge {wer} ({hoechst:.0%})")
    for f in fehler:
        print("  FEHLER:", f)
    for w in warn:
        print("  Warnung:", w)
    print("DURCHGEFALLEN" if fehler else "BESTANDEN")
    sys.exit(1 if fehler else 0)


if __name__ == "__main__":
    main()
