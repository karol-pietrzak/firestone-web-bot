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


class AutoUpgrade:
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
        for slot in self.slots:
            if game.screen() != "main":   # a popup appeared: stop clicking the bottom bar
                return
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
