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


# --- machines ranked by the damage measured in campaign battles (2026-12-16) ---------------------------------

def battle(hits: dict, enemy_hp="156e+1", slots=(0, 2, 4)):
    """A StartCampaignBattleReply: our machines on `slots`, each hitting once for hits[code]."""
    ours = [{"code": c, "slot": i} for i, c in enumerate(slots)]
    log = [{"A": 1, "SA": i, "ST": 0, "D": str(hits[c])} for i, c in enumerate(slots) if c in hits]
    log.append({"A": 1, "Type": "SP", "SA": 0, "ST": 0, "D": "9e+12"})        # a special: not a normal hit
    log.append({"A": 0, "SA": 0, "ST": 0, "D": "5e+6"})                        # an enemy hit on us
    return [{"warMachineList": ours}, {"warMachineList": [{"code": "PC", "HT": enemy_hp, "slot": 0}]},
            {"battleLogEntries": log}]


def test_a_battle_gives_each_machine_its_hit_and_base():
    hits, hp = crews.attacks_in_battle(battle({0: 30, 2: 120, 4: 90}))
    assert hits == {0: 30, 2: 120, 4: 90} and hp == 1560
    formation = {2: [3, 2, 6, 5], 0: [1, 0, 4, 7], 4: [21, 8, 24, 10]}
    bonus = crews.hero_bonuses(HEROES)
    got = crews.measure_bases(HEROES, formation, battle({0: 30, 2: 120, 4: 90}))
    assert got["bases"]["2"] == 120 / crews._crew_sum(bonus, formation[2], crews.DAMAGE)


def test_only_battles_against_weak_enemies_count_and_missing_machines_keep_their_base():
    old = {"bases": {"0": 1.0, "2": 5.0, "4": 3.0}, "enemy_hp": 1560}
    strong = {"bases": {"0": 0.1, "2": 4.0, "4": 0.3}, "enemy_hp": 3.4e9}      # armour ate most of the hits
    assert crews.merge_bases(old, strong) == old
    weak = {"bases": {"2": 6.0}, "enemy_hp": 3900}                              # the others' targets fell first
    assert crews.merge_bases(old, weak)["bases"] == {"0": 1.0, "2": 6.0, "4": 3.0}
    assert crews.merge_bases(None, strong) is None


def test_the_strongest_damage_heroes_go_on_the_strongest_machine():
    formation = {2: [8, 24, 10, 5], 0: [21, 0, 4, 7], 4: [3, 2, 6, 1]}
    # Machine 4 multiplies a crew point by more than Thunderclap: it keeps the best damage heroes.
    r = crews.recommend(HEROES, formation, bases={0: 1.0, 2: 2.0, 4: 3.0})
    assert r["ranked_by"] == "measured" and not r["changes"]
    best = {m["code"]: m for m in r["machines"]}
    assert best[4]["base_pct"] == 100 and best[2]["base_pct"] == 67
    # The other way round the heroes swap.
    r = crews.recommend(HEROES, formation, bases={0: 1.0, 2: 3.0, 4: 2.0})
    best = {m["code"]: m for m in r["machines"]}
    assert r["changes"] and sorted(best[2]["codes_best"]) == [1, 2, 3, 6]


def test_the_players_order_wins_over_the_measurements():
    formation = {2: [3, 2, 6, 1], 0: [21, 0, 4, 7], 4: [5, 8, 24, 10]}
    r = crews.recommend(HEROES, formation, bases={0: 1.0, 2: 3.0, 4: 2.0}, order=[4])
    best = {m["code"]: m for m in r["machines"]}
    assert r["ranked_by"] == "order" and sorted(best[4]["codes_best"]) == [1, 2, 3, 6]
    # Without measurements the order alone is enough; without either the old rule applies.
    assert crews.recommend(HEROES, formation, order=[4])["ranked_by"] == "order"
    assert crews.recommend(HEROES, formation)["ranked_by"] == "classic"


def test_machine_priority_setting():
    assert crews.parse_order("Golden horned, thunderclap; 11:sustain, Machine 3, nonsense, 2, 0") == \
        [(4, "damage"), (2, "damage"), (11, "toughness"), (3, "damage"), (0, "toughness")]
    assert crews.parse_order("0:damage, 4:tank") == [(0, "damage"), (4, "toughness")]
    assert crews.parse_order("") == [] and crews.parse_order(None) == []
    assert crews.format_order([(4, "damage"), (0, "toughness")]) == "4:damage, 0:sustain"
    assert crews.parse_order(crews.format_order([(4, "damage"), (0, "toughness")])) == [(4, "damage"), (0, "toughness")]


def test_priority_and_jobs_decide_who_picks_first():
    formation = {2: [3, 2, 6, 1], 0: [21, 0, 4, 7], 4: [5, 8, 24, 10]}
    # Machine 4 first, to last: it takes the toughest crew, before Goliath.
    r = crews.recommend(HEROES, formation, order=[(4, "toughness"), (2, "damage"), (0, "toughness")])
    best = {m["code"]: m for m in r["machines"]}
    assert [m["code"] for m in r["machines"]] == [4, 2, 0]
    assert best[4]["job"] == "toughness" and best[4]["toughness"] > 1
    assert {0, 4, 7} <= set(best[4]["codes_best"])          # the health and armour heroes go there now
    assert r["priority"] == "4:sustain, 2:damage, 0:sustain"
    # Goliath for damage, listed first: it takes the strongest damage heroes.
    r = crews.recommend(HEROES, formation, order=[(0, "damage")])
    best = {m["code"]: m for m in r["machines"]}
    assert sorted(best[0]["codes_best"]) == [1, 2, 3, 6] and best[0]["job"] == "damage"


