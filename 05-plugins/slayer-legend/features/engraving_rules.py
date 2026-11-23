"""Soul Weapon engraving: the weapons' patterns and the variants that fill
them (engravings.json), the pieces a variant needs and whether the user has
them, piece rotations, the gold layout and placement checks. Pure, stdlib
only; the one read is load()'s of engravings.json, which pattern_for does
when it is given no table.

A cell is [row, col], row 0 at the top and col 0 on the left. A shape is a
list of cells (engravings.json "shapes": L, J, T, O, I, S, Z, all of 4
cells). A rotation r turns a shape r quarter turns clockwise (r is 0 to 3);
a piece is never mirrored (L and J are two shapes). Whether the game turns
pieces is engravings.json's "rotation" ("per-piece": each piece keeps
the orientation it dropped with, see per_piece()). A placed piece
is (shape, rotation, anchor): the rotated shape moved so that its bounding
box's top-left cell is on anchor.

A variant is one complete filling of a weapon's pattern from the user's
sheet ("Atk", "Balanced", "Crit"), its pieces listed with their cells; it
is the plan, nothing is searched at run time. Two gold variants are
computed when engravings.json is built: "Gold-maxed", the most 1x4 bars
(the I shape, which gives gold) the pattern holds, the rest left empty
(gold()); "Gold-balanced", as many bars with the rest filled by other
pieces (gold_balanced()).
"""

import difflib
import json
import os

DATA = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "engravings.json")
GOLD_MAXED = "Gold-maxed"
GOLD_BALANCED = "Gold-balanced"


class UnknownWeapon(KeyError):
    def __str__(self):
        return self.args[0]


def t(template, **params):
    """A status text (features/texts.py)."""
    return {"template": template, "params": params}


def normal(cells):
    """The cells moved so their bounding box starts at [0, 0], sorted."""
    cells = [tuple(cell) for cell in cells]
    top = min(row for row, _ in cells)
    left = min(col for _, col in cells)
    return sorted([row - top, col - left] for row, col in cells)


def rotations(shape):
    """The shape turned 0, 1, 2 and 3 quarter turns clockwise, each
    normalised (some are equal: the square has one distinct rotation, the
    line and the squiggles two)."""
    turns = [normal(shape)]
    for _ in range(3):
        # A quarter turn clockwise: [row, col] goes to [col, -row].
        turns.append(normal([col, -row] for row, col in turns[-1]))
    return turns


def placed(shape, rotation, anchor):
    """The cells a piece covers: shape turned rotation times, its top-left on anchor."""
    return [[row + anchor[0], col + anchor[1]] for row, col in rotations(shape)[rotation % 4]]


def identify(cells, shapes):
    """(shape name, rotation) of a piece's cells: the shape and lowest
    rotation that give them, or None."""
    wanted = normal(cells)
    for name, shape in shapes.items():
        for rotation, turned in enumerate(rotations(shape["cells"] if isinstance(shape, dict) else shape)):
            if turned == wanted:
                return name, rotation
    return None


def solve(weapon_cells, pieces, rotate=True):
    """Some of pieces (shapes, in inventory order) covering every cell of
    weapon_cells exactly once: [{piece_index, rotation, anchor}] sorted by
    piece_index, or None. Exhaustive and deterministic: the first empty
    cell (top to bottom, then left to right) is covered first, by the first
    piece in order that fits there, with its lowest rotation (rotation 0
    only when rotate is False); a piece of a shape already tried on that
    cell is not tried again. Used when engravings.json is built (the
    tileable flags), never at run time."""
    target = {tuple(cell) for cell in weapon_cells}
    order = sorted(target)
    options = []
    for shape in pieces:
        seen, turns = set(), []
        for rotation, cells in enumerate(rotations(shape)[:4 if rotate else 1]):
            key = tuple(map(tuple, cells))
            if key not in seen:
                seen.add(key)
                turns.append((rotation, cells, min(map(tuple, cells))))
        options.append(turns)
    shapes = [tuple(map(tuple, normal(shape))) for shape in pieces]
    used = [False] * len(pieces)
    filled, chosen = set(), []

    def search():
        cell = next((c for c in order if c not in filled), None)
        if cell is None:
            return True
        tried = set()
        for index, turns in enumerate(options):
            if used[index] or shapes[index] in tried:
                continue
            tried.add(shapes[index])
            for rotation, cells, first in turns:
                anchor = (cell[0] - first[0], cell[1] - first[1])
                covered = [(row + anchor[0], col + anchor[1]) for row, col in cells]
                if all(c in target and c not in filled for c in covered):
                    used[index] = True
                    filled.update(covered)
                    chosen.append({"piece_index": index, "rotation": rotation, "anchor": list(anchor)})
                    if search():
                        return True
                    chosen.pop()
                    filled.difference_update(covered)
                    used[index] = False
        return False

    if not search():
        return None
    return sorted(chosen, key=lambda move: move["piece_index"])


