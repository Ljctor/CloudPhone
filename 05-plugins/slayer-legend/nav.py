"""The game's navigation graph (navigation.json) and the guard every action
of the plugin goes through.

Each screen lists every known way out of it, allowed or forbidden. Before
an action, the caller names the screen it recognised and the move it
wants; guard() refuses unless that move is an allowed move of that screen,
the point is where the move says, and no forbidden move of that screen
covers the point. Deterministic: no guessing, refused by default.

A move may need what the fresh capture showed (`needs`, checked against
the caller's seen): the Soul Weapon list's moves avoid its orange tags
(off_tags: seen["tags"], boxes), and its Equip needs the one tag read
"Equip" (tag), the point on it (on_tag: seen["tag_box"]) and the card's
name read as the target (selected_is_target: seen["selected"] ==
seen["target"]). A forbidden move with `on_tag` covers seen["tag_box"]
while seen["tag"] reads that text (Unequip): refused whatever the move.
"""

import json
import os

with open(os.path.join(os.path.dirname(__file__), "navigation.json"), encoding="utf-8") as _f:
    GRAPH = json.load(_f)
SCREENS = GRAPH["screens"]
TOLERANCE = GRAPH["tolerance"]


def _covers(move, x, y):
    """Whether the move's place covers the point (a forbidden move with no
    place, an Android key, covers nothing)."""
    if "area" in move:
        left, top, right, bottom = move["area"]
        return left <= x <= right and top <= y <= bottom
    point = move.get("tap") or move.get("hold")
    if point:
        return abs(point[0] - x) <= TOLERANCE and abs(point[1] - y) <= TOLERANCE
    if "swipe" in move:
        x1, y1, x2, y2 = move["swipe"]
        return abs(x1 - x) <= TOLERANCE and min(y1, y2) - TOLERANCE <= y <= max(y1, y2) + TOLERANCE
    return False


def connections(screen):
    """Every move out of a screen: [{id, to, label, forbidden, reason, …}]."""
    return SCREENS.get(screen, {}).get("moves", [])


def move_contains(screen, move_id, point):
    """Pure geometry from navigation.json; grants no permission or lease.

    Used for a preview drag's endpoint as well as its separately guarded
    start. Missing geometry fails closed; no clamping or tolerance added.
    """
    move = next((item for item in connections(screen) if item["id"] == move_id), None)
    return bool(move and not move.get("forbidden") and _covers(move, *point)
                and not any(other.get("forbidden") and _covers(other, *point)
                            for other in connections(screen)))


def _inside(box, x, y):
    return bool(box) and box[0] <= x <= box[2] and box[1] <= y <= box[3]


def _needs(screen, move, x, y, seen):
    """Why the move's needs are not met by seen (None: met)."""
    needs = move.get("needs")
    if not needs:
        return None
    where = f"{screen}/{move['id']}"
    if not isinstance(seen, dict):
        return f"{where} needs what the fresh capture shows (seen)"
    if needs.get("configured_preset"):
        numerals = ("I", "II", "III", "IV", "V")
        target, selected = seen.get("configured_preset"), seen.get("selected_preset")
        if not seen.get("settings_open") or target not in numerals or selected not in numerals or target == selected:
            return f"{where} needs fresh Battle settings and a different readable configured preset"
        point = ((.17, .32, .50, .66, .83)[numerals.index(target)], .305)
        if abs(x - point[0]) > .01 or abs(y - point[1]) > .01:
            return f"{where} must tap only the configured preset {target}"
    if needs.get("required_screen") and (seen.get("look") or {}).get("screen") != needs["required_screen"]:
        return f"{where} needs the freshly recognised screen {needs['required_screen']!r}"
    if needs.get("reduced_battle"):
        look = seen.get("look") or {}
        overlays = set(look.get("overlays") or [])
        # A specifically recognised matching panel is stronger evidence than
        # the generic panel overlay. Other panel identities still conflict.
        panel_names = {"panel", "equipment_weapon", screen}
        if (look.get("screen") != "battle" or look.get("plain") is not False
                or not overlays.intersection(panel_names)
                or overlays.difference(panel_names | {"better_weapon_toast"})
                or seen.get("combat_visible") is not True):
            return f"{where} needs a fresh reduced battle with uncovered central combat"
    if "active_tab" in needs and seen.get("active_tab") != needs["active_tab"]:
        return f"{where} needs the freshly active bottom tab {needs['active_tab']!r}"
    if needs.get("required_overlay") and needs["required_overlay"] not in (seen.get("look") or {}).get("overlays", ()):
        return f"{where} needs the freshly recognised overlay {needs['required_overlay']!r}"
    if "tag" in needs and seen.get("tag") != needs["tag"]:
        return f"{where} needs the tag read {needs['tag']!r}, not {seen.get('tag')!r}"
    if needs.get("selected_is_target") and (not seen.get("selected") or seen.get("selected") != seen.get("target")):
        return f"{where} needs the selected weapon read as the target ({seen.get('selected')!r}, {seen.get('target')!r})"
    if needs.get("on_tag") and not _inside(seen.get("tag_box"), x, y):
        return f"{where}: ({x}, {y}) is not on the tag read"
    if needs.get("off_tags") and any(_inside(box, x, y) for box in seen.get("tags") or []):
        return f"{where}: ({x}, {y}) is on a tag"
    return None


