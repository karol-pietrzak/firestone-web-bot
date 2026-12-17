"""Active guardian by stage (RULES.md §2): Ankaa early in a run, the hardest hitter after that.

When to hand over follows Ankaa's damage (setting follow_pace, on): she stays while the run climbs as fast with
her as it did with the late guardians at the same stage in the last runs (analytics/stage_pace.py), and hands
over when she is slower, or stuck on one stage for STUCK seconds. Off, she hands over at a fixed stage.

Early in a run Ankaa's area attack kills whole waves in one hit, so the run climbs faster than with a stronger
single-target guardian. Once the enemies outlast one hit (around stage 1300 on 2026-12-09) the guardian with
the most damage does better. The stage where that happens is a setting. After a switch the new guardian's
card on the bottom bar is bought in "Upgrade max" mode, so it catches up with the heroes at once.

The game's own data (saved every few seconds) says the stage and the active guardian, so the bot goes to the
Magic quarter only when a switch is due. There every guardian has a portrait along the bottom; the one shown
has its damage under "Main attributes" (after a sword icon), and a green "Set active" button unless it is
already the active one. A guardian the player hasn't unlocked has a grey portrait (clicking it opens only its
unlock condition), so the bot never picks one, and remembers which are locked so that a player without Ankaa
gets no trip to the Magic quarter for her (rechecked once a day: she may be unlocked by then). The attributes panel is laid out differently by evolution (seen 2026-12-09: wider,
with Biography inside it, at Evolution 5), so the damage is found next to the sword wherever it is.
"""

from __future__ import annotations

import json
import time
from datetime import datetime, timedelta

import cv2
import numpy as np

from firebot_web.config import ROOT
from firebot_web.game import Game
from firebot_web.tasks.base import Task, report
from firebot_web.tasks.fillers import GUARDIAN_CARD, UPGRADE_CARDS, card_affordable, ensure_mode, upgrade_mode
from firebot_web.vision import vision as v

# Guardians by the number the game's saves give them (curGuardian), which is not their order on screen: set
# one by one on 2026-12-09, Grace saved 0, Vermilion 1, Ankaa 2.
GRACE, VERMILION, ANKAA, AZHAR = 0, 1, 2, 3
NAMES = {GRACE: "Grace", VERMILION: "Vermilion", ANKAA: "Ankaa", AZHAR: "Azhar"}
PORTRAITS = {VERMILION: (477, 665), GRACE: (590, 665), ANKAA: (690, 665), AZHAR: (790, 665)}   # left to right
DAMAGE_AREA = (450, 230, 950, 460)    # where the attributes panel's "Main attributes" can be
DAMAGE_TEXT = (42, -2, 182, 32)       # the damage, e.g. 3.01e165, from the sword icon's top left
SET_ACTIVE = (180, 488, 352, 542)
LOCKED_FILE = ROOT / "data" / "guardians.json"   # {"locked": [codes], "seen": time}: from the last visit
LOCKED_FOR = 24 * 3600                          # how long that is trusted
LEFT_FILE = ROOT / "data" / "guardian_run.json"  # {"left_ankaa": run start}: no way back to her in that run
PACE_WINDOW = 300     # seconds of Ankaa's climb compared
STUCK = 180           # seconds on one stage with Ankaa: hand over
MARGIN = 1.1          # she may be this much slower (the late guardians' pace varies from run to run)
MIN_STAGE = 200       # below it the run only starts: Ankaa stays


def locked_guardians(img: np.ndarray) -> set[int]:
    """Guardians whose portrait is grey (not unlocked yet): colour saturation ~0, owned ones 130-200."""
    hsv = cv2.cvtColor(img, cv2.COLOR_BGR2HSV)
    return {code for code, (x, y) in PORTRAITS.items() if hsv[y - 25:y + 25, x - 30:x + 30, 1].mean() < 40}


def known_locked(game=None) -> set[int]:
    """Locked guardians: from the server's list of the player's guardians if it arrived, else as last seen in
    the Magic quarter within LOCKED_FOR, else none known."""
    owned = getattr(getattr(getattr(game, "socket", None), "timers", None), "guardians", None)
    if isinstance(owned, set) and owned:
        return set(PORTRAITS) - owned
    try:
        data = json.loads(LOCKED_FILE.read_text())
        if time.time() - float(data["seen"]) < LOCKED_FOR:
            return {int(c) for c in data["locked"]}
    except (OSError, ValueError, KeyError, TypeError):
        pass
    return set()


