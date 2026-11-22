"""Conservative OCR of the emerald and diamond balances in the game's top bar.

The icon positions are measured on real 480x1040 battle and equipment
captures; text glyphs are read at the screenshot's native resolution,
including 720x1560. The ten digit shapes come from real cube counter
crops using the same game font. An uncertain glyph leaves its counter unread.
"""

import importlib.util
import os
import re


_spec = importlib.util.spec_from_file_location(
    "cloudphone_plugin_slayer_legend_top_currency_digits",
    os.path.join(os.path.dirname(__file__), "cube_balance.py"))
_cubes = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(_cubes)

# Captured at 720x1560 in the game's top bar. Native glyphs distinguish
# its 8 and 5, and the two shapes that look similar at reduced resolution.
OBSERVED_720 = {
    "8": ("..######.", "#########", "###....##", "###....##", "###....##",
          "..######.", "#########", "###....##", "###....##", "###....##",
          "###....##", "#########", "..######.", "..######."),
    "5": ("#########", "#########", "###......", "###......", "###......",
          "########.", "#########", ".......##", ".......##", ".......##",
          "###....##", "#########", "..######.", "..######."),
    "6": ("...####..", "...####..", "..##.....", "####.....", "##.......",
          "#######..", "#######..", "##.....##", "##.....##", "##.....##",
          "##.....##", "#########", "..#####..", "..#####.."),
    "3": (".######.", ".######.", "##....##", "##....##", "......##",
          "...#####", "...####.", "......##", "......##", "......##",
          "##....##", "########", ".######.", ".######."),
}

COUNTERS = {
    "emerald": {"icon": (180, 18, 197, 35), "text": (200, 19, 255, 34)},
    "diamond": {"icon": (259, 18, 277, 35), "text": (280, 19, 335, 34)},
}
NUMBER = re.compile(r"(?:0|[1-9]\d{0,2}(?:,\d{3})*)\Z")


def _at(shot, x, y):
    width, height, pixels = shot
    x = min(width - 1, round(x * width / 480))
    y = min(height - 1, round(y * height / 1040))
    return pixels[(y * width + x) * 3:(y * width + x) * 3 + 3]


def _icon(shot, field, shade):
    x0, y0, x1, y1 = COUNTERS[field]["icon"]
    hits = 0
    for y in range(y0, y1):
        for x in range(x0, x1):
            r, g, b = _at(shot, x, y)
            if field == "emerald":
                hits += g > 100 * shade and g > r * 1.3 and g > b * 1.3
            else:
                hits += b > 100 * shade and b > r * 1.2 and b > g * 1.05
    return hits >= (60 if field == "emerald" else 40)


def _glyphs(shot, field, shade):
    width, height, pixels = shot
    scale_x, scale_y = width / 480, height / 1040
    x0, y0, x1, y1 = COUNTERS[field]["text"]
    x0, x1 = round(x0 * scale_x), round(x1 * scale_x)
    y0, y1 = round(y0 * scale_y), round(y1 * scale_y)
    level = 200 * shade
    rows = []
    for y in range(y0, y1):
        row = []
        for x in range(x0, x1):
            r, g, b = pixels[(y * width + x) * 3:(y * width + x) * 3 + 3]
            row.append(min(r, g, b) >= level and max(r, g, b) - min(r, g, b) < 45)
        rows.append(row)
    columns = [any(row[x] for row in rows) for x in range(x1 - x0)]
    runs, start = [], None
    for x, used in enumerate(columns + [False]):
        if used and start is None:
            start = x
        if not used and start is not None:
            runs.append((start, x))
            start = None
    glyphs = []
    for left, right in runs:
        ys = [y for y, row in enumerate(rows) if any(row[left:right])]
        top, bottom = min(ys), max(ys) + 1
        glyphs.append(tuple("".join("#" if rows[y][x] else "." for x in range(left, right))
                            for y in range(top, bottom)))
    return glyphs


def _distance(glyph, shape):
    height, width = len(glyph), len(glyph[0])
    shape_height, shape_width = len(shape), len(shape[0])
    different = 0
    for row in range(9):
        for col in range(7):
            a = glyph[min(height - 1, (2 * row + 1) * height // 18)][
                min(width - 1, (2 * col + 1) * width // 14)] == "#"
            b = shape[min(shape_height - 1, (2 * row + 1) * shape_height // 18)][
                min(shape_width - 1, (2 * col + 1) * shape_width // 14)] == "#"
            different += a != b
    return different / 63


def _character(glyph, scale=1.0):
    height, width = len(glyph), len(glyph[0])
    if height <= 4 * scale and width <= 3 * scale:
        return ","
    if not 8 <= height / scale <= 11 or not 3 <= width / scale <= 8:
        return None
    scores = sorted((min(_distance(glyph, shape),
                         _distance(glyph, OBSERVED_720[char]) if char in OBSERVED_720 else 1.0), char)
                    for char, shape in _cubes.SHAPES.items())
    score, char = scores[0]
    if score > 0.20:
        return None
    # 0 and 8 differ by the middle bar alone: decide on it whenever they are
    # the two closest (a 0 read as 8 at a gap of 0.048: diamonds 3,019 read
    # 3,819, 2026-11-22), not only when their scores nearly tie.
    if scores[1][0] - score < 0.1 and {char, scores[1][1]} == {"0", "8"}:
        middle = glyph[height // 2]
        return "8" if all(pixel == "#" for pixel in middle[1:-1]) else "0"
    if scores[1][0] - score < 0.045:
        return None
    return char


def _trimmed(glyph):
    """glyph without its empty edge rows and columns; None when empty."""
    rows = [y for y, row in enumerate(glyph) if "#" in row]
    cols = [x for x in range(len(glyph[0])) if any(row[x] == "#" for row in glyph)]
    if not rows or not cols:
        return None
    return tuple(row[cols[0]:cols[-1] + 1] for row in glyph[rows[0]:rows[-1] + 1])


def _touching(glyph, scale=1.0):
    """The characters of a run where two glyphs touch (at 480x1040 the game
    draws "13" or ",6" with no gap: 2026-11-22, emeralds 139,688): every
    cut into two readable glyphs; one answer when all such cuts agree,
    else None (an uncertain cut leaves the counter unread)."""
    width = len(glyph[0])
    found = set()
    for cut in range(1, width):
        left = _trimmed(tuple(row[:cut] for row in glyph))
        right = _trimmed(tuple(row[cut:] for row in glyph))
        if left is None or right is None:
            continue
        pair = (_character(left, scale), _character(right, scale))
        if None not in pair:
            found.add("".join(pair))
    return found.pop() if len(found) == 1 else None


def read(shot, field):
    """{text, value} or None. A missing icon, glyph, or separator rejects it."""
    if field not in COUNTERS:
        raise ValueError(field)
    width, height, _ = shot
    if width < 480 or height < 1040 or abs(width / height - 480 / 1040) > 0.01:
        return None
    for shade in (1.0, 0.70):
        if not _icon(shot, field, shade):
            continue
        glyphs = _glyphs(shot, field, shade)
        if not 1 <= len(glyphs) <= 11:
            continue
        scale = width / 480
        characters = [_character(glyph, scale) or (_touching(glyph, scale) if len(glyph[0]) / scale >= 8 else None)
                      for glyph in glyphs]
        if None in characters:
            continue
        text = "".join(characters)
        if NUMBER.fullmatch(text):
            return {"text": text, "value": int(text.replace(",", ""))}
    return None
