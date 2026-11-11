"""Real Latent Power/Promotion readings and bounded, guarded menu recovery."""
import asyncio
import unittest
from unittest.mock import patch

import test_screen_model as model
import test_soul_weapon as soul

screens = model.screens


class PromotionReader(unittest.TestCase):
    def test_real_selected_promotion_and_lit_character_tab(self):
        shot = model.screen('battle_emerald', 'character_promotion_header_live_480', 'character_close_tab_lit_480')
        for size in ((480, 1040), (720, 1560)):
            seen = model.scaled(shot, *size)
            self.assertTrue(screens.character_promotion(seen))
            self.assertIn('character_promotion', screens.look(seen)['overlays'])

    def test_other_character_tabs_and_unlit_tab_never_authorize_close(self):
        for header in ('character_enhance_header', 'character_growth_header'):
            self.assertFalse(screens.character_promotion(model.screen(
                'battle_emerald', header, 'character_close_tab_lit_480')))
        self.assertFalse(screens.character_promotion(model.screen(
            'battle_emerald', 'character_promotion_header_live_480', 'character_close_tab_unlit_480')))
        self.assertFalse(screens.character_promotion(model.screen('battle_emerald', 'character_close_tab_lit_480')))

    def test_close_guard_requires_the_specific_panel_and_active_tab(self):
        seen = {'look': {'screen': 'battle', 'plain': False, 'overlays': ['panel', 'character_promotion']},
                'combat_visible': True, 'active_tab': 'character_promotion'}
        self.assertIsNone(soul.nav.guard('character_promotion', 'close_tab', .073, .966, verified=True, seen=seen))
        self.assertIn('active bottom tab', soul.nav.guard('character_promotion', 'close_tab', .073, .966,
                      verified=True, seen={**seen, 'active_tab': 'character_enhance'}))
        self.assertIn('recognised overlay', soul.nav.guard('character_promotion', 'close_tab', .073, .966,
                      verified=True, seen={**seen, 'look': {**seen['look'], 'overlays': ['panel']}}))


class EnhanceReader(unittest.TestCase):
    def test_existing_real_header_and_lit_tab_identify_enhance_only(self):
        shot = model.screen('battle_emerald', 'character_enhance_header', 'character_close_tab_lit_480')
        for size in ((360, 780), (480, 1040), (720, 1560)):
            seen = model.scaled(shot, *size)
            self.assertTrue(screens.character_enhance(seen))
            overlays = screens.look(seen)['overlays']
            self.assertIn('character_enhance', overlays)
            self.assertNotIn('character_growth', overlays)
            self.assertNotIn('character_promotion', overlays)

    def test_other_headers_unlit_and_incomplete_evidence_refuse(self):
        for header in ('character_growth_header', 'character_promotion_header_live_480'):
            self.assertFalse(screens.character_enhance(model.screen(
                'battle_emerald', header, 'character_close_tab_lit_480')))
        self.assertFalse(screens.character_enhance(model.screen(
            'battle_emerald', 'character_enhance_header', 'character_close_tab_unlit_480')))
        self.assertFalse(screens.character_enhance(model.screen('battle_emerald', 'character_close_tab_lit_480')))
        for key in model.REGISTERED:
            if key != 'character_enhance':
                self.assertFalse(screens.character_enhance(model.made(key)), key)

    def test_close_guard_requires_specific_overlay_lit_tab_and_reduced_battle(self):
        seen = {'look': {'screen': 'battle', 'plain': False, 'overlays': ['panel', 'character_enhance']},
                'combat_visible': True, 'active_tab': 'character_enhance'}
        self.assertIsNone(soul.nav.guard('character_enhance', 'close_tab', .073, .966, verified=True, seen=seen))
        for bad in (None, dict(seen, active_tab='character_growth'), dict(seen, combat_visible=False),
                    dict(seen, look={'screen':'battle','plain':False,'overlays':['panel']}),
                    dict(seen, look={'screen':'battle','plain':False,'overlays':['panel','character_enhance','character_growth']})):
            self.assertIsNotNone(soul.nav.guard('character_enhance', 'close_tab', .073, .966, verified=True, seen=bad))
        self.assertIsNotNone(soul.nav.guard('character_enhance', 'close_tab', .073, .966, seen=seen))
        move = next(m for m in soul.nav.connections('character_enhance') if m['id']=='close_tab')
        self.assertTrue(move['assumed'], 'First direct Enhance close-tab return awaits supervised gameplay')


