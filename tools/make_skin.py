#!/usr/bin/env python3
"""Netherworld skin: writes Plugin Skins (TUI.json, Q-Links.json, every PNG) from code, plus screen previews.

Three tabs (function keys):
  PEDAL  the pedal face as on the real enclosure (sparkle silver, charcoal print, the black and cyan name bands with
         the striped sunset circle): DECAY / MIX / DWELL, MODIFY / TONE / PRE-DELAY, the three toggles with their
         printed legends (touch a legend to select it), the D and W footswitches with their LEDs and the preset toggle.
         Dark-channel controls are tied together by charcoal arcs and lines, World-channel controls by cyan ones.
         To its right the OUTBOARD panel: what the plugin adds (ramp time, expression, width, level, the internal
         trimmers, preset save) and a lit signal-path diagram of the routing.
         Q-Links: four columns (Bank Direction "Column"), the Key 61 knob column laid on each vertical strip:
         Dark strip, centre strip, World strip, outboard column.
  DIPS   the two red dip switch banks on the pedal's top edge, upright, with the printed legends and brackets
         (Expression / Ramp Parameters, on/off, rise/fall, T/B); four Q-Link rows of four switches; notes and CC map.
  BENT   the circuit-bent board (tools/bent_board.py + tools/bent_spec.py).

One layout table drives both TUI.json and the previews (text in the previews is approximate: the MPC draws live
labels in Titillium Web).

Usage:  make_skin.py <build/params.json> <out skins dir> [--preview <dir>]
"""
import argparse
import json
import math
import os
import random
import shutil
import sys

from PIL import Image, ImageDraw, ImageFilter, ImageFont

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(os.environ.get("MPC_SDK") or os.path.join(HERE, "..", "..", ".."), "tools"))
from gen_ui import (Obj, obj, dump_json, entry, component_definition, action, knob_filmstrip_data,  # noqa: E402
                    button_data, knob_overlay_data, overlay_component)
import bent_board  # noqa: E402
import bent_spec   # noqa: E402

FONT_SEMI = os.path.join(HERE, "fonts", "BarlowSemiCondensed-SemiBold.ttf")
FONT_MED = os.path.join(HERE, "fonts", "BarlowSemiCondensed-Medium.ttf")
FONT_GEO = os.path.join(HERE, "fonts", "Montserrat-VF.ttf")   # geometric sans, close to the pedal's print

# ------------------------------------------------------------------------------------------------------------------
# Parameters: a mirror of src/nw_params.h (checked against build/params.json)
# ------------------------------------------------------------------------------------------------------------------
PARAMS = ["Level", "Decay", "Mix", "Dwell", "Modify", "Tone", "Pre-Delay", "Dark Prog", "Routing", "World Prog",
          "Dark On", "World On", "Preset",
          "Exp Mix", "Exp Dwell", "Exp Modify", "Exp Tone", "Exp PD", "Bounce", "MoTB D", "MoTB W",
          "Rise Mix", "Rise Dwell", "Rise Modify", "Rise Tone", "Rise PD", "Buffer", "Trails", "Sweep",
          "Ramp Time", "Expression", "Exp Active", "Width", "Wet Trim", "Dry Trim", "Dark Hold", "World Hold",
          "Save Left", "Save Right",
          "Alias", "Bit Drop", "Glitch", "Starve", "Crosstalk", "Howl", "Chip", "Bend"]
P = {n: i for i, n in enumerate(PARAMS)}
CHOICES = {"Dark Prog": ["Mod", "Shim", "Black"], "Routing": ["Para", "D>W", "W>D"], "World Prog": ["Hall", "Plate", "Spring"],
           "Preset": ["Left", "Live", "Right"], "Sweep": ["Bottom", "Top"], "Chip": ["D", "Both", "W"]}
for _n in ("Mix", "Dwell", "Modify", "Tone", "PD"):
    CHOICES["Rise " + _n] = ["Fall", "Rise"]
BOOLS = ["Dark On", "World On", "Exp Mix", "Exp Dwell", "Exp Modify", "Exp Tone", "Exp PD", "Bounce", "MoTB D", "MoTB W",
         "Buffer", "Trails", "Exp Active", "Dark Hold", "World Hold", "Save Left", "Save Right", "Bend"]


def H(name):
    return "Parameter %d" % P[name]


# ------------------------------------------------------------------------------------------------------------------
# Palette (sampled from the maker's product photos and the manual's panel drawing)
# ------------------------------------------------------------------------------------------------------------------
BODY_HI = (206, 212, 215)     # sparkle silver enclosure, lit top
BODY = (188, 195, 198)
BODY_LO = (166, 174, 178)
INK = (52, 52, 51)            # charcoal print
INK_SOFT = (96, 98, 100)
BAND_DARK = (43, 39, 39)      # the black name band
CYAN = (78, 172, 214)         # the cyan name band and the World channel's print
CYAN_DEEP = (44, 136, 186)
CYAN_HI = (150, 214, 240)
DIP_RED = (204, 44, 52)
DIP_RED_HI = (228, 78, 80)
DIP_RED_LO = (142, 24, 30)
SLATE_TOP, SLATE_BOT = (36, 40, 45), (22, 25, 29)   # outboard panel: anodised slate
SLATE_LINE = (84, 94, 104)
SLATE_TEXT = (214, 222, 228)
RED_LED = (255, 60, 52)
BACK_TOP, BACK_BOT = (24, 27, 31), (10, 11, 13)
W, HT = 1280, 628
SS = 4

# ------------------------------------------------------------------------------------------------------------------
# Geometry: the pedal face (left) and the outboard panel (right); four Q-Link columns
# ------------------------------------------------------------------------------------------------------------------
FACE_X, FACE_Y, FACE_W, FACE_H = 10, 6, 624, 616
STRIP = 208
KNOB = 84
K1Y, K2Y = 70, 204                 # knob centres
NAME_DY, PILL_DY = 12, 24          # printed name centre / value pill top, below the knob's bottom edge
VAL_H = 22
ARC_R = 54                         # channel arcs around the knobs
TOG, TOG_Y = 62, 334
LEG_Y, LEG_W, LEG_H = 370, 20, 58
BAND_Y, BAND_H = 438, 26
BAND_X0, BAND_X1 = FACE_X + 66, FACE_X + 548
DCR_Y = 503
LED_Y, LED = 526, 26
FS_Y, FS = 580, 60
PRE_Y, PRE_TOG = 570, 44
OUT_X, OUT_W = 652, 618
COLA_CX = 702                      # outboard column A knob centre (inside the Q-Link rows)
COLA_KNOB = 70
COLB_X = 892                       # outboard column B (touch only)
ROW_CY = [91, 231, 366, 564]       # outboard column A: knob centres, top to bottom
QPAD = 10                          # gap between a Q-Link column's frame and its controls


def cx_of(col):
    return FACE_X + STRIP // 2 + STRIP * col


def font(path, size):
    return ImageFont.truetype(path, size)


def geo(size, weight=500):
    f = ImageFont.truetype(FONT_GEO, size)
    try:
        f.set_variation_by_axes([weight])
    except Exception:
        pass
    return f


def rgba(rgb, a=255):
    return tuple(rgb) + (a,)


def argb(rgb, a=255):
    return "%02x%02x%02x%02x" % (a, rgb[0], rgb[1], rgb[2])


def mix(c1, c2, t):
    return tuple(int(round(c1[i] + (c2[i] - c1[i]) * t)) for i in range(3))


def tracked(d, xy, text, fnt, fill, track=1.5, anchor="mm"):
    """Text with letter spacing. anchor 'mm' = centred on xy, 'lm' = left edge, 'rm' = right edge."""
    widths = [d.textlength(ch, font=fnt) for ch in text]
    total = sum(widths) + track * (len(text) - 1)
    x = xy[0] - total / 2 if anchor[0] == "m" else (xy[0] - total if anchor[0] == "r" else xy[0])
    asc, desc = fnt.getmetrics()
    y = xy[1] - (asc + desc) / 2 + desc * 0.35 if anchor[1] == "m" else xy[1]
    for ch, w_ in zip(text, widths):
        d.text((x, y), ch, font=fnt, fill=fill)
        x += w_ + track
    return total


