"""A cached capture must not become newer when another feature reads it."""
import importlib.util
from pathlib import Path
from types import SimpleNamespace as NS
import unittest

spec = importlib.util.spec_from_file_location("capture_ports", Path(__file__).parent / "features/ports.py")
ports_module = importlib.util.module_from_spec(spec)
spec.loader.exec_module(ports_module)


class CaptureTime(unittest.IsolatedAsyncioTestCase):
    async def test_move_geometry_port_is_wired_and_missing_provider_fails_closed(self):
        context = NS(id="test", screenshot=None, adb=None, analyse=None, notify=None,
                     json=None, log=lambda *args: None)
        seen = []
        nav = NS(move_contains=lambda *args: seen.append(args) or True)
        ports = ports_module.build(context, nav)
        self.assertTrue(ports.move_contains('preview', 'move', (.5, .4)))
        self.assertEqual(seen, [('preview', 'move', (.5, .4))])
        self.assertFalse(ports_module.build(context, None).move_contains('preview', 'move', (.5, .4)))

    async def test_fallback_uses_request_start_and_preserves_cache_age(self):
        now = [100.0]
        shot = (1, 1, b"rgb")
        async def screenshot(**kwargs):
            now[0] += 3
            return shot
        context = NS(id="test", screenshot=screenshot, adb=None, analyse=None, notify=None,
                     json=None, log=lambda *args: None)
        ports = ports_module.build(context, None)
        ports.clock.wall = lambda: now[0]
        await ports.capture(max_age=2)
        self.assertEqual(ports.capture_time(shot), 98)
        now[0] = 150
        await ports.capture(max_age=60)
        self.assertEqual(ports.capture_time(shot), 98)
        self.assertIsNone(ports.capture_time((1, 1, b"other")))

    async def test_gateway_acquisition_time_wins_over_response_time(self):
        shot = (1, 1, b"rgb")
        async def screenshot(**kwargs):
            return shot
        context = NS(id="test", screenshot=screenshot, screenshot_time=lambda shot: 12,
                     adb=None, analyse=None, notify=None, json=None, log=lambda *args: None)
        ports = ports_module.build(context, None)
        await ports.capture()
        self.assertEqual(ports.capture_time(shot), 12)


if __name__ == "__main__":
    unittest.main()


class TakeBack(unittest.IsolatedAsyncioTestCase):
    """The user, 2026-12-08: « cloudphone taking over should be critical
    notice »; the mini-game's take-back stays silent (2026-12-01)."""

    async def take_back(self, holder, idle=60):
        import asyncio
        sent = []
        last = {"monotonic": None, "wall": 0.0}

        async def notify(text, priority=None):
            sent.append((text, priority))
            return True
        context = NS(id="test", screenshot=None, adb=None, analyse=None, notify=notify,
                     json=None, log=lambda *args, **kwargs: None, last_input=lambda: last)
        ports = ports_module.build(context, None)
        now = ports.clock.monotonic()
        last["monotonic"] = now - idle
        ports.lease.plugin_mark = now - idle - 60
        self.assertIsNone(ports.lease.take(holder, "farm mpw4", 60))
        await asyncio.sleep(0)
        await asyncio.sleep(0)
        return sent

    async def test_a_farming_take_back_is_one_critical_alert(self):
        sent = await self.take_back("watchdog")
        self.assertEqual(len(sent), 1)
        self.assertEqual(sent[0][1], "urgent")
        self.assertIn("takes the game back", sent[0][0])

    async def test_the_mini_game_take_back_is_silent(self):
        self.assertEqual(await self.take_back("minigame"), [])

    async def test_a_take_back_after_the_free_play_timer_is_not_critical(self):
        # The user, 2026-12-09: « no need to send critical notif when
        # takingover is in 15minutes ».
        self.assertEqual(await self.take_back("watchdog", idle=15 * 60), [])
        self.assertEqual(await self.take_back("launch", idle=5 * 60), [])
        self.assertEqual(len(await self.take_back("stage_change", idle=4 * 60)), 1)
