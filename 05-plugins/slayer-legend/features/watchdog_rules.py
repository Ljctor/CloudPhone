"""What the watchdog makes of each look at the game. Pure: what a look
saw, the selected mode's profile (its stage and loadout, see profile()),
what the watchdog remembers and the time go in; the symptom, the status
and the actions (records and alerts, a repair or its plan) come out. The
feature (watchdog.py beside this file) takes the looks and makes the
repairs, every move through the navigation guard, under the shared lease.

The watchdog checks that the game does what the selected mode says:
mpw18 and mpw4 farming, each with its own stage and Battle settings
preset (the same symptoms and repairs); the Closed Mine, whose screens
are the mine feature's: the watchdog only owns its "game away" alert
(mine_away: the game gone, crashed or not in front for MINE_AWAY_LOOKS
looks, one alert, no repair). Free play suspends it, and so does a mode's
entry (paused(..., moving): the entry's sequence holds the lease). Every
text names the mode (MODE_NAMES). When a mode ends, the watchdog looks at
once, with no menu grace (still paused for 5 s after a user input).
During free play the game may well be open on another device: nothing is
checked then. When it ends, the game here may show a "connected on another device"
screen or a choice of saves, not catalogued yet: for AFTER_MODE seconds
after a mode ended, another screen is after_mode_screen, alerted after
ALERT_AFTER looks. Another screen is never tapped: its alert, at error
level, names it by its text as read (screens.other_name, seen["named"]),
a bug report for the plugin, e.g. « Unknown screen: "Connected on another
device" [OK]; farming blocked ». A screen the plugin knows (seen["screen"]
"known", screens.known_name) is stated open, never unknown: « Screen
Soul Weapon Engraving open; farming blocked » (KNOWN). The save notice and the title are start screens: the relaunch's
launch steps take the latest save.

Symptom → response, one look at a time (SYMPTOMS, REPAIRS):

| Symptom                                   | Response                              |
|-------------------------------------------|---------------------------------------|
| adb missing (the emulator or adb gone)    | error alert, no repair (part 03)      |
| Android's "isn't responding" dialog       | "Wait" once (the feature), then an    |
|                                           | alert; never "Close app" (a kill)     |
| game not running, not in front, a crash   | relaunch (phase 1b)                   |
| dialog, its title or save notice          |                                       |
| the sign-in screen (after a relaunch)     | relaunch: "Sign in with Google" once, |
|                                           | the chooser's one account (launch)    |
| calibrated menu after 5 s without input | fresh confirmation, then safe return |
| other game menu after 60 s              | existing bounded recovery only       |
| battle on another stage than the profile's| stage change (phase 2)                |
| Power Saving Mode                         | well; the stage is unread there: only |
|                                           | a battle look can say "wrong stage"   |
| wrong Battle settings preset              | select the preset (phase 3)           |
| (mpw18's loadout, the engraving's store)  |                                       |
| the stage progress bar still for          | error alert, no repair, no tap (the   |
| STALL_LOOKS looks (bar_look)              | AUTO button is never tapped)          |
| wrong soul weapon or engraving            | loadout (phase 3)                     |
| the battle screen while the farming mode  | back to the Soul Weapon screen: the   |
| parks (park_wanted)                       | soul weapon step's own navigation,    |
|                                           | no tap inside its panel (park)        |
| another screen (a stage transition, a     | no tap: observed, an error alert      |
| loading screen, an unknown pop-up)        | naming it by its text after           |
|                                           | ALERT_AFTER_OTHER looks               |
| another screen within AFTER_MODE of a     | no tap: an error alert naming it by   |
| mode's end (another device, saves)        | its text after ALERT_AFTER looks      |

Parking: while mpw18 or mpw4 farms, its idle place is the Soul Weapon
screen (the Equipment panel's, its souls counters shown, the battle going
on above it): the screen "parked" is then the battle (its stage, preset,
loadout and progress bar checked the same way), and the plain battle is
the symptom unparked, whose repair goes back there (PARK_ALERT_AFTER looks
before its alert: a relaunch or a stage change leaves it on purpose).
Never in free play, the mine, or while a switch runs or waits on hold
(park_wanted); then the Soul Weapon screen is a game menu.

The aim: after any disruption, the mode's farming is back within a minute. A
look every EVERY seconds; a user who plays (an input in the last
PAUSE_AFTER_INPUT seconds) is not a disruption.

Repairs apply only to what is recognised: the process, the focus, an
Android crash window, the title, sign-in and save screens, a game menu, the battle
screen (Power Saving Mode needs none).

- A symptom ALERT_AFTER looks in a row (ALERT_AFTER_OTHER for another
  screen) announces its family, then repeats while unresolved after
  REMIND_EVERY seconds, then 10 min, 30 min, 1 h and every 4 h
  (REMIND_GAPS). Different families are independent. Short healthy
  interruptions do not reset the interval; durable recovery clears it and
  announces recovery once. Missing captures or uncertain focus become an
  alert-only monitoring incident after REMIND_EVERY seconds. No reminder
  authorises any gesture or shortens a repair's backoff.
- A repair needs its symptom REPAIR_AFTER looks in a row (the same look
  as the alert), the repair learned (available) and, at the gateway's
  start, OBSERVE_FIRST looks seen first: a restored state never resumes a
  repair. One repair at a time; the next look verifies it. One that did
  not take is followed by a passive watch of WATCH_AFTER_FAILURE (looks
  and alerts, no repair of that kind), as the mine's stop pass is.
- Each kind of repair backs off on its own, and never stops for good:
  after its nth failure, no attempt of that kind for DELAYS[n] (1, 2, 4,
  8, 16 minutes, then 30 at most, each ±JITTER). Only a real failure
  counts: the repair ran and the next look still sees its symptom
  (failed), or its sequence stopped (stopped); a repair that worked is
  never one, even when its symptom comes back; a deferral (the lease, a
  user input) or a plan does not count either (not_run). The backoff of a kind starts
  over after a durable recovery: good looks for at least the last delay
  used, RECOVERY_FLOOR at least; a user input keeps it; the page's
  « Réessayer maintenant » clears it (retry). Its alerts: the first
  failure, the delay first reaching 8 minutes, then 30 (ESCALATE), then
  silence until "recovered". The next attempt's time is kept across
  gateway restarts (persisted()).
- The relaunch and the way back to battle always tap for real. The stage
  change, the preset and the loadout can be plan-only (until their screens
  are mapped and the user approves them): then the plan is said once per
  symptom.
- While another holder has the lease, the repair is deferred, said at
  normal level once per holder ("Repair deferred: lease held by X").

The stage check reads the stage's name whole (region and numeral,
stage_select.py) when the stage change feature is there; else only the
numeral ending it, so that another region's stage with the same numeral
passes, and the status says "OK (numéral III)".

The status and the line are status texts, {template, params} (t(),
features/texts.py): a French template for the page to translate, whose
parameters are data or such texts (the mode's and the repairs' names,
the symptom). The records are the log's and the phone alerts', English:
an English template with its parameters, or a status text said in English
by the feature (texts.english).
"""


