"""Beasts, ancient artifacts and heroes as the game itself describes them, learnt by reading its screens.

Nothing here is a fixed list of game content: what the player owns comes from the server's messages
(net/socket.py CollectionState), and each item's name, rarity and bonuses are read once from its card (again
when its level or rarity changes). A bonus is an icon and a value; the icon's meaning comes from the game's own
tooltip ("Tank specialization: Increases all the main attributes of heroes with tank specialization"), read
the first time that icon is seen and kept with a picture of the icon. A hero's class, attack style,
specialization and resource come from the hero's window. New heroes, beasts, artifacts and bonus kinds the
game adds later are learnt the same way.

A bonus helps the heroes whose class, attack style, specialization or resource its description names; one
that names none of them helps everyone (gold, firestones, all heroes, the guardian, war machines).
"""

from __future__ import annotations

import difflib
import json
import re
import time
from collections import Counter
from pathlib import Path

import cv2
import numpy as np
import pytesseract

from firebot_web import knowledge
from firebot_web.config import ROOT
from firebot_web.vision import vision as v

CATALOG_DIR = ROOT / "data" / "catalog"
ICON_MATCH = 0.85
ICON_SIZE = (40, 40)

Rect = tuple[int, int, int, int]


# --- reading ------------------------------------------------------------------------------------------

def read_words(img: np.ndarray, rect: Rect, white: bool = True, block: bool = False, colour: bool = False) -> str:
    """OCR of words: white text only (names on cards), bright coloured text (a hero's yellow name), or dark
    text on a light background (tooltips)."""
    x1, y1, x2, y2 = rect
    part = img[y1:y2, x1:x2]
    if colour:
        hsv = cv2.cvtColor(part, cv2.COLOR_BGR2HSV)
        mask = ((hsv[..., 2] > 190) & (hsv[..., 1] > 60)).astype(np.uint8) * 255
    elif white:
        hsv = cv2.cvtColor(part, cv2.COLOR_BGR2HSV)
        mask = ((hsv[..., 2] > 185) & (hsv[..., 1] < 70)).astype(np.uint8) * 255
    else:
        gray = cv2.cvtColor(part, cv2.COLOR_BGR2GRAY)
        mask = cv2.threshold(gray, 0, 255, cv2.THRESH_BINARY + cv2.THRESH_OTSU)[1]
        if mask.mean() > 127:
            mask = 255 - mask
    mask = cv2.resize(mask, None, fx=3, fy=3, interpolation=cv2.INTER_CUBIC)
    mask = 255 - cv2.threshold(mask, 127, 255, cv2.THRESH_BINARY)[1]
    mask = cv2.copyMakeBorder(mask, 10, 10, 10, 10, cv2.BORDER_CONSTANT, value=255)
    text = pytesseract.image_to_string(mask, config=f"--psm {6 if block else 7}")
    return " ".join(text.split())


_VALUE = re.compile(r"^\d{1,3}(?:,\d{3})*(?:\.\d+)?%?$")


def read_value(img: np.ndarray, rect: Rect) -> str | None:
    """A bonus value as the game prints it ("6,974%", "4.2%", "3,000"): four readings vote. The game writes
    thousands with a comma, so a dot before exactly three digits is read as one (OCR mixes them up)."""
    x1, y1, x2, y2 = rect
    wider = (x1 + 6, y1 - 2, x2, y2 + 2)
    readings = []
    for reader in (v.read_text, v.read_white_text):
        for r in (rect, wider):
            text = reader(img, r, "0123456789.,%")
            text = re.sub(r"\.(\d{3})(?!\d)", r",\1", text)
            if _VALUE.match(text):
                readings.append(text)
    if not readings:
        return None
    return Counter(readings).most_common(1)[0][0]


def value_number(text: str | None) -> float | None:
    if not text:
        return None
    try:
        return float(text.replace(",", "").rstrip("%"))
    except ValueError:
        return None


def find_tooltip(img: np.ndarray) -> Rect | None:
    """The game's beige tooltip box, if one is open."""
    hsv = cv2.cvtColor(img, cv2.COLOR_BGR2HSV)
    mask = ((hsv[..., 0] >= 10) & (hsv[..., 0] <= 30) & (hsv[..., 1] >= 25) & (hsv[..., 1] <= 90)
            & (hsv[..., 2] >= 185)).astype(np.uint8)
    n, _, stats, _ = cv2.connectedComponentsWithStats(mask)
    boxes = [stats[i] for i in range(1, n) if stats[i][4] > 15000 and stats[i][2] > 250]
    if not boxes:
        return None
    x, y, w, h, _ = max(boxes, key=lambda s: s[4])
    return int(x), int(y), int(x + w), int(y + h)


