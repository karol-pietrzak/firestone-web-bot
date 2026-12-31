"""One item's next enchant, from the game's data: what the page's "Upgrade now" buttons ask for.

An order names the item and the level it had when it was asked: {"kind", "hero", "slot", "from"} (hero and slot as
the game numbers them). Its way: POST /api/upgrade -> Control.request_upgrade -> Scheduler -> the task whose
`upgrades` is that kind -> its `upgrade(game, order)`, which makes that one enchant and nothing else.
To add a kind (soulstones, gear): a line in KINDS here, and a task with `upgrades` and `upgrade`.
"""

from __future__ import annotations

from firebot_web.analytics import purse, squad, upgrades
from firebot_web.analytics.model import hero_name

# Kind of order -> (its entry in purse.STONES, the names of its slots).
KINDS = {"jewels": ("Jewel", upgrades.JEWEL_NAMES)}


def order(data) -> dict | None:
    """A checked order from what the page sent, or None."""
    try:
        out = {"kind": str(data["kind"]), **{k: int(data[k]) for k in ("hero", "slot", "from")}}
    except (KeyError, TypeError, ValueError):
        return None
    return out if out["kind"] in KINDS and out["slot"] in KINDS[out["kind"]][1] else None


def next_step(store, kind: str, hero: int, slot: int) -> dict | None:
    """The item's next enchant, shaped like a step of the plans in upgrades.py, with the dust there is ("have").
    None when the hero has no such item or it is at its rarity's highest level."""
    stone, names = KINDS[kind]
    key, made, dust, cost = purse.STONES[stone]
    item = purse._stone(store, key, hero, slot)
    rarity = int(item.get("r", 0))
    level = int(item.get("e", 0)) + (store.get(made) or []).count([hero, slot])
    if not rarity or level >= 2 * rarity:
        return None
    return {"hero": hero_name(hero, ""), "hero_code": hero, "slot_index": slot, "slot": names[slot],
            "from": level, "to": level + 1, "cost": cost(level, slot)[0], "have": squad.currency(store, dust)}
