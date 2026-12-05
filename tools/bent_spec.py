"""bent_spec.py - Netherworld's BENT page: what goes on the cyan board (drawn by tools/bent_board.py).

The board is two DSP chips, U1 (the Dark channel) and U2 (the World channel), running from one clock crystal Y1, the
codec U3 between them and the jacks, and the 3.3 V regulator. A bat hangs in the copper. The bends:
  ALIAS      a pot across the crystal                       -> the DSP clock divided down: sample-and-hold, aliasing
  BIT DROP   the codec's low data lines cut                 -> fewer bits, grainy tails
  GLITCH     alligator clips on the delay-RAM address pins  -> the read address jumps back and repeats (or reverses)
  STARVE     a pot in series with the 3.3 V regulator       -> the chips sag on loud passages and sputter
  CROSSTALK  a bodge wire between U1's output and U2's input -> each channel leaks into the other, both ways
  HOWL       a wire from the output jack back to the input  -> a resonant feedback loop (MODIFY tunes it)
  CHIP       which DSP the first four bends hit: D / BOTH / W
  BEND       the toggle that switches all of it in (down = the stock pedal)

Cyan solder mask (the WORLD band's colour), a bat in the copper, REV GC-16. The cyan mask and the bat are registered
here, not in bent_board.py, so that file stays identical in every plugin (Revolver's and Bathhouse's way).
"""

import bent_board as bb

bb.MASKS.setdefault("cyan", dict(sub=(4, 34, 48), pour=(16, 98, 134), hi=(22, 116, 156), hi2=(44, 146, 188),
                                 hatch=(40, 140, 182), panel=(6, 20, 28), line=(206, 232, 242), dim=(178, 214, 230),
                                 edge=(4, 18, 26), bevel=(40, 128, 168)))

_mascot_mask = bb.mascot_mask


def _bat_mask(kind, x, y, s=1.0):
    """A bat, wings out (Netherworld's mascot)."""
    if kind != "bat":
        return _mascot_mask(kind, x, y, s)
    from PIL import Image, ImageDraw
    m = Image.new("L", (bb.W * bb.K, bb.H * bb.K), 0)
    d = ImageDraw.Draw(m)
    extras, dots = [], []

    def T(px, py):
        return (x + px * s, y + py * s)

    def ell(cx, cy, rx, ry, fill=255):
        ax, ay = T(cx, cy)
        bb._ell(d, ax, ay, rx * s, ry * s, fill)

    def poly(points, fill=255):
        d.polygon(bb.pts([T(*q) for q in points]), fill=fill)

    # wings: a top edge sweeping up to the wrists, a scalloped trailing edge between the finger tips
    left = [(120, 64), (84, 40), (40, 22), (6, 34), (0, 52), (18, 66), (34, 64), (44, 82), (62, 78), (74, 98), (92, 90),
            (104, 108), (120, 96)]
    poly(left)
    poly([(240 - px, py) for px, py in left])
    ell(120, 78, 22, 34)                                                   # body
    ell(120, 40, 18, 17)                                                   # head
    poly([(106, 34), (100, 6), (114, 26)])                                 # ears
    poly([(134, 34), (140, 6), (126, 26)])
    ell(113, 40, 3.2, 3.2, 0); ell(127, 40, 3.2, 3.2, 0)                   # eyes
    for k, (sx, sy) in enumerate(((18, 66), (44, 82), (74, 98))):          # finger bones, gold
        extras.append(([T(110, 60), T(sx, sy)], 1.4))
        extras.append(([T(130, 60), T(240 - sx, sy)], 1.4))
    for k in range(3):                                                     # a few sound waves off to the side
        extras.append((bb.bezier(T(262 + k * 12, 30 - k * 4), T(272 + k * 14, 50), T(272 + k * 14, 70), T(262 + k * 12, 90 + k * 4), 24), 1.6))
    return m, extras, dots


bb.mascot_mask = _bat_mask

Y1 = (612, 206)      # shared clock crystal
U1 = (420, 296)      # Dark DSP
U2 = (806, 296)      # World DSP
U3 = (612, 404)      # codec
REG = (262, 404)     # 3.3 V regulator


