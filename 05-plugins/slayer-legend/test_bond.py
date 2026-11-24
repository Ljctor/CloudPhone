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


if __name__ == "__main__":
    unittest.main()


class Reading(unittest.TestCase):
    """The observation reader on Miho's real pair screens."""

    def miho(self, top, bottom, tab=0):
        shot = pair(top, bottom)
        width, height, pixels = shot
        out = bytearray(pixels)
        for name in bond.MIHO_TABS:
            sw, sh, x, y, w, h, data = screens.fixture(f"bond_tab_{name}_480")
            for row in range(h):
                start = ((y + row) * width + x) * 3
                out[start:start + w * 3] = data[row * w * 3:(row + 1) * w * 3]
        # The selected tab's orange frame.
        x0 = bond.TABS_X[tab]
        for y in bond.TAB_FRAME_Y:
            for x in range(x0 - 4, x0 + bond.TAB_W - 4):
                out[(y * width + x) * 3:(y * width + x) * 3 + 3] = bytes((255, 114, 0))
        return width, height, bytes(out)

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
