"""Reviewed Memory Tree landmarks, guarded exit and unchanged action prohibitions."""
import asyncio
import unittest
from unittest.mock import patch
import test_menu_recovery as recovery

screens, model, soul = recovery.screens, recovery.model, recovery.soul

class MemoryTree(unittest.TestCase):
    PARTS = ('memory_tree_title_480', 'memory_tree_level_label_480', 'memory_tree_close_480')

    def test_complete_identity_and_missing_landmarks(self):
        image = model.screen(*self.PARTS)
        self.assertTrue(screens.memory_tree(image))
        self.assertEqual(screens.look(image)['screen'], 'memory_tree')
        self.assertEqual(screens.classify(image), 'menu')
        for missing in self.PARTS:
            image = model.screen(*(part for part in self.PARTS if part != missing))
            self.assertFalse(screens.memory_tree(image), missing)
        self.assertFalse(screens.memory_tree(model.screen('latent_power_title_480')))
        for key in screens.REGISTRY:
            if key != 'memory_tree' and screens.REGISTRY[key].get('fixtures'):
                self.assertFalse(screens.memory_tree(model.made(key)), key)

    def test_the_level_label_moves_with_the_level_digits(self):
        # 2026-11-29: "Lv. 14" sat 10 px left of the calibrated "Lv. 9"
        # (right-aligned on the bar); the screen was unknown and farming
        # blocked. The label is searched along its row; nothing else moves.
        image = model.screen('memory_tree_title_480', 'memory_tree_level_label_lv14_480', 'memory_tree_close_480')
        self.assertTrue(screens.memory_tree(image))
        self.assertEqual(screens.look(image)['screen'], 'memory_tree')
        self.assertFalse(screens.memory_tree(model.screen('memory_tree_title_480', 'memory_tree_close_480')))

    def test_close_requires_identity_and_obtain_stays_forbidden(self):
        seen = {'look': {'screen': 'memory_tree', 'overlays': [], 'plain': False}}
        self.assertIsNone(soul.nav.guard('memory_tree', 'close', *screens.MEMORY_TREE_CLOSE, verified=True, seen=seen))
        self.assertIsNotNone(soul.nav.guard('memory_tree', 'close', *screens.MEMORY_TREE_CLOSE, seen=seen))
        self.assertIsNotNone(soul.nav.guard('memory_tree', 'close', *screens.MEMORY_TREE_CLOSE, verified=True, seen={'look': {'screen':'unknown'}}))
        self.assertIsNotNone(soul.nav.guard('memory_tree', 'obtain', .5, .93, verified=True, seen=seen))

    def game(self, destination):
        game = soul.Game(screen='memory_tree')
        apply = game.apply
        def changed(screen, move, point):
            apply(screen, move, point)
            if screen == 'memory_tree' and move == 'close':
                game.state['screen'] = destination
        game.apply = changed
        return game

    def build(self, game):
        original = soul.fake_screens()
        original.MEMORY_TREE_CLOSE = screens.MEMORY_TREE_CLOSE
        original.memory_tree = lambda image: image[2]['screen'] == 'memory_tree'
        old = original.look
        original.look = lambda image: {'screen':'memory_tree','overlays':[],'plain':False} if image[2]['screen']=='memory_tree' else old(image)
        with patch.object(soul, 'fake_screens', return_value=original):
            return soul.build(game)

    def test_farming_closes_once_then_rereads(self):
        game = self.game('battle')
        _, api = self.build(game)
        self.assertEqual(asyncio.run(api['back_to_battle']('soul'))['result'], 'done')
        self.assertEqual(game.moves[0], ('memory_tree','close'))
        self.assertEqual(len(game.moves), 3)

    def test_unknown_or_unchanged_destination_stops_after_one_close(self):
        for destination in ('unknown', 'memory_tree'):
            game = self.game(destination)
            _, api = self.build(game)
            self.assertEqual(asyncio.run(api['back_to_battle']('soul'))['result'], 'failed')
            self.assertEqual(game.moves, [('memory_tree','close')])

    def test_free_play_never_touched(self):
        game=self.game('battle')
        _, api=self.build(game)
        self.assertEqual(asyncio.run(api['back_to_battle']('free'))['result'], 'failed')
        self.assertEqual((game.moves,game.captures),([],0))

if __name__ == '__main__':
    unittest.main()
