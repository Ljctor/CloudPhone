"""Gear Farming's automatic stage (the user, 2026-12-11): the mpw18 red or
green weapon stages, from about 40 under the highest, down while L3/h does
not drop; the optimum is the stage just before the first drop."""
import importlib.util
import json
import os
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))


def load(name):
    spec = importlib.util.spec_from_file_location(f"slayer_legend_{name.replace('/', '_')}", os.path.join(HERE, f"{name}.py"))
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


rules = load("features/stage_search_rules")
TABLE = json.load(open(os.path.join(HERE, "stages.json")))


def run(rates, highest=1156):
    """The stages a search farms and its optimum, each stage's L3/h given
    by rates(stage)."""
    stages = rules.candidates(TABLE, highest)
    search = rules.fresh(stages, highest, 0)
    farmed = []
    while search["phase"] != "done":
        farmed.append(search["current"])
        search = rules.measured(search, stages, rates(search["current"]))
        assert len(farmed) < 100
    return farmed, search["best"]


class Candidates(unittest.TestCase):
    def test_only_18_per_wave_weapon_red_or_green(self):
        stages = rules.candidates(TABLE, 1156)
        self.assertEqual(stages[-5:], [1089, 1099, 1129, 1139, 1149])
        self.assertEqual(rules.candidates(TABLE, 1156, "mpw18", ["red"])[-5:], [1019, 1069, 1079, 1129, 1139])
        self.assertEqual(rules.candidates(TABLE, 1156, "mpw18", ["green"])[-5:], [1029, 1039, 1089, 1099, 1149])
        self.assertTrue(all(rules.row(TABLE, n)["soul_colour"] == "red"
                            for n in rules.candidates(TABLE, 1156, "mpw18", ["red"])))
        self.assertTrue(all(rules.row(TABLE, n)["monsters_per_wave"] == 4
                            for n in rules.candidates(TABLE, 1156, "mpw4")))
        self.assertEqual(rules.wanted(None, "mpw18"), ("red", "green"))
        self.assertEqual(rules.wanted(["blue", "green"], "soul"), ("green", "blue"))
        self.assertEqual(rules.wanted(["nope"], "soul"), ("red",), "none known: the default")
        for number in stages:
            name, per_wave, drop, grade, colour, _ = TABLE["stages"][number - 1]
            self.assertEqual((per_wave, drop), (18, "W"), number)
            self.assertIn(colour, ("red", "green"), number)
        self.assertNotIn(1049, stages, "blue")
        self.assertNotIn(1080, stages, "accessory")
        self.assertTrue(all(number <= 1156 for number in stages))

    def test_the_start_is_about_40_under_the_highest(self):
        stages = rules.candidates(TABLE, 1156)
        first = rules.start(stages, 1156)
        self.assertIn(first, stages)
        self.assertTrue(20 <= 1156 - first <= 60, first)


class Search(unittest.TestCase):
    def test_down_until_it_drops_the_optimum_just_before(self):
        peak = 1069
        farmed, best = run(lambda stage: 100 - abs(stage - peak) / 10)
        self.assertEqual(best, peak)
        self.assertEqual(farmed[-1], 1039, "one stage past the peak shows the drop")
        self.assertTrue(all(a > b for a, b in zip(farmed, farmed[1:])), "only down")

    def test_a_drop_at_the_first_step_goes_up(self):
        stages = rules.candidates(TABLE, 1156)
        first = rules.start(stages, 1156)
        peak = 1149
        farmed, best = run(lambda stage: 100 - abs(stage - peak) / 10)
        self.assertEqual(best, peak)
        self.assertEqual(farmed[:2], [first, stages[stages.index(first) - 1]])
        self.assertGreater(farmed[2], first)

    def test_the_start_itself_is_the_optimum(self):
        stages = rules.candidates(TABLE, 1156)
        first = rules.start(stages, 1156)
        farmed, best = run(lambda stage: 100 - abs(stage - first) / 10)
        self.assertEqual(best, first)
        self.assertEqual(len(farmed), 3, "one below, one above, both lower")

    def test_flat_keeps_going_down(self):
        farmed, best = run(lambda stage: 50 + (stage > 1000) * 10)
        self.assertEqual(best, 1009)

    def test_it_is_done_again_after_a_day_or_a_new_higher_stage(self):
        stages = rules.candidates(TABLE, 1156)
        done = {"phase": "done", "highest": 1156, "done_at": 0}
        self.assertFalse(rules.due_again(done, stages, 1156, 3600))
        self.assertTrue(rules.due_again(done, stages, 1156, rules.RESEARCH_EVERY))
        self.assertTrue(rules.due_again({**done, "highest": 1130}, stages, 1156, 3600))
        self.assertTrue(rules.due_again(None, stages, 1156, 0))
        self.assertFalse(rules.due_again({**done, "phase": "down"}, stages, 1156, 10 ** 9))


