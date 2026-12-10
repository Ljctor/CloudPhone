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


class BossAndRage(unittest.TestCase):
    """Real captures of 2026-12-01: the mini-boss's scroll of four elements
    and the rage's four same buttons."""

    def test_the_scroll_reads_what_is_left_to_hit(self):
        title = "minigame_title_480"
        cases = {"minigame_boss_full_480": ("wind", "wind", "water", "earth"),
                 "minigame_boss_full2_480": ("water", "fire", "wind", "earth"),
                 "minigame_boss_full3_480": ("fire", "wind", "earth", "water"),
                 "minigame_boss_half_480": ("water", "earth"),
                 "minigame_boss_last_480": ("earth",)}
        for name, left in cases.items():
            shot = screen(title, name, "minigame_buttons_480")
            self.assertEqual(reader.screen(shot), "boss", name)
            self.assertEqual(reader.scroll(shot), left, name)
        # The slot being hit flashes cyan-white: read as water for a moment,
        # so the next tap waits for fewer elements left (BOSS_WAIT).
        self.assertEqual(reader.scroll(screen(title, "minigame_boss_flash_480")), ("water", "water", "earth"))
        self.assertIsNone(reader.scroll(screen(title, "minigame_queue_480", "minigame_buttons_480")))

    def test_the_rage_is_played_to_its_end_at_a_persons_pace(self):
        # The user, 2026-12-02: the taps stopped ~5 s before the rage's end.
        self.assertFalse(hasattr(rules, "fever_burst"), "no end guessed from the gauge")
        self.assertGreaterEqual(rules.FEVER_GAP[0], rules.REACTION)
        self.assertLessEqual(rules.FEVER_BURST, 3, "a fresh look every few taps")

    def test_the_rage_gauge(self):
        shot = screen("minigame_title_480")
        width, height, pixels = shot
        pixels = bytearray(pixels)
        for y in reader.GAUGE_ROWS[10:]:
            i = (round(y * height) * width + round(reader.GAUGE_X * width)) * 3
            pixels[i:i + 3] = bytes((255, 209, 31))
        self.assertEqual(reader.fever_rows((width, height, bytes(pixels))), len(reader.GAUGE_ROWS) - 10)
        for y in reader.GAUGE_ROWS:
            i = (round(y * height) * width + round(reader.GAUGE_X * width)) * 3
            pixels[i:i + 3] = bytes((255, 140, 26))  # filling, not the rage
        self.assertEqual(reader.fever_rows((width, height, bytes(pixels))), 0)

    def test_the_rage_is_four_same_buttons(self):
        for name in ("minigame_fever_earth_480", "minigame_fever_water_480", "minigame_fever_wind_480"):
            self.assertTrue(reader.fever(screen(name)), name)
            self.assertEqual(reader.screen(screen("minigame_title_480", name)), "fever", name)
        self.assertFalse(reader.fever(screen("minigame_buttons_480")))
        self.assertFalse(reader.fever(screen("minigame_fire_dark_480")))

    def test_the_score_read_on_real_digits(self):
        import os
        names = sorted(n[:-4] for n in os.listdir(HERE / "fixtures") if n.startswith("minigame_score_"))
        self.assertGreaterEqual(len(names), 15)
        for name in names:
            self.assertEqual(reader.score_value(screen(name)), int(name.split("_")[2]), name)
        self.assertIsNone(reader.score_value(screen()), "no digit: None")

    def test_the_hearts_left(self):
        shot = screen("minigame_title_480")
        width, height, pixels = shot
        pixels = bytearray(pixels)
        for count in range(4):
            for x, y in reader.HEARTS[:count]:
                i = (round(y * height) * width + round(x * width)) * 3
                pixels[i:i + 3] = bytes((226, 30, 40))
            self.assertEqual(reader.hearts((width, height, bytes(pixels))), count)

    def test_the_queue_on_the_log(self):
        self.assertEqual(reader.queue(screen("minigame_queue_480")), ("earth", "fire", "earth"))
        shot = screen("minigame_title_480", "minigame_queue_480", "minigame_buttons_480")
        self.assertEqual((reader.screen(shot), reader.opponent(shot)), ("round", "earth"))


