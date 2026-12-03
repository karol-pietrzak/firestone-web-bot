import json
from datetime import date

from firebot_web.net import messages


def test_recent_messages_newest_first_with_filters(tmp_path):
    rows = [
        {"t": 1.0, "dir": "out", "data": "StartMapMission|==|-|==|-|x", "bot": True},
        {"t": 2.0, "dir": "in", "data": '{"Function":"MapMissionReplies","SubFunction":"StartMapMissionReply","Data":[]}'},
        {"t": 3.0, "dir": "in", "data": '{"Function":"AskServerTimeReply","Data":[1]}'},
    ]
    (tmp_path / "ws-2026-12-03.jsonl").write_text("\n".join(json.dumps(r) for r in rows) + "\n")
    got = messages.recent(log_dir=tmp_path, today=date(2026, 12, 3))
    assert [m["name"] for m in got] == ["AskServerTimeReply", "MapMissionReplies / StartMapMissionReply",
                                        "StartMapMission"]
    assert got[2]["bot"] and not got[0]["bot"]
    assert [m["t"] for m in messages.recent(query="mapmission", log_dir=tmp_path, today=date(2026, 12, 3))] == [2.0, 1.0]
    assert [m["t"] for m in messages.recent(direction="out", log_dir=tmp_path, today=date(2026, 12, 3))] == [1.0]
    assert len(messages.recent(limit=1, log_dir=tmp_path, today=date(2026, 12, 3))) == 1


def test_name_when_data_comes_first():
    data = '{"Data":["{\\"Function\\":\\"Nested\\"}"],"Function":"GuildMechanismReplies","SubFunction":"UpdateGuildBankReply"}'
    assert messages.name_of("in", data) == "GuildMechanismReplies / UpdateGuildBankReply"