def validate(screen, move_id, x=None, y=None, kind="tap", verified=False, seen=None):
    """None when the action may be done, else why not. x and y are where it
    lands (fractions); kind is tap, hold, swipe (x, y: its start) or key.
    verified says the caller checked the move's precondition, if it has one;
    seen, what the fresh capture showed, for the moves that need it."""
    if screen not in SCREENS:
        return f"unknown screen {screen!r}"
    moves = connections(screen)
    move = next((m for m in moves if m["id"] == move_id), None)
    if move is None:
        return f"{screen}: no move {move_id!r}"
    if move.get("forbidden"):
        return f"{screen}/{move_id} is forbidden: {move.get('reason')}"
    # A move over an area is a tap unless it says (kind: a drag from it).
    expected = move.get("kind") or (
        "key" if "key" in move else "swipe" if "swipe" in move else "hold" if "hold" in move else "tap")
    if kind != expected:
        return f"{screen}/{move_id} is a {expected}, not a {kind}"
    if move.get("precondition") and not verified:
        return f"{screen}/{move_id} needs a check first: {move['precondition']}"
    if kind == "key":
        return None
    if x is None or y is None or not _covers(move, x, y):
        return f"{screen}/{move_id}: ({x}, {y}) is not where this move is"
    for other in moves:
        if other.get("forbidden") and _covers(other, x, y):
            return f"{screen}/{move_id}: ({x:.3f}, {y:.3f}) is on forbidden {other['id']} ({other.get('reason')})"
        if other.get("forbidden") and other.get("on_tag") and isinstance(seen, dict) \
                and seen.get("tag") == other["on_tag"] and _inside(seen.get("tag_box"), x, y):
            return (f"{screen}/{move_id}: ({x:.3f}, {y:.3f}) is on the tag read {other['on_tag']}: "
                    f"forbidden {other['id']} ({other.get('reason')})")
    return _needs(screen, move, x, y, seen)


ENGRAVING_ACTIONS = frozenset({
    ("soul_weapon_engraving", "lock"),
    ("soul_weapon_engraving_piece", "padlock"),
    ("soul_weapon_engraving_preview", "rotate"),
    ("soul_weapon_engraving_preview", "confirm"),
})


SOUL_WEAPON_ACTIONS = frozenset({("soul_weapon", "equip")})
PRESET_ACTIONS = frozenset({("battle_settings", "preset")})
# The Mini-jeu mode (the user, 2026-11-30): free Start/Confirm and the answers.
MINIGAME_ACTIONS = frozenset({("minigame", "start"), ("minigame", "confirm"), ("minigame", "quit")}
                             | {("minigame", f"element_{e}") for e in ("water", "earth", "fire", "wind")})
