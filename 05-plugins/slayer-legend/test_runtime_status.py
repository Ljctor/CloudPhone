"""Deterministic passive registry and provenance checks."""
import importlib.util
from pathlib import Path
import unittest
from types import SimpleNamespace

spec = importlib.util.spec_from_file_location('runtime', Path(__file__).parent / 'features/runtime_status.py')
runtime = importlib.util.module_from_spec(spec)
spec.loader.exec_module(runtime)


class RuntimeTests(unittest.TestCase):
    def test_capture_success_timestamp_is_not_refreshed_by_failed_attempts(self):
        health = {'foreground': True, 'at': 10, 'last_attempt_at': 100,
                  'blind_seconds': 90, 'reason': 'capture_empty', 'consecutive_failures': 4}
        producer = SimpleNamespace(telemetry=lambda: dict(health))
        source = dict(runtime.observation_sources(None, producer))['capture']
        row = source()
        self.assertEqual(row['state'], 'error')
        self.assertEqual(row['at'], 10)
        self.assertEqual(row['health']['blind_seconds'], 90)
        health.update(at=101, blind_seconds=0, reason=None, consecutive_failures=0)
        self.assertEqual(source()['state'], 'observing')

    def test_navigation_reports_current_owner_failure(self):
        reason = {'template': 'panneau non reconnu', 'params': {}}
        row = runtime.navigation_source(lambda: {'mode': 'soul', 'target_revision': 'A', 'tone': 'error'},
            lambda: {'mode': 'soul', 'revision': 'A', 'result': 'failed', 'active': 'stage',
                     'updated_at': 100, 'reason_t': reason})()
        self.assertEqual(row['state'], 'blocked')
        self.assertEqual(row['reason_t'], reason)
        self.assertEqual(row['at'], 100)

    def test_exception_isolation_age_and_no_error_details(self):
        def broken():
            raise ValueError('private transport endpoint')
        ports = SimpleNamespace(clock=SimpleNamespace(wall=lambda: 100))
        state = runtime.runtime_status(ports, [('broken', broken), ('old', lambda: {'at': 10}),
            ('unknown', lambda: {'at': None}), ('new', lambda: {'at': 95})])['api']['state']()
        self.assertEqual([row['id'] for row in state['modules']], ['broken', 'old', 'unknown', 'new'])
        self.assertNotIn('private', str(state))
        self.assertTrue(state['modules'][1]['stale'])
        self.assertIsNone(state['modules'][2]['stale'])
        self.assertFalse(state['modules'][3]['stale'])

    def test_navigation_unknown_route_preserves_destination(self):
        row = runtime.navigation_source(lambda: {'intention': {'destination': 'soul_weapon',
            'route_known': False, 'kind': 'loadout'}})()
        self.assertFalse(row['route_known'])
        self.assertEqual(row['destination'], 'soul_weapon')
        self.assertEqual(row['reason'], 'route unknown')

    def test_idle_navigation_does_not_require_a_route(self):
        row = runtime.navigation_source(lambda: {})()
        self.assertEqual(row['state'], 'idle')
        self.assertIsNone(row['reason'])

    def test_resource_refresh_is_due_for_old_unverified_or_missing_quantities(self):
        ports = SimpleNamespace(clock=SimpleNamespace(wall=lambda: 1000))
        for fact in ({'value': 1, 'seen': 1, 'verified': True},
                     {'value': 1, 'seen': 999, 'verified': False}, {}):
            source = runtime.resource_source(lambda: {'missing': []}, lambda: {'gold': fact}, ('gold',))
            row = runtime.runtime_status(ports, [('resources', source)])['api']['state']()['modules'][0]
            self.assertTrue(row['refresh_needed'])
            self.assertEqual(row['due_count'], 1)
        fresh = runtime.resource_source(lambda: {'missing': []},
                    lambda: {'gold': {'value': 0, 'seen': 999, 'verified': True}}, ('gold',))
        row = runtime.runtime_status(ports, [('resources', fresh)])['api']['state']()['modules'][0]
        self.assertFalse(row['refresh_needed'])
        self.assertEqual(row['quantities'][0]['value'], 0)

    def test_display_source_does_not_expose_internal_metadata(self):
        row = runtime.feature_source(lambda: {'state': 'failed', 'reason_t': {'template': 'failure'},
            'token': 'secret', 'owner': object()})()
        self.assertEqual(set(row), {'state', 'reason_t'})

    def test_reader_latest_outcome_and_unread_readers_are_explicit(self):
        pipeline = SimpleNamespace(
            registry=SimpleNamespace(readers={'gold': None, 'souls': None}),
            telemetry=lambda: {'readers': {'gold': {'at': 1, 'outcome_at': 5, 'outcome': 'error', 'errors': 1}},
                               'reader_running': 0, 'reader_waiting': 0},
            scan_summary=lambda: {'at': 5})
        producer = SimpleNamespace(telemetry=lambda: {})
        readers = dict(runtime.observation_sources(pipeline, producer))['readers']()['readers']
        self.assertEqual(readers[0]['state'], 'error')
        self.assertEqual(readers[0]['at'], 5)
        self.assertEqual(readers[1]['state'], 'waiting')
        self.assertIsNone(readers[1]['at'])

    def test_historical_engraving_success_is_not_current_verification(self):
        row = runtime.engraving_source(lambda: {'engraving': 'real', 'last': {'result': 'done'}})()
        self.assertEqual(row['state'], 'waiting')
        self.assertIsNone(row['at'])


