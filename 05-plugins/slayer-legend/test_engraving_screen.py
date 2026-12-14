"""The Soul Weapon Engraving screen's readers on crops of one real capture
(fixtures/eg_*: the title and the weapon's name, the 5x5 grid, the 8
cards; never a full screen, nothing with the account's name), pasted back
where they were on an empty 480x1040 screen.
Run: python3 -m unittest test_engraving_screen"""

import importlib.util
import json
import os
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))


def load(name):
    spec = importlib.util.spec_from_file_location(f"slayer_legend_es_{name}", os.path.join(HERE, f"{name}.py"))
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


es = load("engraving_screen")
sw = load("soul_weapon")
fixtures = load("test_fixtures")
with open(os.path.join(HERE, "engravings.json"), encoding="utf-8") as f:
    TABLE = json.load(f)
NAMES = sw.names_of(TABLE)
VISION = next(entry for entry in TABLE["weapons"] if entry["name"] == "Vision")
# The capture: Vision filled as Gold-balanced (two horizontal bars on top,
# two turned L below), its 8 cards as the game listed them.
LEVELS = [39, 39, 35, 36, 39, 39, 40, 38]
SHAPES = ["I", "L", "I", "I", "L", "L", "I", "L"]
PLACED = [True, False, False, False, True, False, True, True]


def shot():
    return fixtures.screen("eg_title", "eg_grid", "eg_cards")


def blank(screen, box):
    """The screen with a box (pixels) painted black."""
    width, height, pixels = screen
    pixels = bytearray(pixels)
    left, top, right, bottom = box
    for y in range(top, bottom):
        pixels[(y * width + left) * 3:(y * width + right) * 3] = bytes(3 * (right - left))
    return width, height, bytes(pixels)


def resized(shot, width, height):
    """Nearest-pixel native captures, without a runtime imaging dependency."""
    sw, sh, pixels = shot
    xs = [int(x * sw / width) * 3 for x in range(width)]
    rows = []
    for y in range(height):
        start = int(y * sh / height) * sw * 3
        rows.append(b"".join(pixels[start + x:start + x + 3] for x in xs))
    return width, height, b"".join(rows)


