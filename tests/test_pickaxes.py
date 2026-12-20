"""Free pickaxes: the server's count decides when the guild market is worth a visit (one is made every 96 min)."""

import json
import time
from datetime import datetime, timezone
from types import SimpleNamespace

from firebot_web.net.protocol import parse_incoming
from firebot_web.net.socket import PickaxeState
from firebot_web.tasks.more import FreePickaxes


def reply(made: str, waiting: int) -> str:
    data = json.dumps({"lastFreePickaxeClaimTimeString": made, "pickaxesGenerated": waiting, "claimedPickaxes": 0,
                       "doublePickaxes": False})
    return json.dumps({"Function": "GuildMechanismReplies", "SubFunction": "UpdateFreePickaxesStateReplyNew",
                       "Data": [data]})


def state(made: str, waiting: int) -> PickaxeState:
    s = PickaxeState()
    s.on_message(parse_incoming(0, reply(made, waiting)))
    return s


def test_the_count_and_the_next_pickaxe_come_from_the_server():
    s = state("2026-12-20T08:39:45.000Z", 3)            # as seen on 2026-12-20 at 09:39:46 CET
    made = datetime.fromisoformat("2026-12-20T08:39:45+00:00").timestamp()
    assert s.waiting == 3 and s.made_at == made
    assert s.ready_at(3) == made                          # already there
    assert s.ready_at(5) == made + 2 * 96 * 60            # two more to come


class Game:
    def __init__(self, pickaxes):
        self.socket = SimpleNamespace(pickaxes=pickaxes)
        self.went = []

    def go(self, target):
        self.went.append(target)
        raise RuntimeError("visited")


def test_no_visit_before_the_threshold_is_reached():
    task = FreePickaxes()
    task.settings = {"pickaxe_claim_threshold": 5}
    just_made = datetime.fromtimestamp(time.time() - 60, timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.000Z")
    game = Game(state(just_made, 2))
    nxt = task.run(game)
    assert game.went == []
    expected = time.time() - 60 + 3 * 96 * 60
    assert abs(nxt.timestamp() - expected) < 60


def test_a_visit_when_enough_are_waiting_or_nothing_is_known():
    task = FreePickaxes()
    task.settings = {"pickaxe_claim_threshold": 5}
    for pickaxes in (state("2026-12-20T08:39:45.000Z", 5), PickaxeState()):
        game = Game(pickaxes)
        try:
            task.run(game)
        except RuntimeError:
            pass
        assert game.went == ["guild_market"]
