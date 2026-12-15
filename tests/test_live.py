"""The live team view: the game's saves and gear messages between loads (shapes seen 2026-12-08)."""

import json

from firebot_web.analytics.live import Live, parse_save
from firebot_web.analytics.model import build_report
from firebot_web.analytics.snapshot import SnapshotStore
from firebot_web.net.protocol import Message, parse_incoming, parse_outgoing


def save(t, party=None, stage=None, levels=None, gold=None):
    sections = []
    if gold:
        sections.append("BigCurrencies!--!" + json.dumps({"bigCurSaved": [{"id": "BIGCUR001", "num": {"MA": gold[0], "EX": gold[1]}}]}))
    if party is not None:
        sections.append("MainBattle!--!" + json.dumps({"maxStage": 1511, "curStage": stage, "heroInSlot": party + [-1] * (5 - len(party)),
                                                       "leaderId": party[0]}))
    if levels:
        sections.append("HeroUpgrades!--!" + json.dumps({"heroSaved": [{"id": h, "MBGoldLvl": lv} for h, lv in levels.items()]}))
    return parse_outgoing(t, "UpdateCharacter|==|s|==|u|==|False|==|" + json.dumps(sections) + "|-+-|x|-+-|915")


def test_parse_save():
    msg = save(1.0, [3, 6], 120, {3: 500, 6: 510}, gold=(2.5, 461))
    data = parse_save(msg.args)
    assert data["party"] == [3, 6] and data["leader"] == 3 and data["stage"] == 120 and data["max_stage"] == 1511
    assert data["levels"] == {3: 500, 6: 510} and abs(data["gold_log10"] - 461.398) < 0.001
    assert parse_save(["x"]) is None


def test_saves_merge_levels_and_a_new_run_starts_the_samples_again(tmp_path):
    live = Live(path=tmp_path / "live.json")
    live.on_message(save(1000.0, [3, 6], 1400, {3: 9000, 6: 9010}))
    live.on_message(save(1013.0, [3, 6], 1401, {6: 9020}))            # a save with only the changed hero
    assert live.state["levels"] == {3: 9000, 6: 9020}
    assert len(live.samples) == 1                                       # one sample per 2 minutes
    live.on_message(save(1200.0, [3, 6], 1405, {3: 9100}))
    assert len(live.samples) == 2 and live.samples[-1]["levels"] == {3: 9100, 6: 9020}
    live.on_message(save(1400.0, [3, 6], 1, {3: 1, 6: 1}))             # empowered: a new run
    assert [s["stage"] for s in live.samples] == [1]
    live.save()
    again = Live(path=tmp_path / "live.json")
    assert again.state["levels"] == {3: 1, 6: 1} and again.samples[0]["levels"] == {3: 1, 6: 1}


def _store(tmp_path, t):
    store = SnapshotStore(tmp_path / "snap.json")
    heroes = [{"code": 6, "gearsRaw": [{"s": 0, "r": 4, "e": 3}, {"s": 3, "r": 4, "e": 6}]},
              {"code": 3, "gearsRaw": [{"s": 0, "r": 3, "e": 2}]}]
    store.on_message(Message(t, True, "SetHeroesReply", "HeroesReplies", [{"list": heroes}]))
    store.on_message(Message(t, True, "CharacterLoad", "CharacterReplies",
                             [{"heroInSlot": [6, -1], "leaderId": 6}, {"heroSaved": [{"id": 6, "MBGoldLvl": 10}]}]))
    store.on_message(Message(t, True, "CurrenciesLoadReply", "", [{"curs": [{"c": "1", "q": 10000}]}]))
    return store


def test_gear_changes_since_the_load_show_with_their_effect(tmp_path):
    store = _store(tmp_path, 100.0)
    live = Live(path=tmp_path / "live.json")
    live.on_message(save(150.0, [6, 3], 300, {6: 40, 3: 30}))
    live.on_message(parse_incoming(160.0, '{"Function":"HeroesReplies","SubFunction":"EnchantGearReply","Data":["6","3",7]}'))
    live.on_message(parse_outgoing(170.0, "UseGearSealOfPower|==|s|==|u|==|3|==|0|==|4|-+-|x|-+-|915"))
    live.on_message(parse_incoming(171.0, '{"Function":"HeroesReplies","SubFunction":"UseGearSealOfPowerReply","Data":["3",1]}'))
    live.on_message(parse_incoming(180.0, '{"Function":"PlayerInventoryReplies","SubFunction":"OpenGearChestReply","Data":'
                                          '["{\\"gearsRaw\\":[{\\"h\\":6,\\"s\\":0,\\"r\\":2,\\"q\\":1}]}"]}'))   # a duplicate
    r = build_report(store, live)
    assert r["party"] == ["Blaze", "Burt"] and r["stage"] == 300
    blaze = next(h for h in r["heroes"] if h["name"] == "Blaze")
    assert blaze["gold_level"] == 40 and next(g for g in blaze["gear"] if g["slot"] == "Wrist")["level"] == 7
    burt = next(h for h in r["heroes"] if h["name"] == "Burt")
    assert next(g for g in burt["gear"] if g["slot"] == "Weapon")["rarity"] == "Epic"
    assert [c["what"] for c in r["changes"]] == ["seal Rare → Epic", "enchant 6 → 7"]
    wrist = r["changes"][1]
    assert wrist["multiplier"] == 2.0 and wrist["party_damage_pct"] == 100.0     # all heroes' damage, 60 -> 120
    assert r["void_crystals"] == 10000 - 15 * 2 ** 6 * 4                       # the enchant's cost
    assert len(r["history"]["t"]) == 1 and r["history"]["heroes"]["Blaze"] == [40]


def test_changes_before_the_load_are_already_in_it(tmp_path):
    live = Live(path=tmp_path / "live.json")
    live.on_message(parse_incoming(50.0, '{"Function":"HeroesReplies","SubFunction":"EnchantGearReply","Data":["6","3",7]}'))
    r = build_report(_store(tmp_path, 100.0), live)
    assert r["changes"] == [] and r["live_updated"] is None


def test_a_balance_read_off_the_screen_replaces_the_one_from_the_load(tmp_path):
    """Gear from chests turns into void crystals without a message (2026-12-15: the bot counted 7,360, the
    Hall of heroes showed 8,210): the balance read off the screen wins, less the enchants made after it."""
    store = _store(tmp_path, 100.0)
    live = Live(path=tmp_path / "live.json")
    enchant = '{"Function":"HeroesReplies","SubFunction":"EnchantGearReply","Data":["6","3",7]}'
    live.on_message(parse_incoming(160.0, enchant))                    # before the reading: already in it
    live.note_crystals(170.0, 8210)
    assert build_report(store, live)["void_crystals"] == 8210
    live.on_message(parse_incoming(180.0, enchant.replace(",7]", ",8]")))
    r = build_report(store, live)
    assert r["void_crystals"] == 8210 - 15 * 2 ** 7 * 4 and r["void_crystals_at"] == 170.0
    live.save()
    assert Live(path=tmp_path / "live.json").crystals == {"t": 170.0, "q": 8210}


def test_a_reading_older_than_the_load_is_not_used(tmp_path):
    store = _store(tmp_path, 100.0)
    live = Live(path=tmp_path / "live.json")
    live.note_crystals(50.0, 3)
    assert build_report(store, live)["void_crystals"] == 10000
