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


def test_repeated_failures_back_off_up_to_an_hour(setup):
    task = FakeTask("a", fail=True)
    s = setup(task_list=[task])
    gaps = []
    for _ in range(6):
        s.run_task(task)
        gaps.append((s.next_run["a"] - datetime.now()).total_seconds() / 60)
    assert [round(g) for g in gaps] == [5, 10, 20, 40, 60, 60]
    task.fail = False
    s.run_task(task)
    assert "a" not in s.failures          # a success starts the count again


def test_prune_logs_removes_only_old_files(tmp_path, monkeypatch):
    import os
    import firebot_web.game as game_mod
    shots = tmp_path / "logs" / "shots"
    shots.mkdir(parents=True)
    monkeypatch.setattr(game_mod, "SHOTS", shots)
    now = 1_000_000_000.0
    files = {shots / "old.png": 4, shots / "new.png": 1, tmp_path / "logs" / "ws-old.jsonl": 15,
             tmp_path / "logs" / "ws-new.jsonl": 10, tmp_path / "logs" / "bot.log": 30}
    for path, days in files.items():
        path.write_text("x")
        os.utime(path, (now - days * 86400, now - days * 86400))
    assert game_mod.prune_logs(now=now) == 2
    assert sorted(p.name for p in tmp_path.rglob("*.*")) == ["bot.log", "new.png", "ws-new.jsonl"]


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


def _stuck_game(minutes, arrow):
    import time
    from types import SimpleNamespace

    g = FakeGame()
    g.socket = SimpleNamespace(stage=1037, stage_since=time.time() - minutes * 60, bot_busy=False,
                               last_player_action=0.0)
    g.reloads = 0
    g.shot = lambda: "img"
    g.screen = lambda: "main"

    def reload_game():
        g.reloads += 1
        return True
    g.reload_game = reload_game
    return g, (lambda img: (808, 25)) if arrow else (lambda img: None)


def test_stuck_run_reloads_once(setup, monkeypatch):
    import firebot_web.tasks.fillers as fl
    import firebot_web.vision.vision as v

    g, arrow = _stuck_game(45, arrow=False)
    monkeypatch.setattr(fl, "stage_forward", arrow)
    monkeypatch.setattr(v, "recognise", lambda img: "main")
    s = setup(game=g)
    s._watch_progress()
    assert g.reloads == 1
    g.socket.stage_since -= 45 * 60      # still stuck: no second reload within two hours
    s._watch_progress()
    assert g.reloads == 1


def test_boss_too_strong_is_not_reloaded(setup, monkeypatch):
    import firebot_web.tasks.fillers as fl
    import firebot_web.vision.vision as v

    g, arrow = _stuck_game(45, arrow=True)
    monkeypatch.setattr(fl, "stage_forward", arrow)
    monkeypatch.setattr(v, "recognise", lambda img: "main")
    s = setup(game=g)
    s._watch_progress()
    assert g.reloads == 0
    assert any("too strong" in line for line in s.control.log)


def test_moving_run_is_left_alone(setup):
    g, _ = _stuck_game(5, arrow=False)
    s = setup(game=g)
    s._watch_progress()
    assert g.reloads == 0
    s.publish()
    assert s.control.status["stage"] == 1037 and s.control.status["stuck_min"] == 5


def test_empowerment_triggers_a_run_summary(setup, monkeypatch):
    from types import SimpleNamespace

    from firebot_web.analytics import runs

    calls = []
    found = [[{"start": 0.0, "end": 1000.0, "duration": "1h00m", "best_stage": 900}], []]
    monkeypatch.setattr(runs, "backfill", lambda **kw: calls.append(kw) or (found.pop(0) if found else []))
    g = FakeGame()
    g.socket = SimpleNamespace(last_empowerment=1000.0)
    s = setup(game=g)
    s._in_background = lambda job: job()
    s._watch_empowerment()                 # first sight: a run that ended just before (2026-12-20) is caught
    assert len(calls) == 1 and any("run ended after 1h00m" in line for line in s.control.log)
    s._watch_empowerment()                 # once per empowerment
    assert len(calls) == 1
    g.socket.last_empowerment = 4600.0     # empowered again
    s._watch_empowerment()
    assert len(calls) == 2


