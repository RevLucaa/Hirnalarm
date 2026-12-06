"""Figuren-Ausgangszustand und alle Aktionen (Schlag, Wurf, Rennen …).
Episodenabhängige Werte setzt engine.py über einrichten(), bevor das erste Bild gerechnet wird."""
import math
import random

from render.figuren import BASE_SC, back_out, clamp, ease_in, ease_out, lerp
from render.kulissen import ELFER, FLOOR, TORLINIE, W

HOME = [300, 790]
FIGHTERS = []           # aus der Episode
PLASTER_T = float("inf")  # Zeitpunkt, ab dem Kalles Pflaster ab ist
SAFT_T = float("inf")     # ab 1.12.0: Zeitpunkt, ab dem Saft auf der Sonnenbrille klebt


def einrichten(fighters, plaster_t, saft_t=float("inf")):
    global FIGHTERS, PLASTER_T, SAFT_T
    FIGHTERS = fighters
    PLASTER_T = plaster_t
    SAFT_T = saft_t


def _crack(f, t):
    c = f.get("crack", False)
    if c == "plaster" and t >= PLASTER_T: return True
    if c == "brille" and t >= SAFT_T: return "brille_saft"
    return c


def base_state(i, t):
    f = FIGHTERS[i]
    return dict(kind=f["kind"], x=HOME[i], y=FLOOR, sc=BASE_SC[f["kind"]], sx=1, sy=1 + 0.03 * math.sin(t * 7 + i),
                rot=0, expr="happy" if i == 0 else "angry", look=(1, 0) if i == 0 else (-1, 0), show=True, crack=_crack(f, t))

def act_race(u, t, A, V, ai, p, ex):
    dr = 1 if ai == 0 else -1; hA, hV = HOME[ai], HOME[1 - ai]
    los = p.get("los", 0)  # ab 1.9.0: Start verzögern; optional Zuruf (ruf) vorher
    if los:
        if p.get("ruf") and u < los + 0.1: ex.append(("burst", 540, 560, 200, p["ruf"], clamp(u / 0.3)))
        u = clamp((u - los) / (1 - los))
    off = W + 260 if dr > 0 else -260; back = -260 if dr > 0 else W + 260
    A["x"] = lerp(hA, off, ease_in(u / 0.35)) if u < 0.35 else lerp(back, hA + dr * 120, ease_out((u - 0.35) / 0.3))
    A["rot"] = -12 * dr if u < 0.65 else 0; A["expr"] = "grin"
    if p.get("trip"):
        if u < 0.55: V["x"] = lerp(hV, hV + dr * 90, u / 0.55); V["expr"] = "angry"
        else:
            q = clamp((u - 0.55) / 0.15); V["x"] = hV + dr * 90; V["rot"] = -dr * 85 * ease_out(q); V["y"] = FLOOR + 40 * q; V["expr"] = "dizzy"
            ex.append(("burst", p.get("plumps_x", V["x"]), 950, 140, "PLUMPS!", clamp((u - 0.55) / 0.4)))
    else:
        V["x"] = lerp(hV, hV + dr * 140, u); V["rot"] = -dr * u * 200; V["expr"] = "shock" if u > 0.5 else "happy"
    if 0.15 < u < 0.65: ex.append(("speed",))
    ex.append(("burst", 540, 900, 150, "ZOOM!", clamp((u - 0.05) / 0.4)))
    return [(0.1, "whoosh"), (0.4, "whoosh")] + ([(0.6, "thud")] if p.get("trip") else [])

def act_slam(u, t, A, V, ai, p, ex):
    hA, hV = HOME[ai], HOME[1 - ai]
    V["expr"] = "shock"; V["look"] = (0, -1)
    hit = p.get("hit", 0.42); jump0 = p.get("jump0", 0.0)
    if p.get("peel"):
        pu = clamp(u / 0.22)
        px = lerp(hV, 540, pu); py = FLOOR - 40 - math.sin(pu * math.pi) * 380
        ex.append(("peel", px, py if pu < 1 else FLOOR, pu * 540 if pu < 1 else 0))
        V["expr"] = "grin" if u < hit - 0.1 else "shock"
    if u < jump0:
        A["expr"] = "angry"
    elif u < hit - 0.07:
        q = (u - jump0) / (hit - 0.07 - jump0)
        A["y"] = FLOOR - 900 * ease_out(q); A["x"] = lerp(hA, hV, q); A["expr"] = "angry"
    elif u < hit:
        A["y"] = FLOOR - 900 * (1 - ease_in((u - hit + 0.07) / 0.07)); A["x"] = hV
    else:
        if p.get("bounce"):
            q = clamp((u - hit) / 0.35)
            A["x"] = lerp(hV, hA, q); A["y"] = FLOOR - math.sin(q * math.pi) * 600; A["rot"] = (1 if ai == 0 else -1) * q * 360; A["expr"] = "dizzy"
            V["expr"] = "grin" if u > hit + 0.1 else "angry"; V["sy"] = 1 - 0.08 * math.exp(-(u - hit) * 30)
            if u > hit + 0.35: A["x"] = hA; A["y"] = FLOOR; A["rot"] = 0
            ex.append(("burst", 540, 760, 230, "BOING!", clamp((u - hit) / 0.45)))
        else:
            A["x"] = hV; A["y"] = FLOOR; A["sy"] = 1 - 0.12 * math.exp(-(u - hit) * 30)
            V["sy"] = 0.28; V["sx"] = 1.5; V["expr"] = "dizzy"
            if u > 0.75: A["x"] = lerp(hV, hA, ease_out((u - 0.75) / 0.25))
            ex.append(("burst", 540, 760, 260, "BOOM!", clamp((u - hit) / 0.45)))
        if u < hit + 0.12: ex.append(("shake", 26))
        if p.get("plaster_off"): ex.append(("plaster_fly", hV, FLOOR - 700, clamp((u - hit) / 0.5)))
    return [(hit, "boing" if p.get("bounce") else "boom")] + ([(0.03, "whoosh")] if p.get("peel") else [])

def act_post(u, t, A, V, ai, p, ex):
    # A = dodger (wins), V = roller crashes into post
    dr = 1 if (1 - ai) == 0 else -1  # roller direction
    postx = 960 if dr > 0 else 120
    hA, hV = HOME[ai], HOME[1 - ai]
    h = p.get('hit', 0.62); hop = h - 0.14
    if u < hop - 0.2:
        A["x"] = lerp(hA, postx - dr * 140, ease_out(u / (hop - 0.2))); A["expr"] = "grin"
    elif u < hop:
        q = 0; A["x"] = postx - dr * 140; A["expr"] = "shock"
    else:
        q = clamp((u - hop) / 0.12); A["x"] = lerp(postx - dr * 140, 540, ease_out(q)); A["y"] = FLOOR - math.sin(q * math.pi) * 250; A["expr"] = "grin"
    if u < h:
        V["x"] = lerp(hV, postx - dr * 160, ease_in(u / h)); V["rot"] = -dr * u * 900; V["expr"] = "angry"
    else:
        V["x"] = postx - dr * 150; V["rot"] = -dr * 558 + 6 * math.sin(t * 40) * (1 - clamp((u - h) / 0.3)); V["expr"] = "dizzy"
        if u < h + 0.08: ex.append(("shake", 16))
        ex.append(("burst", postx - dr * 120, 820, 150, "BONK!", clamp((u - h) / 0.35)))
    ex.append(("post", postx))
    if p.get("cream"): ex.append(("puddle", lerp(hV, postx, 0.5), abs(postx - hV) * 0.5))
    if p.get("peel"):
        pk = lerp(hV, postx, 0.45)
        if p.get("peel_u", 0) <= u < h: ex.append(("peel", pk, FLOOR, 0))
    return [(0.1, "whoosh"), (h, "boom_s")]

def act_spin(u, t, A, V, ai, p, ex):
    dr = 1 if ai == 0 else -1; hA, hV = HOME[ai], HOME[1 - ai]
    if u < 0.45:
        A["x"] = lerp(hA, hV - dr * 230, ease_in(u / 0.45)); A["rot"] = u * 2400; A["expr"] = "grin"
    else:
        A["x"] = hV - dr * 230; A["rot"] = 0; A["expr"] = "grin"
        q = clamp((u - 0.45) / 0.45)
        V["y"] = FLOOR - math.sin(q * math.pi) * 450; V["x"] = lerp(hV, hV + dr * 120, q); V["expr"] = "shock"; V["rot"] = dr * -20 * math.sin(q * math.pi)
        ex.append(("burst", hV, 760, 170, p.get("word", "AUA!"), clamp((u - 0.45) / 0.5)))
        if p.get("leaves"): lu = p.get("leaves_u", 0.4); ex.append(("leaves", clamp((u - lu) / (1 - lu))))
        if u < 0.55: ex.append(("shake", 12))
    return [(0.05, "whoosh"), (0.45, "pop"), (0.47, "boom_s")]

