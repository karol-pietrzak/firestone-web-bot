"""Rewards that wait to be collected (RULES.md §2): quests, the battle pass and event prizes.

Only green buttons are pressed, and every claim is confirmed by the server's reply. Nothing here spends gems:
the game draws paid buttons orange or with a gem.
"""

from __future__ import annotations

import json
import time
from datetime import datetime, timedelta, timezone

import numpy as np

from firebot_web.config import ROOT
from firebot_web.game import Game
from firebot_web.tasks.base import Task, report
from firebot_web.vision import vision as v


def _centre(rect: v.Rect) -> tuple[int, int]:
    return (rect[0] + rect[2]) // 2, (rect[1] + rect[3]) // 2


def claim_greens(game: Game, area: v.Rect, reply: str, screen: str, limit: int = 12) -> int:
    """Press the green button in `area` until none is left, each confirmed by the server's `reply`.
    Returns how many were claimed. Stops when a click gets no reply or the screen can't be got back."""
    claimed = 0
    for _ in range(limit):
        img = game.shot()
        if v.recognise(img) != screen and not game.back_to(screen):
            break
        buttons = v.find_green_buttons(game.shot(), area)
        if not buttons:
            break
        sent = time.time()
        game.click(buttons[0], wait=1.0)
        if game.wait_for_message(reply, since=sent) is None:
            game.save_shot(f"{screen}-claim-no-reply")
            break
        claimed += 1
    return claimed


class Quests(Task):
    """Daily and weekly quests (character window, Quests tab). A finished quest shows a green Claim; the
    orange arrow beside an unfinished one is a shortcut to its screen and is never pressed."""

    name = "quests"
    PORTRAIT = (55, 55)
    QUESTS_TAB = (997, 24)
    TABS = [(500, 86), (780, 86)]                # Daily, Weekly
    CLAIM_COLUMN = (870, 130, 1090, 690)
    EVERY = timedelta(hours=1)

    def run(self, game: Game) -> datetime:
        from firebot_web.net.socket import last_daily_reset

        quests = getattr(game.socket, "quests", None)
        if quests is not None and quests.all_claimed(time.time()):
            # Every quest the server listed since the reset is claimed: nothing new before the next reset.
            return datetime.fromtimestamp(last_daily_reset(time.time()) + 86400 + 300)
        game.home()
        game.click(self.PORTRAIT, wait=1.5)
        if v.recognise(game.shot()) != "profile":
            game.save_shot("quests-no-profile")
            game.home()
            return datetime.now() + self.EVERY
        game.click(self.QUESTS_TAB, wait=1.5)
        total = 0
        for tab in self.TABS:
            game.click(tab, wait=1.5)
            total += claim_greens(game, self.CLAIM_COLUMN, "QuestClaimReply", "profile")
        if total:
            report(game, f"[quests] claimed {total}")
        game.home()
        return datetime.now() + self.EVERY


def battle_pass_claimables(img: np.ndarray) -> list[tuple[int, int]]:
    """Click points of battle pass rewards that are reached but not claimed yet.

    Milestones are green hexagons on the track (grey until reached); each one's rewards stand above it
    (golden pass) and below it (free). A claimed reward carries a green tick at its top right; an empty
    slot is plain background. Columns under the "Golden pass / Free" labels on the left are left out.
    """
    import cv2

    hsv = cv2.cvtColor(img, cv2.COLOR_BGR2HSV)
    h, s, val = hsv[..., 0], hsv[..., 1], hsv[..., 2]
    green = ((h >= 35) & (h <= 85) & (s > 120) & (val > 120)).astype(np.uint8)
    # The track is a thin line; the hexagons are tall: a vertical opening keeps the hexagons only.
    band = cv2.morphologyEx(green[420:495].copy(), cv2.MORPH_OPEN, np.ones((30, 1), np.uint8))
    n, _, stats, centres = cv2.connectedComponentsWithStats(band)
    # Half a hexagon is ~440 px with a one-digit number, ~210-250 with two digits (seen 2026-12-08).
    xs = sorted(int(centres[i][0]) for i in range(1, n) if stats[i][4] > 150)
    columns: list[list[int]] = []
    for x in xs:                                  # a hexagon's digit splits it in two halves
        if columns and x - columns[-1][-1] < 50:
            columns[-1].append(x)
        else:
            columns.append([x])
    gray = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY)
    out = []
    for col in columns:
        x = sum(col) // len(col)
        if x < 260 or x > 1200:
            continue
        for tick_rows, card_y in (((185, 300), 275), ((505, 580), 578)):
            tick = float(green[tick_rows[0]:tick_rows[1], x + 15:x + 85].mean())
            card = float(gray[card_y - 35:card_y + 35, x - 35:x + 35].std())
            if card > 10 and tick < 0.03:
                out.append((x, card_y))
    return out