class ClientReportTests(unittest.IsolatedAsyncioTestCase):
    async def test_viewer_reports_cannot_override_another_viewer(self):
        ports = SimpleNamespace(clock=SimpleNamespace(wall=lambda: 100),
                                respond=lambda body, status=200: (status, body))
        registry = runtime.runtime_status(ports, [('overlay', runtime.overlay_source)])
        handler = next(route[2] for route in registry['routes'] if route[0] == 'POST')
        async def send(client, state):
            async def json(): return {'module': 'overlay', 'state': state, 'at': 99, 'client': client}
            return await handler(SimpleNamespace(json=json))
        await send('user-view', 'rendered')
        await send('diagnostic-view', 'waiting')
        self.assertEqual(registry['api']['state']('user-view')['modules'][0]['state'], 'rendered')
        self.assertEqual(registry['api']['state']('diagnostic-view')['modules'][0]['state'], 'waiting')
        self.assertEqual(registry['api']['state']()['modules'][0]['state'], 'unknown')

    async def test_client_reports_are_allowlisted_and_preserve_observation_age(self):
        ports = SimpleNamespace(clock=SimpleNamespace(wall=lambda: 100),
                                respond=lambda body, status=200: (status, body))
        registry = runtime.runtime_status(ports, [('overlay', runtime.overlay_source)])
        handler = next(route[2] for route in registry['routes'] if route[0] == 'POST')
        async def send(body):
            async def json():
                return body
            return await handler(SimpleNamespace(json=json))
        for invalid in ({'module': 'overlay', 'state': 'arbitrary private text', 'at': 95},
                        {'module': 'overlay', 'state': 'rendered', 'at': True},
                        {'module': 'overlay', 'state': 'rendered', 'at': -1000},
                        {'module': [], 'state': 'rendered', 'at': 95},
                        {'module': 'overlay', 'state': 'rendered', 'at': 95, 'token': 'private'}):
            self.assertEqual((await send(invalid))[0], 400)
        self.assertEqual((await send({'module': 'overlay', 'state': 'rendered', 'at': 95}))[0], 200)
        row = registry['api']['state']()['modules'][0]
        self.assertEqual(row['state'], 'rendered')
        self.assertEqual(row['age_seconds'], 5)
        self.assertEqual(row['client']['received_at'], 100)
        self.assertFalse(row['refreshable'])
        selector = runtime.runtime_status(ports, [('mode_selector', runtime.selector_source(lambda: {'mode': 'mpw18'}))])
        selector_report = next(route[2] for route in selector['routes'] if route[0] == 'POST')
        async def selector_json():
            return {'module': 'mode_selector', 'state': 'selected', 'at': 94}
        await selector_report(SimpleNamespace(json=selector_json))
        selected = selector['api']['state']()['modules'][0]
        self.assertIsNone(selected['reason'])
        self.assertEqual(selected['at'], 94)
        self.assertEqual(selected['mode'], 'mpw18')



if __name__ == '__main__':
    unittest.main()
