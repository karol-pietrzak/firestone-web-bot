"""Open the bot's Chrome on the game page, with nothing attached to it.

Use this to log in on Armor Games (captcha included) as a normal user. Chrome stays open after this script
ends; the bot attaches to it later.

Usage:
  .venv/bin/python tools/start_chrome.py
"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from firebot_web.browser.chrome import start_chrome  # noqa: E402
from firebot_web.config import load_browser_config  # noqa: E402

cfg = load_browser_config()
if start_chrome(cfg):
    print(f"Chrome started with profile {cfg.profile_dir}.")
else:
    print(f"The bot's Chrome is already running (port {cfg.debug_port}).")
print("Log in on Armor Games and start the game in that window, then run tools/spike.py.")
