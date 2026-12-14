"""The farming modes' automatic stage (the user, 2026-12-11: « the best
stage for gear farming needs to be found automatically (red/green stages
only) … », « you can select stage: auto (default), and when selecting
stages, the last measured value for that stage is written next to its
number »; 2026-12-13: « can you do auto select stage for gold and souls
too ? »).

One search per farming mode (stage_search_rules.PROFILES): Gear Farming
(mpw18) measures Legendary 3 weapons per hour (Equipment, read on the
resource visits), Gold Farming (mpw4) gold per hour (the gold counter, the
gold scroll's doubling taken out), Soul Farming (soul) souls per hour of
the farmed stage's colour (the souls row, refreshed on the resource
visits).

Measures: while a mode farms its stage, after that stage's setup was
verified, each pair of consecutive readings adds its gain and its seconds
(rules.interval: a gap, a drop or an unknown gold scroll adds nothing).
Once the counted time reaches the profile's measure, the stage's rate is
recorded and a new measure starts. A stage's shown rate pools its last
POOLED measures (2026-12-12: single hours of L3 weapons on one stage read
1.0 to 9.9). Any stage farmed is measured, auto or not.

Auto (the default): the search picks the stage; the next one is set as
the mode's stage (engraving's set_stage), which the mode applies at once
by its own switch. A stage chosen by the user turns that mode's auto off.

GET  /stage-search   {modes: {mode: {auto, search, measures: {stage:
                      {rate, at, count}}, stage, counted, candidates,
                      unit, name}}}
POST /stage-search   {mode (default mpw18), auto: true|false}
"""

import asyncio
import contextvars
import copy

# A stage's shown and compared rate: its last measures, pooled.
POOLED = 3


