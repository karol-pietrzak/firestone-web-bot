"""War machine crew advice: Thunderclap gets the most damage, Goliath the most toughness, side machines are left
alone unless a seat empties."""

import json

from firebot_web.analytics import crews
from firebot_web.analytics.snapshot import SnapshotStore
from firebot_web.net.protocol import Message

# Hero codes and roles (model.HERO_INFO): 3 Burt, 2 Talia, 6 Blaze, 1 Solaine, 5 Muriel damage; 0 Boris,
# 21 Leo, 8 Valerius tank; 4 Benedictus, 7 Luana healer.


def hero(code, damage=0, health=0, armour=0):
    """A hero whose jewels give these values (common jewels: level 0 = 2, level 1 = 3.5, level 2 = 4)."""
    level = {0: None, 2: 0, 3.5: 1, 4: 2}
    jewels = []
    for slot, value in ((0, damage), (1, health), (2, armour)):
        if level[value] is not None:
            jewels.append({"s": slot, "r": 1, "e": level[value]})
    return {"code": code, "jewelsRaw": jewels}


HEROES = [hero(3, damage=4), hero(2, damage=4), hero(6, damage=4), hero(1, damage=4, health=4),
          hero(5, damage=3.5), hero(0, health=2, armour=4), hero(21, health=2, armour=4),
          hero(4, health=4), hero(7, health=4), hero(8, damage=2), hero(24, damage=2), hero(10, damage=2)]


def test_jewel_values_from_the_sheet():
    assert crews.jewel_value(1, 0) == 2 and crews.jewel_value(3, 5) == 14 and crews.jewel_value(4, 6) == 24
    assert crews.jewel_value(1, 9) == 0            # past the level cap


def test_role_bonus():
    bonus = crews.hero_bonuses([hero(3, damage=4), hero(0, armour=4), hero(4, health=4)])
    assert bonus[3][crews.DAMAGE] == 4 * 1.4       # damage hero, damage slot
    assert bonus[0][crews.ARMOUR] == 4 * 1.4       # tank, armour
    assert bonus[4][crews.HEALTH] == 4 * 1.4       # healer, health


def test_moves_the_best_damage_hero_to_thunderclap_and_fills_the_empty_seat():
    formation = {2: [3, 2, 6, 5], 0: [1, 0, 4, 7], 4: [21, 8, 24, 10]}
    r = crews.recommend(HEROES, formation)
    best = {m["code"]: m for m in r["machines"]}
    assert r["changes"]
    assert best[2]["add"] == ["Solaine"] and best[2]["remove"] == ["Muriel"] and best[2]["damage"] > 1
    assert "Leo" in best[0]["add"] and best[0]["toughness"] > 0.9
    assert best[4]["add"] == ["Muriel"]            # the seat Leo left
    assert "Solaine" in crews.summary(r)


def test_keeps_crews_that_are_already_best():
    formation = {2: [3, 2, 6, 1], 0: [21, 0, 4, 7], 4: [5, 8, 24, 10]}
    r = crews.recommend(HEROES, formation)
    assert not r["changes"] and crews.summary(r) is None


def test_armour_from_a_battle():
    battle = [{"warMachineList": [{"code": 0, "slot": 0}, {"code": 11, "slot": 2}]}, {},
              {"battleLogEntries": [{"A": 0, "SA": 0, "ST": 0, "D": "24e+6"}, {"A": 0, "SA": 1, "ST": 2, "D": "31e+6"},
                                    {"A": 0, "SA": 2, "ST": 0, "D": "0e+0"}, {"A": 1, "SA": 0, "ST": 0, "D": "9e+9"},
                                    {"A": 0, "Type": "SP", "SA": 3, "ST": 0, "D": "99e+6"}]}]
    assert crews.armour_in_battle(battle) == (31e6, 7e6)
    assert crews.armour_in_battle([{}]) is None


def test_snapshot_follows_saved_crews_and_enchanted_jewels(tmp_path):
    store = SnapshotStore(tmp_path / "snap.json")
    store.on_message(Message(1, True, "SetHeroesReply", "HeroesReplies", [{"list": HEROES}]))
    front = {"formationList": [{"code": 2, "warMachineHeroCodes": [3, 2, 6, 5]},
                               {"code": 0, "warMachineHeroCodes": [1, 0, 4, 7]},
                               {"code": 4, "warMachineHeroCodes": [21, 8, 24, 10]}]}
    store.on_message(Message(2, True, "LoadWarfrontReply", "WarfrontReplies", [front]))
    assert crews.from_store(store)["changes"]
    saved = {"list": [{"code": 2, "warMachineHeroCodes": [3, 2, 6, 1]}, {"code": 0, "warMachineHeroCodes": [21, 0, 4, 7]},
                      {"code": 4, "warMachineHeroCodes": [5, 8, 24, 10]}]}
    store.on_message(Message(3, False, "ChangeWarMachinesFormation", args=[json.dumps(saved)]))
    assert not crews.from_store(store)["changes"]
    for _ in range(2):                             # Muriel's damage jewel enchanted twice
        store.on_message(Message(4, True, "EnchantJewelReply", "HeroesReplies", ["5", "0"]))
    assert store.get("JewelEnchants") == [[5, 0], [5, 0]]
    store.on_message(Message(5, True, "SetHeroesReply", "HeroesReplies", [{"list": HEROES}]))
    assert store.get("JewelEnchants") is None      # a fresh snapshot already has them
