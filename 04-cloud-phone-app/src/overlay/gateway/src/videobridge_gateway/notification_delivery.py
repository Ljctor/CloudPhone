"""One bounded delivery queue for gateway, plugins and deployment notices.

Only delivery metadata is persisted: never topics, message bodies or action tokens.
Queued messages are coalesced after an outage; expired action buttons are omitted.
"""
import asyncio
from collections import OrderedDict
import hashlib
import logging
import random
import time


class NotificationDelivery:
    MIN_INTERVAL = 60
    DEDUP_SECONDS = 1800
    DAILY_LIMIT = 200
    MAX_PENDING = 20

    def __init__(self, transport, clock=time.time, save=None, restored=None):
        self.transport, self.clock, self.save = transport, clock, save
        state = restored or {}
        self.next_at = float(state.get('next_at', 0))
        self.day_started = float(state.get('day_started', clock()))
        self.sent_today = int(state.get('sent_today', 0))
        self.recent = dict(state.get('recent', {}))
        self.failures = 0
        self.pending = OrderedDict()
        self.lock = asyncio.Lock()
        self.worker = None
        self.last_status = None

    def status(self):
        return {'pending': len(self.pending), 'next_attempt_at': self.next_at,
                'sent_today': self.sent_today, 'daily_limit': self.DAILY_LIMIT,
                'last_http_status': self.last_status}

    def persist(self):
        now = self.clock()
        self.recent = {k: t for k, t in self.recent.items() if now - t < self.DEDUP_SECONDS}
        if self.save:
            try:
                self.save({'next_at': self.next_at, 'day_started': self.day_started,
                           'sent_today': self.sent_today, 'recent': self.recent})
            except OSError:
                logging.warning('Notification delivery metadata could not be saved')

    def due(self):
        now = self.clock()
        if now >= self.day_started + 86400:
            self.day_started, self.sent_today = now, 0
        return max(self.next_at, self.day_started + 86400 if self.sent_today >= self.DAILY_LIMIT else 0)

    async def submit(self, url, text, headers):
        """Accepts the alert for the user's phone and answers True: delivered
        now, queued (the worker owns its retries and its quota backoff), or
        already delivered within the dedup window. Callers must not resubmit
        on False-looking outcomes: a queued or repeated message is in this
        queue's hands, and a caller that re-accepts it every few seconds
        inflates the coalescing count, which changes the delivered text and
        defeats the dedup, so the phone hears the same incident again and
        again."""
        # Group messages by destination, title and text; changing action tokens
        # must not turn a repeated incident into a new phone notification.
        key = hashlib.sha256((url + '\0' + headers.get('Title', '') + '\0' + text).encode()).hexdigest()
        async with self.lock:
            now = self.clock()
            if key in self.recent and now - self.recent[key] < self.DEDUP_SECONDS:
                return True
            if key in self.pending:
                self.pending[key]['repeats'] += 1
                return True
            if len(self.pending) >= self.MAX_PENDING:
                # Retain the newest representative, not an unbounded backlog.
                self.pending.popitem(last=False)
            self.pending[key] = {'url': url, 'text': text, 'headers': dict(headers), 'repeats': 1}
            if now < self.due():
                self.pending[key]['headers'].pop('Actions', None)
            else:
                await self.flush()
            if self.pending and (self.worker is None or self.worker.done()):
                self.worker = asyncio.create_task(self.run())
            return True

    async def flush(self):
        """Called under lock; send at most one request for the current batch."""
        if not self.pending or self.clock() < self.due():
            return False
        # A batch never mixes destinations. This also protects a changed topic.
        first = next(iter(self.pending.values()))
        url, title, priority = first['url'], first['headers'].get('Title'), first['headers'].get('Priority')
        # Nor priorities: a critical alert is never folded into an ordinary one.
        batch = [(key, item) for key, item in self.pending.items()
                 if item['url'] == url and item['headers'].get('Title') == title
                 and item['headers'].get('Priority') == priority]
        key, item = batch[-1]
        headers = dict(item['headers'])
        text = item['text']
        repeats = sum(row['repeats'] for _, row in batch)
        if len(batch) > 1 or repeats > 1:
            text = f'{repeats} notifications regroupées. Dernière alerte :\n{text}'
            headers.pop('Actions', None)
        result = await self.transport(url, text.encode()[:4000].decode('utf-8', errors='ignore'), headers)
        now = self.clock()
        status = self.last_status = result.get('status')
        if status is not None and 200 <= status < 300:
            self.sent_today += 1
            self.failures = 0
            self.next_at = now + self.MIN_INTERVAL
            for key, _ in batch:
                self.pending.pop(key, None)
                self.recent[key] = now
            self.persist()
            return True
        retryable = status is None or status in (408, 429) or status >= 500
        if not retryable:
            for key, _ in batch:
                self.pending.pop(key, None)
                self.recent[key] = now
            self.next_at = now + self.MIN_INTERVAL
            logging.warning('Notification refused permanently: HTTP %s', status)
        else:
            self.failures += 1
            delay = min(1800, 15 * 2 ** min(self.failures - 1, 7))
            # A quota rejection without a delay must not trigger rapid retries.
            delay = max(delay, result.get('retry_after') or (3600 if status == 429 else 0))
            self.next_at = now + delay + random.uniform(0, min(30, delay * .1))
            for _, row in batch:
                row['headers'].pop('Actions', None)
            logging.warning('Notification delayed: HTTP %s; retry in %ss', status or 'unavailable', round(self.next_at - now))
        self.persist()
        return False

    async def run(self):
        while self.pending:
            await asyncio.sleep(max(.05, self.due() - self.clock()))
            async with self.lock:
                await self.flush()

    async def clear(self):
        if self.worker:
            self.worker.cancel()
            await asyncio.gather(self.worker, return_exceptions=True)
        self.worker = None
        self.pending.clear()
