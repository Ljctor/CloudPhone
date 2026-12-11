"""Bond of Friendship: real 2026-11-24 crops of the hub, a companion's
pairs and the Enhance Bond picker; the slots' skills; guarded moves only."""
import importlib.util
import os
import unittest
from types import SimpleNamespace

import test_screen_model as model

HERE = os.path.dirname(os.path.abspath(__file__))
screens, nav = model.screens, model.nav
spec = importlib.util.spec_from_file_location("slayer_legend_test_bond", os.path.join(HERE, "bond.py"))
bond = importlib.util.module_from_spec(spec)
spec.loader.exec_module(bond)

HUB = ("bond_hub_title_480", "bond_hub_hint_480", "bond_hub_close_480")
PAIR = ("bond_pair_title_480", "bond_pair_hint_480", "bond_pair_back_480")


def pair(top, bottom):
    """A pair screen with these slot icons, each pasted at its slot."""
    width, height, pixels = model.screen(*PAIR)
    out = bytearray(pixels)
    for slot, key in enumerate((top, bottom)):
        if key is None:
            continue
        sw, sh, x, y, w, h, data = screens.fixture(f"bond_skill_{key}_480")
        left, top_y = bond.SLOT_ICONS[slot]
        for row in range(h):
            start = ((top_y + row) * width + left) * 3
            out[start:start + w * 3] = data[row * w * 3:(row + 1) * w * 3]
    return width, height, bytes(out)


class Screens(unittest.TestCase):
    def test_each_screen_needs_all_its_landmarks(self):
        self.assertTrue(bond.hub(model.screen(*HUB)))
        self.assertTrue(bond.pair(model.screen(*PAIR)))
        self.assertTrue(bond.picker(model.screen("bond_picker_title_480")))
        for parts, reader in ((HUB, bond.hub), (PAIR, bond.pair)):
            for missing in parts:
                self.assertFalse(reader(model.screen(*(p for p in parts if p != missing))), missing)
        self.assertFalse(bond.hub(model.screen(*PAIR)))
        self.assertFalse(bond.pair(model.screen(*HUB)))

    def test_look_names_them(self):
        self.assertIn("bond_hub", screens.look(model.made("bond_hub"))["overlays"])
        self.assertIn("bond_pair", screens.look(model.made("bond_pair"))["overlays"])
        self.assertEqual(screens.look(model.made("bond_picker"))["screen"], "bond_picker")


class Skills(unittest.TestCase):
    def test_miho_with_the_player_reads_gold(self):
        self.assertEqual(bond.slot_skills(pair("gold_rush", "gold_rush_ii")), ["gold_rush", "gold_rush_ii"])
        self.assertIs(bond.gold_ok(pair("gold_rush", "gold_rush_ii")), True)

    def test_a_known_other_skill_is_not_gold(self):
        self.assertIs(bond.gold_ok(pair("red_greed", "gold_rush_ii")), False)
        self.assertIs(bond.gold_ok(pair("gold_rush", "shadow_brand")), False)

    def test_an_unknown_icon_is_unsure_never_gold(self):
        self.assertEqual(bond.slot_skills(pair("gold_rush", None)), ["gold_rush", None])
        self.assertIsNone(bond.gold_ok(pair("gold_rush", None)))
        self.assertEqual(bond.slot_skills(model.screen(*HUB)), [])
        self.assertIsNone(bond.gold_ok(model.screen(*HUB)))

    def test_at_another_screen_size(self):
        shot = model.scaled(pair("gold_rush", "gold_rush_ii"), 720, 1560)
        self.assertIs(bond.gold_ok(shot), True)