def pass_track_reached(img: np.ndarray) -> bool | None:
    """Whether every milestone in view is reached: the track under the hexagons is green to its end. A part not
    reached yet is dark blue (hue ~103, seen 2026-12-08). None when no track is seen."""
    import cv2

    band = cv2.cvtColor(img[452:461, 170:1250], cv2.COLOR_BGR2HSV)
    h, s, val = band[..., 0], band[..., 1], band[..., 2]
    blue = ((h >= 95) & (h <= 112) & (s > 150) & (val < 120)).mean(axis=0) > 0.5
    green = ((h >= 35) & (h <= 85) & (s > 120) & (val > 120)).mean(axis=0) > 0.5
    if green.sum() < 200:
        return None
    return int(blue.sum()) < 5


def pass_key(now: float) -> str:
    """The battle pass a time falls in: a new one starts with the first daily reset of each month
    (2026-12-01 10:00 Polish time: monthlyReset, empty lists; "Time left" counted down to it)."""
    from firebot_web.net.socket import last_daily_reset

    start = datetime.fromtimestamp(last_daily_reset(now), timezone.utc)
    return f"{start.year}-{start.month:02d}"


def next_pass_start(now: float) -> datetime:
    from firebot_web.net.socket import DAILY_RESET_UTC_HOUR

    year, month = map(int, pass_key(now).split("-"))
    year, month = (year + 1, 1) if month == 12 else (year, month + 1)
    return datetime(year, month, 1, DAILY_RESET_UTC_HOUR, tzinfo=timezone.utc)


def claim_point(img: np.ndarray, card: tuple[int, int]) -> tuple[int, int]:
    """Where to click to claim a reward: the green Claim button under its card (seen 2026-12-08: clicking the
    card itself does nothing), or the card when there is no button."""
    x, y = card
    button = v.find_green_buttons(img, (x - 75, y + 40, x + 75, y + 150))
    return button[0] if button else card


