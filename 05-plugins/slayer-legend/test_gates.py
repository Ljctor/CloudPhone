"""The gates on taps conditioned on a reading (05-plugins/AGENTS.md): such a
tap is real only once its reader has a crop of a real capture (fixtures/)
for every state it must tell apart, each with a green test. Until then the
gate stays closed: refused, with an error alert stating the fact.

Every gate is listed here with the fixtures it needs. An open gate missing
one of them fails this test (red, never skipped); a closed gate is fine.
Run: python3 -m unittest test_gates"""

import importlib.util
import os
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
FIXTURES = os.path.join(HERE, "fixtures")


def load(name):
    spec = importlib.util.spec_from_file_location(f"slayer_legend_gates_{name.replace('/', '_')}",
                                                  os.path.join(HERE, f"{name}.py"))
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


# (module, flag, the fixtures of every state its reading tells apart, the
# test reading them).
GATES = [
    ("minigame", "CALIBRATED", ["minigame_title_480", "minigame_start_480", "minigame_title_end_480", "minigame_confirm_480", "minigame_fire_dark_480", "minigame_fire_lit_480", "minigame_opp_wind_480", "minigame_opp_earth_480", "minigame_opp_water_480", "minigame_opp_fire_480", "guild_minigame_480", "adventure_title_480"], "test_minigame"),
    ("screens", "MEMORY_TREE_CALIBRATED", ["memory_tree_title_480", "memory_tree_level_label_480", "memory_tree_close_480", "latent_power_title_480"], "test_memory_tree"),
    ("battle_controls", "BADGE_CONTEXT_CALIBRATED", ["controls_iii_auto_on", "controls_iv",
        "controls_iv_live_480", "controls_android_volume_480"], "test_fixtures"),
    ("screens", "CHARACTER_GROWTH_CALIBRATED", ["character_growth_header", "character_enhance_header",
        "character_promotion_header_live_480", "character_close_tab_lit_480",
        "character_close_tab_unlit_480"], "test_menu_recovery"),
    ("screens", "LATENT_POWER_CALIBRATED", ["latent_power_title_480", "latent_power_description_480",
        "latent_power_close_480", "character_growth_header", "character_promotion_header_live_480",
        "eg_title", "sw_title"], "test_menu_recovery"),
    ("screens", "CHARACTER_PROMOTION_CALIBRATED", ["character_promotion_header_live_480",
        "character_close_tab_lit_480", "character_close_tab_unlit_480", "character_enhance_header",
        "character_growth_header"], "test_menu_recovery"),
    ("equipment_l3", "INSPECT_LEARNED", ["equipment_weapon_tabs_720", "equipment_inspect_card_720",
                                       "equipment_accessories_red_badge_480", "equipment_weapon_selected_neutral_480",
                                       "equipment_l3_weapon_tabs", "equipment_inspect_card_480",
                                       "weapon_detail_tabs_720", "weapon_detail_close_720",
                                       "growth_at_equipment_tabs_720"], "test_equipment_l3"),
    ("equipment_l3", "SCROLL_LEARNED", ["equipment_l3_weapon_tabs", "equipment_l3_accessories_tabs",
                                      "equipment_gap_weapon_first", "equipment_gap_weapon_scrolled",
                                      "equipment_gap_accessories_first", "equipment_gap_accessories_scrolled",
                                      "weapon_detail_tabs_720", "weapon_detail_close_720"], "test_equipment_l3"),
    ("soul_weapon", "TAG_LEARNED", ["sw_tag_equip", "sw_tag_unequip", "sw_tag_unequip_720",
                                   "sw_owned_relax_720", "sw_badge_owned_unequipped_red_720"], "test_soul_weapon"),
    ("soul_weapon", "BADGE_TELLS", ["sw_badge_red", "sw_badge_grey", "sw_badge_owned_grey"], "test_soul_weapon"),
    ("stage", "PROGRESS_CALIBRATED", ["bar_bright_empty_480", "bar_bright_partial_480", "bar_empty", "bar_partial", "bar_full", "bar_flash", "bar_parked_empty",
                                      "bar_parked_partial", "bar_parked_full", "bar_parked_flash"], "test_fixtures"),
    # Readings, not taps: full digits are read once a capture of them is a
    # fixture (the game's option on, the counters in full).
    ("gold", "FULL_DIGITS_CALIBRATED", ["gold_full"], "test_souls"),
    ("cube_native", "NATIVE_DIGITS_CALIBRATED", ["cube_balance_480_base", "cube_balance_480_changed",
        "cube_balance_480_zero_one", "cube_balance_480_five", "cube_balance_480_pair_a",
        "cube_balance_480_unseen", "cube_balance_480_pair_b"], "test_cube_native"),
    ("gold_native", "NATIVE_FULL_DIGITS_CALIBRATED", ["gold_native_480_bright", "gold_native_480_a",
        "gold_native_480_b", "gold_native_480_c", "gold_native_480_d", "gold_native_480_e",
        "gold_native_480_unseen_a", "gold_native_480_unseen_b", "gold_native_480_ambiguous"], "test_gold_native"),
    ("gold", "HIGH_RES_FULL_DIGITS_CALIBRATED", ["gold_full_mid", "gold_full_mid_joined", "gold_full_mid_fused",
                                                  "gold_full_mid_parked", "gold_full_mid_parked_b", "gold_full_hi"],
     "test_souls"),
    ("soul_native", "NATIVE_DIGITS_CALIBRATED", ["souls_native_480_b", "souls_native_480_c", "souls_native_480_e", "souls_native_480_unseen", "souls_native_480_changed"], "test_soul_native"),
    ("soul_counters", "FULL_DIGITS_CALIBRATED", ["souls_full"], "test_souls"),
    ("soul_counters", "HIGH_RES_FULL_DIGITS_CALIBRATED", ["souls_full_mid"], "test_souls"),
    ("engraving_screen", "PADLOCK_LEARNED", ["eg_cards_unlocked", "eg_cards_relocked"], "test_engraving_screen"),
    ("engraving_screen", "POPUP_LEARNED", ["eg_popup_locked", "eg_popup_unlocked", "eg_cards_relocked"],
     "test_engraving_screen"),
    ("engraving_screen", "PREVIEW_LEARNED", ["eg_preview_base", "eg_preview_turned", "eg_preview_valid",
        "eg_grid_removed", "eg_relax_preview_t-rotate-1-after", "eg_relax_preview_t-rotate-2-before",
        "eg_relax_preview_t-move-naive-before", "eg_relax_preview_t-move-naive-after"], "test_engraving_screen"),
    ("features/engraving_setup_rules", "ROTATION_PIVOTS", ["eg_relax_preview_t-rotate-1-after",
        "eg_relax_preview_l-drop-pivot-after", "eg_relax_preview_l-rotate-1-before", "eg_relax_preview_l-rotate-1-after",
        "eg_relax_preview_i-drop-after", "eg_relax_preview_i-rotate-1-after"], "test_engraving_geometry"),

]


