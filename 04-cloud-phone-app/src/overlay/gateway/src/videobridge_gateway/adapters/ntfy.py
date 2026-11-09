"""HTTP transport only; scheduling belongs to notification_delivery.

Never log the private destination or exception text containing its URL.
"""
import asyncio
from datetime import datetime, timezone
from email.utils import parsedate_to_datetime

import aiohttp


def retry_delay(value):
    if not value:
        return None
    try:
        return max(0, float(value))
    except ValueError:
        try:
            return max(0, (parsedate_to_datetime(value) - datetime.now(timezone.utc)).total_seconds())
        except (ValueError, TypeError, OverflowError):
            return None


async def post(url, text, headers):
    try:
        async with aiohttp.ClientSession(timeout=aiohttp.ClientTimeout(total=10)) as session:
            async with session.post(url, data=text.encode('utf-8'), headers=headers) as response:
                return {'status': response.status, 'retry_after': retry_delay(response.headers.get('Retry-After'))}
    except (aiohttp.ClientError, asyncio.TimeoutError, OSError):
        return {'status': None, 'retry_after': None}
