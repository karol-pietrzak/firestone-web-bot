"""Opening chests (RULES.md §2): the bag's Chests tab (key B) holds gear, jewel and celestial chests, mystery
boxes, Oracle's gifts and Pharaoh's vaults. All open for free.

A chest is opened from its own window: the chest's picture, what it holds, and a green button with the chest
and "x1" under it (seen 2026-12-07 with one Solar chest). With several chests of a kind the game opens them
together (the player's own openings sent counts up to 13), so the rightmost green button is pressed. Each
opening is confirmed by the server; the rewards show behind a close button, which takes a second to answer.
A gear chest that brought an item better than the one a hero wears shows "New items" with an Equip button
and no X (seen 2026-12-08); nothing else closes it, so Equip is pressed: the game offers it only for upgrades.
"""

from __future__ import annotations

import time
from collections import Counter
from datetime import datetime, timedelta

import numpy as np

from firebot_web.analytics import loot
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
        opened, self.equipped, found = [], 0, Counter()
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
            name, msg = reply
            opened.append(name.removeprefix("Open").removesuffix("Reply"))
            found += loot.contents(getattr(msg, "data", None))
            game.sleep(1.5)                          # the rewards' close button answers only after this
            if not self._close_rewards(game):
                game.save_shot("chest-rewards-not-closed")
                break
        if opened:
            equipped = f"; equipped {self.equipped} better gear item(s)" if self.equipped else ""
            got = f"; got {loot.describe(found)}" if found else ""
            report(game, f"[open_chests] opened {len(opened)}: {', '.join(opened)}{got}{equipped}")
        return datetime.now() + self.EVERY

    BLANK = (640, 330)   # between the rewards and the chest: nothing to press there
    NEW_ITEMS = (440, 90, 700, 210)      # where the "New items" title of a gear upgrade sits
    EQUIP_AREA = (540, 560, 740, 620)    # its green Equip button

    def _equip_new_items(self, game: Game) -> bool:
        """Press Equip on a "New items" window (better gear from a gear chest); whether it was there."""
        img = game.shot()
        if v.match(img, "gear_new_items", self.NEW_ITEMS)[0] < 0.85:
            return False
        buttons = v.find_green_buttons(img, self.EQUIP_AREA)
        if not buttons:
            return False
        game.click(buttons[0], wait=1.5)
        self.equipped = getattr(self, "equipped", 0) + 1
        return True

    def _close_rewards(self, game: Game) -> bool:
        """Back to the bag. Most rewards have a close X; a gear chest's (seen 2026-12-07) has none, so then
        Escape, then a tap on an empty spot. Better gear ("New items") is equipped, as it has no other way
        out; that window can come only after the rewards (2026-12-09), so it is looked for after every step.
        If the bag closes too, it is opened again."""
        steps = [None, lambda: game.press("Escape"), lambda: game.click(self.BLANK)]
        for step in steps:
            if step is not None:
                step()
                game.sleep(1.0)
            for _ in range(3):                   # one window per hero that got better gear
                if not self._equip_new_items(game):
                    break
            screen = v.recognise(game.shot())
            if screen == "bag_chests" or game.back_to("bag_chests"):
                return True
            if screen == "main":
                game.go("bag_chests")
                return True
        return False

    @staticmethod
    def _wait_for_reply(game: Game, since: float, timeout: float = 6.0):
        """(reply name, the message) once the server has answered the opening, else None."""
        end = time.time() + timeout
        while time.time() < end:
            for name in OPEN_REPLIES:
                msg = game.socket.seen_since(since, name)
                if msg is not None:
                    return name, msg
            game.sleep(0.25)
        return None
