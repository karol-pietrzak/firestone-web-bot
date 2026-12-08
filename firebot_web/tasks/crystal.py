"""Arcane crystal (guild, RULES.md §2): spend the pickaxes on the guild's crystal.

Seen 2026-12-08: Guild -> Arcane crystal shows the crystal, the pickaxes you have (top right) and a green Hit
button that turns grey with no pickaxes left. The button on the bottom right sets how many pickaxes one Hit
spends (x1 -> x5 -> x10 -> x20 -> x1); with fewer pickaxes than that, a Hit spends what is left (the player's
own hits of 17 and 12 at x20). Each hit goes to the server as ArcaneCrystalHit with the number of hits.
"""

from __future__ import annotations

import time
from datetime import datetime, timedelta

from firebot_web.game import Game
from firebot_web.tasks.base import Task, report
from firebot_web.vision import vision as v


class ArcaneCrystal(Task):
    name = "arcane_crystal"
    min_level = 50                  # the guild's free pickaxes need it too
    HIT = (640, 627)
    HIT_AREA = (560, 600, 720, 660)
    MULTIPLIER = (1178, 628)
    MULTIPLIER_TEXT = (1130, 610, 1230, 648)
    MAX_HITS = 40                   # presses per run (x20 each: 800 pickaxes)
    EVERY = timedelta(hours=1)

    def run(self, game: Game) -> datetime:
        later = datetime.now() + self.EVERY
        game.go("arcane_crystal")
        if not v.is_green(game.shot(), self.HIT_AREA):
            return later                                        # no pickaxes
        for _ in range(4):                                      # the most pickaxes per Hit
            if v.read_white_text(game.shot(), self.MULTIPLIER_TEXT, "x0123456789") == "x20":
                break
            game.click(self.MULTIPLIER, wait=0.8)
        spent = 0
        for _ in range(self.MAX_HITS):
            img = game.shot()
            if v.recognise(img) != "arcane_crystal":
                # The crystal broke (its rewards) or something else opened: close it and go on.
                if not game.back_to("arcane_crystal"):
                    game.save_shot("crystal-lost")
                    break
                img = game.shot()
            if not v.is_green(img, self.HIT_AREA):
                break
            sent = time.time()
            game.click(self.HIT, wait=1.2)
            msg = None
            for _ in range(8):
                msg = game.socket.seen_since(sent, "ArcaneCrystalHit", incoming=False)
                if msg is not None:
                    break
                game.sleep(0.25)
            if msg is None:
                game.save_shot("crystal-hit-not-sent")
                break
            try:
                spent += int(msg.args[0])
            except (IndexError, ValueError):
                spent += 1
        if spent:
            report(game, f"[arcane_crystal] hit the crystal with {spent} pickaxe(s)")
        return later
