"""The watchdog's rules (features/watchdog_rules.py), offline: the
looks a scripted game gives, one every rules.EVERY seconds, through
judge() and decide(); and features/watchdog.py's Wait on Android's
ANR dialog, on fake ports. Run: python3 -m unittest test_watchdog
"""

import asyncio
import copy
import contextlib
import importlib.util
import logging
import os
import types
import unittest

from test_mode_rules import rules as mode_rules

HERE = os.path.dirname(os.path.abspath(__file__))
spec = importlib.util.spec_from_file_location("watchdog_rules", os.path.join(HERE, "features", "watchdog_rules.py"))
rules = importlib.util.module_from_spec(spec)
spec.loader.exec_module(rules)
spec = importlib.util.spec_from_file_location("watchdog_ports", os.path.join(HERE, "features", "ports.py"))
ports_module = importlib.util.module_from_spec(spec)
spec.loader.exec_module(ports_module)
LOG = ports_module.python_log("slayer-legend")
EXCEPTION = ports_module.exception_log(LOG)
TEXTS = ports_module.text_ports()


def said(text, params):
    """A record's text, as the log reads it (English)."""
    return TEXTS["english"](text) if TEXTS["is_t"](text) else TEXTS["fill"](text, params)


def text_ports(cls):
    """cls with the texts' ports."""
    for name, port in TEXTS.items():
        setattr(cls, name, staticmethod(port))
    return cls

EPOCH = 1_800_000_000.0
# Stage 920's name ends with III in this table; 921 with IV.
NUMERALS = {920: 3, 921: 4}
PROFILE = rules.profile(None, 920)
ALL = ("relaunch", "back_to_battle", "stage_change", "select_preset", "loadout")

BATTLE = {"adb": True, "running": True, "focused": True, "screen": "battle", "numeral": 3}
OTHER_STAGE = {**BATTLE, "numeral": 4}
UNREAD = {**BATTLE, "numeral": None}
SAVER = {"adb": True, "running": True, "focused": True, "screen": "saver"}
MENU = {"adb": True, "running": True, "focused": True, "screen": "menu"}
TITLE = {"adb": True, "running": True, "focused": True, "screen": "title"}
OTHER = {"adb": True, "running": True, "focused": True, "screen": "other"}
CRASH = {"adb": True, "running": True, "focused": False, "crash": True, "screen": None}
ANR = {"adb": True, "running": True, "focused": False, "anr": True, "screen": None}
GONE = {"adb": True, "running": False, "focused": False, "screen": None}
AWAY = {"adb": True, "running": True, "focused": False, "screen": None}
NO_ADB = {"adb": False, "running": None, "focused": False, "screen": None}
NO_CAPTURE = {"adb": True, "running": True, "focused": True, "screen": None}
E = rules.EVERY


def spaced(times):
    """The reminders of one unresolved block: 2 min after the first, then
    further and further apart (rules.REMIND_GAPS; 2026-12-07: 200 phone
    alerts in one night at one every 2 min)."""
    return all(b - a >= rules.REMIND_GAPS[min(i, len(rules.REMIND_GAPS) - 1)]
               for i, (a, b) in enumerate(zip(times, times[1:])))


class Watch:
    """The watchdog's rules on virtual time: one look every rules.EVERY
    seconds; inputs and the lease as the script says."""

    def __init__(self, act=True, available=ALL, kept=None, profile=PROFILE):
        self.memory = rules.fresh(kept)
        self.profile = profile
        self.now = 0.0
        self.input = None
        self.lease = None
        self.mode = "mpw18"
        self.resumed = False
        self.after_mode = False
        self.act = {kind: act for kind in ALL}
        self.available = available
        self.records, self.repairs, self.plans, self.symptoms, self.paused = [], [], [], [], []

    def wall(self):
        return EPOCH + self.now

    def look(self, seen):
        self.now += E
        why = rules.paused(self.mode, self.input, self.now)
        if why:
            if self.mode not in rules.MODE_NAMES:
                self.memory = rules.suspended(self.memory)
            self.paused.append(why)
            return None
        symptom, text, params, self.memory = rules.judge(
            seen, self.profile, NUMERALS.get, self.input, self.resumed, self.memory, self.now, self.after_mode)
        self.resumed = False
        self.symptoms.append(symptom)
        context = {"input_wall": None if self.input is None else EPOCH + self.input, "lease": self.lease,
                   "act": self.act, "available": self.available, "mode": self.profile["mode"]}
        self.memory, actions = rules.decide(self.memory, symptom, text, params, context, self.wall())
        for action in actions:
            if action[0] == "record":
                self.records.append((self.now, *action[1:]))
            elif action[0] == "repair":
                self.repairs.append((self.now, action[1]))
            else:
                self.plans.append((self.now, action[1]))
        return symptom

    def looks(self, seen, count):
        for _ in range(count):
            self.look(seen)

    def tap(self):
        """A user input, half way to the next look."""
        self.input = self.now + E / 2

    def alerts(self):
        """The phone alerts, as their texts read."""
        return [(level, said(text, params)) for _, level, text, params, notify in self.records if notify]

    def kinds(self):
        return [kind for _, kind in self.repairs]

    def notifications(self):
        return [said(text, params) for _, level, text, params, notify in self.records if notify]


class InputMenuScheduler(unittest.TestCase):
    """Run the public startup loop with real screen readers and virtual time."""

    def run_watch(self, *, inputs=(41.3,), mode='mpw4', known=True, held=False,
                  capture_cost=0, saved=None, duration=55, recover_failure=False):
        import test_screen_model as model
        feature = model.load('features/watchdog')
        coroutines, captures, repairs = [], [], []
        battle = model.made('battle')
        menu = model.screen('battle_emerald', 'character_growth_header', 'character_close_tab_lit_480')
        logs = []
        registered, stored = {}, copy.deepcopy(saved or {})
        def save():
            stored.update({name: copy.deepcopy(snapshot()) for name, snapshot in registered.items()})

        @text_ports
        class Ports:
            Busy = ports_module.Busy
            store = types.SimpleNamespace(saved=stored, register=lambda name, snapshot: registered.update({name: snapshot}), save=save)
            enabled = staticmethod(lambda: True)
            log = staticmethod(lambda *a: logs.append(a))
            exception = staticmethod(lambda *a: logs.append(a))
            respond = staticmethod(lambda body, status=200: body)
            spawn = staticmethod(coroutines.append)
            action_allowed = staticmethod(lambda *a: False)

            class clock:
                now = 0.
                monotonic = staticmethod(lambda: Ports.clock.now)
                wall = staticmethod(lambda: EPOCH + Ports.clock.now)
                @staticmethod
                async def sleep(seconds):
                    if asyncio.current_task().get_name() == 'slayer-watchdog-reminders':
                        await asyncio.Event().wait()
                    if Ports.clock.now + seconds > duration:
                        raise asyncio.CancelledError
                    Ports.clock.now += seconds
                    await asyncio.sleep(0)

            @staticmethod
            def last_input():
                stamps = [stamp for stamp in inputs if stamp <= Ports.clock.now]
                return {'monotonic': stamps[-1], 'wall': EPOCH + stamps[-1]} if stamps else None

            @staticmethod
            async def user_input():
                return Ports.last_input()

            @staticmethod
            async def running(): return True
            @staticmethod
            async def dialog(): return None
            @staticmethod
            async def focus(): return {'game': True, 'window': 'game'}
            @staticmethod
            async def capture(max_age):
                captures.append((Ports.clock.now, max_age))
                Ports.clock.now += capture_cost
                return menu if Ports.clock.now >= inputs[0] else battle
            @staticmethod
            async def analyse(fn, *args): return fn(*args)
            @staticmethod
            async def notify(text): return True

        Ports.lease = types.SimpleNamespace(last_input=Ports.last_input,
                state=lambda: {'holder': 'user'} if held else None)
        async def recover(name):
            repairs.append((Ports.clock.now, name))
            return ({'result': 'failed', 'text_t': Ports.t('Character Growth non reconnu : panneau laissé ouvert')}
                    if recover_failure else {'result': 'done', 'text_t': None})
        async def read_controls(): return None
        farming = {'switches': lambda: {'stage_change': 'plan', 'preset': 'plan'},
                   'back_to_battle': recover, 'menu_recoverable': lambda shot: known and model.screens.character_growth(shot),
                   'menu_recovery_key': lambda shot: 'character_growth' if known and model.screens.character_growth(shot) else None,
                   'battle_stage': lambda shot, *args: 920, 'read_controls': read_controls}
        built = feature.watchdog(Ports, model.screens,
                    types.SimpleNamespace(read_battle=lambda shot: 3, progress=lambda shot: .5),
                    rules, NUMERALS.get,
                    {'state': lambda: {'mode': mode, 'state': 'farming'}, 'confirm': lambda *a: None},
                    {'state': lambda: {'enabled': mode == 'mine'}},
                    {'running': lambda: False}, lambda name: {'stage': 920}, farming)
        async def run():
            await built['startup'][0](None)
            with self.assertRaises(asyncio.CancelledError):
                await coroutines[0]
        asyncio.run(run())
        self.saved_menu_state = stored
        return captures, repairs, built['api']['look'](), logs

    def test_two_fresh_menu_reads_start_at_pause_expiry_not_sixty_seconds_later(self):
        captures, repairs, _, logs = self.run_watch()
        self.assertEqual([round(at, 2) for at, age in captures], [15, 30, 49.3, 49.55])
        self.assertEqual([age for at, age in captures][-2:], [0, 0])
        self.assertEqual(repairs, [(49.55, 'mpw4')])
        self.assertFalse(any('failed' in str(line).lower() for line in logs), logs)

    def test_capture_cost_is_added_without_reusing_a_cached_frame(self):
        captures, repairs, _, _ = self.run_watch(capture_cost=.4)
        self.assertEqual([age for at, age in captures][-2:], [0, 0])
        self.assertGreaterEqual(repairs[0][0], 49.3 + 2 * .4 + rules.MENU_CONFIRM)
        self.assertLess(repairs[0][0], 51)

    def test_a_second_input_resets_the_pause_before_any_recovery(self):
        captures, repairs, _, _ = self.run_watch(inputs=(41.3, 45.8), duration=58)
        self.assertEqual([round(at, 2) for at, age in captures][-2:], [53.8, 54.05])
        self.assertEqual(repairs, [(54.05, 'mpw4')])

    def test_input_between_confirmations_requires_two_new_post_pause_captures(self):
        captures, repairs, _, _ = self.run_watch(inputs=(41.3, 49.4), duration=60)
        self.assertEqual([round(at, 2) for at, age in captures][-3:], [49.3, 57.4, 57.65])
        self.assertEqual([age for at, age in captures][-3:], [0, 0, 0])
        self.assertEqual(repairs, [(57.65, 'mpw4')])

    def test_unknown_menus_and_other_modes_do_not_get_fast_recovery(self):
        _, repairs, _, _ = self.run_watch(known=False)
        self.assertEqual(repairs, [])
        for mode in ('free', 'agent', 'mine'):
            _, repairs, _, _ = self.run_watch(mode=mode)
            self.assertEqual(repairs, [], mode)

    def test_held_lease_and_failure_backoff_are_not_bypassed(self):
        memory = rules.menu_observed(rules.fresh(), 'mpw4', {'stage': 920}, 'character_growth')
        memory['backoff']['back_to_battle'] = {'failures': 2, 'next': EPOCH + 1000, 'delay': 120, 'said': []}
        for kwargs in ({'held': True}, {'saved': {'watchdog': rules.persisted(memory)}}):
            _, repairs, _, _ = self.run_watch(**kwargs)
            self.assertEqual(repairs, [])

    def test_legacy_context_never_rearms_or_moves_in_free_or_agent(self):
        saved = {'watchdog': {'backoff': {'back_to_battle': {
            'failures': 8, 'next': EPOCH + 1000, 'delay': 1800, 'said': []}}}}
        for name in ('free', 'agent'):
            _, repairs, _, _ = self.run_watch(mode=name, saved=saved, duration=90)
            self.assertEqual(repairs, [])
            self.assertNotIn('menu_context', self.saved_menu_state['watchdog'])
            self.assertEqual(self.saved_menu_state['watchdog']['backoff'], saved['watchdog']['backoff'])

    def test_legacy_backoff_gets_one_bounded_reobservation_not_an_aggressive_loop(self):
        saved = {'watchdog': {'backoff': {'back_to_battle': {
            'failures': 8, 'next': EPOCH + 1000, 'delay': 1800, 'said': []}}}}
        captures, repairs, look, _ = self.run_watch(saved=saved, duration=90, recover_failure=True)
        self.assertEqual(len(repairs), 1)
        self.assertGreaterEqual(repairs[0][0], 46.55)
        self.assertTrue(look['blocked'])
        self.assertIn('Dernier échec', str(look['message_t']))
        failure = self.saved_menu_state['watchdog']
        self.assertEqual(failure['backoff']['back_to_battle']['failures'], 1)
        _, after_restart, restored, _ = self.run_watch(saved={'watchdog': failure}, duration=55)
        self.assertEqual(after_restart, [])
        self.assertTrue(restored['blocked'])
        self.assertIn('Character Growth', str(restored['message_t']))

    def test_gateway_observation_window_is_not_shortened(self):
        captures, repairs, _, _ = self.run_watch(inputs=(0,), duration=53)
        self.assertEqual([round(at, 2) for at, age in captures], [8, 23, 38, 53])
        self.assertEqual(repairs[0], (38, 'mpw4'))


