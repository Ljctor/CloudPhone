"""Equipping the loadout's soul weapon: the Soul Weapon screen's readers on
crops of real captures (fixtures/sw_*: never a full screen, nothing with
the account's name), the planning rules on views described here, and the
guarded sequence against a scripted game (fake ports with the real
navigation guard, readers answering from the game's state, virtual
time). Nothing touches Android.
Run: python3 -m unittest test_soul_weapon"""

import asyncio
import contextlib
import copy
import importlib.util
import json
import os
import unittest
from types import SimpleNamespace

HERE = os.path.dirname(os.path.abspath(__file__))
FIXTURES = os.path.join(HERE, "fixtures")


def load(name):
    spec = importlib.util.spec_from_file_location(f"slayer_legend_sw_{name.replace('/', '_')}",
                                                  os.path.join(HERE, f"{name}.py"))
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


reader = load("soul_weapon")
LOG = load("features/ports").python_log("slayer-legend")
EXCEPTION = load("features/ports").exception_log(LOG)
TEXTS = load("features/ports").text_ports()
french = TEXTS["french"]
rules = load("features/soul_weapon_rules")
feature = load("features/soul_weapon")
stage_change = load("features/stage_change")
stage_rules = load("features/stage_change_rules")
nav = load("nav")
es = load("engraving_screen")
engraving_setup = load("features/engraving_setup")
setup_rules = load("features/engraving_setup_rules")
engraving_rules = load("features/engraving_rules")
screens = load("screens")
fixtures = load("test_fixtures")
with open(os.path.join(HERE, "engravings.json"), encoding="utf-8") as f:
    TABLE = json.load(f)
with open(os.path.join(HERE, "stages.json"), encoding="utf-8") as f:
    STAGES = json.load(f)
NAMES = reader.names_of(TABLE)
ORDER = rules.order_names(TABLE)
AMBITION, GRAND = 32, 45


def screen(*names):
    return fixtures.screen(*names)


class Readers(unittest.TestCase):
    def test_title(self):
        self.assertTrue(reader.title(screen("sw_title")))
        self.assertFalse(reader.title(screen("sw_name_ambition")))
        self.assertFalse(reader.title(screen("sw_tabs")))

    def test_names(self):
        self.assertEqual(reader.name(screen("sw_name_ambition"), NAMES), "Ambition")
        self.assertEqual(reader.name(screen("sw_name_grand"), NAMES), "Grand")
        self.assertEqual(reader.name(screen("sw_name_vision"), NAMES), "Vision")
        # The Soul Weapon screen is not an ordinary weapon's card.
        self.assertFalse(reader.weapon_detail(screen("sw_title", "sw_name_vision")))
        # Against a list without it, the closest is not taken.
        self.assertIsNone(reader.name(screen("sw_name_grand"), [n for n in NAMES if n != "Grand"]))
        self.assertIsNone(reader.name(screen("sw_title"), NAMES))

    def test_actual_honor_missing_h_glyph_and_owned_zero(self):
        original = screen("sw_name_honor", "sw_owned_honor_0")
        for width, height in ((480, 1040), (720, 1560)):
            with self.subTest(width=width):
                shot = NativeReaders.resized(original, width, height)
                self.assertEqual(reader.read_name(shot), "Honor")
                self.assertEqual(reader.name(shot, NAMES), "Honor")
                self.assertEqual(reader.owned(shot), 0)
                self.assertIsNone(reader.name(shot, ["Ambition", "Grand"]))
                self.assertIsNone(reader.name(shot, NAMES + ["Honour"]))
                observed = reader.view(shot, NAMES)
                observed.update(open=True, rows=rows(5, 2), tag="Equip")
                step = rules.plan(observed, "Honor", rules.fresh_memory(None), ORDER, True)
                self.assertEqual(step[0], "fail")
                self.assertIn("Owned : 0", french(step[1]))

    def test_actual_ecstasy_rendering_and_missing_y(self):
        original = screen("sw_name_ecstasy")
        for width, height in ((480, 1040), (720, 1560)):
            with self.subTest(width=width):
                shot = NativeReaders.resized(original, width, height)
                self.assertEqual(reader.read_name(shot), "Ecstasy")
                self.assertEqual(reader.name(shot, NAMES), "Ecstasy")
                self.assertIsNone(reader.name(shot, ["Ambition", "Grand"]))
                self.assertIsNone(reader.name(shot, NAMES + ["Ecstacy"]))

    def test_actual_friendship_missing_f(self):
        original = screen("sw_name_friendship")
        for width, height in ((480, 1040), (720, 1560)):
            shot = NativeReaders.resized(original, width, height)
            self.assertEqual(reader.read_name(shot), "Friendship")
            self.assertEqual(reader.name(shot, NAMES), "Friendship")
            self.assertIsNone(reader.name(shot, ["Ambition", "Grand"]))
            self.assertIsNone(reader.name(shot, NAMES + ["Friendshib"]))

    def test_actual_skilfulness_and_relax_missing_k_x(self):
        for fixture, expected, ambiguous in (("sw_name_skilfulness", "Skilfulness", "Skilfulnes"),
                                              ("sw_name_relax_480", "Relax", "Relas")):
            for width, height in ((480, 1040), (720, 1560)):
                with self.subTest(fixture=fixture, width=width):
                    shot = NativeReaders.resized(screen(fixture), width, height)
                    self.assertEqual(reader.read_name(shot), expected)
                    self.assertEqual(reader.name(shot, NAMES), expected)
                    self.assertIsNone(reader.name(shot, ["Ambition", "Grand"]))
                    if expected in reader.NAME_NATIVE_TEMPLATES:
                        # Existing exact Relax template keeps its identity;
                        # it never fuzzily becomes a supplied near-name.
                        self.assertEqual(reader.name(shot, NAMES + [ambiguous]), expected)
                        self.assertIsNone(reader.name(shot, [ambiguous]))
                    else:
                        self.assertIsNone(reader.name(shot, NAMES + [ambiguous]))

    def test_owned(self):
        self.assertEqual(reader.owned(screen("sw_owned_1")), 1)
        self.assertEqual(reader.owned(screen("sw_owned_0")), 0)
        self.assertIsNone(reader.owned(screen("sw_name_grand")))

    def test_list(self):
        none = reader.rows(screen("sw_list_none"))
        first = reader.rows(screen("sw_list_first"))
        self.assertEqual(len(none), 5)
        self.assertEqual(len(first), 5)
        self.assertEqual([row["selected"] for row in none], [False] * 5)
        self.assertEqual([row["selected"] for row in first], [True] + [False] * 4)
        # The first cell's tap, where sw_other's was taken (0.087, 0.61):
        # in its upper part.
        x, y = reader.select_point(first[0])
        self.assertAlmostEqual(x, 0.087)
        self.assertTrue(first[0]["top"] < y < (first[0]["top"] + first[0]["bottom"]) / 2)
        self.assertEqual(reader.tags(screen("sw_list_first")), [])

    def test_tab(self):
        self.assertEqual(reader.tab(screen("sw_tabs")), "weapon")
        self.assertIsNone(reader.tab(screen("sw_title")))

    def test_badge(self):
        self.assertIs(reader.equipped_badge(screen("sw_badge_red")), True)
        self.assertIs(reader.equipped_badge(screen("sw_badge_grey")), False)
        # Actual owned, unequipped Relax is also red: not state evidence.
        self.assertFalse(reader.BADGE_TELLS)

    def test_whole_screen(self):
        shot = screen("sw_title", "sw_name_ambition", "sw_owned_1", "sw_list_none", "sw_badge_red")
        view = reader.view(shot, NAMES)
        self.assertEqual((view["open"], view["selected"], view["owned"], view["tag"]), (True, "Ambition", 1, None))
        self.assertEqual(len(view["rows"]), 5)


class NativeReaders(unittest.TestCase):
    @staticmethod
    def resized(shot, width, height):
        sw, sh, pixels = shot
        xs = [int(x * sw / width) * 3 for x in range(width)]
        return width, height, b"".join(
            b"".join(pixels[start + x:start + x + 3] for x in xs)
            for start in (int(y * sh / height) * sw * 3 for y in range(height)))

    def test_real_soul_readers_at_480_and_720(self):
        cases = [(("sw_title",), reader.title, ()),
                 (("sw_name_ambition",), reader.name, (NAMES,)),
                 (("sw_name_grand",), reader.name, (NAMES,)),
                 (("sw_name_vision",), reader.name, (NAMES,)),
                 (("sw_owned_1",), reader.owned, ()),
                 (("sw_owned_0",), reader.owned, ()),
                 (("sw_list_first",), reader.rows, ()),
                 (("sw_tag_unequip",), reader.tag, ()),
                 (("sw_tabs",), reader.tab, ()),
                 (("sw_badge_red",), reader.equipped_badge, ()),
                 (("sw_badge_grey",), reader.equipped_badge, ())]
        for names, read, args in cases:
            original = screen(*names)
            expected = read(original, *args)
            for width, height in [(480, 1040), (720, 1560)]:
                with self.subTest(fixtures=names, width=width):
                    self.assertEqual(read(self.resized(original, width, height), *args), expected)
        self.assertTrue(reader.TAG_LEARNED, 'both real tag states have now been captured')
        self.assertFalse(reader.BADGE_TELLS, 'colour geometry does not prove equipped state')

    def test_view_and_tap_fractions_are_consistent_at_720(self):
        original = screen("sw_title", "sw_name_ambition", "sw_owned_1", "sw_list_none", "sw_tag_unequip")
        expected = reader.view(original, NAMES)
        native = self.resized(original, 720, 1560)
        self.assertEqual(reader.view(native, NAMES), expected)
        for cell in reader.rows(native):
            x, y = reader.select_point(cell)
            self.assertTrue(cell["top"] * 1560 < y * 1560 < cell["bottom"] * 1560)
            self.assertAlmostEqual(x * 720, reader.SELECT_X * 720)

    def test_under_480_precision_never_authorises_equipping(self):
        original = screen("sw_title", "sw_name_ambition", "sw_owned_1", "sw_list_none", "sw_tag_unequip")
        native = self.resized(original, 360, 780)
        seen = reader.view(native, NAMES)
        self.assertFalse(seen["open"])
        self.assertIsNone(seen["selected"])
        self.assertIsNone(seen["owned"])
        self.assertIsNone(seen["tag"])
        self.assertIsNone(reader.equipped_badge(native))
        self.assertIsNone(reader.tab(native))



