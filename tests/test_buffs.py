import math

from firebot_web.analytics import buffs, model


def test_buff_sources_split_the_games_total():
    # one hero with a legendary wrist at 7 and a ring; the game's damage total 10^100, gold 10^50
    heroes = [{"code": 0, "gearsRaw": [{"s": 3, "r": 5, "e": 7}, {"s": 6, "r": 4, "e": 6}], "soulstonesRaw": []}]
    stats = {"stage": 1975, "at": "2026-12-14T09:36:59",
             "values": {"BasicDamageForAllHeroes": 100.0, "WaveGoldMultiplier": 50.0, "FirestonesBonusMultiplier": 43.8}}
    out = buffs.build(heroes, stats)
    assert out["ready"] and out["stage"] == 1975
    dmg, gold, found = out["buffs"]
    wrist = math.log10(model.gear_mult(5, 7, 3))
    assert dmg["parts"][0]["label"] == "Wrists" and dmg["parts"][0]["log10"] == round(wrist, 2)
    assert dmg["rest_log10"] == round(100 - wrist, 2)
    assert dmg["parts"][0]["items"][0]["rarity"] == "Legendary"
    assert gold["parts"][0]["log10"] == round(math.log10(model.gear_mult(4, 6, 6)), 2)
    assert found["parts"] == [] and found["rest_log10"] == 43.8      # nothing known: all of it is "the rest"
    assert buffs.build(heroes, None) == {"ready": False}