def act_headbutt(u, t, A, V, ai, p, ex):
    dr = 1 if ai == 0 else -1; hA, hV = HOME[ai], HOME[1 - ai]
    edge = 1000 if dr > 0 else 80
    if u < 0.2:
        A["x"] = lerp(hA, hA - dr * 120, ease_out(u / 0.2)); A["expr"] = "angry"
    elif u < 0.38:
        A["x"] = lerp(hA - dr * 120, hV - dr * 200, ease_in((u - 0.2) / 0.18)); A["rot"] = -dr * 18; A["expr"] = "angry"
    else:
        A["x"] = hV - dr * 200; A["expr"] = "grin"
        q = clamp((u - 0.38) / 0.25)
        V["x"] = lerp(hV, edge, ease_out(q)); V["rot"] = dr * -30 * q; V["expr"] = "shock"; V["sx"] = 1 - 0.2 * q * (q < 1)
        sag = 0
        if u > 0.6:
            r2 = clamp((u - 0.6) / 0.3)
            V["x"] = lerp(edge, hV + dr * 60, ease_out(r2)); V["rot"] = 0; V["expr"] = "dizzy"; V["sx"] = 1
        if u < 0.45: ex.append(("shake", 18))
        ex.append(("burst", (hV + edge) / 2, 780, 170, p.get("word", "KNALL!"), clamp((u - 0.38) / 0.45)))
        ex.append(("sag", 60 * math.sin(clamp((u - 0.45) / 0.25) * math.pi)))
    return [(0.25, "whoosh"), (0.38, "boom_s"), (0.6, "boing")]

def act_clash(u, t, A, V, ai, p, ex):
    # A = winner; both charge to centre; V cracks
    dA = 1 if ai == 0 else -1; hA, hV = HOME[ai], HOME[1 - ai]
    hit = p.get("hit", 0.36); c0 = hit - 0.16  # ab 1.8.0 einstellbar (Standard wie bisher)
    if u < c0:
        A["x"] = lerp(hA, hA - dA * 120, ease_out(u / c0)); V["x"] = lerp(hV, hV + dA * 120, ease_out(u / c0))
        A["expr"] = V["expr"] = "angry"
    elif u < hit:
        q = ease_in((u - c0) / 0.16)
        A["x"] = lerp(hA - dA * 120, 540 - dA * 190, q); V["x"] = lerp(hV + dA * 120, 540 + dA * 190, q)
        A["expr"] = V["expr"] = "angry"; A["rot"] = -dA * 15; V["rot"] = dA * 15
    else:
        A["x"] = 540 - dA * 190; V["x"] = 540 + dA * 190; A["expr"] = "dizzy" if u < hit + 0.24 else "grin"
        V["crack"] = True; V["expr"] = "dizzy" if u < hit + 0.19 else "shock"
        if u < hit + 0.1: ex.append(("shake", 28))
        ex.append(("burst", 540, 760, 240, "KRACH!", clamp((u - hit) / 0.4)))
        if p.get("splash"): ex.append(("splash", V["x"], FLOOR - 380, clamp((u - hit - 0.14) / 0.5)) + ((tuple(p["splash_farbe"]),) if p.get("splash_farbe") else ()))
    return [(c0, "whoosh"), (hit, "boom"), (hit + 0.14, "pop")]

def act_throw(u, t, A, V, ai, p, ex):
    # A spuckt/spritzt Projektile auf V (proj: seed | juice)
    dr = 1 if ai == 0 else -1; hA, hV = HOME[ai], HOME[1 - ai]
    kind = p.get("proj", "seed"); n = 12; evs = []
    A["expr"] = "grin"; A["x"] = hA + dr * 40
    if kind == "juice": A["sx"] = 1 - 0.12 * abs(math.sin(u * 40)) * (0.1 < u < 0.6); A["sy"] = 1 + 0.08 * abs(math.sin(u * 40)) * (0.1 < u < 0.6)
    rnd = random.Random(42)
    first = 0.12 + 0.12
    for k in range(n):
        u0 = 0.12 + k * 0.035; q = (u - u0) / 0.12
        oy = rnd.uniform(-120, 120)
        if 0 <= q <= 1:
            x = lerp(hA + dr * 150, hV - dr * 40, q); y = lerp(FLOOR - 320, FLOOR - 280 + oy, q) - math.sin(q * math.pi) * 80
            ex.append(("proj", x, y, kind))
        if k % 3 == 0: evs.append((u0 + 0.12, "pop"))
    if u > first:
        jit = 14 * math.sin(t * 60) * (u < 0.6)
        V["x"] = hV + jit; V["expr"] = "shock" if u < 0.6 else ("sad" if kind == "juice" else "dizzy")
        V["rot"] = dr * 8 * math.sin(t * 25) * (u < 0.6)
        ex.append(("burst", 540, 760, 200, p.get("word", "RATATA!"), clamp((u - first) / 0.5)))
        if kind in ("slice", "cream") or p.get("kleben"): ex.append(("stuck", V["x"], int(clamp((u - first) / 0.4) * 9), kind))
        ck = p.get("cherry", 0.62)
        if kind == "cream" and u > ck: ex.append(("cherry", V["x"], lerp(-100, FLOOR - 470, ease_out((u - ck) / 0.1))))
    return [(0.1, "whoosh")] + evs

def act_miss(u, t, A, V, ai, p, ex):
    # V springt auf A, A rollt weg, V steckt kopfueber im Ring. A = Gewinner
    dr = 1 if ai == 0 else -1; hA, hV = HOME[ai], HOME[1 - ai]
    land = p.get("hit", 0.5); j0 = p.get("j0", 0.12)
    if u < j0:
        V["sy"] = 1 - 0.12 * ease_out(u / j0); V["expr"] = "angry"; A["expr"] = "shock"
    elif u < land:
        q = (u - j0) / (land - j0)
        V["x"] = lerp(hV, hA, q); V["y"] = FLOOR - 820 * math.sin(q * math.pi) + (220 * q * q if q > 0.7 else 0); V["rot"] = dr * 180 * ease_in(q); V["expr"] = "angry"
        r = clamp((u - j0 - 0.12) / (land - j0 - 0.17))
        A["x"] = lerp(hA, hV, ease_out(r)); A["rot"] = dr * 360 * r * 1.5; A["expr"] = "grin" if r > 0.3 else "shock"
    else:
        A["x"] = hV; A["expr"] = "grin"
        V["x"] = hA; V["y"] = FLOOR + 230; V["rot"] = dr * 180 + 7 * math.sin(t * 22); V["expr"] = "dizzy"
        if u < land + 0.08: ex.append(("shake", 24))
        ex.append(("burst", 540, 760, 230, p.get("word", "PLOPP!"), clamp((u - land) / 0.45)))
    return [(0.12, "whoosh"), (0.3, "whoosh"), (land, "boom")]


def act_roots(u, t, A, V, ai, p, ex):
    # A laesst Wurzeln aus dem Boden wachsen, die V festhalten
    dr = 1 if ai == 0 else -1; hA, hV = HOME[ai], HOME[1 - ai]
    A["expr"] = "angry" if u < 0.2 else "grin"; A["sy"] = 1 - 0.06 * math.sin(clamp(u / 0.2) * math.pi)
    g = ease_out(clamp((u - 0.15) / 0.3))
    if u < 0.15:
        V["x"] = lerp(hV, hV - dr * 80, u / 0.15); V["expr"] = "angry"
    else:
        V["x"] = hV - dr * 80 + 12 * math.sin(t * 30) * (u > 0.4); V["expr"] = "shock" if u < 0.6 else "sad"
        V["rot"] = 6 * math.sin(t * 18) * (u > 0.4)
    ex.append(("roots", hV - dr * 80, g))
    if u > 0.3: ex.append(("burst", 540, 760, 200, p.get("word", "PACK!"), clamp((u - 0.3) / 0.5)))
    if 0.15 < u < 0.3: ex.append(("shake", 14))
    return [(0.15, "thud"), (0.3, "boom_s")]

def act_drop(u, t, A, V, ai, p, ex):
    # V nimmt Anlauf, A schuettelt sich, ein Ast faellt V auf den Kopf
    dr = 1 if ai == 0 else -1; hA, hV = HOME[ai], HOME[1 - ai]
    hit = p.get("hit", 0.6)
    V["x"] = lerp(hV, hV + dr * 120, ease_out(clamp(u / 0.2)))
    if u < 0.2: V["expr"] = "angry"
    else: V["expr"] = "angry"; V["x"] = hV + dr * 120 - dr * 30 * math.sin(t * 20) * (u < hit)
    A["rot"] = 7 * math.sin(t * 45) * (0.22 < u < hit - 0.05); A["expr"] = "grin" if u > hit else "angry"
    vx = V["x"]
    if u < hit:
        q = clamp((u - (hit - 0.18)) / 0.18)
        if q > 0: ex.append(("branch", vx, lerp(-150, FLOOR - 520, ease_in(q)), 20 + 200 * q))
    else:
        V["sy"] = 0.7 + 0.3 * clamp((u - hit) / 0.4); V["sx"] = 1.25 - 0.25 * clamp((u - hit) / 0.4); V["expr"] = "dizzy"
        ex.append(("branch", vx - dr * 40, FLOOR - 30, 8 * dr))
        if u < hit + 0.08: ex.append(("shake", 24))
        ex.append(("burst", 540, 760, 230, p.get("word", "KLONK!"), clamp((u - hit) / 0.45)))
    return [(0.05, "whoosh"), (hit - 0.15, "whoosh"), (hit, "boom")]