class ActualNativeCaptures(unittest.TestCase):
    def test_actual_gold_row_preserves_consecutive_indices(self):
        original = screen("sw_list_gold_ambition_480")
        for width, height in ((480, 1040), (720, 1560)):
            with self.subTest(width=width):
                shot = NativeReaders.resized(original, width, height)
                cells = reader.rows(shot)
                self.assertEqual(len(cells), 4)
                self.assertEqual([cell["selected"] for cell in cells], [False, False, True, False])
                # 707/1040: the gold cell's whole height (its border's 2-row
                # notch bridged); it read 712 while the notch cut it.
                self.assertTrue(.675 < cells[1]["top"] < .69, "gold Ambition remains before Wild")
                x, y = reader.select_point(cells[1])
                self.assertTrue(.69 < y < .71)
                # Removing the entire unrecognised interior card must
                # refuse the list, never silently renumber Wild to 1.
                sw, sh, rgb = original
                masked = bytearray(rgb)
                for py in range(707, 768):
                    start = (py * sw + 8) * 3
                    masked[start:start + 68 * 3] = bytes(68 * 3)
                missing = NativeReaders.resized((sw, sh, bytes(masked)), width, height)
                self.assertEqual(reader.rows(missing), [])

    def test_notched_gold_border_keeps_the_list_readable(self):
        # Two real failures (11-23 15:19, 11-24 01:18): the equipped gold
        # cell's right border has a 2-row dark notch; the cell split in
        # two short runs and the whole list read as unreadable.
        for name, count in (("sw_list_notched_gold_480", 4), ("sw_list_notched_gold_b_480", 5)):
            for width, height in ((480, 1040), (720, 1560)):
                with self.subTest(fixture=name, width=width):
                    cells = reader.rows(NativeReaders.resized(screen(name), width, height))
                    self.assertEqual(len(cells), count)
                    gaps = [b["top"] - a["top"] for a, b in zip(cells, cells[1:])]
                    self.assertTrue(all(.06 < gap < .066 for gap in gaps), gaps)
                    for cell in cells:
                        self.assertTrue(.05 < cell["bottom"] - cell["top"] < .06)

    def test_a_gap_between_cells_is_never_bridged(self):
        self.assertLess(reader.HOLE, 8, "cells are about 9 rows apart")

    def test_actual_owned_unequipped_relax_has_equip_and_a_red_badge(self):
        shot = screen("sw_name_relax_720", "sw_owned_relax_720", "sw_tag_equip",
                      "sw_badge_owned_unequipped_red_720")
        self.assertEqual(reader.name(shot, NAMES), "Relax")
        self.assertIsNone(reader.name(shot, ["Relief", "Conceit", "Skill"]))
        self.assertEqual(reader.owned(shot), 1)
        self.assertEqual(reader.tag(shot)[0], "Equip")
        self.assertIs(reader.equipped_badge(shot), True)
        self.assertFalse(reader.BADGE_TELLS, "red badge also occurs before equipping")
        self.assertIsNone(reader.view(shot, NAMES)["badge"])
        self.assertTrue(reader.TAG_LEARNED)

    def test_owned_relax_row_survives_selection_of_other_weapons(self):
        cases = (("sw_list_relax_unselected_720", False),
                 ("sw_list_relax_conceit_720", False),
                 ("sw_list_relax_skill_720", False),
                 ("sw_list_relax_selected_720", True))
        for name, selected in cases:
            with self.subTest(fixture=name):
                shot = screen(name)
                rows = reader.rows(shot)
                self.assertEqual(len(rows), 4, "owned row stays; clipped first cell is excluded")
                relax = rows[0]
                self.assertEqual(relax["selected"], selected)
                self.assertTrue(.61 < relax["top"] < .625)
                self.assertTrue(.66 < relax["bottom"] < .68)
                x, y = reader.select_point(relax)
                self.assertLess(x, .15)
                self.assertTrue(960 < y * 1560 < 1010, "selection stays above Equip")
                text, box = reader.tag(shot)
                self.assertEqual(text, "Equip" if selected else None)
                if selected:
                    self.assertLess(y, box[1], "selection point never touches Equip")

    def test_clipped_top_cell_cannot_offset_whole_cell_selection(self):
        for fixture in ("sw_list_return_two_720", "sw_list_restored_720"):
            with self.subTest(fixture=fixture):
                rows = reader.rows(screen(fixture))
                self.assertEqual(len(rows), 4)
                self.assertGreater(rows[0]["top"], .61, "clipped Wisdom is not whole cell zero")
                x, y = reader.select_point(rows[2])
                self.assertTrue(.74 < y < .78, "whole cell2 is the real Ambition gold cell")
                self.assertLess(x, .15)

    def test_real_native_names_and_exact_identity_negatives(self):
        for fixture, expected in [("sw_name_ambition_720", "Ambition"), ("sw_name_vow_480", "Vow"),
                                  ("sw_name_wild_720", "Wild"),
                                  ("sw_name_temptation_720", "Temptation")]:
            with self.subTest(fixture=fixture):
                self.assertEqual(reader.name(screen(fixture), NAMES), expected)
                if expected != "Ambition":
                    self.assertIsNone(reader.name(screen(fixture), ["Ambition"]))
        self.assertIsNone(reader.name(screen("sw_name_ambition_720"), ["Wild", "Grand"]))
        self.assertIsNone(reader.name(screen("sw_name_wild_720"), ["Will"]),
                          "an exact captured Wild must not be fuzzily renamed Will")

    def test_native_unequip_ignores_the_adjacent_parchment(self):
        shot = screen("sw_tag_unequip_720")
        text, box = reader.tag(shot)
        self.assertEqual(text, "Unequip")
        self.assertLessEqual(box[2], reader.LIST_X[1])
        self.assertTrue(reader.TAG_LEARNED, "the separate actual Relax capture supplies Equip proof")
        self.assertFalse(reader.BADGE_TELLS)

    def test_whole_cell_indices_survive_the_equipped_E_badge(self):
        for fixture, selected in [("sw_list_ambition_selected_720", 0),
                                  ("sw_list_wild_selected_720", 1),
                                  ("sw_list_temptation_selected_720", 3)]:
            with self.subTest(fixture=fixture):
                rows = reader.rows(screen(fixture))
                self.assertEqual(len(rows), 5, "the unselected equipped first cell must not disappear")
                self.assertEqual([i for i, row in enumerate(rows) if row["selected"]], [selected])
                x, y = reader.select_point(rows[0])
                self.assertLess(x, .15)
                self.assertTrue(928 < y * 1560 < 980, "upper part of actual Ambition, above Unequip")
                if selected != 0:
                    self.assertEqual(reader.tag(screen(fixture)), (None, None), "owned-zero selection has no Equip tag")


def tagged(text, top=0.835, scale=2):
    """A synthetic orange tag in the list with text drawn in the card font
    (white), on an empty screen: until the tag is captured."""
    width, height = 480, 1040
    pixels = bytearray(bytes((20, 16, 14)) * (width * height))
    left, right, y0 = int(0.03 * width), int(0.15 * width), int(top * height)
    marks = reader.font.render(text, scale, reader.CARD_FONT)
    rows = len(marks) + 6
    for y in range(y0, y0 + rows):
        for x in range(left, right):
            pixels[(y * width + x) * 3:(y * width + x) * 3 + 3] = bytes((230, 140, 30))
    for dy, row in enumerate(marks):
        for dx, v in enumerate(row):
            if v and left + 3 + dx < right:
                i = ((y0 + 3 + dy) * width + left + 3 + dx) * 3
                pixels[i:i + 3] = b"\xff\xff\xff"
    return (width, height, bytes(pixels))


class Tag(unittest.TestCase):
    def test_actual_480_unequip_phase_stays_distinct_from_equip(self):
        original = screen("sw_tag_unequip_480")
        for width, height in ((480, 1040), (720, 1560)):
            shot = NativeReaders.resized(original, width, height)
            text, box = reader.tag(shot)
            self.assertEqual(text, "Unequip")
            self.assertTrue(.71 < box[1] < .73)
        self.assertEqual(reader.tag(screen("sw_tag_equip"))[0], "Equip")
        # An ambiguous template set cannot turn Unequip into an Equip tap.
        prior = reader.TAG_480_TEMPLATES
        try:
            reader.TAG_480_TEMPLATES = {**prior, "Equip": prior["Unequip"]}
            self.assertIsNone(reader.tag(original)[0])
        finally:
            reader.TAG_480_TEMPLATES = prior

    def test_synthetic_tags_read_nothing(self):
        # Text drawn in another font matches no template cut from the game:
        # found as a tag, read as nothing.
        for text in ("Equip", "Unequip", "Grand"):
            found, box = reader.tag(tagged(text))
            self.assertIsNone(found)
            self.assertTrue(box[0] <= 0.09 <= box[2] and box[1] <= 0.845 <= box[3])
        self.assertEqual(reader.tag(screen("sw_list_none")), (None, None))

    def test_equip_tag_capture(self):
        self.assertEqual(reader.tag(screen("sw_tag_equip"))[0], "Equip")

    def test_unequip_tag_capture(self):
        text, box = reader.tag(screen("sw_tag_unequip"))
        self.assertEqual(text, "Unequip")
        self.assertTrue(box[0] < 0.1 < box[2] and box[1] < 0.623 < box[3])

    def test_the_equip_gate_has_both_actual_tag_states(self):
        self.assertTrue(reader.TAG_LEARNED)
        for fixture, expected in (("sw_tag_equip", "Equip"), ("sw_tag_unequip", "Unequip"),
                                  ("sw_tag_unequip_720", "Unequip"), ("sw_tag_unequip_480", "Unequip")):
            self.assertTrue(os.path.exists(os.path.join(FIXTURES, fixture + ".txt")))
            self.assertEqual(reader.tag(screen(fixture))[0], expected)


def rows(count=5, selected=None):
    return [{"top": 0.56 + 0.064 * i, "bottom": 0.615 + 0.064 * i, "selected": i == selected} for i in range(count)]


def view(selected=None, row=None, owned=1, tag=None, count=5, opened=True):
    return {"open": opened, "selected": selected, "owned": owned, "tag": tag,
            "tag_box": [0.03, 0.835, 0.15, 0.86] if tag else None, "tags": [[0.03, 0.835, 0.15, 0.86]] if tag else [],
            "rows": rows(count, row), "badge": None}


class Plan(unittest.TestCase):
    def plan(self, v, target="Ambition", direction=None, memory=None):
        memory = memory or rules.fresh_memory(direction)
        return rules.plan(v, target, rules.observe(memory, v, ORDER), ORDER, True)

    def test_done_and_equip(self):
        self.assertEqual(self.plan(view("Ambition", 2, tag="Unequip")), ("done",))
        # Selected, its cell out of view (the list opens so): read another.
        self.assertEqual(self.plan(view("Ambition", None)), ("select", 2))
        self.assertEqual(self.plan(view("Ambition", 2, tag="Equip")), ("equip",))
        self.assertEqual(self.plan(dict(view("Ambition", 2), badge=True)), ("done",))

    def test_no_equip_until_the_tag_is_calibrated(self):
        v = view("Ambition", 2, tag="Equip")
        step = rules.plan(v, "Ambition", rules.observe(rules.fresh_memory(None), v, ORDER), ORDER)
        self.assertEqual(step[0], "fail")
        self.assertIn("étiquette Equip pas calibrée", french(step[1]))
        self.assertIn("équipement non fait", french(step[1]))
        # Done, select and scroll do not need it.
        v = view("Ambition", 2, tag="Unequip")
        self.assertEqual(rules.plan(v, "Ambition", rules.observe(rules.fresh_memory(None), v, ORDER), ORDER),
                         ("done",))

    def test_failures(self):
        self.assertIn("Owned : 0", french(self.plan(view("Ambition", 2, owned=0, tag="Equip"))[1]))
        self.assertIn("illisible", french(self.plan(view("Ambition", 2, owned=None, tag="Equip"))[1]))
        self.assertIn("étiquette", french(self.plan(view("Ambition", 2))[1]))
        self.assertIn("pas reconnu", french(self.plan(view(opened=False))[1]))
        self.assertIn("partagé", french(self.plan(view("Grand", 0), target="Silence")[1]))
        # A selected name unread: a neighbour cell, then a failure.
        self.assertEqual(self.plan(view(None, 1)), ("select", 2))
        self.assertIn("illisible", french(self.plan(view(None, 1), memory=dict(rules.fresh_memory(None),
                                                                                unread=rules.UNREAD_MOST))[1]))
        self.assertIn("liste", french(self.plan(view("Grand", None, count=0))[1]))

    def test_select_and_scroll(self):
        # The selection out of view: the middle cell, to read one.
        self.assertEqual(self.plan(view(None, None)), ("select", 2))
        # The direction unknown: the next cell, to learn it.
        self.assertEqual(self.plan(view("Grand", 0)), ("select", 1))
        self.assertEqual(self.plan(view("Grand", 4)), ("select", 3))
        # Known: counted from the selected cell (Ambition is 13 before Grand).
        self.assertEqual(self.plan(view("Grand", 0), direction=-1), ("scroll", "down"))
        self.assertEqual(self.plan(view("Grand", 0), direction=1), ("scroll", "up"))
        self.assertEqual(self.plan(view("Wild", 1), direction=-1), ("select", 0))
        self.assertEqual(self.plan(view("Solitude", 3), direction=1), ("select", 2))

    def test_learning_the_direction(self):
        memory = rules.observe(rules.fresh_memory(), view("Grand", 0), ORDER)
        memory = rules.observe(memory, view("Honor", 1), ORDER)
        self.assertEqual(memory["direction"], -1)
        memory = rules.observe(rules.fresh_memory(), view("Wild", 0), ORDER)
        self.assertEqual(rules.observe(memory, view("Ambition", 1), ORDER)["direction"], 1)
        # A scroll in between: rows not comparable.
        memory = rules.scrolled(rules.observe(rules.fresh_memory(), view("Grand", 0), ORDER))
        self.assertIsNone(rules.observe(memory, view("Honor", 1), ORDER)["direction"])
        # Not one place per row: the list is not the game's order.
        memory = rules.observe(rules.fresh_memory(), view("Grand", 0), ORDER)
        memory = rules.observe(memory, view("Wild", 1), ORDER)
        self.assertEqual(memory["direction"], "unknown")
        self.assertIn("ordre", french(rules.plan(view("Wild", 1), "Ambition", memory, ORDER)[1]))

    def test_progress(self):
        self.assertFalse(rules.progressed(view("Grand", 0), view("Grand", 0)))
        self.assertTrue(rules.progressed(view("Grand", 0), view("Honor", 1)))
        self.assertTrue(rules.progressed(view("Ambition", 1, tag="Equip"), view("Ambition", 1, tag="Unequip")))

    def test_cache(self):
        self.assertFalse(rules.fresh_cache(None, 10, None, None))
        self.assertTrue(rules.fresh_cache({"id": 1, "at": 5}, 10, 4, None))
        self.assertFalse(rules.fresh_cache({"id": 1, "at": 5}, 10, 6, None))
        self.assertFalse(rules.fresh_cache({"id": 1, "at": 5}, 10, None, 7))


