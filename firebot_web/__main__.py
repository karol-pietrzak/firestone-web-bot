"""Run the bot from the command line (the app is firebot_web.app).

  python -m firebot_web                 start: settings page + all enabled tasks, until stopped
  python -m firebot_web TASK [...]      run the named task(s) once now, then exit (for testing)
  python -m firebot_web --no-browser    don't open the settings page in the browser on start
"""

from __future__ import annotations

import sys
import webbrowser

from firebot_web.bot import BotRunner, make_tasks
from firebot_web.browser.session import open_game
from firebot_web.config import load_browser_config
from firebot_web.game import Game
from firebot_web.net.socket import GameSocket
from firebot_web.runtime import AlreadyRunning, keep_awake, screen_wanted, single_instance
from firebot_web.config import ROOT
from firebot_web.scheduler import Control, Scheduler
from firebot_web.settings import Settings
from firebot_web.ui import server
from firebot_web.updater import Updater


def run_once(names: list[str], settings: Settings, control: Control) -> None:
    tasks, fillers = make_tasks()
    known = {t.name: t for t in tasks}
    unknown = [n for n in names if n not in known]
    if unknown:
        sys.exit(f"Unknown task(s) {', '.join(unknown)}. Known: {', '.join(known)}")
    with open_game(load_browser_config()) as session:
        if session.find_canvas() is None:
            sys.exit("Game canvas not found. Is the game running in the bot's Chrome?")
        scheduler = Scheduler(Game(session, GameSocket(session)), tasks, settings, control, fillers)
        scheduler.apply_settings()
        for name in names:
            scheduler.run_task(known[name])


def main() -> None:
    args = [a for a in sys.argv[1:] if not a.startswith("--")]
    try:
        lock = single_instance()  # noqa: F841 - kept open on purpose until the process exits
    except AlreadyRunning:
        sys.exit("The bot is already running (another copy holds data/bot.lock). Stop it first.")
    settings, control = Settings(), Control(log_file=ROOT / "logs" / "bot.log",
                                          pause_file=ROOT / "data" / "paused")
    keep_awake(screen=lambda: screen_wanted(settings, control))

    if args:
        run_once(args, settings, control)
        return

    port = int(settings.section("bot")["ui_port"])
    try:
        server.start(settings, control, port, Updater(
            enabled=lambda: bool(settings.section("bot").get("check_updates", True))).start_checks())
    except OSError:
        sys.exit(f"Port {port} is already in use. Change 'ui_port' in config.yaml.")
    url = f"http://127.0.0.1:{port}/"
    control.say(f"settings page: {url}")
    if "--no-browser" not in sys.argv:
        webbrowser.open(url)
    runner = BotRunner(settings, control)
    try:
        runner.run()
    except KeyboardInterrupt:
        print("\nStopped. Chrome and the game keep running.")


if __name__ == "__main__":
    main()
