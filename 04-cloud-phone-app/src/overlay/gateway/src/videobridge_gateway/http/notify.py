"""Phone alerts over HTTP:

    GET  /api/v1/notify                        {available, enabled, topic, url}
    POST /api/v1/notify {enabled[, newTopic]}  turns them on or off
    POST /api/v1/notify/test                   one test alert

and send(), which the gateway's events and the plugins call (see
core/alerts.py for the rules, adapters/ntfy.py for the post). The state is
kept in FILE through adapters/host_files.py.
"""

import json
import logging

from aiohttp import web

from ..adapters import host_files, ntfy
from ..core import alerts
from ..notification_delivery import NotificationDelivery

# file: the saved state's path, set by load(); empty: alerts unavailable.
STATE = {"file": "", "enabled": False, "topic": None}
DELIVERY = NotificationDelivery(ntfy.post)


def load(path):
    """Reads the saved state; a missing or broken file means off."""
    global DELIVERY
    STATE["file"] = path or ""
    restored = None
    if path:
        try:
            restored = json.loads(host_files.read_file(path + '.delivery.json', encoding='utf-8'))
        except (ValueError, TypeError, OSError):
            pass
    save = (lambda state: host_files.write_private(path + '.delivery.json', json.dumps(state))) if path else None
    try:
        DELIVERY = NotificationDelivery(ntfy.post, save=save, restored=restored)
    except (ValueError, TypeError, AttributeError):
        DELIVERY = NotificationDelivery(ntfy.post, save=save)
    if not path:
        return
    try:
        text = host_files.read_file(path, encoding="utf-8")
    except ValueError:
        text = None
    STATE.update(alerts.parse_saved(text))


def configure(enabled, new_topic=False):
    STATE.update(alerts.configure(STATE, enabled, new_topic))
    if STATE["file"]:
        host_files.write_private(STATE["file"], alerts.saved_text(STATE))
    return alerts.describe(STATE, bool(STATE["file"]))


async def send(text, title="Cloud Phone", tags=None, force=False, actions=None, priority=None):
    """Posts one alert; True when ntfy.sh took it. Never raises. actions:
    its buttons ({label, url, body, headers}: see alerts.actions_header);
    priority: ntfy's (alerts.PRIORITIES, "urgent" for a critical one)."""
    url = alerts.url(STATE, force)
    if url is None:
        return False
    try:
        headers = alerts.headers(title, tags, actions, priority)
    except ValueError as e:
        logging.warning(f"Alert's buttons left out: {e}")
        headers = alerts.headers(title, tags, priority=priority)
    return await DELIVERY.submit(url, text, headers)


async def get_notify(request):
    """GET /api/v1/notify: phone alerts through ntfy.sh, {available,
    enabled, topic, url}."""
    return web.json_response({**alerts.describe(STATE, bool(STATE["file"])),
                              'delivery': DELIVERY.status()}, headers={"Cache-Control": "no-store"})


async def set_notify(request):
    """POST /api/v1/notify {enabled[, newTopic]}: turns alerts on or off;
    the first time (or with newTopic) it makes the random topic."""
    if not STATE["file"]:
        return web.json_response({"error": "Alerts are not set up on this server"}, status=409)
    try:
        data = await request.json()
        enabled, new_topic = data["enabled"], data.get("newTopic", False)
        if not isinstance(enabled, bool) or not isinstance(new_topic, bool):
            raise TypeError("not booleans")
    except (ValueError, KeyError, TypeError):
        return web.json_response({"error": "Expected {enabled: true|false[, newTopic: true]}"}, status=400)
    try:
        if not enabled or new_topic:
            await DELIVERY.clear()
        state = configure(enabled, new_topic)
    except OSError as e:
        logging.warning(f"Alerts not saved: {e!r}")
        return web.json_response({"error": "Could not save the setting"}, status=500)
    logging.info(f"Phone alerts {'on' if enabled else 'off'} (requested by {request.remote})")
    return web.json_response(state)


async def test_notify(request):
    """POST /api/v1/notify/test: one test alert."""
    if not STATE["topic"]:
        return web.json_response({"error": "No topic yet: turn alerts on first"}, status=409)
    sent = await send("Test: the Cloud Phone's alerts arrive", force=True)
    queued = DELIVERY.status()['pending'] > 0
    return web.json_response({"sent": sent, "queued": queued}, status=200 if sent else 202 if queued else 502)


async def deployment_notify(request):
    """Authenticated deployment messages use the same queue and IP budget."""
    if not STATE['enabled']:
        return web.json_response({'error': 'Notifications disabled'}, status=409)
    try:
        data = await request.json()
        fields = [data[name] for name in ('version', 'changes', 'verification')]
        if not all(isinstance(value, str) and value.strip() for value in fields):
            raise ValueError()
        text = 'Version {}\n{}\nVérification : {}'.format(*fields)
        if len(text.encode()) > 3500:
            raise ValueError()
    except (KeyError, ValueError, TypeError):
        return web.json_response({'error': 'Expected version, changes, verification (max 3500 bytes)'}, status=400)
    sent = await send(text, title='Agent Codex — déploiement')
    return web.json_response({'sent': sent, 'delivery': DELIVERY.status()}, status=200 if sent else 202)


async def close(app):
    await DELIVERY.clear()
