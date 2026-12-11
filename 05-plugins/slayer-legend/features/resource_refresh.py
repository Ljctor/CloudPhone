"""Bounded resource-reading visits under their own exclusive lease.
The selected farming instruction is unchanged. No equip, enhancement,
purchase or engraving action is part of this circuit.
"""
import asyncio
import copy


# The mode whose visits read the L3 weapons first (features/stage_search.py).
GEAR_MODE = "mpw18"


class Stopped(RuntimeError):
    pass


class Interrupted(Stopped):
    pass


class UnreadCounter(Stopped):
    pass


class OutOfTime(Stopped):
    """The visit's budget ran out: the counters left are deferred, and the
    return to the Soul Weapon screen still gets its own reserve."""


def resource_refresh(ports, screens, navigation, equipment, weapon, scrolling, modes, farming, gold, rules, loadout=None):
    saved = ports.store.saved.get("resource_refresh") or {}
    status = {"active": False, "result": "idle", "intention": None, "reason_t": None,
              "supervised_verified": saved.get("supervised_verified") is True,
              "last_attempt": saved.get("last_attempt"), "last_complete": saved.get("last_complete"),
              "next_at": 0, "read": dict(saved.get("read") or {}), "missing": [],
              "priority": [], "unsupported": rules.unsupported(), "coverage_complete": False,
              "deferred_groups": [name for name in saved.get("deferred_groups", [])
                                  if name in ("cubes", "weapon_l3", "accessory_l3")],
              "phase_outcomes": {}, "requested": {}}
    running = {"task": None, "mode": None, "deadline": None, "reported": None, "supervised_task": None,
               "cancelled": False, "supervised": False, "loadout": None, "returning": False}
    ports.store.register("resource_refresh", lambda: {key: status[key] for key in (
        "last_attempt", "last_complete", "read", "supervised_verified", "deferred_groups")})

    def state():
        return {**status, "enabled": ports.enabled(), "read": dict(status["read"]), "missing": list(status["missing"]),
                "priority": list(status["priority"]), "unsupported": copy.deepcopy(status["unsupported"]),
                "deferred_groups": list(status["deferred_groups"]), "phase_outcomes": copy.deepcopy(status["phase_outcomes"]),
                "requested": {field: at for field, at in status["requested"].items()
                              if status["read"].get(field, 0) < at}}

    def request_refresh(fields, urgent=False):
        """Queue metadata for the existing actor; never bypass its mode/lease gates.
        An automatic request (the progression audit asks every minute) never
        brings the next visit closer than EVERY after the last one: each
        visit leaves the parking screen. urgent: the user's own request."""
        wanted = set(fields) & set((*rules.RESOURCE_FIELDS, *rules.EXTRA_FIELDS))
        if wanted:
            now = ports.clock.wall()
            status["requested"].update({field: now for field in wanted})
            soonest = now if urgent else max(now, (status["last_attempt"] or 0) + rules.EVERY)
            status["next_at"] = min(status["next_at"], soonest)
        return state()

    def report(result, reason=None):
        status.update(result=result, reason_t=reason)
        key = (result, str(reason))
        if key != running["reported"] and result in ("blocked", "failed"):
            ports.log("error", "Resource refresh: " + ports.english(reason))
        running["reported"] = key

    def recovery():
        current = farming.get("soul_weapon_state", lambda: None)() or {}
        return current.get("recovery")

    def check():
        current = modes["state"]()
        if (running["cancelled"] or current.get("mode") != running["mode"]
                or loadout is not None and loadout(running["mode"]) != running["loadout"]
                or not rules.eligible(current, ports.enabled(), recovery(), supervised=running["supervised"], in_visit=True)
                or farming["soul_weapon_switch"]() != "real" or ports.pause_left() > 0):
            raise Interrupted("refresh no longer authorized")
        # The return to the parking screen has its own reserve past the
        # visit's deadline: a visit out of time must never strand the game
        # in Equipment (it did, 2026-11-22, on a slow frame rate).
        limit = running["returning"] or running["deadline"]
        if ports.clock.monotonic() >= limit:
            raise OutOfTime("resource visit exceeded its time budget")

    def identity(seen):
        if seen.get("screen") != "battle":
            return None
        overlays = set(seen.get("overlays") or ())
        if overlays - {"panel", "better_weapon_toast", "equipment_weapon", "equipment_accessories", "weapon_detail", "soul_weapon"}:
            return None
        for name in ("weapon_detail", "soul_weapon", "equipment_accessories", "equipment_weapon"):
            if name in overlays:
                return name
        return "battle" if seen.get("plain") and not overlays - {"better_weapon_toast"} else None

    async def look(expected=None):
        check()
        if not await ports.focused():
            raise Interrupted("game no longer in front")
        shot = await ports.capture(max_age=0)
        if not shot:
            raise Stopped("no fresh capture")
        seen = await ports.analyse(screens.look, shot)
        check()
        found = identity(seen)
        if expected is not None and found != expected:
            raise Stopped(f"expected {expected}, observed {found or 'unidentified screen'}")
        return shot, found

    def intention(destination, phase):
        status["intention"] = {"kind": "resource_refresh", "destination": destination, "phase": phase,
                               "at": ports.clock.wall(),
                               "purpose_t": ports.t("Actualiser les compteurs de ressources"),
                               "route": None, "route_known": False}

    def move(screen, name):
        return next(item for item in navigation.connections(screen) if item["id"] == name)

    async def arrived(destination, alternatives=()):
        end = ports.clock.monotonic() + rules.WAIT
        while True:
            shot, found = await look()
            if found in (destination,) + alternatives:
                return shot
            if ports.clock.monotonic() >= end:
                raise Stopped(f"destination {destination} not observed")
            await ports.clock.sleep(rules.FRAME_POLL)

    async def tap(screen, name, destination, predicate=None, alternatives=()):
        intention(destination, "navigation")
        shot, _ = await look(screen)
        if predicate is not None and not await ports.analyse(predicate, shot):
            raise Stopped(f"uncalibrated or unsafe {screen}/{name}")
        check()
        await ports.tap(shot, screen, name, tuple(move(screen, name)["tap"]), verified=predicate is not None)
        return await arrived(destination, alternatives)

    async def scroll(screen, back=False):
        intention(screen, "scrolling")
        before, _ = await look(screen)
        tab = "weapon" if screen == "equipment_weapon" else "accessories"
        if not await ports.analyse(equipment.scroll_safe, before, tab):
            raise Stopped("equipment scroll gap not safely observed")
        start, end = scrolling.swipe_of(move(screen, "scroll"), back)
        check()
        await ports.swipe(before, screen, "scroll", start, end, scrolling.SWIPE_MS, verified=True)
        await ports.clock.sleep(scrolling.SETTLE)
        after, _ = await look(screen)
        end_at = ports.clock.monotonic() + rules.WAIT
        while True:
            await ports.clock.sleep(rules.FRAME_POLL)
            settled, _ = await look(screen)
            if await ports.analyse(scrolling.moved, after, settled,
                                   next(area["rect"] for area in screens.TREE[screen]["scroll"]
                                        if area.get("move") == f"{screen}/scroll")) < scrolling.MOVED:
                return before, settled
            if ports.clock.monotonic() >= end_at:
                raise Stopped("equipment list did not settle")
            after = settled

    def viewport(screen):
        return next(area["rect"] for area in screens.TREE[screen]["scroll"] if area.get("move") == f"{screen}/scroll")

    async def to_start(screen):
        for _ in range(rules.MOST_SCROLLS):
            before, after = await scroll(screen, back=True)
            if await ports.analyse(scrolling.moved, before, after, viewport(screen)) < scrolling.MOVED:
                return after
        raise Stopped("equipment list start not reached within gesture limit")

    async def sample(shot, field):
        check()
        # The bounded capture metadata cache can rotate while OCR awaits.
        # Keep acquisition time with this observation before starting OCR.
        captured_at = ports.capture_time(shot)
        if captured_at is None:
            raise Stopped("resource capture acquisition time unavailable")
        readings = await ports.game["scan"](shot, rules.READERS)
        check()  # OCR can overlap a changed loadout, user input or shutdown.
        observed = dict(readings)
        for colour, value in (readings.get("souls") or {}).items():
            observed["soul_" + colour] = value
        gold["observe_resources"](shot, readings, captured_at)
        for name in (*rules.RESOURCE_FIELDS, *rules.EXTRA_FIELDS):
            value = observed.get(name)
            raw = value.get("value") if isinstance(value, dict) else value
            if type(raw) is int and raw >= 0:
                status["read"][name] = captured_at
                if name in status["missing"]:
                    status["missing"].remove(name)
        if field is None:
            return observed
        value = observed.get(field)
        raw = value.get("value") if isinstance(value, dict) else value
        if type(raw) is not int or raw < 0:
            raise UnreadCounter(f"{field} unread on its fresh capture")
        return value

    async def read_l3(screen, field):
        for attempt in range(rules.MOST_SCROLLS + 1):
            shot, _ = await look(screen)
            if await ports.analyse(equipment.card_visible, shot):
                # The destination is the whole Legendary Grade 3 card.
                # Failed OCR must not scroll past an already-visible target.
                first = await sample_counter(shot, field, screen)  # a real zero is valid
                counter = gold.get("resources", lambda: {})().get(field, {})
                if (counter.get("rate") is None and ports.clock.monotonic() + rules.BOOTSTRAP_GAP
                        + rules.RETURN_RESERVE < running["deadline"]):
                    # Establish a slope on this visit when time permits.
                    # Keep its first dated baseline if the next number does
                    # not read; changed screens/input still stop the circuit.
                    check()
                    await ports.clock.sleep(rules.BOOTSTRAP_GAP)
                    second, _ = await look(screen)
                    if await ports.analyse(equipment.card_visible, second):
                        try:
                            await sample_counter(second, field, screen)
                        except UnreadCounter:
                            await look(screen)
                return first
            if attempt < rules.MOST_SCROLLS:
                before, after = await scroll(screen)
                if await ports.analyse(scrolling.moved, before, after, viewport(screen)) < scrolling.MOVED:
                    break
        raise UnreadCounter(f"{field} not found or unread within gesture limit")

    async def phase(field, expected, operation):
        status["deferred_groups"] = [name for name in status["deferred_groups"] if name != field]
        status["phase_outcomes"][field] = {"result": "reading"}
        try:
            await operation()
            if status["phase_outcomes"][field]["result"] == "reading":
                status["phase_outcomes"][field] = {"result": "observed"}
        except UnreadCounter as error:
            status["phase_outcomes"][field] = {"result": "unread", "reason": str(error)}
            # A missing number is independent from the next resource. Only
            # continue once the unchanged, authorized screen is read again;
            # a different screen/user interruption must still stop everything.
            await look(expected)
            status["missing"].append(field)

    async def sample_counter(shot, field, screen):
        # Recognition can precede the counter's settled raster. Retry only
        # fresh frames of this same guarded screen, within the visit's
        # existing deadline; never reuse the previous balance as a reading.
        # The Cube balance can retain one ambiguous raster for several
        # seconds. Observe across its next real change instead of spending
        # every retry on that same number; keep time for the safe return.
        cube = field == "cubes"
        until = min(ports.clock.monotonic() + rules.CUBE_READ_WAIT,
                    running["deadline"] - rules.RETURN_RESERVE)
        for attempt in range(12 if cube else 3):
            try:
                return await sample(shot, field)
            except UnreadCounter:
                delay = rules.CUBE_READ_POLL if cube else .3
                if attempt == (11 if cube else 2) or cube and ports.clock.monotonic() + delay > until:
                    raise
                await ports.clock.sleep(delay)
                shot, _ = await look(screen)

    async def cubes(shot):
        await sample_counter(shot, "cubes", "weapon_detail")
        # A global slope can belong to an older mode/configuration. Each
        # visit needs its own two real observations for current attribution.
        if ports.clock.monotonic() + rules.BOOTSTRAP_GAP + rules.RETURN_RESERVE < running["deadline"]:
            await ports.clock.sleep(rules.BOOTSTRAP_GAP)
            second, _ = await look("weapon_detail")
            await sample_counter(second, "cubes", "weapon_detail")
        else:
            status["phase_outcomes"]["cubes"] = {"result": "baseline_only", "reason": "return budget reserved"}
            if "cubes" not in status["deferred_groups"]:
                status["deferred_groups"].append("cubes")

    async def visible_resources(shot, screen, fields):
        observed = await sample(shot, None)
        for field in fields:
            value = observed.get(field)
            raw = value.get("value") if isinstance(value, dict) else value
            if type(raw) is not int or raw < 0:
                if field not in status["missing"]:
                    status["missing"].append(field)
        check()

    async def equipment_weapon():
        _, source = await look()
        if source == "soul_weapon":
            await tap("soul_weapon", "close", "equipment_weapon")
        elif source == "battle":
            await tap("battle", "menu_equipment", "equipment_weapon", alternatives=("equipment_accessories",))
            _, opened = await look()
            if opened == "equipment_accessories":
                await tap("equipment_accessories", "weapon", "equipment_weapon")
        elif source == "equipment_accessories":
            await tap("equipment_accessories", "weapon", "equipment_weapon")
        elif source == "weapon_detail":
            await tap("weapon_detail", "close", "equipment_weapon")
        elif source != "equipment_weapon":
            raise Stopped("no calibrated resource route from the current screen")

    async def refresh_souls():
        """The game caches its souls labels until Equipment itself reopens."""
        if not callable(gold.get('observe_souls_snapshot')):
            return  # Legacy integration cannot certify a refreshed snapshot.
        await equipment_weapon()
        shot, _ = await look('equipment_weapon')
        seen = await ports.analyse(screens.look, shot)
        tab = await ports.analyse(screens.open_tab, shot)
        if tab != (.41, 'equipment_weapon') or seen.get('screen') != 'battle':
            raise Stopped('Equipment active tab unread; souls refresh not performed')
        intention('battle', 'navigation')
        check()
        await ports.tap(shot, 'equipment_weapon', 'close_tab', (.41, screens.TAB_TAP_Y),
                        verified=True, seen={'look': seen, 'combat_visible': True,
                                             'active_tab': 'equipment_weapon'})
        await arrived('battle')
        await equipment_weapon()
        await return_to_park()
        # Back on the parking screen mid-visit: the visit goes on under its
        # own deadline, and the final return gets its full grace again
        # (2026-12-08: this return's grace stayed set, ran out during the
        # visit, and every later return stopped on « time budget »).
        running["returning"] = False
        await ports.clock.sleep(rules.FRAME_POLL)
        shot, _ = await look('soul_weapon')
        observed = await sample(shot, None)
        check()
        gold['observe_souls_snapshot'](shot, observed, ports.capture_time(shot))
        # This stock has been reacquired, including unchanged colours.
        await visible_resources(shot, 'soul_weapon', rules.SOUL_FIELDS)

    async def circuit():
        shot, source = await look()
        if source is None:
            raise Stopped("no calibrated resource route from the current screen")
        await visible_resources(shot, source, rules.TOP_FIELDS)
        await refresh_souls()
        soul_rates = gold.get('soul_rates')
        if (callable(soul_rates) and any(soul_rates().get(colour, {}).get('rate') is None
                                        for colour in ('green', 'blue', 'red'))
                and ports.clock.monotonic() + rules.BOOTSTRAP_GAP + rules.RETURN_RESERVE + 5 < running['deadline']):
            # Two independently reopened stocks establish the initial slope;
            # waiting on the same cached label would only fabricate a zero.
            await ports.clock.sleep(rules.BOOTSTRAP_GAP)
            check()
            await refresh_souls()
        groups = {"cubes": ("cubes",), "weapon_l3": ("weapon_l3",), "accessory_l3": ("accessory_l3",)}
        # A group omitted for the return reserve goes first next time.
        # Otherwise repeatedly unverified counters can starve an old balance.
        deferred = list(status["deferred_groups"])
        order = sorted(groups, key=lambda name: (name not in deferred,
                       deferred.index(name) if name in deferred else min(status["priority"].index(field) for field in groups[name])))
        if running["mode"] == GEAR_MODE and "weapon_l3" in order:
            # Gear Farming's automatic stage measures L3 weapons per hour
            # from this count: read it first at every visit (2026-12-11:
            # deferred for the time budget, no reading for 45 min).
            order.remove("weapon_l3")
            order.insert(0, "weapon_l3")
        for name in order:
            if ports.clock.monotonic() + rules.RETURN_RESERVE >= running["deadline"]:
                for remaining in order[order.index(name):]:
                    if remaining not in status["deferred_groups"]:
                        status["deferred_groups"].append(remaining)
                    status["phase_outcomes"][remaining] = {"result": "budget_deferred"}
                    if remaining not in status["missing"]:
                        status["missing"].append(remaining)
                break
            await equipment_weapon()
            if name == "cubes":
                await to_start("equipment_weapon")
                shot = await tap("equipment_weapon", "inspect_weapon", "weapon_detail", equipment.inspect_weapon_safe)
                intention("weapon_detail", "reading")
                await phase("cubes", "weapon_detail", lambda: cubes(shot))
                await tap("weapon_detail", "close", "equipment_weapon")
            elif name == "weapon_l3":
                await to_start("equipment_weapon")
                await phase(name, "equipment_weapon", lambda: read_l3("equipment_weapon", "weapon_l3"))
            else:
                await tap("equipment_weapon", "accessories", "equipment_accessories")
                await to_start("equipment_accessories")
                await phase(name, "equipment_accessories", lambda: read_l3("equipment_accessories", "accessory_l3"))
                await tap("equipment_accessories", "weapon", "equipment_weapon")
        await return_to_park()
        shot, _ = await look("soul_weapon")
        intention("soul_weapon", "reading")
        await visible_resources(shot, "soul_weapon", rules.TOP_FIELDS + rules.SOUL_FIELDS)
        gold["current"]()

    async def return_to_park():
        """Only calibrated read-only returns, while still authorized and
        holding this visit's lease. Never cleanup through a user's input."""
        if not running["returning"]:
            # The return's own deadline, from when it starts.
            running["returning"] = ports.clock.monotonic() + rules.RETURN_GRACE
        _, source = await look()
        if source == "soul_weapon":
            return
        if source == "battle":
            # Out of time between the souls' close and reopen of Equipment:
            # the visit's own calibrated way in, then on to Soul Weapon.
            await equipment_weapon()
            _, source = await look()
        if source == "weapon_detail":
            await tap("weapon_detail", "close", "equipment_weapon")
        elif source == "equipment_accessories":
            await tap("equipment_accessories", "weapon", "equipment_weapon")
        elif source != "equipment_weapon":
            raise Stopped("no calibrated return from the observed screen")
        await tap("equipment_weapon", "soul_weapon", "soul_weapon",
                  lambda shot: weapon.tab(shot) == "weapon")

    async def tick(supervised=False):
        if status["active"]:
            return state()
        if not status["supervised_verified"] and not supervised:
            # A background eligibility check must not erase the outcome of
            # the supervised attempt that explains why this gate is closed.
            if status["result"] in ("idle", "pending_supervision"):
                report("pending_supervision", ports.t("Actualisation des ressources : premier passage supervisé en attente"))
            return state()
        if not supervised and ports.clock.wall() < status["next_at"]:
            return state()
        current = modes["state"]()
        if not rules.eligible(current, ports.enabled(), recovery(), supervised=supervised) or ports.pause_left() > 0:
            return state()
        if farming["soul_weapon_switch"]() != "real":
            report("deferred", ports.t("Soul Weapon désactivée : configuration demandée non appliquée"))
            return state()
        status["missing"] = rules.missing(screens, navigation, equipment)
        if status["missing"]:
            status["next_at"] = ports.clock.wall() + rules.EVERY
            report("blocked", ports.t("Actualisation des ressources bloquée : {gates}", gates=", ".join(status["missing"])))
            return state()
        facts = ports.game.get("facts", lambda: {})()
        status["priority"] = rules.priority(facts, status["read"])
        status["coverage_complete"] = False
        status["phase_outcomes"] = {}
        status["last_attempt"] = ports.clock.wall()
        running.update(task=asyncio.current_task(), mode=current["mode"], deadline=ports.clock.monotonic() + rules.DEADLINE,
                       cancelled=False, supervised=supervised, returning=False,
                       loadout=copy.deepcopy(loadout(current["mode"]) if loadout else None))
        try:
            async with ports.leased(rules.HOLDER, "refresh resource balances", rules.DEADLINE + rules.RETURN_GRACE + 10):
                status["active"] = True
                report("running")
                try:
                    await circuit()
                    for field in rules.RESOURCE_FIELDS:
                        if status["read"].get(field, float("-inf")) < status["last_attempt"] and field not in status["missing"]:
                            status["missing"].append(field)
                except (ports.Busy, Interrupted, asyncio.CancelledError):
                    raise
                except OutOfTime:
                    # What was read is kept; what was not is deferred to the
                    # next visit. Back to the parking screen in its reserve,
                    # counted from now (an earlier return's is spent).
                    running["returning"] = ports.clock.monotonic() + rules.RETURN_GRACE
                    await return_to_park()
                    for field in rules.RESOURCE_FIELDS:
                        if status["read"].get(field, float("-inf")) < status["last_attempt"] and field not in status["missing"]:
                            status["missing"].append(field)
                    status["timeouts"] = status.get("timeouts", 0) + 1
                except Exception:
                    try:
                        await return_to_park()
                    except Exception:
                        pass  # unknown/changed screen: no blind return tap
                    raise
                if status["missing"]:
                    report("partial", ports.t("Actualisation des ressources incomplète : {fields}",
                                               fields=", ".join(status["missing"])))
                else:
                    status["coverage_complete"] = (not status["unsupported"] and all(
                        status["read"].get(field, float("-inf")) >= status["last_attempt"]
                        for field in rules.RESOURCE_FIELDS))
                    status["last_complete"] = ports.clock.wall()
                    report("complete")
                if supervised:
                    # Every phase ended at a freshly recognized Soul Weapon
                    # screen. Unread counters can be partial; failed or
                    # interrupted navigation never establishes supervision.
                    status["supervised_verified"] = True
        except ports.Busy:
            report("deferred")
        except Interrupted:
            report("interrupted")
        except asyncio.CancelledError:
            report("interrupted")
            raise
        except Exception as exc:
            report("failed", ports.t("Actualisation des ressources arrêtée : {why}", why=str(exc)))
        finally:
            delay = rules.POLL if status["result"] in ("deferred", "interrupted") else rules.EVERY
            status.update(active=False, intention=None, next_at=ports.clock.wall() + delay)
            running["task"] = None
            ports.store.save()
        return state()

    def cancel():
        running["cancelled"] = True
        task = running["task"]
        if task is not None and not task.done():
            task.cancel()

    async def watch():
        task = None
        try:
            while True:
                if task is None or task.done():
                    if task is not None and not task.cancelled():
                        task.exception()
                    task = ports.spawn(tick())
                await ports.clock.sleep(rules.POLL)
        finally:
            if task is not None and not task.done():
                task.cancel()
                try:
                    await task
                except asyncio.CancelledError:
                    pass

    async def start(app):
        ports.spawn(watch())

    async def handle_get(request):
        return ports.respond(state())

    async def handle_request(request):
        try:
            if await request.json() != {}:
                raise ValueError()
        except (ValueError, TypeError):
            return ports.respond({"error_t": ports.t("Attendu : {expected}", expected="{}")}, status=400)
        queued = request_refresh((*rules.RESOURCE_FIELDS, *rules.EXTRA_FIELDS), urgent=True)
        return ports.respond({"accepted": True, **queued}, status=202)

    async def handle_supervised(request):
        try:
            body = await request.json()
        except (ValueError, TypeError, AttributeError):
            body = None
        if not isinstance(body, dict) or body.get("supervised") is not True:
            return ports.respond({"error_t": ports.t("Attendu : {expected}", expected="{supervised: true}")}, status=400)
        task = running["supervised_task"]
        if status["active"] or task is not None and not task.done():
            return ports.respond({"accepted": False, **state()}, status=409)
        running["supervised_task"] = ports.spawn(tick(supervised=True))
        return ports.respond({"accepted": True, **state()})

    return {"api": {"state": state, "intention": lambda: status["intention"], "tick": tick, "cancel": cancel,
                    "request_refresh": request_refresh},
            "routes": [("GET", "/resource-refresh", handle_get), ("POST", "/resource-refresh", handle_supervised),
                       ("POST", "/resource-refresh/request", handle_request)],
            "startup": [start]}
