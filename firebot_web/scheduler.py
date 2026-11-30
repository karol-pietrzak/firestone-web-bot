"""Picks and runs tasks (RULES.md §1). One task at a time; earliest due first; recovery around each run.

Runs on the main thread (Playwright's sync API is single-threaded). The settings page talks to it only
through `Control`, a small thread-safe object: pause/resume, "run now" requests, and a status snapshot.
"""

from __future__ import annotations

import json
import threading
import traceback
from collections import deque
from dataclasses import dataclass, field
from datetime import datetime, timedelta

from firebot_web.config import ROOT
from firebot_web.game import Game, NavigationError
from firebot_web.settings import Settings
from firebot_web.tasks.base import Task

STATE_FILE = ROOT / "data" / "schedule.json"
RETRY_AFTER_ERROR = timedelta(minutes=5)
LEVEL_REFRESH = timedelta(hours=1)
FILLER_QUIET = timedelta(seconds=30)


@dataclass
class Control:
    """Shared between the bot thread and the settings page."""

    paused: bool = False
    connection: str = "starting"     # starting | no_chrome | no_game | connected | lost | stopped
    open_game: object = None          # set by the runner: starts the bot's Chrome on the game page
    run_now: set[str] = field(default_factory=set)
    status: dict = field(default_factory=dict)
    log: deque = field(default_factory=lambda: deque(maxlen=200))
    lock: threading.Lock = field(default_factory=threading.Lock)

    def say(self, line: str) -> None:
        stamped = f"[{datetime.now():%H:%M:%S}] {line}"
        print(stamped, flush=True)
        with self.lock:
            self.log.append(stamped)

    def request_run(self, name: str) -> None:
        with self.lock:
            self.run_now.add(name)

    def take_run_requests(self) -> set[str]:
        with self.lock:
            names, self.run_now = self.run_now, set()
        return names

    def set_connection(self, state: str) -> None:
        with self.lock:
            self.connection = state

    def view(self) -> dict:
        with self.lock:
            return {"paused": self.paused, "connection": self.connection, "status": dict(self.status),
                    "log": list(self.log)}


