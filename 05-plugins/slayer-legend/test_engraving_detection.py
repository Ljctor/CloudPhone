"""Farming checks today's grid even when an older run left no pending marker."""
import copy
import unittest

import test_soul_weapon as sw
import test_equip_engraving as eq


class EngravingDetection(unittest.IsolatedAsyncioTestCase):
    def build(self, *, empty=True, saved=None):
        game = sw.vision_game(screen="soul", pieces={} if empty else None)
        ports, api, persisted = eq.EquipEngraving().build(game, saved)
        return game, ports, api, persisted

    async def test_boot_repairs_empty_grid_despite_historical_success_before_paused_preset(self):
        historical = {"engraving_recovery": {
            "weapon_id": sw.VISION_ID, "variant": "Gold-balanced", "verified": True,
            "required": False, "locks_verified": True, "completion_verified": True,
            "recipe": {"weapon_id": sw.VISION_ID, "name": "Gold-balanced",
                       "variant": copy.deepcopy(sw.VISION_VARIANTS["Gold-balanced"])}}}
        game, _, api, _ = self.build(saved=historical)
        self.assertTrue(api["soul_verification_needed"]("soul"))
        result = await api["farm"](920, "IV", "soul")
        self.assertEqual(result["failure_code"], "preset_action_paused")
        self.assertFalse(result["verified_setup"], "a good engraving does not certify the blocked preset")
        self.assertIn("engraving_recovery", result["timings"])
        self.assertNotIn("stage", result["timings"])
        eq.EquipEngraving().assert_ready(game, api)
        self.assertEqual(game.state["screen"], "soul")
        self.assertFalse(api["soul_verification_needed"]("soul"))

    async def test_a_failed_periodic_engraving_check_never_stops_the_stage(self):
        # 2026-12-04/05: one unreadable card stopped every stage change all
        # night (low stage farmed 10 h). The stage is changed anyway; the
        # setup still fails on the engraving after it.
        game, _, api, _ = self.build(empty=False)
        self.assertEqual((await api["soul_weapon"]("mpw18"))["result"], "done")
        game.now += 300
        self.assertTrue(api["soul_verification_needed"]("mpw18"))
        for card in game.state["engraving"]["cards"]:
            if card["index"] == 4:
                card["shape"] = None
        game.state.update(screen="battle", panel=None)
        result = await api["farm"](940, None, "mpw18")
        self.assertIn("stage", result["timings"], result)
        self.assertEqual(result["result"], "failed")
        self.assertFalse(result["verified_setup"])

    async def test_periodic_check_detects_and_repairs_empty_grid_without_user_input(self):
        game, _, api, _ = self.build()
        self.assertEqual((await api["soul_weapon"]("mpw18"))["result"], "done")
        self.assertFalse(api["soul_verification_needed"]("mpw18"))
        game.moves.clear()
        game.state["engraving"]["pieces"].clear()
        for card in game.state["engraving"]["cards"]:
            card["placed"] = False
        game.now += 299
        self.assertFalse(api["soul_verification_needed"]("mpw18"))
        game.now += 1
        self.assertTrue(api["soul_verification_needed"]("mpw18"))
        self.assertEqual((await api["soul_weapon"]("mpw18"))["result"], "done")
        self.assertEqual(game.moves[0], ("soul_weapon", "engraving"))
        self.assertNotIn(("soul_weapon", "equip"), game.moves)
        eq.EquipEngraving().assert_ready(game, api)

    async def test_user_input_invalidates_complete_proof_immediately(self):
        game, ports, api, _ = self.build()
        self.assertEqual((await api["soul_weapon"]("mpw18"))["result"], "done")
        self.assertFalse(api["soul_verification_needed"]("mpw18"))
        game.now += 1
        ports.last_input = lambda: {"wall": ports.clock.wall()}
        self.assertTrue(api["soul_verification_needed"]("mpw18"))

    async def test_periodic_healthy_grid_check_returns_to_parking_without_mutation(self):
        game, _, api, _ = self.build()
        self.assertEqual((await api["soul_weapon"]("soul"))["result"], "done")
        game.moves.clear()
        game.now += 300
        self.assertEqual((await api["soul_weapon"]("soul"))["result"], "done")
        self.assertEqual(game.moves, [("soul_weapon", "engraving"), ("soul_weapon_engraving", "close")])
        self.assertEqual(game.state["screen"], "soul")
        self.assertFalse(api["soul_verification_needed"]("soul"))

    async def test_paused_preset_from_battle_returns_to_soul_parking_without_full_success(self):
        game, _, api, _ = self.build()
        self.assertEqual((await api["soul_weapon"]("soul"))["result"], "done")
        game.state.update(screen="battle", panel=None)
        game.moves.clear()
        result = await api["farm"](920, "IV", "soul")
        self.assertEqual(result["failure_code"], "preset_action_paused")
        self.assertFalse(result["verified_setup"])
        self.assertNotIn("engraving_recovery", result["timings"], "fresh proof needs no extra grid visit")
        self.assertEqual(game.moves, [("battle", "menu_equipment"), ("equipment_weapon", "soul_weapon")])
        self.assertEqual(game.state["screen"], "soul")

    async def test_relaunch_invalidates_complete_proof_immediately(self):
        game, _, api, _ = self.build()
        self.assertEqual((await api["soul_weapon"]("mpw18"))["result"], "done")
        self.assertFalse(api["soul_verification_needed"]("mpw18"))
        game.now += 1
        self.assertIsNone(api["relaunched"]("soul"))
        self.assertTrue(api["soul_verification_needed"]("soul"))

    async def test_relaunch_retains_durable_pending_recipe_without_background_navigation(self):
        pending = {"engraving_recovery": {
            "weapon_id": sw.VISION_ID, "variant": "Gold-balanced", "verified": False,
            "required": True, "locks_verified": False, "completion_verified": False,
            "recipe": {"weapon_id": sw.VISION_ID, "name": "Gold-balanced",
                       "variant": copy.deepcopy(sw.VISION_VARIANTS["Gold-balanced"])}}}
        game, _, api, _ = self.build(saved=pending)
        before = copy.deepcopy(api["soul_weapon_state"]()["recovery"])
        self.assertIsNone(api["relaunched"]("soul"))
        self.assertEqual(api["soul_weapon_state"]()["recovery"], before)
        self.assertTrue(before["required"])
        self.assertEqual(game.moves, [])


if __name__ == "__main__":
    unittest.main()
