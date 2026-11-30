"""Log whether the game is still running, every few seconds, for a while.

Run it, then let the screen go dark / lock the screen, come back, and read the log: frames per second and
picture change should stay above 0 the whole time if the game kept running.

Usage:
  .venv/bin/python tools/liveness.py [minutes]       (default 5)
Output: logs/liveness.log (also printed)
"""

import sys
import time
from datetime import datetime
from pathlib import Path

import cv2
import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from firebot_web.browser.session import open_game  # noqa: E402
from firebot_web.config import ROOT, load_browser_config  # noqa: E402

INTERVAL = 10


def main() -> None:
    minutes = float(sys.argv[1]) if len(sys.argv) > 1 else 5
    log_path = ROOT / "logs" / "liveness.log"
    log_path.parent.mkdir(exist_ok=True)
    with open_game(load_browser_config()) as s, log_path.open("a", buffering=1) as log:
        if s.find_canvas() is None:
            sys.exit("No game canvas.")
        end = time.time() + minutes * 60
        raf, img = s.raf_count(), s.screenshot()
        while time.time() < end:
            s.page.wait_for_timeout(INTERVAL * 1000)
            raf2, img2 = s.raf_count(), s.screenshot()
            fps = None if raf is None or raf2 is None else (raf2 - raf) / INTERVAL
            change = float(np.mean(cv2.absdiff(img, img2))) if img.shape == img2.shape else -1
            line = f"{datetime.now():%H:%M:%S} fps={fps} change={change:.1f} {'ALIVE' if (fps or 0) > 1 else 'FROZEN'}"
            print(line, flush=True)
            log.write(line + "\n")
            raf, img = raf2, img2


if __name__ == "__main__":
    main()
