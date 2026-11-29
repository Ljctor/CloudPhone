"""The game's main screens off a screenshot, and where the plugin's own
moves on them are.

look(shot) is the screen model: one pass per capture, its answer shared
by every feature, {screen, overlays, margin}: the one base screen of
screen_registry.json whose anchors hold, with a margin, else "unknown";
the overlays over it (the Soul Weapon screen over the battle is the
battle with the "soul_weapon" overlay: soul_weapon_over_battle()). See
the model's section at the end.

classify(shot) is the name the features know, from look(): title, save
(the "last save time" notice), sign_in (the game asks to sign in again:
"Sign in with Google" / "Sign in with Apple", seen after a relaunch),
battle, menu (one of the battle screen's panels over it), saver (Power
Saving Mode) or other. Areas are (left, top, right, bottom) fractions of
the screen, measured on a 360x780 screen (the page's device shapes keep
this ratio). A screenshot is (width, height, RGB888 bytes).

Another screen ("other") is named by its text: other_name(shot) reads
its title and buttons with the pixel font, as read, in English (the
game's), e.g. '"Connected on another device" [OK]'. A screen the
catalogue (other_screens.json) holds is named by its entry; one enters
the catalogue only once seen for real, its fixture a crop of its title
and buttons (nothing identifying). Nothing on another screen is ever
tapped: navigation.json refuses it by default. The "connected on another
device" screen and the choice between two saves have no catalogue entry
yet. Android's crash dialog is not the game's: ports.crashed() reads it
from dumpsys.
"""

import importlib.util
import json
import os
from contextvars import ContextVar
from threading import RLock

_spec = importlib.util.spec_from_file_location(
    "cloudphone_plugin_slayer_legend_screens_font", os.path.join(os.path.dirname(__file__), "pixel_font.py"))
font = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(font)

# Historical prompt location, retained for false-positive regressions only.
# Sparse white text here does not establish the Title screen.
START_TEXT = (0.30, 0.80, 0.70, 0.87)
START_TAP = (0.50, 0.836)
# Static artwork identifies the title independently of its blinking prompt.
# Shared sign-in artwork, dimmed save notices and loading/login/version
# transitions must not grant the title's Start move.
TITLE_LOGO = (72 / 720, 303 / 1560, 638 / 720, 489 / 1560)
TITLE_PROGRESS = (0, 1002 / 1040, 1, 1018 / 1040)
TITLE_STATUS = (0, .935, .7, .96)
CONFIRM_BUTTON = (0.26, 0.735, 0.37, 0.755)  # orange
EXIT_BUTTON = (0.62, 0.735, 0.73, 0.755)     # grey
CONFIRM_TAP = (0.314, 0.745)
SAVER_TAP = (0.50, 0.88)
# The game leaves Power Saving Mode only after a press held a few seconds.
SAVER_HOLD_MS = 4000
MENU_LABELS = (0.0, 0.975, 1.0, 0.995)
# The emerald in the top bar: the game's own screens (battle and its menus).
TOP_EMERALD = (0.377, 0.018, 0.402, 0.030)
# Power Saving Mode: black screen, orange "In battle . . .", grey button.
SAVER_BUTTON = (0.33, 0.83, 0.67, 0.92)
SAVER_TEXT = (0.40, 0.465, 0.60, 0.48)
SAVER_TOP = (0.10, 0.10, 0.90, 0.25)  # bottom menu names, white on dark
# The sign-in screen (measured on a real 480x1040 capture): two light grey
# buttons, "Sign in with Google" (the coloured G, grey text) above "Sign
# in with Apple" (a black apple, black text), the game's background
# between them.
SIGN_IN_GOOGLE = (0.255, 0.726, 0.745, 0.766)
SIGN_IN_APPLE = (0.255, 0.792, 0.745, 0.832)
SIGN_IN_GAP = (0.255, 0.774, 0.745, 0.785)
SIGN_IN_G = (0.275, 0.735, 0.335, 0.758)
SIGN_IN_GOOGLE_TEXT = (0.36, 0.735, 0.68, 0.758)
SIGN_IN_APPLE_LOGO = (0.275, 0.803, 0.325, 0.823)
SIGN_IN_GOOGLE_TAP = (0.50, 0.746)


