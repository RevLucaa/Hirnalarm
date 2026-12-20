#!/usr/bin/env python3
"""Schneidet aus mehreren Shorts ein „Best of“-Video (1080x1920, länger als 3 Minuten = normales YouTube-Video)
mit Titelkarte, Kapitelkarten und Abspann – und schreibt die Kapitelmarken für die Beschreibung.

Aufruf: python3 tools/best_of.py --liste liste.json --aus bestof.mp4 --kapitel kapitel.txt \
        --titel "Die besten Obst-Duelle der Woche" --untertitel "KW 52" --farbe "#ff7a1a" --abspann "Jeden Tag ein neues Duell – abonnieren!"
liste.json: [{"video": "pfad.mp4", "titel": "Banane vs. Kokosnuss"}, ...]  (Reihenfolge = Reihenfolge im Video)
Braucht ffmpeg/ffprobe und eine TTF-Schrift (DejaVuSans-Bold, auf Ubuntu-Runnern vorhanden).
"""
import argparse
import json
import os
import re
import subprocess
import sys
import tempfile

SCHRIFT = next((p for p in ["/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
                            "/usr/share/fonts/dejavu/DejaVuSans-Bold.ttf", "C:/Windows/Fonts/arialbd.ttf"] if os.path.exists(p)), None)
W, H, FPS = 1080, 1920, 30


def run(cmd):
    r = subprocess.run(cmd, capture_output=True, text=True)
    if r.returncode != 0:
        sys.exit(f"ffmpeg-Fehler: {r.stderr[-800:]}")


def dauer(pfad):
    out = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", pfad],
                         capture_output=True, text=True, check=True).stdout
    return float(out.strip())


def karte(tmp, name, zeilen, farbe, sekunden):
    """Farbige Karte mit bis zu drei Textzeilen (über Textdateien, damit Sonderzeichen sicher sind)."""
    filter_teile, y = [], [700, 840, 1200]
    groessen = [56, 70, 46]
    for i, text in enumerate(zeilen[:3]):
        if not text:
            continue
        datei = os.path.join(tmp, f"{name}_{i}.txt")
        # lange Zeilen umbrechen (ca. 20 Zeichen)
        text = re.sub(r"[\U0001F000-\U0001FFFF\u2600-\u27BF\uFE0F]", "", text).strip()  # Emojis kann die Schrift nicht
        woerter, zeile, ausgabe = text.split(), "", []
        for w in woerter:
            if len(zeile) + len(w) > 20 and zeile:
                ausgabe.append(zeile)
                zeile = w
            else:
                zeile = (zeile + " " + w).strip()
        ausgabe.append(zeile)
        open(datei, "w", encoding="utf-8").write("\n".join(ausgabe))
        filter_teile.append(f"drawtext=fontfile='{SCHRIFT}':textfile='{datei}':fontcolor=white:fontsize={groessen[i]}:"
                            f"line_spacing=14:x=(w-text_w)/2:y={y[i]}")
    vf = ",".join(filter_teile) or "null"
    ziel = os.path.join(tmp, f"{name}.mp4")
    run(["ffmpeg", "-y", "-f", "lavfi", "-i", f"color=c={farbe}:s={W}x{H}:r={FPS}:d={sekunden}",
         "-f", "lavfi", "-i", f"anullsrc=r=44100:cl=stereo", "-t", str(sekunden), "-vf", vf,
         "-c:v", "libx264", "-preset", "veryfast", "-crf", "20", "-pix_fmt", "yuv420p", "-c:a", "aac", "-b:a", "160k", "-shortest", ziel])
    return ziel


def clip(tmp, i, quelle):
    ziel = os.path.join(tmp, f"clip_{i:02}.mp4")
    run(["ffmpeg", "-y", "-i", quelle, "-vf", f"scale={W}:{H}:force_original_aspect_ratio=decrease,pad={W}:{H}:(ow-iw)/2:(oh-ih)/2,fps={FPS},format=yuv420p",
         "-af", "aresample=44100", "-ac", "2", "-c:v", "libx264", "-preset", "veryfast", "-crf", "20", "-c:a", "aac", "-b:a", "160k", ziel])
    return ziel


def zeit(t):
    t = int(round(t))
    return f"{t // 60}:{t % 60:02}"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--liste", required=True)
    ap.add_argument("--aus", required=True)
    ap.add_argument("--kapitel", required=True)
    ap.add_argument("--titel", required=True)
    ap.add_argument("--untertitel", default="")
    ap.add_argument("--farbe", default="#10223a")
    ap.add_argument("--abspann", default="Abonnieren für jeden Tag ein neues Video!")
    a = ap.parse_args()
    if not SCHRIFT:
        sys.exit("Keine Schrift gefunden (DejaVuSans-Bold)")
    liste = json.load(open(a.liste, encoding="utf-8"))
    if len(liste) < 3:
        sys.exit("Mindestens 3 Videos nötig")

    with tempfile.TemporaryDirectory() as tmp:
        teile, kapitel, t = [], [], 0.0
        intro = karte(tmp, "intro", [a.untertitel, a.titel, f"{len(liste)} Videos"], a.farbe, 3)
        teile.append(intro)
        kapitel.append(f"0:00 Intro")
        t += dauer(intro)
        for i, e in enumerate(liste, 1):
            k = karte(tmp, f"k{i}", [f"Teil {i}", e["titel"], ""], a.farbe, 2)
            c = clip(tmp, i, e["video"])
            kapitel.append(f"{zeit(t)} {e['titel']}")
            teile += [k, c]
            t += dauer(k) + dauer(c)
        outro = karte(tmp, "outro", ["", a.abspann, ""], a.farbe, 4)
        teile.append(outro)
        kapitel.append(f"{zeit(t)} Abspann")
        t += dauer(outro)
        liste_txt = os.path.join(tmp, "concat.txt")
        open(liste_txt, "w", encoding="utf-8").write("".join(f"file '{p}'\n" for p in teile))
        run(["ffmpeg", "-y", "-f", "concat", "-safe", "0", "-i", liste_txt, "-c", "copy", "-movflags", "+faststart", a.aus])

    open(a.kapitel, "w", encoding="utf-8").write("\n".join(kapitel) + "\n")
    print(f"Best of fertig: {a.aus} ({zeit(t)} min, {len(liste)} Videos)")


if __name__ == "__main__":
    main()
