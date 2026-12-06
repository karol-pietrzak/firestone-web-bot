"""War machine daily liberation missions, on real screenshots."""

import time
from datetime import datetime, timedelta
from pathlib import Path
from types import SimpleNamespace

import cv2

from firebot_web.net.socket import last_daily_reset
from firebot_web.tasks.warfront import WarMachineMissions
from firebot_web.vision import vision as v

FIX = Path(__file__).parent / "fixtures"


def img(name):
    return cv2.imread(str(FIX / f"{name}.png"))


class FakeGame:
    """Liberation list -> (Liberate) battle -> rewards popup -> (OK) list with that card liberated."""

    def __init__(self, done=None):
        self.socket = SimpleNamespace(warfront=SimpleNamespace(done_today=lambda t: done))
        self.screen_img = img("wm_liberation_open")
        self.clicks, self.went, self.battles = [], [], 0
        self._after_ok = None

    def go(self, target):
        self.went.append(target)

    def click(self, point, wait=None):
        self.clicks.append(point)
        if point == WarMachineMissions.DAILY_BUTTON:
            self.screen_img = img("wm_daily")
        elif point == WarMachineMissions.OPEN_LIBERATION:
            self.screen_img = img("wm_liberation_open")
        elif v.recognise(self.screen_img) == "wm_liberation":     # a Liberate button
            self.battles += 1
            self.screen_img = img("wm_battle_won")
            self._after_ok = img("wm_liberation_one_done") if self.battles == 1 else img("wm_liberation_done")
        else:                                                      # OK on the rewards popup
            self.screen_img = self._after_ok

    def shot(self):
        return self.screen_img

    def screen(self):
        return v.recognise(self.screen_img)

    def wait_for(self, screen, timeout=4):
        return self.screen() == screen

    def wait_for_message(self, name, since, timeout=4):
        return object()

    def drag(self, *a, **k):
        pass

    def sleep(self, s):
        pass

    def home(self):
        pass

    def save_shot(self, label, img=None):
        return label


def test_nothing_to_do_when_the_server_lists_all_done():
    game = FakeGame(done={"LM0", "LM1", "LM2", "LM3", "LM4"})
    nxt = WarMachineMissions().run(game)
    assert game.went == [] and nxt > datetime.now()
    assert nxt == datetime.fromtimestamp(last_daily_reset(time.time())) + timedelta(days=1, minutes=5)


def test_liberates_and_presses_ok():
    game = FakeGame()
    nxt = WarMachineMissions().run(game)
    assert game.went == ["warfront"]
    assert game.battles == 2            # the second list shown (all done) has no Liberate left
    assert (639, 512) in game.clicks    # the rewards popup's OK
    assert nxt - datetime.now() > timedelta(hours=-1)
