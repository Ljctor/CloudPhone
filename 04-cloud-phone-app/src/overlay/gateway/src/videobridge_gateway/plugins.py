"""
Optional features installed beside the app, one directory per plugin:

    PLUGINS_DIR/<id>/plugin.json   {"id": "<id>", "title": "...", "version": "...", "api": 1}
    PLUGINS_DIR/<id>/page.js       optional ES module loaded by the page; it
                                   may import the other *.js files beside it
    PLUGINS_DIR/<id>/gateway.py    optional, defines setup(context)

The directory belongs to root (an install script puts plugins there), so the
gateway runs their code like its own. A plugin that fails to load is logged
and skipped; the gateway and the other plugins keep working. When its
manifest could be read, GET /api/v1/plugins still lists it, with "error" and
without "page".

"api" is the plugin API the plugin was written for, API_VERSION here (a
number, or a "major.minor" string): a plugin whose major differs is refused.
Without it, 1 (the API before the field existed). Additions to the API keep
the major; a change that breaks plugins raises it.

Plugins share one screenshot: context.screenshot(max_age=S) gives the last
capture when it is younger than S seconds, or joins the capture under way,
instead of asking the emulator again. The captures each plugin started are
counted (GET /api/v1/state?details=1, "plugins"). Pixel analysis goes
through context.analyse(fn, *args), in two bounded resource workers.
context.detect(fn, *args) uses one separate bounded detector worker so resource
readers cannot occupy its executor slots. Python threads still share the GIL.
Both pools belong to the gateway application and are joined on cleanup.

What the user does: context.last_input() is the last touch, swipe or key
from any page ({monotonic, wall} seconds, None since the gateway started;
see http/activity.py), context.viewers() the viewers connected now, so
that what a plugin does on its own can wait while someone plays. Both are
additions to API 1: a plugin for older gateways checks they exist. So is
context.add_delete(path, handler), beside add_get and add_post. And
buttons in a phone alert: context.action_token(path, seconds) gives a
one-time token for one POST to the plugin's path (core/actions.py: short-
lived, spent once, never the page token, which must not reach ntfy.sh),
context.revoke_action(token) withdraws it, and context.notify(text,
actions=[{label, path, body, token}]) puts the buttons in the alert, each
posting body to the gateway's address as the phone reaches it.
context.log(level, text, notify=False, **params) is one record of the
gateway's log tagged with the plugin's id as its source (logs.log), so that
the page shows a plugin's records apart: an addition to API 1 too.

A plugin may keep files in its own data directory, DATA_DIR/<id>
(--plugin_data, /var/lib/cloudphone/plugins on a server), created by the
gateway, owned by its user, mode 700, kept across upgrades: context.data_dir,
None when the gateway has none.

The page lists plugins with GET /api/v1/plugins and imports each page.js from
/plugins/<id>/page.js (every top-level *.js file is served there). A plugin's own API lives under /api/v1/plugins/<id>/,
behind the same origin and page-token checks as the rest of the API.
"""

import asyncio
import concurrent.futures
import importlib.util
import json
import logging
import os
import re
import time
from collections import deque

from aiohttp import web

from . import logs
from .core import actions as action_tokens

# The plugin API's major version (see "api" above).
API_VERSION = 1
ID_RE = re.compile(r"^[a-z0-9][a-z0-9-]{0,31}$")
SCRIPT_RE = re.compile(r"^[a-z0-9][a-z0-9_-]{0,63}\.js$")
class AnalysisLane:
    """An app-owned pool with no executor backlog. Cancellation of an
    awaiter cannot free a slot while its Python function is still running.
    Threads isolate scheduling lanes, not Python's GIL; latency is measured."""

    def __init__(self, workers, name):
        self._pool = concurrent.futures.ThreadPoolExecutor(max_workers=workers, thread_name_prefix=name)
        self._slots = asyncio.Semaphore(workers)
        self._closed = False
        self._running = set()
        self._waiting = 0
        self.completed = self.errors = 0
        self.last_wait_seconds = self.last_run_seconds = None

    async def run(self, fn, *args):
        began = time.monotonic()
        self._waiting += 1
        try:
            await self._slots.acquire()
        finally:
            self._waiting -= 1
        if self._closed:
            self._slots.release()
            raise RuntimeError("plugin analysis is closed")
        loop = asyncio.get_running_loop()
        self.last_wait_seconds = time.monotonic() - began
        started = time.monotonic()
        try:
            future = self._pool.submit(fn, *args)
        except BaseException:
            self._slots.release()
            raise
        wrapped = asyncio.wrap_future(future, loop=loop)
        self._running.add(wrapped)

        def done(value):
            self._running.discard(value)
            self._slots.release()
            self.last_run_seconds = time.monotonic() - started
            self.completed += 1
            if not value.cancelled() and value.exception() is not None:
                self.errors += 1

        wrapped.add_done_callback(done)
        return await asyncio.shield(wrapped)

    def stats(self):
        return {"running": len(self._running), "waiting": self._waiting,
                "completed": self.completed, "errors": self.errors,
                "last_wait_seconds": self.last_wait_seconds, "last_run_seconds": self.last_run_seconds}

    async def close(self):
        self._closed = True
        if self._running:
            await asyncio.gather(*tuple(self._running), return_exceptions=True)
        # All submitted functions have finished; joining threads cannot block
        # on plugin work and does not leave an executor alive after cleanup.
        self._pool.shutdown(wait=True, cancel_futures=True)