def parts(d, lyr):
    _ = lyr
    bb.dip(d, U1[0], U1[1], 28, 196, 58, ["DARK", "DSP"], print_size=15)
    bb.silk_text(d, (U1[0] - 98, U1[1] + 50), "U1", 15)
    bb.dip(d, U2[0], U2[1], 28, 196, 58, ["WORLD", "DSP"], print_size=15)
    bb.silk_text(d, (U2[0] - 98, U2[1] + 50), "U2", 15)
    bb.crystal(d, Y1[0], Y1[1], "32.768")
    bb.silk_text(d, (Y1[0] - 28, Y1[1] - 32), "Y1", 15)
    bb.ceramic(d, Y1[0] - 50, Y1[1] + 38, 10, "15p")
    bb.ceramic(d, Y1[0] + 50, Y1[1] + 38, 10, "15p")
    bb.dip(d, U3[0], U3[1], 16, 132, 44, ["CODEC"], print_size=14)
    bb.silk_text(d, (U3[0] - 66, U3[1] + 36), "U3  D0-D23", 13)
    bb.pot(d, 172, 226, 24, "ALIAS")
    bb.pot(d, 150, 404, 24, "STARVE")
    bb.film_box(d, REG[0], REG[1], 50, 22, "3V3")
    bb.electrolytic(d, 340, 404, 16, "C4 47u")
    bb.pot(d, 1100, 412, 22, "HOWL")
    bb.resistor(d, 930, 1010, 404)
    bb.silk_text(d, (950, 380), "R12", 13)


def on_tape(d, lyr):
    _ = lyr
    # GLITCH: three clipped address lines, wire stubs taped down next to U1
    for k, x in enumerate((222, 262, 302)):
        bb.leads(d, (x - 14, 196), (x + 14, 196), 2.4)
        bb.solder_joint(d, x - 14, 196, 4)
        bb.solder_joint(d, x + 14, 196, 4)


PRODUCT = "Netherworld"
TABS = ["PEDAL", "DIPS", "BENT"]
ACTIVE = 2
DEMO = {"Alias": (0.3, "/5.5"), "Bit Drop": (0.4, "11.2 bit"), "Glitch": (0.55, "55 %"), "Starve": (0.0, "Off"),
        "Crosstalk": (0.35, "35 %"), "Howl": (0.2, "20 %"), "Chip": (1, ""), "Bend": (1, "")}

SPEC = dict(
    mask="cyan",
    title="NETHERWORLD",
    rev="REV GC-16",
    mascot=("bat", 966, 152, 0.62),
    seed=21,
    top=[
        dict(kind="knob", param="Alias", name="Alias", to=(172, 202), pad_dx=139),
        dict(kind="knob", param="Bit Drop", name="Bit Drop", to=(560, 404)),
        dict(kind="knob", param="Glitch", name="Glitch", to=(320, 268)),
        dict(kind="knob", param="Starve", name="Starve", to=(262, 392)),
    ],
    bottom=[
        dict(kind="knob", param="Crosstalk", name="Crosstalk", to=(612, 296)),
        dict(kind="knob", param="Howl", name="Howl", to=(1100, 432)),
        dict(kind="seg", param="Chip", name="Chip", options=["D", "BOTH", "W"]),
        dict(kind="toggle", param="Bend", name="BEND"),
    ],
    traces=[
        [(Y1[0] - 30, Y1[1]), (540, 206), (520, 226), (520, 266)],      # Y1 -> U1
        [(Y1[0] + 30, Y1[1]), (686, 206), (706, 226), (706, 266)],      # Y1 -> U2
        [(518, 312), (560, 312), (580, 332), (580, 386)],                 # U1 <-> codec
        [(708, 312), (664, 312), (644, 332), (644, 386)],                 # U2 <-> codec
        [(287, 404), (324, 404)],                                         # regulator -> rails
        [(356, 404), (380, 404), (400, 384), (400, 330)],
    ],
    parts=parts,
    tape=[(262, 196, 150, 36, -2.5, 41)],
    on_tape=on_tape,
    wires=[
        ((188, 226), (236, 182), (420, 160), (Y1[0] - 26, Y1[1] - 8), (240, 200, 40)),        # ALIAS pot across Y1
        ((500, 330), (580, 356), (690, 250), (722, 318), (60, 160, 236)),                      # CROSSTALK U1 out -> U2 in
        ((1100, 396), (1180, 330), (1220, 470), (1060, 470), (236, 236, 236)),                 # HOWL: out jack -> in
    ],
    leads=[((322, 270), (262, 196), -60, -120, (220, 40, 40), 60)],
    glue=[(612, 236, 16, 10)],
    kapton=[(806, 360, 34, 16, 14, 23)],
    sticker=(1186, 206),
    notes=[
        (150, 162, "lick the crystal", 19, -3),
        (470, 440, "cut the LSBs", 19, 2),
        (40, 300, "kill the", 20, 6),
        (40, 322, "juice", 20, 6),
        (640, 250, "chips talking", 19, -2),
        (1110, 352, "feed it back", 19, 4),
        (342, 156, "jumpy", 18, 4),
        (1120, 448, "flip it", 20, -5),
    ],
    arrows=[[(78, 330), (110, 370), (136, 396)]],
    skulls=[(1150, 160, 10)],
    stars=[(128, 186), (1244, 446)],
    tag=(980, 436),
    legend=(330, 452),
)
