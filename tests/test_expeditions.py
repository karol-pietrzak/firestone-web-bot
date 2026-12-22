"""Guild expeditions: the next renewal comes from the server's messages (every 6 h after expeditionsTimeRefreshed),
as seen 2026-12-21/22. The screen's renew timer was misread, and new expeditions waited 2 hours."""

import json
import time
from datetime import datetime
from types import SimpleNamespace

from firebot_web.net.protocol import parse_incoming
from firebot_web.net.socket import AUTOMATIC_COMMANDS, ExpeditionState
from firebot_web.tasks import more
from firebot_web.tasks.more import Expeditions


def board(refreshed: float, ids: list, active: float | None = None) -> str:
    data = json.dumps({"expeditionsTimeRefreshed": refreshed, "expeditionIDs": ids, "activeExpeditionID": None,
                       "activeExpeditionStartTime": active, "aeCoinsReward": None, "aeTokensReward": None})
    return json.dumps({"Data": [data, 674, refreshed], "Function": "GuildMechanismReplies",
                       "SubFunction": "GetExpeditionsReply"})


def reply(sub: str, data: list) -> str:
    return json.dumps({"Function": "GuildMechanismReplies", "SubFunction": sub, "Data": data})


def state(*texts: str) -> ExpeditionState:
    s = ExpeditionState()
    for t in texts:
        s.on_message(parse_incoming(0, t))
    return s


def test_the_board_and_the_next_renewal_come_from_the_server():
    s = state(board(1797936320, ["GUEXP014", "GUEXP010", "GUEXP009", "GUEXP005", "GUEXP020"]))
    assert s.waiting == 5 and s.active_since is None and s.renew_at() == 1797936320 + 6 * 3600
    s.on_message(parse_incoming(0, reply("StartExpeditionReply", ["GUEXP014", 440, 277, 1797936709])))
    assert s.waiting == 4 and s.active_since == 1797936709 and not s.nothing_to_do()
    s.on_message(parse_incoming(0, reply("ClaimExpeditionReply", [277, 440, False])))
    assert s.active_since is None


def test_the_games_own_six_hourly_ask_is_not_the_player():
    assert "GetExpeditions" in AUTOMATIC_COMMANDS


class Game:
    def __init__(self, expeditions):
        self.socket = SimpleNamespace(expeditions=expeditions)
        self.went = []

    def go(self, target):
        self.went.append(target)

    def wait_for(self, *a, **k):
        pass

    def shot(self):
        return None


def test_an_empty_board_waits_for_the_renewal_without_a_visit():
    soon = time.time() + 1800 - 6 * 3600
    game = Game(state(board(soon, [None] * 5)))
    nxt = Expeditions().run(game)
    assert game.went == []
    assert abs(nxt.timestamp() - (soon + 6 * 3600 + 60)) < 2


def test_the_renewal_beats_a_misread_screen_timer(monkeypatch):
    soon = time.time() + 600 - 6 * 3600
    game = Game(state(board(soon, ["GUEXP001"])))
    monkeypatch.setattr(more, "click_green", lambda *a, **k: 0)
    monkeypatch.setattr(more.v, "read_duration", lambda *a, **k: None)   # nothing readable on screen
    nxt = Expeditions().run(game)
    assert game.went == ["expeditions"]
    assert abs(nxt.timestamp() - (soon + 6 * 3600 + 60)) < 2


def test_without_server_data_the_screen_still_decides(monkeypatch):
    game = Game(ExpeditionState())
    monkeypatch.setattr(more, "click_green", lambda *a, **k: 0)
    monkeypatch.setattr(more.v, "read_duration", lambda *a, **k: None)
    nxt = Expeditions().run(game)
    assert abs((nxt - datetime.now()).total_seconds() - 2 * 3600) < 5


def test_a_restart_catches_up_from_the_message_logs(tmp_path):
    from datetime import date
    rows = [{"t": 1.0, "dir": "in", "data": board(1797936320, ["GUEXP014", "GUEXP010"])},
            {"t": 2.0, "dir": "out", "data": "StartExpedition|==|-|==|-|==|GUEXP014|-+-|x|-+-|1"},
            {"t": 3.0, "dir": "in", "data": reply("StartExpeditionReply", ["GUEXP014", 440, 277, 1797936709])}]
    (tmp_path / f"ws-{date.today().isoformat()}.jsonl").write_text("".join(json.dumps(r) + "\n" for r in rows))
    s = ExpeditionState(tmp_path)
    assert s.renew_at() == 1797936320 + 6 * 3600 and s.waiting == 1 and s.active_since == 1797936709
    assert ExpeditionState(tmp_path / "none").renew_at() is None
