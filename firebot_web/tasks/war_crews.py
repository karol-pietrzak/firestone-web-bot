"""War machine crews (RULES.md §2): put the heroes on the war machines the crew advice recommends.

The way there (seen 2026-12-08): the war front's campaign map opens centred on the current mission; clicking it
opens the mission's window (never its Fight button), whose "Battle formation" opens the Squad screen. Each
machine sits on a fixed spot of that screen with its crew in a row and a green pencil that opens "Select crew":
the machine's heroes in a row at the top ("Selected heroes"), and below them the heroes free to choose plus its
own. Clicking a selected hero takes them off; clicking a free one puts them on; the window's Save changes keeps
that in the squad, and the Squad screen's Save changes sends it all to the server (ChangeWarMachinesFormation).

Heroes are told apart by their portraits. Right after the game loads, a machine's "Selected heroes" are shown
in the order the game's data lists them, so each portrait is learnt from there (and kept in
data/hero_portraits). Later the order on screen can differ from the data, so then nothing is learnt; a hero
the bot needs but has never seen makes it reload the game once. A hero on no machine never shows there, so
they are learnt by elimination in the list of free heroes: the one card no known portrait matches. Whatever happens, the result is checked
against what the game sends to the server.
"""

from __future__ import annotations

import time
from datetime import datetime, timedelta
from pathlib import Path

import cv2
import numpy as np

from firebot_web.analytics import crews as advice
from firebot_web.analytics import squad as machines
from firebot_web.config import ROOT
from firebot_web.game import Game
from firebot_web.tasks.base import Task, report
from firebot_web.vision import vision as v

PORTRAITS = ROOT / "data" / "hero_portraits"
MISSION = (640, 357)                  # the campaign map is centred on the current mission
BATTLE_FORMATION = (925, 91)
SQUAD_SAVE = (767, 56)
SQUAD_CLOSE = (1226, 38)
CREW_SAVE = (1114, 144)
CREW_CLOSE = (1238, 30)
# Blank space of the crew window, between the two rows: the mouse rests there after a click, since the card under
# it is drawn highlighted and the next hero sliding into that place didn't match its portrait (seen 2026-12-25).
REST = (640, 280)
# The pencil of the machine on each squad spot (spotIndex in the game's data), with 4 seats. Each extra seat
# (engineer level 30, 60) widens the crew row and moves the pencil right (by 26 px at 5 seats, seen 2026-12-25):
# it is looked for along its row.
PENCILS = {0: (836, 585), 1: (836, 390), 2: (425, 683), 3: (404, 293), 4: (383, 488)}
PENCIL_REACH = 80
# "Choose your war machines" on the right of the Squad screen: a card per machine owned, by the game's code, two
# in a row; a green tick on the cards in the squad (seen 2026-12-25 with 8 machines). More than 8 would scroll.
MACHINE_CARD = (1000, 145)
MACHINE_CARD_STEP = (110, 109)
MACHINE_CARDS_SHOWN = 8


def find_pencil(img: np.ndarray, spot: int) -> tuple[int, int] | None:
    """The centre of the green pencil on a squad spot's crew row, from its 4-seat place to PENCIL_REACH right."""
    x, y = PENCILS[spot]
    x1, y1, x2, y2 = x - 30, y - 24, x + PENCIL_REACH + 30, y + 24
    mask = v._green_mask(cv2.cvtColor(img[y1:y2, x1:x2], cv2.COLOR_BGR2HSV)).astype(np.uint8)
    n, _, stats, centroids = cv2.connectedComponentsWithStats(mask)
    # The pencil is the first pencil-sized green shape from the left: the grass right of the row is green too.
    blobs = [centroids[i] for i in range(1, n)
             if stats[i][4] >= 600 and 30 <= stats[i][2] <= 56 and 30 <= stats[i][3] <= 60
             and stats[i][4] / (stats[i][2] * stats[i][3]) > 0.6]
    if not blobs:
        # A machine with nobody on it shows a wide green "Select crew" button in its row's place instead
        # (seen 2026-12-25), centred under the machine.
        buttons = v.find_green_buttons(img, (max(0, x - 420), y - 40, x + 60, min(img.shape[0], y + 40)))
        return buttons[0] if buttons else None
    cx, cy = min(blobs, key=lambda c: c[0])
    return x1 + int(cx), y1 + int(cy)
