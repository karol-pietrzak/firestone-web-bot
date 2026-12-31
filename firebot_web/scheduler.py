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
from firebot_web.game import Game, NavigationError, Paused, prune_logs
from firebot_web.settings import Settings
from firebot_web.tasks.base import Task

STATE_FILE = ROOT / "data" / "schedule.json"
RETRY_AFTER_ERROR = timedelta(minutes=5)
MAX_RETRY_AFTER_ERROR = timedelta(hours=1)    # a task that keeps failing is retried less and less often
PRUNE_EVERY = 3600.0                          # seconds between clean-ups of old screenshots and logs
LEVEL_REFRESH = timedelta(hours=1)
FILLER_QUIET = timedelta(seconds=30)
PLAYER_IDLE = 600   # seconds without player actions before the bot acts again
# What the player did themselves (their own commands to the server) and the task whose timers that changes.
# The server's messages give no duration for these, so the task is made due: it runs once the player has
# stopped playing, reads the new timers and plans from them. Map missions need no visit: their end times come
# from the server's messages, so only their plan is redone.
PLAYER_COMMAND_TASKS = {
    "StartFirestoneResearch": "firestone_research", "CompleteFirestoneResearch": "firestone_research",
    "DoFirestoneResearchSpeedUp": "firestone_research",
    "StartAlchemyExperiment": "alchemist", "CompleteAlchemyExperiment": "alchemist", "DoExperimentSpeedUp": "alchemist",
    "StartRitual": "oracle_rituals", "ClaimRitual": "oracle_rituals",
    "StartExpedition": "expeditions", "ClaimExpedition": "expeditions",
    "ClaimFreePickaxes": "free_pickaxes",
    "StartMapMission": "map_missions", "CompleteMapMission": "map_missions", "DoMapMissionSpeedUp": "map_missions",
    "CancelMapMission": "map_missions",
}
STALL = 30 * 60     # seconds on one stage before the run counts as stuck
STALL_RELOAD_GAP = 2 * 3600   # at most one reload for a stuck run in this time


@dataclass
class Control:
    """Shared between the bot thread and the settings page."""

    paused: bool = False
    player_active: bool = False       # the player is using the game right now; the bot waits
    ignore_player: bool = False       # "Resume now": act while the player plays, until they stop for a while
    connection: str = "starting"     # starting | no_chrome | no_game | connected | lost | stopped
    open_game: object = None          # set by the runner: starts the bot's Chrome on the game page
    refresh_requested: bool = False   # reload the game once to get a fresh data snapshot
    snapshot: object = None           # analytics data store (set by the runner)
    run_now: set[str] = field(default_factory=set)
    queue_edits: list = field(default_factory=list)   # (task, action, value) from the queue view
    upgrades: list = field(default_factory=list)      # single upgrades asked for (analytics/enchants.py: orders)
    status: dict = field(default_factory=dict)
    log: deque = field(default_factory=lambda: deque(maxlen=200))
    lock: threading.Lock = field(default_factory=threading.Lock)
    log_file: object = None           # Path: the log is kept here too, so a restart doesn't empty the page
    pause_file: object = None         # Path: exists while paused, so a restart stays paused
    edit_hook: object = None          # set by the scheduler: applies queue edits at once, even mid-task

    def __post_init__(self) -> None:
        try:
            if self.log_file is not None and self.log_file.exists():
                lines = self.log_file.read_text(errors="replace").splitlines()
                if len(lines) > 5000:   # keep the file small
                    self.log_file.write_text("\n".join(lines[-1000:]) + "\n")
                self.log.extend(lines[-self.log.maxlen:])
            if self.pause_file is not None:
                self.paused = self.pause_file.exists()
        except OSError:
            pass

    def say(self, line: str) -> None:
        stamped = f"[{datetime.now():%m-%d %H:%M:%S}] {line}"
        print(stamped, flush=True)
        with self.lock:
            self.log.append(stamped)
            if self.log_file is not None:
                try:
                    self.log_file.parent.mkdir(parents=True, exist_ok=True)
                    with self.log_file.open("a") as f:
                        f.write(stamped + "\n")
                except OSError:
                    pass

    def set_paused(self, paused: bool) -> None:
        self.paused = paused
        self.ignore_player = not paused     # Resume means act now, whatever the player did in the game before
        self.player_active = False
        if self.pause_file is not None:
            try:
                if paused:
                    self.pause_file.parent.mkdir(parents=True, exist_ok=True)
                    self.pause_file.touch()
                else:
                    self.pause_file.unlink(missing_ok=True)
            except OSError:
                pass
        self.say("paused from the settings page" if paused else "resumed from the settings page")

    def resume_now(self) -> None:
        self.ignore_player = True
        self.player_active = False
        self.say("resumed while you play (until you stop playing for a while)")

    def request_run(self, name: str) -> None:
        with self.lock:
            self.run_now.add(name)

    def request_upgrade(self, order: dict) -> None:
        """Upgrade one item (analytics/enchants.py). It stays listed until it is made or fails."""
        with self.lock:
            if order not in self.upgrades:
                self.upgrades.append(order)

    def upgrade_done(self, order: dict) -> None:
        with self.lock:
            if order in self.upgrades:
                self.upgrades.remove(order)

    def request_edit(self, name: str, action: str, value=None) -> None:
        """A change to the queue: at (ISO time), delay (minutes), before / after (another task), hold, release."""
        with self.lock:
            self.queue_edits.append((name, action, value))
        if self.edit_hook is not None:
            # At once, not after the running task (edits made during a long task waited for its end until 0.40.1).
            self.edit_hook()

    def take_edits(self) -> list:
        with self.lock:
            edits, self.queue_edits = self.queue_edits, []
        return edits

    def take_run_requests(self) -> set[str]:
        with self.lock:
            names, self.run_now = self.run_now, set()
        return names

    def set_connection(self, state: str) -> None:
        with self.lock:
            self.connection = state

    def view(self) -> dict:
        with self.lock:
            return {"paused": self.paused, "player_active": self.player_active,
                    "ignore_player": self.ignore_player, "connection": self.connection, "status": dict(self.status),
                    "log": list(self.log)}


