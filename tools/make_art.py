#!/usr/bin/env python3
"""
Generates every picture and animation of the alarm clock, and the numbers its code is written from. Nothing is
random: each pixel is computed here, so two runs give identical files.

    src/images/d<set><0-9>.png     the clock's own digits, 9x13: w (day, white), a (an alarm, amber), d (dim: an
                                   alarm that is off, the field that is not being set), s (snooze, blue) and
                                   n (night: thin and red)
    src/images/c<set>.png          the colon of each set but s, 2x13
    src/images/bell_on.png, bell_off.png, bell_n.png
                                   the small bell beside the time: lit, hollow (no alarm is on), and the night's
    src/images/back_bell.png, back_zz.png, back_sun.png
                                   pictures for the back display, gray + alpha
    src/animations/alarm.anim      what moves on the front display, 72x16 at 25 fps: ring, ring_loud, snooze,
                                   hold, done
    src/images/<theme>_*.png, src/animations/alarm_<theme>.anim
                                   the same in the colors of each other theme (THEMES below, section 17 of
                                   DESIGN.md): the digit sets w, a and s, the colons cw and ca, bell_on, and the
                                   animation. The files above are the default theme's and never change.
    src/appmeta/icon_front_8x8.png, icon_back_11x11.png
                                   the app's icons, drawn at their own size
    tools/clock.json               the layout, the colors, the sections, the ring stages, the sounds, the
                                   settings: the same data DESIGN.md prints, for the code
    tools/sheets/*.png             mock-ups of every screen, every frame of every section, and themes.png: the
                                   front display in every theme (not committed)

Run it with the workspace's Python (3.14 + Pillow), from the app folder, after make_sounds.py (it reads
tools/sounds.json):

    ../../.tools/venv/bin/python tools/make_art.py            everything
    ../../.tools/venv/bin/python tools/make_art.py --spec     the same, and the tables of DESIGN.md on stdout

The .anim file is packed with the firmware's own encoder (scripts/seq2anim.py). FIRMWARE points at a copy of
busybar-firmware; without it the copy in <workspace>/.tools is used.

The display is split once and for all (section 9 of DESIGN.md). The time has x 0..45, in digits of the app's own
that never change place: a digit is a picture at a fixed x, so a wheel step swaps one picture. The side column,
x 48..71, belongs to the code on the clock and on an alarm's card (the bell, the next alarm, the days) and to the
animation while an alarm rings, snoozes or is switched off. Row 15 under the time is the cursor's while a time is
being set and the animation's while an alarm rings. No frame of the animation lights a pixel of the time, and no
two elements of any screen light the same pixel: both are checked here, by drawing every mock-up from the same
element lists the code is to send.

The mock-ups use the firmware's real fonts when the BUSY Bar Emulator is installed (it ships them as TTF files;
BUSY_FONTS can point at another folder). Without them the texts are drawn in stand-in letters of the same widths.
Only the sheets depend on that: nothing in src/ does.
"""

import hashlib
import json
import os
import struct
import sys
import tempfile
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

HERE = Path(__file__).resolve().parent
APP = HERE.parent
FIRMWARE = Path(os.environ.get("FIRMWARE", HERE.parents[2] / ".tools/busybar-firmware"))
SHEETS = HERE / "sheets"

W, H = 72, 16
BACK_W, BACK_H, BACK_FREE = 160, 80, 137  # the back display; the firmware's status icons start at x 137
FPS = 25
FRAME_MS = 1000 // FPS
CLEAR = (0, 0, 0, 0)
ANIM = "animations/alarm.anim"


def rgb(hex_color):
    """An opaque color from '#RRGGBB'."""
    red, green, blue = bytes.fromhex(hex_color.lstrip("#"))
    return (red, green, blue, 255)


def hex_of(color):
    return "#%02X%02X%02X" % color[:3]


def rgba_hex(color):
    return hex_of(color) + "FF"


class Bitmap:
    """A small picture kept as the pixels that are lit: {(x, y): color}. Everything else is transparent."""

    def __init__(self, width=W, height=H):
        self.width, self.height = width, height
        self.lit = {}

    def plot(self, x, y, color):
        """Lights one pixel; outside the picture nothing happens."""
        if 0 <= x < self.width and 0 <= y < self.height:
            self.lit[(x, y)] = color

    def box(self, x, y, width, height, color):
        for dy in range(height):
            for dx in range(width):
                self.plot(x + dx, y + dy, color)

    def stamp(self, other, dx=0, dy=0):
        for (x, y), color in other.lit.items():
            self.plot(x + dx, y + dy, color)

    def picture(self):
        """The bitmap as an RGBA image."""
        im = Image.new("RGBA", (self.width, self.height), CLEAR)
        for at, color in self.lit.items():
            im.putpixel(at, color)
        return im

    def colors(self):
        return set(self.lit.values())

    def __eq__(self, other):
        return (self.width, self.height, self.lit) == (other.width, other.height, other.lit)


def cells(shape):
    """The marked cells of a drawing made of text rows: [(x, y, letter)] for everything but '.'."""
    rows = shape.strip("\n").split("\n")
    assert len({len(row) for row in rows}) == 1, f"ragged drawing:\n{shape}"
    return [(x, y, mark) for y, row in enumerate(rows) for x, mark in enumerate(row) if mark != "."]


# ------------------------------------------------------------------------------------------------ the colors

# On the LEDs a dark color is as good as off, so every color that has to be read has one channel near full.
# The three marked "low" are meant to be barely there: a line at rest, a bell that was silenced, an old Z.
WHITE = rgb("#FFF1D6")  # the time by day and while an alarm rings: a warm white
AMBER = rgb("#FFB000")  # an alarm: its time, its bell, the next alarm on the clock
DIM = rgb("#8C7C6C")  # an alarm that is off; the field that is not being set; captions
NIGHT = rgb("#D02000")  # everything on the clock at night: red only, and thin digits
BLUE = rgb("#6EA8FF")  # snooze: the Zs, the minutes, the countdown
CURSOR = rgb("#FFFFFF")  # the line under the field being set
YELLOW = rgb("#FFE27A")  # the bell's shine and clapper, sound arcs, the sun's rays
GOLD = rgb("#FFD23F")  # the bell when it is loud, the sun
PALE = rgb("#FFF0A8")  # the heart of the sun, the loud bell's shine
HOT = rgb("#FF5A1E")  # the sound arcs of the loud stages
LOW_AMBER = rgb("#8A4A00")  # low: the line under the time between two rings, the silenced bell
LOW_BLUE = rgb("#3D62B8")  # low: the Zs that are already up

LED = {"ring": "#FFB000FF", "snooze": "#3060FFFF", "done": "#FFD23FFF", "armed": "#00FF60FF"}

# ------------------------------------------------------------------------------------------------ the themes
#
# A theme names every color of the front display by what it is for. The first theme is the palette above, and
# its files keep the names they had before there were themes, byte for byte (checked against the two hashes
# below), so code that knows nothing of themes still runs. Two colors are the same in every theme, on purpose:
#   night  red is the color that disturbs dark-adapted eyes and sleep least, and a theme is a taste, not a reason
#          to put blue or green light beside a bed. It is also one LED color per pixel, the dimmest a pixel can be.
#   dim    "off" is not a color of the theme: it is the absence of it. One gray, already seen on the bar.
# Both are colors nobody can judge without the real LEDs, so sharing them keeps that list from growing sixfold.
ROLES = {
    "time": "the time by day and while an alarm rings, snoozes or is switched off (digit set w); ALARMS WON'T RING under CLOSE?",
    "accent": "an alarm: its digits (set a), its bell, its number, the next alarm on the clock, a value being chosen, how long until it rings, CLOSE?; in the animation the bell and the line under the time",
    "snooze": "snooze: its minutes (set s), MIN, the countdown, the newest Z",
    "dim": "off, not being set, captions such as DAYS and RINGS IN (set d, the hollow bell): the same in every theme",
    "night": "the night clock (set n, its bell, its texts): the same in every theme",
    "cursor": "the line under the field being set; the bar that fills while a button is held",
    "shine": "animation: the bell's shine and clapper, the gentle sound arcs, the comet of the loud line (also the small bell's shine)",
    "loud": "animation: the bell of the loud stages",
    "loud_shine": "animation: the loud bell's shine and clapper",
    "hot": "animation: the sound arcs of the loud stages",
    "low": "animation, low: the line between two rings, the silenced bell while a button is held",
    "snooze_low": "animation, low: the Zs already up",
    "sun": "animation: the sun, and the full bar of a hold",
    "sun_core": "animation: the heart of the sun",
    "ray": "animation: the sun's rays",
}
CODE_ROLES = ("time", "accent", "snooze", "dim", "night", "cursor")  # the colors the code itself draws with
ANIM_ROLES = ("accent", "shine", "loud", "loud_shine", "hot", "cursor", "snooze", "snooze_low", "low", "sun", "sun_core", "ray")
BRIGHT_ROLES = ("time", "accent", "snooze", "night", "cursor", "shine", "loud", "loud_shine", "hot", "sun", "sun_core", "ray")
LOW_ROLES = ("low", "snooze_low")
SHARED_ROLES = ("dim", "night")
DEFAULT_THEME = "classic"


def make_theme(key, label, look, led_snooze=None, **colors):
    tones = {role: rgb(value) for role, value in colors.items()} | {"dim": DIM, "night": NIGHT}
    assert set(tones) == set(ROLES), f"{key}: {sorted(set(ROLES) ^ set(tones))}"
    first = key == DEFAULT_THEME
    led = {"ring": rgba_hex(tones["accent"]), "snooze": led_snooze or rgba_hex(tones["snooze"]), "done": rgba_hex(tones["sun"]), "armed": LED["armed"]}
    return {"key": key, "label": label, "look": look, "prefix": "" if first else f"{key}_", "anim": "animations/alarm.anim" if first else f"animations/alarm_{key}.anim", "led": led, **tones}


THEMES = [
    make_theme(
        "classic", "Classic (amber)", "a warm white clock, amber alarms, a blue snooze, a golden sun: the palette the clock was drawn in",
        led_snooze=LED["snooze"],
        time="#FFF1D6", accent="#FFB000", snooze="#6EA8FF", cursor="#FFFFFF", shine="#FFE27A", loud="#FFD23F", loud_shine="#FFF0A8",
        hot="#FF5A1E", low="#8A4A00", snooze_low="#3D62B8", sun="#FFD23F", sun_core="#FFF0A8", ray="#FFE27A",
    ),
    make_theme(
        "ice", "Ice (cyan)", "a winter morning: a cool white clock, cyan alarms, a lavender snooze, a pale sun with icy rays",
        time="#E4F3FF", accent="#35D0FF", snooze="#A98BFF", cursor="#FFFFFF", shine="#C4F2FF", loud="#A8ECFF", loud_shine="#FFFFFF",
        hot="#4D8CFF", low="#1C6A8A", snooze_low="#5F4AB8", sun="#FFF3B0", sun_core="#FFFFFF", ray="#C4F2FF",
    ),
    make_theme(
        "mint", "Mint (green)", "fresh: a greenish white clock, mint green alarms, a sky blue snooze, lime arcs when it gets loud",
        time="#EAFFE6", accent="#4DFF88", snooze="#6EC6FF", cursor="#FFFFFF", shine="#C8FFD8", loud="#A6FFC0", loud_shine="#FFFFFF",
        hot="#E6FF3D", low="#1E8A46", snooze_low="#3D6EB8", sun="#FFE27A", sun_core="#FFF8D0", ray="#C8FFD8",
    ),
    make_theme(
        "rose", "Rose (pink)", "soft: a rosy white clock, pink alarms, a lavender snooze, a peach sun",
        time="#FFEDEA", accent="#FF5FA2", snooze="#A98BFF", cursor="#FFFFFF", shine="#FFC4DC", loud="#FF9AC4", loud_shine="#FFE4EE",
        hot="#FF3D5A", low="#8A2E54", snooze_low="#5F4AB8", sun="#FFC46B", sun_core="#FFF0D0", ray="#FFC4DC",
    ),
    make_theme(
        "grape", "Grape (violet)", "dusk: a lavender white clock, violet alarms, a teal snooze, magenta arcs, a golden sun with lilac rays",
        time="#F0E6FF", accent="#B56BFF", snooze="#3DE0C8", cursor="#FFFFFF", shine="#E0C8FF", loud="#D4A6FF", loud_shine="#FFFFFF",
        hot="#FF4FD8", low="#5A2E8A", snooze_low="#2EB8A4", sun="#FFD86B", sun_core="#FFF6D8", ray="#E0C8FF",
    ),
]
CLASSIC = THEMES[0]
# The default theme's files as they were before there were themes: sha256 of alarm.anim, and of its 57 front
# pictures (name, size and RGBA pixels of each, in name order).
CLASSIC_ANIM_SHA = "77d276399816d0580484b5b3024c98b1ac98baec2679f9143782674b557787e1"
CLASSIC_PICTURES_SHA = "6c7c8537cf14ac3e2db849ac6b098f5a0769b58d018e6206e07dd4bab6dd3636"


def anim_palette(theme):
    return {theme[role] for role in ANIM_ROLES}


def hue(color):
    """A color as the LEDs' mix, whatever its level: each channel as a share of the strongest."""
    top = max(color[:3])
    return tuple(c / top for c in color[:3])


def apart(a, b):
    """How far two colors are apart as mixes: 0 the same mix, about 1.4 two different pure LED colors."""
    return sum((x - y) ** 2 for x, y in zip(hue(a), hue(b))) ** 0.5


APART_MIN = 0.35  # time, accent and snooze of a theme are at least this far apart, and the accent from the night's red
LOW_BAND = (0x8A, 0xB8)  # the strongest channel of a low color: the band of the default's two, the only lows seen on the bar


