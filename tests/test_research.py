"""FirestoneResearch tree switching with a fake library: which trees are searched, and in what order."""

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