def tiling(weapon_cells, shapes, rotate=True):
    """solve() with as many of each shape as the pattern could need: an
    exact fill from some multiset of the shapes, or None."""
    count = len(weapon_cells) // min(len(shape) for shape in shapes) if shapes else 0
    return solve(weapon_cells, [shape for shape in shapes for _ in range(count)], rotate)


STEPS = {0: (1, 0), 1: (0, 1)}  # the I shape's two orientations: vertical (unturned), horizontal


def bar_turns(rotate, bars=None):
    """The bar orientations allowed: bars if given, else both with rotate
    and vertical only without."""
    return tuple(bars) if bars is not None else ((0, 1) if rotate else (0,))


def gold(weapon_cells, rotate=True, bars=None):
    """The most 1x4 bars that fit in the pattern without overlap: {count,
    bars: [cells of each bar]}. Vertical bars are the I shape unturned;
    horizontal ones need rotation (rotate); bars, if given, the orientations
    allowed (0 vertical, 1 horizontal) whatever rotate says. Exact (every packing is looked
    at); of the packings with the most bars, the one whose sorted list of
    bars (each bar's cells sorted) is lexicographically smallest."""
    target = {tuple(cell) for cell in weapon_cells}
    steps = [STEPS[turn] for turn in bar_turns(rotate, bars)]
    bars = []
    for row, col in sorted(target):
        for step in steps:
            bar = [(row + step[0] * k, col + step[1] * k) for k in range(4)]
            if all(cell in target for cell in bar):
                bars.append(bar)
    bars.sort()
    best = {"count": 0, "bars": []}
    taken = set()
    chosen = []

    def search(start):
        if len(chosen) + (len(target) - len(taken)) // 4 < best["count"]:
            return
        key = sorted(chosen)
        if len(chosen) > best["count"] or (len(chosen) == best["count"] and key < best["bars"]):
            best.update(count=len(chosen), bars=key)
        for index in range(start, len(bars)):
            bar = bars[index]
            if not any(cell in taken for cell in bar):
                taken.update(bar)
                chosen.append(bar)
                search(index + 1)
                chosen.pop()
                taken.difference_update(bar)

    search(0)
    return {"count": best["count"], "bars": [[list(cell) for cell in bar] for bar in best["bars"]]}


def bar_packings(target, count, rotate, turns=None):
    """Every set of count non-overlapping 1x4 bars in target (a set of
    (row, col)), each a sorted list of bars; turns: as gold()'s bars."""
    bars = sorted([(row + step[0] * k, col + step[1] * k) for k in range(4)]
                  for row, col in target for step in (STEPS[turn] for turn in bar_turns(rotate, turns))
                  if all((row + step[0] * k, col + step[1] * k) in target for k in range(4)))
    taken, chosen = set(), []

    def search(start):
        if len(chosen) == count:
            yield list(chosen)
            return
        for index in range(start, len(bars)):
            bar = bars[index]
            if not taken.intersection(bar):
                taken.update(bar)
                chosen.append(bar)
                yield from search(index + 1)
                chosen.pop()
                taken.difference_update(bar)

    yield from search(0)