class Human(unittest.TestCase):
    def test_taps_land_near_the_centre_after_a_short_pause(self):
        import random
        rng = random.Random(7)
        for element in reader.ELEMENTS:
            centre = reader.BUTTONS[element]
            points = [rules.jitter(centre, rng) for _ in range(200)]
            self.assertTrue(all(abs(x - centre[0]) <= rules.JITTER[0] and abs(y - centre[1]) <= rules.JITTER[1]
                                for x, y in points))
            self.assertGreater(len({round(x * 480) for x, _ in points}), 8, "not always the same pixel")
            for point in points:
                self.assertIsNone(nav.guard("minigame", f"element_{element}", *point, verified=True))
        pauses = [rules.delay(rng) for _ in range(200)]
        self.assertTrue(all(rules.TAP_DELAY[0] <= d <= rules.TAP_DELAY[1] for d in pauses))
        self.assertGreater(len({round(d, 4) for d in pauses}), 50)


class Rules(unittest.TestCase):
    def test_the_games_own_cycle(self):
        # Diagram on screen: fire → earth → wind → water → fire.
        self.assertEqual(rules.BEATEN_BY, {"earth": "fire", "wind": "earth", "water": "wind", "fire": "water"})

    def test_one_answer_per_round(self):
        self.assertEqual(rules.step("round", "earth", b"a", None), ("tap", "element_fire"))
        self.assertEqual(rules.step("round", "earth", b"a", (b"a", 0.3)), ("wait",),
                         "the same score shortly after: the round just answered")
        self.assertEqual(rules.step("round", "wind", (b"a", ("wind", "earth")), ((b"a", ("wind", "earth")), 1.14)),
                         ("wait",), "2026-12-01: 1.1 s, nothing changed yet: never the same opponent twice")
        self.assertEqual(rules.step("round", "earth", (b"a", ("earth",)), ((b"a", ("wind", "earth")), 0.4)),
                         ("tap", "element_fire"), "the opponents moved on: a new round")
        self.assertEqual(rules.step("round", "earth", b"b", (b"a", 0.3)), ("tap", "element_fire"))
        self.assertEqual(rules.step("round", "earth", b"b", (b"a", 0.3, 0.6)), ("wait",),
                         "a burst's opponents still falling: no new answer")
        self.assertEqual(rules.step("round", "earth", b"b", (b"a", 0.7, 0.6)), ("tap", "element_fire"))
        self.assertEqual(rules.step("start", None, None, None), ("tap", "start"))
        self.assertEqual(rules.step("end", None, None, None), ("tap", "confirm"))
        self.assertEqual(rules.step("countdown", None, None, None), ("wait",))
        self.assertEqual(rules.step(None, None, None, None), ("enter",))

    def test_three_by_three_unless_one_is_hidden(self):
        # The user, 2026-12-02: three by three, never with a « ? » among them.
        self.assertEqual(rules.burst_moves(("earth", "wind", "water"), "earth"), ["fire", "earth", "wind"])
        self.assertEqual(rules.burst_moves(("earth", "wind"), "earth"), ["fire", "earth"],
                         "the third a « ? »: the two read ones, never the hidden one")
        self.assertEqual(rules.burst_moves(("earth",), "earth"), ["fire"], "the second a « ? »")
        self.assertEqual(rules.burst_moves((), "earth"), ["fire"])
        self.assertEqual(rules.burst_moves(("wind", "earth", "fire"), "earth"), ["fire"], "the queue misread")

    def test_never_quicker_than_a_person(self):
        # The user, 2026-12-02: 100 ms at least after it shows, 42 % more at most.
        import random
        rng = random.Random(5)
        self.assertEqual(rules.TAP_DELAY, (0.1, 0.1 * 1.42))
        waits = [rules.reaction(rng, 0.0) for _ in range(300)]
        self.assertTrue(all(0.1 <= w <= 0.142 for w in waits))
        self.assertTrue(all(rules.reaction(rng, 0.03) <= 0.112 for _ in range(100)), "counted from the capture")
        self.assertEqual(rules.reaction(rng, 0.5), 0.0, "an old capture: no more wait")
        gaps = rules.burst_gaps(["fire", "fire", "earth"], rng)
        # Start to start: the sleep plus the quickest tap is never under 100 ms.
        self.assertTrue(all(0.1 <= g + rules.TAP_MIN_COST <= 0.142 for g in gaps))
        self.assertGreaterEqual(rules.FEVER_GAP[0], 0.1)

    def test_a_burst_owes_its_opponents_until_a_new_one_is_in_front(self):
        owed = (3, 10.0, ("wind", "earth", "wind"), 5000)
        self.assertEqual(rules.owed_left(owed, 10.5, ("wind", "earth", "wind"), 5000), owed, "not hit yet")
        self.assertEqual(rules.owed_left(owed, 10.6, ("earth", "wind"), 5110), owed, "one hit")
        self.assertEqual(rules.owed_left(owed, 10.7, ("wind",), 5220), owed, "two hits, the last alone")
        # Live 2026-12-02: 0.74 s after a burst on wind earth wind, fire in front.
        self.assertIsNone(rules.owed_left(owed, 10.74, ("fire", "water"), 5220), "a new one")
        self.assertIsNone(rules.owed_left(owed, 10.8, ("wind", "earth"), 5000 + 3 * rules.OWED_POINTS))
        self.assertIsNone(rules.owed_left(owed, 10.0 + 3 * rules.OWED_EACH + rules.OWED_SPARE + 0.1, ()))
        self.assertIsNone(rules.owed_left(None, 1.0))

    def test_same_colour_in_a_row(self):
        rules.SAME_MOST, most = 3, rules.SAME_MOST
        self.addCleanup(setattr, rules, "SAME_MOST", most)
        self.assertEqual(rules.same_run(("earth", "earth", "fire"), "earth"), 2)
        self.assertEqual(rules.same_run(("wind", "wind", "wind"), "wind"), 3)
        self.assertEqual(rules.same_run(("earth", "fire", "earth"), "earth"), 1)
        self.assertEqual(rules.same_run(("fire",), "earth"), 1, "a queue not starting with it: one answer")
        self.assertEqual(rules.same_run((), "earth"), 1)

    def test_the_lease_outlasts_a_long_game(self):
        # 2026-12-01: a game with rage and mini-boss ran past 120 s.
        self.assertGreaterEqual(rules.LEASE_SECONDS, 600)

    def test_a_mode_of_its_own_never_a_default(self):
        self.assertIn("minigame", mode_rules.MODES)
        self.assertNotIn("minigame", mode_rules.DEFAULTS)
        self.assertEqual(mode_rules.mode_name("minigame"), "Mini-jeu")


