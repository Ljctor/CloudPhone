"""Equips a farming mode's soul weapon (its loadout's soul_weapon id): the
last step of the stage change feature's farm(), after the preset, and the step
the watchdog asks for after a relaunch (once the game is back). Never
periodic.

The sequence, every move through the navigation guard on a fresh capture
of that screen, under the stage change's lease:

- the battle screen with nothing over it (the stage change's to_battle);
- Equipment (the bottom tab); the Weapon tab must read active (the panel
  may open on Accessories, where the same top-right icon opens Black Orb:
  then the Weapon tab first);
- the Soul Weapon icon; its title must read "Soul Weapon";
- on the list, soul_weapon_rules.plan: select cells (read by the card's
  name), scroll, and Equip only when the target is selected, owned and its
  one tag reads Equip; afterwards the tag must read Unequip with the name
  unchanged. Unequip is never tapped (the guard refuses any tap on a tag
  read Unequip). At most MOST_MOVES moves, and a move that changes nothing
  stops it;
- closed with the red X, then the panel with its own tab (to_battle);
  or left open when the farming mode parks there (ensure's park).

Parking (park): the farming modes' idle place is the Soul Weapon screen,
the battle going on above it and the souls counters shown. Reached by the
same moves (Equipment, the Weapon tab, the Soul Weapon icon), and left by
its red X (leave, then the panel's tab: the stage change's to_battle).
Nothing inside the panel is tapped to park or to stay parked.

Fast: each wait polls for what the move should show (POLL, at most
LIST_WAIT_MOST for stable list readings, SCREEN_WAIT_MOST for screen transitions), no fixed long sleeps. Skipped altogether when the last check
read the target equipped and neither a relaunch nor a user input came
since (the cache, in memory: a gateway restart reads again). Engraving
proof also expires after five minutes, so farming rechecks the actual grid
even if a missed interruption left no pending marker. Its duration is logged.

The engraving (features/engraving_setup.py), once the target is equipped:
its engraving screen (the card's big icon) is set up as the loadout's
variant: every card locked first, the highest-level cards placed, all 8
read locked at the end. Only then is the step done ("ready"); otherwise it
stops with one alert naming what is left. It may take longer than the
60 s budget: then said in the log and in the ready notice. The cache is
set only once the engraving read ready.

The engraving's own switch, engraving (state.json's "engraving"), is "off"
by default: until a first run supervised with the user, no engraving
gesture is made (not even the card's big icon). An engraving asked then
stops the step with an error, « gravure pas mise en place : premier
passage supervisé en attente » ("engraving not set up: first supervised
run pending"), and the weapon is not ready. "real" only with the user
present (POST /farming {engraving}).
"""


import asyncio
import copy
import os


SCREEN_WAIT_MOST = 10.0
# A failed list reading keeps its screen at most this often (seconds).
FAILURE_KEEP_EVERY = 3600

EQUIPMENT_TAP = (0.41, 0.966)
WEAPON_TAB_TAP = (0.12, 0.414)
SOUL_WEAPON_TAP = (0.92, 0.445)
CLOSE_TAP = (0.5, 0.955)
# A mode switch's budget, seconds (the engraving may take longer: said).
BUDGET = 60
# A list scroll: a slow drag (no fling).
SWIPE_MS = 700
# After a scroll the list may still glide: one more look this long after.
SETTLE = 0.4


def write_png(path, shot):
    """Write a capture (width, height, RGB bytes) as a private PNG at path,
    atomically. False when shot is not a real capture or writing fails."""
    if not isinstance(shot, tuple) or len(shot) != 3 or not isinstance(shot[2], (bytes, bytearray)):
        return False
    import importlib.util
    spec = importlib.util.spec_from_file_location(
        "slayer_legend_failure_png", os.path.join(os.path.dirname(__file__), "screenshot_archive.py"))
    archive = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(archive)
    try:
        os.makedirs(os.path.dirname(path), mode=0o700, exist_ok=True)
        with open(path + ".tmp", "wb") as file:
            file.write(archive.png(shot))
        os.chmod(path + ".tmp", 0o600)
        os.replace(path + ".tmp", path)
    except (OSError, ValueError):
        return False
    return True