class Moves(unittest.TestCase):
    def guard(self, screen, move, point, overlay=None, base="battle"):
        seen = {"look": {"screen": base, "overlays": ["panel", overlay] if overlay else []}}
        return nav.guard(screen, move, *point, verified=True, seen=seen)

    def test_navigation_needs_the_recognised_screen(self):
        for screen, move in (("bond_hub", "miho"), ("bond_hub", "close"), ("bond_pair", "tab_1"),
                             ("bond_pair", "tab_2"), ("bond_pair", "tab_3"), ("bond_pair", "back")):
            point = next(m for m in nav.connections(screen) if m["id"] == move)["tap"]
            with self.subTest(move=f"{screen}/{move}"):
                self.assertIsNone(self.guard(screen, move, point, overlay=screen))
                self.assertIsNotNone(self.guard(screen, move, point))

    def test_nothing_that_changes_a_bond_is_allowed(self):
        # A slot opens Enhance Bond; its skills and Select change the bond.
        for x, y in ((0.3, 0.83), (0.6, 0.83), (0.3, 0.91), (0.6, 0.91)):
            self.assertIsNotNone(self.guard("bond_pair", "tab_1", (x, y), overlay="bond_pair"))
        for x, y in ((0.5, 0.79), (0.3, 0.47), (0.7, 0.62)):
            self.assertIsNotNone(nav.guard("bond_picker", "close", x, y, verified=True,
                                           seen={"look": {"screen": "bond_picker", "overlays": []}}))
        self.assertIsNone(nav.guard("bond_picker", "close", 0.5, 0.87, verified=True,
                                    seen={"look": {"screen": "bond_picker", "overlays": []}}))



class Reading(unittest.TestCase):
    """The observation reader on Miho's real pair screens."""

    def miho(self, top, bottom, tab=0):
        shot = pair(top, bottom)
        width, height, pixels = shot
        out = bytearray(pixels)
        for name in (*(f"bond_tab_{tab}_480" for tab in bond.MIHO_TABS), "bond_miho_sprite_480"):
            sw, sh, x, y, w, h, data = screens.fixture(name)
            for row in range(h):
                start = ((y + row) * width + x) * 3
                out[start:start + w * 3] = data[row * w * 3:(row + 1) * w * 3]
        # The selected tab's orange frame.
        x0 = bond.TABS_X[tab]
        for y in bond.TAB_FRAME_Y:
            for x in range(x0 - 4, x0 + bond.TAB_W - 4):
                out[(y * width + x) * 3:(y * width + x) * 3 + 3] = bytes((255, 114, 0))
        return width, height, bytes(out)

    def test_the_players_own_portrait_may_change(self):
        # 2026-12-11 03:37 and 04:42: the player's tab portrait had changed
        # (a new look) and « Miho's pairs not recognised » stopped the gold
        # bond on a screen already gold. Zeke, Luna and Miho's sprite say it.
        shot = self.miho("gold_rush", "gold_rush_ii")
        width, height, pixels = shot
        out = bytearray(pixels)
        sw, sh, x, y, w, h, data = screens.fixture("bond_tab_lictor_480")
        for row in range(h):
            start = ((y + row) * width + x) * 3
            out[start:start + w * 3] = bytes(255 - value for value in out[start:start + w * 3])
        self.assertTrue(bond.miho_lictor((width, height, bytes(out))))

    def test_another_companions_pairs_are_not_mihos(self):
        shot = self.miho("gold_rush", "gold_rush_ii")
        width, height, pixels = shot
        out = bytearray(pixels)
        sw, sh, x, y, w, h, data = screens.fixture("bond_miho_sprite_480")
        for row in range(h):
            start = ((y + row) * width + x) * 3
            out[start:start + w * 3] = bytes(w * 3)
        self.assertFalse(bond.miho((width, height, bytes(out))), "no Miho sprite: not her pairs")

    def test_miho_lictor_only(self):
        self.assertTrue(bond.miho_lictor(self.miho("gold_rush", "gold_rush_ii")))
        self.assertFalse(bond.miho_lictor(self.miho("gold_rush", "gold_rush_ii", tab=1)))
        self.assertFalse(bond.miho_lictor(pair("gold_rush", "gold_rush_ii")), "tabs unseen: not Miho's")

    def test_the_reader_reports_gold_or_not(self):
        import test_game
        readers = test_game.reader_module.reader_table(
            test_game.screens, test_game.load("stage"), test_game.load("stage_select"), test_game.load("gold"),
            test_game.load("soul_counters"), test_game.load("soul_weapon"), test_game.load("engraving_screen"),
            test_game.load("battle_controls"), test_game.load("features/screen_rules"), test_game.TABLE,
            test_game.WEAPONS, bond=bond)
        read = readers["bond_miho"]
        overlays = {"panel", "bond_pair"}
        self.assertEqual(read(self.miho("gold_rush", "gold_rush_ii"), "battle", overlays, False),
                         {"bond_miho_lictor": "gold"})
        self.assertEqual(read(self.miho("red_greed", "gold_rush_ii"), "battle", overlays, False),
                         {"bond_miho_lictor": "not gold"})
        self.assertEqual(read(self.miho("gold_rush", None), "battle", overlays, False), {"bond_miho_lictor": None})
        self.assertEqual(read(self.miho("red_greed", "gold_rush_ii", tab=1), "battle", overlays, False), {},
                         "another partner's slots say nothing about Miho and the player")
        self.assertEqual(test_game.rules.READERS["bond_miho"]["on"], [("battle", "bond_pair")])

    def test_one_alert_when_it_stops_being_gold(self):
        import test_game
        logged = []
        ports = SimpleNamespace(clock=SimpleNamespace(wall=lambda: 1000.0, monotonic=lambda: 0.0),
                                store=SimpleNamespace(saved={}, register=lambda *a: None, save=lambda: None),
                                log=lambda level, text, notify=False, **k: logged.append((level, text, notify)))
        facts = test_game.fact_module.FactStore(ports, test_game.rules)
        alerts = lambda: [entry for entry in logged if entry[2]]
        facts.note({"bond_miho_lictor": "gold"})
        self.assertEqual(alerts(), [])
        facts.note({"bond_miho_lictor": "not gold"})
        facts.note({"bond_miho_lictor": "not gold"})
        self.assertEqual(len(alerts()), 1)
        facts.note({"bond_miho_lictor": None})
        facts.note({"bond_miho_lictor": "gold"})
        facts.note({"bond_miho_lictor": "not gold"})
        self.assertEqual(len(alerts()), 2)


