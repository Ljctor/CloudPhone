"""The element mini-game (the user, 2026-11-30): the game shows an element,
the player taps as fast as possible the element that beats it, round after
round. Pure: what to answer, and when to keep a screen for calibration.

The cycle is the game's four elements. Until real captures calibrate the
screen (minigame.py), CYCLE is the default the user was asked to confirm,
and the feature makes no gesture at all.
"""

ELEMENTS = ("fire", "water", "wind", "earth")
# Who beats whom: CYCLE[x] beats x. Default (to confirm on real captures):
# fire > wind > earth > water > fire.
BEATEN_BY = {"wind": "fire", "earth": "wind", "water": "earth", "fire": "water"}
# Seconds between two looks while the mode runs and nothing is calibrated.
IDLE_LOOK = 20
# Screens kept for calibration while uncalibrated: at most this many, one
# per IDLE_LOOK at most, each a distinct file (failures/minigame_<n>.png).
KEEP_MOST = 12
# Seconds between two rounds' looks once calibrated (as fast as possible:
# the capture itself is the bound).
ROUND_LOOK = 0.15
# The lease for one round's tap (seconds).
LEASE_SECONDS = 10


def answer(opponent):
    """The element that beats opponent, or None for anything unknown."""
    return BEATEN_BY.get(opponent)


def keep_due(kept, last, now):
    """Whether to keep one more screen for calibration: kept so far, last
    (monotonic seconds of the last one, None: never), now."""
    return kept < KEEP_MOST and (last is None or now - last >= IDLE_LOOK)