def tilings(cells, shapes, rotate, only=None):
    """Every exact fill of cells (a set of (row, col)) by pieces of shapes
    ({name: cells}, as many of each as wanted): lists of (shape, rotation,
    sorted cells). rotate False: rotation 0 only; only: {shape: the
    rotations allowed} for some shapes, whatever rotate says."""
    orients = []
    for name, shape in shapes.items():
        seen = set()
        allowed = only[name] if only and name in only else range(4 if rotate else 1)
        for rotation, turned in enumerate(rotations(shape)):
            key = tuple(map(tuple, turned))
            if rotation in allowed and key not in seen:
                seen.add(key)
                orients.append((name, rotation, key, min(key)))
    free = set(cells)
    chosen = []

    def search():
        if not free:
            yield list(chosen)
            return
        cell = min(free)
        for name, rotation, key, first in orients:
            covered = [(row + cell[0] - first[0], col + cell[1] - first[1]) for row, col in key]
            if all(c in free for c in covered):
                free.difference_update(covered)
                chosen.append((name, rotation, sorted(covered)))
                yield from search()
                chosen.pop()
                free.update(covered)

    yield from search()


def gold_balanced(weapon_cells, shapes, prefer, rotate=True, bars=None):
    """A complete filling of the pattern with as many bars as a complete
    filling can hold: {bars, max, pieces: [{shape, rotation, cells}]}
    sorted by cells, or None when no complete filling exists (without
    rotation, for many patterns). bars: the bars in it; max: the most bars
    that fit when cells may stay empty (gold()), which a complete filling
    may not reach. Of the fillings with that many bars, the one whose
    other pieces are closest to prefer ({shape: count}, the sheet's
    Balanced variant): the most pieces in common, then the
    lexicographically smallest sorted list of every piece's cells. bars:
    as gold()'s, for every I piece of the filling. Exact; run when
    engravings.json is built."""
    target = {tuple(cell) for cell in weapon_cells}
    shapes = {name: (shape["cells"] if isinstance(shape, dict) else shape) for name, shape in shapes.items()}
    most = gold(weapon_cells, rotate, bars)["count"]
    only = {"I": bar_turns(rotate, bars)}
    for count in range(most, -1, -1):
        best = None
        for packing in bar_packings(target, count, rotate, bars):
            rest = target.difference(cell for bar in packing for cell in bar)
            for fill in tilings(rest, shapes, rotate, only):
                have = {}
                for name, _, _ in fill:
                    have[name] = have.get(name, 0) + 1
                common = sum(min(n, prefer.get(name, 0)) for name, n in have.items())
                pieces = sorted([("I", 0 if bar[0][1] == bar[1][1] else 1, bar) for bar in packing] + fill,
                                key=lambda piece: piece[2])
                key = (-common, [piece[2] for piece in pieces])
                if best is None or key < best[0]:
                    best = (key, pieces)
        if best:
            return {"bars": count, "max": most,
                    "pieces": [{"shape": name, "rotation": rotation, "cells": [list(c) for c in cells]}
                               for name, rotation, cells in best[1]]}
    return None


def gold_frontier(weapon_cells):
    """The bar layouts no other beats in both orientations at once: [{vertical,
    horizontal, bars}], most vertical bars first; of the packings with the
    same counts, the lexicographically smallest sorted list of bars. Any
    packing has at most as many bars of each orientation as one of these,
    so the best gold layout for any number of owned bars of each
    orientation is one of them, trimmed (fit_gold_maxed). Exact; run when
    engravings.json is built."""
    target = {tuple(cell) for cell in weapon_cells}
    best = {}
    for count in range(gold(weapon_cells)["count"] + 1):
        for packing in bar_packings(target, count, True):
            vertical = sum(1 for bar in packing if bar[0][1] == bar[1][1])
            key = (vertical, count - vertical)
            if key not in best or packing < best[key]:
                best[key] = packing
    kept = [key for key in best if not any(o != key and o[0] >= key[0] and o[1] >= key[1] for o in best)]
    return [{"vertical": v, "horizontal": h, "bars": [[list(cell) for cell in bar] for bar in best[(v, h)]]}
            for v, h in sorted(kept, reverse=True)]