# "Selected heroes": a card per seat and a padlock for the next one (none at 6 seats), 107 px apart and centred
# on x 636 (seen 2026-12-25: at 4 seats the first card is at 422, at 5 at 369).
SELECTED_AREA = (310, 118, 960, 222)


def machine_card(index: int) -> tuple[int, int]:
    return (MACHINE_CARD[0] + MACHINE_CARD_STEP[0] * (index % 2), MACHINE_CARD[1] + MACHINE_CARD_STEP[1] * (index // 2))


def machine_ticked(img: np.ndarray, index: int) -> bool:
    """Whether the card carries the green tick of a machine in the squad (top right of the card; the stars and a
    green card's own background are told apart by their size)."""
    x, y = machine_card(index)
    hsv = cv2.cvtColor(img[y - 50:y - 15, x + 14:x + 56], cv2.COLOR_BGR2HSV)
    mask = cv2.inRange(hsv, (40, 120, 150), (85, 255, 255))
    n, _, stats, _ = cv2.connectedComponentsWithStats(mask)
    return any(18 <= w <= 32 and 12 <= h <= 24 and 120 <= a <= 300 for _, _, w, h, a in stats[1:n])


def selected_cards(seats: int = 4) -> list[tuple[int, int]]:
    """Centres of the "Selected heroes" cards, left to right, for a machine with this many seats."""
    cards = min(seats + 1, 6)
    return [(round(636 - 107 * (cards - 1) / 2 + 107 * i), 170) for i in range(seats)]
LIST_AREA = (300, 330, 1250, 600)
FACE = (-38, -22, 18, 20)             # the face on a hero card, clear of its stars, tick and level
MATCH = 0.85
# Where the cards of the list can be: rows of 8, 112 px apart (the second row's place is assumed: a card missed
# there only makes the count disagree, and then nothing is learnt).
LIST_CARDS = [(359 + 112 * i, 390 + 112 * j) for j in range(2) for i in range(8)]
PANEL = np.array([118, 151, 193])     # the list's empty background (BGR)


def face(img: np.ndarray, centre: tuple[int, int]) -> np.ndarray:
    x, y = centre
    return img[y + FACE[1]:y + FACE[3], x + FACE[0]:x + FACE[2]].copy()


def list_cards(img: np.ndarray) -> list[tuple[int, int]]:
    """Centres of the hero cards shown in the list of the crew window."""
    out = []
    for centre in LIST_CARDS:
        patch = face(img, centre).astype(int)
        if patch.size and (np.abs(patch - PANEL).max(axis=2) <= 12).mean() < 0.5:
            out.append(centre)
    return out


def find_face(img: np.ndarray, portrait: np.ndarray, area: tuple[int, int, int, int]) -> tuple[int, int] | None:
    """Centre of the card showing this portrait inside `area`, or None."""
    x1, y1, x2, y2 = area
    result = cv2.matchTemplate(img[y1:y2, x1:x2], portrait, cv2.TM_CCOEFF_NORMED)
    _, score, _, at = cv2.minMaxLoc(result)
    return (x1 + at[0] - FACE[0], y1 + at[1] - FACE[1]) if score >= MATCH else None


class Portraits:
    def __init__(self, folder: Path = PORTRAITS):
        self.folder = folder

    def get(self, hero: int) -> np.ndarray | None:
        path = self.folder / f"{hero}.png"
        return cv2.imread(str(path)) if path.exists() else None

    def learn(self, img: np.ndarray, heroes: list[int], seats: int = 4) -> None:
        """Keep the portraits of a crew shown in the game's own order (just after a load)."""
        self.folder.mkdir(parents=True, exist_ok=True)
        for hero, centre in zip(heroes, selected_cards(seats)):
            if self.get(hero) is None:
                cv2.imwrite(str(self.folder / f"{hero}.png"), face(img, centre))

    def learn_unknown(self, img: np.ndarray, shown: set[int]) -> int | None:
        """Learn the one portrait missing among the heroes the list shows (the machine's own crew and every hero
        on no machine) by elimination: when every other card matches a known portrait, the card left is theirs.
        A hero on no machine never shows in a "Selected heroes" row, so this is the only way to learn them.
        Returns the hero learnt, or None."""
        missing = [h for h in shown if self.get(h) is None]
        cards = list_cards(img)
        if len(missing) != 1 or len(cards) != len(shown):
            return None
        found = [find_face(img, self.get(h), LIST_AREA) for h in shown if h != missing[0]]
        if None in found:
            return None
        left = [c for c in cards if all(abs(c[0] - x) > 30 or abs(c[1] - y) > 30 for x, y in found)]
        if len(left) != 1:
            return None
        self.folder.mkdir(parents=True, exist_ok=True)
        cv2.imwrite(str(self.folder / f"{missing[0]}.png"), face(img, left[0]))
        return missing[0]

    def unknown_cards(self, img: np.ndarray, shown: set[int]) -> list[tuple[int, int]] | None:
        """The list's cards no known portrait of the heroes shown matches, or None when the count disagrees with
        the heroes shown whose portrait isn't known."""
        missing = [h for h in shown if self.get(h) is None]
        cards = list_cards(img)
        if len(cards) != len(shown):
            return None
        found = [find_face(img, self.get(h), LIST_AREA) for h in shown if h not in missing]
        if None in found:
            return None
        left = [c for c in cards if all(abs(c[0] - x) > 30 or abs(c[1] - y) > 30 for x, y in found)]
        return left if len(left) == len(missing) else None

    def forget(self) -> None:
        for f in self.folder.glob("*.png"):
            f.unlink()


class CrewError(Exception):
    pass


class WarMachineCrews(Task):
    name = "war_machine_crews"
    min_level = 50
    manual = True                      # the Analytics button runs it even while it is switched off
    EVERY = timedelta(hours=1)

    def __init__(self, settings=None, portraits: Portraits | None = None):
        super().__init__(settings)
        self.portraits = portraits or Portraits()
        self.owned: set[int] = set()
        self.seats = 4
        self.machine_codes: list[int] = []

    def run(self, game: Game) -> datetime:
        later = datetime.now() + self.EVERY
        store = getattr(game, "snapshot", None)
        if store is None:
            return later
        swaps, extra = self._machine_swaps(store)
        plan = advice.from_store(store, self.settings.get("machine_order"), swaps, extra)
        if not plan.get("ready") or not (plan.get("changes") or swaps):
            return later
        formation = advice.formation_of(store)
        if formation is None:
            return later
        crews, spots, fresh = formation
        got = advice.inputs(store)
        self.owned = {int(h["code"]) for h in got[0]} if got else set()
        target = {m["code"]: m["codes_best"] for m in plan["machines"]}
        self.seats = plan.get("seats") or max((len(c) for c in crews.values()), default=4)
        moving_in = {h for code in target for h in set(target[code]) - set(crews.get(code, []))}
        seated = {h for crew in crews.values() for h in crew}
        unknown = [h for h in moving_in if self.portraits.get(h) is None and h in seated]   # the rest: by elimination
        if unknown and not fresh:
            # The order on screen may not be the data's: reload once so the portraits can be learnt.
            report(game, "[crews] reloading the game once to learn the heroes' portraits")
            if not game.reload_game():
                return later
            formation = advice.formation_of(store)
            if formation is None or not formation[2]:
                return later
            crews, spots, fresh = formation
        try:
            self._apply(game, crews, spots, fresh, target, swaps)
        except CrewError as e:
            report(game, f"[crews] could not change the crews: {e} ({game.save_shot('crews')})")
            self._leave(game)
            return later
        self._leave(game)
        return later

    def _machine_swaps(self, store) -> tuple[list[tuple[int, int]], dict[int, float]]:
        """The machines to swap ("Choose the machines too"), and the estimated strength of the incoming ones."""
        if not self.settings.get("choose_machines"):
            return [], {}
        advice_now = machines.from_store(store)
        if not advice_now.get("ready"):
            return [], {}
        owned = machines.owned(store)
        self.machine_codes = [m["code"] for m in owned]
        measured = {int(c): b for c, b in ((store.get("MachineBases") or {}).get("bases") or {}).items()}
        power = machines.strengths(owned, measured)
        return advice_now["swaps"], {new: power[new][0] for _, new in advice_now["swaps"] if new in power}

    # --- the screens ----------------------------------------------------------------------------------------

    def _open_squad(self, game: Game) -> None:
        game.go("warfront")
        game.click(MISSION, wait=2.0)
        if not game.wait_for("wm_mission", timeout=4):
            raise CrewError("the campaign mission's window did not open")
        game.click(BATTLE_FORMATION, wait=2.0)
        if not game.wait_for("wm_squad", timeout=5):
            raise CrewError("the Squad screen did not open")

    def _open_crew(self, game: Game, spot: int) -> np.ndarray:
        at = find_pencil(game.shot(), spot)
        if at is None:
            raise CrewError(f"no crew button on squad spot {spot}")
        game.click(at, wait=1.5)
        if not game.wait_for("wm_crew", timeout=4):
            raise CrewError("the crew window did not open")
        return game.shot()

    def _save_crew(self, game: Game) -> None:
        if v.is_green(game.shot(), (1020, 118, 1210, 170)):
            game.click(CREW_SAVE, wait=1.5)
        else:
            game.click(CREW_CLOSE, wait=1.5)
        if not game.wait_for("wm_squad", timeout=4):
            raise CrewError("the crew window did not close")

    def _swap_machines(self, game: Game, swaps: list[tuple[int, int]]) -> None:
        """Untick each outgoing machine's card, then tick the incoming one's: it takes the free squad spot."""
        codes = self.machine_codes
        if len(codes) > MACHINE_CARDS_SHOWN:
            raise CrewError(f"{len(codes)} machines: the machine list scrolls, which the bot doesn't know yet")
        for gone, new in swaps:
            for code, ticked in ((gone, False), (new, True)):
                if code not in codes:
                    raise CrewError(f"{advice.MACHINE_NAMES.get(code, code)} isn't among the machines")
                game.click(machine_card(codes.index(code)), wait=1.5)
                if machine_ticked(game.shot(), codes.index(code)) != ticked:
                    raise CrewError(f"could not {'put' if ticked else 'take'} "
                                    f"{advice.MACHINE_NAMES.get(code, code)} {'into' if ticked else 'out of'} the squad")

    def _apply(self, game: Game, crews: dict, spots: dict, fresh: bool, target: dict, swaps=()) -> None:
        self._open_squad(game)
        if swaps:
            self._swap_machines(game, swaps)
            spots = dict(spots)
            for gone, new in swaps:
                spots[new] = spots.pop(gone)          # the incoming machine takes the outgoing one's spot
            crews = advice.swapped(crews, swaps)     # the heroes of the outgoing machine are free now
        now = {code: list(heroes) for code, heroes in crews.items()}   # the crews as changed so far
        # First take every leaving hero off (they become free), then put the arriving ones on.
        for code, heroes in target.items():
            leaving = [h for h in crews.get(code, []) if h not in heroes]
            if not leaving:
                continue
            img = self._open_crew(game, spots[code])
            if fresh:
                self.portraits.learn(img, crews[code], self.seats)
            for hero in leaving:
                portrait = self.portraits.get(hero)
                at = find_face(game.shot(), portrait, SELECTED_AREA) if portrait is not None else None
                if at is None:
                    raise CrewError(f"hero {hero} not found on {advice.MACHINE_NAMES.get(code, code)}")
                game.click(at, wait=1.0)
                game.hover(REST)
                now[code].remove(hero)
            self._save_crew(game)
        for code, heroes in target.items():
            arriving = [h for h in heroes if h not in crews.get(code, [])]
            if not arriving:
                continue
            img = self._open_crew(game, spots[code])
            unseen: list[tuple[int, int]] = []
            if self.owned and any(self.portraits.get(h) is None for h in arriving):
                free = self.owned - {h for crew in now.values() for h in crew}
                shown = set(now.get(code, [])) | free
                learnt = self.portraits.learn_unknown(img, shown)
                if learnt is not None:
                    report(game, f"[crews] learnt {advice.hero_name(learnt)}'s portrait from the free heroes")
                missing = {h for h in shown if self.portraits.get(h) is None}
                if missing and missing <= set(arriving):
                    # Several heroes never seen, all going onto this machine (seen 2026-12-25 with a new seat on
                    # each machine): who is who doesn't matter, the cards no known portrait matches are theirs.
                    # What the game saves checks it; their portraits are learnt after the next load.
                    unseen = self.portraits.unknown_cards(img, shown) or []
            for hero in [h for h in arriving if self.portraits.get(h) is not None]:
                at = find_face(game.shot(), self.portraits.get(hero), LIST_AREA)
                if at is None:
                    raise CrewError(f"hero {hero} not found among the free heroes")
                game.click(at, wait=1.0)
                game.hover(REST)
                now.setdefault(code, []).append(hero)
            rest = [h for h in arriving if self.portraits.get(h) is None]
            if rest and len(unseen) != len(rest):
                raise CrewError(f"hero {rest[0]} not found among the free heroes")
            for hero, at in zip(rest, unseen):
                game.click(at, wait=1.0)
                game.hover(REST)
                now.setdefault(code, []).append(hero)
            self._save_crew(game)
        sent = time.time()
        game.click(SQUAD_SAVE, wait=2.0)
        msg = game.socket.seen_since(sent, "ChangeWarMachinesFormation", incoming=False)
        if game.wait_for_message("ChangeWarMachinesFormationReply", since=sent) is None or msg is None:
            raise CrewError("the server did not confirm the new crews")
        import json
        try:
            saved = {int(f["code"]): sorted(int(h) for h in f["warMachineHeroCodes"])
                     for f in json.loads(msg.args[0])["list"]}
        except (ValueError, KeyError, TypeError, IndexError):
            raise CrewError("could not read the crews the game saved")
        if set(saved) != set(target):
            raise CrewError("the saved squad has other machines than planned")
        wrong = [advice.MACHINE_NAMES.get(c, c) for c, h in target.items() if saved.get(c) != sorted(h)]
        if wrong:
            self.portraits.forget()      # a portrait was wrong: learn them again after the next load
            raise CrewError(f"the saved crews differ from the plan on {', '.join(map(str, wrong))}")
        names = "; ".join(f"{', '.join(advice.hero_name(h) for h in heroes if h not in crews.get(code, []))} onto "
                          f"{advice.MACHINE_NAMES.get(code, code)}"
                          for code, heroes in target.items() if set(heroes) - set(crews.get(code, [])))
        for gone, new in swaps:
            report(game, f"[crews] {advice.MACHINE_NAMES.get(new, new)} took {advice.MACHINE_NAMES.get(gone, gone)}'s "
                         "place in the squad")
        report(game, f"[crews] crews changed: {names}")

    @staticmethod
    def _leave(game: Game) -> None:
        """Close the crew window and the Squad screen without saving anything more, then go home."""
        for _ in range(3):
            screen = game.screen()
            if screen == "wm_crew":
                game.click(CREW_CLOSE, wait=1.0)
            elif screen == "wm_squad":
                game.click(SQUAD_CLOSE, wait=1.0)
            else:
                break
        game.home()