import copy
import json


def t(template, **params):
    """A status text (features/texts.py)."""
    return {"template": template, "params": params}


# Seconds between two looks; a capture this old is new enough.
EVERY = 15
MAX_AGE = 10
# A user input (touch, key) pauses the watchdog this long (seconds).
PAUSE_AFTER_INPUT = 8


def input_wake_delay(now, regular_at, resume_at=None):
    """Poll inputs cheaply, but wake no later than the pause's expiry."""
    due = min(regular_at, resume_at) if resume_at is not None else regular_at
    return max(0.05, min(1.0, due - now))
# A game menu open this long (seconds) with no user input is a symptom.
MENU_GRACE = 60
# Keep two observations; calibrated menu recovery alone gets a fresh recheck.
MENU_CONFIRM = .25
ALERT_AFTER = 2
# Good looks in a row (battle or Power Saving Mode) before "recovered".
RECOVERED_AFTER = 4
# Another screen may be a stage transition or a loading screen: 60 s.
ALERT_AFTER_OTHER = 4
# After a mode ended (free play, another device), seconds during which
# another screen is the disconnect screen or the save choice.
AFTER_MODE = 5 * 60
REPAIR_AFTER = 2
# Looks in a row with another app in front before it is "away" (a passing
# window, the focus said wrong once, is not).
AWAY_AFTER = 2
# Google's windows in front are the sign-in path, not another app.
GMS = "com.google.android.gms"
# The modes the watchdog checks, by the name its texts give them.
MODE_NAMES = {"soul": t("Soul Farming"), "mpw18": t("Gear Farming"), "mpw4": t("Gold Farming"), "mine": t("Mine fermée")}
# The mine: the game gone or away this many looks (2 minutes) is its alert.
MINE_AWAY_LOOKS = 8
# Looks seen at the gateway's start before any repair.
OBSERVE_FIRST = 2
# After a repair that did not take: no repair of that kind this long.
WATCH_AFTER_FAILURE = 2 * 60
HOUR = 3600

SYMPTOMS = {
    "adb_missing": "adb ne répond pas : l’émulateur ou adb manque",
    "not_running": "le jeu ne tourne pas",
    "away": "une autre application est au premier plan : {window}",
    "crash": "le jeu a planté (fenêtre d’erreur d’Android)",
    "anr": "le jeu ne répond pas (fenêtre d’Android) : « Attendre » touché sans effet",
    "start_screen": "le jeu est revenu à son écran titre",
    "sign_in": "le jeu demande de se reconnecter (Sign in with Google)",
    "after_mode_screen": "écran inconnu après la fin du mode : {screen} ; farming bloqué",
    "menu": "un menu du jeu est ouvert depuis plus d’une minute sans l’utilisateur",
    "wrong_stage": "mauvais stage, pas le {stage}",
    "wrong_battle_settings": "mauvais préréglage de combat : pas le {preset}",
    "wrong_loadout": "mauvais équipement : {what}",
    "setup_check_failed": "contrôle de la configuration échoué : {what}",
    "verification_due": "contrôle de l’arme et de la gravure à refaire",
    "verification_overdue": "contrôle de l’arme et de la gravure non obtenu depuis {seconds} s ; configuration non vérifiée",
    "progress_stalled": "barre de progression du stage immobile depuis {seconds} s",
    "unparked": "hors de l’écran Soul Weapon",
    "unexpected": "écran inconnu : {screen} ; farming bloqué",
    "mine_away": "le jeu n’est plus au premier plan",
}
# The same symptoms on a screen the plugin knows (screens.known_name):
# named as known, never as unknown.
KNOWN = {
    "unexpected": "écran {screen} ouvert ; farming bloqué",
    "after_mode_screen": "écran {screen} ouvert après la fin du mode ; farming bloqué",
}
# The repair of each symptom (None: alert only).
REPAIRS = {
    "adb_missing": None,
    "not_running": "relaunch",
    "away": "relaunch",
    "crash": "relaunch",
    "anr": None,
    "start_screen": "relaunch",
    # The relaunch signs in with Google, once per relaunch (launch_rules).
    "sign_in": "relaunch",
    "after_mode_screen": None,
    "menu": "back_to_battle",
    "wrong_stage": "stage_change",
    "wrong_battle_settings": "select_preset",
    "wrong_loadout": "loadout",
    "setup_check_failed": "loadout",
    "verification_due": "loadout",
    "verification_overdue": "loadout",
    "progress_stalled": None,
    "unparked": "park",
    "unexpected": None,
    # The relaunch, then the mine's own way back in (features/mine.py reenter).
    "mine_away": "mine_relaunch",
    "monitoring_unavailable": None,
    "progress_unverified": None,
}
REPAIR_NAMES = {"relaunch": t("relance du jeu"), "mine_relaunch": t("relance du jeu et retour dans la mine"),
                "back_to_battle": t("retour au combat"),
                "stage_change": t("changement de stage"), "select_preset": t("choix du préréglage de combat"),
                "loadout": t("rééquipement"), "park": t("retour à l’écran Soul Weapon")}