class NativeSizes(unittest.TestCase):
    def test_reviewed_purple_j_preserves_shape_level_and_lock(self):
        original = fixtures.screen("eg_purple_locked_j_56")
        for width, height in [(480, 1040), (720, 1560)]:
            native = resized(original, width, height)
            card = es.cards(native, TABLE["shapes"])[1]
            self.assertEqual(card, {"index": 1, "shape": "J", "rotation": 0,
                "cells": [(0, 1), (1, 1), (2, 0), (2, 1)], "level": 56,
                "locked": True, "placed": False, "kind": "atk", "bright": False, "rarity": "purple"})
        unread = es.cards(resized(original, 360, 780), TABLE["shapes"])[1]
        self.assertIsNone(unread["shape"])
        self.assertIsNone(unread["level"])
        self.assertIsNone(unread["locked"])
        damaged = blank(original, (215, 632, 231, 646))
        self.assertIsNone(es.locked(damaged, 1))
        damaged = blank(original, (196, 688, 216, 696))
        self.assertIsNone(es.level(damaged, 1))


    def test_transition_locked_levels_64_and_65(self):
        for fixture, index, expected in [('eg_transition_level_64', 1, 64),
                                         ('eg_transition_level_65', 5, 65)]:
            original = fixtures.screen(fixture)
            self.assertEqual(es.level(original, index), expected)
            self.assertTrue(es.locked(original, index))

    def test_real_level_fifty_with_wide_zero(self):
        original = fixtures.screen("eg_level_50")
        ink = es._digits_ink(original, 1)
        zero = es._digit_grid(ink, es._digit_runs(ink)[-1])
        self.assertEqual(es._scaled(zero), es.DIGIT_VARIANTS[0][-1])
        for width, height in [(480, 1040), (720, 1560)]:
            self.assertEqual(es.level(resized(original, width, height), 1), 50)
        self.assertIsNone(es.level(resized(original, 360, 780), 1))

    def test_real_narrow_one_is_not_silently_dropped(self):
        original = fixtures.screen("eg_level_41")
        ink = es._digits_ink(original, 1)
        narrow = es._digit_grid(ink, es._digit_runs(ink)[-1])
        self.assertEqual(es._scaled(narrow), es.DIGIT_VARIANTS[1][-1], 'the extra 1 shape comes from real pixels')
        for width, height in [(480, 1040), (720, 1560)]:
            self.assertEqual(es.level(resized(original, width, height), 1), 41)
        self.assertIsNone(es.level(resized(original, 360, 780), 1))
        # An unreadable suffix is never discarded to turn Lv.4? into Lv.4.
        w, h, rgb = original
        rgb = bytearray(rgb)
        for y in range(688, 696):
            for x in range(207, 209):
                i = (y * w + x) * 3
                rgb[i:i + 3] = bytes([255, 255, 255])
        self.assertIsNone(es.level((w, h, bytes(rgb)), 1))

    def test_cards_grid_and_unread_padlock_at_480_720_360(self):
        original = shot()
        original_cards = es.cards(original, TABLE["shapes"])
        original_grid = es.grid(original, 5)
        for width, height in [(480, 1040), (720, 1560), (360, 780)]:
            with self.subTest(size=(width, height)):
                native = resized(original, width, height)
                cards = es.cards(native, TABLE["shapes"])
                self.assertEqual(es.grid(native, 5), original_grid)
                if width >= 480:
                    self.assertEqual(cards, original_cards)
                    self.assertTrue(es.title(native))
                    self.assertEqual(es.weapon(native, NAMES, sw.CARD_FONT), "Vision")
                    for index in range(8):
                        self.assertEqual(es.level(native, index), LEVELS[index])
                        self.assertIs(es.locked(native, index), True)
                    left, top = es.card_box(2)
                    x, y = round(left * 480), round(top * 1040)
                    missing = resized(blank(original, (x + 50, y, x + 69, y + 16)), width, height)
                    self.assertIsNone(es.locked(missing, 2), 'normalisation never invents a padlock')
                else:
                    # 360 loses thin strokes (39 can become 9). No precision
                    # reader may authorise a gesture from those lost pixels.
                    self.assertTrue(all(card[key] is None for card in cards
                                        for key in ("shape", "level", "locked", "placed", "kind")))
                    self.assertIsNone(es.level(native, 0))
                    self.assertIsNone(es.locked(native, 0))
                # Public tap points stay fractions of the actual screen.
                for index in range(8):
                    left, top = es.card_box(index)
                    x, y = es.lock_point(index)
                    self.assertTrue(left * width < x * width < (left + es.CARD_W) * width)
                    self.assertTrue(top * height < y * height < (top + es.CARD_H) * height)

    def test_open_closed_and_popup_gates_at_native_sizes(self):
        for name in ("eg_cards_unlocked", "eg_cards_relocked", "eg_popup_locked", "eg_popup_unlocked"):
            original = fixtures.screen(name)
            expected_cards = es.cards(original, TABLE["shapes"])
            expected_popup = es.popup_padlock(original)
            for width, height in [(480, 1040), (720, 1560), (360, 780)]:
                with self.subTest(fixture=name, width=width):
                    native = resized(original, width, height)
                    if width >= 480:
                        self.assertEqual(es.cards(native, TABLE["shapes"]), expected_cards)
                    else:
                        self.assertTrue(all(card["locked"] is None for card in es.cards(native, TABLE["shapes"])))
                    self.assertEqual(es.popup_padlock(native), expected_popup)

    def test_preview_geometry_validity_and_cubes_at_native_sizes(self):
        for name in ("eg_preview_base", "eg_preview_turned", "eg_preview_valid", "eg_grid_removed"):
            original = fixtures.screen(name)
            expected_bar, expected_cubes = es.bar(original), es.cubes(original)
            for width, height in [(480, 1040), (720, 1560), (360, 780)]:
                with self.subTest(fixture=name, width=width):
                    native = resized(original, width, height)
                    found = es.bar(native)
                    self.assertEqual(es.cubes(native), expected_cubes)
                    if expected_bar is None:
                        self.assertIsNone(found)
                    else:
                        self.assertEqual(found["valid"], expected_bar["valid"])
                        for button in ("cancel", "rotate", "confirm"):
                            for axis in (0, 1):
                                self.assertAlmostEqual(found[button][axis], expected_bar[button][axis], delta=2 / 480)