def test_run_now_works_for_any_task(setup):
    s = setup()
    s.next_run = {"a": datetime.now() + timedelta(hours=1), "b": datetime.now() + timedelta(hours=1)}
    s.control.request_run("b")      # not the first task in the list
    s.step()
    assert s.tasks[1].runs == 1


class FakeFiller:
    name = "auto_upgrade"

    def __init__(self):
        self.settings, self.ticks, self.forced = {}, 0, 0

    @property
    def enabled(self):
        return False                 # off between tasks: "Run now" still works

    def tick(self, game):
        self.ticks += 1

    def run_now(self, game):
        self.forced += 1


def test_run_now_for_upgrades(setup):
    s = setup()
    s.fillers = [FakeFiller()]
    s.next_run = {t.name: datetime.now() + timedelta(hours=1) for t in s.tasks}
    s.publish()
    row = next(r for r in s.control.status["tasks"] if r["name"] == "auto_upgrade")
    assert row == {"name": "auto_upgrade", "state": "disabled", "next": None, "filler": True}
    s.control.request_run("auto_upgrade")
    s.step()
    assert s.fillers[0].forced == 1 and s.game.homed >= 1
    assert any("auto_upgrade done" in line for line in s.control.log)


def test_upgrade_run_now_ignores_timers():
    import time

    from firebot_web.tasks.fillers import AutoUpgrade

    up = AutoUpgrade({"enabled": False})
    calls = []
    up._cheapest_milestones = lambda game: calls.append("buy")
    up._retry_boss = lambda game: calls.append(("boss", up._boss_at))
    up._last = time.time()               # just ran: a normal tick would do nothing
    up.tick(None)
    assert calls == []
    up._boss_at = time.time()
    up.run_now(None)
    assert calls == ["buy", ("boss", 0.0)]


def _playing_game(seconds_ago):
    import time
    from types import SimpleNamespace

    g = FakeGame()
    g.socket = SimpleNamespace(last_player_action=time.time() - seconds_ago, bot_busy=False, stage=None,
                               stage_since=time.time())
    return g


def test_waits_while_playing_until_resume_now(setup):
    s = setup(game=_playing_game(30), task_list=[FakeTask("a")])
    s.step()
    assert s.control.player_active and s.tasks[0].runs == 0
    s.control.resume_now()
    s.step()
    assert not s.control.player_active and s.tasks[0].runs == 1
    s.game.socket.last_player_action -= 3600          # stopped playing: the next session waits again
    s.step()
    assert not s.control.ignore_player


def test_resume_after_a_pause_does_not_wait_for_the_player(setup):
    s = setup(game=_playing_game(30), task_list=[FakeTask("a")])
    s.control.set_paused(True)
    s.step()
    assert s.tasks[0].runs == 0
    s.control.set_paused(False)
    s.step()
    assert not s.control.player_active and s.tasks[0].runs == 1
    s.game.socket.last_player_action -= 3600          # stopped playing: the next session waits again
    s.step()
    assert not s.control.ignore_player


def test_wait_while_playing_can_be_switched_off(setup):
    s = setup(game=_playing_game(30), task_list=[FakeTask("a")])
    s.settings.update({"bot": {"wait_while_playing": False}})
    s.step()
    assert not s.control.player_active and s.tasks[0].runs == 1


def test_a_task_whose_data_check_says_no_is_never_due(setup):
    """A task with needed() (the guardian switch) is skipped while it says no, and doesn't block the fillers."""
    a = FakeTask("a")
    a.needed = lambda game: a.want
    a.want = False
    s = setup(task_list=[a])
    s.next_run = {"a": datetime.now() - timedelta(minutes=1)}
    assert s.due() is None and s.quiet_for(timedelta(minutes=1))
    a.want = True
    assert s.due() is a and not s.quiet_for(timedelta(minutes=1))


