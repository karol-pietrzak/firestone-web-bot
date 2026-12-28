"""MapMissions._start_idle with a fake game: which pins get opened, in what order, and what is learned."""

from types import SimpleNamespace

import numpy as np

from firebot_web.net.protocol import Message
from firebot_web.tasks import map_missions as mm
from firebot_web.tasks.map_missions import MapMissions


class FakeGame:
    """A map with mission pins at known points; clicking one opens its preview, Start sends its id."""

    def __init__(self, missions, idle=None, squads=9):
        self.missions = missions          # point -> (mission id, duration minutes)
        self.socket = SimpleNamespace(map=SimpleNamespace(idle=idle))
        self.screen_now = "map"
        self.open = None
        self.squads = squads
        self.clicks = []
        self.started = []
        self.shift = (0, 0)               # how far (dx, dy) the map is dragged from its framed place
        self.deaf = set()                 # pins whose first press opens nothing (seen 2026-12-21)
        self.late = set()                 # pins whose preview opens only after a wait
        self.pending = None
        self.free = set()                 # pins whose preview offers a free Speed up (an event's special mission)

    def sleep(self, seconds):
        if self.pending:
            self.screen_now, self.open, self.pending = "mission_preview", self.pending, None

    def drag(self, start, end, wait=None):
        self.shift = (self.shift[0] + end[0] - start[0], self.shift[1] + end[1] - start[1])

    def shot(self):
        return np.zeros((720, 1280, 3), np.uint8)

    def click(self, point, wait=None):
        self.clicks.append(point)
        if self.screen_now == "map":
            at = (point[0] - self.shift[0], point[1] - self.shift[1])
            if at in self.deaf:
                self.deaf.discard(at)
            elif at in self.late:
                self.late.discard(at)
                self.pending = at
            elif at in self.missions:
                self.screen_now, self.open = "mission_preview", at
        elif point == (929, 530) and self.open in self.free:
            mission = self.missions[self.open][0]
            self.started.append(mission)
            self.reply = Message(0, True, "DoMapMissionSpeedUpReply", data=[mission])
        elif point == (727, 600) and self.squads:
            mission = self.missions[self.open][0]
            self.started.append(mission)
            self.squads -= 1
            if self.socket.map.idle is not None:
                self.socket.map.idle.pop(mission, None)
            self.reply = Message(0, True, "StartMapMissionReply", data=[mission])

    def wait_for_message(self, name, since):
        reply, self.reply = getattr(self, "reply", None), None
        return reply

    def back_to(self, screen):
        self.screen_now = "map"
        return True

    def go(self, screen):
        self.screen_now = "map"

    def save_shot(self, name, img=None):
        return f"{name}.png"


def patch_vision(monkeypatch, game, candidates):
    from datetime import timedelta

    monkeypatch.setattr(mm.v, "recognise", lambda img: game.screen_now)
    monkeypatch.setattr(mm.v, "has", lambda img, name: game.squads > 0)
    monkeypatch.setattr(mm.v, "is_green", lambda img, rect: True)
    monkeypatch.setattr(mm, "is_mystery", lambda img: game.open in getattr(game, "mystery", set()))
    monkeypatch.setattr(mm.v, "is_free_speedup", lambda img, rect: game.screen_now == "mission_preview" and game.open in game.free)
    monkeypatch.setattr(mm, "click_green", lambda game, rect, limit=1: False)
    monkeypatch.setattr(mm, "report", lambda game, text: game.reports.append(text) if hasattr(game, "reports") else None)
    monkeypatch.setattr(mm.v, "read_duration", lambda img, rect: timedelta(minutes=game.missions[game.open][1]))
    # Candidates are framed-map points; on screen they move with the view.
    monkeypatch.setattr(mm.v, "find_pin_candidates",
                        lambda img: [mm.v.Pin(x + game.shift[0], y + game.shift[1]) for x, y in candidates])
    monkeypatch.setattr(mm, "view_shift", lambda home, img: game.shift)


def make_task(monkeypatch, tmp_path):
    monkeypatch.setattr(mm, "PINS_FILE", tmp_path / "pins.json")
    return MapMissions({"mission_time_order": "desc"})


