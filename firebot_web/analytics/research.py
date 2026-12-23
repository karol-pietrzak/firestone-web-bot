"""The Firestone research index (built from the wiki by tools/wiki_research.py).

`tree(game_index)` gives the wiki tree the game is on: the game counts trees from 0 (Data[2] of
LoadFirestoneResearchReply); trees 1-21 are fixed, then A, B, C repeat. `researches(...)` lists that
tree's researches in the game's `firestoneResearches` order. `column_open(...)` tells whether a
column can be researched given those levels: True, False, or None when the wiki's rule leaves it open
(one number for several previous researches, met by some of them only).
"""
from __future__ import annotations

import json
from functools import lru_cache
from pathlib import Path

INDEX_FILE = Path(__file__).resolve().parent.parent / "data" / "firestone_research.json"
FIXED = 21
CYCLE = ("A", "B", "C")


@lru_cache(maxsize=1)
def load(path: Path = INDEX_FILE) -> dict:
    return json.loads(path.read_text(encoding="utf-8"))


def tree(game_index: int, data: dict | None = None) -> dict:
    data = data or load()
    name = str(game_index + 1) if game_index < FIXED else CYCLE[(game_index - FIXED) % len(CYCLE)]
    return next(t for t in data["trees"] if t["tree"] == name)


def researches(t: dict) -> list[dict]:
    """The tree's researches in slot order, each with its 1-based column."""
    return [{**r, "column": c["column"]} for c in t["columns"] for r in c["research"]]


def by_game_id(t: dict, game_id: int) -> dict | None:
    return next((r for r in researches(t) if r["game_id"] == game_id), None)


def column_open(t: dict, column: int, levels: list[int]) -> bool | None:
    """Can `column` (1-based) be researched with these levels (the game's list, slot order)?"""
    if column == 1:
        return True
    prev = t["columns"][column - 2]
    have = [levels[r["slot"]] if r["slot"] < len(levels) else 0 for r in prev["research"]]
    needs = t["columns"][column - 1]["needs"]
    if not needs:
        return None
    if len(needs) == len(have):
        return all(h >= n for h, n in zip(have, needs))
    met = [h >= needs[0] for h in have]
    return True if all(met) else False if not any(met) else None
