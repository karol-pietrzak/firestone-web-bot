"""After a restart of the bot, the waiting and running map missions come from the message logs."""

import json
import time
from datetime import date
from pathlib import Path

from firebot_web.net.socket import MapState


def _reply(t, sub, data, function="MapMissionsReplies"):
    return {"t": t, "dir": "in", "data": json.dumps({"Function": function, "SubFunction": sub, "Data": data})}


def _write(tmp_path, rows):
    with (tmp_path / f"ws-{date.today().isoformat()}.jsonl").open("w") as f:
        for r in rows:
            f.write(json.dumps(r) + "\n")


class Log:
    def __init__(self):
        self.lines = []

    def add(self, *args, **kwargs):
        self.lines.append(args)


def test_last_list_and_later_starts_and_ends(tmp_path):
    now = time.time()
    listed = {"currentMissions": [{"T": 25, "Q": 0, "D": 11808}, {"T": 63, "Q": 0, "D": 24444}],
              "runningMissions": [{"T": 4, "Q": 0, "D": 4284, "TS": now - 3000}]}
    _write(tmp_path, [
        _reply(now - 9000, "LoadMapMissionsReply", [json.dumps({"currentMissions": [{"T": 1, "D": 60}]}), 1]),
        _reply(now - 3600, "LoadMapMissionsReply", [json.dumps(listed), 17964]),
        _reply(now - 600, "StartMapMissionReply", [25]),
        _reply(now - 300, "CompleteMapMissionReply", [4, "{}"]),
    ])
    log = Log()
    m = MapState(path=tmp_path / "speed.json", specials=log)
    m.replay(tmp_path, now=now)
    assert m.idle == {63: 24444}
    assert set(m.running) == {25}
    assert m.fresh is False          # no extra visit for a list already seen
    assert m.specials is log and log.lines == []


def test_list_older_than_six_hours_is_ignored(tmp_path):
    now = time.time()
    _write(tmp_path, [_reply(now - 7 * 3600, "LoadMapMissionsReply",
                             [json.dumps({"currentMissions": [{"T": 63, "D": 24444}]}), 1])])
    m = MapState(path=tmp_path / "speed.json")
    m.replay(tmp_path, now=now)
    assert m.idle is None


def test_no_logs(tmp_path):
    m = MapState(path=Path(tmp_path / "speed.json"))
    m.replay(tmp_path / "missing")
    assert m.idle is None