def test_queue_edits_move_put_back_and_hold(setup):
    s = setup()
    now = datetime.now()
    s.next_run.update({"a": now + timedelta(minutes=10), "b": now + timedelta(minutes=30)})
    s.control.request_edit("b", "before", "a")
    s.apply_edits()
    assert s.next_run["b"] < s.next_run["a"]
    s.control.request_edit("b", "delay", 60)
    s.apply_edits()
    assert s.next_run["b"] > now + timedelta(minutes=60)
    at = (now + timedelta(hours=2)).replace(microsecond=0)
    s.control.request_edit("a", "at", at.astimezone().isoformat())
    s.apply_edits()
    assert s.next_run["a"] == at
    s.next_run["a"] = now - timedelta(minutes=1)
    s.control.request_edit("a", "hold")
    s.apply_edits()
    assert s.due() is None or s.due().name != "a"
    s.publish()
    rows = s.control.status["tasks"]
    assert [r["state"] for r in rows if r["name"] == "a"] == ["held"]
    assert sched.json.loads(sched.STATE_FILE.read_text())["held"] == ["a"]    # survives a restart
    s.control.request_edit("a", "release")
    s.control.request_edit("nope", "hold")                                    # unknown tasks are ignored
    s.apply_edits()
    assert s.due().name == "a"


def test_queue_is_in_running_order(setup):
    s = setup()
    now = datetime.now()
    s.next_run.update({"a": now + timedelta(minutes=10), "b": now - timedelta(minutes=1)})
    s.publish()
    names = [r["name"] for r in s.control.status["tasks"] if not r.get("filler")]
    assert names[:2] == ["b", "a"] and names[-1] == "c"           # due, waiting, …, disabled last


def test_queue_drop_after_another(setup):
    s = setup()
    now = datetime.now()
    s.next_run.update({"a": now + timedelta(minutes=10), "b": now + timedelta(minutes=1)})
    s.control.request_edit("b", "after", "a")
    s.apply_edits()
    assert s.next_run["a"] < s.next_run["b"] <= s.next_run["a"] + timedelta(seconds=1)


def test_player_actions_replan_their_tasks(setup, monkeypatch):
    """What the player does themselves makes that task due (it runs once they stop) or, for map missions,
    re-plans it from the server's data."""
    from collections import deque
    from types import SimpleNamespace

    monkeypatch.setitem(sched.PLAYER_COMMAND_TASKS, "StartThing", "a")
    monkeypatch.setitem(sched.PLAYER_COMMAND_TASKS, "StartOther", "b")
    game = FakeGame()
    game.socket = SimpleNamespace(player_commands=deque(["StartThing", "UpgradeHero", "StartOther"]))
    b = FakeTask("b")
    planned = datetime.now() + timedelta(minutes=42)
    seen = []
    b.plan_from_data = lambda g, commands: seen.append(commands) or planned
    s = setup(game, [FakeTask("a"), b])
    s.level = 232
    far = datetime.now() + timedelta(hours=2)
    s.next_run = {"a": far, "b": far}
    s.follow_player()
    assert s.next_run["a"] <= datetime.now() and s.next_run["b"] == planned and seen == [{"StartOther"}]
    assert not game.socket.player_commands
    assert any("after what you did in the game" in line for line in s.control.log)


def test_map_plan_from_data():
    import time
    from types import SimpleNamespace
    from firebot_web.tasks.map_missions import MapMissions

    game = SimpleNamespace(socket=SimpleNamespace(map=SimpleNamespace(ends={1: time.time() + 3600})))
    t = MapMissions({"free_speedup_seconds": 170})
    nxt = t.plan_from_data(game, {"StartMapMission"})
    assert abs((nxt - datetime.now()).total_seconds() - (3600 - 170)) < 5
    assert t.plan_from_data(game, {"StartMapMission", "CompleteMapMission"}) is None   # a squad may be free
    game.socket.map.ends = None
    assert t.plan_from_data(game, {"StartMapMission"}) is None