def test_equal_heroes_dont_swap_between_machines():
    formation = {2: [3, 2, 6, 1], 0: [21, 0, 4, 7], 4: [5, 8, 24, 10]}
    r = crews.recommend(HEROES, formation, order=[(2, "damage"), (0, "toughness"), (4, "damage")])
    assert not r["changes"]


def test_the_jewel_advice_follows_the_chosen_jobs():
    from firebot_web.analytics import upgrades
    formation = {2: [3, 2, 6, 1], 0: [21, 0, 4, 7], 4: [5, 8, 24, 10]}
    heroes = [dict(h, jewelsRaw=[dict(j, r=2) for j in h["jewelsRaw"]]) for h in HEROES]
    usual = {m["code"]: m["job"] for m in upgrades.jewel_plan(heroes, formation, 10**6)["machines"]}
    assert usual == {2: "damage", 0: "toughness", 4: "damage"}
    chosen = upgrades.jewel_plan(heroes, formation, 10**6, jobs={4: "toughness", 0: "damage"})
    assert {m["code"]: m["job"] for m in chosen["machines"]} == {2: "damage", 0: "damage", 4: "toughness"}
    assert all(s["fits"] or s["slot"] for s in chosen["steps"])


def test_the_snapshot_measures_the_machines_after_a_battle(tmp_path):
    store = SnapshotStore(tmp_path / "snap.json")
    store.on_message(Message(1, True, "SetHeroesReply", "HeroesReplies", [{"list": HEROES}]))
    front = {"formationList": [{"code": 2, "warMachineHeroCodes": [3, 2, 6, 1]},
                               {"code": 0, "warMachineHeroCodes": [21, 0, 4, 7]},
                               {"code": 4, "warMachineHeroCodes": [5, 8, 24, 10]}]}
    store.on_message(Message(2, True, "LoadWarfrontReply", "WarfrontReplies", [front]))
    assert crews.from_store(store)["ranked_by"] == "classic"
    store.on_message(Message(3, True, "StartCampaignBattleReply", "WarfrontReplies",
                             [json.dumps(x) for x in battle({0: 30, 2: 120, 4: 900})]))
    assert set(store.get("MachineBases")["bases"]) == {"0", "2", "4"}
    r = crews.from_store(store)
    assert r["ranked_by"] == "measured" and r["changes"]          # machine 4 is far stronger: it gets the best
    assert crews.from_store(store, "Thunderclap")["ranked_by"] == "order"


# --- seats by engineer level (wiki "Engineer": 4, 5 from level 30, 6 from level 60; 2026-12-25) ---------------

def test_engineer_level_and_seats():
    assert crews.machine_level(0) == 1 and crews.machine_level(100) == 2 and crews.machine_level(17000) == 50
    assert crews.engineer_level(37699) == 29 and crews.engineer_level(37700) == 30      # 600 + 50 per level
    assert [crews.seats_for(n) for n in (1, 29, 30, 59, 60, 80)] == [4, 4, 5, 5, 6, 6]
    assert crews.seats_for(None) is None


def test_an_extra_seat_is_filled_on_every_crewed_machine():
    formation = {2: [3, 2, 6, 1], 0: [21, 0, 4, 7], 4: [5, 8, 24, 10], 6: []}
    assert not crews.recommend(HEROES, formation, seats=4)["changes"]
    many = HEROES + [hero(c, damage=2) for c in (9, 11, 12)]
    for kw in ({}, {"order": [2, 0, 4]}, {"bases": {0: 1.0, 2: 3.0, 4: 2.0}}):
        r = crews.recommend(many, formation, seats=5, **kw)
        best = {m["code"]: m for m in r["machines"]}
        assert r["changes"], kw
        assert [len(best[c]["codes_best"]) for c in (2, 0, 4, 6)] == [5, 5, 5, 0], kw   # the empty one stays empty


def test_the_engineer_level_comes_from_the_machines_xp_and_later_upgrades(tmp_path):
    store = SnapshotStore(tmp_path / "snap.json")
    store.on_message(Message(1, True, "SetHeroesReply", "HeroesReplies", [{"list": HEROES}]))
    # 8 machines: 3 at level 44 and 5 at level 50 give 37400 engineer xp (level 29), 300 short of level 30.
    machines = [{"id": i, "code": i, "xp": 13600 if i < 3 else 17000} for i in range(8)]
    front = {"warMachineList": machines,
             "formationList": [{"code": 2, "warMachineHeroCodes": [3, 2, 6, 1]},
                               {"code": 0, "warMachineHeroCodes": [21, 0, 4, 7]},
                               {"code": 4, "warMachineHeroCodes": [5, 8, 24, 10]}]}
    store.on_message(Message(2, True, "LoadWarfrontReply", "WarfrontReplies", [front]))
    r = crews.from_store(store)
    assert crews.engineer_of(store) == 29 and r["seats"] == 4 and not r["changes"]
    for machine in (0, 1, 2):                       # three machines reach level 45 (700 xp each... in 7 upgrades)
        for _ in range(7):
            store.on_message(Message(3, True, "WarMachineComponentUpgradeReply", "WarfrontReplies", [str(machine), 1]))
    assert store.get("MachineUpgrades") == {"0": 7, "1": 7, "2": 7}
    r = crews.from_store(store)
    assert crews.engineer_of(store) == 30 and r["seats"] == 5 and r["changes"]
    store.on_message(Message(4, True, "LoadWarfrontReply", "WarfrontReplies", [front]))
    assert store.get("MachineUpgrades") is None    # a fresh load already has them
