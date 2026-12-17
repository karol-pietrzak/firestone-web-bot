"""A game page stuck loading is reloaded once with fresh files (2026-12-17: the game was updated in place, Chrome
kept the old cached code, and the game crashed at 90% on every reload)."""

from firebot_web import bot as bot_module
from firebot_web.bot import BotRunner
from firebot_web.browser.session import GameSession


class FakeSession:
    def __init__(self, age):
        self.age = age

    def page_age(self):
        return self.age


def fresh_bot():
    return BotRunner.__new__(BotRunner)


def test_a_page_still_loading_normally_is_left_alone():
    assert not fresh_bot()._stuck_loading(FakeSession(40))


def test_a_stuck_page_gets_fresh_files_once_per_half_hour(monkeypatch):
    b, now = fresh_bot(), [10_000.0]
    monkeypatch.setattr(bot_module.time, "time", lambda: now[0])
    assert b._stuck_loading(FakeSession(200))
    now[0] += 600
    assert not b._stuck_loading(FakeSession(200))            # not again within 30 minutes
    now[0] += 1300
    assert b._stuck_loading(FakeSession(200))


def test_fresh_files_empties_the_cache_then_reloads():
    calls = []

    class Cdp:
        def send(self, method, params=None):
            calls.append(method)

        def detach(self):
            calls.append("detach")

    class Context:
        def new_cdp_session(self, page):
            return Cdp()

    class Page:
        def reload(self, wait_until=None):
            calls.append("reload")

    s = GameSession.__new__(GameSession)
    s.context, s.page, s._canvas = Context(), Page(), object()
    s.reload_with_fresh_files()
    assert calls == ["Network.clearBrowserCache", "detach", "reload"] and s._canvas is None
