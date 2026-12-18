"""Analytics model on a small synthetic snapshot (no real account data in the repository)."""

from firebot_web.analytics.model import build_report, enchant_cost, level_ratio, milestone_info


class FakeStore:
    updated = 0.0

    def __init__(self, messages):
        self.messages = messages

    def get(self, name):
        return self.messages.get(name)


def gear(*items):
    return [{"s": s, "r": r, "e": e} for s, (r, e) in enumerate(items)]


def snapshot():
    heroes = [
        {"code": 3, "r": 1, "gearsRaw": gear((5, 9), (5, 6), (5, 6), (4, 6), (3, 6), (3, 6), (3, 6), (4, 7))},
        {"code": 8, "r": 1, "gearsRaw": gear((5, 6), (3, 4), (3, 3), (4, 5), (3, 2), (4, 3), (3, 2), (3, 2))},
    ]
    character = [{"stats": [{"id": "STA002", "num": {"MA": 1.055, "EX": 3}},
                            {"id": "STA008", "num": {"MA": 6.8, "EX": 558}}]},
                 {"heroInSlot": [3], "leaderId": 3},
                 {"heroSaved": [{"id": 3, "MBGoldLvl": 8725}, {"id": 8, "MBGoldLvl": 1}]},
                 {"bigCurSaved": [{"id": "BIGCUR001", "num": {"MA": 4.38, "EX": 435}}]}]
    return FakeStore({"SetHeroesReply": [{"list": heroes}], "CharacterLoad": character,
                      "CurrenciesLoadReply": [{"curs": [{"c": "1", "q": 1720}]}]})


def test_costs_match_the_game():
    # Prices seen in Hall of heroes > Gear enchanting on 2026-12-01.
    assert enchant_cost(6, 1)[0] == 1920 and enchant_cost(6, 2)[0] == 3840
    assert enchant_cost(6, 3)[0] == 7680 and enchant_cost(7, 3)[0] == 15360
    assert enchant_cost(8, 1) == (5760, True)          # x1.5 from level 8 (a soulstone, 2026-12-13)
    assert level_ratio(6) == 2.0 and level_ratio(8) == 2.0


def test_milestones():
    assert milestone_info(8700) == {"target": 8725, "levels": 25, "multiplier": 2.0,
                                    "log10_cost": milestone_info(8700)["log10_cost"]}
    assert milestone_info(8790)["multiplier"] == 3.0   # 8800 is also a x1.5 hundred-milestone


def test_report_ranks_all_hero_items_first_and_respects_caps():
    r = build_report(snapshot())
    assert r["ready"] and r["void_crystals"] == 1720 and r["max_stage"] == 1055
    plan = r["damage_plan"]
    # A cheap "all heroes" item on a bench hero beats an expensive one; hero-only items on the bench add nothing.
    assert plan[0]["scope"] == "all" and plan[0]["cost"] <= 960
    assert all(o["scope"] == "all" or o["in_party"] for o in plan)
    # Rare items stop at enchant 6: Burt's rare shoulder/belt/ring at 6 are not offered.
    assert not any(o["hero"] == "Burt" and o["slot"] in ("Shoulder", "Belt", "Ring") for o in r["damage_plan"] + r["other_enchants"])
    # Seals: Burt's legendary weapon at enchant 9 can become mythic; epic wrist at 6 can become legendary.
    seals = {(s["hero"], s["slot"], s["to"]) for s in r["seal_upgrades"]}
    assert ("Burt", "Weapon", "Mythic") in seals and ("Burt", "Wrist", "Legendary") in seals


def test_no_data_yet():
    assert build_report(FakeStore({}))["ready"] is False


def test_damage_share_follows_base_damage_and_weapon():
    from firebot_web.analytics.model import damage_weight

    # Same weapon: a mage (95) out-damages a healer (38) 2.5 to 1.
    assert round(damage_weight("Solaine", gear((4, 2))) / damage_weight("Benedictus", gear((4, 2))), 2) == 2.5
    # One weapon level more doubles it (Epic lvl 2 -> 3: 88x4 -> 88x8).
    assert damage_weight("Solaine", gear((4, 3))) == 2 * damage_weight("Solaine", gear((4, 2)))


def test_report_shows_class_role_and_share():
    store = snapshot()
    store.messages["CharacterLoad"][1]["heroInSlot"] = [3, 8]
    r = build_report(store)
    burt = next(h for h in r["heroes"] if h["name"] == "Burt")
    assert (burt["class"], burt["role"]) == ("Rogue", "Damage")
    shares = [h["damage_share_pct"] for h in r["heroes"] if h["in_party"]]
    assert round(sum(shares)) == 100


