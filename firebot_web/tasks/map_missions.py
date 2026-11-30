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


class MapMissions(Task):
    name = "map_missions"

    @property
    def longest_first(self) -> bool:
        return str(self.settings.get("mission_time_order", "desc")).lower() != "asc"

    def run(self, game: Game) -> datetime:
        game.go("map")
        self._collect_finished(game)
        self._start_idle(game)
        return self._next_run(game)

    # A finished mission shows a green Claim button in the left list instead of its timer. Claiming opens
    # "Mission Rewards" with a green Okay. Only green buttons are pressed: a running mission's card opens a
    # preview with a red Cancel and an orange gem Speed up, and neither may ever be clicked.
    def _collect_finished(self, game: Game) -> None:
        for _ in range(PANEL_MAX):
            claims = v.find_green_buttons(game.shot(), PANEL_AREA)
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