def check_themes():
    assert [t["key"] for t in THEMES][0] == DEFAULT_THEME and len({t["key"] for t in THEMES}) == len(THEMES) and 4 <= len(THEMES) <= 6
    assert (CLASSIC["time"], CLASSIC["accent"], CLASSIC["snooze"], CLASSIC["cursor"], CLASSIC["shine"], CLASSIC["loud"], CLASSIC["loud_shine"], CLASSIC["hot"], CLASSIC["low"], CLASSIC["snooze_low"]) == (WHITE, AMBER, BLUE, CURSOR, YELLOW, GOLD, PALE, HOT, LOW_AMBER, LOW_BLUE)
    assert CLASSIC["led"] == LED
    for theme in THEMES:
        key = theme["key"]
        assert key.isalpha() and key.islower() and len(key) <= 8, key
        # On the LEDs a dark color is as good as off: everything that has to be read has one channel near full.
        for role in BRIGHT_ROLES:
            assert max(theme[role][:3]) >= 0xD0, f"{key} {role}: {hex_of(theme[role])} is too dark for the LEDs"
        for role in LOW_ROLES:
            assert LOW_BAND[0] <= max(theme[role][:3]) <= LOW_BAND[1], f"{key} {role}: {hex_of(theme[role])} is outside the band of the lows"
        for role in SHARED_ROLES:
            assert theme[role] == CLASSIC[role], f"{key}: {role} is the same in every theme"
        # A card is not taken for the clock, nor a snooze for either: three different mixes.
        for a, b in (("time", "accent"), ("time", "snooze"), ("accent", "snooze"), ("accent", "night")):
            assert apart(theme[a], theme[b]) >= APART_MIN, f"{key}: {a} and {b} are only {apart(theme[a], theme[b]):.2f} apart"
        # The time is the pale one and the alarm the saturated one, as in the default: the weakest channel of
        # the time is well up, the accent's is well down.
        assert min(theme["time"][:3]) >= 0x90 and min(theme["accent"][:3]) <= 0x70, key
        # The clock is the lightest thing on the display: more light than an alarm's digits or a snooze's.
        assert sum(theme["time"][:3]) > max(sum(theme["accent"][:3]), sum(theme["snooze"][:3])), key
        # Off is clearly dimmer than on.
        assert max(theme["dim"][:3]) <= 0.6 * max(theme["accent"][:3])
        # Blue LEDs alone look dark beside the others: nothing that has to be read leans on blue only.
        for role in BRIGHT_ROLES:
            assert max(theme[role][:2]) >= 0x60, f"{key} {role}: {hex_of(theme[role])} is blue only"
        # The loud bell is not the gentle bell, and its arcs are not the bell.
        assert theme["loud"] != theme["accent"] and apart(theme["hot"], theme["loud"]) >= 0.2, key
    assert NIGHT[0] == max(NIGHT[:3]) and NIGHT[1] < 0x40 and NIGHT[2] == 0, "the night is red"
    for a in range(len(THEMES)):
        for b in range(a):
            assert apart(THEMES[a]["accent"], THEMES[b]["accent"]) >= 0.3, f"{THEMES[a]['key']} and {THEMES[b]['key']} have nearly the same alarm color"

# The back display shows 16 grays.
BACK_GRAY = {"bright": 255, "plain": 170, "quiet": 119}
BACK_COLOR = {name: "#%02X%02X%02XFF" % (g, g, g) for name, g in BACK_GRAY.items()}

# ------------------------------------------------------------------------------------------------ the layout

DIGIT_W, DIGIT_H = 9, 13
DIGIT_Y = 1  # a digit has rows 1..13
CELL_X = (0, 11, 26, 37)  # the four digits of a time: tens and ones of the hour, tens and ones of the minute
COLON_X, COLON_W = 22, 2
TIME_X1 = CELL_X[3] + DIGIT_W - 1  # 45: the time's last column
FIELD = {"hour": (CELL_X[0], CELL_X[1] + DIGIT_W - CELL_X[0]), "min": (CELL_X[2], CELL_X[3] + DIGIT_W - CELL_X[2])}  # x, width
CURSOR_Y = 15
SIDE_X = 48  # the side column: x 48..71
SIDE_W = W - SIDE_X
LINE1_Y, LINE2_Y = -1, 7  # `small` text at these y has its letters on rows 1..5 and 9..13
CAPTION_Y, VALUE_Y = -2, 5  # the caption (`small`, rows 0..4) and the value (`bold`, rows 7..13) of a choice
BELL_XY = (SIDE_X, 0)  # the 7x7 bell, rows 0..6
NIGHT_BELL_XY = (SIDE_X + 1, 1)  # the 5x5 bell of the night, rows 1..5
INDEX_X = SIDE_X + 9  # the alarm's number beside its bell
AMPM_X = W  # `align: top_right`: the letters end at x 70
MIN_X = 23  # "MIN" after the snooze's minutes

SETS = {"w": WHITE, "a": AMBER, "d": DIM, "s": BLUE, "n": NIGHT}
SET_USE = {
    "w": "the time by day, and while an alarm rings, snoozes or is switched off",
    "a": "an alarm that is on; the field being set",
    "d": "an alarm that is off; the field not being set",
    "s": "the minutes of a snooze",
    "n": "the time at night: thin strokes, red only",
}
COLON_SETS = ("w", "a", "d", "n")
SET_ROLE = {"w": "time", "a": "accent", "d": "dim", "s": "snooze", "n": "night"}
THEMED_SETS = ("w", "a", "s")  # these sets, their colons and bell_on.png exist once per theme; d and n once for all


def is_themed(name):
    """Whether a front picture exists once per theme: the digits and colons of the sets w, a and s, and bell_on."""
    return name == "bell_on.png" or (name[0] in "dc" and name[1] in THEMED_SETS)


def picture_name(name, theme=CLASSIC):
    """The file of a front picture in a theme: `dw3.png` is `ice_dw3.png` in the theme ice, `dn3.png` is itself."""
    return theme["prefix"] + name if is_themed(name) else name

# ------------------------------------------------------------------------------------------------ the digits

BOLD_DIGITS = """
..#####.. ....##... ..#####.. ..#####.. ......##. ########. ..#####.. ######### ..#####.. ..#####..
.#######. ...###... .#######. .#######. .....###. ########. .#######. ######### .#######. .#######.
##.....## ..####... ##.....## ##.....## ....####. ##....... ##.....## .......## ##.....## ##.....##
##.....## .##.##... .......## .......## ...##.##. ##....... ##....... ......##. ##.....## ##.....##
##.....## ....##... .......## .......## ..##..##. ##....... ##....... ......##. ##.....## ##.....##
##.....## ....##... ......##. ...#####. .##...##. #######.. #######.. .....##.. .#######. ##.....##
##.....## ....##... .....##.. ...#####. ##....##. ########. ########. .....##.. .#######. .########
##.....## ....##... ....##... .......## ######### .......## ##.....## ....##... ##.....## ..#######
##.....## ....##... ...##.... .......## ######### .......## ##.....## ....##... ##.....## .......##
##.....## ....##... ..##..... .......## ......##. .......## ##.....## ...##.... ##.....## .......##
##.....## ....##... .##...... ##.....## ......##. ##.....## ##.....## ...##.... ##.....## ##.....##
.#######. ..######. ######### .#######. ......##. .#######. .#######. ...##.... .#######. .#######.
..#####.. ..######. ######### ..#####.. ......##. ..#####.. ..#####.. ...##.... ..#####.. ..#####..
"""

THIN_DIGITS = """
..#####.. ....#.... ..#####.. ..#####.. .......#. ######### ..#####.. ######### ..#####.. ..#####..
.#.....#. ...##.... .#.....#. .#.....#. ......##. #........ .#.....#. ........# .#.....#. .#.....#.
#.......# ..#.#.... #.......# #.......# .....#.#. #........ #.......# ........# #.......# #.......#
#.......# ....#.... ........# ........# ....#..#. #........ #........ .......#. #.......# #.......#
#.......# ....#.... ........# ........# ...#...#. #........ #........ .......#. #.......# #.......#
#.......# ....#.... .......#. .......#. ..#....#. ######... #.#####.. ......#.. .#.....#. #.......#
#.......# ....#.... ......#.. ...####.. .#.....#. ......##. ##.....#. ......#.. ..#####.. .#.....##
#.......# ....#.... .....#... .......#. #......#. ........# #.......# .....#... .#.....#. ..#####.#
#.......# ....#.... ....#.... ........# ######### ........# #.......# .....#... #.......# ........#
#.......# ....#.... ...#..... ........# .......#. ........# #.......# ....#.... #.......# ........#
#.......# ....#.... ..#...... #.......# .......#. #.......# #.......# ....#.... #.......# #.......#
.#.....#. ....#.... .#....... .#.....#. .......#. .#.....#. .#.....#. ....#.... .#.....#. .#.....#.
..#####.. ..#####.. ######### ..#####.. .......#. ..#####.. ..#####.. ....#.... ..#####.. ..#####..
"""

BOLD_COLON = (3, 4, 8, 9)  # the rows of the colon's two dots, each 2 px wide
THIN_COLON = (4, 8)  # the night's colon: two single rows


def parse_digits(sheet):
    """Ten glyphs from a sheet whose rows hold one row of every digit: [set of (x, y)] for 0..9."""
    rows = [line.split() for line in sheet.strip("\n").split("\n")]
    assert len(rows) == DIGIT_H and all(len(row) == 10 and all(len(part) == DIGIT_W for part in row) for row in rows)
    return [{(x, y) for y, row in enumerate(rows) for x, mark in enumerate(row[digit]) if mark == "#"} for digit in range(10)]


BOLD = parse_digits(BOLD_DIGITS)
THIN = parse_digits(THIN_DIGITS)


def digit_bitmap(kind, digit, theme=CLASSIC):
    canvas = Bitmap(DIGIT_W, DIGIT_H)
    for x, y in (THIN if kind == "n" else BOLD)[digit]:
        canvas.plot(x, y, theme[SET_ROLE[kind]])
    return canvas


def colon_bitmap(kind, theme=CLASSIC):
    canvas = Bitmap(COLON_W, DIGIT_H)
    for y in THIN_COLON if kind == "n" else BOLD_COLON:
        canvas.box(0, y, COLON_W, 1, theme[SET_ROLE[kind]])
    return canvas


def check_digits():
    for name, glyphs in (("bold", BOLD), ("thin", THIN)):
        assert len({frozenset(g) for g in glyphs}) == 10, f"{name}: two digits look the same"
        for digit, glyph in enumerate(glyphs):
            ys = {y for _, y in glyph}
            assert ys == set(range(DIGIT_H)), f"{name} {digit}: a row is empty"
            if digit != 1:
                assert {x for x, _ in glyph} == set(range(DIGIT_W)), f"{name} {digit}: does not fill its cell"
            # Any two digits differ in at least seven pixels (6 and 8, 3 and 8 are the closest pairs).
            for other in range(digit):
                assert len(glyph ^ glyphs[other]) >= 7, f"{name}: {other} and {digit} are too alike"
    # The night's digits are the same shapes with about half the light.
    for digit in range(10):
        assert len(THIN[digit]) <= 0.62 * len(BOLD[digit]), f"night {digit}: too many pixels lit"
    assert CELL_X[1] - CELL_X[0] == CELL_X[3] - CELL_X[2] == DIGIT_W + 2
    assert COLON_X - (CELL_X[1] + DIGIT_W) == CELL_X[2] - (COLON_X + COLON_W) == 2
    assert TIME_X1 == 45 and SIDE_X - TIME_X1 == 3


# ----------------------------------------------------------------------------------------------- the sprites

SMALL_BELL = {
    "on": """
...o...
..ooo..
.olooo.
.olooo.
.ooooo.
ooooooo
...l...
""",
    "off": """
...o...
..o.o..
.o...o.
.o...o.
.o...o.
ooooooo
...o...
""",
    "n": """
..o..
.ooo.
.ooo.
ooooo
..o..
""",
}


def small_bell(name, theme=CLASSIC):
    tones = {"on": {"o": theme["accent"], "l": theme["shine"]}, "off": {"o": theme["dim"]}, "n": {"o": theme["night"]}}[name]
    return sprite(SMALL_BELL[name], tones)


def front_pictures(theme=CLASSIC):
    """{its name in the default theme: bitmap} of the front display's pictures, in a theme's colors."""
    out = {f"d{kind}{digit}.png": digit_bitmap(kind, digit, theme) for kind in SETS for digit in range(10)}
    out |= {f"c{kind}.png": colon_bitmap(kind, theme) for kind in COLON_SETS}
    out |= {f"bell_{name}.png": small_bell(name, theme) for name in SMALL_BELL}
    return out


# The bell of the ringing screens, 11x11: nine rows of body, two of clapper.
BELL = """
.....o.....
....ooo....
...ooooo...
..olooooo..
..olooooo..
..olooooo..
.olooooooo.
.ooooooooo.
ooooooooooo
....ccc....
.....c.....
"""
BELL_X, BELL_Y = 54, 2  # its body has x 54..64 at rest, rows 2..10; the clapper rows 11..12
BELL_BODY_ROWS = 9


def bell_tones(tone, theme):
    body, shine = {"soft": ("accent", "shine"), "loud": ("loud", "loud_shine"), "held": ("low", "low")}[tone]
    return {"o": theme[body], "l": theme[shine], "c": theme[shine]}


BELL_MID = BELL_X + 5  # 59: the bell's middle column, and the sun's
# Sound arcs, as columns away from the bell's middle and the rows they light.
ARC_SMALL = ((8, (4, 8)), (9, (5, 6, 7)))
ARC_BIG = ((10, (2, 10)), (11, (3, 4, 5, 6, 7, 8, 9)))

ZS = (  # the three Zs of a snooze: the drawing, its top left corner
    ("""
#####
...#.
..#..
.#...
#####
""", (49, 2)),
    ("""
####
..#.
.#..
####
""", (57, 1)),
    ("""
###
.#.
###
""", (64, 0)),
)

SUN = """
..ooo..
.ooooo.
ooolooo
oollloo
ooolooo
.ooooo.
..ooo..
"""
SUN_Y = 8  # the row of the sun's middle when it is up
RAYS_NEAR = ((0, -5), (0, 5), (-5, 0), (5, 0), (-4, -4), (4, -4), (-4, 4), (4, 4))
RAYS_FAR = ((0, -6), (0, 6), (-6, 0), (6, 0), (-5, -5), (5, -5), (-5, 5), (5, 5))

ICON_FRONT = """
...oo...
..oloo..
.oloooo.
.oloooo.
.oooooo.
oooooooo
........
...cc...
"""


def sprite(shape, tones, width=None, height=None):
    marks = cells(shape)
    canvas = Bitmap(width or max(x for x, _, _ in marks) + 1, height or max(y for _, y, _ in marks) + 1)
    for x, y, mark in marks:
        canvas.plot(x, y, tones[mark])
    return canvas


