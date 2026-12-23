"""Netherworld's PEDAL page as a stomp3d scene (0.2.0): the artwork and the hardware, in the flat page's own positions.
The brushed silver pedal and its near-black OUTBOARD panel lie side by side on the desk. make_skin.py --scene exports it,
tools/stomp3d/bake.py bakes it into tools/chassis/. MIT, (c) 2026 GreasyCratez.
"""
import math
import os
import sys

from PIL import Image, ImageChops, ImageDraw, ImageFont

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(HERE, "stomp3d"))
import stomp3d  # noqa: E402
import gc_mark  # noqa: E402
import skin  # noqa: E402

K = stomp3d.K
SEMI = os.path.join(HERE, "fonts", "BarlowSemiCondensed-SemiBold.ttf")
GEO = os.path.join(HERE, "fonts", "Montserrat-SemiBold.ttf")          # the pedal's geometric print

FACE = (10, 6, 618, 616)
OUT = (658, 6, 612, 616)
STRIP = 206
K1Y, K2Y = 59, 208
KNOB, SIDE = 78, 66
NAME_DY, WIN_DY = 50, 76                 # printed name / value window centres below a knob's centre
WIN_W, WIN_H = 98, 26
ARC_R = 61                               # the channel lines beside the knobs
TOG_Y, LEG_Y, LEG_W, LEG_H = 325.5, 393, 27, 78
BAND_Y, BAND_H = 439, 28
BAND_X0, BAND_X1 = FACE[0] + 66, FACE[0] + 546
DCR_Y = 508
LED_Y, LED_R = 528, 7
FS_Y, FS, PLATE = 577, 54, 62
PRE_Y, LIVE_Y = 562, 595
COLA_X, COLB_X = 704, 900                # outboard: the Q-Link column's knobs, the touch-only column
ROW_CY = (91, 231, 366, 556)
SIG = (COLB_X + 179, 104, 354, 116)      # the signal-path screen: centre and size
EXP_Y, SAVE_Y, KEY_W, KEY_H = 232, 534, 112, 42
TRIM, TRIM_Y = 54, 366
TRIM_X = (COLB_X + 59, COLB_X + 189)

SILVER, SILVER_LO = (207, 212, 216), (186, 193, 198)
INK, INK_SOFT = (22, 23, 25), (40, 43, 47)
BLACK = (24, 23, 25)
CYAN, CYAN_DEEP, CYAN_HI = (20, 103, 158), (14, 88, 136), (112, 196, 234)
PALE = (240, 244, 246)
SLATE, SLATE_LO = (33, 37, 42), (20, 23, 27)
STEXT, SLINE = (222, 229, 234), (92, 102, 112)


def cx(col):
    return FACE[0] + STRIP // 2 + STRIP * col


def planet(d, x, y, r, top, bot, step=5.0, thin=1.3, fat=3.1):
    """The striped planet: thin stripes at the pole, heavier towards the foot; each stripe is a chord with round ends."""
    yy = -r + step * .7
    while yy < r - 1:
        t = (yy + r) / (2 * r)
        w = thin + (fat - thin) * t
        half = math.sqrt(max(0, r * r - yy * yy)) - w * .5
        if half > 1:
            d.line([(x - half, y + yy), (x + half, y + yy)], fill=(top if yy < 0 else bot) + (255,), width=w)
        yy += step


def rounded_path(pts, r, n=10):
    """A polyline with its inner corners rounded to radius r."""
    out = [pts[0]]
    for a, b, c in zip(pts, pts[1:], pts[2:]):
        la, lc = math.dist(a, b), math.dist(b, c)
        p, q = [(b[i] + (a[i] - b[i]) * r / la) for i in (0, 1)], [(b[i] + (c[i] - b[i]) * r / lc) for i in (0, 1)]
        for k in range(n + 1):
            t = k / n
            out.append(tuple((1 - t) ** 2 * p[i] + 2 * t * (1 - t) * b[i] + t * t * q[i] for i in (0, 1)))
    return out + [pts[-1]]