class EnhanceRecovery(unittest.TestCase):
    def test_enhance_closes_once_then_parks_without_changing_weapon(self):
        for mode in ('mpw4', 'mpw18', 'soul'):
            game = soul.Game(screen='enhance')
            before = (game.state['equipped'], game.state['selected'])
            _, api = build(game)
            answer = asyncio.run(api['back_to_battle'](mode))
            self.assertEqual(answer['result'], 'done')
            self.assertEqual(game.moves, [('character_enhance','close_tab'),('battle','menu_equipment'),
                                          ('equipment_weapon','soul_weapon')])
            self.assertEqual((game.state['equipped'],game.state['selected']), before)
            self.assertEqual(game.leases, [('stage_change','farm '+mode)])
            self.assertNotIn('verified_setup',answer)

    def test_double_character_identity_is_not_a_recoverable_menu_and_never_taps(self):
        game = soul.Game(screen='enhance', ambiguous_character=True)
        _, api = build(game)
        self.assertFalse(api['menu_recoverable'](game.snapshot()))
        self.assertEqual(asyncio.run(api['back_to_battle']('mpw4'))['result'], 'failed')
        self.assertEqual(game.moves, [])

    def test_unknown_character_still_sends_no_gesture(self):
        game = soul.Game(screen='unrecognised_enhance')
        _, api = build(game)
        self.assertFalse(api['menu_recoverable'](game.snapshot()))
        self.assertEqual(asyncio.run(api['back_to_battle']('mpw4'))['result'], 'failed')
        self.assertEqual(game.moves, [])

    def test_failed_close_is_never_repeated(self):
        game = soul.Game(screen='enhance')
        game.apply = lambda *args: None
        _, api = build(game)
        self.assertEqual(asyncio.run(api['back_to_battle']('mpw4'))['result'], 'failed')
        self.assertEqual(game.moves, [('character_enhance','close_tab')])
        self.assertLessEqual(game.now,10.25)


class GrowthReader(unittest.TestCase):
    def test_real_selected_growth_and_lit_character_tab(self):
        shot = model.screen('battle_emerald', 'character_growth_header', 'character_close_tab_lit_480')
        for size in ((360, 780), (480, 1040), (720, 1560)):
            seen = model.scaled(shot, *size)
            self.assertTrue(screens.character_growth(seen))
            overlays = screens.look(seen)['overlays']
            self.assertIn('character_growth', overlays)
            self.assertNotIn('character_enhance', overlays)
            self.assertNotIn('character_promotion', overlays)

    def test_other_headers_unknown_and_unlit_tab_refuse_growth_close(self):
        for header in ('character_enhance_header', 'character_promotion_header_live_480'):
            self.assertFalse(screens.character_growth(model.screen(
                'battle_emerald', header, 'character_close_tab_lit_480')))
        self.assertFalse(screens.character_growth(model.screen(
            'battle_emerald', 'character_growth_header', 'character_close_tab_unlit_480')))
        self.assertFalse(screens.character_growth(model.screen('battle_emerald', 'character_close_tab_lit_480')))
        for key in model.REGISTERED:
            if key != 'character_growth':
                self.assertFalse(screens.character_growth(model.made(key)), key)

    def test_guard_requires_specific_identity_lit_tab_and_visible_battle(self):
        seen = {'look': {'screen': 'battle', 'plain': False, 'overlays': ['panel', 'character_growth']},
                'combat_visible': True, 'active_tab': 'character_growth'}
        self.assertIsNone(soul.nav.guard('character_growth', 'close_tab', .073, .966, verified=True, seen=seen))
        for bad in (None, dict(seen, active_tab='character_enhance'), dict(seen, combat_visible=False),
                    dict(seen, look={'screen': 'battle', 'plain': False, 'overlays': ['panel']})):
            self.assertIsNotNone(soul.nav.guard('character_growth', 'close_tab', .073, .966, verified=True, seen=bad))
        self.assertIsNotNone(soul.nav.guard('character_growth', 'close_tab', .073, .966, seen=seen))
        move = next(move for move in soul.nav.connections('character_growth') if move['id'] == 'close_tab')
        self.assertFalse(move['assumed'], 'The close-tab return has supervised gameplay evidence')


