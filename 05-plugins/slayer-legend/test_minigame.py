"""The Mini-jeu mode (the user, 2026-11-30): the element that beats the one
shown, and no gesture at all while the screen is not calibrated."""
import asyncio
import importlib.util
from pathlib import Path
from types import SimpleNamespace as NS
import unittest

HERE = Path(__file__).parent


def load(name):
    spec = importlib.util.spec_from_file_location("minigame_test_" + name.replace("/", "_"), HERE / (name + ".py"))
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


rules = load("features/minigame_rules")
feature = load("features/minigame")
reader = load("minigame")
mode_rules = load("features/mode_rules")


class Busy(Exception):
    def __init__(self, why):
        self.t = why


class Ports:
    def __init__(self):
        self.now, self.taps, self.logs, self.kept = 0.0, [], [], []
        self.clock = NS(monotonic=lambda: self.now, wall=lambda: self.now)
        self.Busy = Busy
        self.t = lambda template, **params: {"template": template, "params": params}
        self.english = lambda value: value["template"] if isinstance(value, dict) else value
        self.enabled = lambda: True
        self.data_path = lambda name: "/data/" + name

    def log(self, level, text, **_):
        self.logs.append(text)

    async def focused(self):
        return True

    async def capture(self, max_age=0):
        return (480, 1040, b"")

    async def analyse(self, function, *args):
        return function(*args)

    async def tap(self, *args, **kwargs):
        self.taps.append(args)


class Rules(unittest.TestCase):
    def test_each_element_has_the_one_that_beats_it(self):
        self.assertEqual({rules.answer(e) for e in rules.ELEMENTS}, set(rules.ELEMENTS))
        for element in rules.ELEMENTS:
            self.assertNotEqual(rules.answer(element), element)
        self.assertIsNone(rules.answer("light"))

    def test_a_mode_of_its_own_never_a_default(self):
        self.assertIn("minigame", mode_rules.MODES)
        self.assertNotIn("minigame", mode_rules.DEFAULTS)
        self.assertEqual(mode_rules.entered("minigame", 1019, 1081), ("minigame",))
        self.assertEqual(mode_rules.mode_name("minigame"), "Mini-jeu")


class Uncalibrated(unittest.TestCase):
    def test_no_gesture_and_screens_kept_for_calibration(self):
        self.assertFalse(reader.CALIBRATED)
        ports = Ports()
        part = feature.minigame(ports, reader, rules, lambda: {"mode": "minigame"},
                                write_png=lambda path, shot: ports.kept.append(path) or True)
        for _ in range(rules.KEEP_MOST + 3):
            wait = asyncio.run(part["api"]["round_once"]())
            self.assertEqual(wait, rules.IDLE_LOOK)
            ports.now += rules.IDLE_LOOK
        self.assertEqual(ports.taps, [], "never a tap on a screen never calibrated")
        self.assertEqual(len(ports.kept), rules.KEEP_MOST)
        self.assertEqual(ports.kept[0], "/data/failures/minigame_1.png")
        self.assertEqual(part["api"]["state"]()["state"], "blocked")


if __name__ == "__main__":
    unittest.main()
