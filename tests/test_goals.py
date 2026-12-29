"""Goals: Titan missions' gear power and the next map rank, as the game's screens showed them on 2026-12-13."""

from pathlib import Path

import cv2

from firebot_web.analytics import goals

FIXTURES = Path(__file__).parent / "fixtures"


def test_item_power_matches_the_item_cards():
    assert goals.item_power(5, 7, 0) == 1_036_800       # legendary weapon 7
    assert goals.item_power(4, 1, 1) == 5_400           # epic chest 1
    assert goals.item_power(2, 4, 6) == 12_000          # uncommon ring 4 (tier 3)
    assert goals.item_power(3, 6, 7) == 144_000         # rare relic 6 (tier 3)
    muriel = [{"s": 0, "r": 5, "e": 7}, {"s": 1, "r": 5, "e": 6}, {"s": 2, "r": 5, "e": 6}, {"s": 3, "r": 4, "e": 7},
              {"s": 4, "r": 5, "e": 6}, {"s": 5, "r": 4, "e": 3}, {"s": 6, "r": 4, "e": 6}, {"s": 7, "r": 5, "e": 6}]
    assert goals.gear_power([{"gearsRaw": muriel}]) == 5_130_000   # her Hero equipment tab


def test_reads_the_map_rank():
    assert goals.read_rank(cv2.imread(str(FIXTURES / "map_rank.png"))) == \
        {"name": "Warlord", "progress": 4044, "needed": 6000, "honor": 12644}


def test_rank_forecast_from_the_reading_and_the_honor_rate():
    reading = {"name": "Warlord", "progress": 4044, "needed": 6000, "honor": 12644, "t": 200_000.0}
    history = [(200_000.0 - 2 * 86400, 11644.0)]                  # 500 honor a day
    f = goals.rank_forecast([reading], history, None)
    assert (f["next_at"], f["missing"], f["per_day"], f["days"]) == (14600, 1956, 500.0, 3.9)
    assert f["next"]["name"] == "Hero" and f["next"]["squads"] == 7 and f["attributes_x"] == 5.0
    assert not goals.rank_forecast([], [], None)["ready"]


def test_titan_path_enchants_then_seals():
    # one mythic weapon at 12 (maxed): enchanting can't help, a titan seal can
    heroes = [{"code": 0, "gearsRaw": [{"s": 0, "r": 6, "e": 12}, {"s": 1, "r": 1, "e": 0}], "gearSealsRaw": {}}]
    t = goals.titan_path(heroes, crystals=0, per_day=1000, target=1e9)
    assert t["cap"]["enchants"] == 2 and t["first"][0]["slot"] == "Chest"
    assert t["seals"] and t["seals"][0]["seal"] == "titan seal" and t["seals_by_type"] == {"titan seal": 1}
    assert t["reachable"] and t["power_with_seals"] == goals.item_power(7, 14, 0) + goals.item_power(1, 2, 1)


def test_rank_ladder_known_and_dated():
    reading = {"name": "Warlord", "progress": 4044, "needed": 6000, "honor": 12644, "t": 200_000.0}
    f = goals.rank_forecast([reading], [(200_000.0 - 2 * 86400, 11644.0)], None)
    ladder = {x["rank"]: x for x in f["ladder"]}
    assert ladder[1]["name"] == "Champion" and ladder[4]["missions"] == 14 and ladder[6]["starts_at"] == 8600
    assert (ladder[3]["starts_at"], ladder[3]["source"]) == (1100, "wiki")
    assert (ladder[10]["name"], ladder[10]["starts_at"], ladder[10]["missions"], ladder[10]["silver"],
            ladder[10]["honor_effect"]) == ("Supreme Commander", 40600, 26, 1, "2M")
    assert (ladder[7]["starts_at"], ladder[7]["source"]) == (14600, "game")
    assert (ladder[8]["starts_at"], ladder[8]["source"]) == (22100, "game")      # read off the map at Vanquisher
    assert (ladder[9]["name"], ladder[9]["starts_at"], ladder[9]["source"]) == ("Conqueror", 31100, "game")
    assert ladder[7]["days"] < ladder[8]["days"] < ladder[9]["days"] < ladder[10]["days"]
    assert ladder[8]["per_day"] > ladder[7]["per_day"]               # one more squad working towards it


def test_all_forty_ranks():
    assert len(goals.RANK_LIST) == 40 and goals.RANKS["Primordial Sentinel"][:3] == (40, 40, 26)
    starts, effects = [r[1] for r in goals.RANK_LIST], [v[3] for v in goals.RANKS.values()]
    assert starts == sorted(starts) and effects == sorted(effects)       # a misread row would break the order
    assert goals.big_number("250k") == 250_000 and goals.big_number("16B") == 16e9
    assert goals.big_number("2.56aa") == 2.56e15 and goals.big_number("15.9al") == 15.9e48
    assert goals.known_rank_name("Suprerne Commander") == "Supreme Commander"


def test_the_last_rank_has_no_next_one():
    reading = {"name": "Primordial Sentinel", "progress": 10, "needed": 1, "honor": 4_380_610, "t": 1000.0}
    f = goals.rank_forecast([reading], [], None)
    assert f["next"] is None and len(f["ladder"]) == 40


def test_misread_rank_numbers_are_left_out():
    from firebot_web.analytics.goals import agreed, rank_forecast

    good = [{"name": "Hero", "progress": p, "needed": 7500, "honor": 14600 + p, "t": 1000.0 * i}
            for i, p in enumerate((15, 31, 68, 163, 402))]
    bad = [{"name": "Hero", "progress": 1163, "needed": 7500, "honor": 14763, "t": 3500.0},
           {"name": "Hero", "progress": 326, "needed": 75006, "honor": 14926, "t": 3600.0},
           {"name": "Hero", "progress": 258, "needed": 7500, "honor": 148658, "t": 9000.0}]
    readings = sorted(good + bad, key=lambda r: r["t"])
    assert agreed(readings) == good
    f = rank_forecast(readings, [], None)
    assert f["next_at"] == 22100 and f["honor"] == 15002


def test_reads_the_vanquisher_rank_and_snaps_misread_names():
    assert goals.read_rank(cv2.imread(str(FIXTURES / "map_rank_vanquisher.png"))) == \
        {"name": "Vanquisher", "progress": 925, "needed": 9000, "honor": 23025}
    assert goals.known_rank_name("Vanguisher") == "Vanquisher"
    assert goals.known_rank_name("Warl0rd") == "Warlord"
    assert goals.known_rank_name("Overlord Supreme") == "Overlord Supreme"   # a new rank: kept as read


def test_the_gear_power_goal_moves_on_to_the_next_mission_kind():
    def heroes(level):
        return [{"code": 1, "gearsRaw": [{"s": 0, "r": 7, "e": level}]}]
    low = goals.titan_path(heroes(1), crystals=0, per_day=None)
    assert (low["mission"], low["target"]) == ("Titan", 5e9)
    power = goals.item_power(9, 18, 0)
    high = goals.titan_path([{"code": n, "gearsRaw": [{"s": 0, "r": 9, "e": 18}]} for n in range(1, 40)], 0, None)
    expected = next((m for m in (("Titan", 5e9), ("Shadow", 6e10), ("Sacred", 7e11)) if m[1] > 39 * power), ("Sacred", 7e11))
    assert (high["mission"], high["target"]) == expected and expected[0] != "Titan"