class Analysis:
    def __init__(self):
        self.detector = AnalysisLane(1, "plugin-detector")
        self.resources = AnalysisLane(2, "plugin-analysis")

    async def close(self):
        await asyncio.gather(self.detector.close(), self.resources.close())

    def stats(self):
        return {"detector": self.detector.stats(), "resources": self.resources.stats()}


class CaptureError(RuntimeError):
    """Transport failure with an allowlisted, address-free diagnostic code."""

    CODES = frozenset({"deadline_exceeded", "unavailable", "resource_exhausted",
                       "cancelled", "permission_denied", "unauthenticated",
                       "invalid_argument", "internal", "unknown", "invalid_frame"})

    def __init__(self, code):
        self.code = code if code in self.CODES else "unknown"
        super().__init__(self.code)


class Screenshots:
    """One physical capture at a time, shared by all plugins.

    max_age=0 never reuses a completed capture, but joins an in-flight
    capture in the current input generation. Positive max_age also permits
    a completed capture or flight whose acquisition start is younger than
    that age. An old/invalidated flight finishes before a replacement starts:
    callers wait rather than creating an unbounded capture queue. Cancelling
    a waiter never cancels the shared producer. Timestamps mark acquisition
    start, conservatively, rather than completion or analysis time.
    """

    def __init__(self, capture, last_input=None, timeout_seconds=5):
        self._capture = capture
        self.timeout_seconds = timeout_seconds
        self._last_input = last_input
        self._input_mark = None
        self._generation = 0
        self._last = None      # (monotonic acquisition start, generation, value)
        self._flight = None    # (monotonic acquisition start, generation, task)
        self._closed = False
        self.counts = {}
        self._times = deque(maxlen=4)
        self.requests = self.cache_hits = self.joins = self.errors = self.completed = 0
        self.last_latency_seconds = None
        self.attempts = self.succeeded = self.timeouts = 0
        self.last_attempt_at = self.last_success_at = self.last_failure_at = None
        self.last_error = self.last_failure_latency_seconds = None
        self.current_error = self._outage_started = None

    def captured_at(self, shot):
        """Acquisition start (Unix seconds), never analysis completion time."""
        return next((stamp for value, stamp in self._times if value is shot), None)

    def stale(self):
        self._generation += 1

    def _refresh_input(self):
        value = self._last_input() if self._last_input else None
        mark = value.get("monotonic") if value else None
        if mark is not None and mark != self._input_mark:
            self._input_mark = mark
            self.stale()

    def _young(self, entry, now, max_age):
        return entry is not None and entry[1] == self._generation and now - entry[0] < max_age

    async def _produce(self):
        # Bound alternate producers too; drain cancellation before replacement.
        return await asyncio.wait_for(self._capture(), timeout=self.timeout_seconds)

    async def _result(self, task):
        try:
            return await asyncio.shield(task)
        except (CaptureError, asyncio.TimeoutError):
            # Preserve the screenshot API's unavailable-frame result. The done
            # callback retains the producer's classified failure diagnostics.
            return None

    async def get(self, plugin_id, max_age=0):
        self.requests += 1
        loop = asyncio.get_running_loop()
        while not self._closed:
            self._refresh_input()
            now = loop.time()
            if self._young(self._last, now, max_age):
                self.cache_hits += 1
                return self._last[2]
            flight = self._flight
            if flight is not None:
                usable = flight[1] == self._generation and (max_age == 0 or self._young(flight, now, max_age))
                self.joins += 1
                value = await self._result(flight[2])
                self._refresh_input()
                if usable and flight[1] == self._generation:
                    return value
                # A completed task can return without yielding. Let its queued
                # done callback clear the stale flight before retrying, otherwise
                # this loop can starve every HTTP/WebSocket request indefinitely.
                await asyncio.sleep(0)
                continue
            started = time.time()
            self.attempts += 1
            self.last_attempt_at = started
            entry = (now, self._generation, loop.create_task(self._produce()))
            self._flight = entry
            self.counts[plugin_id] = self.counts.get(plugin_id, 0) + 1

            def done(task):
                if self._flight is entry:
                    self._flight = None
                self.last_latency_seconds = loop.time() - entry[0]
                self.completed += 1
                if task.cancelled():
                    return
                error = task.exception()
                if error is not None or not task.result():
                    self.errors += 1
                    self.last_failure_at = time.time()
                    self.last_failure_latency_seconds = self.last_latency_seconds
                    # Fixed categories: exception strings can contain credentials.
                    self.last_error = ("timeout" if isinstance(error, asyncio.TimeoutError)
                                       else error.code if isinstance(error, CaptureError)
                                       else "capture_error" if error is not None else "empty_frame")
                    if self.last_error in ("timeout", "deadline_exceeded"):
                        self.timeouts += 1
                    if self._outage_started is None:
                        self._outage_started = loop.time()
                    if self.current_error != self.last_error:
                        logs.log("warning", "gateway", "Screenshot capture unavailable: {code}",
                                 code=self.last_error)
                    self.current_error = self.last_error
                    return
                if self.current_error is not None:
                    logs.log("normal", "gateway", "Screenshot capture recovered after {seconds} seconds",
                             seconds=round(loop.time() - self._outage_started, 3))
                    self.current_error = self._outage_started = None
                self.succeeded += 1
                self.last_success_at = time.time()
                self._times.append((task.result(), started))
                if self._last is None or self._last[0] <= entry[0]:
                    self._last = (entry[0], entry[1], task.result())

            entry[2].add_done_callback(done)
            value = await self._result(entry[2])
            self._refresh_input()
            if entry[1] == self._generation:
                return value
        raise RuntimeError("plugin capture is closed")

    def stats(self):
        now = time.monotonic()
        return {"requests": self.requests, "completed": self.completed, "errors": self.errors,
                "attempts": self.attempts, "succeeded": self.succeeded, "timeouts": self.timeouts,
                "timeout_seconds": self.timeout_seconds, "last_error": self.last_error,
                "current_error": self.current_error,
                "outage_age_seconds": now - self._outage_started if self._outage_started is not None else None,
                "last_attempt_at": self.last_attempt_at, "last_success_at": self.last_success_at,
                "last_failure_at": self.last_failure_at,
                "last_failure_latency_seconds": self.last_failure_latency_seconds,
                "in_flight_age_seconds": now - self._flight[0] if self._flight else None,
                "cache_hits": self.cache_hits, "joins": self.joins, "in_flight": self._flight is not None,
                "last_latency_seconds": self.last_latency_seconds,
                "last_age_seconds": now - self._last[0] if self._last else None,
                "last_valid": self._last is not None and self._last[1] == self._generation}

    async def close(self):
        self._closed = True
        if self._flight:
            task = self._flight[2]
            task.cancel()
            await asyncio.gather(task, return_exceptions=True)


