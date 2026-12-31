"""Jewel enchanting: Hall of heroes > Enchanting > Jewels as the game showed it (Muriel on 2026-12-13, its list
scrolled down; Talia with too little dust on 2026-12-01)."""

from pathlib import Path
from types import SimpleNamespace

import cv2

from firebot_web.analytics import scanner
from firebot_web.analytics.upgrades import JEWEL_NAMES
from firebot_web.tasks import jewels as j
from firebot_web.vision import vision as v

FIX = Path(__file__).parent / "fixtures"
load = lambda name: cv2.imread(str(FIX / f"{name}.png"))   # noqa: E731


def test_the_hall_its_enchanting_tab_and_each_jewel_row_are_read():
    muriel, scrolled, talia = load("hall_jewels_muriel"), load("hall_jewels_muriel_scrolled"), load("hall_jewels_talia")
    assert v.recognise(muriel) == v.recognise(load("hall_of_heroes")) == "hall_of_heroes"
    # The wand tab moves with the hero's number of tabs (6 for Muriel, 5 for Talia), selected or not.
    assert v.match(muriel, "hall_enchant_tab", j.TAB_ROW)[0] >= j.TAB_MATCH
    assert v.match(load("hall_of_heroes"), "hall_enchant_tab", j.TAB_ROW)[1][0] == 865
    rows = [(j.row_slot(r), r.cost, r.can_enchant) for r in scanner.read_rows(muriel, "jewels")]
    assert rows == [(0, 1920, True), (1, 480, True), (2, 240, True)]
    rows = [(j.row_slot(r), r.cost, r.can_enchant) for r in scanner.read_rows(scrolled, "jewels")]
    assert rows == [(3, 1920, True), (4, 960, False), (5, 960, False)]       # 4 and 5 need a higher rarity
    assert [r.can_enchant for r in scanner.read_rows(talia, "jewels")] == [False] * 3   # grey: too little dust
    assert not any(j.row_slot(r) is not None for r in scanner.read_rows(load("hall_of_heroes_gear"), "gear"))


class FakeGame:
    """Talia, then Muriel; the arrows go along that list (round it when `wraps`); dragging the list shows its
    lower rows."""

    def __init__(self, replies, start=0, wraps=True):
        self.heroes, self.at, self.wraps = ["talia", "muriel"], start, wraps
        self.scrolled, self.clicks, self.lines, self.replies = False, [], [], list(replies)

    def go(self, target): assert target == "hall_of_heroes"
    def screen(self): return "hall_of_heroes"
    def home(self): pass
    def sleep(self, seconds): pass
    def save_shot(self, label, img=None): return "shot.png"
    def say(self, line): self.lines.append(line)

    def shot(self):
        if self.heroes[self.at] == "talia":
            return load("hall_jewels_talia")
        return load("hall_jewels_muriel_scrolled" if self.scrolled else "hall_jewels_muriel")

    def click(self, point, wait=None):
        self.clicks.append(point)
        step = {j.NEXT_HERO: 1, j.PREV_HERO: -1}.get(point)
        if step:
            to = self.at + step
            self.at = to % len(self.heroes) if self.wraps else min(max(to, 0), len(self.heroes) - 1)

    def drag(self, start, end, wait=0.8):
        self.scrolled = (start, end) == j.SCROLL

    def wait_for_message(self, name, since, timeout=4.0):
        assert name == "EnchantJewelReply"
        return SimpleNamespace(data=self.replies.pop(0)) if self.replies else None


def step(slot, level, cost, hero="Muriel", code=5):
    return {"hero": hero, "hero_code": code, "slot_index": slot, "slot": JEWEL_NAMES[slot],
            "from": level, "to": level + 1, "cost": cost}


def run(plans, replies, **game_args):
    task, game = j.EnchantJewels({"enabled": True}), FakeGame(replies, **game_args)
    plans = iter(plans)
    task.plan = lambda game: next(plans)
    task.run(game)
    return game