def share(shot, area, test, step=2):
    """Fraction of the pixels in area (fractions of the screen) passing
    test(r, g, b), every step-th pixel of every step-th row."""
    width, height, pixels = shot
    left, top = int(area[0] * width), int(area[1] * height)
    right, bottom = max(left + 1, int(area[2] * width)), max(top + 1, int(area[3] * height))
    hits = total = 0
    for y in range(top, bottom, step):
        row = pixels[(y * width + left) * 3:(y * width + right) * 3]
        found = [test(r, g, b) for r, g, b in zip(row[0::3 * step], row[1::3 * step], row[2::3 * step])]
        total += len(found)
        hits += sum(1 for hit in found if hit)
    return hits / total if total else 0.0


def white(r, g, b):
    return r > 200 and g > 200 and b > 200


def orange(r, g, b):
    return r > 190 and 90 < g < 200 and b < 80


def grey(r, g, b):
    return max(r, g, b) - min(r, g, b) < 25 and 50 < r < 170


def dim_grey(r, g, b):
    return max(r, g, b) - min(r, g, b) < 20 and 35 < r < 110


def black(r, g, b):
    return r < 20 and g < 20 and b < 20


def light(r, g, b):
    # The bottom menu's names: light grey, darker under a panel.
    return min(r, g, b) > 150


def green(r, g, b):
    # Relative, so that it also holds when a panel darkens the screen.
    return g >= 64 and g > 1.3 * r and g > 2 * b


def dark(r, g, b):
    return max(r, g, b) < 45


def coloured(r, g, b):
    return max(r, g, b) - min(r, g, b) > 80


def sign_in(shot):
    """Both sign-in buttons where they were measured, Google's above
    Apple's (told apart by their logos and text colours)."""
    return (share(shot, SIGN_IN_GOOGLE, light) > 0.6 and share(shot, SIGN_IN_APPLE, light) > 0.6
            and share(shot, SIGN_IN_GAP, light) < 0.1
            and share(shot, SIGN_IN_G, coloured) > 0.1 and share(shot, SIGN_IN_G, dark) < 0.02
            and share(shot, SIGN_IN_GOOGLE_TEXT, grey) > 0.05 and share(shot, SIGN_IN_GOOGLE_TEXT, dark) < 0.02
            and share(shot, SIGN_IN_APPLE_LOGO, dark) > 0.2)


def classify(shot):
    """The screen's name as the features know it: look()'s screen, "menu"
    for the battle screen under a panel, "other" for any screen without
    a name of its own here (unknown, or the engraving screen)."""
    seen = look(shot)
    name = REGISTRY[seen["screen"]].get("legacy", "other") if seen["screen"] in REGISTRY else "other"
    if name == "battle" and "panel" in seen["overlays"]:
        return "menu"
    return name


# The bottom menu's tabs, and with a panel open the one it is: its label
# is lit, orange (seen on Adventure; assumed alike for the others) or
# white, when the others stay grey (138 at 480x1040) or go dark.
TABS = ((0.073, "character_enhance"), (0.24, "skill"), (0.41, "equipment_weapon"), (0.585, "companion"),
        (0.755, "adventure_map"), (0.925, "shop_summon"))
TAB_HALF = 0.06
TAB_TAP_Y = 0.966


def lit(r, g, b):
    return (r > 180 and g > 90 and b < 110 and r - b > 90) or min(r, g, b) > 200


def open_tab(shot):
    """(x, the navigation screen whose close move it is) of the bottom tab
    whose panel is open: the one tab whose label is lit; None when no tab
    or more than one is."""
    shares = [share(shot, (x - TAB_HALF, MENU_LABELS[1], x + TAB_HALF, MENU_LABELS[3]), lit) for x, _ in TABS]
    best = max(range(len(TABS)), key=lambda i: shares[i])
    if shares[best] < 0.05 or sorted(shares)[-2] > shares[best] / 3:
        return None
    return TABS[best]


# The game's « Better Soul Weapon / Equip » toast at the right of the
# battle (real captures, 2026-10-21): the weapon's icon on dark, then two
# white lines. A known overlay: never tapped (navigation.json
# forbids its area on the battle screen and the panels), and it covers none
# of the areas the screens are told by.
TOAST_AREA = (0.70, 0.315, 1.0, 0.375)
TOAST_ICON = (0.725, 0.33, 0.785, 0.36)
TOAST_TEXT = (0.81, 0.33, 0.99, 0.34)


def better_weapon_toast(shot):
    """The « Better Soul Weapon / Equip » toast shows (nothing to do: never tapped)."""
    return "better_weapon_toast" in look(shot)["overlays"]


