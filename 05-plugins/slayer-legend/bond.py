"""Reads the Bond of Friendship screens (Companion -> the bond button) off a
screenshot. Pure, read-only: nothing here grants a gesture.

Calibrated at 480x1040 on the user's captures of 2026-11-24 01:55-01:56
(manual-clicks), fixtures/bond_*_480:

- hub(): the hub (player in the centre, the four companions around),
  its title bar, its low instruction « Select a companion to enhance the
  bond! » and its red X.
- pair(): a companion's pairs: its title bar (another background), the instruction in the
  middle and the red back arrow; three partner tabs (the selected one has
  an orange frame) over two slots, each an item -> an enhanced skill.
- partner_tab(): which of the three tabs is selected, 0, 1 or 2 (None when
  not exactly one frame is orange).
- slot_skills(): the two slots' skill icons, matched against the real
  icons seen (SKILLS); None for an icon never seen.
- picker(): the « Enhance Bond » picker (nine skills and Select) is open.
  Its Select changes a slot: never pressed by the plugin.

- miho(): a pair screen is Miho's, by Zeke's and Luna's tab portraits
  and Miho's sprite (the player's own portrait changes with their look);
  miho_lictor(): with the player's tab selected.
"""

import importlib.util
import os

_spec = importlib.util.spec_from_file_location(
    "cloudphone_plugin_slayer_legend_bond_screens", os.path.join(os.path.dirname(__file__), "screens.py"))
_screens = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(_screens)
Patch, MARGIN = _screens.Patch, _screens.MARGIN

# The orange of the selected partner tab's frame (b2/b6/b7: 474 pixels on
# the selected frame's rows, 0 on the others).
TABS_X = (100, 202, 303)
TAB_W = 82
TAB_FRAME_Y = (646, 647, 648, 724, 725, 726)
TAB_ORANGE_MOST = 120

# Slot skill icons (canonical 480x1040 pixels), top and bottom slot.
SLOT_ICONS = ((210, 804), (210, 892))
SKILLS = {"gold_rush": "Gold Rush", "gold_rush_ii": "Gold Rush II",
          "red_greed": "Red Greed", "shadow_brand": "Shadow Brand"}
# The skills that raise Total Gold.
GOLD = ("gold_rush", "gold_rush_ii")
SKILL_LIMIT = .35

_patches = {}


def _patch(name, limit):
    if name not in _patches:
        _patches[name] = Patch(name, limit=limit)
    return _patches[name]


def hub(shot):
    return _screens.bond_hub(shot)


def pair(shot):
    return _screens.bond_pair(shot)


def picker(shot):
    return _screens.bond_picker(shot)


def partner_tab(shot):
    width, height, pixels = shot
    sx, sy = width / 480, height / 1040

    def orange(x, y):
        i = (int(y * sy) * width + int(x * sx)) * 3
        r, g, b = pixels[i:i + 3]
        return r > 230 and 90 < g < 140 and b < 30

    counts = [sum(1 for x in range(x0 - 4, x0 + TAB_W) for y in TAB_FRAME_Y if orange(x, y)) for x0 in TABS_X]
    lit = [i for i, n in enumerate(counts) if n >= TAB_ORANGE_MOST]
    return lit[0] if len(lit) == 1 else None


def _skill(shot, slot):
    """The slot's skill key, None unless exactly one known icon is close."""
    left, top = SLOT_ICONS[slot]
    near = []
    for key in SKILLS:
        patch = _patch(f"bond_skill_{key}_480", SKILL_LIMIT)
        # Each icon fixture is cut at the top slot or the bottom one: move
        # it to this slot by comparing the same box shifted.
        margin = _shifted_margin(patch, shot, left, top)
        if margin >= MARGIN:
            near.append((margin, key))
    near.sort(reverse=True)
    if not near or len(near) > 1 and near[0][0] - near[1][0] < .1:
        return None
    return near[0][1]