# Seconds without attempt of a kind after its nth failure (DELAYS[n],
# the last one for any later), each ±JITTER of it.
DELAYS = (0, 60, 120, 240, 480, 960, 1800)
JITTER = 0.1
# A durable recovery: good looks for the last delay used, this long at least.
RECOVERY_FLOOR = 5 * 60
# Seconds after a notified alert during which another of its family is not.
QUIET_AFTER_ALERT = 30 * 60
# Delays (seconds) whose first reach is a phone alert.
ESCALATE = (480, 1800)
KINDS = tuple(REPAIR_NAMES)
# Error level: adb gone, the ANR, a stalled bar, and another screen (the
# plugin does not know it: a bug report).
ERRORS = ("adb_missing", "anr", "after_mode_screen", "progress_stalled", "unexpected", "wrong_loadout", "setup_check_failed", "verification_overdue", "monitoring_unavailable", "progress_unverified")
# Alert-only symptoms said again when they last this long (seconds).
TIERED = ("progress_stalled",)
# Repeated unresolved incidents are reported on wall time, never per frame.
REMIND_EVERY = 120
# The same unresolved block's reminders space out (2026-12-06/07: one every
# 2 min all night, 200 phone alerts, the day's quota spent): 2 min, 10 min,
# 30 min, 1 h, then every 4 h until it resolves.
REMIND_GAPS = (REMIND_EVERY, 600, 1800, 3600, 4 * 3600)


def remind_gap(sent):
    """Seconds before the next notice once sent notices (the first alert
    included) went out for one block: 2 min after the first, then longer."""
    return REMIND_GAPS[min(max(sent - 1, 0), len(REMIND_GAPS) - 1)]
# Repairs that are never plan-only.
ALWAYS_REAL = ("relaunch", "mine_relaunch", "back_to_battle", "park")
# Looks off the parking screen before its alert (a park that did not take).
PARK_ALERT_AFTER = 8



def redirect_intention(kind, target):
    """The next operation's destination/purpose, not an invented route.

    A destination is an objective. Only the executor verifies each actual
    screen; this catalogue does not claim a computed full-screen path.
    """
    mode = MODE_NAMES.get(target.get("mode"), target.get("mode", "?"))
    stage, preset = target.get("stage"), target.get("preset")
    destination, label, purpose = {
        "relaunch": ("game", t("Slayer Legend"), t("relancer le jeu pour reprendre {mode}", mode=mode)),
        "mine_relaunch": ("mine_list", t("Mine fermée"), t("relancer le jeu puis rejoindre la mine configurée")),
        "back_to_battle": ("battle", t("Combat"), t("reprendre {mode}", mode=mode)),
        "stage_change": ("soul_weapon" if target.get("park") else "battle",
                         t("Soul Weapon") if target.get("park") else t("Combat"),
                         t("appliquer le stage {stage} et le préréglage {preset} de {mode}",
                           stage=stage if stage is not None else "?", preset=preset or "?", mode=mode)),
        "select_preset": ("battle_settings", t("Battle settings"),
                          t("rétablir le préréglage {preset} pour {mode}", preset=preset or "?", mode=mode)),
        "loadout": ("soul_weapon", t("Soul Weapon"), t("équiper l’arme et vérifier la gravure de {mode}", mode=mode)),
        "park": ("soul_weapon", t("Soul Weapon"), t("surveiller les âmes pendant {mode}", mode=mode)),
    }[kind]
    return {"kind": kind, "destination": destination, "destination_t": label,
            "purpose_t": purpose, "route": None, "route_known": False}


def redirect_notice(intention, observed=None):
    """Short action/target for the phone; route and observations stay in options/logs."""
    template = {
        "relaunch": "Relance du jeu pour reprendre {mode}",
        "mine_relaunch": "Jeu hors écran : relance et retour dans la mine",
        "back_to_battle": "Retour au combat pour {mode}",
        "stage_change": "Reprise de {mode} : stage {stage}, preset {preset}",
        "select_preset": "Rétablissement du preset {preset} pour {mode}",
        "loadout": "Vérification de l’arme et de la gravure pour {mode}",
        "park": "Retour à Soul Weapon pour suivre les âmes",
    }[intention["kind"]]
    return t(template, **intention["purpose_t"].get("params", {}))


def redirect_details(intention, observed=None):
    """Detailed diagnostic record, never the phone notification."""
    return t("Constat : {observed} · destination : {destination} · objectif : {purpose} · étapes intermédiaires à confirmer à l’écran",
             observed=observed or t("Contrôle du mode"), destination=intention["destination_t"],
             purpose=intention["purpose_t"])


def blocked_notice(mode, reason):
    return t("{mode} bloqué : {why}", mode=MODE_NAMES.get(mode, mode), why=reason)


def park_wanted(mode, switch, state=None, hold=None):
    """The mode parks on the Soul Weapon screen: mpw18 or mpw4 farming only
    (never free play or the mine), its soul weapon switch real (switch;
    "off" stops it), and no switch running or waiting (state "moving" or
    "waiting": its own sequence parks at its end) nor on hold (hold: the
    user plays)."""
    return mode in ("mpw18", "mpw4", "soul") and switch == "real" and state not in ("moving", "waiting") and hold is None


def notification_failed(memory, family, wall):
    """A rejected delivery retries after 30 seconds, without per-look spam.

    Only undo this attempt's timestamp: another family or newer notice is
    unaffected. This does not erase incident history or permit a game action.
    """
    if memory.get("incidents", {}).get(family) != wall:
        return memory
    counts = dict(memory.get("incident_counts", {}))
    if counts.get(family):
        # Not delivered: it does not count toward the spacing.
        counts[family] -= 1
    retry_stamp = wall - remind_gap(counts.get(family, 0)) + 30
    return {**memory, "incidents": {**memory["incidents"], family: retry_stamp},
            "notified": {**memory["notified"], family: retry_stamp}, "incident_counts": counts}


def kept_backoff(saved):
    """The backoff kept in state.json, checked: {kind: {failures, next
    (Unix time of the next attempt allowed), delay (the last one, seconds),
    said (the ESCALATE delays alerted)}}."""
    kept = {}
    for kind, state in (saved if isinstance(saved, dict) else {}).items():
        try:
            if kind in KINDS:
                kept[kind] = {"failures": int(state["failures"]), "next": float(state["next"]),
                              "delay": float(state["delay"]),
                              "said": [int(d) for d in state.get("said", []) if d in ESCALATE]}
        except (KeyError, TypeError, ValueError, AttributeError):
            continue
    return kept


