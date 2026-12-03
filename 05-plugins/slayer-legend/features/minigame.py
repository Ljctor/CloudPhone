"""The Mini-jeu mode (the user, 2026-11-30): plays Slayer Legend's
« Single-Log Bridge Battle » (Guild → Mini Game, the die) in a loop.

GET /minigame   {state, message_t, games, rounds, calibrated}

Runs only while the mode is "minigame". From the battle screen it goes to
Adventure, Guild, then the die; on the mini-game it taps Start (free), then
each round the element that beats the opponent's (once per round: the score
tells a new round), the mini-boss's scroll one element at a time, the rage
in short bursts (any button wins), Confirm at the end, and Start again.
Taps land a little off centre after a short random pause. Every tap goes
through the navigation guard, under the shared lease (holder "minigame"): a
touch of the user pauses it, 0.5 s after it the mini-game goes on. Mission rewards (Obtain) and the ranking are
never tapped. Leaving the mode leaves the mini-game by its own red arrow.
"""

import asyncio
import collections
import random

HOLDER = "minigame"
# The Guild's red back arrow (navigation.json guild/back).
GUILD_BACK = (0.11, 0.96)


def minigame(ports, reader, rules, mode_state, screens=None, rng=None, launch=None, write_png=None,
             parked=None, unpark=None):
    """reader: minigame.py; rules: minigame_rules.py; mode_state(): the mode
    feature's state ({mode, ...}); screens: screens.py (the battle screen)."""
    t = ports.t
    rng = rng or random.Random()
    # The last decisions (diagnostics, GET /minigame): what was read, what
    # was tapped, and when (seconds since the game started).
    recent = collections.deque(maxlen=120)
    # Per game (GET /minigame "last_game"): taps, same-colour bursts, hearts
    # lost (seconds into the game, and what showed then).
    tally = {"answers": 0, "bursts": 0, "lost": []}
    # The screens the last answers were decided on (seconds into the game,
    # the capture, what was read): kept as PNGs when a heart goes, to see
    # which reading gave the wrong colour (the user, 2026-12-01: « tu perds
    # des cœurs que quand tu ne choisis pas la bonne couleur »).
    decided = collections.deque(maxlen=rules.LOST_FRAMES)
    # The test runs (rules.SPRINT): seconds to that score, hearts lost.
    sprints = collections.deque(maxlen=50)
    status = {"boss": None, "began": 0.0, "hearts": None, "state": "off", "message": None, "games": 0, "rounds": 0, "last": None,
              "entry_failures": 0, "task": None}

    def report(state, message):
        if (status["state"], status["message"]) != (state, message):
            ports.log("error" if state == "blocked" else "normal",
                      f"Mini-game: {state}" + (f" ({ports.english(message)})" if message else ""))
        status["state"], status["message"] = state, message

    def active():
        return mode_state().get("mode") == "minigame" and ports.enabled()

    async def look():
        shot = await ports.capture()
        if not shot:
            return None, None
        return shot, await ports.analyse(reader.screen, shot)

    async def settle(accept, timeout=6.0):
        """Fresh looks until accept(shot) holds, at most timeout seconds."""
        deadline = ports.clock.monotonic() + timeout
        while True:
            shot = await ports.capture()
            if shot and await ports.analyse(accept, shot):
                return shot
            if ports.clock.monotonic() >= deadline:
                return None
            await ports.clock.sleep(0.4)

    def bottom_bar(shot):
        """The battle screen, plain or under a bottom panel (Character,
        Equipment…): the bottom bar's Adventure tab is there (2026-11-30:
        the user left Character → Promotion open)."""
        look = screens.look(shot)
        # Not under the Soul Weapon screen: its panel hides the bottom bar
        # (2026-12-01: the Adventure tap landed on nothing, every minute).
        return (isinstance(look, dict) and look.get("screen") == "battle"
                and "soul_weapon" not in look.get("overlays", ()))

    async def enter():
        """To the mini-game from where the game is: the battle screen
        (Adventure first), Adventure (Guild) or the Guild (the die). The
        mode's entry already left the Soul Weapon parking."""
        shot = await ports.capture()
        if shot and await ports.analyse(reader.guild, shot):
            pass
        elif shot and await ports.analyse(reader.adventure, shot):
            await ports.tap(shot, "adventure_map", "guild", (0.63, 0.249))
        elif shot and screens is not None and await ports.analyse(bottom_bar, shot):
            await ports.tap(shot, "battle", "menu_adventure", (0.755, 0.966))
            shot = await settle(reader.adventure)
            if not shot:
                raise ports.Busy(t("Mini-jeu : Aventure non reconnue"))
            await ports.tap(shot, "adventure_map", "guild", (0.63, 0.249))
        else:
            raise ports.Busy(t("Mini-jeu : écran de combat non reconnu"))
        if not await ports.analyse(reader.guild, shot):
            shot = await settle(reader.guild, timeout=10.0)
            if not shot:
                raise ports.Busy(t("Mini-jeu : Guilde non reconnue"))
        await ports.tap(shot, "guild", "minigame", reader.GUILD_MINIGAME, verified=True)
        if not await settle(reader.in_minigame):
            raise ports.Busy(t("Mini-jeu : mini-jeu non ouvert"))

    async def game():
        """One pass under the lease: enter if needed, then play while the
        mode stays; returns at the end of a game or when the mode changes."""
        async with ports.leased(HOLDER, "mini-game", rules.LEASE_SECONDS):
            shot, seen = await look()
            if seen is None:
                await enter()
                status["entry_failures"] = 0
            while active():
                shot, seen = await look()
                if not shot:
                    return
                opponent = await ports.analyse(reader.opponent, shot) if seen == "round" else None
                score = await ports.analyse(reader.score, shot) if seen == "round" else None
                if seen == "round":
                    # The round answered is the same score and the same
                    # opponents on the log: either changing is a new round.
                    score = (score, await ports.analyse(reader.queue, shot))
                last = status["last"]
                since = (last[0], ports.clock.monotonic() - last[1], *last[2:]) if last else None
                move = rules.step(seen, opponent, score, since)
                now = ports.clock.monotonic()
                owed = status.get("owed") if seen in ("round", "countdown") else None
                if owed and seen == "round":
                    points = await ports.analyse(reader.score_value, shot) \
                        if hasattr(reader, "score_value") else None
                    owed = rules.owed_left(owed, now, score[1], points)
                elif owed:
                    owed = rules.owed_left(owed, now)
                status["owed"] = owed
                if owed and move[0] == "tap" and move[1].startswith("element_"):
                    move = ("wait",)  # this one was answered in the burst
                if seen == "round" and rules.SPRINT and status.get("sprint_t") is None \
                        and hasattr(reader, "score_value"):
                    points = await ports.analyse(reader.score_value, shot)
                    if points is not None and points >= rules.SPRINT:
                        # The test: the time to SPRINT points, then the
                        # game ended by its red arrow (Battle Completed).
                        status["sprint_t"] = round(now - status["began"], 1)
                        sprints.append({"seconds": status["sprint_t"], "score": points,
                                        "lost": len(tally["lost"]), "answers": tally["answers"],
                                        "bursts": tally["bursts"]})
                        ports.log("normal", f"Mini-game: {points} points in {status['sprint_t']} s "
                                  f"({len(tally['lost'])} heart(s) lost); game ended by its red arrow")
                        await ports.tap(shot, "minigame", "quit", rules.jitter(reader.QUIT, rng), verified=True)
                        await ports.clock.sleep(1.0)
                        continue
                if seen in ("round", "boss", "fever"):
                    left = await ports.analyse(reader.hearts, shot)
                    if status.get("hearts") is not None and left < status["hearts"]:
                        recent.append((round(ports.clock.monotonic() - status["began"], 2), "heart lost", left))
                        tally["lost"].append((round(ports.clock.monotonic() - status["began"], 1), seen,
                                              list(recent)[-6:-1]))
                        keep_lost(shot)
                    status["hearts"] = left
                recent.append((round(ports.clock.monotonic() - status["began"], 2), seen, opponent,
                               await ports.analyse(reader.scroll, shot) if seen == "boss" else None, move))
                if move[0] == "enter":
                    return
                if seen != "boss":
                    status["boss"] = status["boss_read"] = None
                if move[0] == "fever":
                    # The rage: any button wins; short bursts at a person's
                    # pace while it shows, a fresh look between two.
                    picks = [rng.choice(reader.ELEMENTS) for _ in range(rules.FEVER_BURST)]
                    await ports.taps(shot, "minigame",
                                     [(f"element_{e}", rules.jitter(reader.button(e), rng)) for e in picks],
                                     [rules.delay(rng, rules.FEVER_GAP) for _ in picks[1:]],
                                     verified={f"element_{e}" for e in picks})
                    status["rounds"] += len(picks)
                    status["last"] = status["owed"] = None
                    continue
                if move[0] == "boss":
                    # The mini-boss: every element left in one burst, once
                    # the reading holds STEADY s; again only when nothing
                    # changed for BOSS_WAIT (rules.boss_due).
                    left = await ports.analyse(reader.scroll, shot)
                    pending, now = status["boss"], ports.clock.monotonic()
                    moves = rules.boss_answers(left)
                    read = status.get("boss_read")
                    if not read or read[0] != left:
                        status["boss_read"] = read = (left, now)
                    if pending and moves and len(left) < pending[0]:
                        status["boss"] = pending = (len(left), now)
                    if not moves or now - read[1] < rules.STEADY or not rules.boss_due(left, pending, now):
                        await ports.clock.sleep(rules.ROUND_LOOK)
                        continue
                    await ports.clock.sleep(rules.delay(rng))
                    points = [(name, rules.jitter(reader.button(name[len("element_"):]), rng)) for name in moves]
                    decided.append((round(now - status["began"], 2), shot,
                                    {"seen": seen, "scroll": list(left), "taps": list(moves)}))
                    if len(points) > 1:
                        await ports.taps(shot, "minigame", points,
                                         [rules.delay(rng, rules.BOSS_GAP) for _ in points[1:]],
                                         verified=set(moves))
                    else:
                        await ports.tap(shot, "minigame", points[0][0], points[0][1], verified=True)
                    status["boss"] = (len(left), ports.clock.monotonic())
                    status["rounds"] += len(moves)
                    tally["answers"] += len(moves)
                    continue
                if move[0] == "tap":
                    name = move[1]
                    point = {"start": reader.START, "confirm": reader.CONFIRM}.get(name) \
                        or reader.button(name[len("element_"):])
                    run, burst = 1, [name[len("element_"):]]
                    if name.startswith("element_") and seen == "round":
                        burst = rules.burst_moves(await ports.analyse(reader.queue, shot), opponent) or burst
                        run = len(burst)
                    if name.startswith("element_"):
                        # A person's reaction, counted from the capture.
                        stamp = ports.capture_time(shot) if hasattr(ports, "capture_time") else None
                        age = ports.clock.wall() - stamp if stamp is not None and hasattr(ports.clock, "wall") else 0
                        await ports.clock.sleep(rules.reaction(rng, age))
                    if name.startswith("element_"):
                        decided.append((round(ports.clock.monotonic() - status["began"], 2), shot,
                                        {"seen": seen, "opponent": opponent, "run": run, "tap": name,
                                         "burst": burst}))
                    if run > 1:
                        # Three by three, or the same colour in a row: one
                        # burst, one answer each, then the log must empty.
                        await ports.taps(shot, "minigame",
                                         [(f"element_{e}", rules.jitter(reader.button(e), rng)) for e in burst],
                                         rules.burst_gaps(burst, rng), verified={f"element_{e}" for e in burst})
                        recent.append((round(ports.clock.monotonic() - status["began"], 2), "burst", burst))
                        tally["bursts"] += 1
                    else:
                        await ports.tap(shot, "minigame", name, rules.jitter(point, rng), verified=True)
                    if name.startswith("element_") and seen == "round":
                        # These opponents stand until hit: none answered
                        # again (rules.owed_left).
                        base = await ports.analyse(reader.score_value, shot) \
                            if hasattr(reader, "score_value") else None
                        answered = tuple(score[1][:run]) if score[1] and len(score[1]) >= run else (opponent,) * run
                        status["owed"] = (run, ports.clock.monotonic(), answered, base)
                    if name.startswith("element_"):
                        status["rounds"] += run
                        tally["answers"] += run
                        if seen == "round":
                            status["last"] = (score, ports.clock.monotonic())  # the burst: status["owed"]
                    elif name == "start":
                        # The start screen stays a moment after the tap:
                        # wait for it to go, never a second Start
                        # (2026-11-30: one game counted five times).
                        if not await settle(lambda shot: reader.screen(shot) != "start"):
                            return
                        status["games"] += 1
                        status["began"], status["hearts"] = ports.clock.monotonic(), None
                        status["sprint_t"], status["owed"] = None, None
                        recent.clear()
                        decided.clear()
                        tally.update(answers=0, bursts=0, lost=[])
                        report("playing", t("Mini-jeu : partie {games}, {rounds} manches jouées",
                                            games=status["games"], rounds=status["rounds"]))
                    elif name == "confirm":
                        # Its end screen, kept for the score (overwritten
                        # each game: failures/minigame_end.png).
                        path = ports.data_path("failures/minigame_end.png") if write_png else None
                        if path:
                            write_png(path, shot)
                        status["last_game"] = {"seconds": round(ports.clock.monotonic() - status["began"]),
                                               **{key: value for key, value in tally.items()}}
                        ports.log("normal", f"Mini-game: game {status['games']} over "
                                  f"({status['rounds']} rounds answered so far)")
                        await ports.clock.sleep(1.0)
                        return
                await ports.clock.sleep(rules.ROUND_LOOK)

    def keep_lost(shot):
        """The screens behind a heart lost: failures/minigame_lost_<k>_<i>.png
        (k: the loss, at most LOST_KEPT per game, overwritten next game; i:
        oldest first, the last one the screen where the heart was seen
        gone) and what was read on each (GET /minigame last_game)."""
        k = len(tally["lost"]) - 1
        if not write_png or k >= rules.LOST_KEPT:
            return
        frames = list(decided) + [(round(ports.clock.monotonic() - status["began"], 2), shot, {"seen": "lost"})]
        for i, (_, frame, _) in enumerate(frames):
            path = ports.data_path(f"failures/minigame_lost_{k}_{i}.png")
            if path:
                write_png(path, frame)
        tally["lost"][-1] = (*tally["lost"][-1], [(when, read) for when, _, read in frames])

    async def leave():
        """The mode changed while the mini-game shows: back to the Adventure
        panel, the farming's way back to battle knows it (2026-12-03: the
        end screen left up blocked Gear Farming 2 h). A game under way is
        ended by its red arrow (the mode is no longer the mini-game's),
        its end screen confirmed, the start screen left by its red arrow,
        then the Guild by its own back arrow. Each tap on a fresh reading."""
        try:
            async with ports.leased(HOLDER, "leave the mini-game", 60):
                for _ in range(8):
                    shot, seen = await look()
                    if not shot:
                        return
                    if seen in ("round", "countdown", "boss", "fever"):
                        await ports.tap(shot, "minigame", "quit", rules.jitter(reader.QUIT, rng), verified=True)
                        await settle(lambda s: reader.screen(s) == "end", timeout=8.0)
                    elif seen == "end":
                        await ports.tap(shot, "minigame", "confirm", reader.CONFIRM, verified=True)
                        await settle(lambda s: reader.screen(s) == "start", timeout=8.0)
                    elif seen == "start":
                        await ports.tap(shot, "minigame", "back", reader.BACK, verified=True)
                        await settle(reader.guild, timeout=8.0)
                    elif seen is None and await ports.analyse(reader.guild, shot):
                        # Entered from the Adventure panel by this mode.
                        await ports.tap(shot, "guild", "back", GUILD_BACK, verified=True)
                        await settle(reader.adventure, timeout=8.0)
                        return
                    else:
                        return
        except ports.Busy:
            pass

    async def loop():
        was_active = False
        try:
            while True:
                if not active():
                    if was_active:
                        await leave()
                        report("off", None)
                        was_active = False
                    await ports.clock.sleep(rules.IDLE_LOOK)
                    continue
                was_active = True
                if not await ports.focused():
                    report("waiting", t("Mini-jeu : le jeu n’est pas au premier plan"))
                    if launch is not None:
                        # The game closed (2026-12-01: the home screen): the
                        # plugin's own launch, which never kills the game.
                        try:
                            await launch["ensure"](HOLDER)
                        except ports.Busy:
                            pass
                    await ports.clock.sleep(rules.IDLE_LOOK)
                    continue
                if parked is not None and unpark is not None:
                    shot = await ports.capture()
                    if shot and await ports.analyse(parked, shot):
                        # The farming modes' parking: left by its own red X
                        # (the stage change's unpark, its own lease).
                        try:
                            await unpark("minigame")
                        except ports.Busy:
                            pass
                        await ports.clock.sleep(rules.IDLE_LOOK)
                        continue
                try:
                    await game()
                except ports.Busy as e:
                    why = getattr(e, "t", None) or t("{why}", why=str(e))
                    if isinstance(why, dict) and why.get("template", "").startswith("Mini-jeu"):
                        status["entry_failures"] += 1
                        if status["entry_failures"] >= rules.ENTRY_TRIES:
                            report("blocked", why)
                            await ports.notify(f"Mini-game stopped: {ports.english(why)}")
                            await ports.clock.sleep(60)
                            status["entry_failures"] = 0
                            continue
                    report("waiting", t("Mini-jeu : en attente ({why})", why=why))
                    if isinstance(why, dict) and why.get("template") == "l’utilisateur joue":
                        # Back 0.5 s after the user's last touch: look often.
                        await ports.clock.sleep(rules.USER_LOOK)
                        continue
                except asyncio.CancelledError:
                    raise
                except Exception as e:
                    ports.log("warning", f"Mini-game: pass failed: {e!r}"[:300])
                await ports.clock.sleep(rules.IDLE_LOOK)
        finally:
            status["task"] = None

    async def start(app):
        status["task"] = ports.spawn(loop())

    def state():
        return {"state": status["state"], "message_t": status["message"], "games": status["games"],
                "rounds": status["rounds"], "calibrated": bool(reader.CALIBRATED),
                "recent": list(recent), "last_game": status.get("last_game"),
                "sprint": rules.SPRINT, "sprints": list(sprints)}

    async def handle(request):
        return ports.respond(state())

    return {"routes": [("GET", "/minigame", handle)], "startup": [start],
            "api": {"state": state, "game": game, "enter": enter, "leave": leave}}