class Screen(unittest.TestCase):
    def test_title_and_weapon(self):
        self.assertTrue(es.title(shot()))
        self.assertEqual(es.weapon(shot(), NAMES, sw.CARD_FONT), "Vision")

    def test_nothing_on_an_empty_screen(self):
        empty = fixtures.screen("eg_grid")
        self.assertFalse(es.title(empty))
        self.assertIsNone(es.weapon(empty, NAMES, sw.CARD_FONT))
        for card in es.cards(empty, TABLE["shapes"]):
            self.assertIsNone(card["shape"])
            self.assertIsNone(card["level"])
            self.assertIsNone(card["locked"])
            self.assertFalse(card["placed"])

    def test_grid(self):
        grid = es.grid(shot(), 5)
        filled = {cell for cell, state in grid["cells"].items() if state == "piece"}
        self.assertEqual(filled, set(map(tuple, VISION["cells"])))
        self.assertTrue(all(state == "none" for cell, state in grid["cells"].items() if cell not in filled))
        gold = VISION["gold"]["per_piece"]["balanced"][0]["pieces"]
        self.assertEqual(sorted(grid["pieces"]), sorted(sorted(map(tuple, piece["cells"])) for piece in gold))

    def test_a_4x4_grid_is_not_read(self):
        self.assertIsNone(es.grid(shot(), 4))

    def test_cards(self):
        cards = es.cards(shot(), TABLE["shapes"])
        self.assertEqual([card["shape"] for card in cards], SHAPES)
        self.assertEqual([card["level"] for card in cards], LEVELS)
        self.assertEqual([card["placed"] for card in cards], PLACED)
        self.assertEqual([card["locked"] for card in cards], [True] * 8)
        self.assertEqual([card["kind"] for card in cards], [es.KINDS[shape] for shape in SHAPES])

    def test_a_padlock_not_seen_is_not_read_locked(self):
        width, height, _ = shot()
        left, top = es.card_box(2)
        x, y = round(left * width), round(top * height)
        cards = es.cards(blank(shot(), (x + 50, y, x + 69, y + 16)), TABLE["shapes"])
        self.assertIsNone(cards[2]["locked"])
        self.assertTrue(all(card["locked"] for card in cards if card["index"] != 2))

    def test_points_inside_their_card(self):
        for index in range(8):
            left, top = es.card_box(index)
            for x, y in (es.lock_point(index), es.drag_point(index)):
                self.assertTrue(left < x < left + 69 / 480 and top < y < top + 69 / 1040)


class LiveAmbition(unittest.TestCase):
    """Reviewed 2026-10-28 name/cards, without any surrounding account UI."""

    def test_name_levels_and_red_piece_at_native_sizes(self):
        original = fixtures.screen("eg_ambition_name", "eg_ambition_cards")
        for width, height in ((480, 1040), (720, 1560)):
            with self.subTest(width=width):
                screen = resized(original, width, height)
                self.assertEqual(es.weapon(screen, NAMES, sw.CARD_FONT), "Ambition")
                self.assertIsNone(es.weapon(screen, NAMES + ["Ambitiom"], sw.CARD_FONT))
                cards = es.cards(screen, TABLE["shapes"])
                self.assertEqual([c["level"] for c in cards], [45, 46, 45, 44, 47, 45, 45, 46])
                self.assertEqual([c["shape"] for c in cards], ["L", "I", "L", "I", "T", "I", "I", "L"])
                self.assertEqual([c["locked"] for c in cards], [True] * 8)
                self.assertEqual([c["placed"] for c in cards], [False, True, False, True, False, True, True, False])
                self.assertIsNone(cards[4]["kind"], "red recovery icon cannot read as ATK")
                self.assertEqual(cards[4]["cells"], [(0, 0), (1, 0), (1, 1), (2, 0)])

    def test_missing_digit_does_not_become_known(self):
        original = fixtures.screen("eg_ambition_cards")
        # Erase only the 7 of the red card; the remaining 4 cannot be
        # reconstructed from the formerly selected weapon or its level.
        missing = blank(original, (117, 779, 126, 787))
        self.assertNotEqual(es.level(missing, 4), 47)