class Game:
    """The scripted game: the Soul Weapon list in the game's order (down:
    ids going down, as direction -1), five whole cells shown, a tag under
    the selected cell of an owned weapon (Unequip on the equipped one)."""

    CELL, FIRST = 0.0644, 0.5615

    def __init__(self, **state):
        self.now = 0.0
        self.state = {"screen": "battle", "panel": None, "tab": "weapon", "offset": 0, "selected": None,
                      "equipped": AMBITION, "owned": {AMBITION, GRAND - 1, 20}, "descending": True,
                      "first_id": GRAND, "focused": True, "busy": None, "tag_unread": False,
                      "equip_fails": False, "name_unread": False, "detail_instead": False}
        self.state.update(state)
        if self.state["selected"] is None:
            self.state["selected"] = self.state["equipped"]
        self.moves, self.alerts, self.leases, self.captures = [], [], [], 0

    def id_at(self, index):
        s = self.state
        return s["first_id"] - index if s["descending"] else s["first_id"] + index

    def index_of(self, weapon):
        s = self.state
        return s["first_id"] - weapon if s["descending"] else weapon - s["first_id"]

    def cells(self):
        s = self.state
        out = []
        for row in range(5):
            weapon = self.id_at(s["offset"] + row)
            if 1 <= weapon <= 89:
                top = self.FIRST + self.CELL * row
                out.append({"top": top, "bottom": top + 0.054, "selected": weapon == s["selected"], "id": weapon})
        return out

    def snapshot(self):
        self.captures += 1
        return (480, 1040, dict(self.state, now=self.now, cells=self.cells()))

    def apply(self, screen, move, point):
        s = self.state
        if move == "menu_equipment":
            s["screen"], s["panel"] = "equipment", "equipment_weapon"
        elif screen == "equipment_accessories" and move == "weapon":
            s["tab"] = "weapon"
        elif move == "soul_weapon" and screen == "equipment_weapon":
            s["screen"] = "detail" if s["detail_instead"] else "soul"
        elif screen == "weapon_detail" and move == "close":
            s["screen"] = "equipment"
        elif screen == "soul_weapon" and move == "select":
            cell = next(c for c in self.cells() if c["top"] <= point[1] <= c["bottom"])
            s["selected"] = cell["id"]
        elif move == "scroll":
            s["offset"] = max(0, min(84, s["offset"] + (4 if point[1] > 0.7 else -4)))
        elif move == "equip":
            if not s["equip_fails"]:
                s["equipped"] = s["selected"]
        elif screen == "soul_weapon" and move == "close":
            s["screen"] = "equipment"
        elif move in ("close", "close_tab"):
            s["screen"], s["panel"] = "battle", None

    def ports(self):
        game = self

        class Busy(RuntimeError):
            pass

        @contextlib.asynccontextmanager
        async def leased(holder, reason, seconds, user=False):
            if game.state["busy"]:
                raise Busy(game.state["busy"])
            game.leases.append((holder, reason))
            yield

        def guarded(screen, move, point, kind="tap", verified=False, seen=None):
            refusal = nav.guard(screen, move, point[0], point[1], kind, verified, seen)
            if refusal:
                raise RuntimeError(refusal)

        async def capture(max_age=0):
            return game.snapshot()

        async def analyse(fn, *args):
            return fn(*args)

        async def tap(shot, screen, move, point, verified=False, seen=None):
            guarded(screen, move, point, verified=verified, seen=seen)
            game.moves.append((screen, move))
            game.apply(screen, move, point)

        async def swipe(shot, screen, move, start, end, milliseconds, verified=False, seen=None):
            guarded(screen, move, start, "swipe", verified, seen)
            game.moves.append((screen, move))
            game.apply(screen, move, start)

        async def focused():
            return game.state["focused"]

        async def sleep(seconds):
            game.now += seconds

        async def notify(text):
            game.alerts.append(text)

        tasks = []

        def spawn(coroutine):
            tasks.append(coroutine)
            return coroutine

        store = SimpleNamespace(saved={}, sections={}, save=lambda *, required=False: None)
        store.register = lambda name, snapshot: store.sections.__setitem__(name, snapshot)
        return SimpleNamespace(capture=capture, analyse=analyse, tap=tap, taps=None, swipe=swipe, focused=focused,
                               action_allowed=nav.action_allowed, move_contains=nav.move_contains,
                               notify=notify, clock=SimpleNamespace(sleep=sleep, wall=lambda: 1e9 + game.now,
                                                                     monotonic=lambda: game.now),
                               leased=leased, Busy=Busy, store=store, last_input=lambda: None, spawn=spawn,
                               tasks=tasks, respond=lambda value, status=200: (status, value), log=LOG,
                               exception=EXCEPTION, **TEXTS)


def fake_reader(game):
    def tag_of(s):
        cell = next((c for c in s["cells"] if c["id"] == s["selected"]), None)
        if s["screen"] != "soul" or cell is None or s["selected"] not in s["owned"] | {s["equipped"]}:
            return None, None
        box = [0.03, cell["top"] + 0.03, 0.15, cell["top"] + 0.05]
        return (None if s["tag_unread"] else "Unequip" if s["selected"] == s["equipped"] else "Equip"), box

    def view(shot, names):
        s = shot[2]
        if s["screen"] != "soul":
            return {"open": False, "selected": None, "owned": None, "tag": None, "tag_box": None, "tags": [],
                    "rows": [], "badge": None}
        text, box = tag_of(s)
        entry = next(e for e in TABLE["weapons"] if e["id"] == s["selected"])
        return {"open": True, "selected": None if s["name_unread"] or s["selected"] in s.get("unread_ids", ())
                else entry["name"],
                "owned": 1 if s["selected"] in s["owned"] | {s["equipped"]} else 0, "tag": text, "tag_box": box,
                "tags": [box] if box else [],
                "rows": [{k: c[k] for k in ("top", "bottom", "selected")} for c in s["cells"]], "badge": None}

    return SimpleNamespace(
        names_of=reader.names_of, select_point=reader.select_point, view=view, CARD_FONT=reader.CARD_FONT,
        name=lambda shot, names: view(shot, names)["selected"],
        TAG_LEARNED=game.state.get("tag_learned", True),
        title=lambda shot: shot[2]["screen"] == "soul",
        weapon_detail=lambda shot: shot[2]["screen"] == "detail",
        tab=lambda shot: shot[2]["tab"] if shot[2]["screen"] == "equipment" else None)


def fake_screens():
    def plain(shot):
        return shot[2]["screen"] == "battle"

    def open_tab(shot):
        s = shot[2]
        return (0.41, "equipment_weapon") if s["screen"] == "equipment" else None

    return SimpleNamespace(quest_panel=lambda shot: False, plain_battle=plain, open_tab=open_tab,
                           TAB_TAP_Y=screens.TAB_TAP_Y, PARKED_SHADE=screens.PARKED_SHADE,
                           classify=lambda shot: shot[2]["screen"],
                           look=lambda shot: {"screen": "battle" if shot[2]["screen"] in ("battle", "equipment") else shot[2]["screen"],
                                              "plain": plain(shot), "overlays": [] if plain(shot) else ["panel"]})


def equipment_only_table():
    """Isolate list/navigation tests from engraving-bearing equipment.

    Production catalogue entries retain their grids. Tests using those real
    entries must supply engraving or assert the executor refuses Equip.
    """
    table = copy.deepcopy(TABLE)
    for entry in table["weapons"]:
        entry["grid"] = None
    return table


def build(game, loadout=None, engraving=None, stage_reader=None, weapon_table=None):
    ports = game.ports()
    loadouts = loadout or {"mpw18": {"stage": 920, "preset": None, "soul_weapon": {"id": AMBITION, "variant": "Atk"}},
                           "mpw4": {"stage": 915, "preset": None, "soul_weapon": {"id": GRAND - 1, "variant": "Atk"}}}
    table = weapon_table if weapon_table is not None else TABLE if engraving else equipment_only_table()
    soul = {"feature": feature.soul_weapon, "reader": fake_reader(game), "rules": rules, "table": table,
            "loadout": lambda mode: loadouts[mode], "engraving": engraving,
            # Equipment-only tests deliberately omit engraving; production
            # injects the complete recipe capability from the loadout feature.
            "applicability": lambda chosen: {"supported": True, "engraving_required": bool(engraving)}}
    if stage_reader is not None and not hasattr(stage_reader, "view"):
        stage_reader.view = lambda shot, names: {"popup": False}
    part = stage_change.stage_change(ports, fake_screens(), stage_reader or SimpleNamespace(regions=lambda table: []),
                                     SimpleNamespace(settings_open=lambda shot: False), stage_rules, STAGES, soul)
    return ports, part["api"]


def outcome(answer):
    """(result, text) of a run (its timings left out)."""
    return answer["result"], french(answer["text_t"])


def equip(game, mode="mpw18", api=None):
    ports, built = build(game) if api is None else (None, api)
    return asyncio.run(built["soul_weapon"](mode)), built


class RunningSoulSwitch(unittest.IsolatedAsyncioTestCase):
    async def test_off_during_selection_stops_before_equip_even_if_reenabled(self):
        game = Game(screen="soul", selected=GRAND)
        ports = game.ports()
        selected = asyncio.Event()
        release = asyncio.Event()
        original = ports.tap

        async def tap(*args, **kwargs):
            await original(*args, **kwargs)
            if args[2] == "select":
                selected.set()
                await release.wait()

        helpers = SimpleNamespace(look=ports.capture, tap=tap, front=ports.focused,
                                  to_battle=ports.capture, Stop=stage_change.Stop)
        soul = feature.soul_weapon(ports, fake_screens(), fake_reader(game), rules, equipment_only_table(), helpers)
        running = asyncio.create_task(soul["ensure"](GRAND - 1, park=True))
        await asyncio.wait_for(selected.wait(), 1)
        soul["set_switch"]("off")
        soul["set_switch"]("real")
        with self.assertRaises(asyncio.CancelledError):
            await running
        self.assertEqual(game.moves, [("soul_weapon", "select")])
        self.assertEqual(game.state["equipped"], AMBITION)
        self.assertIsNone(soul["state"]()["cached"])
        # Re-enabling authorizes a new transaction, never the cancelled one.
        release.set()
        self.assertEqual(await soul["ensure"](GRAND - 1, park=True), "done")
        self.assertEqual(game.moves.count(("soul_weapon", "equip")), 1)

    async def test_off_while_preparing_scroll_sends_no_swipe(self):
        game = Game(screen="soul", selected=GRAND)
        ports = game.ports()
        ports.store.saved["soul_weapon"] = {"direction": -1}
        preparing = asyncio.Event()

        async def front():
            preparing.set()
            await asyncio.Event().wait()

        helpers = SimpleNamespace(look=ports.capture, tap=ports.tap, front=front,
                                  to_battle=ports.capture, Stop=stage_change.Stop)
        soul = feature.soul_weapon(ports, fake_screens(), fake_reader(game), rules, TABLE, helpers)
        running = asyncio.create_task(soul["ensure"](AMBITION, park=True))
        # Its equipped target is outside the visible selected list rows.
        await asyncio.wait_for(preparing.wait(), 1)
        soul["set_switch"]("off")
        with self.assertRaises(asyncio.CancelledError):
            await running
        self.assertEqual(game.moves, [])
        captures = game.captures
        with self.assertRaises(stage_change.Stop):
            await soul["ensure"](AMBITION, park=True)
        self.assertEqual(game.captures, captures, "disabled operations do not even capture")


