"""The rules of the farming modes' automatic stage (features/stage_search.py).

The user, 2026-12-11: « the best stage for gear farming needs to be found
automatically (red/green stages only) we know there is an optimum among
mpw18 and it is continuous, calculate the variation from one mpw18 to
another (in L3 weapon per hour) you may try starting from around 20-60
stages below max stage, then find the optimum going down along stages if
L3 per hour goes down, the optimum was just before ». 2026-12-13: « can
you do auto select stage for gold and souls too ? ».

One profile per farming mode: its stages, the counter it measures, how
long a stage is farmed for one measure.

Pure: no game, no clock of its own.
"""

# The soul colours a stage can have, in the game's order.
COLOURS = ("red", "green", "blue")
# mode: name, unit, the game reader whose counter is measured, a stage's
# measure in counted seconds, the stages it may farm (monsters per wave,
# drops), and the soul colours it farms by default (the user, 2026-12-13:
# « we should configure which souls color are wanted »: a mode's colours
# are a setting, these are the defaults).
PROFILES = {
    "mpw18": {"name": "Gear Farming", "unit": "L3/h", "reader": "equipment_l3",
              # 2026-12-12: one hour of L3 weapons read 1.0 to 9.9 on the
              # same stage; two hours halve that noise.
              "measure": 2 * 3600, "per_wave": 18, "drops": ("W",),
              "default_colours": ("red", "green")},
    "mpw4": {"name": "Gold Farming", "unit": "gold/h", "reader": "gold",
             "measure": 3600, "per_wave": 4, "drops": None,
             "default_colours": COLOURS},
    "soul": {"name": "Soul Farming", "unit": "souls/h", "reader": "souls",
             "measure": 3600, "per_wave": 18, "drops": None,
             "default_colours": ("red",)},
}
MODES = tuple(PROFILES)
# Kept for older callers: Gear Farming.
MODE = "mpw18"
# How far under the highest stage the search starts (the middle of 20-60).
START_BELOW = 40
# Two readings further apart than this are not one interval of farming
# (a block, a restart, another mode in between): neither its gain nor its
# time counts.
MAX_GAP = 15 * 60
# The gold counter reads every 2 s: one reading a minute is plenty.
GOLD_EVERY = 60
# A found optimum is searched again after this long, or when the highest
# stage passes a new candidate.
RESEARCH_EVERY = 24 * 3600


def row(table, number):
    return dict(zip(table["fields"], table["stages"][number - 1]))


def wanted(colours, mode=MODE):
    """The soul colours a search of mode farms: those asked that it knows,
    in the game's order; its default when none is (2026-12-13: the user
    chooses them, the mode's own list is only the default)."""
    asked = [colour for colour in COLOURS if colour in (colours or ())]
    return tuple(asked) or PROFILES[mode]["default_colours"]


def candidates(table, highest, mode=MODE, colours=None):
    """The stages a search of mode may farm, lowest first, at most highest:
    its monsters per wave, its drops, and one of the soul colours it
    farms."""
    profile = PROFILES[mode]
    colours = wanted(colours, mode)
    found = []
    top = min(highest or 0, len(table["stages"]))
    for number in range(1, top + 1):
        entry = row(table, number)
        if entry["monsters_per_wave"] != profile["per_wave"]:
            continue
        if profile["drops"] and entry["drop"] not in profile["drops"]:
            continue
        if entry["soul_colour"] not in colours:
            continue
        found.append(number)
    return found


def start(stages, highest):
    """The candidate nearest START_BELOW under highest (the lower on a tie);
    None when there is none."""
    if not stages:
        return None
    goal = (highest or stages[-1]) - START_BELOW
    return min(stages, key=lambda number: (abs(number - goal), number))


def fresh(stages, highest, now, colours=None):
    """A new search, from start()."""
    first = start(stages, highest)
    return {"phase": "down" if first else "done", "path": [], "current": first, "best": None,
            "highest": highest, "started_at": now, "done_at": None if first else now,
            "colours": list(colours or ()), "here": blank()}


def blank():
    """The current stage's measure so far: counted gain and seconds."""
    return {"gained": 0, "seconds": 0.0}


def _neighbour(stages, number, step):
    index = stages.index(number) + step if number in stages else -1
    return stages[index] if 0 <= index < len(stages) else None


def measured(search, stages, rate, now=None):
    """The search after its current stage measured rate. Down from the
    start while the rate does not drop; the first drop: the stage before it
    is the optimum. A drop at the very first step down: the optimum is at
    or above the start, so up from it the same way."""
    search = {**search, "path": [*search["path"], {"stage": search["current"], "rate": rate}],
              "here": blank()}
    path = search["path"]
    here = path[-1]
    if search["phase"] == "down":
        if len(path) >= 2 and here["rate"] < path[-2]["rate"]:
            if len(path) == 2:
                above = _neighbour(stages, path[0]["stage"], +1)
                if above is None:
                    return _done(search, path[0]["stage"], now)
                return {**search, "phase": "up", "current": above}
            return _done(search, path[-2]["stage"], now)
        lower = _neighbour(stages, here["stage"], -1)
        return _done(search, here["stage"], now) if lower is None else {**search, "current": lower}
    # Going up: the previous stage of this direction is the start for the
    # first step up, then the last one measured.
    previous = path[0] if len(path) >= 2 and path[-2]["stage"] < path[0]["stage"] else path[-2]
    if here["rate"] < previous["rate"]:
        return _done(search, previous["stage"], now)
    higher = _neighbour(stages, here["stage"], +1)
    return _done(search, here["stage"], now) if higher is None else {**search, "current": higher}


def _done(search, best, now):
    # done_at is set here: 2026-12-12, a search found its best stage
    # without it, and the next look saw a day-old search and started over
    # (five searches in one day, never a stage kept).
    return {**search, "phase": "done", "best": best, "current": best, "done_at": now}


def due_again(search, stages, highest, now):
    """A finished search is run again: after RESEARCH_EVERY, or a new
    candidate under a higher highest stage. A finished search without its
    time (an older state) counts from now: never at once."""
    if search is None:
        return True
    if search["phase"] != "done":
        return False
    grown = [number for number in stages if number > (search.get("highest") or 0)]
    done_at = search.get("done_at")
    return bool(grown) or done_at is not None and now - done_at >= RESEARCH_EVERY


def interval(before, after, halve=False):
    """What two consecutive readings {value, seen} add to a measure:
    (gain, seconds). Too far apart: nothing. A drop (weapons combined,
    gold or souls spent) or a reading going back in time: nothing either,
    neither its gain nor its time. halve: the gold scroll doubled this
    interval's gold."""
    seconds = after["seen"] - before["seen"]
    if seconds <= 0 or seconds > MAX_GAP or after["value"] < before["value"]:
        return 0, 0.0
    gain = after["value"] - before["value"]
    return (gain / 2 if halve else gain), float(seconds)


def added(here, gain, seconds):
    return {"gained": here["gained"] + gain, "seconds": here["seconds"] + seconds}


def rate(here):
    """Per hour, or None before any counted time."""
    return here["gained"] * 3600 / here["seconds"] if here["seconds"] > 0 else None


def complete(here, mode=MODE):
    """The stage's counted time reaches its profile's measure."""
    return here["seconds"] >= PROFILES[mode]["measure"]