def act_kickback(u, t, A, V, ai, p, ex):
    # V (Bananen) wirft Schale, A kickt sie zurueck, V rutscht selbst aus. A = Punktgewinner
    dr = 1 if ai == 0 else -1; hA, hV = HOME[ai], HOME[1 - ai]
    k = p.get("kick", 0.4); slip = p.get("hit", 0.62)
    if u < k:
        q = clamp(u / k); px = lerp(hV, hA + dr * 120, q); py = FLOOR - 60 - math.sin(q * math.pi) * 380
        ex.append(("peel", px, py, q * 540)); V["expr"] = "grin"; A["expr"] = "shock" if q < 0.6 else "angry"
    elif u < slip:
        q = clamp((u - k) / (slip - k)); px = lerp(hA + dr * 120, hV, q); py = FLOOR - 60 - math.sin(q * math.pi) * 200
        ex.append(("peel", px, py if q < 1 else FLOOR, -q * 540)); A["expr"] = "grin"; A["rot"] = -dr * 20 * math.sin(clamp((u - k) / 0.1) * math.pi)
        V["expr"] = "shock"
        if u - k < 0.12: ex.append(("burst", hA + dr * 60, 900, 120, "KICK!", clamp((u - k) / 0.2)))
    else:
        q = clamp((u - slip) / 0.15); A["expr"] = "grin"
        V["rot"] = dr * 95 * ease_out(q); V["y"] = FLOOR - math.sin(q * math.pi) * 250 + 40 * q; V["expr"] = "dizzy"
        ex.append(("peel", hV + dr * 60, FLOOR, 0))
        if u < slip + 0.08: ex.append(("shake", 18))
        ex.append(("burst", 540, 760, 220, p.get("word", "RUTSCH!"), clamp((u - slip) / 0.4)))
    return [(0.03, "whoosh"), (k, "pop"), (slip, "thud")]

def act_bowl(u, t, A, V, ai, p, ex):
    # A rollt wie eine Bowlingkugel und raeumt V ab (Strike). A = Punktgewinner
    dr = 1 if ai == 0 else -1; hA, hV = HOME[ai], HOME[1 - ai]
    hit = p.get("hit", 0.45)
    if u < 0.12:
        A["x"] = lerp(hA, hA - dr * 100, ease_out(u / 0.12)); A["expr"] = "angry"; A["sy"] = 0.9
    elif u < hit:
        q = (u - 0.12) / (hit - 0.12); A["x"] = lerp(hA - dr * 100, hV - dr * 60, ease_in(q)); A["rot"] = -dr * 1080 * q; A["expr"] = "grin"
        ex.append(("speed",))
    else:
        q = clamp((u - hit) / 0.3); A["x"] = lerp(hV - dr * 60, hV - dr * 160, ease_out(q)); A["rot"] = -dr * (1080 + 200 * q); A["expr"] = "grin"
        if u > hit + 0.3: A["rot"] = 0
        f = clamp((u - hit) / 0.4)
        V["x"] = lerp(hV, hV + dr * 140, f); V["y"] = FLOOR - math.sin(f * math.pi) * 650; V["rot"] = dr * 450 * ease_out(f) if f < 1 else dr * 90
        V["expr"] = "shock" if f < 1 else "dizzy"
        if f >= 1: V["y"] = FLOOR + 60
        if u < hit + 0.08: ex.append(("shake", 22))
        ex.append(("burst", 540, 760, 240, p.get("word", "STRIKE!"), clamp((u - hit) / 0.45)))
    return [(0.1, "whoosh"), (hit, "boom"), (hit + 0.4, "thud")]

def act_catapult(u, t, A, V, ai, p, ex):
    # V rennt auf A zu, A duckt sich, V fliegt in die Seile und wird aus der Halle geschleudert. A = Gewinner
    dr = 1 if ai == 0 else -1; hA, hV = HOME[ai], HOME[1 - ai]
    edge = 70 if ai == 0 else 1010; duck = p.get("duck", 0.3); rope = p.get("hit", 0.55)
    if u < rope - 0.1:
        q = u / (rope - 0.1); V["x"] = lerp(hV, edge, ease_in(q)); V["expr"] = "angry"; V["rot"] = dr * 15
        if q > 0.6: ex.append(("speed",))
    elif u < rope:
        q = (u - rope + 0.1) / 0.1; V["x"] = edge - dr * 40 * math.sin(q * math.pi); V["sx"] = 1 - 0.3 * math.sin(q * math.pi); V["expr"] = "shock"
        ex.append(("sag", 90 * math.sin(q * math.pi)))
    else:
        q = clamp((u - rope) / 0.3); V["x"] = lerp(edge, 540 - dr * 300, q); V["y"] = lerp(FLOOR, -700, ease_in(q)) - 400 * math.sin(q * math.pi)
        V["rot"] = -dr * 1000 * q; V["sc"] *= 1 - 0.5 * q; V["expr"] = "dizzy"
        if q >= 1: V["show"] = False
        ex.append(("burst", 540, 760, 230, p.get("word", "TSCHÜSS!"), clamp((u - rope - 0.1) / 0.45)))
    near = duck - 0.12 < u < rope
    A["sy"] = 0.55 if near else 1; A["expr"] = "grin" if (u > rope or near) else "shock"; A["y"] = FLOOR
    return [(0.05, "whoosh"), (rope - 0.08, "boing"), (rope + 0.05, "whoosh")]


# ============ Rennen (arena „bahn“, ab F12) ============
BAHN = [FLOOR - 20, FLOOR + 230]  # Fußlinie der beiden Bahnen: Fighter 0 hinten, Fighter 1 vorn


def lauf_pose(ch, i, t, x, rennt=True):
    """Figur i läuft auf ihrer Bahn nach rechts (wippt, lehnt sich nach vorn)."""
    boden = BAHN[i]
    ch["x"] = x; ch["boden"] = boden; ch["look"] = (1, 0)
    ch["sc"] *= 0.9 if i == 0 else 1.0
    if rennt:
        ch["y"] = boden - abs(math.sin(t * 15 + i * 1.3)) * 45; ch["rot"] = -9; ch["sy"] = 1 + 0.04 * math.sin(t * 30 + i)
    else:
        ch["y"] = boden
    ch["z"] = 10000 * i - ch["y"]  # ab 1.9.0: vordere Bahn immer vorn zeichnen (Schatten nicht mehr übers Gesicht)


def act_dash(u, t, A, V, ai, p, ex):
    # Start: A (Punktgewinner) läuft los, mit fehlstart=True schon vor dem Schuss. A = vorn
    vi = 1 - ai; x0 = 170
    a0 = 0.06 if p.get("fehlstart") else 0.2; v0 = p.get("schuss", 0.36)
    for ch, i, s0, xe in ((A, ai, a0, 760), (V, vi, v0, 440)):
        if u < s0:
            lauf_pose(ch, i, t, x0, rennt=False); ch["sy"] = 0.86; ch["rot"] = -14; ch["expr"] = "angry"
        else:
            q = clamp((u - s0) / (0.9 - s0)); lauf_pose(ch, i, t, lerp(x0, xe, ease_out(q))); ch["expr"] = "grin" if ch is A else "angry"
    if u > a0: ex.append(("lauf",))
    if p.get("fehlstart"):
        ex.append(("burst", 540, 820, 170, p.get("word", "FEHLSTART!"), clamp((u - 0.1) / 0.4)))
        if p.get("hatschi"): ex.append(("burst", p.get("hatschi_x", 930), 700, 120, "HATSCHI!", clamp((u - p.get("hatschi_u", 0.28)) / 0.35)))
    else:
        ex.append(("burst", 540, 820, 160, p.get("word", "LOS!"), clamp((u - v0) / 0.4)))
    return [(a0, "whoosh"), (v0, "pop"), (v0 + 0.05, "whoosh")]


def act_propeller(u, t, A, V, ai, p, ex):
    # V dreht sich wie ein Propeller, hebt ab und landet in den Zuschauern; A zieht vorbei. A = Punktgewinner
    vi = 1 - ai; up = p.get("abheben", 0.22)
    lauf_pose(A, ai, t, lerp(430, 790, ease_out(clamp(u / 0.9)))); A["expr"] = "grin" if u > 0.5 else "shock"
    if u < up:
        lauf_pose(V, vi, t, 760); V["expr"] = "grin"; V["rot"] = 25 * math.sin(t * 40) * clamp(u / up)
    else:
        q = clamp((u - up) / 0.4)
        lauf_pose(V, vi, t, lerp(760, 900, q), rennt=False)
        V["y"] = BAHN[vi] - 1000 * ease_out(q) + 250 * q * q; V["rot"] = (u - up) * 4200; V["sc"] *= 1 - 0.55 * q
        V["expr"] = "grin" if q < 0.5 else "shock"
        if q >= 1: V["show"] = False
        if 0.15 < q < 1: ex.append(("speed",))
        ex.append(("burst", 800, 640, 150, p.get("word", "PLUMPS!"), clamp((u - up - 0.4) / 0.4)))
    ex.append(("lauf",))
    return [(0.05, "whoosh"), (up, "boing"), (up + 0.2, "whoosh"), (up + 0.42, "thud")]