class MenuBackoffContext(unittest.TestCase):
    def failing(self, route=None, stage=970):
        memory = rules.menu_observed(rules.fresh(), 'soul', {'stage': stage}, route)
        memory, _ = rules.failure(memory, 'back_to_battle', EPOCH, 0, 'soul')
        memory['menu_failure'] = {'text_t': rules.t('panne de fermeture'), 'at': EPOCH}
        memory['watch']['back_to_battle'] = EPOCH + rules.WATCH_AFTER_FAILURE
        return memory

    def test_same_context_and_transient_unknown_preserve_backoff_after_restart(self):
        memory = self.failing('character_enhance')
        expected = copy.deepcopy(memory['backoff'])
        for route in ('character_enhance', None, 'character_enhance'):
            memory = rules.menu_observed(rules.fresh(rules.persisted(memory)), 'soul', {'stage': 970}, route)
            self.assertEqual(memory['backoff'], expected)
            self.assertIsNotNone(memory['menu_failure'])

    def test_new_target_or_route_rearms_once_and_return_restores_its_own_failure(self):
        memory = self.failing('character_enhance')
        expected = copy.deepcopy(memory['backoff'])
        for target, route in (({'stage': 974}, 'character_enhance'), ({'stage': 970}, 'character_growth')):
            changed = rules.menu_observed(memory, 'soul', target, route)
            self.assertNotIn('back_to_battle', changed['backoff'])
            self.assertIsNone(changed['menu_failure'])
            changed, _ = rules.failure(changed, 'back_to_battle', EPOCH + 5, 0, 'soul')
            repeated = rules.menu_observed(rules.fresh(rules.persisted(changed)), 'soul', target, route)
            self.assertEqual(repeated['backoff'], changed['backoff'])
            memory = rules.menu_observed(repeated, 'soul', {'stage': 970}, 'character_enhance')
            self.assertEqual(memory['backoff'], expected)
            self.assertEqual(memory['watch']['back_to_battle'], EPOCH + rules.WATCH_AFTER_FAILURE)

    def test_unknown_to_known_rearms_once_but_same_known_failure_keeps_delay(self):
        memory = self.failing()
        memory = rules.menu_observed(memory, 'soul', {'stage': 970}, 'character_enhance')
        self.assertNotIn('back_to_battle', memory['backoff'])
        memory, _ = rules.failure(memory, 'back_to_battle', EPOCH + 5, 0, 'soul')
        again = rules.menu_observed(memory, 'soul', {'stage': 970}, 'character_enhance')
        self.assertEqual(again['backoff'], memory['backoff'])


class Timing(unittest.TestCase):
    def test_a_crash_is_alerted_and_relaunched_within_30_s(self):
        w = Watch()
        w.looks(BATTLE, 4)
        crashed = w.now
        w.looks(CRASH, 2)
        self.assertEqual(w.repairs, [(crashed + 2 * E, "relaunch")])
        alert = [t for t, level, text, params, notify in w.records if notify]
        self.assertEqual(alert, [crashed + 2 * E], "the alert goes out with the repair")

    def test_the_title_screen_is_relaunched(self):
        w = Watch()
        w.looks(BATTLE, 4)
        w.looks(TITLE, 2)
        self.assertEqual(w.kinds(), ["relaunch"])


class ProgressObservation(unittest.TestCase):
    def test_missing_bar_alerts_after_two_minutes_without_claiming_stall(self):
        kept = rules.bar_fresh()
        for now in range(0, 121, 15):
            kept, stalled = rules.bar_look(kept, None, now)
            self.assertIsNone(stalled)
            self.assertEqual(rules.bar_unverified(kept, now), now >= 120)
        for screen, park in (("battle", False), ("parked", True)):
            seen = {**BATTLE, "screen": screen, "progress_unverified": True}
            profile = {**PROFILE, "park": park}
            symptom, text, _, _ = rules.judge(seen, profile, NUMERALS.get, None, False, rules.fresh(), 120)
            self.assertEqual(symptom, "progress_unverified")
            self.assertNotIn("stalled", text.lower())
            self.assertIsNone(rules.REPAIRS[symptom])
        kept, _ = rules.bar_look(kept, 0.3, 121)
        self.assertFalse(rules.bar_unverified(kept, 999))
        self.assertFalse(rules.bar_unverified(rules.bar_fresh(), 999))

    def test_missing_bar_reminders_repeat_without_any_repair(self):
        w = Watch()
        w.looks({**BATTLE, "progress_unverified": True}, 26)
        times = [at for at, _, _, _, notify in w.records if notify]
        self.assertEqual(times, [15, 135])
        self.assertEqual(w.repairs, [])

    def test_missing_bar_does_not_apply_outside_combat(self):
        w = Watch(available=())
        w.looks({**SAVER, "progress_unverified": True}, 20)
        self.assertEqual(w.alerts(), [])
        for mode in ("free", "agent"):
            w.mode = mode
            w.looks({**BATTLE, "progress_unverified": True}, 20)
            self.assertEqual(w.alerts(), [])


