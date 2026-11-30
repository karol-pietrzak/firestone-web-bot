"""Temple of Eternals: start a new run ("Empower now") once it pays off enough. Off by default.

Empowering ends the current run and adds this run's firestones to the Temple, which raises gold earnings for
every later run. The gold gain is about firestones found / Temple firestones (the Temple's bonus scales with
its firestones), so the bot empowers when that ratio reaches the configured percentage and the run has lasted
at least the configured time. It never empowers on an unreadable screen.
"""

from __future__ import annotations

from datetime import datetime, timedelta

from firebot_web.game import Game
from firebot_web.tasks.base import Task
from firebot_web.tasks.more import click_green
from firebot_web.vision import vision as v

FOUND = (970, 198, 1090, 228)
TEMPLE = (620, 510, 735, 540)
RUN_TIME = (970, 158, 1060, 186)
EMPOWER = (780, 300, 1050, 372)
CONFIRM_AREA = (240, 120, 1040, 640)
CHECK_EVERY = timedelta(minutes=30)


def gain_percent(found_log10: float, temple_log10: float) -> float:
    """Approximate gold gain of empowering now, in percent."""
    exponent = found_log10 - temple_log10 + 2   # x100 for percent
    return 0.0 if exponent < -300 else 10 ** min(exponent, 300)


class Temple(Task):
    name = "temple"

    @property
    def min_gain(self) -> float:
        return float(self.settings.get("min_gain_percent", 100))

    @property
    def min_run(self) -> timedelta:
        return timedelta(hours=float(self.settings.get("min_run_hours", 1)))

    def run(self, game: Game) -> datetime:
        img = game.go("temple")
        found, temple = v.read_magnitude(img, FOUND), v.read_magnitude(img, TEMPLE)
        run_time = v.read_duration(img, RUN_TIME, short_is_hm=True)
        if found is None or temple is None or run_time is None:
            game.save_shot("temple-unreadable", img)
            return datetime.now() + CHECK_EVERY
        gain = gain_percent(found, temple)
        print(f"[temple] found 1e{found:.1f}, temple 1e{temple:.1f}, gain ~{gain:.3g}%, run {run_time}")
        if gain < self.min_gain or run_time < self.min_run:
            return datetime.now() + CHECK_EVERY
        if not click_green(game, EMPOWER, limit=1):
            return datetime.now() + CHECK_EVERY
        # The game may ask to confirm: take its green button, keep screenshots of what happened.
        game.save_shot("temple-after-empower")
        if click_green(game, CONFIRM_AREA, limit=1, wait=5.0):
            game.save_shot("temple-after-confirm")
        game.sleep(5)
        return datetime.now() + CHECK_EVERY