def act_surf(u, t, A, V, ai, p, ex):
    # V wirft eine Bananenschale nach hinten, A springt drauf und surft als Erster ins Ziel. A = Gewinner
    vi = 1 - ai; zx = p.get("ziel_x", 900); wurf, sprung, foto = 0.14, p.get("sprung", 0.34), p.get("foto", 0.76)
    ex.append(("ziel", zx))
    ax0, vx0 = 380, 620
    if u < sprung:
        lauf_pose(A, ai, t, lerp(ax0 - 40, ax0, u / sprung)); A["expr"] = "angry" if u < wurf + 0.08 else "shock"
    elif u < sprung + 0.08:
        q = (u - sprung) / 0.08; lauf_pose(A, ai, t, ax0, rennt=False); A["y"] = BAHN[ai] - math.sin(q * math.pi) * 220; A["expr"] = "grin"
    else:
        q = clamp((u - sprung - 0.08) / (foto - sprung - 0.08)); x = lerp(ax0, zx + 110, ease_in(q))
        lauf_pose(A, ai, t, x, rennt=False); A["y"] = BAHN[ai] - 28; A["rot"] = -14 + 4 * math.sin(t * 9); A["expr"] = "grin"
        ex.append(("peel", x, BAHN[ai] - 70, -10))
        if q < 1: ex.append(("speed",))
        ex.append(("burst", 420, 820, 150, p.get("word", "SURF!"), clamp((u - sprung - 0.1) / 0.4)))
    if wurf <= u < sprung:  # Schale fliegt von V nach hinten vor A's Füße
        q = (u - wurf) / (sprung - wurf); px = lerp(vx0, ax0 + 30, q); py = lerp(BAHN[vi] - 300, BAHN[ai] - 10, q) - math.sin(q * math.pi) * 260
        ex.append(("peel", px, py, -q * 600))
    vx = lerp(vx0, zx - 70, clamp(u / foto)) if u < foto else zx - 70
    lauf_pose(V, vi, t, vx, rennt=u < foto); V["expr"] = "grin" if u < sprung + 0.15 else "shock"
    if u < foto: ex.append(("lauf",))
    else: ex.append(("zielfoto", (u - foto) / max(0.01, 1 - foto)))
    return [(wurf, "whoosh"), (sprung, "boing"), (sprung + 0.1, "whoosh"), (foto, "pop")]


def act_ueberholen(u, t, A, V, ai, p, ex):
    """Rennen, Mitte: V bleibt stehen und winkt in die Tribüne, A zieht vorbei. A = Punktgewinner (ab 1.7.0)"""
    vi = 1 - ai; stopp = p.get("stopp", 0.18)
    lauf_pose(A, ai, t, lerp(300, 820, ease_out(clamp(u / 0.85)))); A["expr"] = "grin" if u > 0.5 else "angry"
    if u < stopp:
        lauf_pose(V, vi, t, lerp(520, 600, u / stopp)); V["expr"] = "grin"
    else:
        lauf_pose(V, vi, t, 600, rennt=False); V["look"] = (0, -1); V["expr"] = p.get("v_expr", "grin") if u < 0.62 else "shock"
        V["rot"] = 14 * math.sin(t * 16) if u < 0.62 else 0
        ex.append(("burst", 640, 600, 130, p.get("word", "WINK WINK!"), clamp((u - stopp) / 0.35)))
        if u > 0.62: ex.append(("burst", 330, 820, 120, p.get("word2", "UPS!"), clamp((u - 0.62) / 0.3)))
    ex.append(("lauf",))
    return [(0.05, "whoosh"), (stopp, "pop"), (0.45, "whoosh"), (0.62, "boing")]


def act_huepf(u, t, A, V, ai, p, ex):
    """Rennen, Zielgerade: A holt mit Riesensprüngen auf, Zielfoto, A gewinnt um ein Haar. A = Gewinner (ab 1.7.0)"""
    vi = 1 - ai; zx = p.get("ziel_x", 820); foto = p.get("foto", 0.62); n = p.get("spruenge", 4)
    ex.append(("ziel", zx))
    vx = lerp(560, zx - 50, clamp(u / foto)) if u < foto else zx - 50
    lauf_pose(V, vi, t, vx, rennt=u < foto); V["expr"] = "grin" if u < foto * 0.6 else "shock"
    q = clamp(u / foto); ax = lerp(200, zx - 20, q) if u < foto else zx - 20
    lauf_pose(A, ai, t, ax, rennt=False)
    if u < foto:
        ph = (q * n) % 1.0
        A["y"] = BAHN[ai] - math.sin(ph * math.pi) * 330; A["sy"] = 1 - 0.18 * (ph < 0.08 or ph > 0.92); A["rot"] = -18 * math.sin(ph * math.pi)
        A["expr"] = "grin"; ex.append(("speed",)); ex.append(("lauf",))
        ex.append(("burst", 330, 720, 130, p.get("word", "BOING!"), clamp(u / 0.3)))
    else:
        A["expr"] = "grin"
        ex.append(("zielfoto", (u - foto) / max(0.01, 1 - foto)))
        ex.append(("burst", 540, 1060, 150, p.get("word2", "UM EIN HAAR!"), clamp((u - p.get("haar_u", foto + 0.08)) / 0.35)))
    evs = [(foto, "pop")]
    for k in range(n): evs.append((foto * k / n + 0.01, "boing"))
    return evs


def act_handtuch(u, t, A, V, ai, p, ex):
    """Ring: Sekundant (Gast) wirft das Handtuch in V's Gesicht, V tappt blind, A rammt V aus dem Ring. A = Gewinner (ab 1.7.0)"""
    dr = 1 if ai == 0 else -1; hA, hV = HOME[ai], HOME[1 - ai]
    wurf, kleb, ramm = p.get("wurf", 0.08), p.get("kleb", 0.3), p.get("hit", 0.62)
    gx, gy = p.get("von_x", 540), FLOOR - 420; ty = p.get("tuch_y", 330)
    vx = hV
    if u < kleb:
        q = clamp((u - wurf) / (kleb - wurf))
        if u >= wurf: ex.append(("tuch", lerp(gx, hV, q), lerp(gy, FLOOR - ty, q) - math.sin(q * math.pi) * 260, q * 720, 0))
        V["expr"] = "angry"; A["expr"] = "angry"
    elif u < ramm:
        vx = hV - dr * 70 * math.sin((u - kleb) * 14); V["x"] = vx; V["rot"] = 8 * math.sin(t * 12); V["expr"] = "shock"
        ex.append(("tuch", vx, FLOOR - ty + V["rot"], V["rot"] * 2, 1))
        ex.append(("burst", 540, 640, 130, p.get("word", "WO BIN ICH?"), clamp((u - kleb) / 0.3)))
        q = clamp((u - (ramm - 0.16)) / 0.16)
        A["x"] = lerp(hA, hA - dr * 100, ease_out(clamp((u - kleb) / 0.15))) if q <= 0 else lerp(hA - dr * 100, hV - dr * 190, ease_in(q))
        A["rot"] = -dr * 18 * (q > 0); A["sy"] = 0.85; A["expr"] = "grin"
    else:
        q = clamp((u - ramm) / 0.3); A["x"] = hV - dr * 190; A["expr"] = "grin"
        V["x"] = lerp(hV, hV + dr * 700, ease_out(q)); V["y"] = FLOOR - math.sin(q * math.pi) * 520; V["rot"] = dr * 600 * q; V["expr"] = "dizzy"
        V["sc"] *= 1 - 0.4 * q
        if q >= 1: V["show"] = False
        if q < 1: ex.append(("tuch", V["x"], V["y"] - ty, V["rot"], 1))
        if u < ramm + 0.08: ex.append(("shake", 24))
        ex.append(("burst", 540, 760, 230, p.get("word2", "RAUS!"), clamp((u - ramm) / 0.45)))
    return [(wurf, "whoosh"), (kleb, "pop"), (ramm - 0.12, "whoosh"), (ramm, "boom"), (ramm + 0.3, "thud")]


# ============ Fußball (arena „fussball“, ab F14) ============
SCHUETZE_Y = FLOOR + 260


def torwart(ch, t, x=540):
    """Figur steht als Torwart auf der Torlinie (kleiner, weil weiter hinten), tänzelt."""
    ch["x"] = x + 40 * math.sin(t * 5); ch["y"] = TORLINIE; ch["boden"] = TORLINIE
    ch["sc"] *= 0.74; ch["look"] = (0, 1)