def fresh(kept=None):
    """What the watchdog remembers when it starts (kept: persisted() of
    the last run, from state.json), or when a mode suspended it."""
    kept = kept or {}
    return {"looks": 0, "streak": 0, "since_repair": 0, "good": 0, "symptom": None, "alerted": False,
            "alerts": 0, "backoff": kept_backoff(kept.get("backoff")), "good_since": None, "watch": {},
            "repaired": False, "notified": {}, "alert_notified": False,
            "verifying": None, "menu_since": None, "planned": None, "deferred": None,
            "away": 0, "tiers": [], "incidents": {}, "uncertain_since": None,
            "menu_context": kept.get("menu_context") if isinstance(kept.get("menu_context"), str) else None,
            "menu_history": {key: copy.deepcopy(value) for key, value in
                             list((kept.get("menu_history") if isinstance(kept.get("menu_history"), dict) else {}).items())[-16:]
                             if isinstance(key, str) and len(key) <= 4096 and isinstance(value, dict)},
            "menu_failure": copy.deepcopy(kept.get("menu_failure"))}


def persisted(memory):
    """What a gateway restart keeps: each kind's backoff."""
    return {"backoff": {kind: {**state, "said": list(state["said"])} for kind, state in memory["backoff"].items()},
            "menu_context": memory.get("menu_context"), "menu_history": menu_history(memory),
            "menu_failure": copy.deepcopy(memory.get("menu_failure"))}


def menu_history(memory):
    """A bounded cache for this one repair's target/route contexts."""
    history = copy.deepcopy(memory.get("menu_history", {}))
    key = memory.get("menu_context")
    if key:
        history[key] = {"backoff": copy.deepcopy(memory["backoff"].get("back_to_battle")),
                        "watch": memory["watch"].get("back_to_battle"),
                        "failure": copy.deepcopy(memory.get("menu_failure"))}
    return dict(list(history.items())[-16:])


def menu_observed(memory, mode, target, route):
    """Rearm a new target/recognized route once, after normal observations.

    Unknown/transient readings never downgrade a known route. Returning to a
    prior context restores its own backoff rather than creating a retry loop.
    """
    context = {"version": 1, "mode": mode, "target": target, "route": route}
    try:
        previous = json.loads(memory.get("menu_context") or "null")
    except (TypeError, ValueError):
        previous = None
    if (route is None and isinstance(previous, dict) and previous.get("mode") == mode
            and previous.get("target") == target):
        context["route"] = previous.get("route")
    key = json.dumps(context, sort_keys=True, separators=(",", ":"))
    if key == memory.get("menu_context"):
        return memory
    history = menu_history(memory)
    restored = history.get(key, {})
    memory = retry(memory, "back_to_battle")
    memory["backoff"].update(kept_backoff({"back_to_battle": restored.get("backoff")}))
    if isinstance(restored.get("watch"), (int, float)) and not isinstance(restored["watch"], bool):
        memory["watch"]["back_to_battle"] = restored["watch"]
    return {**memory, "menu_context": key, "menu_history": history,
            "menu_failure": copy.deepcopy(restored.get("failure")), "streak": 0, "since_repair": 0,
            "verifying": None if memory["verifying"] == "back_to_battle" else memory["verifying"]}


def suspended(memory):
    """Clear incidents on suspension, retaining gateway-lifetime counts/backoff."""
    return {**fresh(persisted(memory)), "looks": memory["looks"], "alerts": memory["alerts"]}


def level(symptom):
    """The level of a symptom's alert: "error" (ERRORS), "warning" (the
    others, each repaired or alerted), None for no symptom or none yet
    (unknown, pending)."""
    if symptom in (None, "unknown", "pending"):
        return None
    return "error" if symptom in ERRORS else "warning"


def paused(mode, last_input, now, moving=False):
    """Why the watchdog does not look now (a template, its parameter
    {mode} the mode's MODE_NAMES name), or None. mode: the mode's name;
    last_input: monotonic time of the last user input made with the game
    in front (ports.user_input: one on the launcher or another app is not
    playing, the game is relaunched), or None; moving:
    the mode's entry sequence runs (it holds the lease)."""
    if mode not in MODE_NAMES:
        return ("Agent mode : automatisation en pause" if mode == "agent"
                else "Mini-jeu : la surveillance du farming est en pause" if mode == "minigame"
                else "Jeu libre : rien n’est surveillé")
    if moving:
        return "En pause : entrée dans le mode {mode}"
    if last_input is not None and now - last_input < PAUSE_AFTER_INPUT:
        return "En pause : l’utilisateur joue"
    return None


def roman(number):
    """1-39 as the game writes stage numerals (I, II, ... XXXIX)."""
    text = ""
    for value, letters in ((10, "X"), (9, "IX"), (5, "V"), (4, "IV"), (1, "I")):
        while number >= value:
            text += letters
            number -= value
    return text


def verification_status(seen, memory):
    """Missing proof is pending; a bounded unsuccessful wait is a blocker."""
    if seen.get("verification_overdue") is not None:
        return "verification_overdue", SYMPTOMS["verification_overdue"], {
            "seconds": round(seen["verification_overdue"])}, memory
    return "verification_due", SYMPTOMS["verification_due"], {}, memory


