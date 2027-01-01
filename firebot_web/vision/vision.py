"""Reading the game picture. All coordinates are in the game's 1280x720 space."""

from __future__ import annotations

import json
import re
from dataclasses import dataclass
from datetime import timedelta
from functools import lru_cache
from pathlib import Path

import cv2
import numpy as np
import pytesseract

TEMPLATES = Path(__file__).resolve().parent / "templates"


def _use_bundled_tesseract() -> None:
    """The packaged app carries its own Tesseract (bin/, lib/, tessdata/) so users don't install it."""
    import os
    import sys

    bundled = Path(getattr(sys, "_MEIPASS", "")) / "tesseract"
    exe = bundled / ("tesseract.exe" if sys.platform == "win32" else "tesseract")
    if getattr(sys, "frozen", False) and exe.exists():
        pytesseract.pytesseract.tesseract_cmd = str(exe)
        os.environ["TESSDATA_PREFIX"] = str(bundled / "tessdata")
        return
    # From source on Apple Silicon: prefer the native Homebrew build over an Intel one earlier in PATH.
    import platform

    native = Path("/opt/homebrew/bin/tesseract")
    if sys.platform == "darwin" and platform.machine() == "arm64" and native.exists():
        pytesseract.pytesseract.tesseract_cmd = str(native)


_use_bundled_tesseract()
# Matching runs one picture at a time; OpenCV's thread pool over every core only made each search burn all
# of them at once (the bot took 160 % of an M2 Max on 2026-12-14).
cv2.setNumThreads(2)
GAME_SIZE = (1280, 720)

Rect = tuple[int, int, int, int]  # x1, y1, x2, y2

# Popups first: they sit on top of a screen whose anchor is still visible behind them.
SCREEN_ORDER = [
    "wm_crew", "wm_squad", "wm_mission", "mission_preview", "engineer_menu", "expeditions", "beasts", "artifacts",
    "hero", "hall_of_heroes",
    "tavern_menu", "tavern_market", "tavern", "scarab_market", "scarab", "chaos_rift",
    "main", "town", "map", "warfront", "library", "meteorite", "magic_quarter", "alchemist", "oracle", "oracle_market", "engineer",
    "guild", "guild_market", "arcane_crystal", "store", "bag_chests", "bag", "temple", "profile", "battle_pass", "mailbox", "events", "wm_daily", "wm_liberation", "wm_dungeon",
]
MATCH_THRESHOLD = 0.85
# Other looks of a screen's anchor, any of which recognises it.
ALTERNATES = {"main": ("main_alt",), "warfront": ("warfront_alt",)}
# A screen recognised below this is still recognised, but its anchor is close to failing (the main screen
# drifted from 0.98 to 0.846 on 2026-12-10 and the bot got "lost"): such matches are kept for a warning.
WEAK_SCORE = 0.88
_weak: dict[str, tuple[float, np.ndarray]] = {}


@lru_cache(maxsize=None)
def template(name: str) -> np.ndarray:
    img = cv2.imread(str(TEMPLATES / f"{name}.png"))
    if img is None:
        raise FileNotFoundError(f"Template {name} missing; run tools/make_templates.py")
    return img


# Screen anchors sit in one place: they are looked for within this margin of it, not over the whole picture
# (a whole-picture search for every screen cost a CPU second for each look at the screen).
ANCHOR_MARGIN = 40


@lru_cache(maxsize=None)
def anchors() -> dict[str, Rect]:
    path = TEMPLATES / "anchors.json"
    return {k: tuple(r) for k, r in json.loads(path.read_text()).items()} if path.exists() else {}


def anchor_region(name: str) -> Rect | None:
    at = anchors().get(name)
    if at is None:
        return None
    x1, y1, x2, y2 = at
    m = ANCHOR_MARGIN
    return max(0, x1 - m), max(0, y1 - m), min(GAME_SIZE[0], x2 + m), min(GAME_SIZE[1], y2 + m)


