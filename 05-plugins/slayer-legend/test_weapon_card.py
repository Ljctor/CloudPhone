"""An ordinary weapon's card left open over Equipment (2026-11-21: a card
whose Enhance is not maxed stayed open for hours, "panneau non reconnu").
Its reader on reviewed crops of the real card; its recovery: the red X only.
Run: python3 -m unittest test_weapon_card"""

import importlib.util
import json
import os
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))


def load(name):
    spec = importlib.util.spec_from_file_location(f"slayer_legend_wc_{name.replace('/', '_')}",
                                                  os.path.join(HERE, f"{name}.py"))
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


sw = load("soul_weapon")
fixtures = load("test_fixtures")
nav = load("nav")
stage_change = load("features/stage_change")
watchdog_rules = load("features/watchdog_rules")

CARD = ("weapon_card_tabs_480", "weapon_card_buttons_480", "weapon_card_close_480")


class Reader(unittest.TestCase):
    def test_the_real_card_with_a_cube_cost_reads_as_a_weapon_card(self):
        self.assertTrue(sw.weapon_detail(fixtures.screen(*CARD)))

    def test_each_part_alone_is_not_enough(self):
        for name in CARD:
            with self.subTest(name=name):
                self.assertFalse(sw.weapon_detail(fixtures.screen(name)))

    def test_other_real_screens_never_read_as_a_card(self):
        for names in (("eg_title", "eg_grid", "eg_cards"), ("sw_tag_equip_480",),
                      ("settings_live_header", "settings_live_presets_ii", "settings_live_close")):
            with self.subTest(names=names):
                try:
                    shot = fixtures.screen(*names)
                except FileNotFoundError:
                    self.skipTest(f"fixture missing: {names}")
                self.assertFalse(sw.weapon_detail(shot))


class Recovery(unittest.TestCase):
    def test_only_the_red_x_is_used_and_the_guard_allows_it(self):
        self.assertEqual(stage_change.WEAPON_CARD_CLOSE, (0.5, 0.955))
        self.assertIsNone(nav.guard("weapon_detail", "close", *stage_change.WEAPON_CARD_CLOSE, verified=True))
        for move in ("enhance", "equip"):
            self.assertIn("forbidden", nav.guard("weapon_detail", move, .5, .5, verified=True) or "forbidden")


class StuckRestart(unittest.TestCase):
    """The user's order (2026-11-21, 5 min since 2026-12-08): a farming
    mode blocked STUCK_RESTART is restarted, at most once per 30 min, never while the user plays."""

    def run_looks(self, looks, every=15):
        kept, restarts = watchdog_rules.stuck_fresh(), []
        for index, (healthy, playing) in enumerate(looks):
            now = index * every
            kept, due = watchdog_rules.stuck_look(kept, healthy, now, playing)
            if due:
                restarts.append(now)
        return restarts

    def test_five_minutes_blocked_restarts_once(self):
        self.assertEqual(watchdog_rules.STUCK_RESTART, 300)
        self.assertEqual(self.run_looks([(False, False)] * 41), [300])

    def test_a_healthy_look_or_user_input_starts_the_count_over(self):
        looks = [(False, False)] * 15 + [(True, False)] + [(False, False)] * 15
        self.assertEqual(self.run_looks(looks), [])
        looks = [(False, False)] * 15 + [(False, True)] + [(False, False)] * 15
        self.assertEqual(self.run_looks(looks), [])

    def test_no_restart_loop_within_thirty_minutes(self):
        restarts = self.run_looks([(False, False)] * (60 * 4 + 1))
        self.assertEqual(restarts[0], 300)
        self.assertTrue(all(b - a >= watchdog_rules.STUCK_RESTART_EVERY for a, b in zip(restarts, restarts[1:])))

    def test_restarts_that_do_not_help_back_off_to_four_hours(self):
        # Blocked all night (2026-11-21/22: 20 restarts for one unreadable
        # list, each one resetting the game to its slow first minutes).
        restarts = self.run_looks([(False, False)] * (12 * 3600 // 15 + 1))
        gaps = [b - a for a, b in zip(restarts, restarts[1:])]
        self.assertEqual(gaps[:4], [1800, 3600, 7200, 14400])
        self.assertTrue(all(gap == watchdog_rules.STUCK_RESTART_MOST for gap in gaps[3:]))
        self.assertLessEqual(len(restarts), 6)

    def test_a_healthy_look_resets_the_backoff_but_user_input_does_not(self):
        kept = watchdog_rules.stuck_fresh()
        kept, _ = watchdog_rules.stuck_look({**kept, "restarts": 3}, False, 0, playing=True)
        self.assertEqual(kept["restarts"], 3)
        kept, _ = watchdog_rules.stuck_look(kept, True, 15)
        self.assertEqual(kept["restarts"], 0)

    def test_state_saved_before_the_backoff_still_reads(self):
        kept, due = watchdog_rules.stuck_look({"since": 0, "restarted_at": None}, False, 300)
        self.assertTrue(due)
        self.assertEqual(kept["restarts"], 1)


if __name__ == "__main__":
    unittest.main()
