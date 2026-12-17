"""Brings the game to farming a stage with its Battle settings preset:
the moves the mode feature makes when a farming mode starts, and the
watchdog's repairs. The AUTO button is never tapped (the user's order,
2026-10-22; forbidden in navigation.json): AUTO is only read, for the
watchdog's alerts.

GET  /farming   {switches: {stage_change, preset}, soul_weapon, last}
                (last: {result, text_t, timings, mode}, text_t a status text)
POST /farming   {stage_change, preset}: each "real" or "plan" (a
                field absent keeps its value); soul_weapon: "real" or
                "off"; engraving: "off" or "real" (only with the user
                present: features/soul_weapon.py); needs the page token

Each repair has its switch, kept in state.json ("farming"), "plan" by
default: then the plan is written to the log and nothing is tapped. Each
is turned to "real" after a first run watched with the user.
read_controls (the watchdog's: the preset and, as information, AUTO) only
while the preset switch is.

Each step looks first (a fresh screenshot), makes one guarded move
(ports, nav.py) and looks again for what it expects (settle: fresh
captures every POLL seconds until it shows, at most SETTLE seconds,
MOVE_SETTLE for a stage to load; no fixed long sleep: a mode switch has
60 s); anything else stops the whole sequence with the step that failed
(a status text, features/texts.py), for one alert by the caller. Nothing is tried twice. farm()'s
answer gives each step's seconds (timings: stage, preset, soul_weapon).

- Stage: closes the bottom panel open, only when its tab reads lit (else
  « écran inattendu »), opens the stage map (Select Region), goes to the
  target's region with the banner's arrows (the banner must read one region
  each time, else it stops) and to its row by scrolling
  (stage_change_rules.plan, at most MOST_MOVES), taps Move on the row whose
  name reads as the target, then reads the target's name on the battle
  screen.
- Preset: unfolds the right edge's controls and taps the badge (see
  unfold), checks Battle settings by its title, taps the preset unless it
  is the one framed, checks the frame, closes, then reads the badge.

Every sequence holds the shared lease (holder "stage_change", reason
"farm <mode>"): ports.Busy when another holder has it or the user played
in the last 5 s (the caller waits for its next look), and a user input
during it stops it at the next tap.

- Park (last of all, inside the 60 s): the farming mode's idle place,
  the Soul Weapon screen, the battle going on above it
  (features/soul_weapon.py's park: the soul weapon step's own moves, the
  screen left open after it). For mpw18, mpw4 and Soul Farming, while the soul
  weapon's switch is real. to_battle leaves it by its red X first;
  unpark(mode) does only that, when free play or the mine starts.
- Soul Weapon (a slow one never delays farming): the
  mode's loadout's soul weapon equipped (features/soul_weapon.py). Its
  switch, soul_weapon, is "real" by default (the user's choice: no plan
  mode), "off" an emergency stop; kept in state.json ("soul_weapon").
  Its failure is the sequence's, « Soul Weapon : <step> » (logged as an error) (stage and
  preset are normally done by then). Missing current engraving proof runs
  this step before stage/preset gates, including after a gateway restart
  and at five-minute intervals; a saved success alone is insufficient.
  A preset policy refusal returns to Soul Weapon parking and remains a
  failed mode. After a watchdog relaunch (relaunched(mode)) its proof is
  invalidated; the next mode-checked watchdog transaction verifies the
  complete setup. No detached navigation survives a mode change.

api: farm(stage, preset, mode) runs the three and parks; change_stage, set_preset,
back_to_battle(mode) closes calibrated Latent Power or Character Enhance/Growth/Promotion and parks,
under one lease and a fixed overall deadline; it changes no loadout settings.
ensure_soul_weapon(mode, loadout=None) alone (the last for a
loadout change of the active mode); each answers {result: "done", "plan"
or "failed", text_t: why or the plan, a status text, or None}. read_controls() for the watchdog: {preset, auto} read
on one unfold, or None. relaunched(mode) for the watchdog's relaunch.
"""

import asyncio
import copy
from contextvars import ContextVar
from types import SimpleNamespace

CHARACTER_PANELS = {"character_enhance": "Character Enhance",
                    "character_growth": "Character Growth",
                    "character_promotion": "Character Promotion"}

# After a move: a fresh capture every POLL seconds until the screen
# expected shows, at most SETTLE seconds (MOVE_SETTLE for a stage to load).
POLL = 0.25
SETTLE = 4.0
MOVE_SETTLE = 8.0
# After an arrow, how long the banner may take to read a region (no gesture).
ARROW_REREAD = 3.0
# The controls fold away about 2 s after the arrow unfolds them. Measured
# on the phone: two separate guarded taps (the guard, then each its
# ssh/adb round trip) missed the badge twice, so the arrow and the next
# tap go in one adb call (ports.taps), UNFOLD_GAP apart, both guarded
# first. Then UNFOLD_WAIT for the unfold, LOOK_GAP between the two looks at
# the gear; they fold away by themselves within FOLD_SETTLE.
UNFOLD_GAP = 0.4
UNFOLD_WAIT = 0.5
LOOK_GAP = 0.4
FOLD_SETTLE = 4.0
# Unreadable controls are looked at again this long, no gesture.
CONTROLS_REREAD = 2.0
# Pairs of looks at the badge after choosing a preset (each unfolds it).
BADGE_CHECKS = 3
SETTINGS_CLOSE = (0.09, 0.965)
BATTLE_RETURN = (0.5, 0.18)
QUEST_CLOSE = (0.895, 0.183)
# The game's « Exit game » dialog's grey X (navigation.json quit_dialog/close).
QUIT_DIALOG_CLOSE = (0.9, 0.498)
# The Closed Mine's floor list: its red back arrow (navigation.json
# mine_list/back). 2026-12-17 15:20: the user left the list open after
# playing; Gear Farming read an unknown screen and stayed blocked.
MINE_LIST_BACK = (0.11, 0.96)
# The game's daily « Attendance check »'s red X (navigation.json
# attendance/close); Claim is the user's.
ATTENDANCE_CLOSE = (0.5, 0.808)
# An ordinary weapon card's red X (navigation.json weapon_detail/close).
WEAPON_CARD_CLOSE = (0.5, 0.955)
LEASE_SECONDS = 240
MENU_RECOVERY_SECONDS = 45
HOLDER = "stage_change"
SWITCHES = ("stage_change", "preset")
# The modes that park on the Soul Weapon screen.
FARMED = ("mpw18", "mpw4", "soul")
# The modes whose setup puts gold on the Miho <> Lictor bond.
BOND_MODES = ("mpw4",)
# A failed bond check is tried again this much later (seconds).
BOND_RETRY = 3600


