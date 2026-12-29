"""Map missions (RULES.md §2): collect finished ones, start idle ones longest-first, schedule the next."""

from __future__ import annotations

import json
import time
from datetime import datetime, timedelta
from pathlib import Path

import numpy as np

from firebot_web.config import ROOT
from firebot_web.game import Game
from firebot_web.tasks.base import Task, now_plus, report
from firebot_web.tasks.more import after_timer, click_green, free_window
from firebot_web.vision import vision as v

PANEL_TOP, PANEL_STEP, PANEL_MAX = 150, 100, 6     # running-mission list on the left
PREVIEW_TIME = (660, 527, 810, 555)                # "Real time" in the mission preview
PREVIEW_START = (640, 572, 815, 628)               # green "Start mission" (never the orange paid button)
NEW_MISSIONS = (40, 684, 275, 710)                 # "New missions in" timer, bottom left
NEW_MISSIONS_BUTTON = (68, 598, 212, 674)          # orange, above that timer: new missions now (gems, or "Free")
PREVIEW_SPEEDUP = (840, 500, 1018, 560)            # running mission: orange "Speed up" (gems) or "Free"
PREVIEW_KIND = (300, 140, 590, 185)                # the preview's kind, top left: "Mystery mission", "Scout mission"
REWARDS_POPUP = (255, 135, 1025, 485)              # "Mission Rewards" popup with a green Okay
PANEL_AREA = (10, 140, 195, 700)                   # running/finished missions list (green = Claim)
CLAIM_MIN_HEIGHT = 35   # a Claim is ~39 px tall; a running mission's green bar joined to its icon is ~31

# The map keeps the player's zoom and position, so missions can be off-screen or under the panel. Before
# looking for pins the bot zooms all the way out (the whole world then fits) and drags the map to one known
# position, found by the "World of Alandria" label. Pins keep their size at every zoom.
ZOOM_SLIDER = (862, 670, 1072, 712)                # the zoom slider's track with its knob
ZOOM_OUT_KNOB_X = 891                              # the knob's centre when fully zoomed out
KNOB_MIN_SCORE = 0.85
ZOOM_MIN_X = 862                                   # knob dragged here = fully zoomed out
LABEL_HOME = (239, 551)                            # where the label sits when the map is framed
LAND_CENTRE = (668, 385)                           # centre of the land when framed (fallback anchor)
DRAG_FROM = (640, 380)
LABEL_MIN_SCORE = 0.8
LABEL_MIN_SCORE_HOME = 0.65   # at its home spot a long running list can cover part of the label
PINS_FILE = ROOT / "data" / "map_pins.json"   # mission id -> where its pin is on the framed map
PIN_NEAR = 20
# Fully zoomed out the world still doesn't fit between the screen's bars: the bottom coast hides under the
# banners and the northern islands under the currencies. Pins are looked for in several views: framed, the
# map raised by 200 px and lowered by 200 px, then moved 250 px right, framed and raised (the map may refuse
# to move right: seen 2026-12-28; a pin west of the Trinity Islands, mission 63, then shows in the raised view,
# just right of the running missions panel).
# Drags move the map exactly; each view is checked against the framed one. Pins are kept in framed-map
# coordinates. A view is (dx, dy): how far the map is moved right and down from its framed place.
VIEW_SHIFTS = ((0, 0), (0, -200), (0, 200), (250, 0), (250, -200))
VIEW_AREA = (200, 60, 1170, 660)
PIN_CLEAR = 30          # a pin this close to a bar or panel may be under it
# The running missions panel (left) ends in a straight edge, and a pin beside it shows whole from about 15 px
# away: mission 63's pin, raised view, at x 228 (seen 2026-12-28, when the map would not move right at all).
PANEL = (0, 130, 200, 720)
PANEL_CLEAR = 15
MAP_AREA_DRAG = (200, 60, 1170, 660)     # where a drag may start (clear of the panel and buttons)


