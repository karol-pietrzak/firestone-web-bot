"""Temple of Eternals: start a new run ("Empower now") once it pays off enough. Off by default.

Empowering ends the current run and adds this run's firestones to the Temple, which raises gold earnings for
every later run. The bot decides on the game's own numbers: the run's length from the game's data (when the
temple was last empowered) and the gold gain the game prints in the empower popup ("Gold earnings +384.3%").
It never empowers on an unreadable screen. (It used to estimate the gain from two magnitudes and read the run timer
"30:34" as 30 hours: on 2 Dec it empowered every half hour for a +0% gain.)

When: by default once the gain stops growing fast ("slowdown", since 0.40.0). The offered gain keeps rising after the
stage stops climbing (16 Dec: stage 2127 from 3h32m, +65% then +317% at 6h02m; 17 Dec: +246% at 3h31m, +619% at
4h01m), so a fixed time or percentage ends runs while firestones still pour in, or keeps them long after. The bot
waits until the run's best stage has not risen for STALL, then reads the popup every CHECK and empowers when the last
half hour added less to log10(1 + gain) per hour than the run has on average: staying would make every hour of
play worth less. "Run at least" and "gain at least" stay as floors; "Run at most" ends a run that never slows down.
Off, it empowers as soon as the gain reaches the percentage after the minimum run time (the old rule).
"""

from __future__ import annotations

import math
import time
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
CHECK = timedelta(minutes=15)          # slowdown rule: popup readings once the stage stalls
STALL = timedelta(minutes=10)          # no new best stage for this long: the run has stopped climbing
WINDOW = timedelta(minutes=25)         # the recent growth is measured over at least this (about 30 min of readings)


def value(gain: float) -> float:
    """What a gain is worth for later runs: the gold multiplier it adds, on a log scale (+100% -> 0.301)."""
    return math.log10(1 + gain / 100)


def slowing(readings: list[tuple[float, float]]) -> tuple[bool, float, float] | None:
    """From (seconds into the run, gain %) readings, oldest first: whether the latest half hour grew slower than the
    run's average, with both rates (log10 per hour). None until two readings are far enough apart."""
    t, gain = readings[-1]
    earlier = [r for r in readings[:-1] if t - r[0] >= WINDOW.total_seconds()]
    if not earlier or t <= 0:
        return None
    t0, gain0 = earlier[-1]
    recent = (value(gain) - value(gain0)) / ((t - t0) / 3600)
    average = value(gain) / (t / 3600)
    return recent < average, recent, average


class Temple(Task):
    name = "temple"

    def __init__(self, settings=None):
        super().__init__(settings)
        self._run: float | None = None                     # the run (its start) the fields below belong to
        self._best: int | None = None                      # best stage seen in it, and when it was reached
        self._best_at = 0.0
        self._readings: list[tuple[float, float]] = []    # (seconds into the run, gain %)

    @property
    def slowdown(self) -> bool:
        return bool(self.settings.get("slowdown", True))

    @property
    def max_run(self) -> timedelta:
        return timedelta(hours=float(self.settings.get("max_run_hours", 8)))

    @property
    def min_gain(self) -> float:
        return float(self.settings.get("min_gain_percent", 50))

    @property
    def min_run(self) -> timedelta:
        return timedelta(hours=float(self.settings.get("min_run_hours", 1)))

    def run(self, game: Game) -> datetime:
        # The run's start is in the game's data: too early in a run, wait for the minimum without opening the
        # temple (it was opened every 30 minutes all run long until 2026-12-11).
        known = self._run_time(game, None)
        if known is not None and known < self.min_run:
            return datetime.now() + self.min_run - known + timedelta(minutes=1)
        wait = self._stage_wait(game)
        if wait is not None:
            return datetime.now() + wait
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
        go = gain is not None and gain >= self.min_gain
        again = CHECK_EVERY
        if self.slowdown and gain is not None:
            again = CHECK
            self._readings.append((run_time.total_seconds(), gain))
            verdict = slowing(self._readings)
            if not go:
                report(game, f"[temple] below the {self.min_gain:g}% minimum: keep going")
            elif run_time >= self.max_run:
                report(game, f"[temple] the run reached {self.max_run.total_seconds() / 3600:g}h: empowering")
            elif verdict is None:
                go = False
                report(game, "[temple] measuring how fast the gain grows: keep going")
            else:
                go, recent, average = verdict
                if go:
                    report(game, f"[temple] growing {recent:.2f}/h, slower than {average:.2f}/h on average: empowering")
                else:
                    report(game, f"[temple] growing {recent:.2f}/h, {average:.2f}/h on average: keep going")
        if not go or not v.is_green(popup, POPUP_EMPOWER):
            if gain is None:
                game.save_shot("temple-gain-unreadable", popup)
            game.back_to("temple")
            return datetime.now() + again
        x1, y1, x2, y2 = POPUP_EMPOWER
        game.click(((x1 + x2) // 2, (y1 + y2) // 2), wait=1.5)
        confirm = v.find_green_buttons(game.shot(), CONFIRM)
        if not confirm:
            game.save_shot("temple-no-confirm")
            game.back_to("temple")
            return datetime.now() + CHECK_EVERY
        game.click(confirm[0], wait=5.0)
        game.save_shot("temple-empowered")
        self._read_xp(game)
        return datetime.now() + CHECK_EVERY

    @staticmethod
    def _read_xp(game: Game) -> None:
        """The level's experience right after empowering: the end of the run just over and the start of the
        next one, for the runs' experience gained (analytics/xp.py)."""
        try:
            from firebot_web.analytics import xp
            xp.read(game)
        except Exception as e:     # noqa: BLE001 - a reading must never stop the temple
            print(f"[temple] reading the level's experience failed: {e}")

    def _stage_wait(self, game: Game) -> timedelta | None:
        """Slowdown rule: how long until the run's best stage has stood still for STALL (None: it has, or the stage
        is unknown and the popup decides). Readings of an earlier run are dropped here."""
        if not self.slowdown:
            return None
        start = getattr(game.socket, "last_empowerment", None)
        if start != self._run:
            self._run, self._best, self._best_at, self._readings = start, None, time.time(), []
        stage = getattr(game.socket, "stage", None)
        if stage is None:
            return None
        now = time.time()
        if self._best is None or stage > self._best:
            # when the game moved to this stage, not when the bot noticed
            self._best, self._best_at = stage, min(now, getattr(game.socket, "stage_since", now))
        left = STALL.total_seconds() - (now - self._best_at)
        return timedelta(seconds=left + 30) if left > 0 else None

    @staticmethod
    def _run_time(game: Game, img) -> timedelta | None:
        """How long this run has lasted: from the game's data if known, else the temple's timer (m:s or h:m:s)."""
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