class Rate(unittest.TestCase):
    def measure(self, values, every=300, halve=False):
        readings = [{"value": value, "seen": index * every} for index, value in enumerate(values)]
        here = rules.blank()
        for before, after in zip(readings, readings[1:]):
            here = rules.added(here, *rules.interval(before, after, halve))
        return here

    def test_per_hour(self):
        self.assertAlmostEqual(rules.rate(self.measure(range(200, 213))), 12.0)

    def test_a_combine_is_skipped_with_its_time(self):
        values = [200, 201, 202, 197, 198, 199, 200, 201, 202, 203, 204, 205, 206]
        self.assertAlmostEqual(rules.rate(self.measure(values)), 12.0)

    def test_a_gap_counts_neither_gain_nor_time(self):
        here = rules.added(rules.blank(), *rules.interval({"value": 1, "seen": 0}, {"value": 2, "seen": 300}))
        here = rules.added(here, *rules.interval({"value": 2, "seen": 300}, {"value": 50, "seen": 300 + 3600}))
        self.assertEqual(here, {"gained": 1, "seconds": 300.0})

    def test_the_gold_scroll_is_taken_out(self):
        self.assertAlmostEqual(rules.rate(self.measure(range(0, 1300, 100), halve=True)), 600.0)

    def test_complete_follows_the_profile(self):
        self.assertFalse(rules.complete({"gained": 5, "seconds": 3600.0}, "mpw18"))
        self.assertTrue(rules.complete({"gained": 5, "seconds": 7200.0}, "mpw18"))
        self.assertTrue(rules.complete({"gained": 5, "seconds": 3600.0}, "mpw4"))
        self.assertIsNone(rules.rate(rules.blank()))


