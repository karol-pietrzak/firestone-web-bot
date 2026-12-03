"""Tasks that are one claim button on one screen (RULES.md §2)."""

from __future__ import annotations

from firebot_web.game import Game
from firebot_web.tasks.base import ClaimButtonTask
from firebot_web.vision import vision as v


class EngineerTools(ClaimButtonTask):
    name = "engineer_tools"
    min_level = 50
    screen = "engineer"
    button = (1003, 450, 1160, 515)
    timer = (1003, 478, 1160, 512)


class WarfrontLoot(ClaimButtonTask):
    name = "warfront_loot"
    min_level = 50
    screen = "warfront"
    button = (25, 645, 180, 695)
    timer = (20, 520, 185, 555)


class GuardianTraining(ClaimButtonTask):
    """Train the configured guardian (0 Vermilion, 1 Grace, 2 Ankaa, 3 Azhar) with the free Train button.

    The Strange Dust "Enlightenment" option is not automated yet.
    """

    name = "guardian_training"
    screen = "magic_quarter"
    button = (678, 497, 860, 567)
    timer = (678, 530, 860, 565)
    PORTRAITS = [(477, 665), (590, 665), (690, 665), (790, 665)]
    HEADING = (757, 428)   # "Strengthen guardian attributes" where button and timer above were measured

    def rects(self, img):
        """The panel moves (37 px left, 20 down) when the guardian shown is the active one: place the button
        by the heading's position."""
        score, (cx, cy) = v.match(img, "screen_magic_quarter")
        if score < 0.8:
            return self.button, self.timer
        h, w = v.template("screen_magic_quarter").shape[:2]
        dx, dy = cx - w // 2 - self.HEADING[0], cy - h // 2 - self.HEADING[1]
        move = lambda r: (r[0] + dx, r[1] + dy, r[2] + dx, r[3] + dy)
        return move(self.button), move(self.timer)

    def before_claim(self, game: Game) -> None:
        index = self.settings.get("guardian_index")
        if isinstance(index, int) and 0 <= index < len(self.PORTRAITS):
            game.click(self.PORTRAITS[index])
            # A locked guardian opens a "locked" popup instead: close it and train whoever is shown. If it
            # can't be closed, run() sees the covered screen and does nothing.
            game.back_to(self.screen)
