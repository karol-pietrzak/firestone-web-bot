"""Guild > Chaos rift (seen 2026-12-09): the day's free hits on the guild's boss.

The free hits are a currency of their own (a moon, top left of the two counts; 10 a day after the daily
reset). The Hit button says how many hits a press makes (the x1/x5/x10/x20 button beside it) and what they
cost; it never asks for more moons than there are (x20 with 10 moons says "Hit 10"). The other count is the
rift tokens (from the monthly pass, or bought): the bot presses Hit only while it costs moons, so those are
never spent. The server confirms a hit with DarkGodHitReply; the hit sent says how many were free
(DarkGodHit|free|paid).
"""

from __future__ import annotations

import time
from datetime import datetime, timedelta

from firebot_web.game import Game
from firebot_web.net.socket import last_daily_reset
from firebot_web.tasks.base import Task, report
from firebot_web.vision import vision as v


def _number(text: str) -> int | None:
    return int(text) if text.isdigit() else None


class ChaosRift(Task):
    name = "chaos_rift"
    MOONS = (925, 15, 1000, 38)             # free hits left
    HIT = (552, 595, 728, 662)
    HIT_COST = (560, 600, 720, 680)         # where the moon on the Hit button is
    MAX_PRESSES = 25

    def run(self, game: Game) -> datetime:
        game.go("chaos_rift")
        hits = 0
        for _ in range(self.MAX_PRESSES):
            img = game.shot()
            moons = _number(v.read_white_text(img, self.MOONS, "0123456789"))
            if not moons or not v.is_green(img, self.HIT) or not v.has(img, "rift_free_hit", self.HIT_COST):
                break
            since = time.time()
            x1, y1, x2, y2 = self.HIT
            game.click(((x1 + x2) // 2, (y1 + y2) // 2), wait=1.5)
            sent = game.socket.seen_since(since, "DarkGodHit", incoming=False)
            if sent is None or game.wait_for_message("DarkGodHitReply", since) is None:
                break
            try:
                free = int(sent.args[0])
            except (AttributeError, IndexError, TypeError, ValueError):
                free = 1
            hits += free
            game.sleep(1.5)                     # the hit's animation
        if hits:
            report(game, f"[chaos_rift] used {hits} free hit(s) on the boss")
        # 10 new free hits come with each daily reset.
        return datetime.fromtimestamp(last_daily_reset(time.time()) + 86400 + 600)
