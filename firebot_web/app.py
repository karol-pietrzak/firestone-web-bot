"""The desktop app: one window with the settings page; the bot runs while the window is open.

Double-clicking the packaged app runs this. The window is a native one (WebKit on macOS, WebView2 on
Windows) showing the same page as the command-line version; the bot itself runs in a background thread.
"""

from __future__ import annotations

import logging
import os
import socket
import threading

import webview

from firebot_web.bot import BotRunner
from firebot_web.runtime import AlreadyRunning, keep_awake, screen_wanted, single_instance
from firebot_web.config import ROOT
from firebot_web.scheduler import Control
from firebot_web.settings import Settings
from firebot_web.ui import server
from firebot_web.updater import Updater

TITLE = "Firestone Bot"


def _free_port(preferred: int) -> int:
    for port in (preferred, *range(preferred + 1, preferred + 20)):
        with socket.socket() as s:
            if s.connect_ex(("127.0.0.1", port)) != 0:
                return port
    raise OSError("no free port for the settings page")


def main() -> None:
    try:
        lock = single_instance()  # noqa: F841 - held until the app quits
    except AlreadyRunning:
        webview.create_window(TITLE, html="<body style='font:15px -apple-system,sans-serif;padding:24px'>"
                                          "<h3>Firestone Bot is already running.</h3>"
                                          "<p>Close this window and use the one that is already open.</p></body>",
                              width=460, height=200)
        webview.start()
        return

    settings, control = Settings(), Control(log_file=ROOT / "logs" / "bot.log",
                                          pause_file=ROOT / "data" / "paused")
    keep_awake(screen=lambda: screen_wanted(settings, control))
    port = _free_port(int(settings.section("bot")["ui_port"]))
    runner = BotRunner(settings, control)
    bot = threading.Thread(target=runner.run, name="bot", daemon=True)
    # Installing an update quits the app: the current task may finish first (up to a minute).
    updater = Updater(enabled=lambda: bool(settings.section("bot").get("check_updates", True)),
                      quit_app=lambda: _quit(runner, bot, wait=60), say=control.say).start_checks()
    server.start(settings, control, port, updater)
    bot.start()

    window = webview.create_window(TITLE, f"http://127.0.0.1:{port}/", width=1120, height=860,
                                   min_size=(420, 500))
    window.events.closing += lambda: _quit(runner, bot)   # the window closed or the app quit (Cmd-Q, Dock)
    webview.start()
    _quit(runner, bot)


def _quit(runner: BotRunner, bot: threading.Thread, wait: float = 3) -> None:
    """Stop the bot and end the process at once; Chrome keeps running.

    A normal exit runs the C++ libraries' cleanup (OpenCV, OpenSSL) while the bot thread may still be inside
    OpenCV, which aborts the app with a crash report (seen 2026-12-09). os._exit skips that cleanup."""
    runner.stop.set()
    bot.join(timeout=wait)
    logging.shutdown()
    os._exit(0)


if __name__ == "__main__":
    main()
