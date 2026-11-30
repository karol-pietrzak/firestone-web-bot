"""Start the user's real Google Chrome as a normal app the bot can later attach to.

Chrome is launched without any automation switches, so logging in (captcha included) is an ordinary human
session. The bot only attaches afterwards, through the local DevTools port. Chrome is started in its own
process session so it keeps running — and stays logged in — when the bot stops.
"""

from __future__ import annotations

import socket
import subprocess
import time

from firebot_web.browser.flags import BACKGROUND_FLAGS
from firebot_web.config import BrowserConfig


def port_open(port: int) -> bool:
    with socket.socket() as s:
        s.settimeout(0.3)
        return s.connect_ex(("127.0.0.1", port)) == 0


def start_chrome(cfg: BrowserConfig, url: str | None = None) -> bool:
    """Launch Chrome if it isn't already listening. Returns True if it was started now."""
    if port_open(cfg.debug_port):
        return False

    cfg.profile_dir.mkdir(parents=True, exist_ok=True)
    args = [
        cfg.chrome_path,
        # A separate profile is required: Chrome refuses the DevTools port on your everyday profile, and it
        # keeps the bot's cookies away from your personal browsing.
        f"--user-data-dir={cfg.profile_dir}",
        f"--remote-debugging-port={cfg.debug_port}",
        "--remote-debugging-address=127.0.0.1",
        f"--window-size={cfg.window_width},{cfg.window_height}",
        "--no-first-run",
        "--no-default-browser-check",
        *BACKGROUND_FLAGS,
        url or cfg.game_url,
    ]
    subprocess.Popen(args, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, start_new_session=True)

    deadline = time.time() + 30
    while time.time() < deadline:
        if port_open(cfg.debug_port):
            return True
        time.sleep(0.5)
    raise RuntimeError(f"Chrome did not open its DevTools port {cfg.debug_port} within 30s.")
