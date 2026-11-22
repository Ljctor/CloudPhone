"""Autonomous resource visits: eligibility, required evidence and bounds.
No game input or runtime guesses. Geometry stays in navigation.json.
"""
import json
from pathlib import Path

HOLDER = "resource_refresh"
MODES = ("mpw18", "mpw4", "soul")
EVERY = 300
POLL = 2
WAIT = 4
FRAME_POLL = .25
DEADLINE = 60
MOST_SCROLLS = 4
BOOTSTRAP_GAP = 10
CUBE_READ_WAIT = 8
CUBE_READ_POLL = .75
RETURN_RESERVE = 15
# How long the return to the parking screen may take, from when it starts
# (even past DEADLINE): four looks and two taps at a slow frame rate.
RETURN_GRACE = 60
REQUIRED_SCREENS = ("battle", "equipment_weapon", "equipment_accessories", "weapon_detail", "soul_weapon")
MOVES = {"battle": ("menu_equipment",),
         "equipment_weapon": ("inspect_weapon", "scroll", "accessories", "soul_weapon", "close_tab"),
         "equipment_accessories": ("weapon", "scroll"), "weapon_detail": ("close",), "soul_weapon": ("close",)}


def eligible(mode, enabled, recovery=None, *, supervised=False, in_visit=False):
    # Optional information gathering must not take the shared lease ahead of
    # a failed/incomplete farming setup. Old engraving history is insufficient
    # after relaunch; only the active farming state permits an automatic tour.
    stable = mode.get("mode") in MODES and mode.get("state") == "farming"
    checklist = mode.get('setup_checklist') or {}
    if checklist.get('total') and checklist.get('done', 0) < checklist['total']:
        # A visit starts only from a fully verified setup. Its own route
        # deliberately leaves the idle screen, invalidating parking/final
        # presentation evidence. Keep checking every other setup requirement;
        # neither a blocked row nor absent detailed evidence grants a visit.
        items = checklist.get('items') or []
        route_only = (in_visit and bool(items)
                      and all(row.get('state') in ('done', 'skipped')
                              or row.get('id') in ('park', 'final') and row.get('state') == 'pending'
                              for row in items))
        if not route_only:
            stable = False
    supervised_agent = (supervised and mode.get("mode") == "agent"
                        and mode.get("state") in ("free", "farming"))
    return bool(enabled and mode.get("configured") is True and (stable or supervised_agent)
                and not mode.get("setup") and not mode.get("hold")
                and not mode.get("setup_blocker_t")
                and not (recovery or {}).get("required"))


def missing(screens, navigation, equipment):
    absent = [name for name in REQUIRED_SCREENS
              if screens.REGISTRY.get(name, {}).get("status") != "registered"
              or not screens.REGISTRY[name].get("fixtures")]
    for screen, names in MOVES.items():
        moves = navigation.connections(screen)
        for name in names:
            if not any(move.get("id") == name and not move.get("forbidden") for move in moves):
                absent.append(f"{screen}/{name}")
    if not getattr(equipment, "INSPECT_LEARNED", False) or not callable(getattr(equipment, "inspect_weapon_safe", None)):
        absent.append("inspect_weapon_safe")
    if not getattr(equipment, "SCROLL_LEARNED", False) or not callable(getattr(equipment, "scroll_safe", None)):
        absent.append("equipment_scroll_safe")
    for screen in ("equipment_weapon", "equipment_accessories"):
        if not any(area.get("measured") and area.get("move") == f"{screen}/scroll"
                   for area in screens.TREE.get(screen, {}).get("scroll", ())):
            absent.append(f"{screen}/scroll_geometry")
    return absent

# Extend this catalogue only when an exact reader and its return route have
# real calibration evidence. Pending entries never become navigation requests.
CATALOG = json.loads((Path(__file__).resolve().parent.parent / 'resources.json').read_text())
RESOURCE_FIELDS = tuple(row['field'] for row in CATALOG if not row['pending'] and row.get('refresh_route', True))
EXTRA_FIELDS = ('weapon_l3', 'accessory_l3')
READERS = ('gold', 'currencies', 'cubes', 'equipment_l3', 'souls')
TOP_FIELDS = ('gold', 'emerald', 'diamond')
SOUL_FIELDS = ('soul_green', 'soul_blue', 'soul_red', 'soul_white')


def priority(facts, read):
    """Never observed first, then unverified, then oldest acquisition time."""
    fields = (*RESOURCE_FIELDS, *EXTRA_FIELDS)
    def key(field):
        fact = facts.get(field) or {}
        seen = fact.get('seen') if fact.get('value') is not None else read.get(field)
        return (0 if seen is None else 1 if fact.get('verified') is False else 2,
                float('-inf') if seen is None else seen, fields.index(field))
    return sorted((*RESOURCE_FIELDS, *EXTRA_FIELDS), key=key)


def unsupported():
    return [{'field': row['field'],
             'reason': 'reader_not_calibrated' if row['pending'] else 'route_not_supervised',
             'navigation_allowed': False}
            for row in CATALOG if row['pending'] or not row.get('refresh_route', True)]
