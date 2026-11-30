"""The Mini-jeu mode (the user, 2026-11-30): Slayer Legend's « Single-Log
Bridge Battle », read on real captures, one answer per round."""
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
nav = load("nav")


def screen(*names):
    """A dark 480x1040 screen with the real crops pasted back."""
    pixels = bytearray(b"\x14\x10\x0e" * 480 * 1040)
    for name in names:
        lines = [l for l in (HERE / "fixtures" / (name + ".txt")).read_text().splitlines() if not l.startswith("#")]
        _, _, x, y, w, h = map(int, lines[0].split())
        data = bytes.fromhex("".join(lines[1:]))
        for row in range(h):
            start = ((y + row) * 480 + x) * 3
            pixels[start:start + w * 3] = data[row * w * 3:(row + 1) * w * 3]
    return (480, 1040, bytes(pixels))


class Reading(unittest.TestCase):
    def test_the_screens_of_a_game(self):
        self.assertEqual(reader.screen(screen("minigame_title_480", "minigame_start_480")), "start")
        self.assertEqual(reader.screen(screen("minigame_title_end_480", "minigame_confirm_480")), "end")
        self.assertEqual(reader.screen(screen("minigame_title_480", "minigame_fire_dark_480", "minigame_opp_wind_480")),
                         "countdown", "buttons dark: the 3-2-1 countdown, nothing to answer yet")
        self.assertEqual(reader.screen(screen("minigame_title_480", "minigame_fire_lit_480", "minigame_opp_earth_480")),
                         "round")
        self.assertIsNone(reader.screen(screen("guild_minigame_480")))
        self.assertTrue(reader.guild(screen("guild_minigame_480")))
        self.assertTrue(reader.adventure(screen("adventure_title_480")))
        self.assertFalse(reader.guild(screen("adventure_title_480")))

    def test_each_opponent_on_real_icons(self):
        for name, element in (("minigame_opp_wind_480", "wind"), ("minigame_opp_earth_480", "earth"),
                              ("minigame_opp_water_480", "water"), ("minigame_opp_fire_480", "fire")):
            self.assertEqual(reader.opponent(screen(name)), element)
        self.assertIsNone(reader.opponent(screen("minigame_title_480")), "no opponent: nothing read")


class Rules(unittest.TestCase):
    def test_the_games_own_cycle(self):
        # Diagram on screen: fire → earth → wind → water → fire.
        self.assertEqual(rules.BEATEN_BY, {"earth": "fire", "wind": "earth", "water": "wind", "fire": "water"})

    def test_one_answer_per_round(self):
        self.assertEqual(rules.step("round", "earth", b"a", None), ("tap", "element_fire"))
        self.assertEqual(rules.step("round", "earth", b"a", (b"a", 0.3)), ("wait",),
                         "the same score shortly after: the round just answered")
        self.assertEqual(rules.step("round", "earth", b"b", (b"a", 0.3)), ("tap", "element_fire"))
        self.assertEqual(rules.step("start", None, None, None), ("tap", "start"))
        self.assertEqual(rules.step("end", None, None, None), ("tap", "confirm"))
        self.assertEqual(rules.step("countdown", None, None, None), ("wait",))
        self.assertEqual(rules.step(None, None, None, None), ("enter",))

    def test_a_mode_of_its_own_never_a_default(self):
        self.assertIn("minigame", mode_rules.MODES)
        self.assertNotIn("minigame", mode_rules.DEFAULTS)
        self.assertEqual(mode_rules.mode_name("minigame"), "Mini-jeu")


class Guard(unittest.TestCase):
    def test_answers_start_confirm_allowed_rewards_never(self):
        for move, point in (("start", reader.START), ("confirm", reader.CONFIRM),
                            *((f"element_{e}", reader.BUTTONS[e]) for e in reader.ELEMENTS)):
            self.assertIsNone(nav.guard("minigame", move, *point, verified=True), move)
        self.assertIsNotNone(nav.guard("minigame", "obtain", .8, .4, verified=True))
        self.assertIsNone(nav.guard("guild", "minigame", *reader.GUILD_MINIGAME, verified=True))
        self.assertEqual(nav.check(), [])