class PluginContext:
    """What a plugin's gateway.py may use. Passed to setup(context)."""

    def __init__(self, app, plugin_id, directory, screenshot, adb, notify=None, title=None, data_dir=None,
                 screenshots=None, activity=None, actions=None):
        self.app = app
        self.id = plugin_id
        self.directory = directory
        # Where the plugin may write its own files (its code directory
        # belongs to root), or None.
        self.data_dir = data_dir
        self.prefix = f"/api/v1/plugins/{plugin_id}"
        self._screenshots = screenshots or Screenshots(screenshot, activity.last if activity else None)
        self._analysis = app.get("plugin_analysis")
        if self._analysis is None:
            self._analysis = app["plugin_analysis"] = Analysis()
        self._adb = adb
        self._notify = notify
        self._title = title or plugin_id
        self._activity = activity
        # The gateway's one-time action tokens (http/session.py's ACTIONS).
        self._actions = actions if actions is not None else {}

    def add_get(self, path, handler):
        """GET /api/v1/plugins/<id><path>."""
        self.app.router.add_get(f"{self.prefix}{path}", handler)

    def add_post(self, path, handler):
        """POST /api/v1/plugins/<id><path>; the page token is checked."""
        self.app.router.add_post(f"{self.prefix}{path}", handler)

    def add_delete(self, path, handler):
        """DELETE /api/v1/plugins/<id><path>; the page token is checked.
        An addition to API 1."""
        self.app.router.add_delete(f"{self.prefix}{path}", handler)

    async def screenshot(self, max_age=0):
        """Android's screen as (width, height, RGB888 bytes), or None. With
        max_age (seconds), a capture that young may be given instead of a
        new one (shared by every plugin)."""
        return await self._screenshots.get(self.id, max_age)

    def invalidate_screenshots(self):
        """Invalidate captures across an application/process transition."""
        self._screenshots.stale()

    def screenshot_time(self, shot):
        """Acquisition time of a recent screenshot, None when unknown."""
        return self._screenshots.captured_at(shot)

    async def adb(self, *args, timeout=10):
        """Runs `adb -s <emulator> ARGS...`; returns (exit code, stdout)."""
        changes_screen = args[:2] == ("shell", "input") or (
            len(args) == 2 and args[0] == "shell" and re.search(r"(?:^|;)\s*input\s", args[1]) is not None)
        if changes_screen:
            self._screenshots.stale()
        try:
            return await self._adb(*args, timeout=timeout)
        finally:
            if changes_screen:
                # The screen is about to change: no capture from before.
                self._screenshots.stale()

    async def analyse(self, fn, *args):
        """fn(*args) in a worker thread, for work that would hold the event
        loop (pixel loops over a screenshot): the gateway keeps answering
        meanwhile. fn must not touch the event loop nor shared state the
        plugin's handlers change; it returns what it found."""
        return await self._analysis.resources.run(fn, *args)

    async def detect(self, fn, *args):
        """Screen detection on a bounded lane separate from resource readers."""
        return await self._analysis.detector.run(fn, *args)

    async def notify(self, text, actions=None, priority=None):
        """Sends text to the user's phone when they turned alerts on (ntfy,
        see http/notify.py), titled with the plugin's name; True when sent.
        actions: its buttons, [{label, path, body, token}] (token: from
        action_token for that path), at most 3. priority: "urgent" for a
        critical alert (core/alerts.PRIORITIES)."""
        if not self._notify:
            return False
        extra = {"priority": priority} if priority else {}
        if not actions:
            return await self._notify(text, title=self._title, **extra)
        base = self.app.get("public_url") or ""
        buttons = [{"label": action["label"], "url": f"{base}{self.prefix}{action['path']}",
                    "body": action.get("body"),
                    "headers": {action_tokens.ACTION_HEADER: action["token"]}} for action in actions]
        return await self._notify(text, title=self._title, actions=buttons, **extra)

    def action_token(self, path, seconds):
        """A one-time token for one POST to /api/v1/plugins/<id><path>
        within seconds (at most core/actions.MAX_SECONDS), for a phone
        alert's buttons."""
        return action_tokens.issue(self._actions, f"{self.prefix}{path}", time.time(), seconds)

    def revoke_action(self, token):
        """The alert is out of date: its token no longer works."""
        action_tokens.revoke(self._actions, token)

    def last_input(self):
        """The user's last touch, swipe or key, from any page: {monotonic,
        wall} (seconds), or None since the gateway started."""
        return self._activity.last() if self._activity else None

    def viewers(self):
        """The viewers connected now."""
        return self._activity.viewers() if self._activity else 0

    def log(self, level, text, notify=False, **params):
        """One record of the gateway's log whose source is the plugin's id:
        level "normal", "warning" or "error"; notify: worth attention, a
        mark only (the page pops nothing up; the phone alert is notify()).
        With params, text is a template filled with them. An addition
        to API 1."""
        logs.log(level, self.id, text, notify, **params)

    def json(self, value, status=200):
        return web.json_response(value, status=status, headers={"Cache-Control": "no-store"})