def text_img(text, fnt, fill, track=1.2, pad=3):
    """Text as an RGBA image; '>' is drawn as the pedal's small solid triangle."""
    tmp = ImageDraw.Draw(Image.new("RGBA", (4, 4)))
    asc, desc = fnt.getmetrics()
    cap = asc * 0.72
    pieces = []
    for ch in text:
        pieces.append((ch, cap * 0.75 if ch == ">" else tmp.textlength(ch, font=fnt)))
    total = int(sum(w for _, w in pieces) + track * (len(text) - 1)) + 2 * pad
    im = Image.new("RGBA", (total, asc + desc + 2 * pad), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    x = pad
    for ch, w_ in pieces:
        if ch == ">":
            yb = pad + asc - 1
            d.polygon([(x, yb - cap * 0.85), (x + w_, yb - cap * 0.425), (x, yb)], fill=fill)
        else:
            d.text((x, pad), ch, font=fnt, fill=fill)
        x += w_ + track
    return im


def rotated_text(text, fnt, fill, track=1.2, ccw=True):
    im = text_img(text, fnt, fill, track)
    return im.rotate(90 if ccw else -90, expand=True, resample=Image.BICUBIC)


def downsample(im, w, h):
    return im.resize((w, h), Image.LANCZOS)


def radial(size, inner, outer, centre=(0.5, 0.5), power=1.0):
    im = Image.new("RGB", (size, size))
    px = im.load()
    cx, cy = centre[0] * size, centre[1] * size
    r = size / 2
    for y in range(size):
        for x in range(size):
            t = min(1.0, math.hypot(x - cx, y - cy) / r) ** power
            px[x, y] = mix(inner, outer, t)
    return im


def linear(w, h, c1, c2, angle_deg=90):
    """Linear gradient; 90 = top to bottom, 0 = left to right."""
    a = math.radians(angle_deg)
    dx, dy = math.cos(a), math.sin(a)
    proj = [x * dx + y * dy for x, y in ((0, 0), (w, 0), (0, h), (w, h))]
    lo, hi = min(proj), max(proj)
    if abs(dx) < 1e-6:   # vertical: one row at a time (fast)
        im = Image.new("RGB", (w, h))
        d = ImageDraw.Draw(im)
        for y in range(h):
            d.line([(0, y), (w, y)], fill=mix(c1, c2, (y * dy - lo) / (hi - lo)))
        return im
    im = Image.new("RGB", (w, h))
    px = im.load()
    for y in range(h):
        for x in range(w):
            px[x, y] = mix(c1, c2, (x * dx + y * dy - lo) / (hi - lo))
    return im


def circle_mask(size, r, cx=None, cy=None):
    m = Image.new("L", (size, size), 0)
    cx = size / 2 if cx is None else cx
    cy = size / 2 if cy is None else cy
    ImageDraw.Draw(m).ellipse([cx - r, cy - r, cx + r, cy + r], fill=255)
    return m


def sparkle(w, h, top, bot, seed=7, density=0.14):
    """The pedal's metal-flake silver: a vertical gradient with fine bright and dark flakes (kept subtle)."""
    base = linear(w, h, top, bot, 90).convert("RGBA")
    fl = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    px = fl.load()
    rnd = random.Random(seed)
    for _ in range(int(w * h * density)):
        x, y = rnd.randrange(w), rnd.randrange(h)
        if rnd.random() < 0.55:
            px[x, y] = (255, 255, 255, rnd.randrange(14, 46))
        else:
            px[x, y] = (40, 44, 48, rnd.randrange(10, 30))
    return Image.alpha_composite(base, fl)


# ------------------------------------------------------------------------------------------------------------------
# Hardware pieces
# ------------------------------------------------------------------------------------------------------------------
def knob_strip(size, frames=127, sweep=300.0):
    """The pedal's knob from above: knurled aluminium skirt, a white domed cap, a thick charcoal pointer line."""
    big = size * SS
    c, cy = big / 2, big * 0.48
    base = Image.new("RGBA", (big, big), (0, 0, 0, 0))
    sh = Image.new("RGBA", (big, big), (0, 0, 0, 0))
    ImageDraw.Draw(sh).ellipse([big * 0.06, big * 0.10, big * 0.96, big * 1.0], fill=(20, 24, 28, 120))
    base = Image.alpha_composite(base, sh.filter(ImageFilter.GaussianBlur(big * 0.035)))
    rim_r = big * 0.46
    rim = linear(big, big, (236, 238, 240), (120, 124, 128), 55)
    base.paste(rim, (0, 0), circle_mask(big, rim_r, c, cy))
    d = ImageDraw.Draw(base)
    for k in range(72):                       # knurl: fine alternating ridges around the skirt
        a = 2 * math.pi * k / 72
        r0, r1 = rim_r * 0.80, rim_r * 0.985
        lit = math.cos(a + 2.4)
        col = (255, 255, 255, int(70 + 60 * max(0, lit))) if k % 2 else (60, 64, 70, int(60 + 50 * max(0, -lit)))
        d.line([(c + math.cos(a) * r0, cy + math.sin(a) * r0), (c + math.cos(a) * r1, cy + math.sin(a) * r1)], fill=col, width=SS)
    d.ellipse([c - rim_r, cy - rim_r, c + rim_r, cy + rim_r], outline=(96, 100, 106, 230), width=int(SS * 1.2))
    top_r = big * 0.355
    top = radial(big, (252, 252, 250), (206, 206, 204), centre=(0.40, 0.36), power=0.9)
    base.paste(top, (0, 0), circle_mask(big, top_r, c, cy))
    d = ImageDraw.Draw(base)
    d.ellipse([c - top_r, cy - top_r, c + top_r, cy + top_r], outline=(150, 150, 148, 200), width=int(SS * 1.0))
    d.arc([c - top_r - SS * 2, cy - top_r - SS * 2, c + top_r + SS * 2, cy + top_r + SS * 2], 200, 340, fill=(255, 255, 255, 120), width=SS * 2)
    strip = Image.new("RGBA", (size, size * frames), (0, 0, 0, 0))
    for fi in range(frames):
        v = fi / (frames - 1)
        ang = math.radians(-90 - sweep / 2 + sweep * v)
        im = base.copy()
        dd = ImageDraw.Draw(im)
        p0 = (c + math.cos(ang) * top_r * 0.10, cy + math.sin(ang) * top_r * 0.10)
        p1 = (c + math.cos(ang) * top_r * 0.96, cy + math.sin(ang) * top_r * 0.96)
        w_ = int(big * 0.062)
        dd.line([p0, p1], fill=rgba(INK), width=w_)
        for p in (p0, p1):
            dd.ellipse([p[0] - w_ / 2, p[1] - w_ / 2, p[0] + w_ / 2, p[1] + w_ / 2], fill=rgba(INK))
        strip.paste(downsample(im, size, size), (0, fi * size))
    return strip


def trimpot_strip(size, frames=127, sweep=270.0):
    """An internal cermet trimmer from above: blue square body, brass rotor with a screwdriver slot."""
    big = size * SS
    c = big / 2
    base = Image.new("RGBA", (big, big), (0, 0, 0, 0))
    sh = Image.new("RGBA", (big, big), (0, 0, 0, 0))
    ImageDraw.Draw(sh).rounded_rectangle([big * 0.12, big * 0.16, big * 0.96, big * 1.0], radius=big * 0.08, fill=(0, 0, 0, 140))
    base = Image.alpha_composite(base, sh.filter(ImageFilter.GaussianBlur(big * 0.03)))
    body = linear(big, big, (70, 120, 220), (24, 60, 150), 60)
    m = Image.new("L", (big, big), 0)
    ImageDraw.Draw(m).rounded_rectangle([big * 0.08, big * 0.08, big * 0.92, big * 0.92], radius=big * 0.08, fill=255)
    base.paste(body, (0, 0), m)
    d = ImageDraw.Draw(base)
    d.rounded_rectangle([big * 0.08, big * 0.08, big * 0.92, big * 0.92], radius=big * 0.08, outline=(14, 30, 80, 255), width=SS)
    rr = big * 0.30
    rot = linear(big, big, (250, 226, 150), (170, 130, 60), 50)
    base.paste(rot, (0, 0), circle_mask(big, rr, c, c))
    d = ImageDraw.Draw(base)
    d.ellipse([c - rr, c - rr, c + rr, c + rr], outline=(110, 80, 30, 255), width=SS)
    strip = Image.new("RGBA", (size, size * frames), (0, 0, 0, 0))
    for fi in range(frames):
        v = fi / (frames - 1)
        ang = math.radians(-90 - sweep / 2 + sweep * v)
        im = base.copy()
        dd = ImageDraw.Draw(im)
        dx, dy = math.cos(ang) * rr * 0.92, math.sin(ang) * rr * 0.92
        dd.line([(c - dx, c - dy), (c + dx, c + dy)], fill=(70, 46, 14, 255), width=int(big * 0.07))
        dd.ellipse([c + dx * 0.9 - big * 0.035, c + dy * 0.9 - big * 0.035, c + dx * 0.9 + big * 0.035, c + dy * 0.9 + big * 0.035],
                   fill=(255, 255, 255, 220))
        strip.paste(downsample(im, size, size), (0, fi * size))
    return strip


def chrome(big, r, cx, cy, light=(245, 245, 248), dark=(120, 118, 124)):
    layer = Image.new("RGBA", (big, big), (0, 0, 0, 0))
    g = linear(big, big, light, dark, 60)
    layer.paste(g, (0, 0), circle_mask(big, r, cx, cy))
    return layer


def hex_points(cx, cy, r, rot=0.0):
    return [(cx + r * math.cos(math.radians(60 * k + rot)), cy + r * math.sin(math.radians(60 * k + rot))) for k in range(6)]


def toggle_strip(size, positions):
    """Mini toggle seen from above: chrome hex nut and collar, the bat lever with a black tip (as on the pedal).
    positions: lever direction per frame: -1 left, 0 centre (pointing at you), 1 right."""
    big = size * SS
    c = big / 2
    base = Image.new("RGBA", (big, big), (0, 0, 0, 0))
    sh = Image.new("RGBA", (big, big), (0, 0, 0, 0))
    ImageDraw.Draw(sh).polygon(hex_points(c + SS * 2, c + SS * 4, big * 0.34, 30), fill=(20, 24, 28, 110))
    base = Image.alpha_composite(base, sh.filter(ImageFilter.GaussianBlur(SS * 3)))
    nut = linear(big, big, (236, 236, 240), (122, 120, 128), 50)
    m = Image.new("L", (big, big), 0)
    ImageDraw.Draw(m).polygon(hex_points(c, c, big * 0.34, 30), fill=255)
    base.paste(nut, (0, 0), m)
    d = ImageDraw.Draw(base)
    d.polygon(hex_points(c, c, big * 0.34, 30), outline=(90, 88, 96, 255), width=SS)
    base = Image.alpha_composite(base, chrome(big, big * 0.21, c, c, (214, 214, 220), (90, 88, 96)))
    d = ImageDraw.Draw(base)
    d.ellipse([c - big * 0.13, c - big * 0.13, c + big * 0.13, c + big * 0.13], fill=(40, 36, 44, 255))
    strip = Image.new("RGBA", (size, size * len(positions)), (0, 0, 0, 0))
    for fi, pos in enumerate(positions):
        im = base.copy()
        dd = ImageDraw.Draw(im)
        tip = (c + pos * big * 0.30, c)
        if pos:
            for k in range(14, 0, -1):
                t = k / 14
                w_ = big * (0.07 + 0.035 * (1 - t))
                px_ = c + (tip[0] - c) * t
                col = mix((248, 248, 250), (130, 128, 136), 0.25 + 0.5 * (1 - t))
                dd.ellipse([px_ - w_, c - w_, px_ + w_, c + w_], fill=rgba(col))
            rr = big * 0.105
            dd.ellipse([tip[0] - rr, tip[1] - rr, tip[0] + rr, tip[1] + rr], fill=(26, 26, 28, 255), outline=(8, 8, 10, 255), width=SS)
            dd.ellipse([tip[0] - big * 0.06, tip[1] - big * 0.07, tip[0] + big * 0.0, tip[1] - big * 0.02], fill=(120, 120, 126, 200))
        else:
            rr = big * 0.12
            dd.ellipse([c - rr, c - rr, c + rr, c + rr], fill=(26, 26, 28, 255), outline=(8, 8, 10, 255), width=SS)
            dd.ellipse([c - big * 0.06, c - big * 0.08, c + big * 0.01, c - big * 0.02], fill=(130, 130, 136, 210))
        strip.paste(downsample(im, size, size), (0, fi * size))
    return strip


def stomp(size, pressed=False):
    """3PDT footswitch from above: dark square bezel (as on the pedal), chrome ring and domed cap."""
    big = size * SS
    c = big / 2
    im = Image.new("RGBA", (big, big), (0, 0, 0, 0))
    sh = Image.new("RGBA", (big, big), (0, 0, 0, 0))
    ImageDraw.Draw(sh).rounded_rectangle([big * 0.06, big * 0.10, big * 0.98, big * 1.0], radius=big * 0.16, fill=(10, 12, 14, 140))
    im = Image.alpha_composite(im, sh.filter(ImageFilter.GaussianBlur(big * 0.03)))
    d = ImageDraw.Draw(im)
    d.rounded_rectangle([big * 0.04, big * 0.04, big * 0.96, big * 0.96], radius=big * 0.16, fill=(30, 30, 32, 255))
    im = Image.alpha_composite(im, chrome(big, big * 0.40, c, c, (238, 238, 242), (96, 94, 102)))
    d = ImageDraw.Draw(im)
    d.ellipse([c - big * 0.40, c - big * 0.40, c + big * 0.40, c + big * 0.40], outline=(70, 68, 76, 255), width=SS)
    capr = big * (0.29 if not pressed else 0.275)
    im = Image.alpha_composite(im, chrome(big, capr, c, c + (SS * 2 if pressed else 0), (252, 252, 254), (140, 138, 146)))
    d = ImageDraw.Draw(im)
    for k, a in enumerate((0.24, 0.17)):
        d.ellipse([c - big * a, c - big * a, c + big * a, c + big * a], outline=(150, 148, 156, 160 - 40 * k), width=SS)
    d.ellipse([c - big * 0.15, c - big * 0.20, c - big * 0.02, c - big * 0.10], fill=(255, 255, 255, 170))
    return downsample(im, size, size)


def led_img(size, col):
    """LED in a black bezel; col None = dark."""
    big = size * SS
    c = big / 2
    im = Image.new("RGBA", (big, big), (0, 0, 0, 0))
    if col:
        glow = Image.new("RGBA", (big, big), (0, 0, 0, 0))
        ImageDraw.Draw(glow).ellipse([c - big * 0.5, c - big * 0.5, c + big * 0.5, c + big * 0.5], fill=rgba(col, 160))
        im = Image.alpha_composite(im, glow.filter(ImageFilter.GaussianBlur(big * 0.10)))
    d = ImageDraw.Draw(im)
    d.ellipse([c - big * 0.30, c - big * 0.30, c + big * 0.30, c + big * 0.30], fill=(30, 30, 32, 255), outline=(120, 122, 126, 255), width=SS)
    lens = col if col else (58, 30, 30)
    d.ellipse([c - big * 0.19, c - big * 0.19, c + big * 0.19, c + big * 0.19], fill=rgba(lens))
    if col:
        d.ellipse([c - big * 0.10, c - big * 0.10, c + big * 0.10, c + big * 0.10], fill=rgba(mix(col, (255, 255, 255), 0.6)))
    d.ellipse([c - big * 0.11, c - big * 0.14, c - big * 0.02, c - big * 0.07], fill=(255, 255, 255, 140))
    return downsample(im, size, size)


def led_strip(size, colours):
    strip = Image.new("RGBA", (size, size * len(colours)), (0, 0, 0, 0))
    for fi, col in enumerate(colours):
        strip.paste(led_img(size, col), (0, fi * size))
    return strip


def legend_button(text, on, w, h, colour, text_off=INK, size=12):
    """A toggle legend, printed rotated (reads bottom to top) like the pedal; selected = a filled pill."""
    big = Image.new("RGBA", (w * SS, h * SS), (0, 0, 0, 0))
    if on:
        d = ImageDraw.Draw(big)
        d.rounded_rectangle([SS, SS, w * SS - SS, h * SS - SS], radius=(w * SS) // 2 - SS, fill=rgba(colour, 240))
    t = rotated_text(text, geo(size * SS, 560 if on else 500), (255, 255, 255, 255) if on else rgba(text_off), track=SS * 0.8)
    big.alpha_composite(t, ((w * SS - t.width) // 2, (h * SS - t.height) // 2))
    return downsample(big, w, h)


def small_button(text, on, w, h, colour, text_off=INK, size=12):
    big = Image.new("RGBA", (w * SS, h * SS), (0, 0, 0, 0))
    d = ImageDraw.Draw(big)
    if on:
        d.rounded_rectangle([SS, SS, w * SS - SS, h * SS - SS], radius=(h * SS) // 2 - SS, fill=rgba(colour, 240))
    tracked(d, (w * SS / 2, h * SS / 2), text, geo(size * SS, 560), (255, 255, 255, 255) if on else rgba(text_off), track=SS)
    return downsample(big, w, h)


def pill_button(text, on, w, h, colour, dark_bg=True):
    big = Image.new("RGBA", (w * SS, h * SS), (0, 0, 0, 0))
    d = ImageDraw.Draw(big)
    d.rounded_rectangle([SS, SS, w * SS - SS, h * SS - SS], radius=h * SS / 2 - SS,
                        fill=rgba(colour) if on else ((255, 255, 255, 18) if dark_bg else (0, 0, 0, 30)), outline=rgba(colour), width=int(SS * 2))
    tracked(d, (w * SS / 2, h * SS / 2), text, geo(int(h * SS * 0.36), 600),
            rgba(BAND_DARK) if on else rgba(colour), track=SS * 1.2)
    return downsample(big, w, h)


def dip_switch(on, w, h):
    """One slot of a red dip block: a dark recess with a white slider (ON = slider up, as printed on the pedal)."""
    big = Image.new("RGBA", (w * SS, h * SS), (0, 0, 0, 0))
    d = ImageDraw.Draw(big)
    bw, bh = w * SS, h * SS
    d.rounded_rectangle([0, 0, bw - 1, bh - 1], radius=SS * 3, fill=rgba(DIP_RED_LO))
    d.rounded_rectangle([SS * 2, SS * 2, bw - SS * 2, bh - SS * 2], radius=SS * 2, fill=(96, 14, 18, 255))
    sh = int(bh * 0.46)
    y0 = SS * 3 if on else bh - SS * 3 - sh
    d.rounded_rectangle([SS * 4, y0 + SS * 2, bw - SS * 4, y0 + sh + SS * 2], radius=SS * 2, fill=(50, 6, 8, 170))
    d.rounded_rectangle([SS * 4, y0, bw - SS * 4, y0 + sh], radius=SS * 2, fill=(250, 248, 246, 255))
    for k in range(3):
        yy = y0 + sh * (0.30 + 0.18 * k)
        d.line([(SS * 8, yy), (bw - SS * 8, yy)], fill=(206, 202, 202, 255), width=SS)
    return downsample(big, w, h)


# ------------------------------------------------------------------------------------------------------------------
# Backgrounds
# ------------------------------------------------------------------------------------------------------------------
def backdrop():
    return linear(W, HT, BACK_TOP, BACK_BOT, 90).convert("RGBA")


def body_shadow(im, x0, y0, w, h, radius):
    sh = Image.new("RGBA", im.size, (0, 0, 0, 0))
    ImageDraw.Draw(sh).rounded_rectangle([x0 + 3, y0 + 6, x0 + w + 3, y0 + h + 6], radius=radius, fill=(0, 0, 0, 140))
    im.alpha_composite(sh.filter(ImageFilter.GaussianBlur(7)))


def paste_rounded(im, layer, x0, y0, radius, outline, hl=40):
    w, h = layer.size
    m = Image.new("L", (w, h), 0)
    ImageDraw.Draw(m).rounded_rectangle([0, 0, w - 1, h - 1], radius=radius, fill=255)
    im.paste(layer, (x0, y0), m)
    d = ImageDraw.Draw(im, "RGBA")
    d.rounded_rectangle([x0, y0, x0 + w - 1, y0 + h - 1], radius=radius, outline=rgba(outline, 220), width=2)
    d.rounded_rectangle([x0 + 3, y0 + 3, x0 + w - 4, y0 + h - 4], radius=radius - 3, outline=(255, 255, 255, hl), width=1)


def jack_stub(d, x, y, side):
    """A 1/4" jack nut poking out of the enclosure side (side -1 left, 1 right)."""
    x0, x1 = (x - 12, x + 2) if side < 0 else (x - 2, x + 12)
    for k in range(6):
        t = k / 5
        col = mix((228, 230, 234), (110, 112, 118), abs(t - 0.35))
        d.rectangle([x0, y - 20 + k * 7, x1, y - 14 + k * 7], fill=rgba(col))
    d.rectangle([x0, y - 20, x1, y + 22], outline=(70, 72, 78, 255), width=1)


def sunset_circle(r):
    """The striped circle at the end of the name bands: cyan stripes over the black band, black ones over the cyan."""
    big = r * 2 * SS
    im = Image.new("RGBA", (big, big), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    d.ellipse([0, 0, big - 1, big - 1], fill=rgba(BODY))
    y, k = 0.0, 0
    while y < big:
        t = y / big
        thick = SS * (1.2 + 3.0 * t)
        gap = SS * (3.6 - 1.4 * t)
        col = CYAN if t < 0.5 else BAND_DARK
        d.rectangle([0, y, big, y + thick], fill=rgba(col))
        y += thick + gap
        k += 1
    m = circle_mask(big, big / 2 - 1)
    out = Image.new("RGBA", (big, big), (0, 0, 0, 0))
    out.paste(im, (0, 0), m)
    return downsample(out, r * 2, r * 2)


def draw_face(im):
    x0, y0, w, h = FACE_X, FACE_Y, FACE_W, FACE_H
    d = ImageDraw.Draw(im, "RGBA")
    # side jacks first (behind the enclosure edge)
    for y in (TOG_Y, BAND_Y + BAND_H):
        jack_stub(d, x0, y, -1)
        jack_stub(d, x0 + w, y, 1)
    body_shadow(im, x0, y0, w, h, 28)
    paste_rounded(im, sparkle(w, h, BODY_HI, BODY_LO), x0, y0, 28, (120, 126, 130))
    d = ImageDraw.Draw(im, "RGBA")
    # the red dip blocks peeking over the top edge
    for xx in (cx_of(1) - 66, cx_of(1) + 2):
        d.rounded_rectangle([xx, y0 - 5, xx + 64, y0 + 3], radius=2, fill=rgba(DIP_RED))
    # channel arcs and lines: Dark (charcoal) on the right of DECAY / MODIFY, World (cyan) on the left of DWELL / PRE-DELAY
    for col, colr, a0, a1, side in ((0, BAND_DARK, -42, 42, 1), (2, CYAN_DEEP, 138, 222, -1)):
        cx = cx_of(col)
        for ky in (K1Y, K2Y):
            d.arc([cx - ARC_R, ky - ARC_R, cx + ARC_R, ky + ARC_R], a0, a1, fill=rgba(colr), width=2)
        lx = cx + side * ARC_R
        d.line([(lx, K1Y), (lx, TOG_Y)], fill=rgba(colr), width=2)
        d.line([(lx, TOG_Y), (cx + side * (TOG // 2 - 4), TOG_Y)], fill=rgba(colr), width=2)
    # printed names
    lab = geo(17, 520)
    for col, n1, n2 in ((0, "DECAY", "MODIFY"), (1, "MIX", "TONE"), (2, "DWELL", "PRE-DELAY")):
        cx = cx_of(col)
        tracked(d, (cx, K1Y + KNOB // 2 + NAME_DY), n1, lab, rgba(INK), track=1.2)
        tracked(d, (cx, K2Y + KNOB // 2 + NAME_DY), n2, lab, rgba(INK), track=1.2)
    # jack names, rotated along the edges
    jf = geo(13, 520)
    for text, y, side in (("MIDI", TOG_Y, -1), ("OUT", BAND_Y + BAND_H, -1), ("EXP/CV", TOG_Y, 1), ("IN", BAND_Y + BAND_H, 1)):
        t = rotated_text(text, jf, rgba(INK), track=1.2, ccw=side < 0)
        xx = x0 + 18 if side < 0 else x0 + w - 18 - t.width
        im.alpha_composite(t, (int(xx), int(y - t.height / 2)))
    d = ImageDraw.Draw(im, "RGBA")
    # name bands: NETHER on black, WORLD on cyan, letters knocked out to the enclosure silver; the striped circle
    cr = 31
    ccx = BAND_X1 - 52
    ccy = BAND_Y + BAND_H
    d.rectangle([BAND_X0, BAND_Y, BAND_X1, BAND_Y + BAND_H - 1], fill=rgba(BAND_DARK))
    d.rectangle([BAND_X0, BAND_Y + BAND_H, BAND_X1, BAND_Y + 2 * BAND_H - 1], fill=rgba(CYAN))
    lf = geo(30, 640)
    for text, yy in (("NETHER", BAND_Y + BAND_H / 2), ("WORLD", BAND_Y + BAND_H * 1.5)):
        tracked(d, (BAND_X0 + 22, yy + 1), text, lf, rgba(BODY_HI), track=2.0, anchor="lm")
    # a halo of body colour around the circle, then the circle
    d.ellipse([ccx - cr - 4, ccy - cr - 4, ccx + cr + 4, ccy + cr + 4], fill=rgba(BODY))
    im.alpha_composite(sunset_circle(cr), (ccx - cr, ccy - cr))
    d = ImageDraw.Draw(im, "RGBA")
    tracked(d, (cx_of(1), DCR_Y), "DUAL  CHANNEL  REVERB", geo(12, 520), rgba(INK_SOFT), track=3.6)
    # D and W by their LEDs; the line between the footswitches with the crate in the middle
    lf2 = geo(15, 560)
    tracked(d, (cx_of(0) - 30, LED_Y), "D", lf2, rgba(INK), track=0)
    tracked(d, (cx_of(2) + 30, LED_Y), "W", lf2, rgba(INK), track=0)
    for xa, xb in ((cx_of(0) + FS // 2 + 10, cx_of(1) - 64), (cx_of(1) + 64, cx_of(2) - FS // 2 - 10)):
        d.line([(xa, FS_Y + 8), (xb, FS_Y + 8)], fill=rgba(INK_SOFT), width=1)
        for xx in (xa, xb):
            d.ellipse([xx - 2, FS_Y + 6, xx + 2, FS_Y + 10], fill=rgba(INK_SOFT))


def draw_outboard(im):
    x0, y0, w, h = OUT_X, FACE_Y, OUT_W, FACE_H
    body_shadow(im, x0, y0, w, h, 22)
    paste_rounded(im, linear(w, h, SLATE_TOP, SLATE_BOT, 90).convert("RGBA"), x0, y0, 22, SLATE_LINE, hl=22)
    d = ImageDraw.Draw(im, "RGBA")
    # column A names (the Q-Link column)
    nf = geo(14, 560)
    for cy, name in zip(ROW_CY, ("RAMP TIME", "EXPRESSION", "WIDTH", "LEVEL")):
        tracked(d, (COLA_CX + COLA_KNOB // 2 + 12, cy - 15), name, nf, rgba(CYAN), track=1.4, anchor="lm")
    # a thin rule between the Q-Link column and the touch-only column
    for yy in range(26, HT - 20, 7):
        d.ellipse([COLB_X - 12, yy, COLB_X - 10, yy + 2], fill=rgba(SLATE_LINE, 150))
    cap = geo(13, 560)
    small = font(FONT_MED, 15)
    tracked(d, (COLB_X + 4, 30), "SIGNAL PATH", cap, rgba(SLATE_TEXT), track=2.2, anchor="lm")
    tracked(d, (COLB_X + 4, 190), "EXP / CV JACK", cap, rgba(SLATE_TEXT), track=2.2, anchor="lm")
    for i, t in enumerate(("Expression moves the knobs", "whose left-bank dips are on;", "with none on, it moves DECAY.")):
        d.text((COLB_X + 176, 208 + i * 17), t, font=small, fill=rgba(SLATE_TEXT, 200))
    tracked(d, (COLB_X + 4, 314), "INTERNAL TRIMMERS", cap, rgba(SLATE_TEXT), track=2.2, anchor="lm")
    for cx, t in ((TRIM_X[0], "WET"), (TRIM_X[1], "DRY")):
        tracked(d, (cx, TRIM_Y + TRIM // 2 + 12), t, geo(12, 560), rgba(CYAN), track=1.6)
    tracked(d, (COLB_X + 4, 500), "PRESET SLOTS", cap, rgba(SLATE_TEXT), track=2.2, anchor="lm")
    for i, t in enumerate(("Save what plays now; the toggle", "between the footswitches recalls it.")):
        d.text((COLB_X + 4, 568 + i * 17), t, font=small, fill=rgba(SLATE_TEXT, 190))


TRIM, TRIM_Y = 54, 368
TRIM_X = (COLB_X + 60, COLB_X + 190)
SIG_X, SIG_Y, SIG_W, SIG_H = COLB_X, 46, 366, 116


def draw_pedal_tab():
    im = backdrop()
    draw_face(im)
    draw_outboard(im)
    return im


# --- signal path diagram (outboard, touch-free; lit by the routing and the footswitches) ---------------------------
def sig_layout(r):
    """Box rectangles (D, W) and line polylines for routing r (0 PARA, 1 D>W, 2 W>D), in diagram coordinates."""
    bw, bh = 92, 34
    mid = SIG_H // 2
    if r == 0:
        dbox = (120, 10, 120 + bw, 10 + bh)
        wbox = (120, SIG_H - 10 - bh, 120 + bw, SIG_H - 10)
        dy, wy = 10 + bh // 2, SIG_H - 10 - bh // 2
        lines = [[(44, mid), (84, mid)], [(84, mid), (96, dy), (120, dy)], [(84, mid), (96, wy), (120, wy)],
                 [(120 + bw, dy), (256, dy), (268, mid)], [(120 + bw, wy), (256, wy), (268, mid)], [(268, mid), (312, mid)]]
    else:
        a = (70, mid - bh // 2, 70 + bw, mid + bh // 2)
        b = (196, mid - bh // 2, 196 + bw, mid + bh // 2)
        dbox, wbox = (a, b) if r == 1 else (b, a)
        lines = [[(44, mid), (70, mid)], [(70 + bw, mid), (196, mid)], [(196 + bw, mid), (312, mid)]]
    return dbox, wbox, lines


def sig_base(r):
    im = Image.new("RGBA", (SIG_W * SS, SIG_H * SS), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    dbox, wbox, lines = sig_layout(r)
    for ln in lines:
        d.line([(x * SS, y * SS) for x, y in ln], fill=rgba(SLATE_LINE), width=SS * 2, joint="curve")
    f = geo(13 * SS, 560)
    tracked(d, (20 * SS, SIG_H // 2 * SS), "IN", f, rgba(SLATE_TEXT, 200), track=SS)
    tracked(d, (338 * SS, SIG_H // 2 * SS), "OUT", f, rgba(SLATE_TEXT, 200), track=SS)
    for box, name in ((dbox, "DARK"), (wbox, "WORLD")):
        bx = [v * SS for v in box]
        d.rounded_rectangle(bx, radius=8 * SS, fill=(255, 255, 255, 10), outline=rgba(SLATE_LINE), width=SS * 2)
        tracked(d, ((bx[0] + bx[2]) / 2, (bx[1] + bx[3]) / 2), name, f, rgba(SLATE_LINE), track=SS * 1.5)
    return downsample(im, SIG_W, SIG_H)


def sig_lit(r, which):
    im = Image.new("RGBA", (SIG_W * SS, SIG_H * SS), (0, 0, 0, 0))
    dbox, wbox, _ = sig_layout(r)
    box = dbox if which == "D" else wbox
    fill, txt, name = ((BAND_DARK, BODY_HI, "DARK") if which == "D" else (CYAN, (255, 255, 255), "WORLD"))
    bx = [v * SS for v in box]
    glow = Image.new("RGBA", im.size, (0, 0, 0, 0))
    ImageDraw.Draw(glow).rounded_rectangle([bx[0] - 6 * SS, bx[1] - 6 * SS, bx[2] + 6 * SS, bx[3] + 6 * SS], radius=12 * SS,
                                           fill=rgba(CYAN if which == "W" else (150, 156, 164), 90))
    im = Image.alpha_composite(im, glow.filter(ImageFilter.GaussianBlur(4 * SS)))
    d = ImageDraw.Draw(im)
    d.rounded_rectangle(bx, radius=8 * SS, fill=rgba(fill), outline=rgba(CYAN_HI if which == "W" else (150, 156, 164)), width=SS * 2)
    tracked(d, ((bx[0] + bx[2]) / 2, (bx[1] + bx[3]) / 2), name, geo(13 * SS, 640), rgba(txt), track=SS * 1.5)
    return downsample(im, SIG_W, SIG_H)


# --- DIPS ----------------------------------------------------------------------------------------------------------
DIP_W, DIP_H, DIP_PITCH = 40, 88, 50
DIP_Y = 150
BLOCK_W = 8 * DIP_PITCH + 16
BLOCK_X = [(W - 2 * BLOCK_W - 6) // 2, (W - 2 * BLOCK_W - 6) // 2 + BLOCK_W + 6]
DIP_BANKS = [
    ("Exp Mix", "Exp Dwell", "Exp Modify", "Exp Tone", "Exp PD", "Bounce", "MoTB D", "MoTB W"),
    ("Rise Mix", "Rise Dwell", "Rise Modify", "Rise Tone", "Rise PD", "Buffer", "Trails", "Sweep"),
]
DIP_LEGENDS = [("Mix", "Dwell", "Modify", "Tone", "PD", "Bounce", "MoTB D", "MoTB W"),
               ("Mix", "Dwell", "Modify", "Tone", "PD", "Buffer", "Trails", "Sweep")]
PLATE = (40, 18, 1240, 440)


def dip_x(bank, k):
    return BLOCK_X[bank] + 8 + k * DIP_PITCH + (DIP_PITCH - DIP_W) // 2


def draw_dips_tab():
    im = backdrop()
    x0, y0, x1, y1 = PLATE
    body_shadow(im, x0, y0, x1 - x0, y1 - y0, 18)
    paste_rounded(im, sparkle(x1 - x0, y1 - y0, BODY_HI, BODY_LO, seed=11), x0, y0, 18, (120, 126, 130))
    d = ImageDraw.Draw(im, "RGBA")
    cyan = rgba(CYAN_DEEP)
    # "Expression / Ramp Parameters" box, its line to T / B and the two side boxes (on / off, rise / fall)
    lbx = (BLOCK_X[0] - 76, DIP_Y - 4, BLOCK_X[0] - 20, DIP_Y + DIP_H + 4)
    rbx = (BLOCK_X[1] + BLOCK_W + 20, DIP_Y - 4, BLOCK_X[1] + BLOCK_W + 76, DIP_Y + DIP_H + 4)
    tb = (BLOCK_X[0] + 30, 50, BLOCK_X[0] + 470, 96)
    d.rounded_rectangle(tb, radius=6, outline=cyan, width=2)
    tracked(d, ((tb[0] + tb[2]) / 2, (tb[1] + tb[3]) / 2), "Expression / Ramp Parameters", geo(22, 500), cyan, track=0.6)
    lx = (lbx[0] + lbx[2]) // 2
    d.line([(tb[0], (tb[1] + tb[3]) // 2), (lx, (tb[1] + tb[3]) // 2), (lx, lbx[1])], fill=cyan, width=2)
    rx = (rbx[0] + rbx[2]) // 2
    ty = (tb[1] + tb[3]) // 2
    tx = rbx[0] - 40
    d.line([(tb[2], ty), (tx - 14, ty)], fill=cyan, width=2)
    tracked(d, (tx, ty - 13), "T", geo(19, 520), rgba(INK), track=0)
    tracked(d, (tx, ty + 13), "B", geo(19, 520), rgba(INK), track=0)
    d.line([(tx + 14, ty), (rx, ty), (rx, rbx[1])], fill=cyan, width=2)
    for box, top, bot in ((lbx, "on", "off"), (rbx, "rise", "fall")):
        d.rounded_rectangle(box, radius=6, outline=cyan, width=2)
        cx = (box[0] + box[2]) / 2
        tracked(d, (cx, DIP_Y + DIP_H * 0.25), top, geo(17, 500), cyan, track=0.4)
        tracked(d, (cx, DIP_Y + DIP_H * 0.75), bot, geo(17, 500), cyan, track=0.4)
    # the red blocks
    for b in range(2):
        bx = BLOCK_X[b]
        sh = Image.new("RGBA", im.size, (0, 0, 0, 0))
        ImageDraw.Draw(sh).rounded_rectangle([bx + 3, DIP_Y - 22 + 6, bx + BLOCK_W + 3, DIP_Y + DIP_H + 26 + 6], radius=4, fill=(40, 0, 0, 130))
        im.alpha_composite(sh.filter(ImageFilter.GaussianBlur(5)))
        body = linear(BLOCK_W, DIP_H + 48, DIP_RED_HI, DIP_RED, 90).convert("RGBA")
        im.paste(body, (bx, DIP_Y - 22))
        d = ImageDraw.Draw(im, "RGBA")
        d.rectangle([bx, DIP_Y - 22, bx + BLOCK_W - 1, DIP_Y + DIP_H + 25], outline=rgba(DIP_RED_LO), width=2)
        d.text((bx + 8, DIP_Y - 19), "ON", font=geo(11, 560), fill=(255, 220, 214, 220))
        for k in range(8):
            x = dip_x(b, k)
            tracked(d, (x + DIP_W / 2, DIP_Y + DIP_H + 13), str(k + 1), geo(12, 560), (255, 232, 228, 240), track=0)
    d.line([(BLOCK_X[1] - 4, DIP_Y - 22), (BLOCK_X[1] - 4, DIP_Y + DIP_H + 25)], fill=(20, 20, 22, 255), width=4)
    # legends under every switch (read top to bottom), the ramp targets in cyan with their bus to the side box
    lab = geo(17, 500)
    bus_y = 392
    for b in range(2):
        for k in range(8):
            x = dip_x(b, k) + DIP_W / 2
            col = CYAN_DEEP if k < 5 else INK
            t = rotated_text(DIP_LEGENDS[b][k], lab, rgba(col), track=0.6, ccw=False)
            im.alpha_composite(t, (int(x - t.width / 2), DIP_Y + DIP_H + 32))
            if k < 5:
                d = ImageDraw.Draw(im, "RGBA")
                d.line([(x, DIP_Y + DIP_H + 36 + t.height), (x, bus_y)], fill=cyan, width=2)
        d = ImageDraw.Draw(im, "RGBA")
        xa, xb = dip_x(b, 0) + DIP_W / 2, dip_x(b, 4) + DIP_W / 2
        side = lbx if b == 0 else rbx
        sx = (side[0] + side[2]) / 2
        d.line([(min(xa, sx), bus_y), (max(xb, sx), bus_y)], fill=cyan, width=2)
        d.line([(sx, side[3]), (sx, bus_y)], fill=cyan, width=2)
    tracked(d, (W / 2, 422), "THE PEDAL'S TOP EDGE  -  SAVED WITH EACH PRESET", geo(12, 560), rgba(INK_SOFT), track=2.4)
    # notes and the CC map on the backdrop
    nb, nf = font(FONT_SEMI, 15), font(FONT_MED, 15)
    notes = [("MIX ... PD (left)", "on: that knob ramps, or follows EXPRESSION"),
             ("MIX ... PD (right)", "rise: moves clockwise.  fall: counter-clockwise"),
             ("SWEEP", "T: from the knob up to full.  B: from zero up to the knob"),
             ("BOUNCE", "on: back and forth like an LFO.  off: one ramp, then hold"),
             ("MoTB D / W", "the footswitch turns momentary (engage if off, bypass if on)"),
             ("BUFFER / TRAILS", "smooth click-less bypass  /  tails ring on after bypass")]
    for i, (k, t) in enumerate(notes):
        y = 458 + i * 26
        d.text((40, y), k, font=nb, fill=rgba(CYAN_HI))
        d.text((196, y), t, font=nf, fill=(226, 232, 236, 230))
    tracked(d, (1006, 466), "PEDAL CC MAP  (MIDI CH 2)", geo(13, 600), rgba(SLATE_TEXT), track=2)
    rows = [("14", "DECAY"), ("15", "MIX"), ("16", "DWELL"), ("17", "MODIFY"), ("18", "TONE"), ("19", "PRE-DELAY"),
            ("21", "DARK 1/2/3"), ("22", "ROUTING 1/2/3"), ("23", "WORLD 1/2/3"), ("100", "EXPRESSION"),
            ("103", "D+W 127 / D 85"), ("", "W 45 / OFF 0")]
    cf = font(FONT_SEMI, 14)
    for i, (c, n) in enumerate(rows):
        col, row = i // 6, i % 6
        x = 790 + col * 222
        y = 486 + row * 22
        if c:
            d.rounded_rectangle([x, y, x + 38, y + 18], radius=5, fill=(44, 50, 58, 255), outline=rgba(CYAN_DEEP), width=1)
            tracked(d, (x + 19, y + 9), c, cf, rgba(CYAN_HI), track=0.4)
        d.text((x + 46, y + 1), n, font=cf, fill=(226, 232, 236, 230))
    return im


# ------------------------------------------------------------------------------------------------------------------
# Layout table: every live control, shared by TUI.json and the previews
# ------------------------------------------------------------------------------------------------------------------
def face_widgets():
    wg = []
    for col, (p1, p2) in enumerate((("Decay", "Modify"), ("Mix", "Tone"), ("Dwell", "Pre-Delay"))):
        for p, ky in ((p1, K1Y), (p2, K2Y)):
            wg.append(dict(kind="knob", param=p, cx=cx_of(col), cy=ky, size=KNOB, strip="knob_face.png"))
    # the three toggles and their legends (touch a legend to pick that position, or drag the lever)
    toggles = (("Dark Prog", ("MOD", "SHIM", "BLACK"), BAND_DARK), ("Routing", ("PARA", "D>W", "W>D"), INK_SOFT),
               ("World Prog", ("HALL", "PLATE", "SPRING"), CYAN_DEEP))
    for col, (p, legends, colour) in enumerate(toggles):
        cx = cx_of(col)
        wg.append(dict(kind="lever", param=p, cx=cx, cy=TOG_Y, strip="tog3.png", frames=3, size=TOG))
        for k, t in enumerate(legends):
            wg.append(dict(kind="legend", param=p, idx=k, n=3, x=cx - 30 + k * LEG_W, y=LEG_Y, w=LEG_W, h=LEG_H,
                           img="lg_%s_%d" % (p.split()[0].lower(), k), text=t, colour=colour))
    # footswitches (latching, or momentary while MoTB is on), LEDs, the preset toggle
    for col, p, hold, motb in ((0, "Dark On", "Dark Hold", "MoTB D"), (2, "World On", "World Hold", "MoTB W")):
        cx = cx_of(col)
        wg.append(dict(kind="led", param=p, cx=cx, cy=LED_Y, size=LED))
        # MoTB held: the LED shows the flipped state
        wg.append(dict(kind="ledover", img="led_on.png", cx=cx, cy=LED_Y, size=LED, when=[(motb, 1, 2), (hold, 1, 2), (p, 0, 2)]))
        wg.append(dict(kind="ledover", img="led_off.png", cx=cx, cy=LED_Y, size=LED, when=[(motb, 1, 2), (hold, 1, 2), (p, 1, 2)]))
        wg.append(dict(kind="stomp", param=p, cx=cx, cy=FS_Y, size=FS, when=[(motb, 0, 2)]))
        wg.append(dict(kind="stompm", param=hold, cx=cx, cy=FS_Y, size=FS, when=[(motb, 1, 2)]))
    wg.append(dict(kind="ledover", img="led_off.png", cx=cx_of(1), cy=LED_Y, size=LED, when=[]))
    wg.append(dict(kind="ledover", img="led_on.png", cx=cx_of(1), cy=LED_Y, size=LED, when=[("Preset", 0, 3)]))
    wg.append(dict(kind="ledover", img="led_on.png", cx=cx_of(1), cy=LED_Y, size=LED, when=[("Preset", 2, 3)]))
    wg.append(dict(kind="lever", param="Preset", cx=cx_of(1), cy=PRE_Y, strip="tog3_small.png", frames=3, size=PRE_TOG))
    for k, (t, x, y, w_) in enumerate((("L", cx_of(1) - 56, PRE_Y - 12, 28), ("LIVE", cx_of(1) - 22, PRE_Y + 24, 44),
                                       ("R", cx_of(1) + 28, PRE_Y - 12, 28))):
        wg.append(dict(kind="small", param="Preset", idx=k, n=3, x=x, y=y, w=w_, h=20 if t == "LIVE" else 24,
                       img="lg_preset_%d" % k, text=t, colour=INK_SOFT))
    # outboard column A (Q-Links) and column B (touch only)
    for cy, p in zip(ROW_CY, ("Ramp Time", "Expression", "Width", "Level")):
        wg.append(dict(kind="sknob", param=p, cx=COLA_CX, cy=cy, size=COLA_KNOB, strip="knob_side.png"))
    for r in range(3):
        wg.append(dict(kind="image", img="sig_%d.png" % r, x=SIG_X, y=SIG_Y, when=[("Routing", r, 3)]))
        wg.append(dict(kind="image", img="sig_%d_d.png" % r, x=SIG_X, y=SIG_Y, when=[("Routing", r, 3), ("Dark On", 1, 2)]))
        wg.append(dict(kind="image", img="sig_%d_w.png" % r, x=SIG_X, y=SIG_Y, when=[("Routing", r, 3), ("World On", 1, 2)]))
    wg.append(dict(kind="pill", param="Exp Active", idx=1, n=1, x=COLB_X + 4, y=210, w=150, h=44, img="pill_exp", text="EXP ON"))
    for k, p in enumerate(("Wet Trim", "Dry Trim")):
        wg.append(dict(kind="trim", param=p, cx=TRIM_X[k], cy=TRIM_Y, size=TRIM, strip="trimpot.png"))
    wg.append(dict(kind="pill", param="Save Left", idx=1, n=1, x=COLB_X + 4, y=516, w=118, h=40, img="pill_savel", text="SAVE L"))
    wg.append(dict(kind="pill", param="Save Right", idx=1, n=1, x=COLB_X + 134, y=516, w=118, h=40, img="pill_saver", text="SAVE R"))
    return wg


def dips_widgets():
    wg = []
    for b, params in enumerate(DIP_BANKS):
        for k, p in enumerate(params):
            wg.append(dict(kind="dip", param=p, x=dip_x(b, k), y=DIP_Y, w=DIP_W, h=DIP_H))
    return wg


# ------------------------------------------------------------------------------------------------------------------
# TUI
# ------------------------------------------------------------------------------------------------------------------
FONT_NAME = "Titillium Web"


def label(kind, colour, height, just="horizontallyCentred verticallyCentred", style="SemiBold", handle="Data"):
    return Obj([("version", 1),
                ("textStyle", obj(("version", 1),
                                  ("font", obj(("version", 1), ("name", FONT_NAME), ("style", style), ("height", float(height)))),
                                  ("colour", colour), ("justification", just), ("case", "Original"))),
                ("type", kind), ("handleName", handle)])


def focus_child(w, h, accent=(255, 255, 255)):
    return entry("focus", "Focus", obj(("version", 1), ("backgroundColour", "18ffffff"), ("outlineColour", argb(accent)),
                                       ("backgroundInset", 2.0), ("outlineThickness", 1.0)),
                 "0 0 %d %d" % (w, h), "No", "Show", "WhenFocussed")


def acts(overlay="knob overlay"):
    return [action("Mouse Down", "Q-Link", "Data", ""), action("Double Click", "Show Overlay", "Data", overlay),
            action("Enter Pressed", "Show Overlay", "Data", overlay)]


def knob_cell(wd):
    """(name, width, height, definition) of a knob cell. Face knobs: value below; side knobs: value to the right."""
    s = wd["size"]
    if wd["kind"] == "knob":
        w, h = 150, s + PILL_DY + VAL_H
        kx = (w - s) // 2
        kids = [focus_child(w, h),
                entry("knob", "Knob", knob_filmstrip_data(wd["strip"], 127), "%d 0 %d %d" % (kx, s, s), "No", "Show", "Always"),
                entry("value", "Label", label("Value", argb(INK), 20.0), "%d %d %d %d" % ((w - 96) // 2, s + PILL_DY, 96, VAL_H),
                      "No", "Show", "Always")]
        return "cell_face", w, h, component_definition(acts(), kids, "00000000"), (wd["cx"] - w // 2, wd["cy"] - s // 2)
    if wd["kind"] == "sknob":
        w, h = 194, s
        kids = [focus_child(w, h, CYAN),
                entry("knob", "Knob", knob_filmstrip_data(wd["strip"], 127), "0 0 %d %d" % (s, s), "No", "Show", "Always"),
                entry("value", "Label", label("Value", argb(SLATE_TEXT), 20.0, just="left verticallyCentred"),
                      "%d %d %d %d" % (s + 12, s // 2 + 2, w - s - 12, VAL_H), "No", "Show", "Always")]
        return "cell_side", w, h, component_definition(acts(), kids, "00000000"), (wd["cx"] - s // 2, wd["cy"] - s // 2)
    # trimmer: value below
    w, h = 110, s + 30
    kx = (w - s) // 2
    kids = [focus_child(w, h, CYAN),
            entry("knob", "Knob", knob_filmstrip_data(wd["strip"], 127), "%d 0 %d %d" % (kx, s, s), "No", "Show", "Always"),
            entry("value", "Label", label("Value", argb(SLATE_TEXT), 18.0), "0 %d %d %d" % (s + 22, w, 20), "No", "Show", "Always")]
    return "cell_trim", w, h, component_definition(acts(), kids, "00000000"), (wd["cx"] - w // 2, wd["cy"] - s // 2)


def lever_def(strip, size, frames):
    kids = [focus_child(size, size),
            entry("lever", "Knob", knob_filmstrip_data(strip, frames, drag="Horizontal"), "0 0 %d %d" % (size, size),
                  "No", "Show", "Always")]
    return component_definition([action("Mouse Down", "Q-Link", "Data", "")], kids, "00000000")


def when_handles(when):
    return ["IndexedEnabling/%d/%d/%s" % (i, n, H(p)) for p, i, n in when]


def build_tui(face, dips, assets):
    defs = {}
    bgc = "ff121417"

    def children_for(widgets):
        ch = []
        for wd in widgets:
            k = wd["kind"]
            p = wd.get("param")
            remap = [("Data", H(p))] if p else []
            if k in ("knob", "sknob", "trim"):
                name, w, h, cd, (x, y) = knob_cell(wd)
                defs[name] = cd
                ch.append(entry(p, name, obj(("version", 1), ("handleName", "Data")), "%d %d %d %d" % (x, y, w, h),
                                "Yes", "Hide", "Always", remap=remap))
            elif k == "lever":
                s = wd["size"]
                name = "lever_%s" % wd["strip"].split(".")[0]
                defs[name] = lever_def(wd["strip"], s, wd["frames"])
                ch.append(entry(p + " lever", name, obj(("version", 1), ("handleName", "Data")),
                                "%d %d %d %d" % (wd["cx"] - s // 2, wd["cy"] - s // 2, s, s), "Yes", "Hide", "Always", remap=remap))
            elif k in ("legend", "small", "pill"):
                bid, n = (wd["idx"], wd["n"]) if wd["n"] > 1 else (1, 1)
                ch.append(entry("%s %d" % (p, wd["idx"]), "Button", button_data(wd["img"] + "_on.png", wd["img"] + "_off.png", bid, n),
                                "%d %d %d %d" % (wd["x"], wd["y"], wd["w"], wd["h"]), "No", "Hide", "Always", remap=remap))
            elif k in ("stomp", "stompm"):
                s = wd["size"]
                data_handle = H(p) if k == "stomp" else "ResetOnGestureEnd/" + H(p)
                ch.append(entry(p + (" stomp" if k == "stomp" else " hold"), "Button",
                                button_data("stomp_on.png", "stomp_off.png", 1, 1),
                                "%d %d %d %d" % (wd["cx"] - s // 2, wd["cy"] - s // 2, s, s), "No", "Hide", "Always",
                                remap=[("Data", data_handle)], invalidating=when_handles(wd["when"])))
            elif k == "led":
                s = wd["size"]
                strip = obj(("version", 2), ("imageType", "FilmStrip"), ("colour", "0"), ("image", "led_strip.png"),
                            ("numFrames", 2), ("handleName", "Data"))
                ch.append(entry(p + " led", "Image", strip, "%d %d %d %d" % (wd["cx"] - s // 2, wd["cy"] - s // 2, s, s),
                                "No", "Hide", "Always", remap=remap))
            elif k in ("ledover", "image"):
                img = obj(("version", 2), ("imageType", "Regular"), ("colour", "0"), ("image", wd["img"]))
                if k == "ledover":
                    s = wd["size"]
                    bounds = "%d %d %d %d" % (wd["cx"] - s // 2, wd["cy"] - s // 2, s, s)
                else:
                    a = assets[wd["img"]]
                    bounds = "%d %d %d %d" % (wd["x"], wd["y"], a.width, a.height)
                inv = when_handles(wd["when"])
                ch.append(entry(wd["img"].split(".")[0] + " %d" % len(ch), "Image", img, bounds, "No",
                                "Hide" if inv else "Show", "Always", invalidating=inv or None))
            elif k == "dip":
                ch.append(entry(p, "Button", button_data("dip_on.png", "dip_off.png", 1, 1),
                                "%d %d %d %d" % (wd["x"], wd["y"], wd["w"], wd["h"]), "No", "Hide", "Always", remap=remap))
        return ch

    tabs = []
    for name, fk, bg, widgets, rects in (("PEDAL", 0, "bg_pedal.png", face, pedal_qrects()),
                                         ("DIPS", 1, "bg_dips.png", dips, [dip_qrect(g) for g in range(4)])):
        tabs.append(obj(("version", 1), ("tabName", name), ("fnKeyIndex", fk), ("fnKeySubIndex", 0),
                        ("componentDefinition", component_definition([], children_for(widgets), bgc, bg_image=bg)),
                        ("qlinkBoundsData", rects)))
    bdefs, bchildren, brects = bent_board.tui_page(bent_spec.SPEC, H)
    tabs.append(obj(("version", 1), ("tabName", "BENT"), ("fnKeyIndex", 2), ("fnKeySubIndex", 0),
                    ("componentDefinition", component_definition([], bchildren, bgc, bg_image="bg_bent.png")),
                    ("qlinkBoundsData", brects)))
    all_defs = list(defs.items()) + list(bdefs.items())
    all_defs.append(("knob overlay", overlay_component("KnobOverlay", knob_overlay_data(False), bgc)))
    replacements = [obj(("key", H(n)), ("value", list(ch))) for n, ch in CHOICES.items()]
    replacements += [obj(("key", H(n)), ("value", ["Off", "On"])) for n in BOOLS]
    page = obj(("version", 1),
               ("componentDefinitions", obj(("version", 2), ("importFiles", []),
                                            ("localComponentDefinitions", [obj(("key", k), ("value", v)) for k, v in all_defs]))),
               ("replacementStrings", replacements),
               ("info", obj(("version", 1), ("type", "CompleteDescription"))),
               ("tabs", tabs))
    return obj(("pageData", page))


def box(wd):
    """A widget's touch rectangle (x0, y0, x1, y1), or None for art-only entries."""
    if "cx" in wd:
        s = wd["size"]
        if wd["kind"] == "knob":
            return (wd["cx"] - 75, wd["cy"] - s // 2, wd["cx"] + 75, wd["cy"] - s // 2 + s + PILL_DY + VAL_H)
        if wd["kind"] == "sknob":
            return (wd["cx"] - s // 2, wd["cy"] - s // 2, wd["cx"] - s // 2 + 194, wd["cy"] + s // 2)
        if wd["kind"] == "trim":
            return (wd["cx"] - 55, wd["cy"] - s // 2, wd["cx"] + 55, wd["cy"] + s // 2 + 30)
        return (wd["cx"] - s // 2, wd["cy"] - s // 2, wd["cx"] + s // 2, wd["cy"] + s // 2)
    if "w" in wd:
        return (wd["x"], wd["y"], wd["x"] + wd["w"], wd["y"] + wd["h"])
    return None


def column_of(wd):
    """Which Q-Link column a PEDAL widget belongs to: the pedal's three vertical strips, then outboard column A
    (None = the touch-only outboard column B)."""
    b = box(wd)
    if b is None:
        return None
    cx = (b[0] + b[2]) / 2
    if cx < FACE_X + FACE_W:
        return int((cx - FACE_X) // STRIP)
    return 3 if cx < COLB_X - 12 else None


def pedal_qrects():
    """One frame per Q-Link column, fitted around everything in that column with the same QPAD on every side."""
    boxes = [[] for _ in range(4)]
    for wd in face_widgets():
        c = column_of(wd)
        if c is not None:
            boxes[c].append(box(wd))
    out = []
    for bs in boxes:
        x0, y0 = min(b[0] for b in bs) - QPAD, min(b[1] for b in bs) - QPAD
        x1, y1 = max(b[2] for b in bs) + QPAD, max(b[3] for b in bs) + QPAD
        out.append("%d %d %d %d" % (x0, y0, x1 - x0, y1 - y0))
    return out


def dip_qrect(g):
    b, k0 = g // 2, (g % 2) * 4
    x0 = dip_x(b, k0) - 5
    x1 = dip_x(b, k0 + 3) + DIP_W + 5
    return "%d %d %d %d" % (x0, DIP_Y - 6, x1 - x0, DIP_H + 12)


def qmap_cols(cols):
    """Column banks (Bank Direction "Column"): column c, read top to bottom, is Q-Links 13+c, 9+c, 5+c, 1+c."""
    m = {}
    for c, params in enumerate(cols):
        for r, p in enumerate(params):
            m[13 + c - 4 * r] = P[p]
    return Obj(("Q-Link %d" % q, m.get(q, -1)) for q in range(1, 17))


def qmap_rows(rows):
    m = {}
    for r, params in enumerate(rows):
        for c, p in enumerate(params):
            m[13 + c - 4 * r] = P[p]
    return Obj(("Q-Link %d" % q, m.get(q, -1)) for q in range(1, 17))


# The Key 61's four Q-Link knobs are one vertical column, so each bank is one vertical strip of the pedal, top to
# bottom, as it sits on the floor: Dark strip, centre strip, World strip, then the outboard column.
PEDAL_COLS = [["Decay", "Modify", "Dark Prog", "Dark On"], ["Mix", "Tone", "Routing", "Preset"],
              ["Dwell", "Pre-Delay", "World Prog", "World On"], ["Ramp Time", "Expression", "Width", "Level"]]


def build_qlinks():
    dips = [list(DIP_BANKS[0][0:4]), list(DIP_BANKS[0][4:8]), list(DIP_BANKS[1][0:4]), list(DIP_BANKS[1][4:8])]
    entries = [obj(("Tab", 1), ("SubTab", 1), ("Bank Direction", "Column"), ("Q-Links", qmap_cols(PEDAL_COLS))),
               obj(("Tab", 2), ("SubTab", 1), ("Bank Direction", "RowTopDown"), ("Q-Links", qmap_rows(dips))),
               obj(("Tab", 3), ("SubTab", 1), ("Bank Direction", "RowTopDown"),
                   ("Q-Links", qmap_rows(bent_board.qlink_rows(bent_spec.SPEC))))]
    prog = qmap_cols(PEDAL_COLS)   # the same strips as the PEDAL tab
    return obj(("version", 4), ("info", obj(("version", 1), ("type", "CompleteDescription"))),
               ("Screen Mode Q-Links", obj(("version", 4), ("map", entries))),
               ("Program Mode Q-Links", prog))


# ------------------------------------------------------------------------------------------------------------------
# Previews
# ------------------------------------------------------------------------------------------------------------------
DEMO = {"Decay": 64, "Mix": 64, "Dwell": 80, "Modify": 64, "Tone": 80, "Pre-Delay": 16, "Dark Prog": 1, "Routing": 1,
        "World Prog": 0, "Dark On": 1, "World On": 1, "Preset": 1, "Ramp Time": 64, "Expression": 0, "Width": 127,
        "Level": 0.8, "Wet Trim": 64, "Dry Trim": 64, "Exp Dwell": 1, "Bounce": 1, "Rise Dwell": 1, "Trails": 1}
DEMO_TEXT = {"Decay": "1.08 s", "Mix": "64", "Dwell": "3.6 s", "Modify": "No oct", "Tone": "80", "Pre-Delay": "25 ms",
             "Ramp Time": "2.45 s", "Expression": "0", "Width": "100 %", "Level": "0.0 dB", "Wet Trim": "0.0 dB", "Dry Trim": "0.0 dB"}
TEXTCOL = {"knob": INK, "sknob": SLATE_TEXT, "trim": SLATE_TEXT}


def norm_of(p):
    v = DEMO.get(p, 0)
    if p in CHOICES:
        return v / max(1, len(CHOICES[p]) - 1)
    if p in BOOLS:
        return float(v)
    if p == "Level":
        return v
    return v / 127.0


def frame(img, k, frames):
    hh = img.height // frames
    return img.crop((0, k * hh, img.width, (k + 1) * hh))


def cond_ok(when):
    return all(int(round(norm_of(p) * (n - 1))) == i for p, i, n in when)


def render_preview(bg, widgets, assets, qrect=None):
    im = bg.copy()
    d = ImageDraw.Draw(im, "RGBA")
    vf = font(FONT_SEMI, 17)
    for wd in widgets:
        p, k = wd.get("param"), wd["kind"]
        if k in ("knob", "sknob", "trim"):
            s = wd["size"]
            fi = int(round(norm_of(p) * 126))
            im.alpha_composite(frame(assets[wd["strip"]], fi, 127), (wd["cx"] - s // 2, wd["cy"] - s // 2))
            txt = DEMO_TEXT.get(p, str(DEMO.get(p, "")))
            if k == "knob":
                tracked(d, (wd["cx"], wd["cy"] - s // 2 + s + PILL_DY + VAL_H / 2), txt, vf, rgba(INK), track=0.4)
            elif k == "sknob":
                d.text((wd["cx"] + s // 2 + 12, wd["cy"] + 2), txt, font=vf, fill=rgba(SLATE_TEXT))
            else:
                tracked(d, (wd["cx"], wd["cy"] - s // 2 + s + 32), txt, font(FONT_SEMI, 15), rgba(SLATE_TEXT), track=0.4)
        elif k == "lever":
            s, n = wd["size"], wd["frames"]
            fi = int(round(norm_of(p) * (n - 1)))
            im.alpha_composite(frame(assets[wd["strip"]], fi, n), (wd["cx"] - s // 2, wd["cy"] - s // 2))
        elif k in ("legend", "small", "pill"):
            on = (int(round(norm_of(p) * (wd["n"] - 1))) == wd["idx"]) if wd["n"] > 1 else norm_of(p) >= 0.5
            im.alpha_composite(assets[wd["img"] + ("_on.png" if on else "_off.png")], (wd["x"], wd["y"]))
        elif k in ("stomp", "stompm"):
            if cond_ok(wd["when"]):
                s = wd["size"]
                im.alpha_composite(assets["stomp_on.png" if norm_of(p) >= 0.5 else "stomp_off.png"], (wd["cx"] - s // 2, wd["cy"] - s // 2))
        elif k == "led":
            s = wd["size"]
            im.alpha_composite(frame(assets["led_strip.png"], int(norm_of(p) >= 0.5), 2), (wd["cx"] - s // 2, wd["cy"] - s // 2))
        elif k == "ledover":
            if cond_ok(wd["when"]):
                s = wd["size"]
                im.alpha_composite(assets[wd["img"]], (wd["cx"] - s // 2, wd["cy"] - s // 2))
        elif k == "image":
            if cond_ok(wd["when"]):
                im.alpha_composite(assets[wd["img"]], (wd["x"], wd["y"]))
        elif k == "dip":
            im.alpha_composite(assets["dip_on.png" if norm_of(p) >= 0.5 else "dip_off.png"], (wd["x"], wd["y"]))
    for q in (qrect or []):
        x, y, w, h = map(int, q.split())
        d.rounded_rectangle([x, y, x + w, y + h], radius=10, outline=(255, 162, 26, 255), width=3)
    return im


def check_params(params_json):
    with open(params_json, encoding="utf-8") as f:
        params = json.load(f)["params"]
    names = [p["name"] for p in params]
    if names != PARAMS:
        for i, (a, b) in enumerate(zip(names, PARAMS)):
            if a != b:
                sys.exit('make_skin: parameter %d is "%s", the skin expects "%s"' % (i, a, b))
        sys.exit("make_skin: the plugin has %d parameters, the skin expects %d" % (len(names), len(PARAMS)))
    for p in params:
        if p["name"] in CHOICES and p.get("choices") and p["choices"] != CHOICES[p["name"]]:
            sys.exit("make_skin: choices of %s differ: %s" % (p["name"], p["choices"]))


def check_layout(face, dips):
    """Fails on a face widget that a Q-Link column frame cuts, or a Q-Link control outside its column's frame."""
    problems = []
    rows = [tuple(map(int, q.split())) for q in pedal_qrects()]

    for wd in face:
        b = box(wd)
        if b is None:
            continue
        for (x, y, w, h) in rows:
            inside = b[0] >= x and b[2] <= x + w and b[1] >= y and b[3] <= y + h
            apart = b[2] <= x or b[0] >= x + w or b[3] <= y or b[1] >= y + h
            if not inside and not apart:
                problems.append("%s %s is cut by the Q-Link frame %s" % (wd["kind"], wd.get("param") or wd.get("img"), (x, y, w, h)))
        if b[0] < 0 or b[2] > W or b[1] < 0 or b[3] > HT:
            problems.append("%s %s is off the page" % (wd["kind"], wd.get("param")))
    for r, params in enumerate(PEDAL_COLS):
        x, y, w, h = rows[r]
        for p in params:
            hits = [wd for wd in face if wd.get("param") == p and wd["kind"] in ("knob", "sknob", "lever", "stomp")]
            for wd in hits:
                b = box(wd)
                if not (b[0] >= x and b[2] <= x + w and b[1] >= y and b[3] <= y + h):
                    problems.append("Q-Link column %d: %s lies outside its frame" % (r + 1, p))
    if problems:
        sys.exit("make_skin: layout problems:\n  " + "\n  ".join(problems))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("params")
    ap.add_argument("out")
    ap.add_argument("--preview")
    a = ap.parse_args()
    check_params(a.params)
    face, dips = face_widgets(), dips_widgets()
    check_layout(face, dips)
    if os.path.isdir(a.out):
        shutil.rmtree(a.out)
    os.makedirs(a.out)
    assets = {}

    def save(name, im):
        assets[name] = im
        im.save(os.path.join(a.out, name), optimize=True)

    save("knob_face.png", knob_strip(KNOB))
    save("knob_side.png", knob_strip(COLA_KNOB))
    save("trimpot.png", trimpot_strip(TRIM))
    save("tog3.png", toggle_strip(TOG, [-1, 0, 1]))
    save("tog3_small.png", toggle_strip(PRE_TOG, [-1, 0, 1]))
    save("stomp_off.png", stomp(FS))
    save("stomp_on.png", stomp(FS, pressed=True))
    save("led_strip.png", led_strip(LED, [None, RED_LED]))
    save("led_on.png", led_img(LED, RED_LED))
    save("led_off.png", led_img(LED, None))
    for wd in face:
        if wd["kind"] == "legend":
            for on in (0, 1):
                save(wd["img"] + ("_on.png" if on else "_off.png"), legend_button(wd["text"], on, wd["w"], wd["h"], wd["colour"]))
        elif wd["kind"] == "small":
            for on in (0, 1):
                save(wd["img"] + ("_on.png" if on else "_off.png"), small_button(wd["text"], on, wd["w"], wd["h"], wd["colour"], size=11))
        elif wd["kind"] == "pill":
            momentary = wd["param"] in ("Save Left", "Save Right")
            save(wd["img"] + "_on.png", pill_button(wd["text"], not momentary, wd["w"], wd["h"], CYAN))
            save(wd["img"] + "_off.png", pill_button(wd["text"], False, wd["w"], wd["h"], CYAN))
    for r in range(3):
        save("sig_%d.png" % r, sig_base(r))
        save("sig_%d_d.png" % r, sig_lit(r, "D"))
        save("sig_%d_w.png" % r, sig_lit(r, "W"))
    save("dip_on.png", dip_switch(True, DIP_W, DIP_H))
    save("dip_off.png", dip_switch(False, DIP_W, DIP_H))

    bg_pedal, bg_dips = draw_pedal_tab(), draw_dips_tab()
    # value pills printed into the background (an Image widget under a value label was not drawn on the MPC)
    for wd in face:
        if wd["kind"] == "knob":
            pill = Image.new("RGBA", (96 * SS, VAL_H * SS), (0, 0, 0, 0))
            ImageDraw.Draw(pill).rounded_rectangle([0, 0, 96 * SS - 1, VAL_H * SS - 1], radius=VAL_H * SS // 2, fill=(30, 34, 38, 34))
            bg_pedal.alpha_composite(downsample(pill, 96, VAL_H), (wd["cx"] - 48, wd["cy"] - wd["size"] // 2 + wd["size"] + PILL_DY))
    for n, im in (("bg_pedal.png", bg_pedal), ("bg_dips.png", bg_dips)):
        im.convert("RGB").save(os.path.join(a.out, n), optimize=True)
    bg_bent = bent_board.render_page(bent_spec.SPEC)
    bg_bent.save(os.path.join(a.out, "bg_bent.png"), optimize=True)
    for n, im in bent_board.make_assets(bent_spec.SPEC).items():
        save(n, im)

    tui = build_tui(face, dips, assets)
    with open(os.path.join(a.out, "TUI.json"), "w", encoding="utf-8", newline="\n") as f:
        f.write(dump_json(tui) + "\n")
    with open(os.path.join(a.out, "Q-Links.json"), "w", encoding="utf-8", newline="\n") as f:
        f.write(dump_json(build_qlinks()) + "\n")

    if a.preview:
        os.makedirs(a.preview, exist_ok=True)
        render_preview(bg_pedal, face, assets, pedal_qrects()[:1]).convert("RGB").save(os.path.join(a.preview, "Netherworld - PEDAL.png"))
        render_preview(bg_pedal, face, assets).convert("RGB").save(os.path.join(a.preview, "Netherworld - PEDAL (clean).png"))
        render_preview(bg_dips, dips, assets, [dip_qrect(0)]).convert("RGB").save(os.path.join(a.preview, "Netherworld - DIPS.png"))
        bent_board.page_with_widgets(bg_bent, bent_spec.SPEC, assets, bent_spec.DEMO).convert("RGB").save(
            os.path.join(a.preview, "Netherworld - BENT.png"))
    total = sum(os.path.getsize(os.path.join(a.out, n)) for n in os.listdir(a.out))
    print("make_skin: %d files, %.1f KB" % (len(os.listdir(a.out)), total / 1024))


if __name__ == "__main__":
    main()
