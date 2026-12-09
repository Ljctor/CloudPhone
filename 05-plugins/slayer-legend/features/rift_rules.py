"""When the dimensional rift is entered, fought or left alone. Pure: the day,
what the last look saw and what the loop remembers go in; the move comes out.
The feature (rift.py beside this file) makes the moves, every one through the
navigation guard - and it makes none while the rift's screens are not
calibrated, the way the mine refuses to tap an unknown screen.

The rule the account plays by (user, 2026-12-09): the rift must stay in the
**top 200**, it opens **once a day**, and a spent attempt does not come back.
So the loop never enters after the day's attempt is placed: it only watches,
and it stops with one alert rather than burning a second attempt on a guess.
"""

# Seconds between two looks.
SECONDS = 30
# Failures in a row before giving up (blocked, one alert).
MAX_FAILURES = 3
# The day's attempt is considered placed when the ranking shows this or better.
TARGET_RANK = 200
# Hours after the daily reset during which the attempt is worth placing: the
# ranking moves, so entering early is better than entering late.
WINDOW_HOURS = 20
# Reset hour, local time (unknown: the default is midnight, the game's own day).
RESET_HOUR = 0

SEEN_RANKED = "ranked"
SEEN_UNRANKED = "unranked"
SEEN_UNKNOWN = "unknown"


def t(template, **params):
    """A status text (features/texts.py)."""
    return {"template": template, "params": params}


def fresh():
    """The loop's memory: the day the attempt was placed, and the failures."""
    return {"placed_day": None, "failures": 0}


def day_of(wall):
    """The game day a Unix time belongs to, as an integer."""
    return int((wall - RESET_HOUR * 3600) // 86400)


def in_window(wall):
    """Whether the day's attempt is still worth placing at this time."""
    hour = int(((wall - RESET_HOUR * 3600) % 86400) // 3600)
    return hour < WINDOW_HOURS


def step(seen, memory, wall):
    """(move, memory, alert) for what a look saw.

    seen: SEEN_RANKED / SEEN_UNRANKED / SEEN_UNKNOWN, plus the day's attempt
    already placed or not, read from memory. Moves: wait, enter, done (the
    day is placed), late (the window is gone: no attempt today), give_up.
    """
    if seen not in (SEEN_RANKED, SEEN_UNRANKED, SEEN_UNKNOWN):
        seen = SEEN_UNKNOWN
    day = day_of(wall)
    if memory["failures"] >= MAX_FAILURES:
        return "give_up", memory, t("Faille : {count} essais ratés d'affilée, arrêt.",
                                    count=memory["failures"])
    if memory["placed_day"] == day:
        return "done", memory, None
    if not in_window(wall):
        return "late", memory, None
    if seen == SEEN_RANKED:
        # Already ranked: nothing to prove today, do not spend the attempt.
        return "done", {**memory, "placed_day": day}, None
    if seen == SEEN_UNRANKED:
        return "enter", memory, None
    return "wait", memory, None


def placed(memory, wall):
    """The attempt is placed: remember the day."""
    return {**memory, "placed_day": day_of(wall), "failures": 0}


def failed(memory):
    """An attempt that did not take: (memory, give up)."""
    memory = {**memory, "failures": memory["failures"] + 1}
    return memory, memory["failures"] >= MAX_FAILURES


def status(memory, wall):
    """What the page shows: the day, whether it is placed, the failures."""
    return {"day": day_of(wall), "placed": memory["placed_day"] == day_of(wall),
            "failures": memory["failures"], "in_window": in_window(wall),
            "target_rank": TARGET_RANK}
