"""The battle pass is looked at after the daily reset, when its challenges move, or every 12 hours."""

from types import SimpleNamespace

import pytest

from firebot_web.net import socket as sock
from firebot_web.net.socket import PassProgress
from firebot_web.tasks import rewards
from firebot_web.tasks.rewards import BattlePass

@pytest.fixture(autouse=True)
def _no_real_files(monkeypatch, tmp_path):
    monkeypatch.setattr(BattlePass, "DONE_FILE", tmp_path / "battle_pass.json")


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


def _load(t, free, golden, monthly=False):
    from firebot_web.net.protocol import Message
    return Message(t, True, "LoadPathOfGloryReply", "PathOfGloryReplies",
                   [True, {"pathOfGloryData": {"freeRewardsClaimed": free, "goldenRewardsClaimed": golden,
                                               "monthlyReset": monthly}}])


def test_pass_progress_notices_a_new_pass():
    p = PassProgress()
    p.on_message(_load(1.0, [3, 6], [1, 2, 3, 4, 5, 6]))
    p.on_message(_load(2.0, [3, 6], [1, 2, 3, 4, 5, 6, 7]))
    assert p.new_pass_at is None
    p.on_message(_load(3.0, [], [], monthly=True))
    assert p.new_pass_at == 3.0
    p.on_message(_load(4.0, [3], [1, 2, 3]))
    p.on_message(_load(5.0, [], [1]))                # fewer claimed: a new pass even without the flag
    assert p.new_pass_at == 5.0


def test_a_finished_pass_is_left_alone_until_the_next_one(monkeypatch):
    from datetime import datetime, timezone

    now = [datetime(2026, 12, 18, 9, 30, tzinfo=timezone.utc).timestamp()]
    monkeypatch.setattr(rewards.time, "time", lambda: now[0])
    progress = PassProgress()
    game = SimpleNamespace(socket=SimpleNamespace(battle_pass=progress))
    task = BattlePass()
    task._remember_done(now[0])
    task._looked = now[0] - 13 * 3600
    progress.changed_at = now[0]
    assert not task.needed(game)                   # done: not even twice a day or on challenge progress
    assert rewards.next_pass_start(now[0]) == datetime(2027, 1, 1, 9, tzinfo=timezone.utc)
    progress.new_pass_at = now[0] + 60             # the game says a new pass began
    now[0] += 120
    assert task.needed(game)
    progress.new_pass_at = None
    now[0] = datetime(2027, 1, 1, 8, 59, tzinfo=timezone.utc).timestamp()
    assert not task.needed(game)                   # still December's pass before the reset
    now[0] = datetime(2027, 1, 1, 9, 1, tzinfo=timezone.utc).timestamp()
    assert task.needed(game)                       # January's pass


def test_track_reached_to_the_end():
    import cv2
    from pathlib import Path

    fx = Path(__file__).parent / "fixtures"
    assert rewards.pass_track_reached(cv2.imread(str(fx / "battle_pass_two_digit.png"))) is False
    assert rewards.pass_track_reached(cv2.imread(str(fx / "battle_pass_claim_buttons.png"))) is False
    assert rewards.pass_track_reached(cv2.imread(str(fx / "battle_pass_rewards.png"))) is True
