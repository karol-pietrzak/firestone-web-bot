"""Arcane crystal, on the screens seen on 2026-12-08: one pickaxe (green Hit, x1), then none (grey Hit)."""

from pathlib import Path
from types import SimpleNamespace

import cv2

from firebot_web.net.protocol import parse_outgoing
from firebot_web.tasks.crystal import ArcaneCrystal
from firebot_web.vision import vision as v

FIX = Path(__file__).parent / "fixtures"
load = lambda name: cv2.imread(str(FIX / f"{name}.png"))   # noqa: E731
READY, EMPTY = load("arcane_crystal"), load("arcane_crystal_empty_x5")


class FakeGame:
    def __init__(self, img):
        self.img, self.clicks, self.said, self.shots, self.sent = img, [], [], [], None
        self.say = self.said.append
        self.socket = SimpleNamespace(seen_since=lambda t, name, incoming=True: self.sent)

    def go(self, target):
        assert target == "arcane_crystal"

    def shot(self):
        return self.img

    def click(self, point, wait=None):
        self.clicks.append(point)
        if point == ArcaneCrystal.HIT and self.img is READY:
            self.sent = parse_outgoing(0, "ArcaneCrystalHit|==|-|==|-|==|7|==|25543|-+-|x|-+-|915")
            self.img = EMPTY

    def back_to(self, screen):
        return False

    def sleep(self, s):
        pass

    def save_shot(self, label, img=None):
        self.shots.append(label)


def test_screens_and_button():
    assert v.recognise(READY) == "arcane_crystal" and v.recognise(EMPTY) == "arcane_crystal"
    assert v.is_green(READY, ArcaneCrystal.HIT_AREA) and not v.is_green(EMPTY, ArcaneCrystal.HIT_AREA)
    assert v.read_white_text(EMPTY, ArcaneCrystal.MULTIPLIER_TEXT, "x0123456789") == "x5"


def test_spends_the_pickaxes_until_the_hit_button_greys():
    game = FakeGame(READY)
    ArcaneCrystal().run(game)
    assert game.clicks.count(ArcaneCrystal.HIT) == 1 and game.shots == []
    assert game.said == ["[arcane_crystal] hit the crystal with 7 pickaxe(s)"]


def test_does_nothing_without_pickaxes():
    game = FakeGame(EMPTY)
    ArcaneCrystal().run(game)
    assert game.clicks == [] and game.said == []
