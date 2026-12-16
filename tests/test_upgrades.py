"""Jewel and soulstone plans: numbers as the Hall of heroes enchanting screens showed them on 2026-12-13."""

from firebot_web.analytics.upgrades import jewel_cost, jewel_plan, soulstone_cost, soulstone_mult, soulstone_plan


def effect(rarity, level, slot):
    return round((soulstone_mult(rarity, level, slot) - 1) * 100)


def test_soulstone_effects_and_costs_match_the_game():
    assert effect(3, 0, 0) == 2_800 and effect(3, 6, 0) == 168_000 and effect(4, 8, 0) == 2_200_000
    assert effect(2, 4, 5) == 35_250 and effect(1, 2, 5) == 3_400 and effect(1, 2, 3) == 1_000
    assert soulstone_cost(0, 1)[0] == 30 and soulstone_cost(6, 0)[0] == 1920 and soulstone_cost(8, 0)[0] == 5760
    assert soulstone_cost(4, 5)[0] == 1920 and soulstone_cost(2, 3)[0] == 480 and soulstone_cost(4, 4)[0] == 1920


def test_jewel_costs_match_the_game():
    assert jewel_cost(4, 0)[0] == 480 and jewel_cost(5, 1)[0] == 960 and jewel_cost(5, 2)[0] == 960
    assert jewel_cost(3, 4)[0] == 480 and jewel_cost(4, 3)[0] == 960 and jewel_cost(6, 5)[0] == 3840


def test_soulstone_plan_counts_only_damage_and_caps_at_twice_the_rarity():
    heroes = [{"code": 0, "gearsRaw": [], "soulstonesRaw": [{"s": 0, "r": 3, "e": 5}, {"s": 1, "r": 3}]},
              {"code": 1, "gearsRaw": [], "soulstonesRaw": [{"s": 5, "r": 1, "e": 1}]}]
    plan = soulstone_plan(heroes, party=[0], dust=300)
    assert [(p["slot"], p["from"]) for p in plan] == [("All-heroes soulstone", 1), ("Damage soulstone", 5)]
    assert plan[0]["affordable"] and not plan[1]["affordable"] and plan[1]["total_cost"] == 240 + 960


def test_jewel_plan_is_by_war_machine_and_its_job():
    heroes = [{"code": 0, "jewelsRaw": [{"s": 0, "r": 3, "e": 4}, {"s": 1, "r": 3, "e": 4}]},   # Boris
              {"code": 1, "jewelsRaw": [{"s": 0, "r": 3, "e": 4}, {"s": 1, "r": 3, "e": 4}]},   # Solaine
              {"code": 2, "jewelsRaw": [{"s": 0, "r": 3, "e": 0}]}]                             # Talia: no machine
    result = jewel_plan(heroes, {2: [1], 0: [0]}, dust=480)
    thunderclap, goliath = result["machines"]
    assert (thunderclap["name"], thunderclap["role"], goliath["name"], goliath["role"]) == \
        ("Thunderclap", "Damage dealer", "Goliath", "Tank")
    # Thunderclap counts only damage: Solaine's damage jewel, never her health jewel
    assert [x["slot"] for x in thunderclap["steps"]] and all(x["slot"] == "Damage jewel" for x in thunderclap["steps"])
    # Goliath counts toughness: health, never damage
    assert goliath["steps"] and all(x["slot"] == "Health jewel" for x in goliath["steps"])
    assert all(x["hero"] != "Talia" for x in result["steps"])
    first = thunderclap["steps"][0]
    assert first["effect_from"] == 1200 and first["effect_to"] == 1400 and first["cost"] == 480
    assert (first["hero_code"], first["slot_index"]) == (1, 0)          # which jewel the bot enchants
    orders = sorted(x["order"] for x in result["steps"])
    assert orders == list(range(1, len(orders) + 1))
    assert [x["affordable"] for x in sorted(result["steps"], key=lambda x: x["order"])][:1] == [True]