def judge(seen, profile, numeral_of, last_input, resumed, memory, now, after_mode=False):
    """(symptom, text, params, memory) for one look.

    seen: {adb (False: adb does not answer), running, focused (None:
    cannot tell, see ports.focus; False AWAY_AFTER looks in a row: away, or
    sign_in for a Google window), window (the one in front), crash (an
    Android error window in front), anr (its "not responding" one), screen (None: no capture;
    "parked": the Soul Weapon screen over the battle), numeral
    (battle: the numeral ending the stage's name, None: unread),
    battle_settings (the preset's name read, None: not read), loadout
    (None: not checked; else what is wrong, "" when nothing), stage (battle:
    the stage number its name reads as, region and numeral, None: unread),
    auto ("on", "off", None: not read; information only, never a tap),
    stalled (battle: the seconds the stage progress bar has been still,
    bar_look; None: not stalled)}.
    profile: see profile(); numeral_of(number): the numeral the stage's
    name ends with in the table, or None. resumed: a mode just ended (no
    menu grace); after_mode: one ended less than AFTER_MODE ago (another
    screen is after_mode_screen).

    symptom None: well (battle, its parking or Power Saving Mode); "unknown": the look
    cannot tell (no capture); "pending": a game menu inside its grace.
    Neither unknown nor pending changes anything the watchdog remembers
    but the count of looks.

    The stage check compares only the numeral ending the stage's name:
    another region's stage with the same numeral passes. The region's
    banner is read in phase 2; until then the status says "numéral III",
    never a stage number."""
    memory = {**memory, "looks": memory["looks"] + 1}
    away, memory["away"] = memory.get("away", 0), 0
    if seen["adb"] and seen.get("running") and seen.get("focused") and not seen.get("crash") \
            and not seen.get("anr") \
            and seen.get("screen") is None:
        if seen.get("setup_failure"):
            return "setup_check_failed", SYMPTOMS["setup_check_failed"], {"what": seen["setup_failure"]}, memory
        return "unknown", "pas de vérification (pas de capture d’écran)", {}, memory
    menu_since, memory["menu_since"] = memory["menu_since"], None
    if not seen["adb"]:
        return "adb_missing", SYMPTOMS["adb_missing"], {}, memory
    if seen.get("anr"):
        return "anr", SYMPTOMS["anr"], {}, memory
    if profile.get("mode") == "mine":
        return _mine(seen, away, memory)
    if seen.get("crash"):
        return "crash", SYMPTOMS["crash"], {}, memory
    if not seen["running"]:
        return "not_running", SYMPTOMS["not_running"], {}, memory
    if seen["focused"] is None:
        # A passing window over the game (the keyboard, a toast, a pop-up)
        # or the focus moving: nothing to judge.
        return "unknown", "pas de vérification (fenêtre de passage au premier plan)", {}, memory
    if not seen["focused"]:
        memory["away"] = away + 1
        if memory["away"] < AWAY_AFTER:
            return "unknown", "pas de vérification (autre fenêtre au premier plan)", {}, memory
        window = seen.get("window") or "?"
        if GMS in window:
            # Google's own window (its account chooser, the Play Games
            # prompt): the sign-in path, the relaunch's (launch_rules).
            return "sign_in", SYMPTOMS["sign_in"], {}, memory
        return "away", SYMPTOMS["away"], {"window": window}, memory
    screen = seen["screen"]
    if screen == "parked":
        # The Soul Weapon screen over the battle: the mode's parking, or a
        # game menu when the mode does not park.
        screen = "battle" if profile.get("park") else "menu"
    if screen in ("title", "save"):
        return "start_screen", SYMPTOMS["start_screen"], {}, memory
    if screen == "sign_in":
        return "sign_in", SYMPTOMS["sign_in"], {}, memory
    if screen == "engraving" and seen.get("loadout"):
        return "wrong_loadout", SYMPTOMS["wrong_loadout"], {"what": seen["loadout"]}, memory
    if screen == "engraving" and seen.get("setup_failure"):
        return "setup_check_failed", SYMPTOMS["setup_check_failed"], {"what": seen["setup_failure"]}, memory
    if screen == "engraving" and seen.get("verification_due"):
        return verification_status(seen, memory)
    if screen == "menu":
        since = now if menu_since is None else menu_since
        memory["menu_since"] = since
        quiet = now - max(since, last_input if last_input is not None else since)
        if (seen.get("menu_recoverable") and last_input is not None
                and now - last_input >= PAUSE_AFTER_INPUT):
            return "menu", "menu du jeu ouvert", {}, memory
        if resumed or quiet >= MENU_GRACE:
            return "menu", SYMPTOMS["menu"], {}, memory
        return "pending", "menu du jeu ouvert", {}, memory
    if screen == "saver":
        # The stage is not read here: unknown is not wrong.
        return None, "OK (économie d’énergie)", {}, memory
    if screen == "battle":
        wanted = profile.get("stage")
        numeral, expected = seen.get("numeral"), numeral_of(wanted) if wanted else None
        number = seen.get("stage")
        if wanted and (number is not None and number != wanted
                       or number is None and numeral is not None and expected is not None and numeral != expected):
            return "wrong_stage", SYMPTOMS["wrong_stage"], {"stage": wanted}, memory
        preset = profile.get("preset")
        if preset and seen.get("battle_settings") is not None and seen["battle_settings"] != preset:
            return "wrong_battle_settings", SYMPTOMS["wrong_battle_settings"], {"preset": preset}, memory
        if seen.get("loadout"):
            return "wrong_loadout", SYMPTOMS["wrong_loadout"], {"what": seen["loadout"]}, memory
        if seen.get("progress_unverified"):
            return "progress_unverified", "Progress bar unreadable for at least 120 s; farming progress unverified", {}, memory
        if seen.get("stalled") is not None:
            return "progress_stalled", SYMPTOMS["progress_stalled"], {
                "seconds": round(seen["stalled"])}, memory
        if seen.get("setup_failure"):
            return "setup_check_failed", SYMPTOMS["setup_check_failed"], {"what": seen["setup_failure"]}, memory
        if seen.get("verification_due"):
            return verification_status(seen, memory)
        if profile.get("park") and seen["screen"] == "battle":
            return "unparked", SYMPTOMS["unparked"], {}, memory
        if number is not None and number == wanted:
            return None, "OK (stage {stage})", {"stage": wanted}, memory
        if numeral is not None and numeral == expected:
            return None, "OK (numéral {numeral})", {"numeral": roman(numeral)}, memory
        return None, "OK", {}, memory
    named = {"screen": seen.get("named") or "no text read"}
    symptom = "after_mode_screen" if after_mode else "unexpected"
    # A screen the plugin knows (seen["screen"] "known", seen["named"]
    # its name) is stated as open; only a screen matched by nothing is unknown.
    return symptom, (KNOWN if screen in ("known", "engraving") else SYMPTOMS)[symptom], named, memory