def stage_search(ports, rules, table, modes, loadouts, game, gold=None):
    """gold: the gold feature's api; scroll_active() is the gold scroll as
    last read where the buff strip was visible (True, False, or None before
    any reading)."""
    saved = ports.store.saved.get("stage_search") or {}
    if "auto" in saved and "modes" not in saved:
        # Before 2026-12-13: Gear Farming's search alone, at the top level.
        saved = {"modes": {rules.MODE: saved}}
    status = {}
    for mode in rules.MODES:
        part = (saved.get("modes") or {}).get(mode) or {}
        search = part.get("search") if isinstance(part.get("search"), dict) else None
        if search is not None:
            search.setdefault("here", rules.blank())
        status[mode] = {
            "auto": part.get("auto", True) is not False, "search": search,
            # The soul colours this mode's search farms (2026-12-13).
            "colours": list(rules.wanted(part.get("colours"), mode)),
            "measures": {str(key): migrated(value) for key, value in (part.get("measures") or {}).items()
                         if migrated(value)},
            "here": rules.blank(), "last": None, "stage": None, "verified_at": None}

    ports.store.register("stage_search", lambda: {"modes": {
        mode: {"auto": part["auto"], "search": copy.deepcopy(part["search"]),
               "colours": list(part["colours"]),
               "measures": copy.deepcopy(part["measures"])} for mode, part in status.items()}})

    def name(mode):
        return rules.PROFILES[mode]["name"]

    def highest():
        return modes["state"]().get("highest")

    def stages(mode):
        return rules.candidates(table, highest(), mode, status[mode]["colours"])

    def farming_stage(mode):
        """mode's stage while that mode farms, else None."""
        state = modes["state"]()
        if state.get("mode") != mode or state.get("state") != "farming":
            return None
        return loadouts["stage"](mode)

    def restart(part, stage):
        part.update(here=rules.blank(), last=None, counted_last=None, dipped_from=None, scroll_last=None,
                    stage=stage, verified_at=None)

    def verified(receipt):
        """A verified setup: readings count from it, at its stage."""
        mode = receipt.get("mode")
        if mode not in status or receipt.get("result") != "done":
            return
        part = status[mode]
        stage = (receipt.get("target") or {}).get("stage")
        if stage != part["stage"]:
            restart(part, stage)
        if part["verified_at"] is None:
            part["verified_at"] = receipt.get("at")

    def value_of(mode, event, stage):
        """The counter mode measures in this reader event, or None."""
        values = event.get("values") or {}
        if mode == "mpw18":
            value = values.get("weapon_l3")
        elif mode == "mpw4":
            value = values.get("gold")
        else:
            # Soul Farming measures the souls of every colour it farms: the
            # sum of their counters, and nothing until all of them read
            # (2026-12-13: the colours are the user's to choose).
            row = values.get("souls") or {}
            counts = [(row.get(colour) or {}).get("value") for colour in status[mode]["colours"]]
            if not counts or any(type(count) is not int or count < 0 for count in counts):
                return None
            return sum(counts)
        value = value.get("value") if isinstance(value, dict) else value
        return value if type(value) is int and value >= 0 else None

    def read(event):
        for mode in rules.MODES:
            if event.get("reader") == rules.PROFILES[mode]["reader"]:
                read_for(mode, event)

    def read_for(mode, event):
        part = status[mode]
        stage, at = farming_stage(mode), event.get("at")
        if stage is None or not isinstance(at, (int, float)):
            return
        value = value_of(mode, event, stage)
        if value is None:
            return
        if stage != part["stage"]:
            restart(part, stage)
            return
        seen = (game["facts"]().get("stage") or {}).get("value")
        if part["verified_at"] is None or at < part["verified_at"] or seen not in (None, stage):
            return
        last = part["last"]
        if mode == "mpw4" and last is not None and 0 <= at - last["seen"] < rules.GOLD_EVERY:
            return  # the gold counter reads every 2 s: one a minute is enough
        reading = {"value": value, "seen": at}
        if last is not None:
            halve = False
            if mode == "mpw4":
                # The gold scroll is unreadable on the parked Soul Weapon
                # screen (2026-12-13: counted stayed 0 for Gold Farming), so
                # the gold feature's last reading where the buff strip was
                # visible is used. A change of state leaves its interval out;
                # never known: the raw gold counts and the measure says so.
                active = gold["scroll_active"]() if gold else None
                if part.get("scroll_last") is not None and part["scroll_last"] != active:
                    part["last"] = reading
                    part["scroll_last"] = active
                    return
                part["scroll_last"] = active
                halve = active is True
            dipped = part.get("dipped_from")
            part["dipped_from"] = last if reading["value"] < last["value"] else None
            if dipped is not None and reading["value"] >= dipped["value"]:
                # The last reading was a misread downwards: count from the
                # one before it, never the whole dip back up as a gain.
                gain, seconds = rules.interval(dipped, reading, halve)
            elif dipped is not None:
                # Still under the reading before the drop: a real spend or
                # a second misread; this interval is left out either way.
                gain, seconds = 0, 0.0
            else:
                gain, seconds = rules.interval(last, reading, halve)
            undo = part.get("counted_last")
            if reading["value"] < last["value"] and undo and reading["value"] >= undo["from"]["value"]:
                # The last reading was a misread upwards (a glyph too many),
                # not a gain then a spend: its interval is taken back and
                # the one around it counted instead.
                part["here"] = rules.added(part["here"], -undo["gain"], -undo["seconds"])
                gain, seconds = rules.interval(undo["from"], reading, undo["halve"])
                last = undo["from"]
                part["dipped_from"] = None  # the high one was the misread
            part["here"] = rules.added(part["here"], gain, seconds)
            part["counted_last"] = {"from": last, "gain": gain, "seconds": seconds, "halve": halve}
        part["last"] = reading
        if rules.complete(part["here"], mode):
            finished(mode, stage, at)

    def pooled(entry):
        runs = entry["runs"][-POOLED:]
        seconds = sum(run["seconds"] for run in runs)
        return sum(run["gained"] for run in runs) * 3600 / seconds if seconds else None

    def finished(mode, stage, at):
        part = status[mode]
        here, part["here"], part["counted_last"] = part["here"], rules.blank(), None
        entry = part["measures"].setdefault(str(stage), {"runs": []})
        entry["runs"] = [*entry["runs"], {**here, "at": at}][-POOLED:]
        entry.update(rate=pooled(entry), at=at, count=len(entry["runs"]),
                     scroll=part.get("scroll_last") if mode == "mpw4" else None)
        unit = rules.PROFILES[mode]["unit"]
        ports.log("normal", f"{name(mode)}: stage {stage} measured at {shown(rules.rate(here))} {unit} "
                  f"(pooled over {entry['count']}: {shown(entry['rate'])})")
        search = part["search"]
        if part["auto"] and search and search.get("phase") != "done" and search.get("current") == stage:
            before = search.get("best_before")
            search = part["search"] = {**rules.measured(search, stages(mode), entry["rate"], ports.clock.wall()),
                                       "best_before": before}
            if search["phase"] == "done":
                best = search["best"]
                text = (f"{name(mode)}: best stage found, {best} "
                        f"({shown(part['measures'][str(best)]['rate'])} {unit})")
                # Told once per new optimum: the same stage found again is a log line.
                ports.log("warning", text, notify=best != before)
                search["best_before"] = best
            later(lambda: follow(mode))
        ports.store.save()

    def later(step):
        """step on the event loop's next turn, in a clean context. A reading
        completes inside whatever task scanned it (2026-12-11 21:13: the
        watchdog's re-equip); a stage change started there inherited that
        repair's guard, which refuses everything once the mode moves, and
        the switch to the next stage waited on « Requested configuration
        unverified » for good."""
        try:
            loop = asyncio.get_running_loop()
        except RuntimeError:
            step()
            return
        loop.call_soon(step, context=contextvars.Context())

    def follow(mode):
        """Auto: mode's stage is its search's current one (a new search
        when due)."""
        part = status[mode]
        if not part["auto"]:
            return
        now = ports.clock.wall()
        search = part["search"]
        if search is not None and search.get("phase") == "done" and search.get("done_at") is None:
            search["done_at"] = now  # an older state: the day counts from now
        if highest() and rules.due_again(search, stages(mode), highest(), now):
            before = (search or {}).get("best_before") or (search or {}).get("best")
            part["search"] = {**rules.fresh(stages(mode), highest(), now, part["colours"]),
                              "best_before": before}
            ports.log("normal", f"{name(mode)}: best stage search from {part['search']['current']}")
        wanted = (part["search"] or {}).get("current")
        if wanted and loadouts["stage"](mode) != wanted:
            loadouts["set_stage"](mode, wanted)
        ports.store.save()

    def chosen(mode, before, after):
        """A stage set by anyone else than the search turns auto off."""
        if mode not in status or before.get("stage") == after.get("stage"):
            return
        part = status[mode]
        if part["auto"] and after.get("stage") != (part["search"] or {}).get("current"):
            part["auto"] = False
            ports.log("normal", f"{name(mode)}: stage {after.get('stage')} chosen, automatic stage off")
            ports.store.save()

    def mode_state(mode):
        part = status[mode]
        return {"auto": part["auto"], "search": copy.deepcopy(part["search"]),
                "colours": list(part["colours"]),
                "measures": {key: {k: v for k, v in entry.items() if k != "runs"}
                             for key, entry in part["measures"].items()},
                "stage": part["stage"], "counted": part["here"]["seconds"],
                "measure": rules.PROFILES[mode]["measure"], "candidates": stages(mode),
                "unit": rules.PROFILES[mode]["unit"], "name": name(mode)}

    def state():
        return {"modes": {mode: mode_state(mode) for mode in rules.MODES}}

    async def handle_get(request):
        return ports.respond(state())

    async def handle_post(request):
        try:
            body = await request.json()
        except (ValueError, TypeError, AttributeError):
            body = None
        mode = body.get("mode", rules.MODE) if isinstance(body, dict) else None
        if mode not in status:
            return ports.respond({"error": "mode: mpw18, mpw4 or soul; auto: true or false; "
                                           "colours: a list of red, green, blue"}, status=400)
        # Validate the whole request before any state or loadout change.
        if "auto" in body and type(body["auto"]) is not bool:
            return ports.respond({"error": "auto: true or false"}, status=400)
        asked = body.get("colours")
        if "colours" in body and (not isinstance(asked, list) or not asked
                                   or any(colour not in rules.COLOURS for colour in asked)):
            return ports.respond({"error": "colours: a non-empty list of red, green, blue"}, status=400)
        part = status[mode]
        if "auto" in body:
            part["auto"] = body["auto"]
        if "colours" in body:
            asked = body["colours"]
            if (not isinstance(asked, list) or not asked
                    or any(colour not in rules.COLOURS for colour in asked)):
                return ports.respond({"error": "colours: a non-empty list of red, green, blue"}, status=400)
            chosen = list(rules.wanted(asked, mode))
            if chosen != part["colours"]:
                part["colours"] = chosen
                restart(part, part["stage"])
                if mode == "soul":
                    # A different sum of soul colours is a different metric.
                    part["measures"] = {}
                ports.log("normal", f"{mode}: wanted soul colours {', '.join(chosen)}")
                # New colours: the stages and what they give change; a new
                # search starts from the same place.
                before = (part["search"] or {}).get("best_before") or (part["search"] or {}).get("best")
                part["search"] = None
                follow(mode)
                if part["search"]:
                    part["search"]["best_before"] = before
                ports.store.save()
        if "auto" in body:
            if type(body["auto"]) is not bool:
                return ports.respond({"error": "auto: true or false"}, status=400)
            part["auto"] = body["auto"]
            ports.log("normal", f"{name(mode)}: automatic stage {'on' if body['auto'] else 'off'}")
            follow(mode)
        ports.store.save()
        return ports.respond(state())

    async def start(app):
        for mode in rules.MODES:
            follow(mode)

    game["on_read"](read)
    modes["on_setup_verified"](verified)
    loadouts["on_change"](chosen)
    return {"routes": [("GET", "/stage-search", handle_get), ("POST", "/stage-search", handle_post)],
            "startup": [start], "api": {"state": state, "follow": follow}}


def migrated(value):
    """A stored measure: {runs: [{gained, seconds, at}], rate, at, count};
    one before 2026-12-13 ({rate, at}: one hour) becomes one run."""
    if not isinstance(value, dict):
        return None
    if isinstance(value.get("runs"), list):
        return value
    rate, at = value.get("rate"), value.get("at")
    if not isinstance(rate, (int, float)):
        return None
    return {"runs": [{"gained": rate, "seconds": 3600.0, "at": at}], "rate": rate, "at": at, "count": 1}


def shown(rate):
    """A rate for a log line: 1 decimal under 1000, else 3 significant
    digits (gold and souls reach 10^21)."""
    if rate is None:
        return "?"
    return f"{rate:.1f}" if rate < 1000 else f"{rate:.3g}"