class Entering(unittest.TestCase):
    def test_from_a_bottom_panel_through_adventure_and_the_guild(self):
        taps, shots = [], iter(["promotion", "adventure", "guild", "minigame"])
        current = {"screen": "promotion"}

        async def capture(max_age=0):
            return (480, 1040, dict(current))

        async def tap(shot, screen, move, point, verified=False):
            self.assertIsNone(nav.guard(screen, move, *point, verified=True), move)
            taps.append((screen, move))
            current["screen"] = {"menu_adventure": "adventure", "guild": "guild", "minigame": "minigame"}[move]

        async def analyse(function, *args):
            return function(*args)

        async def sleep(seconds):
            pass

        fake = NS(guild=lambda s: s[2]["screen"] == "guild", adventure=lambda s: s[2]["screen"] == "adventure",
                  in_minigame=lambda s: s[2]["screen"] == "minigame", GUILD_MINIGAME=reader.GUILD_MINIGAME)
        look = lambda s: {"screen": "battle", "overlays": ["panel", "character_promotion"]} \
            if s[2]["screen"] == "promotion" else {"screen": "other"}
        ports = NS(t=lambda template, **params: {"template": template, "params": params}, capture=capture,
                   analyse=analyse, tap=tap, Busy=Busy, clock=NS(monotonic=lambda: 0.0, sleep=sleep))
        part = feature.minigame(ports, fake, rules, lambda: {"mode": "minigame"}, NS(look=look))
        asyncio.run(part["api"]["enter"]())
        self.assertEqual(taps, [("battle", "menu_adventure"), ("adventure_map", "guild"), ("guild", "minigame")])


class Busy(Exception):
    def __init__(self, why):
        self.t = why


class Game:
    """A game of three rounds, then Time Over."""

    def __init__(self):
        self.rounds = [("earth", b"0"), ("earth", b"1"), ("water", b"2")]
        self.state, self.taps, self.now = "start", [], 0.0

    def shot(self):
        if self.state == "start_fading":
            # Still the start screen on the first look after Start.
            self.state = "round"
            return (480, 1040, {"screen": "start"})
        if self.state == "round":
            opponent, score = self.rounds[0]
            return (480, 1040, {"screen": "round", "opponent": opponent, "score": score})
        return (480, 1040, {"screen": self.state})

    def tap(self, move):
        self.taps.append(move)
        if move == "start":
            self.starts = getattr(self, "starts", 0) + 1
            self.state = "start_fading"
        elif move.startswith("element_"):
            self.rounds.pop(0)
            if not self.rounds:
                self.state = "end"
        elif move == "confirm":
            self.state = "start"


class Playing(unittest.TestCase):
    def test_a_game_is_started_answered_once_per_round_and_confirmed(self):
        game = Game()
        fake = NS(screen=lambda s: s[2]["screen"], opponent=lambda s: s[2].get("opponent"),
                  score=lambda s: s[2].get("score"), START=reader.START, CONFIRM=reader.CONFIRM,
                  button=reader.button, CALIBRATED=True, in_minigame=lambda s: True)

        @__import__("contextlib").asynccontextmanager
        async def leased(*_):
            yield

        async def tap(shot, screen, move, point, verified=False):
            self.assertIsNone(nav.guard(screen, move, *point, verified=verified), move)
            game.tap(move)

        async def capture(max_age=0):
            return game.shot()

        async def analyse(function, *args):
            return function(*args)

        async def sleep(seconds):
            game.now += seconds

        ports = NS(t=lambda template, **params: {"template": template, "params": params},
                   english=lambda value: value, log=lambda *a, **k: None, enabled=lambda: True,
                   capture=capture, analyse=analyse, tap=tap, leased=leased, Busy=Busy,
                   clock=NS(monotonic=lambda: game.now, sleep=sleep))
        part = feature.minigame(ports, fake, rules, lambda: {"mode": "minigame"})
        asyncio.run(part["api"]["game"]())
        self.assertEqual(game.taps, ["start", "element_fire", "element_fire", "element_wind", "confirm"])
        self.assertEqual(part["api"]["state"]()["rounds"], 3)
        self.assertEqual(part["api"]["state"]()["games"], 1, "one Start per game")


if __name__ == "__main__":
    unittest.main()