class Feature(unittest.TestCase):
    """features/stage_search.py on fake ports: readings of each mode's
    counter while that mode farms a verified stage; auto follows the
    search; a stage chosen by the user turns that mode's auto off."""

    START = {"mpw18": 1069, "mpw4": 1095, "soul": 1069}

    def build(self, auto=True, highest=1156, mode="mpw18", saved=None, scroll=False):
        from types import SimpleNamespace
        feature = load("features/stage_search")
        world = {"now": 1000.0, "mode": mode, "state": "farming", "highest": highest,
                 "stages": dict(self.START), "value": 100}
        listeners = {"read": [], "verified": [], "change": []}
        logged = []

        def set_stage(which, number):
            before = {"stage": world["stages"][which]}
            world["stages"][which] = number
            for listener in listeners["change"]:
                listener(which, before, {"stage": number})

        stored = saved if saved is not None else {"modes": {m: {"auto": auto} for m in rules.MODES}}
        ports = SimpleNamespace(
            clock=SimpleNamespace(wall=lambda: world["now"]),
            store=SimpleNamespace(saved={"stage_search": stored}, register=lambda *a: None, save=lambda: None),
            log=lambda level, text, notify=False: logged.append((level, text, notify)),
            respond=lambda value, status=200: (status, value))
        modes = {"state": lambda: {"mode": world["mode"], "state": world["state"], "highest": world["highest"]},
                 "on_setup_verified": listeners["verified"].append}
        loadouts = {"stage": lambda which: world["stages"][which], "set_stage": set_stage,
                    "on_change": listeners["change"].append}
        game = {"on_read": listeners["read"].append,
                "facts": lambda: {"stage": {"value": world["stages"].get(world["mode"])}}}
        part = feature.stage_search(ports, rules, TABLE, modes, loadouts, game,
                                    gold={"scroll_active": lambda: world.get("scroll", scroll)})
        world["part"] = part
        return world, listeners, part, logged

    def verify(self, world, listeners):
        """A verified setup, then the first reading (it only sets the base)."""
        mode = world["mode"]
        for listener in listeners["verified"]:
            listener({"mode": mode, "result": "done", "target": {"stage": world["stages"][mode]},
                      "at": world["now"]})
        for listener in listeners["read"]:
            listener({**self.event(world, round(world["value"])), "at": world["now"]})

    def event(self, world, value):
        mode = world["mode"]
        if mode == "mpw18":
            return {"reader": "equipment_l3", "values": {"weapon_l3": value}}
        if mode == "mpw4":
            return {"reader": "gold", "values": {"gold": {"text": str(value), "value": value}}, "shot": "frame"}
        wanted = world["part"]["api"]["state"]()["modes"]["soul"]["colours"]
        row = {colour: {"text": str(value), "value": value} for colour in wanted}
        row["white"] = {"text": "1", "value": 1}
        return {"reader": "souls", "values": {"souls": row}}

    def farm_hour(self, world, listeners, per_hour, hours=None):
        """hours of farming at per_hour, one reading every 5 min."""
        mode = world["mode"]
        hours = hours or rules.PROFILES[mode]["measure"] / 3600
        for _ in range(round(12 * hours)):
            world["now"] += 300
            world["value"] += per_hour / 12
            for listener in listeners["read"]:
                listener({**self.event(world, round(world["value"])), "at": world["now"]})

    def measures(self, part, mode="mpw18"):
        return part["api"]["state"]()["modes"][mode]["measures"]

    def search(self, part, mode="mpw18"):
        return part["api"]["state"]()["modes"][mode]["search"]

    def test_auto_starts_the_search_and_follows_it(self):
        import asyncio
        world, listeners, part, logged = self.build()
        asyncio.run(part["startup"][0](None))
        first = rules.start(rules.candidates(TABLE, 1156), 1156)
        self.assertEqual(world["stages"]["mpw18"], first)
        self.verify(world, listeners)
        self.farm_hour(world, listeners, 12)
        self.assertAlmostEqual(self.measures(part)[str(first)]["rate"], 12, delta=1.5)
        self.assertLess(world["stages"]["mpw18"], first, "next stage down")

    def test_finds_the_optimum_says_it_once_and_keeps_it_for_a_day(self):
        # 2026-12-12: the best stage found, a new search started at once
        # (five searches in one day, never a stage kept).
        import asyncio
        world, listeners, part, logged = self.build()
        asyncio.run(part["startup"][0](None))
        peak = 1069

        def farm_until_done():
            for _ in range(20):
                if self.search(part)["phase"] == "done":
                    return
                self.verify(world, listeners)
                self.farm_hour(world, listeners, 100 - abs(world["stages"]["mpw18"] - peak) / 2)
                asyncio.run(asyncio.sleep(0))
        farm_until_done()
        self.assertEqual(self.search(part)["best"], peak)
        self.assertEqual(world["stages"]["mpw18"], peak)
        self.assertEqual(len([entry for entry in logged if entry[2]]), 1)
        part["api"]["follow"]("mpw18")
        self.verify(world, listeners)
        self.farm_hour(world, listeners, 100)
        part["api"]["follow"]("mpw18")
        self.assertEqual(self.search(part)["phase"], "done", "kept, no new search")
        self.assertEqual(world["stages"]["mpw18"], peak)
        world["now"] += rules.RESEARCH_EVERY
        part["api"]["follow"]("mpw18")
        self.assertNotEqual(self.search(part)["phase"], "done", "searched again after a day")
        farm_until_done()
        self.assertEqual(len([entry for entry in logged if entry[2]]), 1, "the same optimum: told once")

    def test_measures_are_pooled(self):
        world, listeners, part, _ = self.build(auto=False)
        self.verify(world, listeners)
        self.farm_hour(world, listeners, 2)
        self.farm_hour(world, listeners, 10)
        row = self.measures(part)["1069"]
        self.assertEqual(row["count"], 2)
        self.assertAlmostEqual(row["rate"], 6, delta=0.6)

    def test_a_misread_upwards_is_taken_back(self):
        world, listeners, part, _ = self.build(auto=False)
        self.verify(world, listeners)
        values = [101, 102, 192, 103, 104, 105, 106, 107, 108, 109, 110, 111, 112,
                  113, 114, 115, 116, 117, 118, 119, 120, 121, 122, 123]
        for value in values:
            world["now"] += 300
            for listener in listeners["read"]:
                listener({**self.event(world, value), "at": world["now"]})
        # 100 to 123 over 2 h (the verified reading at 100): 11.5, the
        # misread 192 left out.
        self.assertAlmostEqual(self.measures(part)["1069"]["rate"], 11.5, delta=0.01)

    def test_a_misread_downwards_is_not_a_gain(self):
        world, listeners, part, _ = self.build(auto=False)
        self.verify(world, listeners)
        values = [101, 102, 13, 103, 104, 105, 106, 107, 108, 109, 110, 111, 112,
                  113, 114, 115, 116, 117, 118, 119, 120, 121, 122, 123]
        for value in values:
            world["now"] += 300
            for listener in listeners["read"]:
                listener({**self.event(world, value), "at": world["now"]})
        # 100 to 123 over 2 h: 11.5, the dip to 13 neither a loss nor 90 gained.
        self.assertAlmostEqual(self.measures(part)["1069"]["rate"], 11.5, delta=0.01)

    def test_readings_before_the_verified_setup_or_off_mode_do_not_count(self):
        world, listeners, part, _ = self.build(auto=False)
        self.farm_hour(world, listeners, 12)
        self.assertEqual(self.measures(part), {}, "no verified setup yet")
        world["state"] = "idle"
        self.verify(world, listeners)
        self.farm_hour(world, listeners, 12)
        self.assertEqual(self.measures(part), {})

    def test_a_stage_chosen_by_the_user_turns_auto_off_but_is_measured(self):
        import asyncio
        world, listeners, part, logged = self.build()
        asyncio.run(part["startup"][0](None))
        before = world["stages"]["mpw18"]
        world["stages"]["mpw18"] = 1079
        for listener in listeners["change"]:
            listener("mpw18", {"stage": before}, {"stage": 1079})
        state = part["api"]["state"]()["modes"]
        self.assertFalse(state["mpw18"]["auto"])
        self.assertTrue(state["mpw4"]["auto"], "only that mode's auto")
        self.verify(world, listeners)
        self.farm_hour(world, listeners, 9)
        self.assertIn("1079", self.measures(part))
        self.assertEqual(world["stages"]["mpw18"], 1079, "auto off: the stage stays")

    def test_an_older_state_is_kept(self):
        saved = {"auto": True, "search": {"phase": "done", "path": [], "current": 1079, "best": 1079,
                                          "highest": 1156, "done_at": 500},
                 "measures": {"1079": {"rate": 13.3, "at": 400}}}
        world, listeners, part, _ = self.build(saved=saved)
        state = part["api"]["state"]()["modes"]["mpw18"]
        self.assertEqual(state["measures"]["1079"]["rate"], 13.3)
        self.assertEqual(state["search"]["best"], 1079)

    def test_gold_farming_measures_gold_per_hour_on_4_per_wave_stages(self):
        import asyncio
        world, listeners, part, _ = self.build(mode="mpw4")
        world["value"] = 10 ** 21
        asyncio.run(part["startup"][0](None))
        state = part["api"]["state"]()["modes"]["mpw4"]
        self.assertTrue(all(rules.row(TABLE, n)["monsters_per_wave"] == 4 for n in state["candidates"]))
        first = world["stages"]["mpw4"]
        self.assertIn(first, state["candidates"])
        self.verify(world, listeners)
        self.farm_hour(world, listeners, 6 * 10 ** 12)
        self.assertAlmostEqual(self.measures(part, "mpw4")[str(first)]["rate"] / 1e12, 6, delta=0.2)
        self.assertNotEqual(world["stages"]["mpw4"], first, "next stage")

    def test_gold_with_the_scroll_is_halved_and_a_change_leaves_its_interval_out(self):
        world, listeners, part, _ = self.build(mode="mpw4", auto=False, scroll=True)
        self.verify(world, listeners)
        self.farm_hour(world, listeners, 1200)
        self.assertAlmostEqual(self.measures(part, "mpw4")["1095"]["rate"], 600, delta=20)
        world["scroll"] = False  # the buff ends: that interval is left out
        self.farm_hour(world, listeners, 1200)
        self.farm_hour(world, listeners, 1200)
        row = self.measures(part, "mpw4")["1095"]
        self.assertEqual(row["count"], 2)
        self.assertAlmostEqual(row["rate"], 900, delta=40, msg="one buffed hour at 600, one unbuffed at 1200")

    def test_gold_counts_raw_when_the_scroll_was_never_read(self):
        # 2026-12-13: on the parked Soul Weapon screen the buff strip is not
        # readable, and skipping every interval left Gold Farming at 0.
        world, listeners, part, _ = self.build(mode="mpw4", auto=False, scroll=None)
        self.verify(world, listeners)
        self.farm_hour(world, listeners, 1200)
        row = self.measures(part, "mpw4")["1095"]
        self.assertAlmostEqual(row["rate"], 1200, delta=40)
        self.assertIsNone(row["scroll"], "the measure says the scroll was never read")

    def test_soul_farming_measures_the_wanted_colours(self):
        import asyncio
        world, listeners, part, _ = self.build(mode="soul")
        asyncio.run(part["startup"][0](None))
        state = part["api"]["state"]()["modes"]["soul"]
        self.assertEqual(state["colours"], ["red"], "the default")
        self.assertTrue(all(rules.row(TABLE, n)["soul_colour"] == "red"
                            and rules.row(TABLE, n)["monsters_per_wave"] == 18 for n in state["candidates"]))
        first = world["stages"]["soul"]
        self.verify(world, listeners)
        self.farm_hour(world, listeners, 3 * 10 ** 9)
        self.assertAlmostEqual(self.measures(part, "soul")[str(first)]["rate"] / 1e9, 3, delta=0.1)

    def test_post_sets_one_modes_auto(self):
        import asyncio
        from types import SimpleNamespace
        world, listeners, part, _ = self.build()
        handler = dict(((method, path), fn) for method, path, fn in part["routes"])[("POST", "/stage-search")]

        async def post(body):
            async def json():
                return body
            return await handler(SimpleNamespace(json=json))
        status, answer = asyncio.run(post({"mode": "soul", "auto": False}))
        self.assertEqual(status, 200)
        self.assertFalse(answer["modes"]["soul"]["auto"])
        self.assertTrue(answer["modes"]["mpw18"]["auto"])
        self.assertEqual(asyncio.run(post({"mode": "mine", "auto": True}))[0], 400)

    def test_post_sets_the_wanted_colours_and_restarts_the_search(self):
        import asyncio
        from types import SimpleNamespace
        world, listeners, part, _ = self.build(mode="soul")
        handler = dict(((method, path), fn) for method, path, fn in part["routes"])[("POST", "/stage-search")]
        asyncio.run(part["startup"][0](None))

        async def post(body):
            async def json():
                return body
            return await handler(SimpleNamespace(json=json))
        status, answer = asyncio.run(post({"mode": "soul", "colours": ["green", "blue"]}))
        self.assertEqual(status, 200)
        soul = answer["modes"]["soul"]
        self.assertEqual(soul["colours"], ["green", "blue"])
        self.assertTrue(all(rules.row(TABLE, n)["soul_colour"] in ("green", "blue")
                            for n in soul["candidates"]))
        self.assertIsNotNone(soul["search"], "a new search started")
        self.assertEqual(asyncio.run(post({"mode": "soul", "colours": []}))[0], 400)
        self.assertEqual(asyncio.run(post({"mode": "soul", "colours": ["pink"]}))[0], 400)