# Captures of 2026-10-22 (Vision): eg6 a piece just dragged out (its card
# bright, padlock open), eg10 all locked again; eg2 and eg3 the piece popup
# locked then unlocked; eg7, eg8, eg9 a preview (as dropped, turned,
# moved).
class Padlocks(unittest.TestCase):
    def test_a_card_unlocked_by_its_removal(self):
        cards = es.cards(fixtures.screen("eg_cards_unlocked"), TABLE["shapes"])
        self.assertEqual([c["locked"] for c in cards], [True, False] + [True] * 6)
        self.assertEqual([c["bright"] for c in cards], [False, True] + [False] * 6)
        self.assertFalse(cards[1]["placed"])
        # A bright card's drawing is not read (not calibrated).
        self.assertIsNone(cards[1]["shape"])
        self.assertEqual(cards[0]["shape"], "I")

    def test_all_locked_again(self):
        cards = es.cards(fixtures.screen("eg_cards_relocked"), TABLE["shapes"])
        self.assertEqual([c["locked"] for c in cards], [True] * 8)
        self.assertEqual([c["placed"] for c in cards], [False, True, False, False, True, True, False, True])
        self.assertEqual([c["level"] for c in cards], LEVELS)

    def test_the_popup(self):
        locked, unlocked = fixtures.screen("eg_popup_locked"), fixtures.screen("eg_popup_unlocked")
        self.assertTrue(es.popup(locked) and es.popup(unlocked))
        self.assertEqual(es.popup_padlock(locked), "closed")
        self.assertEqual(es.popup_padlock(unlocked), "open")
        self.assertTrue(es.popup_gold(locked))
        # Nothing of the cards is read under it.
        self.assertTrue(all(c["locked"] is None for c in es.cards(unlocked, TABLE["shapes"])))
        for other in (fixtures.screen("eg_cards_relocked"), shot(), fixtures.screen("eg_preview_valid")):
            self.assertFalse(es.popup(other))
            self.assertIsNone(es.popup_padlock(other))


class Preview(unittest.TestCase):
    def test_native_invalid_crystal_pulses_keep_controls_and_all_cells(self):
        expected = {(1, -1), (1, 0), (1, 1), (2, 0)}
        for name in ("eg_relax_preview_t-rotate-1-after", "eg_relax_preview_t-rotate-2-before", "eg_relax_preview_t-move-naive-before"):
            with self.subTest(capture=name):
                screen = fixtures.screen(name)
                found = es.bar(screen)
                self.assertIsNotNone(found)
                self.assertFalse(found['valid'])
                self.assertEqual(set(es.cubes(screen)), expected)
                self.assertAlmostEqual(found['cancel'][0] * 480, 111.4, delta=1)
                self.assertAlmostEqual(found['cancel'][1] * 1040, 419.1, delta=1)

    def test_native_valid_piece_after_measured_drag(self):
        screen = fixtures.screen("eg_relax_preview_t-move-naive-after")
        self.assertTrue(es.bar(screen)['valid'])
        self.assertEqual(set(es.cubes(screen)), {(0, 0), (0, 1), (0, 2), (1, 1)})

    def test_as_dropped_invalid(self):
        screen = fixtures.screen("eg_preview_base")
        found = es.bar(screen)
        self.assertFalse(found["valid"])
        self.assertAlmostEqual(found["cancel"][0], 0.348, places=2)
        self.assertAlmostEqual(found["confirm"][0] - found["rotate"][0], found["rotate"][0] - found["cancel"][0])
        before = es.cubes(fixtures.screen("eg_grid_removed"))
        new = sorted(cell for cell in es.cubes(screen) if cell not in before)
        # The L in its card orientation, one cube above the grid, its foot
        # over a placed cube (hidden).
        self.assertEqual(new, [(-1, 1), (0, 1), (1, 1)])

    def test_turned(self):
        screen = fixtures.screen("eg_preview_turned")
        self.assertFalse(es.bar(screen)["valid"])
        before = es.cubes(fixtures.screen("eg_grid_removed"))
        found = es.cubes(screen)
        self.assertEqual(sorted(cell for cell in found if cell not in before), [(0, 0), (0, 1), (0, 2), (1, 0)])
        self.assertEqual(sorted(cell for cell, kind in found.items() if kind == "red"), [(0, 0), (1, 0)])

    def test_moved_valid(self):
        screen = fixtures.screen("eg_preview_valid")
        found = es.bar(screen)
        self.assertTrue(found["valid"])
        before = es.cubes(fixtures.screen("eg_grid_removed"))
        self.assertEqual(sorted(cell for cell in es.cubes(screen) if cell not in before),
                         [(0, 1), (0, 2), (0, 3), (1, 1)])

    def test_no_bar_without_a_preview(self):
        for name in ("eg_grid_removed", "eg_grid_atk", "eg_popup_locked", "eg_cards_relocked"):
            self.assertIsNone(es.bar(fixtures.screen(name)))

    def test_the_grid_before_and_after(self):
        atk = es.grid(fixtures.screen("eg_grid_atk"), 5)
        self.assertEqual(sorted(atk["pieces"]), [[(0, 1), (0, 2), (0, 3), (1, 1)], [(0, 4), (1, 2), (1, 3), (1, 4)],
                                                 [(2, 2), (2, 3), (2, 4), (3, 2)], [(3, 3), (4, 1), (4, 2), (4, 3)]])
        removed = es.grid(fixtures.screen("eg_grid_removed"), 5)
        self.assertEqual([removed["cells"][cell] for cell in [(0, 1), (0, 2), (0, 3), (1, 1)]], ["empty"] * 4)
        self.assertEqual(len(removed["pieces"]), 3)

    def test_hold_point(self):
        # Reviewed l-drop-pivot: the endpoint targets the lower-left
        # bounding anchor, with the observed .7 row lift.
        x, y = es.hold_point([(-1, 1), (0, 1), (1, 1), (1, 2)])
        self.assertAlmostEqual(x, 0.3848958333333333)
        self.assertAlmostEqual(y, 0.35538461538461535)


