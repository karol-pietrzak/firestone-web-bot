from datetime import datetime, timedelta

import pytest
import yaml

import firebot_web.scheduler as sched
from firebot_web.scheduler import Control, Scheduler
from firebot_web.settings import Settings
from firebot_web.tasks.base import Task


class FakeGame:
    def __init__(self, level=232):
        self.level = level
        self.delay = 1.0
        self.slept = 0.0
        self.homed = 0

    def character_level(self):
        return self.level

    def known_level(self):
        return getattr(self, "data_level", None)

    def home(self):
        self.homed += 1

    def sleep(self, s):
        self.slept += s

    def save_shot(self, label, img=None):
        return f"shot-{label}"

    def screen(self):
        return "main"


class FakeTask(Task):
    def __init__(self, name, min_level=1, result=timedelta(hours=1), fail=False):
        super().__init__()
        self.name, self.min_level, self.result, self.fail, self.runs = name, min_level, result, fail, 0

    def run(self, game):
        self.runs += 1
        if self.fail:
            raise RuntimeError("boom")
        return datetime.now() + self.result


@pytest.fixture
def setup(tmp_path, monkeypatch):
    monkeypatch.setattr(sched, "STATE_FILE", tmp_path / "schedule.json")
    cfg = tmp_path / "config.yaml"
    tasks = {"a": {"enabled": True}, "b": {"enabled": True}, "c": {"enabled": False}, "hi": {"enabled": True}}
    cfg.write_text(yaml.safe_dump({"tasks": tasks}))

    def make(game=None, task_list=None):
        task_list = task_list or [FakeTask("a"), FakeTask("b"), FakeTask("c"), FakeTask("hi", min_level=500)]
        s = Scheduler(game or FakeGame(), task_list, Settings(cfg), Control())
        s.apply_settings()
        return s
    return make


def test_due_prefers_earliest_and_skips_disabled_and_locked(setup):
    s = setup()
    s.level = 232
    now = datetime.now()
    s.next_run = {"a": now - timedelta(minutes=1), "b": now - timedelta(minutes=5)}
    assert s.due().name == "b"
    s.next_run["b"] = now + timedelta(hours=1)
    assert s.due().name == "a"
    names = {t.name for t in s.tasks if s.is_allowed(t)}
    assert names == {"a", "b"}   # c disabled, hi needs level 500


def test_unknown_level_blocks_only_tasks_that_need_one(setup):
    s = setup(game=FakeGame(level=None), task_list=[FakeTask("a"), FakeTask("b", min_level=50)])
    s._refresh_level()
    assert s.level is None
    assert [t.name for t in s.tasks if s.is_allowed(t)] == ["a"]


def test_failure_retries_later_and_persists(setup):
    s = setup(task_list=[FakeTask("a", fail=True)])
    s.run_task(s.tasks[0])
    assert timedelta(minutes=4) < s.next_run["a"] - datetime.now() <= timedelta(minutes=5)
    assert s.game.homed == 1
    again = setup(task_list=[FakeTask("a")])
    assert "a" in again.next_run   # loaded from the state file


def test_step_runs_due_task_then_waits(setup):
    s = setup()
    s.step()                      # everything due: earliest wins, one task per step
    assert sum(t.runs for t in s.tasks) == 1
    for _ in range(3):
        s.step()
    assert [t.runs for t in s.tasks] == [1, 1, 0, 0]
    assert s.game.slept > 0       # nothing due: it waited


def test_pause_and_run_now(setup):
    s = setup()
    s.next_run = {t.name: datetime.now() + timedelta(hours=1) for t in s.tasks}
    s.control.paused = True
    s.control.request_run("a")
    s.step()
    assert s.tasks[0].runs == 0   # paused: nothing runs
    s.control.paused = False
    s.control.request_run("a")
    s.step()
    assert s.tasks[0].runs == 1


def test_publish_status(setup):
    s = setup()
    s.level = 232
    s.publish()
    states = {r["name"]: r["state"] for r in s.control.view()["status"]["tasks"]}
    assert states == {"a": "due", "b": "due", "c": "disabled", "hi": "locked until level 500"}


def test_buttons_wake_a_long_wait(setup):
    s = setup()
    s.next_run = {t.name: datetime.now() + timedelta(hours=1) for t in s.tasks}
    calls = []

    def sleep(sec):
        calls.append(sec)
        s.control.refresh_requested = True   # the user presses "Refresh data" during the wait
    s.game.sleep = sleep
    s._idle_wait(600)
    assert len(calls) == 1                   # woke after the first second, not after 600 s


def test_level_from_game_data_beats_screen_reading(setup):
    game = FakeGame(level=4)          # what the screen read gave once, at load
    game.data_level = 244
    s = setup(game=game)
    s._refresh_level()
    assert s.level == 244


def test_lower_screen_reading_is_ignored(setup):
    s = setup(game=FakeGame(level=239))
    s._refresh_level()
    s.game.level = 4
    s._level_read_at = datetime.min    # force a new reading
    s._refresh_level()
    assert s.level == 239


def test_log_and_pause_survive_a_restart(tmp_path):
    log, flag = tmp_path / "bot.log", tmp_path / "paused"
    c = Control(log_file=log, pause_file=flag)
    c.say("claimed something")
    c.set_paused(True)
    again = Control(log_file=log, pause_file=flag)
    assert again.paused
    assert any("claimed something" in line for line in again.log)
    again.set_paused(False)
    assert not Control(log_file=log, pause_file=flag).paused


def test_level_shown_while_paused(setup):
    class LevelGame(FakeGame):
        def known_level(self):
            return 245

    s = setup(game=LevelGame())
    s.control.paused = True
    s.step()
    assert s.control.status["level"] == 245
