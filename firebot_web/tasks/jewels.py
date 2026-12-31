"""Jewel enchanting (RULES.md §2): spend jewel dust on the enchants the War machines tab's "Jewel upgrades" card
lists, best for the dust first, the same plan the player sees (analytics/upgrades.py: jewel_plan, which follows
the machines' jobs chosen on the War machines tab).

The way there (seen 2026-12-13): Town > Hall of heroes opens on some hero's Biography tab. The wand tab is
Enchanting (found by its picture: it sits further left when the hero has a sixth tab); its side tab in the
middle is Jewels. The hero's name is on the bar at the top left, and the arrow right of the hero shows the next
one. Each jewel is a row: what it raises ("Increases the damage and the health of the war machine, ...") with
its level on the icon, and an Enchant button with its cost in jewel dust, green when the dust is there, grey
when not. Six rows: about three show, the rest after scrolling the list.

Nothing is clicked unless the screen agrees with the plan: the hero's name, the jewel's stats and its cost (each
level has its own price; the small level digit on the icon is not relied on, Tesseract on Windows reads it
differently). Every enchant must come back from the server (EnchantJewelReply with the same
hero and jewel) before the next one; anything else stops the run and leaves a screenshot.
"""

from __future__ import annotations

import time
from datetime import datetime, timedelta

from firebot_web.analytics import scanner
from firebot_web.game import Game
from firebot_web.tasks.base import Task, report
from firebot_web.vision import vision as v

TAB_ROW = (520, 60, 1220, 135)          # the Hall of heroes' tabs
TAB_MATCH = 0.8                         # the wand: 1.0 unselected, 0.87 selected
JEWELS_TAB = scanner.SUBTABS["jewels"]
NAME_BAR = (165, 108, 400, 138)         # the hero's name above the picture
NEXT_HERO = (390, 380)                  # the arrows beside the hero
PREV_HERO = (110, 380)
SCROLL = ((800, 540), (800, 200))       # drag the jewel list up: its lower rows come into view
SCROLL_BACK = ((800, 200), (800, 540))
# What a jewel row raises -> the jewel's slot in the game's data (jewelsRaw "s").
SLOT_OF = {frozenset({"damage"}): 0, frozenset({"health"}): 1, frozenset({"armor"}): 2,
           frozenset({"damage", "health"}): 3, frozenset({"damage", "armor"}): 4, frozenset({"health", "armor"}): 5}


class JewelError(RuntimeError):
    pass


def row_slot(row: scanner.Row) -> int | None:
    """The jewel slot a row of Jewel enchanting is, from what it raises; None for any other row."""
    if "war machine" not in row.description.lower():
        return None
    return SLOT_OF.get(frozenset(a for a in row.attributes if a != "gold"))


def find_row(rows: list[scanner.Row], slot: int) -> scanner.Row | None:
    return next((r for r in rows if row_slot(r) == slot), None)


