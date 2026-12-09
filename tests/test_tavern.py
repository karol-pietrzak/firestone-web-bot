"""Tavern beer trade and the Scarab's game free token, on the screens seen on 2026-12-09."""

import json
import time
from pathlib import Path
from types import SimpleNamespace

import cv2

from firebot_web.net.protocol import parse_incoming
from firebot_web.net.socket import DailyClaims, last_daily_reset
from firebot_web.tasks.tavern import ScarabToken, TavernBeer
from firebot_web.vision import vision as v

FIX = Path(__file__).parent / "fixtures"
load = lambda name: cv2.imread(str(FIX / f"{name}.png"))   # noqa: E731
MARKET, TRADED = load("tavern_market"), load("tavern_traded")          # 1796 beer; 296 after one trade
FREE, CLAIMED = load("scarab_market_free"), load("scarab_claimed")


def test_screens():
    assert v.recognise(load("tavern_menu")) == "tavern_menu"
    assert v.recognise(load("tavern_inside")) == "tavern"
    assert v.recognise(MARKET) == "tavern_market" and v.recognise(TRADED) == "tavern_market"
    assert v.recognise(load("scarab_game")) == "scarab"
    assert v.recognise(FREE) == "scarab_market" and v.recognise(CLAIMED) == "scarab_market"


class FakeGame:
    """Clicking `button` turns the screen into the one after it, and the server answers."""

    def __init__(self, img, after, reply, flag=None, button=None):
        self.img, self.after, self.reply, self.button = img, after, reply, button
        self.clicks, self.said, self.shots, self.replied = [], [], [], None
        self.say = self.said.append
        self.socket = SimpleNamespace(daily=SimpleNamespace(scarab_token=flag))

    def go(self, target):
        self.went = target

    def wait_for(self, screen, timeout=0):
        return v.recognise(self.img) == screen

    def wait_for_message(self, name, since, timeout=0):
        return self.replied if name == self.reply else None

    def shot(self):
        return self.img

    def click(self, point, wait=None):
        self.clicks.append(point)
        x1, y1, x2, y2 = self.button or (0, 0, 0, 0)
        if self.after is not None and point == ((x1 + x2) // 2, (y1 + y2) // 2):
            self.img, self.after, self.replied = self.after, None, object()

    def save_shot(self, label, img=None):
        self.shots.append(label)
        return label


def test_trades_beer_while_there_is_enough():
    game = FakeGame(MARKET, TRADED, "TavernTradeBeersReply", button=TavernBeer.TRADE)
    TavernBeer().run(game)
    assert game.went == "tavern" and game.said == ["[tavern] traded 1500 beer for 5 game tokens"]


def test_no_trade_without_enough_beer():
    game = FakeGame(TRADED, None, "TavernTradeBeersReply")
    TavernBeer().run(game)
    assert game.said == [] and game.shots == []


def test_claims_the_free_token():
    game = FakeGame(FREE, CLAIMED, "ScarabGameDailyPharaohTokenClaimReply", flag=True, button=ScarabToken.FREE)
    task = ScarabToken()
    assert task.needed(game)
    task.run(game)
    assert game.went == "scarab" and game.said == ["[scarab] claimed the free Pharaoh's token"]
    assert game.socket.daily.scarab_token is False and not task.needed(game)


def test_already_claimed():
    game = FakeGame(CLAIMED, None, "ScarabGameDailyPharaohTokenClaimReply", flag=None)
    task = ScarabToken()
    task.run(game)
    assert game.said == [] and game.shots == [] and not task.needed(game)


def test_token_flag_from_the_game_data():
    daily = DailyClaims()
    load_reply = json.dumps({"Function": "ScarabGameReplies", "SubFunction": "LoadScarabGameReply",
                             "Data": [json.dumps({"monthly": 1, "dailyFreePharaohTokenAvailable": True})]})
    daily.on_message(parse_incoming(0, load_reply))
    assert daily.scarab_token is True
    claim = '{"Function":"ScarabGameReplies","SubFunction":"ScarabGameDailyPharaohTokenClaimReply","Data":["1"]}'
    daily.on_message(parse_incoming(0, claim))
    assert daily.scarab_token is False


def test_looks_once_a_day_when_the_data_says_nothing():
    task, game = ScarabToken(), SimpleNamespace(socket=SimpleNamespace(daily=SimpleNamespace(scarab_token=None)))
    reset = last_daily_reset(time.time())
    task._checked = reset - 60
    assert task.needed(game) == (time.time() >= reset + task.SETTLE)
    task._checked = time.time()
    assert not task.needed(game)
