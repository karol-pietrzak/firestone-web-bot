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


def test_screen_on_by_default_but_not_while_paused_or_turned_off():
    assert screen_wanted(Settings(), Control())
    assert not screen_wanted(Settings(), Control(paused=True))
    assert not screen_wanted(Settings(keep_screen_on=False), Control())


def test_a_screenshot_that_times_out_says_the_game_is_not_drawing():
    class Page:
        def screenshot(self, **kw):
            raise PlaywrightTimeout("Timeout 30000ms exceeded.")

    s = GameSession.__new__(GameSession)
    s.page = Page()
    s._locate = lambda: CanvasBox(None, 0, 0, 1280, 720, None)
    with pytest.raises(NotDrawing, match="screen"):
        s.screenshot()
