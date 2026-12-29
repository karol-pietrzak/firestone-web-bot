"""The war machine campaign worked out from the wiki's rules (analytics/campaign.py), checked against logged battles."""
import random
import re
from collections import Counter
from pathlib import Path

import pytest

from firebot_web import game_facts
from firebot_web.analytics import campaign, squad


def fighter(name, damage, health, armour=0.0, chance=0.0):
    return {"code": 0, "name": name, "damage": damage, "health": health, "armour": armour,
            "healer": squad.STATS[name][3] == "healer", "chance": chance}


def test_enemies_match_the_logged_battles():
    assert campaign.enemy("easy", 1) == (260, 1560, 30)
    damage, health, armour = campaign.enemy("hard", 6)              # fought 2026-12-29
    assert health == pytest.approx(9621377925, rel=1e-6)
    assert damage - 246_730_573 == pytest.approx(1352e6, rel=0.01)   # what Goliath lost to each hit
    # Machine 11 more: 20% ten times, and 3 times on top.
    assert campaign.enemy("normal", 11)[1] == pytest.approx(campaign.enemy("normal", 1)[1] * 1.2 ** 10 * 3)


def test_a_battle_is_won_lost_or_runs_out_of_rounds():
    rng = random.Random(1)
    foe = (10, 100, 5)
    assert campaign.battle([fighter("Aegis", 1000, 1000)], foe, rng) == (True, 0.0)
    assert campaign.battle([fighter("Aegis", 1, 20)], foe, rng) == (False, 1.0)      # can't get through the armour
    won, left = campaign.battle([fighter("Aegis", 15, 1e9)], foe, rng)               # 20 hits of 10: 200 of 500
    assert not won and left == pytest.approx(0.6)


def test_abilities_and_healing():
    foe = (10, 100, 0)
    # Thunderclap: 10 on the front enemy, 12 on 3 of them, 20 rounds, against 500 health
    left = campaign.battle([fighter("Thunderclap", 10, 1e9, chance=1.0)], foe, random.Random(1))
    assert left == (True, 0.0)
    tank = fighter("Goliath", 0, 100)
    assert campaign.battle([tank], (30, 100, 0), random.Random(1))[0] is False       # 150 a round
    healed = [fighter("Goliath", 60, 151), fighter("Sentinel", 75, 1000)]            # +150 a round: stands long enough
    assert campaign.battle(healed, (30, 100, 0), random.Random(1))[0] is True


def store(**more):
    return {"LoadWarfrontReply": [{"formationList": []}, {"easy": ["0", "1"], "normal": [], "hard": []}], **more}


def test_progress_counts_the_battle_won_since_the_load():
    assert campaign.progress({}) is None
    assert campaign.progress(store()) == [("easy", 2), ("normal", 0), ("hard", 0)]
    side = {"warMachineList": [{"slot": 0, "HT": "10e+0"}]}
    log = {"battleLogEntries": [{"A": 1, "SA": 0, "ST": 0, "D": "10e+0", "H": "0e+0"}]}
    fought = store(StartCampaignBattleReply=[side, side, log, {"lvl": "2", "dif": "0"}])
    assert campaign.progress(fought)[0] == ("easy", 3)


def test_without_measured_machines_the_missions_still_show(monkeypatch):
    out = campaign.outlook(store())
    easy, normal, *_ = out["missions"]
    assert out["stars"] == 2 and easy["mission"] == 3 and easy["open"] and easy["chance_pct"] is None
    assert not normal["open"] and out["upgrades"] == []              # Normal opens at 19 stars


def test_upgrades_follow_the_caps_and_costs():
    assert [squad.blueprint_cap(n) for n in (1, 5, 50, 53)] == [5, 10, 55, 55]
    assert (squad.blueprint_cost(0), squad.blueprint_cost(54)) == (100, 370)
    assert squad.milestone_pct(4) == 0 and squad.milestone_pct(5) == 30 and squad.milestone_pct(10) == 69
    # From 0 = Common: the logged upgrades from 0 to 1 cost 10,000 tools, from 1 to 2 51,000.
    assert squad.next_rarity({"rarity": 0}) == {"name": "Uncommon", "tools": 10_000, "level": 10}
    assert squad.next_rarity({"rarity": 1}) == {"name": "Rare", "tools": 51_000, "level": 50}
    assert squad.next_rarity({"rarity": 2}) == {"name": "Epic", "tools": 180_000, "level": 100}
    assert squad.next_rarity({"rarity": 8}) is None and squad.tools_per_claim(31) == 1000


