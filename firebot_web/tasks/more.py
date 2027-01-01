"""The remaining features (RULES.md §2).

Several "ready" states (a finished research, an available expedition, a claimable ritual...) had not been
seen on screen when this was written. Those tasks follow one safe rule: inside the area where the game puts
that feature's button, click only green buttons (the game's colour for free actions; paid ones are orange or
show gems), and save a screenshot under logs/shots/ when something unexpected is on screen, to learn from.
"""

from __future__ import annotations

import time
from datetime import datetime, timedelta

from firebot_web.analytics import research
from firebot_web.game import Game
from firebot_web.tasks.base import Task, now_plus, report
from firebot_web.vision import vision as v


def free_window(settings: dict) -> timedelta:
    """How early to come back so the last minutes of a timer can be skipped for free (RULES.md terms)."""
    return timedelta(seconds=max(0, min(180, float(settings.get("free_speedup_seconds", 170)))))


def after_timer(remaining: timedelta, settings: dict) -> datetime:
    """When to come back for a timer: at the start of its free speed-up window, or, once inside that window
    (the free speed-up wasn't there to click), when it ends; never poll the last minutes."""
    window = free_window(settings)
    if remaining > window + timedelta(seconds=30):
        return datetime.now() + remaining - window
    return datetime.now() + remaining + timedelta(seconds=5)


def click_green(game: Game, rect: v.Rect, limit: int = 6, wait: float = 1.5, screen: str | None = None) -> int:
    """Click green buttons in `rect` one at a time. Returns how many.

    With `screen`, the bot returns to that screen after every click and stops if it can't, so a popup opened
    by one click can never receive the next click (its own green button may be a confirmation).
    """
    clicked = 0
    for _ in range(limit):
        img = game.shot()
        if screen is not None and v.recognise(img) != screen:
            break
        buttons = v.find_green_buttons(img, rect)
        if not buttons:
            break
        game.click(buttons[0], wait=wait)
        clicked += 1
        if screen is not None and not game.back_to(screen):
            break
    return clicked


def earliest(*times: timedelta | None) -> timedelta | None:
    known = [t for t in times if t is not None]
    return min(known) if known else None


# --- Daily rewards -----------------------------------------------------------------------------------

