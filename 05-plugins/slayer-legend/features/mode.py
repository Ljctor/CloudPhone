"""What the game is set to do: farming mpw18 (the default), or for a time
farming mpw4, free play or the Closed Mine; back to mpw18 when the timer
ends (the mine ends its last entry first).

GET  /mode         {mode, default, until, stage18, stage4, highest, configured, state, message_t, setup, tone,
                    gold, mine, intention} (message_t: a status text, texts.py)
                   setup: true while the mode is being set up (its switch,
                   waiting for the lease or tried again), for the overlay;
                   intention: active destination/purpose, route null unless computed
                   tone: the overlay's colour, "ok", "hold", "setup" or
                   "error" (rules.tone)
POST /mode         {mode, default, until, stage18, stage4, highest, floor, area}: a number
                   absent or null keeps its value; until absent keeps the
                   timer, null preserves or starts a finite timer for a non-default mode
POST /mode/setup   {mode, if_revision}: explicitly retry the accepted target; 202 queues
                   the existing leased pipeline, never an equipment success
POST /mode/timer   {add: minutes}: moves the finite end of a non-default mode
POST /mode/hold    {action: "free" | "resume"[, hold: id]}: a switch on hold
                   while the user plays: free play instead, or the switch
                   now (the user's 5 s not waited for); 409 when nothing
                   is on hold, the same action again changes nothing

Entering mpw18 or mpw4 farming brings the game there in the background
(features/stage_change.py): the mode's stage, its Battle settings preset,
then its soul weapon equipped, and it parks on the Soul Weapon screen
(AUTO is never tapped); a step that fails stops it with
one alert naming the step. Entering free play or the mine leaves that
screen, when the game shows it and the user is not playing. It
starts at once on its trigger (POST /mode, or the timer's end: the watch
wakes on it), within rules.SWITCH_BUDGET seconds; a switch that stops is
tried again on its own with a backoff (rules.retry_after) while within
that budget, and only then alerts once; a failed setup stays failed until
the complete requested configuration is verified (health alone is not
setup readiness). Once set up, one
notification says how long it took since the mode was chosen ("Farming
mpw18 ready in 34 s"), the slowest step named when over the budget. A
change of the running farming mode's loadout (engraving's on_change:
stage, preset, soul weapon) runs the same path at once (loadout_changed),
including a Soul Weapon-only edit: unchanged stage/preset targets still
require current verification, notified "Loadout mpw18 applied in 21 s".
Each switch is one log line with its steps' seconds. While the user
played in the last 5 s with the game in front (the lease refused:
rules.USER_PLAYING; an input elsewhere, the game not running, is not
playing: the switch goes on), the
switch is on hold: one alert says so with the delay before its next try
("Switch to farming mpw18 on hold: you are playing. Next try in 5
s."), once per switch however long the wait; GET /mode's hold gives it
({id, mode, left}) for the page's two buttons, POST /mode/hold their
answer: « free » chooses free play, « resume » runs the switch now; with
no answer it goes on by itself once the 5 s are over. The ready
notification says the hold apart ("ready in 45 s (including 10 s waiting:
you were playing)"). While
farming mpw4 it looks for the
gold scroll every 30 s on the battle screen (gold: true, false once missing
for 2 looks, null unknown) and alerts once when it goes, then once when it
is back (gold_scroll.py, shared with the mine). Free play alerts once 2
minutes before its end, so that a user still playing can extend it. The
rules are in
mode_rules.py; the
mode and its timer are kept in state.json ("mode") and go on after a
gateway restart. The mpw18 and mpw4 stages are those of the modes'
loadouts (features/engraving.py, state.json "loadouts"): stage18 and
stage4 here are read from them and written to them.
"""

import asyncio
import contextvars
import copy
import secrets
import math