def picker_with(cells, minus=None):
    """The Enhance Bond picker (real title) with gold icons pasted in cells
    {(col, row): key} and a white minus badge on cell minus."""
    width, height, pixels = model.screen("bond_picker_title_480")
    out = bytearray(pixels)
    for (col, row), key in cells.items():
        sw, sh, x, y, w, h, data = screens.fixture(f"bond_pick_{key}_480")
        left, top = bond.PICK_X[col], bond.PICK_Y[row]
        for line in range(h):
            start = ((top + line) * width + left) * 3
            out[start:start + w * 3] = data[line * w * 3:(line + 1) * w * 3]
    if minus is not None:
        x0, y0, x1, y1 = bond.MINUS_BOX
        left, top = bond.PICK_X[minus[0]], bond.PICK_Y[minus[1]]
        for y in range(top + y0 + 4, top + y1 - 4):
            for x in range(left + x0 + 2, left + x1 - 2):
                out[(y * width + x) * 3:(y * width + x) * 3 + 3] = b"\xff\xff\xff"
    return width, height, bytes(out)


class Picker(unittest.TestCase):
    """2026-12-09: the plugin sets the gold skills itself (the user: « tu
    dois pouvoir mettre les bonus gold tout seul aussi pour le farm sur le
    bond Lictor <> Miho »). Real crops of the 2026-11-24 picker."""

    def test_each_gold_skill_is_found_wherever_it_is(self):
        for cells in ({(2, 0): "gold_rush", (1, 1): "gold_rush_ii"},
                      {(0, 2): "gold_rush", (2, 1): "gold_rush_ii"}):
            shot = picker_with(cells)
            for cell, key in cells.items():
                self.assertEqual(bond.pick_cell(shot, key), cell, (cells, key))

    def test_a_missing_skill_or_another_screen_is_none(self):
        self.assertIsNone(bond.pick_cell(picker_with({(2, 0): "gold_rush"}), "gold_rush_ii"))
        self.assertIsNone(bond.pick_cell(pair("gold_rush", "gold_rush_ii"), "gold_rush"))

    def test_the_minus_badge_cell(self):
        self.assertEqual(bond.minus_cell(picker_with({}, minus=(1, 1))), (1, 1))
        self.assertIsNone(bond.minus_cell(picker_with({})))

    def test_what_to_set(self):
        self.assertEqual(bond.wanted(["gold_rush", "gold_rush_ii"]), {})
        self.assertEqual(bond.wanted(["gold_rush_ii", "gold_rush"]), {})
        self.assertEqual(bond.wanted(["red_greed", "gold_rush_ii"]), {0: "gold_rush"})
        self.assertEqual(bond.wanted(["red_greed", "gold_rush"]), {0: "gold_rush_ii"})
        self.assertEqual(bond.wanted(["red_greed", "shadow_brand"]), {0: "gold_rush", 1: "gold_rush_ii"})
        self.assertIsNone(bond.wanted(["gold_rush", None]), "an unread slot: nothing changed blind")

    def test_the_moves_are_allowed_the_minus_never(self):
        pair_seen = {"look": {"screen": "battle", "overlays": ["panel", "bond_pair"]}}
        picker_seen = {"look": {"screen": "bond_picker", "overlays": []}}
        for slot, move in enumerate(("slot_top", "slot_bottom")):
            self.assertIsNone(nav.guard("bond_pair", move, *bond.SLOT_TAPS[slot], verified=True, seen=pair_seen))
            self.assertIsNotNone(nav.guard("bond_pair", move, *bond.SLOT_TAPS[slot], verified=False, seen=pair_seen))
        for cell in ((0, 0), (2, 0), (1, 1), (2, 2)):
            self.assertIsNone(nav.guard("bond_picker", "choose", *bond.pick_tap(cell), verified=True, seen=picker_seen))
        self.assertIsNone(nav.guard("bond_picker", "select", *bond.SELECT_TAP, verified=True, seen=picker_seen))
        self.assertIsNotNone(nav.guard("bond_picker", "select", *bond.SELECT_TAP, verified=True,
                                       seen={"look": {"screen": "battle", "overlays": []}}))
        # The minus badge's spot (a cell's top-right corner) is no cell.
        x0, y0, _, _ = bond.MINUS_BOX
        for col, row in ((0, 0), (1, 0), (2, 0)):
            x, y = (bond.PICK_X[col] + x0 + 9) / 480, (bond.PICK_Y[row] + y0 + 4) / 1040
            self.assertIsNotNone(nav.guard("bond_picker", "choose", x, y, verified=True, seen=picker_seen))


