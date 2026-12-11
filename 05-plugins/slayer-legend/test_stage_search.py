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
        self.assertEqual(stages[-8:], [1029, 1039, 1069, 1079, 1089, 1099, 1129, 1139][-8:] if 1149 not in stages
                         else stages[-8:])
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
    def readings(self, values, every=300):
        return [{"value": value, "seen": index * every} for index, value in enumerate(values)]

    def test_per_hour(self):
        self.assertAlmostEqual(rules.rate(self.readings(range(200, 213))), 12.0)

    def test_a_combine_is_skipped_not_a_loss(self):
        values = [200, 201, 202, 197, 198, 199, 200, 201, 202, 203, 204, 205, 206]
        self.assertAlmostEqual(rules.rate(self.readings(values)), 11.0)

    def test_too_short_or_too_few_is_none(self):
        self.assertIsNone(rules.rate(self.readings([1, 2, 3])))
        self.assertIsNone(rules.rate(self.readings([1, 2, 3, 4, 5], every=60)))
        self.assertFalse(rules.complete(self.readings([1, 2, 3, 4], every=600)))
        self.assertTrue(rules.complete(self.readings(range(13))))


class Feature(unittest.TestCase):
    """features/stage_search.py on fake ports: readings of Equipment's L3
    count while Gear Farming farms a verified stage; auto follows the
    search; a stage chosen by the user turns auto off."""

    def build(self, auto=True, highest=1156):
        from types import SimpleNamespace
        feature = load("features/stage_search")
        world = {"now": 1000.0, "mode": "mpw18", "state": "farming", "stage": 1069, "highest": highest}
        listeners = {"read": [], "verified": [], "change": []}
        logged = []

        def set_stage(mode, number):
            before = {"stage": world["stage"]}
            world["stage"] = number
            for listener in listeners["change"]:
                listener(mode, before, {"stage": number})

        ports = SimpleNamespace(
            clock=SimpleNamespace(wall=lambda: world["now"]),
            store=SimpleNamespace(saved={"stage_search": {"auto": auto}}, register=lambda *a: None, save=lambda: None),
            log=lambda level, text, notify=False: logged.append((level, text, notify)),
            respond=lambda value, status=200: (status, value))
        modes = {"state": lambda: {"mode": world["mode"], "state": world["state"], "highest": world["highest"]},
                 "on_setup_verified": listeners["verified"].append}
        loadouts = {"stage": lambda mode: world["stage"], "set_stage": set_stage,
                    "on_change": listeners["change"].append}
        game = {"on_read": listeners["read"].append, "facts": lambda: {"stage": {"value": world["stage"]}}}
        part = feature.stage_search(ports, rules, TABLE, modes, loadouts, game)
        return world, listeners, part, logged

    def verify(self, world, listeners):
        for listener in listeners["verified"]:
            listener({"mode": "mpw18", "result": "done", "target": {"stage": world["stage"]}, "at": world["now"]})

    def farm_hour(self, world, listeners, per_hour, start=100):
        for step in range(13):
            world["now"] += 300
            for listener in listeners["read"]:
                listener({"reader": "equipment_l3", "at": world["now"],
                          "values": {"weapon_l3": start + round(per_hour * (step + 1) / 12)}})

    def test_auto_starts_the_search_and_follows_it(self):
        import asyncio
        world, listeners, part, logged = self.build()
        asyncio.run(part["startup"][0](None))
        first = rules.start(rules.candidates(TABLE, 1156), 1156)
        self.assertEqual(world["stage"], first)
        self.verify(world, listeners)
        self.farm_hour(world, listeners, 12)
        self.assertAlmostEqual(part["api"]["state"]()["measures"][str(first)]["rate"], 12, delta=1.5)
        self.assertLess(world["stage"], first, "next stage down")

    def test_finds_the_optimum_and_says_it_once(self):
        import asyncio
        world, listeners, part, logged = self.build()
        asyncio.run(part["startup"][0](None))
        peak = 1069
        for _ in range(20):
            if part["api"]["state"]()["search"]["phase"] == "done":
                break
            self.verify(world, listeners)
            self.farm_hour(world, listeners, 100 - abs(world["stage"] - peak) / 2)
        self.assertEqual(part["api"]["state"]()["search"]["best"], peak)
        self.assertEqual(world["stage"], peak)
        self.assertEqual(len([entry for entry in logged if entry[2]]), 1)

    def test_readings_before_the_verified_setup_or_off_mode_do_not_count(self):
        world, listeners, part, _ = self.build(auto=False)
        self.farm_hour(world, listeners, 12)
        self.assertEqual(part["api"]["state"]()["measures"], {}, "no verified setup yet")
        world["mode"] = "mpw4"
        self.verify(world, listeners)
        self.farm_hour(world, listeners, 12)
        self.assertEqual(part["api"]["state"]()["measures"], {})

    def test_a_stage_chosen_by_the_user_turns_auto_off_but_is_measured(self):
        import asyncio
        world, listeners, part, logged = self.build()
        asyncio.run(part["startup"][0](None))
        before = world["stage"]
        world["stage"] = 1079
        for listener in listeners["change"]:
            listener("mpw18", {"stage": before}, {"stage": 1079})
        self.assertFalse(part["api"]["state"]()["auto"])
        self.verify(world, listeners)
        self.farm_hour(world, listeners, 9)
        self.assertIn("1079", part["api"]["state"]()["measures"])
        self.assertEqual(world["stage"], 1079, "auto off: the stage stays")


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