class FailureScreen(unittest.TestCase):
    def test_a_failed_list_keeps_its_screen_once_an_hour(self):
        import tempfile
        with tempfile.TemporaryDirectory() as directory:
            # A list with no readable cell: the plan fails on it.
            class Blind(Game):
                def cells(self):
                    return []

            game = Blind(screen="soul", selected=GRAND)
            game.state["selected"] = GRAND
            ports, api = build(game)
            ports.data_path = lambda name: os.path.join(directory, name)
            first = asyncio.run(api["soul_weapon"]("mpw4"))
            self.assertEqual(first["result"], "failed")
            # The fake's capture is not RGB bytes: nothing written, no error.
            self.assertFalse(os.path.exists(os.path.join(directory, "failures", "soul_weapon_list.png")))

    def test_write_png_keeps_a_real_capture_private(self):
        import tempfile
        with tempfile.TemporaryDirectory() as directory:
            path = os.path.join(directory, "failures", "x.png")
            self.assertTrue(feature.write_png(path, (2, 1, bytes([255, 0, 0, 0, 255, 0]))))
            with open(path, "rb") as f:
                self.assertEqual(f.read(8), b"\x89PNG\r\n\x1a\n")
            self.assertEqual(os.stat(path).st_mode & 0o777, 0o600)
            self.assertFalse(feature.write_png(path, (2, 1, {"not": "pixels"})))


class Sequence(unittest.TestCase):
    def test_slow_readback_confirms_select_and_equip_without_repeating_gestures(self):
        class SlowGame(Game):
            def ports(self):
                ports = super().ports()
                capture, analyse, tap = ports.capture, ports.analyse, ports.tap
                stale = None

                async def delayed_tap(shot, screen, move, point, **kwargs):
                    nonlocal stale
                    if screen == "soul_weapon" and move in ("select", "equip"):
                        stale = self.snapshot()
                    await tap(shot, screen, move, point, **kwargs)

                async def delayed_capture(*args, **kwargs):
                    nonlocal stale
                    if stale is not None:
                        shot, stale = stale, None
                        return shot
                    return await capture(*args, **kwargs)

                async def slow_analyse(fn, *args):
                    result = await analyse(fn, *args)
                    if fn.__name__ == "view_of":
                        self.now += 2.0
                    return result

                ports.tap, ports.capture, ports.analyse = delayed_tap, delayed_capture, slow_analyse
                return ports

        game = SlowGame(screen="soul", selected=GRAND)
        _, api = build(game)
        answer = asyncio.run(api["soul_weapon"]("mpw4"))
        self.assertEqual(answer["result"], "done", answer)
        self.assertEqual(game.state["equipped"], GRAND - 1)
        self.assertEqual(game.moves.count(("soul_weapon", "select")), 1)
        self.assertEqual(game.moves.count(("soul_weapon", "equip")), 1)
        self.assertLess(game.now, 30)

    def test_real_gridded_weapon_without_setup_cannot_be_equipped(self):
        game = Game(selected=GRAND - 1)
        self.assertTrue(next(entry for entry in TABLE["weapons"] if entry["id"] == GRAND - 1)["grid"])
        _, api = build(game, weapon_table=TABLE)
        answer = asyncio.run(api["soul_weapon"]("mpw4"))
        self.assertEqual(answer["result"], "failed")
        self.assertIn("capacité de configuration Soul Weapon indisponible", french(answer["text_t"]))
        self.assertNotIn(("soul_weapon", "equip"), game.moves)
        self.assertEqual(game.state["equipped"], AMBITION)
        self.assertIsNone(api["soul_weapon_state"]()["cached"])

    def test_already_equipped_and_cached(self):
        game = Game(selected=GRAND)
        answer, api = equip(game)
        self.assertEqual(outcome(answer), ("done", ""))
        self.assertNotIn(("soul_weapon", "equip"), game.moves)
        self.assertEqual(game.moves[:2], [("battle", "menu_equipment"), ("equipment_weapon", "soul_weapon")])
        # Parked: the screen stays open, nothing closed.
        self.assertNotIn(("soul_weapon", "close"), game.moves)
        self.assertEqual(game.state["screen"], "soul")
        # The next time: one look (still parked), nothing tapped.
        before, captures = len(game.moves), game.captures
        self.assertEqual(outcome(asyncio.run(api["soul_weapon"]("mpw18"))), ("done", ""))
        self.assertEqual((len(game.moves), game.captures), (before, captures + 1))
        # After a relaunch (the game back on the battle) it reads again.
        game.state["screen"] = "battle"
        self.assertIsNone(api["relaunched"]("mpw18"))
        self.assertEqual(len(game.moves), before, "relaunch invalidates proof without detached navigation")
        asyncio.run(api["soul_weapon"]("mpw18"))
        self.assertGreater(len(game.moves), before)
        self.assertEqual(game.alerts, [])

    def test_equips_another_weapon_fast(self):
        game = Game(selected=AMBITION)
        ports, api = build(game)
        answer = asyncio.run(api["soul_weapon"]("mpw4"))
        self.assertEqual(outcome(answer), ("done", ""))
        self.assertEqual(game.state["equipped"], GRAND - 1)
        self.assertEqual(game.moves.count(("soul_weapon", "equip")), 1)
        self.assertLessEqual(game.now, 20)
        # The direction learnt is kept (state.json).
        self.assertEqual(ports.store.sections["soul_weapon"]()["direction"], -1)

    def test_scrolls_to_a_far_weapon(self):
        game = Game(selected=GRAND, equipped=GRAND, owned={GRAND, 30})
        loadouts = {"mpw18": {"stage": 920, "preset": None, "soul_weapon": {"id": 30, "variant": "Atk"}}}
        _, api = build(game, loadouts)
        answer = asyncio.run(api["soul_weapon"]("mpw18"))
        self.assertEqual(answer["result"], "done", answer)
        self.assertEqual(game.state["equipped"], 30)
        self.assertIn(("soul_weapon", "scroll"), game.moves)
        moves = [m for m in game.moves if m[0] == "soul_weapon" and m[1] in ("select", "scroll", "equip")]
        self.assertLessEqual(len(moves), rules.MOST_MOVES)

    def test_scroll_filters_live_top_point_outside_lane_for_both_endpoints(self):
        class OffsetGame(Game):
            FIRST = .5898076923076923 - reader.SELECT_DEPTH * .054

            def ports(self):
                ports = super().ports()
                original = ports.swipe

                async def swipe(shot, screen, move, start, end, milliseconds, **kwargs):
                    if screen == 'soul_weapon' and move == 'scroll':
                        for point in (start, end):
                            self_test.assertTrue(nav.move_contains(screen, move, point))
                            self_test.assertNotAlmostEqual(point[1], .5898076923076923)
                            self_test.assertFalse(any(box[0] <= point[0] <= box[2]
                                and box[1] <= point[1] <= box[3] for box in kwargs['seen']['tags']))
                        endpoints.append((start, end))
                    await original(shot, screen, move, start, end, milliseconds, **kwargs)

                ports.swipe = swipe
                return ports

        self_test, endpoints = self, []
        game = OffsetGame(selected=GRAND, equipped=GRAND, owned={GRAND, 30})
        loadouts = {'mpw18': {'stage': 920, 'preset': None, 'soul_weapon': {'id': 30, 'variant': 'Atk'}}}
        _, api = build(game, loadouts)
        self.assertEqual(asyncio.run(api['soul_weapon']('mpw18'))['result'], 'done')
        self.assertTrue(endpoints)

    def test_ascending_list(self):
        game = Game(selected=GRAND, equipped=GRAND, owned={GRAND, GRAND + 2}, descending=False, first_id=GRAND - 2)
        loadouts = {"mpw18": {"stage": 920, "preset": None, "soul_weapon": {"id": GRAND + 2, "variant": "Atk"}}}
        _, api = build(game, loadouts)
        self.assertEqual(asyncio.run(api["soul_weapon"]("mpw18"))["result"], "done")
        self.assertEqual(game.state["equipped"], GRAND + 2)

    def test_a_loadout_change_of_the_active_mode(self):
        # The mode feature's trigger: the new loadout given, applied alone.
        game = Game(selected=GRAND, owned={AMBITION, 36})
        ports, api = build(game)
        new = {"stage": 920, "preset": None, "soul_weapon": {"id": 36, "variant": "Gold-balanced"}}
        self.assertEqual(outcome(asyncio.run(api["ensure_soul_weapon"]("mpw18", new))), ("done", ""))
        self.assertEqual(game.state["equipped"], 36)
        self.assertLessEqual(game.now, 60)
        self.assertEqual(game.leases[-1], ("stage_change", "farm mpw18"))

    def test_a_weapon_card_instead_is_closed_and_alerted(self):
        game = Game(detail_instead=True)
        answer, _ = equip(game, "mpw4")
        self.assertEqual(answer["result"], "failed")
        self.assertIn("fiche d’une arme", french(answer["text_t"]))
        self.assertIn(("weapon_detail", "close"), game.moves)
        self.assertNotIn(("weapon_detail", "equip"), game.moves)

    def test_accessories_tab_first(self):
        game = Game(tab="accessories", selected=AMBITION)
        answer, _ = equip(game)
        self.assertEqual(answer["result"], "done", answer)
        self.assertIn(("equipment_accessories", "weapon"), game.moves)
        self.assertNotIn(("equipment_accessories", "black_orb"), game.moves)

    def test_not_owned_fails_without_equip(self):
        game = Game(owned={AMBITION})
        answer, _ = equip(game, "mpw4")
        self.assertEqual(answer["result"], "failed")
        self.assertIn("Soul Weapon", french(answer["text_t"]))
        self.assertIn("Owned : 0", french(answer["text_t"]))
        self.assertNotIn(("soul_weapon", "equip"), game.moves)

    def test_equip_gate_closed_one_error_alert(self):
        game = Game(selected=AMBITION, tag_learned=False)
        answer, _ = equip(game, "mpw4")
        self.assertEqual(answer["result"], "failed")
        self.assertIn("étiquette Equip pas calibrée, équipement non fait", french(answer["text_t"]))
        self.assertNotIn(("soul_weapon", "equip"), game.moves)
        # Selecting and scrolling still ran.
        self.assertIn(("soul_weapon", "select"), game.moves)

    def test_unread_tag_or_name_taps_no_tag(self):
        for state in ({"tag_unread": True}, {"name_unread": True}):
            game = Game(selected=AMBITION, **state)
            answer, _ = equip(game, "mpw4")
            self.assertEqual(answer["result"], "failed", state)
            self.assertNotIn(("soul_weapon", "equip"), game.moves)
            self.assertEqual(game.state["equipped"], AMBITION)

    def test_one_unreadable_name_on_the_way_is_skipped(self):
        # 2026-12-06: Vow's name read « Vgw »; every switch stopped all
        # night on it. Its neighbour is read instead and the target reached.
        game = Game(selected=GRAND, equipped=20, unread_ids={GRAND - 1})
        answer, _ = equip(game, "mpw18")
        self.assertEqual(answer["result"], "done", answer)
        self.assertEqual(game.state["equipped"], AMBITION)

    def test_input_during_select_readback_stops_before_second_observation(self):
        game = Game(screen="soul", selected=GRAND)
        make_ports = game.ports
        interrupted_at = []

        def ports():
            result = make_ports()
            analyse = result.analyse
            mark = {}
            result.last_input = lambda: mark or None

            async def interrupting_analyse(fn, *args):
                seen = await analyse(fn, *args)
                if fn.__name__ == "view_of" and ("soul_weapon", "select") in game.moves:
                    mark.update(wall=1e9 + game.now, mono=game.now)
                    interrupted_at.append(game.captures)
                return seen

            result.analyse = interrupting_analyse
            return result

        game.ports = ports
        ports, api = build(game)
        with self.assertRaises(ports.Busy):
            asyncio.run(api["soul_weapon"]("mpw4"))
        self.assertEqual(interrupted_at, [game.captures])
        self.assertEqual(game.moves, [("soul_weapon", "select")])
        self.assertIsNone(api["soul_weapon_state"]()["cached"])

    def test_select_without_effect_stops_with_bounded_observation(self):
        game = Game(screen="soul", selected=GRAND)
        apply = game.apply
        game.apply = lambda screen, move, point: None if move == "select" else apply(screen, move, point)
        logs = []
        make_ports = game.ports

        def ports():
            result = make_ports()
            result.log = lambda level, message: logs.append((level, message))
            return result

        game.ports = ports
        _, api = build(game)
        answer = asyncio.run(api["soul_weapon"]("mpw4"))
        self.assertEqual(answer["result"], "failed")
        self.assertIn("choix dans la liste sans effet", french(answer["text_t"]))
        self.assertEqual(game.moves, [("soul_weapon", "select")])
        self.assertLessEqual(game.now, 11)
        self.assertTrue(any("select settling failed" in message and "changed_seen=False" in message
                            for _, message in logs), logs)
        self.assertIsNone(api["soul_weapon_state"]()["cached"])

    def test_equip_without_effect_stops(self):
        game = Game(selected=AMBITION, equip_fails=True)
        answer, _ = equip(game, "mpw4")
        self.assertEqual(answer["result"], "failed")
        self.assertIn("Equip sans effet", french(answer["text_t"]))
        self.assertEqual(game.moves.count(("soul_weapon", "equip")), 1)

    def test_no_weapon_chosen(self):
        # Nothing equipped: only the way to the parking.
        game = Game(selected=GRAND)
        loadouts = {"mpw18": {"stage": 920, "preset": None, "soul_weapon": None}}
        _, api = build(game, loadouts)
        self.assertEqual(outcome(asyncio.run(api["soul_weapon"]("mpw18"))), ("done", ""))
        self.assertEqual(game.moves, [("battle", "menu_equipment"), ("equipment_weapon", "soul_weapon")])

    def test_emergency_off(self):
        game = Game(selected=GRAND)
        ports = game.ports()
        soul = {"feature": feature.soul_weapon, "reader": fake_reader(game), "rules": rules, "table": TABLE,
                "loadout": lambda mode: {"soul_weapon": {"id": AMBITION, "variant": "Atk"}}}
        part = stage_change.stage_change(ports, fake_screens(), SimpleNamespace(regions=lambda table: []),
                                         SimpleNamespace(settings_open=lambda shot: False), stage_rules, STAGES, soul)
        post = next(h for m, p, h in part["routes"] if m == "POST")

        class Request:
            def __init__(self, body):
                self.body = body

            async def json(self):
                return self.body

        self.assertEqual(asyncio.run(post(Request({"soul_weapon": "maybe"})))[0], 400)
        status, body = asyncio.run(post(Request({"soul_weapon": "off"})))
        self.assertEqual((status, body["soul_weapon"]["switch"]), (200, "off"))
        self.assertEqual(ports.store.sections["soul_weapon"]()["switch"], "off")
        asyncio.run(part["api"]["soul_weapon"]("mpw18"))
        self.assertEqual(game.moves, [])

    def test_after_a_relaunch_no_detached_repair_or_notification(self):
        game = Game(owned={AMBITION})
        ports, api = build(game)
        self.assertIsNone(api["relaunched"]("mpw4"))
        self.assertEqual(game.moves, [])
        self.assertEqual(game.alerts, [])
        self.assertIsNone(api["relaunched"]("mine"))



