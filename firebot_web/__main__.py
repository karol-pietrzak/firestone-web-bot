"""Run the bot.

  python -m firebot_web                 start: settings page + all enabled tasks, until stopped
  python -m firebot_web TASK [...]      run the named task(s) once now, then exit (for testing)
  python -m firebot_web --no-browser    don't open the settings page in the browser on start
"""

from __future__ import annotations

import os
import subprocess
import sys
import webbrowser

from firebot_web.browser.session import open_game
from firebot_web.config import ROOT, load_browser_config
from firebot_web.game import Game
from firebot_web.net.socket import GameSocket
from firebot_web.scheduler import Control, Scheduler
from firebot_web.settings import Settings
from firebot_web.tasks.fillers import AutoSkill, AutoUpgrade
from firebot_web.tasks.map_missions import MapMissions
from firebot_web.tasks.more import (Alchemist, DailyRewards, Expeditions, FirestoneResearch, FreePickaxes,
                                    OracleRituals)
from firebot_web.tasks.simple import EngineerTools, GuardianTraining, WarfrontLoot
from firebot_web.ui import server

TASK_TYPES = [MapMissions, DailyRewards, EngineerTools, WarfrontLoot, GuardianTraining, Expeditions,
              FreePickaxes, FirestoneResearch, Alchemist, OracleRituals]
FILLER_TYPES = [AutoUpgrade, AutoSkill]


def keep_mac_awake() -> None:
    """Stop macOS from idle-sleeping while the bot runs (the display may still turn off).

    `caffeinate -i -w PID` ends by itself when this process exits. A closed laptop lid still sleeps
    the Mac unless it runs on power with an external display.
    """
    if sys.platform == "darwin":
        subprocess.Popen(["caffeinate", "-i", "-w", str(os.getpid())])


def single_instance():
    """Hold an exclusive lock for as long as this process lives: two bots clicking the same game would
    fight each other, so a second copy refuses to start. The OS releases the lock when the process ends,
    however it ends."""
    path = ROOT / "data" / "bot.lock"
    path.parent.mkdir(exist_ok=True)
    handle = path.open("a+")  # not "w": that would empty a running copy's file before the lock check
    try:
        if sys.platform == "win32":
            import msvcrt
            msvcrt.locking(handle.fileno(), msvcrt.LK_NBLCK, 1)
        else:
            import fcntl
            fcntl.flock(handle, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except OSError:
        sys.exit("The bot is already running (another copy holds data/bot.lock). Stop it first.")
    handle.seek(0)
    handle.truncate()
    handle.write(str(os.getpid()))
    handle.flush()
    return handle


def main() -> None:
    args = [a for a in sys.argv[1:] if not a.startswith("--")]
    lock = single_instance()  # noqa: F841 - kept open on purpose until the process exits
    keep_mac_awake()
    settings = Settings()
    control = Control()
    tasks = [t() for t in TASK_TYPES]
    fillers = [f({}) for f in FILLER_TYPES]

    with open_game(load_browser_config()) as session:
        if session.find_canvas() is None:
            sys.exit("Game canvas not found. Is the game running in the bot's Chrome?")
        game = Game(session, GameSocket(session))
        scheduler = Scheduler(game, tasks, settings, control, fillers)
        scheduler.apply_settings()

        if args:
            known = {t.name: t for t in tasks}
            for name in args:
                if name not in known:
                    sys.exit(f"Unknown task '{name}'. Known: {', '.join(known)}")
                scheduler.run_task(known[name])
            return

        port = int(settings.section("bot")["ui_port"])
        try:
            server.start(settings, control, port)
        except OSError:
            # Most likely a second copy of the bot: two bots clicking one game would fight each other.
            sys.exit(f"Port {port} is already in use. Is the bot already running? "
                     f"(Open http://127.0.0.1:{port}/ or change 'Settings page port'.)")
        url = f"http://127.0.0.1:{port}/"
        control.say(f"settings page: {url}")
        if "--no-browser" not in sys.argv:
            webbrowser.open(url)
        try:
            scheduler.run_forever()
        except KeyboardInterrupt:
            print("\nStopped. Chrome and the game keep running.")


if __name__ == "__main__":
    main()
