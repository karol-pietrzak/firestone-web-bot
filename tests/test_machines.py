"""Analytics: each hero's war machine, jewels and soulstones, and the war machines as the game loaded them."""

from firebot_web.analytics import machines


class Store(dict):
    def get(self, name, default=None):
        return super().get(name, default)


def store():
    return Store({
        "LoadWarfrontReply": [{"warMachineList": [
            {"code": 2, "xp": 17000, "rarity": 2, "blueprintUpgradesRaw": [{"c": 1, "l": 12}, {"c": 0, "l": 55}]},
            {"code": 5, "xp": 8700, "rarity": 1}],
            "formationList": [{"code": 2, "warMachineHeroCodes": [1], "spotIndex": 0}]}],
        "JewelEnchants": [[1, 0]],              # one damage jewel enchant since the load
    })


HEROES = [{"code": 1, "jewelsRaw": [{"s": 0, "r": 4, "e": 5}, {"s": 3, "r": 3, "e": 5}],
           "soulstonesRaw": [{"s": 0, "r": 4, "e": 7}, {"s": 5, "r": 3, "e": 4}]},
          {"code": 2, "jewelsRaw": [], "soulstonesRaw": []}]


def test_heroes_get_their_machine_jewels_and_soulstones():
    out = machines.build(store(), HEROES)
    one = out["hero_stones"][1]
    assert one["machine"] == "Thunderclap"
    assert [(j["slot"], j["level"], j["stats"]) for j in one["jewels"]] == [
        ("Damage jewel", 6, ["damage"]), ("Damage + health jewel", 5, ["damage", "health"])]
    assert one["jewels"][0]["effect_pct"] == 2400                    # epic 6: 24 (JewelData) = +2,400%
    assert [(x["slot"], x["level"], x["cap"]) for x in one["soulstones"]] == [
        ("Damage soulstone", 7, 8), ("All-heroes soulstone", 4, 6)]
    assert out["hero_stones"][2]["machine"] is None


def test_machines_with_crews_first_and_unknown_ones_by_number():
    ms = machines.build(store(), HEROES)["war_machines"]
    assert [m["name"] for m in ms] == ["Thunderclap", "War machine 5"]
    assert ms[0]["rarity"] == "Rare" and ms[1]["rarity"] == "Uncommon" and ms[0]["blueprints"] == [55, 12] and ms[0]["xp"] == 17000
    assert ms[0]["crew_bonus_pct"]["damage"] > 0 and ms[1]["crew"] == [] and ms[1]["crew_bonus_pct"] is None


def test_no_warfront_data_gives_no_machines():
    assert machines.build(Store(), HEROES)["war_machines"] == []