# The moves that reach the parking: the soul weapon step's own way there.
PARKING_MOVES = {("battle", "menu_equipment"), ("equipment_accessories", "weapon"),
                 ("equipment_weapon", "soul_weapon")}


class Parking(unittest.TestCase):
    """The farming modes' idle place, the Soul Weapon screen: reached by
    the soul weapon step's moves, never a tap inside its panel."""

    def test_the_mode_switch_ends_parked_within_its_budget(self):
        game = Game(selected=AMBITION)
        ports, api = build(game)
        answer = asyncio.run(api["soul_weapon"]("mpw4"))
        self.assertEqual(outcome(answer), ("done", ""))
        self.assertIn("park", answer["timings"])
        self.assertEqual(game.state["screen"], "soul")
        self.assertLessEqual(game.now, 60)

    def test_park_from_the_battle_then_already_parked(self):
        game = Game(tab="accessories")
        _, api = build(game)
        self.assertEqual(outcome(asyncio.run(api["park"]("mpw18"))), ("done", ""))
        self.assertEqual(game.state["screen"], "soul")
        self.assertLessEqual(set(game.moves), PARKING_MOVES)
        moves = list(game.moves)
        self.assertEqual(outcome(asyncio.run(api["park"]("mpw18"))), ("done", ""))
        self.assertEqual(game.moves, moves, "already parked: nothing tapped")
        self.assertEqual(game.leases[-1], ("stage_change", "farm mpw18"))

    def test_never_in_free_play_or_the_mine(self):
        for mode in ("free", "mine"):
            game = Game()
            _, api = build(game)
            asyncio.run(api["park"](mode))
            self.assertEqual((game.moves, game.state["screen"]), ([], "battle"), mode)

    def test_never_with_the_soul_weapon_switch_off(self):
        game = Game()
        ports = game.ports()
        ports.store.saved["soul_weapon"] = {"switch": "off"}
        part = stage_change.stage_change(ports, fake_screens(), SimpleNamespace(regions=lambda table: []),
                                         SimpleNamespace(), stage_rules, STAGES,
                                         {"feature": feature.soul_weapon, "reader": fake_reader(game),
                                          "rules": rules, "table": TABLE, "loadout": lambda mode: None})
        self.assertEqual(part["api"]["soul_weapon_switch"](), "off")
        asyncio.run(part["api"]["park"]("mpw18"))
        self.assertEqual(game.moves, [])

    def test_held_while_the_user_plays(self):
        game = Game(busy="the user plays")
        _, api = build(game)
        with self.assertRaises(RuntimeError):
            asyncio.run(api["park"]("mpw18"))
        self.assertEqual(game.moves, [])

    def test_leaving_it_for_free_play_or_a_repair(self):
        game = Game(screen="soul", panel="equipment_weapon")
        _, api = build(game)
        self.assertTrue(api["parked"](game.snapshot()))
        self.assertEqual(outcome(asyncio.run(api["unpark"]("free"))), ("done", ""))
        self.assertEqual(game.moves, [("soul_weapon", "close"), ("equipment_weapon", "close_tab")])
        self.assertEqual(game.state["screen"], "battle")
        # On the battle already: nothing.
        self.assertEqual(outcome(asyncio.run(api["unpark"]("free"))), ("done", ""))
        self.assertEqual(len(game.moves), 2)

    def test_back_to_the_parking_after_a_relaunch(self):
        game = Game(selected=GRAND)
        _, api = build(game)
        asyncio.run(api["soul_weapon"]("mpw18"))
        game.state.update(screen="battle", panel=None)  # the relaunch
        self.assertIsNone(api["relaunched"]("mpw18"))
        self.assertEqual(game.state["screen"], "battle")
        asyncio.run(api["soul_weapon"]("mpw18"))
        self.assertEqual(game.state["screen"], "soul")
        self.assertEqual(game.alerts, [])


# The engraving, as the captures of 2026-10-22 show it (Vision filled as
# Atk, four L placed in slots 2, 5, 6 and 8, all locked): a tap on a
# card's padlock corner toggles it (or nothing, corner_works False); a tap
# on its middle opens its popup, whose padlock toggles it; a piece dragged
# out of the grid comes out unlocked; a card dragged onto the grid shows
# its preview in its card orientation. Actual T/L/I calibration places
# its lower-left bounding anchor .7 rows above release and turns around
# a fixed shape pivot; any preview drag uses that same release anchor.
# Confirm places it only where it fits (valid).
VISION_ID = 36
VISION = next(e for e in TABLE["weapons"] if e["id"] == VISION_ID)
VISION_VARIANTS = engraving_rules.variants(VISION, engraving_rules.any_orientation(TABLE))
VISION_CELLS = {tuple(c) for c in VISION["cells"]}
ATK_PIECES = {1: [(0, 1), (0, 2), (0, 3), (1, 1)], 4: [(0, 4), (1, 2), (1, 3), (1, 4)],
              5: [(2, 2), (2, 3), (2, 4), (3, 2)], 7: [(3, 3), (4, 1), (4, 2), (4, 3)]}
CARDS_22 = [("I", 39, "gold"), ("L", 39, "atk"), ("I", 35, "gold"), ("I", 36, "gold"),
            ("L", 39, "atk"), ("L", 39, "atk"), ("I", 40, "gold"), ("L", 38, "atk")]


def cell_at(point):
    col = (point[0] - es.GRID_LEFT) / es.CELL_W - 0.5
    row = (point[1] - es.GRID_TOP) / es.CELL_H - 0.5
    return row, col


class EngravingGame(Game):
    def __init__(self, pieces=None, **state):
        super().__init__(**state)
        pieces = ATK_PIECES if pieces is None else pieces
        self.state["engraving"] = {
            "pieces": {index: sorted(cells) for index, cells in pieces.items()},
            "cards": [{"index": i, "shape": s, "level": lv, "kind": k, "locked": True, "placed": i in pieces}
                      for i, (s, lv, k) in enumerate(CARDS_22)],
            "popup": None, "preview": None}
        self.state.setdefault("corner_works", True)
        self.state.setdefault("popup_lock_works", True)

    def snapshot(self):
        width, height, state = super().snapshot()
        return width, height, copy.deepcopy(state)

    def occupied(self):
        return {cell for cells in self.state["engraving"]["pieces"].values() for cell in cells}

    def apply(self, screen, move, point, end=None):
        s, eng = self.state, self.state["engraving"]
        if screen == "soul_weapon" and move == "engraving":
            s["screen"] = "engraving"
        elif screen == "soul_weapon_engraving" and move == "close":
            s["screen"] = "soul"
        elif move == "lock":
            index = next(i for i in range(8) if es.lock_point(i) == point)
            if s["corner_works"]:
                eng["cards"][index]["locked"] = not eng["cards"][index]["locked"]
        elif move == "piece":
            eng["popup"] = next(i for i in range(8) if es.drag_point(i) == point)
        elif screen == "soul_weapon_engraving_piece" and move == "padlock":
            if s["popup_lock_works"]:
                card = eng["cards"][eng["popup"]]
                card["locked"] = not card["locked"]
        elif screen == "soul_weapon_engraving_piece" and move == "close":
            eng["popup"] = None
        elif move == "remove_piece":
            row, col = cell_at(point)
            cell = (round(row), round(col))
            index = next(i for i, cells in eng["pieces"].items() if cell in cells)
            del eng["pieces"][index]
            eng["cards"][index].update(placed=False, locked=False)
        elif move == "drag_piece":
            index = next(i for i in range(8) if es.drag_point(i) == point)
            base = setup_rules.normalised([tuple(c) for c in TABLE["shapes"][eng["cards"][index]["shape"]]["cells"]])
            row, col = cell_at(end)
            top = round(row - .7) - max(r for r, _ in base)
            left = round(col)
            # Measured game behaviour: release controls the lower-left
            # bounding anchor; turns preserve a fixed shape-relative pivot.
            pivots = {"I": (2, 0), "L": (1, 0), "T": (1, 0)}
            pr, pc = pivots[eng["cards"][index]["shape"]]
            eng["preview"] = {"card": index, "turns": 0, "pivot": (top + pr, left + pc), "base": base,
                              "cells": [(r + top, c + left) for r, c in base]}
        elif move == "rotate":
            preview = eng["preview"]
            pr, pc = preview["pivot"]
            preview["cells"] = [(pr + c - pc, pc - r + pr) for r, c in preview["cells"]]
            preview["turns"] += 1
        elif move == "move":
            # The touched cube selects the piece; the absolute release
            # anchor places it. A finger delta does not predict the landing.
            preview = eng["preview"]
            row, col = cell_at(end)
            dr = round(row - .7) - max(r for r, _ in preview["cells"])
            dc = round(col) - min(c for _, c in preview["cells"])
            preview["cells"] = [(r + dr, c + dc) for r, c in preview["cells"]]
            pr, pc = preview["pivot"]
            preview["pivot"] = (pr + dr, pc + dc)
        elif move == "confirm":
            preview = eng["preview"]
            if self.valid():
                eng["pieces"][preview["card"]] = sorted(preview["cells"])
                eng["cards"][preview["card"]]["placed"] = True
                eng["preview"] = None
        elif move == "cancel":
            eng["preview"] = None
        else:
            super().apply(screen, move, point)

    def valid(self):
        cells = self.state["engraving"]["preview"]["cells"]
        return all(cell in VISION_CELLS and cell not in self.occupied() for cell in cells)

    def ports(self):
        ports = super().ports()
        game = self
        # The engraving switch: "real" (the supervised run done) unless said.
        ports.store.saved = {"engraving": game.state.get("engraving_switch", "real"),
                             "farming": game.state.get("farming", {})}

        async def swipe(shot, screen, move, start, end, milliseconds, verified=False, seen=None):
            refusal = nav.guard(screen, move, start[0], start[1], "swipe", verified, seen)
            if refusal:
                raise RuntimeError(refusal)
            game.moves.append((screen, move))
            game.apply(screen, move, start, end)

        ports.swipe = swipe
        return ports


