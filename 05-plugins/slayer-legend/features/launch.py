"""Starts the game and brings it to the battle screen, on the user's press
or serially before farming setup or as the watchdog's relaunch. Android
brings a running game to the front. A game still short of the battle screen
STUCK_RESTART after the launch began (2026-12-02: frozen on LOADING 99 %)
is stopped (am force-stop) and opened again, once per launch (the user,
2026-12-02: « tu peux tuer le jeu au bout de 5 min même si c'est bloqué
(même le plugin peut) »).

GET  /launch   {state, message_t} of the last launch (message_t: a status text)
POST /launch   starts one (409 while one runs)

What it presses and when is in launch_rules.py; every press goes through
the navigation guard (ports.tap, ports.hold), under the shared lease
(holder "launch"): while another holder has it, the launch does not start.
Android's crash dialog ("Slayer Legend keeps stopping") is closed by its
"Close app" button (ports.close_crash), then the game is opened again.
The sign-in screen the game may show after a relaunch gets "Sign in with
Google" once (the user's choice, 2026-10-17), then Google's chooser its one
account (read by uiautomator, ports.account_chooser), then the save notice
its Confirm; anything else that stays is one error record naming the
screen by its text (screens.other_name), never tapped.
"""

import asyncio

USB_PROMPT = "UsbDebuggingActivity"


def usb_prompt(window):
    """Android's USB debugging prompt (features/ports.py USB_PROMPT)."""
    return bool(window) and USB_PROMPT in window

# A launch that ends in one of these is an error record (what was seen, and why).
FAILED = ("blocked", "failed")
PROCESS_GRACE = 9
PROCESS_LOST_LOOKS = 2
PROCESS_RETRIES = 2


