"""Read the account level's experience off the profile, for the runs' experience gained (analytics/xp.py)."""

from __future__ import annotations

from datetime import datetime, timedelta

from firebot_web.analytics import xp
from firebot_web.game import Game
from firebot_web.tasks.base import Task, report

EVERY = timedelta(minutes=30)
RETRY = timedelta(minutes=10)


class LevelXP(Task):
    name = "level_xp"

    def run(self, game: Game) -> datetime:
        reading = xp.read(game)
        if reading is None:
            report(game, "[level_xp] the experience on the profile couldn't be read")
            return datetime.now() + RETRY
        return datetime.now() + EVERY
