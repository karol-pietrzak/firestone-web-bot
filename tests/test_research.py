"""FirestoneResearch tree switching with a fake library: which trees are searched, and in what order."""

from types import SimpleNamespace

import numpy as np

from firebot_web.tasks import more
from firebot_web.tasks.more import FirestoneResearch


class FakeLibrary:
    def __init__(self, trees, current, unlocked):
        self.trees, self.current, self.unlocked = trees, current, unlocked   # trees: talents free per tree
        self.popup = False
        self.searched = []

    def shot(self):
        return np.full((720, 1280, 3), self.current, np.uint8)

    def click(self, point, wait=None):
        if point == more.arrow_point(FirestoneResearch.ARROWS["left"]):
            self.current -= 1
        elif point == more.arrow_point(FirestoneResearch.ARROWS["right"]):
            if self.current + 1 >= self.unlocked:
                self.popup = True
            else:
                self.current += 1

    def back_to(self, screen):
        self.popup = False
        return True


def run(monkeypatch, trees, current, unlocked):
    lib = FakeLibrary(trees, current, unlocked)
    monkeypatch.setattr(more, "has_arrow", lambda img, rect: (
        int(img[0, 0, 0]) > 0 if rect == FirestoneResearch.ARROWS["left"] else int(img[0, 0, 0]) < len(trees) - 1))
    monkeypatch.setattr(more.v, "recognise", lambda img: None if lib.popup else "library")
    task = FirestoneResearch({})

    def start_in_tree(game):
        lib.searched.append(lib.current)
        if lib.trees[lib.current] > 0:
            lib.trees[lib.current] -= 1
            return True
        return False

    task._start_in_tree = start_in_tree
    return task._start_any(lib), lib


def test_current_tree_first(monkeypatch):
    ok, lib = run(monkeypatch, trees=[0, 3, 0], current=1, unlocked=2)
    assert ok and lib.searched == [1]


def test_other_trees_from_tree_one_until_a_locked_one(monkeypatch):
    ok, lib = run(monkeypatch, trees=[0, 0, 0], current=1, unlocked=2)
    assert not ok and lib.searched == [1, 0, 1] and not lib.popup   # Tree III's popup closed


def test_next_tree_once_unlocked(monkeypatch):
    ok, lib = run(monkeypatch, trees=[0, 0, 2], current=1, unlocked=3)
    assert ok and lib.searched == [1, 0, 1, 2]


CARDS = {(150, 200): "Guardianpower", (150, 400): "Firestoneeffect", (450, 150): "Rageheroes",
         (450, 300): "Manaherges", (450, 450): "Energyheroes"}