def load_pins(path: Path | None = None) -> dict[int, tuple[int, int]]:
    path = path or PINS_FILE
    try:
        return {int(k): (int(x), int(y)) for k, (x, y) in json.loads(path.read_text()).items()}
    except (OSError, ValueError, TypeError):
        return {}


def save_pins(pins: dict[int, tuple[int, int]], path: Path | None = None) -> None:
    path = path or PINS_FILE
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps({str(k): list(v) for k, v in sorted(pins.items())}))


def _ocean(img: np.ndarray) -> np.ndarray:
    import cv2

    hsv = cv2.cvtColor(img, cv2.COLOR_BGR2HSV)
    h, s, val = hsv[..., 0], hsv[..., 1], hsv[..., 2]
    return (h >= 98) & (h <= 118) & (s > 120) & (val < 200)


def drag_point(img: np.ndarray, move: tuple[int, int] = (0, 0), half: int = 30) -> tuple[int, int]:
    """A spot of open sea to drag the map from by `move`. Pressing on a mission pin opens its preview, so a
    drag is never started on land. Spots where the whole move stays on screen come first; falls back to the
    screen centre when no sea shows."""
    ocean = _ocean(img)
    x1, y1, x2, y2 = MAP_AREA_DRAG
    best = None
    for y in range(y1 + half, y2 - half, 20):
        for x in range(x1 + half, x2 - half, 20):
            if any(ux1 - half <= x <= ux2 + half and uy1 - half <= y <= uy2 + half
                   for ux1, uy1, ux2, uy2 in v.MAP_UI):
                continue
            if ocean[y - half:y + half, x - half:x + half].mean() < 0.97:
                continue
            ex, ey = x + move[0], y + move[1]
            off = 0 if 10 <= ex <= 1270 and 10 <= ey <= 710 else 1
            d = (off, (x - 640) ** 2 + (y - 380) ** 2)
            if best is None or d < best[0]:
                best = (d, (x, y))
    return DRAG_FROM if best is None else best[1]


def is_mystery(preview: np.ndarray) -> bool:
    """A mission preview of an event's special mission: its kind reads "Mystery mission" (seen 2026-12-23)."""
    letters = "ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz "
    return "myster" in v.read_text(preview, PREVIEW_KIND, letters).lower()


def is_clear(point: tuple[int, int]) -> bool:
    """Whether a pin here shows whole: inside the map area and away from every bar and panel."""
    x, y = point
    x1, y1, x2, y2 = VIEW_AREA
    if not (x1 <= x <= x2 and y1 <= y <= y2):
        return False
    def near(rect):
        ux1, uy1, ux2, uy2 = rect
        m = PANEL_CLEAR if tuple(rect) == PANEL else PIN_CLEAR
        return ux1 - m <= x <= ux2 + m and uy1 - m <= y <= uy2 + m
    return not any(near(rect) for rect in v.MAP_UI)


def _padded(img: np.ndarray) -> np.ndarray:
    import cv2

    x1, y1, x2, y2 = VIEW_AREA
    g = np.float32(cv2.cvtColor(img[y1:y2, x1:x2] if img.shape[0] == 720 else img, cv2.COLOR_BGR2GRAY))
    g -= g.mean()
    out = np.zeros((g.shape[0] * 2, g.shape[1] * 2), np.float32)   # padding: no wrap-around up to a screen
    out[:g.shape[0], :g.shape[1]] = g
    return out


def map_moved(before: np.ndarray, after: np.ndarray, min_response: float = 0.15) -> tuple[int, int] | None:
    """How far (dx, dy) the map moved between two screenshots of it, from its sea and land patterns;
    None when they don't line up (another screen, or a different zoom)."""
    import cv2

    (dx, dy), response = cv2.phaseCorrelate(_padded(before), _padded(after))
    if response < min_response:
        return None
    return int(round(dx)), int(round(dy))


