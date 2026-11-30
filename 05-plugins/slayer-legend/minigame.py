"""Reads Slayer Legend's mini-game « Single-Log Bridge Battle » (Guild →
Mini Game, the die) off a screenshot (width, height, RGB bytes). Pure.

Calibrated on real 480x1040 captures of 2026-11-30 (fixtures/minigame_*):
the title banner (the same on every mini-game screen, dimmed at its end),
the Start button, the Confirm of « Time Over », the four answer buttons
(dark during the 3-2-1 countdown, lit while a round waits), and the
opponent's element: the icon over the first opponent on the log.
The game's own diagram: fire → earth → wind → water → fire, each beating
the next (water beats fire).
"""

import importlib.util
import os

_spec = importlib.util.spec_from_file_location(
    "cloudphone_plugin_slayer_legend_minigame_screens", os.path.join(os.path.dirname(__file__), "screens.py"))
screens = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(screens)

CALIBRATED = True
ELEMENTS = ("water", "earth", "fire", "wind")
# The answer buttons' centres (fractions of the screen), left to right.
BUTTONS = {"water": (76 / 480, 808 / 1040), "earth": (190 / 480, 808 / 1040),
           "fire": (298 / 480, 808 / 1040), "wind": (410 / 480, 808 / 1040)}
START = (240 / 480, 895 / 1040)
CONFIRM = (240 / 480, 835 / 1040)
# The mini-game's own way back (red arrow, bottom left of its start screen).
BACK = (54 / 480, 1000 / 1040)
# Guild bar: the die « Mini Game » (2026-11-30: between Airfield and Info).
GUILD_MINIGAME = (379 / 480, 997 / 1040)
# The opponent's icon: its centre and the mean colour of its inner disc
# (radius 9 px at 480 wide) per element, measured on the real rounds.
OPPONENT = (236 / 480, 512 / 1040)
COLOURS = {"wind": (26, 144, 130), "earth": (185, 145, 84), "fire": (154, 78, 20), "water": (87, 149, 189)}
# Farther than this (RGB distance) from every element: no opponent read.
MOST = 40
# The fire button lit (any channel over this) means a round waits.
LIT = 120
_patches = {}


def _patch(name):
    if name not in _patches:
        _patches[name] = screens.Patch(name, limit=.45)
    return _patches[name]


def _disc(shot, point, radius=9):
    width, height, pixels = shot
    cx, cy = round(point[0] * width), round(point[1] * height)
    radius = max(2, round(radius * width / 480))
    total, count = [0, 0, 0], 0
    for y in range(cy - radius, cy + radius + 1):
        for x in range(cx - radius, cx + radius + 1):
            if (x - cx) ** 2 + (y - cy) ** 2 <= radius * radius:
                i = (y * width + x) * 3
                total = [a + b for a, b in zip(total, pixels[i:i + 3])]
                count += 1
    return tuple(value / count for value in total)


def in_minigame(shot):
    """The mini-game's title banner is shown (any of its screens)."""
    return CALIBRATED and _patch("minigame_title_480").margin(shot) >= screens.MARGIN


def screen(shot):
    """"start", "round" (an opponent to answer), "countdown", "end" (Time
    Over / Battle Completed, Confirm), or None: not the mini-game."""
    if not in_minigame(shot):
        return None
    if _patch("minigame_confirm_480").margin(shot) >= screens.MARGIN:
        return "end"
    if _patch("minigame_start_480").margin(shot) >= screens.MARGIN:
        return "start"
    lit = max(_disc(shot, BUTTONS["fire"])) >= LIT
    return "round" if lit and opponent(shot) else "countdown"


def opponent(shot):
    """The first opponent's element, or None (none there, or unclear)."""
    colour = _disc(shot, OPPONENT)
    best = min(COLOURS, key=lambda name: sum((a - b) ** 2 for a, b in zip(COLOURS[name], colour)))
    distance = sum((a - b) ** 2 for a, b in zip(COLOURS[best], colour)) ** .5
    return best if distance <= MOST else None


def score(shot):
    """The score's pixels (white digits, top centre), to tell a new round
    from the one just answered: the score changes on every win."""
    width, height, pixels = shot
    sx, sy = width / 480, height / 1040
    return bytes(pixels[(round(y * sy) * width + round(x * sx)) * 3] > 200
                 for y in range(244, 268, 2) for x in range(190, 290, 2))


def guild(shot):
    """The Guild bar with its die « Mini Game »."""
    return CALIBRATED and _patch("guild_minigame_480").margin(shot) >= screens.MARGIN


def adventure(shot):
    """The Adventure panel (its title)."""
    return CALIBRATED and _patch("adventure_title_480").margin(shot) >= screens.MARGIN


def button(element):
    return BUTTONS.get(element) if CALIBRATED else None
