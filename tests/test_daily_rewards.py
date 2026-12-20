"""Daily rewards: the Oracle's gift is looked for only when the server says it is waiting, and a paid deal
(orange price button) is never pressed."""

import time
from pathlib import Path
from types import SimpleNamespace

import cv2

from firebot_web.net.socket import DailyClaims, last_daily_reset
from firebot_web.tasks.more import DailyRewards
from firebot_web.vision import vision as v

FIX = Path(__file__).parent / "fixtures"


class FakeGame:
    def __init__(self, gift_claimed_at):
        daily = DailyClaims()
        daily.oracle_gift = gift_claimed_at
        daily.mystery_box = time.time()                  # claimed today
        self.socket = SimpleNamespace(daily=daily)
        self.went, self.clicks, self.shots = [], [], []
        self.in_shop = []                                # clicks made while the Oracle's shop was open
        self.img = cv2.imread(str(FIX / "store_checkin.png"))

    def go(self, target):
        self.went.append(target)
        self.img = cv2.imread(str(FIX / ("store_checkin.png" if target == "store" else "rituals.png")))

    def click(self, point, wait=None):
        self.clicks.append(point)
        if self.screen() == "oracle_market":
            self.in_shop.append(point)
        if point == DailyRewards.ORACLE_MARKET:
            self.img = cv2.imread(str(FIX / "oracle_market.png"))   # three paid deals, no free gift

    def shot(self):
        return self.img

    def screen(self):
        return v.recognise(self.img)

    def wait_for(self, screen, timeout=4):
        return self.screen() == screen

    def back_to(self, screen):
        return self.screen() == screen

    def wait_for_message(self, name, since, timeout=4):
        return None

    def save_shot(self, label, img=None):
        self.shots.append(label)
        return label


def test_gift_claimed_today_skips_the_oracle():
    game = FakeGame(gift_claimed_at=time.time())
    DailyRewards().run(game)
    assert game.went == ["store"]


def test_waiting_gift_never_presses_a_paid_deal():
    game = FakeGame(gift_claimed_at=last_daily_reset(time.time()) - 3600)
    DailyRewards().run(game)
    assert game.went == ["store", "oracle"]
    assert game.in_shop == [DailyRewards.DAILY_DEALS_TAB]   # the tab only: no deal pressed
    assert game.shots == ["oracle-gift-not-found"]


def test_free_mystery_box_is_found_on_its_card():
    """The store's Daily deals tab with today's box waiting (the screen the bot missed on 2026-12-07)."""
    img = cv2.imread(str(FIX / "store_mystery_box.png"))
    assert v.recognise(img) == "store"
    assert len(v.find_green_buttons(img, DailyRewards.MYSTERY_CARD)) == 1
    x1, _, x2, _ = DailyRewards.MYSTERY_CARD
    paid = [b for b in v.find_green_buttons(img, (0, 0, 1280, 720)) if not x1 <= b[0] <= x2]
    assert paid == []                      # the $0.99 / $1.99 deals never count as free


def test_next_run_is_just_after_the_daily_reset_when_all_was_claimed():
    from datetime import datetime, timedelta

    game = FakeGame(gift_claimed_at=time.time())
    nxt = DailyRewards().run(game)
    after_reset = datetime.fromtimestamp(last_daily_reset(time.time())) + timedelta(days=1, minutes=5)
    assert nxt <= after_reset + timedelta(seconds=5)
    assert nxt > datetime.now() + timedelta(hours=6) or after_reset < datetime.now() + timedelta(hours=6)


def test_a_gift_left_unclaimed_is_tried_again_after_6_hours():
    from datetime import datetime, timedelta

    game = FakeGame(gift_claimed_at=last_daily_reset(time.time()) - 3600)
    nxt = DailyRewards().run(game)
    assert nxt <= datetime.now() + timedelta(hours=6, seconds=5)