def check(weapon_cells, placed_cells):
    """What a placement still lacks and what is wrong with it.
    placed_cells: one list of cells per piece placed. Answers {missing:
    pattern cells no piece covers, outside: covered cells not in the
    pattern, overlap: cells two pieces cover, complete: every pattern cell
    covered once and nothing else}; each list sorted, without repeats."""
    target = {tuple(cell) for cell in weapon_cells}
    count = {}
    for cells in placed_cells:
        for cell in {tuple(c) for c in cells}:
            count[cell] = count.get(cell, 0) + 1
    missing = sorted(target - count.keys())
    outside = sorted(count.keys() - target)
    overlap = sorted(cell for cell, n in count.items() if n > 1)
    return {"missing": [list(c) for c in missing], "outside": [list(c) for c in outside],
            "overlap": [list(c) for c in overlap], "complete": not (missing or outside or overlap)}


PER_PIECE = "per-piece"


def rotation_allowed(table):
    """Whether pieces may be turned: only once the game is known to turn
    them (engravings.json "rotation": true)."""
    return table.get("rotation") is True


def per_piece(table):
    """Whether a piece's orientation is its own, fixed when it drops, not
    chosen when placing it (engravings.json "rotation": "per-piece"; seen
    in game, not confirmed). The inventory is then counted by shape and
    orientation (needed(variant, shapes))."""
    return table.get("rotation") == PER_PIECE


def any_orientation(table):
    """Whether layouts may hold pieces in any orientation: when the game
    turns them, or when pieces drop in every orientation."""
    return rotation_allowed(table) or per_piece(table)


def variants(entry, rotate=False):
    """The weapon's variants by name: the sheet's, then "Gold-maxed" and
    "Gold-balanced" (with rotate, horizontal bars too; else vertical bars
    only, and Gold-balanced only when the rest fills without rotation).
    Each {name, pieces: [{shape, rotation, cells, colour}], placeable};
    colour is the sheet's label for the piece (None for the gold ones);
    placeable is False for a variant that turns pieces while rotate is
    False (listed, not placed). Gold-maxed leaves cells empty; bars: how
    many bars a gold variant holds."""
    out = {variant["name"]: dict(variant) for variant in entry.get("variants", [])}
    layout = (entry.get("gold") or {}).get("with_rotation" if rotate else "without_rotation")
    if layout:
        out[GOLD_MAXED] = {"name": GOLD_MAXED, "computed": "gold-maxed", "bars": layout["count"],
                           "pieces": [{"shape": "I", "rotation": 0 if bar[0][1] == bar[1][1] else 1,
                                       "cells": bar, "colour": None} for bar in layout["bars"]]}
        balanced = layout.get("balanced")
        if balanced:
            out[GOLD_BALANCED] = {"name": GOLD_BALANCED, "computed": "gold-balanced", "bars": balanced["bars"],
                                  "pieces": [dict(piece, colour=None) for piece in balanced["pieces"]]}
    for variant in out.values():
        variant["placeable"] = rotate or not needs_rotation(variant)
    return out


def orientation(shape, rotation):
    """A rotation's orientation: the lowest rotation giving the same cells
    (the square has one, the line and the squiggles two, L, J, T four)."""
    turns = rotations(shape)
    return turns.index(turns[rotation % 4])


def piece_key(name, rotation, shapes):
    """The inventory key of an oriented piece: "L:1" (shape, orientation)."""
    shape = shapes[name]
    return f"{name}:{orientation(shape['cells'] if isinstance(shape, dict) else shape, rotation)}"


def needed(variant, shapes=None):
    """The pieces a variant needs: {shape: how many}, shapes sorted; a
    piece's rotation is where it goes, not what it is. With shapes (the
    table's, per_piece), by oriented piece instead: {"L:1": how many}."""
    count = {}
    for piece in variant["pieces"]:
        key = piece_key(piece["shape"], piece["rotation"], shapes) if shapes else piece["shape"]
        count[key] = count.get(key, 0) + 1
    return dict(sorted(count.items()))