def launch(ports, screens, rules):
    t = ports.t
    status = {"state": "idle", "message": None, "task": None, "quiet": False}

    def report(state, message=None):
        """The launch's state and its message (a status text, or None)."""
        status["state"], status["message"] = state, message
        # The watchdog's relaunch is one record of the watchdog's own.
        if not status["quiet"]:
            ports.log("error" if state in FAILED else "normal",
                      f"Launch: {state}" + (f" ({ports.english(message)})" if message else ""))

    async def steps():
        report("starting", t("Ouverture du jeu"))
        began = ports.clock.monotonic()
        # The first try may last until STUCK_RESTART (then its stop and
        # one more try of the usual DEADLINE).
        deadline = began + rules.STUCK_RESTART + rules.DEADLINE
        restarted = False
        if not await ports.start_game():
            report("failed", t("Android ne répond pas"))
            return
        started = ports.clock.monotonic()
        missing, reopens, running = 0, 0, True
        memory = rules.fresh()
        while ports.clock.monotonic() < deadline:
            await ports.clock.sleep(rules.LOOK_EVERY)
            if ports.clock.monotonic() >= deadline:
                break
            crash = await ports.crashed()
            if not crash and ports.clock.monotonic() - started >= PROCESS_GRACE:
                running = await ports.running()
                missing = missing + 1 if running is False else 0
                if running is None:
                    report("loading", t("Lancement non vérifié : état du processus du jeu inconnu"))
                    if ports.clock.monotonic() - began >= rules.DEADLINE:
                        break  # never stopped on an unknown process state
                    continue
                if missing >= PROCESS_LOST_LOOKS:
                    if reopens >= PROCESS_RETRIES:
                        report("blocked", t("Le jeu s’est arrêté pendant le lancement après {tries} réouvertures", tries=PROCESS_RETRIES))
                        return
                    reopens += 1
                    report("starting", t("Le jeu s’est arrêté pendant le lancement, réouverture {attempt}/{tries}",
                                         attempt=reopens, tries=PROCESS_RETRIES))
                    if ports.clock.monotonic() >= deadline:
                        break
                    if not await ports.start_game():
                        report("failed", t("Android ne répond pas"))
                        return
                    started, missing = ports.clock.monotonic(), 0
                    memory["seen_other"] = None
                    continue
                if running is False:
                    # A first absent reading is not enough to reopen or tap.
                    continue
            if not restarted and running and ports.clock.monotonic() - began >= rules.STUCK_RESTART:
                restarted = True
                report("starting", t("Jeu bloqué {minutes} min sans écran de combat : arrêt forcé et réouverture",
                                     minutes=rules.STUCK_RESTART // 60))
                if not await ports.stop_game("stuck launch"):
                    report("failed", t("Android ne répond pas"))
                    return
                await ports.clock.sleep(rules.AFTER_CRASH)
                if not await ports.start_game():
                    report("failed", t("Android ne répond pas"))
                    return
                started, missing, memory = ports.clock.monotonic(), 0, rules.fresh()
                deadline = started + rules.DEADLINE
                continue
            focus = getattr(ports, "focus", None)
            if callable(focus) and usb_prompt((await focus()).get("window")):
                # Android's USB debugging prompt over the game: the user's
                # to answer; never stopped nor tapped (2026-12-03).
                report("blocked", t("Fenêtre Android « Allow USB debugging? » au premier plan : à fermer par toi"))
                await ports.notify("Android's \"Allow USB debugging?\" prompt is over the game: another adb "
                                   "server connected to this emulator. Tap Cancel; the plugin never answers it.",
                                   priority="urgent")
                return
            shot = await ports.capture()
            if not shot:
                continue
            chooser = None
            if not crash and memory["signed_in"] is not None:
                chooser = await ports.account_chooser()
            if crash:
                screen = "crash"
            elif chooser is not None and chooser["count"] is None:
                screen = "loading"  # the chooser not read yet: wait, read again
            elif chooser is not None:
                screen = "chooser_one" if chooser["count"] == 1 else "chooser_other"
            else:
                screen = await ports.analyse(screens.classify, shot)
            if screen in ("battle", "menu") and await ports.focused():
                report("done", t("Le jeu est sur l’écran de combat"))
                return
            move, memory = rules.step(screen, memory, ports.clock.monotonic())
            if move == "close_crash":
                if not await ports.close_crash(shot):
                    report("blocked", t("Fenêtre « l’application s’arrête » : bouton « Fermer l’appli » introuvable par uiautomator"))
                    return
                report("starting", t("Fenêtre « l’application s’arrête » fermée, réouverture du jeu"))
                await ports.clock.sleep(rules.AFTER_CRASH)
                if not await ports.start_game():
                    report("failed", t("Android ne répond pas"))
                    return
                started, missing = ports.clock.monotonic(), 0
            elif move == "blocked_crash":
                report("blocked", t("Le jeu plante encore après {tries} fermetures de sa fenêtre d’erreur", tries=rules.CRASH_TRIES))
                return
            elif move == "confirm":
                await ports.tap(shot, "save_notice", "confirm", screens.CONFIRM_TAP)
                report("loading", t("Dernière sauvegarde confirmée, chargement"))
                await ports.clock.sleep(rules.AFTER_CONFIRM)
            elif move == "leave_saver":
                await ports.hold(shot, "saver", "leave", screens.SAVER_TAP, screens.SAVER_HOLD_MS)
                memory["last_tap"] = ports.clock.monotonic()
                report("loading", t("Sortie du mode économie d’énergie"))
            elif move == "blocked_saver":
                report("blocked", t("Le mode économie d’énergie ne se ferme pas après {tries} appuis", tries=rules.SAVER_TRIES))
                return
            elif move == "start":
                await ports.tap(shot, "title", "start", screens.START_TAP)
                memory["last_tap"] = ports.clock.monotonic()
                report("starting", t("Écran titre touché, connexion"))
            elif move == "sign_in":
                await ports.tap(shot, "sign_in", "google", screens.SIGN_IN_GOOGLE_TAP)
                memory["last_tap"] = ports.clock.monotonic()
                report("starting", t("« Sign in with Google » touché"))
            elif move == "choose_account":
                await ports.choose_account(shot, chooser["point"])
                memory["last_tap"] = ports.clock.monotonic()
                report("loading", t("Compte Google choisi"))
            elif move in ("blocked_sign_in", "blocked_chooser"):
                if move == "blocked_sign_in":
                    report("blocked", t("Reconnexion Google échouée : l’écran de connexion est toujours là "
                                        "{seconds} s après « Sign in with Google »", seconds=rules.SIGN_IN_WAIT))
                    await ports.notify(f"Google sign-in failed: the sign-in screen is still there "
                                       f"{rules.SIGN_IN_WAIT} s after Sign in with Google")
                else:
                    report("blocked", t("Reconnexion Google échouée : le sélecteur propose {count} comptes au lieu d’un",
                                        count=chooser["count"]))
                    await ports.notify(f"Google sign-in failed: the chooser listed {chooser['count']} accounts")
                return
            elif move == "blocked_other" and not restarted and running:
                # Never tapped; the game stopped and opened again once it
                # has stayed STUCK_RESTART short of the battle screen.
                continue
            elif move == "blocked_other":
                # Never tapped: a known screen by its name, another by its text, as read.
                known = await ports.analyse(screens.known_name, shot)
                if known:
                    report("blocked", t("Lancement arrêté : écran {screen} ouvert", screen=known))
                    return
                name = await ports.analyse(screens.other_name, shot)
                report("blocked", t("Lancement arrêté : écran inconnu {screen}", screen=name))
                return
        report("blocked", t("Lancement non vérifié : état du processus du jeu inconnu") if running is None
               else t("Le jeu n’a pas atteint l’écran de combat en {minutes} minutes",
                      minutes=rules.DEADLINE // 60))

    async def run(holder="launch", user=True, guard=None):
        """The launch under the shared lease: holder "launch" on the user's
        press (user: a user input does not stop it)."""
        status["quiet"] = holder == "watchdog"
        try:
            if guard:
                guard()
            async with ports.leased(holder, "Game launch", rules.STUCK_RESTART + rules.DEADLINE + 60, user=user):
                if guard:
                    guard()
                await steps()
        except ports.Busy as e:
            # Not a failure of the launch: the lease or the user (the
            # watchdog does not count it).
            report("deferred", t("Lancement différé : {why}", why=e.t))
        except asyncio.CancelledError:
            raise
        except Exception as e:
            ports.exception("Launch failed")
            report("failed", t("Erreur : {error}", error=f"{e!r}"[:200]))

    async def handle_state(request):
        return ports.respond({"state": status["state"], "message_t": status["message"]})

    def running():
        task = status["task"]
        return task is not None and not task.done()

    def start(holder="launch", user=True, guard=None):
        """A launch task, or None while one runs."""
        if running():
            return None
        status["task"] = ports.spawn(run(holder, user, guard))
        return status["task"]

    async def ensure(holder="mode", user=False, guard=None):
        """Join an existing launch, or own one until completion/cancellation.

        A mode replacement cancels only the launch it started itself. Joining
        a launch requested elsewhere never transfers its cancellation rights.
        """
        existing = running()
        task = status["task"] if existing else start(holder, user, guard)
        if existing:
            await asyncio.shield(task)
        else:
            await task
        return {"state": status["state"], "message": status["message"]}

    async def handle_launch(request):
        if not start():
            return ports.respond({"error_t": t("Un lancement est déjà en cours")}, status=409)
        ports.log("normal", f"Launch requested by {request.remote}")
        return ports.respond({"state": "starting"}, status=202)

    return {"routes": [("GET", "/launch", handle_state), ("POST", "/launch", handle_launch)],
            # For the watchdog: its relaunch (holder "watchdog", stopped by a
            # user input), whether one runs, and how the last one ended.
            "api": {"start": start, "ensure": ensure, "running": running,
                    "state": lambda: {"state": status["state"], "message": status["message"]}}}
