"""The watchdog that cuts a connection to Chrome gone silent (seen 2026-12-20: no message for over an hour while
the bot waited on one call)."""

import threading
from types import SimpleNamespace

from firebot_web.bot import watch_messages
from firebot_web.browser.session import GameSession


def test_a_silent_game_is_cut_once_and_a_talking_one_never():
    now = [1000.0]
    socket = SimpleNamespace(last_frame=1000.0)
    cuts = []

    class Ticks(threading.Event):          # each wait moves the clock a minute; the game talks until t=1300
        def wait(self, timeout=None):
            now[0] += 60
            if now[0] <= 1300:
                socket.last_frame = now[0]
            return now[0] > 5000

    watch_messages(socket, Ticks(), cuts.append, silent=600, every=60, clock=lambda: now[0])
    assert cuts == [600.0]                 # cut at t=1900: ten minutes after the last message, and only once

    done = threading.Event()
    done.set()
    watch_messages(SimpleNamespace(last_frame=0.0), done, cuts.append, clock=lambda: 10 ** 9)
    assert cuts == [600.0]                 # a finished session is never cut


def test_cutting_marks_the_session_dead_even_without_a_driver():
    session = GameSession(context=None, page=None)
    assert session.cut_connection() is False and session.dead