def read_tooltip(img: np.ndarray) -> tuple[str, str] | None:
    """(title, description) of the open tooltip."""
    box = find_tooltip(img)
    if box is None:
        return None
    x1, y1, x2, y2 = box
    title = _plain(img, (x1 + 8, y1 + 4, x2 - 8, y1 + 38), psm=7)
    text = _plain(img, (x1 + 8, y1 + 38, x2 - 8, y2 - 4), psm=6)
    return title, text


def _plain(img: np.ndarray, rect: Rect, psm: int) -> str:
    """Greyscale OCR without a threshold: the threshold turned "Increases" into "tnereases" (2026-12-11)."""
    x1, y1, x2, y2 = rect
    gray = cv2.resize(cv2.cvtColor(img[y1:y2, x1:x2], cv2.COLOR_BGR2GRAY), None, fx=2, fy=2,
                      interpolation=cv2.INTER_CUBIC)
    gray = cv2.copyMakeBorder(gray, 10, 10, 10, 10, cv2.BORDER_REPLICATE)
    return " ".join(pytesseract.image_to_string(gray, config=f"--psm {psm}").split())


# --- the screens -----------------------------------------------------------------------------------------

class Card:
    """Where an item card shows its name, rarity and six bonuses (icon, value)."""

    def __init__(self, name: Rect, rarity: Rect, slots: list[tuple[Rect, Rect]]):
        self.name, self.rarity, self.slots = name, rarity, slots


def _slots(lefts: tuple[int, int], rights: tuple[int, int], tops: list[int], icon: int, value_w: int) -> list:
    out = []
    for (ix, vx) in (lefts, rights):
        for top in tops:
            out.append(((ix, top, ix + icon, top + icon), (vx, top + 8, vx + value_w, top + icon - 8)))
    return out


BEAST_CARD = Card((740, 568, 1040, 605), (915, 103, 1080, 135),
                  _slots((683, 730), (947, 994), [400, 453, 506], 47, 96))
ARTIFACT_CARD = Card((740, 586, 1040, 624), (930, 388, 1100, 418),
                     _slots((700, 750), (895, 945), [430, 478, 526], 44, 132))

# The list on the left: owned items first, by code, three to a row (2026-12-11, both screens).
GRID = {"beasts": ([180, 330, 478], 170, 140), "artifacts": ([175, 330, 480], 160, 140)}
GRID_VISIBLE_ROWS = 4
CARD_AREA_NEUTRAL = (890, 250)       # the card's picture: a click there only closes a tooltip


def grid_point(kind: str, index: int) -> tuple[int, int] | None:
    xs, top, step = GRID[kind]
    row, col = divmod(index, 3)
    if row >= GRID_VISIBLE_ROWS:
        return None
    return xs[col], top + row * step


# The large art on each card: no rarity background, level or enchant number on it (those change; the page draws
# them from the game's data instead). Square for beasts and artifacts; a hero stands between the two arrows.
ART = {"beasts": (765, 150, 1015, 400), "artifacts": (775, 95, 1005, 325)}
HERO_ART = (205, 150, 425, 470)


def art(img: np.ndarray, rect: Rect) -> np.ndarray:
    x1, y1, x2, y2 = rect
    return img[y1:y2, x1:x2].copy()


# A hero's gear in the hero window, by the game's slot number (0 weapon, 1 chest, 2 boots, 3 wrist, 4 shoulder,
# 5 belt, 6 ring, 7 relic): the ring and relic on top, then two rows of three (2026-12-11).
GEAR_ICONS = {6: (602, 363), 7: (673, 363), 3: (571, 445), 4: (637, 445), 5: (704, 445),
              0: (571, 533), 1: (637, 533), 2: (704, 533)}
GEAR_HALF = 29


