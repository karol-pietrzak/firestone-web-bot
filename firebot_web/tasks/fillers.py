"""AutoUpgrade and AutoSkill (RULES.md §3): small actions on the main screen while no task is near.

The scheduler calls `tick` only when the main battle screen is showing and no task is due within 30 s.
"""

from __future__ import annotations

import time

from firebot_web.game import Game
from firebot_web.vision import vision as v

# Upgrade cards along the bottom bar, left to right (slot 0 .. 6).
UPGRADE_CARDS = [(12, 610, 135, 708), (337, 610, 460, 708), (465, 610, 588, 708), (593, 610, 716, 708),
                 (721, 610, 844, 708), (849, 610, 972, 708), (977, 610, 1100, 708)]
SKILL_BUTTONS = [(205, 678), (255, 678), (305, 678)]
SKILL_READY_BRIGHTNESS = 150


MODE_BUTTON = (1185, 660)            # cycles: Next milestone -> max -> x1 -> x10 -> x100 (templates: milestone, max, x100)
MODE_AREA = (1100, 600, 1280, 720)


GUARDIAN_CARD = 5                    # the active guardian's card on the bottom bar
MODES = ("milestone", "max", "x100")


def upgrade_mode(img) -> str | None:
    """The upgrade button's mode, if it is one of the three the bot knows."""
    return next((m for m in MODES if v.has(img, f"upgrade_mode_{m}", MODE_AREA)), None)


def ensure_mode(game: Game, mode: str) -> bool:
    """Press the mode button until it shows `mode` ("milestone", "max" or "x100"); it cycles through five modes."""
    for _ in range(6):
        img = game.shot()
        if v.recognise(img) != "main":
            return False
        if v.has(img, f"upgrade_mode_{mode}", MODE_AREA):
            return True
        game.click(MODE_BUTTON, wait=0.6)
    return False


def card_affordable(img, card: v.Rect) -> bool:
    """A hero card is orange when its upgrade can be paid, grey when not (the portrait is colourful either
    way, so only the card's own background corner is looked at)."""
    import cv2

    x1, y1, x2, _ = card
    hsv = cv2.cvtColor(img[y1 + 4:y1 + 36, x2 - 55:x2 - 6], cv2.COLOR_BGR2HSV)
    return float(((hsv[..., 0] >= 8) & (hsv[..., 0] <= 25) & (hsv[..., 1] > 120)).mean()) > 0.4


def parse_cost(text: str) -> float | None:
    """'7.1e433' / '12500' -> log10 of the cost (the numbers are far beyond float range)."""
    import math
    import re

    m = re.search(r"(\d+(?:\.\d+)?)(?:e(\d+))?", text)
    if not m:
        return None
    mantissa = float(m.group(1))
    if mantissa <= 0:
        return None
    return math.log10(mantissa) + (int(m.group(2)) if m.group(2) else 0)


def card_cost(img, card: v.Rect) -> float | None:
    """log10 of the card's price. Both OCR ways are tried: the plain one misses short prices such as '69'."""
    x1, _, x2, _ = card
    return v.read_magnitude(img, (x1 + 28, 684, x2 - 4, 708))


BURST_SECONDS = 30         # one tick buys for at most this long, so tasks are never held up
BURST_CLICKS = 80
# After a lost boss fight the run farms the stage below; a forward arrow then shows right of the stage bar,
# and pressing it goes back to the boss. (The skull itself does nothing.)
STAGE_FORWARD_AREA = (760, 0, 860, 60)
BOSS_RETRY = 180           # seconds between boss attempts while the run is farming


def stage_forward(img) -> tuple[int, int] | None:
    """Where the forward arrow is, when the run is farming below its boss."""
    score, point = v.match(img, "stage_forward", STAGE_FORWARD_AREA)
    return point if score >= 0.8 else None


