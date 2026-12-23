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
                    button_data, knob_overlay_data, menu_overlay_data, overlay_component)
import bent_board  # noqa: E402
import bent_spec   # noqa: E402
import face3d      # noqa: E402  the PEDAL page as a 3D scene (tools/stomp3d)
import stomp3d     # noqa: E402
import skin        # noqa: E402  (tools/stomp3d/skin.py)

CHASSIS = os.path.join(HERE, "chassis")
CH = None           # stomp3d.Chassis, loaded in main()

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
VALUE_COL = (240, 245, 248)
RED_LED = (255, 60, 52)
BACK_TOP, BACK_BOT = (24, 27, 31), (10, 11, 13)
W, HT = 1280, 628
SS = 4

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


def arrow_legend(wd, on):
    """stomp3d.legend for a rotated routing name, '>' drawn as the pedal's small solid triangle."""
    w, h, ink = wd["h"] * SS, wd["w"] * SS, (255, 255, 255) if on else wd["fg"]
    im = Image.new("RGBA", (w, h), rgba(wd["hi"] if on else wd["fg"], 0))
    if on:
        ImageDraw.Draw(im).rounded_rectangle([SS, SS, w - SS - 1, h - SS - 1], radius=h / 2 - SS, fill=rgba(wd["hi"]))
    t = text_img(wd["text"], font(face3d.GEO, wd["size"] * SS), rgba(ink), track=SS)
    bb = t.getbbox()
    im.alpha_composite(t.crop(bb), ((w - bb[2] + bb[0]) // 2, (h - bb[3] + bb[1]) // 2))
    return downsample(im, wd["h"], wd["w"]).transpose(Image.ROTATE_90)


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


def draw_pedal_tab():
    return CH.background()


# --- signal path diagram (drawn on the outboard panel's little screen; lit by the routing and the footswitches) ----
SIG_W, SIG_H = 320, 104
GEO = face3d.GEO


def sig_layout(r):
    """Slab rectangles (D, W) and line polylines for routing r (0 PARA, 1 D>W, 2 W>D), in diagram coordinates."""
    bw, bh = 88, 36
    mid = SIG_H // 2
    if r == 0:
        x = (SIG_W - bw) // 2
        dbox, wbox = (x, 9, x + bw, 9 + bh), (x, SIG_H - 9 - bh, x + bw, SIG_H - 9)
        dy, wy = 9 + bh // 2, SIG_H - 9 - bh // 2
        lines = []
        for y in (dy, wy):
            lines += [face3d.rounded_path([(36, mid), (72, mid), (88, y), (x, y)], 7), face3d.rounded_path([(x + bw, y), (232, y), (248, mid), (268, mid)], 7)]
    else:
        a, b = (54, mid - bh // 2, 54 + bw, mid + bh // 2), (164, mid - bh // 2, 164 + bw, mid + bh // 2)
        dbox, wbox = (a, b) if r == 1 else (b, a)
        lines = [[(36, mid), (54, mid)], [(54 + bw, mid), (164, mid)], [(164 + bw, mid), (268, mid)]]
    return dbox, wbox, lines


def sig_slab(im, box, name, fill, edge, ink, glow=None):
    """One raised slab with its name: soft light on the top edge, a shade at the foot."""
    x0, y0, x1, y1 = (v * SS for v in box)
    if glow:
        g = Image.new("RGBA", im.size, rgba(glow, 0))
        ImageDraw.Draw(g).rounded_rectangle([x0 - 3 * SS, y0 - 3 * SS, x1 + 3 * SS, y1 + 3 * SS], radius=11 * SS, fill=rgba(glow, 150))
        im.alpha_composite(g.filter(ImageFilter.GaussianBlur(3.4 * SS)))
    m = Image.new("L", im.size, 0)
    ImageDraw.Draw(m).rounded_rectangle([x0, y0, x1, y1], radius=8 * SS, fill=255)
    body = Image.new("RGBA", im.size, (0, 0, 0, 0))
    body.paste(linear(x1 - x0, y1 - y0, mix(fill, (255, 255, 255), .16), mix(fill, (0, 0, 0), .16), 90), (x0, y0))
    im.paste(body, (0, 0), m)
    d = ImageDraw.Draw(im)
    d.rounded_rectangle([x0, y0, x1, y1], radius=8 * SS, outline=rgba(edge), width=int(SS * 1.6))
    tracked(d, ((x0 + x1) / 2, (y0 + y1) / 2 + SS * .5), name, font(GEO, 17 * SS), rgba(ink), track=SS)


def sig_base(r):
    im = Image.new("RGBA", (SIG_W * SS, SIG_H * SS), (SLATE_LINE + (0,)))
    d = ImageDraw.Draw(im)
    dbox, wbox, lines = sig_layout(r)
    for ln in lines:
        d.line([(x * SS, y * SS) for x, y in ln], fill=(128, 142, 154, 255), width=int(SS * 2.4), joint="curve")
    for x, t in ((19, "IN"), (293, "OUT")):
        tracked(d, (x * SS, SIG_H // 2 * SS), t, font(GEO, 17 * SS), rgba(SLATE_TEXT), track=SS * .6)
    for box, name in ((dbox, "DARK"), (wbox, "WORLD")):
        sig_slab(im, box, name, (26, 31, 36), SLATE_LINE, (138, 150, 160))
    return downsample(im, SIG_W, SIG_H)


def sig_lit(r, which):
    im = Image.new("RGBA", (SIG_W * SS, SIG_H * SS), ((CYAN if which == "W" else (160, 168, 176)) + (0,)))
    dbox, wbox, _ = sig_layout(r)
    if which == "D":
        sig_slab(im, dbox, "DARK", (62, 60, 64), (196, 204, 212), (250, 250, 250), (150, 158, 168))
    else:
        sig_slab(im, wbox, "WORLD", (34, 124, 176), CYAN_HI, (255, 255, 255), CYAN)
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
    """The PEDAL tab in FLAT page positions: tools/face3d.py builds the 3D scene from this table and placed() moves every
    control to where it landed on the baked page."""
    F, wg = face3d, []

    def legend(p, k, t, x, y, w, h, fg, hi, img, rotated=False, size=17):
        wg.append(dict(kind="legend", param=p, idx=k, n=3, x=int(round(x - w / 2)), y=int(round(y - h / 2)), w=w, h=h, img=img, text=t, fg=fg, hi=hi, size=size, rotated=rotated, track=0 if rotated else .5))

    for col, names in enumerate((("Decay", "Modify"), ("Mix", "Tone"), ("Dwell", "Pre-Delay"))):
        for p, ky in zip(names, (F.K1Y, F.K2Y)):
            wg.append(dict(kind="knob", param=p, cx=F.cx(col), cy=ky, wy=ky + F.WIN_DY, size=F.KNOB, style="pale", ww=F.WIN_W, wh=F.WIN_H))
    # the three toggles and their legends (touch a legend to pick that position, or drag the lever)
    for col, (p, texts, hi) in enumerate((("Dark Prog", ("MOD", "SHIM", "BLACK"), F.BLACK), ("Routing", ("PARA", "D>W", "W>D"), F.INK_SOFT),
                                          ("World Prog", ("HALL", "PLATE", "SPRING"), F.CYAN_DEEP))):
        c = F.cx(col)
        wg.append(dict(kind="lever", param=p, cx=c, cy=F.TOG_Y, pos=(-1, 0, 1), frames=3))
        for k, t in enumerate(texts):
            legend(p, k, t, c + (k - 1) * F.LEG_W, F.LEG_Y, F.LEG_W - 1, F.LEG_H, F.INK, hi, "lg_%s_%d" % (p.split()[0].lower(), k), True, 18)
    # footswitches (latching, or momentary while MoTB is on) and LEDs; MoTB held: the LED shows the flipped state
    for col, p, hold, motb in ((0, "Dark On", "Dark Hold", "MoTB D"), (2, "World On", "World Hold", "MoTB W")):
        c = F.cx(col)
        wg.append(dict(kind="led", param=p, cx=c, cy=F.LED_Y, r=F.LED_R, colors=[RED_LED], strip="led_%s.png" % p.split()[0].lower(), frames=2))
        wg.append(dict(kind="lamp", base=p, on=True, when=[(motb, 1, 2), (hold, 1, 2), (p, 0, 2)]))
        wg.append(dict(kind="lamp", base=p, on=False, when=[(motb, 1, 2), (hold, 1, 2), (p, 1, 2)]))
        wg.append(dict(kind="stomp", param=p, cx=c, cy=F.FS_Y, size=F.FS, hw=dict(plate=dict(size=F.PLATE, color=(26, 26, 29))), when=[(motb, 0, 2)]))
        wg.append(dict(kind="stompm", param=hold, base=p, when=[(motb, 1, 2)]))
    # the preset toggle; its LED is lit on L and R, dark on LIVE (a hidden-frame LED: "frames" 0 = only the lamps draw it)
    wg.append(dict(kind="led", param="Preset", cx=F.cx(1), cy=F.LED_Y, r=F.LED_R, colors=[RED_LED], strip="led_preset.png", frames=1))
    for k in (0, 2):
        wg.append(dict(kind="lamp", base="Preset", on=True, when=[("Preset", k, 3)]))
    wg.append(dict(kind="lever", param="Preset", cx=F.cx(1), cy=F.PRE_Y, pos=(-1, 0, 1), s=.75, frames=3))
    for k, (t, dx, y, w) in enumerate((("L", -45, F.PRE_Y, 30), ("LIVE", 0, F.LIVE_Y, 58), ("R", 45, F.PRE_Y, 30))):
        legend("Preset", k, t, F.cx(1) + dx, y, w, 23, F.INK, F.INK_SOFT, "lg_preset_%d" % k)
    # outboard column A (Q-Links), value at the knob's right; column B (touch only)
    for cy, p in zip(F.ROW_CY, ("Ramp Time", "Expression", "Width", "Level")):
        wg.append(dict(kind="knob", param=p, cx=F.COLA_X, cy=cy, wx=F.COLA_X + F.SIDE // 2 + 11 + 51, wy=cy + 13, size=F.SIDE, style="pale", ww=102, wh=F.WIN_H))
    for r in range(3):
        wg.append(dict(kind="image", img="sig_%d.png" % r, when=[("Routing", r, 3)]))
        wg.append(dict(kind="image", img="sig_%d_d.png" % r, when=[("Routing", r, 3), ("Dark On", 1, 2)]))
        wg.append(dict(kind="image", img="sig_%d_w.png" % r, when=[("Routing", r, 3), ("World On", 1, 2)]))
    for p, x, y, t in (("Exp Active", 0, F.EXP_Y, "EXP ON"), ("Save Left", 0, F.SAVE_Y, "SAVE L"), ("Save Right", F.KEY_W + 29, F.SAVE_Y, "SAVE R")):
        n = "key_" + p.replace(" ", "_").lower()
        wg.append(dict(kind="button", param=p, cx=F.COLB_X + 2 + x + F.KEY_W / 2, cy=y, w=F.KEY_W, h=F.KEY_H, text=t, sizes=[18], lit=(84, 158, 190), glow=.3,
                       ink=F.CYAN_HI, ink_on=(8, 20, 28), on=n + "_on.png", off=n + "_off.png"))
    for x, p in zip(F.TRIM_X, ("Wet Trim", "Dry Trim")):
        wg.append(dict(kind="knob", param=p, cx=x, cy=F.TRIM_Y, wy=F.TRIM_Y + 66, size=TRIM_ROTOR, style="trim", strip="trimpot.png", ww=92, wh=F.WIN_H))
    return wg


TRIM_ROTOR, TRIM_CELL = 36, 58       # the brass screw, and the touch square over the whole blue body


def placed():
    """face_widgets() with screen boxes: the kit's kinds, then this page's own (lamps, momentary switches, diagram)."""
    face = skin.place(CH, face_widgets())
    by = {(w["kind"], skin.ident(w)): w for w in face if "param" in w}
    for w in face:
        if w["kind"] == "lamp":
            w["box"] = by["led", w["base"]]["box"]
            w["img"] = "led_%s_%s.png" % (w["base"].split()[0].lower(), "on" if w["on"] else "off")
        elif w["kind"] == "stompm":
            w["box"] = by["stomp", w["base"]]["box"]
        elif w["kind"] == "image":
            w["box"] = [*CH.centred(face3d.SIG[0], face3d.SIG[1], SIG_W, SIG_H), SIG_W, SIG_H]
        elif w.get("style") == "trim":
            w.update(CH.knob_cell(w["param"], w["cx"], w["wy"], w["ww"] - 6, 26, size=TRIM_CELL))
    return face


def trim_strip(frames=127, sweep=270.0):
    """The slot of a trimmer's brass screw, seen at the page's angle; the white dot marks where it points."""
    k = CH.a["knobs"]["Wet Trim"]
    ex, ey = ([k[n][i] - k["c"][i] for i in (0, 1)] for n in ("ex", "ey"))
    size, strip = TRIM_CELL, Image.new("RGBA", (TRIM_CELL, TRIM_CELL * frames), (0, 0, 0, 0))
    for f in range(frames):
        a = math.radians(-sweep / 2 + sweep * f / (frames - 1))
        v = [ex[i] * math.sin(a) + ey[i] * math.cos(a) for i in (0, 1)]
        im = Image.new("RGBA", (size * SS,) * 2, (58, 38, 12, 0))
        d, c = ImageDraw.Draw(im), size * SS / 2
        at = lambda t: (c + v[0] * t * SS, c + v[1] * t * SS)  # noqa: E731
        d.line([at(-.80), at(.80)], fill=(255, 236, 178, 150), width=int(6.4 * SS))
        d.line([at(-.80), at(.80)], fill=(52, 34, 10, 255), width=int(4.6 * SS))
        x, y = at(.66)
        d.ellipse([x - 2.3 * SS, y - 2.3 * SS, x + 2.3 * SS, y + 2.3 * SS], fill=(255, 255, 255, 255))
        strip.paste(downsample(im, size, size), (0, f * size))
    return strip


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


def when_handles(when):
    return ["IndexedEnabling/%d/%d/%s" % (i, n, H(p)) for p, i, n in when]


def build_tui(face, dips):
    defs = skin.defs(face, VALUE_COL)
    bgc = "ff121417"

    def children_for(widgets):
        ch = []
        for wd in widgets:
            k = wd["kind"]
            p = wd.get("param")
            remap = [("Data", H(p))] if p else []
            if k in ("stomp", "stompm"):
                data_handle = H(p) if k == "stomp" else "ResetOnGestureEnd/" + H(p)
                ch.append(entry(p + (" stomp" if k == "stomp" else " hold"), "Button", button_data("clear.png", "clear.png", 1, 1),
                                "%d %d %d %d" % tuple(wd["box"]), "No", "Hide", "Always", remap=[("Data", data_handle)], invalidating=when_handles(wd["when"])))
            elif k in ("lamp", "image"):
                img = obj(("version", 2), ("imageType", "Regular"), ("colour", "0"), ("image", wd["img"]))
                ch.append(entry(wd["img"].split(".")[0] + " %d" % len(ch), "Image", img, "%d %d %d %d" % tuple(wd["box"]), "No", "Hide", "Always",
                                invalidating=when_handles(wd["when"])))
            elif k == "legend":
                ch.append(entry("%s %d" % (p, wd["idx"]), "Button", button_data(wd["img"] + "_on.png", wd["img"] + "_off.png", wd["idx"], wd["n"]),
                                "%d %d %d %d" % (wd["x"], wd["y"], wd["w"], wd["h"]), "No", "Hide", "Always", remap=remap))
            elif skin.baked(wd):
                if (k, p) != ("led", "Preset"):           # that one is drawn by its lamps alone
                    ch.append(skin.entry_for(wd, H, remap))
            elif k == "dip":
                ch.append(entry(p, "Button", button_data("dip_on.png", "dip_off.png", 1, 1),
                                "%d %d %d %d" % (wd["x"], wd["y"], wd["w"], wd["h"]), "No", "Hide", "Always", remap=remap))
        return ch

    tabs = []
    for name, fk, bg, widgets, rects in (("PEDAL", 0, "bg_pedal.png", face, pedal_qrects(face)),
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
    all_defs.append(("menu overlay", overlay_component("MenuOverlay", menu_overlay_data(), bgc)))
    replacements = [obj(("key", H(n)), ("value", list(ch))) for n, ch in CHOICES.items()]
    replacements += [obj(("key", H(n)), ("value", ["Off", "On"])) for n in BOOLS]
    page = obj(("version", 1),
               ("componentDefinitions", obj(("version", 2), ("importFiles", []),
                                            ("localComponentDefinitions", [obj(("key", k), ("value", v)) for k, v in all_defs]))),
               ("replacementStrings", replacements),
               ("info", obj(("version", 1), ("type", "CompleteDescription"))),
               ("tabs", tabs))
    return obj(("pageData", page))


def pedal_qrects(face):
    """One frame per Q-Link column, round every live part of that column as it landed on the page."""
    live = [w for w in face if "param" in w]
    return [skin.qrect(live, c, 3, ch=CH) for c in PEDAL_COLS]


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
    vf = font(FONT_SEMI, 20)
    for wd in widgets:
        p, k = wd.get("param"), wd["kind"]
        if k == "legend":
            on = int(round(norm_of(p) * (wd["n"] - 1))) == wd["idx"]
            im.alpha_composite(assets[wd["img"] + ("_on.png" if on else "_off.png")], (wd["x"], wd["y"]))
        elif k in ("lamp", "image"):
            if cond_ok(wd["when"]):
                im.alpha_composite(assets[wd["img"]], tuple(wd["box"][:2]))
        elif skin.baked(wd):
            if k not in ("stomp", "stompm") and (k, p) != ("led", "Preset"):
                skin.preview(im, wd, assets, norm_of, DEMO_TEXT.get(p, str(DEMO.get(p, ""))), vf, VALUE_COL)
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


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("params")
    ap.add_argument("out")
    ap.add_argument("--preview")
    ap.add_argument("--scene", help="only write the 3D scene for tools/stomp3d/bake.py into this folder")
    a = ap.parse_args()
    check_params(a.params)
    if a.scene:
        face3d.build(face_widgets()).export(a.scene)
        return
    global CH
    CH = stomp3d.Chassis(CHASSIS)
    face, dips = placed(), dips_widgets()
    if os.path.isdir(a.out):
        shutil.rmtree(a.out)
    os.makedirs(a.out)
    assets = {}

    def save(name, im):
        assets[name] = im
        im.save(os.path.join(a.out, name), optimize=True)

    skin.save_parts(CH, face, save, {"pale": dict(color=INK, width=5.2, edge=(255, 255, 255, 120)), "trim": dict(color=INK)}, face3d.GEO)
    save("trimpot.png", trim_strip())
    for wd in face:
        if wd["kind"] == "legend" and ">" in wd["text"]:          # the pedal prints its routings with a solid triangle
            for on in (0, 1):
                save(wd["img"] + ("_on.png" if on else "_off.png"), arrow_legend(wd, on))
        elif wd["kind"] == "lamp":
            st, n, (x, y, w, h) = CH.patch("led", wd["base"])
            save(wd["img"], stomp3d.frame(st, 1, n) if wd["on"] else CH.background().crop((x, y, x + w, y + h)))
        elif wd["kind"] == "button" and wd["param"].startswith("Save"):
            save(wd["on"], assets[wd["off"]])                      # SAVE acts on every touch: the key never stays lit
    for r in range(3):
        save("sig_%d.png" % r, sig_base(r))
        save("sig_%d_d.png" % r, sig_lit(r, "D"))
        save("sig_%d_w.png" % r, sig_lit(r, "W"))
    save("dip_on.png", dip_switch(True, DIP_W, DIP_H))
    save("dip_off.png", dip_switch(False, DIP_W, DIP_H))

    bg_pedal, bg_dips = draw_pedal_tab(), draw_dips_tab()
    for n, im in (("bg_pedal.png", bg_pedal), ("bg_dips.png", bg_dips)):
        im.convert("RGB").save(os.path.join(a.out, n), optimize=True)
    bg_bent = bent_board.render_page(bent_spec.SPEC)
    bg_bent.save(os.path.join(a.out, "bg_bent.png"), optimize=True)
    for n, im in bent_board.make_assets(bent_spec.SPEC).items():
        save(n, im)

    tui = build_tui(face, dips)
    with open(os.path.join(a.out, "TUI.json"), "w", encoding="utf-8", newline="\n") as f:
        f.write(dump_json(tui) + "\n")
    with open(os.path.join(a.out, "Q-Links.json"), "w", encoding="utf-8", newline="\n") as f:
        f.write(dump_json(build_qlinks()) + "\n")

    if a.preview:
        os.makedirs(a.preview, exist_ok=True)
        render_preview(bg_pedal, face, assets, pedal_qrects(face)[:1]).convert("RGB").save(os.path.join(a.preview, "Netherworld - PEDAL.png"))
        render_preview(bg_pedal, face, assets).convert("RGB").save(os.path.join(a.preview, "Netherworld - PEDAL (clean).png"))
        render_preview(bg_dips, dips, assets, [dip_qrect(0)]).convert("RGB").save(os.path.join(a.preview, "Netherworld - DIPS.png"))
        bent_board.page_with_widgets(bg_bent, bent_spec.SPEC, assets, bent_spec.DEMO).convert("RGB").save(
            os.path.join(a.preview, "Netherworld - BENT.png"))
    total = sum(os.path.getsize(os.path.join(a.out, n)) for n in os.listdir(a.out))
    print("make_skin: %d files, %.1f KB" % (len(os.listdir(a.out)), total / 1024))


if __name__ == "__main__":
    main()