GATES += [
    ("resource_balances", "STONES_BALANCE_CALIBRATED",
     ["resource_stones_a", "resource_stones_b", "resource_stones_c",
      "resource_stones_d", "resource_stones_e", "resource_stones_f"], "test_resource_balances"),
    ("resource_balances", "FEATHER_BALANCE_CALIBRATED",
     ["resource_feather_white", "resource_feather_white_title",
      "resource_feather_green", "resource_feather_green_title",
      "resource_feather_purple", "resource_feather_purple_title"], "test_resource_balances"),
]


class Gates(unittest.TestCase):
    def test_an_open_gate_has_all_its_fixtures(self):
        for module, flag, fixtures, test in GATES:
            with self.subTest(gate=flag):
                is_open = getattr(load(module), flag)
                missing = [name for name in fixtures if not os.path.exists(os.path.join(FIXTURES, f"{name}.txt"))]
                if is_open:
                    self.assertEqual(missing, [], f"{module}.{flag} is open without fixtures {missing}")
                    with open(os.path.join(HERE, f"{test}.py"), encoding="utf-8") as f:
                        source = f.read()
                    for name in fixtures:
                        self.assertTrue(repr(name) in source or f'"{name}"' in source,
                                        f"{name} is read by no test of {test}")

    def test_every_gate_is_listed(self):
        # A new *_LEARNED / *_TELLS / *_CALIBRATED flag must be listed above.
        listed = {(module, flag) for module, flag, _, _ in GATES}
        found = set()
        for folder in (HERE, os.path.join(HERE, "features")):
            for name in os.listdir(folder):
                if not name.endswith(".py") or name.startswith("test_"):
                    continue
                module = os.path.relpath(os.path.join(folder, name[:-3]), HERE)
                with open(os.path.join(folder, name), encoding="utf-8") as f:
                    for line in f:
                        head = line.split("=")[0].strip()
                        if "=" in line and not line.startswith(" ") and head.isupper() and "_NOT_" not in head and \
                                head.endswith(("_LEARNED", "_TELLS", "_CALIBRATED")):
                            found.add((module, head))
        self.assertEqual(found - listed, set())


if __name__ == "__main__":
    unittest.main()