def t(template, **params):
    """A status text (features/texts.py)."""
    return {"template": template, "params": params}


class Said(Exception):
    """t: a status text, given whole or as a template and its params."""

    def __init__(self, text, /, **params):
        self.t = text if isinstance(text, dict) else t(text, **params)
        super().__init__(self.t["template"])


class Stop(Said):
    """The sequence stops: t, the step that failed."""


class Blocked(Stop):
    """A policy refusal that waiting and repeating cannot resolve."""

    def __init__(self, text, /, *, failure_code, **params):
        super().__init__(text, **params)
        self.failure_code = failure_code


class Plan(Said):
    """A plan-only step: t, what it would do."""


def joined(texts):
    """Status texts one after the other, « a ; b »; None for none."""
    if not texts:
        return None
    if len(texts) == 1:
        return texts[0]
    return t("{first} ; {then}", first=texts[0], then=joined(texts[1:]))


def kept_switches(saved):
    saved = saved if isinstance(saved, dict) else {}
    return {name: "real" if saved.get(name) == "real" else "plan" for name in SWITCHES}


def stage_change(ports, screens, select, controls, rules, table, soul=None, write_png=None, bond=None, mine=None):
    """select: stage_select.py; controls: battle_controls.py; table:
    stages.json; soul: {feature (features/soul_weapon.py's soul_weapon),
    reader, rules, table, loadout, engraving} for the soul weapon step
    (None: no such step)."""
    names = select.regions(table)
    switches = kept_switches((ports.store.saved.get("farming") or {}).get("switches"))
    status = {"last": None, "progress": None, "progress_id": 0, "execution": None}
    setup_progress = ContextVar("farming_setup_progress", default=None)
    if hasattr(ports, "on_relaunch"):
        ports.on_relaunch(lambda *_: status.update(progress=None))
    agent_context = [lambda: False]
    transaction_guard = ContextVar("farming_transaction_guard", default=None)

    def require_authority():
        guard = transaction_guard.get()
        if guard:
            guard()

    async def guarded(operation, guard):
        """Scope a caller's ownership through bounded child tasks as well."""
        previous = transaction_guard.get()

        def current():
            if previous:
                previous()
            guard()

        token = transaction_guard.set(current)
        try:
            require_authority()
            answer = await operation()
            require_authority()
            return answer
        finally:
            transaction_guard.reset(token)
    ports.store.register("farming", lambda: {"switches": dict(switches)})

    def real(name):
        return switches[name] == "real"

    kept = {}

    def keep(name, shot):
        """The screen a battle-control reading failed on, as a private PNG
        (failures/<name>.png, each at most hourly). Never a gesture."""
        writer = write_png
        path = ports.data_path(f"failures/{name}.png") if callable(getattr(ports, "data_path", None)) else None
        now = ports.clock.monotonic()
        if not path or not callable(writer) or now - kept.get(name, -3600) < 3600:
            return
        kept[name] = now
        if writer(path, shot):
            ports.log("normal", f"Stage change: failure screen kept ({name})")

    async def look():
        shot = await ports.capture()
        if not shot:
            raise Stop("pas de capture d’écran")
        return shot

    async def settle(read, *args, accept=bool, timeout=SETTLE, stable=False):
        """(shot, value): fresh captures every POLL seconds until read(shot,
        *args) is accepted (stable: the same value on two in a row, a list
        that stopped scrolling), at most timeout seconds; the last one
        then, for the caller to judge."""
        deadline = ports.clock.monotonic() + timeout
        previous = None
        while True:
            shot = await look()
            value = await ports.analyse(read, shot, *args)
            if accept(value) and (not stable or value == previous):
                return shot, value
            if ports.clock.monotonic() >= deadline:
                return shot, value
            previous = value
            await ports.clock.sleep(POLL)

    async def front():
        require_authority()
        if not await ports.focused():
            raise Stop("le jeu n’est plus au premier plan")
        require_authority()

    async def tap(shot, screen, move, point, verified=False, seen=None):
        await front()
        if seen is None:
            await ports.tap(shot, screen, move, point, verified=verified)
        else:
            await ports.tap(shot, screen, move, point, verified=verified, seen=seen)

    def parked(shot):
        """The Soul Weapon screen shows (its title): the one parking check,
        for the watchdog too (api parked)."""
        return bool(souls) and bool(soul["reader"].title(shot))

    def character_panel(shot):
        matches = [name for name in CHARACTER_PANELS
                   if getattr(screens, name, lambda image: False)(shot)]
        return matches[0] if len(matches) == 1 else None

    def weapon_card(shot):
        """An ordinary weapon's card is open (soul_weapon.weapon_detail);
        False when no soul reader is wired or it cannot read this shot."""
        reader = getattr(soul["reader"], "weapon_detail", None) if souls else None
        try:
            return bool(reader and reader(shot))
        except (TypeError, KeyError, IndexError):
            return False

    def mine_list(shot):
        """The Closed Mine's floor list with no pop-up over it (mine.py's
        readers), outside the mine mode's own route."""
        try:
            return bool(mine and mine.floor_list(shot) and not mine.area_popup(shot)
                        and not mine.feather_popup(shot))
        except (TypeError, KeyError, IndexError, AttributeError):
            return False

    def battle_or_panel(shot):
        """"plain", the open panel's tab, "saver", "parked" (the Soul
        Weapon screen), or None (another screen)."""
        if getattr(select, "view", lambda image, regions: {})(shot, names).get("popup"):
            return "stage_select"
        model = screens.look(shot)
        if model.get('screen') == 'battle' and 'equipment_accessories' in model.get('overlays', ()):
            return 'equipment_accessories'
        if model.get("screen") == "quit_dialog":
            # The game's « Exit game » (an Android Back, 2026-12-11 03:33).
            return "quit_dialog"
        if model.get("screen") == "attendance":
            # The game's daily « Attendance check » (2026-12-13 00:00).
            return "attendance"
        if mine_list(shot):
            return "mine_list"
        if getattr(screens, "memory_tree", lambda image: False)(shot):
            return "memory_tree"
        if getattr(screens, "latent_power", lambda image: False)(shot):
            return "latent_power"
        if weapon_card(shot):
            # An ordinary weapon's card left open over Equipment (a Soul
            # Weapon icon tap that landed on the list, or a user's visit).
            return "weapon_card"
        if screens.quest_panel(shot):
            return "quest"
        if controls.settings_open(shot) and "battle_settings" in screens.look(shot)["overlays"]:
            return "settings"
        panel = character_panel(shot)
        if panel:
            return (.073, panel)
        if screens.plain_battle(shot):
            return "plain"
        if screens.classify(shot) == "saver":
            return "saver"
        if parked(shot):
            return "parked"
        if souls and soul.get("engraving") and soul["engraving"]["screen"].title(shot):
            return "engraving"
        return screens.open_tab(shot)

    async def close_character(shot, panel):
        """One guarded close-tab, only on the specifically recognised panel."""
        label = CHARACTER_PANELS.get(panel, "Character")
        seen = await ports.analyse(screens.look, shot)
        if (panel not in CHARACTER_PANELS
                or panel not in seen.get("overlays", ())
                or await ports.analyse(character_panel, shot) != panel):
            raise Stop("{panel} non reconnu : panneau laissé ouvert", panel=label)
        await tap(shot, panel, "close_tab", (.073, screens.TAB_TAP_Y), verified=True,
                  seen={"look": seen, "combat_visible": seen["screen"] == "battle",
                        "active_tab": panel})
        fresh, plain = await settle(screens.plain_battle, timeout=10.0)
        if not plain:
            raise Stop("fermeture de {panel} non confirmée", panel=label)
        return fresh

    async def close_opaque_panel(shot, panel):
        """One X under this lease; never assume what screen it exposes."""
        seen = await ports.analyse(screens.look, shot)
        if (seen.get("screen") != panel
                or not await ports.analyse(getattr(screens, panel, lambda image: False), shot)):
            raise Stop("{panel} non reconnu : panneau laissé ouvert", panel=panel)
        await tap(shot, panel, "close", getattr(screens, panel.upper() + "_CLOSE"),
                  verified=True, seen={"look": seen})
        fresh, exposed = await settle(battle_or_panel, timeout=10.0,
                                     accept=lambda value: value not in (None, panel))
        identified = await ports.analyse(screens.look, fresh)
        # A merely lit tab on an unknown screen cannot authorise cleanup.
        if (exposed in (None, panel) or identified.get("screen") != "battle"
                or not (identified.get("plain") or any(name in identified.get("overlays", ())
                        for name in ("character_promotion", "character_growth", "character_enhance", "equipment_weapon",
                                     "equipment_accessories", "soul_weapon")))):
            raise Stop("Écran après {panel} non reconnu : navigation arrêtée", panel=panel)
        return fresh, exposed

    async def to_battle(may_tap=True, recovery_target=None):
        """A fresh look at the battle screen with nothing over it, waiting
        up to SETTLE for it (a screen passing by, a toast sliding in): a
        bottom panel open is closed with its own tab, only when that tab
        reads lit (no guess); Power Saving Mode is left by its hold (once:
        the game shows battle again behind it); the Soul Weapon screen (the
        parking) by its red X first. The game's « Better Soul Weapon »
        toast is no obstacle (screens.better_weapon_toast)."""
        shot, seen = await settle(battle_or_panel)
        if seen == "stage_select":
            if not may_tap:
                raise Plan("fermer Select Region")
            await tap(shot, "stage_select", "close", (.5, .951), verified=True)
            shot, plain = await settle(screens.plain_battle, timeout=10.0)
            if not plain:
                raise Stop("fermeture de Select Region non confirmée")
            seen = "plain"
        if seen in ("latent_power", "memory_tree"):
            if not may_tap:
                raise Plan("fermer {panel}", panel=seen)
            shot, seen = await close_opaque_panel(shot, seen)
        if seen == "quit_dialog":
            if not may_tap:
                raise Plan("fermer « Exit game »")
            # Its grey X only, never « Save Data and Exit » (forbidden).
            await tap(shot, "quit_dialog", "close", QUIT_DIALOG_CLOSE, verified=True,
                      seen={"look": await ports.analyse(screens.look, shot)})
            shot, seen = await settle(battle_or_panel, timeout=10.0,
                                      accept=lambda value: value not in (None, "quit_dialog"))
            if seen in (None, "quit_dialog"):
                raise Stop("fermeture de « Exit game » non confirmée")
        if seen == "mine_list":
            if not may_tap:
                raise Plan("quitter la liste de la Mine fermée")
            # Its red back arrow only, never a floor row; then the exposed
            # screen must be recognised before any further move.
            await tap(shot, "mine_list", "back", MINE_LIST_BACK, verified=True,
                      seen={"look": await ports.analyse(screens.look, shot)})
            shot, seen = await settle(battle_or_panel, timeout=10.0,
                                      accept=lambda value: value not in (None, "mine_list"))
            if seen in (None, "mine_list"):
                raise Stop("sortie de la liste de la Mine fermée non confirmée")
        if seen == "attendance":
            if not may_tap:
                raise Plan("fermer « Attendance check »")
            # Its red X only, never Claim (the user's reward).
            await tap(shot, "attendance", "close", ATTENDANCE_CLOSE, verified=True,
                      seen={"look": await ports.analyse(screens.look, shot)})
            shot, seen = await settle(battle_or_panel, timeout=10.0,
                                      accept=lambda value: value not in (None, "attendance"))
            if seen in (None, "attendance"):
                raise Stop("fermeture de « Attendance check » non confirmée")
        if seen == "weapon_card":
            if not may_tap:
                raise Plan("fermer la fiche de l’arme")
            # Its red X only, never its Enhance or Equip; the card must
            # then be gone (the Equipment panel shows again).
            await tap(shot, "weapon_detail", "close", WEAPON_CARD_CLOSE, verified=True)
            shot, seen = await settle(battle_or_panel, timeout=10.0,
                                      accept=lambda value: value not in (None, "weapon_card"))
            if seen in (None, "weapon_card"):
                raise Stop("fermeture de la fiche de l’arme non confirmée")
        if seen == 'equipment_accessories':
            if not may_tap:
                raise Plan("revenir à Weapon avant de fermer Equipment")
            await tap(shot, 'equipment_accessories', 'weapon', (.12, .414), verified=True)
            shot, seen = await settle(battle_or_panel, timeout=10.0,
                                      accept=lambda value: value not in (None, 'equipment_accessories'))
        if seen == "settings":
            if not may_tap:
                raise Plan("fermer Battle settings")
            await tap(shot, "battle_settings", "close", SETTINGS_CLOSE, verified=True)
            shot, seen = await settle(battle_or_panel, accept=lambda value: value not in (None, "settings"))
        if seen == "quest":
            if not may_tap:
                raise Plan("fermer Quest")
            # Quest can cover Battle or Shop. Close only its calibrated X,
            # then identify the exposed screen before any further move.
            await tap(shot, "quest_panel", "close_overlay", QUEST_CLOSE, verified=True)
            shot, seen = await settle(battle_or_panel, accept=lambda v: v not in (None, "quest"))
        if seen == "engraving":
            if not may_tap:
                raise Plan("quitter l’écran Soul Weapon")
            # A timed-out opening may finish after the previous attempt.
            # Recover the identified engraving, including all eight locks,
            # before any stage/preset navigation in this existing lease.
            await souls["recover_engraving"](shot, target=recovery_target)
            shot, seen = await settle(battle_or_panel)
        if seen == "parked":
            if not may_tap:
                raise Plan("quitter l’écran Soul Weapon")
            await souls["leave"](shot)
            shot, seen = await settle(battle_or_panel)
        if seen == "saver":
            if not may_tap:
                raise Plan("quitter le mode économie d’énergie")
            await front()
            await ports.hold(shot, "saver", "leave", screens.SAVER_TAP, screens.SAVER_HOLD_MS)
            shot, seen = await settle(battle_or_panel, accept=lambda v: v not in (None, "saver"))
        if seen == "plain":
            return shot
        tab = seen if isinstance(seen, tuple) else None
        if tab is None:
            raise Stop("écran inattendu (ni le combat, ni un panneau du menu du bas reconnu ; lu : {screen})",
                       screen=await ports.analyse(screens.classify, shot))
        if not may_tap:
            raise Plan("fermer le panneau ({panel})", panel=tab[1])
        if tab[1] in CHARACTER_PANELS:
            return await close_character(shot, tab[1])
        reduced = await ports.analyse(screens.look, shot)
        # The Equipment tab toggles its panel; tapping visible combat can
        # leave this panel unchanged. Only use the tab the fresh reader lit.
        move, point = ("close_tab", (tab[0], screens.TAB_TAP_Y)) if tab[1] == "equipment_weapon" else ("close", BATTLE_RETURN)
        await tap(shot, tab[1], move, point, verified=True,
                  seen={"look": reduced, "combat_visible": reduced["screen"] == "battle",
                        "active_tab": tab[1]})
        shot, plain = await settle(screens.plain_battle, timeout=10.0 if move == "close_tab" else SETTLE)
        if not plain:
            raise Stop("fermeture du panneau du menu du bas")
        return shot

    async def change_stage(target, recovery_target=None):
        if not rules.supported(target, names):
            raise Stop("stage {stage} hors des régions connues", stage=target)
        shot = await look()
        if parked(shot) and await ports.analyse(select.battle_stage, shot, names, screens.PARKED_SHADE) == target:
            return  # parked on the target stage: nothing to leave
        # An interrupted attempt may have left Select Region open. Its
        # recognised title is the entry point; never close a guessed bottom
        # panel or tap the battle map through this overlay.
        view = await ports.analyse(select.view, shot, names)
        if not view["popup"]:
            shot = await to_battle(real("stage_change"), recovery_target=recovery_target)
            seen = await ports.analyse(select.battle_stage, shot, names)
            if seen == target:
                return
            if not real("stage_change"):
                raise Plan("stage {seen} → {stage} : Select Region, région {region}, Move sur la ligne lue comme {stage}",
                           seen=seen or t("illisible"), stage=target, region=names[rules.region_of(target)])
            await tap(shot, "battle", "stage_select", select.STAGE_MAP_TAP)
        elif not real("stage_change"):
            raise Plan("stage {seen} → {stage} : Select Region, région {region}, Move sur la ligne lue comme {stage}",
                       seen=t("illisible"), stage=target, region=names[rules.region_of(target)])
        shot, view = await settle(select.view, names,
                                  accept=lambda v: v["popup"] and v["region"] is not None and v["rows"],
                                  stable=True)
        if not view["popup"]:
            raise Stop("ouverture de Select Region")
        most = rules.budget(view, target)
        for _ in range(most):
            step = rules.plan(view, target)
            if step[0] == "fail":
                raise Stop("Select Region : {why}", why=step[1])
            if step[0] == "move":
                await tap(shot, "stage_select", "move", (select.MOVE_TAP_X, step[1]), verified=True)
                shot, seen = await settle(select.battle_stage, names, accept=lambda v: v is not None,
                                          timeout=MOVE_SETTLE)
                if seen != target:
                    ports.log("normal", f"Stage change: stage {target} not opened by the game "
                              f"(read after Move: {seen or 'nothing'})")
                    # 2026-12-03: 45 times on stage 1039 in one day, the
                    # screen never kept: kept now (failures/, hourly).
                    keep("stage_move_unread", shot)
                    raise Stop("stage {stage} non ouvert par le jeu (lu après Move : {seen})", stage=target,
                               seen=seen or t("rien"))
                noted({"stage": target})
                return
            if step[0] == "arrow":
                await tap(shot, "stage_select", step[1], select.ARROW_TAPS[step[1]])
            else:
                start, end = rules.SWIPE_DOWN if step[1] == "down" else rules.SWIPE_UP
                await front()
                await ports.swipe(shot, "stage_select", "scroll", start, end, rules.SWIPE_MS)
            moved_from = view
            shot, after = await settle(select.view, names, accept=lambda v: rules.progressed(moved_from, v),
                                       stable=True)
            if step[0] == "scroll" and view.get("rows") and after.get("rows"):
                before_row, after_row = view["rows"][0], after["rows"][0]
                displacement = after_row["stage"] - before_row["stage"]
                ports.log("normal", f"Stage list scroll {step[1]}: {before_row['stage']} → "
                          f"{after_row['stage']} ({abs(displacement)} stage rows; target 3)")
            if step[0] == "arrow" and rules.arrow_result(view, after, step[1]) == "unread":
                # The banner may still be sliding, or one glyph misread:
                # look again (no gesture) before calling it unreadable.
                shot, after = await settle(select.view, names, accept=lambda v: v.get("region") is not None,
                                           timeout=ARROW_REREAD, stable=True)
            if step[0] == "arrow" and rules.arrow_result(view, after, step[1]) != "moved":
                ports.log("normal", f"Select Region: after {step[1]} from region {view['region']}, read "
                          f"region {after.get('region')} (rows {[row['stage'] for row in after.get('rows', [])]})")
                raise Stop("Select Region : la bannière ne lit pas la région suivante")
            if not rules.progressed(view, after):
                # 2026-12-11 21:31: Golden Meadow stuck at 1088 on the way to
                # 1099, nothing kept: the list as it stood is kept now.
                keep("stage_scroll_stuck", shot)
                raise Stop("Select Region : flèche sans effet" if step[0] == "arrow"
                           else "Select Region : défilement sans effet")
            view = after
        raise Stop("Select Region : stage {stage} pas atteint en {moves} gestes", stage=target, moves=most)

    async def unfold(shot, then=None, verified=()):
        """From the battle screen (shot): taps then (move, point) on the
        unfolded controls. The fresh shot must read them folded: then the
        arrow and then go in one adb call. Read unfolded, the arrow would
        fold them and then land behind: then alone. Unknown: nothing."""
        state = await ports.analyse(controls.controls, shot)
        if state is None:
            # A fight flash over the tile reads neither way for a frame or
            # two (2026-11-29): look again before stopping, no gesture.
            shot, state = await settle(controls.controls, accept=lambda v: v is not None,
                                       timeout=CONTROLS_REREAD)
        if state is None:
            keep("battle_controls", shot)
            raise Stop("contrôles de droite illisibles (ni repliés ni dépliés)")
        await front()
        if state == "unfolded":
            if then:
                await ports.taps(shot, "battle", [then], UNFOLD_GAP, verified=set(verified))
            return
        moves = [("preset_arrow", controls.ARROW_TAP)] + ([then] if then else [])
        await ports.taps(shot, "battle", moves, UNFOLD_GAP, verified={"preset_arrow", *verified})

    async def folded_battle():
        """A battle look with the controls folded (they fold by themselves)."""
        shot = await to_battle()
        if await ports.analyse(controls.unfolded_now, shot):
            await settle(controls.unfolded_now, accept=lambda v: not v, timeout=FOLD_SETTLE)
            shot = await to_battle()
        return shot

    async def controls_look():
        """Two fresh looks at the unfolded controls, a moment apart."""
        await unfold(await folded_battle())
        await ports.clock.sleep(UNFOLD_WAIT)
        first = await look()
        await ports.clock.sleep(LOOK_GAP)
        return first, await look()

    async def badge_of(first, second):
        one = await ports.analyse(controls.badge, first)
        two = await ports.analyse(controls.badge, second)
        return one if one is not None and one == two else None

    async def badge_shows(first, second, name):
        """The badge shows preset name on a pair of looks: one reads it and
        the other reads it too or nothing (a fight flash hides the badge
        for a frame; 2026-12-08 06:02 and 11:19, III kept and read III, yet
        « checking preset III on the badge » stopped the switch). Another
        numeral on either look is never name."""
        reads = (await ports.analyse(controls.badge, first), await ports.analyse(controls.badge, second))
        return name in reads and all(seen in (None, name) for seen in reads)

    def preset_policy(name, seen):
        """Only a read mismatch requires permission to change a preset."""
        allowed = getattr(ports, "action_allowed", lambda screen, move: False)
        if seen is not None and seen != name and not allowed("battle_settings", "preset"):
            raise Blocked("Préréglage {wanted} demandé, {seen} lu : changement bloqué, actions en pause",
                          failure_code="preset_action_paused", wanted=name, seen=seen)

    async def preflight_preset(name):
        """Read an already accessible preset before stage navigation.
        An unread badge is unknown, never evidence that a change is needed.
        The regular preset step will read it after unfolding under the lease.
        """
        if not name or not real("preset"):
            return
        shot = await look()
        if await ports.analyse(controls.settings_open, shot):
            seen = await ports.analyse(controls.selected, shot)
        elif await ports.analyse(screens.plain_battle, shot) or parked(shot):
            seen = await ports.analyse(controls.badge, shot)
            if seen is not None and seen != name:
                # A single transient badge cannot freeze a policy blocker.
                await ports.clock.sleep(LOOK_GAP)
                seen = await badge_of(shot, await look())
        else:
            return
        preset_policy(name, seen)

    async def set_preset(name):
        if not real("preset"):
            raise Plan("préréglage de combat {preset} : badge, Battle settings, {preset}, fermer", preset=name)
        first, second = await controls_look()
        if await badge_shows(first, second, name):
            return
        seen = await badge_of(first, second)
        preset_policy(name, seen)
        await unfold(await folded_battle(), ("preset_badge", controls.BADGE_TAP))
        shot, opened = await settle(controls.settings_open)
        if not opened:
            keep("battle_settings_open", shot)
            raise Stop("ouverture de Battle settings")
        seen = await ports.analyse(controls.selected, shot)
        if seen != name:
            preset_policy(name, seen)
            if seen not in ("I", "II", "III", "IV", "V"):
                raise Stop("choix du preset {preset} dans Battle settings (lu : {seen})", preset=name, seen=t("rien"))
            await tap(shot, "battle_settings", "preset", controls.preset_tap(name), verified=True,
                      seen={"settings_open": bool(await ports.analyse(controls.settings_open, shot)),
                            "configured_preset": name, "selected_preset": seen})
            shot, chosen = await settle(controls.selected, accept=lambda v: v == name)
            if chosen != name:
                raise Stop("choix du preset {preset} dans Battle settings (lu : {seen})", preset=name,
                           seen=chosen or t("rien"))
        await tap(shot, "battle_settings", "close", SETTINGS_CLOSE)
        await settle(screens.plain_battle)
        for _ in range(BADGE_CHECKS):
            # The badge stays 2 s; a flash can hide it on one pair of looks.
            first, second = await controls_look()
            if await badge_shows(first, second, name):
                break
        else:
            keep("preset_badge", second)
            raise Stop("vérification du preset {preset} sur le badge", preset=name)
        noted({"preset": name})

    async def run(mode, steps, force=False, preflight=None, park_on_block=False):
        """Runs steps ((name, step) pairs) under the lease: {result, text,
        timings: {name: seconds}}; ports.Busy when the lease cannot be had
        (the caller tries again shortly). A plan step is written to the log
        and the next steps go on. force: the user's last 5 s are not
        waited for (they asked to resume now)."""
        plans = []
        timings = {}
        require_authority()
        async with ports.leased(HOLDER, f"farm {mode}", LEASE_SECONDS, **({"pause": False} if force else {})):
            operation = {"mode": mode, "result": "running", "active": None,
                         "steps": {name: "pending" for name, _ in steps}, "at": ports.clock.wall(),
                         "revision": soul["revision"](mode) if soul and soul.get("revision") and mode in FARMED else None}
            status["execution"] = operation
            input_reader = getattr(ports, "last_input", None)
            started_input = copy.deepcopy(input_reader()) if callable(input_reader) else None
            def require_current_input():
                require_authority()
                if callable(input_reader) and input_reader() != started_input:
                    raise ports.Busy("l’utilisateur joue")
            try:
                if preflight is not None:
                    preflight()
                for name, step in steps:
                    require_current_input()
                    if preflight is not None:
                        preflight()
                    began = ports.clock.monotonic()
                    operation.update(active=name, updated_at=ports.clock.wall())
                    operation['steps'][name] = 'running'
                    progress = setup_progress.get()
                    if progress is not None:
                        progress["active"] = name
                        progress["updated_at"] = ports.clock.wall()
                        progress["steps"][name] = "running"
                    try:
                        await step()
                        require_current_input()
                        operation['steps'][name] = 'done'
                        if progress is not None:
                            progress["steps"][name] = "done"
                            progress["checked_at"][name] = ports.clock.wall()
                            progress["updated_at"] = progress["checked_at"][name]
                    except Plan as e:
                        operation['steps'][name] = 'pending'
                        if progress is not None:
                            progress["steps"][name] = "pending"
                        plans.append(e.t)
                        ports.log("normal", f"Stage change, plan only: {ports.english(e.t)}")
                    except BaseException as e:
                        operation['steps'][name] = 'pending' if isinstance(e, (ports.Busy, asyncio.CancelledError)) else 'blocked'
                        if progress is not None:
                            progress["steps"][name] = "pending" if isinstance(e, (ports.Busy, asyncio.CancelledError)) else "blocked"
                            progress["updated_at"] = ports.clock.wall()
                        raise
                    finally:
                        timings[name] = round(ports.clock.monotonic() - began, 1)
                    require_current_input()
            except Plan as e:
                answer = {"result": "plan", "text_t": e.t}
            except Blocked as e:
                require_current_input()
                answer = {"result": "failed", "text_t": e.t, "retryable": False,
                          "failure_code": e.failure_code}
                if park_on_block and parks(mode):
                    try:
                        await park(mode)
                    except ports.Busy:
                        raise
                    except (Stop, RuntimeError) as parking_error:
                        ports.log("error", f"Stage change: parking after preset refusal failed: {parking_error}")
            except Stop as e:
                require_current_input()
                answer = {"result": "failed", "text_t": e.t}
            except ports.Busy:
                raise
            except RuntimeError as e:  # a move the navigation guard refused (ports.Refused)
                require_current_input()
                ports.log("error", f"Stage change: {e}")
                answer = {"result": "failed", "text_t": getattr(e, "t", None) or t("Erreur : {error}", error=f"{e!r}"[:200])}
            else:
                require_current_input()
                answer = {"result": "plan" if plans else "done", "text_t": joined(plans)}
            finally:
                outcome = locals().get('answer') or {}
                operation.update(result=outcome.get('result', 'interrupted'),
                                 reason_t=outcome.get('text_t'), updated_at=ports.clock.wall())
        require_current_input()
        answer["timings"] = timings
        status["last"] = {**answer, "mode": mode}
        return answer

    # The Miho <> Lictor gold bond, Gold Farming only (features/bond_setup.py).
    bonds = None
    bond_kept = dict((ports.store.saved.get("bond") or {}))
    ports.store.register("bond", lambda: dict(bond_kept))
    if bond is not None:
        bonds = bond["setup"](ports, screens, bond["reader"], look, settle, tap, to_battle, keep, Stop)

    def bond_due(mode):
        last = bond_kept.get("checked_at")
        return (bonds is not None and mode in BOND_MODES
                and (not isinstance(last, (int, float)) or ports.clock.wall() - last >= bond["every"]))

    async def ensure_bond():
        """Never a gate on farming: a failure is logged (its screen kept)
        and tried again at the next setup."""
        try:
            await bonds["ensure"]()
        except Blocked:
            raise
        except Stop as e:
            ports.log("warning", f"Bond of Friendship: {ports.english(e.t)}; farming goes on", notify=True)
            # Tried again in BOND_RETRY, not at every repair (one alert each).
            bond_kept["checked_at"] = ports.clock.wall() - bond["every"] + BOND_RETRY
            ports.store.save()
            return
        bond_kept["checked_at"] = ports.clock.wall()
        ports.store.save()

    souls = None
    if soul:
        souls = soul["feature"](ports, screens, soul["reader"], soul["rules"], soul["table"],
                                SimpleNamespace(look=look, tap=tap, front=front, to_battle=to_battle,
                                                require_authority=require_authority, Stop=Stop),
                                soul.get("engraving"))
        if hasattr(ports, "on_relaunch"):
            # A relaunch seen anywhere: the weapon read equipped is read again.
            ports.on_relaunch(lambda why: souls["relaunched"]())

    def noted(readings):
        """What a step checked, noted in the game's state (source setup)."""
        game = getattr(ports, "game", None)
        if game is not None:
            game["note"](readings, "setup")

    def parks(mode):
        return bool(souls) and mode in FARMED and souls["switch"]() == "real"

    def soul_verification_needed(mode, loadout=None):
        part = loadout if loadout is not None else (soul["loadout"](mode) if souls else None)
        chosen = (part or {}).get("soul_weapon")
        return bool(chosen and souls and souls.get("verification_needed", lambda *args: False)(
            chosen["id"], chosen.get("variant")))

    def preflight_soul(mode, loadout=None):
        """Reject an impossible or unauthorized requested loadout before
        changing its stage/preset. Static support is never runtime readiness."""
        part = loadout if loadout is not None else (soul["loadout"](mode) if souls else None)
        chosen = (part or {}).get("soul_weapon")
        if not chosen:
            return
        if souls is None:
            raise Stop("capacité de configuration Soul Weapon indisponible")
        if souls["switch"]() != "real":
            raise Plan("Soul Weapon désactivée : configuration demandée non appliquée")
        capability = soul.get("applicability")
        if capability is None:
            raise Stop("capacité de configuration Soul Weapon indisponible")
        applicability = capability(chosen)
        if not applicability["supported"]:
            raise Stop(applicability["reason_t"] or t("capacité de configuration Soul Weapon indisponible"))
        if applicability.get("engraving_required", True):
            if not soul.get("engraving"):
                raise Stop("capacité de configuration Soul Weapon indisponible")
            if souls["state"]()["engraving"] != "real":
                reason = t("gravure pas mise en place : premier passage supervisé en attente")
                ports.log("error", f"Soul weapon: {ports.english(reason)}")
                raise Stop("Soul Weapon : {why}", why=reason)

    async def equip_soul_weapon(mode, loadout=None):
        """The mode's loadout's soul weapon equipped (loadout: that one
        instead of the stored one; none chosen, or the switch off:
        nothing); its screen left open when the mode parks there."""
        part = loadout if loadout is not None else (soul["loadout"](mode) if souls else None)
        chosen = (part or {}).get("soul_weapon") if souls else None
        if not chosen or souls["switch"]() != "real":
            return
        try:
            await souls["ensure"](chosen["id"], chosen.get("variant"), parks(mode))
        except Stop as e:
            ports.log("error", f"Soul weapon: {ports.english(e.t)}")
            raise Stop("Soul Weapon : {why}", why=e.t) from None

    async def park(mode):
        """The farming mode's idle place: the Soul Weapon screen (only for
        mpw18 and mpw4, the soul weapon's switch real)."""
        if not parks(mode):
            return
        try:
            await souls["park"]()
        except Stop as e:
            raise Stop("Soul Weapon : {why}", why=e.t) from None

    def menu_recovery_key(shot):
        """Read-only route identity; never an action permission."""
        seen = screens.look(shot)
        if getattr(select, "view", lambda image, regions: {})(shot, names).get("popup"):
            return "stage_select"
        if weapon_card(shot):
            return "weapon_card"
        if seen.get("screen") == "quit_dialog":
            return "quit_dialog"
        if seen.get("screen") == "attendance":
            return "attendance"
        if mine_list(shot):
            return "mine_list"
        if seen.get("screen") in ("latent_power", "memory_tree"):
            panel = seen["screen"]
            return panel if getattr(screens, panel, lambda image: False)(shot) else None
        panel = character_panel(shot)
        overlays = set(seen.get("overlays", ()))
        if seen.get("screen") != "battle":
            return None
        if panel and panel in overlays:
            return panel
        if ('equipment_accessories' in overlays
                and not overlays.difference({'panel', 'equipment_accessories', 'better_weapon_toast'})
                and screens.open_tab(shot) == (.41, 'equipment_weapon')):
            return 'equipment_accessories'
        # Equipment has its own guarded close-tab route. A lit label alone
        # is insufficient: require the recognised Weapon overlay as well.
        if ("equipment_weapon" in overlays
                and not overlays.difference({"panel", "equipment_weapon", "better_weapon_toast"})
                and screens.open_tab(shot) == (.41, "equipment_weapon")):
            return "equipment_weapon"
        return None

    def menu_recoverable(shot):
        """Read-only capability: exactly the panels this recovery can close."""
        return menu_recovery_key(shot) is not None

    async def back_to_battle(mode):
        """Bounded menu recovery; no guessed panels and no loadout changes."""
        if mode not in FARMED or not parks(mode):
            return {"result": "failed", "text_t": t("retour au combat indisponible hors farming avec parking actif")}

        async def leave_menu():
            shot = await look()
            if not parked(shot) and not await ports.analyse(screens.plain_battle, shot):
                route = await ports.analyse(menu_recovery_key, shot)
                if route is None:
                    raise Stop("panneau non reconnu : navigation arrêtée")
                # Use the common fresh-screen dispatcher, which closes each
                # recognised panel through its own guard under this lease.
                await to_battle()

        async def finish_parking():
            if not parks(mode):
                raise Stop("retour Soul Weapon interrompu : parking désactivé")
            await park(mode)
            if not parked(await look()):
                raise Stop("retour à l’écran Soul Weapon non confirmé")

        try:
            return await asyncio.wait_for(run(mode, [("menu", leave_menu), ("park", finish_parking)]),
                                          timeout=MENU_RECOVERY_SECONDS)
        except asyncio.TimeoutError:
            answer = {"result": "failed", "text_t": t("retour au combat interrompu après {seconds} s",
                                                       seconds=MENU_RECOVERY_SECONDS)}
            status["last"] = {**answer, "mode": mode}
            return answer

    def soul_steps(mode, loadout=None):
        steps = [("soul_weapon", lambda: equip_soul_weapon(mode, loadout))]
        return steps + ([("park", lambda: park(mode))] if souls else [])

    async def leave_park():
        """The Soul Weapon screen closed when it shows (back to the plain
        battle), else nothing."""
        if parked(await look()):
            await to_battle()

    async def unpark(mode, force=False):
        """Free play or the mine starts: the Soul Weapon screen left, when
        the game shows it ({result, text_t}); ports.Busy when the lease
        cannot be had (the user plays: nothing is touched)."""
        return await run(mode, [("unpark", leave_park)], force)

    async def ensure_soul_weapon(mode, loadout=None, force=False):
        """The soul weapon step alone, under the lease (e.g. the active
        mode's loadout just changed): {result: "done" or "failed", text};
        ports.Busy when the lease cannot be had (the caller retries). A
        weapon read equipped since the last relaunch or user input is not
        read again (≈0 s); another one is."""
        return await run(mode, soul_steps(mode, loadout), force, lambda: preflight_soul(mode, loadout))

    async def farm(stage, preset, mode, highest=None, force=False):
        """Farming stage with preset (None: kept as it is), then the
        loadout's soul weapon. A stage past highest (the highest seen
        farmed, None: unknown) is tried too: the gateway may never have
        seen a stage the game has unlocked. Only a region the stage change
        cannot read is refused (change_stage), and a stage the game does
        not open fails at the check after Move. force: see run."""
        if highest and stage > highest:
            ports.log("normal", f"Stage change: stage {stage} past the highest seen farmed ({highest}), tried")
        target = copy.deepcopy(soul["loadout"](mode)) if soul else None
        recovery = (souls["state"]().get("recovery") or {}) if souls else {}
        # A restarted game may already be on battle with an unfinished grid.
        # Restore its completion bonus before unrelated stage/preset gates
        # can stop the full transaction. This stays inside the same lease.
        async def engraving_first():
            # Never a gate on the stage (2026-12-04/05: one unreadable card
            # stopped every stage change all night; low stage farmed for
            # 10 h). Its failure is logged; the soul weapon step after the
            # stage tries again and fails the setup if it still is not ready.
            try:
                await equip_soul_weapon(mode, target)
            except Blocked:
                raise
            except Stop as e:
                # An interrupted grid (recovery required) still stops: the
                # game sits on it, and the stage cannot be reached past it.
                if recovery.get("required"):
                    raise
                ports.log("warning", f"Stage change: engraving before the stage failed ({ports.english(e.t)}); "
                                     "stage changed anyway")

        steps = ([("engraving_recovery", engraving_first)]
                 if recovery.get("required") or soul_verification_needed(mode, target) else [])
        if preset:
            steps.append(("preset_preflight", lambda: preflight_preset(preset)))
        steps.append(("stage", lambda: change_stage(stage, (target or {}).get("soul_weapon"))))
        if preset:
            steps.append(("preset", lambda: set_preset(preset)))
        if bond_due(mode):
            steps.append(("bond", ensure_bond))
        steps += soul_steps(mode)
        status["progress_id"] += 1
        progress = {"id": status["progress_id"], "mode": mode, "target": copy.deepcopy(target),
                    "revision": soul["revision"](mode) if soul and soul.get("revision") else None,
                    "input_mark": copy.deepcopy(ports.last_input()) if callable(getattr(ports, "last_input", None)) else None,
                    "at": ports.clock.wall(), "updated_at": ports.clock.wall(), "active": None,
                    "steps": {name: "pending" for name, _ in steps}, "checked_at": {}, "result": "running"}
        status["progress"] = progress
        token = setup_progress.set(progress)
        try:
            answer = await run(mode, steps, force, lambda: preflight_soul(mode), park_on_block=True)
        except BaseException:
            progress["result"] = "interrupted"
            raise
        finally:
            setup_progress.reset(token)
        # Only the complete transaction can acknowledge a failed setup.
        # A parking move and a healthy battle frame carry no such evidence.
        current = soul["loadout"](mode) if soul else None
        recovery = (souls["state"]().get("recovery") or {}) if souls else {}
        chosen = (target or {}).get("soul_weapon")
        engraving_required = bool(chosen and chosen.get("variant"))
        answer["verified_setup"] = bool(
            answer["result"] == "done" and target == current
            and (not target or target.get("stage") == stage and target.get("preset") == preset)
            and (not engraving_required or recovery.get("verified") and recovery.get("completion_verified")
                 and recovery.get("locks_verified") and not recovery.get("required")
                 and not soul_verification_needed(mode, target)
                 and recovery.get("weapon_id") == chosen.get("id")
                 and recovery.get("variant") == chosen.get("variant")))
        progress.update(result=answer["result"], verified_setup=answer["verified_setup"])
        return answer

    def relaunched(mode):
        """Invalidate proof after launch; the next mode-checked watchdog
        transaction verifies stage, preset, weapon and engraving together.
        Never leave a background navigation task alive after a mode change.
        The durable pending engraving recipe is retained by relaunched()."""
        if not souls or mode not in ("mpw18", "mpw4", "soul"):
            return None
        souls["relaunched"]()

    async def read_controls():
        """{preset} read on one guarded unfold, or None when unavailable."""
        if not real("preset"):
            return None
        try:
            async with ports.leased(HOLDER, "reading the preset", 30):
                first, second = await controls_look()
                return {"preset": await badge_of(first, second)}
        except (Stop, RuntimeError):  # Busy included
            return None

    async def handle_get(request):
        last = status["last"]
        return ports.respond({"switches": dict(switches), "last": last,
                              "soul_weapon": souls["state"]() if souls else None})

    async def handle_soul_weapon(request):
        """Explicit Agent test of one accepted weapon; no stage/preset repair."""
        try:
            body = await request.json()
        except (ValueError, TypeError, AttributeError):
            body = None
        if (not isinstance(body, dict) or set(body) != {"mode", "if_revision"}
                or body.get("mode") not in FARMED or not isinstance(body.get("if_revision"), str)):
            return ports.respond({"error_t": t("Attendu : {expected}", expected="{mode, if_revision}")}, status=400)
        name = body["mode"]
        revision = (soul or {}).get("revision")
        target = copy.deepcopy(soul["loadout"](name)) if soul else None
        input_mark = copy.deepcopy(ports.last_input()) if callable(getattr(ports, "last_input", None)) else None

        def guard():
            if not ports.enabled():
                raise Stop("Test Soul Weapon arrêté : plugin désactivé")
            if callable(getattr(ports, "last_input", None)) and ports.last_input() != input_mark:
                raise ports.Busy("l’utilisateur joue")
            if not agent_context[0]():
                raise Stop("Test Soul Weapon arrêté : mode Agent indisponible")
            if (not revision or revision(name) != body["if_revision"]
                    or soul["loadout"](name) != target or not (target or {}).get("soul_weapon")):
                raise Stop("Test Soul Weapon arrêté : configuration modifiée")

        try:
            guard()
        except Stop as exc:
            return ports.respond({"error_t": exc.t}, status=409)
        try:
            answer = await guarded(lambda: ensure_soul_weapon(name, target), guard)
        except ports.Busy as exc:
            return ports.respond({"error_t": exc.t}, status=409)
        except Stop as exc:
            return ports.respond({"result": "failed", "verified_weapon": False, "text_t": exc.t})
        answer = dict(answer, mode=name, if_revision=body["if_revision"],
                      verified_weapon=answer["result"] == "done")
        # This route deliberately has no verified_setup receipt and never
        # acknowledges the selected mode's stage or battle preset.
        return ports.respond(answer)

    async def handle_post(request):
        try:
            body = await request.json()
        except (ValueError, TypeError, AttributeError):
            body = None
        # No auto switch: the AUTO button is never tapped (refused).
        if not isinstance(body, dict) or "auto" in body \
                or any(body.get(k) not in (None, "real", "plan") for k in SWITCHES) \
                or body.get("soul_weapon") not in (None, "real", "off") \
                or body.get("engraving") not in (None, "real", "off"):
            return ports.respond({"error_t": t("Attendu : {expected}", expected='{stage_change, preset}: "real" | '
                                               '"plan"; soul_weapon, engraving: "real" | "off"')}, status=400)
        for name in SWITCHES:
            if body.get(name):
                if switches[name] != body[name]:
                    ports.log("normal", f"Stage change: {name} switched to {body[name]}")
                switches[name] = body[name]
        if body.get("soul_weapon") and souls:
            souls["set_switch"](body["soul_weapon"])
        if body.get("engraving") and souls:
            souls["set_engraving"](body["engraving"])
        ports.store.save()
        return await handle_get(request)

    api = {"farm": farm,
           "setup_progress": lambda: copy.deepcopy(status["progress"]),
           "navigation_status": lambda: copy.deepcopy(status["execution"]),
           "bind_agent_context": lambda current: agent_context.__setitem__(0, current),
           "change_stage": lambda stage, mode="mpw18": run(mode, [("stage", lambda: change_stage(stage))]),
           "set_preset": lambda name, mode="mpw18": run(mode, [("preset", lambda: set_preset(name))]),
           "read_controls": read_controls, "switches": lambda: dict(switches),
           "relaunched": relaunched, "ensure_soul_weapon": ensure_soul_weapon,
           "park": lambda mode: run(mode, [("park", lambda: park(mode))]), "parked": parked, "unpark": unpark,
           "back_to_battle": back_to_battle, "menu_recoverable": menu_recoverable, "menu_recovery_key": menu_recovery_key, "guarded": guarded,
           "soul_weapon_switch": lambda: souls["switch"]() if souls else "off",
           "soul_weapon_state": lambda: souls["state"]() if souls else None,
           "soul_verification_needed": soul_verification_needed,
           "engraving_open": lambda shot: bool(soul and soul.get("engraving")
                                                and soul["engraving"]["screen"].title(shot)),
           "engraving_switch": lambda: souls["state"]()["engraving"] if souls else "off",
           "soul_weapon": lambda mode="mpw18": ensure_soul_weapon(mode),
           "battle_stage": lambda shot, shade=1.0: select.battle_stage(shot, names, shade)}
    return {"api": api, "routes": [("GET", "/farming", handle_get), ("POST", "/farming", handle_post),
                                    ("POST", "/farming/soul-weapon", handle_soul_weapon)]}
