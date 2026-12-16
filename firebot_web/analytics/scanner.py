"""Reads the Hall of heroes enchanting screens (gear, jewels, soulstones) row by row.

Each row shows: an item icon with its level, a description ("Increases the damage of all heroes"), the
current effect and the effect after the next enchant, and an Enchant button with its cost. The game's own
numbers are used as they are, so no formula is needed for any level, item kind or rarity.
"""

from __future__ import annotations

import re
from dataclasses import asdict, dataclass

import cv2
import numpy as np
import pytesseract

from firebot_web.vision import vision as v

LIST_TOP, LIST_BOTTOM = 175, 600
SUBTABS = {"gear": (440, 268), "jewels": (440, 365), "soulstones": (440, 460)}
CURRENCY = {"gear": "void crystals", "jewels": "jewel dust", "soulstones": "soulstone dust"}
_NUM = re.compile(r"\+?\s*([\d][\d,\.]*)\s*%")


@dataclass
class Row:
    kind: str                 # gear | jewels | soulstones
    description: str
    level: int | None
    effect: float | None      # percent, as shown (+1,463,900% -> 1463900)
    next_effect: float | None
    cost: int | None
    can_enchant: bool         # green button: affordable and not capped
    capped: bool              # "requires higher rarity item"
    y: int = 0                # the row's Enchant button (its label), to click it

    @property
    def scope(self) -> str:
        d = self.description.lower()
        if "war machine" in d:
            return "war machine"
        return "all" if "all heroes" in d else "hero"

    @property
    def attributes(self) -> list[str]:
        d = self.description.lower()
        attrs = [a for a in ("damage", "health", "armor") if a in d]
        if "gold" in d:
            attrs.append("gold")
        return attrs

    @property
    def multiplier(self) -> float | None:
        if self.effect is None or self.next_effect is None:
            return None
        return (1 + self.next_effect / 100) / (1 + self.effect / 100)

    def to_dict(self) -> dict:
        d = asdict(self)
        d.update(scope=self.scope, attributes=self.attributes, multiplier=self.multiplier)
        return d


def enchant_buttons(img: np.ndarray) -> list[int]:
    """y of every row's Enchant button (its white label), top to bottom."""
    x1, x2 = 1110, 1245
    hsv = cv2.cvtColor(img[LIST_TOP:LIST_BOTTOM, x1:x2], cv2.COLOR_BGR2HSV)
    white = ((hsv[..., 2] > 200) & (hsv[..., 1] < 60)).astype(np.uint8) * 255
    white = cv2.morphologyEx(white, cv2.MORPH_CLOSE, cv2.getStructuringElement(cv2.MORPH_RECT, (9, 3)))
    n, _, stats, _ = cv2.connectedComponentsWithStats(white)
    ys = [LIST_TOP + y + h // 2 for x, y, w, h, _ in stats[1:] if 60 <= w <= 110 and 12 <= h <= 30 and x < 40]
    return sorted(ys)


def green_button(img: np.ndarray, rect: v.Rect) -> bool:
    """A green Enchant button: the dust is there. Jewel dust's icon on it is orange, which `is_free_button`
    takes for a paid button (2026-12-16: every jewel row read as not affordable), so here only the green and the
    absence of a gem count."""
    x1, y1, x2, y2 = rect
    hsv = cv2.cvtColor(img[y1:y2, x1:x2], cv2.COLOR_BGR2HSV)
    gem = (hsv[..., 1] > 90) & (hsv[..., 2] > 80) & (hsv[..., 0] >= 140) & (hsv[..., 0] <= 170)
    return v.is_green(img, rect, 0.3) and float(gem.mean()) < 0.02


def _ocr(img: np.ndarray, rect: v.Rect, config: str) -> str:
    x1, y1, x2, y2 = rect
    g = cv2.cvtColor(img[y1:y2, x1:x2], cv2.COLOR_BGR2GRAY)
    g = cv2.resize(g, None, fx=2, fy=2, interpolation=cv2.INTER_CUBIC)
    b = cv2.threshold(g, 0, 255, cv2.THRESH_BINARY + cv2.THRESH_OTSU)[1]
    if b.mean() < 127:
        b = 255 - b
    return pytesseract.image_to_string(b, config=config).strip()


def _number(text: str) -> float | None:
    digits = re.sub(r"[^\d.]", "", text.replace(",", ""))
    try:
        return float(digits) if digits else None
    except ValueError:
        return None


def read_rows(img: np.ndarray, kind: str) -> list[Row]:
    rows = []
    for y in enchant_buttons(img):
        if y - 30 < LIST_TOP or y + 56 > LIST_BOTTOM:
            continue  # cut off by the list edge: read it after scrolling
        description = " ".join(_ocr(img, (575, y - 34, 1000, y + 24), "--psm 6").split())
        effect_line = v.read_white_text(img, (600, y + 25, 1000, y + 56), "0123456789,%+")
        effects = [float(m.replace(",", "")) for m in _NUM.findall(effect_line)] or \
                  [float(m.replace(",", "")) for m in _NUM.findall(_ocr(img, (600, y + 25, 1000, y + 56), "--psm 7"))]
        cost = _number(v.read_white_text(img, (1150, y + 14, 1238, y + 46), "0123456789,"))
        level_text = v.read_white_text(img, (533, y + 28, 568, y + 58), "0123456789")
        tail = _ocr(img, (580, y + 56, 1240, y + 86), "--psm 7").lower() if y + 86 < LIST_BOTTOM else ""
        rows.append(Row(
            kind=kind, description=description,
            level=int(level_text) if level_text.isdigit() else None,
            effect=effects[0] if len(effects) >= 1 else None,
            next_effect=effects[1] if len(effects) >= 2 else None,
            cost=int(cost) if cost is not None else None,
            can_enchant=(green_button if kind == "jewels" else v.is_free_button)(img, (1112, y - 25, 1243, y + 50)),
            capped="requires" in tail or "rarity" in tail, y=y,
        ))
    return rows