class ColourTransactions(Feature):
    def post(self, part, body):
        import asyncio
        from types import SimpleNamespace
        handler = next(fn for method, path, fn in part['routes'] if method == 'POST')
        async def payload():
            return body
        return asyncio.run(handler(SimpleNamespace(json=payload)))

    def test_invalid_auto_cannot_mutate_colours_or_stage(self):
        world, _, part, _ = self.build(mode='soul')
        before = part['api']['state']()
        stages = dict(world['stages'])
        code, _ = self.post(part, {'mode': 'soul', 'colours': ['blue'], 'auto': 'no'})
        self.assertEqual(code, 400)
        self.assertEqual(part['api']['state'](), before)
        self.assertEqual(world['stages'], stages)

    def test_disabling_with_new_colours_never_moves_the_stage(self):
        world, _, part, _ = self.build(mode='soul')
        before = dict(world['stages'])
        code, answer = self.post(part, {'mode': 'soul', 'auto': False, 'colours': ['blue']})
        self.assertEqual(code, 200)
        self.assertFalse(answer['modes']['soul']['auto'])
        self.assertEqual(world['stages'], before)

    def test_soul_colour_change_discards_incompatible_rates_and_baseline(self):
        world, listeners, part, _ = self.build(auto=False, mode='soul')
        self.verify(world, listeners)
        self.farm_hour(world, listeners, 1200)
        self.farm_hour(world, listeners, 1200, hours=0.5)
        self.assertTrue(self.measures(part, 'soul'))
        code, answer = self.post(part, {'mode': 'soul', 'colours': ['red', 'green']})
        self.assertEqual(code, 200)
        soul = answer['modes']['soul']
        self.assertEqual(soul['measures'], {})
        self.assertEqual(soul['counted'], 0)
        self.verify(world, listeners)
        self.farm_hour(world, listeners, 1200)
        self.assertAlmostEqual(self.measures(part, 'soul')['1069']['rate'], 2400)

    def test_disabling_auto_is_saved_even_without_following(self):
        # Store registration snapshots must reflect a POST even when follow
        # does nothing because auto is off.
        world, _, part, _ = self.build()
        code, answer = self.post(part, {'auto': False})
        self.assertEqual(code, 200)
        self.assertFalse(answer['modes']['mpw18']['auto'])


