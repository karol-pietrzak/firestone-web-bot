"""The displays stay on while the bot runs: on a Mac the game stops when they sleep (2026-12-13)."""

import pytest
from playwright.sync_api import TimeoutError as PlaywrightTimeout

from firebot_web.browser.session import CanvasBox, GameSession, NotDrawing
from firebot_web.runtime import awake_command, screen_wanted


class Settings:
    def __init__(self, **bot):
        self.bot = bot

    def section(self, name):
        return self.bot


class Control:
    def __init__(self, paused=False):
        self.paused = paused


def test_caffeinate_keeps_the_displays_on_only_when_asked():
    assert awake_command(True, 42) == ["caffeinate", "-di", "-w", "42"]
    assert awake_command(False, 42) == ["caffeinate", "-i", "-w", "42"]


def test_screen_on_when_turned_on_but_not_while_paused():
    assert not screen_wanted(Settings(), Control())                 # off by default: Chrome draws without it
    assert screen_wanted(Settings(keep_screen_on=True), Control())
    assert not screen_wanted(Settings(keep_screen_on=True), Control(paused=True))


def test_chrome_keeps_drawing_with_the_displays_off_on_a_mac(monkeypatch):
    import importlib, sys
    monkeypatch.setattr(sys, "platform", "darwin")
    import firebot_web.browser.flags as flags
    assert "--disable-frame-rate-limit" in importlib.reload(flags).BACKGROUND_FLAGS
    from firebot_web.browser.session import KEEP_ALIVE_SCRIPT
    assert "15.5" in KEEP_ALIVE_SCRIPT                               # the game held to 60 frames a second


def test_a_screenshot_that_times_out_says_the_game_is_not_drawing():
    class Page:
        def screenshot(self, **kw):
            raise PlaywrightTimeout("Timeout 30000ms exceeded.")

    s = GameSession.__new__(GameSession)
    s.page = Page()
    s._locate = lambda: CanvasBox(None, 0, 0, 1280, 720, None)
    with pytest.raises(NotDrawing, match="screen"):
        s.screenshot()
