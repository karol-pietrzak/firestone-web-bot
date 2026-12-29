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

import re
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


class WarCampaign(Task):
    """The war machine campaign's own missions (RULES.md §2): the next one of each difficulty, tried now and
    then, so the campaign goes on as the war machines grow stronger.

    The campaign map (seen 2026-12-08 and 12-25) shows the chosen difficulty at the top ("Easy", "Normal",
    "Hard", with arrows to the previous and next one) and opens centred on that difficulty's current mission,
    a round red mark with crossed swords. Clicking it opens "<Difficulty> - Mission <n>" (n = the server's
    mission number + 1) with a Fight button. The server works the battle out at once and sends it whole
    (StartCampaignBattleReply), so the bot knows the result before the game has played it back.

    A mission the squad has no chance to win (0%, analytics/campaign.py) isn't fought. In the logs of 2026-12-18 to 29
    the bot fought 235 of those and won 2. An unknown chance is fought: the battle measures the machines.
    """

    name = "war_campaign"
    min_level = 50
    LABEL = (560, 52, 720, 88)           # campaign map: the chosen difficulty's name
    PREVIOUS = (530, 55)                 # the arrows on either side of it
    NEXT = (742, 55)
    TITLE = (400, 10, 880, 46)           # mission window: "<Difficulty> - Mission <n>"
    FIGHT = (500, 440, 780, 525)         # mission window: the green Fight button
    LETTERS = "ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789- "
    RETRY = timedelta(hours=3)           # the machines grow between tries
    MAX_WINS = 10                        # missions won in one run, at most

    def run(self, game: Game) -> datetime:
        from firebot_web.analytics.campaign import chance
        from firebot_web.tasks.war_crews import MISSION
        state = getattr(game.socket, "warfront", None)
        tries = max(1, int(self.settings.get("tries", 3)))
        store = getattr(game, "snapshot", None)
        missions = state.campaign_next() if state else None
        if missions and all(chance(store, name, nxt + 1) == 0 for name, nxt in missions):
            report(game, "[war_campaign] not fought, no chance to win yet: "
                         + ", ".join(f"{name} {nxt + 1}" for name, nxt in missions))
            return datetime.now() + self.RETRY
        game.go("warfront")
        missions = state.campaign_next() if state else None
        if not missions:
            sent = time.time()
            game.wait_for_message("LoadWarfrontReply", since=sent - 30, timeout=6)
            missions = state.campaign_next() if state else None
        if not missions:
            report(game, "[war_campaign] the campaign's progress is unknown yet (it comes when the game loads)")
            game.home()
            return datetime.now() + timedelta(hours=1)
        won_total, lines = 0, []
        for dif, (name, nxt) in enumerate(missions):
            if chance(store, name, nxt + 1) == 0:
                lines.append(f"{name} {nxt + 1}: not fought, no chance to win yet")
                continue
            if not self._choose(game, dif, [n for n, _ in missions]):
                lines.append(f"{name}: could not choose it")
                break
            lost, best = 0, None
            while lost < tries and won_total < self.MAX_WINS:
                result = self._fight(game, MISSION, name, nxt)
                if result is None:
                    lines.append(f"{name} {nxt + 1}: could not fight")
                    lost = tries
                    break
                won, left = result
                if won:
                    won_total += 1
                    lines.append(f"{name} {nxt + 1}: won")
                    nxt += 1
                    lost, best = 0, None
                    if chance(store, name, nxt + 1) == 0:
                        lines.append(f"{name} {nxt + 1}: not fought, no chance to win yet")
                        break
                else:
                    lost += 1
                    best = left if best is None else min(best, left)
            if lost and best is not None:
                lines.append(f"{name} {nxt + 1}: lost {lost}x, the enemy kept at least {best:.0%} of its health")
        report(game, "[war_campaign] " + "; ".join(lines) if lines else "[war_campaign] nothing fought")
        game.home()
        return datetime.now() + self.RETRY

    def _label(self, game: Game, names: list[str]) -> int | None:
        text = v.read_white_text(game.shot(), self.LABEL, self.LETTERS).strip().lower()
        return next((i for i, n in enumerate(names) if n.lower() == text), None)

    def _choose(self, game: Game, dif: int, names: list[str]) -> bool:
        """Show difficulty `dif` on the campaign map with its arrows."""
        for _ in range(len(names) + 2):
            shown = self._label(game, names)
            if shown is None:
                game.save_shot("war-campaign-difficulty")
                return False
            if shown == dif:
                return True
            game.click(self.NEXT if dif > shown else self.PREVIOUS, wait=2.0)
        game.save_shot("war-campaign-difficulty")
        return False

    def _fight(self, game: Game, mission: tuple[int, int], name: str, nxt: int) -> tuple[bool, float] | None:
        """Open the current mission, check it is `name`'s mission `nxt` and fight it: (won, enemy health left)."""
        from firebot_web.analytics.battles import outcome
        game.click(mission, wait=2.0)
        if not game.wait_for("wm_mission", timeout=4):
            game.save_shot("war-campaign-no-mission")
            return None
        img = game.shot()
        title = v.read_white_text(img, self.TITLE, self.LETTERS).replace(" ", "").lower()
        number = re.search(r"mission(\d+)$", title)
        if not title.startswith(name.lower()[:3]) or not number or int(number.group(1)) != nxt + 1:
            game.save_shot("war-campaign-other-mission", img)
            game.home()
            game.go("warfront")
            return None
        buttons = v.find_green_buttons(img, self.FIGHT)
        if not buttons:
            game.save_shot("war-campaign-no-fight", img)
            return None
        sent = time.time()
        game.click(buttons[0], wait=1.0)
        reply = game.wait_for_message("StartCampaignBattleReply", since=sent, timeout=8)
        if reply is None:
            game.save_shot("war-campaign-no-battle")
            return None
        if not self._finish(game):
            game.save_shot("war-campaign-battle-stuck")
            return None
        return outcome(getattr(reply, "data", []))

    def _finish(self, game: Game) -> bool:
        """Wait out the battle, pressing the result popup's green button; True when back on the campaign map."""
        started = time.time() + 10
        while time.time() < started and game.screen() == "wm_mission":
            game.sleep(0.5)
        end = time.time() + WarMachineMissions.BATTLE_TIMEOUT
        while time.time() < end:
            img = game.shot()
            screen = v.recognise(img)
            if screen == "warfront":
                return True
            if screen == "wm_mission":                 # back in the mission's window: close it, never Fight again
                close = v.find_close_button(img)
                if close:
                    game.click(close, wait=1.5)
                else:
                    game.sleep(1.5)
                continue
            ok = v.find_green_buttons(img, POPUP_AREA)
            if ok:
                game.click(ok[0], wait=2.0)
                continue
            game.sleep(1.5)
        return False