def _mine(seen, away, memory):
    """judge() while the mine farms: its screens are the mine feature's;
    the game gone, crashed, away or back on its title, save or sign-in
    screen is mine_away: its repair relaunches the game and goes back into
    the mine (mine_relaunch); its alert after MINE_AWAY_LOOKS looks in a
    row (see decide)."""
    if seen.get("crash") or not seen["running"]:
        return "mine_away", SYMPTOMS["mine_away"], {}, memory
    if seen.get("focused") and seen.get("screen") in ("title", "save", "sign_in"):
        return "mine_away", SYMPTOMS["mine_away"], {}, memory
    if seen["focused"] is None:
        return "unknown", "pas de vérification (fenêtre de passage au premier plan)", {}, memory
    if not seen["focused"]:
        memory["away"] = away + 1
        if memory["away"] < AWAY_AFTER:
            return "unknown", "pas de vérification (autre fenêtre au premier plan)", {}, memory
        return "mine_away", SYMPTOMS["mine_away"], {}, memory
    return None, "OK", {}, memory


def status(text, params, mode="mpw18"):
    """The status row: "{mode} : {what}", with mode's MODE_NAMES name and
    what judge said (text and params: "OK (numéral {numeral})", a
    symptom), a status text."""
    return t("{mode} : {what}", mode=MODE_NAMES.get(mode, mode), what=t(text, **params))


def record(level, text, params=None, notify=False):
    """A record: text an English template filled with params (each a
    value or a status text, said in English), or a status text."""
    return ("record", level, text, params or {}, notify)


def delay(failures, jitter=0.0):
    """Seconds without attempt after the failures-th failure; jitter in
    [-1, 1] spreads it by JITTER."""
    return DELAYS[min(failures, len(DELAYS) - 1)] * (1 + JITTER * max(-1.0, min(1.0, jitter)))


def minutes(seconds):
    return max(1, round(seconds / 60))


def failure(memory, kind, wall, jitter=0.0, mode="mpw18"):
    """(memory, actions): one real failure of kind: its next delay, and
    its alert the first time and when the delay first reaches ESCALATE
    (naming mode)."""
    state = memory["backoff"].get(kind, {"failures": 0, "said": []})
    failures = state["failures"] + 1
    base = DELAYS[min(failures, len(DELAYS) - 1)]
    wait = delay(failures, jitter)
    said = list(state["said"])
    values = {"repair": REPAIR_NAMES[kind], "minutes": minutes(wait)}
    named = {**values, "mode": MODE_NAMES.get(mode, mode)}
    reached = next((d for d in ESCALATE if base >= d and d not in said), None)
    if failures == 1:
        action = record("warning", "Action incomplete: {repair}; verification failed, next attempt in {minutes} min", values,
                        notify=True)
    elif reached is not None:
        action = record("warning", "{mode}: {repair} still failing, next attempt in {minutes} min", named,
                        notify=True)
    else:
        action = record("normal", "Action incomplete: {repair}; verification failed, next attempt in {minutes} min", values)
    if reached is not None:
        said.append(reached)
    memory = {**memory, "backoff": {**memory["backoff"], kind: {
        "failures": failures, "next": wall + wait, "delay": wait, "said": said}}}
    return memory, [action]


def stopped(memory, kind, wall, jitter=0.0, mode="mpw18"):
    """(memory, actions): the repair under way stopped (its sequence
    answered failed): one real failure, not counted again at the next look."""
    if memory["verifying"] != kind:
        return memory, []
    memory = {**memory, "verifying": None, "watch": {**memory["watch"], kind: wall + WATCH_AFTER_FAILURE}}
    return failure(memory, kind, wall, jitter, mode)


def not_run(memory, kind):
    """The repair did not run (deferred: the lease, a user input; or a
    plan): no failure, nothing to verify."""
    return {**memory, "verifying": None} if memory["verifying"] == kind else memory


def retry(memory, kind):
    """« Réessayer maintenant »: that kind's backoff starts over."""
    return {**memory, "backoff": {k: v for k, v in memory["backoff"].items() if k != kind},
            "watch": {k: v for k, v in memory["watch"].items() if k != kind}}


def waiting(memory, symptom, wall):
    """Minutes before the next attempt of symptom's repair, or None."""
    state = memory["backoff"].get(REPAIRS.get(symptom))
    return minutes(state["next"] - wall) if state and state["next"] > wall else None


def recovered(memory, wall):
    """Kinds whose good looks lasted their last delay (RECOVERY_FLOOR at
    least) start over; a repair that worked that long is done with."""
    since = memory["good_since"]
    if since is None:
        return memory

    return {**memory, "backoff": {kind: state for kind, state in memory["backoff"].items()
                                  if wall - since < max(state["delay"], RECOVERY_FLOOR)}}


