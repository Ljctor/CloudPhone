"""Read-only health continues across critical latches and missing frames."""
import unittest

import test_watchdog as fixtures
from test_watchdog import NO_CAPTURE, NUMERALS, PROFILE, rules


class BlindHealth(unittest.TestCase):
    looks = fixtures.GoldTrigger.looks

    def test_entry_process_loss_then_recovery_refreshes_latched_observation(self):
        probes = []

        def running(look):
            probes.append(look)
            return False if look < 10 else None if look < 18 else True

        _, alerts, _ = self.looks(28, 'on', entering=True,
                                 process_running=running, yield_clock=True)
        self.assertTrue(any(look >= 18 for look in probes), probes)
        self.assertTrue(self.state['observation']['process_running'])
        self.assertGreaterEqual(self.state['observation']['process_probe_at'], fixtures.EPOCH + 270)
        self.assertGreaterEqual(self.state['observation']['blind_seconds'], 270)
        self.assertTrue(any('not running' in text.lower() for text in alerts))
        self.assertFalse('not running' in alerts[-1].lower(), alerts)
        self.assertEqual(self.farmed, [])
        self.assertEqual(self.launches, [])

    def test_failed_farming_without_frames_keeps_independent_process_probes(self):
        probes = []

        def running(look):
            probes.append(look)
            return True

        self.looks(28, 'on', failed_setup=True, screen=lambda look: None,
                   process_running=running, yield_clock=True)
        self.assertGreater(len(probes), 28, probes)
        self.assertEqual(self.state['symptom'], 'setup_check_failed')
        self.assertGreaterEqual(self.state['observation']['blind_seconds'], 390)
        self.assertEqual(self.farmed, [])
        self.assertEqual(self.launches, [])

    def test_free_play_and_return_start_a_new_blind_period(self):
        self.looks(28, 'on', screen=lambda look: None, yield_clock=True,
                   mode=lambda look: 'mpw18' if look < 10 or look >= 25 else 'free')
        self.assertEqual(self.state['observation']['blind_seconds'], 45)
        self.assertEqual(self.farmed, [])
        self.assertEqual(self.launches, [])

    def test_no_capture_keeps_failed_setup_visible(self):
        symptom, _, params, _ = rules.judge(
            {**NO_CAPTURE, 'setup_failure': 'final readback failed'}, PROFILE,
            NUMERALS.get, None, False, rules.fresh(), 282 * 60)
        self.assertEqual(symptom, 'setup_check_failed')
        self.assertEqual(params, {'what': 'final readback failed'})


if __name__ == '__main__':
    unittest.main()
