"""Reaching a stage and its preset (AUTO never tapped): the planning rules on views
described here, and the guarded sequence against a scripted game (fake
ports with the real navigation guard, readers answering from the game's
state, virtual time). Nothing touches Android.
Run: python3 -m unittest test_stage_change"""

import asyncio
import contextlib
import importlib.util
import json
import os
import unittest
from types import SimpleNamespace

HERE = os.path.dirname(os.path.abspath(__file__))


def load(name):
    spec = importlib.util.spec_from_file_location(f"slayer_legend_{name.replace('/', '_')}",
                                                  os.path.join(HERE, f"{name}.py"))
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


rules = load("features/stage_change_rules")
LOG = load("features/ports").python_log("slayer-legend")
EXCEPTION = load("features/ports").exception_log(LOG)
PORTS = load("features/ports")
TEXTS = PORTS.text_ports()
french = TEXTS["french"]


def busy(text):
    """ports.Busy for its French text ("bail tenu par mine")."""
    holder = text.partition("bail tenu par ")[2]
    return PORTS.Busy(PORTS.HELD, holder=holder) if holder else PORTS.Busy(text)
feature = load("features/stage_change")
mode_feature = load("features/mode")
setup_feature = load("features/mode_setup")
mode_rules = load("features/mode_rules")
engraving_feature = load("features/engraving")
nav = load("nav")
select = load("stage_select")
controls = load("battle_controls")
screens = load("screens")
with open(os.path.join(HERE, "stages.json"), encoding="utf-8") as f:
    TABLE = json.load(f)
NAMES = select.regions(TABLE)
GIANT = 45


def view(region, stages, cut=None, popup=True):
    return {"popup": popup, "region": region,
            "rows": [{"stage": s, "move": None if s == cut else 0.5} for s in stages]}


class Plan(unittest.TestCase):
    def test_moves(self):
        self.assertEqual(rules.plan(view(GIANT, [913, 914, 915]), 914), ("move", 0.5))
        self.assertEqual(rules.plan(view(GIANT, [913, 914, 915]), 920), ("scroll", "down"))
        self.assertEqual(rules.plan(view(GIANT, [913, 914, 915]), 902), ("scroll", "up"))
        self.assertEqual(rules.plan(view(GIANT, [913, 914, 915]), 925), ("arrow", "next_region"))
        self.assertEqual(rules.plan(view(GIANT, [913, 914, 915]), 899), ("arrow", "previous_region"))
        # The target's row is cut by the list: brought into view first.
        self.assertEqual(rules.plan(view(GIANT, [913, 914, 915], cut=915), 915), ("scroll", "down"))
        self.assertEqual(rules.plan(view(GIANT, [913, 914, 915], cut=913), 913), ("scroll", "up"))

    def test_failures(self):
        self.assertEqual(rules.plan(view(None, [], popup=False), 920)[0], "fail")
        self.assertIn("région", french(rules.plan(view(None, [913]), 920)[1]))
        self.assertIn("aucune", french(rules.plan(view(GIANT, []), 920)[1]))
        self.assertIn("absent", french(rules.plan(view(GIANT, [913, 915]), 914)[1]))
        # Rows of another region than the banner's: not trusted.
        self.assertIn("région lue", french(rules.plan(view(GIANT, [921, 922]), 920)[1]))

    def test_the_gesture_budget_covers_far_regions(self):
        self.assertEqual(rules.budget(view(GIANT, [913, 914, 915]), 920), rules.MOST_MOVES)
        # Region 45 to region 53: eight arrows, a region's scrolls and a margin.
        self.assertEqual(rules.budget(view(GIANT, [913, 914, 915]), 1061),
                         8 + rules.SCROLLS_PER_REGION + rules.MOVE_MARGIN)

    def test_what_an_arrow_did(self):
        before = view(GIANT, [913, 914, 915])
        self.assertEqual(rules.arrow_result(before, view(GIANT + 1, [921]), "next_region"), "moved")
        self.assertEqual(rules.arrow_result(before, view(GIANT, [913]), "next_region"), "wrong")
        self.assertEqual(rules.arrow_result(before, view(GIANT - 1, [881]), "next_region"), "wrong")
        self.assertEqual(rules.arrow_result(before, view(GIANT - 1, [881]), "previous_region"), "moved")
        self.assertEqual(rules.arrow_result(before, {**view(GIANT + 1, [921]), "region": None}, "next_region"),
                         "unread")

    def test_progress_and_support(self):
        self.assertFalse(rules.progressed(view(GIANT, [918, 919, 920]), view(GIANT, [918, 919, 920])))
        self.assertTrue(rules.progressed(view(GIANT, [915]), view(GIANT, [917])))
        self.assertTrue(rules.supported(920, NAMES))
        self.assertFalse(rules.supported(31, NAMES))
        self.assertFalse(rules.supported(None, NAMES))
        self.assertFalse(rules.supported(99999, NAMES))