class Setup(unittest.TestCase):
    """features/bond_setup.py on a screen machine (battle, Companion, hub,
    Miho's pairs, the picker), every tap through the real navigation guard."""

    def run_setup(self, top, bottom, select_works=True, tab=0):
        import asyncio
        spec = importlib.util.spec_from_file_location("bond_setup_feature", os.path.join(HERE, "features", "bond_setup.py"))
        feature = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(feature)
        state = {"screen": "battle", "slots": [top, bottom], "tab": tab, "slot": None, "chosen": None}
        taps, logged, kept = [], [], []

        class StopError(Exception):
            def __init__(self, text, **params):
                super().__init__(text.format(**params) if params else text)

        def shot():
            return ("shot", dict(state, slots=list(state["slots"])))

        fake = SimpleNamespace(
            hub=lambda s: s[1]["screen"] == "hub", pair=lambda s: s[1]["screen"] == "pair",
            picker=lambda s: s[1]["screen"] == "picker", miho=lambda s: s[1]["screen"] == "pair",
            miho_lictor=lambda s: s[1]["screen"] == "pair" and s[1]["tab"] == 0,
            slot_skills=lambda s: list(s[1]["slots"]) if s[1]["screen"] == "pair" else [],
            wanted=bond.wanted, GOLD=bond.GOLD, SLOT_TAPS=bond.SLOT_TAPS, SELECT_TAP=bond.SELECT_TAP,
            pick_cell=lambda s, key: {"gold_rush": (2, 0), "gold_rush_ii": (1, 1)}[key] if s[1]["screen"] == "picker" else None,
            minus_cell=lambda s: (0, 0), pick_tap=bond.pick_tap)
        fake_screens = SimpleNamespace(
            open_tab=lambda s: (.585, "companion") if s[1]["screen"] == "companion" else None,
            look=lambda s: {"screen": "bond_picker" if s[1]["screen"] == "picker" else "battle",
                            "overlays": {"hub": ["panel", "bond_hub"], "pair": ["panel", "bond_pair"],
                                         "companion": ["panel"]}.get(s[1]["screen"], [])})
        cells = {(2, 0): "gold_rush", (1, 1): "gold_rush_ii"}

        async def tap(s, screen, move, point, verified=False, seen=None):
            refusal = nav.guard(screen, move, point[0], point[1], "tap", verified, seen)
            if refusal and screen not in ("battle", "companion"):
                raise AssertionError(refusal)
            taps.append((screen, move))
            where = state["screen"]
            if move == "menu_companion":
                state["screen"] = "companion"
            elif move == "bond":
                state["screen"] = "hub"
            elif move == "miho":
                state["screen"] = "pair"
            elif move == "tab_1":
                state["tab"] = 0
            elif move in ("slot_top", "slot_bottom"):
                state["screen"], state["slot"] = "picker", ("slot_top", "slot_bottom").index(move)
            elif move == "choose":
                col = round((point[0] * 480 - 22 - bond.PICK_X[0]) / 89)
                row = round((point[1] * 1040 - 22 - bond.PICK_Y[0]) / 85)
                state["chosen"] = cells.get((col, row))
            elif move == "select":
                state["screen"] = "pair" if select_works else "other"
                if select_works:
                    state["slots"][state["slot"]] = state["chosen"]
            elif move == "close" and where == "picker":
                state["screen"] = "pair"
            elif move == "back":
                state["screen"] = "hub"
            elif move == "close" and where == "hub":
                state["screen"] = "companion"

        async def look():
            return shot()

        async def settle(read, accept=bool, **kw):
            s = shot()
            return s, read(s)

        async def to_battle():
            if state["screen"] == "companion":
                taps.append(("companion", "close"))
                state["screen"] = "battle"
            if state["screen"] != "battle":
                raise StopError("écran inattendu")
            return shot()

        async def analyse(fn, *args):
            return fn(*args)

        async def sleep(seconds):
            pass

        ports = SimpleNamespace(analyse=analyse, clock=SimpleNamespace(sleep=sleep),
                                log=lambda level, text, notify=False: logged.append((level, text, notify)))
        part = feature.bond_setup(ports, fake_screens, fake, look, settle, tap, to_battle,
                                  lambda name, s: kept.append(name), StopError)
        try:
            answer = asyncio.run(part["ensure"]())
        except StopError as e:
            answer = e
        return answer, state, taps, logged, kept

    def test_already_gold_is_read_and_left(self):
        answer, state, taps, logged, kept = self.run_setup("gold_rush", "gold_rush_ii")
        self.assertEqual(answer, {"changed": []})
        self.assertEqual(state["screen"], "battle")
        self.assertFalse([move for _, move in taps if move in ("slot_top", "slot_bottom", "choose", "select")])
        self.assertFalse([entry for entry in logged if entry[2]], "nothing changed: no alert")

    def test_a_slot_not_gold_gets_its_gold_skill(self):
        answer, state, taps, logged, kept = self.run_setup("red_greed", "gold_rush_ii", tab=1)
        self.assertEqual(answer, {"changed": ["Gold Rush"]})
        self.assertEqual(state["slots"], ["gold_rush", "gold_rush_ii"])
        self.assertEqual(state["screen"], "battle")
        self.assertIn(("bond_pair", "tab_1"), taps, "Lictor's tab chosen first")
        self.assertEqual([move for _, move in taps if move in ("slot_top", "slot_bottom", "choose", "select")],
                         ["slot_top", "choose", "select"])
        self.assertEqual(len([entry for entry in logged if entry[2]]), 1, "one alert: what was set")

    def test_both_slots(self):
        answer, state, *_ = self.run_setup("red_greed", "shadow_brand")
        self.assertEqual(answer, {"changed": ["Gold Rush", "Gold Rush II"]})
        self.assertEqual(state["slots"], ["gold_rush", "gold_rush_ii"])

    def test_an_unread_slot_changes_nothing(self):
        answer, state, taps, logged, kept = self.run_setup("gold_rush", None)
        self.assertIsInstance(answer, Exception)
        self.assertFalse([move for _, move in taps if move in ("slot_top", "slot_bottom", "choose", "select")])
        self.assertEqual(kept, ["bond"])
        self.assertEqual(state["screen"], "battle", "back to the battle anyway")

    def test_anything_after_select_stops_with_the_screen_kept(self):
        # A cost or a confirmation never seen: no further tap on it.
        answer, state, taps, logged, kept = self.run_setup("red_greed", "gold_rush_ii", select_works=False)
        self.assertIsInstance(answer, Exception)
        self.assertEqual(taps[-1], ("bond_picker", "select"))
        self.assertEqual(kept, ["bond"])


if __name__ == "__main__":
    unittest.main()
