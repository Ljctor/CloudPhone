"""The Mini-jeu mode (the user, 2026-11-30): Slayer Legend's « Single-Log
Bridge Battle » (Guild → Mini Game, the die) in a loop. Pure: what to do on
each screen minigame.py reads.

The game's own diagram (real capture): fire → earth → wind → water → fire,
each beating the next, so the answer to an opponent is the element before it.
"""

# BEATEN_BY[x]: the element that beats x.
BEATEN_BY = {"earth": "fire", "wind": "earth", "water": "wind", "fire": "water"}
ELEMENTS = tuple(BEATEN_BY)
# Seconds between two looks during a game (the capture itself is the bound).
ROUND_LOOK = 0.1
# A screen still showing the score of the round just answered is the same
# round for this long (seconds): never answered twice (2026-11-30: answering
# twice lost hearts).
SAME_ROUND = 1.0
# Seconds between two looks off the mini-game (getting there, waiting).
IDLE_LOOK = 2.0
# The lease for one game (seconds): renewed by each game; the user's touch
# still pauses it (holder "minigame").
LEASE_SECONDS = 120
# Getting to the mini-game from the battle screen fails after this many
# tries in a row: it stops, one alert.
ENTRY_TRIES = 3


def answer(opponent):
    """The element that beats opponent, or None for anything unknown."""
    return BEATEN_BY.get(opponent)


def step(screen, opponent, score, last):
    """What to do now: ("tap", move) or ("wait",) or ("enter",) to get to
    the mini-game. screen: minigame.screen's; opponent: its element; score:
    minigame.score's pixels; last: (score, monotonic seconds ago) of the
    round last answered, or None."""
    if screen is None:
        return ("enter",)
    if screen == "start":
        return ("tap", "start")
    if screen == "end":
        return ("tap", "confirm")
    if screen == "round":
        element = answer(opponent)
        if element is None:
            return ("wait",)
        if last and last[0] == score and last[1] < SAME_ROUND:
            return ("wait",)
        return ("tap", f"element_{element}")
    return ("wait",)
