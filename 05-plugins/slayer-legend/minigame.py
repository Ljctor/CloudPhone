"""Reads the element mini-game's screen off a screenshot (width, height,
RGB bytes). Pure.

Not calibrated yet: no real capture of the mini-game exists (2026-11-30).
read() answers None until the opponent's element and the four answer
buttons are measured on real captures (failures/minigame_<n>.png, kept by
the Mini-jeu mode itself); the feature taps nothing while it does.
"""

CALIBRATED = False
# Once calibrated: the answer buttons' centres (fractions of the screen),
# per element. Empty until measured on real captures.
BUTTONS = {}


def read(shot):
    """{"opponent": element} on the mini-game's round screen, else None."""
    if not CALIBRATED:
        return None
    return None


def button(element):
    """The answer button's centre for element, or None (not calibrated)."""
    return BUTTONS.get(element) if CALIBRATED else None