class DailyRewards(Task):
    """Free mystery box (store, first tab), the daily check-in (store, calendar tab) and the Oracle's daily gift
    (Oracle, Market, Daily deals: a free card before the paid ones).

    The Scarab's game free token is its own task (tasks/tavern.py).
    """

    name = "daily_rewards"
    MYSTERY_TAB = (302, 65)       # the store reopens on the tab used last
    MYSTERY_CARD = (270, 190, 570, 615)   # Daily deals tab: the free box card; the paid deals right of it are orange
    CHECKIN_TAB = (993, 68)
    CHECKIN_BUTTON = (852, 604, 976, 640)
    CHECKIN_TIMER = (720, 608, 840, 636)
    ORACLE_MARKET = (545, 565)    # Oracle screen, side menu
    DAILY_DEALS_TAB = (97, 170)
    DEALS = (265, 130, 1275, 590)  # the cards; paid deals have orange price buttons, never green

    def run(self, game: Game) -> datetime:
        from firebot_web.net.socket import last_daily_reset

        now = time.time()
        reset = last_daily_reset(now)
        daily = getattr(game.socket, "daily", None)
        box_free = daily is not None and daily.waiting("mystery_box", now)
        game.go("store")
        game.click(self.MYSTERY_TAB, wait=1.5)
        left = False                                    # something free was seen but not claimed
        if click_green(game, self.MYSTERY_CARD, limit=1, screen="store"):
            game.save_shot("mystery-box-claimed")
        elif box_free:
            # The server says today's box is still free, but no green button was found: keep the screen.
            game.save_shot("mystery-box-not-found")
            left = True
        game.click(self.CHECKIN_TAB, wait=1.5)
        img = game.shot()
        if v.is_free_button(img, self.CHECKIN_BUTTON):
            x1, y1, x2, y2 = self.CHECKIN_BUTTON
            game.click(((x1 + x2) // 2, (y1 + y2) // 2), wait=2.0)
            img = game.shot()
        checkin = v.read_duration(img, self.CHECKIN_TIMER)
        if daily is not None and daily.waiting("oracle_gift", now):
            self._oracle_gift(game)
            left = left or daily.waiting("oracle_gift", now)
        # All renew at the daily reset: come back just after it (or when the check-in timer says). Only when
        # something free was left unclaimed is there a retry in between, after 6 hours.
        after_reset = datetime.fromtimestamp(reset) + timedelta(days=1, minutes=5) - datetime.now()
        retry = timedelta(hours=6) if left else None
        return now_plus(earliest(checkin, after_reset, retry), timedelta(hours=6))

    def _oracle_gift(self, game: Game) -> None:
        """Claim the Oracle's daily gift; called only when the server says it is waiting. (The game loads the
        Oracle's data by itself every few hours once the Oracle is unlocked; until then nothing is known.)"""
        game.go("oracle")
        game.click(self.ORACLE_MARKET, wait=2.0)
        if not game.wait_for("oracle_market", timeout=4):
            game.save_shot("oracle-market-not-open")
            return
        game.click(self.DAILY_DEALS_TAB, wait=1.5)
        sent = time.time()
        if click_green(game, self.DEALS, limit=1, screen="oracle_market"):
            if game.wait_for_message("OraclesGiftDailyClaimReply", since=sent, timeout=6) is None:
                game.save_shot("oracle-gift-no-reply")
            else:
                report(game, "[daily_rewards] claimed the Oracle's gift")
        else:
            # The server says the gift is waiting, but no green button was found: keep the screen.
            game.save_shot("oracle-gift-not-found")


# --- Guild ---------------------------------------------------------------------------------------------

class Expeditions(Task):
    name = "expeditions"
    AREA = (250, 130, 1030, 670)
    RENEW_TIMER = (690, 95, 790, 122)   # "Expeditions will be renewed in: h:mm(:ss)"
    CURRENT_TIMER = (300, 222, 630, 250)  # running expedition's remaining time

    AFTER_RENEW = 60   # seconds after the renewal: the game asks for the new ones by itself, then they are there

    def run(self, game: Game) -> datetime:
        state = getattr(game.socket, "expeditions", None)
        renew_at = state.renew_at() if state is not None else None
        if state is not None and state.nothing_to_do() and renew_at is not None and renew_at > time.time():
            return datetime.fromtimestamp(renew_at + self.AFTER_RENEW)   # empty board, nothing running: no visit
        game.go("expeditions")
        click_green(game, self.AREA, limit=3, screen="expeditions")
        game.wait_for("expeditions", timeout=6)   # a connection overlay can cover the timers for a moment
        img = game.shot()
        running = v.read_duration(img, self.CURRENT_TIMER)
        # The renewal from the server's messages; the screen's timer only when none was seen lately (2026-12-22 it
        # was misread twice, and the bot came back 2 hours later instead of at the renewal).
        if renew_at is not None and renew_at > time.time() - 300:   # older: the renewal went by unseen
            renew = timedelta(seconds=max(self.AFTER_RENEW, renew_at + self.AFTER_RENEW - time.time()))
        else:
            renew = v.read_duration(img, self.RENEW_TIMER, short_is_hm=True)
        # Back when the running expedition ends, or when new ones arrive; at least every 2 hours.
        return now_plus(earliest(running, renew, timedelta(hours=2)), timedelta(hours=1))


class FreePickaxes(Task):
    name = "free_pickaxes"
    min_level = 50
    SUPPLIES_TAB = (82, 551)
    QUANTITY = (430, 315, 500, 352)
    CARD_BUTTON = (340, 490, 590, 545)
    NEXT_TIMER = (400, 452, 520, 476)

    @property
    def threshold(self) -> int:
        return max(1, min(30, int(self.settings.get("pickaxe_claim_threshold", 30))))

    def run(self, game: Game) -> datetime:
        # The server says how many are waiting and when the next comes: go only when the threshold is reached.
        state = getattr(game.socket, "pickaxes", None)
        ready = state.ready_at(self.threshold) if state is not None else None
        if ready is not None and ready > time.time():
            return datetime.fromtimestamp(ready + 30)
        game.go("guild_market")
        game.click(self.SUPPLIES_TAB, wait=1.5)
        img = game.shot()
        text = v.read_text(img, self.QUANTITY, whitelist="0123456789")
        quantity = int(text) if text.isdigit() else 0
        if quantity >= self.threshold and click_green(game, self.CARD_BUTTON, limit=1):
            game.back_to("guild_market")
            game.click(self.SUPPLIES_TAB, wait=1.5)
            img = game.shot()
        ready = state.ready_at(self.threshold) if state is not None else None
        if ready is not None and ready > time.time():
            return datetime.fromtimestamp(ready + 30)
        # Unknown, or the count stopped short of the threshold (a cap): read the timer, at least 96 minutes.
        return now_plus(v.read_duration(img, self.NEXT_TIMER), timedelta(hours=1))


# --- Town ------------------------------------------------------------------------------------------------

class Alchemist(Task):
    """Experiments with the resources listed in `resources` (0 Dragon blood, 1 Strange dust, 2 Exotic coin).

    A resource is used only when its start button is enabled, which the game does only when you can pay the
    cost (RULES.md: "more than 0" is not enough).
    """

    name = "alchemist"
    min_level = 120
    CARDS = [(517, 737), (765, 985), (1013, 1233)]   # x ranges of the three experiment cards
    BUTTON_Y = (485, 570)
    TIMER_Y = (446, 474)
    # An experiment's button turns into an orange "Free" only in its last minute or so (2026-12-14: free with 33 s
    # and 41 s left; nothing free with 2:01 left), later than the map's and library's 3 minutes.
    FREE_SECONDS = 50

    @property
    def resources(self) -> list[int]:
        raw = self.settings.get("resources") or []
        return [r for r in raw if r in (0, 1, 2)]

    def run(self, game: Game) -> datetime:
        if not self.resources:
            return datetime.now() + timedelta(hours=6)  # nothing configured
        game.go("alchemist")
        self._free_speedups(game)
        # Claim finished experiments on the configured cards only: a green button on another card could be
        # that card's Start, spending a resource the user didn't choose.
        for r in self.resources:
            x1, x2 = self.CARDS[r]
            click_green(game, (x1, self.BUTTON_Y[0], x2, self.BUTTON_Y[1]), limit=1, screen="alchemist")
        img = game.shot()
        for r in self.resources:
            x1, x2 = self.CARDS[r]
            button = (x1 + 30, self.BUTTON_Y[0] + 10, x2 - 30, self.BUTTON_Y[1] - 15)
            running = v.read_duration(img, (x1 + 10, self.TIMER_Y[0], x2 - 10, self.TIMER_Y[1])) is not None
            # is_free_button, not is_active: a running card's orange gem "Speed up" sits in the same place, and
            # a misread timer must not turn into a gem purchase.
            if not running and v.is_free_button(img, button):
                game.click(((button[0] + button[2]) // 2, (button[1] + button[3]) // 2), wait=1.5)
                game.back_to("alchemist")
                img = game.shot()
        timers = [v.read_duration(img, (x1 + 10, self.TIMER_Y[0], x2 - 10, self.TIMER_Y[1])) for x1, x2 in self.CARDS]
        soonest = earliest(*timers)
        if soonest is None:
            return datetime.now() + timedelta(hours=1)
        if soonest <= timedelta(seconds=self.FREE_SECONDS - 15):
            # Inside the free window but nothing free was pressed: keep the screen, to see why.
            report(game, f"[alchemist] no free speed-up found with {soonest} left ({game.save_shot('alchemist-no-free')})")
        return after_timer(soonest, {**self.settings, "free_speedup_seconds": self.FREE_SECONDS})


    def _free_speedups(self, game: Game) -> None:
        """A running experiment's last minute: its orange button says only "Free", with no gem (the paid "Speed up"
        has a gem and a price). Pressed only then, on any card: it spends nothing."""
        for x1, x2 in self.CARDS:
            img = game.shot()
            button = (x1 + 30, self.BUTTON_Y[0] + 10, x2 - 30, self.BUTTON_Y[1] - 15)
            if v.recognise(img) != "alchemist" or not (v.is_free_orange_button(img, button) or v.is_free_speedup(img, button)):
                continue
            sent = time.time()
            game.click(((button[0] + button[2]) // 2, (button[1] + button[3]) // 2), wait=1.5)
            reply = game.wait_for_message("DoExperimentSpeedUpReply", since=sent)
            report(game, "[alchemist] finished an experiment with the free speed-up" if reply else
                         f"[alchemist] the free speed-up got no reply ({game.save_shot('alchemist-free-no-reply')})")
            game.back_to("alchemist")


class StartNotConfirmed(Exception):
    """A research start was pressed and the game didn't answer: it may have started all the same."""


class FirestoneResearch(Task):
    """Claims finished research, then fills both slots with talents.

    A tree is wider than the screen: it is scrolled from its left end to its right end, and the first
    talent that can be researched is taken (left to right, top to bottom). Maxed, running and locked
    talents (a talent stays locked until the one before it reaches a level) are drawn in other colours,
    so none of them is picked. When the tree shown has nothing to research, the other trees are tried
    from Tree I up; a tree not unlocked yet answers with a popup, which ends the search. The library may
    open on the Meteorite tab; `Game.go` switches it to Firestone. A talent starts only through the
    preview's green "Research" button, never the gem "Complete instantly" one.

    With priorities set (research kinds, most wanted first), the tree is read first: each card's name
    tells which research it is, and the best one by `research.rank` is taken: a priority whose column is
    still locked gives way to the researches that unlock it (the levels come from the game's list). A
    card whose name doesn't read, or a tree with nothing ranked, falls back to the first one, as before.
    """

    name = "firestone_research"
    SLOTS_AREA = (10, 600, 925, 712)
    SLOT_TIMERS = [(160, 662, 300, 688), (622, 662, 762, 688)]
    TREE_AREA = (100, 120, 1140, 590)
    PREVIEW_RESEARCH = (420, 492, 632, 562)
    ARROWS = {"left": (505, 25, 560, 80), "right": (720, 25, 775, 80)}   # Tree I / II / III switch
    SCROLL_Y = 585            # below the talents, above the slots: a drag here never presses a talent
    SCROLL_STEP = 600
    MAX_SCROLLS = 6
    MAX_TREES = 6

    def run(self, game: Game) -> datetime:
        game.go("library")
        click_green(game, self.SLOTS_AREA, limit=4, screen="library")   # Claim
        self._free_speedups(game)
        click_green(game, self.SLOTS_AREA, limit=4, screen="library")   # Claim what that finished
        try:
            self._fill_slots(game)
        except StartNotConfirmed:
            # Another card must not be tried: the slot may be taken by now (2026-12-31: the connection dropped
            # right after a start that worked, and the bot tried every card for 8 minutes with both slots busy).
            report(game, f"[research] the game didn't confirm a start: looking again in 5 minutes "
                         f"({game.save_shot('research-not-confirmed')})")
            return datetime.now() + timedelta(minutes=5)
        img = game.shot()
        timers = [v.read_duration(img, rect) for rect in self.SLOT_TIMERS]
        soonest = earliest(*timers)
        if any(t is None for t in timers) and not v.has(img, "research_select"):
            # A slot runs but its timer didn't read (seen 2026-12-11: the research ending in 3 minutes was
            # left until the other slot's end, 2 hours later). Look again soon rather than skip it.
            return datetime.now() + min(soonest or timedelta(minutes=5), timedelta(minutes=5))
        if soonest is None:
            return datetime.now() + timedelta(hours=1)
        return after_timer(soonest, self.settings)

    SPEEDUPS = [(335, 615, 452, 698), (797, 615, 914, 698)]   # each slot's orange Speed up (gems) / Free

    def _free_speedups(self, game: Game) -> None:
        """Press a slot's Speed up only when it reads "Free" and shows no gem (its last minutes)."""
        for rect in self.SPEEDUPS:
            img = game.shot()
            if v.recognise(img) != "library" or not v.is_free_speedup(img, rect):
                continue
            x1, y1, x2, y2 = rect
            sent = time.time()
            game.click(((x1 + x2) // 2, (y1 + y2) // 2), wait=1.5)
            if game.wait_for_message("DoFirestoneResearchSpeedUpReply", since=sent) is None:
                game.save_shot("research-free-no-reply")
            game.back_to("library")

    def _fill_slots(self, game: Game) -> None:
        for _ in range(len(self.SLOT_TIMERS)):
            if not v.has(game.shot(), "research_select"):
                return
            if not self._start_any(game):
                game.save_shot("research-nothing-to-pick")
                return

    def _start_any(self, game: Game) -> bool:
        if self._start_in_tree(game):
            return True
        for _ in range(self.MAX_TREES):                   # back to Tree I
            if not has_arrow(game.shot(), self.ARROWS["left"]):
                break
            game.click(arrow_point(self.ARROWS["left"]), wait=1.2)
        for _ in range(self.MAX_TREES):
            if self._start_in_tree(game):
                return True
            if not has_arrow(game.shot(), self.ARROWS["right"]):
                return False
            game.click(arrow_point(self.ARROWS["right"]), wait=1.2)
            if v.recognise(game.shot()) != "library":     # "You need to complete tree ... first"
                game.back_to("library")
                return False
        return False

    def _start_in_tree(self, game: Game) -> bool:
        tree, order = self._order(game)
        if order:
            started, seen = self._scan(game, tree, lambda slot: slot == order[0])
            if started:
                return True
            wanted = [slot for slot in order if slot in seen]
            if wanted and self._scan(game, tree, lambda slot: slot == wanted[0])[0]:
                return True
        return self._scan(game, None, lambda slot: True)[0]

    def _order(self, game: Game) -> tuple[dict | None, list[int]]:
        """The tree the game is on and its slots ranked by the priorities; ([]) without priorities or data."""
        priority = [str(k) for k in self.settings.get("priority") or []]
        timers = getattr(getattr(game, "socket", None), "timers", None)
        tree_index = getattr(timers, "research_tree", None)
        if not priority or tree_index is None:
            return None, []
        try:
            tree = research.tree(tree_index)
        except (OSError, StopIteration, ValueError):
            return None, []
        levels = getattr(timers, "research_levels", None)
        if levels is not None:
            levels = research.current_levels(tree, levels, getattr(timers, "research_gains", None))
        return tree, research.rank(tree, levels, priority)

    def _scan(self, game: Game, tree: dict | None, pick) -> tuple[bool, set[int]]:
        """Scroll the tree from its left end and research the first available card `pick` accepts (it gets
        the card's slot read from its name, None when not read). Returns (started, slots seen)."""
        y = self.SCROLL_Y
        for _ in range(self.MAX_SCROLLS):                 # to the tree's left end
            before = game.shot()
            game.drag((300, y), (300 + self.SCROLL_STEP, y), wait=1.0)
            if same_view(before, game.shot(), self.TREE_AREA):
                break
        tried: set[tuple[int, int]] = set()
        seen: set[int] = set()
        for _ in range(self.MAX_SCROLLS + 1):
            img = game.shot()
            for node in available_talents(img, self.TREE_AREA):
                if node in tried:
                    continue
                tried.add(node)
                slot = None
                if tree is not None:
                    found = research.match(tree, card_name(img, node)) or \
                        research.match(tree, card_name(img, node, white=False))
                    slot = found["slot"] if found else None
                    if slot is not None:
                        seen.add(slot)
                if pick(slot) and self._research(game, node):
                    if tree is not None and slot is not None and getattr(self, "last_kind", None) is not None:
                        research.learn(tree, slot, self.last_kind)    # a card read by name: its game kind
                    return True, seen
            game.drag((300 + self.SCROLL_STEP, y), (300, y), wait=1.0)
            if same_view(img, game.shot(), self.TREE_AREA):
                return False, seen                        # right end reached
            tried.clear()
        return False, seen

    def _research(self, game: Game, node: tuple[int, int]) -> bool:
        game.click(node, wait=1.5)
        started = pressed = False
        if v.is_green(game.shot(), self.PREVIEW_RESEARCH):
            x1, y1, x2, y2 = self.PREVIEW_RESEARCH
            sent = time.time()
            game.click(((x1 + x2) // 2, (y1 + y2) // 2), wait=1.0)
            reply = game.wait_for_message("StartFirestoneResearchReply", since=sent, timeout=8)
            pressed, started = True, reply is not None
            try:
                self.last_kind = int(reply.data[1]) if reply is not None else None   # [slot, kind, start, start]
            except (AttributeError, IndexError, TypeError, ValueError):
                self.last_kind = None
        game.back_to("library")
        if pressed and not started:
            raise StartNotConfirmed
        return started


def has_arrow(img, rect: v.Rect) -> bool:
    import cv2

    x1, y1, x2, y2 = rect
    hsv = cv2.cvtColor(img[y1:y2, x1:x2], cv2.COLOR_BGR2HSV)
    yellow = (hsv[..., 0] >= 15) & (hsv[..., 0] <= 35) & (hsv[..., 1] > 120) & (hsv[..., 2] > 180)
    return float(yellow.mean()) > 0.05


def arrow_point(rect: v.Rect) -> tuple[int, int]:
    return (rect[0] + rect[2]) // 2, (rect[1] + rect[3]) // 2


def same_view(a, b, rect: v.Rect) -> bool:
    """Whether a drag left the tree where it was (its end reached). Twinkling stars change a few pixels."""
    import numpy as np

    x1, y1, x2, y2 = rect
    diff = np.abs(a[y1:y2, x1:x2].astype(np.int16) - b[y1:y2, x1:x2].astype(np.int16)).max(axis=2)
    return float((diff > 40).mean()) < 0.01


CARD_NAME = (-72, -31, 128, -4)   # a card's name, from its centre (white text above the bar, right of the icon)
NAME_CHARS = "ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz "


def card_name(img, centre: tuple[int, int], white: bool = True) -> str:
    """A talent card's name as read (spaces are often lost: "Guardianpower"): its white text only, or (white
    False) the whole strip by contrast, which reads some cards the first way misses."""
    h, w = img.shape[:2]
    dx1, dy1, dx2, dy2 = CARD_NAME
    rect = (max(0, centre[0] + dx1), max(0, centre[1] + dy1), min(w, centre[0] + dx2), min(h, centre[1] + dy2))
    if rect[2] - rect[0] < 20 or rect[3] - rect[1] < 10:
        return ""
    return (v.read_white_text if white else v.read_text)(img, rect, NAME_CHARS)


def available_talents(img, area: v.Rect) -> list[tuple[int, int]]:
    """Click points of talents that can be researched: a deep-blue card with a progress bar.

    The bar's yellow fill can be anything from empty (0/20) to nearly full, so the card is found by its
    colour and the bar by its dark track. Maxed cards are a lighter blue without a bar, running ones gold and
    locked ones grey: none of them match.
    """
    import cv2
    import numpy as np

    x1, y1, x2, y2 = area
    hsv = cv2.cvtColor(img[y1:y2, x1:x2], cv2.COLOR_BGR2HSV)
    h, s, val = hsv[..., 0], hsv[..., 1], hsv[..., 2]
    card = (h >= 106) & (h <= 120) & (s > 200) & (val > 185) & (val < 245)
    n, _, stats, _ = cv2.connectedComponentsWithStats(card.astype(np.uint8) * 255)
    points = []
    for i in range(1, n):
        x, y, w, ch, _ = stats[i]
        if not (220 <= w <= 300 and 55 <= ch <= 85):
            continue
        bar = hsv[y + ch // 2 + 4:y + ch - 6, x + 75:x + w - 10]      # lower half, right of the icon
        bh, bs, bv = bar[..., 0], bar[..., 1], bar[..., 2]
        track = (bh >= 105) & (bh <= 125) & (bs > 150) & (bv < 150)
        fill = (bh >= 18) & (bh <= 34) & (bs > 120) & (bv > 200)
        text = (bs < 60) & (bv > 200)
        if bar.size and float((track | fill | text).mean()) > 0.4:
            points.append((x1 + x + w // 2, y1 + y + ch // 2))
    return sorted(points, key=lambda p: (p[0] // 150, p[1]))


class OracleRituals(Task):
    name = "oracle_rituals"
    min_level = 200
    RITUALS_TAB = (545, 290)
    CARDS = [(650, 140, 930, 375), (940, 140, 1220, 375), (650, 385, 930, 620), (940, 385, 1220, 620)]
    NEW_RITUALS = (930, 635, 1080, 665)

    def run(self, game: Game) -> datetime:
        game.go("oracle")
        game.click(self.RITUALS_TAB, wait=1.5)
        # A claimed ritual frees the slot for any card, also one earlier in the grid (the player may have
        # started them out of order), so go round until a whole pass finds nothing to claim or start.
        for _ in range(3):
            clicked = 0
            for card in self.CARDS:
                for _ in range(2):                  # claim, then start
                    if not click_green(game, card, limit=1, screen="oracle"):
                        break
                    clicked += 1
                    game.click(self.RITUALS_TAB, wait=1.5)
            if not clicked:
                break
        game.wait_for("oracle", timeout=6)        # a connection overlay can cover the timers for a moment
        img = game.shot()
        card_timers = [v.read_duration(img, (x1 + 10, y2 - 60, x2 - 10, y2 - 15)) for x1, _, x2, y2 in self.CARDS]
        soonest = earliest(*card_timers, v.read_duration(img, self.NEW_RITUALS))
        return now_plus(earliest(soonest, timedelta(hours=1)), timedelta(hours=1))