def gear_picture(img: np.ndarray, slot: int) -> np.ndarray:
    """A gear icon as the game draws it (its rarity's background, which is the item's real look) with the
    enchant number painted out: the page draws the current level from the game's data instead."""
    x, y = GEAR_ICONS[slot]
    crop = img[y - GEAR_HALF:y + GEAR_HALF, x - GEAR_HALF:x + GEAR_HALF].copy()
    corner = cv2.cvtColor(crop[24:, 24:], cv2.COLOR_BGR2HSV)
    mask = np.zeros(crop.shape[:2], np.uint8)
    mask[24:, 24:] = ((corner[..., 2] > 200) & (corner[..., 1] < 70)).astype(np.uint8) * 255
    mask = cv2.dilate(mask, np.ones((3, 3), np.uint8), iterations=2)
    return cv2.inpaint(crop, mask, 4, cv2.INPAINT_TELEA)


# The game's gear backgrounds by rarity (RGB, sampled 2026-12-11; the same colours as Analytics' tiles).
GEAR_COLOURS = {1: (0xa1, 0x84, 0x59), 2: (0x43, 0x9f, 0x3a), 3: (0x01, 0x3f, 0xc7), 4: (0x80, 0x16, 0xf3),
                5: (0xf5, 0x73, 0x16), 6: (0x81, 0xd7, 0xe0)}


def gear_rarity(img: np.ndarray, slot: int) -> int | None:
    """An item's rarity from its icon's background colour; None for an empty slot (no colour there)."""
    x, y = GEAR_ICONS[slot]
    patch = img[y - 22:y - 14, x - 22:x - 14].reshape(-1, 3)
    b, g, r = (float(v) for v in np.median(patch, axis=0))
    if max(r, g, b) - min(r, g, b) < 40:
        return None
    return min(GEAR_COLOURS, key=lambda k: sum((a - c) ** 2 for a, c in zip(GEAR_COLOURS[k], (r, g, b))))


def gear_signature(img: np.ndarray) -> dict[int, int]:
    return {s: r for s in GEAR_ICONS if (r := gear_rarity(img, s)) is not None}


def match_hero_code(signature: dict[int, int], heroes: list[dict], taken: set[int]) -> int | None:
    """The game's code of the hero whose gear rarities (from the data) are exactly those on screen; None when no
    hero or more than one fits. Lets a hero read by name be tied to the data, new heroes included."""
    fits = [h["code"] for h in heroes if isinstance(h, dict) and h.get("code") not in taken
            and {int(g["s"]): int(g.get("r", 0)) for g in h.get("gearsRaw", []) if "s" in g} == signature]
    return fits[0] if len(fits) == 1 else None


HERO_NAME = (225, 80, 455, 112)
HERO_FIELDS = {"class": (935, 47, 1100, 76), "attack_style": (935, 79, 1100, 108),
               "specialization": (935, 111, 1100, 140), "resource": (935, 143, 1100, 172)}
HERO_NEXT = (445, 325)               # the right arrow beside the hero
PROFILE_FIRST_HERO = (480, 515)      # "My heroes" on the character window's first tab


def _line(gray: np.ndarray) -> str:
    gray = cv2.resize(gray, None, fx=3, fy=3, interpolation=cv2.INTER_CUBIC)
    gray = cv2.copyMakeBorder(gray, 10, 10, 10, 10, cv2.BORDER_REPLICATE)
    text = pytesseract.image_to_string(gray, config="--psm 7")
    return " ".join(re.sub(r"[^A-Za-z' ]", " ", text).split())


def read_plain(img: np.ndarray, rect: Rect) -> str:
    """One line of plain text, greyscale without thresholding: best on the hero window's labels (a threshold
    turned "Spellcaster" into "Spelicaster", 2026-12-11)."""
    x1, y1, x2, y2 = rect
    gray = cv2.cvtColor(img[y1:y2, x1:x2], cv2.COLOR_BGR2GRAY)
    text = _line(gray)
    if not text:        # 3x missed "Mana" on every hero, 2x reads it (2026-12-12)
        big = cv2.resize(gray, None, fx=2, fy=2, interpolation=cv2.INTER_CUBIC)
        text = " ".join(re.sub(r"[^A-Za-z' ]", " ", pytesseract.image_to_string(big, config="--psm 7")).split())
    return text


