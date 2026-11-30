"""Receipts and evidence for an accepted farming loadout.

The mode orchestrator supplies its current mode, mine override and whether a
transaction is active. This component owns the setup gates and attempt/result
identity; it performs no navigation, scheduling, logging or persistence.
Inject ``mode_setup`` into ``mode(..., setup_factory)`` at composition time.
"""

import copy
from typing import NamedTuple


class SetupAttempt(NamedTuple):
    generation: int
    mode: str
    stage: int
    revision: object
    target: dict
    input_mark: object
    launch_epoch: int


class SetupEvidence:
    """Track one attempt and expose only current, revision-bound evidence."""

    RESULT_SECONDS = 120
    CHECK_SECONDS = 300

    def __init__(self, ports, loadouts, farming):
        self.ports = ports
        self.loadouts = loadouts
        self.farming = farming
        self._result = None
        self._generation = 0
        self._launch_epoch = 0
        self._progress_floor = None
        if callable(getattr(ports, "on_relaunch", None)):
            ports.on_relaunch(self.invalidate_launch)

    def _input_mark(self):
        latest = self.ports.last_input() if callable(getattr(self.ports, "last_input", None)) else None
        return (latest.get("wall"), latest.get("monotonic")) if isinstance(latest, dict) else None

    def engraving_off(self, mode):
        """A configured engraving is requested while its execution switch is off."""
        switch = self.farming.get("engraving_switch")
        if mode not in ("mpw18", "mpw4", "soul") or switch is None or switch() != "off":
            return False
        weapon = self.loadouts["loadout"](mode).get("soul_weapon") or {}
        variant = self.loadouts.get("variant")
        return bool(weapon.get("variant") and variant and variant(weapon.get("id"), weapon["variant"]))

    def blocker(self, mode, mine_enabled=False):
        """Current execution gate; no first-run history is inferred from an off switch."""
        if mode not in ("mpw18", "mpw4", "soul") or mine_enabled:
            return None
        chosen = self.loadouts["loadout"](mode).get("soul_weapon")
        if not chosen:
            return None
        switch = self.farming.get("soul_weapon_switch")
        if switch and switch() == "off":
            return self.ports.t("Soul Weapon désactivée : configuration demandée non appliquée")
        capability = self.loadouts.get("applicability")
        support = capability(chosen) if capability else None
        if support and not support["supported"]:
            return support.get("reason_t")
        if (not support or support.get("engraving_required", True)) and self.engraving_off(mode):
            return self.ports.t("Gravure automatique désactivée · premier passage soumis à supervision")
        return None

    def request(self, mode, *, configured, mine_enabled=False, busy=False):
        """An actionable accepted-target receipt, never equipment evidence."""
        revision = self.loadouts.get("revision")
        if (not self.ports.enabled() or not configured or mode not in ("mpw18", "mpw4", "soul")
                or mine_enabled or not self.loadouts["stage"](mode)
                or not revision or self.blocker(mode, mine_enabled) or busy):
            return None
        return {"mode": mode, "if_revision": revision(mode)}

    def invalidate_launch(self, *_args):
        self._launch_epoch += 1
        progress = self.farming.get("setup_progress", lambda: None)() or {}
        self._progress_floor = progress.get("id")

    def clear_result(self):
        """A new accepted execution cannot inherit the previous attempt's result."""
        self._generation += 1
        self._result = None
        progress = self.farming.get("setup_progress", lambda: None)() or {}
        self._progress_floor = progress.get("id")

    @property
    def has_result(self):
        return self._result is not None

    def begin_attempt(self, mode, stage):
        """Snapshot the full target and acquisition identity before any await."""
        self.clear_result()
        revision = self.loadouts.get("revision")
        return SetupAttempt(self._generation, mode, stage, revision(mode) if revision else None,
                            copy.deepcopy(self.loadouts["loadout"](mode)), self._input_mark(), self._launch_epoch)

    def complete_attempt(self, attempt, *, mode, completed, state, message):
        """Record the actual outcome only while the original target remains current."""
        revision = self.loadouts.get("revision")
        if (not revision or attempt.generation != self._generation or mode != attempt.mode
                or attempt.revision != revision(attempt.mode) or attempt.target.get("stage") != attempt.stage
                or attempt.input_mark != self._input_mark() or attempt.launch_epoch != self._launch_epoch):
            return False
        self._result = {"mode": attempt.mode, "revision": attempt.revision,
                        "target": copy.deepcopy(attempt.target), "at": self.ports.clock.wall(),
                        "result": "done" if completed else state, "message_t": copy.deepcopy(message),
                        "input_mark": attempt.input_mark, "launch_epoch": attempt.launch_epoch}
        return True

    def current_result(self, mode, mine_enabled=False):
        """A detached public result; input, launch, revision or age can invalidate it."""
        result = self._result
        revision = self.loadouts.get("revision")
        if not result or not revision or result["mode"] != mode or mine_enabled:
            return None
        age = self.ports.clock.wall() - result["at"]
        if (not 0 <= age <= self.RESULT_SECONDS or result["revision"] != revision(mode)
                or result["input_mark"] != self._input_mark() or result["launch_epoch"] != self._launch_epoch):
            return None
        return copy.deepcopy({key: value for key, value in result.items() if key not in ("input_mark", "launch_epoch")})


    def checklist(self, mode, *, state="idle", tone="ok", reason=None, mine=None):
        """Read-only setup projection. Chosen settings are never readback proof."""
        now = self.ports.clock.wall()
        latest = self.ports.last_input() if callable(getattr(self.ports, "last_input", None)) else None
        input_at = (latest or {}).get("wall") or 0
        game = getattr(self.ports, "game", None) or {}
        facts = game.get("facts", lambda: {})() or {}
        view = game.get("view", lambda: None)() or {}
        items = []

        def item(key, label, expected=None, observed=None, checked=False, skipped=False, at=None):
            row = {"id": key, "label_t": self.ports.t(label), "expected": expected,
                   "observed": observed, "state": "skipped" if skipped else "done" if checked else "pending",
                   "checked_at": at, "reason_t": None}
            items.append(row)
            return row

        def fact(field):
            row = facts.get(field) or {}
            seen = row.get("seen")
            return row if row.get("verified") is True and isinstance(seen, (int, float)) and seen >= input_at and 0 <= now - seen <= self.CHECK_SECONDS else {}

        def field(key, label, expected):
            found = fact(key)
            value = found.get("value")
            return item(key, label, str(expected) if expected is not None else None,
                        str(value) if value is not None else None,
                        value == expected and value is not None, expected is None, (facts.get(key) or {}).get("seen"))

        def finish():
            required = [row for row in items if row["state"] != "skipped"]
            if tone == "error":
                failed = next((row for row in required if row["state"] == "blocked"), None)
                failed = failed or next((row for row in required if row["id"] == "final"), None)
                failed = failed or next((row for row in required if row["state"] != "done"), None)
                if failed:
                    failed.update(state="blocked", reason_t=reason)
            current = next((row for row in required if row["state"] == "blocked"), None)
            current = current or next((row for row in required if row["state"] == "running"), None)
            current = current or next((row for row in required if row["state"] != "done"), None)
            checked_at = max((row['checked_at'] for row in items if isinstance(row['checked_at'], (int, float))), default=None)
            return {"items": items, "done": sum(row["state"] == "done" for row in required),
                    "total": len(required), "current": current["id"] if current else None,
                    "at": checked_at, "generated_at": now}

        if mode in ("free", "agent", "minigame"):
            label = {"free": "Free play", "agent": "Agent mode", "minigame": "Mini-game"}[mode]
            item("observation", "Observation du jeu", label, label, True)
            return finish()
        if mode == "mine":
            mine = mine or {}
            valid = bool(mine.get("floor") and mine.get("area") in (1, 2, 3, 4, 5))
            item("configuration", "Configuration applicable", checked=valid)
            field("mine_floor", "Étage de la mine", mine.get("floor"))
            field("mine_area", "Zone de la mine", mine.get("area"))
            item("final", "Combat de la mine", "farming", mine.get("state"),
                 mine.get("enabled") and mine.get("state") == "farming" and all(row["state"] == "done" for row in items))
            return finish()
        if mode not in ("mpw18", "mpw4", "soul"):
            return finish()
        target = self.loadouts["loadout"](mode)
        revision = self.loadouts.get("revision", lambda name: None)(mode)
        progress = self.farming.get("setup_progress", lambda: None)() or {}
        current = (progress.get("mode") == mode and progress.get("target") == target
                   and progress.get("revision") == revision and progress.get("input_mark") == latest
                   and progress.get("id") is not None and progress.get("id") != self._progress_floor)
        if not current:
            progress = {}
        receipt = self.current_result(mode)
        complete = bool(receipt and receipt.get("result") == "done"
                        or progress.get("result") == "done" and progress.get("verified_setup") is True)
        proof_at = (receipt or {}).get('at', max((progress.get('checked_at') or {}).values(), default=progress.get('at', now)))
        complete = complete and 0 <= now - proof_at <= self.CHECK_SECONDS
        steps = progress.get("steps") or {}
        steps = {name: value if value != 'done' or 0 <= now - (progress.get('checked_at') or {}).get(name, progress.get('at', now)) <= self.CHECK_SECONDS else 'pending'
                 for name, value in steps.items()}
        chosen = target.get("soul_weapon") or {}
        soul_state = self.farming.get("soul_weapon_state", lambda: None)() or {}
        recovery = soul_state.get("recovery") or {}
        soul_due = bool(chosen and self.farming.get('soul_verification_needed', lambda *args: False)(mode, target))
        weapon = next((row.get("name") for row in (self.loadouts.get("table") or {}).get("weapons", [])
                       if row.get("id") == chosen.get("id")), None)
        weapon = weapon or ("#" + str(chosen["id"]) if chosen else None)
        blocker = self.blocker(mode)
        valid = bool(target.get("stage") and not blocker)
        config = item("configuration", "Configuration applicable", checked=valid)
        if blocker:
            config.update(state="blocked", reason_t=blocker)
        look = view.get("look") or {}
        visible = (view.get("at", 0) >= input_at and 0 <= now - view.get("at", 0) <= self.CHECK_SECONDS
                   and look.get("screen") not in (None, "unknown", "other", "loading", "title", "save", "sign_in"))
        game_checked = complete or any(steps.get(name) == "done" for name in ("stage", "preset", "soul_weapon", "park", "engraving_recovery"))
        item("game", "Jeu disponible", "Slayer Legend", look.get("screen") if visible else None,
             bool(visible or game_checked), at=view.get("at"))
        field("stage", "Stage", target.get("stage"))
        field("preset", "Préréglage de combat", target.get("preset"))
        field("soul_weapon_equipped", "Soul Weapon équipée", weapon)
        engraving = item("engraving", "Gravure et meilleures pièces", chosen.get("variant"), skipped=not chosen.get("variant"))
        locks = item("locks", "Pièces reverrouillées", "8/8", skipped=not chosen.get("variant"))
        parking = self.farming.get("soul_weapon_switch", lambda: "off")() == "real"
        destination = "soul_weapon" if parking else "battle"
        observed_screen = ("soul_weapon" if "soul_weapon" in look.get("overlays", ()) else look.get("screen")) if visible else None
        item("park", "Écran d’attente", "Soul Weapon" if parking else "Battle",
             "Soul Weapon" if observed_screen == "soul_weapon" else "Battle" if observed_screen == "battle" and look.get("plain") else None,
             observed_screen == destination and (parking or look.get("plain")), at=view.get("at"))
        mapping = {"stage": "stage", "preset": "preset", "soul_weapon_equipped": "soul_weapon", "park": "park"}
        for row in items:
            step = mapping.get(row["id"])
            if row['checked_at'] is None and progress:
                row['checked_at'] = (progress.get('checked_at') or {}).get(step, progress.get('at'))
            if row['id'] in ('engraving', 'locks') and recovery.get('weapon_id') == chosen.get('id') and recovery.get('variant') == chosen.get('variant'):
                row['checked_at'] = recovery.get('at') or row['checked_at']
            if row["state"] not in ("skipped", "blocked") and (complete or step and steps.get(step) == "done"):
                # A newer contradictory reading wins over a transaction receipt.
                checked = fact(row["id"])
                checked_at = (progress.get("checked_at") or {}).get(step, (receipt or {}).get("at", progress.get("at", now)))
                if row['id'] in ('engraving', 'locks'):
                    checked_at = recovery.get('at') or checked_at
                elif row['id'] == 'soul_weapon_equipped':
                    checked_at = soul_state.get('verified_at') or checked_at
                row['checked_at'] = row['checked_at'] or checked_at
                if not 0 <= now - checked_at <= self.CHECK_SECONDS or soul_due and row['id'] in ('soul_weapon_equipped', 'engraving', 'locks'):
                    continue
                contrary = (checked and checked.get("seen", 0) >= checked_at
                            and checked.get("value") is not None and str(checked["value"]) != row["expected"])
                if view.get("at", 0) >= checked_at:
                    if row["id"] == "game" and not visible:
                        contrary = True
                        row.update(state="pending", observed=None)
                    if row["id"] == "park" and (observed_screen != destination or not parking and not look.get("plain")):
                        contrary = True
                        row.update(state="pending")
                if not contrary:
                    row.update(state="done", observed=row["observed"] if row["state"] == "done" else row["expected"], checked_at=checked_at)
            if step and steps.get(step) in ("running", "blocked") and row["state"] != "done":
                row["state"] = steps[step]
        recovery_current = (current and recovery.get("at", 0) >= progress.get("at", now)
                            and 0 <= now - recovery.get("at", 0) <= self.CHECK_SECONDS
                            and recovery.get("weapon_id") == chosen.get("id") and recovery.get("variant") == chosen.get("variant"))
        if recovery_current and recovery.get("locks_verified"):
            locks.update(state="done", observed="8/8", checked_at=recovery.get("at"))
        if recovery_current and recovery.get("verified") and recovery.get("completion_verified") and not recovery.get("required"):
            engraving.update(state="done", observed=chosen.get("variant"), checked_at=recovery.get("at"))
        if progress.get("active") in ("soul_weapon", "engraving_recovery") and steps.get(progress["active"]) == "running":
            row = engraving if recovery_current and recovery.get("phase") in ("applying", "recovering") else next(row for row in items if row["id"] == "soul_weapon_equipped")
            if row["state"] == "pending":
                row["state"] = "running"
        active_step = progress.get('active')
        if steps.get(active_step) == 'blocked':
            failed_id = {'preset_preflight': 'preset', 'soul_weapon': 'soul_weapon_equipped',
                         'engraving_recovery': 'engraving' if chosen.get('variant') else 'soul_weapon_equipped'}.get(active_step, active_step)
            if active_step == 'soul_weapon' and recovery_current and recovery.get('phase') == 'failed':
                failed_id = 'locks' if recovery.get('completion_verified') and not recovery.get('locks_verified') else 'engraving'
            failed = next((row for row in items if row['id'] == failed_id), None)
            if failed and failed['state'] != 'skipped':
                failed.update(state='blocked', reason_t=reason)
        item("final", "Vérification finale", checked=complete and all(row["state"] in ("done", "skipped") for row in items))
        return finish()


def mode_setup(ports, loadouts, farming):
    """Composition factory for the mode's setup receipt/evidence component."""
    return SetupEvidence(ports, loadouts, farming)