class EnchantJewels(Task):
    name = "enchant_jewels"
    min_level = 50
    manual = True                      # the War machines tab's button runs it even while it is switched off
    upgrades = "jewels"                # the page's "Upgrade now" orders this task makes (analytics/enchants.py)
    EVERY = timedelta(hours=3)
    # Settings of other sections this task reads (the scheduler copies them in): the machines' jobs.
    borrows = {"machine_order": ("tasks.war_machine_crews", "machine_order")}

    def plan(self, game) -> list[dict]:
        """The jewel enchants to make now, best first (the War machines tab's list)."""
        from firebot_web.analytics import crews
        from firebot_web.analytics.model import build_report, hero_name
        store = getattr(game, "snapshot", None)
        if store is None:
            return []
        jobs = dict(crews.parse_order(self.settings.get("machine_order")))
        steps = build_report(store, None, jobs).get("jewels_plan") or []
        # A hero the bot has no name for yet (the collection task learns it) can't be found on screen: skip it.
        return [x for x in steps if hero_name(x.get("hero_code"), "")]

    def run(self, game: Game) -> datetime:
        later = datetime.now() + self.EVERY
        steps = self.plan(game)
        if not steps:
            return later
        limit = int(self.settings.get("max_per_run") or 10)
        done: list[str] = []
        try:
            self._open(game)
            while len(done) < limit and steps:
                step = steps[0]
                if not self._enchant(game, step):
                    break
                done.append(f"{step['hero']}'s {step['slot'].lower()} {step['from']}->{step['to']}")
                steps = self.plan(game)
        except JewelError as e:
            report(game, f"[jewels] stopped: {e} ({game.save_shot('jewels')})")
        finally:
            game.home()
        if done:
            report(game, f"[jewels] enchanted {len(done)}: {'; '.join(done)}")
        return later

    def upgrade(self, game: Game, order: dict) -> bool:
        """Make the one enchant asked for (analytics/enchants.py), whatever the plan would do first."""
        from firebot_web.analytics import enchants
        step = enchants.next_step(game.snapshot, "jewels", order["hero"], order["slot"])
        if step is None or step["from"] != order["from"]:
            report(game, "[jewels] nothing enchanted: that jewel's level has changed since you asked")
            return False
        if not step["hero"]:
            report(game, "[jewels] nothing enchanted: the bot doesn't know this hero's name yet")
            return False
        try:
            self._open(game)
            done = self._enchant(game, step)
        except JewelError as e:
            report(game, f"[jewels] stopped: {e} ({game.save_shot('jewels')})")
            return False
        finally:
            game.home()
        if done:
            report(game, f"[jewels] enchanted as asked: {step['hero']}'s {step['slot'].lower()} "
                         f"{step['from']}->{step['to']}")
        return done

    # --- the screens ----------------------------------------------------------------------------------------

    def _open(self, game: Game) -> None:
        """Hall of heroes > Enchanting > Jewels."""
        game.go("hall_of_heroes")
        if game.screen() != "hall_of_heroes":
            raise JewelError("the Hall of heroes did not open")
        score, at = v.match(game.shot(), "hall_enchant_tab", TAB_ROW)
        if score < TAB_MATCH:
            raise JewelError("no Enchanting tab in the Hall of heroes")
        game.click(at, wait=1.5)
        game.click(JEWELS_TAB, wait=1.5)

    def _to_hero(self, game: Game, name: str) -> None:
        """Show this hero: the arrows beside the hero until the name bar says it. The list does not wrap (the last
        hero has no right arrow, 2026-12-16), so right to its end, then left to its start."""
        from firebot_web import collection as c
        from firebot_web.analytics.model import HERO_NAMES
        known = set(HERO_NAMES.values()) | set(c.Catalog().data.get("heroes", {})) | {name}
        seen: set[str] = set()
        for arrow in (NEXT_HERO, PREV_HERO):
            last = None
            for _ in range(80):
                shown = c.read_name(game.shot(), NAME_BAR, known)
                if shown == name:
                    return
                if shown and shown == last:          # no further this way (or still sliding: look once more)
                    game.sleep(1.0)
                    shown = c.read_name(game.shot(), NAME_BAR, known)
                    if shown == name:
                        return
                    if shown == last:
                        break
                if shown and shown != last and shown in seen and arrow == NEXT_HERO:
                    raise JewelError(f"{name} not found in the Hall of heroes")   # round a wrapping list once
                seen.add(shown)
                last = shown
                game.click(arrow, wait=1.2)
        raise JewelError(f"{name} not found in the Hall of heroes")

    def _row(self, game: Game, slot: int) -> tuple[scanner.Row | None, object]:
        """The jewel's row and the screenshot it is on: the list's top first, then scrolled down."""
        img = game.shot()
        row = find_row(scanner.read_rows(img, "jewels"), slot)
        if row is None:
            game.drag(*SCROLL, wait=1.0)
            img = game.shot()
            row = find_row(scanner.read_rows(img, "jewels"), slot)
        return row, img

    def _enchant(self, game: Game, step: dict) -> bool:
        """Make one planned enchant. False: not possible now (not enough dust), so the run ends quietly."""
        hero, slot = step.get("hero_code"), step.get("slot_index")
        if hero is None or slot is None:
            raise JewelError("the plan does not say which jewel")
        self._to_hero(game, step["hero"])
        row, img = self._row(game, slot)
        if row is None:
            game.drag(*SCROLL_BACK, wait=0.6)
            raise JewelError(f"no {step['slot'].lower()} row for {step['hero']}")
        if row.capped:
            raise JewelError(f"{step['hero']}'s {step['slot'].lower()} needs a higher rarity")
        if not row.can_enchant:
            report(game, f"[jewels] next: {step['hero']}'s {step['slot'].lower()} for {step['cost']} jewel dust "
                         f"(not enough dust yet)")
            return False
        if row.cost != step["cost"]:
            raise JewelError(f"{step['hero']}'s {step['slot'].lower()} costs {row.cost} on screen (level "
                             f"{row.level}), {step['cost']} in the plan (level {step['from']})")
        sent = time.time()
        game.click((1177, row.y), wait=1.5)
        reply = game.wait_for_message("EnchantJewelReply", since=sent, timeout=5)
        if reply is None:
            raise JewelError("the server did not confirm the enchant")
        try:
            got = tuple(int(x) for x in reply.data[:2])
        except (TypeError, ValueError):
            got = None
        if got != (hero, slot):
            raise JewelError(f"the game enchanted {got}, not {(hero, slot)}")
        game.drag(*SCROLL_BACK, wait=0.6)
        return True