def test_upgrade_advice_names_one_step_per_machine(monkeypatch):
    owned = [{"code": 0, "level": 53, "rarity": 2, "blueprints": [55, 50, 55]},
             {"code": 4, "level": 53, "rarity": 1, "blueprints": [55, 55, 55]},
             {"code": 9, "level": 8, "rarity": 0, "blueprints": [0, 0, 0]}]
    monkeypatch.setattr(squad, "owned", lambda store: owned)
    ours = [dict(fighter("Goliath", 30, 400), code=0), dict(fighter("Aegis", 40, 100), code=4)]
    foes = [(20, 400, 5)]
    got = campaign.upgrades({}, ours, foes, campaign.odds(ours, foes[0])[1])
    assert [(o["name"], o["what"], o["to"]) for o in got if o["pays"] == "tools"][0] == ("Aegis", "rarity", "Rare")
    prints = [o for o in got if o["pays"] == "blueprints" and not o["needs_level"]]
    assert [(o["name"], o["what"]) for o in prints] == [("Goliath", "health"), ("Talos", "damage")]
    waiting = [(o["name"], o["what"], o["to"], o["needs_level"]) for o in got if o["needs_level"]]
    assert waiting == [("Talos", "rarity", "Uncommon", 10), ("Goliath", "rarity", "Epic", 100),
                       ("Aegis", "damage", 60, 55)]
    assert all(o["gain_pct"] >= 0 for o in got)


def test_facts_agree_with_each_other():
    rows = {m["name"]: m for m in game_facts.missions(level=100, power=6e9)}
    assert {n: (m["honor"], m["emblems"]) for n, m in rows.items() if n in ("Scout", "War", "Dragon", "Monster")} == {
        "Scout": (1, 5), "War": (4, 20), "Dragon": (16, 80), "Monster": (28, 140)}
    assert rows["Monster"]["unlocked"] and not rows["Dragon"]["unlocked"]
    assert rows["Titan"]["unlocked"] and not rows["Shadow"]["unlocked"] and rows["Scout"]["unlocked"] is None
    assert set(campaign.ABILITIES) == set(squad.STATS) == set(squad.MILESTONES)
    modes = {n: s for s, kind, n in game_facts.CAMPAIGN_STARS if kind == "mode"}
    assert modes == {n: s for n, (_, s) in campaign.DIFFICULTIES.items() if s}


def test_the_page_defines_each_function_once():
    # Two functions called showMachines hid the War machines card in Analytics from 0.56.0 to 0.60.9.
    page = Path("firebot_web/ui/page.html").read_text(encoding="utf-8")
    names = Counter(re.findall(r"^(?:async )?function (\w+)|^(?:const|let) (\w+) =", page, re.M))
    assert [n for n, count in names.items() if count > 1] == []