def schuetze(ch, u, t, kick):
    """Figur läuft vorn links zum Ball an und schießt bei u = kick."""
    ch["boden"] = SCHUETZE_Y; ch["z"] = 1e9; ch["look"] = (1, -1)
    if u < kick:
        q = u / kick; ch["x"] = lerp(150, ELFER[0] - 120, ease_in(q)); ch["y"] = SCHUETZE_Y - abs(math.sin(t * 15)) * 30 * (q > 0.2)
        ch["rot"] = -8 * (q > 0.2); ch["expr"] = "angry"
    else:
        q = clamp((u - kick) / 0.1); ch["x"] = ELFER[0] - 120 + 40 * q; ch["y"] = SCHUETZE_Y; ch["rot"] = -18 * math.sin(q * math.pi)


def flug(u, u0, u1, p0, p1, r0, r1, hoch=120):
    q = clamp((u - u0) / (u1 - u0))
    return lerp(p0[0], p1[0], q), lerp(p0[1], p1[1], q) - math.sin(q * math.pi) * hoch, lerp(r0, r1, q), q


def act_elfer(u, t, A, V, ai, p, ex):
    """Elfmeter. A = Punktgewinner. art:
    kopf   – V schießt, Torwart A köpft den Ball zurück in V's Gesicht
    platzt – V schießt, der Ball bleibt in A's Stacheln stecken und platzt
    selbst – A schießt sich selbst als Kugel ins Tor, Torwart V springt in die falsche Ecke
    riegel – V schießt, Torwart A legt sich quer ins Tor, wird lang, der Ball prallt ab und fliegt aus dem Stadion (ab 1.10.0; quer, hit)
    bauch  – V schießt, der Ball prallt von A's Bauch ab und fliegt ins Publikum, ein Fan (fan: kind, x, y, sc) fängt ihn im Kescher (ab 1.11.0; hit, fang)
    vorbei – V rollt beim Anlauf am Ball vorbei und landet selbst im Netz, Torwart A geht grinsend zur Seite (ab 1.11.0; roll, hit, tor)"""
    art = p.get("art", "kopf"); kick = p.get("kick", 0.28); evs = [(0.02, "whistle"), (kick, "pop"), (kick + 0.01, "whoosh")]
    if art in ("kopf", "platzt"):
        S, K = V, A
        schuetze(S, u, t, kick); torwart(K, t)
        kx = K["x"]; kopf_y = TORLINIE - (380 if K["kind"] == "pineapple" else 260)
        if u < kick:
            ex.append(("ball", ELFER[0], ELFER[1] - 30, 46, 0)); K["expr"] = "angry"
        elif art == "kopf":
            hit, back = p.get("hit", 0.46), p.get("back", 0.62)
            if u < hit:
                x, y, r, q = flug(u, kick, hit, (ELFER[0], ELFER[1] - 30), (kx, kopf_y), 46, 32, 200)
                ex.append(("ball", x, y, r, u * 30)); K["expr"] = "angry"
            elif u < back:
                K["sy"] = 1 - 0.12 * math.exp(-(u - hit) * 25); K["y"] = TORLINIE - 60 * math.sin(clamp((u - hit) / 0.1) * math.pi); K["expr"] = "grin"
                x, y, r, q = flug(u, hit, back, (kx, kopf_y), (S["x"] + 20, SCHUETZE_Y - 330), 32, 58, 60)
                ex.append(("ball", x, y, r, -u * 30))
                ex.append(("burst", kx, kopf_y - 120, 130, "BONK!", clamp((u - hit) / 0.3)))
                if u < hit + 0.06: ex.append(("shake", 14))
            else:
                K["expr"] = "grin"
                q = clamp((u - back) / 0.2); S["rot"] = 70 * ease_out(q); S["y"] = SCHUETZE_Y + 30 * q; S["expr"] = "dizzy"; S["x"] = ELFER[0] - 140 - 60 * q
                ex.append(("ball", lerp(S["x"] + 40, 700, q), SCHUETZE_Y - 330 - math.sin(q * math.pi) * 300 + 300 * q * q, 50, u * 20))
                ex.append(("burst", 360, 1050, 150, p.get("word", "AUTSCH!"), clamp((u - back) / 0.35)))
                if u < back + 0.06: ex.append(("shake", 20))
            evs += [(hit, "boom_s"), (back, "boom")]
        else:  # platzt
            hit, peng = p.get("hit", 0.44), p.get("peng", 0.62)
            krone = (kx, TORLINIE - 470)
            if u < hit:
                x, y, r, q = flug(u, kick, hit, (ELFER[0], ELFER[1] - 30), krone, 46, 30, 220)
                ex.append(("ball", x, y, r, u * 30)); K["expr"] = "shock"
                K["sy"] = 1 + 0.08 * clamp((u - hit + 0.1) / 0.1)
            elif u < peng:
                K["expr"] = "shock"; K["x"] = kx; jig = 6 * math.sin(t * 50)
                ex.append(("ball", K["x"] + jig, krone[1] + 10, 30 + 4 * (u - hit) / (peng - hit) * math.sin(t * 40), 0))
                if u < hit + 0.05: ex.append(("shake", 8))
                S["expr"] = "shock"
            else:
                K["expr"] = "grin"; S["expr"] = "sad"; S["look"] = (0, -1)
                ex.append(("fetzen", K["x"], krone[1] + 10, clamp((u - peng) / 0.35)))
                ex.append(("burst", K["x"], krone[1] - 120, 160, p.get("word", "PENG!"), clamp((u - peng) / 0.35)))
                if u < peng + 0.06: ex.append(("shake", 18))
            evs += [(hit, "thud"), (peng, "boom")]
    elif art == "riegel":  # ab 1.10.0: Torwart A legt sich quer ins Tor und wird lang, der Ball prallt ab und fliegt aus dem Stadion
        S, K = V, A
        schuetze(S, u, t, kick); torwart(K, t)
        quer, hit = p.get("quer", 0.08), p.get("hit", 0.6)
        q = clamp((u - quer) / 0.15); q2 = clamp((u - quer - 0.08) / 0.2)
        K["x"] = lerp(K["x"], 540, ease_out(q)); K["rot"] = 90 * ease_out(q); K["sy"] = 1 + 0.55 * back_out(q2)
        K["y"] = TORLINIE + 10 * q; K["expr"] = "grin" if q2 > 0.5 else "angry"; K["look"] = (0, 1)
        if q > 0: K["sy"] *= 1 + 0.03 * math.sin(t * 20) * (u < hit)
        if q2 > 0.3: ex.append(("burst", 540, TORLINIE - 420, 130, p.get("word", "GURKEN-RIEGEL!"), clamp((q2 - 0.3) / 0.5)))
        prall = (560, TORLINIE - 110)
        if u < kick:
            ex.append(("ball", ELFER[0], ELFER[1] - 30, 46, 0))
        elif u < hit:
            x, y, r, _ = flug(u, kick, hit, (ELFER[0], ELFER[1] - 30), prall, 46, 32, 140)
            ex.append(("ball", x, y, r, u * 30)); S["expr"] = "grin"
        else:
            K["sx"] = 1 + 0.25 * math.exp(-(u - hit) * 25)
            x, y, r, qq = flug(u, hit, min(1.0, hit + 0.3), prall, (1000, -250), 32, 18, 500)
            if qq < 1: ex.append(("ball", x, y, r, -u * 40))
            S["expr"] = "shock"; S["look"] = (0, -1)
            ex.append(("burst", 760, 520, 160, p.get("word2", "WEG!"), clamp((u - hit) / 0.35)))
            if u < hit + 0.06: ex.append(("shake", 16))
        evs += [(quer, "whoosh"), (quer + 0.1, "boing"), (hit, "boing"), (hit + 0.01, "boom_s")]
    elif art == "bauch":  # ab 1.11.0: Ball prallt vom Bauch des Torwarts A ab und fliegt ins Publikum, wo ein Fan (p["fan"]) ihn fängt
        S, K = V, A
        schuetze(S, u, t, kick); torwart(K, t)
        hit, fang = p.get("hit", 0.45), p.get("fang", 0.68)
        K["x"] = 540 + 8 * math.sin(t * 3); K["expr"] = "grin"; K["look"] = (0, 1)
        bauch = (540, TORLINIE - 190)
        fan = p.get("fan")
        fs_ = fan.get("sc", 0.42) / 0.42 if fan else 1
        netz = (fan["x"] - 190 * fs_, fan["y"] - 250 * fs_) if fan else (1100, 300)  # wie zeichne_fan in engine.py
        if u < kick:
            ex.append(("ball", ELFER[0], ELFER[1] - 30, 46, 0))
        elif u < hit:
            x, y, r, _ = flug(u, kick, hit, (ELFER[0], ELFER[1] - 30), bauch, 46, 34, 90)
            ex.append(("ball", x, y, r, u * 30))
        else:
            K["sx"] = 1 + 0.3 * math.exp(-(u - hit) * 18) * abs(math.cos((u - hit) * 40)); K["sy"] = 1 - 0.08 * math.exp(-(u - hit) * 18)
            ex.append(("burst", 540, TORLINIE - 520, 130, p.get("word", "BAUCH-BOING!"), clamp((u - hit) / 0.3)))
            if u < hit + 0.06: ex.append(("shake", 12))
            S["expr"] = "shock"; S["look"] = (1, -1)
            if u < fang:
                x, y, r, _ = flug(u, hit, fang, bauch, netz, 34, 24, 230)
                ex.append(("ball", x, y, r, -u * 40))
        if fan and u > fang - 0.12:
            ex.append(("fan", dict(fan, ball=u >= fang), clamp((u - fang + 0.12) / 0.12)))
            if u >= fang: ex.append(("burst", netz[0] - 200, netz[1] + 30, 105, p.get("word2", "GEFANGEN!"), clamp((u - fang) / 0.3)))
        evs += [(hit, "boing"), (hit + 0.01, "boom_s"), (fang, "pop")]
    elif art == "vorbei":  # ab 1.11.0: Schütze V rollt beim Anlauf am Ball vorbei und landet selbst im Netz, Torwart A geht zur Seite
        S, K = V, A
        torwart(K, t); tor = p.get("tor", (650, TORLINIE - 220)); roll, rein = p.get("roll", 0.2), p.get("hit", 0.55)
        S["boden"] = SCHUETZE_Y; S["z"] = 1e9; evs = [(0.02, "whistle"), (roll, "whoosh")]
        ex.append(("ball", ELFER[0], ELFER[1] - 30, 46, 0))
        if u < roll:
            q = u / roll; S["x"] = lerp(130, ELFER[0] - 170, ease_in(q)); S["y"] = SCHUETZE_Y - abs(math.sin(t * 13)) * 30 * (q > 0.15)
            S["rot"] = -10 * (q > 0.3); S["expr"] = "angry"; S["look"] = (1, -1); K["expr"] = "angry"
        elif u < rein:
            q = (u - roll) / (rein - roll)
            S["x"] = lerp(ELFER[0] - 170, tor[0], q); S["y"] = lerp(SCHUETZE_Y, tor[1] + 150, q) - abs(math.sin(q * 3 * math.pi)) * 50
            S["rot"] = -q * 1080; S["sc"] *= lerp(1, 0.6, q); S["expr"] = "shock"
            if q > 0.45: S["z"] = 0
            qk = clamp(q / 0.5); K["x"] = lerp(K["x"], 300, ease_out(qk)); K["expr"] = "grin" if qk > 0.3 else "shock"; K["look"] = (1, 1)
            if q > 0.15: ex.append(("burst", ELFER[0] - 60, ELFER[1] - 300, 120, p.get("word", "VORBEI!"), clamp((q - 0.15) / 0.3)))
        else:
            q = clamp((u - rein) / 0.15)
            S["x"] = tor[0] + 20 * q; S["y"] = tor[1] + 150; S["sc"] *= 0.6; S["z"] = 0; S["expr"] = "dizzy"
            S["sx"] = 1 + 0.15 * math.exp(-(u - rein) * 20); S["rot"] = 10 * math.sin(t * 5)
            K["x"] = 300; K["expr"] = "grin"; K["look"] = (1, 0)
            ex.append(("netz", S["x"], S["y"] - 130, 190))
            ex.append(("burst", 540, 520, 180, p.get("word2", "FALSCHER BALL!"), clamp((u - rein) / 0.4)))
            if u < rein + 0.06: ex.append(("shake", 18))
        for k in range(3): evs.append((roll + (rein - roll) * (k + 0.5) / 3, "thud"))
        evs += [(rein, "boom"), (rein + 0.05, "boing")]
    else:  # selbst
        S, K = A, V
        torwart(K, t); tor = p.get("tor", (700, TORLINIE - 230)); los, rein = kick, p.get("hit", 0.55)
        S["boden"] = SCHUETZE_Y; S["z"] = 1e9
        if u < los:
            q = u / los; S["x"] = lerp(220, ELFER[0] - 60, ease_in(q)); S["y"] = SCHUETZE_Y; S["sy"] = 1 - 0.18 * q; S["expr"] = "angry"; S["look"] = (1, -1)
            K["expr"] = "shock"
        elif u < rein:
            q = (u - los) / (rein - los)
            S["x"] = lerp(ELFER[0] - 60, tor[0], q); S["y"] = lerp(SCHUETZE_Y, tor[1] + 150, q) - math.sin(q * math.pi) * 260
            S["rot"] = -q * 1440; S["sc"] *= lerp(1, 0.62, q); S["expr"] = "grin"; S["z"] = 0
            ex.append(("speed",))
            K["x"] = lerp(540, 330, ease_out(clamp(q / 0.7))); K["rot"] = 70 * ease_out(clamp(q / 0.7)); K["y"] = TORLINIE - 160 * math.sin(clamp(q / 0.7) * math.pi); K["expr"] = "shock"
        else:
            q = clamp((u - rein) / 0.15)
            S["x"] = tor[0] + 25 * q; S["y"] = tor[1] + 150 - 10 * math.sin(t * 30) * (1 - q); S["sc"] *= 0.62; S["expr"] = "grin"; S["z"] = 0
            S["sx"] = 1 + 0.15 * math.exp(-(u - rein) * 20); S["rot"] = 8 * math.sin(t * 6)
            K["x"] = 330; K["rot"] = 90; K["y"] = TORLINIE + 20; K["expr"] = "dizzy"
            ex.append(("netz", S["x"], S["y"] - 120, 170))
            ex.append(("burst", 540, 520, 200, p.get("word", "TOOOR!"), clamp((u - rein) / 0.4)))
            if u < rein + 0.06: ex.append(("shake", 22))
        evs += [(rein, "boom"), (rein + 0.05, "boing")]
    return evs

