"""Configuration-scoped rates consume actual observation events, never polled rates."""
import asyncio
import copy
import json
import importlib.util
from pathlib import Path
from types import SimpleNamespace as NS
import unittest

HERE = Path(__file__).parent


def load(name):
    spec = importlib.util.spec_from_file_location('rate_history_' + name.replace('/', '_'), HERE / (name + '.py'))
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


feature = load('features/rate_history')
production_rules = load('features/gold_rules')
# The timing tests below use windows of a few seconds: they check how samples
# are attributed, not the minimum span (MinimumSpan checks that).
rules = load('features/gold_rules')
rules.RATE_MIN_SPAN = {}
engraving = load('features/engraving')


class History(unittest.TestCase):
    def setUp(self):
        self.now = 1000.0
        self.input = None
        self.epoch = 1
        self.scroll_state = False
        self.mode_epoch = 0
        self.enabled = True
        self.state = {'mode': 'soul', 'state': 'farming', 'tone': 'ok', 'hold': None}
        self.watch = {'symptom': None, 'repairing': None}
        self.parts = {mode: {'stage': 920, 'preset': 'IV', 'soul_weapon': {'id': 32, 'variant': 'Gold-maxed'}}
                      for mode in feature.FARMED}
        self.fact = {'value': 920, 'verified': True, 'source': 'scan', 'seen': self.now}
        self.table = {'fields': ['drop'], 'stages': [['W'] for _ in range(1000)]}
        self.table['stages'][920] = ['A']
        self.saved = {}
        self.build()

    def build(self):
        self.readers, self.proofs, self.repairs, self.actions, self.launches = [], [], [], [], []
        self.sections = {}
        self.saves = 0

        def save():
            self.saves += 1
            self.saved = {key: copy.deepcopy(snapshot()) for key, snapshot in self.sections.items()}

        ports = NS(store=NS(saved=copy.deepcopy(self.saved), register=self.sections.__setitem__, save=save),
                   clock=NS(wall=lambda: self.now, monotonic=lambda: self.now),
                   last_input=lambda: self.input, enabled=lambda: self.enabled,
                   on_relaunch=self.launches.append, on_action=self.actions.append,
                   respond=lambda value: value)
        self.built = feature.rate_history(
            ports, rules, {'state': lambda: self.state, 'on_setup_verified': self.proofs.append,
                           'mode_epoch': lambda: self.mode_epoch},
            {'loadout': lambda mode: copy.deepcopy(self.parts[mode]),
             'revision': lambda mode: engraving.revision(self.parts[mode])},
            {'facts': lambda: {'stage': self.fact}, 'on_read': self.subscribe},
            {'on_setup_verified': self.repairs.append, 'look': lambda: self.watch}, self.table,
            NS(look=lambda shot: {'screen': shot[2]['screen'], 'overlays': shot[2]['overlays']}),
            NS(rate_state=lambda shot, look: shot[2]['scroll'] if look(shot)['screen'] == 'battle'
               and not set(look(shot)['overlays']) - {'panel', 'soul_weapon', 'equipment_weapon',
                                                     'equipment_accessories', 'battle_settings',
                                                     'better_weapon_toast'} else None))

    def subscribe(self, callback):
        self.readers.append(callback)
        return lambda: self.readers.remove(callback)

    def test_complete_setup_has_one_authoritative_subscription(self):
        self.assertEqual(len(self.proofs), 1)
        self.assertEqual(self.repairs, [], 'watchdog forwards mode proof; do not subscribe twice')

    def test_status_inspection_does_not_close_or_persist_episode(self):
        self.proof()
        before = self.saves
        self.state['mode'] = 'free'
        status = self.built['api']['state']()
        self.assertTrue(status['active'], 'reports owned episode memory without mutating it')
        self.assertEqual(self.saves, before)
        self.assertFalse(self.built['api']['get']()['tracking']['active'], 'the existing analytic lifecycle still invalidates context')

    def proof(self, **changes):
        mode = self.state['mode']
        receipt = {'result': 'done', 'mode': mode, 'at': self.now,
                   'target': copy.deepcopy(self.parts[mode]), 'revision': engraving.revision(self.parts[mode])}
        self.proofs[0]({**receipt, **changes})

    def event(self, reader, values, at=None, epoch=None):
        at = self.now if at is None else at
        self.fact = {'value': self.parts.get(self.state['mode'], self.parts['soul'])['stage'],
                     'verified': True, 'source': 'scan', 'seen': at}
        event = {'reader': reader, 'at': at, 'epoch': self.epoch if epoch is None else epoch,
                 'context': {'gold_place': ('battle', [[1, 1, 1]])}, 'values': values,
                 'shot': (480, 1040, {'screen': 'battle', 'overlays': [], 'scroll': self.scroll_state})}
        self.readers[0](event)

    def sample(self, field, value, at):
        self.now = at
        reading = {'value': value, 'text': str(value), 'step': 1, 'full': True}
        if field == 'gold':
            self.event('gold', {'gold_reading': reading})
        elif field.startswith('soul_'):
            self.event('souls', {'souls_reading': {field[5:]: reading}})
        else:
            self.event('cubes' if field == 'cubes' else 'equipment_l3', {field: value})

    def row(self, field='gold', mode='soul'):
        return next(row for row in self.built['api']['get']()['configs'][mode]['fields'] if row['field'] == field)

    def test_measurements_are_dated_from_samples_and_exactly_six_fields(self):
        self.sample('gold', 100, 1001)
        self.assertIsNone(self.row()['rate_per_hour'], 'farming state alone is not a verified episode')
        self.proof()
        fields = ('gold', 'cubes', 'weapon_l3', 'soul_green', 'soul_blue', 'soul_red')
        for field in fields:
            self.sample(field, 100, 1002)
            self.sample(field, 120, 1012)
        self.now = 1040
        rows = self.built['api']['get']()['configs']['soul']['fields']
        self.assertEqual([row['field'] for row in rows], list(fields))
        self.assertTrue(all(row['rate_per_hour'] == 7200 for row in rows))
        self.assertTrue(all(row['measured_at'] == 1012 and row['window_start'] == 1002 for row in rows))
        before = copy.deepcopy(self.saved)
        self.built['api']['get']()
        self.assertEqual(self.saved, before, 'polling cannot refresh or invent a measurement')

    def test_actual_cube_reader_events_require_two_new_attributed_counts(self):
        self.proof()
        self.sample('cubes', 20842595, 1001)
        self.assertIsNone(self.row('cubes')['rate_per_hour'], 'a global old slope cannot supply the missing point')
        self.sample('cubes', 20842595, 1002)
        self.assertEqual(self.row('cubes')['rate_per_hour'], 0)
        self.assertEqual(self.row('cubes')['span'], 1)
        self.assertEqual(self.row('cubes')['measured_at'], 1002)
        self.assertEqual(self.row('cubes')['config_index'], feature.key_of('soul', self.parts['soul']))
        self.sample('cubes', 20842615, 1011)
        self.assertGreater(self.row('cubes')['rate_per_hour'], 0)
        self.assertIsNone(self.row('cubes', mode='mpw4')['rate_per_hour'])

    def test_cube_tracking_explains_rejection_without_creating_history(self):
        self.sample('cubes', 100, 1001)
        tracking = self.built['api']['get']()['tracking']
        self.assertFalse(tracking['active'])
        self.assertEqual(tracking['last_rejection'],
                         {'reader': 'cubes', 'reason': 'no_verified_episode', 'at': 1001})
        self.proof()
        self.sample('cubes', 100, 1002)
        self.now = 1012
        self.fact['verified'] = False
        event = {'reader': 'cubes', 'at': 1012, 'epoch': self.epoch,
                 'context': {'gold_place': ('battle', [[1, 1, 1]])}, 'values': {'cubes': {'value': 120}}}
        before = copy.deepcopy(self.built['api']['get']()['history'])
        self.readers[0](event)
        answer = self.built['api']['get']()
        self.assertEqual(answer['history'], before)
        self.assertEqual(answer['tracking']['index'], feature.key_of('soul', self.parts['soul']))
        self.assertTrue(answer['tracking']['active'])
        self.assertEqual(answer['tracking']['last_rejection']['reason'], 'stage_unverified')
        self.fact.update(verified=True, seen=1012)
        self.readers[0](event)
        self.assertEqual(self.row('cubes')['rate_per_hour'], 7200)
        self.assertEqual(self.row('cubes')['measured_at'], 1012)

    def test_gold_scroll_measurements_are_halved_and_keep_the_observed_state(self):
        self.proof()
        self.scroll_state = True
        self.sample('gold', 100, 1001)
        self.sample('gold', 200, 1011)
        row = self.row('gold')
        self.assertEqual(row['rate_per_hour'], 18000)
        self.assertEqual(row['normalization'], 'gold_scroll_half_v1')
        self.assertIs(row['scroll_active'], True)

    def test_gold_windows_restart_when_the_scroll_changes_or_becomes_unknown(self):
        self.proof()
        self.scroll_state = False
        self.sample('gold', 100, 1001)
        self.sample('gold', 200, 1011)
        self.assertEqual(self.row('gold')['rate_per_hour'], 36000)

        self.scroll_state = True
        self.sample('gold', 400, 1021)  # New baseline; the mixed window is discarded.
        self.sample('gold', 600, 1031)
        self.assertEqual(self.row('gold')['rate_per_hour'], 36000)
        self.assertEqual(self.row('gold')['window_start'], 1021)
        self.assertIs(self.row('gold')['scroll_active'], True)

        unknown = {'reader': 'gold', 'at': 1041, 'epoch': self.epoch,
                   'context': {'gold_place': ('battle', [[1, 1, 1]])},
                   'values': {'gold_reading': {'value': 800, 'text': '800', 'step': 1, 'full': True}},
                   'shot': (480, 1040, {'screen': 'equipment_weapon', 'overlays': [], 'scroll': False})}
        self.now = 1041
        self.readers[0](unknown)
        self.scroll_state = False
        self.sample('gold', 900, 1051)  # Baseline after the unread interval.
        self.sample('gold', 1000, 1061)
        self.assertEqual(self.row('gold')['rate_per_hour'], 36000)
        self.assertEqual(self.row('gold')['window_start'], 1051)
        self.assertIs(self.row('gold')['scroll_active'], False)

    def test_popup_unread_stage_keeps_only_a_fresh_episode_reader_receipt(self):
        self.proof()
        self.now = 1001
        self.event('battle_stage', {'stage': 920})
        self.now = 1002
        self.event('battle_stage', {'stage': None})
        self.fact['verified'] = False  # Actual FactStore marks an unread modal scan unverified.

        def popup_cube(value, at):
            self.now = at
            self.readers[0]({'reader': 'cubes', 'at': at, 'epoch': self.epoch,
                             'context': {'gold_place': ('battle', [[1, 1, 1]])},
                             'values': {'cubes': {'value': value}}})

        popup_cube(100, 1003)
        popup_cube(110, 1013)
        self.assertEqual(self.row('cubes')['rate_per_hour'], 3600)
        self.assertEqual(self.row('cubes')['window_start'], 1003)
        self.assertEqual(self.row('cubes')['measured_at'], 1013)
        before = copy.deepcopy(self.row('cubes'))
        popup_cube(10000, 1032)
        self.assertEqual(self.row('cubes'), before, 'receipt expires 30 seconds after the actual stage capture')
        self.assertEqual(self.built['api']['get']()['tracking']['last_rejection']['reason'], 'stage_stale')

    def test_stage_receipt_does_not_survive_epoch_input_or_observed_stage_changes(self):
        for boundary, reason in (('epoch', 'capture_epoch_changed'), ('input', 'user_input'),
                                 ('stage', 'observed_stage_changed'), ('target', 'target_changed')):
            with self.subTest(boundary=boundary):
                self.setUp()
                self.proof()
                self.now = 1001
                self.event('battle_stage', {'stage': 920})
                self.fact['verified'] = False
                if boundary == 'epoch':
                    self.epoch += 1
                elif boundary == 'input':
                    self.input = {'wall': 1002}
                elif boundary == 'target':
                    self.parts['soul']['preset'] = 'III'
                else:
                    self.now = 1002
                    self.event('battle_stage', {'stage': 921})
                self.now = 1003
                self.readers[0]({'reader': 'cubes', 'at': self.now, 'epoch': self.epoch,
                                 'context': {'gold_place': ('battle', [[1, 1, 1]])}, 'values': {'cubes': 100}})
                answer = self.built['api']['get']()
                self.assertFalse(answer['tracking']['active'])
                self.assertEqual(answer['tracking']['last_rejection']['reason'], reason)
                self.assertEqual(answer['history'], {})

    def test_new_episode_cannot_reuse_a_pre_relaunch_stage_receipt(self):
        self.proof()
        self.now = 1001
        self.event('battle_stage', {'stage': 920})
        self.launches[0]('another process')
        self.epoch += 1
        self.now = 1002
        self.proof()
        self.fact['verified'] = False
        for at, value in ((1003, 100), (1013, 110)):
            self.now = at
            self.readers[0]({'reader': 'cubes', 'at': at, 'epoch': self.epoch,
                             'context': {'gold_place': ('battle', [[1, 1, 1]])}, 'values': {'cubes': value}})
        answer = self.built['api']['get']()
        self.assertTrue(answer['tracking']['active'])
        self.assertEqual(answer['tracking']['last_rejection']['reason'], 'stage_unverified')
        self.assertEqual(answer['history'], {})

    def test_cube_tracking_reports_input_configuration_and_epoch_closures(self):
        for cause in ('user_input', 'target_changed', 'mode_epoch_changed', 'relaunch', 'configuration_mutation'):
            with self.subTest(cause=cause):
                self.setUp()
                self.proof()
                self.sample('cubes', 100, 1001)
                if cause == 'user_input':
                    self.input = {'wall': 1002}
                elif cause == 'target_changed':
                    self.parts['soul']['preset'] = 'III'
                elif cause == 'mode_epoch_changed':
                    self.mode_epoch += 1
                elif cause == 'relaunch':
                    self.launches[0]('another process')
                else:
                    self.actions[0]({'screen': 'soul_weapon', 'move': 'equip'})
                self.sample('cubes', 120, 1011)
                answer = self.built['api']['get']()
                self.assertFalse(answer['tracking']['active'])
                self.assertEqual(answer['tracking']['last_rejection']['reason'], cause)
                self.assertTrue(all(row['rate_per_hour'] is None for row in answer['configs']['soul']['fields']))

    def test_cube_tracking_names_capture_stage_gate_and_pending_verification(self):
        for cause in ('capture_epoch_invalid', 'capture_before_episode', 'capture_from_future',
                      'capture_stage_context_missing', 'stage_stale', 'stage_from_newer_capture',
                      'verification_pending'):
            with self.subTest(cause=cause):
                self.setUp()
                self.proof()
                self.sample('cubes', 100, 1001)
                self.now = 1040 if cause == 'stage_stale' else 1011
                event = {'reader': 'cubes', 'at': self.now, 'epoch': self.epoch,
                         'context': {'gold_place': ('battle', [[1, 1, 1]])}, 'values': {'cubes': 120}}
                if cause == 'capture_epoch_invalid':
                    event['epoch'] = None
                elif cause == 'capture_before_episode':
                    event['at'] = 999
                elif cause == 'capture_from_future':
                    event['at'] += 1
                elif cause == 'capture_stage_context_missing':
                    event['context'] = {}
                elif cause == 'stage_from_newer_capture':
                    self.fact['seen'] = self.now + 1
                elif cause == 'verification_pending':
                    self.state.update(state='moving', tone='setup')
                self.readers[0](event)
                answer = self.built['api']['get']()
                self.assertEqual(answer['tracking']['last_rejection']['reason'], cause)
                self.assertEqual(answer['history'], {})

    def test_same_stage_other_variant_and_return_keep_separate_history(self):
        self.proof()
        self.sample('gold', 100, 1001)
        self.sample('gold', 110, 1011)
        original = copy.deepcopy(self.parts['soul'])
        self.parts['soul']['soul_weapon']['variant'] = 'Gold-balanced'
        self.assertIsNone(self.row()['rate_per_hour'])
        self.now = 1020
        self.proof()
        self.sample('gold', 1000, 1021)
        self.assertIsNone(self.row()['rate_per_hour'], 'old samples from the same stage cannot enter this variant')
        self.sample('gold', 1040, 1031)
        self.assertEqual(self.row()['rate_per_hour'], 14400)
        self.parts['soul'] = original
        self.assertEqual(self.row()['rate_per_hour'], 3600)
        self.assertEqual(self.row()['measured_at'], 1011)

    def test_index_retains_a_b_a_and_all_history_across_restart(self):
        original = copy.deepcopy(self.parts['soul'])
        self.proof()
        self.sample('gold', 100, 1001)
        self.sample('gold', 110, 1011)
        index_a = feature.key_of('soul', original)
        self.parts['soul'] = {'stage': 921, 'preset': 'III',
                              'soul_weapon': {'id': 43, 'variant': 'Gold-balanced'}}
        self.now = 1020
        self.proof()
        self.sample('gold', 200, 1021)
        self.sample('gold', 240, 1031)
        index_b = feature.key_of('soul', self.parts['soul'])
        self.assertNotEqual(index_a, index_b)
        self.saved = json.loads(json.dumps(self.saved))
        self.build()
        answer = self.built['api']['get']()
        self.assertEqual(set(answer['history']), {index_a, index_b})
        self.assertEqual(answer['configs']['soul']['index'], index_b)
        historical = lambda record: next(row for row in record['fields'] if row['field'] == 'gold')
        self.assertEqual(historical(answer['history'][index_a])['rate_per_hour'], 3600)
        self.assertEqual(historical(answer['history'][index_b])['rate_per_hour'], 14400)
        # Returning to A immediately shows A's dated snapshot. It does not
        # restore its previous active episode or fabricate a new timestamp.
        self.parts['soul'] = {'soul_weapon': dict(reversed(list(original['soul_weapon'].items()))),
                              'preset': original['preset'], 'stage': original['stage']}
        self.now = 2000
        returned = self.built['api']['get']()
        self.assertEqual(returned['configs']['soul']['index'], index_a)
        self.assertTrue(returned['configs']['soul']['historical'])
        self.assertEqual(historical(returned['configs']['soul'])['measured_at'], 1011)
        self.sample('gold', 999999, 2001)
        self.assertEqual(self.row()['measured_at'], 1011, 'lookup never verifies an active episode')
        self.assertEqual(set(self.built['api']['get']()['history']), {index_a, index_b})

    def test_index_uses_canonical_target_and_isolates_modes_and_fields(self):
        original = self.parts['soul']
        key = feature.key_of('soul', original)
        extra = {**copy.deepcopy(original), 'revision': 'presentation-only', 'slot_name': 'example'}
        extra['soul_weapon']['label'] = 'display-only'
        self.assertEqual(feature.key_of('soul', extra), key)
        self.assertNotEqual(feature.key_of('mpw4', original), key)
        for change in ({'stage': 921}, {'preset': 'III'},
                       {'soul_weapon': {'id': 43, 'variant': 'Gold-maxed'}},
                       {'soul_weapon': {'id': 32, 'variant': 'Gold-balanced'}}):
            self.assertNotEqual(feature.key_of('soul', {**original, **change}), key)

    def test_canonical_index_keeps_older_fields_across_receipt_revision_changes(self):
        self.proof()
        self.sample('gold', 100, 1001)
        self.sample('gold', 110, 1011)
        self.sample('cubes', 200, 1001)
        self.sample('cubes', 210, 1011)
        original_revision = engraving.revision(self.parts['soul'])
        # Presentation metadata may alter a loadout receipt's revision, but
        # it does not create another farming configuration or erase Cubes.
        self.parts['soul']['revision'] = 'new-presentation-token'
        self.now = 1020
        self.proof(target=feature.target_of(self.parts['soul']))
        self.sample('gold', 200, 1021)
        self.sample('gold', 240, 1031)
        self.assertEqual(self.row('cubes')['revision'], original_revision)
        self.saved = json.loads(json.dumps(self.saved))
        self.build()
        self.assertEqual(len(self.built['api']['get']()['history']), 1)
        self.assertEqual(self.row('gold')['measured_at'], 1031)
        self.assertEqual(self.row('cubes')['measured_at'], 1011)
        self.assertEqual(self.row('cubes')['rate_per_hour'], 3600)

    def test_malformed_persisted_index_or_measurement_stays_unknown(self):
        self.proof()
        self.sample('gold', 100, 1001)
        self.sample('gold', 110, 1011)
        valid = copy.deepcopy(self.saved)
        key = feature.key_of('soul', self.parts['soul'])
        for damage in ('wrong_key', 'future', 'missing_revision', 'negative_rate', 'wrong_row_index', 'unbound_revision'):
            with self.subTest(damage=damage):
                self.saved = copy.deepcopy(valid)
                configs = self.saved['config_rate_history']['configs']
                row = configs[key]['rates']['gold']
                if damage == 'wrong_key':
                    configs['not-the-content-index'] = configs.pop(key)
                elif damage == 'future':
                    row['measured_at'] = row['window_end'] = self.now + 1
                elif damage == 'missing_revision':
                    row.pop('revision')
                elif damage == 'wrong_row_index':
                    row['config_index'] = 'another-configuration'
                elif damage == 'unbound_revision':
                    row.pop('config_index')
                    row['revision'] = 'unrelated-receipt'
                else:
                    row['rate_per_hour'] = -1
                self.build()
                self.assertIsNone(self.row()['rate_per_hour'])

    def test_legacy_record_without_row_indexes_restores_without_erasing_history(self):
        self.proof()
        self.sample('gold', 100, 1001)
        self.sample('gold', 110, 1011)
        for record in self.saved['config_rate_history']['configs'].values():
            for row in record['rates'].values():
                row.pop('config_index')
        self.build()
        self.assertEqual(self.row()['rate_per_hour'], 3600)
        key = feature.key_of('soul', self.parts['soul'])
        self.assertEqual(self.row()['config_index'], key)

    def test_mode_input_launch_and_late_epoch_boundaries_never_join_samples(self):
        for boundary in ('mode', 'input', 'launch', 'epoch'):
            with self.subTest(boundary=boundary):
                self.setUp()
                self.proof()
                self.sample('cubes', 100, 1001)
                if boundary == 'mode':
                    self.mode_epoch += 2  # Free play and back, even with no observations between.
                elif boundary == 'input':
                    self.input = {'wall': 1002, 'monotonic': 1002}
                elif boundary == 'launch':
                    self.launches[0]('new process')
                else:
                    self.epoch += 1
                    self.sample('cubes', 110, 1002)
                self.now = 1010
                self.proof()
                self.sample('cubes', 200, 1011)
                self.assertIsNone(self.row('cubes')['rate_per_hour'])
                self.event('cubes', {'cubes': 10000}, at=999)
                self.sample('cubes', 210, 1021)
                self.assertEqual(self.row('cubes')['rate_per_hour'], 3600)

    def test_a_proof_published_inside_its_own_repair_starts_the_rates(self):
        # Production: the watchdog's repair confirms the setup while the
        # overlay still reads "setup"; no rate was recorded for 18 days.
        self.state['tone'] = 'setup'
        self.watch.update(symptom='verification_due', repairing='loadout')
        self.proof()
        self.state['tone'] = 'ok'
        self.watch.update(symptom=None, repairing=None)
        self.assertTrue(self.built['api']['state']()['active'])
        self.now = 1001
        self.sample('cubes', 100, 1001)
        self.sample('cubes', 110, 1301)
        self.assertEqual(self.row('cubes')['rate_per_hour'], 120)

    def test_the_resource_refresh_pauses_the_samples_without_ending_the_episode(self):
        self.proof()
        self.sample('cubes', 100, 1001)
        self.state.update(tone='setup', intention={'kind': 'resource_refresh', 'destination': 'cubes'})
        self.sample('cubes', 5000, 1100)  # read during the visit: not counted
        self.assertTrue(self.built['api']['state']()['active'])
        self.state.update(tone='ok', intention=None)
        self.sample('cubes', 110, 1301)
        self.assertEqual(self.row('cubes')['rate_per_hour'], 120)

    def test_each_reader_says_why_its_completion_was_refused(self):
        self.event('gold', {'gold_reading': {'value': 1, 'text': '1', 'step': 1, 'full': True}})
        self.event('souls', {'souls_reading': {}})
        rejections = self.built['api']['get']()['tracking']['rejections']
        self.assertEqual({k: v['reason'] for k, v in rejections.items()},
                         {'gold': 'no_verified_episode', 'souls': 'no_verified_episode'})

    def test_our_own_check_between_symptoms_pauses_the_samples(self):
        self.proof()
        self.sample('cubes', 100, 1001)
        self.state['tone'] = 'setup'
        self.watch.update(symptom=None, repairing=None)
        self.sample('cubes', 5000, 1100)
        self.assertTrue(self.built['api']['state']()['active'])
        self.state['tone'] = 'ok'
        self.sample('cubes', 110, 1301)
        self.assertEqual(self.row('cubes')['rate_per_hour'], 120)
        self.state['tone'] = 'error'
        self.sample('cubes', 120, 1400)
        self.assertFalse(self.built['api']['state']()['active'], 'a blocked mode ends the episode')

    def test_a_blocked_or_held_mode_still_refuses_the_proof(self):
        for tone in ('error', 'hold'):
            self.state['tone'] = tone
            self.proof()
            self.assertFalse(self.built['api']['state']()['active'], tone)

    def test_periodic_readonly_renewal_keeps_sparse_cube_and_l3_samples(self):
        self.proof()
        for field in ('cubes', 'weapon_l3'):
            self.sample(field, 100, 1001)
        self.state['tone'] = 'setup'
        self.watch.update(symptom='verification_due', repairing='loadout')
        self.sample('cubes', 5000, 1290)  # A checking-phase sample must not enter the model.
        for event in ({'screen': 'soul_weapon', 'move': 'close'},
                      {'screen': 'soul_weapon_engraving', 'move': 'lock'},
                      {'screen': 'soul_weapon_engraving_preview', 'move': 'rotate'}):
            self.actions[0](event)
        self.state['tone'] = 'ok'
        self.watch.update(symptom=None, repairing=None)
        self.now = 1300
        self.proof()
        self.event('cubes', {'cubes': 9000}, at=1291)  # Delayed checking-phase OCR stays excluded.
        for field in ('cubes', 'weapon_l3'):
            self.sample(field, 110, 1301)
            self.assertEqual(self.row(field)['rate_per_hour'], 120)
            self.assertEqual(self.row(field)['span'], 300)

    def test_actual_mutation_starts_empty_but_keeps_last_historical_snapshot(self):
        for screen, move in feature.MUTATIONS:
            with self.subTest(screen=screen, move=move):
                self.setUp()
                self.proof()
                self.sample('cubes', 100, 1001)
                self.sample('cubes', 110, 1011)
                old = copy.deepcopy(self.row('cubes'))
                self.actions[0]({'screen': screen, 'move': move})
                self.now = 1020
                self.proof()
                self.sample('cubes', 1000, 1021)
                self.assertEqual(self.row('cubes'), old)
                self.sample('cubes', 1020, 1031)
                self.assertEqual(self.row('cubes')['rate_per_hour'], 7200)
                self.assertEqual(self.row('cubes')['window_start'], 1021)

    def test_restart_restores_snapshots_not_active_samples(self):
        self.proof()
        self.sample('cubes', 100, 1001)
        self.sample('cubes', 110, 1011)
        self.saved = json.loads(json.dumps(self.saved))
        self.build()
        self.assertEqual(self.row('cubes')['measured_at'], 1011)
        self.sample('cubes', 10000, 1012)
        self.assertEqual(self.row('cubes')['measured_at'], 1011)
        self.now = 1020
        self.proof(source='watchdog')
        self.sample('cubes', 20000, 1021)
        self.assertEqual(self.row('cubes')['measured_at'], 1011)
        self.sample('cubes', 20010, 1031)
        self.assertEqual(self.row('cubes')['window_start'], 1021)

    def test_mode_and_drop_selection_and_unsupported_profiles_are_explicit(self):
        self.proof()
        self.sample('gold', 100, 1001)
        self.sample('gold', 110, 1011)
        self.assertIsNone(self.row(mode='mpw4')['rate_per_hour'])
        self.parts['mpw4']['stage'] = 921
        result = self.built['api']['get']()['configs']
        self.assertEqual(result['mpw4']['fields'][2]['field'], 'accessory_l3')
        self.assertEqual(result['soul']['fields'][2]['field'], 'weapon_l3')
        for mode in ('free', 'mine'):
            self.assertFalse(result[mode]['supported'])
            self.assertEqual(len(result[mode]['fields']), 6)
            self.assertTrue(all(row['rate_per_hour'] is None for row in result[mode]['fields']))
        self.parts['soul']['preset'] = None
        self.assertFalse(self.built['api']['get']()['configs']['soul']['supported'])

    def test_wrong_or_unverified_stage_and_old_or_future_observations_cannot_measure(self):
        self.proof()
        self.sample('gold', 100, 1001)
        self.now = 1011
        for at, epoch in ((999, 1), (1012, 1), (1011, None)):
            event = {'reader': 'gold', 'at': at, 'epoch': epoch,
                     'context': {'gold_place': ('battle', [[1, 1, 1]])},
                     'values': {'gold_reading': {'value': 1000, 'step': 1, 'full': True}}}
            self.readers[0](event)
        self.assertIsNone(self.row()['rate_per_hour'])
        self.fact['verified'] = False
        self.readers[0]({'reader': 'gold', 'at': 1011, 'epoch': 1,
                         'context': {'gold_place': ('battle', [[1, 1, 1]])},
                         'values': {'gold_reading': {'value': 1000, 'step': 1, 'full': True}}})
        self.assertIsNone(self.row()['rate_per_hour'])
        self.event('battle_stage', {'stage': 921})
        self.sample('gold', 110, 1021)
        self.assertIsNone(self.row()['rate_per_hour'])

    def test_zero_is_an_actual_two_point_measurement_and_bad_persistence_stays_unknown(self):
        self.proof()
        self.sample('cubes', 100, 1001)
        self.sample('cubes', 100, 1011)
        self.assertEqual(self.row('cubes')['rate_per_hour'], 0)
        stored = self.saved['config_rate_history']['configs']
        for record in stored.values():
            record['rates']['cubes']['rate_per_hour'] = float('nan')
        self.build()
        self.assertIsNone(self.row('cubes')['rate_per_hour'])

    def test_readonly_route_contract_includes_unknown_profiles_and_rejects_bad_receipts(self):
        handler = self.built['routes'][0][2]
        response = asyncio.run(handler(None))
        self.assertEqual(response['version'], 1)
        self.assertEqual(set(response['configs']), {'mpw18', 'mpw4', 'soul', 'free', 'mine'})
        for change in ({'result': 'failed'}, {'revision': 'another-revision'},
                       {'target': {**self.parts['soul'], 'preset': 'I'}}, {'at': self.now + 1}):
            self.setUp()
            self.proof(**change)
            self.sample('gold', 100, self.now + 1)
            self.sample('gold', 110, self.now + 1)
            self.assertIsNone(self.row()['rate_per_hour'])