def test_tools_and_blueprints_are_counted_between_loads(tmp_path):
    from firebot_web.analytics.snapshot import SnapshotStore
    from firebot_web.net.protocol import Message, parse_incoming
    s = SnapshotStore(tmp_path / "snap.json")

    def got(name, *data):
        s.on_message(Message(2, True, name, "", list(data)))
        return squad.currency(s, squad.TOOLS), squad.currency(s, squad.BLUEPRINTS)

    machine = {"id": 77, "code": 4, "xp": 17200, "rarity": 1, "blueprintUpgradesRaw": [{"c": 0, "l": 10}]}
    got("LoadWarfrontReply", {"warMachineList": [machine]},
        {"easy": [str(n) for n in range(56)], "normal": [str(n) for n in range(36)], "hard": [str(n) for n in range(6)]})
    curs = [{"c": str(c), "q": 500, "t": "Currency"} for c in range(20)]
    load = {"curs": [*curs, {"c": "23", "q": 1000, "t": "Currency"}, {"c": "33", "q": 60_000, "t": "Currency"}]}
    assert got("CurrenciesLoadReply", load) == (60_000, 1000)
    assert got("CurrenciesLoadReply", {"curs": [{"c": "46", "q": 10, "t": "Currency"}]}) == (60_000, 1000)   # the daily one
    assert got("ClaimToolsReply", 1798553470, 1000, False) == (61_000, 1000)
    assert got("ClaimWarfrontCampaignLootReply", 1798553707, "false") == (61_000, 1138)          # 98 stars
    assert got("QuestClaimReply", "3", "false") == (61_000, 1138)
    assert got("QuestClaimReply", "6", "false") == (61_000, 1276)                                # daily liberation
    assert got("OpenOraclesGiftReply", {"r": [{"SKU": "CUR034", "q": 300}, {"SKU": "CUR023", "q": 50}]}, 2) == (61_300, 1276)
    assert got("GetMiniEventReply", {"rewards": [{"itemType": "CUR024", "quantity": 5000}]}) == (61_300, 1276)   # not won yet
    s.on_message(parse_incoming(2, '{"ListedData":["{\\"id\\":9,\\"rewards\\":[{\\"itemType\\":\\"CUR024\\",\\"quantity\\":100}]}"],'
                                   '"SubFunction":"GetSystemMailsReply","Function":"SystemMailReplies","Data":[]}'))
    assert got("ClaimSystemMailReply", "9") == (61_300, 1376)
    assert got("WarMachineBlueprintUpgradeReply", "77", "0", 1) == (61_300, 1226)                # 150 at level 10
    assert got("WarMachineBlueprintUpgradeReply", "77", "0", 1) == (61_300, 1071)                # 155 at level 11
    s.on_message(Message(2, False, "WarmachineRarityLevelUp", args=["4", "2"]))
    assert got("WarmachineRarityLevelUpReply") == (10_300, 1071) and squad.owned(s)[0]["rarity"] == 2
    assert got("CurrenciesLoadReply", load) == (60_000, 1000)                                    # a full load wins
    # A spare jewel turns into dust, a better one gives the dust of the one it replaces; enchants cost theirs.
    got("SetHeroesReply", {"list": [{"code": 7, "jewelsRaw": [{"s": 0, "r": 3, "e": 2}]}]})
    got("OpenJewelChestReply", {"jewelsRaw": [{"h": 7, "s": 0, "r": 2, "q": 2}, {"h": 7, "s": 0, "r": 4, "q": 1},
                                              {"h": 7, "s": 1, "r": 1, "q": 1}]})
    assert s.get("Earned") == {"19": 150}
    from firebot_web.analytics import upgrades
    got("EnchantJewelReply", "7", "0")
    got("EnchantJewelReply", "7", "0")
    assert s.get("Earned") == {"19": 150 - upgrades.jewel_cost(2, 0)[0] - upgrades.jewel_cost(3, 0)[0]}
    got("CurrenciesLoadReply", load)
    assert s.get("Earned") is None and s.get("JewelEnchants")      # paid for in the new balance, still on the jewel


def test_every_win_since_the_load_counts(tmp_path):
    from firebot_web.analytics.snapshot import SnapshotStore
    from firebot_web.net.protocol import Message
    s = SnapshotStore(tmp_path / "snap.json")
    s.on_message(Message(1, True, "LoadWarfrontReply", "", [{"formationList": []}, {"easy": ["0"], "normal": [], "hard": []}]))

    def fight(dif, lvl, won):
        side = {"warMachineList": [{"slot": 0, "HT": "10e+0"}]}
        log = {"battleLogEntries": [{"A": int(won), "SA": 0, "ST": 0, "D": "10e+0", "H": "0e+0"}]}
        s.on_message(Message(2, True, "StartCampaignBattleReply", "", [side, side, log, {"lvl": str(lvl), "dif": str(dif)}]))

    fight(0, 1, True)
    fight(0, 2, True)
    fight(2, 0, True)
    fight(2, 1, False)
    assert campaign.progress(s) == [("easy", 3), ("normal", 0), ("hard", 1)]
    s.on_message(Message(3, True, "LoadWarfrontReply", "", [{}, {"easy": ["0", "1", "2"], "normal": [], "hard": ["0"]}]))
    assert s.get("CampaignWins") is None and campaign.progress(s)[0] == ("easy", 3)
