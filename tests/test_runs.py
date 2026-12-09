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