class Scheduler:
    def __init__(self, game: Game, tasks: list[Task], settings: Settings, control: Control,
                 fillers: list | None = None):
        self.game = game
        self.tasks = tasks
        self.fillers = fillers or []
        self.settings = settings
        self.control = control
        self.next_run: dict[str, datetime] = {}
        self.level: int | None = None
        self._level_read_at = datetime.min
        self.current: str | None = None
        self._load()

    # --- persistence: a restart doesn't redo every task -------------------------------------------------

    def _load(self) -> None:
        if STATE_FILE.exists():
            try:
                raw = json.loads(STATE_FILE.read_text())
                self.next_run = {k: datetime.fromisoformat(t) for k, t in raw.get("next_run", {}).items()}
            except (ValueError, OSError):
                self.next_run = {}

    def _save(self) -> None:
        STATE_FILE.parent.mkdir(exist_ok=True)
        STATE_FILE.write_text(json.dumps({"next_run": {k: t.isoformat() for k, t in self.next_run.items()}},
                                         indent=2))

    # --- settings -------------------------------------------------------------------------------------------

    def apply_settings(self) -> None:
        self.settings.reload_if_changed()
        bot = self.settings.section("bot")
        self.game.delay = float(bot["interaction_delay"])
        for item in [*self.tasks, *self.fillers]:
            item.settings = {**self.settings.section(f"tasks.{item.name}"),
                             "free_speedup_seconds": bot["free_speedup_seconds"]}

    # --- selection ------------------------------------------------------------------------------------------

    def _refresh_level(self) -> None:
        if datetime.now() - self._level_read_at < LEVEL_REFRESH and self.level is not None:
            return
        try:
            level = self.game.character_level()
        except NavigationError as e:
            self.control.say(str(e))
            return
        if level is not None:
            self.level = level
            self._level_read_at = datetime.now()

    def is_allowed(self, task: Task) -> bool:
        """Enabled and the level allows it. An unknown level blocks tasks that need one."""
        if not task.enabled:
            return False
        return task.min_level <= 1 or (self.level is not None and self.level >= task.min_level)

    def due(self, now: datetime | None = None) -> Task | None:
        now = now or datetime.now()
        ready = [t for t in self.tasks if self.is_allowed(t) and self.next_run.get(t.name, datetime.min) <= now]
        return min(ready, key=lambda t: self.next_run.get(t.name, datetime.min), default=None)

    def quiet_for(self, span: timedelta, now: datetime | None = None) -> bool:
        """No allowed task is due within `span`."""
        limit = (now or datetime.now()) + span
        return all(self.next_run.get(t.name, datetime.min) > limit for t in self.tasks if self.is_allowed(t))

    # --- running --------------------------------------------------------------------------------------------

    def run_task(self, task: Task) -> None:
        self.current = task.name
        self.publish()
        self.control.say(f"running {task.name}")
        try:
            next_time = task.run(self.game)
        except Exception as e:
            next_time = datetime.now() + RETRY_AFTER_ERROR
            shot = self.game.save_shot(f"{task.name}-error")
            self.control.say(f"{task.name} FAILED: {e} (screenshot {shot})")
            traceback.print_exc()
        self.next_run[task.name] = next_time
        self._save()
        try:
            self.game.home()
        except NavigationError as e:
            self.control.say(str(e))
        self.current = None
        self.control.say(f"{task.name} next at {next_time:%H:%M:%S}")
        self.publish()

    def run_fillers(self) -> None:
        active = [f for f in self.fillers if f.enabled]
        if not active or not self.quiet_for(FILLER_QUIET):
            return
        if self.game.screen() != "main":
            return
        for filler in active:
            try:
                filler.tick(self.game)
            except Exception as e:
                self.control.say(f"{filler.name} FAILED: {e}")

    def step(self) -> None:
        """One pass of the loop: settings, requests, then a task or the fillers, then a short wait."""
        self.apply_settings()
        for name in self.control.take_run_requests():
            if name in {t.name for t in self.tasks}:
                self.next_run[name] = datetime.min
        if self.control.paused:
            self.publish()
            self.game.sleep(1)
            return
        self._refresh_level()
        task = self.due()
        if task:
            self.run_task(task)
            return
        self.run_fillers()
        self.publish()
        self.game.sleep(float(self.settings.section("bot")["scan_interval"]))

    def run_forever(self, should_stop=lambda: False) -> None:
        self.control.say("running")
        failures = 0
        while not should_stop():
            try:
                self.step()
                failures = 0
            except KeyboardInterrupt:
                raise
            except Exception as e:
                # Anything unexpected (Chrome closed, OCR missing, a bad config edit...) is reported and
                # retried with a growing pause instead of ending the bot.
                failures += 1
                if failures >= 5 or self.game.session.page.is_closed():
                    raise  # the connection is probably gone: let the runner reconnect from scratch
                wait = min(300, 10 * failures)
                self.control.say(f"error: {type(e).__name__}: {e}; retrying in {wait}s "
                                 f"({self.game.save_shot('loop-error')})")
                traceback.print_exc()
                self.current = None
                try:
                    self.game.sleep(wait)
                except Exception:
                    import time
                    time.sleep(wait)

    # --- status ---------------------------------------------------------------------------------------------

    def publish(self) -> None:
        now = datetime.now()
        rows = []
        for task in self.tasks:
            t = self.next_run.get(task.name)
            if not task.enabled:
                state = "disabled"
            elif not self.is_allowed(task):
                state = f"locked until level {task.min_level}"
            elif task.name == self.current:
                state = "running"
            elif t is None or t <= now:
                state = "due"
            else:
                state = "waiting"
            rows.append({"name": task.name, "state": state,
                         "next": None if t is None or t == datetime.min else t.isoformat(timespec="seconds")})
        with self.control.lock:
            self.control.status = {"level": self.level, "tasks": rows,
                                   "fillers": {f.name: f.enabled for f in self.fillers}}