def test_known_pins_clicked_directly_longest_first(monkeypatch, tmp_path):
    t = make_task(monkeypatch, tmp_path)
    mm.save_pins({5: (400, 300), 7: (600, 500), 9: (800, 200)})
    game = FakeGame({(400, 300): (5, 30), (600, 500): (7, 90), (800, 200): (9, 60)}, idle={5: 1800, 7: 5400})
    patch_vision(monkeypatch, game, candidates=[(400, 300), (600, 500), (800, 200), (300, 300)])
    t._start_idle(game, framed=True)
    assert game.started == [7, 5]                       # 9 is running: not opened at all
    assert (800, 200) not in game.clicks and (300, 300) not in game.clicks   # nothing left to look for


def test_unknown_pins_found_by_looking_and_learned(monkeypatch, tmp_path):
    t = make_task(monkeypatch, tmp_path)
    game = FakeGame({(400, 300): (5, 30), (600, 500): (7, 90)}, idle={5: 1800, 7: 5400})
    patch_vision(monkeypatch, game, candidates=[(400, 300), (600, 500), (250, 250)])
    t._start_idle(game, framed=True)
    assert game.started == [7, 5]
    assert mm.load_pins() == {5: (400, 300), 7: (600, 500)}


def test_stops_when_squads_run_out(monkeypatch, tmp_path):
    t = make_task(monkeypatch, tmp_path)
    game = FakeGame({(400, 300): (5, 30), (600, 500): (7, 90)}, idle=None, squads=1)
    patch_vision(monkeypatch, game, candidates=[(400, 300), (600, 500)])
    t._start_idle(game, framed=True)
    assert game.started == [7]


def test_preview_left_open_is_closed_before_looking(monkeypatch, tmp_path):
    t = make_task(monkeypatch, tmp_path)
    game = FakeGame({(600, 500): (7, 90)}, squads=1)
    game.screen_now = "mission_preview"
    patch_vision(monkeypatch, game, candidates=[(600, 500)])
    t._start_idle(game, framed=False)
    assert game.started == [7]


def test_pins_under_the_bottom_banner_found_in_the_raised_view(monkeypatch, tmp_path):
    t = make_task(monkeypatch, tmp_path)
    game = FakeGame({(400, 300): (5, 30), (770, 680): (8, 120)}, idle={5: 1800, 8: 7200})
    patch_vision(monkeypatch, game, candidates=[(400, 300), (770, 680)])
    t._start_idle(game, framed=True)
    assert game.started == [5, 8]                       # 8 only shows once the map is raised
    assert (770, 680) not in game.clicks and (770, 480) in game.clicks
    assert mm.load_pins() == {5: (400, 300), 8: (770, 680)}   # kept in framed-map coordinates

    game2 = FakeGame({(400, 300): (5, 30), (770, 680): (8, 120)}, idle={8: 7200})
    patch_vision(monkeypatch, game2, candidates=[])
    t._start_idle(game2, framed=True)                   # known now: raised and clicked straight away
    assert game2.started == [8] and game2.clicks[0] == (770, 480)


def test_a_stale_end_time_is_forgotten(tmp_path):
    """Seen 2026-12-07: a mission's end an hour gone made the task run every 12 s for 24 minutes."""
    import time
    from datetime import datetime
    from firebot_web.net.socket import MapState

    state = MapState(path=tmp_path / "speed.json")
    now = time.time()
    state.running = {1: (now - 7200, 3600), 2: (now - 600, 1800)}      # ended an hour ago; ends in 20 minutes
    game = SimpleNamespace(socket=SimpleNamespace(map=state))
    nxt = MapMissions()._next_run(game)
    # back 170 s (the default free window) before the 20 minutes are up, to finish it for free
    assert 1 not in state.running and abs((nxt - datetime.now()).total_seconds() - (1200 - 170)) < 5


def test_a_waiting_special_mission_does_not_bring_the_task_back_sooner(tmp_path):
    """A special (Mystery) mission comes with the 6-hourly set (2026-12-24): no 5-minute looks for it."""
    import time
    from datetime import datetime
    from firebot_web.net.socket import MapState

    state = MapState(path=tmp_path / "speed.json")
    state.running = {1: (time.time() - 600, 3600)}                     # ends in 50 minutes
    state.special = {69: time.time()}
    game = SimpleNamespace(socket=SimpleNamespace(map=state))
    nxt = MapMissions()._next_run(game)
    assert (nxt - datetime.now()).total_seconds() > 2400