def build(widgets):
    """widgets = make_skin.face_widgets(): every live control in flat positions."""
    pale = dict(shape="dome", height=.29, skirt=(196, 199, 203), skirt_metal=.85, cap_color=(208, 208, 204), cap=.78, flutes=64, rough=.30, coat=.6)
    sc = stomp3d.Scene(
        slabs=[dict(id="face", rect=list(FACE), height=.95, radius=28, color=SILVER, color2=SILVER_LO, finish="brushed",
                    finish_opts=dict(metal=.50, rough=.40, bump=.30, scale=11),
                    jacks=[[-1, TOG_Y], [-1, BAND_Y + BAND_H], [1, TOG_Y], [1, BAND_Y + BAND_H]], dips=[[cx(1) - 66, cx(1) - 2], [cx(1) + 2, cx(1) + 66]]),
               dict(id="out", rect=list(OUT), height=.42, radius=22, color=SLATE, color2=SLATE_LO, finish="satin", bevel=.07)],
        styles={"pale": pale, "trim": dict(shape="spun", height=.05, skirt=(214, 176, 92), cap_color=(226, 190, 108), metal=.9, rough=.30,
                                           base=dict(size=TRIM, height=.11, color=(44, 92, 190)))})
    pr = sc.print
    d = pr.d
    # ---- the pedal: channel lines, charcoal for Dark, cyan for World
    for col, ink, a0, side in ((0, BLACK, -35, 1), (2, CYAN_DEEP, 145, -1)):
        c, lx = cx(col), cx(col) + side * ARC_R
        for ky in (K1Y, K2Y):
            d.arc([c - ARC_R - 1.3, ky - ARC_R - 1.3, c + ARC_R + 1.3, ky + ARC_R + 1.3], a0, a0 + 70, fill=ink + (255,), width=2.6)
            for a in (a0, a0 + 70):
                x, y = c + ARC_R * math.cos(math.radians(a)), ky + ARC_R * math.sin(math.radians(a))
                d.ellipse([x - 1.3, y - 1.3, x + 1.3, y + 1.3], fill=ink + (255,))
        d.line(rounded_path([(lx, K1Y), (lx, TOG_Y), (c + side * 27, TOG_Y)], 14), fill=ink + (255,), width=2.6)
        d.ellipse([lx - 4, K1Y - 4, lx + 4, K1Y + 4], fill=ink + (255,))
        d.ellipse([lx - 4, K2Y - 4, lx + 4, K2Y + 4], fill=ink + (255,))
    for col, n1, n2 in ((0, "DECAY", "MODIFY"), (1, "MIX", "TONE"), (2, "DWELL", "PRE-DELAY")):
        for n, ky in ((n1, K1Y), (n2, K2Y)):
            pr.text((cx(col), ky + NAME_DY), n, GEO, 18, INK, track=.9 if n != "PRE-DELAY" else .2)
    for t, y, side in (("MIDI", TOG_Y, -1), ("OUT", BAND_Y + BAND_H, -1), ("EXP/CV", TOG_Y, 1), ("IN", BAND_Y + BAND_H, 1)):
        pr.text((FACE[0] + 25 if side < 0 else FACE[0] + FACE[2] - 25, y), t, GEO, 19, INK, track=.8, angle=90 if side < 0 else -90)
    # the banner: NETHER on black, WORLD on cyan, bright silver letters, the striped planet in a ring of bare metal
    seam = BAND_Y + BAND_H
    d.rounded_rectangle([BAND_X0, BAND_Y, BAND_X1, seam + BAND_H], radius=5, fill=CYAN + (255,))
    d.rounded_rectangle([BAND_X0, BAND_Y, BAND_X1, seam], radius=5, fill=BLACK + (255,))
    d.rectangle([BAND_X0, seam - 8, BAND_X1, seam], fill=BLACK + (255,))
    px, r = BAND_X1 - 58, 29
    lift = Image.new("L", pr.im.size, 0)
    ld = stomp3d.ScaledDraw(lift)
    ld.rounded_rectangle([BAND_X0, BAND_Y, BAND_X1, seam + BAND_H], radius=5, fill=255)
    cut = [v * K for v in (px - r - 4.5, seam - r - 4.5, px + r + 4.5, seam + r + 4.5)]
    ImageDraw.Draw(pr.im).ellipse(cut, fill=(0, 0, 0, 0))                    # bare brushed metal round the planet
    ImageDraw.Draw(lift).ellipse(cut, fill=0)
    planet(d, px, seam, r, CYAN_DEEP, BLACK)
    pr.note("planet", (px - r, seam - r, px + r, seam + r))
    disc = Image.new("L", pr.im.size, 0)
    ImageDraw.Draw(disc).ellipse([v * K for v in (px - r - 1, seam - r - 1, px + r + 1, seam + r + 1)], fill=255)
    for t, y in (("NETHER", BAND_Y + BAND_H / 2), ("WORLD", seam + BAND_H / 2)):
        pr.text((BAND_X0 + 15, y), t, GEO, 31, PALE, track=2.0, anchor="lm")
    half = stomp3d.text_width(GEO, 70, "CHANNEL", 4.8) / 8                     # word by word: a Q-Link frame takes whole words
    for t, x, anchor in (("DUAL", -half - 20.5, "rm"), ("CHANNEL", 0, "mm"), ("REVERB", half + 20.5, "lm")):
        pr.text((cx(1) - 3 + x, DCR_Y), t, GEO, 17.5, INK_SOFT, track=.7, anchor=anchor)
    pr.text((cx(0) - 30, LED_Y - 1), "D", GEO, 19, INK, track=0)
    pr.text((cx(2) + 30, LED_Y - 1), "W", GEO, 19, INK, track=0)
    for xa, xb in ((cx(0) + PLATE / 2 + 12, cx(1) - 77), (cx(1) + 77, cx(2) - PLATE / 2 - 12)):
        d.line([(xa, FS_Y + 6), (xb, FS_Y + 6)], fill=INK_SOFT, width=1.6)
        for x in (xa, xb):
            d.ellipse([x - 3, FS_Y + 3, x + 3, FS_Y + 9], fill=INK_SOFT)
    # ---- the outboard panel: near-black, a hairline, the planet engraved tone on tone
    d.rounded_rectangle([OUT[0] + 8, OUT[1] + 8, OUT[0] + OUT[2] - 8, OUT[1] + OUT[3] - 8], radius=16, outline=SLINE + (255,), width=1.1)
    for y in range(26, 604, 8):
        d.ellipse([COLB_X - 17.1, y, COLB_X - 14.9, y + 2.2], fill=SLINE)
    gx, gy = COLB_X + 298, TRIM_Y + 12
    with pr.layer(opacity=.62) as g:
        planet(g, gx, gy, 54, (52, 92, 116), (58, 64, 72), 8.2, 2.0, 5.0)
        ghost = g.im.getchannel("A").copy()
    for cy, name in zip(ROW_CY, ("RAMP TIME", "EXPRESSION", "WIDTH", "LEVEL")):
        pr.text((COLA_X + SIDE / 2 + 11, cy - 15), name, GEO, 17.5, CYAN_HI, track=.5, anchor="lm")
    for t, y in (("SIGNAL PATH", 30), ("EXP / CV JACK", EXP_Y - 40), ("INTERNAL TRIMMERS", TRIM_Y - 48), ("PRESET SLOTS", SAVE_Y - 40)):
        pr.text((COLB_X + 2, y), t, GEO, 17.5, STEXT, track=1.5, anchor="lm")
    for i, t in enumerate(("Expression moves the knobs", "whose left-bank dips are on;", "with none on, it moves DECAY.")):
        pr.text((COLB_X + KEY_W + 18, EXP_Y + 5 + (i - 1) * 20), t, SEMI, 17.5, STEXT, track=.1, anchor="lm")
    for x, t in zip(TRIM_X, ("WET", "DRY")):
        pr.text((x, TRIM_Y + 40), t, GEO, 17.5, CYAN_HI, track=1.2)
    for i, t in enumerate(("Save what plays now; the toggle", "between the footswitches recalls it.")):
        pr.text((COLB_X + 2, SAVE_Y + 41 + i * 19), t, SEMI, 17.5, STEXT, track=.1, anchor="lm")
    pr.mark(gc_mark, COLB_X + 309, SAVE_Y - 4, 82, STEXT)
    # ---- hardware from the live table
    on_face = lambda w: w["cx"] < 640  # noqa: E731
    sc.window(*SIG, (8, 11, 14), rim=(74, 84, 94), radius=12)
    skin.scene(sc, widgets, GEO, window=lambda w: (30, 36, 42) if on_face(w) else (8, 11, 14),
               rim=lambda w: (132, 140, 146) if on_face(w) else (74, 84, 94), key=(38, 45, 52))
    pr.raise_mask(lift, 70)
    pr.raise_mask(disc, 40)
    pr.raise_mask(ghost, -45)
    return sc