def fake_engraving_screen(game):
    def eng(shot):
        return shot[2]["engraving"]

    def on(shot):
        return shot[2]["screen"] == "engraving"

    def plain(shot):
        return on(shot) and eng(shot)["popup"] is None and eng(shot)["preview"] is None

    def grid(shot, size):
        if not plain(shot):
            return None
        e = eng(shot)
        taken = {cell for cells in e["pieces"].values() for cell in cells}
        cells = {(r, c): "piece" if (r, c) in taken else "empty" if (r, c) in VISION_CELLS else "none"
                 for r in range(5) for c in range(5)}
        return {"cells": cells, "pieces": sorted(sorted(cells) for cells in e["pieces"].values())}

    def cards(shot, shapes):
        out = []
        for card in eng(shot)["cards"] if on(shot) else []:
            if not plain(shot):
                out.append({"index": card["index"], "shape": None, "level": None, "kind": None, "locked": None,
                            "placed": None, "bright": None})
                continue
            lit = not card["locked"]
            out.append({"index": card["index"], "shape": None if lit else card["shape"],
                        "level": None if lit else card["level"], "kind": None if lit else card["kind"],
                        "locked": None if card["index"] in game.state.get("padlock_unread", ()) else card["locked"],
                        "placed": card["placed"], "bright": lit})
        return out

    def popup_padlock(shot):
        e = eng(shot)
        if not on(shot) or e["popup"] is None:
            return None
        return "closed" if e["cards"][e["popup"]]["locked"] else "open"

    def bar(shot):
        if not on(shot) or eng(shot)["preview"] is None:
            return None
        cells = eng(shot)["preview"]["cells"]
        valid = all(c in VISION_CELLS for c in cells) and not set(cells) & {
            cell for cs in eng(shot)["pieces"].values() for cell in cs}
        return {"cancel": (0.35, 0.35), "rotate": (0.44, 0.35), "confirm": (0.53, 0.35), "valid": valid}

    def cubes(shot):
        e = eng(shot)
        out = {cell: "cube" for cells in e["pieces"].values() for cell in cells}
        if e["preview"]:
            for cell in e["preview"]["cells"]:
                if -1 <= cell[0] <= 5 and -1 <= cell[1] <= 5:
                    out.setdefault(cell, "cube" if cell in VISION_CELLS else "red")
        return out

    return SimpleNamespace(
        title=on, weapon=lambda shot, names, font: "Vision" if on(shot) else None, grid=grid, cards=cards,
        locked=lambda shot, index: cards(shot, None)[index]["locked"] if on(shot) else None,
        popup=lambda shot: on(shot) and eng(shot)["popup"] is not None, popup_padlock=popup_padlock,
        bar=bar, cubes=cubes, lock_point=es.lock_point, drag_point=es.drag_point, cell_centre=es.cell_centre,
        hold_point=es.hold_point, INVENTORY_DROP=es.INVENTORY_DROP, POPUP_LOCK_TAP=es.POPUP_LOCK_TAP,
        POPUP_CLOSE_TAP=es.POPUP_CLOSE_TAP, PADLOCK_LEARNED=True, POPUP_LEARNED=True, PREVIEW_LEARNED=True)


def engrave(game, variant_name):
    loadout = {"mpw18": {"stage": 920, "preset": None, "soul_weapon": {"id": VISION_ID, "variant": variant_name}},
               "mpw4": {"stage": 915, "preset": None, "soul_weapon": None}}
    part = {"setup": engraving_setup.engraving_setup, "screen": fake_engraving_screen(game), "rules": setup_rules,
            "variant": lambda weapon_id, name: VISION_VARIANTS.get(name)}
    ports, api = build(game, loadout, part)
    return outcome(asyncio.run(api["soul_weapon"]("mpw18"))), api


def vision_game(**state):
    return EngravingGame(equipped=VISION_ID, selected=VISION_ID, first_id=38, owned={VISION_ID}, **state)


def engraving_moves(game):
    return [m[1] for m in game.moves if m[0].startswith("soul_weapon_engraving")]


