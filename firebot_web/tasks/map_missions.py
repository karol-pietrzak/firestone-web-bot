"""Map missions (RULES.md §2): collect finished ones, start idle ones longest-first, schedule the next."""

from __future__ import annotations

import time
from datetime import datetime, timedelta

import numpy as np

from firebot_web.game import Game
from firebot_web.tasks.base import Task, now_plus
from firebot_web.tasks.more import click_green
from firebot_web.vision import vision as v

PANEL_TOP, PANEL_STEP, PANEL_MAX = 150, 100, 6     # running-mission list on the left
PREVIEW_TIME = (660, 527, 810, 555)                # "Real time" in the mission preview
PREVIEW_START = (640, 572, 815, 628)               # green "Start mission" (never the orange paid button)
NEW_MISSIONS = (40, 684, 275, 710)                 # "New missions in" timer, bottom left
REWARDS_POPUP = (255, 135, 1025, 485)              # "Mission Rewards" popup with a green Okay
PANEL_AREA = (10, 140, 195, 700)                   # running/finished missions list (green = Claim)
CLAIM_MIN_HEIGHT = 35   # a Claim is ~39 px tall; a running mission's green bar joined to its icon is ~31

# The map keeps the player's zoom and position, so missions can be off-screen or under the panel. Before
# looking for pins the bot zooms all the way out (the whole world then fits) and drags the map to one known
# position, found by the "World of Alandria" label. Pins keep their size at every zoom.
ZOOM_SLIDER = (870, 672, 1062, 708)                # orange fill runs from the left end to the knob
ZOOM_MIN_X = 862                                   # knob dragged here = fully zoomed out
LABEL_HOME = (239, 551)                            # where the label sits when the map is framed
LAND_CENTRE = (668, 385)                           # centre of the land when framed (fallback anchor)
DRAG_FROM = (640, 380)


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

    hsv = cv2.cvtColor(img, cv2.COLOR_BGR2HSV)
    h, s, val = hsv[..., 0], hsv[..., 1], hsv[..., 2]
    land = (~((h >= 98) & (h <= 118) & (s > 120) & (val < 200))).astype(np.uint8)
    for x1, y1, x2, y2 in v.MAP_UI:
        land[y1:y2, x1:x2] = 0
    land = cv2.morphologyEx(land, cv2.MORPH_OPEN, np.ones((15, 15), np.uint8))
    ys, xs = np.nonzero(land)
    if len(xs) < 5000:
        return None
    return (int(np.percentile(xs, 1) + np.percentile(xs, 99)) // 2,
            int(np.percentile(ys, 1) + np.percentile(ys, 99)) // 2)


def zoom_knob_x(img: np.ndarray) -> int | None:
    """x of the zoom slider's knob, or None when fully zoomed out (no orange fill). The +/- signs beside
    the slider are not buttons: only dragging the knob zooms."""
    import cv2

    x1, y1, x2, y2 = ZOOM_SLIDER
    hsv = cv2.cvtColor(img[y1:y2, x1:x2], cv2.COLOR_BGR2HSV)
    orange = (hsv[..., 0] >= 8) & (hsv[..., 0] <= 24) & (hsv[..., 1] > 150) & (hsv[..., 2] > 170)
    xs = np.nonzero(orange)[1]
    return None if len(xs) < 200 else x1 + int(xs.max()) - 12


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
            return False
        score, (x, y) = v.match(img, "map_label")
        if score >= 0.8:
            dx, dy = LABEL_HOME[0] - x, LABEL_HOME[1] - y
            if abs(dx) <= 8 and abs(dy) <= 8:
                return True
        else:
            # The label is off-screen: bring the land to the middle first, then the label shows.
            centre = land_centre(img)
            if centre is None:
                dx, dy = 0, 300        # no land on screen: try bringing it down from above
            else:
                dx, dy = LAND_CENTRE[0] - centre[0], LAND_CENTRE[1] - centre[1]
        game.drag(DRAG_FROM, (DRAG_FROM[0] + dx, DRAG_FROM[1] + dy))
    return False


class MapMissions(Task):
    name = "map_missions"

    @property
    def longest_first(self) -> bool:
        return str(self.settings.get("mission_time_order", "desc")).lower() != "asc"

    def run(self, game: Game) -> datetime:
        game.go("map")
        self._collect_finished(game)
        if not frame_map(game):
            game.save_shot("map-not-framed")
        self._start_idle(game)
        return self._next_run(game)

    # A finished mission shows a green Claim button in the left list instead of its timer. Claiming opens
    # "Mission Rewards" with a green Okay. Only green buttons are pressed: a running mission's card opens a
    # preview with a red Cancel and an orange gem Speed up, and neither may ever be clicked.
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

    def _start_idle(self, game: Game) -> None:
        img = game.shot()
        if not v.has(img, "map_idle_banner"):
            return
        startable: list[tuple[timedelta, v.Pin]] = []
        for pin in v.find_pin_candidates(img):
            game.click((pin.x, pin.y), wait=1.2)
            preview = game.shot()
            if v.recognise(preview) == "mission_preview" and v.is_green(preview, PREVIEW_START):
                duration = v.read_duration(preview, PREVIEW_TIME)
                if duration is not None:
                    startable.append((duration, pin))
            if not game.back_to("map"):
                game.go("map")
        startable.sort(key=lambda d: d[0], reverse=self.longest_first)

        for duration, pin in startable:
            if not v.has(game.shot(), "map_idle_banner"):
                break
            game.click((pin.x, pin.y), wait=1.2)
            preview = game.shot()
            if v.recognise(preview) != "mission_preview" or not v.is_green(preview, PREVIEW_START):
                game.back_to("map")
                continue
            sent = time.time()
            game.click(((PREVIEW_START[0] + PREVIEW_START[2]) // 2, (PREVIEW_START[1] + PREVIEW_START[3]) // 2))
            if game.wait_for_message("StartMapMissionReply", since=sent) is None:
                # Not started: most likely not enough free squads for this one. Try the next.
                game.back_to("map")
                continue
            print(f"[map_missions] started a {duration} mission")
            game.back_to("map")

    def _next_run(self, game: Game) -> datetime:
        remaining = [r for _, r in read_panel(game) if r is not None]
        img = game.shot()
        if remaining:
            return datetime.now() + min(remaining)
        if v.has(img, "map_idle_banner"):
            # Squads idle but nothing startable: wait for the mission refresh.
            return now_plus(v.read_duration(img, NEW_MISSIONS), timedelta(hours=1))
        return datetime.now() + timedelta(minutes=30)
