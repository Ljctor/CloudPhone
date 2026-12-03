"""The readers on crops of real captures (fixtures/: the region banner,
stage rows, battle stage names, the unfolded controls, Battle settings'
title and presets, the sign-in screen's two buttons, the battle
screen's emerald, mana bar and menu labels under the « Better Soul Weapon »
toast; never a full screen, nothing with the account's name),
each pasted back where it was on an empty 480x1040 screen, and the pixel
font's confusion matrix on the texts they hold.
Run: python3 -m unittest test_fixtures"""

import collections
import importlib.util
import json
import os
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
FIXTURES = os.path.join(HERE, "fixtures")


def load(name):
    spec = importlib.util.spec_from_file_location(f"slayer_legend_{name}", os.path.join(HERE, f"{name}.py"))
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


font = load("pixel_font")
select = load("stage_select")
controls = load("battle_controls")
stage = load("stage")
screens = load("screens")
with open(os.path.join(HERE, "stages.json"), encoding="utf-8") as f:
    NAMES = select.regions(json.load(f))
GIANT = NAMES.index("Giant's Glass")
# The text each crop holds, and how it is read (channel, level).
TEXTS = {
    "title_select_region": ("Select Region", max, None),
    "banner_giants_glass": ("Giant's Glass", max, None),
    "row_913": ("Giant's Glass XIII", max, None),
    "row_914": ("Giant's Glass XIV", max, None),
    "row_915": ("Giant's Glass XV", max, None),
    "row_918": ("Giant's Glass XVIII", max, None),
    "row_919": ("Giant's Glass XIX", max, None),
    "row_920": ("Giant's Glass XX", max, None),
    "battle_name_920": ("Giant's Glass XX", min, select.WHITE_TEXT),
    "battle_name_920_b": ("Giant's Glass XX", min, select.WHITE_TEXT),
    "settings_title": ("Battle settings", max, None),
}


def crop(name):
    """(screen width, height, left, top, width, height, rgb bytes)."""
    with open(os.path.join(FIXTURES, f"{name}.txt"), encoding="ascii") as f:
        lines = [line.strip() for line in f if not line.startswith("#")]
    sw, sh, x, y, w, h = map(int, lines[0].split())
    return sw, sh, x, y, w, h, b"".join(bytes.fromhex(row) for row in lines[1:1 + h])


def screen(*names, colour=(20, 16, 14)):
    """An empty screen with the crops pasted back where they were."""
    sw, sh = crop(names[0])[:2]
    pixels = bytearray(bytes(colour) * (sw * sh))
    for name in names:
        _, _, x, y, w, h, data = crop(name)
        for row in range(h):
            start = ((y + row) * sw + x) * 3
            pixels[start:start + w * 3] = data[row * w * 3:(row + 1) * w * 3]
    return (sw, sh, bytes(pixels))


def area_of(name):
    sw, sh, x, y, w, h, _ = crop(name)
    return (x / sw, y / sh, (x + w) / sw, (y + h) / sh)


def glyphs(name):
    """[(truth, read)] glyph by glyph, when the cut gives as many glyphs as
    the text has characters; else None."""
    truth, channel, level = TEXTS[name]
    shot = screen(name)
    marks = font.ink(font.crop(shot, area_of(name), channel), level)
    found = font.lines(marks)
    if not found:
        return None
    top, bottom = max(found, key=lambda line: line[1] - line[0])
    read = [char for word in font.read_line(marks, top, bottom) for char, _, _ in word]
    chars = truth.replace(" ", "")
    return list(zip(chars, read)) if len(read) == len(chars) else None