def test_the_planned_jewels_are_enchanted_until_the_dust_runs_out():
    game = run([[step(0, 6, 1920)], [step(3, 5, 1920)], [step(0, 5, 960, hero="Talia", code=2)]], [[5, 0, 7], [5, 3, 6]])
    enchants = [c for c in game.clicks if c[0] == 1177]
    assert enchants == [(1177, 219), (1177, 245)]            # the damage jewel, then (scrolled) damage + health
    assert game.clicks.count(j.NEXT_HERO) == 2                # Talia -> Muriel, then on to Talia
    assert any("not enough dust yet" in line for line in game.lines), game.lines
    assert any("enchanted 2:" in line for line in game.lines)


def test_nothing_is_clicked_when_the_screen_disagrees_with_the_plan():
    game = run([[step(0, 6, 960)]], [])                       # the plan's price is not the one on screen
    assert not [c for c in game.clicks if c[0] == 1177]
    assert any("stopped" in line and "costs 1920 on screen" in line for line in game.lines)


def test_a_jewel_that_needs_a_higher_rarity_is_never_clicked():
    game = run([[step(4, 4, 960)]], [])
    assert not [c for c in game.clicks if c[0] == 1177]
    assert any("needs a higher rarity" in line for line in game.lines)


def test_an_enchant_the_server_does_not_confirm_stops_the_run():
    game = run([[step(0, 6, 1920)], [step(3, 5, 1920)]], [[5, 1, 7]])   # the game says it enchanted another jewel
    assert [c for c in game.clicks if c[0] == 1177] == [(1177, 219)]
    assert any("stopped" in line for line in game.lines)


def test_a_list_that_does_not_wrap_is_walked_back_from_its_end():
    game = run([[step(0, 5, 960, hero="Talia", code=2)]], [], start=1, wraps=False)   # Muriel, the last hero
    assert j.PREV_HERO in game.clicks
    assert any("not enough dust yet" in line and "Talia" in line for line in game.lines), game.lines


def test_a_hero_not_in_the_hall_stops_the_run():
    game = run([[step(0, 6, 1920, hero="Nobody", code=99)]], [])
    assert not [c for c in game.clicks if c[0] == 1177]
    assert any("Nobody not found" in line for line in game.lines)


def store(level=6, rarity=4, made=0):
    data = {"SetHeroesReply": [{"list": [{"code": 5, "jewelsRaw": [{"s": 0, "r": rarity, "e": level}]}]}],
            "JewelEnchants": [[5, 0]] * made,
            "CurrenciesLoadReply": [{"curs": [{"c": "19", "t": "Currency", "q": 2000}]}]}
    return SimpleNamespace(get=data.get)


def upgrade(snapshot, replies, level=6):
    task, game = j.EnchantJewels({"enabled": False}), FakeGame(replies)
    game.snapshot = snapshot
    task.plan = lambda game: 1 / 0                            # the plan has no say in an upgrade asked for
    return task.upgrade(game, {"kind": "jewels", "hero": 5, "slot": 0, "from": level}), game


def test_the_next_step_of_one_jewel():
    from firebot_web.analytics import enchants
    step = enchants.next_step(store(level=5, made=1), "jewels", 5, 0)      # one enchant since the heroes loaded
    assert (step["hero"], step["from"], step["cost"], step["have"]) == ("Muriel", 6, 1920, 2000)
    assert enchants.next_step(store(level=8), "jewels", 5, 0) is None      # its rarity's highest level
    assert enchants.next_step(store(), "jewels", 5, 3) is None             # no such jewel


def test_upgrade_now_makes_that_one_enchant_only():
    done, game = upgrade(store(), [[5, 0, 7], [5, 0, 8]])
    assert done and [c for c in game.clicks if c[0] == 1177] == [(1177, 219)]
    assert any("enchanted as asked" in line for line in game.lines)


def test_upgrade_now_does_nothing_when_the_level_has_changed():
    done, game = upgrade(store(level=6), [[5, 0, 7]], level=5)
    assert not done and game.clicks == []