def remember_locked(locked: set[int]) -> None:
    LOCKED_FILE.parent.mkdir(parents=True, exist_ok=True)
    LOCKED_FILE.write_text(json.dumps({"locked": sorted(locked), "seen": time.time()}))


def shown_is_active(img: np.ndarray) -> bool:
    """The guardian shown is the active one: its screen, without the green "Set active" button."""
    return v.recognise(img) == "magic_quarter" and not v.is_green(img, SET_ACTIVE)


def read_damage(img: np.ndarray) -> float | None:
    """log10 of the shown guardian's damage; None if the sword before it isn't seen."""
    score, (cx, cy) = v.match(img, "guardian_damage_icon", DAMAGE_AREA)
    if score < 0.85:
        return None
    h, w = v.template("guardian_damage_icon").shape[:2]
    x, y = cx - w // 2, cy - h // 2
    dx1, dy1, dx2, dy2 = DAMAGE_TEXT
    return v.read_magnitude(img, (x + dx1, y + dy1, x + dx2, y + dy2))


class GuardianSwitch(Task):
    name = "guardian_switch"
    AFTER = timedelta(minutes=2)       # the game's next save says the new guardian
    RETRY = timedelta(minutes=10)

    def __init__(self, settings=None):
        super().__init__(settings)
        self._skip_run: float | None = None    # gave up for this run (e.g. Ankaa locked)

    @property
    def switch_stage(self) -> int:
        return int(self.settings.get("switch_stage", 1300))

    @property
    def late(self):
        return self.settings.get("late_guardian", "strongest")

    @property
    def follow(self) -> bool:
        return bool(self.settings.get("follow_pace", True))

    def target(self, stage: int, locked: set[int] | None = None):
        """With a fixed switch stage: Ankaa below it (unless she is locked), then the late choice."""
        locked = known_locked() if locked is None else locked
        return ANKAA if stage < self.switch_stage and ANKAA not in locked else self.late

    @staticmethod
    def _left_run() -> float | None:
        try:
            return json.loads(LEFT_FILE.read_text())["left_ankaa"]
        except (OSError, ValueError, KeyError, TypeError):
            return None

    @staticmethod
    def _remember_left(run) -> None:
        LEFT_FILE.parent.mkdir(parents=True, exist_ok=True)
        LEFT_FILE.write_text(json.dumps({"left_ankaa": run}))

    def ankaa_done(self, game) -> str | None:
        """Why Ankaa should hand over now, or None while she climbs as fast as the late guardians did here."""
        socket = game.socket
        stage, now = socket.stage, time.time()
        if stage is None or stage < MIN_STAGE:
            return None
        stuck = now - getattr(socket, "stage_since", now)
        if stuck >= STUCK:
            return f"stuck on stage {stage} for {stuck / 60:.0f} min"
        pace = getattr(socket, "pace", None)
        late = pace.late_seconds_per_stage(stage) if pace else None
        hers = pace.seconds_per_stage_now(ANKAA, socket.last_empowerment, PACE_WINDOW, now) if pace else None
        if late is None or hers is None or hers <= late * MARGIN:
            return None
        return f"{hers:.1f} s a stage with her, {late:.1f} s with the others here"

    def decide(self, game, locked: set[int]):
        """(guardian wanted, why) when a switch is due, else None. From the game's data alone."""
        socket = game.socket
        stage, active, run = socket.stage, socket.guardian, getattr(socket, "last_empowerment", None)
        why = None
        if not self.follow:
            want = self.target(stage, locked)
        elif active == ANKAA:
            why = self.ankaa_done(game)
            want = self.late if why else ANKAA
        else:
            pace = getattr(socket, "pace", None)
            early = stage < MIN_STAGE or pace is None or pace.late_seconds_per_stage(stage) is None
            back = ANKAA not in locked and run != self._left_run() and early
            want = ANKAA if back else self.late
        if want == "strongest":
            return (want, why) if active == ANKAA else None
        return (want, why) if active != want and want not in locked else None

    def needed(self, game) -> bool:
        """Whether a switch is due, from the game's data alone (checked often: no screen is touched)."""
        socket = getattr(game, "socket", None)
        stage, active = getattr(socket, "stage", None), getattr(socket, "guardian", None)
        if stage is None or active is None:
            return False
        if self._skip_run is not None and self._skip_run == getattr(socket, "last_empowerment", None):
            return False
        return self.decide(game, known_locked(game)) is not None

    def run(self, game: Game) -> datetime:
        socket = game.socket
        stage, active = socket.stage, socket.guardian
        if stage is None or active is None or not self.needed(game):
            return datetime.now() + self.AFTER
        game.go("magic_quarter")
        owned = getattr(getattr(socket, "timers", None), "guardians", None)
        locked = set(PORTRAITS) - owned if isinstance(owned, set) and owned else locked_guardians(game.shot())
        remember_locked(locked)
        decision = self.decide(game, locked)
        if decision is None:                       # nothing to do after all (e.g. Ankaa turned out locked)
            want = self.late if self.follow else self.target(stage, locked)
            if want in locked:
                report(game, f"[guardian] {NAMES.get(want, want)} isn't unlocked yet; the active guardian stays")
            return datetime.now() + self.AFTER
        want, slower = decision
        damage: dict[int, float] = {}
        if want == "strongest":
            for code in (c for c in (VERMILION, GRACE, AZHAR) if c not in locked):
                img = self._show(game, code)
                value = read_damage(img) if img is not None else None
                if value is not None:
                    damage[code] = value
            if not damage:
                return self._give_up(game, "could not read any guardian's damage")
            want = max(damage, key=damage.get)
        img = self._show(game, want)
        if img is None:
            return self._give_up(game, f"{NAMES.get(want, want)} can't be chosen (locked?)")
        if not shown_is_active(img):
            if not v.is_green(img, SET_ACTIVE):
                return self._give_up(game, f"no Set active button for {NAMES.get(want, want)}")
            x1, y1, x2, y2 = SET_ACTIVE
            game.click(((x1 + x2) // 2, (y1 + y2) // 2), wait=1.5)
            if not shown_is_active(game.shot()):
                game.save_shot("guardian-not-set")
                report(game, f"[guardian] {NAMES.get(want, want)} did not become active")
                return datetime.now() + self.RETRY
        socket.guardian = want             # until the game's next save says so itself
        if active == ANKAA and want != ANKAA and self.follow:
            self._remember_left(getattr(socket, "last_empowerment", None))
        why = "Ankaa's area attack" if want == ANKAA else "the most damage" if damage else "your choice"
        if slower:
            why = f"Ankaa slowed down: {slower}; {why}"
        seen = ", ".join(f"{NAMES[c]} {10 ** (d % 1):.1f}e{int(d)}" for c, d in sorted(damage.items(), key=lambda kv: -kv[1]))
        upgraded = self._upgrade_max(game)
        report(game, f"[guardian] stage {stage}: {NAMES.get(want, want)} is now the active guardian ({why}"
                     f"{'; damage ' + seen if seen else ''})"
                     f"{'; upgraded to max' if upgraded else '; not enough gold to upgrade it'}")
        return datetime.now() + self.AFTER

    @staticmethod
    def _upgrade_max(game: Game) -> bool:
        """Buy the new guardian every level the gold pays for: its card in "Upgrade max" mode. The upgrade
        button is put back in the mode it was in."""
        game.home()
        before = upgrade_mode(game.shot())
        if not ensure_mode(game, "max"):
            return False
        img = game.shot()
        card = UPGRADE_CARDS[GUARDIAN_CARD]
        bought = card_affordable(img, card)
        if bought:
            x1, y1, x2, y2 = card
            game.click(((x1 + x2) // 2, (y1 + y2) // 2), wait=0.6)
        if before and before != "max":
            ensure_mode(game, before)
        return bought

    def _show(self, game: Game, code: int) -> np.ndarray | None:
        """Click a guardian's portrait; its screen, or None if something else opened (a locked guardian)."""
        game.click(PORTRAITS[code], wait=1.0)
        img = game.shot()
        if v.recognise(img) == "magic_quarter":
            return img
        game.back_to("magic_quarter")
        return None

    def _give_up(self, game: Game, why: str) -> datetime:
        """Not again in this run: a new run (empowerment) tries again."""
        self._skip_run = getattr(game.socket, "last_empowerment", None)
        report(game, f"[guardian] {why} ({game.save_shot('guardian')}); trying again next run")
        return datetime.now() + self.RETRY