class Readings(unittest.TestCase):
    def test_native_frozen_fog_region_and_navigation_row(self):
        shot = screen("title_select_region", "region_frozen_fog_banner_480",
                      "region_frozen_fog_row_1021_480", "region_frozen_fog_move_1021_480")
        view = select.view(shot, NAMES)
        self.assertEqual(view['region'], 51)
        self.assertEqual([row['stage'] for row in view['rows']], [1021])
        self.assertIsNotNone(view['rows'][0]['move'])
        self.assertFalse(select.popup(screen('region_frozen_fog_banner_480')))

    def test_native_hill_of_memory_banner_and_rows(self):
        # Live capture 2026-11-21: the banner's H and M did not read, so the
        # arrow from Frozen Fog Forest stopped every stage change to 1061.
        banner = ("title_select_region", "region_hill_of_memory_banner_480")
        self.assertEqual(select.banner(screen(*banner), NAMES), 52)
        view = select.view(screen(*banner, "region_hill_of_memory_row_1049_480",
                                  "region_hill_of_memory_row_1050_480", "region_hill_of_memory_move_1049_480"), NAMES)
        self.assertEqual((view["region"], view["region_from"]), (52, "banner"))
        self.assertEqual([row["stage"] for row in view["rows"]], [1049, 1050])
        self.assertIsNotNone(view["rows"][0]["move"])

    def test_rows_name_the_region_when_the_banner_does_not_read(self):
        rows = ("region_hill_of_memory_row_1049_480", "region_hill_of_memory_row_1050_480")
        view = select.view(screen("title_select_region", *rows), NAMES)
        self.assertEqual((view["region"], view["region_from"]), (52, "rows"))
        # One row alone, or rows of two regions, name none.
        self.assertIsNone(select.view(screen("title_select_region", rows[0]), NAMES)["region"])
        mixed = select.view(screen("title_select_region", "region_frozen_fog_row_1029_480", rows[1]), NAMES)
        self.assertIsNone(mixed["region"])
        self.assertEqual([row["stage"] for row in mixed["rows"]], [1029, 1050])

    def test_title_and_banner(self):
        shot = screen("title_select_region", "banner_giants_glass")
        self.assertTrue(select.popup(shot))
        self.assertEqual(select.banner(shot, NAMES), GIANT)

    def test_rows(self):
        for name in ("row_913", "row_914", "row_915", "row_918", "row_919", "row_920"):
            shot = screen(name)
            lines = [text for text, _, _ in font.read(shot, area_of(name))]
            words = lines[0].split(" ")
            self.assertEqual(font.roman(words[-1]) + GIANT * 20, int(name[-3:]), lines)
            self.assertEqual(select.which(" ".join(words[:-1]), NAMES), GIANT, lines)

    def test_battle_stage_name(self):
        for name in ("battle_name_920", "battle_name_920_b"):
            self.assertEqual(select.battle_stage(screen(name), NAMES), 920, name)

    def test_a_long_heading_keeps_its_numeral(self):
        # Real 2026-11-30: « Frozen Fog Forest IX » (1029). 2026-12-03 the
        # heading of 1039 (XIX) ran past the box: its numeral was cut. The
        # XIX heading is assembled from this capture's own glyphs (I at
        # x 300-303, X at 305-312), centred like the game's.
        shot = screen("battle_name_1029_480")
        self.assertEqual(select.battle_stage(shot, NAMES), 1029)
        width, height, pixels = shot
        out = bytearray(pixels)

        def column(x, y):
            i = (y * width + x) * 3
            return pixels[i:i + 3]
        for y in range(60, 95):
            for x in range(160, 326):
                out[(y * width + x) * 3:(y * width + x) * 3 + 3] = column(155, y)
            for x in range(168, 295):
                out[(y * width + x - 5) * 3:(y * width + x - 5) * 3 + 3] = column(x, y)
            for start, (a, b) in ((296, (305, 313)), (305, (300, 304)), (310, (305, 313))):
                for k, x in enumerate(range(a, b)):
                    out[(y * width + start + k) * 3:(y * width + start + k) * 3 + 3] = column(x, y)
        self.assertEqual(select.battle_stage((width, height, bytes(out)), NAMES), 1039)
        # The real 1039 heading after Move (2026-12-03, read as nothing).
        self.assertEqual(select.battle_stage(screen("battle_name_1039_480"), NAMES), 1039)

    def test_battle_stage_name_at_larger_capture_sizes(self):
        for name in ("battle_name_970_720", "battle_name_970_960"):
            shot = screen(name)
            self.assertEqual(select.battle_stage(shot, NAMES), 970, name)
            # A relaxed match must still reject a name when two regions fit.
            self.assertIsNone(select.battle_stage(shot, NAMES + ["Land of Prophecy"]), name)

    def test_unfolded_controls(self):
        self.assertEqual(controls.badge(screen("controls_iii_auto_on")), "III")
        self.assertEqual(controls.badge(screen("controls_iv")), "IV")
        for name in ("controls_iii_auto_on", "controls_iv"):
            shot = screen(name)
            self.assertTrue(controls.auto_label(shot), name)
            self.assertEqual(controls.controls(shot), "unfolded", name)

    def test_a_flash_behind_the_badge_is_not_a_stroke(self):
        # 2026-11-29: a fight flash at 205 beside the numeral made III
        # unreadable (and flip with IV): Gear Farming's preset check failed.
        self.assertEqual(controls.badge(screen("controls_iii_flash_480")), "III")

    def test_actual_android_volume_bar_is_not_a_game_badge(self):
        from test_screen_model import scaled
        for width, height in ((360, 780), (480, 1040), (720, 1560)):
            negative = scaled(screen("controls_android_volume_480"), width, height)
            self.assertIsNone(controls.badge(negative))
            self.assertFalse(controls.unfolded_now(negative))
            self.assertIsNone(controls.controls(negative))
            for name, expected in (("controls_iii_auto_on", "III"), ("controls_iv", "IV"),
                                   ("controls_iv_live_480", "IV")):
                positive = scaled(screen(name), width, height)
                self.assertEqual(controls.badge(positive), expected, (name, width))
                self.assertTrue(controls.unfolded_now(positive))

    def test_taps_land_on_the_unfolded_controls(self):
        """The second tap of the unfold call, checked on the unfolded
        capture: the badge's tap on its numeral; and the folded arrow's
        spot is on the AUTO tile once unfolded (why the controls must read
        folded before the arrow is tapped)."""
        sw, sh, data = screen("controls_iii_auto_on")

        def pixel(point):
            i = (int(point[1] * sh) * sw + int(point[0] * sw)) * 3
            return data[i:i + 3]

        white = [(x, y) for y in range(int(0.395 * sh), int(0.42 * sh)) for x in range(int(0.94 * sw), sw)
                 if min(data[(y * sw + x) * 3:(y * sw + x) * 3 + 3]) > 200]
        xs, ys = [x for x, _ in white], [y for _, y in white]
        bx, by = controls.BADGE_TAP[0] * sw, controls.BADGE_TAP[1] * sh
        self.assertTrue(min(xs) <= bx <= max(xs) and min(ys) <= by <= max(ys), (min(xs), max(xs), min(ys), max(ys)))
        r, g, b = pixel(controls.ARROW_TAP)
        self.assertTrue(max(r, g, b) - min(r, g, b) < 20 and max(r, g, b) > 150, (r, g, b))

    def test_battle_settings(self):
        shot = screen("settings_title", "settings_presets_iii")
        self.assertTrue(controls.settings_open(shot))
        self.assertEqual(controls.selected(shot), "III")

    def test_native_battle_settings_with_dimmed_battle(self):
        shot = screen("settings_live_header", "settings_live_presets_ii", "settings_live_close")
        self.assertTrue(controls.settings_open(shot))
        self.assertEqual(controls.selected(shot), "II")