class LiveEcstasyInventory(unittest.TestCase):
    def test_all_eight_cards_and_second_j_level_50(self):
        for width, height in ((480, 1040), (720, 1560)):
            with self.subTest(width=width):
                shot = resized(fixtures.screen("eg_ecstasy_cards"), width, height)
                cards = es.cards(shot, TABLE["shapes"])
                self.assertEqual([card["index"] for card in cards], list(range(8)))
                self.assertEqual([card["shape"] for card in cards], ["L", "J", "L", "I", "I", "I", "I", "L"])
                self.assertEqual([card["level"] for card in cards], [45, 50, 45, 47, 47, 49, 49, 46])
                self.assertEqual([card["locked"] for card in cards], [True] * 8)
                self.assertEqual([card["placed"] for card in cards], [False, False, False, True, True, True, True, False])
                self.assertEqual(cards[1]["cells"], [(0, 1), (1, 1), (2, 0), (2, 1)])
                self.assertEqual(len(es.crystals(shot, 1)), 4)

    def test_o_card_with_a_link_glint_and_level_58(self):
        # 2026-11-27: card #6 (an O) read a fifth crystal from a glint on a
        # link, and its wide-stroke 8 as a 0; Gear and Gold farming blocked.
        for width, height in ((480, 1040), (720, 1560)):
            with self.subTest(width=width):
                shot = resized(fixtures.screen("eg_ecstasy_o_cards"), width, height)
                cards = es.cards(shot, TABLE["shapes"])
                self.assertEqual([card["shape"] for card in cards], ["L", "L", "I", "I", "L", "O", "I", "I"])
                self.assertEqual([card["level"] for card in cards], [58, 56, 55, 57, 56, 58, 55, 55])
                self.assertEqual([card["locked"] for card in cards], [True] * 8)
                self.assertEqual(len(es.crystals(shot, 5)), 4)


    def test_an_orange_o_card_reads_from_its_bars(self):
        # 2026-12-05: Transition's fifth card, an orange O Lv.62 drawn as dim
        # pyramids joined by bright bars, read as nothing; every stage
        # change stopped on « piece(s) unreadable: #5 » all night.
        for width, height in ((480, 1040), (720, 1560)):
            with self.subTest(width=width):
                shot = resized(fixtures.screen("eg_orange_o_cards"), width, height)
                cards = es.cards(shot, TABLE["shapes"])
                self.assertEqual([card["shape"] for card in cards], ["L", "I", "O", "L", "O", "I", "I", "L"])
                self.assertEqual([card["level"] for card in cards], [60, 59, 60, 62, 62, 60, 59, 59])
                self.assertEqual([card["locked"] for card in cards], [True] * 8)
                self.assertEqual([card["placed"] for card in cards],
                                 [False, True, False, True, False, True, True, False])


if __name__ == "__main__":
    unittest.main()