class Engraving(unittest.TestCase):
    def test_periodic_grid_check_keeps_valid_equipment_proof_when_target_cell_is_offscreen(self):
        game = vision_game()
        _, api = self.setup_game(game)
        self.assertEqual(asyncio.run(api["soul_weapon"]("mpw18"))["result"], "done")
        game.moves.clear()
        game.state["offset"] = 8  # The selected card stays Vision; its cell is outside the viewport.
        game.now += 300
        self.assertTrue(api["soul_verification_needed"]("mpw18"))
        answer = asyncio.run(api["soul_weapon"]("mpw18"))
        self.assertEqual(answer["result"], "done", answer)
        self.assertEqual(game.moves, [("soul_weapon", "engraving"), ("soul_weapon_engraving", "close")])
        self.assert_gold_balanced(game)
        self.assertFalse(api["soul_verification_needed"]("mpw18"))

    def test_offscreen_selection_after_relaunch_cannot_reuse_equipment_proof(self):
        game = vision_game()
        _, api = self.setup_game(game)
        self.assertEqual(asyncio.run(api["soul_weapon"]("mpw18"))["result"], "done")
        game.moves.clear()
        game.state["offset"] = 8
        game.now += 1
        api["relaunched"]("mpw18")
        asyncio.run(api["soul_weapon"]("mpw18"))
        self.assertTrue(any(screen == "soul_weapon" and move in ("select", "scroll") for screen, move in game.moves))

    def test_retained_equipment_proof_still_repairs_current_grid_and_locks(self):
        game = vision_game()
        _, api = self.setup_game(game)
        self.assertEqual(asyncio.run(api["soul_weapon"]("mpw18"))["result"], "done")
        game.moves.clear()
        game.state["offset"] = 8
        game.state["engraving"]["pieces"].clear()
        for card in game.state["engraving"]["cards"]:
            card["placed"], card["locked"] = False, False
        game.now += 300
        answer = asyncio.run(api["soul_weapon"]("mpw18"))
        self.assertEqual(answer["result"], "done", answer)
        self.assertFalse(any(screen == "soul_weapon" and move in ("select", "scroll", "equip")
                             for screen, move in game.moves))
        self.assert_gold_balanced(game)

    def delayed_opening(self, game, delay):
        original_apply, original_snapshot = game.apply, game.snapshot
        pending = [None]

        def apply(screen, move, point, end=None):
            original_apply(screen, move, point, end)
            if screen == "soul_weapon" and move == "engraving":
                game.state["screen"] = "soul"
                pending[0] = game.now + delay[0]

        def snapshot():
            if pending[0] is not None and game.now >= pending[0]:
                game.state["screen"] = "engraving"
                pending[0] = None
            return original_snapshot()

        game.apply, game.snapshot = apply, snapshot

    def setup_game(self, game, stage_reader=None):
        part = {"setup": engraving_setup.engraving_setup, "screen": fake_engraving_screen(game),
                "rules": setup_rules, "variant": lambda weapon_id, name: VISION_VARIANTS.get(name)}
        loadouts = {"mpw18": {"stage": 920, "preset": None,
                               "soul_weapon": {"id": VISION_ID, "variant": "Gold-balanced"}}}
        return build(game, loadouts, part, stage_reader)

    def test_opening_can_outlast_the_card_polling_deadline(self):
        game = vision_game()
        self.delayed_opening(game, [4.0])
        _, api = self.setup_game(game)
        answer = asyncio.run(api["soul_weapon"]("mpw18"))
        self.assertEqual(answer["result"], "done", answer)
        self.assert_gold_balanced(game)
        self.assertEqual(game.moves.count(("soul_weapon", "engraving")), 1)

    def test_timed_out_opening_is_recovered_before_the_next_stage_navigation(self):
        game = vision_game(farming={"switches": {"stage_change": "real"}})
        delay = [engraving_setup.TRANSITION_WAIT + 1]
        self.delayed_opening(game, delay)
        stage_reader = SimpleNamespace(regions=lambda table: ["known"] * 50,
                                       battle_stage=lambda shot, names, *args: 920)
        ports, api = self.setup_game(game, stage_reader)
        first = asyncio.run(api["soul_weapon"]("mpw18"))
        self.assertEqual(first["result"], "failed")
        self.assertIn("ouverture de la gravure", french(first["text_t"]))
        self.assertTrue(api["soul_weapon_state"]()["recovery"]["required"])
        self.assertNotIn(("soul_weapon_engraving", "close"), game.moves)
        game.now += 1.25  # The already-authorised opening finishes after timeout.
        self.assertEqual(game.snapshot()[2]["screen"], "engraving")
        delay[0] = 0
        before = len(game.moves)
        answer = asyncio.run(api["farm"](920, None, "mpw18"))
        self.assertEqual(answer["result"], "done", answer)
        # Recovery finishes its saved recipe before stage navigation can
        # leave this weapon with its completion bonus missing.
        self.assertTrue(answer["verified_setup"])
        resumed = game.moves[before:]
        close_at = resumed.index(("soul_weapon_engraving", "close"))
        self.assertIn(("soul_weapon_engraving_preview", "confirm"), resumed[:close_at])
        # Keeping the already-correct stage parked is valid; any later
        # navigation is allowed only after the recovery's completed recipe.
        self.assertNotIn(("soul_weapon", "close"), resumed[:close_at])
        self.assertNotIn(("equipment_weapon", "close_tab"), resumed[:close_at])
        self.assertEqual(game.leases[-1], ("stage_change", "farm mpw18"))
        self.assert_gold_balanced(game)
        self.assertTrue(all(card["locked"] for card in game.state["engraving"]["cards"]))
        self.assertFalse(api["soul_weapon_state"]()["recovery"]["required"])

    def test_recovery_before_stage_refuses_unknown_identity_or_unread_locks(self):
        for missing in ("identity", "padlock"):
            with self.subTest(missing=missing):
                game = vision_game(screen="engraving", farming={"switches": {"stage_change": "real"}})
                view = fake_engraving_screen(game)
                if missing == "identity":
                    view.weapon = lambda *args: None
                else:
                    game.state["padlock_unread"] = (2,)
                part = {"setup": engraving_setup.engraving_setup, "screen": view,
                        "rules": setup_rules, "variant": lambda weapon_id, name: VISION_VARIANTS.get(name)}
                loadouts = {"mpw18": {"stage": 920, "preset": None,
                                       "soul_weapon": {"id": VISION_ID, "variant": "Gold-balanced"}}}
                stage_reader = SimpleNamespace(regions=lambda table: ["known"] * 50,
                                               battle_stage=lambda shot, names, *args: 920)
                _, api = build(game, loadouts, part, stage_reader)
                answer = asyncio.run(api["farm"](920, None, "mpw18"))
                self.assertEqual(answer["result"], "failed")
                self.assertEqual(game.moves, [], "no close or stage gesture without safe recovery")
                self.assertEqual(game.state["screen"], "engraving")
                if missing == "padlock":
                    self.assertTrue(api["soul_weapon_state"]()["recovery"]["required"])

    def test_complete_farm_receipt_requires_both_completion_and_lock_proofs(self):
        for missing in ("completion_verified", "locks_verified"):
            with self.subTest(missing=missing):
                original = feature.soul_weapon

                def factory(*args, **kwargs):
                    part = original(*args, **kwargs)
                    state = part["state"]

                    def incomplete():
                        value = state()
                        if value.get("recovery"):
                            value["recovery"][missing] = False
                        return value

                    part["state"] = incomplete
                    return part

                game = vision_game()
                stage_reader = SimpleNamespace(regions=lambda table: ["known"] * 50,
                                               battle_stage=lambda shot, names, *args: 920)
                feature.soul_weapon = factory
                try:
                    ports, api = self.setup_game(game, stage_reader)
                finally:
                    feature.soul_weapon = original
                answer = asyncio.run(api["farm"](920, None, "mpw18"))
                self.assertFalse(answer["verified_setup"], answer)

    def test_user_unlock_during_return_from_engraving_leaves_no_fresh_setup_proof(self):
        game = vision_game()
        ports, api = self.setup_game(game)
        user = [None]
        ports.last_input = lambda: user[0]
        original = ports.capture

        async def capture(*args, **kwargs):
            if (user[0] is None and ("soul_weapon_engraving", "close") in game.moves
                    and game.state["screen"] == "soul"):
                user[0] = {"wall": ports.clock.wall(), "monotonic": ports.clock.monotonic()}
                game.state["engraving"]["cards"][0]["locked"] = False
                game.now += .05
            return await original(*args, **kwargs)

        ports.capture = capture
        notes = []
        ports.game = {"note": lambda *args: notes.append(args)}
        with self.assertRaises(ports.Busy):
            asyncio.run(api["soul_weapon"]("mpw18"))
        self.assertEqual(sum(card["locked"] for card in game.state["engraving"]["cards"]), 7)
        self.assertIsNone(api["soul_weapon_state"]()["cached"])
        self.assertTrue(api["soul_verification_needed"]("mpw18"))
        self.assertEqual(notes, [])
        self.assertFalse(any(" ready:" in alert for alert in game.alerts))

    def test_user_input_during_final_readback_cannot_publish_fresh_equipment_proof(self):
        game = vision_game()
        ports, api = self.setup_game(game)
        user = [None]
        ports.last_input = lambda: user[0]
        original = ports.analyse

        async def analyse(fn, *args):
            result = await original(fn, *args)
            if fn.__name__ == "final_view":
                user[0] = {"wall": ports.clock.wall(), "monotonic": ports.clock.monotonic()}
                game.now += .05
                game.state["equipped"] = AMBITION
            return result

        ports.analyse = analyse
        with self.assertRaises(ports.Busy):
            asyncio.run(api["soul_weapon"]("mpw18"))
        self.assertIsNone(api["soul_weapon_state"]()["cached"])
        self.assertTrue(api["soul_verification_needed"]("mpw18"))

    def test_relaunch_during_final_readback_cannot_publish_fresh_equipment_proof(self):
        game = vision_game()
        ports, api = self.setup_game(game)
        original = ports.analyse

        async def analyse(fn, *args):
            result = await original(fn, *args)
            if fn.__name__ == "final_view":
                api["relaunched"]("mpw18")
                game.now += .05
            return result

        ports.analyse = analyse
        answer = asyncio.run(api["soul_weapon"]("mpw18"))
        self.assertEqual(answer["result"], "failed", answer)
        self.assertIn("interrompue par une relance", french(answer["text_t"]))
        self.assertIsNone(api["soul_weapon_state"]()["cached"])
        self.assertTrue(api["soul_verification_needed"]("mpw18"))

    def test_final_equipment_readback_rejects_changed_or_unread_tag_after_engraving(self):
        for lost_equipment in (True, False):
            with self.subTest(lost_equipment=lost_equipment):
                game = vision_game()
                original = game.apply
                def apply(screen, move, point, end=None):
                    original(screen, move, point, end)
                    if move == "remove_piece":
                        if lost_equipment:
                            game.state["equipped"] = AMBITION
                        else:
                            game.state["tag_unread"] = True
                game.apply = apply
                part = {"setup": engraving_setup.engraving_setup, "screen": fake_engraving_screen(game),
                        "rules": setup_rules, "variant": lambda weapon_id, name: VISION_VARIANTS.get(name)}
                loadouts = {"mpw18": {"stage": 920, "preset": None,
                                     "soul_weapon": {"id": VISION_ID, "variant": "Gold-balanced"}}}
                ports, api = build(game, loadouts, part)
                notes = []
                ports.game = {"note": lambda *args: notes.append(args)}
                answer = asyncio.run(api["soul_weapon"]("mpw18"))
                self.assertEqual(answer["result"], "failed")
                self.assertIn("vérification finale de l’équipement", french(answer["text_t"]))
                self.assert_gold_balanced(game)  # selected name and engraving remain correct
                self.assertIsNone(api["soul_weapon_state"]()["cached"])
                self.assertEqual(notes, [])
                self.assertFalse(any(" ready:" in alert for alert in game.alerts))
                self.assertNotIn(("soul_weapon", "close"), game.moves)

    def test_changed_or_missing_identity_after_remove_stops_before_any_next_gesture(self):
        for changed_name in ("Ambition", None):
            with self.subTest(name=changed_name):
                game = vision_game()
                view = fake_engraving_screen(game)
                view.weapon = lambda shot, names, font: shot[2].get("engraving_name", "Vision") if view.title(shot) else None
                original = game.apply
                stopped_after = []
                def apply(screen, move, point, end=None):
                    original(screen, move, point, end)
                    if move == "remove_piece" and not stopped_after:
                        game.state["engraving_name"] = changed_name
                        stopped_after.append(len(game.moves))
                game.apply = apply
                answer, ports = self.run_custom_reader(game, view, "Gold-balanced")
                self.assertEqual(answer["result"], "failed")
                self.assertTrue(stopped_after)
                self.assertEqual(game.moves[stopped_after[0]:], [], 'no lock, close or other cleanup on another/unknown weapon')
                recovery = ports.store.sections["engraving_recovery"]()
                self.assertTrue(recovery["required"])
                self.assertFalse(recovery["verified"])
                self.assertFalse(any(" ready:" in alert for alert in game.alerts))

    def test_preview_and_popup_waits_recheck_target_before_controls(self):
        for trigger in ("drag_piece", "piece"):
            with self.subTest(phase=trigger):
                game = vision_game(corner_works=trigger != "piece")
                view = fake_engraving_screen(game)
                view.weapon = lambda shot, names, font: shot[2].get("engraving_name", "Vision") if view.title(shot) else None
                original = game.apply
                stopped_after = []
                def apply(screen, move, point, end=None):
                    original(screen, move, point, end)
                    if move == trigger and not stopped_after:
                        game.state["engraving_name"] = "Ambition"
                        stopped_after.append(len(game.moves))
                game.apply = apply
                answer, ports = self.run_custom_reader(game, view, "Gold-balanced")
                self.assertEqual(answer["result"], "failed")
                self.assertTrue(stopped_after)
                self.assertEqual(game.moves[stopped_after[0]:], [], 'no preview confirm/cancel or popup padlock/close after identity loss')
                self.assertTrue(ports.store.sections["engraving_recovery"]()["required"])

    def test_every_stable_raw_frame_requires_the_target_name(self):
        game = vision_game()
        view = fake_engraving_screen(game)
        view.weapon = lambda shot, names, font: shot[2].get("engraving_name", "Vision") if view.title(shot) else None
        original = view.grid
        def grid(shot, size):
            result = original(shot, size)
            game.state["engraving_name"] = None
            return result
        view.grid = grid
        answer, ports = self.run_custom_reader(game, view)
        self.assertEqual(answer["result"], "failed")
        self.assertEqual(engraving_moves(game), [], 'an unread second raw frame cannot establish steady evidence')
        self.assertTrue(ports.store.sections["engraving_recovery"]()["required"])

    def assert_gold_balanced(self, game):
        eng = game.state["engraving"]
        want = sorted(sorted(map(tuple, p["cells"])) for p in VISION_VARIANTS["Gold-balanced"]["pieces"])
        self.assertEqual(sorted(eng["pieces"].values()), want)
        # The bars hold the I Lv40 and Lv39; the L the three Lv39 but one.
        self.assertEqual(sorted(i for i in eng["pieces"] if CARDS_22[i][0] == "I"), [0, 6])
        self.assertNotIn(7, eng["pieces"])
        self.assertTrue(all(c["locked"] for c in eng["cards"]))
        self.assertIsNone(eng["popup"])
        self.assertIsNone(eng["preview"])
        self.assertEqual(game.state["screen"], "soul")  # parked

    def test_ready_as_it_is_nothing_touched(self):
        game = vision_game()
        answer, api = engrave(game, "Atk")
        self.assertEqual(answer, ("done", ""))
        self.assertEqual(engraving_moves(game), ["close"])
        self.assertEqual(game.alerts, [])
        captures = game.captures
        self.assertEqual(outcome(asyncio.run(api["soul_weapon"]("mpw18"))), ("done", ""))
        self.assertEqual(game.captures, captures + 1, "one look: still parked")

    def test_atk_to_gold_balanced_swaps_relocks_and_places(self):
        game = vision_game()
        answer, _ = engrave(game, "Gold-balanced")
        self.assertEqual(answer, ("done", ""), game.alerts)
        self.assert_gold_balanced(game)
        moves = engraving_moves(game)
        self.assertIn("remove_piece", moves)
        self.assertIn("rotate", moves)
        self.assertIn("confirm", moves)
        # Each removal is followed by its lock, before anything else.
        for i, move in enumerate(moves):
            if move == "remove_piece":
                self.assertEqual(moves[i + 1], "lock")
        self.assertNotIn("change", moves)
        self.assertEqual(len(game.alerts), 1)
        self.assertIn("ready", game.alerts[0])

    def test_uncalibrated_target_shape_preserves_current_weapon_before_any_input(self):
        for shape in ("O", "J", "S", "Z"):
            with self.subTest(shape=shape):
                game = vision_game(screen="soul")
                game.state["equipped"] = AMBITION
                before = copy.deepcopy(game.state)
                requested = {"pieces": [{"shape": shape, "cells": TABLE["shapes"][shape]["cells"]}]}
                part = {"setup": engraving_setup.engraving_setup, "screen": fake_engraving_screen(game),
                        "rules": setup_rules, "variant": lambda *args: requested}
                loadouts = {"mpw18": {"stage": 920, "preset": None,
                                      "soul_weapon": {"id": VISION_ID, "variant": "Gold-balanced"}}}
                _, api = build(game, loadouts, part)
                answer = asyncio.run(api["soul_weapon"]("mpw18"))
                self.assertEqual(answer["result"], "failed")
                self.assertIn("pivot non calibré", french(answer["text_t"]))
                self.assertIn(shape, french(answer["text_t"]))
                self.assertEqual(game.moves, [], "refuse before Equip can replace the completed weapon")
                self.assertEqual(game.state, before)

    def test_a_corner_tap_without_effect_goes_through_the_popup_with_an_error(self):
        game = vision_game(corner_works=False)
        answer, _ = engrave(game, "Gold-balanced")
        self.assertEqual(answer, ("done", ""), game.alerts)
        self.assert_gold_balanced(game)
        self.assertIn("padlock", engraving_moves(game))
        self.assertTrue(any("corner tap" in alert and "did nothing" in alert for alert in game.alerts))

    def test_a_piece_that_stays_unlocked_is_an_error_never_silent(self):
        game = vision_game(corner_works=False, popup_lock_works=False)
        answer, _ = engrave(game, "Gold-balanced")
        self.assertEqual(answer[0], "failed")
        self.assertIn("récupération requise", answer[1])
        self.assertTrue(any("unlocked" in alert for alert in game.alerts))
        self.assertIsNone(game.state["engraving"]["popup"])
        self.assertEqual(game.state["screen"], "engraving")
        self.assertNotIn("close", [move for screen, move in game.moves if screen == "soul_weapon_engraving"])

    def test_an_unreadable_padlock_at_the_end_is_an_error_never_ready(self):
        game = vision_game(padlock_unread={2})
        answer, _ = engrave(game, "Atk")
        self.assertEqual(answer[0], "failed")
        self.assertIn("Engraving: #3 left unlocked (padlock unreadable)", game.alerts)
        # Never tapped: a tap on a closed padlock opens it.
        self.assertNotIn("lock", engraving_moves(game))
        self.assertTrue(game.state["engraving"]["cards"][2]["locked"])
        self.assertEqual(game.state["screen"], "engraving")

    def test_unstable_grid_never_proceeds_or_closes(self):
        game = vision_game()
        view = fake_engraving_screen(game)
        view.grid = lambda shot, size: None
        part = {"setup": engraving_setup.engraving_setup, "screen": view, "rules": setup_rules,
                "variant": lambda weapon_id, name: VISION_VARIANTS.get(name)}
        loadouts = {"mpw18": {"stage": 920, "preset": None, "soul_weapon": {"id": VISION_ID, "variant": "Atk"}}}
        ports, api = build(game, loadouts, part)
        answer = asyncio.run(api["soul_weapon"]("mpw18"))
        self.assertEqual(answer["result"], "failed")
        self.assertIn("instables", french(answer["text_t"]))
        self.assertEqual(engraving_moves(game), [])
        self.assertEqual(game.state["screen"], "engraving")
        self.assertTrue(ports.store.sections["engraving_recovery"]()["required"])

    def test_exact_piece_partition_must_be_stable_not_only_occupied_cells(self):
        game = vision_game()
        view = fake_engraving_screen(game)
        read_grid = view.grid
        calls = [0]
        def grid(shot, size):
            result = read_grid(shot, size)
            if result:
                calls[0] += 1
                if calls[0] % 2:
                    result["pieces"][0][0], result["pieces"][1][0] = result["pieces"][1][0], result["pieces"][0][0]
            return result
        view.grid = grid
        answer, _ = self.run_custom_reader(game, view)
        self.assertEqual(answer["result"], "failed")
        self.assertIn("instables", french(answer["text_t"]))
        self.assertEqual(engraving_moves(game), [])

    def test_final_unreadable_level_cannot_reuse_earlier_best_piece_evidence(self):
        game = vision_game()
        view = fake_engraving_screen(game)
        read_cards = view.cards
        calls = [0]
        def cards(shot, shapes):
            result = read_cards(shot, shapes)
            calls[0] += 1
            if calls[0] > 2:
                result[0]["level"] = None
            return result
        view.cards = cards
        answer, ports = self.run_custom_reader(game, view)
        self.assertEqual(answer["result"], "failed")
        self.assertIn("illisible", french(answer["text_t"]))
        self.assertFalse(ports.store.sections["engraving_recovery"]()["verified"])

    def test_wrong_weapon_pattern_is_rejected_before_rearranging_pieces(self):
        game = vision_game()
        view = fake_engraving_screen(game)
        read_grid = view.grid
        def grid(shot, size):
            result = read_grid(shot, size)
            if result:
                unused = next(cell for cell, value in result["cells"].items() if value == "none")
                result["cells"][unused] = "empty"
            return result
        view.grid = grid
        answer, _ = self.run_custom_reader(game, view, "Gold-balanced")
        self.assertEqual(answer["result"], "failed")
        self.assertIn("forme de Vision", french(answer["text_t"]))
        self.assertEqual(engraving_moves(game), [])
        self.assertEqual(game.state["screen"], "engraving")

    def run_custom_reader(self, game, view, variant="Atk"):
        part = {"setup": engraving_setup.engraving_setup, "screen": view, "rules": setup_rules,
                "variant": lambda weapon_id, name: VISION_VARIANTS.get(name)}
        loadouts = {"mpw18": {"stage": 920, "preset": None,
                              "soul_weapon": {"id": VISION_ID, "variant": variant}}}
        ports, api = build(game, loadouts, part)
        return asyncio.run(api["soul_weapon"]("mpw18")), ports

    def test_cancelled_drag_leaves_recovery_record_and_no_cleanup_input(self):
        game = vision_game()
        part = {"setup": engraving_setup.engraving_setup, "screen": fake_engraving_screen(game), "rules": setup_rules,
                "variant": lambda weapon_id, name: VISION_VARIANTS.get(name)}
        loadouts = {"mpw18": {"stage": 920, "preset": None,
                              "soul_weapon": {"id": VISION_ID, "variant": "Gold-balanced"}}}
        ports, api = build(game, loadouts, part)
        original = ports.swipe
        async def interrupted(*args, **kwargs):
            await original(*args, **kwargs)
            raise asyncio.CancelledError()
        ports.swipe = interrupted
        with self.assertRaises(asyncio.CancelledError):
            asyncio.run(api["soul_weapon"]("mpw18"))
        self.assertEqual(engraving_moves(game), ["remove_piece"])
        state = ports.store.sections["engraving_recovery"]()
        self.assertTrue(state["required"])
        self.assertEqual(state["phase"], "interrupted")
        self.assertFalse(state["verified"])
        ports.swipe = original
        # The next owned transaction repairs locks before closing the old
        # engraving, then reads/equips and applies the requested target afresh.
        answer = asyncio.run(api["soul_weapon"]("mpw18"))
        self.assertEqual(answer["result"], "done", game.alerts)
        self.assert_gold_balanced(game)
        state = ports.store.sections["engraving_recovery"]()
        self.assertFalse(state["required"])
        self.assertTrue(state["verified"])

    def test_switch_off_during_remove_stops_without_lock_or_close(self):
        game = vision_game()
        game.state["screen"] = "soul"
        ports = game.ports()
        allowed = ["real"]
        original = ports.swipe
        async def switched_off(*args, **kwargs):
            await original(*args, **kwargs)
            allowed[0] = "off"
        ports.swipe = switched_off
        async def look():
            return await ports.capture()
        async def front():
            return None
        async def wait_for(test, most=3):
            end = ports.clock.monotonic() + most
            while True:
                await ports.clock.sleep(.25)
                shot = await look()
                value = test(shot)
                if value or ports.clock.monotonic() >= end:
                    return shot, value
        setup = engraving_setup.engraving_setup(ports, fake_engraving_screen(game), setup_rules,
            SimpleNamespace(look=look, tap=ports.tap, front=front, Stop=RuntimeError), wait_for,
            lambda shot: shot[2]["screen"] == "soul", lambda: allowed[0], source_weapon=fake_reader(game).name)
        with self.assertRaisesRegex(RuntimeError, "désactivée"):
            asyncio.run(setup(game.snapshot(), VISION, "Gold-balanced", VISION_VARIANTS["Gold-balanced"],
                              NAMES, reader.CARD_FONT, TABLE["shapes"]))
        self.assertEqual(engraving_moves(game), ["remove_piece"])
        self.assertTrue(setup.state()["required"])
        self.assertFalse(setup.state()["verified"])
        self.assertEqual(game.state["screen"], "engraving")

    def test_the_engraving_step_is_timed_on_its_own(self):
        game = vision_game()
        with self.assertLogs(level="INFO") as logs:
            answer, _ = engrave(game, "Gold-balanced")
        self.assertEqual(answer, ("done", ""), game.alerts)
        self.assertTrue(any("engraving step took" in line and "gestures)" in line for line in logs.output))
        self.assertRegex(game.alerts[0], r"\(engraving [\d.]+ s, [1-9]\d* gestures\)")

    def test_a_variant_change_of_the_running_mode_is_applied_not_cached(self):
        game = vision_game()
        answer, api = engrave(game, "Atk")
        self.assertEqual(answer, ("done", ""))
        loadout = {"stage": 920, "preset": None, "soul_weapon": {"id": VISION_ID, "variant": "Gold-balanced"}}
        answer = asyncio.run(api["ensure_soul_weapon"]("mpw18", loadout))
        self.assertEqual(outcome(answer), ("done", ""), game.alerts)
        self.assert_gold_balanced(game)

    def test_engraving_off_by_default_no_gesture_and_an_error(self):
        game = vision_game(engraving_switch=None)
        with self.assertLogs(level="INFO") as logs:
            answer, api = engrave(game, "Gold-balanced")
        self.assertEqual(answer, ("failed", "Soul Weapon : gravure pas mise en place : premier passage supervisé "
                                            "en attente"))
        self.assertEqual(engraving_moves(game), [])
        self.assertNotIn(("soul_weapon", "engraving"), game.moves)
        self.assertEqual(game.moves, [], "the supervised gate fails before any equipment/navigation action")
        blocked = asyncio.run(api["farm"](931, "V", "mpw18"))
        self.assertEqual(blocked["result"], "failed")
        self.assertEqual(game.moves, [], "the supervised gate fails before stage or preset changes")
        self.assertTrue(any("ERROR" in line and "engraving not set up: first supervised run pending" in line
                            for line in logs.output))
        # Not ready: read again next time, never cached.
        self.assertEqual(asyncio.run(api["soul_weapon"]("mpw18"))["result"], "failed")
        self.assertEqual(engraving_moves(game), [])
        self.assertNotIn("ready", " ".join(game.alerts))
        # Relaunch only invalidates proof. Its next mode-checked watchdog
        # transaction owns both the recovery attempt and its failure alert.
        self.assertIsNone(api["relaunched"]("mpw18"))
        self.assertEqual(game.alerts, [])
        self.assertEqual(engraving_moves(game), [])

    def test_engraving_off_the_setup_itself_makes_no_gesture(self):
        game = vision_game()
        ports = game.ports()
        helpers = SimpleNamespace(look=None, tap=None, front=None, Stop=RuntimeError)
        setup = engraving_setup.engraving_setup(ports, fake_engraving_screen(game), setup_rules, helpers,
                                                None, None)
        entry = next(e for e in TABLE["weapons"] if e["id"] == VISION_ID)
        shot, done = asyncio.run(setup("shot", entry, "Atk", VISION_VARIANTS["Atk"], [], None, {}))
        self.assertFalse(done["ok"])
        self.assertEqual(game.moves, [])

    def test_engraving_switch_through_post_farming(self):
        game = vision_game(engraving_switch=None)
        loadout = {"mpw18": {"stage": 920, "preset": None, "soul_weapon": {"id": VISION_ID, "variant": "Atk"}}}
        part = {"setup": engraving_setup.engraving_setup, "screen": fake_engraving_screen(game), "rules": setup_rules,
                "variant": lambda weapon_id, name: VISION_VARIANTS.get(name)}
        ports = game.ports()
        soul = {"feature": feature.soul_weapon, "reader": fake_reader(game), "rules": rules, "table": TABLE,
                "loadout": lambda mode: loadout[mode], "engraving": part,
                "applicability": lambda chosen: {"supported": True}}
        built = stage_change.stage_change(ports, fake_screens(), SimpleNamespace(regions=lambda table: []),
                                          SimpleNamespace(settings_open=lambda shot: False), stage_rules, STAGES, soul)
        post = next(h for m, p, h in built["routes"] if m == "POST")

        class Request:
            async def json(self):
                return self.body

        request = Request()
        request.body = {"engraving": "on"}
        self.assertEqual(asyncio.run(post(request))[0], 400)
        self.assertEqual(ports.store.sections["engraving"](), "off")
        request.body = {"engraving": "real"}
        status, body = asyncio.run(post(request))
        self.assertEqual((status, body["soul_weapon"]["engraving"]), (200, "real"))
        self.assertEqual(ports.store.sections["engraving"](), "real")
        self.assertEqual(outcome(asyncio.run(built["api"]["soul_weapon"]("mpw18"))), ("done", ""))
        self.assertEqual(engraving_moves(game), ["close"])

    def test_the_lower_l_of_2026_10_21_is_swapped(self):
        pieces = {0: [(0, 1), (0, 2), (0, 3), (0, 4)], 6: [(1, 1), (1, 2), (1, 3), (1, 4)],
                  4: [(2, 2), (2, 3), (2, 4), (3, 2)], 7: [(3, 3), (4, 1), (4, 2), (4, 3)]}
        game = vision_game(pieces=pieces)
        answer, _ = engrave(game, "Gold-balanced")
        self.assertEqual(answer, ("done", ""), game.alerts)
        self.assert_gold_balanced(game)


if __name__ == "__main__":
    unittest.main()