class GrowthRecovery(unittest.TestCase):
    def test_fast_menu_capability_excludes_unrecognised_and_other_screens(self):
        for name in ('enhance', 'growth', 'promotion', 'latent_power', 'unknown', 'battle', 'equipment', 'soul'):
            game = soul.Game(screen=name)
            _, api = build(game)
            self.assertEqual(api['menu_recoverable'](game.snapshot()),
                             name in ('enhance', 'growth', 'promotion', 'latent_power'))
            expected = {'enhance': 'character_enhance', 'growth': 'character_growth',
                        'promotion': 'character_promotion', 'latent_power': 'latent_power'}
            self.assertEqual(api['menu_recovery_key'](game.snapshot()), expected.get(name))


    def test_growth_closes_once_then_parks_without_changing_equipment(self):
        for mode in ('mpw4', 'mpw18', 'soul'):
            game = soul.Game(screen='growth')
            before = (game.state['equipped'], game.state['selected'])
            _, api = build(game)
            answer = asyncio.run(api['back_to_battle'](mode))
            self.assertEqual(answer['result'], 'done')
            self.assertEqual(game.moves, [('character_growth', 'close_tab'), ('battle', 'menu_equipment'),
                                          ('equipment_weapon', 'soul_weapon')])
            self.assertEqual((game.state['equipped'], game.state['selected']), before)
            self.assertNotIn('verified_setup', answer)

    def test_latent_return_growth_is_reread_before_its_own_close(self):
        game = LatentPowerRecovery().game('growth')
        _, api = build(game)
        self.assertEqual(asyncio.run(api['back_to_battle']('soul'))['result'], 'done')
        self.assertEqual(game.moves, [('latent_power', 'close'), ('character_growth', 'close_tab'),
                                      ('battle', 'menu_equipment'), ('equipment_weapon', 'soul_weapon')])

    def test_failed_tab_close_never_repeats_and_never_parks(self):
        game = soul.Game(screen='growth')
        game.apply = lambda *args: None
        _, api = build(game)
        self.assertEqual(asyncio.run(api['back_to_battle']('mpw4'))['result'], 'failed')
        self.assertEqual(game.moves, [('character_growth', 'close_tab')])
        self.assertLessEqual(game.now, 10.25)

    def test_user_interruption_after_close_stops_before_parking(self):
        game = soul.Game(screen='growth')
        original = game.apply
        def apply(*args):
            original(*args)
            game.state['focused'] = False
        game.apply = apply
        _, api = build(game)
        asyncio.run(api['back_to_battle']('soul'))
        self.assertEqual(game.moves, [('character_growth', 'close_tab')])

    def test_free_mine_agent_never_capture_or_move(self):
        for mode in ('free', 'mine', 'agent'):
            game = soul.Game(screen='growth')
            _, api = build(game)
            self.assertEqual(asyncio.run(api['back_to_battle'](mode))['result'], 'failed')
            self.assertEqual((game.moves, game.captures), ([], 0))


class LatentPowerReader(unittest.TestCase):
    PARTS = ('latent_power_title_480', 'latent_power_description_480', 'latent_power_close_480')

    def test_complete_real_landmarks_scale_and_name_the_opaque_panel(self):
        for size in ((360, 780), (480, 1040), (720, 1560)):
            shot = model.scaled(model.screen(*self.PARTS, background=(12, 6, 3)), *size)
            self.assertTrue(screens.latent_power(shot))
            found = screens.look(shot)
            self.assertEqual(found['screen'], 'latent_power')
            self.assertEqual(found['battle_viewport']['size'], 'none')
            self.assertEqual(screens.classify(shot), 'menu')
            self.assertFalse(found['plain'])

    def test_each_missing_landmark_refuses_and_neighbours_stay_distinct(self):
        for missing in self.PARTS:
            shot = model.screen(*(name for name in self.PARTS if name != missing))
            self.assertFalse(screens.latent_power(shot), missing)
            self.assertNotEqual(screens.look(shot)['screen'], 'latent_power')
        for key in model.REGISTERED:
            if key != 'latent_power':
                self.assertFalse(screens.latent_power(model.made(key)), key)
        # Real Growth/Promotion headers plus a shared red X are insufficient.
        for header in ('character_growth_header', 'character_promotion_header_live_480', 'eg_title', 'sw_title'):
            self.assertFalse(screens.latent_power(model.screen(header, self.PARTS[-1])))

    def test_guard_requires_fresh_identity_and_refuses_every_control(self):
        seen = {'look': {'screen': 'latent_power', 'overlays': [], 'plain': False}}
        point = screens.LATENT_POWER_CLOSE
        self.assertIsNone(soul.nav.guard('latent_power', 'close', *point, verified=True, seen=seen))
        self.assertIsNotNone(soul.nav.guard('latent_power', 'close', *point, seen=seen))
        for bad in (None, {'look': {'screen': 'unknown'}}, {'look': {'screen': 'battle'}}):
            self.assertIsNotNone(soul.nav.guard('latent_power', 'close', *point, verified=True, seen=bad))
        self.assertIsNotNone(soul.nav.guard('latent_power', 'panel_controls', .5, .85, verified=True, seen=seen))
        self.assertIsNotNone(soul.nav.guard('latent_power', 'close', .5, .85, verified=True, seen=seen))
        self.assertEqual(soul.nav.connections('latent_power')[0]['to'], 'unknown')