# The Miho-Lictor gold bond (the user, 2026-12-09): a slot, a gold skill's
# cell, Select. The minus badge stays forbidden.
BOND_ACTIONS = frozenset({("bond_pair", "slot_top"), ("bond_pair", "slot_bottom"),
                          ("bond_picker", "choose"), ("bond_picker", "select")})

def action_allowed(screen, move_id):
    """Policy preflight only; never substitutes for guard's fresh geometry."""
    move = next((item for item in connections(screen) if item["id"] == move_id), None)
    return bool(move and not move.get("forbidden")
                and (move.get("semantic_kind") in ("navigation", "draggable")
                     or (move.get("semantic_kind") == "action"
                         and (screen, move_id) in ENGRAVING_ACTIONS | SOUL_WEAPON_ACTIONS | PRESET_ACTIONS | MINIGAME_ACTIONS | BOND_ACTIONS)))


def guard(screen, move_id, x=None, y=None, kind="tap", verified=False, seen=None):
    """Validate calibrated navigation, then enforce the user's action pause.

    Only the four engraving finishing actions and the configured Soul Weapon
    Equip and configured Battle settings preset actions are exempt from the action pause.
    Their calibrated preconditions and geometry still pass through validate().
    Pink draggables retain all existing shape, identity and forbidden checks;
    debug annotations never grant permission to an unknown move.
    """
    refusal = validate(screen, move_id, x, y, kind, verified, seen)
    if refusal:
        return refusal
    move = next(item for item in connections(screen) if item["id"] == move_id)
    if move.get("semantic_kind") not in ("navigation", "action", "draggable"):
        return f"{screen}/{move_id} is forbidden: move semantics are not classified"
    if not action_allowed(screen, move_id):
        return f"{screen}/{move_id} is forbidden: action buttons are paused by the user"
    return None


def check():
    """Problems in the graph: moves to unknown screens, forbidden moves
    without a reason, allowed moves whose place touches a forbidden one."""
    problems = []
    for name, screen in SCREENS.items():
        for move in screen["moves"]:
            if move["to"] not in SCREENS:
                problems.append(f"{name}/{move['id']}: goes to unknown {move['to']!r}")
            if move.get("forbidden") and not move.get("reason"):
                problems.append(f"{name}/{move['id']}: forbidden without a reason")
            if move.get("forbidden") or "key" in move:
                continue
            point = move.get("tap") or move.get("hold") or (move["swipe"][:2] if "swipe" in move else None)
            kind = "swipe" if "swipe" in move else "hold" if "hold" in move else "tap"
            # A move that needs a reading is checked with one that meets it.
            needs = move.get("needs") or {}
            seen = {"tags": [], "tag": needs.get("tag"), "selected": "target", "target": "target",
                    "active_tab": needs.get("active_tab"),
                    "tag_box": [point[0] - 0.01, point[1] - 0.01, point[0] + 0.01, point[1] + 0.01]} if point else None
            if point and needs.get("configured_preset"):
                point = (.66, .305)
                seen.update(settings_open=True, configured_preset="IV", selected_preset="III")
            if point and needs.get("required_screen"):
                seen.update(look={"screen": needs["required_screen"], "overlays": []})
            if point and needs.get("required_overlay") and not needs.get("reduced_battle"):
                seen.update(look={"screen": "battle", "overlays": ["panel", needs["required_overlay"]]})
            if point and needs.get("reduced_battle"):
                overlays = ["panel"] + ([needs["required_overlay"]] if needs.get("required_overlay") else [])
                seen.update(look={"screen": "battle", "plain": False, "overlays": overlays}, combat_visible=True)
            why = point and validate(name, move["id"], point[0], point[1], kind, verified=True, seen=seen)
            if why:
                problems.append(f"{name}/{move['id']}: {why}")
    return problems


def preconditions():
    """Every move the guard lets through only once its precondition was
    checked: [(screen, move id, precondition)]."""
    return [(name, move["id"], move["precondition"])
            for name, screen in SCREENS.items() for move in screen["moves"] if move.get("precondition")]