def match(img: np.ndarray, name: str, region: Rect | None = None) -> tuple[float, tuple[int, int]]:
    """Best match score of a template, and the centre of the match in game coordinates."""
    t = template(name)
    ox, oy = 0, 0
    if region is None and img.shape[:2] == (GAME_SIZE[1], GAME_SIZE[0]):
        region = anchor_region(name)
    if region:
        x1, y1, x2, y2 = region
        img, ox, oy = img[y1:y2, x1:x2], x1, y1
    if img.shape[0] < t.shape[0] or img.shape[1] < t.shape[1]:
        return 0.0, (0, 0)
    result = cv2.matchTemplate(img, t, cv2.TM_CCOEFF_NORMED)
    # The normalised score ignores overall brightness, so a screen dimmed behind a popup would still
    # "match". Reject matches much darker (or brighter) than the reference image, and look at the next
    # best place instead: a popup's own X sits in front of the dimmed X of the screen behind it.
    for _ in range(4):
        _, score, _, loc = cv2.minMaxLoc(result)
        patch = img[loc[1]:loc[1] + t.shape[0], loc[0]:loc[0] + t.shape[1]]
        ratio = (float(patch.mean()) + 1) / (float(t.mean()) + 1)
        if 0.75 <= ratio <= 1.33:
            break
        x, y = loc
        result[max(0, y - t.shape[0] // 2):y + t.shape[0] // 2 + 1,
               max(0, x - t.shape[1] // 2):x + t.shape[1] // 2 + 1] = -1.0
        score = 0.0
    return float(score), (ox + loc[0] + t.shape[1] // 2, oy + loc[1] + t.shape[0] // 2)


def has(img: np.ndarray, name: str, region: Rect | None = None, threshold: float = MATCH_THRESHOLD) -> bool:
    return match(img, name, region)[0] >= threshold


MAP_CLOSE = (1227, 40)        # the map's own large X; a popup over the map has a small X elsewhere
PREVIEW_CLOSE = (1023, 148)   # a mission preview's X


# The library's two tabs are the same side panel; only the gold ring around the selected tab's icon tells them
# apart. The panel's picture alone scored 0.878 as Firestone and 0.890 as Meteorite with the Meteorite tab open
# (2026-12-29 to 2027-01-01), so the bot stayed there and left the Firestone research waiting.
LIBRARY_TABS = {"meteorite": (1207, 301), "library": (1207, 418)}     # each tab's icon centre


def library_tab(img: np.ndarray) -> str:
    """Which of the library's tabs is selected, on a picture already known to show the library."""
    def gold(centre: tuple[int, int]) -> float:
        cx, cy = centre
        box = cv2.cvtColor(img[cy - 38:cy + 39, cx - 38:cx + 39], cv2.COLOR_BGR2HSV)
        yy, xx = np.mgrid[-38:39, -38:39]
        r = np.hypot(xx, yy)
        ring = box[(r > 31) & (r < 37)]
        return float(((ring[:, 0] >= 10) & (ring[:, 0] <= 30) & (ring[:, 1] > 100)).mean())
    return max(LIBRARY_TABS, key=lambda tab: gold(LIBRARY_TABS[tab]))


def recognise(img: np.ndarray) -> str | None:
    """Which known screen is showing, or None."""
    for screen in SCREEN_ORDER:
        best = max(match(img, f"screen_{name}")[0] for name in (screen, *ALTERNATES.get(screen, ())))
        if best >= MATCH_THRESHOLD:
            if screen in LIBRARY_TABS and library_tab(img) != screen:
                continue
            if best < WEAK_SCORE and screen not in _weak:
                _weak[screen] = (best, img.copy())
            return _popup_over_map(img) if screen == "map" else screen
    return None


def nearest(img: np.ndarray) -> tuple[str, float]:
    """The screen whose anchor matches best, and how well: says what a screen not recognised came close to."""
    return max(((screen, max(match(img, f"screen_{name}")[0] for name in (screen, *ALTERNATES.get(screen, ()))))
                for screen in SCREEN_ORDER), key=lambda sc: sc[1])


def take_weak() -> dict[str, tuple[float, np.ndarray]]:
    """Screens recognised only just (score, screenshot) since the last call."""
    weak = dict(_weak)
    _weak.clear()
    return weak


def _near(a: tuple[int, int], b: tuple[int, int], d: int = 15) -> bool:
    return abs(a[0] - b[0]) <= d and abs(a[1] - b[1]) <= d


def _popup_over_map(img: np.ndarray) -> str | None:
    """The map shows through around a popup, so a popup's own X decides. A reward icon's tooltip can cover
    the preview's "Mission Rewards" title (2026-12-09): taken for the map, the preview stayed open and the
    next click landed on its gem "Speed up" button."""
    score, point = match(img, "close_small")
    if score < 0.8 or _near(point, MAP_CLOSE):
        return "map"
    return "mission_preview" if _near(point, PREVIEW_CLOSE) else None


def find_close_button(img: np.ndarray) -> tuple[int, int] | None:
    """The X button of the top-most window: a popup's small X wins over the screen's large X behind it."""
    for name in ("close_small", "close_large"):
        score, point = match(img, name)
        if score >= 0.8:
            return point
    return None


def is_active(img: np.ndarray, rect: Rect, min_colourful: float = 0.25) -> bool:
    """Whether a button is enabled: the game greys disabled buttons out, active ones are colourful."""
    x1, y1, x2, y2 = rect
    hsv = cv2.cvtColor(img[y1:y2, x1:x2], cv2.COLOR_BGR2HSV)
    return float((hsv[..., 1] > 90).mean()) >= min_colourful


def is_free_button(img: np.ndarray, rect: Rect) -> bool:
    """An enabled button that is safe to press: colourful, green or blue, and showing no gems.

    The game draws paid buttons orange and puts a pink gem icon on them; enabled free buttons are green or
    blue; disabled ones are grey. Use this (or `is_green`) for anything the bot clicks; `is_active` alone
    would also accept a paid button.
    """
    x1, y1, x2, y2 = rect
    hsv = cv2.cvtColor(img[y1:y2, x1:x2], cv2.COLOR_BGR2HSV)
    h, sat, val = hsv[..., 0], hsv[..., 1], hsv[..., 2]
    colourful = (sat > 90) & (val > 80)
    if float(colourful.mean()) < 0.25:
        return False                                   # grey: disabled
    orange = colourful & (h >= 5) & (h <= 25)
    gem = colourful & (h >= 140) & (h <= 170)
    free = colourful & (h >= 35) & (h <= 130)          # green .. blue
    return float(orange.mean()) < 0.1 and float(gem.mean()) < 0.02 and float(free.mean()) >= 0.25


def is_free_speedup(img: np.ndarray, rect: Rect) -> bool:
    """A running map mission's Speed up in its last minutes: the same orange as the paid one, but it says
    "Free" and shows no gem (2026-12-11). Both are checked; colour alone would also accept the paid one."""
    x1, y1, x2, y2 = rect
    hsv = cv2.cvtColor(img[y1:y2, x1:x2], cv2.COLOR_BGR2HSV)
    h, sat, val = hsv[..., 0], hsv[..., 1], hsv[..., 2]
    gem = (sat > 90) & (val > 80) & (h >= 140) & (h <= 170)
    return float(gem.mean()) < 0.01 and has(img, "map_free_word", rect, threshold=0.9)


def is_free_orange_button(img: np.ndarray, rect: Rect) -> bool:
    """A big orange button that only says "Free" (the alchemist's experiment in its last minute, 2026-12-14): almost
    all orange, no gem, and the word read off it. The paid "Speed up" is half orange with a pink gem and a price."""
    x1, y1, x2, y2 = rect
    hsv = cv2.cvtColor(img[y1:y2, x1:x2], cv2.COLOR_BGR2HSV)
    h, sat, val = hsv[..., 0], hsv[..., 1], hsv[..., 2]
    gem = (sat > 90) & (val > 80) & (h >= 140) & (h <= 170)
    orange = (h >= 5) & (h <= 22) & (sat > 120) & (val > 150)
    if float(gem.mean()) >= 0.01 or float(orange.mean()) < 0.6:
        return False
    return read_white_text(img, rect, whitelist="FrePpdSeu ").replace(" ", "").lower() == "free"


def brightness(img: np.ndarray, rect: Rect) -> float:
    """Mean brightness (0-255) of an area: the game darkens buttons that are cooling down."""
    x1, y1, x2, y2 = rect
    return float(cv2.cvtColor(img[y1:y2, x1:x2], cv2.COLOR_BGR2HSV)[..., 2].mean())


def _green_mask(hsv: np.ndarray) -> np.ndarray:
    return (hsv[..., 0] >= 35) & (hsv[..., 0] <= 85) & (hsv[..., 1] > 90) & (hsv[..., 2] > 80)


def is_green(img: np.ndarray, rect: Rect, min_fraction: float = 0.3) -> bool:
    """Whether a button is the game's green "go" button (free actions), never an orange paid one."""
    x1, y1, x2, y2 = rect
    hsv = cv2.cvtColor(img[y1:y2, x1:x2], cv2.COLOR_BGR2HSV)
    return float(_green_mask(hsv).mean()) >= min_fraction


def find_green_buttons(img: np.ndarray, rect: Rect, min_area: int = 1500,
                       min_height: int = 30) -> list[tuple[int, int]]:
    """Centres of green button-sized areas inside `rect`, top to bottom. The game draws free actions
    (Claim, Start, Check in) green; paid ones are orange or show gems, so they never qualify."""
    x1, y1, x2, y2 = rect
    hsv = cv2.cvtColor(img[y1:y2, x1:x2], cv2.COLOR_BGR2HSV)
    mask = _green_mask(hsv).astype(np.uint8) * 255
    mask = cv2.morphologyEx(mask, cv2.MORPH_CLOSE, cv2.getStructuringElement(cv2.MORPH_RECT, (9, 9)))
    n, _, stats, centroids = cv2.connectedComponentsWithStats(mask)
    out = []
    for i in range(1, n):
        x, y, w, h, area = stats[i]
        # Buttons are wide, solid shapes at least ~35 px tall; green icons and text are small or thin, and
        # green progress bars (~25 px) are too low.
        if area >= min_area and w >= 60 and min_height <= h <= 90 and area / (w * h) > 0.5:
            out.append((x1 + int(centroids[i][0]), y1 + int(centroids[i][1])))
    return sorted(out, key=lambda p: (p[1], p[0]))


# --- text ---------------------------------------------------------------------------------------

_DURATION = re.compile(r"(?:(\d+)d\s*)?(\d{1,2}):(\d{2})(?::(\d{2}))?")


def parse_duration(text: str, short_is_hm: bool = False) -> timedelta | None:
    """'1:02:03' / '02:03' / '2d 1:02:03' -> timedelta. A two-part value is m:s unless short_is_hm."""
    m = _DURATION.search(text)
    if not m:
        return None
    days, a, b, c = m.groups()
    days = int(days or 0)
    if c is not None:
        h, mi, s = int(a), int(b), int(c)
    elif short_is_hm:
        h, mi, s = int(a), int(b), 0
    else:
        h, mi, s = 0, int(a), int(b)
    return timedelta(days=days, hours=h, minutes=mi, seconds=s)


def read_text(img: np.ndarray, rect: Rect, whitelist: str = "0123456789:d") -> str:
    x1, y1, x2, y2 = rect
    g = cv2.cvtColor(img[y1:y2, x1:x2], cv2.COLOR_BGR2GRAY)
    g = cv2.resize(g, None, fx=3, fy=3, interpolation=cv2.INTER_CUBIC)
    b = cv2.threshold(g, 0, 255, cv2.THRESH_BINARY + cv2.THRESH_OTSU)[1]
    if b.mean() < 127:  # make the text dark on light, which Tesseract prefers
        b = 255 - b
    return pytesseract.image_to_string(b, config=f"--psm 7 -c tessedit_char_whitelist={whitelist}").strip()


def read_white_text(img: np.ndarray, rect: Rect, whitelist: str = "0123456789:d") -> str:
    """OCR of white text only: robust on timers drawn over coloured or grey progress bars."""
    x1, y1, x2, y2 = rect
    hsv = cv2.cvtColor(img[y1:y2, x1:x2], cv2.COLOR_BGR2HSV)
    mask = ((hsv[..., 2] > 185) & (hsv[..., 1] < 70)).astype(np.uint8) * 255
    mask = cv2.resize(mask, None, fx=3, fy=3, interpolation=cv2.INTER_CUBIC)
    mask = 255 - cv2.threshold(mask, 127, 255, cv2.THRESH_BINARY)[1]
    mask = cv2.copyMakeBorder(mask, 10, 10, 10, 10, cv2.BORDER_CONSTANT, value=255)
    return pytesseract.image_to_string(mask, config=f"--psm 7 -c tessedit_char_whitelist={whitelist}").strip()


_FULL_TIME = re.compile(r"(?:\d+d\s*)?\d{1,2}(?::\d{2}){1,2}")


def read_duration(img: np.ndarray, rect: Rect, short_is_hm: bool = False) -> timedelta | None:
    """Read a timer two ways (contrast threshold, and white text only) and keep the best reading.

    A reading counts only if it is a well-formed time as a whole ('52:45', '1:02:03', '2d 4:05'); OCR
    sometimes drops a digit or inserts a stray one ('52:415'), and a malformed reading is never trusted
    over a well-formed one. Among well-formed readings, the one with more digits wins (a dropped leading
    digit is the common error). If neither is well-formed, the old lenient search is the fallback.
    """
    texts = [read_text(img, rect), read_white_text(img, rect)]
    valid = [t.strip() for t in texts if _FULL_TIME.fullmatch(t.strip())]
    if valid:
        best = max(valid, key=lambda t: sum(ch.isdigit() for ch in t))
        return parse_duration(best, short_is_hm)
    best_value: timedelta | None = None
    best_digits = -1
    for text in texts:
        m = _DURATION.search(text)
        if not m:
            continue
        digits = sum(ch.isdigit() for ch in m.group(0))
        if digits > best_digits:
            best_value, best_digits = parse_duration(m.group(0), short_is_hm), digits
    return best_value


# --- map mission pins ----------------------------------------------------------------------------

MAP_AREA: Rect = (200, 60, 1170, 676)
# Buttons and panels drawn over the map: a pin "found" there is not looked at.
MAP_UI: list[Rect] = [
    (0, 0, 400, 130),        # commander level
    (0, 130, 200, 720),      # running missions panel
    (700, 0, 1280, 60),      # squads and currencies
    (1170, 255, 1280, 465),  # Warfront / Engineer buttons
    (1200, 565, 1270, 630),  # chat
    (0, 665, 290, 720),      # "New missions in"
    (845, 660, 1280, 720),   # zoom slider, Rank List
    (285, 662, 845, 720),    # "Your squads are idling!" banner
]


@dataclass(frozen=True)
class Pin:
    x: int
    y: int


def find_pin_candidates(img: np.ndarray) -> list[Pin]:
    """Round mission icons standing on a light base. Over-inclusive on purpose: a candidate counts as a
    mission only once clicking it opens the mission preview."""
    gray = cv2.medianBlur(cv2.cvtColor(img, cv2.COLOR_BGR2GRAY), 3)
    hsv = cv2.cvtColor(img, cv2.COLOR_BGR2HSV)
    found: list[tuple[int, int, float]] = []
    for sensitivity in (12, 15):
        circles = cv2.HoughCircles(gray, cv2.HOUGH_GRADIENT, dp=1, minDist=25, param1=100,
                                   param2=sensitivity, minRadius=18, maxRadius=25)
        for x, y, r in ([] if circles is None else circles[0]):
            x, y, r = int(x), int(y), int(r)
            x1, y1, x2, y2 = MAP_AREA
            if not (x1 < x < x2 and y1 < y < y2):
                continue
            if any(ux1 <= x <= ux2 and uy1 <= y + r <= uy2 for ux1, uy1, ux2, uy2 in MAP_UI):
                continue
            stand = hsv[y + r + 6:y + r + 20, x - 8:x + 9]
            base = float(((stand[..., 1] < 90) & (stand[..., 2] > 140)).mean()) if stand.size else 0.0
            disk = hsv[y - r // 2:y + r // 2, x - r // 2:x + r // 2]
            colourful = float((disk[..., 1] > 100).mean()) if disk.size else 0.0
            if base > 0.35 and colourful > 0.12:
                found.append((x, y, base))
    pins: list[Pin] = []
    for x, y, _ in sorted(found, key=lambda p: -p[2]):
        if all(abs(x - p.x) > 20 or abs(y - p.y) > 20 for p in pins):
            pins.append(Pin(x, y))
    return pins


_SCI = re.compile(r"(\d+(?:\.\d+)?)(?:e(\d+))?")


def read_magnitude(img: np.ndarray, rect: Rect) -> float | None:
    """Read a game number such as '2.27e229' or '12500' and return log10 of it (the numbers are far beyond
    float range). Tries both OCR ways and keeps a full match, preferring one with an exponent."""
    import math

    best = None
    for text in (read_text(img, rect, "0123456789.e"), read_white_text(img, rect, "0123456789.e")):
        m = _SCI.fullmatch(text.strip())
        if not m or float(m.group(1)) <= 0:
            continue
        value = math.log10(float(m.group(1))) + (int(m.group(2)) if m.group(2) else 0)
        if best is None or (m.group(2) and not best[1]):
            best = (value, bool(m.group(2)))
    return None if best is None else best[0]


def read_count(img: np.ndarray, rect: Rect) -> int | None:
    """A small whole number such as a currency count. Both OCR ways: a single white digit on a dark field
    (an "8" in the Chaos rift, 2026-12-09) is missed by one of them."""
    for text in (read_white_text(img, rect, "0123456789"), read_text(img, rect, "0123456789")):
        if text.strip().isdigit():
            return int(text.strip())
    return None


VOID_CRYSTAL_BAR = (740, 0, 830, 50)   # where the Hall of heroes shows its void crystal icon
_THOUSANDS = re.compile(r"\d{1,3}(?:,\d{3})*")


def read_void_crystals(img: np.ndarray) -> int | None:
    """The void crystal balance at the top of the Hall of heroes (any of its tabs), or None when it isn't
    showing. The game sends the balance only when it loads, and gear from chests turns into crystals without a
    message, so this number on screen is the only up-to-date one (2026-12-15)."""
    score, (cx, cy) = match(img, "void_crystal_icon", VOID_CRYSTAL_BAR)
    if score < 0.9:
        return None
    text = read_white_text(img, (cx + 19, cy - 13, cx + 101, cy + 15), "0123456789,")
    return int(text.replace(",", "")) if _THOUSANDS.fullmatch(text) else None
