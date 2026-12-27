"""The Firestone research index (built from the wiki by tools/wiki_research.py).

`tree(game_index)` gives the wiki tree the game is on: the game counts trees from 0 (Data[2] of
LoadFirestoneResearchReply); trees 1-21 are fixed, then A, B, C repeat. `researches(...)` lists that
tree's researches in the game's `firestoneResearches` order. `column_open(...)` tells whether a
column can be researched given those levels: every research of the column before must have the level
the wiki names (one number for several researches applies to each of them, as the game shows).

`rank(...)` orders a tree's researches by the player's priorities: a priority whose column is still
locked gives way to the researches that unlock it. `match(...)` finds the research a card's name
(read off the screen, spaces often lost) stands for.
"""
from __future__ import annotations

import json
import re
from collections import Counter
from difflib import SequenceMatcher
from functools import lru_cache
from pathlib import Path

INDEX_FILE = Path(__file__).resolve().parent.parent / "data" / "firestone_research.json"
LEARNED_FILE = None          # data/research_ids.json under the bot's data folder (set on first use)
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
    """The tree's researches in slot order, each with its 1-based column. A game_id the index lacks comes from
    what the bot learned (see learn)."""
    ids = learned()
    return [{**r, "column": c["column"], "game_id": r["game_id"] if r["game_id"] is not None else ids.get(kind(r))}
            for c in t["columns"] for r in c["research"]]


def _learned_path() -> Path:
    if LEARNED_FILE is not None:
        return Path(LEARNED_FILE)
    from firebot_web.config import ROOT
    return ROOT / "data" / "research_ids.json"


def learned() -> dict[str, int]:
    """{research kind: game kind} learned in the game: kinds the wiki index doesn't number yet."""
    try:
        data = json.loads(_learned_path().read_text(encoding="utf-8"))
        return {str(k): int(v) for k, v in data.items()}
    except (OSError, ValueError, TypeError, AttributeError):
        return {}


def learn(t: dict, slot: int, game_kind: int) -> bool:
    """The bot started the research in `slot` (its card read by name) and the game answered with `game_kind`: keep
    it, so the levels the game finishes for that kind count (2026-12-27: Tank and Healer Specialization, 27 and
    29, weren't numbered yet). Only a kind without a number, and a number no other kind has. True when kept."""
    r = next((x for x in researches(t) if x["slot"] == slot), None)
    if r is None or r["game_id"] is not None:
        return False
    taken = {x["game_id"] for tree in load()["trees"] for x in researches(tree)}
    if game_kind in taken:
        return False
    ids = learned() | {kind(r): game_kind}
    path = _learned_path()
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(ids, indent=1, sort_keys=True) + "\n", encoding="utf-8")
    except OSError:
        return False
    return True


def by_game_id(t: dict, game_id: int) -> dict | None:
    return next((r for r in researches(t) if r["game_id"] == game_id), None)


def current_levels(t: dict, levels: list[int], gains: dict[int, int] | None) -> list[int]:
    """The list's levels plus the researches finished since it came ({game kind: levels}), each capped at its
    maximum. A kind the index has no game_id for can't be placed: its level stays as the list gave it."""
    out = list(levels)
    for kind_id, n in (gains or {}).items():
        r = by_game_id(t, kind_id)
        if r is None or r["slot"] >= len(out):
            continue
        out[r["slot"]] = min(out[r["slot"]] + n, r["max_level"])
    return out


def column_open(t: dict, column: int, levels: list[int]) -> bool | None:
    """Can `column` (1-based) be researched with these levels (the game's list, slot order)?"""
    if column == 1:
        return True
    prev = t["columns"][column - 2]
    have = [levels[r["slot"]] if r["slot"] < len(levels) else 0 for r in prev["research"]]
    needs = t["columns"][column - 1]["needs"]
    if not needs:
        return None
    if len(needs) != len(have):
        needs = [needs[0]] * len(have)
    return all(h >= n for h, n in zip(have, needs))


def kind(research: dict) -> str:
    """A research's kind, the same in every tree (its icon's name: "FirestoneEffect")."""
    return (research.get("icon") or research["name"]).rsplit(".", 1)[0]


def kinds(data: dict | None = None) -> list[tuple[str, str]]:
    """Every kind with a label: its most common name, then any other name it goes by."""
    names: dict[str, Counter] = {}
    for t in (data or load())["trees"]:
        for r in researches(t):
            names.setdefault(kind(r), Counter())[r["name"]] += 1
    out = []
    for k, c in names.items():
        ordered = [n for n, _ in c.most_common()]
        out.append((k, " / ".join(ordered)))
    return sorted(out, key=lambda kv: kv[1].lower())


def _blockers(t: dict, column: int, levels: list[int]) -> list[dict]:
    """The researches to raise before `column` opens: those under the level they need in the first locked
    column's previous column. Empty when the column is open."""
    for c in range(2, column + 1):
        if column_open(t, c, levels) is False:
            prev = t["columns"][c - 2]["research"]
            needs = t["columns"][c - 1]["needs"] or [0]
            if len(needs) != len(prev):
                needs = [needs[0]] * len(prev)
            return [r for r, n in zip(prev, needs) if _level(levels, r) < n]
    return []


def _level(levels: list[int], r: dict) -> int:
    return levels[r["slot"]] if r["slot"] < len(levels) else 0


def rank(t: dict, levels: list[int] | None, priority: list[str]) -> list[int]:
    """Slots to research, best first. Each priority kind in turn: its research when its column is open, else
    what unlocks it. Without levels (not sent yet) only the priorities' order is known."""
    rows = researches(t)
    if levels is None:
        return [r["slot"] for k in priority for r in rows if kind(r) == k]
    out: list[int] = []
    for k in priority:
        for r in rows:
            if kind(r) != k or _level(levels, r) >= r["max_level"]:
                continue
            block = _blockers(t, r["column"], levels)
            for x in block or [r]:
                if x["slot"] not in out and _level(levels, x) < x["max_level"]:
                    out.append(x["slot"])
    return out


def _plain(text: str) -> str:
    return re.sub(r"[^a-z]", "", text.lower())


def match(t: dict, text: str, cutoff: float = 0.75) -> dict | None:
    """The tree's research a card's name stands for, or None when nothing is close enough."""
    got = _plain(text)
    if len(got) < 4:
        return None
    best, score = None, cutoff
    for r in researches(t):
        s = SequenceMatcher(None, got, _plain(r["name"])).ratio()
        if s > score:
            best, score = r, s
    return best