def map_offset(img: np.ndarray) -> tuple[int, int] | None:
    """Where the map is against its framed position (the shipped reference picture of it)."""
    return map_moved(v.template("map_reference"), img)


def view_shift(home: np.ndarray | None, img: np.ndarray) -> tuple[int, int] | None:
    """How far (dx, dy: right and down positive) the map moved since `home` was taken."""
    if home is None:
        return None
    return map_moved(home, img, min_response=0.2)


def _clamp(p: tuple[int, int]) -> tuple[int, int]:
    return min(max(p[0], 5), 1275), min(max(p[1], 5), 715)


def _panel_entries(img: np.ndarray) -> list[tuple[int, timedelta | None]]:
    """(entry top y, remaining time or None) for each running mission listed on the left."""
    import cv2

    hsv = cv2.cvtColor(img, cv2.COLOR_BGR2HSV)
    entries = []
    for i in range(PANEL_MAX):
        top = PANEL_TOP + PANEL_STEP * i
        card = hsv[top + 8:top + 40, 22:182]
        beige = float(((card[..., 1] > 15) & (card[..., 1] < 110) & (card[..., 2] > 190)).mean())
        if beige < 0.5:
            break
        entries.append((top, v.read_duration(img, (62, top + 48, 178, top + 74))))
    return entries


def read_panel(game: Game, attempts: int = 3) -> list[tuple[int, timedelta | None]]:
    """Panel entries, re-reading any timer that didn't read: a single screenshot can catch the text mid-update,
    and a missing timer would otherwise look like a finished mission."""
    entries = _panel_entries(game.shot())
    for _ in range(attempts - 1):
        if all(r is not None for _, r in entries):
            break
        game.sleep(0.5)
        again = dict(_panel_entries(game.shot()))
        entries = [(top, r if r is not None else again.get(top)) for top, r in entries]
    return entries