def soul_weapon(ports, screens, reader, rules, table, helpers, engraving=None):
    """reader: soul_weapon.py; rules: soul_weapon_rules.py; table:
    engravings.json; helpers: the stage change's look, tap (front first),
    front, to_battle and Stop; engraving: {setup (engraving_setup.py's
    engraving_setup), screen (engraving_screen.py), rules
    (engraving_setup_rules.py), variant(id, name): the variant's {pieces}
    (the engraving feature's)}; None: the engraving is not set up."""
    names = reader.names_of(table)
    order = rules.order_names(table)
    kept_failures = {}

    def keep_screen(name, shot):
        """A screen a reading failed on, as a private PNG in the plugin's
        data directory (failures/<name>.png, each at most once an hour): the
        material to calibrate the reader on. Never a gesture. True if kept."""
        now = ports.clock.monotonic()
        if now - kept_failures.get(name, -FAILURE_KEEP_EVERY) < FAILURE_KEEP_EVERY:
            return False
        kept_failures[name] = now
        path = ports.data_path(os.path.join("failures", f"{name}.png")) \
            if callable(getattr(ports, "data_path", None)) else None
        return bool(path and write_png(path, shot))

    def keep_failure(shot, seen):
        if keep_screen("soul_weapon_list", shot):
            ports.log("normal", "Soul weapon: list failure screen kept "
                      f"(rows {len(seen.get('rows') or [])}, selected {seen.get('selected')}, "
                      f"tag {seen.get('tag')}, open {seen.get('open')})")

    by_id = {entry["id"]: entry for entry in table["weapons"]}
    saved = ports.store.saved.get("soul_weapon") or {}
    status = {"direction": saved.get("direction") if saved.get("direction") in (1, -1) else None,
              "switch": "off" if saved.get("switch") == "off" else "real",
              "engraving": "real" if ports.store.saved.get("engraving") == "real" else "off",
              "cache": None, "relaunched": None, "last": None}
    ports.store.register("soul_weapon", lambda: {"direction": status["direction"], "switch": status["switch"]})
    ports.store.register("engraving", lambda: status["engraving"])
    Stop = helpers.Stop
    active = {}
    stopping = set()

    def require_enabled():
        if status["switch"] != "real":
            raise Stop("Soul Weapon désactivée : opération arrêtée")

    async def tracked(operation, *args, **kwargs):
        require_enabled()
        task = asyncio.current_task()
        active[task] = active.get(task, 0) + 1
        try:
            result = await operation(*args, **kwargs)
            require_enabled()
            return result
        except BaseException:
            status["cache"] = None
            raise
        finally:
            active[task] -= 1
            if not active[task]:
                del active[task]
                stopping.discard(task)

    def cancel_active():
        for task in tuple(active):
            if not task.done() and task not in stopping:
                stopping.add(task)
                task.cancel()
        if not active and setup and hasattr(setup, "cancel"):
            setup.cancel()

    async def tap(*args, **kwargs):
        require_enabled()
        await helpers.tap(*args, **kwargs)

    async def wait_for(test, most=None):
        """(shot, value) of the first fresh look where test(shot) is true
        (polled every POLL), or (the last shot, None) after most seconds."""
        end = ports.clock.monotonic() + (rules.WAIT_MOST if most is None else most)
        while True:
            require_enabled()
            await ports.clock.sleep(rules.POLL)
            require_enabled()
            shot = await helpers.look()
            value = await ports.analyse(test, shot)
            if value or ports.clock.monotonic() >= end:
                return shot, value

    def view_of(shot):
        return reader.view(shot, names)

    async def settled(before, move, require_current):
        """The first view that differs from before and reads the same on
        the next look (the card's name follows the frame a moment later):
        (shot, view) or (shot, None)."""
        since = ports.clock.monotonic()
        most = rules.LIST_WAIT_MOST
        end = since + most
        last = None
        polls, changed_seen = 0, False
        while True:
            require_enabled()
            require_current()
            await ports.clock.sleep(rules.POLL)
            require_enabled()
            require_current()
            shot = await helpers.look()
            require_current()
            seen = await ports.analyse(view_of, shot)
            require_current()
            polls += 1
            # A new selected cell whose name does not read is still a move
            # that took (the plan skips it to a neighbour).
            if (seen.get("selected") or (move == "select" and rules.selected_row(seen) is not None)) \
                    and rules.progressed(before, seen):
                changed_seen = True
                if last is not None and rules.signature(last) == rules.signature(seen):
                    return shot, seen
                last = seen
            else:
                last = None
            if ports.clock.monotonic() >= end:
                elapsed = round(ports.clock.monotonic() - since, 2)
                ports.log("warning", f"Soul weapon: {move} settling failed: elapsed={elapsed}s "
                          f"polls={polls} changed_seen={changed_seen} "
                          f"selected={seen.get('selected')!r} tag={seen.get('tag')!r}")
                return shot, None

    def input_mark():
        return copy.deepcopy(ports.last_input()) if callable(getattr(ports, "last_input", None)) else None

    async def recover_engraving_run(shot, receipt=None, target=None):
        """Recover a recognised interrupted engraving under the caller's lease.

        Durable recipes take precedence. A legacy record without its full
        recipe can use only the caller's explicit matching weapon/variant.
        With no record, the caller may authorize that exact visible target;
        no target is inferred from the visible grid or another mode. Without
        that capability, legacy recovery can only safely close a full grid.
        """
        require_enabled()
        original_input, original_launch = input_mark(), status["relaunched"]
        if setup and await ports.analyse(engraving["screen"].title, shot):
            def recovery_name(shot):
                return engraving["screen"].weapon(shot, names, reader.CARD_FONT) \
                    if engraving["screen"].title(shot) else None
            name = await ports.analyse(recovery_name, shot)
            if name is None:
                # A restarted/opening engraving can render its title before
                # its name. Wait read-only within the transition deadline.
                shot, name = await wait_for(recovery_name, most=SCREEN_WAIT_MOST)
            matches = [entry for entry in by_id.values() if entry["name"] == name]
            if len(matches) != 1:
                if keep_screen("engraving_identity", shot):
                    ports.log("normal", "Soul weapon: unidentified engraving screen kept")
                raise Stop("gravure interrompue : arme non identifiée, récupération suspendue")
            entry = matches[0]
            state = setup.state()
            record = state if state.get("weapon_id") == entry["id"] else \
                (state.get("pending_by_weapon") or {}).get(str(entry["id"]), {})
            durable = record.get("recipe") or {}
            fallback_name, fallback_recipe = None, None
            if durable.get("weapon_id") != entry["id"] and target is not None:
                same_target = target.get("id") == entry["id"] and bool(target.get("variant"))
                if record and (not same_target or record.get("variant") != target.get("variant")):
                    raise Stop("gravure interrompue : ancienne cible différente de la configuration demandée")
                # No history is not a conflicting intent. The caller may
                # authorize its exact currently recognised target; another
                # weapon still gets only the existing safe full-grid closure.
                if same_target:
                    fallback_name = target["variant"]
                    fallback_recipe = engraving["variant"](entry["id"], fallback_name)
                    if fallback_recipe is None:
                        raise Stop("Gravure de {name} : variante {variant} inconnue",
                                   name=entry["name"], variant=fallback_name)
            shot, recovered = await setup(shot, entry, fallback_name, fallback_recipe, names, reader.CARD_FONT,
                                          table["shapes"], recovery_only=True)
            if not recovered["ok"]:
                raise Stop("gravure interrompue : récupération non vérifiée")
            if receipt is not None:
                receipt.update(state=copy.deepcopy(setup.state()), done=recovered,
                               input=original_input, launch=original_launch)
            return shot
        raise Stop("gravure interrompue : écran non reconnu, récupération suspendue")

    async def recover_engraving(shot, target=None):
        return await tracked(recover_engraving_run, shot, target=target)

    async def open_screen(recovery_receipt=None, recovery_target=None):
        """The Soul Weapon screen, open already (parked) or opened from the
        battle."""
        require_enabled()
        shot = await helpers.look()
        if await ports.analyse(reader.title, shot):
            return shot
        if setup and await ports.analyse(engraving["screen"].title, shot):
            return await recover_engraving_run(shot, recovery_receipt, recovery_target)
        shot = await helpers.to_battle()
        await tap(shot, "battle", "menu_equipment", EQUIPMENT_TAP)
        shot, tab = await wait_for(reader.tab, most=SCREEN_WAIT_MOST)
        if tab == "accessories":
            await tap(shot, "equipment_accessories", "weapon", WEAPON_TAB_TAP)
            shot, tab = await wait_for(lambda s: reader.tab(s) == "weapon" and "weapon", most=SCREEN_WAIT_MOST)
        if tab != "weapon":
            raise Stop("onglet Weapon de l’équipement pas actif (lu : {seen})", seen=tab or ports.t("rien"))
        await tap(shot, "equipment_weapon", "soul_weapon", SOUL_WEAPON_TAP)
        shot, opened = await wait_for(lambda s: reader.title(s) or reader.weapon_detail(s), most=SCREEN_WAIT_MOST)
        if opened and not reader.title(shot):
            # The tap opened an ordinary weapon's card (the list scrolled
            # under the icon): closed, nothing else touched there.
            await tap(shot, "weapon_detail", "close", CLOSE_TAP)
            await wait_for(lambda s: reader.tab(s) == "weapon", most=SCREEN_WAIT_MOST)
            raise Stop("la fiche d’une arme s’est ouverte au lieu de Soul Weapon (fermée)")
        if not opened:
            raise Stop("ouverture de l’écran Soul Weapon")
        return shot

    async def leave(shot):
        """From the Soul Weapon screen (shot): its red X; the Equipment
        panel's Weapon tab must show."""
        await tap(shot, "soul_weapon", "close", CLOSE_TAP)
        shot, closed = await wait_for(lambda s: not reader.title(s) and reader.tab(s) == "weapon", most=SCREEN_WAIT_MOST)
        if not closed:
            raise Stop("fermeture de l’écran Soul Weapon")
        return shot

    async def close_screen(shot):
        await leave(shot)
        await helpers.to_battle()

    async def move(shot, view, step, target):
        seen = rules.seen(view, target)
        if step[0] == "select":
            await tap(shot, "soul_weapon", "select", reader.select_point(view["rows"][step[1]]),
                              verified=True, seen=seen)
        elif step[0] == "scroll":
            rows = view["rows"]
            # Both endpoints must be upper points of fresh whole cells,
            # inside the existing scroll lane and outside every orange tag.
            # The normal swipe guard separately validates the start only.
            contains = getattr(ports, "move_contains", None)
            points = list(dict.fromkeys(
                point for point in (reader.select_point(row) for row in rows)
                if callable(contains) and contains("soul_weapon", "scroll", point)
                and not any(box[0] <= point[0] <= box[2] and box[1] <= point[1] <= box[3]
                            for box in seen["tags"])))
            if len(points) < 2:
                raise Stop("liste des armes illisible")
            first = min(points, key=lambda point: abs(point[1] - .62))
            last = min(points, key=lambda point: abs(point[1] - .86))
            if first == last:
                raise Stop("liste des armes illisible")
            start, end = (last, first) if step[1] == "down" else (first, last)
            await helpers.front()
            require_enabled()
            await ports.swipe(shot, "soul_weapon", "scroll", start, end, SWIPE_MS, verified=True, seen=seen)
            await ports.clock.sleep(SETTLE)
        else:
            await tap(shot, "soul_weapon", "equip", rules.tag_point(view), verified=True, seen=seen)

    setup = None
    if engraving:
        setup = engraving["setup"](ports, engraving["screen"], engraving["rules"], helpers, wait_for, reader.title,
                                   lambda: status["engraving"], source_weapon=reader.name,
                                   keep=lambda shot: keep_screen("engraving", shot))

    def verification_needed(target_id, variant):
        """A saved success is no proof of the current game after a restart.

        Recheck after input/relaunch and at most five minutes after the last
        complete observation. The caller only schedules this under farming;
        this getter never touches the game or marks the full mode successful.
        """
        entry = by_id.get(target_id)
        if not entry or not entry.get("grid"):
            return False
        cache = status["cache"]
        last_input = (ports.last_input() or {}).get("wall") if hasattr(ports, "last_input") else None
        if (not cache or cache.get("id") != target_id or cache.get("variant") != variant
                or not rules.fresh_cache(cache, ports.clock.wall(), last_input, status["relaunched"])
                or ports.clock.wall() - cache["at"] >= 5 * 60):
            return True
        state = setup.state() if setup and hasattr(setup, "state") else {}
        recipe = state.get("recipe") or {}
        return not (state.get("verified") and state.get("completion_verified") and state.get("locks_verified")
                    and not state.get("required") and state.get("weapon_id") == target_id
                    and state.get("variant") == variant and recipe.get("weapon_id") == target_id
                    and recipe.get("name") == variant
                    and engraving and recipe.get("variant") == engraving["variant"](target_id, variant))

    async def engrave(shot, entry, variant):
        """On the Soul Weapon screen with the target equipped: its engraving
        set up as the variant. (shot back on Soul Weapon, the alert's text
        (a status text) or None when ready or not asked, the setup's answer
        or None)."""
        if not (setup and variant and entry.get("grid")):
            return shot, None, None
        if status["engraving"] != "real":
            # No gesture: the caller logs it as an error and alerts.
            return shot, ports.t(engraving["rules"].NOT_SET_UP), None
        pieces = engraving["variant"](entry["id"], variant)
        if pieces is None:
            return shot, ports.t("Gravure de {name} : variante {variant} inconnue", name=entry["name"], variant=variant), None
        shot, done = await setup(shot, entry, variant, pieces, names, reader.CARD_FONT, table["shapes"])
        if not done["ok"]:
            return shot, engraving["rules"].alert(entry["name"], variant, done["problems"]), done
        return shot, None, done

    async def ensure_run(target_id, variant=None, park=False):
        """The weapon target_id equipped and its engraving set up as variant:
        "cached", "equipped" (it already was) or "done" (Equip tapped); else
        Stop with the step (an engraving not ready: its alert). park: the
        screen is left open (the farming mode parks there)."""
        since = ports.clock.monotonic()
        entry = by_id.get(target_id)
        if entry is None:
            raise Stop("arme {id} inconnue", id=target_id)
        target = entry["name"]
        if rules.shared(target, table):
            raise Stop("{weapon} : deux armes portent ce nom, le nom lu ne suffit pas à choisir", weapon=target)
        if engraving and variant:
            requested = engraving["variant"](target_id, variant)
            missing = ({piece["shape"] for piece in requested["pieces"]}
                       - set(engraving["rules"].ROTATION_PIVOTS)) if requested else set()
            if missing:
                # Refuse before Equip can replace a completed farming weapon.
                raise Stop("gravure : pivot non calibré pour {shape}", shape=", ".join(sorted(missing)))
            if requested:
                expected = set(map(tuple, entry["cells"]))
                cells = [tuple(cell) for piece in requested["pieces"] for cell in piece["cells"]]
                occupied = set(cells)
                if expected - occupied:
                    raise Stop("Gravure {variant} de {name} incomplète : {count} case(s) manquante(s), bonus de complétion indisponible",
                               variant=variant, name=target, count=len(expected - occupied))
                if occupied != expected or len(cells) != len(occupied):
                    raise Stop("Gravure {variant} de {name} invalide : couverture hors motif ou superposée, bonus de complétion indisponible",
                               variant=variant, name=target)
        cache = status["cache"]
        pending = bool(setup and setup.state().get("required"))
        last_input = (ports.last_input() or {}).get("wall") if hasattr(ports, "last_input") else None
        if cache and not pending and not verification_needed(target_id, variant) \
                and cache["id"] == target_id and cache.get("variant") == variant \
                and rules.fresh_cache(cache, ports.clock.wall(), last_input, status["relaunched"]):
            ports.log("normal", f"Soul weapon: {target} equipped (last read), skipped in 0.0 s")
            status["last"] = {"result": "cached", "weapon": target, "seconds": 0.0}
            return "cached"
        status["cache"] = None
        recovered = {}
        equipment_input, equipment_launch = input_mark(), status["relaunched"]
        def require_current_observation():
            # The lease checks before gestures. A user can also intervene
            # while an asynchronous readback/close completes, with no next
            # gesture left to detect it. Never publish that old frame as a
            # new proof, or treat the user's interruption as a setup failure.
            if equipment_input != input_mark():
                raise ports.Busy("l’utilisateur joue")
            if equipment_launch != status["relaunched"]:
                raise Stop("vérification Soul Weapon interrompue par une relance")
            if callable(getattr(helpers, "require_authority", None)):
                helpers.require_authority()
        shot = await open_screen(recovered, {"id": target_id, "variant": variant})
        memory = rules.fresh_memory(status["direction"])
        view = await ports.analyse(view_of, shot)
        def readable_entry(image):
            candidate = view_of(image)
            ready = (candidate.get('selected') and (candidate.get('rows')
                     or candidate['selected'] == target and
                     (candidate.get('tag') == 'Unequip' or candidate.get('badge') is True)))
            return candidate if candidate.get('open') and ready else None
        if (not view.get('selected') or not view.get('rows')) and not (
                view.get('selected') == target and (view.get('tag') == 'Unequip' or view.get('badge') is True)):
            # The title appears before the list/card finishes painting.
            # Observe bounded fresh frames before declaring it unreadable.
            shot, settled_entry = await wait_for(readable_entry, most=rules.LIST_WAIT_MOST)
            require_current_observation()
            if settled_entry:
                view = settled_entry
        def equipment_proof_current(seen):
            # Five-minute engraving refreshes do not invalidate equipment
            # proof. When its selected cell is outside the list viewport,
            # retain that proof instead of selecting another weapon merely
            # to scroll back to the same card. Selection alone is insufficient.
            return bool(cache and not pending and cache.get("id") == target_id
                        and cache.get("variant") == variant
                        and equipment_input == input_mark() and equipment_launch == status["relaunched"]
                        and rules.fresh_cache(cache, ports.clock.wall(),
                                              (input_mark() or {}).get("wall"), status["relaunched"])
                        and seen.get("open") and seen.get("selected") == target
                        and (seen.get("owned") or 0) >= 1 and seen.get("tag") is None
                        and rules.selected_row(seen) is None and not seen.get("tags"))
        result, moves = "equipped", 0
        while True:
            require_enabled()
            require_current_observation()
            if moves == 0 and equipment_proof_current(view):
                break
            memory = rules.unread(rules.observe(memory, view, order), view)
            step = rules.plan(view, target, memory, order, reader.TAG_LEARNED)
            if step[0] == "done":
                break
            if step[0] == "fail":
                keep_failure(shot, view)
                raise Stop(step[1])
            if moves >= rules.MOST_MOVES:
                raise Stop("{weapon} pas atteinte en {moves} gestes", weapon=target, moves=rules.MOST_MOVES)
            moves += 1
            if step[0] == "equip" and entry.get("grid"):
                if not setup or not callable(getattr(setup, "prepare_equip", None)):
                    raise Stop("capacité de configuration Soul Weapon indisponible")
                # Equip removes every engraving piece. Make its exact recipe
                # durable before Android can receive the destructive transition.
                # The next game gesture must open engraving under this lease.
                setup.prepare_equip(entry, variant, engraving["variant"](target_id, variant))
            await move(shot, view, step, target)
            if step[0] == "scroll":
                memory = rules.scrolled(memory)
            shot, after = await settled(view, step[0], require_current_observation)
            if after is None:
                raise Stop({"select": "choix dans la liste sans effet", "scroll": "défilement de la liste sans effet",
                            "equip": "Equip sans effet"}[step[0]])
            if step[0] == "equip":
                if after["selected"] != target or after["tag"] != "Unequip":
                    raise Stop("vérification après Equip (lu : {name}, {tag})",
                               name=after["selected"] or ports.t("nom illisible"),
                               tag=after["tag"] or ports.t("étiquette illisible"))
                result = "done"
            view = after
        if memory["direction"] in (1, -1) and memory["direction"] != status["direction"]:
            status["direction"] = memory["direction"]
            ports.store.save()
        began = ports.clock.monotonic()
        state = recovered.get("state", {})
        recipe = state.get("recipe") or {}
        def recovery_current():
            return recovered.get("input") == input_mark() and recovered.get("launch") == status["relaunched"]
        reuse = bool(recovered and moves == 0 and state.get("verified") and not state.get("required")
                     and state.get("completion_verified") and state.get("weapon_id") == target_id
                     and state.get("variant") == variant and recipe.get("name") == variant
                     and recipe.get("weapon_id") == target_id
                     and recipe.get("variant") == engraving["variant"](target_id, variant)
                     and recovery_current())
        if reuse:
            mismatch, done = None, recovered["done"]
            ports.log("normal", "Soul weapon: same-call completed engraving recovery reused")
        else:
            shot, mismatch, done = await engrave(shot, entry, variant)
        engraved = done["seconds"] if reuse else round(ports.clock.monotonic() - began, 1)
        if done:
            ports.log("normal", f"Soul weapon: engraving step took {engraved} s ({done['gestures']} gestures)")
        if mismatch:
            status["last"] = {"result": "failed", "weapon": target,
                              "seconds": round(ports.clock.monotonic() - since, 1), "engraving_t": mismatch}
            raise Stop(mismatch)
        # Engraving verifies its selected weapon, not whether that weapon
        # remained equipped. Prove the complete result again before leaving
        # or publishing success. Only an unchanged, previously verified
        # equipment proof can cover an offscreen tag; selection/badge cannot.
        require_enabled()
        def final_view(shot):
            return view_of(shot) if reader.title(shot) else {}
        end = ports.clock.monotonic() + SCREEN_WAIT_MOST
        while True:
            require_enabled()
            shot = await helpers.look()
            final = await ports.analyse(final_view, shot)
            require_enabled()
            require_current_observation()
            if reuse and not recovery_current():
                raise Stop("gravure récupérée : saisie utilisateur ou relance pendant la vérification finale")
            selected = final.get("selected")
            # A readable different name or tag is evidence of failure. Only
            # incomplete transition readings may wait, without any action.
            if selected and (selected != target or final.get("tag")
                             or moves == 0 and equipment_proof_current(final)):
                break
            if ports.clock.monotonic() >= end:
                break
            await ports.clock.sleep(rules.POLL)
        if (not final.get("open") or final.get("selected") != target
                or final.get("tag") != "Unequip" and not (moves == 0 and equipment_proof_current(final))):
            raise Stop("vérification finale de l’équipement (lu : {name}, {tag})",
                       name=final.get("selected") or ports.t("nom illisible"),
                       tag=final.get("tag") or ports.t("étiquette illisible"))
        if not park:
            await close_screen(shot)
        require_current_observation()
        seconds = round(ports.clock.monotonic() - since, 1)
        over = seconds > BUDGET
        ports.log("warning" if over else "normal",
                  f"Soul weapon: {target} {result} in {seconds} s, {moves} moves"
                  + (f", engraving {'not ready' if mismatch else 'ready'} in {done['seconds']} s" if done else "")
                  + (f" (over the {BUDGET} s budget)" if over else ""))
        status["last"] = {"result": result, "weapon": target, "seconds": seconds, "engraving_t": mismatch}
        status["cache"] = {"id": target_id, "variant": variant, "at": ports.clock.wall()}
        game = getattr(ports, "game", None)
        if game is not None:
            game["note"]({"soul_weapon_equipped": target, "soul_weapon_variant": variant}, "setup")
        if done and (done["locked"] or done["placed"] or done["removed"]):
            await ports.notify(f"Soul Weapon {target} ({variant}) ready: {len(done['removed'])} removed, "
                               f"{len(done['placed'])} placed, {len(done['locked'])} locked, in {seconds} s "
                               f"(engraving {engraved} s, {done['gestures']} gestures)"
                               + (f" (over the {BUDGET} s budget)" if over else ""))
        return result

    async def ensure(target_id, variant=None, park=False):
        return await tracked(ensure_run, target_id, variant, park)

    async def park_run():
        """The Soul Weapon screen open, the farming mode's idle place:
        "parked" (it was) or "opened"."""
        since = ports.clock.monotonic()
        shot = await helpers.look()
        if await ports.analyse(reader.title, shot):
            return "parked"
        await open_screen()
        ports.log("normal", f"Soul weapon: parked on the Soul Weapon screen in "
                  f"{round(ports.clock.monotonic() - since, 1)} s")
        return "opened"

    async def park():
        return await tracked(park_run)

    def relaunched():
        """The game was relaunched: the next ensure reads again."""
        status["relaunched"] = ports.clock.wall()
        status["cache"] = None

    def forget():
        status["cache"] = None

    def set_switch(value):
        """"real" (the default: the user's choice, no plan mode) or "off"
        (the emergency stop: nothing is read or tapped for the soul weapon)."""
        if value != status["switch"]:
            ports.log("normal", f"Soul weapon: switched to {value}")
            status["switch"] = value
            status["cache"] = None
            if value == "off":
                cancel_active()
            ports.store.save()

    def set_engraving(value):
        """"off" (the default: no engraving gesture) or "real" (only once
        the first run is supervised with the user)."""
        if value != status["engraving"]:
            ports.log("normal", f"Soul weapon: engraving switched to {value}")
            status["engraving"] = value
            if value == "off":
                cancel_active()
            status["cache"] = None
            ports.store.save()

    return {"ensure": ensure, "park": park, "leave": leave, "recover_engraving": recover_engraving,
            "verification_needed": verification_needed,
            "relaunched": relaunched, "forget": forget, "set_switch": set_switch,
            "switch": lambda: status["switch"], "set_engraving": set_engraving,
            "state": lambda: {"switch": status["switch"], "engraving": status["engraving"],
                              "direction": status["direction"], "last": status["last"],
                              "cached": (status["cache"] or {}).get("id"),
                              "verified_at": (status["cache"] or {}).get("at"),
                              "recovery": setup.state() if setup and hasattr(setup, "state") else None}}