def read_name(img: np.ndarray, rect: Rect, known: set[str] | None = None) -> str:
    """A hero's yellow name on its grey bar: four readings, the most common wins (greyscale on a tie). Each
    reading alone missed one of seven heroes (Talia, Fini, Luana, Cirilo), never the same one."""
    x1, y1, x2, y2 = rect
    part = img[y1:y2, x1:x2]
    hsv = cv2.cvtColor(part, cv2.COLOR_BGR2HSV)
    readings = [_line(cv2.cvtColor(part, cv2.COLOR_BGR2GRAY)), read_words(img, rect, colour=True),
                _line(255 - part[..., 0]), _line(hsv[..., 2])]
    readings = [" ".join(re.sub(r"[^A-Za-z' ]", " ", r).split()) for r in readings]
    readings = [r for r in readings if len(r) >= 2]
    if not readings:
        return ""
    for r in readings:                     # a reading that is (one letter from) a hero's known name wins
        name = canonical_name(r, known)
        if known and name in known:
            return name
    counts = Counter(readings)
    top = max(counts.values())
    return next(r for r in readings if counts[r] == top)


def canonical_name(name: str, known: set[str] | None) -> str:
    """A known hero's name if `name` is it, or it with one letter misread (Tesseract mixes I, l and t: "tna" for
    Ina, "Fint" for Fini, 2026-12-11); otherwise `name` as read."""
    for k in known or ():
        if len(k) == len(name) and sum(a != b for a, b in zip(k.lower(), name.lower())) <= (1 if len(k) >= 3 else 0):
            return k
    return name


def looks_like_name(name: str) -> bool:
    """A hero's name as the game writes it: capitalised words, the first of three letters or more. Misreads saved
    as heroes on 2026-12-12 ("LT", "aD", "ee eee") are not."""
    return bool(re.fullmatch(r"[A-Z][a-z']{2,}(?: [A-Z][a-z']+)*", name))


def read_hero(img: np.ndarray, known: set[str] | None = None, name: str | None = None) -> dict | None:
    """The hero's name and the four labels of its window. The resource may stay unread: a hero is still known
    by its class, attack style and specialization. `name`: the hero is already known (by its picture)."""
    name = name or read_name(img, HERO_NAME, known)
    fields = {k: read_plain(img, r) for k, r in HERO_FIELDS.items()}
    if not name or not (name in (known or ()) or looks_like_name(name)) \
            or not all(v for k, v in fields.items() if k != "resource"):
        return None
    return {"name": name, **{k: val.lower() for k, val in fields.items()}}


def _replace(path: Path, data: bytes) -> None:
    """Write a file whole: the Analytics page reads the catalog and its pictures while the bot writes them, and a
    half-written file showed as an empty catalog or a broken picture (2026-12-12)."""
    tmp = path.with_name(path.name + ".tmp")
    tmp.write_bytes(data)
    tmp.replace(path)


# --- the catalog ---------------------------------------------------------------------------------------------

