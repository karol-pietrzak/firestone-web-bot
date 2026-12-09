"""Chaos rift free hits and Scarab's game spins, on the screens seen on 2026-12-09."""

from pathlib import Path
from types import SimpleNamespace

import cv2

from firebot_web.net.protocol import parse_outgoing
from firebot_web.tasks.chaos_rift import ChaosRift
from firebot_web.tasks.tavern import ScarabPlay
from firebot_web.vision import vision as v

FIX = Path(__file__).parent / "fixtures"
load = lambda name: cv2.imread(str(FIX / f"{name}.png"))   # noqa: E731
RIFT_X1, RIFT_X20 = load("rift_x1"), load("rift_m4")          # x1 "Hit 1"; x20 "Hit 10"
SCARAB_10, SCARAB_5 = load("scarab_play_ready"), load("spin_b")


class FakeGame:
    """Each press of `button` shows the next screen; the server answers with `sent` and `reply`."""

    def __init__(self, screens, button, sent, reply):
        self.screens, self.button, self.sent_text, self.reply = list(screens), button, sent, reply
        self.clicks, self.said, self.msg = [], [], None
        self.say = self.said.append
        self.socket = SimpleNamespace(seen_since=lambda t, name, incoming=True: self.msg if not incoming else None)

    def go(self, target):
        self.went = target

    def shot(self):
        return self.screens[0]

    def click(self, point, wait=None):
        self.clicks.append(point)
        x1, y1, x2, y2 = self.button
        if point == ((x1 + x2) // 2, (y1 + y2) // 2) and len(self.screens) > 1:
            self.screens.pop(0)
            self.msg = parse_outgoing(0, self.sent_text)

    def wait_for_message(self, name, since, timeout=0):
        return object() if name == self.reply and self.msg is not None else None

    def sleep(self, s):
        pass


def test_screens():
    assert v.recognise(RIFT_X1) == "chaos_rift" and v.recognise(RIFT_X20) == "chaos_rift"
    assert v.read_white_text(RIFT_X1, ChaosRift.MOONS, "0123456789") == "10"
    assert v.has(RIFT_X1, "rift_free_hit", ChaosRift.HIT_COST)


def test_uses_the_free_hits_then_stops():
    spent = RIFT_X1.copy()
    x1, y1, x2, y2 = ChaosRift.MOONS
    spent[y1:y2, x1:x2] = spent[y1, x1]           # no number: no free hits left
    game = FakeGame([RIFT_X20, spent], ChaosRift.HIT, "DarkGodHit|==|-|==|-|==|10|==|0|-+-|x|-+-|915",
                    "DarkGodHitReply")
    ChaosRift().run(game)
    assert game.went == "chaos_rift" and len(game.clicks) == 1
    assert game.said == ["[chaos_rift] used 10 free hit(s) on the boss"]


def test_spins_while_there_are_coins():
    game = FakeGame([SCARAB_10, SCARAB_5, SCARAB_5], ScarabPlay.PLAY, "ScarabGameRoll|==|-|==|-|==|5|==|0|-+-|x|-+-|915",
                    "ScarabGameRollReply")
    zero = SCARAB_5.copy()
    x1, y1, x2, y2 = ScarabPlay.COINS
    zero[y1:y2, x1:x2] = zero[y1, x1]
    game.screens = [SCARAB_10, SCARAB_5, zero]
    ScarabPlay().run(game)
    assert game.went == "scarab" and len(game.clicks) == 2 and game.said == ["[scarab] played 2 spin(s)"]


def test_counts_read_even_a_single_digit():
    assert v.read_count(load("rift_8"), ChaosRift.MOONS) == 8          # missed by the white-text read alone
    assert v.read_count(RIFT_X1, ChaosRift.MOONS) == 10
    assert v.read_count(SCARAB_10, ScarabPlay.COINS) == 10 and v.read_count(SCARAB_5, ScarabPlay.COINS) == 5