def feasible(need, available):
    """(ok, missing): whether the pieces available (read off the engraving
    screen; {shape: count}, or {"L:1": count} per_piece, as need's keys)
    cover what is needed, and {key: how many short} when not."""
    missing = {shape: count - available.get(shape, 0) for shape, count in sorted(need.items())
               if count > available.get(shape, 0)}
    return not missing, missing


def needs_rotation(variant):
    """Whether a variant turns any piece (then it cannot be placed if the
    game does not rotate pieces)."""
    return any(piece["rotation"] for piece in variant["pieces"])


def fit_gold_maxed(entry, owned):
    """Gold-maxed for the bars owned, per_piece: owned {"I:0": vertical
    bars, "I:1": horizontal ones}. Of the frontier's layouts
    (gold.per_piece.frontier), the one keeping the most bars once each
    orientation is cut to what is owned (the first such), cut so: a
    variant as variants() gives, or None without a pattern. No search."""
    frontier = ((entry.get("gold") or {}).get("per_piece") or {}).get("frontier")
    if not frontier:
        return None
    have = (owned.get("I:0", 0), owned.get("I:1", 0))
    kept = lambda layout: min(layout["vertical"], have[0]) + min(layout["horizontal"], have[1])
    layout = max(frontier, key=kept)  # max keeps the first of equals
    left, pieces = list(have), []
    for bar in layout["bars"]:
        turn = 0 if bar[0][1] == bar[1][1] else 1
        if left[turn]:
            left[turn] -= 1
            pieces.append({"shape": "I", "rotation": turn, "cells": bar, "colour": None})
    return {"name": GOLD_MAXED, "computed": "gold-maxed", "bars": len(pieces), "pieces": pieces, "placeable": True}


def fit_gold_balanced(entry, owned, shapes):
    """Gold-balanced for the oriented pieces owned, per_piece: of the
    complete fillings kept when engravings.json was built
    (gold.per_piece.balanced: bars of either orientation, vertical only,
    horizontal only; most bars first), the first the pieces owned cover.
    (variant, missing): missing {} when it is covered; else the first
    filling and what it lacks (the alert). (None, {}) without one."""
    fillings = ((entry.get("gold") or {}).get("per_piece") or {}).get("balanced") or []
    best = None
    for filling in fillings:
        variant = {"name": GOLD_BALANCED, "computed": "gold-balanced", "bars": filling["bars"],
                   "pieces": [dict(piece, colour=None) for piece in filling["pieces"]], "placeable": True}
        ok, missing = feasible(needed(variant, shapes), owned)
        if ok:
            return variant, {}
        best = best or (variant, missing)
    return best or (None, {})


def missing_alert(weapon, variant, missing, shapes):
    """The phone alert (English) when pieces are missing: nothing is placed. missing:
    by shape, or by oriented piece ("L:1") per_piece."""
    def piece(key):
        shape, _, turn = key.partition(":")
        return f"{shapes[shape]['name']} ({shape}{', orientation ' + turn if turn else ''})"
    what = ", ".join(f"{count} × {piece(key)}" for key, count in sorted(missing.items()))
    return f"Engraving of {weapon} ({variant}): missing {what}. Nothing was placed."


def load(path=DATA):
    with open(path, encoding="utf-8") as f:
        return json.load(f)


def fold(text):
    return "".join(ch for ch in str(text).lower() if ch.isalnum())


