"""Opening chests (RULES.md §2): the bag's Chests tab (key B) holds gear, jewel and celestial chests, mystery
boxes, Oracle's gifts and Pharaoh's vaults. All open for free.

A chest is opened from its own window: the chest's picture, what it holds, and a green button with the chest
and "x1" under it (seen 2026-12-07 with one Solar chest). With several chests of a kind the game opens them
together (the player's own openings sent counts up to 13), so the rightmost green button is pressed. Each
opening is confirmed by the server; the rewards show behind a close button, which takes a second to answer.
"""

from __future__ import annotations

import time
from datetime import datetime, timedelta

import numpy as np

from firebot_web.game import Game
from firebot_web.tasks.base import Task, report
from firebot_web.vision import vision as v

CELLS = [(x, y) for y in (130, 218, 305, 393, 480) for x in (1048, 1135, 1222)]   # 3 x 5 grid, left to right
EMPTY_SPREAD = 10.0   # an empty cell is flat brown (colour spread ~0.6); a chest's picture is far above 40
OPEN_REPLIES = ("OpenGearChestReply", "OpenJewelChestReply", "OpenCelestialChestReply", "OpenMysteryBoxReply",
                "OpenOraclesGiftReply", "OpenPharaohsVaultReply")


def filled_cells(img: np.ndarray) -> list[tuple[int, int]]:
    """Centres of the bag cells that hold something."""
    out = []
    for x, y in CELLS:
        cell = img[y - 20:y + 20, x - 20:x + 20].astype(float)
        if cell.std(axis=(0, 1)).mean() > EMPTY_SPREAD:
            out.append((x, y))
    return out


class OpenChests(Task):
    name = "open_chests"
    OPEN_AREA = (310, 520, 970, 680)   # the open button(s): y 563 in a chest window, 626 in the taller Oracle's gift one
    MAX_OPENINGS = 30                  # per run; the rest wait for the next one
    EVERY = timedelta(hours=1)

    def run(self, game: Game) -> datetime:
        game.go("bag_chests")
        opened = []
        for _ in range(self.MAX_OPENINGS):
            img = game.shot()
            cells = filled_cells(img) if v.recognise(img) == "bag_chests" else []
            if not cells:
                break
            game.click(cells[0], wait=1.5)
            buttons = v.find_green_buttons(game.shot(), self.OPEN_AREA)
            if not buttons:
                game.save_shot("chest-no-open-button")
                break
            sent = time.time()
            game.click(max(buttons), wait=1.0)      # the rightmost: all chests of this kind at once
            reply = self._wait_for_reply(game, sent)
            if reply is None:
                game.save_shot("chest-no-reply")
                break
            opened.append(reply.removeprefix("Open").removesuffix("Reply"))
            game.sleep(1.5)                          # the rewards' close button answers only after this
            if not self._close_rewards(game):
                game.save_shot("chest-rewards-not-closed")
                break
        if opened:
            report(game, f"[open_chests] opened {len(opened)}: {', '.join(opened)}")
        return datetime.now() + self.EVERY

    BLANK = (640, 330)   # between the rewards and the chest: nothing to press there

    def _close_rewards(self, game: Game) -> bool:
        """Back to the bag. Most rewards have a close X; a gear chest's (seen 2026-12-07) has none, so then
        Escape, then a tap on an empty spot. If that closes the bag too, it is opened again."""
        if game.back_to("bag_chests"):
            return True
        for act in (lambda: game.press("Escape"), lambda: game.click(self.BLANK)):
            act()
            game.sleep(1.0)
            screen = v.recognise(game.shot())
            if screen == "bag_chests" or game.back_to("bag_chests"):
                return True
            if screen == "main":
                game.go("bag_chests")
                return True
        return False

    @staticmethod
    def _wait_for_reply(game: Game, since: float, timeout: float = 6.0) -> str | None:
        end = time.time() + timeout
        while time.time() < end:
            for name in OPEN_REPLIES:
                if game.socket.seen_since(since, name) is not None:
                    return name
            game.sleep(0.25)
        return None
