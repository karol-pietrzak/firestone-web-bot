import json
from datetime import datetime

from firebot_web.analytics import runs


def _save(t, stage=None, empowered=None, firestones=None, level=None):
    parts = []
    if firestones:
        parts.append('{\\"id\\":\\"BIGCUR002\\",\\"num\\":{\\"MA\\":%s,\\"EX\\":%d}}' % firestones)
    if stage is not None:
        parts.append('\\"curStage\\":%d' % stage)
    if empowered:
        parts.append('\\"lastEmpowermentTimestamp\\":%s' % empowered)
    if level:
        parts.append('\\"visualLevel\\":%d' % level)
    return {"t": t, "dir": "out", "data": "UpdateCharacter|==|-|==|-|==|False|==|[\"" + ",".join(parts) + "\"]"}


def _write_day(tmp_path, rows):
    day = datetime.fromtimestamp(rows[0]["t"]).date().isoformat()
    (tmp_path / f"ws-{day}.jsonl").write_text("".join(json.dumps(r) + "\n" for r in rows))


def test_run_summary(tmp_path):
    t0 = datetime(2026, 12, 3, 1, 0).timestamp()
    rows = [
        _save(t0 + 1, stage=1, empowered=t0, firestones=(1.1, 250), level=244),
        _save(t0 + 600, stage=120),
        {"t": t0 + 700, "dir": "out", "bot": True, "data": "CompleteMapMission|==|-|==|-|==|5|-+-|x|-+-|1"},
        {"t": t0 + 800, "dir": "out", "data": "ClaimRitual|==|-|==|-|-+-|x|-+-|1"},
        {"t": t0 + 900, "dir": "in", "data": '{"Function":"InspectUserReply","Data":["{\\"curStage\\":5000}"]}'},
        _save(t0 + 1800, stage=1037),
        _save(t0 + 1800 + 3 * 3600, stage=1038, level=245),
        _save(t0 + 4 * 3600 + 1, stage=1, empowered=t0 + 4 * 3600, firestones=(5.33, 250)),
    ]
    _write_day(tmp_path, rows)
    assert runs.empowerments(t0 - 10, t0 + 5 * 3600, tmp_path) == [t0, t0 + 4 * 3600]
    s = runs.summarise(t0, t0 + 4 * 3600, tmp_path)
    assert s["best_stage"] == 1038                       # another player's stage 5000 is ignored
    assert s["duration"] == "4h00m"
    assert s["reached"] == {"100": "10m", "500": "30m", "1000": "30m"}
    assert s["longest_on_one_stage"] == {"stage": 1037, "for": "3h00m"}
    assert {k: s["firestones"][k] for k in ("before", "after", "gained")} == \
        {"before": "1.10e250", "after": "5.33e250", "gained": "4.23e250"}
    assert s["firestones"]["per_hour"] == "1.06e250" and s["end_stage"] == 1038
    assert s["level"] == "244 → 245"
    assert s["actions"] == {"map missions claimed": "1 (1 by the bot)", "rituals claimed": "1 (0 by the bot)"}
    assert "firestones +4.23e250" in runs.headline(s)

    path = tmp_path / "runs.jsonl"
    assert len(runs.backfill(path, tmp_path, now=t0 + 5 * 3600)) == 1
    assert runs.backfill(path, tmp_path, now=t0 + 5 * 3600) == []       # not twice
    assert not runs.record(s, path)


def test_firestones_from_the_empowerment_reply(tmp_path):
    """Seen 2026-12-08: the save with the new total came 80 s after the empowerment; the server's answer at once."""
    t0 = datetime(2026, 12, 8, 3, 0).timestamp()
    end = t0 + 3 * 3600
    reply = '{"Function":"CharacterReplies","SubFunction":"EmpowermentReply","Data":["1","334.5156","334.6257"]}'
    rows = [_save(t0 + 1, stage=1, empowered=t0, firestones=(9.55, 333)), _save(t0 + 600, stage=1481),
            {"t": end + 1, "dir": "in", "data": reply},
            _save(end + 80, stage=1, empowered=end, firestones=(4.22, 334))]
    _write_day(tmp_path, rows)
    fs = runs.summarise(t0, end, tmp_path)["firestones"]
    assert (fs["before"], fs["gained"], fs["after"]) == ("9.55e333", "3.28e334", "4.22e334")


