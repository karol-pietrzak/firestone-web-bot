"""Temple of Eternals: start a new run ("Empower now") once it pays off enough. Off by default.

Empowering ends the current run and adds this run's firestones to the Temple, which raises gold earnings for
every later run. The bot decides on the game's own numbers: the run's length from the game's data (when the
temple was last empowered) and the gold gain the game prints in the empower popup ("Gold earnings +384.3%").
It empowers only when that gain reaches the configured percentage and the run has lasted the configured time,
and never on an unreadable screen. (It used to estimate the gain from two magnitudes and read the run timer
"30:34" as 30 hours: on 2 Dec it empowered every half hour for a +0% gain.)
"""

from __future__ import annotations

from datetime import datetime, timedelta

from firebot_web.game import Game
from firebot_web.tasks.base import Task, report
from firebot_web.tasks.more import click_green
from firebot_web.vision import vision as v

RUN_TIME = (970, 158, 1060, 186)
EMPOWER = (780, 300, 1050, 372)        # "Empower now" on the temple screen: opens the popup
POPUP_GAIN = (752, 374, 868, 404)      # popup: "Gold earnings +384.3%" for the plain empowerment
POPUP_EMPOWER = (520, 420, 760, 468)   # popup: green "Empower now" (never the 2x one below, it costs an item)
CONFIRM = (640, 450, 840, 510)         # "Are you sure?": green Confirm
CHECK_EVERY = timedelta(minutes=30)


class Temple(Task):
    name = "temple"

    @property
    def min_gain(self) -> float:
        return float(self.settings.get("min_gain_percent", 100))

    @property
    def min_run(self) -> timedelta:
        return timedelta(hours=float(self.settings.get("min_run_hours", 1)))

    def run(self, game: Game) -> datetime:
        # The run's start is in the game's data: too early in a run, wait for the minimum without opening the
        # temple (it was opened every 30 minutes all run long until 2026-12-11).
        known = self._run_time(game, None)
        if known is not None and known < self.min_run:
            return datetime.now() + self.min_run - known + timedelta(minutes=1)
        img = game.go("temple")
        run_time = self._run_time(game, img)
        if run_time is None:
            game.save_shot("temple-unreadable", img)
            return datetime.now() + CHECK_EVERY
        if run_time < self.min_run:
            return datetime.now() + min(CHECK_EVERY, self.min_run - run_time + timedelta(minutes=1))
        if not click_green(game, EMPOWER, limit=1):
            return datetime.now() + CHECK_EVERY
        popup = game.shot()
        gain = popup_gain(popup)
        hours, minutes = divmod(int(run_time.total_seconds()) // 60, 60)
        report(game, f"[temple] run {hours}h{minutes:02d}m, the game offers +{gain}% gold")
        if gain is None or gain < self.min_gain or not v.is_green(popup, POPUP_EMPOWER):
            if gain is None:
                game.save_shot("temple-gain-unreadable", popup)
            game.back_to("temple")
            return datetime.now() + CHECK_EVERY
        x1, y1, x2, y2 = POPUP_EMPOWER
        game.click(((x1 + x2) // 2, (y1 + y2) // 2), wait=1.5)
        confirm = v.find_green_buttons(game.shot(), CONFIRM)
        if not confirm:
            game.save_shot("temple-no-confirm")
            game.back_to("temple")
            return datetime.now() + CHECK_EVERY
        game.click(confirm[0], wait=5.0)
        game.save_shot("temple-empowered")
        return datetime.now() + CHECK_EVERY

    @staticmethod
    def _run_time(game: Game, img) -> timedelta | None:
        """How long this run has lasted: from the game's data if known, else the temple's timer (m:s or h:m:s)."""
        import time

        last = getattr(game.socket, "last_empowerment", None)
        if last:
            return timedelta(seconds=max(0.0, time.time() - last))
        return None if img is None else v.read_duration(img, RUN_TIME)


def popup_gain(img) -> float | None:
    """The gold gain the game offers for empowering now, in percent ("+384.3%" -> 384.3)."""
    text = v.read_text(img, POPUP_GAIN, whitelist="0123456789.,e+%")
    text = text.replace(",", "").replace("%", "").lstrip("+")
    try:
        return float(text)
    except ValueError:
        return None