def _shifted_margin(patch, shot, left, top):
    width, height, pixels = shot
    sx, sy = width / patch.width, height / patch.height
    x0, y0 = min(x for x, _ in patch.cells), min(y for _, y in patch.cells)
    run = max(1, round(patch.step * sx)) * 3
    grey = []
    for px, py in patch.cells:
        x, y = px - x0 + left, py - y0 + top
        i = (int(y * sy) * width + int(x * sx)) * 3
        j = (int((y + patch.step // 2) * sy) * width + int(x * sx)) * 3
        grey.append((sum(pixels[i:i + run]) + sum(pixels[j:j + run])) / run)
    mean, spread = _screens._even(grey)
    spread = max(spread, patch.spread / 4, 1)
    distance = sum(abs((g - mean) / spread - s) for g, s in zip(grey, patch.signature)) / len(grey)
    return max(-1.0, 1 - distance / patch.limit)


# Miho's pair screen: its three partner tabs show these portraits, in this
# order (static inside the frames whichever tab is selected).
MIHO_TABS = ("lictor", "zeke", "luna")
# The tabs that identify it: the player's own portrait (the first) follows
# the player's look and changed (2026-12-11: « Miho's pairs not
# recognised » on a gold screen); Zeke's and Luna's do not, and Miho's
# sprite on the left says whose pairs these are.
MIHO_FIXED_TABS = ("zeke", "luna")
MIHO_SPRITE_LIMIT = .45


def miho(shot):
    """The pair screen is Miho's: Zeke's and Luna's tabs in their places
    and Miho's sprite on the left."""
    return (pair(shot) and all(_patch(f"bond_tab_{name}_480", .45).margin(shot) >= MARGIN for name in MIHO_FIXED_TABS)
            and _patch("bond_miho_sprite_480", MIHO_SPRITE_LIMIT).margin(shot) >= MARGIN)


def slot_skills(shot):
    """[top, bottom] skill keys of a pair screen; [] when it is not one."""
    if not pair(shot):
        return []
    return [_skill(shot, slot) for slot in (0, 1)]


def miho_lictor(shot):
    """Miho's pair screen with the player's tab (the first) selected."""
    return miho(shot) and partner_tab(shot) == 0


def gold_ok(shot):
    """True when both slots read gold skills, False as soon as one reads a
    known non-gold skill, None otherwise (not a pair screen, unknown icon)."""
    skills = slot_skills(shot)
    if len(skills) != 2:
        return None
    if any(skill is not None and skill not in GOLD for skill in skills):
        return False
    return True if all(skill in GOLD for skill in skills) else None


# The « Enhance Bond » picker (2026-11-24 captures 2fd1/7d01/9e25): nine
# skill cells in 3 x 3, each icon's box at these origins (48 px icons on
# 89 x 85 steps); a skill's icon is found by its real crop
# (fixtures/bond_pick_<key>_480), wherever the game places it.
PICK_X = (133, 222, 311)
PICK_Y = (467, 552, 637)
PICK_ICON = 44
PICK_LIMIT = .35
# The white minus badge on the cell of the skill already in the slot the
# picker was opened from (top-right corner of that cell).
MINUS_BOX = (31, -18, 49, -2)
MINUS_WHITE = 220
MINUS_MOST = 12
# Taps (fractions of the screen): the two slots of the pair screen, the
# picker's Select button.
SLOT_TAPS = ((0.5, 0.80), (0.5, 0.885))
SELECT_TAP = (0.5, 0.789)


def pick_cell(shot, key):
    """(column, row) of the picker cell showing skill key, or None unless
    exactly one cell matches it clearly."""
    if not picker(shot):
        return None
    patch = _patch(f"bond_pick_{key}_480", PICK_LIMIT)
    near = []
    for row, top in enumerate(PICK_Y):
        for col, left in enumerate(PICK_X):
            margin = _shifted_margin(patch, shot, left, top)
            if margin >= MARGIN:
                near.append((margin, (col, row)))
    near.sort(reverse=True)
    if not near or len(near) > 1 and near[0][0] - near[1][0] < .1:
        return None
    return near[0][1]


def pick_tap(cell):
    """The centre of a picker cell (col, row), in fractions."""
    col, row = cell
    return (PICK_X[col] + PICK_ICON / 2) / 480, (PICK_Y[row] + PICK_ICON / 2) / 1040


def minus_cell(shot):
    """(column, row) of the one cell with the minus badge (the skill now in
    the slot the picker was opened from), or None."""
    width, height, pixels = shot
    sx, sy = width / 480, height / 1040
    found = []
    for row, top in enumerate(PICK_Y):
        for col, left in enumerate(PICK_X):
            x0, y0, x1, y1 = MINUS_BOX
            hits = 0
            for y in range(top + y0, top + y1):
                for x in range(left + x0, left + x1):
                    i = (int(y * sy) * width + int(x * sx)) * 3
                    hits += min(pixels[i:i + 3]) > MINUS_WHITE
            if hits >= MINUS_MOST:
                found.append((col, row))
    return found[0] if len(found) == 1 else None


def wanted(skills):
    """For a Miho-Lictor pair read [top, bottom]: {slot: gold skill key} to
    set (each slot not gold gets the gold skill the other slot does not
    hold: Gold Rush on top, Gold Rush II below by default); {} when both
    are gold; None when a slot is unread (nothing is changed blind)."""
    if len(skills) != 2 or any(skill is None for skill in skills):
        return None
    if all(skill in GOLD for skill in skills):
        return {}
    plan = {}
    for slot, skill in enumerate(skills):
        if skill in GOLD:
            continue
        other = skills[1 - slot]
        default = GOLD[slot]
        plan[slot] = default if other != default else GOLD[1 - slot]
    return plan
