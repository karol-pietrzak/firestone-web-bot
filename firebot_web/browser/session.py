"""The bot's handle on the game, inside a real Chrome window that can stay behind other windows."""

from __future__ import annotations

import os
import signal
from contextlib import contextmanager
from dataclasses import dataclass
from typing import Iterator
from urllib.parse import urlparse

import numpy as np
import cv2
from playwright.sync_api import BrowserContext, ElementHandle, Frame, Page, sync_playwright

from firebot_web.browser.chrome import start_chrome
from firebot_web.config import BrowserConfig

# Runs in every frame, including the iframe the game lives in, before any game script.
# - The page always reports itself visible, so the game never pauses on "tab hidden".
# - requestAnimationFrame is held to 60 frames a second (see the Mac flag in flags.py).
# - A requestAnimationFrame counter lets us measure whether the game is actually still being drawn.
KEEP_ALIVE_SCRIPT = """
(() => {
  if (window.__firebotKeepAlive) return;
  window.__firebotKeepAlive = true;
  try {
    Object.defineProperty(Document.prototype, 'hidden', { get: () => false, configurable: true });
    Object.defineProperty(Document.prototype, 'visibilityState', { get: () => 'visible', configurable: true });
  } catch (e) {}
  const swallow = e => e.stopImmediatePropagation();
  document.addEventListener('visibilitychange', swallow, true);
  window.addEventListener('blur', swallow, true);
  // At most 60 frames a second: Chrome runs with --disable-frame-rate-limit on a Mac (flags.py), which would
  // otherwise draw the game as fast as it can (~270 a second, 145% CPU; capped: ~15%).
  // Every callback of an allowed frame runs in it (they all get the same timestamp): a single "last frame" check
  // let only the first loop of each frame through and starved the game's own (2026-12-13: screens opened late).
  const raf = window.requestAnimationFrame.bind(window);
  let last = -1e9;
  window.requestAnimationFrame = cb => raf(function frame(t) {
    if (t === last || t - last >= 15.5) { last = t; cb(t); } else raf(frame);
  });
  window.__firebotRaf = 0;
  const tick = () => { window.__firebotRaf++; requestAnimationFrame(tick); };
  requestAnimationFrame(tick);
})();
"""

SHOT_TIMEOUT_MS = 30_000
NOT_DRAWING = ("The game isn't drawing (a screenshot took over 30 s). On a Mac that happens while the displays "
               "sleep, unless the bot started the game's Chrome: close that Chrome and press Open game, or turn on "
               "Settings → General → Keep the screen on.")


def to_css_pixels(img: np.ndarray, width: float, height: float) -> np.ndarray:
    """A screenshot taken at device resolution, shrunk to one pixel per CSS pixel."""
    size = (round(width), round(height))
    if (img.shape[1], img.shape[0]) == size:
        return img
    return cv2.resize(img, size, interpolation=cv2.INTER_AREA)


class NotDrawing(RuntimeError):
    """Chrome draws no frames for the game, so screenshots and the game itself wait."""


@dataclass(frozen=True)
class CanvasBox:
    """The game canvas in page coordinates (CSS pixels)."""

    frame: Frame
    x: float
    y: float
    width: float
    height: float
    handle: ElementHandle | None = None

    def to_page(self, cx: float, cy: float) -> tuple[float, float]:
        """Canvas-relative point -> page point, for mouse events."""
        return self.x + cx, self.y + cy


