"""The rift's decisions: what is placed, what waits, what gives up."""
import importlib.util
import os
import unittest

path = os.path.join(os.path.dirname(os.path.abspath(__file__)), "features", "rift_rules.py")
spec = importlib.util.spec_from_file_location("rift_rules", path)
rift = importlib.util.module_from_spec(spec)
spec.loader.exec_module(rift)

# 2026-12-09 06:00 UTC.
MORNING = 1765260000
NOON = MORNING + 6 * 3600
LATE = MORNING + 15 * 3600   # 21:00, past the day's window
TOMORROW = MORNING + 86400


class RiftRulesTests(unittest.TestCase):
    def test_fresh_memory_has_nothing_placed(self):
        memory = rift.fresh()
        self.assertIsNone(memory["placed_day"])
        self.assertEqual(memory["failures"], 0)

    def test_unranked_in_the_window_enters(self):
        move, memory, alert = rift.step(rift.SEEN_UNRANKED, rift.fresh(), NOON)
        self.assertEqual(move, "enter")
        self.assertIsNone(alert)
        self.assertIsNone(memory["placed_day"])

    def test_unknown_waits_and_taps_nothing(self):
        move, _, alert = rift.step(rift.SEEN_UNKNOWN, rift.fresh(), NOON)
        self.assertEqual(move, "wait")
        self.assertIsNone(alert)

    def test_already_ranked_does_not_spend_the_attempt(self):
        move, memory, alert = rift.step(rift.SEEN_RANKED, rift.fresh(), NOON)
        self.assertEqual(move, "done")
        self.assertEqual(memory["placed_day"], rift.day_of(NOON))
        self.assertIsNone(alert)

    def test_once_placed_the_day_is_over(self):
        memory = rift.placed(rift.fresh(), NOON)
        for seen in (rift.SEEN_UNRANKED, rift.SEEN_RANKED, rift.SEEN_UNKNOWN):
            move, _, _ = rift.step(seen, memory, NOON + 60)
            self.assertEqual(move, "done")
        # And the next day it starts again.
        move, _, _ = rift.step(rift.SEEN_UNRANKED, memory, TOMORROW)
        self.assertEqual(move, "enter")

    def test_out_of_the_window_is_late_not_enter(self):
        move, _, _ = rift.step(rift.SEEN_UNRANKED, rift.fresh(), LATE)
        self.assertEqual(move, "late")

    def test_three_failures_in_a_row_give_up_with_one_alert(self):
        memory, give_up = rift.fresh(), False
        for _ in range(2):
            memory, give_up = rift.failed(memory)
            self.assertFalse(give_up)
        memory, give_up = rift.failed(memory)
        self.assertTrue(give_up)
        move, _, alert = rift.step(rift.SEEN_UNRANKED, memory, NOON)
        self.assertEqual(move, "give_up")
        self.assertIn("essais ratés", alert["template"])

    def test_placing_clears_the_failures(self):
        memory, _ = rift.failed(rift.failed(rift.fresh())[0])
        self.assertEqual(rift.placed(memory, NOON)["failures"], 0)

    def test_status_says_what_the_page_needs(self):
        status = rift.status(rift.placed(rift.fresh(), NOON), NOON)
        self.assertTrue(status["placed"])
        self.assertEqual(status["target_rank"], 200)
        self.assertTrue(status["in_window"])


if __name__ == "__main__":
    unittest.main()
