"""The desktop app: one window with the settings page; the bot runs while the window is open.

Double-clicking the packaged app runs this. The window is a native one (WebKit on macOS, WebView2 on
Windows) showing the same page as the command-line version; the bot itself runs in a background thread.
"""

from __future__ import annotations

import socket
import threading

import webview

from firebot_web.bot import BotRunner
from firebot_web.runtime import AlreadyRunning, keep_awake, single_instance
from firebot_web.config import ROOT
from firebot_web.scheduler import Control
from firebot_web.settings import Settings
from firebot_web.ui import server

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

    keep_awake()
    settings, control = Settings(), Control(log_file=ROOT / "logs" / "bot.log",
                                          pause_file=ROOT / "data" / "paused")
    port = _free_port(int(settings.section("bot")["ui_port"]))
    server.start(settings, control, port)

    runner = BotRunner(settings, control)
    threading.Thread(target=runner.run, name="bot", daemon=True).start()

    window = webview.create_window(TITLE, f"http://127.0.0.1:{port}/", width=1120, height=860,
                                   min_size=(420, 500))
    window.events.closed += runner.stop.set   # closing the window stops the bot; Chrome keeps running
    webview.start()
    runner.stop.set()


if __name__ == "__main__":
    main()