class Scheduler:
    def __init__(self, game: Game, tasks: list[Task], settings: Settings, control: Control,
                 fillers: list | None = None):
        self.game = game
        game.say = control.say   # what tasks report goes to the activity log
        self.tasks = tasks
        self.fillers = fillers or []
        self.settings = settings
        self.control = control
        self.next_run: dict[str, datetime] = {}
        self.held: set[str] = set()          # kept out of the queue from the queue view until released
        self.level: int | None = None
        self._level_read_at = datetime.min
        self.current: str | None = None
        self._stall_noted = False
        self._stall_reload_at = 0.0
        self._reloaded_stage: int | None = None   # the stage a stall reload was last made on (kept on restart)
        self._run_start: float | None = None
        self.failures: dict[str, int] = {}   # task -> failures in a row
        self._acting = False                  # in a task or filler: Pause stops it at its next click or wait
        self._edit_lock = threading.RLock()   # queue edits come from the page's thread too
        game.interrupt = lambda: self._acting and self.control.paused
        control.edit_hook = self.apply_edits
        import time
        self._pruned_at = time.time()        # the first clean-up an hour after start
        self._load()

    # --- persistence: a restart doesn't redo every task -------------------------------------------------

    def _load(self) -> None:
        if STATE_FILE.exists():
            try:
                raw = json.loads(STATE_FILE.read_text())
                self.next_run = {k: datetime.fromisoformat(t) for k, t in raw.get("next_run", {}).items()}
                self.held = set(raw.get("held", []))
                self._reloaded_stage = raw.get("reloaded_stage")
            except (ValueError, OSError):
                self.next_run = {}

    def _save(self) -> None:
        with self._edit_lock:
            self._save_now()

    def _save_now(self) -> None:
        STATE_FILE.parent.mkdir(exist_ok=True)
        STATE_FILE.write_text(json.dumps({"next_run": {k: t.isoformat() for k, t in self.next_run.items()},
                                          "held": sorted(self.held), "reloaded_stage": self._reloaded_stage},
                                         indent=2))

    # --- edits from the queue view --------------------------------------------------------------------------

    def apply_edits(self) -> None:
        """Changes made on the queue view: when a task runs next, or whether it is held back."""
        with self._edit_lock:
            self._apply_edits()

    def _apply_edits(self) -> None:
        edits = self.control.take_edits()
        names = {t.name for t in self.tasks}
        changed = False
        for name, action, value in edits:
            if name not in names:
                continue
            now = datetime.now()
            try:
                if action == "at":
                    when = datetime.fromisoformat(str(value))
                    self.next_run[name] = when.replace(tzinfo=None) if when.tzinfo is None else \
                        when.astimezone().replace(tzinfo=None)
                    what = f"set to {self.next_run[name]:%H:%M}"
                elif action == "delay":
                    base = max(self.next_run.get(name, now), now)
                    self.next_run[name] = base + timedelta(minutes=float(value))
                    what = f"put back to {self.next_run[name]:%H:%M}"
                elif action == "before":
                    other = max(self.next_run.get(str(value), now), datetime(2000, 1, 1))
                    self.next_run[name] = other - timedelta(seconds=1)
                    what = f"moved before {value}"
                elif action == "after":
                    other = max(self.next_run.get(str(value), now), now)
                    self.next_run[name] = other + timedelta(seconds=1)
                    what = f"moved after {value}"
                elif action == "hold":
                    self.held.add(name)
                    what = "held (won't run until released)"
                elif action == "release":
                    self.held.discard(name)
                    what = "released"
                else:
                    continue
            except (TypeError, ValueError):
                continue
            changed = True
            self.control.say(f"queue: {name} {what}")
        if changed:
            self._save()
            self.publish()

    # --- settings -------------------------------------------------------------------------------------------

    def apply_settings(self) -> None:
        self.settings.reload_if_changed()
        bot = self.settings.section("bot")
        self.game.delay = float(bot["interaction_delay"])
        for item in [*self.tasks, *self.fillers]:
            item.settings = {**self.settings.section(f"tasks.{item.name}"),
                             "free_speedup_seconds": bot["free_speedup_seconds"]}
            for key, (section, field) in getattr(item, "borrows", {}).items():
                item.settings[key] = self.settings.section(section).get(field)

    # --- selection ------------------------------------------------------------------------------------------

    def _refresh_level(self) -> None:
        # The game's own data is exact and costs nothing: use it whenever it is known.
        known = getattr(self.game, "known_level", lambda: None)()
        if known is not None:
            self.level = known
            self._level_read_at = datetime.now()
            return
        if datetime.now() - self._level_read_at < LEVEL_REFRESH and self.level is not None:
            return
        self._busy(True)
        try:
            level = self.game.character_level()
        except NavigationError as e:
            self.control.say(str(e))
            return
        finally:
            self._busy(False)
        # A level never goes down: a lower screen reading is an OCR slip.
        if level is not None and (self.level is None or level >= self.level):
            self.level = level
            self._level_read_at = datetime.now()

    def is_allowed(self, task: Task) -> bool:
        """Enabled and the level allows it. An unknown level blocks tasks that need one."""
        return task.enabled and self._level_allows(task)

    def _level_allows(self, task: Task) -> bool:
        return task.min_level <= 1 or (self.level is not None and self.level >= task.min_level)

    def _needed(self, task: Task) -> bool:
        """A task with a `needed(game)` check (from the game's data, no screen) runs only when it says so."""
        check = getattr(task, "needed", None)
        if check is None:
            return True
        try:
            return bool(check(self.game))
        except Exception:
            return False

    def due(self, now: datetime | None = None) -> Task | None:
        now = now or datetime.now()
        ready = [t for t in self.tasks if self.is_allowed(t) and t.name not in self.held
                 and self.next_run.get(t.name, datetime.min) <= now and self._needed(t)]
        return min(ready, key=lambda t: self.next_run.get(t.name, datetime.min), default=None)

    def follow_player(self) -> None:
        """Re-plan the tasks whose timers the player changed by playing (see PLAYER_COMMAND_TASKS)."""
        commands = getattr(getattr(self.game, "socket", None), "player_commands", None)
        if not commands:
            return
        done = [c for c in list(commands) if c in PLAYER_COMMAND_TASKS]
        commands.clear()
        if not done:
            return
        names = {PLAYER_COMMAND_TASKS[c] for c in done}
        now = datetime.now()
        for task in self.tasks:
            if task.name not in names or not self.is_allowed(task):
                continue
            plan = getattr(task, "plan_from_data", None)
            planned = plan(self.game, {c for c in done if PLAYER_COMMAND_TASKS[c] == task.name}) if plan else None
            if planned is None:
                planned = now             # due: runs when the player has stopped, and reads the new timers
            if planned != self.next_run.get(task.name):
                self.next_run[task.name] = planned
                self.control.say(f"{task.name} next at {planned:%H:%M:%S} (after what you did in the game)")
        self._save()
        self.publish()

    def follow_map(self) -> None:
        """New map missions arrived (the game's own list refresh): make map_missions due now."""
        state = getattr(getattr(self.game, "socket", None), "map", None)
        if not getattr(state, "fresh", False):
            return
        state.fresh = False
        now = datetime.now()
        for task in self.tasks:
            if task.name == "map_missions" and self.is_allowed(task) and self.next_run.get(task.name, now) > now:
                self.next_run[task.name] = now
                self.control.say(f"{task.name} next at {now:%H:%M:%S} (new missions on the map)")
                self._save()
                self.publish()

    def player_idle_for(self) -> float | None:
        """Seconds since the player last did something in the game themselves, or None if never seen."""
        import time

        last = getattr(getattr(self.game, "socket", None), "last_player_action", 0.0)
        return None if not last else time.time() - last

    def quiet_for(self, span: timedelta, now: datetime | None = None) -> bool:
        """No allowed task is due within `span`."""
        limit = (now or datetime.now()) + span
        return all(self.next_run.get(t.name, datetime.min) > limit or t.name in self.held or not self._needed(t)
                   for t in self.tasks if self.is_allowed(t))

    # --- running --------------------------------------------------------------------------------------------

    def run_task(self, task: Task) -> None:
        self.current = task.name
        self.publish()
        self.control.say(f"running {task.name}")
        self._busy(True)
        paused = False
        self._acting = True
        try:
            next_time = task.run(self.game)
        except Paused:
            # Pause pressed mid-task: stop here, run it again after Resume.
            paused = True
            next_time = datetime.now()
        except Exception as e:
            fails = self.failures.get(task.name, 0) + 1
            self.failures[task.name] = fails
            next_time = datetime.now() + min(MAX_RETRY_AFTER_ERROR, RETRY_AFTER_ERROR * 2 ** (fails - 1))
            shot = self.game.save_shot(f"{task.name}-error")
            self.control.say(f"{task.name} FAILED: {e} (screenshot {shot})")
            traceback.print_exc()
        else:
            self.failures.pop(task.name, None)
        finally:
            self._acting = False
        with self._edit_lock:
            self.next_run[task.name] = next_time
        self._save()
        if paused:
            # The game is left as it is: you paused to use it.
            self.current = None
            self._busy(False)
            self.control.say(f"{task.name} stopped: paused (it runs again after Resume)")
            self.publish()
            return
        try:
            self.game.home()
        except NavigationError as e:
            self.control.say(str(e))
        self.current = None
        self._busy(False)   # (after home(): closing windows is the bot's doing too)
        self.control.say(f"{task.name} next at {next_time:%H:%M:%S}")
        self.publish()

    def run_fillers(self) -> None:
        active = [f for f in self.fillers if f.enabled]
        if not active or not self.quiet_for(FILLER_QUIET):
            return
        if self.game.screen() != "main":
            return
        self._busy(True)
        self._acting = True
        try:
            for filler in active:
                try:
                    filler.tick(self.game)
                except Exception as e:
                    self.control.say(f"{filler.name} FAILED: {e}")
        except Paused:
            self.control.say("paused between tasks: stopped at once")
        finally:
            self._acting = False
            self._busy(False)

    def run_filler_now(self, filler) -> None:
        """"Run now" for a filler (upgrades, skills): one round straight away, even when it is switched off
        for the gaps between tasks, and without waiting for its interval."""
        self._run_requested(filler.name, getattr(filler, "run_now", filler.tick))

    def run_upgrade(self, order: dict) -> None:
        """One upgrade asked for on the page, by the task that upgrades that kind of item, even when the task is
        switched off. Its own schedule stays as it is. Paused midway: the order waits for Resume."""
        task = next((t for t in self.tasks if getattr(t, "upgrades", None) == order["kind"]), None)
        if task is None or not self._level_allows(task) or \
                self._run_requested(task.name, lambda game: task.upgrade(game, order)):
            self.control.upgrade_done(order)

    def _run_requested(self, name: str, action) -> bool:
        """Do `action(game)` at once. False when Pause stopped it."""
        self.control.say(f"running {name} (requested)")
        self.current = name
        self.publish()
        self._busy(True)
        self._acting = True
        try:
            self.game.home()
            action(self.game)
            self.control.say(f"{name} done")
        except Paused:
            self.control.say(f"{name} stopped: paused")
            return False
        except Exception as e:
            self.control.say(f"{name} FAILED: {e}")
        finally:
            self._acting = False
            self.current = None
            self._busy(False)
            self.publish()
        return True

    def stuck_for(self) -> float:
        """Seconds the run has been on the same stage (0 while that isn't known yet)."""
        import time

        socket = getattr(self.game, "socket", None)
        if getattr(socket, "stage", None) is None:
            return 0.0
        return time.time() - socket.stage_since

    def _watch_progress(self) -> None:
        """A run normally moves a stage every few minutes. On one stage for half an hour, either a boss is too
        strong (the bot keeps pressing the forward arrow; nothing more to do) or the game is stuck or frozen:
        then reload it, at most once every two hours."""
        import time

        from firebot_web.tasks.fillers import stage_forward
        from firebot_web.vision import vision as v

        stuck = self.stuck_for()
        if stuck < STALL:
            self._stall_noted = False
            return
        stage = self.game.socket.stage
        img = self.game.shot()
        boss = v.recognise(img) == "main" and stage_forward(img) is not None
        if not self._stall_noted:
            self._stall_noted = True
            self.control.say(f"the run has been on stage {stage} for {int(stuck // 60)} min"
                             + (": its boss is too strong for now, the bot keeps retrying" if boss else ""))
        if boss or time.time() - self._stall_reload_at < STALL_RELOAD_GAP:
            return
        if stage is not None and stage == self._reloaded_stage:
            # A reload on this very stage already left the run where it was: it is the run's wall, not a frozen
            # game (seen 2026-12-20/21: stage 2299 and 2341 each reloaded twice, the run never moved).
            if not getattr(self, "_wall_noted", False):
                self._wall_noted = True
                self.control.say(f"stage {stage} is where this run stops: a reload didn't move it, so no more reloads")
            return
        self._wall_noted = False
        self._stall_reload_at = time.time()
        self._reloaded_stage = stage
        self._save()
        self.control.say("reloading the game to get the run moving again")
        self._busy(True)
        try:
            ok = self.game.reload_game()
        finally:
            self._busy(False)
        self.game.socket.stage_since = time.time()
        self._stall_noted = False
        self.control.say("game reloaded" if ok else "reload did not finish; will retry later")

    CRYSTALS_EVERY = 5.0

    def _watch_crystals(self) -> None:
        """While the bot waits (paused, you playing, or between tasks), glance at the game: when the Hall of
        heroes is open, its void crystal balance is the only up-to-date one. A screenshot only, never a click."""
        import time

        live = getattr(self.control, "live", None)
        if live is None or time.time() - getattr(self, "_crystals_at", 0.0) < self.CRYSTALS_EVERY:
            return
        self._crystals_at = time.time()
        from firebot_web.vision import vision as v

        try:
            quantity = v.read_void_crystals(self.game.shot())
        except Exception:     # a glance must never stop the bot
            return
        if quantity is not None:
            live.note_crystals(time.time(), quantity)

    def _watch_empowerment(self) -> None:
        """When the temple has been empowered (by the bot or by you), summarise the run that just ended.

        Every finished run in the message logs that isn't in the run list yet is summarised (runs.backfill), not
        just the one since the empowerment seen first: on 2026-12-20 you empowered two minutes after the bot
        restarted, its first sight was already the new run, and the run before it went missing until the next
        start. Done in the background: it reads the message logs."""
        last = getattr(getattr(self.game, "socket", None), "last_empowerment", None)
        if not last or (self._run_start is not None and last <= self._run_start + 1):
            return
        self._run_start = last
        self._in_background(self._summarise_runs)

    def _summarise_runs(self) -> None:
        from firebot_web.analytics import runs

        try:
            for summary in runs.backfill(bot_log=self.control.log_file):
                self.control.say(runs.headline(summary))
        except Exception as e:   # a summary must never stop the bot
            self.control.say(f"run summary failed: {e}")

    @staticmethod
    def _in_background(job) -> None:
        threading.Thread(target=job, name="runs", daemon=True).start()

    def _prune(self) -> None:
        import time

        if time.time() - self._pruned_at < PRUNE_EVERY:
            return
        self._pruned_at = time.time()
        removed = prune_logs()
        if removed:
            print(f"[bot] removed {removed} old screenshots and message logs")

    def _busy(self, busy: bool) -> None:
        socket = getattr(self.game, "socket", None)
        if socket is not None:
            if not busy:
                self.game.sleep(1.5)   # let the replies to the bot's own last clicks arrive first
            socket.bot_busy = busy

    def step(self) -> None:
        """One pass of the loop: settings, requests, then a task or the fillers, then a short wait."""
        self.apply_settings()
        self.apply_edits()
        requested = self.control.take_run_requests()
        forced = [t for t in self.tasks if t.name in requested]
        forced_fillers = [f for f in self.fillers if f.name in requested]
        if self.control.refresh_requested:
            self.control.refresh_requested = False
            self.control.say("reloading the game to refresh the data")
            self._busy(True)
            try:
                ok = self.game.reload_game()
            finally:
                self._busy(False)
            self.control.say("data refreshed" if ok else "reload did not finish; will retry later")
            return
        if self.control.paused:
            self.publish()
            self._watch_crystals()
            self.game.sleep(1)
            return
        orders = list(self.control.upgrades)
        if forced or forced_fillers or orders:
            # "Run now" is an explicit request: it runs even while the player is active.
            self._refresh_level()
            for order in orders:
                self.run_upgrade(order)
            for task in forced:
                # A task meant to run on request (the crews button) runs even while switched off.
                if self.is_allowed(task) or (getattr(task, "manual", False) and self._level_allows(task)):
                    self.run_task(task)
            for filler in forced_fillers:
                self.run_filler_now(filler)
            return
        self.follow_player()
        self.follow_map()
        idle = self.player_idle_for()
        if idle is None or idle >= PLAYER_IDLE:
            self.control.ignore_player = False      # the player stopped: "Resume now" has done its job
        waits = bool(self.settings.section("bot").get("wait_while_playing", True))
        if waits and not self.control.ignore_player and idle is not None and idle < PLAYER_IDLE:
            # You are playing: stay out of the way until you've been idle for a while.
            self.control.player_active = True
            self.publish()
            self._watch_crystals()
            self.game.sleep(5)
            return
        self.control.player_active = False
        self._refresh_level()
        task = self.due()
        if task:
            self.run_task(task)
            return
        self.run_fillers()
        self._watch_progress()
        self._watch_empowerment()
        self._prune()
        self.publish()
        wait = float(self.settings.section("bot")["scan_interval"])
        for filler in self.fillers:
            if filler.enabled and hasattr(filler, "next_in"):
                # The check interval is for tasks; fillers (upgrades, skills) have their own pace.
                wait = min(wait, max(1.0, filler.next_in()))
        self._idle_wait(wait)

    def _idle_wait(self, seconds: float) -> None:
        """Wait up to `seconds`, but wake at once for a button on the settings page (Refresh data, Run now,
        Pause) or when a task becomes due: a long check interval must not delay what the user asked for."""
        import time

        end = time.time() + seconds
        while time.time() < end:
            if self.control.refresh_requested or self.control.paused or self.control.run_now \
                    or self.control.queue_edits or self.control.upgrades:
                return
            if self.due() is not None:
                return
            self._watch_crystals()
            self.game.sleep(min(1.0, max(0.0, end - time.time())))

    def run_forever(self, should_stop=lambda: False) -> None:
        self.control.say("started (paused: press Resume to let it act)" if self.control.paused else "running")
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
                if failures >= 5 or getattr(self.game.session, "dead", False) or self.game.session.page.is_closed():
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

    STATE_RANK = {"running": 0, "due": 1, "waiting": 2, "nothing to do": 3, "held": 4, "disabled": 6}

    @classmethod
    def queue_order(cls, rows: list[dict]) -> list[dict]:
        """The order the bot will run them in: the running task, those due (earliest first, as due() picks),
        those waiting by time; then the ones that won't run by themselves."""
        def key(row):
            rank = cls.STATE_RANK.get(row["state"], 5)      # 5: locked by level
            return rank, row["next"] or ""
        return sorted(rows, key=key)

    def publish(self) -> None:
        # The level from the game's data is shown even while paused (it costs nothing to read).
        known = getattr(self.game, "known_level", lambda: None)()
        if known is not None:
            self.level = known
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
            elif task.name in self.held:
                state = "held"
            elif not self._needed(task):
                state = "nothing to do"      # the game's data says there is no work for it yet
            elif t is None or t <= now:
                state = "due"
            else:
                state = "waiting"
            rows.append({"name": task.name, "state": state,
                         "next": None if t is None or t == datetime.min else t.isoformat(timespec="seconds")})
        rows = self.queue_order(rows)
        for filler in self.fillers:
            state = "running" if filler.name == self.current else "between tasks" if filler.enabled else "disabled"
            rows.append({"name": filler.name, "state": state, "next": None, "filler": True})
        with self.control.lock:
            socket = getattr(self.game, "socket", None)
            self.control.status = {"level": self.level, "tasks": rows,
                                   "stage": getattr(socket, "stage", None),
                                   "stuck_min": int(self.stuck_for() // 60),
                                   "fillers": {f.name: f.enabled for f in self.fillers}}