class LatentPowerRecovery(unittest.TestCase):
    def game(self, destination='battle', after_close=None):
        game = soul.Game(screen='latent_power')
        original = game.apply
        def apply(screen, move, point):
            original(screen, move, point)
            if screen == 'latent_power' and move == 'close':
                game.state['screen'] = destination
                if after_close:
                    after_close(game)
        game.apply = apply
        return game

    def test_one_close_then_verified_battle_parks_under_existing_lease(self):
        for mode in ('mpw4', 'mpw18', 'soul'):
            game = self.game()
            before = (game.state['equipped'], game.state['selected'])
            _, api = build(game)
            answer = asyncio.run(api['back_to_battle'](mode))
            self.assertEqual(answer['result'], 'done')
            self.assertEqual(game.moves, [('latent_power', 'close'), ('battle', 'menu_equipment'),
                                          ('equipment_weapon', 'soul_weapon')])
            self.assertEqual((game.state['equipped'], game.state['selected']), before)
            self.assertEqual(game.leases, [('stage_change', 'farm '+mode)])
            self.assertNotIn('verified_setup', answer)

    def test_known_promotion_return_closes_only_its_calibrated_tab(self):
        game = self.game('promotion')
        _, api = build(game)
        self.assertEqual(asyncio.run(api['back_to_battle']('soul'))['result'], 'done')
        self.assertEqual(game.moves, [('latent_power', 'close'), ('character_promotion', 'close_tab'),
                                      ('battle', 'menu_equipment'), ('equipment_weapon', 'soul_weapon')])

    def test_falsely_lit_tab_on_unknown_return_cannot_authorize_a_second_tap(self):
        game = self.game('unrecognised_growth')
        original = soul.fake_screens()
        original.open_tab = lambda shot: (.073, 'character_enhance') if shot[2]['screen'] == 'unrecognised_growth' else None
        with patch.object(soul, 'fake_screens', return_value=original):
            _, api = build(game)
        self.assertEqual(asyncio.run(api['back_to_battle']('mpw4'))['result'], 'failed')
        self.assertEqual(game.moves, [('latent_power', 'close')])

    def test_unknown_destination_or_unchanged_panel_never_repeats_close(self):
        for destination in ('unknown', 'latent_power', 'unrecognised_growth'):
            game = self.game(destination)
            _, api = build(game)
            answer = asyncio.run(api['back_to_battle']('mpw4'))
            self.assertEqual(answer['result'], 'failed')
            self.assertEqual(game.moves, [('latent_power', 'close')])
            self.assertLessEqual(game.now, 10.25)

    def test_interruption_after_close_prevents_second_gesture(self):
        game = self.game(after_close=lambda game: game.state.update(focused=False))
        _, api = build(game)
        asyncio.run(api['back_to_battle']('mpw4'))
        self.assertEqual(game.moves, [('latent_power', 'close')])

    def test_free_agent_mine_never_even_capture(self):
        for mode in ('free', 'agent', 'mine'):
            game = self.game()
            _, api = build(game)
            self.assertEqual(asyncio.run(api['back_to_battle'](mode))['result'], 'failed')
            self.assertEqual((game.moves, game.captures), ([], 0))


