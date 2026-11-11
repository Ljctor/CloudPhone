"""Readback proof, not target choice or an unrelated transaction, checks a box."""
import copy
import importlib.util
from pathlib import Path
from types import SimpleNamespace as NS
import unittest

spec = importlib.util.spec_from_file_location('checklist', Path(__file__).parent / 'features/mode_setup.py')
m = importlib.util.module_from_spec(spec); spec.loader.exec_module(m)


class Checklist(unittest.TestCase):
    def setUp(self):
        self.now = 1000
        self.input = None
        self.revision = 'A'
        self.progress = None
        self.recovery = {}
        self.facts = {}
        self.relaunch = []
        self.target = {'stage': 970, 'preset': 'III', 'soul_weapon': {'id': 43, 'variant': 'Gold-maxed'}}
        self.ports = NS(t=lambda text, **params: {'template': text, 'params': params},
                        clock=NS(wall=lambda: self.now), last_input=lambda: self.input,
                        on_relaunch=self.relaunch.append, enabled=lambda: True,
                        game={'facts': lambda: self.facts, 'view': lambda: None})
        self.s = m.mode_setup(self.ports, {'loadout': lambda mode: copy.deepcopy(self.target),
            'revision': lambda mode: self.revision, 'table': {'weapons': [{'id': 43, 'name': 'Ecstasy'}]}},
            {'setup_progress': lambda: copy.deepcopy(self.progress),
             'soul_weapon_switch': lambda: 'real',
             'soul_weapon_state': lambda: {'recovery': self.recovery}})

    def result(self):
        return self.s.checklist('soul')

    def transaction(self, done=True):
        self.progress = {'id': 1, 'mode': 'soul', 'target': copy.deepcopy(self.target), 'revision': self.revision,
                         'input_mark': copy.deepcopy(self.input), 'at': self.now,
                         'result': 'done' if done else 'running', 'verified_setup': done,
                         'steps': {'stage': 'done', 'preset': 'done', 'soul_weapon': 'done', 'park': 'done'}}

    def test_unbound_failure_never_blames_first_unchecked_stage(self):
        result = self.s.checklist('soul', state='failed', tone='error', reason=self.ports.t('Previous weapon read failed'))
        rows = {row['id']: row for row in result['items']}
        self.assertEqual(rows['stage']['state'], 'pending')
        self.assertEqual(rows['final']['state'], 'blocked')
        self.assertEqual(result['current'], 'final')

    def test_configuration_alone_checks_only_configuration(self):
        result = self.result()
        self.assertEqual(result['done'], 1)
        self.assertEqual(result['total'], 9)
        self.assertTrue(all(row['observed'] is None for row in result['items']))
        self.assertEqual(result['items'][4]['expected'], 'Ecstasy')

    def test_complete_proof_expires_on_revision_input_and_launch(self):
        self.transaction()
        self.assertEqual(self.result()['done'], 9)
        self.revision = 'B'
        self.assertEqual(self.result()['done'], 1)
        self.revision = 'A'; self.input = {'wall': self.now + 1}
        self.assertEqual(self.result()['done'], 1)
        self.input = None
        self.s.clear_result()
        self.assertEqual(self.result()['done'], 1, 'new verification cannot inherit the old transaction')
        self.progress['id'] = 2
        self.assertEqual(self.result()['done'], 9)
        self.s.invalidate_launch()
        self.assertEqual(self.result()['done'], 1)

    def test_live_steps_and_locks_need_matching_recipe(self):
        self.transaction(False)
        self.progress['steps']['soul_weapon'] = 'running'
        self.progress['steps']['park'] = 'pending'
        self.progress['active'] = 'soul_weapon'
        self.recovery = {'weapon_id': 43, 'variant': 'Gold-maxed', 'at': self.now,
                         'locks_verified': True, 'verified': False, 'completion_verified': False, 'phase': 'applying'}
        rows = {row['id']: row for row in self.result()['items']}
        self.assertEqual(rows['engraving']['state'], 'running')
        self.assertEqual(rows['locks']['state'], 'done')
        self.assertEqual(rows['final']['state'], 'pending')
        self.recovery['weapon_id'] = 32
        self.assertEqual({row['id']: row for row in self.result()['items']}['locks']['state'], 'pending')

    def test_newer_contradiction_wins_but_older_readback_does_not(self):
        self.transaction()
        self.facts['stage'] = {'value': 920, 'seen': self.now - 1, 'verified': True}
        self.assertEqual(self.result()['done'], 9)
        self.facts['stage']['seen'] = self.now + 1
        self.now += 1
        self.assertEqual(self.result()['done'], 7)
        self.assertEqual(self.result()['current'], 'stage')

    def test_passive_modes_have_no_farming_requirements(self):
        result = self.s.checklist('free')
        self.assertEqual(result['done'], 1)
        self.assertEqual(result['total'], 1)
        self.assertEqual(result['items'][0]['id'], 'observation')

    def test_newer_screen_contradiction_revokes_park_and_final(self):
        self.transaction()
        self.now += 1
        self.ports.game['view'] = lambda: {'at': self.now, 'look': {'screen': 'battle', 'plain': True, 'overlays': []}}
        rows = {row['id']: row for row in self.result()['items']}
        self.assertEqual(rows['park']['state'], 'pending')
        self.assertEqual(rows['park']['observed'], 'Battle')
        self.assertEqual(rows['final']['state'], 'pending')
        self.ports.game['view'] = lambda: {'at': self.now, 'look': {'screen': 'other', 'overlays': []}}
        self.assertEqual({row['id']: row for row in self.result()['items']}['game']['state'], 'pending')

    def test_old_checks_require_refresh(self):
        self.transaction()
        self.assertEqual(self.result()['done'], 9)
        self.now += 301
        self.assertEqual(self.result()['done'], 1)
        stage = next(row for row in self.result()['items'] if row['id'] == 'stage')
        self.assertEqual(stage['checked_at'], 1000, 'an expired check keeps its real date for refresh decisions')

    def test_failed_owner_step_is_identified_before_other_pending_checks(self):
        self.transaction(False)
        self.progress['steps'] = {'engraving_recovery': 'blocked'}
        self.progress['active'] = 'engraving_recovery'
        state = self.s.checklist('soul', tone='error', reason={'template': 'lecture de gravure impossible'})
        self.assertEqual(state['current'], 'engraving')
        self.assertEqual(next(row for row in state['items'] if row['id'] == 'engraving')['state'], 'blocked')
        self.progress['steps'] = {'preset_preflight': 'blocked'}
        self.progress['active'] = 'preset_preflight'
        state = self.s.checklist('soul', tone='error')
        self.assertEqual(state['current'], 'preset')


if __name__ == '__main__': unittest.main()
