"""Read what the player owns (beasts, ancient artifacts, heroes) into the catalog: see firebot_web/collection.py.

Runs only when the game's data shows something the catalog doesn't have yet, or an item whose level or rarity
changed; each item is read once then. Every click here only selects an item or opens a bonus's tooltip; the
cards' Upgrade and Rarity buttons are never touched.
"""

from __future__ import annotations

import time
from datetime import datetime, timedelta

from firebot_web import collection as c
from firebot_web.game import Game
from firebot_web.tasks.base import Task, report

NEUTRAL = {"beasts": (890, 250), "artifacts": (890, 190)}   # the card's picture: a click only closes a tooltip
CARDS = {"beasts": c.BEAST_CARD, "artifacts": c.ARTIFACT_CARD}
RETRY_FAILED = 6 * 3600


class Collection(Task):
    name = "collection"

    def __init__(self, settings=None):
        super().__init__(settings)
        self._catalog: c.Catalog | None = None
        self._failed: dict[str, float] = {}      # part -> when reading it last failed

    @property
    def catalog(self) -> c.Catalog:
        if self._catalog is None:
            self._catalog = c.Catalog()
        return self._catalog

    def _todo(self, game) -> dict[str, list]:
        owned = getattr(getattr(game, "socket", None), "collection", None)
        if owned is None:
            return {}
        todo: dict[str, list] = {}
        now = time.time()
        for kind in ("beasts", "artifacts"):
            items = getattr(owned, kind, None)
            if items and now - self._failed.get(kind, 0) > RETRY_FAILED:
                stale = self.catalog.stale(kind, items)
                if stale:
                    todo[kind] = stale
        heroes = getattr(owned, "heroes", None)
        known = self.catalog.data["heroes"]
        unpictured = [n for n in known if not self.catalog.picture_path(f"hero-{n}-art").exists()]
        regeared = [n for n in known if self._gear_now(game, n) not in (None, {int(k): v for k, v in
                                                                         known[n].get("gear", {}).items()})]
        if heroes and (len(heroes) > len(known) or unpictured or regeared) \
                and now - self._failed.get("heroes", 0) > RETRY_FAILED:
            todo["heroes"] = sorted(heroes)
        return todo

    def needed(self, game) -> bool:
        return bool(self._todo(game))

    def run(self, game: Game) -> datetime:
        todo = self._todo(game)
        owned = game.socket.collection
        for kind in ("beasts", "artifacts"):
            if kind in todo:
                self._read_items(game, kind, sorted(getattr(owned, kind)), todo[kind])
        if "heroes" in todo:
            self._read_heroes(game, len(owned.heroes))
        return datetime.now() + timedelta(minutes=10)

    # --- beasts and artifacts ---------------------------------------------------------------------------------

    def _read_items(self, game: Game, kind: str, owned: list[int], stale: list[int]) -> None:
        game.go(kind)
        card, cat, done = CARDS[kind], self.catalog, 0
        levels = getattr(game.socket.collection, kind)
        for code in stale:
            point = c.grid_point(kind, owned.index(code))
            if point is None:
                report(game, f"[collection] {kind[:-1]} {code} is below the first rows of the list; "
                             f"scrolling to it isn't supported yet")
                continue
            game.click(point, wait=1.2)
            img = game.shot()
            if game.screen() != kind:
                break
            cat.save_picture(f"{kind[:-1]}-{code}-art", c.art(img, c.ART[kind]))
            name = c.read_words(img, card.name)
            rarity = c.read_words(img, card.rarity)
            bonuses = [self._bonus(game, kind, img, icon, value) for icon, value in card.slots]
            if not name:
                game.save_shot(f"collection-{kind}-unread", img)
                continue
            r, lvl = levels[code]
            cat.put_item(kind, code, r, lvl, name, rarity, bonuses)
            done += 1
        cat.save()
        if done:
            report(game, f"[collection] read {done} {kind if done > 1 else kind[:-1]}")
        if done < len(stale):
            self._failed[kind] = time.time()

    def _bonus(self, game: Game, kind: str, img, icon_rect, value_rect) -> dict:
        """One bonus: its icon (learnt from its tooltip the first time it is seen) and value."""
        x1, y1, x2, y2 = icon_rect
        crop = img[y1:y2, x1:x2]
        icon = self.catalog.match_icon(crop)
        if icon is None:
            game.click(((x1 + x2) // 2, (y1 + y2) // 2), wait=1.0)
            tip = c.read_tooltip(game.shot())
            if tip and tip[0]:
                icon = self.catalog.add_icon(crop, *tip)
            for _ in range(2):                  # close the tooltip
                if c.find_tooltip(game.shot()) is None:
                    break
                game.click(NEUTRAL[kind], wait=0.6)
        return {"icon": icon, "value": c.read_value(img, value_rect)}

    # --- heroes ---------------------------------------------------------------------------------------------

    @staticmethod
    def _gear_now(game, name: str) -> dict[int, int] | None:
        """{slot: rarity} of a hero's gear in the game's latest data, for heroes whose code the bot knows; a
        changed rarity means a new picture (the background is the rarity's colour). None: not known."""
        from firebot_web.analytics.model import HERO_NAMES
        store = getattr(game, "snapshot", None)
        data = store.get("SetHeroesReply") if store is not None else None
        code = next((c for c, n in HERO_NAMES.items() if n == name), None)
        if not data or code is None or not isinstance(data[0], dict):
            return None
        hero = next((h for h in data[0].get("list", []) if isinstance(h, dict) and h.get("code") == code), None)
        if hero is None:
            return None
        return {int(g["s"]): int(g.get("r", 0)) for g in hero.get("gearsRaw", []) if isinstance(g, dict) and "s" in g}

    def _read_heroes(self, game: Game, count: int) -> None:
        game.go("profile")
        game.click(c.PROFILE_FIRST_HERO, wait=1.5)
        seen: set[str] = set()
        from firebot_web.analytics.model import HERO_NAMES
        known = set(HERO_NAMES.values()) | set(self.catalog.data["heroes"])
        for _ in range(count + 2):
            img = game.shot()
            if game.screen() != "hero":
                break
            hero = c.read_hero(img, known)
            if hero is None:
                game.save_shot("collection-hero-unread", img)
            elif hero["name"] in seen:
                break                                # round the list once
            else:
                self.catalog.save_picture(f"hero-{hero['name']}-art", c.art(img, c.HERO_ART))
                gear = self._gear_now(game, hero["name"])
                for slot in (gear or c.GEAR_ICONS):
                    self.catalog.save_picture(f"gear-{hero['name']}-{slot}", c.gear_picture(img, slot))
                hero["gear"] = {str(k): v for k, v in (gear or {}).items()}
                seen.add(hero["name"])
                self.catalog.put_hero(hero)
            game.click(c.HERO_NEXT, wait=1.2)
        self.catalog.save()
        report(game, f"[collection] read {len(seen)} heroes")
        if len(self.catalog.data["heroes"]) < count:
            self._failed["heroes"] = time.time()
