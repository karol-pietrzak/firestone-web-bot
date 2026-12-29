"""The map's button for new missions: pressed only when free, and the visit planned for that moment."""

import json
import time
from datetime import datetime
from pathlib import Path
from types import SimpleNamespace

import cv2

from firebot_web.net.protocol import Message
from firebot_web.net.socket import MapState
from firebot_web.tasks import map_missions as mm
from firebot_web.tasks.map_missions import MapMissions

FX = Path(__file__).parent / "fixtures"


def img(name):
    return cv2.imread(str(FX / f"{name}.png"))


def with_gem(shot):
    """The same button with a gem on it, as the paid one has."""
    shot = shot.copy()
    cv2.circle(shot, (180, 636), 14, (200, 40, 220), -1)
    return shot


class Game:
    def __init__(self, shot):
        self.now, self.clicks = shot, []

    def shot(self):
        return self.now

    def click(self, point, wait=None):
        self.clicks.append(point)

    def wait_for_message(self, name, since):
        return name == "DoMapMissionsRefreshReply"

    def back_to(self, screen):
        return True


def test_only_the_free_button_is_pressed(monkeypatch):
    said = []
    monkeypatch.setattr(mm, "report", lambda game, text: said.append(text))
    game = Game(img("map_refresh_free"))
    MapMissions._free_refresh(game)
    assert game.clicks == [(140, 636)] and "early" in said[0]
    others = [with_gem(img("map_refresh_free"))] + [img(n) for n in ("map", "map_live", "map_framed", "map_claim_and_running", "main_farming")]
    for shot in others:
        game = Game(shot)
        MapMissions._free_refresh(game)
        assert game.clicks == []


def listed(t, waiting, running, left):
    return Message(t, True, "DoMapMissionsRefreshReply",
                   data=[{"currentMissions": waiting, "runningMissions": running}, left])


def planned_in(state):
    task = MapMissions({"free_speedup_seconds": 170})
    return (task._next_run(SimpleNamespace(socket=SimpleNamespace(map=state))) - datetime.now()).total_seconds()


def test_back_when_the_button_turns_free(tmp_path):
    state, now = MapState(path=tmp_path / "speed.json"), time.time()
    state.on_message(listed(now, [], [], 3600))
    assert abs(planned_in(state) - (3600 - 170)) < 5
    state.on_message(listed(now, [], [{"T": 4, "D": 1200, "TS": now}], 3600))
    assert abs(planned_in(state) - (1200 - 170)) < 5          # a running mission comes first
    state.on_message(listed(now, [], [], 100))
    assert abs(planned_in(state) - 105) < 5                   # already inside the window: when the set comes


def test_refresh_time_survives_a_restart(tmp_path):
    now = time.time()
    row = {"t": now - 60, "dir": "in", "data": json.dumps(
        {"Function": "MapMissionsReplies", "SubFunction": "LoadMapMissionsReply",
         "Data": [json.dumps({"currentMissions": [], "runningMissions": []}), 9469]})}
    (tmp_path / f"ws-{datetime.now():%Y-%m-%d}.jsonl").write_text(json.dumps(row) + "\n")
    state = MapState(path=tmp_path / "speed.json")
    state.replay(tmp_path, now=now)
    assert abs(state.refresh_at - (now - 60 + 9469)) < 1
