"""Network outage, quota, duplicates and restart exercise the shared sender."""
import asyncio
from pathlib import Path
import sys
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'src/overlay/gateway/src'))
import videobridge_gateway
videobridge_gateway.__path__.insert(0, str(Path(__file__).resolve().parents[1] / 'src/overlay/gateway/src/videobridge_gateway'))
from videobridge_gateway.notification_delivery import NotificationDelivery
from videobridge_gateway.adapters.ntfy import retry_delay
from videobridge_gateway.http import notify


class DeliveryTests(unittest.IsolatedAsyncioTestCase):
    async def test_first_boot_without_delivery_metadata(self):
        before = notify.DELIVERY
        state = dict(notify.STATE)
        try:
            with patch.object(notify.host_files, 'read_file', return_value=None):
                notify.load('/unused/notify.json')
            self.assertEqual(notify.DELIVERY.status()['pending'], 0)
            self.assertFalse(notify.STATE['enabled'])
        finally:
            await notify.DELIVERY.clear()
            notify.DELIVERY = before
            notify.STATE.update(state)

    async def asyncSetUp(self):
        self.now = 100000
        self.calls, self.saved = [], {}
        self.result = {'status': 200}
        async def transport(url, text, headers):
            self.calls.append((text, headers))
            return self.result
        self.transport = transport
        self.delivery = NotificationDelivery(transport, clock=lambda: self.now,
                                             save=lambda x: self.saved.update(x))

    async def asyncTearDown(self):
        await self.delivery.clear()

    async def submit(self, text='incident', title='plugin'):
        return await self.delivery.submit('https://example.invalid/private', text,
                                         {'Title': title, 'Actions': 'expiring'})

    async def flush(self):
        async with self.delivery.lock:
            return await self.delivery.flush()

    async def test_quota_is_shared_and_survives_restart(self):
        self.result = {'status': 429, 'retry_after': 3600}
        self.assertTrue(await self.submit(), 'a queued alert is accepted, not a failed delivery')
        deadline = self.delivery.next_at
        self.assertGreaterEqual(deadline, self.now + 3600)
        await asyncio.gather(*(self.submit('other ' + str(i)) for i in range(50)))
        self.assertEqual(len(self.calls), 1)
        self.assertLessEqual(len(self.delivery.pending), 20)
        restored = NotificationDelivery(self.transport, clock=lambda: self.now, restored=self.saved)
        try:
            await restored.submit('https://example.invalid/new-topic', 'restart', {'Title': 'agent'})
            self.assertEqual(len(self.calls), 1)
            self.assertEqual(restored.next_at, deadline)
        finally:
            await restored.clear()
        self.now = deadline
        self.result = {'status': 200}
        self.assertTrue(await self.flush())
        self.assertEqual(len(self.calls), 2)
        self.assertIn('notifications regroupées', self.calls[-1][0])
        self.assertNotIn('Actions', self.calls[-1][1])
        self.assertEqual(len(self.delivery.pending), 0)

    async def test_dedup_and_permanent_errors(self):
        self.assertTrue(await self.submit())
        self.assertTrue(await self.submit(), 'already on the phone: accepted, never resubmitted')
        self.assertEqual(len(self.calls), 1)
        await self.submit('next')
        self.now += 60
        self.result = {'status': 403}
        await self.flush()
        self.assertEqual(len(self.delivery.pending), 0)
        await self.submit('next')
        self.assertEqual(len(self.calls), 2)

    async def test_backoff_and_budget(self):
        self.result = {'status': 503}
        await self.submit()
        first_delay = self.delivery.next_at - self.now
        self.now = self.delivery.next_at
        await self.flush()
        self.assertGreaterEqual(self.delivery.next_at - self.now, first_delay)
        self.delivery.sent_today = self.delivery.DAILY_LIMIT
        self.assertGreaterEqual(self.delivery.due(), self.delivery.day_started + 86400)
        self.assertEqual(len(self.calls), 2)
        self.assertEqual(retry_delay('60'), 60)
        self.assertIsNone(retry_delay('invalid'))

    async def test_batches_preserve_sender_identity(self):
        self.delivery.next_at = self.now + 60
        await self.submit('plugin error')
        await self.submit('deployment', title='Agent Codex')
        self.now += 60
        self.assertTrue(await self.flush())
        self.assertEqual(self.calls[-1][1]['Title'], 'plugin')
        self.assertEqual(len(self.delivery.pending), 1)
        self.assertNotIn('Actions', self.calls[-1][1])

    async def test_an_urgent_alert_is_never_folded_into_ordinary_ones(self):
        """A critical alert (Cloud Phone takes the game back) keeps its own
        priority: never grouped with, nor flattened by, ordinary alerts."""
        from videobridge_gateway.core import alerts
        self.assertEqual(alerts.headers('plugin', priority='urgent')['Priority'], 'urgent')
        self.assertNotIn('Priority', alerts.headers('plugin'))
        self.assertNotIn('Priority', alerts.headers('plugin', priority='loud'))
        self.delivery.next_at = self.now + 60
        await self.submit('ordinary')
        await self.delivery.submit('https://example.invalid/private', 'takes over',
                                   {'Title': 'plugin', 'Priority': 'urgent'})
        self.now += 60
        self.assertTrue(await self.flush())
        self.assertNotIn('Priority', self.calls[-1][1])
        self.now += 60
        self.assertTrue(await self.flush())
        self.assertEqual((self.calls[-1][0], self.calls[-1][1].get('Priority')), ('takes over', 'urgent'))


    async def test_a_caller_that_resubmits_cannot_defeat_the_dedup(self):
        """The watchdog used to read queued or deduplicated as a transport
        failure and resubmit every 30 s; the growing coalescing count then
        changed the delivered text and the phone heard one incident again
        and again. Accepting the resubmit keeps the delivered text stable."""
        self.assertTrue(await self.submit())
        for _ in range(5):
            self.now += 30
            self.assertTrue(await self.submit(), 'accepted: the worker owns the delivery')
        self.assertEqual(len(self.calls), 1, 'no repeated phone alert for one identical text')
        self.now += 1800
        self.assertTrue(await self.submit(), 'past the dedup window: the incident is said again')
        self.assertEqual(len(self.calls), 2)
        self.assertNotIn('notifications regroupées', self.calls[-1][0],
                         'no resubmit, no artificial grouping count')


if __name__ == '__main__':
    unittest.main()