def tor_rein(u, rein, tor, ex, word="TOOOR!"):
    """Ball zappelt im Netz (ab 1.8.0)."""
    q = clamp((u - rein) / 0.15)
    ex.append(("ball", tor[0] + 20 * q, tor[1] + 40 * q, 30, 0))
    ex.append(("netz", tor[0] + 20 * q, tor[1] + 40 * q, 110))
    ex.append(("burst", 540, 520, 200, word, clamp((u - rein) / 0.4)))
    if u < rein + 0.06: ex.append(("shake", 20))


def act_elfer2(u, t, A, V, ai, p, ex):
    """Elfmeter, weitere Gags (ab 1.8.0). A = Schütze UND Punktgewinner, V = Torwart. art:
    eiern – der Ball eiert im Zickzack, Torwart springt jedes Mal in die falsche Richtung
    leer  – Torwart kullert vor Aufregung aus dem Tor, Ball rollt gemütlich ins leere Tor
    sahne – Ball platzt als Sahne in V's Gesicht (Klecks bleibt), V tappt blind, Ball im Netz
    diener – A und V verbeugen sich, A schießt, während V noch auf den Rasen guckt (ab 1.10.0; verb, verb2)
    sauer  – A guckt so sauer (Saftspritzer), dass V die Augen zukneift; A tippt den Ball an, er rollt gemütlich rein (ab 1.11.0; sauer, kneif, kick, hit)"""
    art = p.get("art", "eiern"); kick = p.get("kick", 0.28); S, K = A, V
    tor = p.get("tor", (690, TORLINIE - 200)); rein = p.get("hit", 0.62)
    evs = [(0.02, "whistle"), (kick, "pop"), (kick + 0.01, "whoosh")]
    schuetze(S, u, t, kick); torwart(K, t)
    start = (ELFER[0], ELFER[1] - 30)
    if art == "eiern":
        S["rot"] += 14 * math.sin(t * 16)  # die Schützin eiert schon beim Anlauf
        if u < kick:
            ex.append(("ball", start[0], start[1], 46, 0)); K["expr"] = "angry"
        elif u < rein:
            q = (u - kick) / (rein - kick)
            zick = math.sin(q * 3 * math.pi) * 230 * (1 - 0.5 * q)
            x = lerp(start[0], tor[0], q) + zick; y = lerp(start[1], tor[1], q) - math.sin(q * math.pi) * 140
            ex.append(("ball", x, y, lerp(46, 30, q), u * 40))
            K["x"] = 540 - zick * 1.1; K["y"] = TORLINIE - 90 * abs(math.sin(q * 3 * math.pi)); K["rot"] = -zick * 0.12
            K["expr"] = "shock"; S["expr"] = "grin"
            if q > 0.25: ex.append(("burst", 330, 1000, 120, p.get("word", "EIER-BALL!"), clamp((q - 0.25) / 0.3)))
        else:
            K["x"] = 360; K["rot"] = -80; K["y"] = TORLINIE + 20; K["expr"] = "dizzy"; S["expr"] = "grin"
            tor_rein(u, rein, tor, ex, p.get("word2", "TOOOR!"))
        for k in range(1, 4): evs.append((kick + (rein - kick) * k / 3.4, "boing"))
        evs += [(rein, "boom")]
    elif art == "leer":
        weg = p.get("weg", 0.12)
        if u > weg:  # Torwart kullert seitlich aus dem Kasten und bleibt draußen liegen
            q = clamp((u - weg) / 0.3)
            K["x"] = lerp(540, 110, ease_out(q)); K["rot"] = 540 * q; K["y"] = TORLINIE - math.sin(q * math.pi) * 60 + 30 * q
            K["expr"] = "shock" if q < 1 else "dizzy"
            if q >= 1: K["rot"] = 90 + 6 * math.sin(t * 8)
            ex.append(("burst", 200, TORLINIE - 380, 120, p.get("word", "KULLER!"), clamp((u - weg) / 0.3)))
        if u < kick:
            ex.append(("ball", start[0], start[1], 46, 0))
        elif u < rein:
            q = (u - kick) / (rein - kick)
            ex.append(("ball", lerp(start[0], tor[0], q), lerp(start[1], tor[1] + 60, q), lerp(46, 30, q), u * 12))
            S["expr"] = "grin"
        else:
            S["expr"] = "grin"; tor_rein(u, rein, (tor[0], tor[1] + 60), ex, p.get("word2", "TOR!"))
        evs += [(weg, "whoosh"), (weg + 0.3, "thud"), (rein, "boom_s")]
    elif art == "diener":  # ab 1.10.0: beide verbeugen sich, A schießt, während V noch auf den Rasen guckt
        verb, verb2 = p.get("verb", 0.03), p.get("verb2", 0.2); anl = kick - 0.08
        if u < anl:
            q = clamp((u - verb) / 0.25)
            S["x"] = ELFER[0] - 200; S["y"] = SCHUETZE_Y; S["rot"] = -32 * math.sin(math.pi * q); S["expr"] = "grin"
            if u > verb + 0.25: S["look"] = (1, -1); S["expr"] = "angry"
        elif u < kick:
            q = (u - anl) / (kick - anl); S["x"] = lerp(ELFER[0] - 200, ELFER[0] - 120, q); S["y"] = SCHUETZE_Y - abs(math.sin(t * 15)) * 30; S["rot"] = -8
        qk = clamp((u - verb2) / 0.12)
        if u < rein:  # V bleibt verbeugt und guckt auf den Rasen
            K["x"] = lerp(K["x"], 540, ease_out(qk)); K["rot"] = 28 * ease_out(qk); K["look"] = (0, 1) if qk > 0 else K["look"]
            K["sy"] *= 1 - 0.1 * qk; K["expr"] = "grin" if qk > 0 else "angry"
        else:
            K["x"] = 540; K["rot"] = 28 * (1 - clamp((u - rein) / 0.08)); K["expr"] = "shock"; K["look"] = (1, -1)
        if verb < u < kick: ex.append(("burst", 540, 520, 130, p.get("word", "VERBEUGUNG!"), clamp((u - verb) / 0.3)))
        ecke = (tor[0] + 60, TORLINIE - 60)
        if u < kick:
            ex.append(("ball", start[0], start[1], 46, 0))
        elif u < rein:
            x, y, r, _ = flug(u, kick, rein, start, ecke, 46, 30, 40)
            ex.append(("ball", x, y, r, u * 20)); S["expr"] = "grin"
        else:
            S["expr"] = "grin"; tor_rein(u, rein, ecke, ex, p.get("word2", "TOOOR!"))
        evs += [(verb + 0.1, "boing"), (verb2 + 0.05, "boing"), (rein, "boom")]
    elif art == "sauer":  # ab 1.11.0: A guckt so sauer, dass Torwart V die Augen zukneift; der Ball rollt gemütlich ins Tor
        sauer, kneif = p.get("sauer", 0.04), p.get("kneif", 0.2)
        S["x"] = ELFER[0] - 150; S["y"] = SCHUETZE_Y; S["rot"] = 0; S["look"] = (1, -1)
        if u < kick:
            q = clamp((u - sauer) / 0.15)
            S["sx"] = 1 + 0.14 * q; S["sy"] = 1 - 0.16 * q; S["rot"] = 4 * math.sin(t * 45) * q; S["expr"] = "angry"
            if u > sauer:
                ex.append(("burst", 300, 1020, 130, p.get("word", "SAUER!"), clamp((u - sauer) / 0.3)))
                ex.append(("splash", S["x"], SCHUETZE_Y - 330, clamp((u - sauer) / 0.45), (250, 228, 60)))
        else:
            q = clamp((u - kick) / 0.1); S["x"] = ELFER[0] - 150 + 40 * q; S["rot"] = -14 * math.sin(q * math.pi); S["expr"] = "grin"
        K["x"] = 540 + 5 * math.sin(t * 3)
        if kneif < u < rein:
            qk = clamp((u - kneif) / 0.08)
            K["expr"] = "angry_b"; K["sy"] *= 1 - 0.12 * qk; K["sx"] *= 1 + 0.07 * qk; K["rot"] = 3 * math.sin(t * 35) * qk; K["look"] = (0, 0)
            ex.append(("burst", 790, 560, 110, p.get("word2", "AUGEN ZU!"), clamp((u - kneif) / 0.3)))
        elif u >= rein:
            K["expr"] = "shock"; K["look"] = (1, 1)
        ecke = (tor[0] + 80, TORLINIE - 40)
        if u < kick:
            ex.append(("ball", start[0], start[1], 46, 0))
        elif u < rein:
            x, y, r, _ = flug(u, kick, rein, start, ecke, 46, 30, 0)
            ex.append(("ball", x, y, r, u * 6))
        else:
            tor_rein(u, rein, ecke, ex, p.get("word3", "TOOOR!"))
        evs = [(0.02, "whistle"), (sauer, "whoosh"), (kneif, "boing"), (kick, "pop"), (rein, "boom")]
    else:  # sahne
        hit = p.get("platsch", 0.42); gesicht = (540, TORLINIE - 200)
        if u < kick:
            ex.append(("ball", start[0], start[1], 46, 0)); K["expr"] = "angry"
        elif u < hit:
            x, y, r, q = flug(u, kick, hit, start, gesicht, 46, 34, 120)
            K["x"] = 540; ex.append(("ball", x, y, r, u * 30)); K["expr"] = "shock"
        else:
            q = clamp((u - hit) / 0.5)
            K["x"] = 540 + 70 * math.sin((u - hit) * 14) * (u < rein + 0.1); K["rot"] = 8 * math.sin(t * 11); K["expr"] = "shock"
            ex.append(("splash", K["x"], gesicht[1], clamp((u - hit) / 0.5)))
            ex.append(("klecks", K["x"], gesicht[1] + 10, int(110 * min(1, (u - hit) / 0.05 + 0.3))))
            ex.append(("burst", 540, 760, 200, p.get("word", "PLATSCH!"), clamp((u - hit) / 0.4)))
            if u < hit + 0.06: ex.append(("shake", 16))
            S["expr"] = "grin"
            boden = (tor[0] + 40, TORLINIE - 40)
            if u < rein:  # Ball plumpst runter und kullert langsam am blinden Torwart vorbei ins Netz
                q2 = (u - hit) / (rein - hit)
                if q2 < 0.12:
                    x, y, r, _ = flug(q2, 0, 0.12, gesicht, (560, TORLINIE + 10), 34, 30, 40)
                else:
                    x, y, r, _ = flug(q2, 0.12, 1, (560, TORLINIE + 10), boden, 30, 30, 0)
                ex.append(("ball", x, y, r, u * 8))
            else:
                tor_rein(u, rein, boden, ex, p.get("word2", "TOOOR!"))
        evs += [(hit, "boom_s"), (hit + 0.02, "pop"), (rein, "boom")]
    return evs


