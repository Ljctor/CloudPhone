"""The rules of Gear Farming's automatic stage (features/stage_search.py):
the user, 2026-12-11: « the best stage for gear farming needs to be found
automatically (red/green stages only) we know there is an optimum among
mpw18 and it is continuous, calculate the variation from one mpw18 to
another (in L3 weapon per hour) you may try starting from around 20-60
stages below max stage, then find the optimum going down along stages if
L3 per hour goes down, the optimum was just before ».

Pure: no game, no clock of its own.
"""

MODE = "mpw18"
# How far under the highest stage the search starts (the middle of 20-60).
START_BELOW = 40
# One stage's measure: the Legendary 3 weapons in stock (Equipment, read on
# the resource visits about every 5 min) over this long at that stage.
MEASURE_SECONDS = 3600
# The readings that make a measure: the first and the last at least this
# far apart, with at least MEASURE_READINGS readings.
MEASURE_MIN_SPAN = 2700
MEASURE_READINGS = 4
# A found optimum is searched again after this long, or when the highest
# stage passes a new candidate.
RESEARCH_EVERY = 24 * 3600


def candidates(table, highest):
    """The stages a search may farm, lowest first: 18 monsters per wave, a
    weapon drop, a red or green soul colour, at most highest."""
    found = []
    top = min(highest or 0, len(table["stages"]))
    for number in range(1, top + 1):
        row = dict(zip(table["fields"], table["stages"][number - 1]))
        if row["monsters_per_wave"] == 18 and row["drop"] == "W" and row["soul_colour"] in ("red", "green"):
            found.append(number)
    return found


def start(stages, highest):
    """The candidate nearest START_BELOW under highest (the lower on a tie);
    None when there is none."""
    if not stages:
        return None
    goal = (highest or stages[-1]) - START_BELOW
    return min(stages, key=lambda number: (abs(number - goal), number))


def fresh(stages, highest, now):
    """A new search, from start()."""
    first = start(stages, highest)
    return {"phase": "down" if first else "done", "path": [], "current": first, "best": None,
            "highest": highest, "started_at": now, "done_at": None if first else now}


def _neighbour(stages, number, step):
    index = stages.index(number) + step if number in stages else -1
    return stages[index] if 0 <= index < len(stages) else None


def measured(search, stages, rate):
    """The search after its current stage measured rate (L3/h). Down from
    the start while the rate does not drop; the first drop: the stage
    before it is the optimum. A drop at the very first step down: the
    optimum is at or above the start, so up from it the same way."""
    search = {**search, "path": [*search["path"], {"stage": search["current"], "rate": rate}]}
    path = search["path"]
    here = path[-1]
    if search["phase"] == "down":
        if len(path) >= 2 and here["rate"] < path[-2]["rate"]:
            if len(path) == 2:
                above = _neighbour(stages, path[0]["stage"], +1)
                if above is None:
                    return _done(search, path[0]["stage"])
                return {**search, "phase": "up", "current": above}
            return _done(search, path[-2]["stage"])
        lower = _neighbour(stages, here["stage"], -1)
        return _done(search, here["stage"]) if lower is None else {**search, "current": lower}
    # Going up: the previous stage of this direction is the start for the
    # first step up, then the last one measured.
    previous = path[0] if len(path) >= 2 and path[-2]["stage"] < path[0]["stage"] else path[-2]
    if here["rate"] < previous["rate"]:
        return _done(search, previous["stage"])
    higher = _neighbour(stages, here["stage"], +1)
    return _done(search, here["stage"]) if higher is None else {**search, "current": higher}


def _done(search, best):
    return {**search, "phase": "done", "best": best, "current": best}


def due_again(search, stages, highest, now):
    """A finished search is run again: after RESEARCH_EVERY, or a new
    candidate under a higher highest stage."""
    if search is None:
        return True
    if search["phase"] != "done":
        return False
    grown = [number for number in stages if number > (search.get("highest") or 0)]
    return bool(grown) or now - (search.get("done_at") or 0) >= RESEARCH_EVERY


def rate(readings):
    """L3 weapons per hour over readings [{value, seen}] (oldest first), or
    None when they do not make a measure yet. A drop is the user combining
    or spending weapons: it is skipped, never counted as a loss."""
    if len(readings) < MEASURE_READINGS:
        return None
    span = readings[-1]["seen"] - readings[0]["seen"]
    if span < MEASURE_MIN_SPAN:
        return None
    gained = sum(max(0, b["value"] - a["value"]) for a, b in zip(readings, readings[1:]))
    return gained * 3600 / span


def complete(readings):
    """The readings cover MEASURE_SECONDS: the stage is measured."""
    return bool(readings) and readings[-1]["seen"] - readings[0]["seen"] >= MEASURE_SECONDS \
        and len(readings) >= MEASURE_READINGS