def test_queue_edits_apply_at_once_even_mid_task(setup):
    """17 Dec 2026: edits made while a task ran waited for its end (all applied together at 10:07:37)."""
    s = setup()
    now = datetime.now()
    s.next_run = {"a": now + timedelta(minutes=10), "b": now + timedelta(minutes=20)}
    s.control.request_edit("a", "delay", 15)           # from the page's thread, no step() in between
    assert s.next_run["a"] >= now + timedelta(minutes=24)
    s.control.request_edit("b", "before", "a")
    assert s.next_run["b"] < s.next_run["a"]
    assert s.control.queue_edits == []


def test_pause_stops_a_running_task(setup):
    from firebot_web.game import Paused

    class Game(FakeGame):
        def sleep(self, s):
            if self.interrupt():
                raise Paused()
            self.slept += s

    class Long(FakeTask):
        def run(self, game):
            self.runs += 1
            game.sleep(1)
            control.set_paused(True)                    # you press Pause mid-task
            game.sleep(1)
            self.finished = True
            return datetime.now() + timedelta(hours=1)

    game = Game()
    task = Long("a")
    s = setup(game, [task, FakeTask("b")])
    control = s.control
    s.run_task(task)
    assert not getattr(task, "finished", False)
    assert s.next_run["a"] <= datetime.now()            # runs again after Resume
    assert game.homed == 0                              # the game is left as it is for you
    assert s.current is None and not s._acting
    assert any("a stopped: paused" in line for line in control.log)
    game.sleep(1)                                       # outside a task, waits work while paused


def test_new_map_missions_wake_the_task(setup):
    """The game fetches a new mission list by itself every 6 hours: new missions make map_missions due now."""
    from types import SimpleNamespace

    game = FakeGame()
    game.socket = SimpleNamespace(map=SimpleNamespace(fresh=True))
    s = setup(game, [FakeTask("map_missions"), FakeTask("b")])
    s.level = 232
    far = datetime.now() + timedelta(hours=1)
    s.next_run = {"map_missions": far, "b": far}
    s.follow_map()
    assert s.next_run["map_missions"] <= datetime.now() and s.next_run["b"] == far
    assert not game.socket.map.fresh
    assert any("new missions on the map" in line for line in s.control.log)


def test_no_second_reload_on_the_same_stage(setup, monkeypatch):
    """A reload that left the run on its stage means a wall: later stalls there aren't reloaded, even after a
    restart; a stall on a new stage is."""
    import firebot_web.tasks.fillers as fl
    import firebot_web.vision.vision as v

    g, arrow = _stuck_game(45, arrow=False)
    monkeypatch.setattr(fl, "stage_forward", arrow)
    monkeypatch.setattr(v, "recognise", lambda img: "main")
    s = setup(game=g)
    s._watch_progress()
    assert g.reloads == 1
    s2 = setup(game=g)                   # the app restarted: the reload time is forgotten, the stage isn't
    g.socket.stage_since -= 45 * 60
    s2._watch_progress()
    assert g.reloads == 1
    assert any("where this run stops" in line for line in s2.control.log)
    g.socket.stage += 1
    s2._watch_progress()
    assert g.reloads == 2


def test_an_upgrade_asked_for_goes_to_its_task_even_switched_off(setup):
    from firebot_web.game import Paused
    s = setup()
    task, made = s.tasks[2], []                               # "c", switched off
    task.upgrades, task.upgrade = "jewels", lambda game, order: made.append(order)
    order = {"kind": "jewels", "hero": 5, "slot": 0, "from": 6}
    s.control.paused = True
    s.control.request_upgrade(order)
    s.control.request_upgrade(dict(order))                    # pressed twice: once is enough
    s.step()
    assert made == [] and s.control.upgrades == [order]       # paused: it waits
    s.control.paused = False
    s.step()
    assert made == [order] and s.control.upgrades == [] and task.runs == 0

    def paused(game, order):
        raise Paused()
    task.upgrade = paused
    s.control.request_upgrade(order)
    s.step()
    assert s.control.upgrades == [order]                      # stopped midway: again after Resume
    task.upgrade = lambda game, order: 1 / 0
    s.step()
    assert s.control.upgrades == []                           # failed: reported, not tried for ever
    s.control.request_upgrade({**order, "kind": "gear"})      # no task for it
    s.step()
    assert s.control.upgrades == []