class Game:
    """The scripted game: a state the fake readers read, changed by the
    taps the fake ports let through the real navigation guard."""

    def __init__(self, **state):
        self.now = 0.0
        self.state = {"screen": "battle", "panel": None, "stage": 915, "region": None, "offset": 0,
                      "preset": "III", "selected": None, "auto": True, "unfolded": None,
                      "move_lands": None, "auto_unreadable": False, "focused": True, "busy": None,
                      "controls_unknown": False, "banner_stuck": False, "unfolded_forever": False,
                      "banner_lag": 0, "banner_unread_until": None,
                      "passing_until": None}
        self.state.update(state)
        self.moves = []
        self.calls = []
        self.alerts = []
        self.leases = []

    # -- what a screenshot holds
    def snapshot(self):
        # A screen passing by (an animation, a toast): battle after that.
        if self.state["passing_until"] is not None and self.now >= self.state["passing_until"]:
            self.state.update(screen="battle", passing_until=None)
        s = dict(self.state)
        s["unfolded"] = self.unfolded()
        s["now"] = self.now
        return (480, 1040, s)

    def unfolded(self):
        s = self.state
        return s["unfolded_forever"] or s["unfolded"] is not None and self.now - s["unfolded"] < 2.0

    def rows(self, s):
        first = s["region"] * 20 + 1 + s["offset"]
        return [first + i for i in range(3)]

    # -- the moves
    def apply(self, screen, move, point):
        s = self.state
        if screen in ("quit_dialog", "attendance") and move == "close":
            s["screen"] = "battle"
        elif screen == "mine_list" and move == "back":
            # Back to Adventure's Dungeon map: the battle with its panel.
            s.update(screen="battle", panel="adventure_map")
        elif move == "close" and screen != "stage_select" and screen != "battle_settings":
            s["panel"] = None
        elif move == "close" and screen == "stage_select":
            s.update(screen="battle", panel=None)
        elif move == "stage_select":
            s.update(screen="popup", region=(s["stage"] - 1) // 20, offset=max(0, min(17, (s["stage"] - 1) % 20 - 2)))
        elif move in ("next_region", "previous_region"):
            if not s["banner_stuck"]:
                s.update(region=s["region"] + (1 if move == "next_region" else -1), offset=0)
            if s["banner_lag"]:
                # The banner slides: no region reads for banner_lag seconds.
                s["banner_unread_until"] = self.now + s["banner_lag"]
        elif move == "scroll":
            top = s.get("scroll_stuck_at")
            s["offset"] = max(0, min(17 if top is None else top, s["offset"] + (2 if point[1] > 0.6 else -2)))
        elif move == "move":
            row = round((point[1] - 0.45) / 0.126)
            stage = self.rows(s)[row]
            s.update(screen="battle", stage=s["move_lands"] or stage)
        elif move == "preset_arrow":
            # Tapped while unfolded, the arrow's spot is the AUTO tile.
            if self.unfolded():
                s["auto"] = not s["auto"]
            s["unfolded"] = self.now
        elif move == "preset_badge":
            if self.unfolded():
                s.update(screen="settings", selected=s["preset"], unfolded=None, unfolded_forever=False)
        elif move == "preset":
            s["selected"] = controls.NUMERALS[controls.PRESET_X.index(point[0])]
        elif move == "close" and screen == "battle_settings":
            s.update(screen="battle", preset=s["selected"])
        elif move == "auto":
            s["auto"] = not s["auto"]
        elif move == "leave" and screen == "saver":
            s["screen"] = "battle"

    def ports(self, switches="real"):
        game = self

        Busy = PORTS.Busy

        @contextlib.asynccontextmanager
        async def leased(holder, reason, seconds, user=False, pause=True):
            # pause=False: the user's minute is not waited for.
            if game.state["busy"] and (pause or game.state["busy"] != "l’utilisateur joue"):
                raise busy(game.state["busy"])
            game.leases.append((holder, reason))
            yield

        def guarded(screen, move, point, kind="tap", verified=False, seen=None):
            refusal = nav.guard(screen, move, point[0], point[1], kind, verified, seen)
            if refusal:
                raise RuntimeError(refusal)

        async def capture(max_age=0):
            return game.snapshot()

        async def analyse(fn, *args):
            return fn(*args)

        async def tap(shot, screen, move, point, verified=False, seen=None):
            guarded(screen, move, point, verified=verified, seen=seen)
            game.moves.append((screen, move))
            game.apply(screen, move, point)

        async def taps(shot, screen, moves, gap, verified=()):
            for move, point in moves:
                guarded(screen, move, point, verified=move in verified)
            game.calls.append([move for move, _ in moves])
            for move, point in moves:
                game.moves.append((screen, move))
                game.apply(screen, move, point)
                game.now += gap

        async def hold(shot, screen, move, point, milliseconds):
            guarded(screen, move, point, "hold")
            game.moves.append((screen, move))
            game.apply(screen, move, point)
            game.now += milliseconds / 1000

        async def swipe(shot, screen, move, start, end, milliseconds):
            guarded(screen, move, start, "swipe")
            game.moves.append((screen, move))
            game.apply(screen, move, start)

        async def focused():
            return game.state["focused"]

        async def sleep(seconds):
            game.now += seconds

        async def notify(text):
            game.alerts.append(text)

        store = Store({"farming": {"switches": {name: switches for name in feature.SWITCHES}}})
        return SimpleNamespace(capture=capture, analyse=analyse, tap=tap, taps=taps, swipe=swipe, hold=hold,
                               focused=focused,
                               notify=notify, clock=SimpleNamespace(sleep=sleep, wall=lambda: 1e9 + game.now,
                                                                     monotonic=lambda: game.now),
                               leased=leased, Busy=Busy, pause_left=lambda: game.state.get("pause_left",
                                                                  10 if game.state["busy"] == "l’utilisateur joue" else 0),
                               store=store, enabled=lambda: True, respond=lambda value, status=200: (status, value),
                               log=LOG, exception=EXCEPTION, **TEXTS)


def readers(game):
    """Stand-ins for screens, stage_select and battle_controls that read
    the game's state off the screenshot."""
    def plain(shot):
        s = shot[2]
        return s["screen"] == "battle" and s["panel"] is None

    def open_tab(shot):
        tab = shot[2]["panel"]
        if shot[2]["screen"] != "battle":
            return None
        return next(((x, name) for x, name in screens.TABS if name == tab), None)

    def view_of(shot, names):
        s = shot[2]
        if s["screen"] != "popup":
            return {"popup": False, "region": None, "rows": []}
        unread = s["banner_unread_until"] is not None and s["now"] < s["banner_unread_until"]
        return {"popup": True, "region": None if unread else s["region"],
                "rows": [{"stage": stage, "move": 0.45 + 0.126 * i} for i, stage in enumerate(game.rows(s))]}

    def battle_stage(shot, names):
        return shot[2]["stage"] if plain(shot) else None

    def badge(shot):
        s = shot[2]
        return s["preset"] if plain(shot) and s["unfolded"] else None

    def auto(first, second):
        if not (first[2]["unfolded"] and second[2]["unfolded"]) or first[2]["auto_unreadable"]:
            return None
        return "on" if second[2]["auto"] else "off"

    fake_screens = SimpleNamespace(look=lambda shot: {"screen": shot[2]["screen"], "plain": plain(shot),
                                                    "overlays": (["battle_settings"] if shot[2]["screen"] == "settings"
                                                                 else ["panel"] if open_tab(shot) else [])},
                                   plain_battle=plain, open_tab=open_tab, quest_panel=lambda shot: False,
                                   TAB_TAP_Y=screens.TAB_TAP_Y,
                                   classify=lambda shot: shot[2]["screen"], SAVER_TAP=screens.SAVER_TAP,
                                   SAVER_HOLD_MS=screens.SAVER_HOLD_MS)
    fake_select = SimpleNamespace(regions=select.regions, view=view_of, battle_stage=battle_stage,
                                  STAGE_MAP_TAP=select.STAGE_MAP_TAP, ARROW_TAPS=select.ARROW_TAPS,
                                  MOVE_TAP_X=select.MOVE_TAP_X)
    fake_controls = SimpleNamespace(
        ARROW_TAP=controls.ARROW_TAP, BADGE_TAP=controls.BADGE_TAP,
        controls=lambda shot: None if shot[2]["controls_unknown"] else (
            "unfolded" if shot[2]["unfolded"] else "folded"),
        unfolded_now=lambda shot: shot[2]["unfolded"], badge=badge, auto=auto,
        settings_open=lambda shot: shot[2]["screen"] == "settings",
        selected=lambda shot: shot[2]["selected"] if shot[2]["screen"] == "settings" else None,
        preset_tap=controls.preset_tap)
    return fake_screens, fake_select, fake_controls


def run(game, call, switches="real"):
    """The api call's answer, its text_t as text (French); its step
    timings kept in game.timings."""
    part = feature.stage_change(game.ports(switches), *readers(game), rules, TABLE)
    answer = asyncio.run(call(part["api"]))
    if isinstance(answer, dict):
        game.timings = answer.pop("timings", None)
        game.verified_setup = answer.pop("verified_setup", False)
        answer["text"] = french(answer.pop("text_t"))
    return answer


def done():
    return {"result": "done", "text": ""}


class Sequence(unittest.TestCase):
    def test_user_input_during_parking_after_preset_refusal_stays_deferred(self):
        for busy_in_park in (False, True):
            with self.subTest(busy_in_park=busy_in_park):
                game = Game(stage=915, preset="II", unfolded_forever=True)
                ports = game.ports()
                user = [None]
                ports.last_input = lambda: user[0]

                async def park():
                    user[0] = {"wall": ports.clock.wall(), "monotonic": ports.clock.monotonic()}
                    if busy_in_park:
                        raise ports.Busy("l’utilisateur joue")

                souls = {"switch": lambda: "real", "state": lambda: {}, "park": park}
                soul = {"feature": lambda *args: souls, "reader": None, "rules": None, "table": None,
                        "loadout": lambda mode: {"stage": 915, "preset": "IV"}}
                ports.action_allowed = lambda *args: False
                part = feature.stage_change(ports, *readers(game), rules, TABLE, soul)
                with self.assertRaises(ports.Busy) as stopped:
                    asyncio.run(part["api"]["farm"](915, "IV", "mpw18"))
                self.assertEqual(stopped.exception.t["template"], "l’utilisateur joue")
                self.assertEqual(game.moves, [])

    def test_user_input_during_readback_defers_success_and_stale_failure(self):
        for scenario in ("success", "menu_failure", "preset_refusal"):
            with self.subTest(scenario=scenario):
                game = Game(stage=915, screen="other" if scenario == "menu_failure" else "battle",
                            preset="II", unfolded_forever=scenario == "preset_refusal")
                ports = game.ports()
                user = [None]
                ports.last_input = lambda: user[0]
                original = ports.analyse
                interrupted_reader = {"success": "battle_stage", "menu_failure": "view_of",
                                      "preset_refusal": "badge"}[scenario]

                async def analyse(fn, *args):
                    value = await original(fn, *args)
                    if fn.__name__ == interrupted_reader:
                        user[0] = {"wall": ports.clock.wall(), "monotonic": ports.clock.monotonic()}
                    return value

                ports.analyse = analyse
                part = feature.stage_change(ports, *readers(game), rules, TABLE)
                preset = "IV" if scenario == "preset_refusal" else None
                with self.assertRaises(ports.Busy) as stopped:
                    asyncio.run(part["api"]["farm"](915, preset, "mpw18"))
                self.assertEqual(stopped.exception.t["template"], "l’utilisateur joue")
                self.assertEqual(game.moves, [])

    def test_interrupted_region_popup_closes_before_preset_preflight(self):
        game = Game(screen='popup', region=51, stage=1031, preset='III')
        answer = run(game, lambda api: api['set_preset']('III', 'soul'))
        self.assertEqual(answer['result'], 'done')
        self.assertEqual(game.moves[0], ('stage_select', 'close'))
        self.assertEqual(game.state['stage'], 1031)

    def test_recognized_settings_closes_without_changing_preset(self):
        game = Game(screen="settings", selected="II", preset="II")
        self.assertEqual(run(game, lambda api: api['change_stage'](915)), done())
        self.assertEqual(game.moves, [('battle_settings', 'close')])
        self.assertEqual(game.state['preset'], 'II')

    def test_from_a_panel_to_920_keeps_the_requested_preset(self):
        game = Game(panel="shop_summon")
        self.assertEqual(run(game, lambda api: api["farm"](920, "III", "mpw18")), done())
        self.assertTrue(game.verified_setup)
        self.assertEqual((game.state["stage"], game.state["preset"], game.state["auto"]), (920, "III", True))
        until_move = game.moves[:game.moves.index(("stage_select", "move")) + 1]
        self.assertEqual(until_move[:2], [("shop_summon", "close"), ("battle", "stage_select")])
        self.assertEqual(set(until_move[2:-1]), {("stage_select", "scroll")})
        self.assertNotIn(("battle", "auto"), game.moves)
        self.assertNotIn(("battle_settings", "preset"), game.moves)
        self.assertEqual(game.leases, [("stage_change", "farm mpw18")])

    def test_next_region(self):
        game = Game(stage=915)
        self.assertEqual(run(game, lambda api: api["change_stage"](922)), done())
        self.assertEqual(game.state["stage"], 922)
        self.assertIn(("stage_select", "next_region"), game.moves)

    def test_a_banner_that_does_not_follow_stops(self):
        game = Game(stage=915, banner_stuck=True)
        answer = run(game, lambda api: api["change_stage"](922))
        self.assertEqual(answer["result"], "failed")
        self.assertIn("bannière", answer["text"])
        self.assertEqual(game.moves.count(("stage_select", "next_region")), 1)

    def test_a_banner_still_sliding_is_read_again_without_a_gesture(self):
        game = Game(stage=915, banner_lag=1.0)
        self.assertEqual(run(game, lambda api: api["change_stage"](922)), done())
        self.assertEqual(game.state["stage"], 922)
        self.assertEqual(game.moves.count(("stage_select", "next_region")), 1)

    def test_a_banner_that_never_reads_stops_after_one_arrow(self):
        game = Game(stage=915, banner_lag=60.0)
        answer = run(game, lambda api: api["change_stage"](922))
        self.assertEqual(answer["result"], "failed")
        self.assertIn("bannière", answer["text"])
        self.assertEqual(game.moves.count(("stage_select", "next_region")), 1)

    def test_a_far_region_gets_one_arrow_per_region(self):
        # 915 (region 45) to 1075 (region 53, Blood Cave): eight arrows, then scrolls.
        game = Game(stage=915)
        self.assertEqual(run(game, lambda api: api["change_stage"](1075)), done())
        self.assertEqual(game.state["stage"], 1075)
        self.assertEqual(game.moves.count(("stage_select", "next_region")), 8)

    def test_already_there(self):
        game = Game(stage=920, preset="III")
        self.assertEqual(run(game, lambda api: api["farm"](920, "III", "mpw18")), done())
        # Only the unfolds that read the badge and AUTO.
        self.assertEqual(set(game.moves), {("battle", "preset_arrow")})

    def test_past_the_highest_stage_is_tried(self):
        # The gateway may never have seen a stage the game has unlocked.
        game = Game(stage=915)
        answer = run(game, lambda api: api["farm"](925, "III", "mpw18", 920))
        self.assertEqual(answer["result"], "done", answer["text"])
        self.assertEqual(game.state["stage"], 925)

    def test_a_stage_outside_the_known_regions_is_refused(self):
        game = Game(stage=915)
        answer = run(game, lambda api: api["farm"](5, "III", "mpw18", 930))
        self.assertEqual(answer["result"], "failed")
        self.assertIn("hors des régions connues", answer["text"])
        self.assertEqual(game.moves, [])

    def test_plan_by_default_taps_nothing(self):
        game = Game(stage=915, auto=False)
        with self.assertLogs(level="INFO") as logs:
            answer = run(game, lambda api: api["farm"](920, "IV", "mpw18"), switches="plan")
        self.assertEqual(answer["result"], "plan")
        self.assertIn("915 → 920", answer["text"])
        self.assertEqual(game.moves, [])
        self.assertTrue(any("plan only" in line for line in logs.output))

    def test_auto_off_is_never_tapped(self):
        # The user's order, 2026-10-22: no AUTO step, no AUTO api.
        game = Game(stage=915, auto=False)
        self.assertEqual(run(game, lambda api: api["farm"](920, "III", "mpw18")), done())
        self.assertNotIn(("battle", "auto"), game.moves)
        self.assertFalse(game.state["auto"])
        self.assertNotIn("auto", game.timings)
        self.assertNotIn("ensure_auto", feature.stage_change(game.ports(), *readers(game), rules, TABLE)["api"])

    def test_folded_controls_are_read_before_refusing_a_paused_preset_change(self):
        game = Game(stage=920, preset="III")
        answer = run(game, lambda api: api["set_preset"]("IV"))
        self.assertEqual(game.calls, [["preset_arrow"]])
        self.assertEqual(answer["result"], "failed")
        self.assertIn("Préréglage IV demandé, III lu", answer["text"])
        self.assertIn("actions en pause", answer["text"])
        self.assertNotIn(("battle", "preset_badge"), game.moves)
        self.assertNotIn(("battle_settings", "preset"), game.moves)
        self.assertEqual(game.state["preset"], "III")

    def test_visible_wrong_preset_is_refused_without_opening_settings(self):
        game = Game(stage=920, preset="III", unfolded_forever=True)
        answer = run(game, lambda api: api["set_preset"]("IV"))
        self.assertEqual(answer["result"], "failed")
        self.assertIn("actions en pause", answer["text"])
        self.assertEqual(game.calls, [])
        self.assertEqual(game.moves, [])
        self.assertEqual(game.state["preset"], "III")
        self.assertTrue(game.state["auto"])

    def test_discordant_badges_read_settings_instead_of_freezing_a_false_blocker(self):
        for first in ("III", None):
            game = Game(stage=920, preset="IV", unfolded_forever=True)
            parts = readers(game)
            original = parts[2].badge
            calls = []
            def noisy(shot):
                value = original(shot)
                if value is not None:
                    calls.append(value)
                    return first if len(calls) == 1 else value
                return None
            parts[2].badge = noisy
            api = feature.stage_change(game.ports(), *parts, rules, TABLE)["api"]
            answer = asyncio.run(api["set_preset"]("IV"))
            self.assertEqual(answer["result"], "done")
            if first is None:
                # A look hidden by a flash and one reading IV: IV (2026-12-08).
                self.assertNotIn(("battle", "preset_badge"), game.moves)
            else:
                self.assertIn(("battle", "preset_badge"), game.moves)
            self.assertNotIn(("battle_settings", "preset"), game.moves)
            self.assertEqual(game.state["preset"], "IV")
            self.assertTrue(game.state["auto"])

    def test_isolated_preflight_badge_mismatch_does_not_block_before_confirmation(self):
        game = Game(stage=915, preset="IV", unfolded_forever=True)
        parts = readers(game)
        original = parts[2].badge
        calls = []
        def noisy(shot):
            value = original(shot)
            if value is not None:
                calls.append(value)
                return "III" if len(calls) == 1 else value
            return None
        parts[2].badge = noisy
        api = feature.stage_change(game.ports(), *parts, rules, TABLE)["api"]
        answer = asyncio.run(api["farm"](920, "IV", "mpw18"))
        self.assertEqual(answer["result"], "done")
        self.assertEqual(game.state["stage"], 920)
        self.assertNotIn(("battle_settings", "preset"), game.moves)

    def test_accessible_preset_mismatch_stops_before_stage_navigation(self):
        game = Game(stage=915, preset="II", unfolded_forever=True)
        answer = run(game, lambda api: api["farm"](920, "IV", "mpw18"))
        self.assertEqual(answer["result"], "failed")
        self.assertEqual(answer["text"], "Préréglage IV demandé, II lu : changement bloqué, actions en pause")
        self.assertEqual(game.moves, [])
        self.assertEqual(game.state["stage"], 915)
        self.assertFalse(game.verified_setup)
        self.assertFalse(answer["retryable"])
        self.assertEqual(answer["failure_code"], "preset_action_paused")

    def test_correct_visible_preset_does_not_block_stage_change(self):
        game = Game(stage=915, preset="III", unfolded_forever=True)
        answer = run(game, lambda api: api["farm"](920, "III", "mpw18"))
        self.assertEqual(answer, done())
        self.assertEqual(game.state["stage"], 920)
        self.assertNotIn(("battle", "preset_badge"), game.moves)

    def test_unread_preset_is_not_treated_as_a_known_mismatch_before_stage(self):
        game = Game(stage=915, preset="II")
        answer = run(game, lambda api: api["farm"](920, "IV", "mpw18"))
        self.assertEqual(answer["result"], "failed")
        self.assertEqual(game.state["stage"], 920, "unknown preset did not block stage navigation")
        self.assertIn("Préréglage IV demandé, II lu", answer["text"])
        self.assertNotIn(("battle", "preset_badge"), game.moves)

    def test_unknown_controls_tap_nothing(self):
        game = Game(stage=920, preset="III", controls_unknown=True)
        answer = run(game, lambda api: api["set_preset"]("IV"))
        self.assertEqual(answer["result"], "failed")
        self.assertIn("illisibles", answer["text"])
        self.assertEqual(game.moves, [])

    def test_busy_lease_goes_up(self):
        game = Game(stage=915, busy="l’utilisateur joue")
        with self.assertRaises(RuntimeError):
            run(game, lambda api: api["farm"](920, "III", "mpw18"))
        self.assertEqual(game.moves, [])

    def test_wrong_landing_stops(self):
        game = Game(stage=915, move_lands=916)
        answer = run(game, lambda api: api["farm"](914, "III", "mpw18"))
        self.assertIn("stage 914 non ouvert par le jeu", answer["text"])
        self.assertIn("916", answer["text"])
        # Stopped there: nothing after the Move.
        self.assertEqual(game.moves[-1], ("stage_select", "move"))

    def test_unexpected_screen_stops_untouched(self):
        game = Game(screen="other")
        self.assertIn("écran inattendu", run(game, lambda api: api["farm"](920, "III", "mpw18"))["text"])
        self.assertEqual(game.moves, [])

    def test_a_screen_passing_by_is_waited_for(self):
        game = Game(screen="other", passing_until=1.5)
        self.assertEqual(run(game, lambda api: api["farm"](920, "III", "mpw18")), done())
        self.assertEqual(game.state["stage"], 920)

    def test_the_unexpected_screen_is_named(self):
        game = Game(screen="other")
        self.assertIn("lu : other", run(game, lambda api: api["farm"](920, "III", "mpw18"))["text"])

    def test_power_saving_mode_is_left_by_its_hold(self):
        game = Game(screen="saver")
        self.assertEqual(run(game, lambda api: api["farm"](920, "III", "mpw18")), done())
        self.assertEqual(game.moves[0], ("saver", "leave"))
        self.assertEqual(game.state["stage"], 920)

    def test_power_saving_mode_in_plan_taps_nothing(self):
        game = Game(screen="saver")
        self.assertEqual(run(game, lambda api: api["farm"](920, "III", "mpw18"), switches="plan")["result"], "plan")
        self.assertEqual(game.moves, [])

    def test_an_unread_panel_is_an_unexpected_screen(self):
        game = Game(panel="no_tab_lit")
        self.assertIn("écran inattendu", run(game, lambda api: api["farm"](920, "III", "mpw18"))["text"])
        self.assertEqual(game.moves, [])

    def test_unknown_region(self):
        game = Game()
        self.assertIn("hors des régions", run(game, lambda api: api["change_stage"](31))["text"])
        self.assertEqual(game.moves, [])

    def test_not_in_front(self):
        game = Game(panel="skill", focused=False)
        self.assertIn("premier plan", run(game, lambda api: api["farm"](920, None, "mpw18"))["text"])
        self.assertEqual(game.moves, [])


class ConfiguredPreset(unittest.TestCase):
    def test_runtime_guard_applies_configured_preset_and_reads_it_back(self):
        game = Game(stage=920, preset="III")
        ports = game.ports()
        ports.action_allowed = nav.action_allowed
        api = feature.stage_change(ports, *readers(game), rules, TABLE)["api"]
        answer = asyncio.run(api["set_preset"]("IV"))
        self.assertEqual(answer["result"], "done", answer)
        self.assertEqual(game.state["preset"], "IV")
        self.assertEqual(game.moves.count(("battle_settings", "preset")), 1)
        self.assertNotIn(("battle", "auto"), game.moves)

    def test_unreadable_selected_preset_stops_before_action(self):
        game = Game(stage=920, preset="III")
        ports = game.ports()
        ports.action_allowed = nav.action_allowed
        parts = readers(game)
        parts[2].selected = lambda shot: None
        api = feature.stage_change(ports, *parts, rules, TABLE)["api"]
        answer = asyncio.run(api["set_preset"]("IV"))
        self.assertEqual(answer["result"], "failed")
        self.assertNotIn(("battle_settings", "preset"), game.moves)
        self.assertEqual(game.state["preset"], "III")

    def test_badge_unread_after_choosing_keeps_its_screen(self):
        # 11-23..27: "checking preset III on the badge" stops, never a capture.
        game = Game(stage=920, preset="III")
        ports = game.ports()
        ports.action_allowed = nav.action_allowed
        ports.data_path = lambda name: "/kept/" + name
        written = []
        parts = readers(game)
        badge = parts[2].badge
        parts[2].badge = lambda shot: None if game.state["preset"] == "IV" else badge(shot)
        api = feature.stage_change(ports, *parts, rules, TABLE,
                                   write_png=lambda path, shot: written.append(path) or True)["api"]
        answer = asyncio.run(api["set_preset"]("IV"))
        self.assertEqual(answer["result"], "failed")
        self.assertEqual(written, ["/kept/failures/preset_badge.png"])
        asyncio.run(api["set_preset"]("IV"))
        self.assertEqual(len(written), 1, "at most once an hour")


    def test_a_stuck_stage_list_keeps_its_screen(self):
        # 2026-12-11 21:31: Golden Meadow stuck at 1088 on the way to 1099,
        # « scrolling had no effect », nothing kept to calibrate on.
        game = Game(stage=1069, preset="III", scroll_stuck_at=7)
        ports = game.ports()
        ports.data_path = lambda name: "/kept/" + name
        written = []
        api = feature.stage_change(ports, *readers(game), rules, TABLE,
                                   write_png=lambda path, shot: written.append(path) or True)["api"]
        answer = asyncio.run(api["farm"](1099, "III", "mpw18"))
        self.assertEqual(answer["result"], "failed")
        self.assertEqual(written, ["/kept/failures/stage_scroll_stuck.png"])

    def test_a_badge_hidden_once_is_checked_again(self):
        # 2026-11-29: a fight flash hid the badge on one look; the preset
        # was set but the switch stopped. A second pair of looks reads it.
        game = Game(stage=920, preset="III")
        ports = game.ports()
        ports.action_allowed = nav.action_allowed
        parts = readers(game)
        badge, hidden = parts[2].badge, {"left": 2}
        def flashing(shot):
            if game.state["preset"] == "IV" and hidden["left"]:
                hidden["left"] -= 1
                return None
            return badge(shot)
        parts[2].badge = flashing
        answer = asyncio.run(feature.stage_change(ports, *parts, rules, TABLE)["api"]["set_preset"]("IV"))
        self.assertEqual(answer["result"], "done")
        self.assertEqual(game.state["preset"], "IV")

    def test_a_badge_hidden_on_one_look_of_each_pair_is_still_verified(self):
        # 2026-12-08 06:02 and 11:19: the kept badge reads III, yet every
        # pair had one look hidden by a fight flash: the switch stopped.
        game = Game(stage=920, preset="III")
        ports = game.ports()
        ports.action_allowed = nav.action_allowed
        parts = readers(game)
        badge, calls = parts[2].badge, {"n": 0}
        def flashing(shot):
            calls["n"] += 1
            return None if calls["n"] % 2 else badge(shot)
        parts[2].badge = flashing
        answer = asyncio.run(feature.stage_change(ports, *parts, rules, TABLE)["api"]["set_preset"]("III"))
        self.assertEqual(answer["result"], "done")
        self.assertNotIn(("battle", "preset_badge"), game.moves, "III read on one look: nothing opened")

    def test_another_numeral_on_one_look_is_never_the_preset(self):
        game = Game(stage=920, preset="III")
        ports = game.ports()
        ports.action_allowed = nav.action_allowed
        parts = readers(game)
        badge, calls = parts[2].badge, {"n": 0}
        def flipping(shot):
            calls["n"] += 1
            return "IV" if calls["n"] % 2 else badge(shot)
        parts[2].badge = flipping
        answer = asyncio.run(feature.stage_change(ports, *parts, rules, TABLE)["api"]["set_preset"]("III"))
        self.assertEqual(answer["result"], "failed")

    def test_controls_unread_for_a_frame_are_looked_at_again(self):
        game = Game(stage=920, preset="III")
        ports = game.ports()
        ports.action_allowed = nav.action_allowed
        parts = readers(game)
        state, misses = parts[2].controls, {"left": 1}
        def flashing(shot):
            if misses["left"]:
                misses["left"] -= 1
                return None
            return state(shot)
        parts[2].controls = flashing
        answer = asyncio.run(feature.stage_change(ports, *parts, rules, TABLE)["api"]["set_preset"]("IV"))
        self.assertEqual(answer["result"], "done")
        self.assertEqual(game.state["preset"], "IV")


class QuitDialog(unittest.TestCase):
    """2026-12-11 03:33: the game's « Exit game » (an Android Back over Soul
    Weapon) read as an unknown screen; the switch stopped twice."""

    def test_its_x_closes_it_and_farming_goes_on(self):
        game = Game(stage=915, preset="III", screen="quit_dialog")
        answer = run(game, lambda api: api["farm"](915, "III", "mpw4"))
        self.assertEqual(answer["result"], "done", answer["text"])
        self.assertIn(("quit_dialog", "close"), game.moves)
        self.assertNotIn(("quit_dialog", "save_and_exit"), game.moves)

    def test_save_and_exit_is_never_allowed(self):
        seen = {"look": {"screen": "quit_dialog"}}
        self.assertIsNone(nav.guard("quit_dialog", "close", *feature.QUIT_DIALOG_CLOSE, verified=True, seen=seen))
        self.assertIsNotNone(nav.guard("quit_dialog", "close", 0.5, 0.675, verified=True, seen=seen))
        self.assertIn("forbidden", nav.guard("quit_dialog", "save_and_exit", 0.5, 0.675, verified=True, seen=seen))

    def test_the_real_capture_reads_as_the_quit_dialog(self):
        import test_screen_model as model
        shot = model.screen("quit_dialog_title_480", "quit_dialog_question_480", "quit_dialog_close_480")
        self.assertEqual(model.screens.look(shot)["screen"], "quit_dialog")
        self.assertNotEqual(model.screens.look(model.screen("quit_dialog_title_480"))["screen"], "quit_dialog",
                            "every landmark is needed")


class Attendance(unittest.TestCase):
    """2026-12-13 00:00: the game's daily « Attendance check » read as an
    unknown screen; Gear Farming was blocked over an hour, two restarts
    showed it again."""

    def test_its_x_closes_it_and_farming_goes_on(self):
        game = Game(stage=915, preset="III", screen="attendance")
        answer = run(game, lambda api: api["farm"](915, "III", "mpw4"))
        self.assertEqual(answer["result"], "done", answer["text"])
        self.assertIn(("attendance", "close"), game.moves)
        self.assertNotIn(("attendance", "claim"), game.moves)

    def test_claim_is_never_allowed(self):
        seen = {"look": {"screen": "attendance"}}
        self.assertIsNone(nav.guard("attendance", "close", *feature.ATTENDANCE_CLOSE, verified=True, seen=seen))
        self.assertIn("forbidden", nav.guard("attendance", "claim", 0.5, 0.698, verified=True, seen=seen))

    def test_the_real_capture_reads_as_attendance(self):
        import test_screen_model as model
        shot = model.screen("attendance_title_480", "attendance_reset_480", "attendance_close_480")
        self.assertEqual(model.screens.look(shot)["screen"], "attendance")
        self.assertNotEqual(model.screens.look(model.screen("attendance_title_480"))["screen"], "attendance",
                            "every landmark is needed")


class MineList(unittest.TestCase):
    """2026-12-17 15:20: the user left the Closed Mine's floor list open;
    Gear Farming read an unknown screen, « panneau non reconnu », and stayed
    blocked. Its red back arrow, then the Adventure panel closed, then
    farming."""

    def build(self, game):
        fake_mine = SimpleNamespace(floor_list=lambda shot: shot[2]["screen"] == "mine_list",
                                    area_popup=lambda shot: False, feather_popup=lambda shot: False)
        part = feature.stage_change(game.ports(), *readers(game), rules, TABLE, mine=fake_mine)
        return part

    def test_its_back_arrow_then_the_panel_and_farming_goes_on(self):
        game = Game(stage=915, preset="III", screen="mine_list")
        part = self.build(game)
        answer = asyncio.run(part["api"]["farm"](915, "III", "mpw4"))
        self.assertEqual(answer["result"], "done", answer)
        self.assertIn(("mine_list", "back"), game.moves)
        self.assertNotIn(("mine_list", "floor"), game.moves)
        self.assertEqual(game.state["panel"], None)

    def test_the_menu_recovery_knows_it(self):
        game = Game(stage=915, preset="III", screen="mine_list")
        part = self.build(game)
        self.assertEqual(part["api"]["menu_recovery_key"](game.snapshot()), "mine_list")

    def test_a_floor_is_never_allowed_from_here(self):
        seen = {"look": {"screen": "unknown"}}
        self.assertIsNone(nav.guard("mine_list", "back", *feature.MINE_LIST_BACK, verified=True, seen=seen))

    def test_the_real_capture_reads_as_the_floor_list(self):
        import mine
        import test_screen_model as model
        shot = model.screen("mine_list_title_480", "mine_list_floors_480")
        self.assertTrue(mine.floor_list(shot))
        self.assertFalse(mine.area_popup(shot))
        self.assertFalse(mine.floor_list(model.screen("mine_list_floors_480")), "the title is needed")


class BondStep(unittest.TestCase):
    """The Miho <> Lictor gold bond (the user, 2026-12-09): one step of Gold
    Farming's setup, every 6 h; never a gate on farming."""

    def farm(self, mode, outcome="done", saved=None, now_offset=0):
        game = Game(stage=920, preset="III")
        ports = game.ports()
        if saved is not None:
            ports.store.saved["bond"] = saved
        calls = []

        def setup(ports_, screens_, reader, look, settle, tap, to_battle, keep, Stop):
            async def ensure():
                calls.append(mode)
                if outcome == "stop":
                    raise Stop("lien Miho-Lictor : emplacements illisibles, rien n’est changé")
                return {"changed": []}
            return {"ensure": ensure}
        part = feature.stage_change(ports, *readers(game), rules, TABLE,
                                    bond={"setup": setup, "reader": None, "every": 6 * 3600})
        game.now += now_offset
        answer = asyncio.run(part["api"]["farm"](920, "III", mode))
        return answer, calls, ports

    def test_gold_farming_checks_the_bond(self):
        answer, calls, ports = self.farm("mpw4")
        self.assertEqual(answer["result"], "done")
        self.assertEqual(calls, ["mpw4"])
        self.assertIn("bond", answer["timings"])

    def test_other_modes_never_touch_it(self):
        for mode in ("mpw18", "soul"):
            answer, calls, _ = self.farm(mode)
            self.assertEqual(calls, [], mode)

    def test_checked_recently_is_skipped_then_due_again(self):
        answer, calls, _ = self.farm("mpw4", saved={"checked_at": 1e9 - 3600})
        self.assertEqual(calls, [])
        answer, calls, _ = self.farm("mpw4", saved={"checked_at": 1e9 - 7 * 3600})
        self.assertEqual(calls, ["mpw4"])

    def test_a_failed_bond_never_stops_farming(self):
        answer, calls, ports = self.farm("mpw4", outcome="stop")
        self.assertEqual(calls, ["mpw4"])
        self.assertEqual(answer["result"], "done")
        retry = ports.store.sections["bond"]()["checked_at"] + 6 * 3600 - ports.clock.wall()
        self.assertAlmostEqual(retry, feature.BOND_RETRY, delta=5, msg="tried again in an hour, not at every repair")


class Switches(unittest.TestCase):
    def test_plan_by_default_and_post(self):
        game = Game()
        ports = game.ports()
        ports.store = Store({})
        part = feature.stage_change(ports, *readers(game), rules, TABLE)
        get = next(h for method, path, h in part["routes"] if method == "GET")
        post = next(h for method, path, h in part["routes"] if method == "POST")

        class Request:
            def __init__(self, body):
                self.body = body

            async def json(self):
                return self.body

        async def go():
            first = (await get(None))[1]["switches"]
            changed = (await post(Request({"stage_change": "real"})))[1]["switches"]
            refused = await post(Request({"preset": "yes"}))
            no_auto = await post(Request({"auto": "real", "preset": "real"}))
            return first, changed, refused, no_auto
        first, changed, refused, no_auto = asyncio.run(go())
        self.assertEqual(first, {"stage_change": "plan", "preset": "plan"})
        self.assertEqual(changed, {"stage_change": "real", "preset": "plan"})
        self.assertEqual(refused[0], 400)
        # No auto switch (AUTO is never tapped): refused, nothing changes.
        self.assertEqual(no_auto[0], 400)
        self.assertEqual(ports.store.sections["farming"](), {"switches": changed})

    def test_an_auto_switch_kept_is_dropped(self):
        self.assertEqual(feature.kept_switches({"stage_change": "real", "auto": "real"}),
                         {"stage_change": "real", "preset": "plan"})


class Store:
    def __init__(self, saved=None):
        self.saved = saved or {}
        self.sections = {}

    def register(self, section, snapshot):
        self.sections[section] = snapshot

    def save(self):
        pass


class Mode(unittest.TestCase):
    def enter(self, answers, confirm=None, verified_setup=False, watch_timer=False, with_revision=True):
        """answers: what farm does each time: an answer ({result, text}:
        its text a template), or Busy's text."""
        game = Game()
        calls = []
        answers = list(answers)

        async def farm(stage, preset, mode, highest=None):
            calls.append((stage, preset, mode))
            answer = answers.pop(0)
            # The user's input holds the taps 5 s (ports.Lease.pause_left).
            game.state["pause_left"] = 5 if answer == "l’utilisateur joue" else 0
            if isinstance(answer, str):
                raise busy(answer)
            return {**{key: answer[key] for key in ("retryable", "failure_code", "verified_setup") if key in answer},
                    "result": answer["result"], "text_t": answer["text"] and {"template": answer["text"], "params": {}}}

        ports = game.ports()

        async def wait(seconds):
            # These scenarios drive entry's clock. Advancing the independent
            # timer watcher too would expire mpw4 while entry is still being
            # asserted; only the explicit lease-timeout scenario drives it.
            if not watch_timer and asyncio.current_task().get_coro().__qualname__.endswith(".watch"):
                await asyncio.Event().wait()
            game.now += seconds
            if not answers:
                await asyncio.Event().wait()  # the timed mode's watch waits: only entering is tested
        ports.clock.sleep = wait
        ports.store = Store()
        ports.respond = lambda value, status=200: (status, value)
        mines = {"start": lambda *a: None, "stop": lambda: None, "set_until": lambda until: None, "ended": False,
                 "state": lambda: {"enabled": False, "state": "off", "floor": None, "area": None}}
        targets = {mode: {"stage": stage, "preset": "III", "soul_weapon": None}
                   for mode, stage in (("mpw18", 920), ("mpw4", 931))}
        loadouts = {"loadout": lambda mode: dict(targets[mode]),
                    "stage": lambda mode: targets[mode]["stage"],
                    "set_stage": lambda mode, stage: targets[mode].update(stage=stage),
                    "adopt_stage": lambda mode, stage: targets[mode].update(stage=stage)}
        if with_revision:
            loadouts["revision"] = lambda mode: engraving_feature.revision(targets[mode])
        values = SimpleNamespace(time_or_none=lambda v: v, number_or_none=lambda v, top: v)
        scroll = SimpleNamespace(fresh=lambda: {"gold": None}, seen=lambda *args: None,
                                 look=lambda kept, seen: (kept, None))

        async def body():
            ports.spawn = lambda coroutine: asyncio.get_running_loop().create_task(coroutine)
            part = mode_feature.mode(ports, mode_rules, None,
                                     values, mines, SimpleNamespace(classify=lambda shot: "other"), scroll, loadouts,
                                     {"farm": farm}, setup_feature.mode_setup)
            handler = next(h for method, path, h in part["routes"] if method == "POST" and path == "/mode")

            class Request:
                async def json(self):
                    return {"mode": "mpw4", "stage18": 920, "stage4": 931}
            await handler(Request())
            for _ in range(20):
                await asyncio.sleep(0)
            if confirm:
                attempt = part["api"]["begin_verification"](confirm) if verified_setup else None
                part["api"]["confirm"](confirm, verified_setup=verified_setup, attempt=attempt)
            get = next(h for method, path, h in part["routes"] if method == "GET")
            return (await get(None))[1]

        state = asyncio.run(body())
        return calls, state, game.alerts

    def test_enter_farms_with_the_loadout(self):
        calls, state, alerts = self.enter([{**done(), "verified_setup": True}])
        self.assertEqual(calls, [(931, "III", "mpw4")])
        self.assertEqual(state["state"], "farming", french(state["message_t"]))
        self.assertEqual(alerts, ["Gold Farming ready in 0 s"])

    def test_complete_setup_publishes_a_current_exact_target_receipt(self):
        calls, state, alerts = self.enter([{**done(), "verified_setup": True}])
        target = {"stage": 931, "preset": "III", "soul_weapon": None}
        receipt = state["setup_result"]
        self.assertEqual(receipt["mode"], "mpw4")
        self.assertEqual(receipt["target"], target)
        self.assertEqual(receipt["revision"], engraving_feature.revision(target))
        self.assertEqual(receipt["result"], "done")
        self.assertGreater(receipt["at"], 0)
        self.assertEqual(state["state"], "farming")
        self.assertEqual(alerts, ["Gold Farming ready in 0 s"])

    def test_revisionless_fixture_cannot_publish_a_ready_receipt(self):
        calls, state, alerts = self.enter([{**done(), "verified_setup": True}], with_revision=False)
        self.assertIsNone(state["setup_result"])
        self.assertNotEqual(state["state"], "farming")
        self.assertEqual(alerts, [])

    def test_done_without_full_setup_verification_cannot_publish_ready(self):
        calls, state, alerts = self.enter([done()])
        self.assertEqual(len(calls), 1)
        self.assertEqual(state["state"], "failed")
        self.assertNotEqual((state["setup_result"] or {}).get("result"), "done")
        self.assertFalse(any("ready" in alert for alert in alerts))

    def test_failure_is_tried_again_within_the_budget_then_one_alert(self):
        failed = {"result": "failed", "text": "ouverture de Select Region"}
        calls, state, alerts = self.enter([failed] * 8)
        # Tried at 0, 2, 6, 14, 30 and 46 s: the next would be past 60 s.
        self.assertEqual(len(calls), 6)
        self.assertEqual(state["state"], "failed")
        self.assertEqual(len(alerts), 1)
        self.assertIn("opening Select Region", alerts[0])

    def test_a_failure_then_a_success_farms_without_alert(self):
        failed = {"result": "failed", "text": "écran inattendu"}
        calls, state, alerts = self.enter([failed, {**done(), "verified_setup": True}])
        self.assertEqual(len(calls), 2)
        self.assertEqual(state["state"], "farming", french(state["message_t"]))
        self.assertEqual(alerts, ["Gold Farming ready in 2 s"], "no failure alert, the retry's time in")

    def test_typed_preset_policy_refusal_stops_after_one_attempt(self):
        reason = "Préréglage IV demandé, II lu : changement bloqué, actions en pause"
        blocked = {"result": "failed", "text": reason, "retryable": False,
                   "failure_code": "preset_action_paused"}
        calls, state, alerts = self.enter([blocked, {**done(), "verified_setup": True}])
        self.assertEqual(len(calls), 1)
        self.assertEqual(state["state"], "failed")
        self.assertIn(reason, french(state["message_t"]))
        self.assertEqual(len(alerts), 1)
        self.assertIn(reason, alerts[0])

    def test_identical_text_without_typed_refusal_still_uses_transient_retry(self):
        transient = {"result": "failed",
                     "text": "Préréglage IV demandé, II lu : changement bloqué, actions en pause"}
        calls, state, alerts = self.enter([transient, {**done(), "verified_setup": True}])
        self.assertEqual(len(calls), 2, "retry policy never infers permanent failure from translated text")
        self.assertEqual(state["state"], "farming")
        self.assertEqual(alerts, ["Gold Farming ready in 2 s"])

    def test_retry_backoff(self):
        self.assertEqual([mode_rules.retry_after(n, 0) for n in (1, 2, 3, 4, 5)], [2, 4, 8, 16, 16])
        self.assertIsNone(mode_rules.retry_after(5, 46))
        self.assertEqual(mode_rules.retry_after(4, 30), 16)

    def test_watchdog_health_does_not_clear_a_failed_setup(self):
        failed = {"result": "failed", "text": "écran inattendu"}
        calls, state, alerts = self.enter([failed] * 8, confirm="mpw4")
        self.assertEqual(state["state"], "failed")

    def test_explicit_verified_setup_resolves_a_failed_mode(self):
        failed = {"result": "failed", "text": "écran inattendu"}
        calls, state, alerts = self.enter([failed] * 8, confirm="mpw4", verified_setup=True)
        self.assertEqual(state["state"], "farming", french(state["message_t"]))
        self.assertIn("931", french(state["message_t"]))

    def test_a_confirmation_for_another_mode_changes_nothing(self):
        failed = {"result": "failed", "text": "écran inattendu"}
        calls, state, alerts = self.enter([failed] * 8, confirm="mpw18")
        self.assertEqual(state["state"], "failed")

    def test_a_user_who_plays_makes_it_wait_for_the_next_look(self):
        calls, state, alerts = self.enter(["l’utilisateur joue", {**done(), "verified_setup": True}])
        self.assertEqual(len(calls), 2)
        self.assertEqual(state["state"], "farming")
        self.assertIsNone(state["hold"], "the hold is over")
        self.assertEqual(alerts[0], "Switch to Gold Farming on hold: you are playing. Next try in 5 s.")
        # The fake's sleeps all move one clock: the hold's time is all of it.
        self.assertRegex(alerts[1], r"^Gold Farming ready in (\d+) s \(including \1 s waiting: you were playing\)$")
        self.assertEqual(len(alerts), 2)

    def test_another_holder_is_waited_for_without_a_hold(self):
        calls, state, alerts = self.enter(["bail tenu par mine", {**done(), "verified_setup": True}])
        self.assertEqual(alerts, ["Gold Farming ready in 2 s"])

    def test_the_lease_waited_for_30_min_at_most_then_one_alert(self):
        held = 1 + mode_rules.LEASE_WAIT // mode_rules.BUSY_RETRY
        calls, state, alerts = self.enter(["bail tenu par mine"] * held + [{**done(), "verified_setup": True}], watch_timer=True)
        # mpw4 gave up after LEASE_WAIT (one alert); its timer then ended:
        # back to mpw18, which farms.
        self.assertEqual([mode for _, _, mode in calls], ["mpw4"] * held + ["mpw18"])
        self.assertEqual(alerts[0], "Gold Farming blocked at stage 931: another action is still running after 30 min")
        self.assertEqual(len([a for a in alerts if "blocked" in a]), 1)

    def test_plan_is_said_not_alerted(self):
        calls, state, alerts = self.enter([{"result": "plan", "text": "stage 915 → 931"}])
        self.assertEqual(state["state"], "plan")
        self.assertIn("plan seul", french(state["message_t"]))
        self.assertEqual(alerts, [])


if __name__ == "__main__":
    unittest.main()