def pick(monkeypatch, priority, levels, tree=2, gains=None):
    """Which card the task researches in a one-screen Tree 3 showing CARDS, all available."""
    monkeypatch.setattr(more, "available_talents", lambda img, area: sorted(CARDS, key=lambda p: (p[0] // 150, p[1])))
    monkeypatch.setattr(more, "card_name", lambda img, node, white=True: CARDS[node] if white else "")
    monkeypatch.setattr(more, "same_view", lambda a, b, rect: True)
    timers = SimpleNamespace(research_tree=tree, research_levels=levels, research_gains=gains or {})
    game = SimpleNamespace(socket=SimpleNamespace(timers=timers), shot=lambda: np.zeros((720, 1280, 3), np.uint8),
                           drag=lambda *a, **k: None)
    task = FirestoneResearch({"priority": priority})
    clicked = []
    task._research = lambda g, node: clicked.append(CARDS[node]) or True
    assert task._start_in_tree(game)
    return clicked


def test_priority_card_is_taken_when_its_column_is_open(monkeypatch):
    assert pick(monkeypatch, ["ManaHeroes", "FirestoneEffect"], [7, 7] + [0] * 14) == ["Manaherges"]


def test_a_locked_priority_takes_what_unlocks_it(monkeypatch):
    # Mana Heroes needs 7 in both researches of column 1: Firestone Effect (3) is the one short of it.
    assert pick(monkeypatch, ["ManaHeroes"], [7, 3] + [0] * 14) == ["Firestoneeffect"]


def test_without_priorities_the_first_card_as_before(monkeypatch):
    assert pick(monkeypatch, [], [7, 7] + [0] * 14) == ["Guardianpower"]
    assert pick(monkeypatch, ["ManaHeroes"], None, tree=None) == ["Guardianpower"]


def test_levels_finished_since_the_list_count(monkeypatch):
    # The list said Firestone Effect 3 (Mana Heroes locked); 4 levels of it (game kind 24) finished since.
    assert pick(monkeypatch, ["ManaHeroes"], [7, 3] + [0] * 14, gains={24: 4}) == ["Manaherges"]


def test_current_levels_cap_and_unknown_kinds():
    from firebot_web.analytics import research
    t = research.tree(2)                    # Tree 3: Guardian Power (kind 4, max 60) in slot 0
    levels = [59, 25] + [0] * 14
    out = research.current_levels(t, levels, {4: 3, 24: 1, 999: 5})
    assert out[:2] == [60, 25] and out[2:] == [0] * 14 and levels[0] == 59


def test_unknown_kinds_are_learned_from_a_card_read_by_name(tmp_path, monkeypatch):
    from firebot_web.analytics import research
    monkeypatch.setattr(research, "LEARNED_FILE", tmp_path / "research_ids.json")
    t = research.tree(2)                                       # Tree 3: Tank Specialization is slot 8
    assert research.by_game_id(t, 27) is None
    assert research.learn(t, 8, 27)
    assert research.by_game_id(t, 27)["name"] == "Tank Specialization"
    assert not research.learn(t, 9, 27)                       # 27 is Tank's now: never a second kind
    assert not research.learn(t, 0, 99)                       # Guardian Power has its number already
    levels = [24, 25, 17, 16, 15, 9, 12, 7, 1, 1] + [0] * 6
    assert research.current_levels(t, levels, {27: 3})[8] == 4


def research_game(monkeypatch, reply):
    """A game whose research preview always shows a green Research button; starts are answered with `reply`."""
    monkeypatch.setattr(more.v, "is_green", lambda img, rect: True)
    monkeypatch.setattr(more.v, "has", lambda img, name, region=None: name == "research_select")
    monkeypatch.setattr(more, "click_green", lambda *a, **k: 0)
    monkeypatch.setattr(more, "available_talents", lambda img, area: sorted(CARDS))
    monkeypatch.setattr(more, "same_view", lambda a, b, rect: True)
    monkeypatch.setattr(FirestoneResearch, "_free_speedups", lambda self, game: None)
    game = SimpleNamespace(clicks=[], said=[], socket=None, go=lambda name: None, drag=lambda *a, **k: None,
                           shot=lambda: np.zeros((720, 1280, 3), np.uint8), back_to=lambda name: True,
                           save_shot=lambda label: label, wait_for_message=lambda *a, **k: reply)
    game.click = lambda point, wait=None: game.clicks.append(point)
    game.say = game.said.append
    return game


def test_a_start_without_an_answer_tries_no_other_card(monkeypatch):
    from datetime import datetime, timedelta
    game = research_game(monkeypatch, reply=None)
    due = FirestoneResearch({}).run(game)
    assert len(game.clicks) == 2                                    # one card, its Research button, nothing more
    assert timedelta(minutes=4) < due - datetime.now() <= timedelta(minutes=5)
    assert "didn't confirm" in game.said[0]


def test_an_answered_start_fills_the_slot(monkeypatch):
    game = research_game(monkeypatch, reply=SimpleNamespace(data=[0, 6, 1, 1]))
    FirestoneResearch({})._fill_slots(game)
    assert len(game.clicks) == 4 and not game.said                  # both slots: a card and its button each
