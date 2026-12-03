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
    assert s["firestones"] == {"before": "1.10e250", "after": "5.33e250", "gained": "4.23e250"}
    assert s["level"] == "244 → 245"
    assert s["actions"] == {"map missions claimed": "1 (1 by the bot)", "rituals claimed": "1 (0 by the bot)"}
    assert "firestones +4.23e250" in runs.headline(s)

    path = tmp_path / "runs.jsonl"
    assert len(runs.backfill(path, tmp_path, now=t0 + 5 * 3600)) == 1
    assert runs.backfill(path, tmp_path, now=t0 + 5 * 3600) == []       # not twice
    assert not runs.record(s, path)