def test_a_wrong_saved_pin_is_forgotten_and_the_mission_found_by_looking(monkeypatch, tmp_path):
    # 2026-12-11: mission 26 was saved at (333, 275) but its pin showed at (613, 411); the bot tried the old
    # place, found nothing, and stopped since every waiting mission was "known". It must look instead.
    t = make_task(monkeypatch, tmp_path)
    mm.save_pins({26: (333, 275), 5: (400, 300)})
    game = FakeGame({(613, 411): (26, 77)}, idle={26: 4620})
    patch_vision(monkeypatch, game, candidates=[(613, 411)])
    t._start_idle(game, framed=True)
    assert game.started == [26] and game.clicks[0] == (333, 275)
    assert mm.load_pins() == {26: (613, 411), 5: (400, 300)}


def test_a_press_that_opens_nothing_is_tried_again_and_the_pin_kept(monkeypatch, tmp_path):
    # 2026-12-21: one press on mission 49's saved pin opened nothing, the place was forgotten, and the mission
    # waited for hours on 2026-12-22 because looking for it kept missing.
    t = make_task(monkeypatch, tmp_path)
    mm.save_pins({49: (858, 475)})
    game = FakeGame({(858, 475): (49, 27)}, idle={49: 1620})
    game.deaf.add((858, 475))
    patch_vision(monkeypatch, game, candidates=[])
    t._start_idle(game, framed=True)
    assert game.started == [49] and game.clicks[:2] == [(858, 475), (858, 475)]
    assert mm.load_pins() == {49: (858, 475)}


def test_a_late_preview_gets_no_second_press(monkeypatch, tmp_path):
    t = make_task(monkeypatch, tmp_path)
    mm.save_pins({49: (858, 475)})
    game = FakeGame({(858, 475): (49, 27)}, idle={49: 1620})
    game.late.add((858, 475))
    patch_vision(monkeypatch, game, candidates=[])
    t._start_idle(game, framed=True)
    assert game.started == [49] and game.clicks.count((858, 475)) == 1


def test_free_speedup_only_on_the_free_button():
    import cv2
    from pathlib import Path
    fx = Path(__file__).parent / "fixtures"
    free = cv2.imread(str(fx / "map_preview_free.png"))
    paid = cv2.imread(str(fx / "mission_preview_running_tooltip.png"))     # "Speed up" with 25 gems
    assert mm.v.is_free_speedup(free, mm.PREVIEW_SPEEDUP)
    assert not mm.v.is_free_speedup(paid, mm.PREVIEW_SPEEDUP)


def test_free_speedups_press_free_and_stop_at_paid(monkeypatch):
    from datetime import timedelta
    pressed, panel = [], [[(150, timedelta(seconds=100)), (250, timedelta(seconds=900))]]
    free = {"yes": True}

    class G:
        socket = None
        def click(self, p, wait=None): pressed.append(p)
        def shot(self): return np.zeros((720, 1280, 3), np.uint8)
        def wait_for_message(self, name, since):
            if name == "DoMapMissionSpeedUpReply":
                panel[0] = panel[0][1:]          # finished: gone from the list
                return object()
        def back_to(self, s): return True
        def save_shot(self, *a): return "x"
        say = staticmethod(lambda line: None)

    monkeypatch.setattr(mm, "read_panel", lambda game: panel[0])
    monkeypatch.setattr(mm.v, "recognise", lambda img: "mission_preview")
    monkeypatch.setattr(mm, "is_mystery", lambda img: game.open in getattr(game, "mystery", set()))
    monkeypatch.setattr(mm.v, "is_free_speedup", lambda img, rect: free["yes"])
    monkeypatch.setattr(mm, "click_green", lambda *a, **k: 1)
    MapMissions({"free_speedup_seconds": 170})._free_speedups(G())
    assert pressed == [(100, 180), (929, 530)]           # the card, then Free; the 15-minute one is left
    pressed.clear(); panel[0] = [(150, timedelta(seconds=100))]; free["yes"] = False
    MapMissions({"free_speedup_seconds": 170})._free_speedups(G())
    assert pressed == [(100, 180)]                       # not free: opened, nothing pressed