# The battle screen with no panel or pop-up over it shows the skill bar:
# its blue mana bar (the start of it, filled unless the mana is spent).
MANA_BAR = (0.12, 0.546, 0.30, 0.551)
# Cheap preview candidate only: red ghost tiles can also occupy this area.
# The registry additionally requires engraving_screen.bar() to find the
# compact control bar, for both valid and invalid placement previews.
PREVIEW_AREA = (60 / 480, 200 / 1040, 420 / 480, 600 / 1040)


def red(r, g, b):
    return r > 200 and g < 60 and b < 60


def blue(r, g, b):
    return b > 200 and g > 100 and r < 120


# The Soul Weapon screen (the farming modes' parking) shades the battle
# above it: its whites read 159 (real captures at 480x1040, 2026-10-22).
PARKED_SHADE = 159 / 255


def plain_battle(shot):
    """The battle screen with nothing over it (its skill bar shows)."""
    return look(shot)["plain"]


# Another screen's text: the lines read in the middle of the screen, of a
# title's or a button's size (cap height as a fraction of the screen
# height), at most OTHER_LINES, each with at least OTHER_LETTERS letters
# read and at most a third of its glyphs unread (not a picture's edges).
OTHER_AREA = (0.04, 0.04, 0.96, 0.96)
OTHER_CAPS = (0.007, 0.03)
OTHER_LINES = 6
OTHER_LETTERS = 2
# A line this many words or fewer after the title is a button.
BUTTON_WORDS = 3


def _catalogue():
    with open(os.path.join(os.path.dirname(__file__), "other_screens.json"), encoding="utf-8") as f:
        return json.load(f)["screens"]


CATALOGUE = _catalogue()


# Words further apart than this many cap heights are two phrases (two
# buttons side by side).
PHRASE_GAP = 1.5


def _inverted(r, g, b):
    return 255 - min(r, g, b)


def other_lines(shot):
    """The text read on another screen, top to bottom: each line as its
    phrases (two buttons on one row are two phrases). Light text on dark
    and dark text on light (a grey button) alike."""
    found = sorted(_lines(shot, max) + _lines(shot, _inverted))
    return [phrases for _, phrases in found][:OTHER_LINES]


def _lines(shot, channel):
    """[(top, phrases)] of the lines read with channel (see other_lines)."""
    marks = font.ink(font.crop(shot, OTHER_AREA, channel))
    if not marks:
        return []
    height, found = shot[1], []
    for top, bottom in font.lines(marks):
        runs, cap = font.metrics(marks, top, bottom)
        if len(runs) > 40 or not OTHER_CAPS[0] <= cap / height <= OTHER_CAPS[1]:
            continue
        phrases, last = [], None
        for word in font.read_line(marks, top, bottom):
            text = font.text([word])
            if last is not None and word[0][2][0] - last > PHRASE_GAP * cap:
                phrases.append(text)
            elif phrases:
                phrases[-1] += " " + text
            else:
                phrases.append(text)
            last = word[-1][2][1]
        whole = "".join(phrases).replace(" ", "")
        letters = sum(c.isalnum() for c in whole)
        if letters >= OTHER_LETTERS and whole.count("?") * 3 <= len(whole):
            found.append((top, phrases))
    return found


def describe(lines):
    """'"title" [button] [button]': the first line is the title, the short
    phrases after it buttons, the longer ones more of the title's text."""
    if not lines:
        return "no text read"
    title, buttons = [" ".join(lines[0])], []
    for line in lines[1:]:
        for phrase in line:
            (buttons if len(phrase.split()) <= BUTTON_WORDS else title).append(phrase)
    return " ".join([f'"{" ".join(title)}"'] + [f"[{b}]" for b in buttons])


def other_name(shot, catalogue=None):
    """Another screen's name: its catalogue entry's when its title reads as
    one (close, with a margin), else its text as read (describe). A screen
    look() knows is named by known_name instead."""
    lines = other_lines(shot)
    entries = CATALOGUE if catalogue is None else catalogue
    titles = [entry["title"] for entry in entries]
    for line in lines[:2]:
        title = font.close(" ".join(line), titles, most=0.3, margin=2) if titles else None
        if title:
            return next(entry["name"] for entry in entries if entry["title"] == title)
    return describe(lines)


# -- The screen model: one look per capture --------------------------------
#
# screen_registry.json holds every screen recognised, by navigation.json
# id, with its anchors and fixtures (see its "about"). look(shot) runs once
# per capture, its answer kept for the last few captures and shared by
# every feature: {screen, overlays, margin, plain, margins}. screen is the
# one base screen whose anchors all hold, "unknown" when none does or
# when its margin over the next one is under MARGIN; overlays the
# overlays over it whose anchors hold. Every navigation.json screen the
# registry does not hold is pending capture (pending()): never matched.
WIDTH, HEIGHT = 480, 1040
MARGIN = 0.05
# A patch is compared on about this many points (a downscaled signature).
SAMPLES = 256
CACHE = 4
# The Soul Weapon screen over the battle: the battle screen as the base,
# this overlay over it (and the Equipment tabs, equipment_weapon, under it).
SOUL_WEAPON = "soul_weapon"
HERE = os.path.dirname(os.path.abspath(__file__))