def pattern_for(name, table=None):
    """The weapon's entry of engravings.json by its name: exact, then
    ignoring case, spaces and hyphens, then by an alias (an older or the
    wiki's name). UnknownWeapon for a name it does not have, or one that
    two weapons share (then the error gives their ids). table: the file
    already read (read here when None). An entry may have no pattern:
    "grid" None (no engraving)."""
    weapons = (table if table is not None else load())["weapons"]
    for test in (lambda entry: entry["name"] == name,
                 lambda entry: fold(entry["name"]) == fold(name),
                 lambda entry: any(fold(alias) == fold(name) for alias in entry.get("aliases", []))):
        found = [entry for entry in weapons if test(entry)]
        if len(found) > 1:
            raise UnknownWeapon(f"Soul weapon name {name!r} is shared by ids "
                                f"{', '.join(str(entry['id']) for entry in found)}: ask by id")
        if found:
            return found[0]
    near = difflib.get_close_matches(str(name), [entry["name"] for entry in weapons], n=3)
    raise UnknownWeapon(f"Unknown soul weapon {name!r}"
                        + (f"; did you mean {', '.join(near)}?" if near else f" ({len(weapons)} weapons known)"))


def weapon_by_id(weapon_id, table):
    """The weapon's entry by its stable id, or None."""
    return next((entry for entry in table["weapons"] if entry["id"] == weapon_id), None)


def automation(weapon_id, table, rotate=False, variant=None, *, calibrated_shapes=None):
    """Static executor applicability only; never proof of owned pieces,
    equipment, calibrated readings, switch authorization or final locks.
    variant=None describes the weapon, a supplied name describes its recipe.
    The current engraving executor reads and places only 5x5 grids.
    """
    def result(code, reason=None):
        return {"supported": code == "supported", "code": code, "reason_t": reason,
                "scope": "static", "runtime_verified": False}

    if weapon_id is None:
        return result("not_selected")
    entry = weapon_by_id(weapon_id, table) if isinstance(weapon_id, int) and not isinstance(weapon_id, bool) else None
    if entry is None:
        return result("unknown_weapon", t("Arme inconnue : id {id}", id=weapon_id))
    if sum(item["name"] == entry["name"] for item in table["weapons"]) > 1:
        return result("ambiguous_weapon", t("{weapon} : deux armes portent ce nom, le nom lu ne suffit pas à choisir",
                                             weapon=entry["name"]))
    if not entry.get("grid"):
        return result("no_engraving", t("{name} n’a pas de gravure", name=entry["name"]))
    if entry["grid"] != 5:
        return result("unsupported_grid", t("grille {size}x{size} pas encore calibrée", size=entry["grid"]))
    choices = variants(entry, rotate)
    if variant is not None and variant not in choices:
        return result("unknown_variant", t("Gravure de {name} : variante {variant} inconnue",
                                            name=entry["name"], variant=variant))
    if variant is not None and not choices[variant]["placeable"]:
        return result("unsupported_variant", t("à poser : {piece} (rotation pas apprise)", piece=variant))
    if variant is not None:
        coverage = check(entry["cells"], [piece["cells"] for piece in choices[variant]["pieces"]])
        if not coverage["complete"]:
            reason = (t("Gravure {variant} de {name} incomplète : {count} case(s) manquante(s), bonus de complétion indisponible",
                        variant=variant, name=entry["name"], count=len(coverage["missing"]))
                      if coverage["missing"] else
                      t("Gravure {variant} de {name} invalide : couverture hors motif ou superposée, bonus de complétion indisponible",
                        variant=variant, name=entry["name"]))
            return result("incomplete_variant", reason)
        # These are executor capabilities, independent of any inventory observation.
        # None preserves integrations which do not inject their placement calibration.
        if calibrated_shapes is not None:
            missing = sorted({piece["shape"] for piece in choices[variant]["pieces"]} - set(calibrated_shapes))
            if missing:
                return result("uncalibrated_shape", t("Gravure de {name} : placement non calibré pour {shapes}",
                                                      name=entry["name"], shapes=", ".join(missing)))
    return result("supported")


MODES = ("mpw18", "mpw4", "soul")
PRESETS = ("I", "II", "III", "IV", "V")