def decide(memory, symptom, text, params, context, wall):
    """(memory, actions) after a look. context: {input_wall (Unix time of
    the last user input, or None), lease (the lease's holder when it is not
    the watchdog, or None), act ({kind: True when that repair taps for
    real; else its plan; ALWAYS_REAL kinds always do}), available (the
    repairs learned), mode (the mode checked, its texts' name; mpw18 when
    absent)}.

    actions: ("record", level, template, params, notify) (level normal,
    warning or error; notify: also a phone alert), ("repair", kind),
    ("plan", kind).

    Each unresolved family alerts at most once per REMIND_EVERY seconds,
    then spaced out (remind_gap: 10 min, 30 min, 1 h, then 4 h).
    Confirmed recovery clears its incidents and says "recovered" once. A good look in between (the battle screen between two
    pop-ups) resets the bad looks in a row, nothing else."""
    actions = []
    if symptom == "pending":
        return {**memory, "uncertain_since": None}, actions
    memory = dict(memory)
    if symptom == "unknown":
        since = memory.get("uncertain_since")
        memory["uncertain_since"] = wall if since is None else since
        if wall - memory["uncertain_since"] < REMIND_EVERY:
            return memory, actions
        symptom, text, params = "monitoring_unavailable", "Monitoring unavailable: no reliable game observation; farming unverified", {}
    else:
        memory["uncertain_since"] = None
    mode = context.get("mode", "mpw18")
    named = MODE_NAMES.get(mode, mode)
    memory = dict(memory)
    verifying, memory["verifying"] = memory["verifying"], None
    if symptom is None:
        if verifying:
            actions.append(record("normal", "Action verified: {repair}", {"repair": REPAIR_NAMES[verifying]}))
        if memory["good_since"] is None:
            memory["good_since"] = wall
        memory = recovered(memory, wall)
        memory.update(streak=0, since_repair=0, symptom=None, good=memory["good"] + 1)
        # After a repair, only a durable recovery is "recovered".
        if memory["good"] >= RECOVERED_AFTER and (not memory["repaired"]
                                                  or wall - memory["good_since"] >= RECOVERY_FLOOR):
            if memory["alerted"] and memory["alert_notified"]:
                actions.append(record("normal", "{mode}: monitoring is stable again", {"mode": named}, notify=True))
            memory.update(alerted=False, alert_notified=False, repaired=False, watch={}, planned=None,
                          deferred=None, tiers=[], incidents={}, incident_counts={})
        return memory, actions
    memory["good"] = 0
    memory["good_since"] = None
    repair = REPAIRS[symptom]
    if verifying:
        if repair == verifying:
            # The repair did not take: a real failure; watch this kind
            # passively for a while.
            memory["watch"] = {**memory["watch"], verifying: wall + WATCH_AFTER_FAILURE}
            memory, said = failure(memory, verifying, wall, context.get("jitter", 0.0), mode)
            actions += said
        else:
            # It took; something else is wrong now (a pop-up after a relaunch).
            actions.append(record("normal", "Action verified: {repair}", {"repair": REPAIR_NAMES[verifying]}))
    same = symptom == memory["symptom"] or (repair is not None and repair == REPAIRS.get(memory["symptom"]))
    memory["streak"] = memory["streak"] + 1 if same else 1
    memory["since_repair"] = memory["since_repair"] + 1 if same else 1
    memory["symptom"] = symptom
    alert_after = {"unexpected": ALERT_AFTER_OTHER, "mine_away": MINE_AWAY_LOOKS,
                   "progress_stalled": 1, "progress_unverified": 1, "unparked": PARK_ALERT_AFTER}.get(symptom, ALERT_AFTER)
    family = repair or symptom
    last_notice = memory.get("incidents", {}).get(family)
    sent = memory.get("incident_counts", {}).get(family, 0) if last_notice is not None else 0
    due = last_notice is None or wall - last_notice >= remind_gap(sent)
    if memory["streak"] >= alert_after and due:
        memory["alerted"] = True
        memory["alerts"] += 1
        memory["alert_notified"] = True
        memory["incidents"] = {**memory.get("incidents", {}), family: wall}
        memory["incident_counts"] = {**memory.get("incident_counts", {}), family: sent + 1}
        memory["notified"] = {**memory["notified"], family: wall}
        actions.append(record("error" if symptom in ERRORS else "warning", status(text, params, mode), notify=True))
    if (repair is None or memory["since_repair"] < REPAIR_AFTER or memory["looks"] <= OBSERVE_FIRST
            or repair not in context.get("available", ())
            or memory["watch"].get(repair, 0) > wall
            or memory["backoff"].get(repair, {}).get("next", 0) > wall):
        return memory, actions
    holder = context.get("lease")
    if holder:
        if memory["deferred"] != holder:
            memory["deferred"] = holder
            actions.append(record("normal", "Repair deferred: lease held by {holder}", {"holder": holder}))
        return memory, actions
    memory["deferred"] = None
    if repair not in ALWAYS_REAL and not context.get("act", {}).get(repair):
        if memory["planned"] != symptom:
            memory["planned"] = symptom
            actions.append(("plan", repair))
        return memory, actions
    memory["verifying"] = repair
    memory["repaired"] = True
    memory["since_repair"] = 0
    actions.append(record("normal", "Action started: {repair}", {"repair": REPAIR_NAMES[repair]}))
    actions.append(("repair", repair))
    return memory, actions


# Gold per second at 0 often means AUTO is off (the slayer does nothing): a
# trigger to read AUTO at once, never a proof (AUTO is never tapped). It needs a full window (the gold feature's
# window, gold_rules.WINDOW or SHORT in full digits, less one reading), a fresh sample (at most GOLD_FRESH seconds old, counted on the
# battle screen) and GOLD_ZEROS such readings in a row.
GOLD_FULL = 290
GOLD_SLACK = 10
GOLD_FRESH = 30
GOLD_ZEROS = 2
GOLD_ALERT = "gold/s at 0 over a full measurement window"


def gold_fresh():
    return {"last": None, "zeros": 0, "alerted": False}


def gold_zero(kept, gold, wall):
    """(kept, trigger): trigger once GOLD_ZEROS fresh readings in a row,
    each a new sample, read the rate at 0 over a full window. kept:
    gold_fresh() then what this returned; gold: the gold feature's current()
    ({rate, span, window, last}) or None. A rate above 0 clears it all (and the
    alert said, see gold_alert)."""
    if not gold or gold.get("last") is None or gold["last"] == kept["last"] or wall - gold["last"] > GOLD_FRESH:
        return kept, False
    kept = {**kept, "last": gold["last"]}
    if gold["rate"] is not None and gold["rate"] > 0:
        return gold_fresh() | {"last": gold["last"]}, False
    full = GOLD_FULL if gold.get("window") is None else gold["window"] - GOLD_SLACK
    if gold["rate"] is None or gold["span"] < full:
        return {**kept, "zeros": 0}, False
    zeros = kept["zeros"] + 1
    return {**kept, "zeros": zeros}, zeros == GOLD_ZEROS


def gold_alert(kept):
    """(kept, alert): one alert after confirmed zero gold/s until it rises."""
    if kept["zeros"] >= GOLD_ZEROS and not kept["alerted"]:
        return {**kept, "alerted": True}, True
    return kept, False