class CleanContext(unittest.TestCase):
    """2026-12-11 21:13: stage 1129 measured inside the watchdog's re-equip;
    the next stage was set from that task, and the mode's switch inherited
    the repair's transaction guard: « Requested configuration unverified »
    for good. The next stage is set on the loop's next turn, in a clean
    context, and the mode spawns its change in a clean context too."""

    def test_the_next_stage_is_set_outside_the_readers_context(self):
        import asyncio
        import contextvars
        guard = contextvars.ContextVar("guard", default=None)
        case = Feature()
        world, listeners, part, _ = case.build()
        seen = []
        original = None

        async def scenario():
            await part["startup"][0](None)
            case.verify(world, listeners)
            listeners["change"].append(lambda *args: seen.append(guard.get()))
            world["now"] += 1
            token = guard.set("watchdog repair")
            try:
                case.farm_hour(world, listeners, 12)
            finally:
                guard.reset(token)
            await asyncio.sleep(0)
            await asyncio.sleep(0)
        asyncio.run(scenario())
        self.assertTrue(seen, "the next stage was set")
        self.assertEqual(seen, [None] * len(seen), "never inside the reader's context")

    def test_the_mode_spawns_its_change_in_a_clean_context(self):
        with open(os.path.join(HERE, "features", "mode.py")) as f:
            source = f.read()
        body = source[source.index("    def replace_change(start):"):source.index("    async def enter(name")]
        self.assertIn("contextvars.Context().run(ports.spawn, start())", body)
        self.assertIn("contextvars.Context().run(ports.spawn, replace())", body)
        self.assertNotIn("ports.spawn(start())", body)


if __name__ == "__main__":
    unittest.main()
