"""What the bot knows about the game before reading it: data/game_knowledge.json (built from the community wiki by
tools/wiki_knowledge.py).

A beast or artifact the knowledge lists needs no reading in the game: its name and bonuses come from here, and each
bonus's value from the item's level and rarity (both in the game's own lists). Only content the knowledge doesn't
list yet (the game adds beasts and artifacts now and then) is read off the screen, as before.
"""

from __future__ import annotations

import json
from functools import lru_cache
from pathlib import Path

FILE = Path(__file__).resolve().parent / "data" / "game_knowledge.json"
KINDS = ("beasts", "artifacts")


@lru_cache(maxsize=1)
def load(path: Path = FILE) -> dict:
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {"beasts": [], "artifacts": [], "heroes": {}, "rules": {}}


def item(kind: str, code: int, data: dict | None = None) -> dict | None:
    """The beast or artifact a game code stands for, or None when the knowledge doesn't list it."""
    items = (data or load()).get(kind, [])
    return items[code] if 0 <= code < len(items) and items[code].get("code") == code else None


def hero(name: str, data: dict | None = None) -> dict | None:
    """{class, attack_style, specialization, resource, ...} of a hero by name, or None."""
    return (data or load()).get("heroes", {}).get(name)


def heroes_like(fields: dict, data: dict | None = None) -> list[str]:
    """Names of the heroes whose class, attack style, specialization and resource are these (lower case, as the
    hero window shows them). A resource left unread matches any."""
    keys = ("class", "attack_style", "specialization", "resource")
    return [n for n, h in (data or load()).get("heroes", {}).items()
            if all(not fields.get(k) or str(h.get(k, "")).lower() == str(fields[k]).lower() for k in keys)]


def rarity_name(kind: str, r: int, data: dict | None = None) -> str | None:
    rules = (data or load()).get("rules", {}).get(kind, {})
    names, first = rules.get("rarities", []), rules.get("first_rarity", 1)
    i = r - first
    return names[i] if 0 <= i < len(names) else None


def _number(text: str) -> float:
    return float(str(text).replace(",", "").rstrip("%"))


def _rule(table: dict, bonus_id: str):
    """A rule for a bonus: its own id, else a family its id belongs to ("regeneration", "war-machine"), else "*"."""
    if bonus_id in table:
        return table[bonus_id]
    for key, value in table.items():
        if key != "*" and key in bonus_id:
            return value
    return table.get("*")


def value(kind: str, bonus: dict, r: int, level: int, data: dict | None = None) -> float | None:
    """A bonus's value at this rarity (the game's number) and level: percent points ("2,022%" -> 2022.0), or the
    plain number for spirit. None when the rules don't cover it."""
    rules = (data or load()).get("rules", {}).get(kind)
    if not rules:
        return None
    steps = r - rules.get("first_rarity", 1)
    if steps < 0 or level < 1:
        return None
    bid = bonus["id"]
    if bid == "spirit":
        table = rules.get("spirit") or []
        return float(table[steps]) if steps < len(table) else None
    base = _number(bonus["base"])
    op, by = _rule(rules["rarity"], bid)
    grow = _rule(rules["level"], bid)
    if op == "+":                          # regenerations, alchemy...: a flat step per rarity, nothing per level
        return round(base + by * steps, 4)
    mult = (1 + base / 100) * (grow ** (level - 1) if grow else 1) * by ** steps
    return round((mult - 1) * 100, 2)


def shown(number: float | None, percent: bool) -> str | None:
    """A value written as the game writes it: "2,022%", "4.2%", "3,000", and from a million up "3.6e7%"."""
    if number is None:
        return None
    if abs(number) >= 1e6:                 # the game's short form: 35,719,611 -> "3.6e7"
        return f"{number:.1e}".replace("e+0", "e").replace("e+", "e") + ("%" if percent else "")
    if abs(number) >= 100 or float(number).is_integer():
        text = f"{round(number):,}"
    else:
        text = f"{number + 1e-9:,.1f}".rstrip("0").rstrip(".")      # one decimal, as the game: 4.15 -> "4.2"
    return text + ("%" if percent else "")


def bonuses(kind: str, code: int, r: int, level: int, data: dict | None = None) -> list[dict] | None:
    """[{id, title, group, value ("2,022%"), number}] of an owned beast or artifact; None when not known."""
    entry = item(kind, code, data)
    if entry is None:
        return None
    out = []
    for b in entry["bonuses"]:
        n = value(kind, b, r, level, data)
        out.append({"id": b["id"], "title": b["title"], "group": b.get("group"),
                    "value": shown(n, str(b["base"]).endswith("%")), "number": n})
    return out
