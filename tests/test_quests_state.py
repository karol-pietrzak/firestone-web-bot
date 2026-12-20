"""Quests: once every quest the server listed since the daily reset is claimed, the bot waits for the reset."""

import json
import time
from types import SimpleNamespace

from firebot_web.net.protocol import parse_incoming, parse_outgoing
from firebot_web.net.socket import QuestState, last_daily_reset
from firebot_web.tasks.rewards import Quests


def load(t, ids):
    data = json.dumps({"quests": [{"id": i, "progress": 1} for i in ids]})
    return parse_incoming(t, json.dumps({"Function": "CharacterReplies", "SubFunction": "QuestLoadReply",
                                         "Data": [data]}))


def claim(t, i):
    return parse_outgoing(t, f"QuestClaim|==|-|==|-|==|{i}|-+-|x|-+-|1")


def test_all_claimed_only_after_every_listed_quest_since_the_reset():
    now = time.time()
    s = QuestState()
    s.on_message(load(now - 60, [2, 4, 8]))          # as on 2026-12-20 12:33
    for i in (8, 2):
        s.on_message(claim(now - 30, i))
    assert not s.all_claimed(now)
    s.on_message(claim(now - 10, 4))
    assert s.all_claimed(now)
    old = QuestState()
    old.on_message(load(last_daily_reset(now) - 60, []))   # listed before the reset: new dailies since
    assert not old.all_claimed(now)


class Game:
    def __init__(self, quests):
        self.socket = SimpleNamespace(quests=quests)
        self.visited = False

    def home(self):
        self.visited = True
        raise RuntimeError("visited")


def test_no_visit_when_everything_is_claimed():
    now = time.time()
    s = QuestState()
    s.on_message(load(now - 60, []))
    game = Game(s)
    nxt = Quests().run(game)
    assert not game.visited
    assert abs(nxt.timestamp() - (last_daily_reset(now) + 86400 + 300)) < 2