class BattlePass(Task):
    """Battle pass rewards (Rewards tab): scrolled from the first milestone to the last, every reached reward
    without a tick is claimed. Challenges count by themselves.

    The game's data doesn't say the pass's points, so the bot can't tell from it that a reward waits. It looks
    after each daily reset, when the pass challenges' counters move in the game's saves (PassProgress), and
    otherwise every LOOK_ANYWAY: a few trips a day instead of one every 3 hours.

    Once every milestone is reached and claimed, the pass is done: no more trips until the next pass starts
    (first daily reset of the month), or until the game's data says a new one began (PassProgress)."""

    name = "battle_pass"
    ICON = (1238, 560)
    REWARDS_TAB = (728, 33)
    SCROLL_Y = 660                 # under the free rewards: a drag here never presses one
    MAX_SCROLLS = 12
    EVERY = timedelta(hours=1)     # at most this often, when needed() says so
    LOOK_ANYWAY = 12 * 3600
    SETTLE = 600                   # after the daily reset, the game reloads the pass by itself
    DONE_FILE = ROOT / "data" / "battle_pass.json"   # {"done": pass_key, "at": time}: every reward claimed

    def __init__(self, settings=None):
        super().__init__(settings)
        self._looked: float | None = None

    def needed(self, game) -> bool:
        from firebot_web.net.socket import last_daily_reset

        now = time.time()
        if self.finished(game, now):
            return False
        if self._looked is None:
            return True
        if now - self._looked >= self.LOOK_ANYWAY:
            return True
        reset = last_daily_reset(now) + self.SETTLE
        if self._looked < reset <= now:
            return True
        moved = getattr(getattr(getattr(game, "socket", None), "battle_pass", None), "changed_at", None)
        return moved is not None and moved > self._looked

    def finished(self, game, now: float) -> bool:
        """This pass is done: all claimed at the last look, and no sign of a new pass since."""
        try:
            done = json.loads(self.DONE_FILE.read_text())
        except (OSError, ValueError):
            return False
        if not isinstance(done, dict) or done.get("done") != pass_key(now):
            return False
        new = getattr(getattr(getattr(game, "socket", None), "battle_pass", None), "new_pass_at", None)
        return not (new is not None and new > float(done.get("at", 0)))

    def _remember_done(self, now: float) -> None:
        self.DONE_FILE.parent.mkdir(parents=True, exist_ok=True)
        self.DONE_FILE.write_text(json.dumps({"done": pass_key(now), "at": now}))

    def run(self, game: Game) -> datetime:
        from firebot_web.tasks.more import same_view

        self._looked = time.time()
        game.home()
        game.click(self.ICON, wait=2.0)
        game.click(self.REWARDS_TAB, wait=1.5)
        if v.recognise(game.shot()) != "battle_pass":
            game.save_shot("battle-pass-not-open")
            game.home()
            return datetime.now() + self.EVERY
        area = (230, 140, 1250, 690)
        y = self.SCROLL_Y
        for _ in range(self.MAX_SCROLLS):          # to the first milestone
            before = game.shot()
            game.drag((300, y), (1100, y), wait=1.0)
            if same_view(before, game.shot(), area):
                break
        claimed = 0
        for _ in range(self.MAX_SCROLLS):
            img = game.shot()
            for point in battle_pass_claimables(img):
                sent = time.time()
                game.click(claim_point(img, point), wait=1.5)
                if game.wait_for_message("ClaimPathOfGloryRewardReply", since=sent) is not None:
                    claimed += 1
                if not game.back_to("battle_pass"):
                    game.home()
                    return datetime.now() + self.EVERY
            before = game.shot()
            game.drag((1000, y), (440, y), wait=1.0)
            end = game.shot()
            if same_view(before, end, area):
                break
        else:
            end = None
        if claimed:
            report(game, f"[battle_pass] claimed {claimed}")
        reached = pass_track_reached(end) if end is not None else None
        if end is not None and reached is None:
            game.save_shot("battle-pass-end-unread", end)   # the track wasn't found: kept looking as before
        if reached and not battle_pass_claimables(end):
            now = time.time()
            self._remember_done(now)
            game.save_shot("battle-pass-done", end)
            start = next_pass_start(now).astimezone()
            report(game, f"[battle_pass] every milestone reached and claimed: next look when the new pass starts "
                         f"({start:%d %b %H:%M})")
        game.home()
        return datetime.now() + self.EVERY


def bells(img: np.ndarray, points: list[tuple[int, int]], half: int = 14) -> list[bool]:
    """Whether a red notification bell shows around each point."""
    import cv2

    hsv = cv2.cvtColor(img, cv2.COLOR_BGR2HSV)
    out = []
    for x, y in points:
        patch = hsv[max(0, y - half):y + half, max(0, x - half):x + half]
        red = ((patch[..., 0] <= 8) | (patch[..., 0] >= 172)) & (patch[..., 1] > 150) & (patch[..., 2] > 150)
        out.append(bool(patch.size) and float(red.mean()) > 0.25)
    return out