def put_bell(canvas, tilt=0, tone="soft", theme=CLASSIC):
    """The big bell, hung from its top: every row slides sideways by its share of `tilt` (the bottom row by all
    of it), and the clapper swings a px further."""
    tones = bell_tones(tone, theme)
    side = (tilt > 0) - (tilt < 0)
    for x, y, mark in cells(BELL):
        if y < BELL_BODY_ROWS:
            shift = side * ((abs(tilt) * y * 2 + BELL_BODY_ROWS - 1) // (2 * (BELL_BODY_ROWS - 1)))
        else:
            shift = tilt + side
        canvas.plot(BELL_X + x + shift, BELL_Y + y, tones[mark])


def put_arcs(canvas, side, arcs, color):
    """Sound arcs beside the bell: side is -1 (left) or 1 (right)."""
    for away, rows in arcs:
        for y in rows:
            canvas.plot(BELL_MID + side * away, y, color)


def put_line(canvas, color, first=0, last=TIME_X1):
    """The line under the time, row 15."""
    for x in range(max(0, first), min(TIME_X1, last) + 1):
        canvas.plot(x, CURSOR_Y, color)


# ------------------------------------------------------------------------------------------------- the frames

RING_FRAMES = 50
RING_SWING = 28  # the bell swings for this many frames of the loop and hangs still for the rest


def ring_frame(k, theme=CLASSIC):
    """The gentle ring, a loop of two seconds: ding, dong, ding, dong, and a breath."""
    canvas = Bitmap()
    tilt = (1, 0, -1, 0)[(k // 4) % 4] if k < RING_SWING else 0
    put_bell(canvas, tilt, "soft", theme)
    if tilt:
        put_arcs(canvas, tilt, ARC_SMALL, theme["shine"])
    put_line(canvas, theme["accent"] if k < RING_SWING else theme["low"])
    return canvas


LOUD_FRAMES = 25
LOUD_SWING = 16
COMET = 8  # px of the bright part that runs along the line


def loud_frame(k, theme=CLASSIC):
    """The loud ring, a loop of one second: the bell shakes hard, arcs on both sides, a comet runs under the time."""
    canvas = Bitmap()
    tilt = (2, 0, -2, 0)[(k // 2) % 4] if k < LOUD_SWING else 0
    put_bell(canvas, tilt, "loud", theme)
    if k < LOUD_SWING:
        if tilt:
            put_arcs(canvas, 1 if tilt > 0 else -1, ARC_SMALL, theme["hot"])
            put_arcs(canvas, 1 if tilt > 0 else -1, ARC_BIG, theme["hot"])
        else:
            put_arcs(canvas, -1, ARC_SMALL, theme["hot"])
            put_arcs(canvas, 1, ARC_SMALL, theme["hot"])
    put_line(canvas, theme["accent"])
    put_line(canvas, theme["shine"], 2 * k - COMET + 1, 2 * k)
    return canvas


SNOOZE_FRAMES = 75
SNOOZE_STEP = 25  # a new Z every second
SNOOZE_ROWS = 7  # the Zs keep to rows 0..6: the countdown is under them


def snooze_frame(k, theme=CLASSIC):
    """Snoozing, a loop of three seconds: Z, Z z, Z z z."""
    canvas = Bitmap()
    newest = k // SNOOZE_STEP
    for index, (shape, (x0, y0)) in enumerate(ZS[: newest + 1]):
        for x, y, _ in cells(shape):
            canvas.plot(x0 + x, y0 + y, theme["snooze"] if index == newest else theme["snooze_low"])
    return canvas


HOLD_FRAMES = 20
HOLD_FILL = 12  # the bar under the time is full after this many frames


def hold_frame(k, theme=CLASSIC):
    """A button is held on a ringing or snoozing alarm: the bell is silent and dark, and a bar fills under the
    time. When it is full and the button is still down, the alarm is off."""
    canvas = Bitmap()
    put_bell(canvas, 0, "held", theme)
    if k < HOLD_FILL:
        put_line(canvas, theme["cursor"], 0, (TIME_X1 + 1) * (k + 1) // HOLD_FILL - 1)
    else:
        put_line(canvas, theme["sun"])
    return canvas


DONE_FRAMES = 60
DONE_BAR = 4  # the full bar stays this long, then runs off to the right, into the sun
DONE_RISE = 3  # frames per px of the sun's way up
DONE_UP = 30  # the frame the sun is up
DONE_NEAR, DONE_FAR = 34, 40  # the rays come out
DONE_TWINKLE = (46, 52)  # the far rays go and come back


def done_frame(k, theme=CLASSIC):
    """The alarm is off: the bar runs into the side column and the sun comes up there. Its last frame stays."""
    canvas = Bitmap()
    if k < DONE_BAR:
        put_line(canvas, theme["sun"])
    else:
        put_line(canvas, theme["sun"], 6 * (k - DONE_BAR + 1))
    cy = SUN_Y + max(0, (DONE_UP - k + DONE_RISE - 1) // DONE_RISE)
    tones = {"o": theme["sun"], "l": theme["sun_core"]}
    for x, y, mark in cells(SUN):
        canvas.plot(BELL_MID - 3 + x, cy - 3 + y, tones[mark])
    if k >= DONE_NEAR:
        for dx, dy in RAYS_NEAR:
            canvas.plot(BELL_MID + dx, cy + dy, theme["ray"])
    if k >= DONE_FAR and not DONE_TWINKLE[0] <= k < DONE_TWINKLE[1]:
        for dx, dy in RAYS_FAR:
            canvas.plot(BELL_MID + dx, cy + dy, theme["ray"])
    return canvas


def sections(theme=CLASSIC):
    """(name, frames, loop, what it shows) of every section, in a theme's colors."""
    return [
        ("ring", [ring_frame(k, theme) for k in range(RING_FRAMES)], True, "an alarm rings, stages 1 and 2: the bell swings four times and hangs still; the line under the time glows with it"),
        ("ring_loud", [loud_frame(k, theme) for k in range(LOUD_FRAMES)], True, "stages 3 and 4: the bell shakes hard, arcs on both sides, a comet runs along the line"),
        ("snooze", [snooze_frame(k, theme) for k in range(SNOOZE_FRAMES)], True, "snoozing: a Z, a second, a third, one a second"),
        ("hold", [hold_frame(k, theme) for k in range(HOLD_FRAMES)], False, "a button is held: the bell goes dark, a bar fills under the time in 480 ms and turns gold"),
        ("done", [done_frame(k, theme) for k in range(DONE_FRAMES)], False, "the alarm is off: the bar runs into the side column and the sun comes up; the last frame stays"),
    ]


def in_time(x, y):
    """Whether a pixel belongs to the time: its digits and the two columns after them."""
    return x < SIDE_X and y != CURSOR_Y


def check_sections(named, theme=CLASSIC):
    part = {name: frames for name, frames, _, _ in named}
    for name, frames, _, _ in named:
        for k, frame in enumerate(frames):
            assert frame.colors() <= anim_palette(theme), f"{theme['key']} {name} {k}: a color outside the palette"
            for x, y in frame.lit:
                assert not in_time(x, y), f"{name} {k}: lights ({x}, {y}), a pixel of the time"
                assert x >= SIDE_X or x <= TIME_X1, f"{name} {k}: lights the gap at ({x}, {y})"
    for k, frame in enumerate(part["snooze"]):
        assert all(x >= SIDE_X and y < SNOOZE_ROWS for x, y in frame.lit), f"snooze {k}: outside rows 0..6 of the side column"
        assert frame.lit, f"snooze {k}: nothing is lit"
    # Every color is bright, or one of the two that are meant to be low.
    for color in anim_palette(theme) - {theme[role] for role in LOW_ROLES}:
        assert max(color[:3]) >= 0xD0, hex_of(color)
    # A ring always shows the bell and the line: there is no dark frame.
    for name in ("ring", "ring_loud"):
        for k, frame in enumerate(part[name]):
            assert sum(1 for x, _ in frame.lit if x >= SIDE_X) >= 60 and sum(1 for x, y in frame.lit if y == CURSOR_Y) == TIME_X1 + 1, f"{name} {k}"
    # The loops close: the frame after the last is the first.
    assert part["ring"][-1] == part["ring"][RING_SWING] and part["ring_loud"][-1] != part["ring_loud"][0]
    # Every theme moves alike: what is lit never depends on the theme, only its color.
    if theme is not CLASSIC:
        for (name, frames, _, _), (_, classic_frames, _, _) in zip(named, sections(CLASSIC)):
            assert [set(f.lit) for f in frames] == [set(f.lit) for f in classic_frames], f"{theme['key']} {name}: its frames differ in shape"
    # The bar of a hold is full at its end, and the sun's section starts with the same full bar.
    full = {(x, CURSOR_Y) for x in range(TIME_X1 + 1)}
    bar = lambda frame: {(x, y) for x, y in frame.lit if y == CURSOR_Y and x <= TIME_X1}
    assert bar(part["hold"][-1]) == full == bar(part["done"][0])
    assert not any(y == CURSOR_Y and x <= TIME_X1 for x, y in part["done"][-1].lit), "the bar is still there when the sun is up"
    assert part["done"][-1] == part["done"][-2], "the sun still moves on its last frame"
    # The bell never leaves the side column, whatever its swing.
    for tilt in (-2, -1, 0, 1, 2):
        canvas = Bitmap()
        put_bell(canvas, tilt, "soft", theme)
        assert len(canvas.lit) == len(cells(BELL)) and all(SIDE_X + 2 <= x <= W - 3 for x, _ in canvas.lit), tilt


# ----------------------------------------------------------------------------------------------------- output


def firmware_encoder():
    """The firmware's .anim encoder, imported from its scripts folder."""
    scripts = FIRMWARE / "scripts"
    if str(scripts) not in sys.path:
        sys.path.insert(0, str(scripts))
    try:
        from seq2anim import BSBAnimConverter
    except ImportError as problem:
        raise SystemExit(f"Cannot import seq2anim from the firmware's scripts folder: {problem}. Point FIRMWARE at a busybar-firmware checkout.")
    return BSBAnimConverter()


def encode_anim(frames, named, target):
    """Writes bitmaps and their (name, first, last) sections as one .anim file; returns its size in bytes."""
    encoder = firmware_encoder()
    meta = {"fps": FPS, "color_mode": "argb8888", "sections": [{"name": n, "start": a, "end": b} for n, a, b in named]}
    target.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="alarm-frames-") as scratch:
        folder = Path(scratch)
        (folder / "meta.json").write_text(json.dumps(meta))
        for index, frame in enumerate(frames):
            frame.picture().save(folder / f"frame_{index}.png")
        encoder.convert_dir(folder, target)
    return target.stat().st_size


def write_anim(named, theme=CLASSIC):
    """Packs the sections into the theme's .anim file and reads it back: its header, its sections and how many
    bytes each takes."""
    frames, index = [], []
    for name, part, _, _ in named:
        index.append((name, len(frames), len(frames) + len(part) - 1))
        frames += part
    anim = APP / "src" / theme["anim"]
    size = encode_anim(frames, index, anim)

    data = anim.read_bytes()
    head = "<8s BBBB HHBB II II"
    sig, _flags, width, height, mode, _mm, _mp, fps, _pad, _sections_len, _frames_len, section_count, frame_count = struct.unpack_from(head, data)
    assert (sig, width, height, mode, fps, frame_count) == (b"bicycle1", W, H, 2, FPS, len(frames))
    found, offsets, at = [], [], struct.calcsize(head)
    for _ in range(section_count):
        start, end, offset = struct.unpack_from("<III", data, at)
        stop = data.index(b"\0", at + 12)
        found.append((data[at + 12 : stop].decode(), start, end))
        offsets.append(offset)
        at = stop + 1
    assert found == [("default", 0, len(frames) - 1)] + index, found
    ends = offsets[2:] + [len(data)]
    sizes = {name: end - start for (name, _, _), start, end in zip(index, offsets[1:], ends)}
    colors = set().union(*(frame.colors() for frame in frames))
    assert colors == anim_palette(theme), f"{theme['key']}: the palette table and the frames disagree"
    print(f"src/{theme['anim']}: {W}x{H}, {FPS} fps, {len(frames)} frames, {len(index)} sections, {len(colors)} colors, {size} bytes")
    return anim, index, sizes


def gray_picture(bitmap, zoom, shade):
    """A sprite for the back display: enlarged, each of its colors turned into one of the 16 grays."""
    im = Image.new("LA", (bitmap.width * zoom, bitmap.height * zoom), (0, 0))
    for (x, y), color in bitmap.lit.items():
        for dy in range(zoom):
            for dx in range(zoom):
                im.putpixel((x * zoom + dx, y * zoom + dy), (shade[color], 255))
    return im


def back_pictures():
    bell = Bitmap(11, 11)
    for x, y, mark in cells(BELL):
        bell.plot(x, y, bell_tones("soft", CLASSIC)[mark])
    zs = Bitmap(18, 7)
    for index, (shape, (x0, y0)) in enumerate(ZS):
        for x, y, _ in cells(shape):
            zs.plot(x0 - 49 + x, y0 + y, BLUE if index == 0 else LOW_BLUE)
    sun = Bitmap(13, 13)
    for x, y, mark in cells(SUN):
        sun.plot(3 + x, 3 + y, {"o": GOLD, "l": PALE}[mark])
    for dx, dy in RAYS_NEAR + RAYS_FAR:
        sun.plot(6 + dx, 6 + dy, YELLOW)
    return {
        "back_bell.png": gray_picture(bell, 3, {AMBER: 204, YELLOW: 255}),
        "back_zz.png": gray_picture(zs, 2, {BLUE: 255, LOW_BLUE: 170}),
        "back_sun.png": gray_picture(sun, 3, {GOLD: 221, PALE: 255, YELLOW: 170}),
    }


def icon_front():
    return sprite(ICON_FRONT, {"o": AMBER, "l": PALE, "c": YELLOW}, 8, 8)


def icon_back():
    """The bell in white, for the back display's list of apps: 11x11, every lit pixel fully white."""
    im = Image.new("LA", (11, 11), (255, 0))
    for x, y, _ in cells(BELL):
        im.putpixel((x, y), (255, 255))
    return im


# ------------------------------------------------------------------------------- the firmware's fonts, for mock-ups

# Advance widths of ASCII 32..90 in the fonts the screens use (base 36), from busy-lib's font maps. Checked
# against node_modules when it is there. A glyph's last column is empty, so a text lights `width - 1` columns.
ADVANCE = {
    "small": "22464552334423234344444444234444555555555245465555554546444",
    "normal": "53466872334634456666666666234646866666666456586666666668666",
    "bold": "54489982444734467777777777235757A777766775676A877777778B777",
}
CAP_H = {"small": 5, "normal": 7, "bold": 7}
CAP_TOP = 2  # a text at y has its capitals from row y + 2 on, in all three fonts
LINE_H = {"small": 9, "normal": 11, "bold": 11}
FONT_FILE = {"small": "busy_regular_5px", "normal": "busy_regular_7px", "bold": "busy_bold_7px"}


def advance(font, letter):
    assert 32 <= ord(letter) <= 90, f"{letter!r}: the screens use capitals, digits and signs only"
    return int(ADVANCE[font][ord(letter) - 32], 36)


def text_width(font, text):
    """The columns a text lights."""
    return sum(advance(font, letter) for letter in text) - 1


def check_metrics():
    """Compares ADVANCE with busy-lib's font maps, when the app's node_modules is there."""
    maps = APP / "node_modules/@busy-app/busy-lib/dist/Utils/font/maps"
    if not maps.is_dir():
        print("font widths: node_modules is missing, the built-in table is not checked")
        return
    for font, row in ADVANCE.items():
        source = (maps / f"{font}.json.js").read_text()
        raw = json.JSONDecoder().raw_decode(source[source.index("{") :])[0][font]
        runs, at, table = raw["runs"], raw["firstCode"], {}
        for i in range(0, len(runs), 5):
            first = at + runs[i]
            at = first + runs[i + 1]
            for code in range(first, at + 1):
                table[code] = runs[i + 2 : i + 5]
        for code in range(32, 91):
            width, top, height = table.get(code, raw["fallback"])
            assert width == int(row[code - 32], 36), f"{font} {chr(code)!r}: busy-lib says {width} px wide"
            if chr(code).isalnum():
                assert (top, height) == (CAP_TOP, CAP_H[font]), f"{font} {chr(code)!r}: rows {top}..{top + height - 1}"
        assert raw["lineHeight"] == LINE_H[font]


# 5x7 letters for the captions of the sheets, and stand-ins for `normal` and `bold` without the real fonts.
CAPTION = {
    "0": ".###. #...# #..## #.#.# ##..# #...# .###.", "1": "..#.. .##.. ..#.. ..#.. ..#.. ..#.. .###.",
    "2": ".###. #...# ....# ...#. ..#.. .#... #####", "3": "####. ....# ....# .###. ....# ....# ####.",
    "4": "...#. ..##. .#.#. #..#. ##### ...#. ...#.", "5": "##### #.... ####. ....# ....# #...# .###.",
    "6": ".###. #.... #.... ####. #...# #...# .###.", "7": "##### ....# ...#. ..#.. ..#.. ..#.. ..#..",
    "8": ".###. #...# #...# .###. #...# #...# .###.", "9": ".###. #...# #...# .#### ....# ....# .###.",
    "A": ".###. #...# #...# ##### #...# #...# #...#", "B": "####. #...# #...# ####. #...# #...# ####.",
    "C": ".###. #...# #.... #.... #.... #...# .###.", "D": "####. #...# #...# #...# #...# #...# ####.",
    "E": "##### #.... #.... ####. #.... #.... #####", "F": "##### #.... #.... ####. #.... #.... #....",
    "G": ".###. #...# #.... #.### #...# #...# .###.", "H": "#...# #...# #...# ##### #...# #...# #...#",
    "I": ".###. ..#.. ..#.. ..#.. ..#.. ..#.. .###.", "J": "..### ...#. ...#. ...#. ...#. #..#. .##..",
    "K": "#...# #..#. #.#.. ##... #.#.. #..#. #...#", "L": "#.... #.... #.... #.... #.... #.... #####",
    "M": "#...# ##.## #.#.# #.#.# #...# #...# #...#", "N": "#...# ##..# #.#.# #.#.# #..## #...# #...#",
    "O": ".###. #...# #...# #...# #...# #...# .###.", "P": "####. #...# #...# ####. #.... #.... #....",
    "Q": ".###. #...# #...# #...# #.#.# #..#. .##.#", "R": "####. #...# #...# ####. #.#.. #..#. #...#",
    "S": ".#### #.... #.... .###. ....# ....# ####.", "T": "##### ..#.. ..#.. ..#.. ..#.. ..#.. ..#..",
    "U": "#...# #...# #...# #...# #...# #...# .###.", "V": "#...# #...# #...# #...# #...# .#.#. ..#..",
    "W": "#...# #...# #...# #.#.# #.#.# ##.## #...#", "X": "#...# #...# .#.#. ..#.. .#.#. #...# #...#",
    "Y": "#...# #...# .#.#. ..#.. ..#.. ..#.. ..#..", "Z": "##### ....# ...#. ..#.. .#... #.... #####",
    " ": "..... ..... ..... ..... ..... ..... .....", "-": "..... ..... ..... .###. ..... ..... .....",
    ":": "..... ..#.. ..... ..... ..... ..#.. .....", ".": "..... ..... ..... ..... ..... ..... ..#..",
    "+": "..... ..#.. ..#.. ##### ..#.. ..#.. .....", "=": "..... ..... ##### ..... ##### ..... .....",
    "/": "....# ....# ...#. ..#.. .#... #.... #....", "!": "..#.. ..#.. ..#.. ..#.. ..#.. ..... ..#..",
    "_": "..... ..... ..... ..... ..... ..... #####", "%": "##..# ##.#. ...#. ..#.. .#... .#.## #..##",
    "?": ".###. #...# ....# ...#. ..#.. ..... ..#..", ",": "..... ..... ..... ..... ..... ..#.. .#...",
    "<": "...#. ..#.. .#... #.... .#... ..#.. ...#.", ">": ".#... ..#.. ...#. ....# ...#. ..#.. .#...",
    "(": "...#. ..#.. .#... .#... .#... ..#.. ...#.", ")": ".#... ..#.. ...#. ...#. ...#. ..#.. .#...",
    "'": "..#.. ..#.. ..... ..... ..... ..... .....", ";": "..... ..#.. ..... ..... ..... ..#.. .#...",
}  # fmt: skip

# 3x5 letters that stand in for `small` without the real fonts.
TINY = {
    "A": ".#. #.# ### #.# #.#", "B": "##. #.# ##. #.# ##.", "C": ".## #.. #.. #.. .##", "D": "##. #.# #.# #.# ##.",
    "E": "### #.. ##. #.. ###", "F": "### #.. ##. #.. #..", "G": ".## #.. #.# #.# .##", "H": "#.# #.# ### #.# #.#",
    "I": "### .#. .#. .#. ###", "J": "..# ..# ..# #.# .#.", "K": "#.# #.# ##. #.# #.#", "L": "#.. #.. #.. #.. ###",
    "M": "#.# ### ### #.# #.#", "N": "##. #.# #.# #.# #.#", "O": ".#. #.# #.# #.# .#.", "P": "##. #.# ##. #.. #..",
    "Q": ".#. #.# #.# ### .##", "R": "##. #.# ##. #.# #.#", "S": ".## #.. .#. ..# ##.", "T": "### .#. .#. .#. .#.",
    "U": "#.# #.# #.# #.# ###", "V": "#.# #.# #.# #.# .#.", "W": "#.# #.# ### ### #.#", "X": "#.# #.# .#. #.# #.#",
    "Y": "#.# #.# .#. .#. .#.", "Z": "### ..# .#. #.. ###", "0": "### #.# #.# #.# ###", "1": ".#. ##. .#. .#. ###",
    "2": "##. ..# .#. #.. ###", "3": "##. ..# .#. ..# ##.", "4": "#.# #.# ### ..# ..#", "5": "### #.. ##. ..# ##.",
    "6": ".## #.. ### #.# ###", "7": "### ..# .#. .#. .#.", "8": "### #.# ### #.# ###", "9": "### #.# ### ..# ##.",
    "+": "... .#. ### .#. ...", "-": "... ... ### ... ...", ".": "... ... ... ... .#.", ":": "... .#. ... .#. ...",
    "/": "..# ..# .#. #.. #..", "=": "... ### ... ### ...", " ": "... ... ... ... ...", "!": ".#. .#. .#. ... .#.",
    "%": "#.# ..# .#. #.. #.#", "?": "##. ..# .#. ... .#.", ",": "... ... ... .#. #..",
    "'": ".#. .#. ... ... ...",
}  # fmt: skip


def stand_in(font):
    """Glyphs of the same advance as the real ones, from the letters above: {letter: {(dx, dy)}}."""
    glyphs = {}
    for code in range(32, 91):
        letter = chr(code)
        source = TINY if font == "small" else CAPTION
        rows = source.get(letter, source["?"]).split()
        lit = {(x, CAP_TOP + y) for y, row in enumerate(rows) for x, mark in enumerate(row) if mark == "#"}
        if font == "bold":
            lit |= {(x + 1, y) for x, y in lit}
        room = advance(font, letter) - 1
        glyphs[letter] = {(x, y) for x, y in lit if x < max(room, 1)}
    return glyphs


def font_folder():
    """Where the emulator keeps the firmware's fonts as TTF files, or None."""
    if os.environ.get("BUSY_FONTS"):
        return Path(os.environ["BUSY_FONTS"])
    builds = Path.home() / "Applications" / "BUSY Bar Emulator.app" / "Contents" / "Resources" / "emulator" / "packages" / "engine" / "build"
    found = sorted(builds.glob("*/web/_nuxt")) if builds.is_dir() else []
    return found[-1] if found else None


def real_font(font):
    """The firmware's glyphs, read from the emulator's TTF: {letter: {(dx, dy)}}, or None when the file is not
    there or does not agree with the widths above."""
    folder = font_folder()
    files = sorted(folder.glob(FONT_FILE[font] + "*.ttf")) if folder else []
    if not files:
        return None

    def lit_of(face, text):
        im = Image.new("L", (48, 40), 0)
        pen = ImageDraw.Draw(im)
        pen.fontmode = "1"
        pen.text((8, 12), text, fill=255, font=face)
        return {(x, y) for y in range(im.height) for x in range(im.width) if im.getpixel((x, y))}

    for size in range(5, 25):
        face = ImageFont.truetype(str(files[0]), size)
        cap = lit_of(face, "H")
        if not cap or max(y for _, y in cap) - min(y for _, y in cap) + 1 != CAP_H[font]:
            continue
        if any(round(face.getlength(chr(code))) != advance(font, chr(code)) for code in range(32, 91)):
            continue
        top = min(y for _, y in cap)
        glyphs = {chr(code): {(x - 8, y - top + CAP_TOP) for x, y in lit_of(face, chr(code))} for code in range(32, 91)}
        if all(-1 <= x < advance(font, letter) for letter, lit in glyphs.items() for x, _ in lit):
            return glyphs
    return None


GLYPHS, REAL_FONTS = {}, []
for _font in ADVANCE:
    _real = real_font(_font)
    GLYPHS[_font] = _real or stand_in(_font)
    if _real:
        REAL_FONTS.append(_font)


def text_pixels(font, text, x, y, align="top_left"):
    """The pixels a text element lights. `top_right` puts the end of the last glyph's advance at x, as the
    firmware does: the letters end at x - 2."""
    assert align in ("top_left", "top_right")
    if align == "top_right":
        x -= text_width(font, text) + 1
    lit = set()
    for letter in text:
        lit |= {(x + dx, y + dy) for dx, dy in GLYPHS[font][letter]}
        x += advance(font, letter)
    return lit


# -------------------------------------------------------------------------------------------------- the rules

ALARMS = 3
DAYS = [
    {"key": "daily", "value": "DAILY", "card": "DAILY", "rings": "every day", "weekdays": [0, 1, 2, 3, 4, 5, 6]},
    {"key": "weekdays", "value": "MON-FRI", "card": "MO-FR", "rings": "Monday to Friday", "weekdays": [1, 2, 3, 4, 5]},
    {"key": "weekend", "value": "SAT-SUN", "card": "SA-SU", "rings": "Saturday and Sunday", "weekdays": [0, 6]},
    {"key": "once", "value": "ONCE", "card": "ONCE", "rings": "the next time that time comes, then the alarm switches itself off", "weekdays": [0, 1, 2, 3, 4, 5, 6]},
]
FIELDS = ("hour", "min", "days", "sound")
FIELD_NAME = {"hour": "HOUR", "min": "MINUTE", "days": "DAYS", "sound": "SOUND"}
DEFAULT_ALARMS = [[7, 0, 0, 0, 0], [9, 0, 2, 1, 0], [13, 0, 3, 2, 0]]  # hour, minute, days, sound, on

# The ring: (from this second, the file, a phrase every so many ms, the section).
STAGES = [
    {"from_s": 0, "level": "soft", "every_ms": 4000, "section": "ring"},
    {"from_s": 20, "level": "soft", "every_ms": 2000, "section": "ring"},
    {"from_s": 40, "level": "loud", "every_ms": 2000, "section": "ring_loud"},
    {"from_s": 80, "level": "loud", "every_ms": 1000, "section": "ring_loud"},
]
RING_S = 180  # an alarm nobody answers rings this long, then snoozes itself
RING_ROUNDS = 3  # and after this many unanswered rings it gives up
SNOOZE_STEPS = [1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 15, 20, 25, 30, 35, 40, 45, 50, 55, 60]
SNOOZE_MAX_S = 3599  # a snooze never shows an hour: 60 minutes is one second short
SNOOZE_OPTIONS = [3, 5, 9, 10, 15]
SNOOZE_DEFAULT = 5
NIGHT_OPTIONS = [
    {"value": "22-7", "label": "22:00 to 07:00", "from": 22, "to": 7},
    {"value": "20-8", "label": "20:00 to 08:00", "from": 20, "to": 8},
    {"value": "always", "label": "Always", "from": 0, "to": 24},
    {"value": "never", "label": "Never", "from": 0, "to": 0},
]
TIMING = {
    "tick_ms": 1000,  # the alarms are checked this often; nothing is drawn unless the minute changed
    "late_ms": 300000,  # an alarm found due later than this (the clock jumped) is skipped, not rung
    "card_idle_ms": 10000,  # an alarm's card goes back to the clock after this long without a key
    "edit_idle_ms": 20000,  # an edit is saved and closed after this long without a key (the alarm is not switched on)
    "awake_ms": 10000,  # at night the clock is in its day colors this long after a key
    "leave_ms": 4000,  # the question before closing stays this long
    "done_ms": 3000,  # the sun stays this long, then the clock is back
    "armed_ms": 3000,  # an alarm just switched on shows the time until it rings this long
    "snooze_view_ms": 3000,  # the snooze's minutes stay this long after the snooze began or the wheel turned
    "save_after_ms": 1000,  # a snooze changed by the wheel is saved this long after the last step
    "preview_after_ms": 350,  # a sound chosen by the wheel is played this long after the last step
    "wheel_burst_ms": 600,  # wheel steps this soon after the snooze's draw resolved belong to the step that snoozed
    "wheel_after_ok_ms": 200,  # a wheel step this soon after an OK press is the click's own wobble
    "start_guard_ms": 500,  # a Start press this soon after the one that closed an edit is the same press
    "press_timeout_ms": 1500,  # a press on a ringing alarm with no short, long or release after it: snooze
    "stop_repeats": 4,  # a hold switches the alarm off on this `repeat` after `long`: about 0.9 s
    "led_every_ms": 6000,  # while ringing, the LED is asked to blink again this often
    "audio_guard_ms": 60,  # AudioStop only while now < the play's start + the file's length - this
}


def hhmm(hour, minute, clock24=True):
    """A time as the side column and the back display write it."""
    if clock24:
        return f"{hour:02d}:{minute:02d}"
    return f"{hour % 12 or 12}:{minute:02d}{'P' if hour >= 12 else 'A'}"


# ---------------------------------------------------------------------------------------------- the elements
#
# The functions below build the element lists the code is to send, one per screen. The mock-ups are drawn from
# them, and so are the checks: nothing overlaps, everything fits.


def image(ident, path, x, y, theme=CLASSIC, **more):
    """A picture, by the name it has in the default theme: a themed one is drawn from the theme's own file."""
    return {"id": ident, "type": "image", "path": f"images/{picture_name(path, theme)}", "x": x, "y": y, "align": "top_left", **more}


def text(ident, value, font, color, x, y, align="top_left", **more):
    return {"id": ident, "type": "text", "text": value, "font": font, "color": rgba_hex(color) if isinstance(color, tuple) else color, "x": x, "y": y, "align": align, **more}


def rect(ident, x, y, width, height, color):
    return {"id": ident, "type": "rectangle", "x": x, "y": y, "width": width, "height": height, "fill": "solid", "fill_colors": [rgba_hex(color)], "border_width": 0, "align": "top_left"}


def animation(section, loop, theme=CLASSIC):
    return {"id": f"an_{section}", "type": "animation", "path": theme["anim"], "section": section, "loop": loop, "x": 0, "y": 0, "align": "top_left"}


def countdown(ident, x, y, color, left_s, **more):
    """`left_s` is only for the mock-up: the code sends `timestamp`, the second the snooze ends."""
    return {"id": ident, "type": "countdown", "timestamp": "<unix seconds>", "direction": "time_left", "show_hours": "when_non_zero", "color": rgba_hex(color) if isinstance(color, tuple) else color, "x": x, "y": y, "align": "top_left", "_left_s": left_s, **more}


def time_digits(hour, minute, hour_set, min_set, colon_set, clock24=True, theme=CLASSIC):
    """The time in the clock's own digits: d0..d3 and the colon. On a 12-hour clock an hour under ten has no d0."""
    shown = hour if clock24 else hour % 12 or 12
    out = []
    if clock24 or shown >= 10:
        out.append(image("d0", f"d{hour_set}{shown // 10}.png", CELL_X[0], DIGIT_Y, theme))
    out.append(image("d1", f"d{hour_set}{shown % 10}.png", CELL_X[1], DIGIT_Y, theme))
    out.append(image("col", f"c{colon_set}.png", COLON_X, DIGIT_Y, theme))
    out.append(image("d2", f"d{min_set}{minute // 10}.png", CELL_X[2], DIGIT_Y, theme))
    out.append(image("d3", f"d{min_set}{minute % 10}.png", CELL_X[3], DIGIT_Y, theme))
    return out


def am_pm(hour, color, clock24):
    return [] if clock24 else [text("ap", "PM" if hour >= 12 else "AM", "small", color, AMPM_X, LINE1_Y, "top_right")]


def front_clock(now, nxt, night=False, clock24=True, theme=CLASSIC):
    """The clock. `nxt` is the (hour, minute) of the next alarm to ring, or None when no alarm is on."""
    kind = "n" if night else "w"
    out = time_digits(now[0], now[1], kind, kind, kind, clock24, theme)
    if night:
        if nxt:
            out.append(image("bell", "bell_n.png", *NIGHT_BELL_XY, theme))
            out.append(text("nx", hhmm(*nxt, clock24), "small", theme["night"], SIDE_X, LINE2_Y))
        return out + am_pm(now[0], theme["night"], clock24)
    out.append(image("bell", "bell_on.png" if nxt else "bell_off.png", *BELL_XY, theme))
    out.append(text("nx", hhmm(*nxt, clock24), "small", theme["accent"], SIDE_X, LINE2_Y) if nxt else text("nx", "OFF", "small", theme["dim"], SIDE_X, LINE2_Y))
    return out + am_pm(now[0], theme["dim"], clock24)


def until(minutes):
    """The time until an alarm rings, as the front display says it when the alarm was just switched on:
    45 MIN, 5H 32M, 3 HOURS (1 HOUR), 1D 14H, 2 DAYS (1 DAY). Never less than a minute."""
    minutes = max(1, minutes)
    if minutes < 60:
        return f"{minutes} MIN"
    if minutes < 1440:
        return f"{minutes // 60}H {minutes % 60}M" if minutes % 60 else f"{minutes // 60} HOUR{'S' if minutes > 60 else ''}"
    days, hours = minutes // 1440, minutes % 1440 // 60
    return f"{days}D {hours}H" if hours else f"{days} DAY{'S' if days > 1 else ''}"


def until_words(minutes):
    """The same on the back display, in words."""
    if minutes >= 24 * 60:
        return f"IN {minutes // 1440} D {minutes // 60 % 24} H"
    return f"IN {minutes // 60} H {minutes % 60} MIN" if minutes >= 60 else f"IN {minutes} MIN"


def side_of_card(index, alarm, clock24, on=None, theme=CLASSIC):
    hour, _minute, days, _sound, is_on = alarm
    on = is_on if on is None else on
    tone = theme["accent"] if on else theme["dim"]
    line = text("nx", DAYS[days]["card"], "small", tone, SIDE_X, LINE2_Y)
    return [image("bell", "bell_on.png" if on else "bell_off.png", *BELL_XY, theme), text("ix", str(index + 1), "small", tone, INDEX_X, LINE1_Y), line] + am_pm(hour, tone, clock24)


def front_card(index, alarm, clock24=True, theme=CLASSIC):
    """An alarm's card: its time, in the alarm's color when it is on and dim when it is off."""
    kind = "a" if alarm[4] else "d"
    return time_digits(alarm[0], alarm[1], kind, kind, kind, clock24, theme) + side_of_card(index, alarm, clock24, theme=theme)


ARMED_CAPTION = "RINGS IN"
ARMED_CAPTION_Y = -1  # rows 1..5: level with the alarm's number


def front_armed(index, minutes, theme=CLASSIC):
    """An alarm was just switched on: for `armed_ms` the card gives way to the time until it rings, in words.
    The place of everything is that of the days and the sound while they are set, but for the caption's row."""
    return [
        text("cap", ARMED_CAPTION, "small", theme["dim"], 0, ARMED_CAPTION_Y),
        text("val", until(minutes), "bold", theme["accent"], 0, VALUE_Y),
        image("bell", "bell_on.png", W - 12, 0, theme),
        text("ix", str(index + 1), "small", theme["accent"], W - 3, LINE1_Y),
    ]


def front_edit(index, alarm, field, sound_labels, clock24=True, theme=CLASSIC):
    """Setting an alarm. Hour and minute are set on the card itself; days and sound each get the display."""
    if field in ("hour", "min"):
        x, width = FIELD[field]
        out = time_digits(alarm[0], alarm[1], "a" if field == "hour" else "d", "a" if field == "min" else "d", "a", clock24, theme)
        return out + [rect("cur", x, CURSOR_Y, width, 1, theme["cursor"])] + side_of_card(index, alarm, clock24, on=True, theme=theme)
    value = DAYS[alarm[2]]["value"] if field == "days" else sound_labels[alarm[3]]
    return [
        text("cap", FIELD_NAME[field], "small", theme["dim"], 0, CAPTION_Y),
        text("val", value, "bold", theme["accent"], 0, VALUE_Y),
        rect("cur", 0, CURSOR_Y, text_width("bold", value), 1, theme["cursor"]),
        image("bell", "bell_on.png", W - 12, 0, theme),
        text("ix", str(index + 1), "small", theme["accent"], W - 3, LINE1_Y),
    ]


def front_ring(now, loud=False, clock24=True, theme=CLASSIC):
    return time_digits(now[0], now[1], "w", "w", "w", clock24, theme) + [animation("ring_loud" if loud else "ring", True, theme)]


def front_snooze(now, left_s, minutes=None, night=False, clock24=True, theme=CLASSIC):
    """Snoozing. With `minutes` it is the view of the first seconds and of a turning wheel: the snooze's length."""
    side = [animation("snooze", True, theme), countdown("cd", SIDE_X, LINE2_Y, theme["snooze"], left_s)]
    if minutes is None:
        kind = "n" if night else "w"
        return time_digits(now[0], now[1], kind, kind, kind, clock24, theme) + side
    out = [image("d1", f"ds{minutes % 10}.png", CELL_X[1], DIGIT_Y, theme), text("min", "MIN", "bold", theme["snooze"], MIN_X, VALUE_Y)]
    if minutes >= 10:
        out.insert(0, image("d0", f"ds{minutes // 10}.png", CELL_X[0], DIGIT_Y, theme))
    return out + side


def front_hold(now, clock24=True, theme=CLASSIC):
    return time_digits(now[0], now[1], "w", "w", "w", clock24, theme) + [animation("hold", False, theme)]


def front_done(now, clock24=True, theme=CLASSIC):
    return time_digits(now[0], now[1], "w", "w", "w", clock24, theme) + [animation("done", False, theme)]


GREETINGS = [{"from": 4, "words": "GOOD MORNING"}, {"from": 12, "words": "GOOD AFTERNOON"}, {"from": 18, "words": "GOOD EVENING"}]  # before 4: the evening's
LEAVE_LINES = ("CLOSE?", "ALARMS WON'T RING")
LEAVE_FONTS = ("bold", "small")


def front_leave(theme=CLASSIC):
    """Back was pressed while an alarm is on."""
    return [
        text("cap", LEAVE_LINES[0], "bold", theme["accent"], 0, -2),
        text("val", LEAVE_LINES[1], "small", theme["time"], 0, LINE2_Y),
        image("bell", "bell_off.png", W - 7, 0, theme),
    ]


# The back display. Lines of `small` are 10 px apart; nothing goes right of x 136.
B_PIC = (0, 0)
B_TEXT_X = 40  # beside a picture
B_RIGHT = BACK_FREE  # `align: top_right` at this x ends the letters at x 135
B_LEGEND_Y = (48, 59, 70)
B_ROW_Y = (14, 25, 36)  # the three alarms of the clock's list
B_COL_X = (0, 12, 56)  # their number, their time, their days


def back_text(ident, value, font, tone, x, y, align="top_left"):
    return text(ident, value, font, BACK_COLOR[tone], x, y, align, display="back")


def legend(lines, tone="quiet"):
    return [back_text(f"b_k{n}", line, "small", tone, 0, y) for n, (line, y) in enumerate(zip(lines, B_LEGEND_Y)) if line]


def back_clock(date, alarms, next_line, clock24=True):
    out = [back_text("b_t", date, "bold", "bright", 0, 0)]
    for n, (hour, minute, days, _sound, on) in enumerate(alarms):
        tone = "bright" if on else "quiet"
        out += [
            back_text(f"b_n{n}", str(n + 1), "normal", tone, B_COL_X[0], B_ROW_Y[n]),
            back_text(f"b_h{n}", hhmm(hour, minute, clock24), "normal", tone, B_COL_X[1], B_ROW_Y[n]),
            back_text(f"b_d{n}", DAYS[days]["value"], "normal", tone, B_COL_X[2], B_ROW_Y[n]),
            back_text(f"b_s{n}", "ON" if on else "OFF", "normal", tone, B_RIGHT, B_ROW_Y[n], "top_right"),
        ]
    return out + [back_text("b_k0", next_line, "small", "plain", 0, B_LEGEND_Y[0])] + legend([None, "WHEEL = THE ALARMS", "LEAVE IT OPEN TO RING"])


def back_head(picture, title, right=None, line1=None, line2=None):
    out = [image("b_pic", picture, *B_PIC, display="back"), back_text("b_t", title, "bold", "bright", B_TEXT_X, 0)]
    if right:
        out.append(back_text("b_r", right, "bold", "bright", B_RIGHT, 0, "top_right"))
    if line1:
        out.append(back_text("b_l1", line1, "normal", "plain", B_TEXT_X, 12))
    if line2:
        out.append(back_text("b_l2", line2, "normal", "plain", B_TEXT_X, 23))
    return out


def back_card(index, alarm, sound_labels, clock24=True):
    hour, minute, days, sound, on = alarm
    head = back_head("back_bell.png", f"ALARM {index + 1}", "ON" if on else "OFF", f"{hhmm(hour, minute, clock24)}  {DAYS[days]['value']}", sound_labels[sound])
    return head + legend(["START = ON / OFF", "OK = SET THE TIME", "WHEEL = OTHER ALARMS"])


def back_edit(index, alarm, field, sound_labels, clock24=True):
    hour, minute, days, sound, _on = alarm
    after = FIELDS.index(field) + 1
    head = back_head("back_bell.png", f"ALARM {index + 1}", None, f"{hhmm(hour, minute, clock24)}  {DAYS[days]['value']}", sound_labels[sound])
    return head + legend([f"WHEEL = THE {FIELD_NAME[field]}", f"OK = NEXT: {FIELD_NAME[FIELDS[after]]}" if after < len(FIELDS) else "OK = DONE", "START = DONE"], "plain")


def back_ring(alarm_time, snooze_min, clock24=True):
    return back_head("back_bell.png", "WAKE UP", None, hhmm(*alarm_time, clock24)) + legend([None, f"ANY KEY = SNOOZE {snooze_min} MIN", "HOLD START OR OK = OFF"], "bright")


def back_snooze(left_s):
    head = back_head("back_zz.png", "SNOOZE") + [countdown("b_cd", B_TEXT_X, 12, BACK_COLOR["plain"], left_s, display="back")]
    return head + legend([None, "WHEEL = MORE OR LESS", "HOLD START OR OK = OFF"], "bright")


def back_done(greeting, next_line):
    return back_head("back_sun.png", greeting) + legend([None, next_line, None], "plain")


def back_leave():
    return [back_text("b_t", "CLOSE?", "bold", "bright", 0, 0)] + legend(["A CLOSED APP CANNOT RING", "BACK AGAIN = CLOSE", "ANY OTHER KEY = STAY"], "plain")


# ----------------------------------------------------------------------------------------- drawing the mock-ups


def element_pixels(element, pictures, frames, k):
    """{(x, y): color} of one element, as the bar would draw it."""
    kind, x, y = element["type"], element["x"], element["y"]
    if kind == "image":
        return {(x + dx, y + dy): color for (dx, dy), color in pictures[element["path"]].lit.items()}
    if kind == "rectangle":
        color = rgb(element["fill_colors"][0][:7])
        return {(x + dx, y + dy): color for dx in range(element["width"]) for dy in range(element["height"])}
    if kind == "animation":
        part = frames[element["path"]][element["section"]]
        return dict(part[k % len(part) if element["loop"] else min(k, len(part) - 1)].lit)
    if kind == "countdown":
        left = element["_left_s"]
        value = f"{left // 60:02d}:{left % 60:02d}" if left < 3600 else f"{left // 3600:02d}:{left // 60 % 60:02d}:{left % 60:02d}"
        return {at: rgb(element["color"][:7]) for at in text_pixels("small", value, x, y)}
    assert kind == "text"
    return {at: rgb(element["color"][:7]) for at in text_pixels(element["font"], element["text"], x, y, element["align"])}


def draw(elements, pictures, frames, k=0, back=False):
    """A screen from its elements. Nothing may light a pixel another element lights, leave the display, or (on
    the back) reach the firmware's status icons."""
    width, height = (BACK_W, BACK_H) if back else (W, H)
    canvas, owner = Bitmap(width, height), {}
    assert len({e["id"] for e in elements}) == len(elements), "two elements share an id"
    for element in elements:
        assert (element.get("display") == "back") == back, element["id"]
        for (x, y), color in element_pixels(element, pictures, frames, k).items():
            assert 0 <= x < (BACK_FREE if back else width) and 0 <= y < height, f"{element['id']}: ({x}, {y}) is off the display"
            assert (x, y) not in owner, f"{element['id']} and {owner[(x, y)]} both light ({x}, {y})"
            owner[(x, y)] = element["id"]
            canvas.plot(x, y, color)
    return canvas


GUTTER = 4
SHEET_GROUND = (40, 40, 60)
LABEL = (150, 156, 180)
MARK = (255, 226, 122)


def tile(bitmap, zoom=1, leds=False):
    """A bitmap as it looks on the unlit display, enlarged. With `leds` every pixel is a dot with a dark gap
    around it, as on the matrix."""
    lit = bitmap.picture()
    seen = Image.new("RGB", lit.size, (0, 0, 0))
    seen.paste(lit, mask=lit)
    if zoom == 1:
        return seen
    big = seen.resize((seen.width * zoom, seen.height * zoom), Image.NEAREST)
    if leds:
        pen = ImageDraw.Draw(big)
        for x in range(zoom - 1, big.width, zoom):
            pen.line([(x, 0), (x, big.height)], fill=(0, 0, 0))
        for y in range(zoom - 1, big.height, zoom):
            pen.line([(0, y), (big.width, y)], fill=(0, 0, 0))
    return big


def caption(board, words, x, y, color=LABEL):
    """A line of 5x7 text on a sheet."""
    for letter in words.upper():
        rows = CAPTION.get(letter, CAPTION["?"]).split()
        for dy, row in enumerate(rows):
            for dx, mark in enumerate(row):
                if mark == "#" and 0 <= x + dx < board.width and 0 <= y + dy < board.height:
                    board.putpixel((x + dx, y + dy), color)
        x += 6


def contact_sheet(frames, target, zoom=3, columns=5, marks=None):
    """A section as one picture: its frames in reading order, each with its number. `marks` names frames."""
    tiles = [tile(frame, zoom) for frame in frames]
    step_x, step_y = tiles[0].width + GUTTER, tiles[0].height + GUTTER + 8
    board = Image.new("RGB", (columns * step_x, -(-len(tiles) // columns) * step_y), SHEET_GROUND)
    for index, picture in enumerate(tiles):
        line, column = divmod(index, columns)
        note = (marks or {}).get(index)
        caption(board, f"{index} {note}" if note else str(index), column * step_x, line * step_y, MARK if note else LABEL)
        board.paste(picture, (column * step_x, line * step_y + 8))
    board.save(target)


def mock_sheet(screens, target, zoom, leds, columns=2):
    """Screens side by side: [(caption, note, bitmap)]. A caption that starts with '#' is a heading on a new line."""
    cell_w = max(b.width for _, _, b in screens if b) * zoom + 16
    cell_h = max(b.height for _, _, b in screens if b) * zoom + 30
    places, line, column, y = [], 0, 0, 6
    for title, note, bitmap in screens:
        if bitmap is None:
            if column:
                y += cell_h
            places.append((title, note, None, 6, y))
            y, column = y + 14, 0
            continue
        places.append((title, note, bitmap, 6 + column * cell_w, y))
        column += 1
        if column == columns:
            column, y = 0, y + cell_h
    if column:
        y += cell_h
    board = Image.new("RGB", (columns * cell_w + 6, y + 6), SHEET_GROUND)
    for title, note, bitmap, x, y in places:
        if bitmap is None:
            caption(board, title.lstrip("# "), x, y + 2, MARK)
            continue
        caption(board, title, x, y, (235, 235, 245))
        caption(board, note, x, y + 9)
        picture = tile(bitmap, zoom, leds)
        if bitmap.width == BACK_W:  # the firmware's status icons cover the right of the back display
            pen = ImageDraw.Draw(picture)
            pen.rectangle([BACK_FREE * zoom, 0, picture.width, picture.height], fill=(30, 30, 30))
        board.paste(picture, (x, y + 19))
    board.save(target)


EXAMPLE = {
    "alarms": [[7, 30, 1, 0, 1], [9, 0, 2, 1, 1], [13, 0, 3, 2, 0]],
    "date": "SAT 5 DEC",
    "night": (23, 48),
    "morning": (7, 30),
}


def mock_front(pictures, frames, sound_labels, target):
    a = EXAMPLE["alarms"]
    show = lambda elements, k=0: draw(elements, pictures, frames, k)
    screens = [
        ("# the clock", "", None),
        ("clock, by day", "next alarm 07:30", show(front_clock((21, 15), (7, 30)))),
        ("clock, no alarm on", "hollow bell, off", show(front_clock((21, 15), None))),
        ("clock, at night", "thin red digits", show(front_clock(EXAMPLE["night"], (7, 30), night=True))),
        ("clock, at night, no alarm", "the time only", show(front_clock(EXAMPLE["night"], None, night=True))),
        ("clock, 12-hour", "9:15 pm, next 7:30 am", show(front_clock((21, 15), (7, 30), clock24=False))),
        ("clock, 12-hour, night", "11:48 pm", show(front_clock(EXAMPLE["night"], (7, 30), night=True, clock24=False))),
        ("# an alarm's card (wheel) and setting it (ok)", "", None),
        ("alarm 1, on", "start = off, ok = set", show(front_card(0, a[0]))),
        ("alarm 3, off", "start = on", show(front_card(2, a[2]))),
        ("alarm 1, just switched on", "3 s, then its card again", show(front_armed(0, 615))),
        ("alarm 2, just switched on", "on a monday: in 4 days 11 h", show(front_armed(1, 4 * 1440 + 11 * 60 + 45))),
        ("set: hour", "wheel = hour, ok = next", show(front_edit(0, a[0], "hour", sound_labels))),
        ("set: minute", "wheel = 5 min steps", show(front_edit(0, a[0], "min", sound_labels))),
        ("set: days", "wheel = 4 choices", show(front_edit(0, a[0], "days", sound_labels))),
        ("set: sound", "wheel = 4 tones, played", show(front_edit(0, a[0], "sound", sound_labels))),
        ("alarm 2, 12-hour", "9:00 am, sat and sun", show(front_card(1, a[1], clock24=False))),
        ("set: hour, 12-hour", "1:00 pm", show(front_edit(2, a[2], "hour", sound_labels, clock24=False))),
        ("# ringing, snoozing, off", "", None),
        ("ring, stages 1-2", "section ring, frame 2", show(front_ring(EXAMPLE["morning"]), 2)),
        ("ring, stages 3-4", "section ring_loud, frame 4", show(front_ring(EXAMPLE["morning"], loud=True), 4)),
        ("snooze: its length", "3 s, and while the wheel turns", show(front_snooze((7, 31), 300, minutes=5), 60)),
        ("snooze: wheel to 15", "the countdown starts again", show(front_snooze((7, 31), 900, minutes=15), 60)),
        ("snooze: the clock", "after 3 s", show(front_snooze((7, 33), 172), 60)),
        ("snooze at night", "an early alarm", show(front_snooze((5, 33), 172, night=True), 30)),
        ("a button held", "section hold, frame 7", show(front_hold((7, 41)), 7)),
        ("alarm off", "section done, last frame", show(front_done((7, 41)), DONE_FRAMES - 1)),
        ("# closing", "", None),
        ("back, an alarm is on", "back again = close", show(front_leave())),
    ]
    mock_sheet(screens, target, 8, True)
    return {title: bitmap for title, _, bitmap in screens if bitmap}


def mock_back(pictures, frames, sound_labels, target):
    a = EXAMPLE["alarms"]
    gray = lambda elements: draw(elements, pictures, frames, back=True)
    screens = [
        ("clock", "the three alarms", gray(back_clock(EXAMPLE["date"], a, "NEXT: IN 10 H 15 MIN"))),
        ("clock, no alarm on", "", gray(back_clock(EXAMPLE["date"], [x[:4] + [0] for x in a], "NO ALARM IS ON"))),
        ("alarm 1", "its card", gray(back_card(0, a[0], sound_labels))),
        ("set: minute", "the keys of the edit", gray(back_edit(0, a[0], "min", sound_labels))),
        ("set: sound", "the last field", gray(back_edit(0, a[0], "sound", sound_labels))),
        ("ringing", "", gray(back_ring((7, 30), SNOOZE_DEFAULT))),
        ("snoozing", "the countdown counts itself", gray(back_snooze(172))),
        ("alarm off", "", gray(back_done(GREETINGS[0]["words"], "NEXT: SUN 09:00"))),
        ("back, an alarm is on", "", gray(back_leave())),
        ("clock, 12-hour", "", gray(back_clock(EXAMPLE["date"], a, "NEXT: IN 10 H 15 MIN", clock24=False))),
        ("clock, nobody answered", "until a key is pressed", gray(back_clock(EXAMPLE["date"], a, "RANG AT 07:30: NO ANSWER"))),
    ]
    mock_sheet(screens, target, 3, False)


THEME_SCREENS = [  # title, note, the elements in a theme, the frame, the roles whose colors it may show
    ("clock", "next alarm 07:30", lambda t, s: front_clock((21, 15), (7, 30), theme=t), 0, ("time", "accent", "shine")),
    ("alarm 1, on", "its card", lambda t, s: front_card(0, EXAMPLE["alarms"][0], theme=t), 0, ("accent", "shine")),
    ("alarm 1, just switched on", "3 s, then its card again", lambda t, s: front_armed(0, 615, theme=t), 0, ("accent", "shine", "dim")),
    ("set: hour", "the minutes wait, dim", lambda t, s: front_edit(0, EXAMPLE["alarms"][0], "hour", s, theme=t), 0, ("accent", "shine", "dim", "cursor")),
    ("ring, stages 1-2", "section ring, frame 2", lambda t, s: front_ring(EXAMPLE["morning"], theme=t), 2, ("time", "accent", "shine", "low")),
    ("ring, stages 3-4", "section ring_loud, frame 4", lambda t, s: front_ring(EXAMPLE["morning"], loud=True, theme=t), 4, ("time", "loud", "loud_shine", "hot", "shine", "accent", "low")),
    ("snooze: its length", "3 s, and while the wheel turns", lambda t, s: front_snooze((7, 31), 300, minutes=5, theme=t), 60, ("snooze", "snooze_low")),
    ("snooze: the clock", "after 3 s", lambda t, s: front_snooze((7, 33), 172, theme=t), 60, ("time", "snooze", "snooze_low")),
    ("alarm off", "section done, last frame", lambda t, s: front_done((7, 41), theme=t), DONE_FRAMES - 1, ("time", "sun", "sun_core", "ray")),
]
SAME_SCREENS = [  # what no theme changes
    ("clock, at night", "thin and red in every theme", lambda t, s: front_clock(EXAMPLE["night"], (7, 30), night=True, theme=t), 0, ("night",)),
    ("alarm 3, off", "the same gray in every theme", lambda t, s: front_card(2, EXAMPLE["alarms"][2], theme=t), 0, ("dim",)),
]


def themes_sheet(pictures, frames, sound_labels, target):
    """The same screens in every theme, drawn from the element lists, and the two no theme changes. Checks on the
    way that a screen shows nothing but the colors of its theme's roles."""
    screens, shown = [], {}
    for theme in THEMES:
        screens.append((f"# {theme['label']}: {theme['look']}", "", None))
        for title, note, elements, k, roles in THEME_SCREENS:
            bitmap = draw(elements(theme, sound_labels), pictures, frames, k)
            assert bitmap.colors() <= {theme[role] for role in roles}, f"{theme['key']}, {title}: a color of another role"
            shown[(theme["key"], title)] = bitmap
            screens.append((title, note, bitmap))
    screens.append(("# the same in every theme: the night's red and the gray of what is off", "", None))
    for title, note, elements, k, roles in SAME_SCREENS:
        drawn = [draw(elements(theme, sound_labels), pictures, frames, k) for theme in THEMES]
        assert all(bitmap == drawn[0] for bitmap in drawn) and drawn[0].colors() == {CLASSIC[role] for role in roles}, title
        screens.append((title, note, drawn[0]))
    # A theme changes colors and nothing else: every screen lights the same pixels in every theme.
    for title, *_ in THEME_SCREENS:
        assert len({frozenset(shown[(theme["key"], title)].lit) for theme in THEMES}) == 1, title
    # And no two themes can be taken for one another on the clock or on a card.
    for title in ("clock", "alarm 1, on"):
        assert len({frozenset(shown[(theme["key"], title)].lit.items()) for theme in THEMES}) == len(THEMES), title
    mock_sheet(screens, target, 6, True, columns=3)


def digits_sheet(target):
    """Every digit of every set as LEDs, and a time in each set at 1x and 2x."""
    zoom = 8
    board = Image.new("RGB", (10 * (DIGIT_W * zoom + 8) + 8, len(SETS) * (DIGIT_H * zoom + 20) + 60), SHEET_GROUND)
    strip = Bitmap(len(SETS) * 50, H)
    for line, kind in enumerate(SETS):
        y = line * (DIGIT_H * zoom + 20)
        caption(board, f"set {kind}: {SET_USE[kind]}", 8, y + 4)
        for digit in range(10):
            board.paste(tile(digit_bitmap(kind, digit), zoom, leds=True), (8 + digit * (DIGIT_W * zoom + 8), y + 14))
        for cell, digit in zip(CELL_X, (1, 0, 5, 8)):
            strip.stamp(digit_bitmap(kind, digit), line * 50 + cell, DIGIT_Y)
        if kind in COLON_SETS:
            strip.stamp(colon_bitmap(kind), line * 50 + COLON_X, DIGIT_Y)
    y = len(SETS) * (DIGIT_H * zoom + 20)
    board.paste(tile(strip), (8, y + 4))
    board.paste(tile(strip, 2), (8, y + 24))
    board.save(target)


# ---------------------------------------------------------------------------------------- the numbers for the code

THEME_SETTING = "theme"
SETTINGS = {
    "format_version": 1,
    "version": 2,  # 1 had no theme; a field the bar has not seen needs a new version (it then resets the values once)
    "fields": {
        "clock24": {"type": "boolean", "label": "24-hour clock", "default": True},
        "snooze": {"type": "enum", "label": "Snooze", "description": "How long a snooze lasts. While it runs, the wheel makes that one snooze longer or shorter.", "default": str(SNOOZE_DEFAULT), "options": [{"value": str(m), "label": f"{m} minutes"} for m in SNOOZE_OPTIONS]},
        "night": {"type": "enum", "label": "Dim the clock at night", "description": "At night the clock is thin and red. Any key lights it up for ten seconds.", "default": NIGHT_OPTIONS[0]["value"], "options": [{"value": o["value"], "label": o["label"]} for o in NIGHT_OPTIONS]},
        THEME_SETTING: {"type": "enum", "label": "Color theme", "description": "The colors of the clock by day. At night it is red in every theme.", "default": DEFAULT_THEME, "options": [{"value": t["key"], "label": t["label"]} for t in THEMES]},
        "min_step": {"type": "enum", "label": "Minutes are set in steps of", "default": "5", "options": [{"value": "5", "label": "5 minutes"}, {"value": "1", "label": "1 minute"}]},
    },
}
STORAGE_KEY = "alarm"
STORAGE_EXAMPLE = {"v": 1, "a": [[7, 30, 1, 0, 1], [9, 0, 2, 1, 1], [13, 0, 3, 2, 0]], "card": 0, "sn": 1796542500, "si": 0, "sr": 1}


def themes_data(anim_bytes):
    """The themes, for the code: what a theme is made of, and the files and colors of each."""
    names = list(front_pictures(CLASSIC))
    return {
        "default": DEFAULT_THEME,
        "setting": THEME_SETTING,
        "roles": ROLES,
        "same_in_every_theme": list(SHARED_ROLES),
        "older_names": {"white": "time", "amber": "accent", "blue": "snooze"},
        "picture_path": "images/<prefix><name>",
        "themed_pictures": [name for name in names if is_themed(name)],
        "shared_pictures": [name for name in names if not is_themed(name)],
        "list": [
            {
                "key": theme["key"],
                "label": theme["label"],
                "look": theme["look"],
                "prefix": theme["prefix"],
                "anim": theme["anim"],
                "anim_bytes": anim_bytes[theme["key"]],
                "colors": {role: rgba_hex(theme[role]) for role in CODE_ROLES},
                "led": theme["led"],
                "anim_colors": {role: rgba_hex(theme[role]) for role in ANIM_ROLES},
            }
            for theme in THEMES
        ],
    }


def clock_data(rows, sounds, picture_rows, anim_bytes):
    """Everything the code needs, as one JSON object. `anim`, `colors`, `led` and `front.sets` are the default
    theme's, as before there were themes; `themes` has every theme's."""
    return {
        "anim": ANIM,
        "fps": FPS,
        "frame_ms": FRAME_MS,
        "sections": rows,
        "element_ids": {"animation": "an_<section>", "digits": ["d0", "d1", "d2", "d3"], "colon": "col", "cursor": "cur", "bell": "bell", "index": "ix", "am_pm": "ap", "side_line": "nx", "caption": "cap", "value": "val", "minutes_word": "min", "countdown": "cd"},
        "front": {
            "digit": {"w": DIGIT_W, "h": DIGIT_H, "y": DIGIT_Y, "cell_x": list(CELL_X), "path": "images/d<set><digit>.png"},
            "colon": {"x": COLON_X, "y": DIGIT_Y, "path": "images/c<set>.png", "sets": list(COLON_SETS)},
            "sets": {kind: {"color": rgba_hex(color), "use": SET_USE[kind]} for kind, color in SETS.items()},
            "cursor": {"y": CURSOR_Y, "h": 1, "hour": list(FIELD["hour"]), "min": list(FIELD["min"]), "color": rgba_hex(CURSOR)},
            "side": {"x": SIDE_X, "w": SIDE_W, "line1_y": LINE1_Y, "line2_y": LINE2_Y, "bell": list(BELL_XY), "night_bell": list(NIGHT_BELL_XY), "index_x": INDEX_X, "am_pm_x": AMPM_X},
            "choice": {"caption_y": CAPTION_Y, "value_y": VALUE_Y, "bell": [W - 12, 0], "index_x": W - 3},
            "armed": {"caption": ARMED_CAPTION, "caption_y": ARMED_CAPTION_Y, "value_y": VALUE_Y, "bell": [W - 12, 0], "index_x": W - 3, "examples": {str(m): until(m) for m in (1, 45, 60, 180, 332, 1440, 2280, 2880)}},
            "snooze": {"min_x": MIN_X, "min_y": VALUE_Y, "countdown": [SIDE_X, LINE2_Y]},
            "leave": {"lines": list(LEAVE_LINES), "fonts": list(LEAVE_FONTS), "y": [-2, LINE2_Y], "bell": [W - 7, 0]},
        },
        "back": {"free_w": BACK_FREE, "picture": list(B_PIC), "text_x": B_TEXT_X, "right_x": B_RIGHT, "legend_y": list(B_LEGEND_Y), "row_y": list(B_ROW_Y), "col_x": list(B_COL_X), "colors": BACK_COLOR},
        "colors": {"white": rgba_hex(WHITE), "amber": rgba_hex(AMBER), "dim": rgba_hex(DIM), "night": rgba_hex(NIGHT), "blue": rgba_hex(BLUE), "cursor": rgba_hex(CURSOR)},
        "led": LED,
        "themes": themes_data(anim_bytes),
        "alarms": {"count": ALARMS, "fields": list(FIELDS), "defaults": DEFAULT_ALARMS, "days": DAYS},
        "greetings": GREETINGS,
        "ring": {"stages": STAGES, "ring_s": RING_S, "rounds": RING_ROUNDS},
        "snooze": {"steps_min": SNOOZE_STEPS, "default_min": SNOOZE_DEFAULT, "max_s": SNOOZE_MAX_S},
        "night": NIGHT_OPTIONS,
        "timing": TIMING,
        "tones": sounds["tones"],
        "sounds": {entry["name"]: {"file": entry["file"], "ms": entry["ms"]} for entry in sounds["sounds"]},
        "pictures": picture_rows,
        "storage": {"key": STORAGE_KEY, "example": STORAGE_EXAMPLE},
        "settings": SETTINGS,
    }


def spec_tables(rows, sounds, picture_rows, anim_bytes):
    """The tables of DESIGN.md sections 14 and 17, as Markdown."""
    out = [f"### Sections of `alarm.anim`\n\n72x16, 25 fps, {sum(r['frames'] for r in rows)} frames, {len(anim_palette(CLASSIC))} colors, {sum(r['bytes'] for r in rows)} bytes of frames. Every theme's file has the same sections and frames.\n"]
    out += ["| Section | Frames (first..last) | Count | Length | Kind | Bytes | What it shows |", "| --- | --- | --- | --- | --- | --- | --- |"]
    out += [f"| `{r['name']}` | {r['first']}..{r['last']} | {r['frames']} | {r['ms']} ms | {'loop' if r['loop'] else 'one-shot'} | {r['bytes']} | {r['shows']} |" for r in rows]
    out += ["", "### Palette of the animation\n", "| Role | Color in the default theme | Use |", "| --- | --- | --- |"]
    out += [f"| `{role}` | `{rgba_hex(CLASSIC[role])}` | {ROLES[role].removeprefix('animation: ').removeprefix('animation, ')} |" for role in ANIM_ROLES]
    out += ["", "### Digit sets\n", "| Set | Color | Files | Use |", "| --- | --- | --- | --- |"]
    out += [f"| `{kind}` | `{rgba_hex(color)}` | `d{kind}0.png` .. `d{kind}9.png`{f', `c{kind}.png`' if kind in COLON_SETS else ''} | {SET_USE[kind]} |" for kind, color in SETS.items()]
    out += ["", "### Pictures\n", "| File | Size | What |", "| --- | --- | --- |"]
    out += [f"| `{r['file']}` | {r['size']} | {r['what']} |" for r in picture_rows]
    out += ["", "### Sounds\n", f"{len(sounds['sounds'])} files, {sounds['total_bytes']} bytes.\n", "| File | Length | Peak | When | Character |", "| --- | --- | --- | --- | --- |"]
    out += [f"| `{e['name']}.snd` | {e['ms']} ms | {e['peak']} | {e['when']} | {e['character']} |" for e in sounds["sounds"]]
    out += ["", "### Ring stages\n", "| Stage | From | File | A phrase every | Section |", "| --- | --- | --- | --- | --- |"]
    out += [f"| {n + 1} | {s['from_s']} s | `<tone>_{s['level']}.snd` | {s['every_ms']} ms | `{s['section']}` |" for n, s in enumerate(STAGES)]
    out += ["", "### Times\n", "| Name in `clock.json` | Value |", "| --- | --- |"]
    out += [f"| `{name}` | {value} |" for name, value in TIMING.items()]
    out += ["", "### Widths of the texts\n", "| Text | Font | Columns it lights |", "| --- | --- | --- |"]
    samples = [(d["card"], "small") for d in DAYS] + [(d["value"], "bold") for d in DAYS] + [(t["label"], "bold") for t in sounds["tones"]]
    samples += [(ARMED_CAPTION, "small"), ("23H 59M", "bold"), ("23 HOURS", "bold"), ("6D 23H", "bold"), ("MIN", "bold"), ("12:30P", "small"), ("PM", "small"), (LEAVE_LINES[0], "bold"), (LEAVE_LINES[1], "small")]
    out += [f"| `{words}` | `{font}` | {text_width(font, words)} |" for words, font in samples]
    themed = [name for name in front_pictures(CLASSIC) if is_themed(name)]
    out += ["", "### Themes (section 17)\n", "| `theme` | Label in the settings | Prefix of its pictures | Its animation | Bytes | Look |", "| --- | --- | --- | --- | --- | --- |"]
    out += [f"| `{t['key']}` | {t['label']} | {'`' + t['prefix'] + '`' if t['prefix'] else 'none'} | `{t['anim']}` | {anim_bytes[t['key']]} | {t['look']} |" for t in THEMES]
    out += ["", "### Colors of the themes\n", "| Role | " + " | ".join(f"`{t['key']}`" for t in THEMES) + " |", "| --- |" + " --- |" * len(THEMES)]
    for role in ROLES:
        same = role in SHARED_ROLES
        out.append(f"| `{role}`{' (code)' if role in CODE_ROLES else ''} | " + " | ".join(f"`{hex_of(t[role])}`" for t in THEMES) + " |" if not same else f"| `{role}` (code) | `{hex_of(CLASSIC[role])}` in every theme |" + " |" * (len(THEMES) - 1))
    for name, words in (("ring", "LED, ringing"), ("snooze", "LED, snoozed"), ("done", "LED, alarm off"), ("armed", "LED, an alarm switched on")):
        out.append(f"| {words} | " + " | ".join(f"`{t['led'][name][:7]}`" for t in THEMES) + " |")
    out += ["", f"A theme has {len(themed)} pictures of its own and one animation; {len(front_pictures(CLASSIC)) - len(themed)} front pictures and the 3 of the back display are shared."]
    return "\n".join(out)


def main():
    SHEETS.mkdir(parents=True, exist_ok=True)
    written = []
    check_digits()
    check_metrics()

    sounds_file = HERE / "sounds.json"
    if not sounds_file.exists():
        raise SystemExit("tools/sounds.json is missing: run tools/make_sounds.py first.")
    sounds = json.loads(sounds_file.read_text())
    sound_labels = [tone["label"] for tone in sounds["tones"]]
    assert len(sound_labels) == 4 and len(DAYS) == 4 and len(DEFAULT_ALARMS) == ALARMS
    # A phrase is over before the next one starts, in every stage.
    assert all(tone[f"{stage['level']}_ms"] + 150 <= stage["every_ms"] for tone in sounds["tones"] for stage in STAGES)
    assert [s["from_s"] for s in STAGES] == sorted(s["from_s"] for s in STAGES) and STAGES[0]["from_s"] == 0 and STAGES[-1]["from_s"] < RING_S
    assert SNOOZE_STEPS == sorted(set(SNOOZE_STEPS)) and all(m in SNOOZE_STEPS for m in SNOOZE_OPTIONS) and SNOOZE_DEFAULT in SNOOZE_OPTIONS

    # The animation, once per theme: the same sections and frames, in the theme's colors.
    check_themes()
    frames, anim_bytes, named, rows = {}, {}, None, None
    for theme in THEMES:
        parts = sections(theme)
        check_sections(parts, theme)
        frames[theme["anim"]] = {name: part for name, part, _, _ in parts}
        anim, index, sizes = write_anim(parts, theme)
        written.append(anim)
        anim_bytes[theme["key"]] = anim.stat().st_size
        table = [{"name": name, "first": first, "last": last, "frames": last - first + 1, "ms": (last - first + 1) * FRAME_MS, "loop": loop, "bytes": sizes[name], "shows": shows} for (name, _, loop, shows), (_, first, last) in zip(parts, index)]
        if theme is CLASSIC:
            named, rows = parts, table
            assert hashlib.sha256(anim.read_bytes()).hexdigest() == CLASSIC_ANIM_SHA, "the default theme's animation is no longer the file it was"
        assert [(r["name"], r["first"], r["last"], r["loop"]) for r in table] == [(r["name"], r["first"], r["last"], r["loop"]) for r in rows], theme["key"]
    anims = APP / "src" / "animations"
    stale = sorted(p.name for p in anims.iterdir() if p.name not in {Path(t["anim"]).name for t in THEMES})
    assert not stale, f"src/animations holds files this script does not write: {stale}"
    for row in rows:
        print(f"  {row['name']:<10} frames {row['first']:>3}..{row['last']:<3} {row['frames']:>3} frames  {row['ms']:>4} ms  {'loop    ' if row['loop'] else 'one-shot'}  {row['bytes']:>5} bytes")
    marks = {"hold": {HOLD_FILL - 1: "full", HOLD_FILL: "gold"}, "done": {DONE_BAR: "bar runs", DONE_UP: "up", DONE_NEAR: "rays", DONE_FAR: "long rays"}, "ring": {RING_SWING: "rest"}, "ring_loud": {LOUD_SWING: "rest"}}
    for name, part, _, _ in named:
        contact_sheet(part, SHEETS / f"anim-{name}.png", marks=marks.get(name))

    # The pictures of the front display.
    images = APP / "src" / "images"
    images.mkdir(parents=True, exist_ok=True)
    classic = front_pictures(CLASSIC)
    front = {}
    for theme in THEMES:
        for name, bitmap in front_pictures(theme).items():
            file = picture_name(name, theme)
            # A theme changes the color of a picture, never its shape.
            assert bitmap.lit and set(bitmap.lit) == set(classic[name].lit), f"{file}: its shape differs from the default theme's"
            if is_themed(name):
                assert file not in front and bitmap.colors() <= {theme[role] for role in ("time", "accent", "snooze", "shine")}, file
                front[file] = bitmap
            else:
                assert file == name and bitmap == classic[name] and bitmap.colors() <= {DIM, NIGHT}, f"{name} is the same in every theme"
                front[name] = bitmap
    themed = [name for name in classic if is_themed(name)]
    assert len(front) == len(classic) + (len(THEMES) - 1) * len(themed) and all(len(f"images/{name}") <= 24 for name in front)
    for name, bitmap in front.items():
        bitmap.picture().save(images / name, optimize=True)
    # The default theme's pictures are, pixel for pixel, the ones the clock had before there were themes.
    digest = hashlib.sha256()
    for name in sorted(classic):
        with Image.open(images / name) as im:
            im = im.convert("RGBA")
            digest.update(name.encode() + bytes(im.size) + im.tobytes())
    assert digest.hexdigest() == CLASSIC_PICTURES_SHA, "the default theme's pictures are no longer the ones they were"
    # The pictures of the back display: the 16 grays, fully opaque or fully clear.
    back = back_pictures()
    for name, im in back.items():
        data = im.tobytes()
        assert im.mode == "LA" and im.width <= B_TEXT_X - 1 and im.height <= B_LEGEND_Y[0] - 1, f"{name}: {im.size}"
        assert all(data[i] % 17 == 0 and data[i + 1] in (0, 255) for i in range(0, len(data), 2)), f"{name}: not one of the 16 grays"
        im.save(images / name, optimize=True)
    stale = sorted(p.name for p in images.glob("*.png") if p.name not in front and p.name not in back)
    assert not stale, f"src/images holds files this script does not write: {stale}"
    written += [images / name for name in [*front, *back]]

    # The icons, at their own size: every lit pixel bright and fully opaque.
    meta = APP / "src" / "appmeta"
    icon = icon_front()
    assert icon.colors() <= {CLASSIC[role] for role in BRIGHT_ROLES} and len(icon.lit) >= 24
    icon.picture().save(meta / "icon_front_8x8.png", optimize=True)
    small_icon = icon_back()
    assert small_icon.size == (11, 11) and small_icon.tobytes().count(b"\xff\xff") >= 50
    small_icon.save(meta / "icon_back_11x11.png", optimize=True)
    written += [meta / "icon_front_8x8.png", meta / "icon_back_11x11.png"]

    picture_rows = [{"file": f"src/images/d<set><0-9>.png", "size": f"{DIGIT_W}x{DIGIT_H} RGBA", "what": f"the clock's digits, {len(SETS)} sets of ten ({', '.join(SETS)}); the sets {', '.join(THEMED_SETS)} in the default theme's colors"}]
    picture_rows.append({"file": "src/images/c<set>.png", "size": f"{COLON_W}x{DIGIT_H} RGBA", "what": f"the colon of the sets {', '.join(COLON_SETS)}"})
    picture_rows.append({"file": "src/images/bell_on.png", "size": "7x7 RGBA", "what": "the bell beside the time: an alarm is on (the default theme's)"})
    picture_rows.append({"file": "src/images/<theme>_d<w, a or s><0-9>.png, <theme>_cw.png, <theme>_ca.png, <theme>_bell_on.png", "size": "as above", "what": f"the same {len(themed)} pictures in the colors of each other theme ({', '.join(t['key'] for t in THEMES[1:])}): section 17"})
    picture_rows.append({"file": "src/images/bell_off.png", "size": "7x7 RGBA", "what": "the hollow bell: no alarm is on, or this alarm is off"})
    picture_rows.append({"file": "src/images/bell_n.png", "size": "5x5 RGBA", "what": "the bell of the night clock"})
    for name, words in (("back_bell.png", "the bell, for an alarm's card, the edit and the ring"), ("back_zz.png", "the three Zs of a snooze"), ("back_sun.png", "the sun, when an alarm was switched off")):
        picture_rows.append({"file": f"src/images/{name}", "size": f"{back[name].width}x{back[name].height} gray + alpha", "what": words})
    picture_rows.append({"file": "src/appmeta/icon_front_8x8.png", "size": "8x8 RGBA", "what": "the app's icon on the front display: the bell"})
    picture_rows.append({"file": "src/appmeta/icon_back_11x11.png", "size": "11x11 gray + alpha", "what": "the app's icon on the back display: the bell in white"})

    # The mock-ups, drawn from the element lists; drawing them checks that nothing overlaps or leaves the display.
    front_paths = {f"images/{name}": bitmap for name, bitmap in front.items()}
    back_paths = {}
    for name, im in back.items():
        bitmap = Bitmap(im.width, im.height)
        for y in range(im.height):
            for x in range(im.width):
                value, alpha = im.getpixel((x, y))
                if alpha:
                    bitmap.plot(x, y, (value, value, value, 255))
        back_paths[f"images/{name}"] = bitmap
    shown = mock_front(front_paths, frames, sound_labels, SHEETS / "mock-front.png")
    mock_back(back_paths, frames, sound_labels, SHEETS / "mock-back.png")
    themes_sheet(front_paths, frames, sound_labels, SHEETS / "themes.png")
    digits_sheet(SHEETS / "digits.png")
    tile(icon, 16, leds=True).save(SHEETS / "icon.png")
    # Every frame of every section fits beside the time at any minute, and beside the snooze's countdown.
    for now in ((0, 0), (10, 8), (23, 59)):
        for name, part, loop, _ in named:
            for k in range(len(part)):
                elements = time_digits(*now, "w", "w", "w") + [animation(name, loop)]
                if name == "snooze":
                    elements.append(countdown("cd", SIDE_X, LINE2_Y, BLUE, SNOOZE_MAX_S))
                draw(elements, front_paths, frames, k)
    # Every text of every state fits its place.
    for days in DAYS:
        assert text_width("small", days["card"]) <= SIDE_W and text_width("bold", days["value"]) <= W - 14, days["key"]
    for label in sound_labels:
        assert text_width("bold", label) <= W - 14, label
    for hour in range(24):
        for clock24 in (True, False):
            for alarm in ([hour, 58, d, 0, on] for d in range(4) for on in (0, 1)):
                draw(front_card(1, alarm, clock24), front_paths, frames)
                for field in FIELDS:
                    draw(front_edit(2, alarm, field, sound_labels, clock24), front_paths, frames)
            for night in (False, True):
                draw(front_clock((hour, 41), (hour, 20), night, clock24), front_paths, frames)
    for minutes in SNOOZE_STEPS:
        draw(front_snooze((7, 31), min(minutes * 60, SNOOZE_MAX_S), minutes=minutes), front_paths, frames, 74)
    # From an hour on the firmware's countdown writes 01:00:00, which does not fit the side column.
    assert text_width("small", "59:59") <= SIDE_W < text_width("small", "01:00:00") and SNOOZE_STEPS[-1] * 60 - 1 == SNOOZE_MAX_S
    for line in ("RANG AT 23:58: NO ANSWER", "RANG AT 12:58P: NO ANSWER"):
        draw(back_clock("WED 30 SEP", EXAMPLE["alarms"], line), back_paths, frames, back=True)
    # The time until an alarm rings fits beside the bell whatever it is: an alarm is never a week away.
    assert text_width("small", ARMED_CAPTION) <= W - 14
    for minutes in range(7 * 1440):
        assert text_width("bold", until(minutes)) <= W - 14, until(minutes)
    for minutes in (0, 59, 60, 615, 1439, 1440, 2 * 1440 + 5, 7 * 1440 - 1):
        draw(front_armed(2, minutes), front_paths, frames)
        draw(back_clock("WED 30 SEP", EXAMPLE["alarms"], f"NEXT: {until_words(minutes)}"), back_paths, frames, back=True)
    for greeting in GREETINGS:
        draw(back_done(greeting["words"], "NEXT: WED 09:00"), back_paths, frames, back=True)
    for index in range(ALARMS):
        for field in FIELDS:
            for sound in range(4):
                draw(back_edit(index, [23, 58, 1, sound, 1], field, sound_labels, False), back_paths, frames, back=True)
                draw(back_card(index, [23, 58, 2, sound, 0], sound_labels, False), back_paths, frames, back=True)
    for minutes in SNOOZE_OPTIONS:
        draw(back_ring((23, 58), minutes, False), back_paths, frames, back=True)
    # The night clock lights far fewer pixels than the day clock, and in one channel.
    day, night = shown["clock, by day"], shown["clock, at night"]
    assert len(night.lit) < 0.7 * len(day.lit) and night.colors() == {NIGHT} and NIGHT[1] < 0x40 and NIGHT[2] == 0

    data = clock_data(rows, sounds, picture_rows, anim_bytes)
    target = HERE / "clock.json"
    target.write_text(json.dumps(data, indent=1) + "\n")
    written.append(target)
    print(f"src/images: {len(front)} front pictures ({len(classic)} of the default theme, {len(themed)} more for each of {len(THEMES) - 1} themes), {len(back)} back pictures, {sum((images / n).stat().st_size for n in [*front, *back])} bytes; tools/clock.json: {target.stat().st_size} bytes")
    print(f"themes: {', '.join(t['key'] for t in THEMES)}; animations {sum(anim_bytes.values())} bytes")
    print(f"lit pixels of the clock: {len(day.lit)} by day, {len(night.lit)} at night")
    print(f"mock-ups: {'the firmware fonts ' + ', '.join(REAL_FONTS) if REAL_FONTS else 'stand-in letters (the emulator fonts were not found)'}")

    # DESIGN.md names every color of every theme, its files and the settings' labels as they are here.
    spec = (HERE / "DESIGN.md").read_text() if (HERE / "DESIGN.md").exists() else None
    if spec is not None and "## 17. Themes" in spec:
        for theme in THEMES:
            missing = [f"{role} {hex_of(theme[role])}" for role in ROLES if f"`{hex_of(theme[role])}`" not in spec]
            missing += [words for words in (theme["label"], f"`{theme['anim']}`", f"| {anim_bytes[theme['key']]} |") if words not in spec]
            missing += [name for name in ("ring", "snooze", "done", "armed") if f"`{theme['led'][name][:7]}`" not in spec]
            assert not missing, f"DESIGN.md section 17 does not say, for {theme['key']}: {missing}"
        assert f"{len(front) + len(back)} pictures in `src/images`" in spec and ARMED_CAPTION in spec

    # Nothing written names a folder of this computer.
    home = str(Path.home())
    for path in [*written, Path(__file__), HERE / "make_sounds.py", HERE / "sounds.json", HERE / "DESIGN.md"]:
        if path.exists() and path.suffix in (".json", ".py", ".md"):
            content = path.read_text()
            assert home not in content and not any("/" + folder + "/" in content for folder in ("Users", "home")), f"{path.name} names a home folder"

    digest = hashlib.sha256()
    for path in written:
        digest.update(path.read_bytes())
    print(f"sheets in tools/sheets/; sha256 of the art {digest.hexdigest()[:16]}")
    if "--spec" in sys.argv:
        print()
        print(spec_tables(rows, sounds, picture_rows, anim_bytes))


if __name__ == "__main__":
    main()
