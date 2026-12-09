"""Opening chests, on the screens seen on 2026-12-07: the bag with one Solar chest, its window, the rewards."""

from pathlib import Path
from types import SimpleNamespace

import cv2

from firebot_web.tasks.chests import OpenChests, filled_cells
from firebot_web.vision import vision as v

FIX = Path(__file__).parent / "fixtures"
load = lambda name: cv2.imread(str(FIX / f"{name}.png"))   # noqa: E731


def test_filled_cells():
    assert filled_cells(load("bag_chests_empty")) == []
    assert filled_cells(load("bag_chests_one")) == [(1048, 130)]
    assert len(filled_cells(load("bag_items"))) == 9


def test_bag_screens():
    assert v.recognise(load("bag_chests_one")) == "bag_chests"
    assert v.recognise(load("bag_items")) == "bag"
    assert v.recognise(load("chest_window")) is None


class FakeGame:
    """The bag with one chest; opening it answers only when `reply` is set."""

    def __init__(self, reply="OpenCelestialChestReply"):
        self.img, self.clicks, self.shots, self.said = load("bag_chests_one"), [], [], []
        self.reply = reply
        self.socket = SimpleNamespace(seen_since=lambda t, name: name if self.opened and name == self.reply else None)
        self.opened = False
        self.say = self.said.append

    def go(self, target):
        assert target == "bag_chests"

    def shot(self):
        return self.img

    def click(self, point, wait=None):
        self.clicks.append(point)
        if self.img is BAG_ONE and point == (1048, 130):
            self.img = WINDOW
        elif self.img is WINDOW and v.find_green_buttons(WINDOW, OpenChests.OPEN_AREA)[-1] == point:
            self.opened, self.img = True, OPENED

    def back_to(self, screen):
        self.img = load("bag_chests_empty")
        return True

    def sleep(self, s):
        pass

    def save_shot(self, label, img=None):
        self.shots.append(label)


BAG_ONE, WINDOW, OPENED = load("bag_chests_one"), load("chest_window"), load("chest_opened")


def _game(**kw):
    g = FakeGame(**kw)
    g.img = BAG_ONE
    return g


def test_opens_the_chest_and_says_so():
    game = _game()
    OpenChests().run(game)
    assert game.opened and game.shots == []
    assert game.said == ["[open_chests] opened 1: CelestialChest"]


def test_stops_when_the_server_does_not_answer():
    game = _game(reply=None)
    OpenChests._wait_for_reply.__defaults__ = (0.5,)
    try:
        OpenChests().run(game)
    finally:
        OpenChests._wait_for_reply.__defaults__ = (6.0,)
    assert game.shots == ["chest-no-reply"] and game.said == []


class GearGame(FakeGame):
    """A gear chest: its rewards have no close X; Escape closes them (or the tap on an empty spot does)."""

    def __init__(self, closes_with):
        super().__init__(reply="OpenGearChestReply")
        self.closes_with, self.pressed = closes_with, []

    def click(self, point, wait=None):
        super().click(point, wait)
        if self.img is OPENED:
            self.img = GEAR_OPENED
        elif self.img is GEAR_OPENED and self.closes_with == "tap" and point == OpenChests.BLANK:
            self.img = load("bag_chests_empty")

    def press(self, key):
        self.pressed.append(key)
        if self.img is GEAR_OPENED and self.closes_with == "Escape":
            self.img = load("bag_chests_empty")

    def back_to(self, screen):
        return v.recognise(self.img) == screen


GEAR_OPENED = load("gear_chest_opened")


def test_closes_gear_chest_rewards_without_an_x():
    for way in ("Escape", "tap"):
        game = GearGame(way)
        game.img = BAG_ONE
        OpenChests().run(game)
        assert game.shots == [] and game.said == ["[open_chests] opened 1: GearChest"], way


def test_oracles_gift_opens_all_at_once():
    """The Oracle's gift window is taller: its buttons (x1, x3) are lower than a chest's."""
    buttons = v.find_green_buttons(load("oracle_gift_window"), OpenChests.OPEN_AREA)
    assert len(buttons) == 2 and max(buttons) == (727, 626)   # x3


NEW_ITEMS = load("gear_new_items")


class UpgradeGame(GearGame):
    """A gear chest with better gear: "New items" (no X, Escape does nothing) until Equip is pressed."""

    def __init__(self):
        super().__init__("Escape")

    def click(self, point, wait=None):
        FakeGame.click(self, point, wait)
        if self.img is OPENED:
            self.img = NEW_ITEMS
        elif self.img is NEW_ITEMS and point == (639, 592):        # Equip
            self.img = GEAR_OPENED

    def press(self, key):
        self.pressed.append(key)
        if self.img is GEAR_OPENED:
            self.img = load("bag_chests_empty")


def test_equips_better_gear_then_closes():
    game = UpgradeGame()
    game.img = BAG_ONE
    OpenChests().run(game)
    assert (639, 592) in game.clicks and game.shots == []
    assert game.said == ["[open_chests] opened 1: GearChest; equipped 1 better gear item(s)"]


def test_new_items_seen_with_and_without_a_tooltip():
    for name in ("gear_new_items", "gear_new_items_tooltip", "gear_new_items_hover"):
        img = load(name)
        assert v.match(img, "gear_new_items", OpenChests.NEW_ITEMS)[0] >= 0.85
        assert v.find_green_buttons(img, OpenChests.EQUIP_AREA) == [(639, 592)]
    for name in ("gear_chest_opened", "chest_opened", "chest_window", "bag_chests_one"):
        assert v.match(load(name), "gear_new_items", OpenChests.NEW_ITEMS)[0] < 0.85, name


class LateUpgradeGame(UpgradeGame):
    """2026-12-09: the gear rewards show first; "New items" comes only after them (here: after Escape)."""

    def click(self, point, wait=None):
        FakeGame.click(self, point, wait)
        if self.img is OPENED:
            self.img = GEAR_OPENED
        elif self.img is NEW_ITEMS and point == (639, 592):        # Equip
            self.img = load("bag_chests_empty")

    def press(self, key):
        self.pressed.append(key)
        if self.img is GEAR_OPENED:
            self.img = NEW_ITEMS


def test_equips_better_gear_that_shows_late():
    game = LateUpgradeGame()
    game.img = BAG_ONE
    OpenChests().run(game)
    assert (639, 592) in game.clicks and game.shots == []
    assert game.said == ["[open_chests] opened 1: GearChest; equipped 1 better gear item(s)"]
