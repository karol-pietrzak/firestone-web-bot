"""Town > Tavern (seen 2026-12-09): beer traded for game tokens, and the Scarab's game's free Pharaoh's token.

The Tavern building opens a small "Tavern" window with two cards: the Tavern (a card game paid with game
tokens) and the Scarab's game.
- Tavern: the game's own data says how much beer there is (BeerState), so the bot goes only when a trade is
  possible. The "+" next to the token count opens the Tavern's market. Its first offer is 5 game tokens for
  1500 beer, a green button while there is enough beer and grey after that. The other two cost gems and are
  never pressed. The server confirms each trade (TavernTradeBeersReply).
- Scarab's game: its Market (right side) opens on a shop whose Daily deals tab starts with a free Pharaoh's
  token (green "Free" button, "Claimed" once taken); the deals after it cost real money. The game reloads
  the Scarab game's data after the daily reset and says there whether the token waits
  (dailyFreePharaohTokenAvailable), so the bot opens the shop only then, or once a day when it doesn't know.
"""

from __future__ import annotations

import time
from datetime import datetime, timedelta

from firebot_web.game import Game
from firebot_web.net.socket import last_daily_reset
from firebot_web.tasks.base import Task, report
from firebot_web.vision import vision as v

BEER_PER_TRADE, TOKENS_PER_TRADE = 1500, 5


class TavernBeer(Task):
    name = "tavern_beer"
    TOKENS_PLUS = (1148, 32)               # Tavern screen: "+" next to the game tokens
    TRADE = (243, 408, 423, 452)           # Tavern's market: the beer offer's button
    EVERY = timedelta(hours=4)
    MAX_TRADES = 20
    STALE = 12 * 3600           # beer also comes from things the data shows only at the next currency list

    @staticmethod
    def _state(game):
        return getattr(getattr(game, "socket", None), "beer", None)

    def needed(self, game) -> bool:
        """Only when the game's data says there is beer for a trade. When the amount isn't known, or hasn't been
        exact for half a day (the game sends it again at every load and daily reset, so that is rare), the
        market is looked at."""
        state = self._state(game)
        beer, known_at = getattr(state, "beer", None), getattr(state, "known_at", None)
        if beer is None or beer >= BEER_PER_TRADE:
            return True
        return known_at is None or time.time() - known_at >= self.STALE

    def run(self, game: Game) -> datetime:
        game.go("tavern")
        game.click(self.TOKENS_PLUS, wait=1.5)
        if not game.wait_for("tavern_market", timeout=4):
            report(game, f"[tavern] the Tavern's market did not open ({game.save_shot('tavern-market')})")
            return datetime.now() + self.EVERY
        traded, offered = 0, True
        for _ in range(self.MAX_TRADES):
            if not v.is_green(game.shot(), self.TRADE):
                offered = False
                break
            since = time.time()
            x1, y1, x2, y2 = self.TRADE
            game.click(((x1 + x2) // 2, (y1 + y2) // 2), wait=1.0)
            if game.wait_for_message("TavernTradeBeersReply", since) is None:
                break
            traded += 1
        state = self._state(game)
        if not offered and hasattr(state, "seen_below_a_trade"):
            state.seen_below_a_trade(time.time())      # no (more) trade offered: believe the screen
        if traded:
            report(game, f"[tavern] traded {traded * BEER_PER_TRADE} beer for {traded * TOKENS_PER_TRADE} game tokens")
        return datetime.now() + self.EVERY


class ScarabToken(Task):
    name = "scarab_token"
    min_level = 60
    MARKET = (1205, 505)                   # Scarab's game: "Market" on the right
    DAILY_TAB = (97, 264)                  # the shop reopens on the tab used last
    FREE = (362, 517, 543, 563)            # Daily deals: the first card's "Free" button
    SETTLE = 600                           # after a reset, give the game time to reload the data itself

    def __init__(self, settings=None):
        super().__init__(settings)
        self._checked: float | None = None   # when the shop was last looked at

    @staticmethod
    def _flag(game):
        daily = getattr(getattr(game, "socket", None), "daily", None)
        return getattr(daily, "scarab_token", None)

    def needed(self, game) -> bool:
        """The game's data says the token waits, or the shop hasn't been looked at since the daily reset."""
        if self._flag(game):
            return True
        now = time.time()
        reset = last_daily_reset(now)
        return now >= reset + self.SETTLE and (self._checked is None or self._checked < reset)

    def run(self, game: Game) -> datetime:
        waiting = bool(self._flag(game))
        game.go("scarab")
        game.click(self.MARKET, wait=1.5)
        if not game.wait_for("scarab_market", timeout=4):
            report(game, f"[scarab] the Scarab's game market did not open ({game.save_shot('scarab-market')})")
            return datetime.now() + timedelta(hours=1)
        game.click(self.DAILY_TAB, wait=1.5)
        img = game.shot()
        if v.is_free_button(img, self.FREE):
            since = time.time()
            x1, y1, x2, y2 = self.FREE
            game.click(((x1 + x2) // 2, (y1 + y2) // 2), wait=1.5)
            if game.wait_for_message("ScarabGameDailyPharaohTokenClaimReply", since) is not None:
                report(game, "[scarab] claimed the free Pharaoh's token")
            else:
                report(game, f"[scarab] pressed Free, the server didn't confirm ({game.save_shot('scarab-token')})")
        elif waiting:
            report(game, f"[scarab] the free Pharaoh's token waits, no Free button ({game.save_shot('scarab-token')})")
        self._checked = time.time()
        daily = getattr(game.socket, "daily", None)
        if daily is not None:
            daily.scarab_token = False
        return datetime.fromtimestamp(last_daily_reset(time.time()) + 86400 + self.SETTLE)


class ScarabPlay(Task):
    """Spin the Scarab's game with the coins there are (the middle count, top; "Play 5" costs 5). The bet per
    spin (x5 button) is left as the player set it. Each spin is confirmed by ScarabGameRollReply; the reels
    stop in about 3 seconds and show what was won, without a window to close (seen 2026-12-09)."""

    name = "scarab_play"
    min_level = 60
    COINS = (920, 18, 1000, 44)
    PLAY = (552, 615, 728, 685)
    PLAY_LABEL = (560, 617, 720, 641)       # "Play 5"
    EVERY = timedelta(hours=3)
    MAX_SPINS = 60

    def run(self, game: Game) -> datetime:
        game.go("scarab")
        spins = 0
        for _ in range(self.MAX_SPINS):
            img = game.shot()
            coins = v.read_count(img, self.COINS)
            cost = v.read_white_text(img, self.PLAY_LABEL, "Play0123456789").removeprefix("Play")
            if coins is None or not cost.isdigit() or coins < int(cost) or not v.is_green(img, self.PLAY):
                break
            since = time.time()
            x1, y1, x2, y2 = self.PLAY
            game.click(((x1 + x2) // 2, (y1 + y2) // 2), wait=0.5)
            if game.wait_for_message("ScarabGameRollReply", since) is None:
                break
            spins += 1
            game.sleep(3.5)                     # the reels
        if spins:
            report(game, f"[scarab] played {spins} spin(s)")
        return datetime.now() + self.EVERY