class MinimumSpan(unittest.TestCase):
    """A per-hour rate over a few seconds is noise, not a measurement."""

    def test_production_minimum_spans(self):
        self.assertEqual(production_rules.RATE_MIN_SPAN, {"gold": 60, "other": 300})
        self.assertFalse(feature.long_enough(production_rules, "gold", 0.1))
        self.assertTrue(feature.long_enough(production_rules, "gold", 60))
        self.assertFalse(feature.long_enough(production_rules, "cubes", 11.4))
        self.assertTrue(feature.long_enough(production_rules, "soul_green", 593.7))
        self.assertFalse(feature.long_enough(production_rules, "cubes", float("nan")))

    def test_short_saved_rows_are_dropped_on_load(self):
        # Real rows kept before 2026-11-22: cubes 12.9 M/h over 11.4 s and
        # gold 0/h over 0.1 s are dropped; souls over ~10 min stay.
        target = {"stage": 920, "preset": "III", "soul_weapon": {"id": 43, "variant": "Gold-maxed"}}
        key = feature.key_of("mpw18", target)

        def row(rate, start, span):
            return {"rate_per_hour": rate, "measured_at": start + span, "window_start": start,
                    "window_end": start + span, "span": span, "revision": "r", "config_index": key,
                    "episode_since": start, "capture_epoch": 0, "source": "observed_window"}
        saved = {"config_rate_history": {"version": 1, "configs": {key: {
            "mode": "mpw18", "target": target, "revision": "r",
            "rates": {"cubes": row(12911204.3, 100.0, 11.375), "gold": row(0.0, 200.0, 0.125),
                      "soul_green": row(1737432058.8, 300.0, 593.75)}}}}}
        sections = {}
        ports = NS(store=NS(saved=saved, register=sections.__setitem__, save=lambda: None),
                   clock=NS(wall=lambda: 10000.0, monotonic=lambda: 10000.0),
                   last_input=lambda: None, enabled=lambda: True,
                   on_relaunch=lambda *a: None, on_action=lambda *a: None, respond=lambda value: value)
        table = {"fields": ["drop"], "stages": [["W"] for _ in range(1000)]}
        built = feature.rate_history(
            ports, production_rules, {"state": lambda: {"mode": "mpw18", "state": "farming"},
                                      "on_setup_verified": lambda *a: None, "mode_epoch": lambda: 0},
            {"loadout": lambda mode: copy.deepcopy(target), "revision": lambda mode: "r"},
            {"on_read": lambda callback: (lambda: None)},
            {"on_repair": lambda *a: None}, table)
        kept = sections["config_rate_history"]()["configs"][key]["rates"]
        self.assertEqual(sorted(kept), ["soul_green"])