def build(game):
    original = soul.fake_screens()
    original.LATENT_POWER_CLOSE = screens.LATENT_POWER_CLOSE
    original.latent_power = lambda shot: shot[2]["screen"] == "latent_power"
    original.character_enhance = lambda shot: shot[2]["screen"] == "enhance" or shot[2].get("ambiguous_character", False)
    original.character_growth = lambda shot: shot[2]["screen"] == "growth" or shot[2].get("ambiguous_character", False)
    original.character_promotion = lambda shot: shot[2]['screen'] == 'promotion'
    old_look = original.look
    original.look = lambda shot: ({'screen': 'battle', 'plain': False, 'overlays': ['panel', 'character_enhance', 'character_growth']}
                                 if shot[2].get('ambiguous_character') else
                                 {'screen': 'battle', 'plain': False, 'overlays': ['panel', 'character_enhance']}
                                 if shot[2]['screen'] == 'enhance' else
                                 {'screen': 'battle', 'plain': False, 'overlays': ['panel', 'character_promotion']}
                                 if shot[2]['screen'] == 'promotion' else
                                 {'screen': 'battle', 'plain': False, 'overlays': ['panel', 'character_growth']}
                                 if shot[2]['screen'] == 'growth' else
                                 {"screen": "latent_power", "overlays": [], "plain": False}
                                 if shot[2]['screen'] == 'latent_power' else old_look(shot))
    with patch.object(soul, 'fake_screens', return_value=original):
        return soul.build(game)


class EquipmentRecovery(unittest.TestCase):
    def build_equipment(self, game, recognised=True):
        original = soul.fake_screens()
        old_look = original.look
        def look(shot):
            seen = old_look(shot)
            if recognised and shot[2]['screen'] == 'equipment':
                seen['overlays'] = ['panel', 'equipment_weapon']
            return seen
        original.look = look
        with patch.object(soul, 'fake_screens', return_value=original):
            return soul.build(game)

    def test_accessories_returns_via_weapon_before_guarded_equipment_close(self):
        game = soul.Game(screen='accessories')
        apply = game.apply
        def changed(screen, move, point):
            apply(screen, move, point)
            if screen == 'equipment_accessories' and move == 'weapon':
                game.state['screen'] = 'equipment'
        game.apply = changed
        original = soul.fake_screens()
        old_look = original.look
        original.look = lambda shot: ({'screen':'battle', 'plain':False, 'overlays':['panel','equipment_accessories']}
            if shot[2]['screen']=='accessories' else dict(old_look(shot), overlays=['panel','equipment_weapon'])
            if shot[2]['screen']=='equipment' else old_look(shot))
        original.open_tab = lambda shot: (.41,'equipment_weapon') if shot[2]['screen'] in ('accessories','equipment') else None
        with patch.object(soul, 'fake_screens', return_value=original):
            _, api = soul.build(game)
        self.assertEqual(asyncio.run(api['back_to_battle']('mpw4'))['result'], 'done')
        self.assertEqual(game.moves[:2], [('equipment_accessories','weapon'), ('equipment_weapon','close_tab')])

    def test_real_equipment_landmarks_route_as_equipment_not_character(self):
        shot = model.screen(*screens.REGISTRY['equipment_weapon']['fixtures'], 'equipment_close_tab_lit_live_480')
        game = soul.Game()
        with patch.object(soul, 'fake_screens', return_value=screens):
            _, api = soul.build(game)
        self.assertEqual(screens.open_tab(shot), (.41, 'equipment_weapon'))
        self.assertFalse(any(getattr(screens, name)(shot) for name in ('character_enhance', 'character_growth', 'character_promotion')))
        self.assertEqual(api['menu_recovery_key'](shot), 'equipment_weapon')

    def test_recognised_equipment_dispatches_own_close_then_parks(self):
        game = soul.Game(screen='equipment')
        _, api = self.build_equipment(game)
        before = game.state['equipped'], game.state['selected']
        self.assertEqual(api['menu_recovery_key'](game.snapshot()), 'equipment_weapon')
        answer = asyncio.run(api['back_to_battle']('mpw4'))
        self.assertEqual(answer['result'], 'done', answer)
        self.assertEqual(game.moves, [('equipment_weapon','close_tab'),('battle','menu_equipment'),
                                      ('equipment_weapon','soul_weapon')])
        self.assertEqual((game.state['equipped'],game.state['selected']), before)
        self.assertEqual(game.leases, [('stage_change','farm mpw4')])
        self.assertNotIn('verified_setup', answer)

    def test_lit_equipment_without_specific_overlay_never_taps(self):
        game = soul.Game(screen='equipment')
        _, api = self.build_equipment(game, recognised=False)
        self.assertFalse(api['menu_recoverable'](game.snapshot()))
        self.assertEqual(asyncio.run(api['back_to_battle']('mpw4'))['result'], 'failed')
        self.assertEqual(game.moves, [])

    def test_no_effect_close_stops_without_repeating_or_parking(self):
        game = soul.Game(screen='equipment')
        game.apply = lambda *args: None
        _, api = self.build_equipment(game)
        self.assertEqual(asyncio.run(api['back_to_battle']('mpw4'))['result'], 'failed')
        self.assertEqual(game.moves, [('equipment_weapon','close_tab')])