class ProgressBar(unittest.TestCase):
    """The stage progress bar under the stage's name (stage.progress), on
    crops of a real series (stage 920, a look every 15 s)."""

    def test_its_states(self):
        self.assertEqual(stage.progress(screen("bar_empty")), 0.0)
        self.assertAlmostEqual(stage.progress(screen("bar_partial")), 122 / 214)
        self.assertEqual(stage.progress(screen("bar_full")), 1.0)
        # A white flash frame draws it grey: unread, never 0.
        self.assertIsNone(stage.progress(screen("bar_flash")))

    def test_nothing_drawn_is_unread(self):
        self.assertIsNone(stage.progress(screen("row_920")))

    def test_native_bright_battle_palette(self):
        self.assertEqual(stage.progress(screen("bar_bright_empty_480")), 0.0)
        self.assertAlmostEqual(stage.progress(screen("bar_bright_partial_480")), 166 / 214)

    def test_on_the_parking_screen(self):
        # The Soul Weapon screen open below (a real series, stage 920):
        # the bar is drawn the same, its flash unread too.
        self.assertEqual(stage.progress(screen("bar_parked_empty")), 0.0)
        self.assertAlmostEqual(stage.progress(screen("bar_parked_partial")), 155 / 214)
        self.assertEqual(stage.progress(screen("bar_parked_full")), 1.0)
        self.assertIsNone(stage.progress(screen("bar_parked_flash")))


