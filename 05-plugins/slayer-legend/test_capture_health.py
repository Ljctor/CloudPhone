"""Capture failures expose bounded, sanitized health without freshening evidence."""
import asyncio
import importlib.util
from pathlib import Path
from types import SimpleNamespace as NS
import unittest

spec = importlib.util.spec_from_file_location("capture_health", Path(__file__).parent / "features/game_observation.py")
module = importlib.util.module_from_spec(spec)
spec.loader.exec_module(module)


class CaptureHealth(unittest.IsolatedAsyncioTestCase):
    def build(self, capture, sleep):
        self.now = 10.0
        self.logs = []
        self.seen = []
        async def yes():
            return True
        clock = NS(wall=lambda: 1000 + self.now, monotonic=lambda: self.now, sleep=sleep)
        ports = NS(clock=clock, capture=capture, running=yes, focused=yes,
                   log=lambda *row: self.logs.append(row))
        pipeline = NS(rules=NS(PROCESS_EVERY=5, PLAYING=5), runtime={"errors": 0},
                      observed=lambda shot: (777, 0), saw=self.seen.append)
        return module.CaptureProducer(ports, pipeline)

    async def test_failure_empty_recovery_preserves_capture_provenance(self):
        calls = 0
        snapshots = []
        async def capture(**kwargs):
            nonlocal calls
            calls += 1
            if calls <= 2:
                raise RuntimeError("private endpoint must never be logged")
            return None if calls == 3 else (1, 1, b"rgb")
        async def sleep(interval):
            snapshots.append(producer.telemetry())
            self.now += interval
            if len(snapshots) == 4:
                raise asyncio.CancelledError
        producer = self.build(capture, sleep)
        with self.assertRaises(asyncio.CancelledError):
            await producer.watch()
        final = producer.telemetry()
        self.assertNotIn("at", snapshots[2])
        self.assertEqual(snapshots[2]["consecutive_failures"], 3)
        # Two unattended intervals since the last success.
        self.assertEqual(snapshots[2]["blind_seconds"], 2 * module.OBSERVE_STABLE)
        self.assertEqual((final["attempts"], final["completed"], final["errors"], final["empty"], final["successes"]), (4, 4, 2, 1, 1))
        self.assertEqual(final["at"], 777)
        self.assertEqual(final["health"], "healthy")
        self.assertEqual(final["consecutive_failures"], 0)
        self.assertEqual(len(self.logs), 2)
        self.assertEqual([row[0] for row in self.logs], ['warning', 'normal'])
        self.assertNotIn("private", str(self.logs))
        for index in range(40):
            producer.health("waiting", "disabled" if index % 2 else "not_foreground")
        self.assertEqual(len(producer.telemetry()["health_transitions"]), 16)

    async def test_process_and_focus_probe_inflight_stages(self):
        for stage in ("process_probe", "focus_probe"):
            entered = asyncio.Event()
            async def waiting():
                entered.set()
                await asyncio.Event().wait()
            async def capture(**kwargs):
                raise AssertionError("probe must still be waiting")
            async def sleep(interval):
                raise AssertionError("probe must still be waiting")
            producer = self.build(capture, sleep)
            if stage == "process_probe":
                producer.ports.running = waiting
            else:
                producer.ports.focused = waiting
            task = asyncio.create_task(producer.watch())
            await entered.wait()
            self.now += 9
            health = producer.telemetry()
            self.assertEqual(health["in_flight"]["stage"], stage)
            self.assertEqual(health["in_flight"]["age_seconds"], 9)
            self.assertEqual(health["attempts"], 0)
            self.assertIsNone(health["blind_since_monotonic"])
            task.cancel()
            with self.assertRaises(asyncio.CancelledError):
                await task

    async def test_inflight_age_and_blind_age_while_capture_waits(self):
        entered = asyncio.Event()
        async def capture(**kwargs):
            entered.set()
            await asyncio.Event().wait()
        async def sleep(interval):
            raise AssertionError("capture must still be waiting")
        producer = self.build(capture, sleep)
        task = asyncio.create_task(producer.watch())
        await entered.wait()
        self.now += 12
        health = producer.telemetry()
        self.assertEqual(health["in_flight"], {"stage": "capture", "since_monotonic": 10, "age_seconds": 12})
        self.assertEqual(health["blind_seconds"], 12)
        self.assertEqual(health["attempts"], 1)
        self.assertEqual(health["completed"], 0)
        task.cancel()
        with self.assertRaises(asyncio.CancelledError):
            await task
        self.assertIsNone(producer.telemetry()["in_flight"])


if __name__ == "__main__":
    unittest.main()