def soul_weapon(chosen, table, rotate=False):
    """{id, variant} checked: (it, None) or (None, the error, a status text).
    The variant is one of the weapon's (variants())."""
    try:
        weapon_id, name = chosen["id"], chosen["variant"]
    except (KeyError, TypeError):
        return None, t("Arme : attendu {expected}", expected="{id, variant}")
    if not isinstance(weapon_id, int) or isinstance(weapon_id, bool):
        return None, t("id : un nombre entier")
    entry = weapon_by_id(weapon_id, table)
    if entry is None:
        return None, t("Arme inconnue : id {id}", id=weapon_id)
    if not entry.get("grid"):
        return None, t("{name} n’a pas de gravure", name=entry["name"])
    names = variants(entry, rotate)
    if name not in names:
        return None, t("Variante inconnue pour {name} : {variant} (au choix : {choices})", name=entry["name"],
                       variant=name, choices=", ".join(names))
    result = check(entry["cells"], [piece["cells"] for piece in names[name]["pieces"]])
    if result["outside"] or result["overlap"]:
        return None, t("La variante {variant} de {name} sort de la grille ou se chevauche", variant=name,
                       name=entry["name"])
    return {"id": weapon_id, "variant": name}, None


FIELDS = ("stage", "preset", "soul_weapon", "bond")
TOP_STAGE = 99999
# Bond of Friendship (companions): the page wanted per mode, 1 to 5, like the
# other Battle settings sections. Kept and shown only: its screen has not
# been captured yet, so no reader or gesture applies it (2026-11-23).
BONDS = (1, 2, 3, 4, 5)


def empty_loadout():
    return dict.fromkeys(FIELDS)


def stage_or_none(value):
    """A stage number, 1 to TOP_STAGE, or None."""
    ok = isinstance(value, int) and not isinstance(value, bool) and 1 <= value <= TOP_STAGE
    return value if ok else None


def loadout(body, table, rotate=False, stored=None):
    """POST /loadout's {mode, stage, preset, soul_weapon: {id, variant}}:
    ((mode, {stage, preset, soul_weapon}), None) or (None, the error, a
    status text). mode: mpw18 or mpw4; stage: the stage farmed, 1 to 99999;
    preset: the Battle settings preset, I to V; bond: Bond of Friendship, 1 to
    5 (kept only, not applied in game yet); soul_weapon: the weapon and
    its engraving variant. A field absent keeps its stored value (stored:
    that mode's loadout as it is); a null one clears it."""
    if not isinstance(body, dict):
        return None, t("Attendu : {expected}", expected="{mode, stage, preset, soul_weapon: {id, variant}}")
    mode = body.get("mode")
    if mode not in MODES:
        return None, t("{field} : un de {choices}", field="mode", choices=", ".join(MODES))
    part = dict(empty_loadout(), **(stored or {}))
    if "stage" in body:
        if body["stage"] is not None and stage_or_none(body["stage"]) is None:
            return None, t("Stage : un nombre de 1 à {top}", top=TOP_STAGE)
        part["stage"] = body["stage"]
    if "preset" in body:
        if body["preset"] is not None and body["preset"] not in PRESETS:
            return None, t("Préréglage de combat : un de {choices}", choices=", ".join(PRESETS))
        part["preset"] = body["preset"]
    if "bond" in body:
        bond = body["bond"]
        if bond is not None and (type(bond) is not int or bond not in BONDS):
            return None, t("Bond of Friendship : un de {choices}", choices=", ".join(map(str, BONDS)))
        part["bond"] = bond
    if "soul_weapon" in body:
        chosen = body["soul_weapon"]
        if chosen is not None:
            chosen, error = soul_weapon(chosen, table, rotate)
            if error:
                return None, error
        part["soul_weapon"] = chosen
    return (mode, part), None


def kept_loadouts(saved, table, rotate=False):
    """The loadouts state.json kept, each field checked again (the data
    file may have changed): {mode: {stage, preset, soul_weapon}}, what is no
    longer valid left out (None)."""
    out = {mode: empty_loadout() for mode in MODES}
    for mode in MODES:
        part = saved.get(mode) if isinstance(saved, dict) else None
        if not isinstance(part, dict):
            continue
        for field in FIELDS:
            if field in part:
                asked, error = loadout({"mode": mode, field: part[field]}, table, rotate, out[mode])
                if not error:
                    out[mode] = asked[1]
    return out