def mode(ports, rules, timer, values, mines, screens, scroll, loadouts, farming, setup_factory, launches=None):
    """mines: the mine feature's api (start, stop, state, set_until, ended);
    scroll: gold_scroll.py; loadouts: the engraving feature's api (loadout,
    stage, set_stage, adopt_stage), which holds the mpw18 and mpw4 stages
    and presets; farming: the stage change feature's api (farm).
    setup_factory: injected mode_setup factory; owns receipts and evidence."""
    t = ports.t
    status = {"mode": rules.DEFAULT, "default": rules.DEFAULT, "until": None, "highest": None,
              "configured": False, "state": "idle", "message": None, "task": None,
              "scroll": scroll.fresh(), "gold_look": None, "warned": None, "change": None,
              "switch": None, "switch_at": None,
              # hold: the switch on hold while the user plays ({id, mode,
              # until (monotonic), owner, action}), last_hold: the one that
              # ended last ({id, action}), wake: wakes the switch's wait.
              "hold": None, "last_hold": None, "wake": None,
              # watched(): the watchdog's last look ({mode, level}), once wired.
              "watched": None, "intention": None, "resource_refresh": None, "mode_epoch": 0}
    ports.store.register("mode", lambda: {key: status[key] for key in (
        "mode", "default", "until", "highest", "configured")})

    game = getattr(ports, "game", None)
    no_change = object()
    replacements = {"pending": no_change, "task": None}
    stopping = set()
    setup = setup_factory(ports, loadouts, farming)
    setup_listeners = []
    # A cancelled entry may leave a running, focused process on sign-in or
    # loading. Process/focus alone cannot certify that unfinished launch.
    launch_pending = False

    def highest():
        """The highest stage seen: the game's state (features/game.py)."""
        return game["value"]("highest") if game is not None else status["highest"]

    def stages():
        # Older standalone integrations have only the original two loadouts.
        try:
            soul_stage = loadouts["stage"]("soul")
        except KeyError:
            soul_stage = None
        return {"stage18": loadouts["stage"]("mpw18"), "stage4": loadouts["stage"]("mpw4"),
                "stageSoul": soul_stage}

    def report(state, message):
        """The mode's state and its message (a status text)."""
        if (status["state"], status["message"]) != (state, message):
            ports.log("error" if state == "failed" else "normal",
                      f"Mode {status['mode']}: {state}" + (f" ({ports.english(message)})" if message else ""))
        status["state"], status["message"] = state, message
        ports.store.save()

    def state():
        answer = {key: status[key] for key in ("mode", "default", "until", "configured", "state")}
        answer["highest"] = highest()
        answer["target"] = copy.deepcopy(loadouts["loadout"](status["mode"])) if status["mode"] in ("mpw18", "mpw4", "soul") else None
        answer["target_revision"] = loadouts.get("revision", lambda name: None)(status["mode"]) if answer["target"] else None
        answer["message_t"] = status["message"]
        answer["setup_blocker_t"] = (setup.blocker(status["mode"], mines["state"]().get("enabled"))
                                     or execution_blocker())
        answer["setup_result"] = setup.current_result(status["mode"], mines["state"]().get("enabled"))
        answer["setup_request"] = setup_request()
        if status["state"] == "failed" and setup.has_result and answer["setup_result"] is None:
            answer["message_t"] = t("Configuration demandée non vérifiée")
        answer.update(stages())
        answer["setup"] = status["state"] in ("moving", "waiting")
        answer["intention"] = active_intention()
        hold = status["hold"]
        answer["hold"] = ({"id": hold["id"], "mode": hold["mode"],
                           "left": max(0, round(hold["until"] - ports.clock.monotonic()))} if hold else None)
        answer["gold"] = status["scroll"]["gold"] if status["mode"] == "mpw4" else None
        answer["mine"] = mines["state"]()
        look = status["watched"]() if status["watched"] else None
        if look and look.get("mode") != ("mine" if answer["mine"].get("enabled") else answer["mode"]):
            look = None
        if not answer["intention"] and look and look.get("repairing"):
            answer["intention"] = look.get("intention")
        answer["tone"] = tone(answer["mine"], look)
        if answer["tone"] == "ok" and answer["intention"]:
            answer["tone"] = "setup"
        checking = answer["mode"] in ("mpw18", "mpw4", "soul") and answer["state"] == "idle"
        if checking and answer["tone"] == "ok":
            answer["tone"] = "setup"
        answer["status_t"] = t({"ok": "Consigne atteinte", "hold": "Pause après ton dernier geste",
                                 "setup": "Retour en cours", "error": "Bloqué"}[answer["tone"]])
        if answer["tone"] == "ok" and answer["mode"] in ("free", "agent", "minigame"):
            answer["status_t"] = t("Observation du jeu")
        if checking and answer["tone"] == "setup" and not answer["intention"] and not (look or {}).get("repairing"):
            answer["status_t"] = t("Vérification de la consigne")
        answer["reason_t"] = None
        if answer["tone"] == "error":
            result = answer["setup_result"] or {}
            answer["reason_t"] = answer["setup_blocker_t"]
            if not answer["reason_t"] and (look or {}).get("blocked"):
                answer["reason_t"] = look.get("message_t")
            if not answer["reason_t"] and result.get("result") == "failed":
                answer["reason_t"] = result.get("message_t")
            if not answer["reason_t"]:
                answer["reason_t"] = answer["message_t"] or t("Configuration du mode non vérifiée")
            if (look or {}).get("symptom") in ("unexpected", "after_mode_screen") and not answer["setup_blocker_t"]:
                answer["reason_t"] = t("Écran du jeu non reconnu · navigation suspendue")
        if answer["tone"] == "error" and not answer["message_t"] and status["watched"]:
            look = status["watched"]()
            if look and look.get("mode") == answer["mode"]:
                answer["message_t"] = look.get("message_t")
        answer["setup_checklist"] = setup.checklist(answer["mode"], state=answer["state"],
                                                   tone=answer["tone"], reason=answer["reason_t"], mine=answer["mine"])
        checklist = answer['setup_checklist']
        if (answer['tone'] == 'ok' and answer['mode'] in ('mpw18', 'mpw4', 'soul')
                and not answer['mine'].get('enabled') and checklist['done'] < checklist['total']):
            answer['tone'] = 'setup'
            answer['status_t'] = t('Vérification de la consigne')
        return answer

    def execution_blocker():
        """A cached watchdog refusal belongs only to this accepted target.
        Its look is a snapshot and must never call the mode's state back.
        """
        name = status["mode"]
        if name not in ("mpw18", "mpw4", "soul") or mines["state"]().get("enabled") or not status["watched"]:
            return None
        look = status["watched"]() or {}
        if (look.get("execution_blocker_mode") == name
                and look.get("execution_blocker_target") == loadouts["loadout"](name)):
            return look.get("execution_blocker_t")
        return None

    def setup_request():
        change, replacing = status["change"], replacements["task"]
        busy = (change is not None and not change.done()) or (replacing is not None and not replacing.done())
        return setup.request(status["mode"], configured=status["configured"],
                             mine_enabled=mines["state"]().get("enabled"), busy=busy)

    def tone(mine, look):
        """The overlay's colour (rules.tone)."""
        name = "mine" if mine.get("enabled") else status["mode"]
        playing = (ports.pause_left() or 0) > 0 if hasattr(ports, "pause_left") else False
        watched = look if look and look.get("mode") == name else None
        base = rules.tone(name, status["state"], status["hold"] is not None, playing,
                          watched, mine.get("state") if name == "mine" else None, setup.engraving_off(name))
        if (name in ("mpw18", "mpw4", "soul") and setup.blocker(name, mine.get("enabled"))
                and not playing and not status["hold"]
                and status["state"] not in ("moving", "waiting") and not (watched or {}).get("repairing")):
            return "error"
        return base

    def watched_by(look):
        """look(): the watchdog's last look (its api's look)."""
        status["watched"] = look

    def switched(answer, since, waited, applied=False):
        """The switch's log line, and its alert when over budget: since,
        its trigger; waited, the seconds it waited for the lease (the
        user's or another holder's, not counted)."""
        before, after = status["switch"] or ("?", status["mode"])
        line, alert = rules.switch_report(before, after, ports.clock.monotonic() - since - waited,
                                          answer.get("timings") or {}, waited, applied)
        ports.log("warning" if alert else "normal", f"{line}, {answer['result']}")
        if alert:
            ports.log("warning", alert)
        return alert

    def end_hold(action):
        """The hold is over (action: "free", "resume", "timeout" once the
        lease was had, "ended" when the switch ended otherwise)."""
        hold = status["hold"]
        if hold is None:
            return
        status["hold"] = None
        status["last_hold"] = {"id": hold["id"], "action": action}
        # The alert's buttons are out of date.
        revoke = getattr(ports, "revoke_action", None)
        if revoke and hold.get("token"):
            revoke(hold["token"])
        ports.log("normal", f"Mode {hold['mode']}: hold {hold['id']} over ({action})")

    async def pause(seconds):
        """Sleeps seconds, or less when POST /mode/hold wakes it."""
        wake = status["wake"] = asyncio.Event()
        sleeper = asyncio.ensure_future(ports.clock.sleep(seconds))
        waker = asyncio.ensure_future(wake.wait())
        try:
            await asyncio.wait({sleeper, waker}, return_when=asyncio.FIRST_COMPLETED)
        finally:
            sleeper.cancel()
            waker.cancel()
            if status["wake"] is wake:
                status["wake"] = None

    async def on_hold(name, applied, owner, alerted):
        """The user played in the last 5 s: the switch is on hold until
        the 5 s are over (its hold made, or moved later), one alert the
        first time for this switch (alerted: it was sent). True once
        alerted."""
        left = ports.pause_left() or rules.BUSY_RETRY
        hold = status["hold"]
        if hold is None or hold["owner"] is not owner:
            hold = status["hold"] = {"id": secrets.token_hex(4), "mode": name, "owner": owner, "action": None,
                                     "applied": applied}
            ports.log("normal", f"Mode {name}: switch on hold {hold['id']}, the user plays "
                      f"({round(left)} s left)")
        hold["until"] = ports.clock.monotonic() + left
        report("waiting", rules.hold_message(name, left, applied))
        if not alerted:
            # Its two buttons: a one-time token, never the page's.
            issue = getattr(ports, "action_token", None)
            hold["token"] = issue("/mode/hold", rules.HOLD_TOKEN_SECONDS) if issue else None
            buttons = rules.hold_buttons(hold["id"], hold["token"])
            text = rules.hold_alert(name, left, applied)
            await (ports.notify(text, actions=buttons) if buttons else ports.notify(text))
        return left

    def active_intention():
        current = status["intention"]
        if current:
            return {key: value for key, value in current.items() if key != "owner"}
        getter = status["resource_refresh"]
        refresh = getter() if getter else None
        return refresh.get("intention") if refresh and refresh.get("active") else None

    def resource_refresh_by(getter):
        status["resource_refresh"] = getter

    async def set_stage(number, mpw, applied=False):
        name = "soul" if mpw == "soul" else f"mpw{mpw}"
        parked = farming.get("soul_weapon_switch", lambda: "off")() == "real"
        owner = object()
        setup.clear_result()
        status["intention"] = {"owner": owner, "kind": "apply_loadout",
                               "at": ports.clock.wall(),
                               "destination": "soul_weapon" if parked else "battle",
                               "destination_t": t("Soul Weapon") if parked else t("Combat"),
                               "purpose_t": t("appliquer la configuration demandée de {mode}", mode=rules.mode_name(name)),
                               "route": None, "route_known": False}
        try:
            return await apply_stage(number, mpw, applied)
        finally:
            if status["intention"] and status["intention"]["owner"] is owner:
                status["intention"] = None

    async def ready_game(name):
        """One serial entry phase, before the farming lease, never in free play.

        Reuse the ordinary launcher rather than interpreting Android HOME as
        an unknown game panel. An unknown process, or unknown focus for a
        running process, never authorises a launch; confirmed absence does.
        """
        nonlocal launch_pending
        if launches is None:  # Older standalone integrations.
            return None
        input_reader = getattr(ports, "last_input", None)
        input_mark = copy.deepcopy(input_reader()) if callable(input_reader) else None
        target = copy.deepcopy(loadouts["loadout"](name))

        def current():
            if name not in ("mpw18", "mpw4", "soul") or status["mode"] != name:
                raise asyncio.CancelledError
            if not ports.enabled():
                raise ports.Busy("plugin désactivé")
            if callable(input_reader) and input_reader() != input_mark:
                raise ports.Busy("l’utilisateur joue")
            if loadouts["loadout"](name) != target:
                raise asyncio.CancelledError

        current()
        running = await ports.running()
        current()
        focus = await ports.focus()
        current()
        if (running is None or running and focus.get("game") is None) and not launches["running"]():
            return {"result": "failed", "text_t": t("Entrée farming non vérifiée : état du processus ou premier plan inconnu")}
        if running and focus.get("game") and not launches["running"]() and not launch_pending:
            shot = await ports.capture()
            current()
            if not shot:
                return {"result": "failed", "text_t": t("Entrée farming non vérifiée : état du processus ou premier plan inconnu")}
            seen = await ports.analyse(screens.classify, shot)
            current()
            if seen not in ("title", "save", "sign_in", "saver", "loading"):
                return None
        # Keep this intent through cancellation/replacement. The next accepted
        # target joins any surviving launcher or resumes its bounded sequence.
        launch_pending = True
        ended = await launches["ensure"]("mode", False, guard=current)
        current()
        if ended["state"] == "deferred":
            raise ports.Busy(ended["message"])
        if ended["state"] != "done":
            return {"result": "failed", "retryable": False,
                    "text_t": ended.get("message") or t("Entrée farming arrêtée : lancement du jeu non confirmé")}
        # The launcher proved a battle frame, but readiness still belongs to
        # this unchanged entry; farming then verifies its complete loadout.
        launch_pending = False
        return None

    async def apply_stage(number, mpw, applied=False):
        """Brings the game to farming that stage with its loadout's preset.
        True once there; else one alert naming the step. While the
        shared lease cannot be had (the user played in the last 5 s,
        another holder), it waits for its next look (WATCH_EVERY), at most
        rules.LEASE_WAIT: then one alert, for the user. While the user
        plays it is on hold (on_hold: one alert, POST /mode/hold's choice).
        Set up: one notification with the seconds since the mode was chosen
        (applied: since its loadout changed), naming the slowest step when
        over rules.SWITCH_BUDGET. A complete current setup receipt is
        required before announcing readiness."""
        name = "soul" if mpw == "soul" else f"mpw{mpw}"
        accepted_target = copy.deepcopy(loadouts["loadout"](name))
        revision = loadouts.get("revision")
        accepted_revision = revision(name) if revision else None
        preset = accepted_target.get("preset")

        def require_target():
            if (status["mode"] != name or mines["state"]().get("enabled")
                    or loadouts["loadout"](name) != accepted_target
                    or revision and revision(name) != accepted_revision):
                raise asyncio.CancelledError

        moving = t("Passage au stage {number} ({name})", number=number, name=rules.mode_name(name))
        report("moving", moving)
        since = status["switch_at"] if status["switch_at"] is not None else ports.clock.monotonic()
        waited, held, failures = 0.0, 0.0, 0
        # force: resumed at the user's request, the user's 5 s are not
        # waited for, retries included, until an input of theirs stops it.
        me, alerted, force = object(), False, False
        try:
            while True:
                began = ports.clock.monotonic()
                hold = status["hold"]
                if hold and hold["owner"] is me and hold["action"] == "resume":
                    force = True
                    end_hold("resume")
                    report("moving", t("{switch} : repris à ta demande", switch=moving))
                try:
                    forced = {"force": True} if force else {}
                    require_target()
                    answer = await ready_game(name)
                    require_target()
                    # A resumed setup is active work, not an expired input
                    # hold. Preserve a live hold or another coordinator's hold.
                    hold = status["hold"]
                    if (answer is None and hold and hold["owner"] is me
                            and hold["until"] <= ports.clock.monotonic()
                            and not ports.pause_left()):
                        end_hold("timeout")
                    if answer is None and status["hold"] is None:
                        report("moving", moving)
                    # Readiness may have launched the game. Each actual farm
                    # attempt owns its current input mark and verified launch
                    # epoch; accepted target/revision stay bound across waits.
                    attempt = setup.begin_attempt(name, number)
                    if answer is None:
                        answer = await farming["farm"](number, preset, name, highest(), **forced)
                    require_target()
                    if (answer.get("result") not in ("failed", "plan")
                            and (answer.get("result") != "done" or answer.get("verified_setup") is not True)):
                        answer = {**answer, "result": "failed", "retryable": False,
                                  "failure_code": "setup_unverified",
                                  "text_t": t("Configuration demandée non vérifiée")}
                    if answer["result"] == "done":
                        if status["hold"] and status["hold"]["owner"] is me:
                            end_hold("timeout")
                        message = farming_text(name, number, preset)
                        receipt = publish_setup(attempt, name, message)
                        if receipt is None:
                            # Input or launch invalidated the readback. Keep
                            # normal pause/retry semantics, never a false READY.
                            # An explicit Resume cannot survive new input.
                            force = False
                            raise ports.Busy("Configuration demandée non vérifiée")
                        alert = switched(answer, since, waited, applied)
                        await ports.notify(rules.ready_text(name, ports.clock.monotonic() - since, applied, alert, held))
                        return True
                except ports.Busy as e:
                    if not ports.enabled():
                        # The plugin off: it waits for as long, no alert.
                        since = ports.clock.monotonic()
                    if ports.clock.monotonic() - since >= rules.LEASE_WAIT:
                        report("failed", t("{switch} : bail toujours pris après 30 min ({why})", switch=moving, why=e.t))
                        await ports.notify(rules.blocked_text(name, number, "another action is still running after 30 min"))
                        return False
                    if e.t["template"] == rules.USER_PLAYING:
                        force = False
                        left = await on_hold(name, applied, me, alerted)
                        alerted = True
                        await pause(min(rules.BUSY_RETRY, left))
                        held += ports.clock.monotonic() - began
                    else:
                        report("waiting", t("{switch} en attente : {why}", switch=moving, why=e.t))
                        await ports.clock.sleep(rules.BUSY_RETRY)
                    waited += ports.clock.monotonic() - began
                    continue
                if status["hold"] and status["hold"]["owner"] is me:
                    end_hold("timeout")
                if answer["result"] != "failed" or answer.get("retryable") is False:
                    break
                failures += 1
                delay = rules.retry_after(failures, ports.clock.monotonic() - since - waited)
                if delay is None:
                    break
                ports.log("normal", f"Mode {name}: switch stopped ({ports.english(answer['text_t'])}), "
                          f"attempt {failures + 1} in {delay} s")
                report("moving", t("{switch} : nouvel essai dans {delay} s ({why})", switch=moving, delay=delay,
                                   why=answer["text_t"]))
                await ports.clock.sleep(delay)
        finally:
            if status["hold"] and status["hold"]["owner"] is me:
                end_hold("ended")
        alert = switched(answer, since, waited, applied)
        if answer["result"] == "failed":
            report("failed", t("{switch} arrêté : {why}", switch=moving, why=answer["text_t"]))
            setup.complete_attempt(attempt, mode=status["mode"], completed=False,
                                   state=status["state"], message=status["message"])
            await ports.notify(rules.blocked_text(name, number, ports.english(answer["text_t"])))
            return False
        if answer["result"] == "plan":
            report("plan", t("{switch}, plan seul : {plan}", switch=moving, plan=answer["text_t"]))
            setup.complete_attempt(attempt, mode=status["mode"], completed=False,
                                   state=status["state"], message=status["message"])
            return False

    def farming_text(name, number, preset):
        if preset:
            return t("{name} au stage {number}, preset {preset}", name=rules.mode_name(name), number=number, preset=preset)
        return t("{name} au stage {number}", name=rules.mode_name(name), number=number)

    def publish_setup(attempt, name, message):
        """Commit current full proof, ready state and its event without yielding.

        Callers first establish full executor proof and their own authority.
        Evidence rejection publishes neither readiness nor an event; observers
        receive detached receipts and cannot fail an accepted transaction.
        """
        if not setup.complete_attempt(attempt, mode=status["mode"], completed=True,
                                      state="farming", message=message):
            return None
        receipt = setup.current_result(name, mines["state"]().get("enabled"))
        if not receipt or receipt["result"] != "done":
            return None
        report("farming", message)
        for listener in setup_listeners:
            try:
                listener(copy.deepcopy(receipt))
            except Exception as exc:
                ports.log("warning", f"Setup observer failed: {type(exc).__name__}")
        return receipt

    def begin_verification(name):
        """Snapshot an external full repair before its first awaited step."""
        if (status["mode"] != name or status["state"] not in ("idle", "failed", "farming")
                or setup.request(name, configured=status["configured"],
                                 mine_enabled=mines["state"]().get("enabled")) is None):
            return None
        return (status["mode_epoch"], setup.begin_attempt(name, loadouts["stage"](name)))

    def confirm(name, *, verified_setup=False, attempt=None):
        """Commit external full proof before publishing farming; health is not proof."""
        if (verified_setup is not True or attempt is None
                or name not in ("mpw18", "mpw4", "soul") or not status["configured"]
                or status["mode"] != name or status["state"] not in ("idle", "failed", "farming")
                or mines["state"]().get("enabled") or attempt[0] != status["mode_epoch"]
                or not ports.enabled() or setup.blocker(name)):
            return None
        message = farming_text(name, loadouts["stage"](name), loadouts["loadout"](name).get("preset"))
        receipt = publish_setup(attempt[1], name, message)
        if receipt is None:
            return None
        ports.log("normal", f"Mode {name}: complete setup verified")
        return receipt

    def replace_change(start):
        """One coordinator drains cancellation before starting its successor.
        Further requests replace only the queued command, never the draining
        task. Even a successor cancelled before its first turn cannot let a
        third request bypass its predecessor's unfinished cleanup."""
        task = replacements["task"]
        previous = status["change"]
        if (task is None or task.done()) and (previous is None or previous.done()):
            if previous is not None and not previous.cancelled():
                previous.exception()
            # A mode change never inherits its caller's context (a repair's
            # transaction guard: 2026-12-11, a loadout change made inside the
            # watchdog's re-equip waited for good).
            status["change"] = contextvars.Context().run(ports.spawn, start()) if start is not None else None
            return
        replacements["pending"] = start

        def stop(previous):
            if not previous.done() and previous not in stopping:
                stopping.add(previous)
                previous.add_done_callback(stopping.discard)
                previous.cancel()

        async def replace():
            while replacements["pending"] is not no_change:
                wanted = replacements["pending"]
                replacements["pending"] = no_change
                previous = status["change"]
                if previous is not None:
                    stop(previous)
                    if not previous.done():
                        terminal = asyncio.get_running_loop().create_future()

                        def finished(task):
                            if not terminal.done():
                                terminal.set_result(None)

                        previous.add_done_callback(finished)
                        try:
                            # Predecessor cancellation completes this future
                            # normally; coordinator cancellation still propagates.
                            # No Python3.11 Task.cancelling() dependency.
                            await asyncio.shield(terminal)
                        finally:
                            previous.remove_done_callback(finished)
                    if not previous.cancelled() and previous.exception() is not None:
                        ports.log("error", f"Previous mode transaction failed while stopping: {previous.exception()!r}")
                    status["change"] = None
                if replacements["pending"] is not no_change:
                    continue  # only the most recent request is still wanted
                if wanted is not None:
                    status["change"] = ports.spawn(wanted())

        if task is None or task.done():
            if previous is not None:
                stop(previous)
            replacements["task"] = contextvars.Context().run(ports.spawn, replace())

    async def enter(name, before=None):
        """What changing to mode name does (rules.entered): a stage change
        runs in the background at once, the one under way is dropped.
        before: the mode it leaves (the switch's log line), its trigger
        now."""
        if before is not None and before != name:
            status["mode_epoch"] += 1
        status.update(switch=(before or "?", name), switch_at=ports.clock.monotonic())
        move = rules.entered(name, stages()["stage18"], stages()["stage4"], stages()["stageSoul"])

        async def start():
            if move[0] == "stage":
                await set_stage(move[1], move[2])
            elif move[0] == "choose":
                report("idle", t("{name} : choisis le stage", name=rules.mode_name("soul" if move[1] == "soul" else f"mpw{move[1]}")))
            elif move[0] in ("free", "agent"):
                report("free", free_text() if name == "free" else t("Agent mode : agent autorisé à jouer"))
            elif move[0] == "minigame":
                report("free", t("Mini-jeu : le mini-jeu en boucle"))
            else:
                report("mine", t("Mine"))
            if move[0] in ("free", "agent", "mine", "minigame") and "unpark" in farming:
                await leave_park(name)

        replace_change(start)

    async def leave_park(name):
        """Free play or the mine starts: the farming modes' parking (the
        Soul Weapon screen) is left, when the game shows it; while the
        user plays (the lease refused) nothing is touched."""
        owner = object()
        status["intention"] = {"owner": owner, "kind": "leave_farming", "destination": "battle",
                               "destination_t": t("Combat"),
                               "purpose_t": t("libérer le jeu pour {mode}", mode=rules.mode_name(name)),
                               "route": None, "route_known": False}
        try:
            answer = await farming["unpark"](name)
        except ports.Busy as e:
            ports.log("normal", f"Mode {name}: the Soul Weapon screen not left: {ports.english(e.t)}")
            return
        finally:
            if status["intention"] and status["intention"]["owner"] is owner:
                status["intention"] = None
        if answer["result"] == "failed":
            ports.log("warning", f"Mode {name}: leaving the Soul Weapon screen stopped: "
                      f"{ports.english(answer['text_t'])}")

    def loadout_changed(name, before, after):
        """The engraving feature's on_change: a change of the running
        farming mode's loadout (its stage, preset or soul weapon) is
        applied at once, by the switch's own path (rules.SWITCH_BUDGET,
        retried, one notification « Configuration mpwN appliquée en N
        s »). Even a weapon-only edit verifies the complete accepted target:
        an unchanged stage/preset is not a current observation of it."""
        fields = rules.loadout_changes(before, after)
        if not status["configured"] or name != status["mode"] or name not in ("mpw18", "mpw4", "soul") or not fields:
            return
        ports.log("normal", f"Mode {name}: loadout changed ({', '.join(sorted(fields))}), applied now")
        status.update(switch=(name, name), switch_at=ports.clock.monotonic())
        if not after.get("stage"):
            async def idle():
                report("idle", t("{name} : choisis le stage", name=rules.mode_name(name)))
            replace_change(idle)
            return
        replace_change(lambda: set_stage(after["stage"], "soul" if name == "soul" else int(name[3:]), applied=True))

    def free_text():
        return (t("Jeu libre : rien n’est touché jusqu’à la fin du minuteur") if status["until"]
                else t("Jeu libre : rien n’est touché"))

    async def back_to_default(why):
        """A timed mode ended (why: rules.due's): back to the default mode
        (« Mode par défaut »), by the same switch; one alert says why."""
        before, default = status["mode"], status["default"]
        status.update(mode=default, until=None)
        stage = loadouts["stage"](default) if default in ("mpw18", "mpw4", "soul") else None
        detail = ports.english(mines["state"]().get("message_t"))
        text = rules.back_text(why, default, stage, detail)
        running = getattr(ports, "running", None)
        closed = before == "free" and default != "free" and callable(running) and await running() is False
        if closed:
            # The user, 2026-12-03: the default mode takes over after free
            # play while Slayer Legend is closed here, likely opened on
            # another device: one critical alert (opening it here can log
            # that other session out).
            ports.log("warning", "Free play over with Slayer Legend closed (maybe open elsewhere): critical alert")
            await ports.notify(rules.closed_text(text), priority="urgent")
        else:
            await ports.notify(text)
        await enter(default, before)

    def gold_facts(shot):
        return scroll.seen(screens.classify(shot) == "battle", shot)

    async def look_for_gold():
        """mpw4 farming: one look for the gold scroll, with the shared
        screenshot; one alert when it goes, one when it is back."""
        shot = await ports.capture(max_age=rules.WATCH_EVERY)
        if not shot:
            return
        status["scroll"], news = scroll.look(status["scroll"], await ports.analyse(gold_facts, shot))
        if news:
            ports.log("normal", f"Mode mpw4: gold scroll {news}")
            await ports.notify("Gold Farming: " + ("no more gold scroll" if news == "gone" else "gold scroll back"))

    async def watch():
        """Ends a timed mode: back to the default mode once its time is up
        (the mine ends its last entry first). While farming mpw4, looks for
        the gold scroll."""
        try:
            while rules.watched(status["mode"], status["default"]):
                # Awake right at the timer's end: the switch back starts then.
                await ports.clock.sleep(rules.next_look(status["until"], ports.clock.wall()))
                why = rules.due(status["mode"], status["until"], mines["state"](), ports.clock.wall())
                if why:
                    await back_to_default(why)
                elif rules.warn_due(status["mode"], status["until"], status["warned"], ports.clock.wall()):
                    status["warned"] = status["until"]
                    ports.log("normal", "Mode free: 2 minutes left, user warned")
                    await ports.notify(rules.warning_text(status["until"]), priority="urgent")
                elif status["mode"] == "mpw4" and rules.gold_due(status["gold_look"], ports.clock.monotonic()):
                    status["gold_look"] = ports.clock.monotonic()
                    await look_for_gold()
        except asyncio.CancelledError:
            raise
        except Exception as e:
            ports.exception("Mode failed")
            report("failed", t("Erreur : {error}", error=f"{e!r}"[:200]))

    def watch_if_timed():
        task = status["task"]
        if rules.watched(status["mode"], status["default"]) and (task is None or task.done()):
            status["task"] = ports.spawn(watch())

    async def handle_state(request):
        return ports.respond(state())

    async def handle_mode(request):
        try:
            body = await request.json()
        except (ValueError, TypeError, AttributeError):
            body = None
        mine = mines["state"]()
        asked, error = rules.request(body, {**stages(), "highest": highest(),
                                            "floor": mine["floor"], "area": mine["area"]}, status["default"])
        if error:
            return ports.respond({"error_t": error}, status=400)
        name, until, numbers, given = asked
        default, error = rules.default_request(body, numbers, status["default"])
        if error:
            return ports.respond({"error_t": error}, status=400)
        before = status["mode"]
        changed = name != before
        if default != status["default"]:
            ports.log("normal", f"Mode: default mode {status['default']} → {default}")
        until = rules.timer_for(name, until, given, status["mode"], status["until"], ports.clock.wall(), default)
        status.update(mode=name, default=default, until=until, configured=True)
        if game is not None and numbers["highest"]:
            game["note"]({"highest": numbers["highest"]}, "page")
        elif game is None:
            status["highest"] = numbers["highest"]
        loadouts["set_stage"]("mpw18", numbers["stage18"])
        loadouts["set_stage"]("mpw4", numbers["stage4"])
        if numbers["stageSoul"] is not None:
            loadouts["set_stage"]("soul", numbers["stageSoul"])
        if name == "mine":
            mines["start"](numbers["floor"], numbers["area"], until)
        else:
            mines["stop"]()
        if changed:
            status.update(scroll=scroll.fresh(), gold_look=None)
            await enter(name, before)
        watch_if_timed()
        ports.store.save()
        return ports.respond(state())

    async def handle_timer(request):
        """{add: minutes, may be negative}: moves the end of the timed mode
        (and of the mine); subtracting its remaining time ends the mode."""
        try:
            add = float((await request.json()).get("add"))
        except (ValueError, TypeError, AttributeError):
            return ports.respond({"error_t": t("Attendu : {expected}", expected="{add: minutes}")}, status=400)
        now = ports.clock.wall()
        if not math.isfinite(add):
            return ports.respond({"error_t": t("Attendu : {expected}", expected="finite minutes")}, status=400)
        if status["mode"] == status["default"]:
            status["until"] = None
        else:
            deadline = rules.timer_for(status["mode"], None, False, status["mode"], status["until"], now, status["default"])
            moved = timer.moved(deadline, add, now)
            status["until"] = moved if moved is not None else now
        if status["mode"] == "mine":
            mines["set_until"](status["until"])
        ports.store.save()
        return ports.respond(state())

    async def go_free():
        """POST /mode/hold's « free »: free play, as its radio button
        chooses it (timed, unless it is the default mode)."""
        before = status["mode"]
        until = rules.timer_for("free", None, False, before, status["until"], ports.clock.wall(),
                                status["default"])
        status.update(mode="free", until=until, configured=True, scroll=scroll.fresh(), gold_look=None)
        mines["stop"]()
        await enter("free", before)
        watch_if_timed()
        ports.store.save()

    async def handle_hold(request):
        """{action: "free" | "resume"[, hold: id]}: the user's answer to a
        switch on hold (the page's buttons, the phone alert's)."""
        try:
            body = await request.json()
        except (ValueError, TypeError, AttributeError):
            body = None
        action, error = rules.hold_request(body, status["hold"], status["last_hold"])
        if error:
            return ports.respond({"error_t": error[1]}, status=error[0])
        if action == "free":
            hold = status["hold"]
            ports.log("normal", f"Mode {hold['mode']}: on hold, free play asked")
            end_hold("free")
            await go_free()
        elif action == "resume":
            hold = status["hold"]
            hold["action"] = "resume"
            ports.log("normal", f"Mode {hold['mode']}: on hold, resumed now")
            if status["wake"] is not None:
                status["wake"].set()
        return ports.respond(state())

    async def handle_setup(request):
        """Explicitly recheck/apply the accepted target without changing it.
        No force: user activity still pauses the existing leased pipeline."""
        try:
            body = await request.json()
        except (ValueError, TypeError, AttributeError):
            body = None
        if (not isinstance(body, dict) or body.get("mode") not in ("mpw18", "mpw4", "soul")
                or not isinstance(body.get("if_revision"), str)):
            return ports.respond({"error_t": t("Attendu : {expected}",
                                 expected="{mode, if_revision}")}, status=400)
        expected = setup_request()
        if expected is None:
            reason = (setup.blocker(status["mode"], mines["state"]().get("enabled")) or execution_blocker()
                      or t("Configuration indisponible ou application déjà en cours"))
            return ports.respond(dict(state(), error_t=reason), status=409)
        if any(body[key] != value for key, value in expected.items()):
            return ports.respond(dict(state(), error_t=t("Configuration modifiée ailleurs : recharge la cible avant d’appliquer")), status=409)
        name = expected["mode"]
        number = loadouts["stage"](name)
        status.update(switch=(name, name), switch_at=ports.clock.monotonic())
        setup.clear_result()
        report("moving", t("Application de la configuration {mode}", mode=name))
        replace_change(lambda: set_stage(number, "soul" if name == "soul" else int(name[3:]), applied=True))
        return ports.respond(state(), status=202)

    async def resume(app):
        """At the gateway's start: the timed mode state.json kept goes on."""
        if rules.watched(status["mode"], status["default"]):
            report(*{"free": ("free", free_text()), "agent": ("free", t("Agent mode : agent autorisé à jouer")),
                     "minigame": ("free", t("Mini-jeu : le mini-jeu en boucle")),
                     "mine": ("mine", t("Mine"))}.get(status["mode"], ("idle", t("{name}", name=rules.mode_name(status["mode"])))))
            status["task"] = ports.spawn(watch())

    saved = ports.store.saved.get("mode") or {}
    status.update(mode=saved.get("mode") if saved.get("mode") in rules.MODES else rules.DEFAULT,
                  default=saved.get("default") if saved.get("default") in rules.DEFAULTS else rules.DEFAULT,
                  until=values.time_or_none(saved.get("until")), configured=saved.get("configured") is True,
                  highest=values.number_or_none(saved.get("highest"), 99999))
    # Earlier versions kept the stages here: they move to the loadouts.
    for key, name in (("stage18", "mpw18"), ("stage4", "mpw4"), ("stageSoul", "soul")):
        if name == "soul" and saved.get(key) is None:
            continue
        loadouts["adopt_stage"](name, values.number_or_none(saved.get(key), 99999))
    before = status["mode"]
    status["mode"], status["until"], ended = rules.restored(status["mode"], status["until"],
                                                            mines["state"]()["enabled"], ports.clock.wall(),
                                                            status["default"])
    if status["mode"] == "mine" and mines["state"]().get("enabled"):
        mines["set_until"](status["until"])
    stopped = [f"mode {before}"] if ended else []
    if mines["ended"]:
        stopped.append("mine")
    if stopped:
        ports.log("normal", f"Timer ended while the gateway was stopped ({', '.join(stopped)}): "
                  f"back to the default mode {status['default']}, mine off"
                  + (" once Repeat entry is unticked" if mines["state"]()["state"] == "stopping" else ""))

    # After the stages of an older state.json moved: not a change to apply.
    if "on_change" in loadouts:
        loadouts["on_change"](loadout_changed)

    return {
        "routes": [("GET", "/mode", handle_state), ("POST", "/mode", handle_mode), ("POST", "/mode/timer", handle_timer),
                   ("POST", "/mode/hold", handle_hold), ("POST", "/mode/setup", handle_setup)],
        "startup": [resume],
        # For the watchdog: the mode now (it runs only in the default one).
        "api": {"state": state, "confirm": confirm, "begin_verification": begin_verification,
                "watched_by": watched_by,
                "on_setup_verified": setup_listeners.append,
                "mode_epoch": lambda: status["mode_epoch"],
                "resource_refresh_by": resource_refresh_by},
    }