def test_seals_the_slot_holds():
    # Game data of 2026-12-12: Astrid's epic wrist at 6 holds no seal (the game shows none), Blaze's epic boots at 3
    # hold a mythic seal, a legendary chest holds the legendary seal it was raised with (used, not shown).
    store = snapshot()
    store.messages["SetHeroesReply"][0]["list"][1]["gearSealsRaw"] = {"ls": [0, 1], "ms": [2], "ts": [], "as": [], "cs": []}
    store.messages["SetHeroesReply"][0]["list"][1]["gearsRaw"] = gear((5, 6), (4, 3), (4, 3), (4, 6), (3, 2), (4, 3), (3, 2), (3, 2))
    gear_of = {g["slot"]: g for h in build_report(store)["heroes"] if h["code"] == 8 for g in h["gear"]}
    assert "seals_held" not in gear_of["Weapon"]                         # legendary already: its seal is used
    assert gear_of["Chest"]["seals_held"] == ["Legendary"] and "seal_needed" not in gear_of["Chest"]
    assert gear_of["Boots"]["seals_held"] == ["Mythic"]                  # needs a legendary one before it is used
    assert "seals_held" not in gear_of["Wrist"] and gear_of["Wrist"]["seal_needed"] == "Legendary"


def test_upgrade_plan_orders_by_gain_per_crystal_and_counts_held_seals():
    from firebot_web.analytics.model import upgrade_plan
    heroes = [
        # bench hero: an epic wrist at 5 whose slot holds a legendary seal: 5 -> 6 also makes it legendary
        {"code": 0, "gearsRaw": [{"s": 3, "r": 4, "e": 5}], "gearSealsRaw": {"ls": [3]}},
        # a rare wrist at 1: cheap, x2
        {"code": 1, "gearsRaw": [{"s": 3, "r": 3, "e": 1}], "gearSealsRaw": {}},
    ]
    plan = upgrade_plan(heroes, party=[], crystals=200, steps=4)
    assert [(p["hero"], p["from"]) for p in plan[:2]] == [("Solaine", 1), ("Solaine", 2)]   # cheapest x2 first
    seal_step = next(p for p in plan if p["hero"] == "Boris")
    assert seal_step["becomes"] == "Legendary" and seal_step["gain_pct"] == round((183 * 60 / (62 * 30) - 1) * 100, 1)
    assert plan[0]["affordable"] and plan[0]["total_cost"] == plan[0]["cost"]
    assert all(b["total_cost"] == a["total_cost"] + b["cost"] for a, b in zip(plan, plan[1:]))


def test_gold_counts_on_par_with_damage_and_each_can_be_alone():
    from firebot_web.analytics.model import GOLD_WORTH, upgrade_plan
    assert GOLD_WORTH == 1.0                             # x2 gold counts as x2 damage
    # a ring (x2 gold) and a wrist (x2 damage for all heroes)
    heroes = [{"code": 0, "gearsRaw": [{"s": 6, "r": 3, "e": 0}, {"s": 3, "r": 4, "e": 6}], "gearSealsRaw": {}}]
    plan = upgrade_plan(heroes, party=[], crystals=10_000, steps=3)
    ring = next(p for p in plan if p["slot"] == "Ring")
    assert ring["gold_pct"] == 100.0 and ring["damage_pct"] == 0.0 and ring["gain_pct"] == 100.0
    damage = upgrade_plan(heroes, party=[], crystals=10_000, steps=3, focus="damage")
    gold = upgrade_plan(heroes, party=[], crystals=10_000, steps=3, focus="gold")
    assert damage and all(p["slot"] == "Wrist" for p in damage)
    assert gold and all(p["slot"] == "Ring" for p in gold)


def test_gold_soulstone_is_in_the_plan():
    from firebot_web.analytics.upgrades import soulstone_plan
    heroes = [{"code": 0, "gearsRaw": [], "soulstonesRaw": [{"s": 3, "r": 2, "e": 1}]}]
    plan = soulstone_plan(heroes, party=[], dust=1000)
    assert plan and plan[0]["slot"] == "Gold soulstone" and plan[0]["gold_pct"] > 0 and plan[0]["damage_pct"] == 0
    assert soulstone_plan(heroes, party=[], dust=1000, focus="damage") == []
