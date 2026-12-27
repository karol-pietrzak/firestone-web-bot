"""Builds the bot and keeps it connected to the game. Shared by the command line and the app.

The runner never gives up: when Chrome isn't open, the player isn't logged in, or the connection drops, it
reports that on the settings page and tries again a few seconds later.
"""

from __future__ import annotations

import json
import threading
import time
import traceback

from firebot_web.analytics import crews
from firebot_web.analytics.live import Live
from firebot_web.analytics.snapshot import SnapshotStore
from firebot_web.net.protocol import Message
from firebot_web.browser.chrome import port_open, start_chrome
from firebot_web.browser.session import open_game
from firebot_web.config import load_browser_config
from firebot_web.game import Game
from firebot_web.net.socket import GameSocket, stage_in_data, visual_level
from firebot_web.scheduler import Control, Scheduler
from firebot_web.settings import Settings
from firebot_web.tasks.fillers import AutoSkill, AutoUpgrade
from firebot_web.tasks.map_missions import MapMissions
from firebot_web.tasks.more import (Alchemist, DailyRewards, Expeditions, FirestoneResearch, FreePickaxes,
                                    OracleRituals)
from firebot_web.tasks.rewards import BattlePass, EventPrizes, Quests
from firebot_web.tasks.simple import EngineerTools, GuardianTraining, WarfrontLoot
from firebot_web.tasks.temple import Temple
from firebot_web.tasks.chests import OpenChests
from firebot_web.tasks.crystal import ArcaneCrystal
from firebot_web.tasks.warfront import WarCampaign, WarMachineMissions
from firebot_web.tasks.jewels import EnchantJewels
from firebot_web.tasks.war_crews import WarMachineCrews
from firebot_web.tasks.guardian_switch import GuardianSwitch
from firebot_web.tasks.collection import Collection
from firebot_web.tasks.chaos_rift import ChaosRift
from firebot_web.tasks.tavern import ScarabPlay, ScarabToken, TavernBeer
from firebot_web.tasks.level_xp import LevelXP

TASK_TYPES = [Collection, MapMissions, DailyRewards, EngineerTools, WarfrontLoot, WarMachineMissions, WarCampaign, WarMachineCrews, EnchantJewels, GuardianTraining, GuardianSwitch,
              Expeditions,
              FreePickaxes, ArcaneCrystal, TavernBeer, ScarabToken, ScarabPlay, ChaosRift, FirestoneResearch, Alchemist, OracleRituals, Quests, BattlePass, EventPrizes, OpenChests,
              Temple, LevelXP]
FILLER_TYPES = [AutoUpgrade, AutoSkill]
RETRY_SECONDS = 5
# A game page that loads for this long without showing the game is stuck (normally it starts within a minute).
STUCK_LOADING_SECONDS = 180
FRESH_FILES_EVERY = 30 * 60
# The game sends something every half a minute or so; this long without a message means the connection to
# Chrome is stuck (the bot then hangs in a call that never returns), so it is cut and made again.
SILENT_SECONDS = 10 * 60
WATCH_EVERY = 30


def watch_messages(socket, done: threading.Event, on_silent, silent: float = SILENT_SECONDS,
                   every: float = WATCH_EVERY, clock=time.time) -> None:
    """Until `done` is set, call `on_silent(seconds)` once if no game message has been seen for `silent`."""
    while not done.wait(every):
        quiet = clock() - socket.last_frame
        if quiet >= silent:
            on_silent(quiet)
            return


def make_tasks():
    return [t() for t in TASK_TYPES], [f({}) for f in FILLER_TYPES]


