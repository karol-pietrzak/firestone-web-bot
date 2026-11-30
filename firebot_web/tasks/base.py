from __future__ import annotations

from datetime import datetime, timedelta
from typing import Any

from firebot_web.game import Game
from firebot_web.vision import vision as v


class Task:
    """One game feature. `run` does the work and returns when the task wants to run again."""

    name: str = ""
    min_level: int = 1

    def __init__(self, settings: dict[str, Any] | None = None):
        self.settings = settings or {}

    @property
    def enabled(self) -> bool:
        return bool(self.settings.get("enabled", False))

    def run(self, game: Game) -> datetime:
        raise NotImplementedError


def now_plus(delta: timedelta | None, fallback: timedelta) -> datetime:
    return datetime.now() + (delta if delta is not None else fallback)


class ClaimButtonTask(Task):
    """A screen with one free claim/train button that shows its cooldown when greyed out.

    Clicks the button if it is active, then reads the cooldown off the button for the next run.
    """

    screen: str = ""
    button: v.Rect = (0, 0, 0, 0)
    timer: v.Rect = (0, 0, 0, 0)
    fallback = timedelta(minutes=30)

    def before_claim(self, game: Game) -> None:
        """Hook for choosing something on the screen first."""

    def run(self, game: Game) -> datetime:
        game.go(self.screen)
        self.before_claim(game)
        img = game.shot()
        if v.recognise(img) != self.screen:
            # Something (a popup) covers the screen: never press blindly through it.
            game.save_shot(f"{self.name}-covered", img)
            return now_plus(None, self.fallback)
        if v.is_free_button(img, self.button):
            x1, y1, x2, y2 = self.button
            game.click(((x1 + x2) // 2, (y1 + y2) // 2), wait=2.0)
            game.back_to(self.screen)  # a reward popup may open on claim
            img = game.shot()
            if v.is_free_button(img, self.button):
                game.save_shot(f"{self.name}-still-active", img)
        return now_plus(v.read_duration(img, self.timer), self.fallback)