class SignIn(unittest.TestCase):
    def test_the_two_buttons_are_the_sign_in_screen(self):
        # On the game's dark background (its gate, behind the buttons).
        self.assertEqual(screens.classify(screen("sign_in_buttons", colour=(90, 60, 35))), "sign_in")
        self.assertEqual(screens.classify(screen("sign_in_buttons")), "sign_in")

    def test_the_google_tap_lands_on_googles_button(self):
        _, _, x, y, w, h, data = crop("sign_in_buttons")
        tx, ty = round(screens.SIGN_IN_GOOGLE_TAP[0] * 480) - x, round(screens.SIGN_IN_GOOGLE_TAP[1] * 1040) - y
        # The button's light grey (or its grey text) around the point.
        pixel = data[(ty * w + tx) * 3:(ty * w + tx) * 3 + 3]
        self.assertTrue(min(pixel) > 100, pixel)
        self.assertTrue(screens.SIGN_IN_GOOGLE[1] < screens.SIGN_IN_GOOGLE_TAP[1] < screens.SIGN_IN_GOOGLE[3])

    def test_one_button_alone_or_swapped_is_not(self):
        _, _, x, y, w, h, data = crop("sign_in_buttons")
        half = (screens.SIGN_IN_GAP[1] * 1040 - y)
        rows = [data[r * w * 3:(r + 1) * w * 3] for r in range(h)]
        top, bottom = rows[:int(half)], rows[int(half):]
        for kept in ([*top, *[bytes(w * 3)] * len(bottom)], [*[bytes(w * 3)] * len(top), *bottom]):
            pixels = bytearray(bytes((90, 60, 35)) * (480 * 1040))
            for r, row in enumerate(kept):
                start = ((y + r) * 480 + x) * 3
                pixels[start:start + w * 3] = row
            self.assertNotEqual(screens.classify((480, 1040, bytes(pixels))), "sign_in")

    def test_other_crops_are_not_the_sign_in_screen(self):
        for name in ("controls_iii_auto_on", "banner_giants_glass", "row_920"):
            self.assertNotEqual(screens.classify(screen(name)), "sign_in", name)


class BetterWeaponToast(unittest.TestCase):
    """The game's « Better Soul Weapon / Equip » toast over the battle
    screen (13:36 capture): a known overlay, never tapped, that leaves the
    screen a plain battle."""
    BATTLE = ("battle_emerald", "battle_mana_bar", "battle_menu_labels")

    def test_the_battle_under_the_toast_is_still_plain(self):
        shot = screen(*self.BATTLE, "toast_better_weapon")
        self.assertTrue(screens.plain_battle(shot))
        self.assertIsNone(screens.open_tab(shot), "no bottom panel open")
        self.assertTrue(screens.better_weapon_toast(shot))

    def test_no_toast_without_it(self):
        self.assertFalse(screens.better_weapon_toast(screen(*self.BATTLE)))
        self.assertFalse(screens.better_weapon_toast(screen(*self.BATTLE, colour=(230, 230, 230))))

    def test_its_area_is_forbidden_on_every_screen_it_shows_on(self):
        nav = load("nav")
        x, y = (0.71 + 1.0) / 2, (0.32 + 0.37) / 2
        for name in ("battle", "character_enhance", "skill", "equipment_weapon", "companion",
                     "adventure_map", "shop_summon"):
            refusal = nav.guard(name, "better_weapon_toast", x, y)
            self.assertIn("forbidden", refusal or "", name)


class Confusion(unittest.TestCase):
    def matrix(self):
        counts = collections.defaultdict(collections.Counter)
        uncut = []
        for name in TEXTS:
            pairs = glyphs(name)
            if pairs is None:
                uncut.append(name)
                continue
            for truth, read in pairs:
                counts[truth][read or "?"] += 1
        return counts, uncut

    def test_confusion_matrix(self):
        counts, uncut = self.matrix()
        wrong = {truth: dict(row) for truth, row in counts.items() if set(row) != {truth}}
        total = sum(sum(row.values()) for row in counts.values())
        right = sum(row[truth] for truth, row in counts.items())
        # The banner's letters touch: its cut may differ; so may a text with
        # a letter the font has not cut yet (Battle's B); the rest must not.
        cut = {key[0] for key in font.SOURCES}
        waiting = {name for name, (truth, _, _) in TEXTS.items() if set(truth) - {" "} - cut}
        self.assertLessEqual(set(uncut), {"banner_giants_glass"} | waiting, uncut)
        self.assertGreaterEqual(right / total, 0.95, wrong)
        # The numerals that name the stages are never confused.
        for numeral in "IVX":
            self.assertEqual(set(counts[numeral]), {numeral}, wrong)


if __name__ == "__main__":
    unittest.main()
