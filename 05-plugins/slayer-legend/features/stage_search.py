"""Gear Farming's automatic stage (the user, 2026-12-11: « the best stage
for gear farming needs to be found automatically (red/green stages only)
… », « you can select stage: auto (default), and when selecting stages,
the last measured value for that stage is written next to its number »).

Measures: while Gear Farming (mpw18) farms its stage, after that stage's
setup was verified, every Legendary 3 weapon count read in Equipment (the
resource visits, about every 5 min) is kept; once the readings span
rules.MEASURE_SECONDS, the stage's L3/h is recorded (the last one per
stage) and a new measure starts. Any stage farmed is measured, auto or not.

Auto (the default): the search of stage_search_rules.py picks the stage;
the next one is set as mpw18's stage (engraving's set_stage), which the
mode applies at once by its own switch. A stage chosen by the user turns
auto off.

GET  /stage-search   {auto, search, measures: {stage: {rate, at}}, readings}
POST /stage-search   {auto: true|false}
"""

import asyncio
import contextvars
import copy

FIELD = "weapon_l3"


def stage_search(ports, rules, table, modes, loadouts, game):
    saved = ports.store.saved.get("stage_search") or {}
    status = {"auto": saved.get("auto", True) is not False,
              "search": saved.get("search") if isinstance(saved.get("search"), dict) else None,
              "measures": {str(key): value for key, value in (saved.get("measures") or {}).items()
                           if isinstance(value, dict)},
              "readings": [], "stage": None, "verified_at": None}
    ports.store.register("stage_search", lambda: {
        "auto": status["auto"], "search": copy.deepcopy(status["search"]),
        "measures": copy.deepcopy(status["measures"])})

    def highest():
        return modes["state"]().get("highest")

    def stages():
        return rules.candidates(table, highest())

    def farming_stage():
        """mpw18's stage while Gear Farming farms, else None."""
        state = modes["state"]()
        if state.get("mode") != rules.MODE or state.get("state") != "farming":
            return None
        return loadouts["stage"](rules.MODE)

    def restart(stage):
        status.update(readings=[], stage=stage)

    def verified(receipt):
        """A verified setup of mpw18: readings count from it, at its stage."""
        if receipt.get("mode") != rules.MODE or receipt.get("result") != "done":
            return
        stage = (receipt.get("target") or {}).get("stage")
        if stage != status["stage"]:
            restart(stage)
            status["verified_at"] = None
        if status["verified_at"] is None:
            status["verified_at"] = receipt.get("at")

    def read(event):
        if event.get("reader") != "equipment_l3":
            return
        value = (event.get("values") or {}).get(FIELD)
        value = value.get("value") if isinstance(value, dict) else value
        stage, at = farming_stage(), event.get("at")
        seen = (game["facts"]().get("stage") or {}).get("value")
        if type(value) is not int or value < 0 or stage is None or not isinstance(at, (int, float)):
            return
        if stage != status["stage"]:
            restart(stage)
            status["verified_at"] = None
            return
        if status["verified_at"] is None or at < status["verified_at"] or seen not in (None, stage):
            return
        status["readings"].append({"value": value, "seen": at})
        if rules.complete(status["readings"]):
            finished(stage, rules.rate(status["readings"]), at)

    def finished(stage, rate, at):
        status["readings"] = [status["readings"][-1]]
        if rate is None:
            return
        status["measures"][str(stage)] = {"rate": rate, "at": at}
        ports.log("normal", f"Gear Farming: stage {stage} measured at {rate:.1f} L3/h")
        search = status["search"]
        if status["auto"] and search and search.get("phase") != "done" and search.get("current") == stage:
            search = status["search"] = rules.measured(search, stages(), rate)
            if search["phase"] == "done":
                ports.log("warning", f"Gear Farming: best stage found, {search['best']} "
                          f"({status['measures'][str(search['best'])]['rate']:.1f} L3/h)", notify=True)
            later(follow)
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

    def follow():
        """Auto: mpw18's stage is the search's current one (a new search
        when due)."""
        if not status["auto"]:
            return
        now = ports.clock.wall()
        if rules.due_again(status["search"], stages(), highest(), now) and highest():
            status["search"] = rules.fresh(stages(), highest(), now)
            ports.log("normal", f"Gear Farming: best stage search from {status['search']['current']}")
        search = status["search"] or {}
        if search.get("phase") == "done" and search.get("done_at") is None:
            search["done_at"] = now
        wanted = search.get("current")
        if wanted and loadouts["stage"](rules.MODE) != wanted:
            loadouts["set_stage"](rules.MODE, wanted)
        ports.store.save()

    def chosen(mode, before, after):
        """A stage set by anyone else than the search turns auto off."""
        if mode != rules.MODE or before.get("stage") == after.get("stage"):
            return
        if status["auto"] and after.get("stage") != (status["search"] or {}).get("current"):
            status["auto"] = False
            ports.log("normal", f"Gear Farming: stage {after.get('stage')} chosen, automatic stage off")
            ports.store.save()

    def state():
        return {"auto": status["auto"], "search": copy.deepcopy(status["search"]),
                "measures": copy.deepcopy(status["measures"]), "stage": status["stage"],
                "readings": len(status["readings"]), "candidates": stages()}

    async def handle_get(request):
        return ports.respond(state())

    async def handle_post(request):
        try:
            body = await request.json()
        except (ValueError, TypeError, AttributeError):
            body = None
        if not isinstance(body, dict) or type(body.get("auto")) is not bool:
            return ports.respond({"error": "auto: true or false"}, status=400)
        status["auto"] = body["auto"]
        ports.log("normal", f"Gear Farming: automatic stage {'on' if status['auto'] else 'off'}")
        follow()
        return ports.respond(state())

    async def start(app):
        follow()

    game["on_read"](read)
    modes["on_setup_verified"](verified)
    loadouts["on_change"](chosen)
    return {"routes": [("GET", "/stage-search", handle_get), ("POST", "/stage-search", handle_post)],
            "startup": [start], "api": {"state": state, "follow": follow}}