class AlertReminders(unittest.TestCase):
    def test_failed_delivery_retries_bounded_without_erasing_other_incidents(self):
        w = Watch(available=())
        w.looks(GONE, 2)
        first = w.wall()
        before = rules.notification_failed(w.memory, "adb_missing", first)
        self.assertEqual(before, w.memory)
        w.memory = rules.notification_failed(w.memory, "relaunch", first)
        w.look(GONE)
        self.assertEqual(len(w.alerts()), 1)
        w.look(GONE)
        self.assertEqual(len(w.alerts()), 2)
        self.assertEqual(w.memory["alerts"], 2)

    def test_a_night_blocked_is_a_handful_of_alerts_not_hundreds(self):
        # 2026-12-06/07: blocked from 23:00 (Google sign-in), one alert
        # every 2 min, 200 phone alerts and the day's quota spent.
        w = Watch(available=())
        w.looks(GONE, 9 * 60 * 60 // E)
        self.assertLessEqual(len(w.alerts()), 7)

    def test_twelve_hours_repeat_every_two_minutes_without_repairs(self):
        for seen in (GONE, OTHER, NO_ADB, {**BATTLE, "stalled": 90}):
            with self.subTest(seen=seen):
                w = Watch(available=())
                w.looks(seen, 12 * 60 * 60 // E)
                times = [at for at, _, _, _, notify in w.records if notify]
                # 2 min, 10 min, 30 min, 1 h, then every 4 h: a dozen, not 360.
                self.assertTrue(5 <= len(times) <= 8, times)
                self.assertEqual([b - a for a, b in zip(times, times[1:])][:5], list(rules.REMIND_GAPS))
                self.assertEqual(w.repairs, [])

    def test_changed_failure_family_is_announced_independently(self):
        w = Watch(available=())
        w.looks(OTHER, 4)
        w.looks(NO_ADB, 2)
        self.assertEqual(len(w.alerts()), 2)
        self.assertIn("adb does not answer", w.alerts()[-1][1])
        w.looks(NO_ADB, 7)
        self.assertEqual(len(w.alerts()), 2)
        w.look(NO_ADB)
        self.assertEqual(len(w.alerts()), 3)

    def test_unavailable_observations_are_bounded_and_never_repaired(self):
        for seen in (NO_CAPTURE, {**BATTLE, "focused": None}):
            w = Watch()
            w.looks(seen, 8)
            self.assertEqual(w.alerts(), [])
            w.looks(seen, 18)
            times = [at for at, _, _, _, notify in w.records if notify]
            self.assertEqual(times, [150, 270])
            self.assertEqual(w.repairs, [])

    def test_free_play_stops_reminders_and_keeps_gateway_alert_total(self):
        w = Watch(available=())
        w.looks(GONE, 10)
        total = w.memory["alerts"]
        w.mode = "free"
        w.looks(GONE, 100)
        self.assertEqual(w.memory["alerts"], total)
        self.assertEqual(len(w.alerts()), total)


class Alerts(unittest.TestCase):
    def test_one_alert_after_two_looks_then_one_back(self):
        w = Watch(available=())
        w.looks(BATTLE, 4)
        w.look(GONE)
        self.assertEqual(w.alerts(), [])
        w.looks(GONE, 8)
        self.assertEqual(w.alerts(), [("warning", "Gear Farming: the game is not running")])
        w.looks(BATTLE, 3)
        self.assertEqual(len(w.alerts()), 1, "well for less than a minute: not back yet")
        w.look(BATTLE)
        self.assertEqual(w.alerts()[1:], [("normal", "Gear Farming: monitoring is stable again")])
        self.assertEqual(rules.counters(w.memory, w.wall())["alerts"], 1)

    def test_adb_missing_is_an_error_and_never_repaired(self):
        w = Watch()
        w.looks(NO_ADB, 8)
        self.assertEqual(w.alerts(), [("error", "Gear Farming: adb does not answer: the emulator or adb is missing")])
        self.assertEqual(w.repairs, [])


class OtherScreen(unittest.TestCase):
    def test_another_screen_is_never_tapped_and_alerted_after_60_s(self):
        w = Watch()
        w.looks(BATTLE, 4)
        w.looks(OTHER, 3)
        self.assertEqual(w.alerts(), [], "a stage transition or a loading screen")
        w.look(OTHER)
        self.assertEqual(w.alerts(), [("error", "Gear Farming: unknown screen: no text read; farming blocked")])
        w.looks(OTHER, 40)
        self.assertEqual((w.repairs, w.plans), ([], []))

    def test_relaunched_once_the_game_is_not_in_front(self):
        w = Watch()
        w.looks(BATTLE, 4)
        w.looks(OTHER, 3)
        # The first look with another app in front only says "to confirm".
        w.looks(AWAY, rules.AWAY_AFTER)
        self.assertEqual(w.kinds(), [])
        w.look(AWAY)
        self.assertEqual(w.kinds(), ["relaunch"])


class Level(unittest.TestCase):
    def test_each_symptom_has_its_alert_level(self):
        self.assertEqual([rules.level(s) for s in (None, "unknown", "pending")], [None] * 3)
        self.assertEqual(rules.level("progress_stalled"), "error")
        self.assertEqual(rules.level("not_running"), "warning")
        self.assertEqual({rules.level(s) for s in rules.ERRORS}, {"error"})


class Pauses(unittest.TestCase):
    def test_input_wake_targets_the_end_of_the_eight_second_pause(self):
        self.assertEqual(rules.input_wake_delay(106.7, 115, 108), 1)
        self.assertAlmostEqual(rules.input_wake_delay(107.8, 115, 108), 0.2)
        self.assertEqual(rules.input_wake_delay(108, 115, None), 1)

    def test_an_input_pauses_8_s_from_the_last_one(self):
        self.assertEqual(rules.PAUSE_AFTER_INPUT, 8)
        self.assertEqual(rules.paused("mpw18", 100, 107.9), "En pause : l’utilisateur joue")
        self.assertIsNone(rules.paused("mpw18", 100, 108))
        self.assertEqual(rules.paused("mpw18", 107, 108), "En pause : l’utilisateur joue")
        w = Watch()
        w.looks(BATTLE, 4)
        w.tap()
        w.look(GONE)
        self.assertEqual(w.paused, ["En pause : l’utilisateur joue"], "7.5 s after the input is inside the 8 s pause")
        w.look(GONE)
        self.assertEqual(len(w.paused), 1, "22.5 s after the input the pause is over")
        self.assertEqual(w.symptoms[-1], "not_running")

    def test_a_menu_is_a_disruption_after_60_s_with_no_input(self):
        w = Watch()
        w.looks(BATTLE, 4)
        w.looks(MENU, 4)
        self.assertNotIn("menu", w.symptoms)
        w.look(MENU)
        self.assertEqual(w.symptoms[-1], "menu", "the first look more than 60 s after it was first seen")

    def test_a_user_who_plays_in_the_menus_is_no_disruption(self):
        w = Watch()
        for _ in range(10):
            w.tap()
            w.looks(MENU, 4)
        self.assertNotIn("menu", w.symptoms)
        self.assertEqual(w.repairs, [])

    def test_a_menu_when_a_mode_ends_has_no_grace(self):
        w = Watch()
        w.mode = "mpw4"
        w.looks(MENU, 3)
        w.mode, w.resumed = "mpw18", True
        self.assertEqual(w.look(MENU), "menu")

    def test_a_menu_is_back_to_battle_not_a_relaunch(self):
        w = Watch()
        w.looks(BATTLE, 4)
        w.looks(MENU, 6)
        self.assertEqual(w.kinds(), ["back_to_battle"])
        self.assertEqual(w.repairs[0][0], 4 * E + 6 * E, "60 s of grace, then two looks")


class Suspension(unittest.TestCase):
    def test_free_play_suspends_it(self):
        w = Watch()
        w.mode = "free"
        w.looks(GONE, 10)
        self.assertEqual((w.symptoms, w.alerts(), w.repairs), ([], [], []))
        self.assertEqual(w.paused[-1], "Jeu libre : rien n’est surveillé")

    def test_a_modes_entry_suspends_it(self):
        self.assertEqual(rules.paused("mpw4", None, 100, moving=True), "En pause : entrée dans le mode {mode}")
        self.assertIsNone(rules.paused("mpw4", None, 100))
        self.assertIsNone(rules.paused("mine", None, 100))

    def test_a_suspension_starts_over(self):
        w = Watch(available=())
        w.looks(BATTLE, 4)
        w.look(GONE)
        w.mode = "free"
        w.look(GONE)
        w.mode = "mpw18"
        w.look(GONE)
        self.assertEqual(w.alerts(), [], "one bad look, then one: no two in a row")


class Saver(unittest.TestCase):
    def test_power_saving_mode_is_well_with_no_stage(self):
        w = Watch()
        w.looks(SAVER, 10)
        self.assertEqual(set(w.symptoms), {None})
        self.assertEqual((w.alerts(), w.repairs), ([], []))

    def test_only_a_battle_look_says_wrong_stage(self):
        w = Watch()
        w.looks(UNREAD, 5)
        self.assertEqual(set(w.symptoms), {None}, "unread is not wrong")
        w.looks(OTHER_STAGE, 2)
        self.assertEqual(w.symptoms[-1], "wrong_stage")
        self.assertEqual(w.alerts(), [("warning", "Gear Farming: wrong stage, not 920")])
        self.assertEqual(w.kinds(), ["stage_change"])


class Repairs(unittest.TestCase):
    def test_the_first_looks_after_a_start_only_observe(self):
        w = Watch()
        w.looks(GONE, 2)
        self.assertEqual(w.repairs, [])
        w.look(GONE)
        self.assertEqual(w.kinds(), ["relaunch"])

    def test_one_repair_then_its_verification(self):
        w = Watch()
        w.looks(GONE, 3)
        w.look(BATTLE)
        self.assertIn("Action verified: {repair}", [r[2] for r in w.records])
        self.assertEqual(w.memory["verifying"], None)

    def test_a_repair_that_did_not_take_is_watched_2_minutes(self):
        w = Watch()
        w.looks(GONE, 3)
        w.look(GONE)
        w.looks(GONE, 7)
        self.assertEqual(len(w.repairs), 1, "no relaunch during the passive watch")
        self.assertEqual(rules.counters(w.memory, w.wall())["bad_in_a_row"], 11, "a repair does not reset it")
        self.assertEqual(len(w.alerts()), 3, "initial alert, first failure and two-minute reminder")
        without = [r for r in w.records if str(r[2]).startswith("Action incomplete")]
        self.assertEqual([(r[1], r[4]) for r in without], [("warning", True)], "the first failure: a phone alert")
        self.assertEqual(without[0][3], {"repair": TEXTS["t"]("relance du jeu"), "minutes": 1})
        w.look(GONE)
        self.assertEqual(len(w.repairs), 2)

    def test_a_restart_never_resumes_a_repair(self):
        w = Watch()
        w.looks(GONE, 3)
        self.assertEqual(w.memory["verifying"], "relaunch")
        again = Watch(kept=rules.persisted(w.memory))
        again.now = w.now
        self.assertEqual(again.memory["verifying"], None)
        again.looks(GONE, 2)
        self.assertEqual(again.repairs, [], "observes its first two looks")

    def test_relaunch_and_back_to_battle_are_never_plan_only(self):
        w = Watch(act=False)
        w.looks(GONE, 3)
        w.looks(BATTLE, 1)
        w.looks(MENU, 6)
        self.assertEqual(w.kinds(), ["relaunch", "back_to_battle"])
        self.assertEqual(w.plans, [])

    def test_a_plan_only_stage_change_says_its_plan_once(self):
        w = Watch(act=False)
        w.looks(BATTLE, 3)
        w.looks(OTHER_STAGE, 20)
        self.assertEqual(w.repairs, [])
        self.assertEqual(w.plans, [(5 * E, "stage_change")])

    def test_a_lease_defers_the_repair_and_says_so_once(self):
        w = Watch()
        w.lease = "fps"
        w.looks(GONE, 10)
        self.assertEqual(w.repairs, [])
        deferred = [r[1:] for r in w.records if str(r[2]).startswith("Repair deferred")]
        self.assertEqual(deferred, [("normal", "Repair deferred: lease held by {holder}", {"holder": "fps"},
                                     False)])
        w.lease = None
        w.look(GONE)
        self.assertEqual(len(w.repairs), 1)

    def test_a_repair_not_learned_yet_is_an_alert_only(self):
        w = Watch(available=("relaunch", "back_to_battle"))
        w.looks(BATTLE, 4)
        w.looks(OTHER_STAGE, 10)
        self.assertEqual(w.repairs, [])
        self.assertEqual(len(w.alerts()), 2)


class Backoff(unittest.TestCase):
    """Each kind backs off on its own after real failures: 1, 2, 4, 8, 16,
    then 30 minutes, never for good; few alerts; a durable recovery starts
    it over. On virtual time, a look every rules.EVERY seconds."""

    def gone_for(self, w, seconds):
        end = w.now + seconds
        while w.now < end:
            w.look(GONE)

    def test_the_delays(self):
        self.assertEqual([rules.delay(n) for n in range(9)], [0, 60, 120, 240, 480, 960, 1800, 1800, 1800])
        self.assertEqual((rules.delay(3, 1.0), rules.delay(3, -1.0)), (264.0, 216.0), "±10 %")

    def test_three_hours_gone_tries_on_and_on_further_apart(self):
        w = Watch()
        self.gone_for(w, 3 * 3600)
        times = [t for t, _ in w.repairs]
        gaps = [b - a for a, b in zip(times, times[1:])]
        # After each failure (seen a look later): its delay, the 2-minute
        # passive watch at least.
        for gap, wanted in zip(gaps, [120, 120, 240, 480, 960, 1800, 1800]):
            self.assertGreaterEqual(gap, wanted + E, gaps)
            self.assertLess(gap, wanted + 3 * E, gaps)
        self.assertGreaterEqual(times[-1], 3 * 3600 - 1800 - 3 * E, "it never stops")
        self.assertIn(rules.counters(w.memory, w.wall())["next_attempt"]["relaunch"]["failures"],
                      (len(times) - 1, len(times)))

    def test_the_alerts_first_failure_8_min_30_min_then_silence(self):
        w = Watch()
        self.gone_for(w, 3 * 3600)
        self.assertEqual([n for n in w.notifications() if "the game is not running" not in n], [
            "Action incomplete: game relaunch; verification failed, next attempt in 1 min",
            "Gear Farming: game relaunch still failing, next attempt in 8 min",
            "Gear Farming: game relaunch still failing, next attempt in 30 min"])
        self.assertFalse([r for r in w.records if "stuck" in said(r[2], r[3]).lower()])

    def test_the_status_says_when_the_next_try_is(self):
        w = Watch()
        self.gone_for(w, 600)
        self.assertGreater(rules.waiting(w.memory, "not_running", w.wall()), 0)
        self.assertIsNone(rules.waiting(w.memory, "menu", w.wall()))

    def test_a_durable_recovery_starts_over_a_short_one_does_not(self):
        w = Watch()
        self.gone_for(w, 15 * 60)
        failures = w.memory["backoff"]["relaunch"]["failures"]
        last = w.memory["backoff"]["relaunch"]["delay"]
        self.assertGreaterEqual(last, 480)
        # Two minutes of battle: shorter than the last delay.
        w.looks(BATTLE, 8)
        self.assertEqual(w.memory["backoff"]["relaunch"]["failures"], failures)
        # The last delay of battle: durable.
        w.looks(BATTLE, int(last // E) + 1)
        self.assertEqual(w.memory["backoff"], {})
        self.assertEqual(w.notifications()[-1], "Gear Farming: monitoring is stable again")

    def test_a_short_delay_needs_the_5_minute_floor(self):
        w = Watch()
        self.gone_for(w, 90)
        self.assertEqual(w.memory["backoff"]["relaunch"]["failures"], 1)
        w.looks(BATTLE, rules.RECOVERY_FLOOR // E - 1)
        self.assertIn("relaunch", w.memory["backoff"])
        w.looks(BATTLE, 2)
        self.assertEqual(w.memory["backoff"], {})

    def test_the_backoff_survives_a_gateway_restart(self):
        w = Watch()
        self.gone_for(w, 15 * 60)
        state = w.memory["backoff"]["relaunch"]
        again = Watch(kept=rules.persisted(w.memory))
        again.now = w.now
        self.assertEqual(again.memory["backoff"]["relaunch"], state)
        while again.wall() < state["next"] - E:
            again.look(GONE)
        self.assertEqual(again.repairs, [], "no attempt before its next time")
        again.looks(GONE, 3)
        self.assertEqual(again.kinds(), ["relaunch"])
        self.assertEqual(rules.kept_backoff({"relaunch": {"failures": "x"}, "nope": {}}), {})

    def test_a_deferral_or_a_plan_does_not_count(self):
        w = Watch()
        w.lease = "fps"
        w.looks(GONE, 20)
        self.assertEqual((w.repairs, w.memory["backoff"]), ([], {}))
        w = Watch(act=False)
        w.looks(BATTLE, 3)
        w.looks(OTHER_STAGE, 20)
        self.assertEqual(w.memory["backoff"], {})
        # A repair the feature deferred (Busy): not_run, then the same symptom.
        w = Watch()
        w.looks(GONE, 3)
        w.memory = rules.not_run(w.memory, "relaunch")
        w.look(GONE)
        self.assertEqual(w.memory["backoff"], {})
        self.assertFalse([r for r in w.records if str(r[2]).startswith("Action incomplete")])

    def test_a_sequence_that_stopped_counts_once(self):
        w = Watch()
        w.looks({**BATTLE, "stage": 921}, 3)
        self.assertEqual(w.memory["verifying"], "stage_change")
        w.memory, said = rules.stopped(w.memory, "stage_change", w.wall())
        self.assertEqual([a[4] for a in said], [True])
        w.look({**BATTLE, "stage": 921})
        self.assertEqual(w.memory["backoff"]["stage_change"]["failures"], 1)

    def test_a_user_input_keeps_the_delay(self):
        w = Watch()
        self.gone_for(w, 15 * 60)
        before = dict(w.memory["backoff"]["relaunch"])
        w.tap()
        w.looks(GONE, 5)
        self.assertEqual(w.memory["backoff"]["relaunch"], before)

    def test_retry_now_starts_the_kind_over(self):
        w = Watch()
        self.gone_for(w, 15 * 60)
        w.memory = rules.retry(w.memory, "relaunch")
        count = len(w.repairs)
        w.look(GONE)
        self.assertEqual(len(w.repairs), count + 1, "at once")

    def test_each_kind_backs_off_on_its_own(self):
        w = Watch()
        self.gone_for(w, 15 * 60)
        w.looks(BATTLE, 1)
        w.looks(MENU, 6)
        self.assertEqual(w.kinds()[-1], "back_to_battle")
        self.assertNotIn("back_to_battle", w.memory["backoff"])


class Profile(unittest.TestCase):
    LOADOUT = {"preset": "III", "soul_weapon": {"id": 32, "variant": "Gold"}, "weapon": "Ambition"}

    def test_the_stage_and_the_modes_loadout(self):
        self.assertEqual(rules.profile(None, 920),
                         {"mode": "mpw18", "park": False, "stage": 920, "preset": None, "soul_weapon": None})
        self.assertEqual(rules.profile(self.LOADOUT, 915, "mpw4", park=True),
                         {"mode": "mpw4", "park": True, "stage": 915, "preset": "III",
                          "soul_weapon": {"id": 32, "variant": "Gold"}})
        self.assertFalse(rules.profile(None, None, "mine", park=True)["park"])
        self.assertIsNone(rules.profile({}, None)["stage"], "no mpw18 stage chosen yet")
        for bad in ({"preset": "VI"}, {"preset": 3}, {"soul_weapon": {"id": "32"}}, {"soul_weapon": 32}, 3):
            profile = rules.profile(bad, 920)
            self.assertEqual((profile["preset"], profile["soul_weapon"]), (None, None), bad)

    def test_a_wrong_preset_read_on_battle_is_its_symptom(self):
        profile = rules.profile(self.LOADOUT, 920)
        seen = {**BATTLE, "battle_settings": "II"}
        symptom, _, params, _ = rules.judge(seen, profile, NUMERALS.get, None, False, rules.fresh(), 60)
        self.assertEqual((symptom, params), ("wrong_battle_settings", {"preset": "III"}))
        unread = rules.judge(BATTLE, profile, NUMERALS.get, None, False, rules.fresh(), 60)[0]
        self.assertIsNone(unread, "not read is not wrong")


class StageAndControls(unittest.TestCase):
    """The stage read whole (region and numeral), and the preset and AUTO
    read on the unfolded controls, with the stage change feature's repairs."""

    def test_another_region_with_the_same_numeral_is_a_wrong_stage(self):
        # 940 ends with the same numeral as 920: read whole, it is wrong.
        seen = {**BATTLE, "stage": 940}
        symptom, _, params, _ = rules.judge(seen, PROFILE, NUMERALS.get, None, False, rules.fresh(), 60)
        self.assertEqual((symptom, params), ("wrong_stage", {"stage": 920}))
        good = rules.judge({**BATTLE, "stage": 920}, PROFILE, NUMERALS.get, None, False, rules.fresh(), 60)
        self.assertEqual((good[0], good[1]), (None, "OK (stage {stage})"))

    def test_wrong_stage_is_farmed_back_with_its_backoff(self):
        w = Watch()
        w.looks({**BATTLE, "stage": 921}, 4)
        self.assertEqual(w.kinds(), ["stage_change"])
        w.looks({**BATTLE, "stage": 921}, 40)
        # 10 minutes: tries at about 1, 3 (the 2-minute watch), 5 and 9 minutes.
        self.assertEqual(w.kinds().count("stage_change"), 4, w.repairs)
        self.assertEqual(w.memory["backoff"]["stage_change"]["failures"], 4)

    def test_auto_off_is_no_symptom_and_never_a_repair(self):
        # The AUTO button is never tapped (the user, 2026-10-22).
        w = Watch()
        w.looks({**BATTLE, "auto": "off"}, 6)
        self.assertEqual(w.symptoms, [None] * 6)
        self.assertEqual((w.kinds(), w.plans), ([], []))
        self.assertNotIn("auto_on", rules.REPAIR_NAMES)
        self.assertNotIn("auto_off", rules.SYMPTOMS)

    def test_a_switch_on_plan_plans_once(self):
        w = Watch(act=False, profile=rules.profile({"preset": "III"}, 920))
        w.looks({**BATTLE, "battle_settings": "II"}, 6)
        self.assertEqual(w.kinds(), [])
        self.assertEqual([kind for _, kind in w.plans], ["select_preset"])


class GoldAtZero(unittest.TestCase):
    """gold/s at 0 over a full window, two fresh readings in a row: AUTO is
    read at once. A trigger, never a proof, and never a tap: read ON, one
    alert."""

    def zeros(self, readings):
        """rules.gold_zero over (rate, span, age) readings, one new sample
        each (age seconds old; rate "none": no gold reading); the triggers."""
        kept, triggers = rules.gold_fresh(), []
        for i, (rate, span, age) in enumerate(readings):
            wall = EPOCH + E * i
            gold = None if rate == "none" else {"rate": rate, "span": span, "last": wall - age}
            kept, trigger = rules.gold_zero(kept, gold, wall)
            triggers.append(trigger)
        return kept, triggers

    def test_two_fresh_zero_readings_over_a_full_window_trigger_once(self):
        self.assertEqual(self.zeros([(0, 300, 5)] * 4)[1], [False, True, False, False])

    def test_a_short_window_or_no_rate_or_gold_above_0_starts_over(self):
        self.assertEqual(self.zeros([(0, 300, 5), (0, 200, 5), (0, 300, 5)])[1], [False] * 3)
        self.assertEqual(self.zeros([(0, 300, 5), (None, 300, 5), (0, 300, 5)])[1], [False] * 3)
        self.assertEqual(self.zeros([(0, 300, 5), (12.5, 300, 5), (0, 300, 5)])[1], [False] * 3)
        self.assertEqual(self.zeros([(0, 300, 5), (12.5, 300, 5), (0, 300, 5), (0, 300, 5)])[1],
                         [False, False, False, True])

    def test_a_stale_sample_or_none_is_not_a_reading(self):
        # The gold feature off the battle screen: its last sample grows old.
        self.assertEqual(self.zeros([(0, 300, 5), (0, 300, 60), (0, 300, 60)])[1], [False] * 3)
        self.assertEqual(self.zeros([(0, 300, 5), ("none", 0, 0), (0, 300, 5)])[1], [False, False, True])

    def test_the_same_sample_twice_is_one_reading(self):
        kept, trigger = rules.gold_zero(rules.gold_fresh(), {"rate": 0, "span": 300, "last": EPOCH}, EPOCH + 1)
        kept, trigger = rules.gold_zero(kept, {"rate": 0, "span": 300, "last": EPOCH}, EPOCH + 16)
        self.assertEqual((kept["zeros"], trigger), (1, False))

    def test_zero_gold_is_one_alert_until_gold_is_back(self):
        kept, _ = self.zeros([(0, 300, 5)] * 2)
        kept, alert = rules.gold_alert(kept)
        self.assertTrue(alert)
        self.assertFalse(rules.gold_alert(kept)[1], "said once")
        kept, _ = rules.gold_zero(kept, {"rate": 3.0, "span": 300, "last": EPOCH + 100}, EPOCH + 101)
        self.assertFalse(kept["alerted"], "gold back: the next time is said again")

    def test_gold_alone_is_never_a_symptom(self):
        # judge never makes a symptom of the AUTO reading.
        self.assertIsNone(rules.judge({**BATTLE, "auto": None}, PROFILE, NUMERALS.get, None, False,
                                      rules.fresh(), 60)[0])


class VerificationPriority(unittest.TestCase):
    def test_missing_proof_does_not_hide_process_bar_or_unfinished_grid_faults(self):
        for seen, expected in ((GONE, "not_running"),
                               ({**BATTLE, "stalled": 120}, "progress_stalled"),
                               ({**BATTLE, "progress_unverified": True}, "progress_unverified"),
                               ({**BATTLE, "loadout": "incomplete grid"}, "wrong_loadout")):
            with self.subTest(expected=expected):
                result = rules.judge({**seen, "verification_due": True, "setup_failure": "old failed check"}, PROFILE,
                                     NUMERALS.get, None, False, rules.fresh(), 100)
                self.assertEqual(result[0], expected)


class GoldTrigger(unittest.TestCase):
    """features/watchdog.py on fake ports, the battle screen at each look
    (rules.EVERY apart), gold/s always 0 over a full window: when the
    preset and AUTO are read."""

    def looks(self, count, auto, viewers=lambda look: 0, stage=920, answer=None, mode="mpw18", entering=False,
              game=True, launched=False, bar=lambda look: look * 0.27 % 1, screen=lambda look: "battle",
              park=None, hold=None, intention=None, user_input=lambda look: None,
              failed_setup=False, recovery=None, setup_real=True, policy_allowed=lambda look: False,
              target=None, saved=None, relaunch_at=None, preset=lambda look: 1, verification_debt=None,
              farming_switches=None, notify_result=lambda look: None, on_notice=None, repair_pause=None,
              launch_pause=None, on_repair=None, process_running=True, yield_clock=False, menu_recovery=False):
        """count looks, AUTO read as auto, viewers(look) connected, the
        stage progress bar read as bar(look) (None: unreadable; by default
        it moves) on screen(look); park: the soul weapon's switch when the
        stage change parks ("real", "off"; None: no parking), hold: the
        switch on hold (the user plays); (the looks that read the controls,
        the alerts, the farming calls other than reading); self.state: GET
        /watchdog's at the end; self.parks: the looks that parked."""
        spec = importlib.util.spec_from_file_location("watchdog_feature", os.path.join(HERE, "features", "watchdog.py"))
        feature = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(feature)
        self.every = feature.CONTROLS_EVERY
        if isinstance(answer, dict) and answer.get('failure_code') == 'preset_action_paused' and target is None:
            target = {'stage': 920, 'preset': 'IV'}
        coroutines, looked, read, alerts, other = [], [0], [], [], []
        self.alert_looks = []
        self.alert_times, self.notice_during_repair = [], []
        repairing = [False]
        registered, relaunch_callbacks = {}, []
        stored = copy.deepcopy(saved or {})
        def save():
            stored.update({name: copy.deepcopy(snapshot()) for name, snapshot in registered.items()})

        @text_ports
        class Ports:
            Busy = ports_module.Busy

            store = types.SimpleNamespace(saved=stored, register=lambda name, snapshot: registered.update({name: snapshot}), save=save)
            lease = types.SimpleNamespace(state=lambda: None)
            on_relaunch = staticmethod(relaunch_callbacks.append)
            action_allowed = staticmethod(lambda screen, move: policy_allowed(looked[0]))
            enabled = staticmethod(lambda: True)
            log = staticmethod(LOG)
            exception = staticmethod(EXCEPTION)
            respond = staticmethod(lambda body, status=200: body if status == 200 else (status, body))

            class clock:
                now = 0.0
                monotonic = staticmethod(lambda: Ports.clock.now)
                wall = staticmethod(lambda: EPOCH + Ports.clock.now)

                @staticmethod
                async def sleep(seconds):
                    if asyncio.current_task().get_name() == "slayer-watchdog-reminders":
                        await asyncio.sleep(0)
                        return
                    if looked[0] == count:
                        raise asyncio.CancelledError
                    looked[0] += 1
                    Ports.clock.now += seconds
                    if looked[0] == relaunch_at:
                        for callback in relaunch_callbacks:
                            callback('test relaunch')
                    if yield_clock:
                        await asyncio.sleep(0)

            @staticmethod
            def spawn(coroutine):
                coroutines.append(coroutine)

            last_input = staticmethod(lambda: user_input(looked[0]))

            @staticmethod
            async def user_input():
                return user_input(looked[0])
            viewers = staticmethod(lambda: viewers(looked[0]))

            @staticmethod
            async def running():
                return process_running(looked[0]) if callable(process_running) else process_running

            @staticmethod
            async def dialog():
                return None

            @staticmethod
            async def focus():
                return {"game": game, "window": "game" if game else "com.android.launcher3/.Launcher"}

            @staticmethod
            async def capture(max_age):
                return "shot"

            @staticmethod
            async def analyse(facts, shot):
                name = screen(looked[0])
                battle = name in ("battle", "parked")
                return name, 3 if battle else None, stage, bar(looked[0]) if battle else None, None

            @staticmethod
            async def notify(text):
                alerts.append(text)
                self.alert_looks.append(looked[0])
                self.alert_times.append(Ports.clock.now)
                self.notice_during_repair.append(repairing[0])
                if on_notice:
                    result = on_notice(looked[0])
                    if asyncio.iscoroutine(result):
                        await result
                return notify_result(looked[0])

        async def read_controls():
            read.append(looked[0])
            return {"preset": preset(looked[0]), "auto": auto}

        self.intentions = intentions = []
        self.farmed = farmed = []
        self.farm_looks = farm_looks = []
        self.confirmed = confirmed = []
        self.setup_callbacks = []
        self.setup_receipts = []
        self.verified = verified = []
        self.launches = launches_made = []
        self.reentered = reentered = []

        async def launch():
            launches_made.append(looked[0])
            if on_repair:
                on_repair()
            if launch_pause:
                repairing[0] = True
                for seconds in launch_pause:
                    Ports.clock.now += seconds
                    for _ in range(4):
                        await asyncio.sleep(0)
                repairing[0] = False

        def start(*args):
            return launch() if launched else None

        async def reenter():
            reentered.append(looked[0])
            return {"result": "done", "text": ""}

        async def farm(*args):
            intentions.append(built["api"]["look"]()["intention"])
            farmed.append(args)
            farm_looks.append(looked[0])
            if on_repair:
                on_repair()
            if repair_pause:
                repairing[0] = True
                for seconds in repair_pause:
                    Ports.clock.now += seconds
                    for _ in range(4):
                        await asyncio.sleep(0)
                repairing[0] = False
            result = answer(looked[0]) if callable(answer) else answer
            if asyncio.iscoroutine(result):
                result = await result
            return result or {"result": "plan", "text": "plan"}

        farming = {"read_controls": read_controls, "battle_stage": lambda shot, shade=1.0: stage,
                   "farm": farm, "switches": lambda: {"stage_change": "real", "preset": "plan"}}
        self.menu_recoveries = []
        if menu_recovery:
            async def recover_menu(name):
                self.menu_recoveries.append((looked[0], name))
                return {"result": "done", "text_t": None}
            farming['back_to_battle'] = recover_menu
        if recovery is not None or failed_setup or verification_debt is not None:
            farming.update(soul_weapon_state=lambda: {"recovery": recovery(looked[0]) if callable(recovery) else recovery},
                           soul_weapon_switch=lambda: "real", engraving_switch=lambda: "real" if setup_real else "off",
                           switches=lambda: {"stage_change": "real", "preset": "real"})
        if verification_debt is not None:
            farming["soul_verification_needed"] = lambda name: (
                verification_debt(looked[0]) if callable(verification_debt) else verification_debt)
        if farming_switches is not None:
            farming["switches"] = lambda: farming_switches
        self.parks = parks = []
        if park:
            async def parking(name):
                intentions.append(built["api"]["look"]()["intention"])
                parks.append((looked[0], name))
                return {"result": "done", "text_t": None}

            farming.update(park=parking, parked=lambda shot: True, soul_weapon_switch=lambda: park)
        gold = {"current": lambda: {"rate": 0, "span": 300, "last": Ports.clock.wall() - 1}}
        def confirm(name, *, verified_setup=False, attempt=None):
            confirmed.append(name)
            if verified_setup and attempt:
                verified.append(name)
                receipt = dict(attempt, result="done", at=Ports.clock.wall())
                for callback in self.setup_callbacks:
                    callback(copy.deepcopy(receipt))
                return receipt

        def begin_verification(name):
            accepted = target(looked[0]) if callable(target) else target or {
                "mpw18": {"stage": 920, "preset": 1}, "mpw4": {"stage": 915, "preset": "II"}}[name]
            return {"mode": name, "target": copy.deepcopy(accepted), "revision": "test-revision"}

        built = feature.watchdog(
            Ports, None, None, rules, NUMERALS.get,
            {"state": lambda: {"mode": mode(looked[0]) if callable(mode) else mode, "highest": 925, "state": "moving" if (entering(looked[0]) if callable(entering) else entering) else "failed" if (failed_setup(looked[0]) if callable(failed_setup) else failed_setup) else "farming",
                               "hold": hold, "intention": intention},
             "confirm": confirm, "begin_verification": begin_verification,
             "on_setup_verified": self.setup_callbacks.append},
            {"state": lambda: {"enabled": mode == "mine"}, "reenter": reenter},
            {"running": lambda: False, "start": start, "state": lambda: {"state": "done", "message": ""}},
            lambda name: target(looked[0]) if callable(target) else target or
                         {"mpw18": {"stage": 920, "preset": 1}, "mpw4": {"stage": 915, "preset": "II"}}[name],
            farming, gold)
        built["api"]["on_setup_verified"](self.setup_receipts.append)
        # Inspect closure-owned state only in this unit harness so a suspended
        # notification can model a simultaneous change of observed incident.
        cells = dict(zip(built["api"]["look"].__code__.co_freevars, built["api"]["look"].__closure__))
        self.runtime_status = cells["status"].cell_contents
        self.runtime_memory = lambda: cells["memory"].cell_contents

        async def run():
            await built["startup"][0](None)
            with self.assertRaises(asyncio.CancelledError):
                await coroutines[0]
            self.assertFalse(any(task.get_name() == "slayer-watchdog-reminders"
                                 for task in asyncio.all_tasks() if task is not asyncio.current_task()),
                             "watchdog shutdown must cancel and drain its passive reminder")

        with self.assertLogs("cloudphone.slayer-legend", "INFO"):
            logging.getLogger("cloudphone.slayer-legend").info("GoldTrigger: %d looks", count)
            asyncio.run(run())
        self.state = asyncio.run(built["routes"][0][2](None))
        self.last_look = built["api"]["look"]
        self.saved = copy.deepcopy(stored)
        self.retry = lambda body: asyncio.run(built["routes"][1][2](types.SimpleNamespace(json=lambda: body())))
        return read, alerts, other

    def test_expired_proof_is_pending_verification_not_wrong_equipment(self):
        self.looks(2, "on", recovery={"verified": True, "required": False}, verification_debt=True)
        observed = self.last_look()
        self.assertEqual(self.state["symptom"], "verification_due")
        self.assertEqual(observed["level"], "warning")
        self.assertFalse(observed["blocked"])
        self.assertEqual(mode_rules.tone("soul", "farming", False, False, observed), "setup")
        self.assertNotIn("wrong loadout", TEXTS["english"](observed["message_t"]))

    def test_proof_age_and_old_backoff_do_not_claim_wrong_equipment(self):
        saved = {"watchdog": {"backoff": {"loadout": {
            "failures": 4, "next": EPOCH + 1000, "delay": 240, "said": []}}}}
        self.looks(21, "on", recovery={"verified": True, "required": False},
                   verification_debt=lambda look: look * E >= 300, saved=saved)
        self.assertEqual(self.state["symptom"], "verification_due")
        self.assertFalse(self.last_look()["blocked"])
        self.assertEqual(self.last_look()["level"], "warning")

    def test_failed_periodic_check_is_a_real_current_blocker(self):
        reason = TEXTS["t"]("écran inattendu")
        self.looks(3, "on", recovery={"verified": True, "required": False}, verification_debt=True,
                   answer={"result": "failed", "text_t": reason})
        self.assertTrue(self.farmed)
        self.assertTrue(self.last_look()["blocked"])
        self.assertEqual(self.last_look()["level"], "error")
        self.assertEqual(self.last_look()["message_t"], reason)

    def test_unavailable_periodic_check_becomes_overdue_with_120_second_reminders(self):
        _, alerts, _ = self.looks(25, "on", recovery={"verified": True, "required": False},
                                 verification_debt=True)
        self.assertEqual(self.state["symptom"], "verification_overdue")
        self.assertTrue(self.last_look()["blocked"])
        self.assertEqual(self.last_look()["level"], "error")
        notices = [at for at, text in zip(self.alert_times, alerts)
                   if "verification is due" in text or "verification unavailable" in text]
        self.assertGreaterEqual(len(notices), 2)
        self.assertTrue(all(b - a >= rules.REMIND_EVERY for a, b in zip(notices, notices[1:])))

    def test_full_repair_clears_old_setup_error_before_another_observation(self):
        self.looks(3, "on", failed_setup=True,
                   answer={"result": "done", "text_t": None, "verified_setup": True})
        self.assertTrue(self.verified)
        self.assertIsNone(self.last_look()["level"])
        self.assertFalse(self.last_look()["blocked"])
        self.assertIsNone(self.state["symptom"])

    def test_matching_external_receipt_only_acknowledges_its_setup_fault(self):
        self.looks(2, "on", recovery={"required": True})
        callback = self.setup_callbacks[0]
        callback({"result": "done", "mode": "mpw18", "target": {"stage": 921, "preset": 1}})
        self.assertTrue(self.last_look()["blocked"], "another target cannot acknowledge this fault")
        callback({"result": "done", "mode": "mpw18", "target": {"stage": 920, "preset": 1}})
        self.assertFalse(self.last_look()["blocked"])
        self.assertIsNone(self.last_look()["level"])
        self.looks(2, "on", process_running=False)
        symptom = self.state["symptom"]
        self.setup_callbacks[0]({"result": "done", "mode": "mpw18", "target": {"stage": 920, "preset": 1}})
        self.assertEqual(self.state["symptom"], symptom)
        self.assertIsNotNone(self.last_look()["level"], "a setup receipt cannot resolve a lost process")

    def test_calibrated_menu_recovery_is_available_and_dispatched_without_loadout_work(self):
        self.looks(30, "on", screen=lambda look: "menu", menu_recovery=True)
        self.assertTrue(self.menu_recoveries, 'the advertised back_to_battle repair must have a real runtime handler')
        self.assertLess(len(self.menu_recoveries), 6, 'a recovery not observed as successful backs off')
        self.assertEqual(self.farmed, [], 'closing a menu is not a full stage/preset/loadout transaction')
        self.assertEqual(self.verified, [])

    def test_persisted_incomplete_grid_is_repaired_with_backoff_even_when_parked(self):
        self.looks(80, "on", park="real", screen=lambda look: "parked", recovery={"required": True},
                   answer={"result": "failed", "text_t": TEXTS["t"]("écran inattendu")})
        self.assertGreater(len(self.farmed), 1)
        self.assertLess(len(self.farmed), 8, "failed engraving must not loop every watchdog tick")
        self.assertEqual(self.parks, [], "parking cannot complete a grid")
        self.assertEqual(self.verified, [])
        self.assertIn("loadout", self.state["counters"]["next_attempt"])

    def test_watchdog_full_repair_emits_dated_receipt_for_passive_history(self):
        self.looks(3, "on", failed_setup=True,
                   answer={"result": "done", "text_t": None, "verified_setup": True})
        self.assertEqual(len(self.setup_receipts), 1)
        receipt = self.setup_receipts[0]
        self.assertEqual(receipt["mode"], "mpw18")
        self.assertEqual(receipt["result"], "done")
        self.assertEqual(receipt["target"], {"stage": 920, "preset": 1})
        self.assertEqual(receipt["at"], EPOCH + 3 * E)

    def test_failed_setup_only_clears_after_full_verified_transaction(self):
        for receipt in (False, True):
            self.looks(4, "on", failed_setup=True,
                       answer={"result": "done", "text_t": None, "verified_setup": receipt})
            self.assertTrue(self.farmed)
            self.assertEqual(bool(self.verified), receipt)

    def test_an_open_interrupted_engraving_can_be_repaired_but_unknown_popup_cannot(self):
        self.looks(8, "on", recovery={"required": True}, screen=lambda look: "engraving")
        self.assertTrue(self.farmed)
        self.looks(8, "on", recovery={"required": True}, screen=lambda look: "other")
        self.assertEqual(self.farmed, [])

    def test_pending_engraving_respects_switch_and_free_play(self):
        for options in ({"setup_real": False}, {"mode": "free"}):
            self.looks(8, "on", recovery={"required": True}, **options)
            self.assertEqual(self.farmed, [])

    def test_missing_current_engraving_proof_repairs_healthy_parking_without_pending_marker(self):
        self.looks(8, "on", mode="soul", park="real", screen=lambda look: "parked",
                   recovery={"verified": True, "required": False}, verification_debt=True,
                   target={"stage": 920, "preset": 1})
        self.assertTrue(self.farmed, "a historical verified record cannot certify today's empty grid")
        self.assertEqual(self.parks, [], "parking alone cannot verify engraving")
        self.assertEqual(self.verified, [])

    def test_engraving_verification_debt_respects_free_play_and_disabled_switch(self):
        for options in ({"mode": "free"}, {"setup_real": False}):
            self.looks(8, "on", park="real", screen=lambda look: "parked",
                       verification_debt=True, **options)
            self.assertEqual(self.farmed, [])

    def test_engraving_recovery_precedes_unrelated_stage_and_preset_plan_switches(self):
        for debt in ({"recovery": {"required": True}}, {"verification_debt": True}):
            for switch in ("stage_change", "preset"):
                with self.subTest(debt=debt, switch=switch):
                    self.looks(8, "on", mode="soul", park="real", screen=lambda look: "parked",
                               target={"stage": 920, "preset": 1},
                               farming_switches={"stage_change": "real", "preset": "real", switch: "plan"},
                               **debt)
                    self.assertTrue(self.farmed, "the transaction must reach engraving before unrelated plans")
                    self.assertEqual(self.verified, [], "a plan cannot certify the full farming setup")

    def test_a_stopped_stage_change_is_one_failure_and_retry_clears_it(self):
        _, alerts, _ = self.looks(8, "on", stage=940, answer={"result": "failed", "text_t": TEXTS["t"]("écran inattendu")})
        self.assertEqual(len(self.farmed), 1, "then its passive watch and delay")
        self.assertEqual(self.state["counters"]["next_attempt"]["stage_change"]["failures"], 1, "counted once")
        stopped = [a for a in alerts if "Gear Farming blocked:" in a]
        self.assertEqual(len(stopped), 1)
        self.assertIn("unexpected screen", stopped[0])

        async def body():
            return {"kind": "stage_change"}
        self.assertEqual(self.retry(body)["counters"]["next_attempt"], {})

        async def wrong():
            return {"kind": "nope"}
        self.assertEqual(self.retry(wrong)[0], 400)

    def test_a_plan_stage_change_is_no_failure(self):
        self.looks(8, "on", stage=940, answer={"result": "plan", "text": "plan"})
        self.assertEqual(self.state["counters"]["next_attempt"], {})

    def test_the_second_zero_reads_auto_at_once_and_auto_on_is_one_alert(self):
        read, alerts, other = self.looks(24, "on")
        # The first look reads (nothing kept), the second zero at once (not
        # CONTROLS_EVERY later), then every CONTROLS_EVERY again.
        self.assertEqual(self.every, 300)
        self.assertEqual(read, [1, 1 + self.every // E])
        self.assertEqual(len(alerts), 1)
        self.assertIn(rules.GOLD_ALERT, alerts[0])
        self.assertEqual(other, [], "AUTO read on: nothing tapped")

    def test_someone_watching_changes_nothing(self):
        # No viewer gate: watched or not (or a gateway that does not say),
        # the same reads and the same alert.
        alone = self.looks(6, "on")
        self.assertNotIn("controls", self.state)
        for viewers in (lambda look: 1, lambda look: None):
            self.assertEqual(self.looks(6, "on", viewers=viewers), alone)
        self.assertEqual(alone[0], [1])

    def test_the_stage_repair_passes_the_highest_seen(self):
        # Another stage read on battle: farm() gets mode's highest, as mode.set_stage does.
        self.looks(8, "on", stage=940)
        stage, _, mode, highest = self.farmed[0]
        self.assertEqual((stage, mode, highest), (920, "mpw18", 925))

    def test_auto_off_after_the_trigger_is_no_repair(self):
        read, alerts, other = self.looks(8, "off")
        self.assertEqual(read[:2], [1])
        self.assertEqual(len([a for a in alerts if rules.GOLD_ALERT in a]), 1)
        self.assertEqual((other, self.farmed), ([], []), "AUTO is never tapped")


class ModesOnTheFeature(GoldTrigger):
    """features/watchdog.py checks the selected mode, one scenario each
    (GoldTrigger's fake ports)."""

    def test_mpw4_repairs_its_own_stage_and_its_line_names_it(self):
        _, alerts, _ = self.looks(8, "on", stage=920, mode="mpw4")
        stage, preset, mode, highest = self.farmed[0]
        self.assertEqual((stage, preset, mode, highest), (915, "II", "mpw4", 925))
        self.assertIn("Gold Farming: wrong stage, not 915", alerts)
        self.assertEqual(self.state["mode"], "mpw4")
        self.assertEqual(self.state["profile"]["stage"], 915)

    def test_a_look_that_sees_the_mode_farm_confirms_it(self):
        # The mode row leaves "failed" once the watchdog sees it farm.
        self.looks(4, "on")
        self.assertIn("mpw18", self.confirmed)

    def test_a_wrong_stage_confirms_nothing_until_repaired(self):
        self.looks(4, "on", stage=940)
        self.assertEqual(self.confirmed, [])

    def test_a_repair_done_confirms_the_mode(self):
        self.looks(8, "on", stage=940, answer={"result": "done", "text": "", "verified_setup": True})
        self.assertTrue(self.farmed)
        self.assertIn("mpw18", self.confirmed)

    def test_the_mine_and_free_play_confirm_nothing(self):
        self.looks(4, "on", mode="free")
        self.assertEqual(self.confirmed, [])

    def test_mpw18_ok_is_its_line(self):
        self.looks(4, "on")
        self.assertEqual(self.state["line"], {"template": "OK", "params": {}})
        self.assertEqual(self.state["waiting"], [])

    def test_a_backoff_waiting_is_in_the_line_and_retry_clears_it(self):
        self.looks(5, "on", stage=940, answer={"result": "failed", "text_t": TEXTS["t"]("écran inattendu")})
        self.assertEqual(self.state["waiting"], ["stage_change"])
        self.assertEqual(self.state["line"]["template"], "{repair} dans {minutes} min")
        self.assertEqual(self.state["line"]["params"]["repair"], TEXTS["t"]("changement de stage"))

        async def body():
            return {"kind": "stage_change"}
        self.assertEqual(self.retry(body)["waiting"], [])

    def test_the_mine_never_reads_the_controls_and_alerts_once_the_game_is_away(self):
        read, alerts, other = self.looks(14, "off", mode="mine", game=False)
        self.assertEqual((read, other, self.farmed), ([], [], []))
        self.assertEqual(len(alerts), 2)
        self.assertEqual(alerts[0], "Game is no longer in front; restarting and returning to the mine.")
        self.assertGreaterEqual((self.alert_looks[1] - self.alert_looks[0]) * E, rules.REMIND_EVERY)

    def test_the_mine_relaunches_the_game_then_goes_back_in(self):
        self.looks(14, "off", mode="mine", game=False, launched=True)
        self.assertTrue(self.launches)
        self.assertEqual(self.reentered, self.launches, "each relaunch, then the mine's way back in")
        self.assertEqual(self.farmed, [])

    def test_a_modes_entry_is_waited_for(self):
        read, alerts, other = self.looks(6, "off", stage=940, entering=True)
        self.assertEqual((read, alerts, other, self.farmed), ([], [], [], []))
        self.assertEqual(self.state["status"]["template"], "En pause : entrée dans le mode {mode}")
        self.assertEqual(self.state["line"]["params"], {"mode": TEXTS["t"]("Gear Farming")})

    def test_free_play_looks_at_nothing(self):
        read, alerts, other = self.looks(6, "off", stage=940, mode="free", game=False)
        self.assertEqual((read, alerts, other, self.farmed), ([], [], [], []))
        self.assertEqual(self.state["line"]["template"], "Jeu libre : rien n’est surveillé")


class RuntimeRecovery(unittest.TestCase):
    looks = GoldTrigger.looks

    def test_delivery_cannot_acknowledge_a_family_or_mode_changed_during_await(self):
        for change_mode in (False, True):
            with self.subTest(change_mode=change_mode):
                selected = ["mpw18"]
                async def notice(look):
                    if look == 2:
                        self.runtime_status["symptom"] = "progress_stalled"
                        if change_mode:
                            selected[0] = "free"
                        await asyncio.sleep(0)
                self.looks(2, "on", stage=940, mode=lambda look: selected[0], on_notice=notice)
                self.assertIsNone(self.runtime_status["notice_wall"],
                                  "a delivered message cannot acknowledge the replacement incident")
                self.assertIsNone(self.runtime_status["notice_mode"])
                self.assertNotIn("progress_stalled", self.runtime_memory()["incidents"])

    def test_long_running_repair_keeps_passive_two_minute_reminders_alive(self):
        _, alerts, _ = self.looks(3, "on", stage=940, repair_pause=[120, 120, 120])
        times = [at for at, active in zip(self.alert_times, self.notice_during_repair) if active]
        self.assertEqual(len(times), 2, alerts)
        self.assertTrue(spaced(times))

    def test_long_running_launch_keeps_passive_two_minute_reminders_alive(self):
        _, alerts, _ = self.looks(8, "on", game=False, launched=True, launch_pause=[120, 120, 120])
        times = [at for at, active in zip(self.alert_times, self.notice_during_repair) if active]
        self.assertGreaterEqual(len(times), 2, alerts)
        self.assertTrue(spaced(times))

    def test_known_game_absence_keeps_reminders_during_long_mode_entry(self):
        moving = [False]
        _, alerts, _ = self.looks(8, "on", game=False, launched=True, launch_pause=[120, 120, 120],
                                 entering=lambda look: moving[0], on_repair=lambda: moving.__setitem__(0, True))
        times = [at for at, active in zip(self.alert_times, self.notice_during_repair) if active]
        self.assertEqual(len(times), 2, alerts)
        self.assertTrue(spaced(times))

    def test_entry_independently_detects_game_process_loss_and_reminds(self):
        _, alerts, _ = self.looks(28, "on", entering=True, process_running=False, yield_clock=True)
        self.assertGreaterEqual(len(alerts), 2)
        self.assertTrue(spaced(self.alert_times))
        self.assertEqual(self.farmed, [])
        self.assertEqual(self.launches, [], "the passive monitor cannot launch during mode entry")

    def test_alive_game_with_unverified_entry_gets_bounded_passive_reminders(self):
        _, alerts, _ = self.looks(28, "on", entering=True, process_running=True, yield_clock=True)
        self.assertGreaterEqual(len(alerts), 2)
        self.assertGreaterEqual(self.alert_times[0], 120)
        self.assertLessEqual(self.alert_times[0], 135)
        self.assertTrue(spaced(self.alert_times))
        self.assertFalse(any("game is not running" in text.lower() for text in alerts))
        self.assertEqual(self.farmed, [])
        self.assertEqual(self.launches, [])

    def test_long_running_repair_reminders_stop_after_free_play_selection(self):
        selected = ["mpw18"]
        def notice(look):
            if self.notice_during_repair[-1]:
                selected[0] = "free"
        self.looks(4, "on", stage=940, mode=lambda look: selected[0],
                   repair_pause=[120, 120, 120], on_notice=notice)
        self.assertEqual(sum(self.notice_during_repair), 1)

    def test_existing_redirect_does_not_suppress_two_minute_incident_reminders(self):
        _, alerts, _ = self.looks(24, "on", stage=940)
        notices = [look for look, alert in zip(self.alert_looks, alerts)
                   if "wrong stage" in alert or "Redirecting" in alert]
        self.assertGreaterEqual(len(notices), 2)
        self.assertTrue(spaced([look * E for look in notices]))

    def test_failed_delivery_retries_after_thirty_seconds_without_acknowledging_incident(self):
        _, alerts, _ = self.looks(10, "on", stage=940,
                                 farming_switches={"stage_change": "plan", "preset": "plan"},
                                 notify_result=lambda look: False)
        notices = [look for look, alert in zip(self.alert_looks, alerts) if "wrong stage" in alert]
        self.assertGreater(len(notices), 2)
        self.assertTrue(all((b - a) * E == 30 for a, b in zip(notices, notices[1:])))
        self.assertEqual(self.farmed, [])

    def test_mode_change_during_redirect_notification_cancels_stale_repair(self):
        selected = ["mpw18"]
        self.looks(8, "on", stage=940, mode=lambda look: selected[0],
                   on_notice=lambda look: selected.__setitem__(0, "free"))
        self.assertEqual(self.farmed, [])
        self.assertEqual(self.launches, [])
        self.assertEqual(self.state["mode"], "free")


class PresetPolicyBlocks(unittest.TestCase):
    """Typed refusals wait for changed evidence while engraving still repairs."""
    looks = GoldTrigger.looks

    def policy_block(self):
        return {'result': 'failed', 'retryable': False, 'failure_code': 'preset_action_paused',
                'text_t': TEXTS['t']('Préréglage {wanted} demandé, {seen} lu : changement bloqué, actions en pause',
                                    wanted='IV', seen='I')}

    def test_failed_policy_notice_retries_without_new_gameplay_attempt(self):
        answer = self.policy_block()
        _, alerts, _ = self.looks(24, 'on', failed_setup=True, answer=answer,
                                 notify_result=lambda look: look >= 6)
        blocked = [look for look, alert in zip(self.alert_looks, alerts)
                   if TEXTS['english'](answer['text_t']) in alert]
        self.assertGreater(len(blocked), 3)
        self.assertEqual((blocked[1] - blocked[0]) * E, 30)
        delivered = next(look for look in blocked if look >= 6)
        self.assertTrue(all((look - delivered) * E >= rules.REMIND_EVERY
                            for look in blocked if look > delivered))
        self.assertEqual(len(self.farmed), 1)

    def test_typed_preset_policy_failure_stays_blocked_with_bounded_reminders(self):
        answer = self.policy_block()
        _, alerts, _ = self.looks(100, 'on', failed_setup=True, answer=answer)
        self.assertEqual(len(self.farmed), 1)
        self.assertEqual(self.state['line'], answer['text_t'])
        self.assertEqual(self.state['execution_blocker_t'], answer['text_t'])
        self.assertEqual(self.state['waiting'], [])
        self.assertNotIn('loadout', self.state['counters']['next_attempt'])
        blocked = [look for look, alert in zip(self.alert_looks, alerts)
                   if TEXTS['english'](answer['text_t']) in alert]
        self.assertGreater(len(blocked), 1)
        self.assertTrue(all((b - a) * E >= rules.REMIND_EVERY for a, b in zip(blocked, blocked[1:])))
        observed = self.last_look()
        self.assertTrue(observed['blocked'])
        self.assertEqual(observed['level'], 'error')
        self.assertEqual(observed['execution_blocker_t'], answer['text_t'])
        self.assertEqual(observed['execution_blocker_target'], {'stage': 920, 'preset': 'IV'})
        async def body():
            return {'kind': observed['execution_blocker_kind']}
        self.assertIsNone(self.retry(body)['execution_blocker_t'], 'explicit Retry authorizes one new policy check')

    def test_typed_policy_latch_survives_restart_without_repeating_phone_notice(self):
        self.looks(20, 'on', failed_setup=True, answer=self.policy_block())
        saved = self.saved
        self.assertTrue(saved['watchdog_policy_block'])
        _, alerts, _ = self.looks(20, 'on', failed_setup=True, answer=self.policy_block(), saved=saved)
        self.assertEqual(self.farmed, [])
        self.assertFalse(any(TEXTS['english'](self.policy_block()['text_t']) in alert for alert in alerts))
        self.assertTrue(self.last_look()['blocked'])

    def test_changed_target_input_policy_or_relaunch_releases_one_policy_check(self):
        for changed in ('target', 'input', 'policy', 'relaunch', 'mode'):
            with self.subTest(changed=changed):
                options = {}
                if changed == 'target':
                    options['target'] = lambda look: {'stage': 920, 'preset': 'IV' if look < 20 else 'III'}
                elif changed == 'input':
                    options['user_input'] = lambda look: None if look < 20 else {'wall': EPOCH + 300, 'monotonic': 300}
                elif changed == 'policy':
                    options['policy_allowed'] = lambda look: look >= 20
                elif changed == 'relaunch':
                    options['relaunch_at'] = 20
                else:
                    options['mode'] = lambda look: 'mpw18' if look < 20 else 'mpw4'
                self.looks(45, 'on', failed_setup=True, answer=self.policy_block(), **options)
                self.assertEqual(len(self.farmed), 2, 'one initial attempt and one after the actual context changes')
                self.assertLess(self.farm_looks[0], 20)
                self.assertGreaterEqual(self.farm_looks[1], 20)

    def test_old_policy_refusal_after_await_cannot_block_changed_target_or_input(self):
        for changed in ('target', 'input'):
            with self.subTest(changed=changed):
                accepted = {'stage': 920, 'preset': 'IV'}
                last_input = [None]
                async def answer(look):
                    await asyncio.sleep(0)
                    if changed == 'target':
                        accepted['preset'] = 'III'
                    else:
                        last_input[0] = {'wall': EPOCH + look * E, 'monotonic': look * E}
                    return self.policy_block()
                _, alerts, _ = self.looks(3, 'on', failed_setup=True, answer=answer,
                                         target=lambda look: accepted, user_input=lambda look: last_input[0],
                                         preset=lambda look: 'I')
                self.assertEqual(len(self.farmed), 1)
                self.assertIsNone(self.state['execution_blocker_t'])
                self.assertIsNone(self.saved.get('watchdog_policy_block'))
                self.assertEqual(self.state['waiting'], [])
                self.assertEqual(self.state['counters']['next_attempt'], {})
                self.assertFalse(any(TEXTS['english'](self.policy_block()['text_t']) in alert for alert in alerts))

    def test_manual_input_invalidates_cached_preset_before_five_minute_refresh(self):
        read, _, _ = self.looks(12, 'on', failed_setup=True, answer=self.policy_block(),
                               user_input=lambda look: None if look < 5 else
                               {'wall': EPOCH + 75, 'monotonic': 75})
        self.assertIn(6, read, 'first resumed look must read the preset again')
        self.assertEqual(len(self.farmed), 2)

    def test_fresh_matching_preset_releases_latch_without_recorded_input(self):
        def answer(look):
            return self.policy_block() if look < 21 else {'result': 'done', 'verified_setup': True}
        self.looks(28, 'on', failed_setup=lambda look: look < 27, answer=answer,
                   target={'stage': 920, 'preset': 'IV'}, preset=lambda look: 'I' if look < 21 else 'IV')
        self.assertEqual(len(self.farmed), 2)
        self.assertIsNone(self.last_look()['execution_blocker_t'])
        self.assertTrue(self.verified)

    def test_malformed_persisted_policy_latches_are_ignored(self):
        for invalid in (True, {}, {'context': {}}, {'kind': 'loadout', 'context': {'mode': 'mpw18'}}):
            with self.subTest(invalid=invalid):
                self.looks(5, 'on', failed_setup=True, answer=self.policy_block(),
                           saved={'watchdog_policy_block': invalid})
                self.assertEqual(len(self.farmed), 1)
                self.assertTrue(self.last_look()['blocked'])

    def test_pending_engraving_overrides_policy_latch_and_remains_repairable(self):
        self.looks(35, 'on', failed_setup=True, answer=self.policy_block(),
                   recovery=lambda look: {'required': look >= 20})
        self.assertEqual(sum(look < 20 for look in self.farm_looks), 1)
        self.assertTrue(any(look >= 20 for look in self.farm_looks), 'pending grid repairs cannot be suppressed')
        self.assertIsNone(self.last_look()['execution_blocker_t'])

    def test_missing_current_proof_overrides_policy_latch_without_pending_marker(self):
        self.looks(35, 'on', failed_setup=True, answer=self.policy_block(),
                   recovery={'required': False, 'verified': True}, verification_debt=lambda look: look >= 20)
        self.assertEqual(sum(look < 20 for look in self.farm_looks), 1)
        self.assertTrue(any(look >= 20 for look in self.farm_looks))
        self.assertIsNone(self.last_look()['execution_blocker_t'])


class StageProgressBar(GoldTrigger):
    """The stage progress bar's stall (rules.bar_look): an error alert, no
    repair, no tap, replayed on the feature's fake ports (a look every
    rules.EVERY s). The bar is read on looks 1, 2, ... as bar(look)."""

    PX = 1 / 214

    def stalled(self, alerts):
        return [a for a in alerts if "Stage progress bar stalled" in a]

    def test_the_rule(self):
        kept, stalled = rules.bar_fresh(), None
        for look, value in enumerate([0.2, 0.2 + 5 * self.PX, 0.2, 0.2 + 9 * self.PX], 1):
            kept, stalled = rules.bar_look(kept, value, look * E)
        self.assertEqual(stalled, rules.STALL_LOOKS * E)
        # Over 10 px is a move; so is the end of a stage's drop.
        self.assertTrue(rules.bar_moved(0.2, 0.2 + 11 * self.PX))
        self.assertTrue(rules.bar_moved(1.0, 0.0))
        kept, stalled = rules.bar_look(kept, None, 5 * E)
        self.assertEqual((kept["still"], stalled), (3, None), "unread is not fresh proof of a stall")
        self.assertIn("progress_stalled", rules.ERRORS)
        self.assertIsNone(rules.REPAIRS["progress_stalled"])

    def test_steady_movement_is_no_alert(self):
        _, alerts, other = self.looks(30, "on")
        self.assertEqual((self.stalled(alerts), other, self.farmed), ([], [], []))

    def test_a_45_s_stall_is_one_error_alert_and_no_tap(self):
        _, alerts, other = self.looks(12, "on", bar=lambda look: look * 0.27 % 1 if look <= 4 else 0.4)
        self.assertEqual(self.stalled(alerts),
                         ["Gear Farming: Stage progress bar stalled for 45 s"])
        self.assertEqual((other, self.farmed), ([], []))
        self.assertEqual(self.state["symptom"], "progress_stalled")

    def test_the_end_of_a_stage_is_no_stall(self):
        # Full for two looks, then the reset to empty, then filling again.
        bars = [0.3, 0.6, 1.0, 1.0, 1.0, 0.0, 0.3, 0.6, 0.9, 1.0, 1.0, 0.0, 0.3]
        _, alerts, _ = self.looks(len(bars), "on", bar=lambda look: bars[look - 1])
        self.assertEqual(self.stalled(alerts), [])

    def test_unknown_readings_in_between_are_not_counted(self):
        # A flash frame (unread) every other look: the 3 still looks take 90 s.
        bar = lambda look: look * 0.27 % 1 if look <= 4 else (None if look % 2 else 0.4)
        _, alerts, _ = self.looks(11, "on", bar=bar)
        self.assertEqual(self.stalled(alerts), [])
        _, alerts, _ = self.looks(12, "on", bar=bar)
        self.assertEqual(self.stalled(alerts), ["Gear Farming: Stage progress bar stalled for 90 s"])

    def test_another_screen_starts_the_count_over(self):
        # Power Saving Mode has no bar: unknown, and the count starts over.
        # Still on looks 4, 5, 7, 8 and 9: 4 still looks without it.
        screen = lambda look: "saver" if look == 6 else "battle"
        bar = lambda look: look * 0.27 % 1 if look <= 3 else 0.4
        _, alerts, _ = self.looks(9, "on", bar=bar, screen=screen)
        self.assertEqual(self.stalled(alerts), [])
        _, alerts, _ = self.looks(9, "on", bar=bar)
        self.assertEqual(len(self.stalled(alerts)), 1)

    def test_a_menu_open_is_the_menu_symptom_not_a_stall(self):
        screen = lambda look: "battle" if look <= 2 else "menu"
        _, alerts, _ = self.looks(12, "on", bar=lambda look: 0.4, screen=screen)
        self.assertEqual(self.stalled(alerts), [])
        self.assertTrue(any("menu" in a for a in alerts), alerts)

    def test_movement_again_is_recovered(self):
        bar = lambda look: 0.4 if look <= 6 else look * 0.27 % 1
        _, alerts, _ = self.looks(12, "on", bar=bar)
        self.assertEqual(len(self.stalled(alerts)), 1)
        self.assertEqual(alerts[-1], "Gear Farming: monitoring is stable again")

    def test_free_play_and_the_mine_count_nothing(self):
        for mode in ("free", "mine"):
            _, alerts, _ = self.looks(12, "on", bar=lambda look: 0.4, mode=mode)
            self.assertEqual(self.stalled(alerts), [], mode)

    def test_said_again_every_two_minutes_then_recovered(self):
        w = Watch()
        for look in range(1, 130):
            w.look({**BATTLE, "stalled": look * E, "auto": None})
        times = [at for at, _, text, params, notify in w.records
                 if notify and "stalled" in said(text, params)]
        self.assertEqual(times, [15, 135, 735])
        w.looks(BATTLE, rules.RECOVERED_AFTER)
        self.assertEqual(w.alerts()[-1], ("normal", "Gear Farming: monitoring is stable again"))


PARKED = {**BATTLE, "screen": "parked"}


class Parking(unittest.TestCase):
    """The farming modes' idle place, the Soul Weapon screen (rules: judge,
    decide, park_wanted)."""

    def test_when_it_parks(self):
        self.assertTrue(rules.park_wanted("mpw18", "real", "farming"))
        self.assertTrue(rules.park_wanted("mpw4", "real", "failed"))
        for mode in ("free", "mine", None):
            self.assertFalse(rules.park_wanted(mode, "real", "farming"), mode)
        self.assertFalse(rules.park_wanted("mpw18", "off", "farming"), "the soul weapon's emergency stop")
        for state in ("moving", "waiting"):
            self.assertFalse(rules.park_wanted("mpw18", "real", state), "its switch parks at its end")
        self.assertFalse(rules.park_wanted("mpw18", "real", "farming", {"id": "a1", "mode": "mpw18", "left": 40}),
                         "on hold: the user plays")

    def test_parked_is_farming_the_battle_is_parked_again(self):
        w = Watch(profile=rules.profile(None, 920, park=True), available=ALL + ("park",))
        w.looks(PARKED, 4)
        self.assertEqual((w.symptoms, w.records, w.repairs), ([None] * 4, [], []))
        # A repair left it on the battle: back to the parking, no alert.
        w.looks(BATTLE, 2)
        self.assertEqual(w.symptoms[-2:], ["unparked", "unparked"])
        self.assertEqual(w.kinds(), ["park"])
        w.looks(PARKED, rules.RECOVERED_AFTER)
        self.assertEqual(w.alerts(), [])

    def test_a_park_that_does_not_take_is_alerted_late(self):
        w = Watch(profile=rules.profile(None, 920, park=True), available=ALL + ("park",))
        off = ("warning", "Gear Farming: off the Soul Weapon screen")
        w.looks(BATTLE, rules.PARK_ALERT_AFTER - 1)
        self.assertNotIn(off, w.alerts())
        self.assertIn("park", w.kinds())
        w.look(BATTLE)
        self.assertEqual(w.alerts()[-1], off)

    def test_the_parking_screen_checks_the_stage_as_the_battle(self):
        w = Watch(profile=rules.profile(None, 920, park=True), available=ALL + ("park",))
        w.looks({**PARKED, "numeral": 4}, 2)
        self.assertEqual(w.symptoms, ["wrong_stage", "wrong_stage"])

    def test_not_parking_the_soul_weapon_screen_is_a_menu(self):
        w = Watch()
        w.looks(PARKED, 2)
        self.assertEqual(w.symptoms, ["pending", "pending"])
        w.looks(BATTLE, 2)
        self.assertEqual(w.symptoms[-2:], [None, None], "no parking: the battle is well")

    def test_the_feature_parks_again_and_reads_the_bar_there(self):
        screen = lambda look: "battle" if 3 <= look <= 4 else "parked"
        _, alerts, other = self.feature().looks(10, "on", park="real", screen=screen)
        self.assertEqual([name for _, name in self.harness.parks], ["mpw18"])
        redirected = [a for a in alerts if a == "Returning to Soul Weapon to track souls."]
        self.assertEqual(len(redirected), 1, "one notice for this return episode")
        self.assertIn("track souls", redirected[0])
        self.assertIsNone(self.harness.intentions[0]["route"])
        self.assertFalse(self.harness.intentions[0]["route_known"])
        self.assertIsNone(self.harness.state["intention"], "completed operation clears active intention")
        # The bar still on the parking screen: its stall alert, no repair.
        _, alerts, _ = self.feature().looks(8, "on", park="real", screen=lambda look: "parked",
                                            bar=lambda look: 0.4)
        self.assertEqual([a for a in alerts if "Stage progress bar stalled" in a],
                         ["Gear Farming: Stage progress bar stalled for 45 s"])
        # The controls are never unfolded on the parking screen.
        self.assertEqual((self.harness.parks, self.harness.farmed), ([], []))

    def test_redirect_retries_share_one_notice_until_a_confirmed_return(self):
        _, alerts, _ = self.feature().looks(80, "on", park="real", screen=lambda look: "battle")
        self.assertGreater(len(self.harness.parks), 1, "real retry policy is exercised")
        self.assertEqual(len([a for a in alerts if a == "Returning to Soul Weapon to track souls."]), 1)
        _, alerts, _ = self.feature().looks(16, "on", park="real",
            screen=lambda look: "battle" if look in (3, 4, 11, 12) else "parked")
        self.assertEqual(len([a for a in alerts if a == "Returning to Soul Weapon to track souls."]), 2,
                         "a new return after verified completion is not silenced for 30 minutes")
        _, alerts, _ = self.feature().looks(80, "on", park="real", screen=lambda look: "battle",
            user_input=lambda look: {"monotonic": 300, "wall": EPOCH + 300} if look >= 20 else None)
        self.assertEqual(len([a for a in alerts if a == "Returning to Soul Weapon to track souls."]), 1,
                         "an input without a confirmed healthy return keeps the same episode")

    def test_resource_refresh_never_competes_with_parking(self):
        self.feature().looks(12, "on", park="real", screen=lambda look: "battle",
                             intention={"kind": "resource_refresh", "destination": "equipment_weapon"})
        self.assertEqual(self.harness.parks, [])
        self.assertEqual(self.harness.farmed, [])
        self.assertIn("Resource counters are being refreshed", said(self.harness.state["status"], {}))

    def test_the_feature_never_parks_in_free_play_the_mine_a_hold_or_switched_off(self):
        for options in ({"mode": "free"}, {"mode": "mine"}, {"hold": {"id": "a1", "mode": "mpw18", "left": 30}},
                        {"park": "off"}):
            self.feature().looks(8, "on", **{"park": "real", "screen": lambda look: "battle", **options})
            self.assertEqual(self.harness.parks, [], options)

    def feature(self):
        self.harness = GoldTrigger("looks")
        return self.harness


class RedirectDescriptions(unittest.TestCase):
    def test_concrete_destination_and_purpose_without_invented_route(self):
        target = rules.profile({"preset": "III"}, 970, "mpw18", park=True)
        intent = rules.redirect_intention("stage_change", target)
        self.assertEqual(intent["destination"], "soul_weapon")
        self.assertIsNone(intent["route"])
        self.assertFalse(intent["route_known"])
        notice = said(rules.redirect_notice(intent, rules.t("stage {stage} au lieu de {target}", stage=960, target=970)), {})
        self.assertIn("970", notice)
        self.assertIn("III", notice)
        self.assertEqual(notice, "Restoring Gear Farming: stage 970, preset III.")
        details = said(rules.redirect_details(intent), {})
        self.assertIn("destination: Soul Weapon", details)
        self.assertNotIn("Repair", notice)


class Focus(unittest.TestCase):
    """Another app in front counts only AWAY_AFTER looks in a row; a
    passing window or a focus Android does not say is never "away"."""

    def test_one_look_with_another_window_is_not_away(self):
        w = Watch()
        w.looks(BATTLE, 4)
        for _ in range(5):
            w.look(AWAY)
            w.look(BATTLE)
        self.assertNotIn("away", w.symptoms)
        self.assertEqual((w.kinds(), w.alerts()), ([], []))

    def test_two_looks_in_a_row_are_away(self):
        w = Watch()
        w.looks(BATTLE, 4)
        w.looks(AWAY, 2)
        self.assertEqual(w.symptoms[-2:], ["unknown", "away"])

    def test_the_away_alert_names_the_window(self):
        w = Watch()
        w.looks(BATTLE, 4)
        w.looks({**AWAY, "window": "com.android.launcher3/.Launcher"}, 3)
        alert = next(r for r in w.records if r[4])
        self.assertEqual(said(alert[2], alert[3]), "Gear Farming: another app is in front: "
                                                   "com.android.launcher3/.Launcher")

    def test_googles_window_is_the_sign_in_path(self):
        w = Watch()
        w.looks(BATTLE, 4)
        w.looks({**AWAY, "window": "com.google.android.gms/.games.ui.signin.SignInActivity"}, 3)
        self.assertEqual(w.symptoms[-1], "sign_in")
        self.assertEqual(w.kinds(), ["relaunch"])

    def test_cannot_tell_is_no_symptom(self):
        w = Watch()
        w.looks(BATTLE, 4)
        w.looks({**AWAY, "focused": None}, 10)
        self.assertEqual(set(w.symptoms[4:]), {"unknown"})
        self.assertEqual(w.kinds(), [])
        self.assertEqual(len(w.alerts()), 1, "persistent ambiguity alerts without touching the game")


class SignInScreen(unittest.TestCase):
    def test_the_sign_in_screen_is_relaunched(self):
        # The relaunch signs in with Google (launch_rules), once per relaunch.
        w = Watch()
        w.looks({**BATTLE, "screen": "sign_in"}, 4)
        self.assertEqual(w.symptoms[-1], "sign_in")
        self.assertEqual(w.kinds(), ["relaunch"])
        self.assertIn("Sign in with Google", w.alerts()[0][1])


class NotResponding(unittest.TestCase):
    def test_an_anr_is_one_alert_and_never_a_relaunch(self):
        w = Watch()
        w.looks(BATTLE, 3)
        w.looks(ANR, 6)
        self.assertEqual(w.symptoms[-1], "anr")
        self.assertEqual(w.repairs, [])
        self.assertEqual(len(w.alerts()), 1)
        self.assertIn("not responding", w.alerts()[0][1])


class WaitOnTheDialog(unittest.TestCase):
    """features/watchdog.py's own "Wait" on Android's ANR dialog, on fake
    ports: one look every rules.EVERY seconds, the dialog always there."""

    def looks(self, shots):
        """One look per capture given (None: missing); the looks that
        pressed Wait."""
        spec = importlib.util.spec_from_file_location("watchdog_feature", os.path.join(HERE, "features", "watchdog.py"))
        feature = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(feature)
        shots, pressed, coroutines, looked = list(shots), [], [], [0]

        @text_ports
        class Ports:
            Busy = ports_module.Busy

            store = types.SimpleNamespace(saved={}, register=lambda *a: None, save=lambda: None)
            lease = types.SimpleNamespace(state=lambda: None)
            enabled = staticmethod(lambda: True)
            log = staticmethod(LOG)
            exception = staticmethod(EXCEPTION)
            respond = staticmethod(lambda body: body)

            class clock:
                now = 0.0
                monotonic = staticmethod(lambda: Ports.clock.now)
                wall = staticmethod(lambda: EPOCH + Ports.clock.now)

                @staticmethod
                async def sleep(seconds):
                    if looked[0] == len(shots):
                        raise asyncio.CancelledError
                    looked[0] += 1
                    Ports.clock.now += seconds

            @staticmethod
            def spawn(coroutine):
                coroutines.append(coroutine)

            last_input = staticmethod(lambda: None)

            @staticmethod
            async def user_input():
                return None

            @staticmethod
            async def running():
                return True

            @staticmethod
            async def dialog():
                return "anr"

            @staticmethod
            async def capture(max_age):
                return shots[looked[0] - 1]

            @staticmethod
            @contextlib.asynccontextmanager
            async def leased(holder, reason, seconds):
                yield

            @staticmethod
            async def wait_anr(shot):
                pressed.append(looked[0] - 1)
                return True

            @staticmethod
            async def notify(text):
                pass

        built = feature.watchdog(
            Ports, None, None, rules, NUMERALS.get, {"state": lambda: {"mode": "mpw18"}, "confirm": lambda name: None},
            {"state": lambda: {"enabled": False}},
            {"running": lambda: False, "start": lambda *a: None, "state": lambda: {}}, lambda mode: None)

        async def run():
            await built["startup"][0](None)
            with self.assertRaises(asyncio.CancelledError):
                await coroutines[0]

        with self.assertLogs("cloudphone.slayer-legend", "INFO"):
            asyncio.run(run())
        return pressed

    def test_wait_is_pressed_once_per_dialog(self):
        self.assertEqual(self.looks(["shot", "shot", "shot"]), [0])

    def test_a_missing_capture_tries_wait_again_at_the_next_look(self):
        self.assertEqual(self.looks([None, "shot", "shot"]), [1])


class AfterMode(unittest.TestCase):
    """Free play ended: the game here may show "connected on another
    device" or a choice of saves (not mapped yet)."""

    def test_another_screen_is_an_alert_after_2_looks_and_no_repair(self):
        w = Watch()
        w.looks(BATTLE, 3)
        w.after_mode = True
        w.looks(OTHER, 2)
        self.assertEqual(w.symptoms[-1], "after_mode_screen")
        self.assertEqual(len(w.alerts()), 1)
        self.assertEqual(w.alerts()[0][0], "error")
        self.assertIn("unknown screen after the mode ended: no text read; farming blocked", w.alerts()[0][1])
        w.looks(OTHER, 10)
        self.assertEqual(w.repairs, [])
        self.assertEqual(len(w.alerts()), 2, "initial alert and two-minute reminder")

    def test_the_save_notice_and_the_title_are_relaunched(self):
        for seen in (TITLE, {**TITLE, "screen": "save"}):
            w = Watch()
            w.looks(BATTLE, 3)
            w.after_mode = True
            w.looks(seen, 2)
            self.assertEqual(w.repairs, [(w.now, "relaunch")], seen)

    def test_later_another_screen_is_the_usual_other(self):
        w = Watch()
        w.looks(BATTLE, 3)
        w.looks(OTHER, 3)
        self.assertEqual(w.symptoms[-1], "unexpected")
        self.assertEqual(w.alerts(), [], "4 looks for another screen")


class NamedScreens(unittest.TestCase):
    """Another screen is a bug report: an error alert naming it by its
    text as read, never a task for the user, never a tap."""

    def test_the_alert_names_the_screen_by_its_text(self):
        w = Watch()
        w.looks(BATTLE, 3)
        w.looks({**OTHER, "named": '"Connected on another device" [OK]'}, 4)
        self.assertEqual(w.alerts(), [("error", 'Gear Farming: unknown screen: "Connected on another device" [OK]; '
                                                 'farming blocked')])
        self.assertEqual(w.repairs, [])
        self.assertEqual(w.plans, [])

    def test_after_a_mode_too(self):
        w = Watch()
        w.looks(BATTLE, 3)
        w.after_mode = True
        w.looks({**OTHER, "named": '"Select save data" [Local] [Cloud]'}, 2)
        self.assertEqual(w.alerts(), [("error", 'Gear Farming: unknown screen after the mode ended: '
                                                 '"Select save data" [Local] [Cloud]; farming blocked')])

    def test_a_known_screen_is_stated_open_never_unknown(self):
        w = Watch()
        w.looks(BATTLE, 3)
        w.looks({**OTHER, "screen": "known", "named": "Soul Weapon Engraving"}, 4)
        self.assertEqual(w.alerts(), [("error", "Gear Farming: screen Soul Weapon Engraving open; farming blocked")])
        w = Watch()
        w.looks(BATTLE, 3)
        w.after_mode = True
        w.looks({**OTHER, "screen": "known", "named": "Soul Weapon Engraving"}, 2)
        self.assertEqual(w.alerts(), [("error", "Gear Farming: screen Soul Weapon Engraving open after the mode "
                                                 "ended; farming blocked")])
        for text in rules.KNOWN.values():
            self.assertNotIn("inconnu", text)

    def test_no_text_asks_nothing_of_the_user(self):
        for symptom in ("unexpected", "after_mode_screen"):
            self.assertNotIn("main", rules.SYMPTOMS[symptom])
            self.assertIn(symptom, rules.ERRORS)
            self.assertIsNone(rules.REPAIRS[symptom])


class Flapping(unittest.TestCase):
    """Critique's scenarios: the state flaps; one disruption is few alerts."""

    def test_b_a_pop_up_that_reopens_after_each_way_back(self):
        w = Watch()
        w.looks(BATTLE, 3)
        for _ in range(12):
            w.looks(MENU, 6)
            w.look(BATTLE)
        self.assertLessEqual(len(w.notifications()), 6, w.notifications())
        # Each way back worked: no failure, no backoff, a way back each time.
        self.assertEqual(w.memory["backoff"], {})
        self.assertEqual(w.kinds(), ["back_to_battle"] * 12)

    def pop_ups(self, every, minutes):
        """A pop-up (a menu over the battle) every `every` seconds for
        `minutes`, each closed by the way back (or by itself: 1 good look
        and it comes back when every is 0); (notifications per hour, ways
        back, pop-ups)."""
        w = Watch()
        w.looks(BATTLE, 4)
        start, shown = w.now, 0
        while w.now - start < minutes * 60:
            shown += 1
            opened = w.now
            while w.look(MENU) != "menu" or not w.repairs or w.repairs[-1][0] < opened:
                pass
            w.look(BATTLE)
            while every and w.now - opened < every:
                w.look(BATTLE)
        hours = (w.now - start) / 3600
        return len(w.notifications()) / max(hours, 1), len(w.repairs), shown

    def test_b1_a_pop_up_back_after_one_good_look_for_22_minutes(self):
        per_hour, repairs, shown = self.pop_ups(0, 22)
        self.assertLessEqual(per_hour, 30)
        self.assertEqual(repairs, shown, "one way back per pop-up, no cap")

    def test_b2_a_pop_up_every_2_minutes_for_85_minutes(self):
        per_hour, repairs, shown = self.pop_ups(120, 85)
        self.assertLessEqual(per_hour, 30)
        self.assertEqual(repairs, shown)

    def test_b3_a_pop_up_every_6_minutes_for_an_hour(self):
        per_hour, repairs, shown = self.pop_ups(360, 60)
        self.assertLessEqual(per_hour, 30)
        self.assertEqual(repairs, shown)

    def test_a_relaunch_then_a_pop_up_on_return(self):
        w = Watch()
        w.looks(BATTLE, 4)
        w.looks(AWAY, 3)
        w.looks(MENU, 6)
        w.looks(BATTLE, 4)
        self.assertNotIn("Gear Farming: monitoring is stable again", w.notifications(), "repaired: 5 minutes of battle first")
        w.looks(BATTLE, rules.RECOVERY_FLOOR // E)
        self.assertEqual(w.kinds(), ["relaunch", "back_to_battle"])
        self.assertLessEqual(len(w.notifications()), 3, w.notifications())
        self.assertEqual(w.notifications()[-1], "Gear Farming: monitoring is stable again")

    def test_c_a_missed_capture_keeps_the_menu_grace(self):
        w = Watch()
        w.looks(MENU, 3)
        self.assertEqual(w.look(NO_CAPTURE), "unknown")
        self.assertEqual(w.look(MENU), "menu", "60 s after the menu was first seen, the missed capture included")

    def test_a_menu_inside_its_grace_changes_nothing(self):
        w = Watch()
        w.looks(BATTLE, 4)
        w.looks(GONE, 2)
        before = dict(w.memory)
        w.look(MENU)
        self.assertEqual(w.symptoms[-1], "pending")
        after = dict(w.memory)
        for key in ("looks", "menu_since"):
            before.pop(key), after.pop(key)
        self.assertEqual(after, before)


class Status(unittest.TestCase):
    def test_the_status_says_the_numeral_never_a_stage_number(self):
        _, text, params, _ = rules.judge(BATTLE, PROFILE, NUMERALS.get, None, False, rules.fresh(), 60)
        t = TEXTS["t"]
        self.assertEqual(rules.status(text, params), t("{mode} : {what}", mode=t("Gear Farming"),
                                                       what=t("OK (numéral {numeral})", numeral="III")))
        self.assertEqual(rules.status(text, params, "mpw4")["params"]["mode"], t("Gold Farming"))


class Modes(unittest.TestCase):
    """One scenario per mode: the watchdog checks the selected one."""

    def test_mpw18_farming_a_wrong_stage_is_its_stage_change(self):
        w = Watch()
        w.looks(BATTLE, 3)
        w.looks({**BATTLE, "stage": 921, "numeral": 4}, 2)
        self.assertEqual(w.alerts(), [("warning", "Gear Farming: wrong stage, not 920")])
        self.assertEqual(w.kinds(), ["stage_change"])

    def test_mpw4_farming_has_its_own_stage_and_names_itself(self):
        w = Watch(profile=rules.profile({"preset": "II"}, 915, "mpw4"))
        w.looks({**BATTLE, "stage": 915, "numeral": None}, 3)
        self.assertEqual(w.symptoms, [None] * 3, "915 is mpw4's stage")
        w.looks({**BATTLE, "stage": 920}, 2)
        self.assertEqual(w.alerts(), [("warning", "Gold Farming: wrong stage, not 915")])
        self.assertEqual(w.kinds(), ["stage_change"])
        w.looks({**BATTLE, "stage": 915, "battle_settings": "I"}, 2)
        self.assertEqual(w.symptoms[-1], "wrong_battle_settings", "its own preset")

    def test_the_mine_owns_no_screen_and_alerts_once_when_the_game_is_away(self):
        w = Watch(profile=rules.profile(None, None, "mine"), available=ALL + ("mine_relaunch",))
        w.looks(OTHER, 6)
        w.looks(MENU, 6)
        self.assertEqual(set(w.symptoms), {None}, "the mine's screens are the mine feature's")
        self.assertEqual(w.repairs, [])
        w.looks(AWAY, rules.MINE_AWAY_LOOKS)
        self.assertEqual(w.kinds()[:1], ["mine_relaunch"], "relaunched, then the mine's way back in")
        self.assertLessEqual(w.repairs[0][0], w.now - (rules.MINE_AWAY_LOOKS - rules.REPAIR_AFTER - 1) * E,
                             "before the alert's 2 minutes")
        w.looks(AWAY, 20)
        self.assertIn(("warning", "Closed Mine: the game is no longer in front"), w.alerts())
        # Each attempt after its backoff, never two in a row.
        times = [t for t, kind in w.repairs if kind == "mine_relaunch"]
        self.assertGreater(len(times), 1)
        self.assertGreaterEqual(times[1] - times[0], rules.DELAYS[1] * (1 - rules.JITTER))
        w.looks(GONE, 5)
        w.looks(CRASH, 5)
        self.assertEqual(len([a for a in w.alerts() if "in front" in a[1]]), 2,
                         "unresolved absence: again after 2 min, then spaced out")

    def test_the_mine_relaunches_a_game_back_on_its_title_screen(self):
        w = Watch(profile=rules.profile(None, None, "mine"), available=ALL + ("mine_relaunch",))
        w.looks(OTHER, rules.OBSERVE_FIRST)
        w.looks(TITLE, rules.REPAIR_AFTER)
        self.assertEqual(w.symptoms[-rules.REPAIR_AFTER:], ["mine_away"] * rules.REPAIR_AFTER)
        self.assertEqual(w.kinds(), ["mine_relaunch"])

    def test_free_play_checks_nothing(self):
        w = Watch()
        w.mode = "free"
        for seen in (GONE, CRASH, AWAY, OTHER, OTHER_STAGE):
            w.looks(seen, 10)
        self.assertEqual((w.symptoms, w.alerts(), w.repairs, w.plans), ([], [], [], []))


class UnknownScreenKept(unittest.TestCase):
    """2026-12-08 11:00: blocked 10 min on a screen matched by nothing, no
    capture to teach its way out: it is kept, at most once an hour."""

    def test_an_unknown_screen_is_kept_hourly(self):
        import tempfile
        spec = importlib.util.spec_from_file_location("watchdog_keep", os.path.join(HERE, "features", "watchdog.py"))
        feature = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(feature)
        with tempfile.TemporaryDirectory() as root:
            clock = types.SimpleNamespace(now=0.0)
            clock.monotonic = lambda: clock.now
            logged = []
            ports = types.SimpleNamespace(clock=clock, data_path=lambda name: os.path.join(root, name),
                                          log=lambda level, text: logged.append(text))
            shot = (2, 1, bytes([10, 20, 30, 40, 50, 60]))
            kept = {"at": None}
            self.assertTrue(feature.keep_unknown_screen(ports, kept, shot))
            path = os.path.join(root, "failures", "unknown_screen.png")
            self.assertTrue(os.path.exists(path))
            clock.now = 1800
            self.assertFalse(feature.keep_unknown_screen(ports, kept, shot), "at most once an hour")
            clock.now = 3600
            self.assertTrue(feature.keep_unknown_screen(ports, kept, shot))
            self.assertFalse(feature.keep_unknown_screen(ports, {"at": None}, "not a capture"))
            self.assertEqual(len(logged), 2)

    def test_the_watchdog_keeps_what_it_cannot_name(self):
        source = open(os.path.join(HERE, "features", "watchdog.py")).read()
        look = source[source.index('seen["screen"], seen["numeral"], seen["stage"]'):]
        self.assertIn('if seen["screen"] == "other":\n                    keep_unknown(shot)', look[:400])


if __name__ == "__main__":
    unittest.main()