def act_schwindel(u, t, A, V, ai, p, ex):
    """Ring (ab 1.8.0): A eiert immer schneller im Kreis um V, V dreht sich mit, wird schwindelig und kippt um. A = Gewinner"""
    dr = 1 if ai == 0 else -1; hA, hV = HOME[ai], HOME[1 - ai]
    los, fall = p.get("los", 0.14), p.get("hit", 0.7); R = p.get("radius", 340); cx = p.get("mitte_x", 560)
    V["x"] = lerp(hV, cx, ease_out(clamp(u / los)))  # V geht in die Ringmitte, A kreist um V
    if u < los:
        q = ease_out(u / los); A["x"] = lerp(hA, cx - dr * R, q); A["expr"] = "grin"; V["expr"] = "angry"
    elif u < fall:
        q = (u - los) / (fall - los); ph = math.pi + 2 * math.pi * (2.2 * q * q + 0.8 * q) * (-dr)  # immer schneller
        A["x"] = cx + R * math.cos(ph); A["y"] = FLOOR - 30 - 60 * math.sin(ph); A["rot"] = 22 * math.sin(t * 14); A["expr"] = "grin"
        vorn = math.sin(ph) < 0
        A["z"] = -FLOOR + 1 if vorn else -FLOOR - 400
        A["sc"] *= 1.0 if vorn else 0.88
        V["look"] = (1 if A["x"] > V["x"] else -1, 0)
        V["rot"] = 10 * q * math.sin(t * 9); V["expr"] = "shock" if q < 0.55 else "dizzy"
        if q > 0.45: ex.append(("burst", hV, 560, 120, p.get("word", "SCHWINDELIG!"), clamp((q - 0.45) / 0.3)))
        if q > 0.6: ex.append(("speed",))
    else:
        q = clamp((u - fall) / 0.07)
        A["x"] = cx - dr * R; A["expr"] = "grin"; A["y"] = FLOOR - abs(math.sin(t * 9)) * 30
        V["rot"] = dr * 95 * ease_in(q); V["y"] = FLOOR + 45 * q; V["expr"] = "dizzy"
        if u < fall + 0.08: ex.append(("shake", 24))
        ex.append(("burst", 540, 760, 230, p.get("word2", "PLUMPS!"), clamp((u - fall) / 0.45)))
    evs = [(los + k * 0.09, "whoosh") for k in range(int((fall - los) / 0.09))]
    return evs + [(fall, "boom"), (fall + 0.05, "boing")]