def test_old_summaries_are_made_again(tmp_path):
    t0 = datetime(2026, 12, 3, 1, 0).timestamp()
    _write_day(tmp_path, [_save(t0 + 1, stage=1, empowered=t0, firestones=(1.1, 250)), _save(t0 + 600, stage=120),
                          _save(t0 + 3600 + 1, stage=1, empowered=t0 + 3600, firestones=(5.33, 250))])
    path = tmp_path / "runs.jsonl"
    end = datetime.fromtimestamp(t0 + 3600).isoformat(timespec="seconds")
    path.write_text(json.dumps({"end": end, "firestones": None}) + "\n" + json.dumps({"end": "x"}) + "\n")
    assert runs.backfill(path, tmp_path, now=t0 + 2 * 3600) == []
    rows = runs.load(path)
    assert rows[0]["version"] == runs.VERSION and rows[0]["firestones"]["gained"] == "4.23e250"
    assert rows[1] == {"end": "x"}


def test_what_the_bots_chests_held(tmp_path):
    """Only the chests the bot opened: the player's own opening (no "bot" mark) is left out."""
    t0 = datetime(2026, 12, 9, 1, 0).timestamp()
    reply = lambda t, sub, data: {"t": t, "dir": "in", "data": json.dumps(   # noqa: E731
        {"Function": "PlayerInventoryReplies", "SubFunction": sub, "Data": data}, separators=(",", ":"))}
    rows = [
        _save(t0 + 1, stage=1, empowered=t0),
        {"t": t0 + 100, "dir": "out", "bot": True, "data": "OpenGearChest|==|-|==|-|==|2|-+-|x|-+-|1"},
        reply(t0 + 100.2, "OpenGearChestReply", ['{"gearsRaw":[{"h":1,"s":4,"r":4,"q":1}]}', "2", "0"]),
        {"t": t0 + 200, "dir": "out", "data": "OpenMysteryBox|==|-|==|-|==|1|-+-|x|-+-|1"},
        reply(t0 + 200.2, "OpenMysteryBoxReply", ['{"mysteryBoxRewardsRaw":[{"SKU":"CUR005","q":2}]}', 1]),
        {"t": t0 + 300, "dir": "out", "bot": True, "data": "OpenOraclesGift|==|-|==|-|==|1|-+-|x|-+-|1"},
        reply(t0 + 300.2, "OpenOraclesGiftReply", ['{"mysteryBoxRewardsRaw":[{"SKU":"CB003","q":2}]}', 1]),
    ]
    _write_day(tmp_path, rows)
    s = runs.summarise(t0, t0 + 3600, tmp_path)
    assert s["chest_loot"] == "1 epic gear, CB003 ×2"


def _stats(t, damage, gold, stage, crit=0.03):
    """The game's stat summary as it goes out (2026-12-14), cut down to a few values."""
    text = ("AttributesValidationSnapshot|==|-|==|-|==|2530|==|battleAttributes@EnemyHealthReduction=10^-0.28;"
            "BossHealthReduction=10^-0.24;EnemyDamageMultiplier=10^-0.09;BossDamageMultiplier=10^-0.09;"
            "MissionsAllBasicAttributesMultiplier=10^5.42;BasicMaximumHealthForAllHeroes=10^257.2;"
            "BasicArmorForAllHeroes=10^251.1;BasicDamageForAllHeroes=10^%s;GuardianDamageCommonMultiplier=10^310.8;"
            "LeadershipMultiplier=10^14.1;TeamBonusMultiplier=10^7.2;SpecializationDamageMultiplier=10^14.1;"
            "FirestonesBonusMultiplier=10^43.8;FirestoneEffectTotal=10^2.71;WaveGoldMultiplier=10^%s;"
            "BasicAttackSpeedMultiplier=0.96;BasicCriticalChanceAddend=0;BasicCriticalDamageAddend=%s;"
            "BasicDodgeAddend=0.004|Battle@ThisRunStageMax=%d;ThisRunGold=10^1093.0|customUpgrades@Level=3655;"
            "HeroDamage=10^280.4|-+-|Mechanospire|-+-|915") % (damage, gold, crit, stage)
    return {"t": t, "dir": "out", "data": text}