class Catalog:
    """data/catalog/catalog.json plus a picture of every bonus icon learnt (data/catalog/icons/<id>.png)."""

    def __init__(self, folder: Path | None = None):
        self.folder = folder or CATALOG_DIR
        self.path = self.folder / "catalog.json"
        try:
            self.data = json.loads(self.path.read_text())
        except (OSError, ValueError):
            self.data = {}
        for key in ("icons", "beasts", "artifacts", "heroes"):
            self.data.setdefault(key, {})
        self._tidy_heroes()
        self._drop_duplicates()
        self._pictures: dict[str, np.ndarray] = {}

    def _drop_duplicates(self) -> None:
        """Items of different codes under one name were read off a card that hadn't changed (2026-12-11): drop
        them, so they are read again."""
        for kind in ("beasts", "artifacts"):
            names = Counter(e.get("name") for e in self.data[kind].values())
            for code in [c for c, e in self.data[kind].items() if names[e.get("name")] > 1]:
                del self.data[kind][code]

    def _tidy_heroes(self) -> None:
        """Rename heroes kept under a misread name (one letter from a known one), and drop their pictures."""
        from firebot_web.analytics.model import HERO_NAMES
        known = set(HERO_NAMES.values())
        for name in list(self.data["heroes"]):
            if name not in known and canonical_name(name, known) == name and not looks_like_name(name):
                self.data["heroes"].pop(name)
                for f in self.folder.glob(f"pictures/*-{slug(name)}-*.png"):
                    f.unlink(missing_ok=True)
                continue
            right = canonical_name(name, known)
            if right != name:
                entry = self.data["heroes"].pop(name)
                self.data["heroes"].setdefault(right, entry)
                self.picture_path(f"hero-{name}-art").unlink(missing_ok=True)

    def save(self) -> None:
        self.folder.mkdir(parents=True, exist_ok=True)
        _replace(self.path, json.dumps(self.data, indent=1, sort_keys=True).encode())

    # icons
    def _pictures_of(self, icon: str) -> list[np.ndarray]:
        if icon not in self._pictures:
            folder = self.folder / "icons"
            files = sorted(folder.glob(f"{icon}.png")) + sorted(folder.glob(f"{icon}~*.png"))
            self._pictures[icon] = [p for p in (cv2.imread(str(f)) for f in files) if p is not None]
        return self._pictures[icon]

    def match_icon(self, crop: np.ndarray) -> str | None:
        crop = cv2.resize(crop, ICON_SIZE)
        best, score = None, ICON_MATCH
        for icon in self.data["icons"]:
            for pic in self._pictures_of(icon):
                s = float(cv2.matchTemplate(crop, pic, cv2.TM_CCOEFF_NORMED).max())
                if s >= score:
                    best, score = icon, s
        return best

    def add_icon(self, crop: np.ndarray, title: str, text: str) -> str:
        """Learn an icon. A title close to one already known (an OCR slip, or the same icon drawn on another
        card's background) adds this picture to that icon instead of making a second one."""
        same = max(((difflib.SequenceMatcher(None, title.lower(), known["title"].lower()).ratio(), icon)
                    for icon, known in self.data["icons"].items()), default=(0.0, None))
        folder = self.folder / "icons"
        folder.mkdir(parents=True, exist_ok=True)
        if same[0] >= 0.85:
            icon = same[1]
            n = len(list(folder.glob(f"{icon}~*.png"))) + 2
            cv2.imwrite(str(folder / f"{icon}~{n}.png"), cv2.resize(crop, ICON_SIZE))
        else:
            icon = re.sub(r"[^a-z0-9]+", "-", title.lower()).strip("-") or "bonus"
            while icon in self.data["icons"]:
                icon += "-x"
            cv2.imwrite(str(folder / f"{icon}.png"), cv2.resize(crop, ICON_SIZE))
            self.data["icons"][icon] = {"title": title, "text": text}
        self._pictures.pop(icon, None)
        return icon

    # pictures: taken from the player's own screens, kept only in the data folder
    def picture_path(self, name: str) -> Path:
        return self.folder / "pictures" / f"{slug(name)}.png"

    def save_picture(self, name: str, img: np.ndarray) -> None:
        path = self.picture_path(name)
        path.parent.mkdir(parents=True, exist_ok=True)
        ok, png = cv2.imencode(".png", img)
        if ok:
            _replace(path, png.tobytes())

    def hero_by_picture(self, art_img: np.ndarray) -> str | None:
        """The known hero whose saved picture this is: short names Tesseract can't read ("Ina" as "eee eee", Fini
        as "LT", Talia as "aD", 2026-12-12) are recognised by their picture instead. The right hero scored 0.81 to
        0.99, the next one 0.74 at most."""
        gray = cv2.cvtColor(art_img, cv2.COLOR_BGR2GRAY).astype(np.float32)
        scores = []
        for name in self.data["heroes"]:
            pic = cv2.imread(str(self.picture_path(f"hero-{name}-art")))
            if pic is None:
                continue
            pic = cv2.cvtColor(cv2.resize(pic, (gray.shape[1], gray.shape[0])), cv2.COLOR_BGR2GRAY).astype(np.float32)
            scores.append((float(cv2.matchTemplate(gray, pic, cv2.TM_CCOEFF_NORMED)[0][0]), name))
        scores.sort(reverse=True)
        if scores and scores[0][0] >= 0.75 and (len(scores) == 1 or scores[0][0] - scores[1][0] >= 0.1):
            return scores[0][1]
        return None

    def picture_url(self, name: str) -> str | None:
        path = self.picture_path(name)
        return f"/catalog/pictures/{path.name}?v={path.stat().st_mtime_ns // 1_000_000}" if path.exists() else None

    # items
    def stale(self, kind: str, owned: dict[int, tuple[int, int]]) -> list[int]:
        """Owned codes to look at in the game: without a picture yet, or (only those the game knowledge doesn't
        list) not read yet or read at another rarity or level. A listed one's bonuses come from the knowledge."""
        known = self.data[kind]
        return sorted(c for c, (r, lvl) in owned.items()
                      if not self.picture_path(f"{kind[:-1]}-{c}-art").exists()
                      or (knowledge.item(kind, c) is None
                          and (str(c) not in known or (known[str(c)].get("r"), known[str(c)].get("l")) != (r, lvl))))

    def refresh(self, kind: str, owned: dict[int, tuple[int, int]]) -> bool:
        """Keep the owned items the game knowledge lists up to date without opening any screen: name, rarity,
        level and bonuses from the knowledge and the game's own list. True when something changed."""
        changed = False
        for code, (r, lvl) in owned.items():
            entry = knowledge.item(kind, code)
            have = self.data[kind].get(str(code), {})
            if entry is None or ((have.get("r"), have.get("l"), have.get("name")) == (r, lvl, entry["name"])
                                 and all("number" in b for b in have.get("bonuses", []))):
                continue
            bonuses = [{"icon": b["id"], "value": b["value"], "number": b["number"]}
                       for b in knowledge.bonuses(kind, code, r, lvl)]
            self.data[kind][str(code)] = {"name": entry["name"], "rarity": knowledge.rarity_name(kind, r) or have.get("rarity"),
                                          "r": r, "l": lvl, "bonuses": bonuses, "read": have.get("read"),
                                          "from": "knowledge"}
            changed = True
        return changed

    def put_item(self, kind: str, code: int, r: int, lvl: int, name: str, rarity: str, bonuses: list) -> None:
        self.data[kind][str(code)] = {"name": name, "rarity": rarity, "r": r, "l": lvl, "bonuses": bonuses,
                                      "read": time.time()}

    def put_hero(self, hero: dict) -> None:
        before = self.data["heroes"].get(hero["name"], {})
        code = hero.get("code") if hero.get("code") is not None else before.get("code")
        wiki = knowledge.hero(hero["name"]) or {}      # the game knowledge wins over a misread word
        self.data["heroes"][hero["name"]] = {k: wiki.get(k) or hero[k] for k in HERO_FIELDS} | {
            "read": time.time(), "gear": hero.get("gear", {}), "code": code,
            "code_tried": code is None}    # no unique match: not read again just for that


