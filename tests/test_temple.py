"""Temple: empower when the offered gain slows down (0.40.0), from the popups read on 16-17 Dec 2026."""

import time
from datetime import datetime, timedelta
from types import SimpleNamespace

import numpy as np

from firebot_web.tasks import temple
from firebot_web.tasks.temple import Temple, slowing

H = 3600


def test_still_growing_fast_is_not_slowing():
    # 16 Dec 23:01 run: +246% at 3h31m, +619% at 4h01m with the stage stuck at 2127; the old rule (300%) stopped
    # the next run at 3h31m.
    slower, recent, average = slowing([(3.52 * H, 246.1), (4.02 * H, 619.1)])
    assert not slower and recent > average


def test_the_16_dec_run_would_have_ended_at_5h32():
    # The gain the game offered every half hour (16 Dec 16:58 run); the 300% minimum kept it to 6h02m.
    seen = [(3.52, 64.6), (4.02, 87.4), (4.52, 188.5), (5.02, 243.8), (5.53, 286.1), (6.03, 317.0)]
    readings, ended = [], None
    for hours, gain in seen:
        readings.append((hours * H, gain))
        verdict = slowing(readings)
        if verdict and verdict[0]:
            ended = hours
            break
    assert ended == 5.53


def test_one_reading_or_two_close_ones_say_nothing():
    assert slowing([(4 * H, 300.0)]) is None
    assert slowing([(4 * H, 300.0), (4 * H + 600, 320.0)]) is None


class Game:
    def __init__(self, stage, stage_since, run_start):
        self.socket = SimpleNamespace(stage=stage, stage_since=stage_since, last_empowerment=run_start)
        self.lines, self.trips, self.clicks = [], 0, []

    def say(self, line):
        self.lines.append(line)

    def go(self, screen):
        self.trips += 1
        return np.zeros((720, 1280, 3), np.uint8)

    def shot(self):
        return np.zeros((720, 1280, 3), np.uint8)

    def back_to(self, screen):
        pass

    def click(self, xy, wait=0):
        self.clicks.append(xy)

    def save_shot(self, *a):
        pass


def offer(monkeypatch, gains):
    gains = iter(gains)
    monkeypatch.setattr(temple, "click_green", lambda *a, **k: 1)
    monkeypatch.setattr(temple, "popup_gain", lambda img: next(gains))
    monkeypatch.setattr(temple.v, "is_green", lambda img, rect: True)
    monkeypatch.setattr(temple.v, "find_green_buttons", lambda img, rect: [(740, 480)])


def test_no_trip_while_the_stage_still_climbs(monkeypatch):
    now = time.time()
    game = Game(stage=2100, stage_since=now - 120, run_start=now - 3.4 * H)
    nxt = Temple({"min_run_hours": 1}).run(game)
    assert game.trips == 0
    assert timedelta(minutes=8) < nxt - datetime.now() < timedelta(minutes=9)


def test_reads_then_empowers_once_the_gain_slows(monkeypatch):
    now = time.time()
    game = Game(stage=2127, stage_since=now - 20 * 60, run_start=now - 5 * H)
    task = Temple({"min_run_hours": 1, "min_gain_percent": 50})
    offer(monkeypatch, [243.8, 286.1])
    monkeypatch.setattr(task, "_run_time", lambda g, img: timedelta(hours=5.02))
    task.run(game)                                       # first reading: measuring
    assert game.clicks == [] and "measuring" in game.lines[-1], game.lines
    monkeypatch.setattr(task, "_run_time", lambda g, img: timedelta(hours=5.53))   # half an hour later
    task.run(game)
    assert "slower than" in game.lines[-1] and "empowering" in game.lines[-1], game.lines
    assert len(game.clicks) == 2                         # the popup's Empower now, then Confirm


def test_the_minimum_gain_still_holds(monkeypatch):
    now = time.time()
    game = Game(stage=2127, stage_since=now - 20 * 60, run_start=now - 9 * H)    # past the 8 h maximum
    offer(monkeypatch, [30.0])
    Temple({"min_run_hours": 1, "min_gain_percent": 50}).run(game)
    assert game.clicks == [] and "below the 50% minimum" in game.lines[-1], game.lines


def test_the_maximum_run_empowers_while_it_still_grows(monkeypatch):
    now = time.time()
    game = Game(stage=2127, stage_since=now - 20 * 60, run_start=now - 8.1 * H)
    offer(monkeypatch, [900.0])
    Temple({"min_run_hours": 1}).run(game)
    assert "the run reached 8h: empowering" in game.lines[-1] and len(game.clicks) == 2, game.lines


def test_off_keeps_the_old_rule(monkeypatch):
    now = time.time()
    game = Game(stage=2100, stage_since=now, run_start=now - 4 * H)                # still climbing
    offer(monkeypatch, [120.0])
    Temple({"slowdown": False, "min_gain_percent": 100}).run(game)
    assert len(game.clicks) == 2