class Resume(unittest.TestCase):
    """The user, 2026-12-01: the mini-game back 0.5 s after their touch,
    and no notification when Cloud Phone takes the game back."""

    def test_the_mini_game_back_half_a_second_after_the_user(self):
        ports = load("features/ports")
        clock = NS(now=100.0)
        clock.monotonic = lambda: clock.now
        clock.wall = lambda: clock.now
        last = {"monotonic": 100.0, "wall": 100.0}
        lease = ports.Lease(clock, lambda: last)
        clock.now = 100.3
        self.assertIsNotNone(lease.take("minigame", "mini-game", 60), "0.3 s after: still the user's")
        self.assertIsNotNone(lease.take("stage_change", "farm", 60))
        clock.now = 100.6
        self.assertIsNone(lease.take("minigame", "mini-game", 60))
        lease.release("minigame")
        self.assertIsNotNone(lease.take("stage_change", "farm", 60), "the other modes keep their 8 s")
        clock.now = 108.1
        self.assertIsNone(lease.take("stage_change", "farm", 60))

    def test_taking_the_game_back_sends_no_notification(self):
        # The mini-game only: every other take-back is a critical alert
        # (the user, 2026-12-08).
        source = (HERE / "features" / "ports.py").read_text()
        body = source[source.index("    def resumed(holder, reason, idle):"):]
        body = body[:body.index("    lease = Lease(")]
        self.assertNotIn("notify(", body)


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

    def test_never_the_adventure_tab_under_the_soul_weapon_screen(self):
        # 2026-12-01: the parking's panel hides the bottom bar.
        taps = []

        async def capture(max_age=0):
            return (480, 1040, {"screen": "parked"})

        async def tap(*args, **kwargs):
            taps.append(args[1:3])

        async def analyse(function, *args):
            return function(*args)

        fake = NS(guild=lambda s: False, adventure=lambda s: False, in_minigame=lambda s: False,
                  GUILD_MINIGAME=reader.GUILD_MINIGAME)
        look = lambda s: {"screen": "battle", "overlays": ["panel", "soul_weapon", "equipment_weapon"]}
        ports = NS(t=lambda template, **params: {"template": template, "params": params}, capture=capture,
                   analyse=analyse, tap=tap, Busy=Busy, clock=NS(monotonic=lambda: 0.0, sleep=None))
        part = feature.minigame(ports, fake, rules, lambda: {"mode": "minigame"}, NS(look=look))
        with self.assertRaises(Busy):
            asyncio.run(part["api"]["enter"]())
        self.assertEqual(taps, [])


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
            queue = tuple(o for o, _ in self.rounds) if getattr(self, "queue", False) else ()
            return (480, 1040, {"screen": "round", "opponent": opponent, "score": score, "queue": queue,
                                "points": getattr(self, "points", None)})
        return (480, 1040, {"screen": self.state})

    def burst(self, moves):
        self.bursts = getattr(self, "bursts", []) + [list(moves)]
        for move in moves:
            self.tap(move)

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
        elif move == "quit":
            self.state = "end"