def _load(name):
    with open(os.path.join(HERE, name), encoding="utf-8") as f:
        return json.load(f)


def fixture(name):
    """(screen width, height, left, top, width, height, rgb bytes) of fixtures/<name>.txt."""
    with open(os.path.join(HERE, "fixtures", f"{name}.txt"), encoding="ascii") as f:
        lines = [line.strip() for line in f if not line.startswith("#")]
    sw, sh, x, y, w, h = map(int, lines[0].split())
    return sw, sh, x, y, w, h, b"".join(bytes.fromhex(row) for row in lines[1:1 + h])


_REGISTRY = _load("screen_registry.json")
REGISTRY = _REGISTRY["screens"]
OUTSIDE = _REGISTRY["outside"]
NAMES = {key: REGISTRY.get(key, {}).get("label", node["name"])
         for key, node in _load("navigation.json")["screens"].items()}
# Every screen of the game known so far, recognised or not (see the registry's about).
TREE = _REGISTRY["tree"]
BASES = [key for key, entry in REGISTRY.items() if entry["kind"] == "screen"]
OVERLAYS = [key for key, entry in REGISTRY.items() if entry["kind"] == "overlay"]
TIERS = {"registered": 0, "measured": 1}


def pending():
    """The screens of navigation.json and of the tree with no anchors yet:
    pending capture."""
    keys = list(NAMES) + [key for key in TREE if key not in NAMES]
    return [key for key in keys if key not in REGISTRY and key not in OUTSIDE]


def _even(values):
    """values with their mean taken off and divided by their mean spread."""
    mean = sum(values) / len(values)
    spread = sum(abs(v - mean) for v in values) / len(values)
    return mean, spread


