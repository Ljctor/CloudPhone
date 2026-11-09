"""Stale checks request real readers and the existing resource actor only."""
import asyncio
import importlib.util
from pathlib import Path
from types import SimpleNamespace as NS
import unittest

ROOT = Path(__file__).parent

def load(path):
    spec = importlib.util.spec_from_file_location('progression_test_' + path.replace('/', '_'), ROOT / (path + '.py'))
    mod = importlib.util.module_from_spec(spec); spec.loader.exec_module(mod); return mod

feature, rules = load('features/progression'), load('features/game_rules')


class Freshness(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.now, self.enabled = 1000, True
        self.facts, self.callbacks, self.requests, self.reads = {}, [], [], []
        self.view = {'at': self.now, 'look': {'screen': 'battle', 'plain': True, 'overlays': []}}
        async def require(fields, max_age): self.reads.append(fields); return {}
        self.game = {'facts': lambda: self.facts, 'view': lambda: self.view,
                     'on_read': self.callbacks.append, 'require': require}
        self.ports = NS(clock=NS(wall=lambda: self.now), enabled=lambda: self.enabled,
            t=lambda text, **params: {'template': text, 'params': params},
            store=NS(saved={}, register=lambda *args: None, save=lambda: None))
        self.part = feature.progression(self.ports, self.game, rules,
            historical=[{'screen': 'character_enhance', 'label': 'Character',
                         'details': [{'label': 'Level', 'value': 100}], 'example': {'captured': 10}}],
            resource_refresh={'state': lambda: {}, 'request_refresh': lambda fields: self.requests.extend(fields)})

    async def test_stale_visible_reads_and_inventory_delegation(self):
        await self.part['api']['tick']()
        self.assertEqual(self.reads, [['stage']])
        self.assertEqual(set(self.requests), {'weapon_l3', 'accessory_l3'})
        await self.part['api']['tick']()
        self.assertEqual(len(self.reads), 1, 'unread fields do not cause a capture loop')
        self.assertEqual(len(self.requests), 2)

    async def test_unsupported_history_is_not_retimestamped(self):
        await self.part['api']['tick']()
        state = self.part['api']['state']()
        archived = next(row for row in state['items'] if row.get('historical'))
        self.assertEqual(archived['source_at'], 10)
        self.assertEqual(archived['state'], 'unsupported')
        self.assertEqual(next(row for row in state['items'] if row['id'] == 'exp')['state'], 'unsupported')

    async def test_lower_bound_check_keeps_original_source_date(self):
        self.facts['highest'] = {'value': 1010, 'seen': 100, 'verified': False}
        self.callbacks[0]({'at': self.now, 'values': {'stage': 970}})
        highest = next(row for row in self.part['api']['state']()['items'] if row['id'] == 'highest')
        self.assertEqual(highest['state'], 'checked')
        self.assertEqual(highest['source_at'], 100)
        self.assertEqual(highest['checked_at'], 1000)
        self.assertFalse(highest['verified'], 'fresh audit does not invent current acquisition proof')
        self.now += 301
        highest = next(row for row in self.part['api']['state']()['items'] if row['id'] == 'highest')
        self.assertEqual(highest['state'], 'due')

    async def test_disabled_or_stale_view_cannot_trigger_a_scan(self):
        self.enabled = False
        await self.part['api']['tick']()
        self.assertEqual(self.reads, [])
        self.assertEqual(self.requests, [])
        self.enabled = True; self.view['at'] = 1
        await self.part['api']['tick']()
        self.assertEqual(self.reads, [], 'no navigation or stale-frame reading is attempted')

    async def test_delayed_reader_cannot_reverse_newer_failed_check(self):
        self.callbacks[0]({'at': 1000, 'values': {'stage': None}})
        self.callbacks[0]({'at': 999, 'values': {'stage': 970}})
        highest = next(row for row in self.part['api']['state']()['items'] if row['id'] == 'highest')
        self.assertEqual(highest['state'], 'due')
        self.assertEqual(highest['checked_at'], 1000)


if __name__ == '__main__': unittest.main()
