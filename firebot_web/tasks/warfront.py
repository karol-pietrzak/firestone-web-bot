"""War machine campaign: the daily liberation missions (RULES.md §2).

Campaign (map) -> Daily missions -> Liberation -> Open: one card per area, each with a green Liberate button
until it is won today. A battle plays by itself and ends with a rewards popup and its green OK. The
missions renew at the game's daily reset (10:00 in Poland); the server lists the ones done today when the
campaign loads, so the bot opens the window only when something is left.
"""

from __future__ import annotations

import time
from datetime import datetime, timedelta

from firebot_web.game import POPUP_AREA, Game
from firebot_web.net.socket import last_daily_reset
from firebot_web.tasks.base import Task, report
from firebot_web.vision import vision as v

MISSIONS = 5                      # LM0..LM4


class WarMachineMissions(Task):
    name = "war_machine_missions"
    min_level = 50
    DAILY_BUTTON = (1185, 684)    # campaign screen, bottom right
    OPEN_LIBERATION = (453, 547)
    CARDS = (55, 480, 1180, 570)  # Liberate buttons of the cards shown in full (a fifth is cut off on the right)
    SCROLL = ((1000, 250), (300, 250))   # drag on the pictures: shows the cards further right
    BATTLE_TIMEOUT = 120.0
    RETRY_LOST = timedelta(hours=3)      # a lost battle may be won after upgrading the war machines

    def run(self, game: Game) -> datetime:
        now = time.time()
        next_day = datetime.fromtimestamp(last_daily_reset(now)) + timedelta(days=1, minutes=5)
        done = getattr(getattr(game.socket, "warfront", None), "done_today", lambda t: None)(now)
        if done is not None and len(done) >= MISSIONS:
            return next_day
        game.go("warfront")
        game.click(self.DAILY_BUTTON, wait=2.0)
        if not game.wait_for("wm_daily", timeout=4):
            game.save_shot("war-missions-no-daily")
            return datetime.now() + timedelta(hours=1)
        game.click(self.OPEN_LIBERATION, wait=2.0)
        if not game.wait_for("wm_liberation", timeout=4):
            game.save_shot("war-missions-no-liberation")
            return datetime.now() + timedelta(hours=1)
        won, lost = self._liberate_all(game)
        if won:
            report(game, f"[war_machine_missions] liberated {won}" + (f", lost {lost}" if lost else ""))
        game.home()
        return datetime.now() + self.RETRY_LOST if lost else next_day

    def _liberate_all(self, game: Game) -> tuple[int, int]:
        won = lost = 0
        for view in range(2):                     # the first four cards, then the rest after a scroll
            failed: list[int] = []                # x of cards lost in this view: not tried again
            for _ in range(MISSIONS):
                buttons = [b for b in v.find_green_buttons(game.shot(), self.CARDS)
                           if all(abs(b[0] - x) > 60 for x in failed)]
                if not buttons:
                    break
                point = buttons[0]
                sent = time.time()
                game.click(point, wait=1.0)
                if game.wait_for_message("StartCampaignBattleReply", since=sent, timeout=6) is None:
                    game.save_shot("war-missions-no-battle")
                    return won, lost + 1
                if not self._finish_battle(game):
                    game.save_shot("war-missions-battle-stuck")
                    return won, lost + 1
                still = [b for b in v.find_green_buttons(game.shot(), self.CARDS) if abs(b[0] - point[0]) < 60]
                if still:
                    failed.append(point[0])
                    lost += 1
                else:
                    won += 1
            if view == 0:
                game.drag(*self.SCROLL, wait=1.5)
        return won, lost

    def _finish_battle(self, game: Game) -> bool:
        """Wait for the battle to end and press the popup's green OK; True when back on the missions."""
        started = time.time() + 10                # the list stays a moment before the battle shows
        while time.time() < started and game.screen() == "wm_liberation":
            game.sleep(0.5)
        end = time.time() + self.BATTLE_TIMEOUT
        while time.time() < end:
            img = game.shot()
            if v.recognise(img) == "wm_liberation":
                return True
            ok = v.find_green_buttons(img, POPUP_AREA)
            if ok:
                game.click(ok[0], wait=2.0)
                continue
            game.sleep(1.5)
        return False