class Boss(Game):
    """A mini-boss of four elements; the first tap does not land."""

    def __init__(self):
        super().__init__()
        self.left, self.lost = ["wind", "wind", "water", "earth"], 1

    def shot(self):
        if self.state == "round":
            self.state = "boss"
        if self.state == "boss":
            return (480, 1040, {"screen": "boss", "scroll": tuple(self.left)})
        return super().shot()

    def burst(self, moves):
        self.bursts = getattr(self, "bursts", []) + [list(moves)]
        for move in moves:
            self.tap(move)

    def tap(self, move):
        if self.state == "boss":
            self.taps.append(move)
            if self.lost:
                self.lost -= 1
            elif move == f"element_{rules.answer(self.left[0])}":
                self.left.pop(0)
            if not self.left:
                self.state = "end"
            return
        super().tap(move)


class Loses(Game):
    """Three rounds; a heart goes after the second answer."""

    def shot(self):
        shot = super().shot()
        shot[2]["hearts"] = 3 if len(self.taps) < 3 else 2
        return shot


class Rage(Game):
    def shot(self):
        if self.state == "round" and not getattr(self, "raged", False):
            return (480, 1040, {"screen": "fever"})
        return super().shot()

    def burst(self, moves):
        self.taps.extend(moves)
        self.raged = True