def read_manifest(directory):
    with open(os.path.join(directory, "plugin.json"), "r", encoding="utf-8") as f:
        manifest = json.load(f)
    plugin_id = manifest.get("id")
    if not isinstance(plugin_id, str) or not ID_RE.match(plugin_id):
        raise ValueError(f"invalid plugin id {plugin_id!r}")
    if plugin_id != os.path.basename(directory):
        raise ValueError(f"plugin id {plugin_id!r} differs from its directory name")
    return {
        "id": plugin_id,
        "title": str(manifest.get("title", plugin_id))[:64],
        "version": str(manifest.get("version", ""))[:32],
        "api": manifest.get("api", 1),
    }


def api_major(api):
    """The major of a manifest's "api" (1, or "1.2"), or None if malformed."""
    if isinstance(api, int) and not isinstance(api, bool):
        return api
    if isinstance(api, str) and re.match(r"^[0-9]{1,4}(\.[0-9]{1,4})?$", api):
        return int(api.split(".")[0])
    return None


def plugin_data_dir(data_dir, plugin_id):
    """DATA_DIR/<id>, created if needed, or None (no DATA_DIR, or not writable)."""
    if not data_dir:
        return None
    path = os.path.join(data_dir, plugin_id)
    try:
        os.makedirs(path, mode=0o700, exist_ok=True)
    except OSError as e:
        logging.warning(f"Plugin {plugin_id}: no data directory {path}: {e}")
        return None
    return path