def test_buffs_from_the_games_stat_summary(tmp_path):
    t0 = datetime(2026, 12, 3, 1, 0).timestamp()
    h = 3600
    _write_day(tmp_path, [
        _save(t0 + 1, stage=1, empowered=t0, firestones=(1.1, 250)), _stats(t0 + 600, 280.0, 150.0, 1950),
        _stats(t0 + 1200, 281.5, 150.0, 1975),                    # the later one in the run counts
        _save(t0 + h + 1, stage=1, empowered=t0 + h, firestones=(5.33, 250)),
        _save(t0 + 2 * h + 1, stage=1, empowered=t0 + 2 * h, firestones=(6.0, 250)),   # a run with none
        _stats(t0 + 2 * h + 600, 289.37, 152.0, 2000, crit=0.05),
        _save(t0 + 3 * h + 1, stage=1, empowered=t0 + 3 * h, firestones=(7.0, 250))])
    path = tmp_path / "runs.jsonl"
    runs.backfill(path, tmp_path, now=t0 + 4 * h)
    rows = runs.with_buffs(runs.load(path))
    assert [r["stats"]["stage"] if r["stats"] else None for r in rows] == [1975, None, 2000]
    first, none, last = rows
    assert "buffs" not in none
    damage = {b["key"]: b for b in last["buffs"]["list"]}["BasicDamageForAllHeroes"]
    assert damage["change"] == "×7.41e7" and damage["log10_change"] == 7.87   # compared with the run before last
    assert {b["key"]: b for b in last["buffs"]["list"]}["WaveGoldMultiplier"]["change"] == "×100"
    crit = {b["key"]: b for b in last["buffs"]["list"]}["BasicCriticalDamageAddend"]
    assert (crit["now"], crit["change"]) == ("+5.0%", "+2.0 points")
    assert all(b["change"] is None for b in first["buffs"]["list"])          # nothing before it to compare
    enemy = {b["key"]: b for b in first["buffs"]["list"]}["EnemyHealthReduction"]
    assert enemy["now"] == "-47.5%"
    assert runs.read_stats("AttributesValidationSnapshot|==|battleAttributes@ResourceEnergyMultiplier=10^9.3") is None


def test_older_summaries_get_their_stats_added(tmp_path):
    """A summary made before the stats were read gets them from the logs, without being made again."""
    t0 = datetime(2026, 12, 3, 1, 0).timestamp()
    _write_day(tmp_path, [_save(t0 + 1, stage=1, empowered=t0, firestones=(1.1, 250)),
                          _stats(t0 + 600, 280.0, 150.0, 1950),
                          _save(t0 + 3600 + 1, stage=1, empowered=t0 + 3600, firestones=(5.33, 250))])
    path = tmp_path / "runs.jsonl"
    end = datetime.fromtimestamp(t0 + 3600).isoformat(timespec="seconds")
    path.write_text(json.dumps({"end": end, "version": runs.VERSION, "best_stage": 1950}) + "\n")
    runs.backfill(path, tmp_path, now=t0 + 2 * 3600)
    row = runs.load(path)[0]
    assert row["best_stage"] == 1950 and row["stats"]["stage"] == 1950


def test_firestone_effect_is_shown_as_the_temple_shows_it():
    """The temple showed "Firestone effect 5.132e4%" (2026-12-14) when the game's summary said 10^2.7103."""
    assert runs._stat_text("temple", 2.7103015) == "5.132e4%"
    assert runs._stat_text("temple", 1.0) == "1,000%"
    assert runs._change_text("temple", 2.71, 2.77) == "×0.871"


def test_speed_ups_count_every_kind_and_old_label_is_renamed(tmp_path):
    from firebot_web.analytics import runs
    names = dict(runs.ACTIONS)["speed-ups"]
    assert set(names) == {"DoMapMissionSpeedUp", "DoFirestoneResearchSpeedUp", "DoExperimentSpeedUp"}
    assert "gem speed-ups" not in dict(runs.ACTIONS)
    f = tmp_path / "runs.jsonl"
    f.write_text('{"end": "x", "actions": {"gem speed-ups": "2 (1 by the bot)", "mail claimed": 3}}\n')
    assert runs.load(f)[0]["actions"] == {"speed-ups": "2 (1 by the bot)", "mail claimed": 3}