def slug(name: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-") or "x"


# --- who a bonus helps ---------------------------------------------------------------------------------------

def group_of(icon: dict) -> str | None:
    """The hero group a bonus names, as one word: "heroes with tank specialization" or a title like "Mana
    heroes" give "tank" / "mana". None: the bonus is for everyone (all heroes, gold, the guardian...)."""
    text, title = icon.get("text", "").lower(), icon.get("title", "").lower().strip()
    m = re.search(r"heroes with ([a-z]+)", text) or re.match(r"^([a-z]+) heroes$", title)
    return m.group(1) if m else None


def helps(icon: dict, hero: dict, known: frozenset[str] = frozenset()) -> bool:
    """Whether a bonus is for this hero's group: its class, attack style, specialization or resource (words read
    from the hero's own window, so groups the game adds later work too). Close spellings count (OCR slips), but
    only for a group no hero has spelled exactly (`known`: every hero's words): "rage" is 0.8 like "ranged", and
    counted Rage heroes bonuses for every ranged hero until 2026-12-26."""
    group = group_of(icon)
    if group is None:
        return False
    if group in known:
        return any(hero.get(k) == group for k in HERO_FIELDS)
    return any(hero.get(k) and difflib.SequenceMatcher(None, group, hero[k]).ratio() >= 0.8 for k in HERO_FIELDS)


def hero_words(heroes: list[dict]) -> frozenset[str]:
    return frozenset(h[k] for h in heroes for k in HERO_FIELDS if h.get(k))


def hero_specific(icon: dict, heroes: list[dict]) -> bool:
    known = hero_words(heroes)
    return any(helps(icon, h, known) for h in heroes)


def totals(bonuses: list[dict]) -> list[dict]:
    """Bonuses combined by stat (their title), biggest first. Percentages multiply, as the game combines its
    beasts and artifacts ((1 + a) x (1 + b) - 1, wiki); plain numbers (spirit) add up. Rows: {title, total, unit ("%" or ""), icon, items: [{item,
    kind, value, picture}]}. A value that doesn't read as a number is listed but not counted (`unread` says how many)."""
    out: dict[str, dict] = {}
    for b in bonuses:
        row = out.setdefault(b["title"], {"title": b["title"], "total": 0.0, "unit": "", "items": [], "unread": 0,
                                          "icon": b.get("icon")})
        row["items"].append({"item": b.get("item"), "kind": b.get("kind"), "value": b.get("value"),
                             "number": b.get("number"), "picture": b.get("picture")})
        n = b.get("number") if b.get("number") is not None else value_number(b.get("value"))   # exact when known
        if n is None:
            row["unread"] += 1
            continue
        if str(b.get("value")).strip().endswith("%"):
            row["unit"] = "%"
            row["total"] = round(((1 + row["total"] / 100) * (1 + n / 100) - 1) * 100, 2)
        else:
            row["total"] = round(row["total"] + n, 2)
    for row in out.values():
        row["items"].sort(key=lambda x: -(x["number"] if x["number"] is not None else value_number(x["value"]) or 0))
    return sorted(out.values(), key=lambda r: (r["unit"] != "%", -r["total"], r["title"]))


def report(catalog: Catalog, owned_beasts=None, owned_artifacts=None, party: set[str] | None = None) -> dict:
    """What the Analytics page shows: each owned beast and artifact with its bonuses (and the heroes each
    helps), and every hero known with the bonuses that help them, most first."""
    heroes = [dict(name=n, **h) for n, h in catalog.data["heroes"].items()]
    icons = catalog.data["icons"]
    items, per_hero, every = [], {h["name"]: [] for h in heroes}, []
    known = hero_words(heroes)
    for kind, owned in (("beasts", owned_beasts), ("artifacts", owned_artifacts)):
        for code, entry in sorted(catalog.data[kind].items(), key=lambda kv: int(kv[0])):
            if owned is not None and int(code) not in owned:
                continue
            bonuses, picture = [], catalog.picture_url(f"{kind[:-1]}-{code}-art")
            wiki = {b["id"]: b for b in (knowledge.item(kind, int(code)) or {}).get("bonuses", [])}
            for b in entry.get("bonuses", []):
                icon = icons.get(b.get("icon") or "", {})
                fact = wiki.get(b.get("icon") or "")
                if fact is not None:          # the knowledge names the group: no guessing from the tooltip's words
                    who = [h["name"] for h in heroes if fact["group"] and fact["group"] in (h.get(k) for k in HERO_FIELDS)]
                else:
                    who = [h["name"] for h in heroes if icon and helps(icon, h, known)]
                bonuses.append({"title": icon.get("title") or (fact or {}).get("title") or "unknown bonus",
                                "text": icon.get("text", ""), "value": b.get("value"), "heroes": who,
                                "icon": f"/catalog/icons/{b['icon']}.png" if b.get("icon") in icons else None})
                source = {"item": entry.get("name"), "kind": kind[:-1], "title": bonuses[-1]["title"],
                          "value": b.get("value"), "number": b.get("number"), "picture": picture,
                          "icon": bonuses[-1]["icon"]}
                every.append({**source, "heroes": who})
                for name in who:
                    per_hero[name].append(dict(source))
            items.append({"kind": kind[:-1], "code": int(code), "name": entry.get("name"), "rarity": entry.get("rarity"),
                          "level": entry.get("l"), "bonuses": bonuses,
                          "picture": picture})
    ranking = sorted(({"hero": h["name"], "class": h.get("class"), "attack_style": h.get("attack_style"),
                       "specialization": h.get("specialization"), "resource": h.get("resource"),
                       "in_party": bool(party and h["name"] in party), "boosts": per_hero[h["name"]],
                       "totals": totals(per_hero[h["name"]]),
                       "picture": catalog.picture_url(f"hero-{h['name']}-art")}
                      for h in heroes),
                     key=lambda r: (-len(r["boosts"]), -sum(value_number(b["value"]) or 0 for b in r["boosts"]),
                                    r["hero"]))
    stats = totals(every)
    for row in stats:     # who a stat helps: the heroes of its group, or everyone ([]) when it names none
        row["heroes"] = sorted({n for b in every if b["title"] == row["title"] for n in b["heroes"]})
    return {"items": items, "heroes": ranking, "known_heroes": len(heroes), "stats": stats}


def _own_game(store) -> dict:
    """What the Knowledge tab marks as the player's: war machines by name, character level, gear power, map rank and
    campaign progress. A part whose data isn't there (or is odd) is left out."""
    from firebot_web.analytics import campaign, goals, squad
    from firebot_web.net.socket import visual_level
    out: dict = {"machines": {}, "level": None, "power": None, "rank": None, "campaign": {"ready": False}}
    if store is None:
        return out
    parts = {
        "machines": lambda: {m["name"]: m for m in squad.from_store(store).get("machines", [])},
        "level": lambda: visual_level(json.dumps(store.get("CharacterLoad") or [])),
        "power": lambda: sum(goals.item_power(g.get("r", 0), g.get("e", 0), g.get("s"))
                             for x in store.get("SetHeroesReply") or [] if isinstance(x, dict)
                             for h in x.get("list", []) for g in h.get("gearsRaw", [])) or None,
        "rank": lambda: next((goals.RANKS[r["name"]][0] for r in reversed(goals.agreed(goals.load_ranks()))
                              if r["name"] in goals.RANKS), None),
        "campaign": lambda: campaign.outlook(store),
    }
    for key, read in parts.items():
        try:
            out[key] = read()
        except (KeyError, TypeError, ValueError, AttributeError):
            pass
    return out


def knowledge_view(catalog: Catalog, store=None) -> dict:
    """The Knowledge tab: everything the bot knows of the game, what the player owns marked, with the bonuses at
    the owned level and rarity, and the pictures taken from the player's screens. `store`: the saved game data."""
    from firebot_web import game_facts
    from firebot_web.analytics import campaign, goals, squad
    mine = _own_game(store)
    data, icons = knowledge.load(), catalog.data["icons"]
    out: dict = {"source": data.get("source"), "license": data.get("license"), "built": data.get("built"),
                 "rules": {k: (data.get("rules", {}).get(k) or {}).get("wiki") for k in knowledge.KINDS}}
    for kind in knowledge.KINDS:
        rows = []
        for entry in data.get(kind, []):
            have = catalog.data[kind].get(str(entry["code"]))
            now = knowledge.bonuses(kind, entry["code"], have["r"], have["l"]) if have else None
            rows.append({"code": entry["code"], "name": entry["name"],
                         "picture": catalog.picture_url(f"{kind[:-1]}-{entry['code']}-art"),
                         "owned": {"rarity": knowledge.rarity_name(kind, have["r"]) or have.get("rarity"),
                                   "level": have["l"]} if have else None,
                         "bonuses": [{"title": b["title"], "group": b["group"],
                                      "base": knowledge.shown(knowledge._number(b["base"]), str(b["base"]).endswith("%")),
                                      "now": now[i]["value"] if now else None,
                                      "icon": f"/catalog/icons/{b['id']}.png" if b["id"] in icons else None}
                                     for i, b in enumerate(entry["bonuses"])]})
        out[kind] = rows
    owned = catalog.data["heroes"]
    out["heroes"] = [{"name": n, **{k: h.get(k) for k in (*HERO_FIELDS, "unlocks_at", "full_name")},
                      "owned": n in owned, "picture": catalog.picture_url(f"hero-{n}-art")}
                     for n, h in sorted(data.get("heroes", {}).items())]
    codes = {v: k for k, v in squad.NAMES.items()}
    out["machines"] = [{"name": n, "damage": d, "health": hp, "armor": a, "kind": kind, "code": codes.get(n),
                        "ability": dict(zip(("does", "pct", "count"), campaign.ABILITIES[n])),
                        "milestone": squad.MILESTONES[n], "owned": mine["machines"].get(n)}
                       for n, (d, hp, a, kind) in sorted(squad.STATS.items())]
    out["machine_rarities"] = [{"rarity": n, "tools": t, "level": lv} for n, t, lv in squad.RARITIES]
    out["missions"] = game_facts.missions(mine["level"], mine["power"])
    out["ranks"] = [{"rank": n, "name": name, "starts_at": start, "missions": count, "silver": silver,
                     "honor_effect": effect, "reached": mine["rank"] is not None and n <= mine["rank"],
                     "now": n == mine["rank"]}
                    for n, (name, start, count, silver, effect) in enumerate(goals.RANK_LIST, 1)]
    stars = mine["campaign"].get("stars")
    rows = mine["campaign"].get("missions") or [{"difficulty": n, "stars": s, "open": False, "won": 0, "mission": 1,
                                                 "enemy": dict(zip(("damage", "health", "armour"), campaign.enemy(n, 1)))}
                                                for n, (_, s) in campaign.DIFFICULTIES.items()]
    out["campaign"] = {"stars": stars, "difficulties": rows,
                       "unlocks": [{"stars": s, "kind": k, "name": n, "reached": stars is not None and stars >= s}
                                   for s, k, n in game_facts.CAMPAIGN_STARS]}
    return out
