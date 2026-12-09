"""Active guardian by stage (RULES.md §2): Ankaa early in a run, the hardest hitter after that.

Early in a run Ankaa's area attack kills whole waves in one hit, so the run climbs faster than with a stronger
single-target guardian. Once the enemies outlast one hit (around stage 1300 on 2026-12-09) the guardian with
the most damage does better. The stage where that happens is a setting. After a switch the new guardian's
card on the bottom bar is bought in "Upgrade max" mode, so it catches up with the heroes at once.

The game's own data (saved every few seconds) says the stage and the active guardian, so the bot goes to the
Magic quarter only when a switch is due. There every guardian has a portrait along the bottom; the one shown
has its damage under "Main attributes", and a green "Set active" button unless it is already the active one
(seen 2026-12-09; the attributes panel then sits 37 px left and 20 px lower).
"""

from __future__ import annotations

from datetime import datetime, timedelta

import numpy as np

from firebot_web.game import Game
from firebot_web.tasks.base import Task, report
from firebot_web.tasks.fillers import GUARDIAN_CARD, UPGRADE_CARDS, card_affordable, ensure_mode, upgrade_mode
from firebot_web.vision import vision as v

ANKAA = 2
NAMES = {0: "Vermilion", 1: "Grace", 2: "Ankaa", 3: "Azhar"}
PORTRAITS = {0: (477, 665), 1: (590, 665), 2: (690, 665), 3: (790, 665)}
HEADING = (757, 428)                  # top left of "Strengthen guardian attributes" when not the active one
DAMAGE = (650, 314, 790, 348)         # "Main attributes": the damage, e.g. 3.01e165 (same layout)
SET_ACTIVE = (180, 488, 352, 542)


def panel_offset(img: np.ndarray) -> tuple[int, int] | None:
    """How far the attributes panel sits from where it is for a guardian that isn't active; None if unseen."""
    score, (cx, cy) = v.match(img, "screen_magic_quarter")
    if score < 0.8:
        return None
    h, w = v.template("screen_magic_quarter").shape[:2]
    return cx - w // 2 - HEADING[0], cy - h // 2 - HEADING[1]


def shown_is_active(img: np.ndarray) -> bool:
    offset = panel_offset(img)
    return offset is not None and offset != (0, 0)


def read_damage(img: np.ndarray) -> float | None:
    """log10 of the shown guardian's damage."""
    offset = panel_offset(img)
    if offset is None:
        return None
    dx, dy = offset
    x1, y1, x2, y2 = DAMAGE
    return v.read_magnitude(img, (x1 + dx, y1 + dy, x2 + dx, y2 + dy))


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

    def target(self, stage: int):
        return ANKAA if stage < self.switch_stage else self.late

    def needed(self, game) -> bool:
        """Whether a switch is due, from the game's data alone (checked often: no screen is touched)."""
        socket = getattr(game, "socket", None)
        stage, active = getattr(socket, "stage", None), getattr(socket, "guardian", None)
        if stage is None or active is None:
            return False
        if self._skip_run is not None and self._skip_run == getattr(socket, "last_empowerment", None):
            return False
        want = self.target(stage)
        if want == "strongest":
            return active == ANKAA
        return active != want

    def run(self, game: Game) -> datetime:
        socket = game.socket
        stage, active = socket.stage, socket.guardian
        if stage is None or active is None or not self.needed(game):
            return datetime.now() + self.AFTER
        want = self.target(stage)
        game.go("magic_quarter")
        damage: dict[int, float] = {}
        if want == "strongest":
            for code in (0, 1, 3):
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
        why = "Ankaa's area attack" if want == ANKAA else "the most damage" if damage else "your choice"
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