class AutoUpgrade:
    """Levels up heroes between tasks.

    Strategy "milestone" (default): put the game's buy button in "Next milestone" mode, then buy the cheapest
    affordable milestone among the chosen cards, one per tick. Milestones multiply a hero's attributes, so
    reaching them cheapest-first is the most damage per gold. Strategy "all": click every chosen card in
    whatever mode the game is in.
    """

    name = "auto_upgrade"

    def __init__(self, settings: dict):
        self.settings = settings
        self._last = 0.0
        self._more = False        # the last burst stopped with upgrades still affordable
        self._boss_at = 0.0

    @property
    def enabled(self) -> bool:
        return bool(self.settings.get("enabled", False))

    @property
    def interval(self) -> float:
        return float(self.settings.get("interval_seconds", 20))

    def next_in(self) -> float:
        """Seconds until this filler wants to run again (the scheduler wakes up for it)."""
        return 0.0 if self._more else max(0.0, self._last + self.interval - time.time())

    @property
    def slots(self) -> list[int]:
        raw = self.settings.get("slots") or list(range(len(UPGRADE_CARDS)))
        return [s for s in raw if isinstance(s, int) and 0 <= s < len(UPGRADE_CARDS)]

    def tick(self, game: Game) -> None:
        if self.next_in() > 0:
            return
        self._last = time.time()
        if self.early_in_run(game):
            self._max_all(game)
        elif self.settings.get("strategy", "milestone") == "all":
            self._click_all(game)
        else:
            self._cheapest_milestones(game)
        # Not only after buying: the heroes also grow stronger from research, guardians and the like, and a
        # run left farming with nothing to buy would otherwise stay there all night.
        self._retry_boss(game)

    def early_in_run(self, game: Game) -> bool:
        """Right after an empowerment gold grows so fast that a hero can take thousands of levels at once, and
        buying one milestone per click falls far behind: for the first minutes of a run, buy "max" instead."""
        minutes = float(self.settings.get("max_minutes_after_empower", 15))
        started = getattr(getattr(game, "socket", None), "last_empowerment", None)
        return bool(minutes > 0 and started and time.time() - started < minutes * 60)

    def run_now(self, game: Game) -> None:
        """A round on request: buy now and try the boss now, whatever the timers say."""
        self._last = self._boss_at = 0.0
        self._more = False
        self.tick(game)

    def _retry_boss(self, game: Game) -> None:
        """After a lost boss fight the run farms waves until someone moves on: try the boss again every few minutes."""
        if time.time() - self._boss_at < BOSS_RETRY:
            return
        img = game.shot()
        arrow = stage_forward(img) if v.recognise(img) == "main" else None
        if arrow:
            self._boss_at = time.time()
            game.click(arrow, wait=0.5)

    def _click_all(self, game: Game) -> None:
        for slot in self.slots:
            if game.screen() != "main":   # a popup appeared: stop clicking the bottom bar
                return
            x1, y1, x2, y2 = UPGRADE_CARDS[slot]
            game.click(((x1 + x2) // 2, (y1 + y2) // 2), wait=0.4)

    def _ensure_mode(self, game: Game, mode: str) -> bool:
        return ensure_mode(game, mode)

    def _max_all(self, game: Game) -> int:
        """Early in a run: in "Upgrade max" mode, click every chosen card that can be paid. Returns how many."""
        if not self._ensure_mode(game, "max"):
            return 0
        img = game.shot()
        bought = 0
        for slot in self.slots:
            if v.recognise(img) != "main":     # a popup appeared: stop clicking the bottom bar
                break
            card = UPGRADE_CARDS[slot]
            if card_affordable(img, card):
                x1, y1, x2, y2 = card
                game.click(((x1 + x2) // 2, (y1 + y2) // 2), wait=0.35)
                bought += 1
                img = game.shot()              # the gold just went down: look again before the next card
        return bought

    def _cheapest_milestones(self, game: Game) -> int:
        """Spend the gold: first 100 levels at a time, then milestone by milestone, always on the cheapest
        affordable card, until nothing is affordable or the burst's time is up. One milestone per click falls
        far behind when the gold allows hundreds of levels (21 milestones in 20 s with every card still
        affordable), so the x100 mode does the bulk and the milestone mode the rest. Returns how many clicks."""
        self._more = False
        end = time.time() + BURST_SECONDS
        bought = 0
        for mode in ("x100", "milestone"):
            if not self._ensure_mode(game, mode):
                return bought
            n, left = self._buy_cheapest(game, end)
            bought += n
            if left:                       # time is up with upgrades still affordable: carry on next tick
                self._more = True
                break
        return bought

    def _buy_cheapest(self, game: Game, end: float) -> tuple[int, bool]:
        """Click the cheapest affordable card in the current mode, again and again. Only the card just bought
        changes price, so only it is read again. Returns (clicks, whether something affordable is left)."""
        costs: dict[int, float | None] = {}
        bought = 0
        while bought < BURST_CLICKS:
            img = game.shot()
            if v.recognise(img) != "main":     # a popup appeared: stop clicking the bottom bar
                return bought, False
            options = []
            for slot in self.slots:
                card = UPGRADE_CARDS[slot]
                if not card_affordable(img, card):
                    continue
                if costs.get(slot) is None:
                    costs[slot] = card_cost(img, card)
                # An unreadable price must not hide an affordable card: it goes last instead.
                options.append((costs[slot] if costs[slot] is not None else float("inf"), slot))
            if not options:
                return bought, False
            if time.time() >= end:
                return bought, True
            _, slot = min(options)
            x1, y1, x2, y2 = UPGRADE_CARDS[slot]
            game.click(((x1 + x2) // 2, (y1 + y2) // 2), wait=0.35)
            costs.pop(slot, None)
            bought += 1
        return bought, True


class AutoSkill:
    name = "auto_skill"

    def __init__(self, settings: dict):
        self.settings = settings
        self._step = 0

    def next_in(self) -> float:
        return 3.0

    @property
    def enabled(self) -> bool:
        return bool(self.settings.get("enabled", False))

    @property
    def combo(self) -> list[int]:
        raw = str(self.settings.get("combo", "1"))
        steps = [int(p) for p in raw.replace(" ", "").split(",") if p in ("1", "2", "3")]
        return steps[:10]

    def tick(self, game: Game) -> None:
        combo = self.combo
        if not combo:
            return
        step = combo[self._step % len(combo)]
        x, y = SKILL_BUTTONS[step - 1]
        # A skill on cooldown is darkened (brightness ~80-110); a ready one is lit (~200).
        if v.brightness(game.shot(), (x - 14, y - 16, x + 14, y + 16)) > SKILL_READY_BRIGHTNESS:
            game.click((x, y), wait=0.3)
            self._step += 1