def test_without_a_special_mission_busy_squads_mean_no_look(monkeypatch, tmp_path):
    t = make_task(monkeypatch, tmp_path)
    game = FakeGame({(638, 365): (64, 3)}, idle={64: 285}, squads=0)
    game.socket.map.special = {}
    patch_vision(monkeypatch, game, candidates=[(638, 365)])
    t._start_idle(game, framed=True)
    assert game.clicks == []


def test_squads_running_out_mid_run_end_the_run_even_with_a_special_waiting(monkeypatch, tmp_path):
    # Seen 2026-12-23: with a special waiting, the last squad went out and the bot then opened every other
    # known pin ("You do not have enough squads"), 13 previews for nothing.
    t = make_task(monkeypatch, tmp_path)
    mm.save_pins({5: (400, 300), 7: (600, 500), 9: (800, 200)})
    game = FakeGame({(400, 300): (5, 30), (600, 500): (7, 20), (800, 200): (9, 10)},
                    idle={5: 1800, 7: 1200, 9: 600, 69: 285}, squads=1)
    game.socket.map.special = {69: 0.0}
    game.reports = []
    patch_vision(monkeypatch, game, candidates=[(400, 300), (600, 500), (800, 200)])
    t._start_idle(game, framed=True)
    assert game.started == [5]
    assert len(game.clicks) == 2 and game.clicks[1] == (727, 600)   # one pin and Start: nothing else opened
    assert not any("not a mission with a free Start" in r for r in game.reports)


def test_a_special_mission_needs_a_squad_so_none_out_means_no_look(monkeypatch, tmp_path):
    # Seen 2026-12-23: the special ("Mystery mission", gift pin) is an ordinary mission needing one squad.
    t = make_task(monkeypatch, tmp_path)
    game = FakeGame({(638, 365): (69, 6)}, idle={69: 342}, squads=0)
    game.socket.map.special = {69: 0.0}
    game.mystery = {(638, 365)}
    patch_vision(monkeypatch, game, candidates=[(638, 365)])
    t._start_idle(game, framed=True)
    assert game.clicks == []


def test_a_special_mission_whose_place_is_unknown_is_found_and_started_first(monkeypatch, tmp_path):
    t = make_task(monkeypatch, tmp_path)
    mm.save_pins({5: (400, 300)})
    game = FakeGame({(400, 300): (5, 30), (700, 545): (8, 20), (638, 365): (69, 6)},
                    idle={5: 1800, 8: 1200, 69: 342}, squads=1)
    game.socket.map.special = {69: 0.0}
    game.mystery = {(638, 365)}
    game.reports = []
    patch_vision(monkeypatch, game, candidates=[(400, 300), (700, 545), (638, 365)])
    t._start_idle(game, framed=True)
    assert game.started == [69]                         # before the longer known mission 5
    assert (400, 300) not in game.clicks                # a known other mission's pin isn't opened to look
    assert mm.load_pins()[69] == (638, 365)


def test_pin_beside_the_panel_found_in_the_raised_view(monkeypatch, tmp_path):
    # Mission 63 (seen 2026-12-28): west of the Trinity Islands, framed at about (229, 700). Raised, its pin
    # shows whole just right of the running missions panel, at x 229.
    t = make_task(monkeypatch, tmp_path)
    game = FakeGame({(229, 700): (63, 390)}, idle={63: 23436})
    patch_vision(monkeypatch, game, candidates=[(229, 700)])
    t._start_idle(game, framed=True)
    assert game.started == [63]
    assert mm.load_pins() == {63: (229, 700)}
    assert game.clicks[-2] == (229, 700 - 200)


def test_pin_under_the_panel_found_in_the_view_moved_right(monkeypatch, tmp_path):
    # Further left, a pin is under the panel in every view moved only up or down.
    t = make_task(monkeypatch, tmp_path)
    game = FakeGame({(200, 701): (63, 390)}, idle={63: 23436})
    patch_vision(monkeypatch, game, candidates=[(200, 701)])
    t._start_idle(game, framed=True)
    assert game.started == [63]
    assert mm.load_pins() == {63: (200, 701)}
    assert game.clicks[-2] == (200 + 250, 701 - 200)
