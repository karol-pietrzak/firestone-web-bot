"""The battle pass is looked at after the daily reset, when its challenges move, or every 12 hours."""

from types import SimpleNamespace

from firebot_web.net import socket as sock
from firebot_web.net.socket import PassProgress
from firebot_web.tasks import rewards
from firebot_web.tasks.rewards import BattlePass

SAVE = 'UpdateCharacter|==|-|==|-|==|False|==|["VariousVariables!--!{\\"loclaPogChallenges\\":[{\\"c\\":301,\\"p\\":{p},\\"h\\":40}]}"]'


def test_pass_progress_notices_a_change_only():
    p = PassProgress()
    p.on_save(1.0, SAVE.replace("{p}", "3"))
    p.on_save(2.0, SAVE.replace("{p}", "3"))
    assert p.changed_at is None
    p.on_save(3.0, SAVE.replace("{p}", "28"))
    assert p.changed_at == 3.0


def test_looks_after_reset_on_progress_or_twice_a_day(monkeypatch):
    reset = 1_000_000.0
    now = [reset + 3600]
    monkeypatch.setattr(rewards.time, "time", lambda: now[0])
    monkeypatch.setattr(sock, "last_daily_reset", lambda t: reset)
    progress = PassProgress()
    game = SimpleNamespace(socket=SimpleNamespace(battle_pass=progress))
    task = BattlePass()
    assert task.needed(game)                       # never looked
    task._looked = now[0]
    now[0] += 3 * 3600
    assert not task.needed(game)                   # nothing new: no trip every 3 hours any more
    progress.changed_at = now[0] - 60
    assert task.needed(game)                       # a challenge moved
    task._looked, progress.changed_at = now[0], None
    now[0] += 12 * 3600
    assert task.needed(game)                       # twice a day anyway
    task._looked = reset - 3600                    # looked before today's reset
    now[0] = reset + 900
    assert task.needed(game)