# The stage progress bar (stage.progress: its fill, 0 to 1 of its 214 px),
# read at each look on the plain battle screen and on the parking screen
# (the Soul Weapon screen: the bar is drawn there the same, real captures
# fixtures/bar_parked_*), never under another panel. Measured on
# 2026-10-22 (stage 920, a look every 15 s): it fills at about 4.3 px/s,
# empty to full in 55-60 s, then back to empty about once a minute: about
# 65 px between two looks, and no pause longer than one look. Moved: a
# change over BAR_EPSILON (10 px) since the last move, or a drop over
# BAR_DROP (100 px: the end of a stage). Stalled: STALL_LOOKS readable
# looks in a row without a move (45 s). Power Saving Mode shows no bar and
# nothing that counts the battle (its "In battle . . ." dots cycle on their
# own): unknown there, never left to read the bar. Alert only: the AUTO
# button is never tapped (the user's order, 2026-10-22).
BAR_EPSILON = 10 / 214
BAR_DROP = 100 / 214
STALL_LOOKS = 3
# No counting this long (seconds) after a relaunch: the game settles.
BAR_SETTLE = 60
# AUTO as the stall's alert says it (read on the controls, information only).


def bar_fresh():
    """Nothing counted: the bar's value at its last move, that move's time
    and the readable looks since without a move."""
    return {"value": None, "since": None, "still": 0, "unreadable_since": None}


def bar_moved(before, value):
    return abs(value - before) > BAR_EPSILON or before - value > BAR_DROP


def bar_look(kept, value, now):
    """(kept, stalled): one battle look's reading of the bar (value: its
    fill, None: unreadable, then neither a move nor a still look); stalled:
    the seconds since its last move once STALL_LOOKS still looks in a row,
    else None. A look that is not the plain battle screen, a paused
    watchdog, the mine or free play: bar_fresh() instead (the count starts
    over)."""
    if value is None:
        since = kept.get("unreadable_since")
        return {**kept, "unreadable_since": now if since is None else since}, None
    if kept["value"] is None or bar_moved(kept["value"], value):
        kept = {"value": value, "since": now, "still": 0, "unreadable_since": None}
    else:
        kept = {**kept, "still": kept["still"] + 1, "unreadable_since": None}
    stalled = now - kept["since"] if kept["still"] >= STALL_LOOKS else None
    return kept, stalled


# The stuck-farming fallback (the user's order, 2026-11-21): a farming mode
# not healthy for STUCK_RESTART seconds of the plugin's own looks (no user
# input, no repair under way counted against it) is restarted: the game
# stopped and launched again, then the mode set up by its own path. At most
# once per STUCK_RESTART_EVERY seconds, so a game that cannot farm after a
# restart is not restarted in a loop.
# 5 min (the user, 2026-12-02: « tu peux tuer le jeu au bout de 5 min même
# si c'est bloqué »; 2026-12-08: « encore des blocages », 10 min each).
STUCK_RESTART = 5 * 60
STUCK_RESTART_EVERY = 30 * 60
# A restart that did not make the mode healthy again doubles the wait for
# the next one (30, 60, 120, then 240 minutes): every restart puts the game
# back in its slow first minutes, so a cause a restart cannot fix (a screen
# the plugin cannot read) must not cost the frame rate all night.
STUCK_RESTART_MOST = 4 * 60 * 60


def stuck_fresh():
    return {"since": None, "restarted_at": None, "restarts": 0}


def stuck_wait(restarts):
    """The wait after restarts restarts in a row that did not help."""
    return min(STUCK_RESTART_MOST, STUCK_RESTART_EVERY * 2 ** max(0, restarts - 1))


def stuck_look(kept, healthy, now, playing=False):
    """(kept, restart): one farming look. healthy: the look found the
    mode's battle or parking (symptom None or a pause/uncertain look that
    says nothing); playing: the user played since the last look (the
    count starts over: the user may be the one in a menu). restart: the
    mode has not been healthy for STUCK_RESTART seconds and no restart
    happened in the last STUCK_RESTART_EVERY seconds."""
    kept = {**stuck_fresh(), **kept}
    if healthy:
        return {**kept, "since": None, "restarts": 0}, False
    if playing:
        return {**kept, "since": None}, False
    since = now if kept["since"] is None else kept["since"]
    kept = {**kept, "since": since}
    last = kept["restarted_at"]
    due = now - since >= STUCK_RESTART and (last is None or now - last >= stuck_wait(kept["restarts"]))
    if due:
        kept = {**kept, "since": None, "restarted_at": now, "restarts": kept["restarts"] + 1}
    return kept, due


def bar_unverified(kept, now):
    """Missing readings are uncertainty, never proof that progress stalled."""
    since = kept.get("unreadable_since")
    return since is not None and now - since >= REMIND_EVERY


def counters(memory, wall):
    """The state details' counters; next_attempt: each kind backing off,
    {repair (its name, a status text), failures, next (Unix time of its next
    attempt allowed)}."""
    return {"looks": memory["looks"], "bad_in_a_row": memory["streak"], "alerts": memory["alerts"],
            "active_incidents": len(memory.get("incidents", {})),
            "next_attempt": {kind: {"repair": REPAIR_NAMES[kind], "failures": state["failures"],
                                    "next": state["next"]} for kind, state in memory["backoff"].items()}}


def profile(loadout, stage18, mode="mpw18", park=False):
    """The selected mode's profile: mode (mpw18, mpw4 or mine), its stage
    (stage18: the mode's stage, None for the mine) and its loadout, as the
    engraving feature keeps it per mode (its api loadout(mode): {preset:
    "I"-"V", the Battle settings preset; soul_weapon: {id, variant}}, or
    None); park: it parks on the Soul Weapon screen (park_wanted). The soul
    weapon waits for phase 3 (the panels that show it are not mapped yet).
    The engraving's placement is the engraving's."""
    loadout = loadout if isinstance(loadout, dict) else {}
    preset = loadout.get("preset")
    weapon = loadout.get("soul_weapon")
    weapon_id = weapon.get("id") if isinstance(weapon, dict) else None
    variant = weapon.get("variant") if isinstance(weapon, dict) else None
    return {
        "mode": mode,
        "park": bool(park) and mode in ("mpw18", "mpw4", "soul"),
        "stage": stage18 if isinstance(stage18, int) and not isinstance(stage18, bool) and stage18 > 0 else None,
        "preset": preset if preset in ("I", "II", "III", "IV", "V") else None,
        "soul_weapon": ({"id": weapon_id, "variant": variant if isinstance(variant, str) else None}
                        if isinstance(weapon_id, int) and not isinstance(weapon_id, bool) else None),
    }
