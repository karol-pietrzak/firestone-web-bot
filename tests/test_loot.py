"""Chest contents from the server's answers, as seen 2026-12-04..09."""

import json
from collections import Counter

from firebot_web.analytics import loot

GEAR = ['{"gearsRaw":[{"h":1,"s":4,"r":4,"q":1},{"h":7,"s":4,"r":3,"q":2}],"inventoryItemsRaw":[{"w":6,"q":1},'
        '{"w":2,"q":2}]}', '9', '0']
CELESTIAL = [{"soulstonesRaw": [{"h": 28, "s": 1, "r": 1, "q": 1}],
              "winningGlyphsRaw": [{"itemType": "CUR040", "quantity": 105}, {"itemType": "CUR039", "quantity": 69}]}]
JEWEL = [json.dumps({"jewelsRaw": [{"h": 9, "s": 5, "r": 2, "q": 2}], "componentsRaw": [{"w": 0, "c": 1, "a": 9}],
                     "conduits": {"e": 1, "c": 0, "m": 3}}), "8", "1"]
BOX = ['{"mysteryBoxRewardsRaw":[{"SKU":"CUR006","q":100},{"SKU":"CB003","q":2},{"SKU":"CUR006","q":5}]}', 2]


def test_contents_of_every_kind():
    assert loot.contents(GEAR) == Counter({"epic gear": 1, "rare gear": 2, "consumables": 3})
    assert loot.contents(CELESTIAL) == Counter({"common soulstone": 1, "glyphs": 174})
    assert loot.contents(JEWEL) == Counter({"uncommon jewel": 2, "jewel components": 9, "conduits": 4})
    assert loot.contents(BOX) == Counter({"CUR006": 105, "CB003": 2})
    assert loot.contents(['{"vaultRaw":[{"x":1,"q":3}]}']) == Counter({"vault": 3})
    assert loot.contents(None) == Counter() and loot.contents(["not json"]) == Counter()


def test_described_best_first_codes_last():
    found = loot.contents(GEAR) + loot.contents(BOX) + loot.contents(CELESTIAL)
    assert loot.describe(found) == ("1 epic gear, 2 rare gear, 1 common soulstone, 3 consumables, 174 glyphs, "
                                    "CB003 ×2, CUR006 ×105")
