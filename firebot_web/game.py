"""Moving around the game: screenshots, clicks, screen recognition, navigation and recovery.

Coordinates are always in the game's 1280x720 space; the canvas is scaled to that if the window differs.
"""

from __future__ import annotations

import time
from datetime import datetime

import cv2
import numpy as np

from firebot_web.browser.session import GameSession
from firebot_web.config import ROOT
from firebot_web.net.socket import GameSocket
from firebot_web.vision import vision as v

SHOTS = ROOT / "logs" / "shots"

# How to reach each screen from the main battle screen: (screen we must be on, point to click).
ROUTES: dict[str, list[tuple[str, tuple[int, int]]]] = {
    "town": [("main", (1238, 115))],
    "map": [("main", (1238, 205))],
    "store": [("main", (1238, 380))],
    "library": [("main", (1238, 115)), ("town", (180, 430))],
    "magic_quarter": [("main", (1238, 115)), ("town", (410, 190))],
    "alchemist": [("main", (1238, 115)), ("town", (300, 545))],
    "oracle": [("main", (1238, 115)), ("town", (685, 650))],
    "engineer": [("main", (1238, 115)), ("town", (858, 560)), ("engineer_menu", (383, 360))],
    "guild": [("main", (1238, 115)), ("town", (1005, 100))],
    "expeditions": [("main", (1238, 115)), ("town", (1005, 100)), ("guild", (160, 260))],
    "temple": [("main", (1238, 115)), ("town", (635, 150))],
    "guild_market": [("main", (1238, 115)), ("town", (1005, 100)), ("guild", (410, 160))],
    "arcane_crystal": [("main", (1238, 115)), ("town", (1005, 100)), ("guild", (1112, 560))],
    "warfront": [("main", (1238, 205)), ("map", (1225, 405))],
    "chaos_rift": [("main", (1238, 115)), ("town", (1005, 100)), ("guild", (945, 400))],
    "tavern": [("main", (1238, 115)), ("town", (470, 620)), ("tavern_menu", (505, 360))],
    "scarab": [("main", (1238, 115)), ("town", (470, 620)), ("tavern_menu", (773, 360))],
    "bag_chests": [("main", (948, 555))],
    "beasts": [("main", (1238, 115)), ("town", (470, 620)), ("tavern_menu", (773, 360)), ("scarab", (1205, 270))],
    "artifacts": [("main", (1238, 115)), ("town", (470, 620)), ("tavern_menu", (505, 360)), ("tavern", (1205, 230))],
    "hall_of_heroes": [("main", (1238, 115)), ("town", (620, 310))],
    "profile": [("main", (55, 50))],          # the avatar: the character window, "My heroes" on its first tab   # the Bag button, above "Bag" in the bottom right
}

# A screen that can open in place of the target, and the click that turns it into the target. The library
# reopens on whichever tab was used last: Meteorite research instead of Firestone research.
DETOURS: dict[tuple[str, str], tuple[int, int]] = {
    ("library", "meteorite"): (1207, 420),   # "Firestone" tab on the right
    ("bag_chests", "bag"): (975, 200),       # the bag reopens on its last tab: the chest tab on its left
}

# The game's own hotkeys (Settings > Hotkeys) open these screens from the main screen in one key press:
# faster and steadier than clicking through the town. The clicked ROUTES stay as the fallback.
HOTKEYS: dict[str, str] = {
    "town": "t", "map": "m", "library": "l", "alchemist": "a", "temple": "e",
    "magic_quarter": "g", "oracle": "o", "bag_chests": "b",
}

LEVEL_RECT = (52, 76, 102, 98)         # character level under the avatar, main screen
POPUP_AREA = (200, 100, 1080, 700)
NEW_HERO_BANNER = (640, 100)     # where centred popups put their buttons


class NavigationError(RuntimeError):
    pass


class Paused(BaseException):
    """Raised at the bot's next click or wait once you press Pause in the middle of a task: the task stops there
    instead of finishing. A BaseException, so a task's own `except Exception` can't swallow it."""