class Patch:
    """A fixture's area as a downscaled grey signature, its brightness and
    contrast evened out (a panel dimming the screen changes neither). Each
    point of the signature is a cell's grey: the sum of two runs of step
    pixels, step / 2 rows apart (one C-speed sum per run), so that thin
    strokes still count at another screen size."""

    def __init__(self, name, box=None, limit=0.6):
        self.width, self.height, x, y, w, h, data = fixture(name)
        bx, by, bw, bh = box or (0, 0, w, h)
        self.step = step = max(2, round((bw * bh / SAMPLES) ** 0.5))
        self.cells = [(x + px, y + py) for py in range(by, by + bh - step + 1, step)
                      for px in range(bx, bx + bw - step + 1, step)]
        grey = [self._grey(data, w, [((py - y) * w + (px - x)) * 3, ((py - y + step // 2) * w + (px - x)) * 3],
                           step * 3) for px, py in self.cells]
        mean, self.spread = _even(grey)
        self.signature = [(g - mean) / max(self.spread, 1) for g in grey]
        self.limit = limit
        self.offsets = {}

    @staticmethod
    def _grey(pixels, width, starts, run):
        return sum(sum(pixels[i:i + run]) for i in starts) / run

    def distance(self, shot):
        width, height, pixels = shot
        cached = self.offsets.get((width, height))
        if cached is None:
            # A real fixture may be native 720, not the legacy 480 canvas.
            # Keep its exact pixels and scale geometry from its own size.
            sx, sy = width / self.width, height / self.height
            run = max(1, round(self.step * sx)) * 3
            cached = self.offsets[(width, height)] = (run, [
                ((int(py * sy) * width + int(px * sx)) * 3, (int((py + self.step // 2) * sy) * width + int(px * sx)) * 3)
                for px, py in self.cells])
        run, offsets = cached
        grey = [(sum(pixels[i:i + run]) + sum(pixels[j:j + run])) / run for i, j in offsets]
        mean, spread = _even(grey)
        spread = max(spread, self.spread / 4, 1)
        return sum(abs((g - mean) / spread - s) for g, s in zip(grey, self.signature)) / len(grey)

    def margin(self, shot):
        return max(-1.0, 1 - self.distance(shot) / self.limit)

    def sliding_margin(self, shot, shifts):
        """The best margin with the patch moved by each dx of shifts (480
        pixels): for a label the game aligns on something that moves."""
        cells, offsets, best = self.cells, self.offsets, -1.0
        try:
            for dx in shifts:
                self.cells, self.offsets = [(x + dx, y) for x, y in cells], {}
                best = max(best, self.margin(shot))
        finally:
            self.cells, self.offsets = cells, offsets
        return best


def _share_margin(value, level, above):
    """1 when the share is as far past its level as the level is from 0 or
    1 (the nearer), -1 as far short of it."""
    gap = (value - level) if above else (level - value)
    return max(-1.0, min(1.0, gap / max(min(level, 1 - level), 1e-6)))


_engraving = None
_soul_weapon = None
_battle_controls = None
# Anchors of one look share measurements; concurrent executor workers must
# never reuse measurements from another capture. Direct margin() calls use
# no cache. ContextVar also restores the caller's cache on a nested look.
_shares = ContextVar("screen_capture_shares", default=None)
_seen_lock = RLock()
_quest_patches = None
_title_logo_patch = None


def title_logo(shot):
    """Static SLAYER LEGEND artwork, independent of the blinking prompt.

    Calibrated from a real sign-in capture: that screen shares the logo.
    This landmark alone neither establishes the post-login Title screen
    nor authorizes its Start gesture; title_ready excludes shared screens
    and transitions independently of the prompt's brightness.
    """
    global _title_logo_patch
    if _title_logo_patch is None:
        _title_logo_patch = Patch("title_logo_720", limit=.45)
    return _title_logo_patch.margin(shot) >= MARGIN


def title_ready(shot):
    """Ready title artwork: no account buttons, dimming or load status.

    Real launch captures show the same logo throughout loading, sign-in,
    login and version checks. None of those states permits Start. The
    prompt area is deliberately never read here.
    """
    return (share(shot, TITLE_LOGO, white) > .1 and not sign_in(shot)
            and share(shot, TITLE_PROGRESS, lambda r, g, b: orange(r, g, b) or grey(r, g, b)) < .1
            and share(shot, TITLE_STATUS, light) < .01)


def battle_panel(shot):
    """A bottom panel covers the full battle's blue mana bar. Its selected
    bottom tab may light the label: bright Character text is positive tab
    evidence, not evidence that the panel disappeared. Dark labels retain
    the existing fallback for panels whose selected tab is not readable."""
    return share(shot, MANA_BAR, blue) <= 0.5 and (
        share(shot, MENU_LABELS, light) < 0.01 or open_tab(shot) is not None)



# The selected header and coin icons are real independent crops. This reader
# observes a user action; it never permits a paid button to be pressed.
_CHARACTER_TABS = ((26, 550, 88, 566), (121, 550, 171, 566), (204, 550, 274, 566))
_CHARACTER_PAID = ((353, 704, 454, 753), (353, 807, 454, 856), (353, 909, 454, 958))
_character_patches = None
_promotion_patch = None
_growth_patch = None
CHARACTER_GROWTH_CALIBRATED = True
_latent_power_patches = None
LATENT_POWER_CALIBRATED = True
LATENT_POWER_CLOSE = (38 / 480, 984 / 1040)


def latent_power(shot):
    """Complete opaque Latent Power panel, never its close glyph alone.

    Fixed title, instruction and red X are independent reviewed real crops.
    No dynamic level, balance or awakening control contributes identity.
    """
    global _latent_power_patches
    if not LATENT_POWER_CALIBRATED:
        return False
    if _latent_power_patches is None:
        _latent_power_patches = [Patch(name, limit=limit) for name, limit in (
            ("latent_power_title_480", .45), ("latent_power_description_480", .45),
            ("latent_power_close_480", .6))]
    return all(patch.margin(shot) >= MARGIN for patch in _latent_power_patches)


MEMORY_TREE_CALIBRATED = True
MEMORY_TREE_CLOSE = (59 / 480, 969 / 1040)
MEMORY_TREE_LEVEL_SHIFTS = range(-24, 3)
_memory_tree_patches = None


def memory_tree(shot):
    """Fixed title, Lv. label and close X; never the animated tree or balance."""
    global _memory_tree_patches
    if not MEMORY_TREE_CALIBRATED:
        return False
    if _memory_tree_patches is None:
        _memory_tree_patches = [Patch("memory_tree_" + name + "_480", limit=.45)
                                for name in ("title", "level_label", "close")]
    title, level, close = _memory_tree_patches
    # "Lv. N" is right-aligned on the bar: it moves left with the level's
    # digits (Lv. 9 at x=82, Lv. 14 at x=72 on 2026-11-29's capture).
    return (title.margin(shot) >= MARGIN and close.margin(shot) >= MARGIN
            and level.sliding_margin(shot, MEMORY_TREE_LEVEL_SHIFTS) >= MARGIN)


# Bond of Friendship (Companion -> bond button), from the user's captures
# of 2026-11-24 (fixtures/bond_*_480): fixed title bar, instruction and
# bottom-left control of each screen. The slots' skills: bond.py.
_bond_patches = {}


def _bond_all(shot, names):
    for name in names:
        if name not in _bond_patches:
            _bond_patches[name] = Patch(name, limit=.45)
    return all(_bond_patches[name].margin(shot) >= MARGIN for name in names)


def bond_hub(shot):
    return _bond_all(shot, ("bond_hub_title_480", "bond_hub_hint_480", "bond_hub_close_480"))


def bond_pair(shot):
    return _bond_all(shot, ("bond_pair_title_480", "bond_pair_hint_480", "bond_pair_back_480"))


def bond_picker(shot):
    return _bond_all(shot, ("bond_picker_title_480",))


CHARACTER_PROMOTION_CALIBRATED = True


def character_promotion(shot):
    """Selected Promotion header and the lit Character tab, on real crops.

    Neither a lit Character icon alone nor another Character sub-tab grants
    the close-tab gesture. This reader never touches Promotion actions.
    """
    global _promotion_patch
    if not CHARACTER_PROMOTION_CALIBRATED:
        return False
    if _promotion_patch is None:
        _promotion_patch = Patch("character_promotion_header_live_480", limit=.45)
    return (open_tab(shot) == (.073, "character_enhance")
            and share(shot, MANA_BAR, blue) <= .5
            and _promotion_patch.margin(shot) >= MARGIN)



def character_growth(shot):
    """Growth selected and the Character tab lit, independent of stat rows.

    The real header tolerates its notification badge; paid +/Level Up
    controls and scrolling stat values never contribute identity.
    """
    global _growth_patch
    if not CHARACTER_GROWTH_CALIBRATED:
        return False
    if _growth_patch is None:
        _growth_patch = Patch("character_growth_header", limit=.45)
    selected = [i for i, box in enumerate(_CHARACTER_TABS)
                if share(shot, _character_area(box), white, step=1) > .08]
    return (open_tab(shot) == (.073, "character_enhance")
            and share(shot, MANA_BAR, blue) <= .5 and selected == [1]
            and _growth_patch.margin(shot) >= MARGIN)


def _character_templates():
    global _character_patches
    if _character_patches is None:
        _character_patches = (Patch("character_enhance_header", limit=.45),
                              [Patch(f"character_enhance_gold_button_{i + 1}", limit=.45) for i in range(3)])
    return _character_patches


def _character_area(box):
    left, top, right, bottom = box
    return left / 480, top / 1040, right / 480, bottom / 1040


def character_enhance(shot):
    """The calibrated Enhance header is selected on the Character panel.

    A lit Character menu tab alone cannot distinguish Growth/Promotion.
    Full Battle, unknown headers and ambiguous selected tabs stay unknown.
    """
    if open_tab(shot) != (.073, "character_enhance") or share(shot, MANA_BAR, blue) > .5:
        return False
    header, _ = _character_templates()
    selected = [i for i, box in enumerate(_CHARACTER_TABS)
                if share(shot, _character_area(box), white, step=1) > .08]
    return selected == [0] and header.margin(shot) > 0


def character_enhance_actions(shot):
    """Only paid-row buttons independently observed on the current frame."""
    # The tiny coin crop is calibrated at native 480x1040. Resizing aliases
    # its outline: unsupported sizes stay unknown instead of relaxing it.
    if shot[:2] != (480, 1040) or not character_enhance(shot):
        return []
    _, coins = _character_templates()
    return [{"id": f"enhance_stat_{i + 1}", "move": "enhance_stat", "rect": _character_area(box),
             "semantic_kind": "action", "forbidden": True}
            for i, box in enumerate(_CHARACTER_PAID)
            if share(shot, _character_area(box), orange, step=2) > .55 and coins[i].margin(shot) > 0]


def gold_spend_at(shot, x, y):
    """A user tap/hold inside a freshly recognised gold Enhance button."""
    return any(left <= x <= right and top <= y <= bottom
               for button in character_enhance_actions(shot)
               for left, top, right, bottom in [button["rect"]])


def quest_tab(shot):
    """Read only the selected Quest tab, calibrated on all three real
    annotation captures. No reward/progress/claim reading is implied."""
    global _quest_patches
    if _quest_patches is None:
        _quest_patches = (Patch("quest_title", limit=0.75), {
            "daily": (Patch("quest_tabs_daily", (2, 0, 105, 18), limit=0.75), (55 / WIDTH, 224 / HEIGHT, 160 / WIDTH, 242 / HEIGHT)),
            "repeat": (Patch("quest_tabs_repeat", (138, 0, 109, 18), limit=0.75), (191 / WIDTH, 224 / HEIGHT, 300 / WIDTH, 242 / HEIGHT)),
            "achievement": (Patch("quest_tabs_achievement", (276, 0, 112, 18), limit=0.75), (329 / WIDTH, 224 / HEIGHT, 441 / WIDTH, 242 / HEIGHT)),
        })
    title, tabs = _quest_patches
    if title.margin(shot) <= 0:
        return None
    selected = [name for name, (patch, area) in tabs.items()
                if share(shot, area, white, step=1) > 0.1]
    if len(selected) != 1 or tabs[selected[0]][0].margin(shot) <= 0:
        return None
    return selected[0]


def quest_panel(shot):
    return quest_tab(shot) is not None


def _reader(name):
    """A reader by name: one of this module's, or engraving_screen's."""
    global _engraving, _soul_weapon, _battle_controls
    if name.startswith("battle_controls."):
        if _battle_controls is None:
            with _seen_lock:
                if _battle_controls is None:
                    spec = importlib.util.spec_from_file_location(
                        "cloudphone_plugin_slayer_legend_screens_controls", os.path.join(HERE, "battle_controls.py"))
                    module = importlib.util.module_from_spec(spec)
                    spec.loader.exec_module(module)
                    _battle_controls = module
        return getattr(_battle_controls, name.split(".", 1)[1])
    if name.startswith("soul_weapon."):
        if _soul_weapon is None:
            with _seen_lock:
                if _soul_weapon is None:
                    spec = importlib.util.spec_from_file_location(
                        "cloudphone_plugin_slayer_legend_screens_weapon", os.path.join(HERE, "soul_weapon.py"))
                    module = importlib.util.module_from_spec(spec)
                    spec.loader.exec_module(module)
                    _soul_weapon = module
        return getattr(_soul_weapon, name.split(".", 1)[1])
    if not name.startswith("engraving_screen."):
        return globals()[name]
    if _engraving is None:
        with _seen_lock:
            if _engraving is None:
                spec = importlib.util.spec_from_file_location(
                    "cloudphone_plugin_slayer_legend_screens_engraving", os.path.join(HERE, "engraving_screen.py"))
                module = importlib.util.module_from_spec(spec)
                spec.loader.exec_module(module)
                _engraving = module
    return getattr(_engraving, name.split(".", 1)[1])


def equipment_weapon_tab(shot):
    """Selected-tab evidence only; the registry also requires its real
    Equipment word patch, because other panels can contain bright pixels."""
    return _reader("soul_weapon.tab")(shot) == "weapon"


_accessories_label_patches = None


def equipment_accessories_label(shot):
    """Real old Accessories and current Accessory labels; selection is a
    separate calibrated brightness reading, never inferred from the word."""
    global _accessories_label_patches
    if _accessories_label_patches is None:
        _accessories_label_patches = (
            Patch("equipment_l3_accessories_tabs", (104, 0, 93, 24), limit=.6),
            Patch("equipment_accessory_label_live_480", limit=.6),
        )
    return any(patch.margin(shot) > 0 for patch in _accessories_label_patches)


def equipment_accessories_tab(shot):
    return _reader("soul_weapon.tab")(shot) == "accessories"


def _anchor(spec):
    """A function shot -> margin for one registry anchor."""
    if "patch" in spec:
        return Patch(spec["patch"], spec.get("box"), spec.get("limit", 0.6)).margin
    if "share" in spec:
        area, test, step = globals()[spec["share"]], globals()[spec["test"]], spec.get("step", 2)
        above = "above" in spec
        level = spec["above"] if above else spec["below"]
        key = (spec["share"], spec["test"], step)

        def margin_of(shot):
            shares = _shares.get()
            if shares is None:
                value = share(shot, area, test, step)
            else:
                if key not in shares:
                    shares[key] = share(shot, area, test, step)
                value = shares[key]
            return _share_margin(value, level, above)
        return margin_of
    reader = spec["reader"]
    return lambda shot: 1.0 if _reader(reader)(shot) else -1.0


ANCHORS = {key: [_anchor(spec) for spec in entry["anchors"]] for key, entry in REGISTRY.items()}
PARENT_ANCHORS = {key: [_anchor(spec) for spec in entry["parent_anchors"]]
                  for key, entry in REGISTRY.items() if entry.get("identifies_parent")}
SIGNATURES = {key: [Patch(spec["patch"], spec.get("box")).signature for spec in entry["anchors"] if "patch" in spec]
              for key, entry in REGISTRY.items()}


def margin(shot, key):
    """key's margin on shot: its anchors' lowest, or the first one under 0
    (the others are then not looked at)."""
    low = 1.0
    for anchor in ANCHORS[key]:
        low = min(low, anchor(shot))
        if low <= 0:
            break
    return low


_seen = []


def look(shot):
    """{screen, overlays, margin, plain, margins} of one capture (see above)."""
    width, height, pixels = shot
    with _seen_lock:
        for kept, answer in _seen:
            if kept is pixels and answer["size"] == (width, height):
                return answer
    token = _shares.set({})
    try:
        answer = _look(shot)
    finally:
        _shares.reset(token)
    with _seen_lock:
        _seen.insert(0, (pixels, answer))
        del _seen[CACHE:]
    return answer


def battle_viewport(screen, overlays=(), plain=False):
    """Observed battlefield bounds, separate from screen identity/actions.

    Bounds exclude the persistent top status bar and lower panels/skill
    controls; chat and edge controls may overlay the field. An unmeasured
    panel is unknown, never its parent's size. Shading is independent of
    size. Metadata describes reviewed geometry, not gesture permission.
    """
    unknown = {"size": "unknown", "rect": None, "source": None,
               "calibrated": False, "shaded": None}
    candidates = [name for name in overlays if name not in ("panel", "better_weapon_toast")]

    def ancestors(name):
        found = set()
        while name and name not in found:
            found.add(name)
            name = TREE.get(name, {}).get("parent")
        return found

    deepest = [name for name in candidates
               if not any(name in ancestors(other) for other in candidates if other != name)]
    if len(deepest) > 1:
        return unknown
    if deepest:
        key = deepest[0]
    elif screen == "battle" and ("panel" in overlays or not plain):
        return unknown
    else:
        key = screen
    metadata = REGISTRY.get(key, {}).get("battle_viewport", TREE.get(key, {}).get("battle_viewport", unknown))
    return {**metadata, "rect": list(metadata["rect"]) if metadata.get("rect") is not None else None}


def _look(shot):
    width, height, _ = shot
    margins = {key: margin(shot, key) for key in BASES}
    found = sorted((TIERS[REGISTRY[key]["status"]], -value, key) for key, value in margins.items() if value > 0)
    if found:
        tier, best, screen = found[0]
        rivals = [-value for t, value, _ in found[1:] if t == tier]
        sure = min(-best, -best - max(rivals)) if rivals else -best
    else:
        screen, sure = "unknown", max(margins.values())
    if sure < MARGIN:
        screen = "unknown"
    if screen == "unknown":
        # Some opaque panels dim the battle's emerald below its colour
        # gate. Only a complete independently calibrated overlay can then
        # establish its parent; a title alone never establishes battle.
        parents = []
        for key, anchors in PARENT_ANCHORS.items():
            parent_margin = min(anchor(shot) for anchor in anchors)
            if parent_margin >= MARGIN and margin(shot, key) >= MARGIN:
                parents.append((REGISTRY[key]["over"][0], parent_margin))
        if len(parents) == 1:
            screen, sure = parents[0]
    overlays = []
    for key in OVERLAYS:
        if screen in REGISTRY[key]["over"]:
            margins[key] = margin(shot, key)
            if margins[key] > 0:
                overlays.append(key)
    plain = screen == "battle" and share(shot, MANA_BAR, blue) > 0.5
    answer = {"screen": screen, "overlays": overlays, "margin": round(sure, 3), "plain": plain,
              "margins": {key: round(value, 3) for key, value in margins.items()}, "size": (width, height)}
    answer["battle_viewport"] = battle_viewport(screen, overlays, plain)
    if "quest_panel" in overlays:
        answer["quest_tab"] = quest_tab(shot)
    return answer


def known_name(shot):
    """The navigation.json name of the screen look() recognises, e.g.
    "Soul Weapon Engraving"; None when it is unknown."""
    screen = look(shot)["screen"]
    return None if screen == "unknown" else NAMES.get(screen)


def soul_weapon_over_battle(shot):
    """The Soul Weapon screen is open over the battle."""
    seen = look(shot)
    return seen["screen"] == "battle" and SOUL_WEAPON in seen["overlays"]
