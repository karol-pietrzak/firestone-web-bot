"""What an opened chest held, from the server's answer to the opening (PlayerInventoryReplies Open...Reply).

Seen 2026-12-04..09, Data[0] is JSON with lists by kind:
  gear chest       gearsRaw [{h hero, s slot, r rarity, q}], inventoryItemsRaw [{w kind, q}]
  jewel chest      jewelsRaw [{h, s, r, q}], componentsRaw [{w, c, a amount}], conduits {e, c, m}
  celestial chest  soulstonesRaw [{h, s, r, q}], winningGlyphsRaw [{itemType, quantity}]
  mystery box, Oracle's gift   mysteryBoxRewardsRaw [{SKU, q}]
The server names other rewards only by their code (CUR006, CB003...); the game shows them as icons, so a code
without a name here is shown as it is.
"""

from __future__ import annotations

import json
from collections import Counter

RARITY = {1: "common", 2: "uncommon", 3: "rare", 4: "epic", 5: "legendary", 6: "mythic", 7: "titan"}
NAMES: dict[str, str] = {}      # reward codes whose names are known


def _rarity(r) -> str:
    try:
        return RARITY.get(int(r), f"rarity {r}")
    except (TypeError, ValueError):
        return "?"


def contents(data) -> Counter:
    """{what: how many} from a reply's Data (the list, or its first element as a dict or JSON text)."""
    first = data[0] if isinstance(data, list) and data else data
    if isinstance(first, str):
        try:
            first = json.loads(first)
        except ValueError:
            return Counter()
    if not isinstance(first, dict):
        return Counter()
    out: Counter = Counter()

    def items(key):
        value = first.get(key)
        return [x for x in value if isinstance(x, dict)] if isinstance(value, list) else []

    for key, word in (("gearsRaw", "gear"), ("jewelsRaw", "jewel"), ("soulstonesRaw", "soulstone")):
        for x in items(key):
            out[f"{_rarity(x.get('r'))} {word}"] += int(x.get("q", 1) or 1)
    for x in items("componentsRaw"):
        out["jewel components"] += int(x.get("a", 0) or 0)
    if isinstance(first.get("conduits"), dict):
        n = sum(int(v or 0) for v in first["conduits"].values() if isinstance(v, (int, float)))
        if n:
            out["conduits"] += n
    for x in items("winningGlyphsRaw"):
        out["glyphs"] += int(x.get("quantity", 0) or 0)
    for x in items("inventoryItemsRaw"):
        out["consumables"] += int(x.get("q", 1) or 1)
    for x in items("mysteryBoxRewardsRaw"):
        sku = str(x.get("SKU", "?"))
        out[NAMES.get(sku, sku)] += int(x.get("q", 1) or 1)
    known = {"gearsRaw", "jewelsRaw", "soulstonesRaw", "componentsRaw", "conduits", "winningGlyphsRaw",
             "inventoryItemsRaw", "mysteryBoxRewardsRaw"}
    for key in set(first) - known:          # a kind not seen yet (Pharaoh's vault): count it by its key
        for x in items(key):
            out[key.removesuffix("Raw")] += int(x.get("q", x.get("quantity", 1)) or 1)
    return +out


_ORDER = ["mythic", "legendary", "epic", "rare", "uncommon", "common"]


def _rank(label: str) -> tuple:
    word = label.split(" ", 1)
    kind = {"gear": 0, "jewel": 1, "soulstone": 2}.get(word[-1], 4 if label[:2].isupper() else 3)
    rarity = _ORDER.index(word[0]) if word[0] in _ORDER else len(_ORDER)
    return kind, rarity, label


def describe(found: Counter) -> str:
    """'2 epic gear, 5 rare gear, 300 glyphs, CUR006 ×100': gear, jewels, soulstones (best first), then the rest."""
    parts = []
    for label in sorted(found, key=_rank):
        n = found[label]
        parts.append(f"{label} ×{n}" if label[:2].isupper() else f"{n} {label}")
    return ", ".join(parts)