class Playing(unittest.TestCase):
    def play_part(self, game, mode="minigame"):
        """The feature over game, without playing (its api)."""
        import random
        self.screens = []
        fake = NS(screen=lambda s: s[2]["screen"], guild=lambda s: s[2].get("guild", False),
                  adventure=lambda s: s[2].get("adventure", False), QUIT=reader.QUIT,
                  CONFIRM=reader.CONFIRM, BACK=reader.BACK, CALIBRATED=True)

        @__import__("contextlib").asynccontextmanager
        async def leased(*_):
            yield

        async def tap(shot, screen, move, point, verified=False):
            self.assertIsNone(nav.guard(screen, move, *point, verified=verified), move)
            self.screens.append((screen, move))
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
        return feature.minigame(ports, fake, rules, lambda: {"mode": mode}, rng=random.Random(3))

    def play(self, game, write_png=None):
        import random
        fake = NS(screen=lambda s: s[2]["screen"], opponent=lambda s: s[2].get("opponent"),
                  score=lambda s: s[2].get("score"), scroll=lambda s: s[2].get("scroll"),
                  hearts=lambda s: s[2].get("hearts", 3), queue=lambda s: s[2].get("queue", ()),
                  score_value=lambda s: s[2].get("points"), QUIT=reader.QUIT,
                  START=reader.START, CONFIRM=reader.CONFIRM, ELEMENTS=reader.ELEMENTS,
                  button=reader.button, CALIBRATED=True, in_minigame=lambda s: True)

        @__import__("contextlib").asynccontextmanager
        async def leased(*_):
            yield

        async def tap(shot, screen, move, point, verified=False):
            self.assertIsNone(nav.guard(screen, move, *point, verified=verified), move)
            game.tap(move)

        async def taps(shot, screen, moves, gaps, verified=()):
            for move, point in moves:
                self.assertIsNone(nav.guard(screen, move, *point, verified=move in verified), move)
            self.assertEqual(len(gaps), len(moves) - 1)
            game.burst([move for move, _ in moves])

        async def capture(max_age=0):
            return game.shot()

        async def analyse(function, *args):
            return function(*args)

        async def sleep(seconds):
            game.now += seconds

        ports = NS(t=lambda template, **params: {"template": template, "params": params},
                   english=lambda value: value, log=lambda *a, **k: None, enabled=lambda: True,
                   capture=capture, analyse=analyse, tap=tap, taps=taps, leased=leased, Busy=Busy,
                   clock=NS(monotonic=lambda: game.now, sleep=sleep))
        ports.data_path = lambda name: "/data/" + name
        part = feature.minigame(ports, fake, rules, lambda: {"mode": "minigame"}, rng=random.Random(3),
                                write_png=write_png)
        asyncio.run(part["api"]["game"]())
        return part

    def test_the_mini_boss_in_one_burst(self):
        game = Boss()
        game.lost = 0
        self.play(game)
        self.assertEqual(game.taps[0], "start")
        self.assertEqual(game.taps[-1], "confirm")
        # wind wind water earth: earth earth wind fire, all four at once.
        self.assertEqual(game.bursts, [["element_earth", "element_earth", "element_wind", "element_fire"]])

    def test_the_boss_taps_at_a_hits_pace(self):
        # 2026-12-01: 70-120 ms apart counted against the slot being hit.
        self.assertGreaterEqual(rules.BOSS_GAP[0], 0.3)

    def test_a_flashing_slot_is_never_answered_again(self):
        # Real captures of 2026-12-01: the slot being hit flashes for over a
        # second and still reads as its element; answering it again after
        # 1 s was a wrong colour. Again only after BOSS_WAIT, nothing changed.
        self.assertFalse(rules.boss_due(("earth", "wind", "water"), (3, 10.0), 11.1))
        self.assertTrue(rules.boss_due(("earth", "wind", "water"), (3, 10.0), 10.0 + rules.BOSS_WAIT))
        self.assertFalse(rules.boss_due(("wind", "water"), (3, 10.0), 20.0), "fewer left: still landing")
        self.assertTrue(rules.boss_due(("fire",), None, 0.0))
        self.assertEqual(rules.boss_answers(("water", "earth", "wind", "water")),
                         ("element_wind", "element_fire", "element_earth", "element_wind"))
        self.assertEqual(rules.boss_answers("unclear"), ())

    def test_the_rage_taps_in_short_bursts(self):
        game = Rage()
        self.play(game)
        burst = game.taps[1:1 + rules.FEVER_BURST]
        self.assertTrue(all(move.startswith("element_") for move in burst), game.taps)
        self.assertEqual(game.taps[1 + rules.FEVER_BURST:], ["element_fire", "element_fire", "element_wind", "confirm"])

    def test_a_game_is_started_answered_once_per_round_and_confirmed(self):
        game = Game()
        part = self.play(game)
        self.assertEqual(game.taps, ["start", "element_fire", "element_fire", "element_wind", "confirm"])
        self.assertEqual(part["api"]["state"]()["rounds"], 3)
        self.assertEqual(part["api"]["state"]()["games"], 1, "one Start per game")

    def test_the_screens_behind_a_heart_lost_are_kept(self):
        game, written = Loses(), {}
        part = self.play(game, write_png=lambda path, shot: written.__setitem__(path, shot))
        lost = part["api"]["state"]()["last_game"]["lost"]
        self.assertEqual(len(lost), 1)
        reads = lost[0][-1]
        self.assertEqual([read.get("tap") for _, read in reads], ["element_fire", "element_fire", None])
        self.assertEqual(sorted(path for path in written if "lost" in path),
                         [f"/data/failures/minigame_lost_0_{i}.png" for i in range(3)])
        self.assertIn("/data/failures/minigame_end.png", written)

    def test_at_the_sprint_score_the_time_is_kept_and_the_game_ended(self):
        # The user, 2026-12-02: the best time to 20,000, reset by the red arrow.
        rules.SPRINT, sprint = 20000, rules.SPRINT
        self.addCleanup(setattr, rules, "SPRINT", sprint)
        game = Game()
        game.points = 25000
        part = self.play(game)
        self.assertIn("quit", game.taps)
        sprints = part["api"]["state"]()["sprints"]
        self.assertEqual(len(sprints), 1)
        self.assertEqual(sprints[0]["score"], 25000)
        self.assertEqual(part["api"]["state"]()["sprint"], 20000)

    def test_whole_games_for_the_high_score(self):
        self.assertIsNone(rules.SPRINT, "never ended at a score: whole games")
        game = Game()
        game.points = 25000
        self.play(game)
        self.assertNotIn("quit", game.taps)

    def test_leaving_mid_game_ends_it_and_goes_back_to_the_adventure_panel(self):
        # 2026-12-03: the mode changed mid-game; the end screen stayed up and
        # blocked Gear Farming for 2 h. Now: red arrow, Confirm, the start
        # screen's arrow, the Guild's back arrow: the Adventure panel.
        game = Game()
        game.state, screens_after = "round", {"quit": "end", "confirm": "start", "back": "guild"}
        taps = []

        def shot():
            if game.state == "guild":
                return (480, 1040, {"screen": None, "guild": True})
            if game.state == "adventure":
                return (480, 1040, {"screen": None, "adventure": True})
            return Game.shot(game)

        def tap(move):
            taps.append(move)
            game.state = {"quit": "end", "confirm": "start", "back": "guild"}[move] \
                if game.state != "guild" else "adventure"
        game.shot, game.tap = shot, tap
        part = self.play_part(game, mode="mpw18")
        asyncio.run(part["api"]["leave"]())
        self.assertEqual(taps, ["quit", "confirm", "back", "back"])
        self.assertEqual(game.state, "adventure")
        self.assertEqual([screen for screen, _ in self.screens], ["minigame", "minigame", "minigame", "guild"])

    def test_same_colour_opponents_in_one_burst(self):
        rules.SAME_MOST, most = 3, rules.SAME_MOST
        self.addCleanup(setattr, rules, "SAME_MOST", most)
        game = Game()
        game.queue = True
        part = self.play(game)
        # earth earth water, all three read: one burst of three.
        self.assertEqual(game.bursts, [["element_fire", "element_fire", "element_wind"]])
        self.assertEqual(game.taps, ["start", "element_fire", "element_fire", "element_wind", "confirm"])
        self.assertEqual(part["api"]["state"]()["rounds"], 3)


if __name__ == "__main__":
    unittest.main()
