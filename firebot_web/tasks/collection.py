"""Read what the player owns (beasts, ancient artifacts, heroes) into the catalog: see firebot_web/collection.py.

Runs only when the game's data shows something the catalog doesn't have yet, or an item whose level or rarity
changed; each item is read once then. Every click here only selects an item or opens a bonus's tooltip; the
cards' Upgrade and Rarity buttons are never touched.
"""

from __future__ import annotations

import time
from datetime import datetime, timedelta

from firebot_web import collection as c
from firebot_web import knowledge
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

    def _pair_last(self, game) -> None:
        """One hero read without a code and one owned code without a name: they are each other (2026-12-11:
        Iseris, whose 4 items include a common one, a gear colour not sampled yet)."""
        from firebot_web.analytics.model import HERO_NAMES
        heroes = self.catalog.data["heroes"]
        unnamed = [n for n, h in heroes.items() if h.get("code") is None and n not in HERO_NAMES.values()]
        named = set(HERO_NAMES) | {h.get("code") for h in heroes.values()}
        loose = [h.get("code") for h in self._data_heroes(game) if isinstance(h, dict) and h.get("code") not in named]
        owned = getattr(getattr(getattr(game, "socket", None), "collection", None), "heroes", None)
        if len(unnamed) == 1 and len(loose) == 1 and owned is not None and len(heroes) >= len(owned):
            heroes[unnamed[0]]["code"] = loose[0]
            self.catalog.save()

    def _todo(self, game) -> dict[str, list]:
        owned = getattr(getattr(game, "socket", None), "collection", None)
        if owned is None:
            return {}
        self._pair_last(game)
        todo: dict[str, list] = {}
        now = time.time()
        for kind in ("beasts", "artifacts"):
            items = getattr(owned, kind, None)
            if items and self.catalog.refresh(kind, items):       # known items: no screen needed
                self.catalog.save()
            if items and now - self._failed.get(kind, 0) > RETRY_FAILED:
                stale = self.catalog.stale(kind, items)
                if stale:
                    todo[kind] = stale
        heroes = getattr(owned, "heroes", None)
        known = self.catalog.data["heroes"]
        unpictured = [n for n in known if not self.catalog.picture_path(f"hero-{n}-art").exists()]
        regeared = [n for n in known if self._gear_now(game, n) not in (None, {int(k): v for k, v in
                                                                         known[n].get("gear", {}).items()})]
        from firebot_web.analytics.model import HERO_NAMES
        uncoded = [n for n in known if n not in HERO_NAMES.values() and known[n].get("code") is None
                   and not known[n].get("code_tried")]
        if heroes and (len(heroes) > len(known) or unpictured or regeared or uncoded) \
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
        names_read = {e.get("name") for code, e in cat.data[kind].items() if int(code) not in stale}
        levels = getattr(game.socket.collection, kind)
        for code in stale:
            point = c.grid_point(kind, owned.index(code))
            if point is None:
                report(game, f"[collection] {kind[:-1]} {code} is below the first rows of the list; "
                             f"scrolling to it isn't supported yet")
                continue
            img = None
            for wait in (1.2, 2.5):
                game.click(point, wait=wait)
                shot = game.shot()
                if game.screen() != kind:
                    break
                # The card must have changed to this item: on 2026-12-11 three clicks in a row left the
                # first beast's card up, and all three were read as it. Same name as another code: not yet.
                name = c.read_words(shot, card.name)
                if name and name not in names_read:
                    img = shot
                    break
            if img is None:
                game.save_shot(f"collection-{kind}-card-unchanged")
                continue
            cat.save_picture(f"{kind[:-1]}-{code}-art", c.art(img, c.ART[kind]))
            if knowledge.item(kind, code) is not None:      # only its picture was missing: the rest is known
                cat.refresh(kind, {code: levels[code]})
                names_read.add(c.read_words(img, card.name))
                done += 1
                continue
            name = c.read_words(img, card.name)
            rarity = c.read_words(img, card.rarity)
            bonuses = [self._bonus(game, kind, img, icon, value) for icon, value in card.slots]
            if not name:
                game.save_shot(f"collection-{kind}-unread", img)
                continue
            r, lvl = levels[code]
            cat.put_item(kind, code, r, lvl, name, rarity, bonuses)
            names_read.add(name)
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
    def _data_heroes(game) -> list[dict]:
        store = getattr(game, "snapshot", None)
        data = store.get("SetHeroesReply") if store is not None else None
        return data[0].get("list", []) if data and isinstance(data[0], dict) else []

    def _match_code(self, game, name: str, img, taken: set[int]) -> int | None:
        """The hero's code in the game's data: the built-in table for heroes the bot was taught, else the one hero
        whose gear rarities are those on screen (new heroes; 2026-12-11: Asmondai, Danysa, Iseris)."""
        from firebot_web.analytics.model import HERO_NAMES
        code = next((c for c, n in HERO_NAMES.items() if n == name), None)
        if code is not None:
            return code
        others = taken | set(HERO_NAMES)
        return c.match_hero_code(c.gear_signature(img), self._data_heroes(game), others)

    def _gear_now(self, game, name: str, code: int | None = None) -> dict[int, int] | None:
        """{slot: rarity} of a hero's gear in the game's latest data; a changed rarity means a new picture (the
        background is the rarity's colour). None: the hero's code isn't known."""
        from firebot_web.analytics.model import HERO_NAMES
        if code is None:
            code = next((c for c, n in HERO_NAMES.items() if n == name), None)
        if code is None:
            code = self.catalog.data["heroes"].get(name, {}).get("code")
        if code is None:
            return None
        hero = next((h for h in self._data_heroes(game) if isinstance(h, dict) and h.get("code") == code), None)
        if hero is None:
            return None
        return {int(g["s"]): int(g.get("r", 0)) for g in hero.get("gearsRaw", []) if isinstance(g, dict) and "s" in g}

    def _by_fields(self, img) -> dict | None:
        """A hero whose name can't be read (seen 2026-12-29: Molly's, new at level 12) by its window's four labels:
        the one hero of the game knowledge with them that the bot hasn't read yet."""
        from firebot_web import knowledge
        fields = {k: c.read_plain(img, r) for k, r in c.HERO_FIELDS.items()}
        if not all(v for k, v in fields.items() if k != "resource"):
            return None
        left = [n for n in knowledge.heroes_like(fields) if n not in self.catalog.data["heroes"]]
        return c.read_hero(img, set(left), name=left[0]) if len(left) == 1 else None

    def _read_heroes(self, game: Game, count: int) -> None:
        game.go("profile")
        game.click(c.PROFILE_FIRST_HERO, wait=1.5)
        seen: set[str] = set()
        codes: set[int] = set()
        from firebot_web.analytics.model import HERO_NAMES
        from firebot_web import knowledge
        known = set(HERO_NAMES.values()) | set(self.catalog.data["heroes"]) | set(knowledge.load().get("heroes", {}))
        for _ in range(count + 2):
            img = game.shot()
            if game.screen() != "hero":
                break
            hero = c.read_hero(img, known)
            if hero is not None and hero["name"] not in known and len(self.catalog.data["heroes"]) >= count:
                hero = None                          # every hero owned is known already: a misread name
            if hero is None:                         # a name Tesseract can't read: the hero's picture says who
                by_picture = self.catalog.hero_by_picture(c.art(img, c.HERO_ART))
                hero = c.read_hero(img, known, name=by_picture) if by_picture else None
            if hero is None:
                hero = self._by_fields(img)
            if hero is None:
                game.save_shot("collection-hero-unread", img)
            elif hero["name"] in seen:
                break                                # round the list once
            else:
                self.catalog.save_picture(f"hero-{hero['name']}-art", c.art(img, c.HERO_ART))
                hero["code"] = self._match_code(game, hero["name"], img, codes)
                if hero["code"] is not None:
                    codes.add(hero["code"])
                gear = self._gear_now(game, hero["name"], hero["code"])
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
