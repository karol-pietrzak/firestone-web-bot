"""Manual driving of the game through the bot's connection (no reload, real mouse untouched).

Actions run in order in one session; the final screenshot is saved to spike_out/drive/<name>.png.

  .venv/bin/python tools/drive.py [home] [click X Y]... [hold X Y SECONDS] [wait SECONDS] [shot NAME]

  home            close windows until the main screen shows
  click X Y       click game point (1280x720 coordinates)
  hold X Y S      press and hold
  wait S          wait S seconds
  shot NAME       name of the screenshot saved at the end (default "last")
"""

import sys
from pathlib import Path

import cv2

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from firebot_web.browser.session import open_game  # noqa: E402
from firebot_web.config import ROOT, load_browser_config  # noqa: E402
from firebot_web.game import Game  # noqa: E402
from firebot_web.net.socket import GameSocket  # noqa: E402
from firebot_web.vision import vision as v  # noqa: E402

OUT = ROOT / "spike_out" / "drive"


def main() -> None:
    args = sys.argv[1:]
    OUT.mkdir(parents=True, exist_ok=True)
    name = "last"
    with open_game(load_browser_config()) as s:
        if s.find_canvas() is None:
            raise SystemExit("No game canvas.")
        game = Game(s, GameSocket(s))
        i = 0
        while i < len(args):
            cmd = args[i]
            if cmd == "home":
                game.home()
                i += 1
            elif cmd == "click":
                game.click((int(args[i + 1]), int(args[i + 2])), wait=1.5)
                i += 3
            elif cmd == "hold":
                sx, sy = game._scale()
                s.hold(int(args[i + 1]) * sx, int(args[i + 2]) * sy, float(args[i + 3]))
                game.sleep(1)
                i += 4
            elif cmd == "wait":
                game.sleep(float(args[i + 1]))
                i += 2
            elif cmd == "shot":
                name = args[i + 1]
                i += 2
            else:
                raise SystemExit(f"Unknown action {cmd}")
        img = game.shot()
        path = OUT / f"{name}.png"
        cv2.imwrite(str(path), img)
        print(path, "screen:", v.recognise(img))


if __name__ == "__main__":
    main()