class GameSession:
    def __init__(self, context: BrowserContext, page: Page, window_size: tuple[int, int] | None = None):
        self.context = context
        self.page = page
        self.window_size = window_size
        self._canvas: CanvasBox | None = None
        self.driver_pid: int | None = None     # the Playwright driver this session talks through
        self.dead = False                      # set when the connection was cut (see cut_connection)

    def cut_connection(self) -> bool:
        """End the Playwright driver from another thread, so a call stuck waiting for Chrome fails at once and
        the runner reconnects. (Seen 2026-12-20: Chrome stopped sending anything at 05:21 while the connection
        stayed open, and the bot waited on one call for over an hour.) Chrome and the game keep running."""
        self.dead = True
        if not self.driver_pid:
            return False
        try:
            os.kill(self.driver_pid, getattr(signal, "SIGKILL", signal.SIGTERM))
            return True
        except OSError:
            return False

    # --- setup -----------------------------------------------------------------------------------

    def inject_keep_alive(self) -> None:
        """Install the keep-alive script into the frames already loaded, so attaching needs no reload.

        A reload is costly here: the game then waits for a click on its start screen and may open popups
        (offline rewards, events). Registered init scripts only reach documents loaded later.
        """
        for frame in self.page.frames:
            try:
                frame.evaluate(KEEP_ALIVE_SCRIPT)
            except Exception:
                pass

    def keep_focused(self) -> None:
        """Make the page believe it has focus even when another app is in front."""
        cdp = self.context.new_cdp_session(self.page)
        cdp.send("Emulation.setFocusEmulationEnabled", {"enabled": True})
        cdp.send("Page.setWebLifecycleState", {"state": "active"})

    def restore_window(self, resize: bool = True) -> None:
        """Put the bot's Chrome window back to a normal state and its configured size.

        Someone may minimise or shrink the window; the game then no longer fits the page and nothing can be
        seen or clicked. Done through DevTools, so it works whether or not the window is in front.
        """
        try:
            cdp = self.context.new_cdp_session(self.page)
            window_id = cdp.send("Browser.getWindowForTarget")["windowId"]
            cdp.send("Browser.setWindowBounds", {"windowId": window_id, "bounds": {"windowState": "normal"}})
            if resize and self.window_size:
                w, h = self.window_size
                cdp.send("Browser.setWindowBounds", {"windowId": window_id, "bounds": {"width": w, "height": h}})
            cdp.detach()
        except Exception as e:
            print(f"[session] could not restore the window: {e}")
        self.page.wait_for_timeout(500)

    def press_play(self) -> bool:
        """Click Armor Games' own "PLAY GAME" button, shown on the page after a reload before the game
        loads. A real page element (not part of the game), so it is clicked through the page. Returns
        whether it was there."""
        for frame in self.page.frames:
            try:
                button = frame.query_selector("#play-game, div.play-game")
                if button and button.is_visible():
                    button.click()
                    return True
            except Exception:
                continue
        return False

    def page_age(self) -> float:
        """Seconds since the game page last loaded."""
        return self.page.evaluate("performance.now()") / 1000

    def reload_with_fresh_files(self) -> None:
        """Empty Chrome's cache of downloaded files, then reload the page.

        The game can be updated in place, under the same file names (2026-12-17 15:17: v915's code and data
        changed). Chrome then kept the old code from its cache while the game fetched the new data, and the
        game crashed while loading ("memory access out of bounds", stuck at 90%) on every reload. Only the
        cache goes: logins, cookies and the game's own saved settings stay."""
        cdp = self.context.new_cdp_session(self.page)
        try:
            cdp.send("Network.clearBrowserCache")
        finally:
            cdp.detach()
        self.page.reload(wait_until="domcontentloaded")
        self._canvas = None

    # --- canvas ----------------------------------------------------------------------------------

    def find_canvas(self) -> CanvasBox | None:
        """The largest visible <canvas> in any frame: on a portal page that is the game."""
        best: CanvasBox | None = None
        for frame in self.page.frames:
            try:
                handles = frame.query_selector_all("canvas")
            except Exception:
                continue
            for handle in handles:
                box = handle.bounding_box()
                if not box or box["width"] < 200 or box["height"] < 200:
                    continue
                if best is None or box["width"] * box["height"] > best.width * best.height:
                    best = CanvasBox(frame, box["x"], box["y"], box["width"], box["height"], handle)
        self._canvas = best
        return best

    _shrunk_reload_at = 0.0

    def _reload_if_shrunk(self) -> bool:
        """The page laid out far smaller than its window (2026-12-11: a 1340x949 window, a 640x360 page, which
        stayed so with the window restored and the bot restarted; a reload fixed it). Reload once, at most every
        10 minutes, and wait for the game. Returns whether it reloaded."""
        import time
        inner_w, inner_h, outer_w, outer_h = self.page.evaluate("[innerWidth, innerHeight, outerWidth, outerHeight]")
        if inner_w * inner_h > 0.6 * outer_w * outer_h or time.time() - self._shrunk_reload_at < 600:
            return False
        self._shrunk_reload_at = time.time()
        print(f"[session] the page is {inner_w}x{inner_h} in a {outer_w}x{outer_h} window: reloading it")
        self.page.reload(wait_until="domcontentloaded")
        self._canvas = None
        for _ in range(30):
            self.page.wait_for_timeout(2000)
            self.press_play()
            if self.find_canvas() is not None:
                self.page.wait_for_timeout(3000)
                return True
        return True

    def _fits(self, c: CanvasBox) -> bool:
        width, height = self.page.evaluate("[innerWidth, innerHeight]")
        return c.x >= 0 and c.y >= 0 and c.x + c.width <= width + 1 and c.y + c.height <= height + 1

    def _locate(self) -> CanvasBox:
        """The canvas's current position, fixing the window/scroll if the game isn't fully on the page."""
        c = self._canvas if self._canvas is not None else self.find_canvas()
        if c is None:
            raise RuntimeError("Game canvas not found on the page.")
        try:
            box = c.handle.bounding_box() if c.handle else None
        except Exception:
            # The game reloaded itself (its frame was replaced, "Frame has been detached"): find it again.
            c = self.find_canvas()
            if c is None:
                raise RuntimeError("Game canvas not found on the page.")
            box = c.handle.bounding_box() if c.handle else None
        c = CanvasBox(c.frame, box["x"], box["y"], box["width"], box["height"], c.handle) if box else c
        if not self._fits(c):
            self.restore_window()
            c = self.find_canvas() or c
            # Scroll the page so the whole game is inside it (a partly visible canvas counts as "in view"
            # for the browser, so scroll explicitly). Centre it when there is room.
            width, height = self.page.evaluate("[innerWidth, innerHeight]")
            dx = c.x - max(0, (width - c.width) / 2)
            dy = c.y - max(0, (height - c.height) / 2)
            self.page.evaluate(f"window.scrollBy({dx}, {dy})")
            self.page.wait_for_timeout(300)
            c = self.find_canvas()
            if c is None:
                raise RuntimeError("Game canvas not found on the page.")
            if not self._fits(c) and self._reload_if_shrunk():
                c = self.find_canvas()
                if c is None:
                    raise RuntimeError("Game canvas not found on the page.")
            if not self._fits(c):
                # The sizes say which case it was next time (2026-12-12 17:17: 13 minutes of this after the
                # internet came back, no screenshot and no shrunken page).
                width, height = self.page.evaluate("[innerWidth, innerHeight]")
                raise RuntimeError(f"The game does not fit in the browser window; make the window larger. "
                                   f"(game {c.width:.0f}x{c.height:.0f} at {c.x:.0f},{c.y:.0f}, "
                                   f"page {width}x{height})")
        if not self._is_game_size(c):
            c = self._resize_for_game_size(c)
        self._canvas = c
        return c

    GAME_W, GAME_H = 1280, 720

    def _is_game_size(self, c: CanvasBox) -> bool:
        return abs(c.width - self.GAME_W) <= 2 and abs(c.height - self.GAME_H) <= 2

    def _resize_for_game_size(self, c: CanvasBox) -> CanvasBox:
        """Make the game exactly 1280x720 again.

        On the normal Armor Games page the game has that size by itself. In the site's full-screen / theatre
        mode it stretches to fill the window instead, and the game then rearranges its buttons for the new
        shape, so nothing the bot knows matches. In that case the window is resized so that its inside is
        exactly 1280x720; the game fills it at the size the bot was built for.
        """
        inner_w, inner_h = self.page.evaluate("[innerWidth, innerHeight]")
        fills_window = abs(c.width - inner_w) <= 4 and abs(c.height - inner_h) <= 4
        try:
            cdp = self.context.new_cdp_session(self.page)
            window_id = cdp.send("Browser.getWindowForTarget")["windowId"]
            bounds = cdp.send("Browser.getWindowBounds", {"windowId": window_id})["bounds"]
            if fills_window:
                width = self.GAME_W + (bounds["width"] - inner_w)
                height = self.GAME_H + (bounds["height"] - inner_h)
            else:
                width, height = self.window_size or (bounds["width"], bounds["height"])
            cdp.send("Browser.setWindowBounds", {"windowId": window_id,
                                                 "bounds": {"windowState": "normal", "width": width, "height": height}})
            cdp.detach()
        except Exception as e:
            print(f"[session] could not resize the window: {e}")
        self.page.wait_for_timeout(1500)   # the game re-lays itself out after a resize
        found = self.find_canvas()
        if found is None or not self._is_game_size(found):
            size = "none" if found is None else f"{found.width:.0f}x{found.height:.0f}"
            raise RuntimeError(f"The game is {size} instead of 1280x720. Turn off full-screen on the Armor "
                               "Games page, or make the bot's Chrome window larger.")
        return found

    @property
    def canvas(self) -> CanvasBox:
        return self._locate()

    # --- perception & input ----------------------------------------------------------------------

    def screenshot(self) -> np.ndarray:
        """The game canvas as a BGR image (OpenCV order). Works while the window is covered."""
        c = self.canvas
        # At the screen's own resolution, then shrunk here to one pixel per CSS pixel (image coordinates are
        # click coordinates). Asking Chrome for scale="css" on a Retina screen made it redraw the whole page at
        # half size for ~150 ms on every shot, which the player saw as the game flickering (2026-12-16, screen
        # recording at 30 fps). caret="initial": leave the page's styles alone too.
        try:
            png = self.page.screenshot(clip={"x": c.x, "y": c.y, "width": c.width, "height": c.height},
                                       scale="device", caret="initial", timeout=SHOT_TIMEOUT_MS)
        except Exception as e:
            if "Timeout" not in type(e).__name__:
                raise
            raise NotDrawing(NOT_DRAWING) from e
        return to_css_pixels(cv2.imdecode(np.frombuffer(png, np.uint8), cv2.IMREAD_COLOR), c.width, c.height)

    def click(self, cx: float, cy: float) -> None:
        """Click at a canvas-relative point. Synthetic event: the real mouse cursor does not move."""
        x, y = self.canvas.to_page(cx, cy)
        self.page.mouse.click(x, y)

    def hover(self, cx: float, cy: float) -> None:
        """Move the page's (synthetic) mouse to a canvas-relative point without clicking."""
        x, y = self.canvas.to_page(cx, cy)
        self.page.mouse.move(x, y)

    def hold(self, cx: float, cy: float, seconds: float) -> None:
        x, y = self.canvas.to_page(cx, cy)
        self.page.mouse.move(x, y)
        self.page.mouse.down()
        self.page.wait_for_timeout(seconds * 1000)
        self.page.mouse.up()

    def drag(self, start: tuple[float, float], end: tuple[float, float], steps: int = 20) -> None:
        """Press at `start`, move to `end` in small steps, release (canvas-relative points)."""
        x1, y1 = self.canvas.to_page(*start)
        x2, y2 = self.canvas.to_page(*end)
        self.page.mouse.move(x1, y1)
        self.page.mouse.down()
        self.page.mouse.move(x2, y2, steps=steps)
        self.page.wait_for_timeout(150)   # stop before releasing, so the map doesn't keep gliding
        self.page.mouse.up()

    def raf_count(self) -> int | None:
        """Animation frames drawn so far in the game's frame, or None if unreadable."""
        try:
            return self.canvas.frame.evaluate("window.__firebotRaf ?? null")
        except Exception:
            return None


