"""Bounded resource visits with actual navigation guard and ownership ports.
Scene readers are explicit test doubles, never production calibration proof.
"""
import asyncio
import copy
import importlib.util
import json
from pathlib import Path
from types import SimpleNamespace as NS
import unittest
from unittest.mock import patch

HERE = Path(__file__).parent


def load(name):
    spec = importlib.util.spec_from_file_location("refresh_" + name.replace("/", "_"), HERE / f"{name}.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


feature = load("features/resource_refresh")
rules = load("features/resource_refresh_rules")
nav = load("nav")
port_module = load("features/ports")
scroll_module = load("scrolling")
REGISTRY = json.loads((HERE / "screen_registry.json").read_text())


class AccessoryRoute(unittest.TestCase):
    def test_authorized_visit_can_leave_parking_without_invalidating_itself(self):
        mode = {'mode': 'soul', 'state': 'farming', 'configured': True,
                'setup_checklist': {'done': 7, 'total': 9, 'items': [
                    {'id': 'stage', 'state': 'done'}, {'id': 'preset', 'state': 'done'},
                    {'id': 'engraving', 'state': 'done'}, {'id': 'locks', 'state': 'done'},
                    {'id': 'park', 'state': 'pending'}, {'id': 'final', 'state': 'pending'}]}}
        self.assertFalse(rules.eligible(mode, True))
        self.assertTrue(rules.eligible(mode, True, in_visit=True))
        for state in ('pending', 'blocked'):
            mode['setup_checklist']['items'][0]['state'] = state
            self.assertFalse(rules.eligible(mode, True, in_visit=True))
        mode['setup_checklist']['items'][0]['state'] = 'done'
        mode['setup_checklist']['items'][-2]['state'] = 'blocked'
        self.assertFalse(rules.eligible(mode, True, in_visit=True))

    def test_real_selected_singular_accessory_is_a_refresh_destination(self):
        screens = load("screens")
        fixtures = load("test_fixtures")
        shot = fixtures.screen("battle_emerald", "equipment_accessory_selected_live_480")
        seen = screens.look(shot)
        self.assertTrue(screens.equipment_accessories_tab(shot))
        self.assertEqual(seen["screen"], "battle")
        self.assertIn("equipment_accessories", seen["overlays"])
        self.assertNotIn("equipment_weapon", seen["overlays"])
        self.assertFalse(screens.character_enhance(shot))
        route = next(move for move in nav.connections("equipment_weapon") if move["id"] == "accessories")
        self.assertEqual(route["to"], "equipment_accessories")
        self.assertIsNone(nav.guard("equipment_weapon", "accessories", *route["tap"]))

    def test_current_singular_label_and_legacy_plural_are_recognised(self):
        screens = load("screens")
        fixtures = load("test_fixtures")
        current = fixtures.screen("equipment_accessory_label_live_480")
        legacy = fixtures.screen("equipment_l3_accessories_tabs")
        self.assertTrue(screens.equipment_accessories_label(current))
        self.assertTrue(screens.equipment_accessories_label(legacy))
        self.assertFalse(screens.equipment_accessories_label((480,1040,bytes(480*1040*3))))
        self.assertFalse(screens.equipment_accessories_tab(fixtures.screen("equipment_l3_weapon_tabs")), "visible unselected label never authorises Accessories")
        self.assertFalse(screens.equipment_accessories_tab(current), "label alone is not selected-tab proof")

class ResourcePriority(unittest.TestCase):
    def test_optional_visits_wait_for_complete_mode_setup(self):
        mode = {'mode': 'soul', 'state': 'farming', 'configured': True,
                'setup_checklist': {'done': 8, 'total': 9}}
        self.assertFalse(rules.eligible(mode, True))
        mode['setup_checklist']['done'] = 9
        self.assertTrue(rules.eligible(mode, True))

    def test_never_read_then_unverified_then_oldest_with_zero_kept_as_known(self):
        facts = {field: {"value": 0, "seen": 99, "verified": True}
                 for field in rules.RESOURCE_FIELDS + rules.EXTRA_FIELDS}
        facts.pop("cubes")
        facts["soul_white"].update(verified=False, seen=98)
        facts["weapon_l3"]["seen"] = 10
        order = rules.priority(facts, {})
        self.assertEqual(order[:3], ["cubes", "soul_white", "weapon_l3"])
        self.assertNotEqual(order[0], "diamond", "a real zero is a known value")

    def test_unsupported_catalogue_never_authorizes_a_route(self):
        missing = rules.unsupported()
        self.assertEqual(len(missing), 13)
        self.assertTrue(all(row["reason"] in ("reader_not_calibrated", "route_not_supervised") and row["navigation_allowed"] is False
                            for row in missing))
        self.assertIn("feather_black", {row["field"] for row in missing})


class ResourceRefresh(unittest.IsolatedAsyncioTestCase):
    def build(self, *, gate=True, start="soul_weapon", zero=False, unread_cube=False, unread_l3=False, verified=True):
        model = {"screen": start, "position": {"equipment_weapon": 0, "equipment_accessories": 0},
                 "now": 100.0, "input": None, "recovery": None, "enabled": True,
                 "mode": {"mode": "mpw18", "configured": True, "state": "farming", "setup": False, "hold": None}}
        model["loadout"] = {"stage": 920, "preset": "I", "soul_weapon": "test"}
        inputs, captures, observed, intents = [], [], [], []
        hooks = {"input": lambda *args: None, "scan": lambda *args: None, "rate": None,
                 "observed_at": [], "inspect_safe": True, "rates": {"weapon_l3": 1.0, "accessory_l3": 1.0}}
        refresh_ref = {}

        async def adb(*args, **kwargs):
            if args[:2] == ("shell", "dumpsys"):
                return 0, "mCurrentFocus com.gear2.growslayer"
            if args[:2] != ("shell", "input"):
                raise AssertionError(args)
            source = model["screen"]
            if args[2] == "tap":
                point = (int(args[3]) / 480, int(args[4]) / 1040)
                found = next(m for m in nav.connections(source) if m.get("tap") and not m.get("forbidden")
                             and abs(m["tap"][0] - point[0]) < .005 and abs(m["tap"][1] - point[1]) < .005)
                model["screen"] = found["to"]
                action = found["id"]
            elif args[2] == "swipe":
                action = "back" if int(args[4]) < int(args[6]) else "forward"
                delta = -1 if action == "back" else 1
                model["position"][source] = max(0, min(2, model["position"][source] + delta))
            else:
                raise AssertionError(args)
            inputs.append((source, action))
            if refresh_ref:
                intents.append(refresh_ref["api"]["intention"]())
            hooks["input"](source, action)
            return 0, ""

        async def capture(max_age=0):
            shot = (480, 1040, copy.deepcopy({"screen": model["screen"], "position": model["position"]}))
            captures.append(shot)
            return shot

        async def analyse(fn, *args):
            return fn(*args)

        async def sleep(seconds):
            model["now"] += seconds

        ports = port_module.build(NS(id="refresh-test", adb=adb, screenshot=capture, analyse=analyse,
                                     screenshot_time=lambda shot: model["now"],
                                     json=lambda value: value, last_input=lambda: model["input"],
                                     log=lambda *args, **kwargs: None), nav)
        clock = NS(wall=lambda: model["now"], monotonic=lambda: model["now"], sleep=sleep)
        ports.clock = ports.lease.clock = clock
        ports.store.saved["resource_refresh"] = {"supervised_verified": verified}
        ports.enabled = lambda: model["enabled"]

        def look(shot):
            screen = shot[2]["screen"]
            if screen == "unknown":
                return {"screen": "unknown", "overlays": [], "plain": False}
            return {"screen": "battle", "overlays": [] if screen == "battle" else ["panel", screen],
                    "plain": screen == "battle"}

        def count(shot):
            screen = shot[2]["screen"]
            blocked = unread_l3 is True or unread_l3 == screen
            return (0 if zero else 3) if not blocked and shot[2]["position"].get(screen) == 1 else None

        equipment = NS(INSPECT_LEARNED=gate, SCROLL_LEARNED=gate,
                       inspect_weapon_safe=lambda shot: hooks["inspect_safe"] and shot[2]["screen"] == "equipment_weapon",
                       scroll_safe=lambda shot, tab: shot[2]["screen"] == "equipment_" + tab,
                       read=count)
        equipment.card_visible = lambda shot: shot[2]["position"].get(shot[2]["screen"]) == 1
        equipment.scroll_safe = lambda shot, tab: shot[2]["screen"] == (
            "equipment_weapon" if tab == "weapon" else "equipment_accessories")
        screens = NS(REGISTRY={name: {"status": "registered", "fixtures": ["test-double"]}
                               for name in rules.REQUIRED_SCREENS}, TREE=REGISTRY["tree"], look=look)
        scrolling = NS(SWIPE_MS=900, SETTLE=.8, MOVED=.04, swipe_of=scroll_module.swipe_of,
                       moved=lambda a, b, rect: int(a[2]["position"] != b[2]["position"]))
        weapon = NS(tab=lambda shot: "weapon" if shot[2]["screen"] == "equipment_weapon" else None)

        async def scan(shot, force):
            screen = shot[2]["screen"]
            values = {"gold_place": ("battle", [[True]]),
                      "gold": {"value": 0 if zero else 500, "text": "0" if zero else "500"},
                      "emerald": {"value": 1, "text": "1"}, "diamond": {"value": 2, "text": "2"}}
            if screen == "soul_weapon":
                values["souls"] = {colour: {"value": 0 if zero else 4, "text": "0" if zero else "4"}
                                    for colour in ("green", "blue", "red", "white")}
            if screen == "weapon_detail" and not unread_cube:
                values["cubes"] = {"value": 1200, "text": "1,200"}
            if screen in ("equipment_weapon", "equipment_accessories"):
                values["weapon_l3" if screen == "equipment_weapon" else "accessory_l3"] = count(shot)
            hooks["scan"](screen)
            return values

        ports.game = {"scan": scan}
        def observe_resources(shot, readings, captured_at):
            observed.append((shot, readings))
            hooks["observed_at"].append(captured_at)

        gold = {"observe_resources": observe_resources, "current": lambda: None,
                "resources": lambda: {"cubes": {"rate": hooks["rate"]},
                                      **{field: {"rate": rate} for field, rate in hooks["rates"].items()}}}
        hooks["gold"] = gold
        hooks["screens"] = screens
        farming = {"soul_weapon_switch": lambda: "real", "soul_weapon_state": lambda: {"recovery": model["recovery"]}}
        part = feature.resource_refresh(ports, screens, nav, equipment, weapon, scrolling,
                                       {"state": lambda: model["mode"]}, farming, gold, rules,
                                       loadout=lambda name: model["loadout"])
        refresh_ref.update(part)
        hooks["supervised_handler"] = next(handler for method, path, handler in part["routes"] if method == "POST")
        return model, inputs, captures, observed, intents, hooks, ports, part["api"]

    async def test_soul_snapshot_requires_real_equipment_close_and_reopen(self):
        model, inputs, captures, observed, intents, hooks, ports, api = self.build()
        snapshots = []
        hooks['gold']['observe_souls_snapshot'] = lambda shot, readings, at: snapshots.append((shot[2]['screen'], at))
        hooks['screens'].open_tab = lambda shot: (.41, 'equipment_weapon') if shot[2]['screen'] == 'equipment_weapon' else None
        hooks['screens'].TAB_TAP_Y = .966
        result = await api['tick']()
        self.assertEqual(inputs[:3], [('soul_weapon', 'close'), ('equipment_weapon', 'close_tab'), ('battle', 'menu_equipment')])
        self.assertEqual(len(snapshots), 1)
        self.assertEqual(snapshots[0][0], 'soul_weapon')
        self.assertEqual(model['screen'], 'soul_weapon')
        self.assertFalse(result['active'])

    async def test_failed_setup_never_gives_resource_visits_priority_over_repair(self):
        for state in ('failed', 'idle', 'plan'):
            with self.subTest(state=state):
                model, inputs, captures, observed, intents, hooks, ports, api = self.build()
                model['mode']['state'] = state
                # A historical complete engraving does not prove the current
                # setup after a launch or failed mode entry.
                model['recovery'] = {'required': False, 'verified': True,
                                     'completion_verified': True, 'locks_verified': True}
                await api['tick']()
                self.assertEqual(inputs, [])
                self.assertEqual(captures, [])
                self.assertIsNone(ports.lease.state())

    async def test_new_setup_failure_stops_an_existing_resource_visit(self):
        model, inputs, captures, observed, intents, hooks, ports, api = self.build()
        def fail_setup(*args):
            model['mode']['state'] = 'failed'
        hooks['input'] = fail_setup
        result = await api['tick']()
        self.assertEqual(result['result'], 'interrupted')
        self.assertEqual(len(inputs), 1, 'the repair gets control before another resource gesture')
        self.assertIsNone(ports.lease.state())

    async def test_all_three_farming_modes_read_all_calibrated_resources_and_return(self):
        for mode in ("soul", "mpw18", "mpw4"):
            model, inputs, captures, observed, intents, hooks, ports, api = self.build()
            model["mode"]["mode"] = mode
            result = await api["tick"]()
            self.assertEqual(result["result"], "complete")
            self.assertTrue(set(rules.RESOURCE_FIELDS).issubset(result["read"]))
            self.assertEqual(model["screen"], "soul_weapon")
            self.assertEqual(len(result["unsupported"]), 13)
            self.assertFalse(result["coverage_complete"], "uncalibrated resources stay explicit")
            self.assertFalse(any(action in ("equip", "enhance", "auto", "obtain") for _, action in inputs))

    async def test_budget_deferred_cube_precedes_frequently_unverified_weapon_next_visit(self):
        model, inputs, captures, observed, intents, hooks, ports, api = self.build()
        model["mode"]["mode"] = "soul"  # Gear Farming reads L3 weapons first (test below)
        ports.game["facts"] = lambda: {
            **{field: {"value": 1, "seen": 90, "verified": True} for field in rules.RESOURCE_FIELDS},
            "weapon_l3": {"value": 1, "seen": 95, "verified": False},
            "accessory_l3": {"value": 1, "seen": 96, "verified": False},
        }
        with patch.object(rules, "RETURN_RESERVE", 58):
            first = await api["tick"]()
        self.assertIn("cubes", first["deferred_groups"])
        self.assertEqual(first["phase_outcomes"]["cubes"]["result"], "budget_deferred")
        self.assertEqual(model["screen"], "soul_weapon")
        self.assertNotIn(("equipment_weapon", "inspect_weapon"), inputs)
        model["now"] = first["next_at"] + 1
        before = len(inputs)
        second = await api["tick"]()
        visit = inputs[before:]
        self.assertIn(("equipment_weapon", "inspect_weapon"), visit)
        order = list(second["phase_outcomes"])
        self.assertLess(order.index("cubes"), order.index("weapon_l3"))
        self.assertEqual(second["phase_outcomes"]["cubes"]["result"], "observed")
        self.assertNotIn("cubes", second["deferred_groups"])
        self.assertEqual(model["screen"], "soul_weapon")

    async def test_gear_farming_reads_the_l3_weapons_first_even_short_of_time(self):
        # 2026-12-11: Gear Farming's automatic stage measures L3 weapons per
        # hour; every visit deferred that count for the time budget.
        model, inputs, captures, observed, intents, hooks, ports, api = self.build()
        ports.game["facts"] = lambda: {
            **{field: {"value": 1, "seen": 90, "verified": True} for field in rules.RESOURCE_FIELDS},
            "weapon_l3": {"value": 1, "seen": 95, "verified": False},
        }
        with patch.object(rules, "RETURN_RESERVE", 58):
            result = await api["tick"]()
        self.assertEqual(list(result["phase_outcomes"])[0], "weapon_l3")
        self.assertEqual(result["phase_outcomes"]["weapon_l3"]["result"], "observed")
        self.assertEqual(model["screen"], "soul_weapon")

    async def test_unread_cube_is_reported_distinctly_from_a_budget_skip(self):
        model, inputs, captures, observed, intents, hooks, ports, api = self.build(unread_cube=True)
        result = await api["tick"]()
        self.assertEqual(result["phase_outcomes"]["cubes"]["result"], "unread")
        self.assertIn("cubes unread", result["phase_outcomes"]["cubes"]["reason"])
        self.assertNotIn("cubes", result["deferred_groups"])
        self.assertEqual(model["screen"], "soul_weapon")

    async def test_never_read_accessory_precedes_historically_observed_cubes(self):
        model, inputs, captures, observed, intents, hooks, ports, api = self.build()
        ports.game["facts"] = lambda: {field: {"value": 1, "seen": 90, "verified": True}
                                      for field in rules.RESOURCE_FIELDS + ("weapon_l3",)}
        result = await api["tick"]()
        self.assertEqual(result["priority"][0], "accessory_l3")
        self.assertLess(inputs.index(("equipment_weapon", "accessories")), inputs.index(("equipment_weapon", "inspect_weapon")))
        self.assertEqual(model["screen"], "soul_weapon")

    async def test_loadout_change_during_ocr_stops_without_a_cleanup_gesture(self):
        model, inputs, captures, observed, intents, hooks, ports, api = self.build()
        def changed(screen):
            if screen == "weapon_detail":
                model["loadout"]["preset"] = "II"
        hooks["scan"] = changed
        result = await api["tick"]()
        self.assertEqual(result["result"], "interrupted")
        self.assertEqual(inputs[-1], ("equipment_weapon", "inspect_weapon"))
        self.assertEqual(model["screen"], "weapon_detail")
        self.assertNotIn("cubes", result["read"])

    async def test_one_unread_soul_does_not_erase_other_colours_or_skip_safe_return(self):
        model, inputs, captures, observed, intents, hooks, ports, api = self.build()
        original = ports.game["scan"]
        async def missing_white(shot, force):
            values = await original(shot, force)
            if "souls" in values:
                values["souls"].pop("white", None)
            return values
        ports.game["scan"] = missing_white
        result = await api["tick"]()
        self.assertEqual(result["result"], "partial")
        self.assertEqual(result["missing"], ["soul_white"])
        self.assertIn("soul_green", result["read"])
        self.assertNotIn("soul_white", result["read"])
        self.assertEqual(model["screen"], "soul_weapon")

    async def test_cube_opening_frame_retries_fresh_popup_before_measuring(self):
        model, inputs, captures, observed, intents, hooks, ports, api = self.build()
        original = ports.game["scan"]
        attempts = []

        async def opening(shot, force):
            values = await original(shot, force)
            if shot[2]["screen"] == "weapon_detail":
                attempts.append(shot)
                if len(attempts) == 1:
                    values.pop("cubes", None)
            return values

        ports.game["scan"] = opening
        result = await api["tick"]()
        self.assertEqual(result["result"], "complete")
        self.assertEqual(len(attempts), 3)  # opening, baseline, later slope sample
        self.assertIsNot(attempts[0], attempts[1])
        self.assertEqual(sum(action == "inspect_weapon" for _, action in inputs), 1)

    async def test_unread_l3_does_not_scroll_past_the_visible_target(self):
        model, inputs, captures, observed, intents, hooks, ports, api = self.build(unread_l3=True)
        model["mode"]["mode"] = "soul"  # Gear Farming reads L3 weapons first (test below)
        result = await api["tick"]()
        self.assertEqual(result["result"], "partial")
        self.assertEqual(set(result["missing"]), {"weapon_l3", "accessory_l3"})
        for screen in ("equipment_weapon", "equipment_accessories"):
            self.assertEqual(inputs.count((screen, "forward")), 1)
            self.assertEqual(model["position"][screen], 1)
        self.assertEqual(model["screen"], "soul_weapon")

    async def test_cube_waits_for_the_next_real_counter_change(self):
        model, inputs, captures, observed, intents, hooks, ports, api = self.build()
        original = ports.game["scan"]
        first = None
        attempts = []

        async def next_amount(shot, force):
            nonlocal first
            values = await original(shot, force)
            if shot[2]["screen"] == "weapon_detail":
                first = model["now"] if first is None else first
                attempts.append(model["now"])
                if model["now"] - first < 5:
                    values.pop("cubes", None)
            return values

        ports.game["scan"] = next_amount
        result = await api["tick"]()
        self.assertEqual(result["result"], "complete")
        self.assertGreaterEqual(attempts[-2] - first, 5)
        self.assertLessEqual(attempts[-2] - first, rules.CUBE_READ_WAIT)
        self.assertEqual(sum(action == "inspect_weapon" for _, action in inputs), 1)
        self.assertEqual(model["screen"], "soul_weapon")

    async def test_input_during_cube_retry_stops_without_closing_user_screen(self):
        model, inputs, captures, observed, intents, hooks, ports, api = self.build(unread_cube=True)

        def input_after_unread(screen):
            if screen == "weapon_detail":
                model["input"] = {"monotonic": model["now"], "wall": model["now"]}

        hooks["scan"] = input_after_unread
        result = await api["tick"]()
        self.assertEqual(result["result"], "interrupted")
        self.assertEqual(model["screen"], "weapon_detail")
        self.assertEqual(inputs[-1], ("equipment_weapon", "inspect_weapon"))
        self.assertFalse(any(shot[2]["screen"] == "weapon_detail" for shot, row in observed), "input interrupts the popup observation; earlier parked readings remain valid")

    async def test_complete_guarded_circuit_and_valid_zero_returns_to_park(self):
        model, inputs, captures, observed, intents, hooks, ports, api = self.build(zero=True)
        requested = copy.deepcopy(model["mode"])
        result = await api["tick"]()
        self.assertEqual(result["result"], "complete")
        self.assertEqual(model["screen"], "soul_weapon")
        self.assertEqual(model["mode"], requested)
        self.assertEqual(set(result["read"]), set(rules.RESOURCE_FIELDS + rules.EXTRA_FIELDS))
        self.assertEqual(len(observed), 6)
        self.assertTrue(any(row.get("weapon_l3") == 0 for shot, row in observed))
        self.assertTrue(all(intent["kind"] == "resource_refresh" and not intent["route_known"] for intent in intents))
        self.assertFalse(result["active"])
        self.assertIsNone(result["intention"])
        self.assertIsNone(ports.lease.state())
        before = list(inputs)
        await api["tick"]()
        self.assertEqual(inputs, before, "completed visits wait their refresh interval")

    async def test_missing_calibration_blocks_before_any_capture_or_input(self):
        model, inputs, captures, observed, intents, hooks, ports, api = self.build(gate=False)
        result = await api["tick"]()
        self.assertEqual(result["result"], "blocked")
        self.assertIn("inspect_weapon_safe", result["missing"])
        self.assertEqual((inputs, captures), ([], []))

    async def test_user_input_stops_without_a_cleanup_gesture(self):
        model, inputs, captures, observed, intents, hooks, ports, api = self.build()
        def interrupt(source, action):
            if action == "inspect_weapon":
                model["input"] = {"monotonic": model["now"] + .001, "wall": model["now"]}
        hooks["input"] = interrupt
        result = await api["tick"]()
        self.assertEqual(result["result"], "interrupted")
        self.assertEqual(inputs[-1], ("equipment_weapon", "inspect_weapon"))
        self.assertEqual(model["screen"], "weapon_detail")
        self.assertIsNone(ports.lease.state())

    async def test_new_mode_stops_route_without_changing_the_instruction(self):
        model, inputs, captures, observed, intents, hooks, ports, api = self.build()
        hooks["input"] = lambda *args: model["mode"].update(mode="free")
        result = await api["tick"]()
        self.assertEqual(result["result"], "interrupted")
        self.assertEqual(len(inputs), 1)
        self.assertEqual(model["mode"]["mode"], "free")

    async def test_unread_cube_closes_only_known_popup_and_returns_to_park(self):
        model, inputs, captures, observed, intents, hooks, ports, api = self.build(unread_cube=True)
        result = await api["tick"]()
        self.assertEqual(result["result"], "partial")
        self.assertEqual(model["screen"], "soul_weapon")
        self.assertEqual(set(result["read"]), set(rules.RESOURCE_FIELDS + rules.EXTRA_FIELDS) - {"cubes"})
        self.assertEqual(result["missing"], ["cubes"])
        self.assertIn(("weapon_detail", "close"), inputs)

    async def test_unread_l3_stops_at_boundary_and_never_invents_zero(self):
        model, inputs, captures, observed, intents, hooks, ports, api = self.build(unread_l3=True)
        result = await api["tick"]()
        self.assertEqual(result["result"], "partial")
        self.assertNotIn("weapon_l3", result["read"])
        self.assertEqual(model["screen"], "soul_weapon")
        self.assertLessEqual(len([i for i in inputs if i[1] == "forward"]), rules.MOST_SCROLLS * 2)

    async def test_unread_weapon_does_not_suppress_accessories(self):
        model, inputs, captures, observed, intents, hooks, ports, api = self.build(unread_l3="equipment_weapon")
        result = await api["tick"]()
        self.assertEqual(result["result"], "partial")
        self.assertEqual(result["missing"], ["weapon_l3"])
        self.assertIn("accessory_l3", result["read"])
        self.assertEqual(model["screen"], "soul_weapon")

    async def test_failure_on_known_accessories_uses_only_the_guarded_return_to_park(self):
        model, inputs, captures, observed, intents, hooks, ports, api = self.build()
        def unavailable(screen):
            if screen == 'equipment_accessories':
                raise RuntimeError('counter reader unavailable')
        hooks['scan'] = unavailable
        result = await api['tick']()
        self.assertEqual(result['result'], 'failed')
        self.assertEqual(model['screen'], 'soul_weapon')
        self.assertEqual(inputs[-2:], [('equipment_accessories', 'weapon'), ('equipment_weapon', 'soul_weapon')])

    async def test_changed_screen_is_not_swallowed_as_an_unread_number(self):
        model, inputs, captures, observed, intents, hooks, ports, api = self.build(unread_cube=True)
        def change(screen):
            if screen == "weapon_detail":
                model["screen"] = "unknown"
        hooks["scan"] = change
        result = await api["tick"]()
        self.assertEqual(result["result"], "failed")
        self.assertNotIn(("equipment_weapon", "accessories"), inputs)
        self.assertEqual(model["screen"], "unknown")

    async def test_each_cube_visit_measures_twice_even_with_an_old_global_rate(self):
        for rate, expected in ((None, 2), (1.0, 2)):
            model, inputs, captures, observed, intents, hooks, ports, api = self.build()
            hooks["rate"] = rate
            original_mode = copy.deepcopy(model["mode"])
            holders = []
            hooks["scan"] = lambda screen: holders.append(ports.lease.state()["holder"])
            result = await api["tick"]()
            self.assertEqual(model["mode"], original_mode)
            self.assertEqual(set(holders), {rules.HOLDER})
            self.assertEqual(result["result"], "complete")
            self.assertEqual(len([r for shot, r in observed if "cubes" in r]), expected)
            self.assertLess(model["now"], 100 + rules.DEADLINE)
            times = [at for at, (_, row) in zip(hooks["observed_at"], observed) if row.get("cubes") is not None]
            self.assertGreaterEqual(times[1] - times[0], 10)
            self.assertEqual(model["screen"], "soul_weapon")
            self.assertIsNone(ports.lease.state())

    async def test_cube_second_observation_yields_to_return_budget_then_is_prioritized(self):
        model, inputs, captures, observed, intents, hooks, ports, api = self.build()
        model["mode"]["mode"] = "soul"  # Gear Farming reads L3 weapons first (test below)
        hooks["rate"] = 123.0
        with patch.object(rules, "DEADLINE", 24):
            first = await api["tick"]()
        self.assertEqual(len([row for _, row in observed if row.get("cubes") is not None]), 1)
        self.assertEqual(first["phase_outcomes"]["cubes"]["result"], "baseline_only")
        self.assertIn("cubes", first["deferred_groups"])
        self.assertLess(model["now"], 124)
        self.assertEqual(model["screen"], "soul_weapon")
        model["now"] = first["next_at"] + 1
        second = await api["tick"]()
        self.assertEqual(list(second["phase_outcomes"])[0], "cubes")
        self.assertEqual(second["phase_outcomes"]["cubes"]["result"], "observed")
        self.assertNotIn("cubes", second["deferred_groups"])
        self.assertEqual(model["screen"], "soul_weapon")

    async def test_a_slow_visit_out_of_time_returns_to_the_soul_weapon_screen(self):
        # 2026-11-22: at about 11 fps every visit ran out of time inside
        # Equipment and stopped there, 93 times; the game was left off its
        # parking screen. Captures of 5 to 8 s each.
        for cost in (5, 6, 8):
            model, inputs, captures, observed, intents, hooks, ports, api = self.build()
            capture = ports.capture

            async def slow(max_age=0):
                model["now"] += cost
                return await capture(max_age)
            ports.capture = slow
            result = await api["tick"]()
            self.assertIn(result["result"], ("partial", "complete"), (cost, result["reason_t"]))
            self.assertEqual(model["screen"], "soul_weapon", cost)
            self.assertIsNone(ports.lease.state())
            self.assertLess(model["now"], 100 + rules.DEADLINE + rules.RETURN_GRACE + 3 * cost)
            # Whatever was read on the way stays read.
            self.assertIn("gold", result["read"])

    async def test_the_souls_return_never_spends_the_final_return_grace(self):
        # 2026-12-08: about every hour « resource visit exceeded its time
        # budget »: the souls' mid-visit return set the return grace and
        # never cleared it; once spent, the final return stopped too and
        # the visit stayed in Equipment.
        model, inputs, captures, observed, intents, hooks, ports, api = self.build()
        hooks['gold']['observe_souls_snapshot'] = lambda shot, readings, at: None
        hooks['screens'].open_tab = lambda shot: (.41, 'equipment_weapon') if shot[2]['screen'] == 'equipment_weapon' else None
        hooks['screens'].TAB_TAP_Y = .966
        capture, stalled = ports.capture, {"done": False}

        async def slow(max_age=0):
            if model["screen"] == "equipment_accessories" and not stalled["done"]:
                stalled["done"] = True
                model["now"] += rules.RETURN_GRACE + 10
            return await capture(max_age)
        ports.capture = slow
        result = await api["tick"]()
        self.assertTrue(stalled["done"])
        self.assertNotEqual(result["result"], "failed", result["reason_t"])
        self.assertEqual(model["screen"], "soul_weapon")
        self.assertIsNone(ports.lease.state())

    async def test_first_l3_visit_bootstraps_two_exact_observations_within_its_deadline(self):
        model, inputs, captures, observed, intents, hooks, ports, api = self.build()
        hooks["rates"] = {"weapon_l3": None, "accessory_l3": None}
        result = await api["tick"]()
        self.assertEqual(result["result"], "complete")
        self.assertLess(model["now"], 100 + rules.DEADLINE)
        for field in ("weapon_l3", "accessory_l3"):
            positions = [index for index, (_, values) in enumerate(observed) if field in values]
            self.assertEqual(len(positions), 2)
            self.assertGreaterEqual(hooks["observed_at"][positions[1]] - hooks["observed_at"][positions[0]],
                                    rules.BOOTSTRAP_GAP)
        self.assertEqual(model["screen"], "soul_weapon")

    async def test_l3_bootstrap_never_extends_deadline_or_discards_first_baseline(self):
        model, inputs, captures, observed, intents, hooks, ports, api = self.build()
        hooks["rate"] = 1.0
        hooks["rates"] = {"weapon_l3": None, "accessory_l3": None}
        with patch.object(rules, "DEADLINE", 24):
            result = await api["tick"]()
        self.assertEqual(result["result"], "complete")
        self.assertLess(model["now"], 124)
        for field in ("weapon_l3", "accessory_l3"):
            self.assertEqual(len([row for _, row in observed if field in row]), 1)
            self.assertIn(field, result["read"])
        self.assertEqual(model["screen"], "soul_weapon")

    async def test_a_second_unread_l3_keeps_its_first_dated_observation(self):
        model, inputs, captures, observed, intents, hooks, ports, api = self.build()
        hooks["rates"]["weapon_l3"] = None
        original = ports.game["scan"]
        calls = 0
        async def unread_second(shot, force):
            nonlocal calls
            readings = await original(shot, force)
            if "weapon_l3" in readings:
                calls += 1
                if calls >= 2:
                    readings["weapon_l3"] = None
            return readings
        ports.game["scan"] = unread_second
        result = await api["tick"]()
        self.assertEqual(result["result"], "complete")
        self.assertEqual(calls, 4)  # baseline, then three bounded fresh attempts
        positions = [index for index, (_, values) in enumerate(observed) if values.get("weapon_l3") is not None]
        self.assertEqual(len(positions), 1)
        self.assertEqual(result["read"]["weapon_l3"], hooks["observed_at"][positions[0]])
        self.assertEqual(model["screen"], "soul_weapon")

    async def test_failed_inspection_stays_visible_when_autonomous_supervision_gate_runs(self):
        model, inputs, captures, observed, intents, hooks, ports, api = self.build(verified=False)
        hooks["inspect_safe"] = False
        failure = await api["tick"](supervised=True)
        self.assertEqual(failure["result"], "failed")
        self.assertIn("equipment_weapon/inspect_weapon", str(failure["reason_t"]))
        self.assertNotIn(("equipment_weapon", "inspect_weapon"), inputs)
        self.assertFalse(failure["supervised_verified"])
        before = list(inputs)
        for _ in range(3):
            current = await api["tick"]()
            self.assertEqual((current["result"], current["reason_t"]), (failure["result"], failure["reason_t"]))
        self.assertEqual(inputs, before)

    async def test_user_input_after_first_l3_sample_prevents_a_second_observation(self):
        model, inputs, captures, observed, intents, hooks, ports, api = self.build()
        hooks["rates"]["weapon_l3"] = None
        def interrupt(screen):
            if screen == "equipment_weapon":
                model["input"] = {"monotonic": model["now"] + .001, "wall": model["now"]}
        hooks["scan"] = interrupt
        result = await api["tick"]()
        self.assertEqual(result["result"], "interrupted")
        self.assertEqual(len([row for _, row in observed if "weapon_l3" in row]), 0, "an OCR result arriving after input is not accepted")
        self.assertNotIn(("equipment_weapon", "accessories"), inputs)

    async def test_scan_can_evict_capture_metadata_without_losing_acquisition_time(self):
        model, inputs, captures, observed, intents, hooks, ports, api = self.build()
        original_scan = ports.game["scan"]
        acquisition_times = []

        async def scan_with_concurrent_captures(shot, force):
            acquisition_times.append(ports.capture_time(shot))
            # Model the debug stream acquiring four frames while OCR runs.
            model["now"] += .1
            for _ in range(4):
                await ports.capture(max_age=0)
            self.assertIsNone(ports.capture_time(shot))
            return await original_scan(shot, force)

        ports.game["scan"] = scan_with_concurrent_captures
        result = await api["tick"]()
        self.assertEqual(result["result"], "complete")
        self.assertEqual(hooks["observed_at"], acquisition_times)
        self.assertTrue(all(at is not None for at in acquisition_times))
        for field in ("cubes", "weapon_l3", "accessory_l3"):
            indices = [index for index, (_, row) in enumerate(observed) if row.get(field) is not None]
            self.assertEqual(result["read"][field], acquisition_times[indices[-1]])

    async def test_missing_acquisition_time_cannot_report_a_complete_visit(self):
        model, inputs, captures, observed, intents, hooks, ports, api = self.build(verified=False)
        ports.capture_time = lambda shot: None
        result = await api["tick"](supervised=True)
        self.assertEqual(result["result"], "failed")
        self.assertFalse(result["supervised_verified"])
        self.assertEqual(result["read"], {})
        self.assertFalse(any(shot[2]["screen"] == "weapon_detail" for shot, row in observed), "input interrupts the popup observation; earlier parked readings remain valid")

    async def test_user_pause_recovery_and_unconfigured_modes_never_navigate(self):
        for block in ("pause", "recovery", "unconfigured"):
            model, inputs, captures, observed, intents, hooks, ports, api = self.build()
            if block == "pause":
                model["input"] = {"monotonic": model["now"], "wall": model["now"]}
            elif block == "recovery":
                model["recovery"] = {"required": True}
            else:
                model["mode"]["configured"] = False
            await api["tick"]()
            self.assertEqual((inputs, captures), ([], []), block)

    async def test_default_unsupervised_timer_never_captures_or_navigates(self):
        model, inputs, captures, observed, intents, hooks, ports, api = self.build(verified=False)
        state = await api["tick"]()
        self.assertEqual(state["result"], "pending_supervision")
        self.assertFalse(state["supervised_verified"])
        self.assertEqual((inputs, captures), ([], []))

    async def test_verified_supervised_run_can_repeat_before_the_automatic_interval(self):
        model, inputs, captures, observed, intents, hooks, ports, api = self.build(verified=True)
        requested = copy.deepcopy(model["mode"])
        held = []
        hooks["input"] = lambda *args: held.append(ports.lease.state()["holder"])
        first = await api["tick"](supervised=True)
        before = len(inputs)
        self.assertLess(model["now"], first["next_at"])
        second = await api["tick"](supervised=True)
        self.assertGreater(len(inputs), before)
        self.assertEqual(second["result"], "complete")
        self.assertEqual(model["mode"], requested)
        self.assertTrue(held)
        self.assertEqual(set(held), {rules.HOLDER})
        self.assertIsNone(ports.lease.state())

    async def test_explicit_supervised_endpoint_rejects_duplicate_then_accepts_another(self):
        model, inputs, captures, observed, intents, hooks, ports, api = self.build(verified=True)
        ports.respond = lambda body, status=200: (body, status)
        tasks = []
        def spawn(coroutine):
            task = asyncio.create_task(coroutine)
            tasks.append(task)
            return task
        ports.spawn = spawn
        async def json_body(): return {"supervised": True}
        request = NS(json=json_body)
        accepted, code = await hooks["supervised_handler"](request)
        self.assertEqual((accepted["accepted"], code), (True, 200))
        duplicate, code = await hooks["supervised_handler"](request)
        self.assertEqual((duplicate["accepted"], code), (False, 409))
        await tasks[-1]
        accepted, code = await hooks["supervised_handler"](request)
        self.assertEqual((accepted["accepted"], code), (True, 200))
        await tasks[-1]
        self.assertEqual(api["state"]()["result"], "complete")
        self.assertEqual(model["screen"], "soul_weapon")
        self.assertIsNone(ports.lease.state())

    async def test_successful_or_partial_supervised_return_arms_only_future_visits(self):
        for partial in (False, True):
            model, inputs, captures, observed, intents, hooks, ports, api = self.build(verified=False, unread_l3=partial)
            state = await api["tick"](supervised=True)
            self.assertEqual(state["result"], "partial" if partial else "complete")
            self.assertTrue(state["supervised_verified"])
            self.assertEqual(model["screen"], "soul_weapon")
            self.assertTrue(ports.store.sections["resource_refresh"]()["supervised_verified"])
            before = list(inputs)
            await api["tick"]()
            self.assertEqual(inputs, before, "first success does not bypass the interval")

    async def test_failed_or_interrupted_supervision_does_not_arm_automation(self):
        for failure in ("changed", "input"):
            model, inputs, captures, observed, intents, hooks, ports, api = self.build(verified=False)
            def stop(source, action):
                if failure == "input":
                    model["input"] = {"monotonic": model["now"] + .001, "wall": model["now"]}
                else:
                    model["screen"] = "unknown"
            hooks["input"] = stop
            state = await api["tick"](supervised=True)
            self.assertIn(state["result"], ("failed", "interrupted"))
            self.assertFalse(state["supervised_verified"])
            before = list(inputs)
            last_outcome = (state["result"], copy.deepcopy(state["reason_t"]))
            await api["tick"]()
            self.assertEqual(inputs, before)
            self.assertEqual((api["state"]()["result"], api["state"]()["reason_t"]), last_outcome,
                             "an autonomous supervision gate must preserve the failed/interrupted attempt")

    async def test_refresh_request_does_not_bypass_supervision_or_touch_game(self):
        model, inputs, captures, observed, intents, hooks, ports, api = self.build(verified=False)
        requested = api['request_refresh'](['weapon_l3', 'not_a_supported_field'])
        self.assertEqual(set(requested['requested']), {'weapon_l3'})
        self.assertFalse(requested['supervised_verified'])
        await api['tick']()
        self.assertEqual(inputs, [])
        self.assertEqual(captures, [])

    async def test_automatic_requests_keep_the_visit_interval(self):
        # 2026-11-22: the progression audit asked for weapon_l3 every minute
        # and each request started a visit at once: 444 visits in 24 h,
        # mostly one minute apart, each one leaving the parking screen.
        model, inputs, captures, observed, intents, hooks, ports, api = self.build()
        first = await api["tick"]()
        self.assertIn(first["result"], ("complete", "partial"))
        visits = len([1 for source, action in inputs if action == "close"])
        model["now"] += 60
        queued = api["request_refresh"](["weapon_l3"])
        self.assertGreaterEqual(queued["next_at"], first["last_attempt"] + rules.EVERY)
        await api["tick"]()
        self.assertEqual(len([1 for source, action in inputs if action == "close"]), visits)
        # The page's own request is the user's: it may start a visit now.
        urgent = api["request_refresh"](["weapon_l3"], urgent=True)
        self.assertLessEqual(urgent["next_at"], model["now"])

    async def test_cancelled_supervision_does_not_arm_automation(self):
        model, inputs, captures, observed, intents, hooks, ports, api = self.build(verified=False)
        hooks["input"] = lambda *args: api["cancel"]()
        with self.assertRaises(asyncio.CancelledError):
            await asyncio.create_task(api["tick"](supervised=True))
        self.assertFalse(api["state"]()["supervised_verified"])
        self.assertIsNone(ports.lease.state())


if __name__ == "__main__":
    unittest.main()