class BotRunner:
    def __init__(self, settings: Settings, control: Control):
        self.settings = settings
        self.control = control
        self.tasks, self.fillers = make_tasks()
        self.stop = threading.Event()
        self.snapshot = SnapshotStore()
        self.live = Live()
        control.open_game = self.open_game
        control.snapshot = self.snapshot
        control.live = self.live

    CREW_INPUTS = {"SetHeroesReply", "LoadWarfrontReply", "ChangeWarMachinesFormation", "EnchantJewelReply",
                   "StartCampaignBattleReply"}
    _crew_said: str | None = None

    def _crew_advice(self, msg) -> None:
        """When the heroes' jewels or the war machine crews change, say if better crews exist (once each)."""
        if msg.name not in self.CREW_INPUTS:
            return
        try:
            order = self.settings.section("tasks.war_machine_crews").get("machine_order")
            line = crews.summary(crews.from_store(self.snapshot, order))
        except Exception as e:   # advice only: never let it break the message listener
            line = f"[crews] could not work out the crews: {e}"
        if line and line != self._crew_said:
            self.control.say(line)
        self._crew_said = line

    def open_game(self) -> None:
        """Start the bot's Chrome on the game page (the "Open game" button). Nothing is attached yet, so
        logging in and the captcha work as in a normal browser."""
        cfg = load_browser_config()
        if start_chrome(cfg):
            self.control.say("opened the game in Chrome: log in and start the game")
        else:
            self.control.say("Chrome is already open")

    def _backfill_runs(self) -> None:
        """Summarise the runs already in the message logs (a quiet background job at startup)."""
        from firebot_web.analytics import runs

        try:
            new = runs.backfill(bot_log=self.control.log_file)
            if new:
                self.control.say(f"summarised {len(new)} earlier run(s) from the logs (see Runs)")
        except Exception as e:
            self.control.say(f"run summaries from the logs failed: {e}")
        try:   # how fast the late guardians climbed, for the guardian switch
            from firebot_web.analytics import stage_pace
            stage_pace.backfill(runs.LOG_DIR)
        except Exception as e:
            self.control.say(f"learning the guardians' pace from the logs failed: {e}")
        try:   # the current run's levels and gear changes, for the Analytics tab
            import time
            from datetime import datetime
            done = runs.load()
            since = datetime.fromisoformat(done[-1]["end"]).timestamp() if done else time.time() - 12 * 3600
            self.live.backfill(runs.LOG_DIR, max(since, time.time() - 24 * 3600))
        except Exception as e:
            self.control.say(f"reading this run's progress from the logs failed: {e}")

    def run(self) -> None:
        threading.Thread(target=self._backfill_runs, name="runs", daemon=True).start()
        last_state = None
        while not self.stop.is_set():
            cfg = load_browser_config()
            if not port_open(cfg.debug_port):
                state = "no_chrome"
            else:
                try:
                    state = self._session(cfg)
                except Exception as e:
                    state = "lost"
                    self.control.say(f"connection problem: {type(e).__name__}: {e}")
                    traceback.print_exc()
            if state != last_state:
                self.control.set_connection(state)
                last_state = state
            self.stop.wait(RETRY_SECONDS)

    def _session(self, cfg) -> str:
        """One connection to Chrome. Returns why it ended."""
        with open_game(cfg, launch=False) as session:
            if session.find_canvas() is None:
                if session.press_play():
                    self.control.say("pressed Play game on the Armor Games page")
                elif self._stuck_loading(session):
                    self.control.say("the game did not start: reloading it with fresh game files")
                    session.reload_with_fresh_files()
                return "no_game"
            self.control.set_connection("connected")
            self.control.say("connected to the game")
            socket = GameSocket(session)
            socket.subscribe(self.snapshot.on_message)
            socket.subscribe(self.live.on_message)
            socket.subscribe(self._crew_advice)        # after the snapshot: it reads the updated data
            # Until the game sends its own data again, the last saved snapshot knows the level.
            socket.character_level = visual_level(json.dumps(self.snapshot.get("CharacterLoad") or []))
            socket.stage = stage_in_data(self.snapshot.get("CharacterLoad"))
            # What the player owns (beasts, artifacts, heroes), until the game sends it again.
            for name in ("SetHeroesReply", "LoadScarabGameReply", "TavernLoadReply"):
                entry = self.snapshot.messages.get(name)
                if entry:
                    socket.collection.on_message(Message(entry.get("t", 0.0), True, name, "", entry["data"]))
            game = Game(session, socket)
            game.snapshot = self.snapshot      # the crew task reads the crew advice from it
            scheduler = Scheduler(game, self.tasks, self.settings, self.control, self.fillers)
            done = threading.Event()

            def cut(quiet: float) -> None:
                minutes = round(quiet / 60)
                self.control.say(f"no message from the game for {minutes} min: reconnecting to it")
                session.cut_connection()

            threading.Thread(target=watch_messages, args=(socket, done, cut), name="watchdog", daemon=True).start()
            try:
                scheduler.run_forever(should_stop=self.stop.is_set)
            finally:
                done.set()
            return "stopped"

    _fresh_files_at = 0.0

    def _stuck_loading(self, session) -> bool:
        """The page has loaded for minutes without showing the game, and no fresh-files reload was tried lately.
        (A game updated in place can crash on old cached files; see GameSession.reload_with_fresh_files.)"""
        if time.time() - self._fresh_files_at < FRESH_FILES_EVERY or session.page_age() < STUCK_LOADING_SECONDS:
            return False
        self._fresh_files_at = time.time()
        return True

    def wait_until_stopped(self) -> None:
        while not self.stop.is_set():
            time.sleep(0.5)