def _find_game_page(context: BrowserContext, game_url: str) -> Page | None:
    host = urlparse(game_url).netloc
    for page in context.pages:
        if urlparse(page.url).netloc == host:
            return page
    return None


def _driver_pid(manager) -> int | None:
    """The process id of Playwright's driver (a private detail of Playwright: None when it changes)."""
    try:
        return int(manager._client._transport._proc.pid)
    except (AttributeError, TypeError, ValueError):
        return None


@contextmanager
def open_game(cfg: BrowserConfig, reload: bool = False, launch: bool = True) -> Iterator[GameSession]:
    """Attach to the bot's Chrome (starting it if needed) and yield a session on the game tab.

    Leaving the block only disconnects: Chrome and the game keep running, and you stay logged in.

    The running game is not reloaded: the keep-alive script is injected into it instead. A reload means the
    game's start screen and popups must be handled (see RULES.md §1, startup), so pass `reload=True` only
    when the game is known to be frozen.
    """
    if launch:
        start_chrome(cfg)
    manager = sync_playwright()
    with manager as pw:
        browser = pw.chromium.connect_over_cdp(f"http://127.0.0.1:{cfg.debug_port}")
        context = browser.contexts[0]
        context.add_init_script(KEEP_ALIVE_SCRIPT)

        page = _find_game_page(context, cfg.game_url)
        if page is None:
            page = context.new_page()
            page.goto(cfg.game_url, wait_until="domcontentloaded")
        elif reload:
            page.reload(wait_until="domcontentloaded")

        session = GameSession(context, page, (cfg.window_width, cfg.window_height))
        session.driver_pid = _driver_pid(manager)
        session.restore_window(resize=False)   # un-minimise; size is fixed later only if the game needs it
        session.inject_keep_alive()
        session.keep_focused()
        yield session
