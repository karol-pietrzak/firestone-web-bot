"""War machine campaign: the daily liberation missions and the dungeon (RULES.md §2).

Campaign (map) -> Daily missions, a window with two cards:
- Liberation -> Open: one card per area, each with a green Liberate button until it is won today.
- Dungeon -> Open (green once the campaign has 70 stars): one card per dungeon (Ethereal Cavern, then
  Dragon's Lair at 120 stars), with a green button while it can be fought today and "Dungeon has been
  cleared" after (seen 2026-12-09). Battles are DM0, DM1 (StartNonCampaignBattle), like Liberation's LM0..LM4.
A battle plays by itself and ends with a rewards popup and its green OK. The missions renew at the game's
daily reset (10:00 in Poland); the server lists the ones done today when the campaign loads, so the bot
opens the window only when something is left.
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
    OPEN_DUNGEON = (740, 522, 912, 572)  # Daily missions: the Dungeon card's Open (absent while locked)
    DUNGEONS = (370, 470, 915, 595)      # Dungeon window: the buttons under the dungeon cards
    CARDS = (55, 480, 1180, 570)  # Liberate buttons of the cards shown in full (a fifth is cut off on the right)
    SCROLL = ((1000, 250), (300, 250))   # drag on the pictures: shows the cards further right
    BATTLE_TIMEOUT = 120.0
    RETRY_LOST = timedelta(hours=3)      # a lost battle may be won after upgrading the war machines

    def __init__(self, settings=None):
        super().__init__(settings)
        self._dungeon_seen = 0.0                 # when the Dungeon window was last gone through

    def run(self, game: Game) -> datetime:
        now = time.time()
        reset = last_daily_reset(now)
        next_day = datetime.fromtimestamp(reset) + timedelta(days=1, minutes=5)
        done = getattr(getattr(game.socket, "warfront", None), "done_today", lambda t: None)(now)
        liberation_left = done is None or len({m for m in done if m.startswith("LM")}) < MISSIONS
        dungeon_left = self._dungeon_seen < reset
        if not liberation_left and not dungeon_left:
            return next_day
        lost = 0
        if liberation_left:
            if not self._open_daily(game):
                return datetime.now() + timedelta(hours=1)
            game.click(self.OPEN_LIBERATION, wait=2.0)
            if not game.wait_for("wm_liberation", timeout=4):
                game.save_shot("war-missions-no-liberation")
                return datetime.now() + timedelta(hours=1)
            won, lost = self._fight_all(game, self.CARDS, "wm_liberation", views=2)
            if won:
                report(game, f"[war_machine_missions] liberated {won}" + (f", lost {lost}" if lost else ""))
            game.home()
        if dungeon_left:
            lost += self._dungeon(game, done)
            game.home()
        return datetime.now() + self.RETRY_LOST if lost else next_day

    def _open_daily(self, game: Game) -> bool:
        game.go("warfront")
        game.click(self.DAILY_BUTTON, wait=2.0)
        if game.wait_for("wm_daily", timeout=4):
            return True
        game.save_shot("war-missions-no-daily")
        return False

    def _dungeon(self, game: Game, done: set[str] | None) -> int:
        """Fight the dungeons that can be fought today; the number lost."""
        if not self._open_daily(game):
            return 0
        if not v.is_green(game.shot(), self.OPEN_DUNGEON):      # locked: needs more campaign stars
            self._dungeon_seen = time.time()
            return 0
        x1, y1, x2, y2 = self.OPEN_DUNGEON
        game.click(((x1 + x2) // 2, (y1 + y2) // 2), wait=2.0)
        if not game.wait_for("wm_dungeon", timeout=4):
            game.save_shot("war-missions-no-dungeon")
            return 0
        won, lost = self._fight_all(game, self.DUNGEONS, "wm_dungeon", views=1)
        if won or lost:
            report(game, f"[war_machine_missions] dungeon: won {won}" + (f", lost {lost}" if lost else ""))
        elif done is not None and not any(m.startswith("DM") for m in done):
            game.save_shot("war-missions-dungeon-no-button")     # nothing done today, yet no button
        self._dungeon_seen = time.time()
        return lost

    def _fight_all(self, game: Game, area, screen: str, views: int) -> tuple[int, int]:
        """Press each green button in `area` of `screen` (a battle each) until none is left; (won, lost)."""
        won = lost = 0
        for view in range(views):                 # Liberation: the first four cards, then the rest after a scroll
            failed: list[int] = []                # x of cards lost in this view: not tried again
            for _ in range(MISSIONS):
                buttons = [b for b in v.find_green_buttons(game.shot(), area)
                           if all(abs(b[0] - x) > 60 for x in failed)]
                if not buttons:
                    break
                point = buttons[0]
                sent = time.time()
                game.click(point, wait=1.0)
                if game.wait_for_message("StartCampaignBattleReply", since=sent, timeout=6) is None:
                    game.save_shot("war-missions-no-battle")
                    return won, lost + 1
                if not self._finish_battle(game, screen):
                    game.save_shot("war-missions-battle-stuck")
                    return won, lost + 1
                still = [b for b in v.find_green_buttons(game.shot(), area) if abs(b[0] - point[0]) < 60]
                if still:
                    failed.append(point[0])
                    lost += 1
                else:
                    won += 1
            if view < views - 1:
                game.drag(*self.SCROLL, wait=1.5)
        return won, lost

    def _finish_battle(self, game: Game, screen: str = "wm_liberation") -> bool:
        """Wait for the battle to end and press the popup's green OK; True when back on `screen`."""
        started = time.time() + 10                # the list stays a moment before the battle shows
        while time.time() < started and game.screen() == screen:
            game.sleep(0.5)
        end = time.time() + self.BATTLE_TIMEOUT
        while time.time() < end:
            img = game.shot()
            if v.recognise(img) == screen:
                return True
            ok = v.find_green_buttons(img, POPUP_AREA)
            if ok:
                game.click(ok[0], wait=2.0)
                continue
            game.sleep(1.5)
        return False