def load_plugins(app, plugins_dir, screenshot, adb, notify=None, data_dir=None, activity=None, actions=None):
    """Registers every plugin found in plugins_dir; returns their manifests.
    data_dir: the parent of the plugins' data directories, or None.
    activity: last() and viewers(), the user's activity (http/activity.py).
    actions: the one-time action tokens the guard accepts (http/session.py)."""
    loaded = []
    screenshots = Screenshots(screenshot, activity.last if activity else None)
    app["plugin_screenshots"] = screenshots
    analysis = app["plugin_analysis"] = Analysis()

    async def cleanup(application):
        await screenshots.close()
        await analysis.close()

    app.on_cleanup.append(cleanup)
    if not plugins_dir or not os.path.isdir(plugins_dir):
        return loaded
    for name in sorted(os.listdir(plugins_dir)):
        directory = os.path.join(plugins_dir, name)
        if not os.path.isdir(directory):
            continue
        manifest = None
        try:
            manifest = read_manifest(directory)
            plugin_id = manifest["id"]
            api = manifest.pop("api")
            if api_major(api) != API_VERSION:
                raise ValueError(f"written for plugin API {api!r}, this gateway has API {API_VERSION}: "
                                 "install the plugin from the same release")
            for script in sorted(os.listdir(directory)):
                if SCRIPT_RE.match(script) and os.path.isfile(os.path.join(directory, script)):
                    app.router.add_get(f"/plugins/{plugin_id}/{script}",
                                       page_handler(os.path.join(directory, script)))
            if os.path.isfile(os.path.join(directory, "page.js")):
                manifest["page"] = f"/plugins/{plugin_id}/page.js"
            code = os.path.join(directory, "gateway.py")
            if os.path.isfile(code):
                spec = importlib.util.spec_from_file_location(f"cloudphone_plugin_{plugin_id.replace('-', '_')}", code)
                module = importlib.util.module_from_spec(spec)
                spec.loader.exec_module(module)
                screenshots.counts.setdefault(plugin_id, 0)
                module.setup(PluginContext(app, plugin_id, directory, screenshot, adb, notify, manifest.get("title"),
                                           plugin_data_dir(data_dir, plugin_id), screenshots, activity, actions))
            loaded.append(manifest)
            logging.info(f"Plugin {plugin_id} {manifest['version']} loaded")
        except Exception as e:
            logging.error(f"Plugin in {directory} not loaded: {e!r}. Fix or remove it, then restart the gateway.")
            if manifest is not None:
                manifest.pop("api", None)
                manifest.pop("page", None)
                loaded.append({**manifest, "error": (str(e) or repr(e))[:200]})

    async def handle_list(request):
        return web.json_response({"plugins": loaded}, headers={"Cache-Control": "no-store"})

    app.router.add_get("/api/v1/plugins", handle_list)
    return loaded


def plugin_stats(app):
    """{id: {screenshots}}: the captures each plugin started since the
    gateway started."""
    screenshots = app.get("plugin_screenshots")
    counts = screenshots.counts if screenshots else {}
    analysis = app.get("plugin_analysis")
    return {plugin_id: {"screenshots": counts[plugin_id], "capture": screenshots.stats(),
                        "analysis": analysis.stats() if analysis else {}} for plugin_id in sorted(counts)}


def page_handler(path):
    async def handle(request):
        try:
            with open(path, "r", encoding="utf-8") as f:
                body = f.read()
        except OSError:
            return web.Response(status=404)
        return web.Response(text=body, content_type="text/javascript", headers={"Cache-Control": "no-cache"})
    return handle