class MenuRecovery(unittest.TestCase):
    def test_promotion_closes_once_then_parks_without_changing_loadout(self):
        game = soul.Game(screen='promotion')
        _, api = build(game)
        before = game.state['equipped']
        answer = asyncio.run(api['back_to_battle']('mpw4'))
        self.assertEqual(answer['result'], 'done')
        self.assertEqual(game.moves, [('character_promotion', 'close_tab'), ('battle', 'menu_equipment'),
                                      ('equipment_weapon', 'soul_weapon')])
        self.assertEqual((game.state['screen'], game.state['equipped']), ('soul', before))
        self.assertEqual(game.leases, [('stage_change', 'farm mpw4')])
        self.assertNotIn('verified_setup', answer, 'parking is not proof of a complete loadout setup')

    def test_unknown_panel_stops_without_any_tap(self):
        game = soul.Game(screen='unknown')
        _, api = build(game)
        self.assertEqual(asyncio.run(api['back_to_battle']('mpw4'))['result'], 'failed')
        self.assertEqual(game.moves, [])

    def test_already_parked_is_not_a_new_navigation(self):
        game = soul.Game(screen='soul')
        _, api = build(game)
        self.assertEqual(asyncio.run(api['back_to_battle']('mpw4'))['result'], 'done')
        self.assertEqual(game.moves, [])

    def test_failed_close_is_not_repeated_and_does_not_start_parking(self):
        game = soul.Game(screen='promotion')
        game.apply = lambda *args: None
        _, api = build(game)
        self.assertEqual(asyncio.run(api['back_to_battle']('mpw4'))['result'], 'failed')
        self.assertEqual(game.moves, [('character_promotion', 'close_tab')])
        self.assertLessEqual(game.now, 10.25)

    def test_free_play_and_mine_never_start_recovery(self):
        for mode in ('free', 'mine', 'agent'):
            game = soul.Game(screen='promotion')
            _, api = build(game)
            self.assertEqual(asyncio.run(api['back_to_battle'](mode))['result'], 'failed')
            self.assertEqual((game.moves, game.captures), ([], 0))

    def test_soul_farming_uses_the_same_existing_parking_capability(self):
        game = soul.Game(screen='promotion')
        _, api = build(game)
        self.assertEqual(asyncio.run(api['back_to_battle']('soul'))['result'], 'done')
        self.assertEqual(game.state['screen'], 'soul')
        self.assertEqual(game.leases, [('stage_change', 'farm soul')])

    def test_user_interruption_after_close_stops_before_parking(self):
        game = soul.Game(screen='promotion')
        original = game.apply
        def interrupted(*args):
            original(*args)
            game.state['focused'] = False
        game.apply = interrupted
        _, api = build(game)
        self.assertEqual(asyncio.run(api['back_to_battle']('mpw4'))['result'], 'failed')
        self.assertEqual(game.moves, [('character_promotion', 'close_tab')])

    def test_stalled_capture_hits_the_total_deadline_and_cancels(self):
        game = soul.Game(screen='promotion')
        ports = game.ports()
        async def stalled(*args, **kwargs):
            await asyncio.Event().wait()
        ports.capture = stalled
        game.ports = lambda: ports
        _, api = build(game)
        with patch.object(soul.stage_change, 'MENU_RECOVERY_SECONDS', .01):
            answer = asyncio.run(api['back_to_battle']('mpw4'))
        self.assertEqual(answer['result'], 'failed')
        self.assertIn('interrompu', soul.french(answer['text_t']))
        self.assertEqual(game.moves, [])


if __name__ == '__main__':
    unittest.main()
