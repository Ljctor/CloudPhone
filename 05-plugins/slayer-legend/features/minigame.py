"""The Mini-jeu mode (the user, 2026-11-30): plays the element mini-game in
a loop, tapping as fast as possible the element that beats the one shown.

GET /minigame   {state, message_t, rounds, kept, calibrated}

Runs only while the mode is "minigame". Each round: a fresh capture, the
opponent read (minigame.py), the answer (minigame_rules.py) tapped under
the shared lease (holder "minigame": the user's input pauses it like every
other holder) through the navigation guard. While the screen is not
calibrated it makes no gesture at all: it keeps up to KEEP_MOST captures
(failures/minigame_<n>.png, one per IDLE_LOOK) to calibrate it on, and says
so in the mode's status.
"""

import asyncio
import os

HOLDER = "minigame"


def minigame(ports, reader, rules, mode_state, write_png=None):
    """reader: minigame.py; rules: minigame_rules.py; mode_state(): the mode
    feature's state ({mode, ...}); write_png(path, shot): keeps a capture."""
    t = ports.t
    status = {"state": "off", "message": None, "rounds": 0, "kept": 0, "last_kept": None, "task": None}

    def report(state, message):
        if (status["state"], status["message"]) != (state, message):
            ports.log("error" if state == "blocked" else "normal",
                      f"Mini-game: {state}" + (f" ({ports.english(message)})" if message else ""))
        status["state"], status["message"] = state, message

    def active():
        return mode_state().get("mode") == "minigame" and ports.enabled()

    def keep(shot):
        """One more screen for calibration, as rules.keep_due allows."""
        now = ports.clock.monotonic()
        if not rules.keep_due(status["kept"], status["last_kept"], now) or write_png is None:
            return
        path = ports.data_path(os.path.join("failures", f"minigame_{status['kept'] + 1}.png")) \
            if callable(getattr(ports, "data_path", None)) else None
        if path and write_png(path, shot):
            status["kept"] += 1
            status["last_kept"] = now
            ports.log("normal", f"Mini-game: screen kept for calibration ({status['kept']}/{rules.KEEP_MOST})")

    async def round_once():
        """One look, and one answer when the round is read. The seconds to
        the next look."""
        if not await ports.focused():
            report("waiting", t("Mini-jeu : le jeu n’est pas au premier plan"))
            return rules.IDLE_LOOK
        shot = await ports.capture()
        if not shot:
            return rules.IDLE_LOOK
        if not reader.CALIBRATED:
            keep(shot)
            report("blocked", t("Mini-jeu : écran pas encore calibré, aucun geste ({kept} captures gardées)",
                                kept=status["kept"]))
            return rules.IDLE_LOOK
        seen = await ports.analyse(reader.read, shot)
        if not seen:
            keep(shot)
            report("waiting", t("Mini-jeu : manche non reconnue"))
            return 1.0
        element = rules.answer(seen.get("opponent"))
        point = reader.button(element) if element else None
        if not point:
            report("waiting", t("Mini-jeu : élément non reconnu"))
            return rules.ROUND_LOOK
        try:
            async with ports.leased(HOLDER, "mini-game round", rules.LEASE_SECONDS):
                await ports.tap(shot, "minigame", f"element_{element}", point, verified=True)
        except ports.Busy as e:
            report("waiting", t("Mini-jeu : en attente ({why})", why=e.t))
            return 1.0
        status["rounds"] += 1
        report("playing", t("Mini-jeu : {rounds} manches jouées", rounds=status["rounds"]))
        return rules.ROUND_LOOK

    async def loop():
        try:
            while True:
                if not active():
                    if status["state"] != "off":
                        report("off", None)
                    await ports.clock.sleep(2)
                    continue
                try:
                    wait = await round_once()
                except asyncio.CancelledError:
                    raise
                except Exception as e:
                    ports.log("warning", f"Mini-game: round failed: {e!r}"[:300])
                    wait = rules.IDLE_LOOK
                await ports.clock.sleep(wait)
        finally:
            status["task"] = None

    async def start(app):
        status["task"] = ports.spawn(loop())

    def state():
        return {"state": status["state"], "message_t": status["message"], "rounds": status["rounds"],
                "kept": status["kept"], "calibrated": bool(reader.CALIBRATED)}

    async def handle(request):
        return ports.respond(state())

    return {"routes": [("GET", "/minigame", handle)], "startup": [start],
            "api": {"state": state, "round_once": round_once}}