class Game:
    def __init__(self, session: GameSession, socket: GameSocket, interaction_delay: float = 1.0):
        self.session = session
        self.socket = socket
        self.delay = interaction_delay
        self._reloading = False
        self.say = print   # the scheduler points this at the activity log
        self.interrupt = lambda: False   # the scheduler: True once a running task must stop (Pause pressed)

    # --- primitives ------------------------------------------------------------------------------

    def _scale(self) -> tuple[float, float]:
        c = self.session.canvas
        return c.width / v.GAME_SIZE[0], c.height / v.GAME_SIZE[1]

    def shot(self) -> np.ndarray:
        img = self.session.screenshot()
        if (img.shape[1], img.shape[0]) != v.GAME_SIZE:
            img = cv2.resize(img, v.GAME_SIZE, interpolation=cv2.INTER_AREA)
        return img

    def _check(self) -> None:
        if self.interrupt():
            raise Paused()

    def click(self, point: tuple[int, int], wait: float | None = None) -> None:
        self._check()
        sx, sy = self._scale()
        self.session.click(point[0] * sx, point[1] * sy)
        self.sleep(self.delay if wait is None else wait)

    def hover(self, point: tuple[int, int], wait: float = 0.3) -> None:
        """Move the mouse there without clicking: the game highlights the card under it, which can spoil a match."""
        self._check()
        sx, sy = self._scale()
        self.session.hover(point[0] * sx, point[1] * sy)
        self.sleep(wait)

    def drag(self, start: tuple[int, int], end: tuple[int, int], wait: float = 0.8) -> None:
        self._check()
        sx, sy = self._scale()
        self.session.drag((start[0] * sx, start[1] * sy), (end[0] * sx, end[1] * sy))
        self.sleep(wait)

    def sleep(self, seconds: float) -> None:
        """Wait while still processing browser events (socket messages arrive during waits)."""
        self._check()
        self.session.page.wait_for_timeout(seconds * 1000)

    def screen(self) -> str | None:
        return v.recognise(self.shot())

    def save_shot(self, label: str, img: np.ndarray | None = None) -> str:
        """Keep a screenshot for later; never raises (it is called while handling other errors)."""
        try:
            SHOTS.mkdir(parents=True, exist_ok=True)
            path = SHOTS / f"{datetime.now():%Y%m%d-%H%M%S}-{label}.png"
            cv2.imwrite(str(path), self.shot() if img is None else img)
            return str(path)
        except Exception as e:
            return f"(no screenshot: {e})"

    def wait_for(self, screen: str, timeout: float = 6.0) -> bool:
        end = time.time() + timeout
        while time.time() < end:
            if self.screen() == screen:
                return True
            self.sleep(0.4)
        return False

    def wait_for_message(self, name: str, since: float, timeout: float = 4.0):
        end = time.time() + timeout
        while time.time() < end:
            msg = self.socket.seen_since(since, name)
            if msg:
                return msg
            self.sleep(0.25)
        return None

    # --- navigation ------------------------------------------------------------------------------

    def home(self, attempts: int = 10, quiet: bool = False) -> None:
        """Close windows until the main battle screen shows. Raises if it can't get there."""
        self.report_weak_screens()
        for _ in range(attempts):
            img = self.shot()
            if v.recognise(img) == "main":
                return
            if not self._reloading and v.has(img, "restart_needed"):
                getattr(self, "say", print)("[game] the game asks for a restart: reloading the page")
                self.reload_game()
                continue
            if v.has(img, "new_hero"):
                self.click(NEW_HERO_BANNER, wait=2.0)   # the banner itself: nothing under it to press
                continue
            x = v.find_close_button(img)
            if x:
                self.click(x)
                continue
            # Popups without an X (offline progress, rewards) have a green Claim / Okay. Green is the
            # game's colour for free actions, so taking it is safe.
            green = v.find_green_buttons(img, POPUP_AREA)
            if green:
                self.click(green[0], wait=2.0)
                continue
            self.session.page.keyboard.press("Escape")
            self.sleep(self.delay)
        img = self.shot()
        path = "not kept" if quiet else self.save_shot("lost", img)
        screen, score = v.nearest(img)
        raise NavigationError(f"Could not get back to the main screen (closest: {screen} {score:.3f}; "
                              f"screenshot {path}).")

    WEAK_EVERY = 24 * 3600      # one warning a day per screen

    def report_weak_screens(self) -> None:
        """Warn when a screen was recognised only just: the game's look is drifting away from the bot's
        reference picture, and that screen will soon not be recognised at all."""
        said = self.__dict__.setdefault("_weak_said", {})
        for screen, (score, img) in v.take_weak().items():
            if time.time() - said.get(screen, 0) < self.WEAK_EVERY:
                continue
            said[screen] = time.time()
            getattr(self, "say", print)(
                f"[vision] the {screen} screen was recognised at only {score:.3f} (it needs {v.MATCH_THRESHOLD}): "
                f"the game may have changed how it looks; please report it (screenshot "
                f"{self.save_shot(f'weak-{screen}', img)})")

    def press(self, key: str) -> None:
        self._check()
        self.session.page.keyboard.press(key)

    def back_to(self, screen: str, attempts: int = 5) -> bool:
        """Close popups until `screen` shows again (e.g. back to the map after a preview)."""
        for _ in range(attempts):
            img = self.shot()
            if v.recognise(img) == screen:
                return True
            x = v.find_close_button(img)
            if not x:
                return False
            self.click(x)
        return self.screen() == screen

    def go(self, target: str) -> np.ndarray:
        """Navigate from anywhere to `target`; returns its screenshot."""
        self.home()
        route = ROUTES[target]
        if target in HOTKEYS and self._hotkey(target):
            route = []
        else:
            # Jump by hotkey to the furthest screen on the way that has one (the town, the map), then click.
            for i in range(len(route) - 1, 0, -1):
                if route[i][0] in HOTKEYS and self._hotkey(route[i][0]):
                    route = route[i:]
                    break
        for expected, point in route:
            # A screen can take a few seconds to open while the game is busy; check once more after the wait
            # (the town showed just after it on 2026-12-09: "expected 'town' ... saw 'town'").
            if not self.wait_for(expected, timeout=6) and (seen := self.screen()) != expected:
                raise NavigationError(f"Expected screen '{expected}' on the way to '{target}', "
                                      f"saw '{seen}' ({self.save_shot('route')}).")
            self.click(point)
        if not self._arrive(target, timeout=8):
            raise NavigationError(f"Screen '{target}' did not open ({self.save_shot('route')}).")
        self.sleep(0.5)  # let opening animations settle before reading the screen
        return self.shot()

    def _hotkey(self, screen: str) -> bool:
        """Open `screen` with its hotkey from the main screen; on failure, back to the main screen."""
        self.session.page.keyboard.press(HOTKEYS[screen])
        if self._arrive(screen, timeout=5):
            return True
        self.home()
        return False

    def _arrive(self, target: str, timeout: float) -> bool:
        """Wait for `target`, turning a known detour (the library's other tab) into it on the way."""
        end = time.time() + timeout
        while True:
            seen = self.screen()
            if seen == target:
                return True
            if time.time() >= end:
                return False
            if (target, seen) in DETOURS:
                self.click(DETOURS[(target, seen)], wait=1.5)
            else:
                self.sleep(0.4)

    def reload_game(self, timeout: float = 120) -> bool:
        """Reload the game page (the server then sends a fresh full snapshot), press Armor Games' Play
        button, wait for the game, and clear the popups shown on entry (offline progress...)."""
        self._reloading = True
        try:
            return self._reload_game(timeout)
        finally:
            self._reloading = False

    def _reload_game(self, timeout: float) -> bool:
        self.session.page.reload(wait_until="domcontentloaded")
        self.session._canvas = None
        end = time.time() + timeout
        while time.time() < end:
            self.sleep(2)
            self.session.press_play()
            if self.session.find_canvas() is not None:
                break
        else:
            return False
        # The game draws its loading screen first; wait until a known screen or popup can be handled.
        end = time.time() + 60
        while time.time() < end:
            self.sleep(3)
            try:
                self.home(attempts=3, quiet=True)   # the loading screen is expected here
                return True
            except NavigationError:
                continue
        return False

    # --- reading ---------------------------------------------------------------------------------

    def known_level(self) -> int | None:
        """Character level from the game's own data (no navigation), once the socket has seen it."""
        return getattr(self.socket, "character_level", None)

    def character_level(self) -> int | None:
        """Character level: from the game's data if known, else read off the main screen (navigates there)."""
        known = self.known_level()
        if known is not None:
            return known
        self.home()
        text = v.read_text(self.shot(), LEVEL_RECT, whitelist="0123456789")
        return int(text) if text.isdigit() else None


def prune_logs(now: float | None = None, shots_days: float = 3, messages_days: float = 14) -> int:
    """Delete old screenshots (~200 MB a day) and old message logs (~15 MB a day). Returns files removed."""
    now = time.time() if now is None else now
    removed = 0
    for folder, pattern, days in ((SHOTS, "*.png", shots_days), (SHOTS.parent, "ws-*.jsonl", messages_days)):
        if not folder.exists():
            continue
        for path in folder.glob(pattern):
            try:
                if now - path.stat().st_mtime > days * 86400:
                    path.unlink()
                    removed += 1
            except OSError:
                pass
    return removed