def land_centre(img: np.ndarray) -> tuple[int, int] | None:
    """Centre of the land on screen (everything that isn't ocean, minus the screen's buttons)."""
    import cv2

    land = (~_ocean(img)).astype(np.uint8)
    for x1, y1, x2, y2 in v.MAP_UI:
        land[y1:y2, x1:x2] = 0
    land = cv2.morphologyEx(land, cv2.MORPH_OPEN, np.ones((15, 15), np.uint8))
    ys, xs = np.nonzero(land)
    if len(xs) < 5000:
        return None
    return (int(np.percentile(xs, 1) + np.percentile(xs, 99)) // 2,
            int(np.percentile(ys, 1) + np.percentile(ys, 99)) // 2)


def zoom_knob_x(img: np.ndarray) -> int | None:
    """x of the zoom slider's knob, or None when fully zoomed out (or no slider shows). The +/- signs beside
    the slider are not buttons: only dragging the knob zooms. The knob itself is looked for, not the orange
    fill left of it: a slight zoom's fill hides under the knob (seen 2026-12-29: 8 px from the end, the map 4%
    larger, nothing on it lined up any more and two missions waited for hours)."""
    score, (x, _) = v.match(img, "map_zoom_knob", ZOOM_SLIDER)
    return x if score >= KNOB_MIN_SCORE and x > ZOOM_OUT_KNOB_X + 2 else None


def frame_map(game: Game, attempts: int = 5) -> bool:
    """Zoom out fully and drag the map to its known position. Returns whether it got there."""
    game.back_to("map")   # a mission preview left open would hide the map
    for _ in range(2):
        knob = zoom_knob_x(game.shot())
        if knob is None:
            break
        y = (ZOOM_SLIDER[1] + ZOOM_SLIDER[3]) // 2
        game.drag((knob, y), (ZOOM_MIN_X, y))
    for _ in range(attempts):
        img = game.shot()
        if v.recognise(img) != "map":
            # A preview opened (a press landed on a pin): close it and carry on.
            if not game.back_to("map"):
                return False
            img = game.shot()
        score, (x, y) = v.match(img, "map_label")
        dx, dy = LABEL_HOME[0] - x, LABEL_HOME[1] - y
        at_home = abs(dx) <= 8 and abs(dy) <= 8
        if at_home and score >= LABEL_MIN_SCORE_HOME:
            return True
        if score < LABEL_MIN_SCORE:
            # The label is off-screen: line the map up with the reference picture of the framed map,
            # or failing that bring the land to the middle first, then the label shows.
            offset = map_offset(img)
            centre = land_centre(img)
            if offset is not None:
                dx, dy = -offset[0], -offset[1]
            elif centre is None:
                dx, dy = 0, 300        # no land on screen: try bringing it down from above
            else:
                dx, dy = LAND_CENTRE[0] - centre[0], LAND_CENTRE[1] - centre[1]
        start = drag_point(img, (dx, dy))
        game.drag(start, _clamp((start[0] + dx, start[1] + dy)))
    return False


class MapMissions(Task):
    name = "map_missions"
    _specials_at_start: set = frozenset()
    _squads = True       # squads idle when this visit began: Start may be pressed
    _banner = True       # look only while squads are idle (False while a special mission waits)

    @property
    def longest_first(self) -> bool:
        return str(self.settings.get("mission_time_order", "desc")).lower() != "asc"

    def run(self, game: Game) -> datetime:
        game.go("map")
        self._read_rank(game)
        self._collect_finished(game)
        self._free_speedups(game)
        self._free_refresh(game)
        framed = frame_map(game)
        if not framed:
            game.save_shot("map-not-framed")
        self.unstartable = 0
        self._specials_at_start = set(getattr(getattr(game.socket, "map", None), "special", None) or ())
        self._start_idle(game, framed)
        idle = getattr(getattr(game.socket, "map", None), "idle", None)
        if idle and self._idle_map(game):
            # Squads are free and the server still lists missions waiting: say which, with a screenshot, so a
            # mission the bot can't start doesn't wait unseen until the missions refresh.
            report(game, f"[map_missions] squads are free but missions {', '.join(map(str, sorted(idle)))} still "
                         f"wait ({game.save_shot('map-missions-left')})")
            if self.unstartable:
                report(game, f"[map_missions] {self.unstartable} pins opened while looking had no free Start")
        state = getattr(game.socket, "map", None)
        if state is not None:
            state.fresh = False   # this visit saw the list already: it needs no second run
        return self._next_run(game)

    @staticmethod
    def _read_rank(game: Game) -> None:
        """The map rank and the honor towards the next one, for the forecast in Analytics (analytics/goals.py)."""
        from firebot_web.analytics import goals
        try:
            reading = goals.read_rank(game.shot())
            if reading:
                goals.remember_rank(reading)
        except Exception as e:     # noqa: BLE001 - reading the rank must never stop the missions
            print(f"[map_missions] reading the map rank failed: {e}")

    # A finished mission shows a green Claim button in the left list instead of its timer. Claiming opens
    # "Mission Rewards" with a green Okay. Only green buttons are pressed: a running mission's card opens a
    # preview with a red Cancel and an orange gem Speed up, and neither may ever be clicked.
    def _free_speedups(self, game: Game) -> None:
        """Finish for free the running missions in their last minutes: the preview's Speed up then says "Free"
        and costs nothing (v.is_free_speedup: the word and no gem, both). The server's reply confirms it."""
        window = free_window(self.settings).total_seconds()
        for _ in range(PANEL_MAX):
            due = [top for top, left in read_panel(game) if left is not None and left.total_seconds() <= window]
            if not due:
                return
            game.click((100, due[0] + 30), wait=1.5)
            preview = game.shot()
            if v.recognise(preview) != "mission_preview" or not v.is_free_speedup(preview, PREVIEW_SPEEDUP):
                game.back_to("map")
                return   # not free (yet): the mission is collected when it ends
            x1, y1, x2, y2 = PREVIEW_SPEEDUP
            sent = time.time()
            game.click(((x1 + x2) // 2, (y1 + y2) // 2), wait=2.0)
            reply = game.wait_for_message("DoMapMissionSpeedUpReply", since=sent)
            report(game, "[map_missions] finished a mission with the free speed-up" if reply else
                         f"[map_missions] the free speed-up got no reply ({game.save_shot('map-free-no-reply')})")
            click_green(game, REWARDS_POPUP, limit=1)
            if not game.back_to("map") or not reply:
                return

    @staticmethod
    def _free_refresh(game: Game) -> None:
        """Get the next set of missions early when that is free. With no mission waiting or running, the map shows
        an orange button above the "New missions in" timer: it costs gems (about 1 per 35 s left), and in the
        last 3 minutes it says "Free" (seen 2026-12-29). Only the free one is pressed."""
        img = game.shot()
        if v.recognise(img) != "map" or not v.is_free_orange_button(img, NEW_MISSIONS_BUTTON):
            return
        x1, y1, x2, y2 = NEW_MISSIONS_BUTTON
        sent = time.time()
        game.click(((x1 + x2) // 2, (y1 + y2) // 2), wait=2.0)
        reply = game.wait_for_message("DoMapMissionsRefreshReply", since=sent)
        report(game, "[map_missions] got the new missions early with the free button" if reply else
                     f"[map_missions] the free new missions button got no reply "
                     f"({game.save_shot('map-refresh-no-reply')})")
        game.back_to("map")

    def _collect_finished(self, game: Game) -> None:
        for _ in range(PANEL_MAX):
            claims = v.find_green_buttons(game.shot(), PANEL_AREA, min_height=CLAIM_MIN_HEIGHT)
            if not claims:
                return
            game.click(claims[0], wait=2.0)
            if not click_green(game, REWARDS_POPUP, limit=1):
                game.save_shot("map-claim-unexpected")
            if not game.back_to("map"):
                return

    def _start_idle(self, game: Game, framed: bool = True) -> None:
        """Start idle missions until the squads run out. The server's list (game.socket.map) says which
        missions wait and how long each takes; a mission whose pin was seen before is clicked straight away,
        in whichever view shows it clear of the screen's bars. The rest are found by looking, view by view:
        each pin candidate is opened, and only a real mission preview counts."""
        state = getattr(game.socket, "map", None)
        specials = set(getattr(state, "special", None) or ())
        # A special mission (an event's "Mystery mission", gift pin) is an ordinary one that needs a squad (seen
        # 2026-12-23): with every squad out there is nothing to do. With one idle, specials go first.
        self._squads = self._idle_map(game)
        self._banner = True
        if not self._squads:
            return
        idle = getattr(state, "idle", None)
        pins = load_pins() if framed else {}
        self._home = game.shot() if framed else None
        self._shift = (0, 0)
        done: list[tuple[int, int]] = []          # map points already opened this run

        if idle is not None and framed:
            unplaced = {t for t in specials if t in idle and t not in pins}
            if unplaced:
                self._find_specials(game, pins, unplaced)

        if idle is not None and framed:
            sign = -1 if self.longest_first else 1
            known = sorted(((d, t) for t, d in idle.items() if t in pins), key=lambda dt: (dt[1] not in specials, sign * dt[0]))
            for _, mission in known:
                if not self._idle_map(game, banner=self._banner):
                    return
                # The squads may run out during the run (seen 2026-12-23: with a special waiting, every other
                # known pin was then opened for nothing): without one, only a special is worth opening.
                done.append(pins[mission])                 # not opened again when looking below
                point = self._show(game, pins[mission])
                if point is None:
                    report(game, f"[map_missions] mission {mission}: its pin {pins[mission]} can't be shown clear "
                                 f"of the screen's bars")
                elif self._try_start(game, point, pins, pins[mission]) is None:
                    report(game, f"[map_missions] mission {mission}: {self._why}")
                    if self._wrong_pin:
                        # Nothing startable there (seen 2026-12-11: the saved place was wrong): forget it, so
                        # the mission counts as unplaced and is looked for below, which learns its real place.
                        del pins[mission]
                        save_pins(pins)
            idle = game.socket.map.idle
            if idle is not None and not any(t not in pins for t in idle):
                return   # every waiting mission was known: nothing left to look for

        for shift in (VIEW_SHIFTS if framed else ((0, 0),)):
            if not self._idle_map(game, banner=self._banner):
                return
            if framed and not self._go_view(game, shift):
                continue
            # Pins of missions known to be running are not opened again.
            skip = done + [p for t, p in pins.items() if idle is not None and t not in idle]
            startable: list[tuple[timedelta, tuple[int, int], tuple[int, int]]] = []
            for pin in v.find_pin_candidates(game.shot()):
                point = (pin.x, pin.y)
                if framed and not is_clear(point):
                    continue
                at = (point[0] - self._shift[0], point[1] - self._shift[1])
                if any(abs(at[0] - x) <= PIN_NEAR and abs(at[1] - y) <= PIN_NEAR for x, y in skip):
                    continue
                done.append(at)
                if not self._idle_map(game, banner=False):
                    return
                self._squads = self._idle_map(game)
                preview = self._open(game, point)
                taken = self._take_free(game, preview)
                if taken is not None:
                    if framed:
                        pins[taken] = at
                        save_pins(pins)
                elif self._squads and v.recognise(preview) == "mission_preview" and v.is_green(preview, PREVIEW_START):
                    duration = v.read_duration(preview, PREVIEW_TIME)
                    if duration is not None:
                        startable.append((duration, point, at))
                else:
                    self.unstartable += 1
                if not game.back_to("map"):
                    game.go("map")
            startable.sort(key=lambda d: d[0], reverse=self.longest_first)
            for _, point, at in startable:
                if not self._idle_map(game, banner=self._banner):
                    return
                self._try_start(game, point, pins if framed else None, at)
            idle = getattr(getattr(game.socket, "map", None), "idle", None)
            if idle is not None and not any(t not in pins for t in idle):
                return   # the server lists nothing still waiting that hasn't been placed

    def _find_specials(self, game: Game, pins: dict, wanted: set[int]) -> None:
        """Look, view by view, for the pins of special missions whose place isn't known yet, and start each
        one found ("Mystery mission" preview) before any other mission. Pins of other known missions are
        not opened."""
        others = [p for t, p in pins.items() if t not in wanted]
        for shift in VIEW_SHIFTS:
            if not wanted or not self._idle_map(game):
                return
            if not self._go_view(game, shift):
                continue
            for pin in v.find_pin_candidates(game.shot()):
                point = (pin.x, pin.y)
                at = (point[0] - self._shift[0], point[1] - self._shift[1])
                if not is_clear(point) or any(abs(at[0] - x) <= PIN_NEAR and abs(at[1] - y) <= PIN_NEAR
                                              for x, y in others):
                    continue
                if not self._idle_map(game):
                    return
                preview = self._open(game, point)
                mystery = v.recognise(preview) == "mission_preview" and is_mystery(preview)
                if not game.back_to("map"):
                    game.go("map")
                if not mystery:
                    others.append(at)
                    continue
                mission = self._try_start(game, point, pins, at)
                if mission is None:
                    report(game, f"[map_missions] special mission: {self._why}")
                    continue
                wanted.discard(mission)
                others.append(at)
                if not wanted:
                    return

    def _go_view(self, game: Game, shift: tuple[int, int]) -> bool:
        """Drag the map so it sits `shift` (dx, dy) px from its framed place, and check it got there."""
        if shift == self._shift:
            return True
        move = (shift[0] - self._shift[0], shift[1] - self._shift[1])
        start = drag_point(game.shot(), move)
        game.drag(start, (start[0] + move[0], start[1] + move[1]), wait=1.0)

        def off(got):
            return got is None or abs(got[0] - shift[0]) > 10 or abs(got[1] - shift[1]) > 10
        got = view_shift(self._home, game.shot())
        if off(got):
            game.sleep(0.8)                                # the map may still be settling
            got = view_shift(self._home, game.shot())
        if off(got):
            self._shift = (0, 0)
            if not frame_map(game):
                return False
            self._home = game.shot()
            return shift == (0, 0)
        self._shift = shift
        return True

    _why = ""
    unstartable = 0      # pins opened while looking this run that showed no mission with a free Start
    _wrong_pin = False   # the last _try_start opened no mission preview at all

    def _show(self, game: Game, at: tuple[int, int]) -> tuple[int, int] | None:
        """Screen point of the framed-map point `at`, in the first view that shows it clear of the bars."""
        for shift in sorted(VIEW_SHIFTS, key=lambda s: (s != self._shift, s != (0, 0))):
            point = (at[0] + shift[0], at[1] + shift[1])
            if is_clear(point) and self._go_view(game, shift):
                return point
        return None

    @staticmethod
    def _open(game: Game, point: tuple[int, int]) -> np.ndarray:
        """Click a pin and return the screen. A click that opened nothing is tried once more: seen 2026-12-21,
        one press on mission 49's right place opened nothing, the place was forgotten, and the mission then
        waited for hours because looking for it kept missing its pin."""
        game.click(point, wait=1.2)
        preview = game.shot()
        if v.recognise(preview) == "map":
            game.sleep(1.0)
            preview = game.shot()
            # Only pressed again when the map still shows after the wait: a preview that opened late has a
            # gem Speed up, and a second press must never land on it.
            if v.recognise(preview) == "map":
                game.click(point, wait=1.2)
                preview = game.shot()
        return preview

    @staticmethod
    def _idle_map(game: Game, banner: bool = True) -> bool:
        """The map shows (no preview left open) and, with `banner`, squads are idle."""
        img = game.shot()
        if v.recognise(img) != "map":
            if not game.back_to("map"):
                return False
            img = game.shot()
        return not banner or v.has(img, "map_idle_banner")

    def _try_start(self, game: Game, point: tuple[int, int], pins: dict | None,
                   at: tuple[int, int] | None = None) -> int | None:
        """Open the pin at screen `point` and press the free Start. Returns the mission id the server
        confirmed, and remembers the pin's framed-map place `at` for it (`pins` is None when the map
        isn't framed)."""
        at = at or point
        preview = self._open(game, point)
        self._wrong_pin = v.recognise(preview) != "mission_preview"
        taken = self._take_free(game, preview)
        if taken is not None:
            if pins is not None and pins.get(taken) != at:
                pins[taken] = at
                save_pins(pins)
            return taken
        if not getattr(self, "_squads", True):
            self._why = "every squad is out: only a free Speed up could take it"
            game.back_to("map")
            return None
        if self._wrong_pin or not v.is_green(preview, PREVIEW_START):
            self._why = (f"its pin {at} opened '{v.recognise(preview)}', not a mission with a free Start "
                         f"({game.save_shot('map-pin-not-startable', preview)})")
            game.back_to("map")
            return None
        duration = v.read_duration(preview, PREVIEW_TIME)
        sent = time.time()
        game.click(((PREVIEW_START[0] + PREVIEW_START[2]) // 2, (PREVIEW_START[1] + PREVIEW_START[3]) // 2))
        reply = game.wait_for_message("StartMapMissionReply", since=sent)
        game.back_to("map")
        if reply is None:
            self._why = "the server didn't confirm the start (not enough free squads?)"
            return None
        mission = None
        try:
            mission = int(reply.data[0])
        except (IndexError, TypeError, ValueError):
            pass
        report(game, f"[map_missions] started mission {mission} ({duration})")
        learn = getattr(getattr(game.socket, "map", None), "learn_speed", None)
        if learn and mission is not None and duration:
            learn(mission, duration.total_seconds())   # the server's times leave out the mission-time bonus
        if mission is not None and pins is not None and pins.get(mission) != at:
            pins[mission] = at
            save_pins(pins)
        return mission

    def _take_free(self, game: Game, preview: np.ndarray) -> int | None:
        """A preview whose Speed up is free (the word and no gem, v.is_free_speedup) is pressed: an event's
        special mission is taken that way at once, a running one in its last minutes is finished. Returns the
        mission id the server confirmed, None when there was nothing free to press or no reply."""
        if v.recognise(preview) != "mission_preview" or not v.is_free_speedup(preview, PREVIEW_SPEEDUP):
            return None
        x1, y1, x2, y2 = PREVIEW_SPEEDUP
        sent = time.time()
        game.click(((x1 + x2) // 2, (y1 + y2) // 2), wait=2.0)
        reply = game.wait_for_message("DoMapMissionSpeedUpReply", since=sent)
        if reply is None:
            report(game, f"[map_missions] the free speed-up got no reply ({game.save_shot('map-free-no-reply')})")
            game.back_to("map")
            return None
        try:
            mission = int(reply.data[0])
        except (IndexError, TypeError, ValueError):
            mission = None
        report(game, f"[map_missions] took special mission {mission} with the free speed-up"
                     if mission in self._specials_at_start else "[map_missions] finished a mission with the free speed-up")
        click_green(game, REWARDS_POPUP, limit=1)
        game.back_to("map")
        return mission

    def plan_from_data(self, game: Game, commands: set[str] | None = None) -> datetime | None:
        """When to come back after the player's own map actions, from the server's end times alone (no
        screen). Only missions started: the first end's free window. A mission claimed, finished or cancelled
        may have freed a squad: None (look once the player stops). None too when the end times aren't known."""
        if commands and commands - {"StartMapMission"}:
            return None
        ends = getattr(getattr(game.socket, "map", None), "ends", None)
        if not ends:
            return None
        return after_timer(timedelta(seconds=max(30.0, min(ends.values()) - time.time())), self.settings)

    def _next_run(self, game: Game) -> datetime:
        # A special ("Mystery") mission comes with the 6-hourly set of missions, like the others (the player,
        # 2026-12-24): no extra looks for it. It waits for a free squad, which the end times already bring.
        return self._planned(game)

    def _planned(self, game: Game) -> datetime:
        state = getattr(game.socket, "map", None)
        ends = getattr(state, "ends", None)
        if ends and getattr(state, "running", None) is not None:
            # A mission that ended over a minute ago was claimed by now if it could be: its end is stale (seen
            # 2026-12-07, when one made this task run every 12 s for 24 minutes). Forget it.
            for mission in [m for m, end in ends.items() if end < time.time() - 60]:
                state.running.pop(mission, None)
            ends = state.ends
        if ends:
            # The server's own end times: no timer to misread. Back when the first one can be finished for
            # free (its last minutes), or when it ends if that window has already passed.
            left = timedelta(seconds=max(30.0, min(ends.values()) - time.time()))
            return after_timer(left, self.settings)
        refresh_at = getattr(state, "refresh_at", None)
        if ends is not None and getattr(state, "idle", None) == {} and refresh_at and refresh_at > time.time():
            # Nothing runs and nothing waits: back when the button for new missions turns free (_free_refresh).
            return after_timer(timedelta(seconds=refresh_at - time.time()), self.settings)
        remaining = [r for _, r in read_panel(game) if r is not None]
        img = game.shot()
        if remaining:
            return datetime.now() + min(remaining)
        if v.has(img, "map_idle_banner"):
            # Squads idle but nothing startable: wait for the mission refresh.
            return now_plus(v.read_duration(img, NEW_MISSIONS), timedelta(hours=1))
        return datetime.now() + timedelta(minutes=30)
