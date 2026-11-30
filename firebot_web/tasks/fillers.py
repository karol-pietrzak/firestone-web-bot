"""AutoUpgrade and AutoSkill (RULES.md §3): small actions on the main screen while no task is near.

The scheduler calls `tick` only when the main battle screen is showing and no task is due within 30 s.
"""

from __future__ import annotations

import time

from firebot_web.game import Game
from firebot_web.vision import vision as v

# Upgrade cards along the bottom bar, left to right (slot 0 .. 6).
UPGRADE_CARDS = [(12, 610, 135, 708), (337, 610, 460, 708), (465, 610, 588, 708), (593, 610, 716, 708),
                 (721, 610, 844, 708), (849, 610, 972, 708), (977, 610, 1100, 708)]
SKILL_BUTTONS = [(205, 678), (255, 678), (305, 678)]
SKILL_READY_BRIGHTNESS = 150


MODE_BUTTON = (1185, 660)            # cycles: Next milestone -> max -> x1 -> x10 -> x100
MODE_AREA = (1100, 600, 1280, 720)


def card_affordable(img, card: v.Rect) -> bool:
    """A hero card is orange when its upgrade can be paid, grey when not (the portrait is colourful either
    way, so only the card's own background corner is looked at)."""
    import cv2

    x1, y1, x2, _ = card
    hsv = cv2.cvtColor(img[y1 + 4:y1 + 36, x2 - 55:x2 - 6], cv2.COLOR_BGR2HSV)
    return float(((hsv[..., 0] >= 8) & (hsv[..., 0] <= 25) & (hsv[..., 1] > 120)).mean()) > 0.4


def parse_cost(text: str) -> float | None:
    """'7.1e433' / '12500' -> log10 of the cost (the numbers are far beyond float range)."""
    import math
    import re

    m = re.search(r"(\d+(?:\.\d+)?)(?:e(\d+))?", text)
    if not m:
        return None
    mantissa = float(m.group(1))
    if mantissa <= 0:
        return None
    return math.log10(mantissa) + (int(m.group(2)) if m.group(2) else 0)


def card_cost(img, card: v.Rect) -> float | None:
    x1, _, x2, _ = card
    return parse_cost(v.read_text(img, (x1 + 28, 684, x2 - 4, 708), "0123456789.e"))


class AutoUpgrade:
    """Levels up heroes between tasks.

    Strategy "milestone" (default): put the game's buy button in "Next milestone" mode, then buy the cheapest
    affordable milestone among the chosen cards, one per tick. Milestones multiply a hero's attributes, so
    reaching them cheapest-first is the most damage per gold. Strategy "all": click every chosen card in
    whatever mode the game is in.
    """

    name = "auto_upgrade"

    def __init__(self, settings: dict):
        self.settings = settings
        self._last = 0.0

    @property
    def enabled(self) -> bool:
        return bool(self.settings.get("enabled", False))

    @property
    def slots(self) -> list[int]:
        raw = self.settings.get("slots") or list(range(len(UPGRADE_CARDS)))
        return [s for s in raw if isinstance(s, int) and 0 <= s < len(UPGRADE_CARDS)]

    def tick(self, game: Game) -> None:
        interval = float(self.settings.get("interval_seconds", 20))
        if time.time() - self._last < interval:
            return
        self._last = time.time()
        if self.settings.get("strategy", "milestone") == "all":
            self._click_all(game)
        else:
            self._cheapest_milestone(game)

    def _click_all(self, game: Game) -> None:
        for slot in self.slots:
            if game.screen() != "main":   # a popup appeared: stop clicking the bottom bar
                return
            x1, y1, x2, y2 = UPGRADE_CARDS[slot]
            game.click(((x1 + x2) // 2, (y1 + y2) // 2), wait=0.4)

    def _ensure_milestone_mode(self, game: Game) -> bool:
        for _ in range(6):
            img = game.shot()
            if v.recognise(img) != "main":
                return False
            if v.has(img, "upgrade_mode_milestone", MODE_AREA):
                return True
            game.click(MODE_BUTTON, wait=0.6)
        return False

    def _cheapest_milestone(self, game: Game) -> None:
        if not self._ensure_milestone_mode(game):
            return
        img = game.shot()
        options = []
        for slot in self.slots:
            card = UPGRADE_CARDS[slot]
            if card_affordable(img, card):
                cost = card_cost(img, card)
                if cost is not None:
                    options.append((cost, slot))
        if not options:
            return
        _, slot = min(options)
        x1, y1, x2, y2 = UPGRADE_CARDS[slot]
        game.click(((x1 + x2) // 2, (y1 + y2) // 2), wait=0.4)


class AutoSkill:
    name = "auto_skill"

    def __init__(self, settings: dict):
        self.settings = settings
        self._step = 0

    @property
    def enabled(self) -> bool:
        return bool(self.settings.get("enabled", False))

    @property
    def combo(self) -> list[int]:
        raw = str(self.settings.get("combo", "1"))
        steps = [int(p) for p in raw.replace(" ", "").split(",") if p in ("1", "2", "3")]
        return steps[:10]

    def tick(self, game: Game) -> None:
        combo = self.combo
        if not combo:
            return
        step = combo[self._step % len(combo)]
        x, y = SKILL_BUTTONS[step - 1]
        # A skill on cooldown is darkened (brightness ~80-110); a ready one is lit (~200).
        if v.brightness(game.shot(), (x - 14, y - 16, x + 14, y + 16)) > SKILL_READY_BRIGHTNESS:
            game.click((x, y), wait=0.3)
            self._step += 1