def act_rutsch(u, t, A, V, ai, p, ex):
    """Rennen, Zielgerade (ab 1.9.0): V führt, wirft vor Schreck eine Sahnedose weg, die vor den eigenen Füßen landet.
    V rutscht aus und dreht sich, A läuft als Erster ins Ziel. A = Gewinner. Parameter: wurf, hit (Ausrutschen), ziel_x, word, word2"""
    vi = 1 - ai; zx = p.get("ziel_x", 820); wurf = p.get("wurf", 0.16); slip = p.get("hit", 0.42); land = slip - 0.06
    ex.append(("ziel", zx))
    px = p.get("pfuetze_x", 600)  # hier landet die Sahne
    if wurf <= u < land:  # Dose fliegt hoch und landet vor V
        q = (u - wurf) / (land - wurf)
        ex.append(("proj", lerp(560, px, q), lerp(BAHN[vi] - 330, BAHN[vi] - 20, q) - math.sin(q * math.pi) * 420, "cream"))
    if u >= land: ex.append(("puddle", px, 110, BAHN[vi]))
    if u < slip:
        lauf_pose(V, vi, t, lerp(520, px - 20, u / slip)); V["expr"] = "shock" if u > wurf - 0.06 else "grin"
    else:
        q = clamp((u - slip) / 0.35)
        lauf_pose(V, vi, t, px - 20 + 110 * ease_out(q), rennt=False)
        V["rot"] = -(1 - (1 - q) ** 2) * 630 if q < 1 else -270; V["y"] = BAHN[vi] - math.sin(q * math.pi) * 200 + 30 * q
        V["expr"] = "shock" if q < 0.5 else "dizzy"
        if u < slip + 0.07: ex.append(("shake", 16))
        ex.append(("burst", 560, 640, 150, p.get("word", "RUTSCH!"), clamp((u - slip) / 0.4)))
    zt = p.get("ziel_u", 0.86)
    lauf_pose(A, ai, t, lerp(300, zx + 90, ease_in(clamp(u / zt))) if u < zt else zx + 90, rennt=u < zt)
    A["expr"] = "angry" if u < slip else "grin"
    if u >= zt: A["y"] = BAHN[ai] - abs(math.sin(t * 9)) * 40
    if slip < u < zt: ex.append(("speed",))
    if u < zt: ex.append(("lauf",))
    else: ex.append(("burst", 540, 1080, 150, p.get("word2", "ZIEL!"), clamp((u - zt) / 0.3)))
    return [(wurf, "whoosh"), (land, "pop"), (slip, "boing"), (slip + 0.25, "thud"), (zt, "pop")]


def act_kitzeln(u, t, A, V, ai, p, ex):
    """Ring (ab 1.9.0): A zupft sich ein Haar aus und kitzelt V am Bauch, V lacht, wackelt und kippt um. A = Punktgewinner.
    Parameter: hit (Umkippen), word, word2"""
    dr = 1 if ai == 0 else -1; hA, hV = HOME[ai], HOME[1 - ai]
    zupf, kitz, fall = 0.14, 0.28, p.get("hit", 0.72)
    ax = lerp(hA, hV - dr * 390, ease_out(clamp(u / zupf)))
    A["x"] = ax; A["expr"] = "grin"
    if u < kitz:  # Haar hochhalten
        q = clamp((u - zupf) / (kitz - zupf))
        if u >= zupf: ex.append(("haar", ax + dr * 60, FLOOR - 420 - 60 * q, -dr * 60 * q))
        V["expr"] = "angry"
    elif u < fall:
        wk = math.sin(t * 38)
        ex.append(("haar", hV - dr * 230 + 25 * wk, FLOOR - 240, dr * (10 + 15 * wk)))
        V["rot"] = 9 * math.sin(t * 30); V["sy"] = 1 + 0.06 * math.sin(t * 45); V["expr"] = "grin"
        V["y"] = FLOOR - abs(math.sin(t * 20)) * 25
        ex.append(("burst", hV, 560, 130, p.get("word", "HIHIHI!"), clamp((u - kitz) / 0.3)))
    else:
        q = clamp((u - fall) / 0.12)
        V["rot"] = dr * 95 * ease_in(q); V["y"] = FLOOR + 45 * q; V["expr"] = "grin"
        V["sx"] = 1 + 0.04 * math.sin(t * 40)
        if u < fall + 0.08: ex.append(("shake", 22))
        ex.append(("burst", 540, 760, 230, p.get("word2", "PLUMPS!"), clamp((u - fall) / 0.45)))
    evs = [(0.03, "whoosh"), (zupf, "pop")] + [(kitz + k * 0.08, "pop") for k in range(int((fall - kitz) / 0.08))]
    return evs + [(fall, "boom"), (fall + 0.05, "boing")]


def act_blick(u, t, A, V, ai, p, ex):
    """Ring (ab 1.12.0): V schießt einen sauren Blick (Saftspritzer) auf A, der prallt an As Sonnenbrille ab
    und fliegt zurück – V verzieht sich sauer. A = Punktgewinner. Parameter: hit (Rückprall trifft V), word, word2"""
    dr = 1 if ai == 0 else -1; hA, hV = HOME[ai], HOME[1 - ai]
    los, prall, hit = 0.12, p.get("prall", 0.36), p.get("hit", 0.58)
    A["expr"] = "angry" if u < prall else "grin"; A["x"] = hA - dr * 30 * math.sin(clamp((u - prall) / 0.1) * math.pi)
    V["x"] = lerp(hV, hV - dr * 80, ease_out(clamp(u / los)))
    V["expr"] = "angry"; V["sy"] = 1 - 0.08 * math.sin(clamp(u / los) * math.pi)
    ya, yv = FLOOR - 390, FLOOR - 290
    for k in range(6):
        o = k * 0.025
        q1 = (u - los - o) / (prall - los)
        if 0 <= q1 < 1: ex.append(("proj", lerp(hV - dr * 160, hA + dr * 70, q1), lerp(yv, ya, q1) - math.sin(q1 * math.pi) * 40 + (k - 2.5) * 14, "juice"))
        q2 = (u - prall - o) / (hit - prall)
        if 0 <= q2 < 1: ex.append(("proj", lerp(hA + dr * 70, hV - dr * 90, q2), lerp(ya, yv, q2) - math.sin(q2 * math.pi) * 120 + (k - 2.5) * 14, "juice"))
    if prall <= u < prall + 0.14: ex.append(("burst", hA + dr * 60, 700, 120, p.get("word", "PLING!"), clamp((u - prall) / 0.25)))
    if u >= hit:
        q = clamp((u - hit) / 0.12)
        V["expr"] = "shock" if u < hit + 0.1 else "sad"
        V["sx"] = 1 - 0.22 * q + 0.05 * math.sin(t * 30) * (u < hit + 0.3); V["sy"] = 1 + 0.12 * q
        V["rot"] = dr * 8 * math.sin(t * 25) * (u < hit + 0.3)
        if u < hit + 0.08: ex.append(("shake", 16))
        ex.append(("burst", 540, 760, 220, p.get("word2", "SAUER!"), clamp((u - hit) / 0.45)))
    return [(los, "whoosh"), (prall, "pop"), (prall + 0.04, "boing"), (hit, "boom_s")]


ACTIONS = {"blick": act_blick, "rutsch": act_rutsch, "kitzeln": act_kitzeln, "elfer2": act_elfer2, "schwindel": act_schwindel, "elfer": act_elfer, "ueberholen": act_ueberholen, "huepf": act_huepf, "handtuch": act_handtuch, "bowl": act_bowl, "catapult": act_catapult, "roots": act_roots, "drop": act_drop, "kickback": act_kickback, "race": act_race, "slam": act_slam, "post": act_post, "spin": act_spin, "headbutt": act_headbutt, "clash": act_clash, "throw": act_throw, "miss": act_miss, "dash": act_dash, "propeller": act_propeller, "surf": act_surf}