class EventPrizes(Task):
    """Event prizes: the mailbox (leaderboard prizes and other rewards arrive as mail) and the daily
    challenges of events that have them (Events window, an event with a bell, its Challenges tab)."""

    name = "event_prizes"
    MAIL_ICON = (40, 410)
    MAIL_ROWS = [(205, int(135 + 101.5 * i)) for i in range(6)]   # the list on the left, top to bottom
    MAIL_MARK = (342, -35, 354, 5)       # a row's yellow "!" (unclaimed rewards), from its centre's y
    MAIL_BODY = (385, 80, 1245, 690)
    MAIL_REWARD_OK = (600, 430, 980, 525)   # "Here are your rewards!" after a claim: a green OK, no X
    EVENTS_ICON = (1238, 465)
    BANNERS = [(640, 240), (640, 363), (640, 486)]   # active events, top to bottom
    BANNER_BELL = (978, -42)                         # bell offset from a banner's centre: top right
    CHALLENGES_TAB = (762, 30)
    CHALLENGE_REWARDS = (900, 160, 1150, 660)
    EVERY = timedelta(hours=2)

    def run(self, game: Game) -> datetime:
        from firebot_web.net.socket import last_daily_reset

        mail = getattr(game.socket, "mail", None)
        if mail is None or mail.unclaimed is None or mail.unclaimed:
            self._mail(game)
        self._events(game)
        game.home()
        # Monthly passes and leaderboard prizes arrive as mail at the daily reset: come back just after it.
        after_reset = datetime.fromtimestamp(last_daily_reset(time.time()) + 86400 + 300)
        return min(datetime.now() + self.EVERY, after_reset)

    @classmethod
    def marked_rows(cls, img: np.ndarray) -> list[tuple[int, int]]:
        """The mails still holding rewards: their row has a yellow "!" on the right. A claimed mail stays in
        the list (darker, no mark), often at the top, so the rows are picked by their mark (seen 2026-12-09)."""
        import cv2

        hsv = cv2.cvtColor(img, cv2.COLOR_BGR2HSV)
        x1, dy1, x2, dy2 = cls.MAIL_MARK
        out = []
        for point in cls.MAIL_ROWS:
            patch = hsv[point[1] + dy1:point[1] + dy2, x1:x2]
            yellow = (patch[..., 0] >= 12) & (patch[..., 0] <= 24) & (patch[..., 1] > 160) & (patch[..., 2] > 230)
            if patch.size and float(yellow.mean()) > 0.2:
                out.append(point)
        return out

    def _mail(self, game: Game) -> None:
        game.home()
        game.click(self.MAIL_ICON, wait=2.0)
        if v.recognise(game.shot()) != "mailbox":
            game.save_shot("mailbox-not-open")
            return
        claimed = 0
        for _ in range(10):
            rows = self.marked_rows(game.shot())
            if not rows:
                break
            game.click(rows[0], wait=1.2)              # its rewards show on the right
            if not claim_greens(game, self.MAIL_BODY, "ClaimSystemMailReply", "mailbox", limit=1):
                break
            claimed += 1
            self._close_reward(game)
        if claimed:
            report(game, f"[mailbox] claimed the rewards of {claimed} mail(s)")
        game.home()

    def _close_reward(self, game: Game) -> None:
        """Press OK on the rewards window a claim opens, so the list (and its marks) shows again."""
        for _ in range(3):
            img = game.shot()
            if v.recognise(img) == "mailbox":
                return
            buttons = v.find_green_buttons(img, self.MAIL_REWARD_OK)
            if not buttons:
                return
            game.click(buttons[0], wait=1.0)

    def _events(self, game: Game) -> None:
        game.home()
        game.click(self.EVENTS_ICON, wait=1.5)
        img = game.shot()
        if v.recognise(img) != "events":
            game.save_shot("events-not-open")
            return
        marks = bells(img, [(x + self.BANNER_BELL[0] - 640, y + self.BANNER_BELL[1]) for x, y in self.BANNERS])
        for banner, marked in zip(self.BANNERS, marks):
            if not marked:
                continue
            game.click(banner, wait=2.0)
            if v.has(game.shot(), "event_challenges_tab", threshold=0.8):
                game.click(self.CHALLENGES_TAB, wait=1.5)
                img = game.shot()
                for _ in range(4):
                    buttons = v.find_green_buttons(img, self.CHALLENGE_REWARDS)
                    if not buttons:
                        break
                    sent = time.time()
                    game.click(buttons[0], wait=1.5)
                    if game.wait_for_message("ClaimMiniEventChallengeRewardsReply", since=sent) is None:
                        break
                    img = game.shot()
            game.home()
            game.click(self.EVENTS_ICON, wait=1.5)
            if v.recognise(game.shot()) != "events":
                return
