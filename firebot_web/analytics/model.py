"""Turns the game snapshot into a progress report and an upgrade roadmap.

Where the numbers come from (checked against the game's own screens on 2026-12-01):
- Gear slot effect = rarity multiplier x level multiplier - 1 (Hall of heroes > Gear enchanting shows e.g.
  Legendary lvl 6 +1,463,900% = 244 x 60, lvl 7 +2,927,900% = 244 x 120, lvl 9 +12,199,900% = 244 x 500).
  So one enchant level multiplies that slot's effect by LEVEL_MULT[L+1] / LEVEL_MULT[L], about x2, whatever
  the rarity.
- Enchant cost (void crystals) = 15 * 2^L * 2^tier for L <= 8 (matches every price shown: 1,920 / 3,840 /
  7,680 / 15,360); above that the fan wiki's 1920 * 1.5^(L-7) * 2^tier, marked as an estimate.
- Max enchant level = 2 x rarity (rare 6 — the game says "requires higher rarity item" at rare 6).
- Seals: epic -> legendary needs enchant >= 6, legendary -> mythic needs enchant >= 9 (in that order).
- Hero gold-level milestones: x2 every 25 levels, x1.5 more every 100 (fan wiki; the 25-level block cost
  predicted from 100 * 1.12^(L-1) matches the game's shown cost to 0.1 orders of magnitude).

Measured: every item is a separate multiplier. Enchanting a bench hero's Relic (rare, level 2 -> 3, its effect
+27,300% -> +54,700%, i.e. x548/274 = x2.0) doubled another bench hero's damage, health and armor
(Talia 2.53e177 -> 5.07e177, x2.00) on 2026-12-01. So "all heroes" items work from any hero, party or not, and
each multiplies the stats by its own (1 + effect).

Simplification, stated so it can be judged:
- The game does not send per-hero damage, which only matters for items that boost one hero. A party hero's
  share is taken as its base damage (HERO_INFO, from the community sheet's hero data) x its own weapon's
  multiplier; items that boost all heroes cancel out of the share. Hero levels are left out (party heroes
  are levelled about evenly by the upgrade filler).
"""

from __future__ import annotations

import math

HERO_NAMES = {0: "Boris", 1: "Solaine", 2: "Talia", 3: "Burt", 4: "Benedictus", 5: "Muriel", 6: "Blaze",
              7: "Luana", 8: "Valerius", 9: "Astrid", 10: "Ina", 11: "Fini", 12: "Asmondai", 13: "Danysa",
              14: "Iseris", 15: "Belien", 16: "Sely", 17: "Randal", 18: "Molly", 21: "Leo", 24: "Cirilo",
              25: "Vilon", 28: "Rickie", 39: "Yamanoth", 40: "Kramatak"}
# 28, 39: matched by their gear in the Hall of heroes, 2026-12-03. 12-17, 25, 40: matched by gear by the
# collection task (2026-12-12..19). 18: Molly, her gear in the game's data against her hero window, 2026-12-29.
# Heroes not owned yet have no known code: the collection task learns it (by name, or by the window's labels).
RARITY = {0: "None", 1: "Common", 2: "Uncommon", 3: "Rare", 4: "Epic", 5: "Legendary", 6: "Mythic", 7: "Titan",
          8: "Angel", 9: "Celestial"}

# gearSealsRaw key -> the rarity that seal raises an item to
SEAL_RARITY = {"ls": 5, "ms": 6, "ts": 7, "as": 8, "cs": 9}

# slot index -> (name, tier, scope, attribute)
SLOTS = {
    0: ("Weapon", 1, "hero", "damage"),
    1: ("Chest", 1, "hero", "health"),
    2: ("Boots", 1, "hero", "armor"),
    3: ("Wrist", 2, "all", "damage"),
    4: ("Shoulder", 2, "all", "health"),
    5: ("Belt", 2, "all", "armor"),
    6: ("Ring", 3, "all", "gold"),
    7: ("Relic", 3, "all", "damage+health+armor"),
}
TIER_COST = {1: 2, 2: 4, 3: 8}
# Rarity multiplier by slot kind (community sheet "Firestone 7.7.0 by VisWiz", gear data block; tier-1 Rare/Epic/
# Legendary, tier-2 Epic, Ring Epic and Relic Epic confirmed against the game's own screens on 2026-12-01).
RARITY_MULT = {  # rarity: (tier 1, tier 2, ring, relic)
    1: (4, 3, 2.5, 8.5), 2: (10, 8, 5.5, 23.5), 3: (28, 21, 15, 68.5), 4: (88, 62, 42, 203.5),
    5: (244, 183, 123, 608.5), 6: (730, 548, 366, 1823.5), 7: (2188, 1641, 1095, 5468.5),
}


def rarity_mult(rarity: int, slot: int) -> float | None:
    kind = {0: 0, 1: 0, 2: 0, 3: 1, 4: 1, 5: 1, 6: 2, 7: 3}[slot]
    row = RARITY_MULT.get(rarity)
    return None if row is None else row[kind]
LEVEL_MULT = [1, 2, 4, 8, 15, 30, 60, 120, 250, 500, 1000, 2000, 4000, 8000, 16000, 32000, 64000, 128000, 256000]
VOID_CRYSTALS = "1"   # currency id (1,720 in the Hall of heroes = currency "1" in the snapshot)
PARTY_SIZE = 5
# Class, role and base damage by hero (community sheet "Firestone 7.7.0 by VisWiz", HeroData). Base damage only
# sets each party hero's share of the party's damage.
HERO_INFO = {
    "Talia": ("Warrior", "Damage", 90), "Burt": ("Rogue", "Damage", 82), "Solaine": ("Mage", "Damage", 95),
    "Boris": ("Warrior", "Tank", 47), "Benedictus": ("Priest", "Healer", 38), "Leo": ("Paladin", "Tank", 50),
    "Muriel": ("Rogue", "Damage", 83), "Blaze": ("Mage", "Damage", 95), "Luana": ("Druid", "Healer", 35),
    "Valerius": ("Paladin", "Tank", 45), "Astrid": ("Rogue", "Damage", 84), "Ina": ("Rogue", "Damage", 83),
    "Fini": ("Engineer", "Damage", 90), "Asmondai": ("Warrior", "Tank", 44), "Danysa": ("Warrior", "Tank", 46),
    "Iseris": ("Warlock", "Damage", 92), "Belien": ("Druid", "Healer", 37), "Sely": ("Warrior", "Damage", 93),
    "Randal": ("Warrior", "Tank", 43), "Molly": ("Engineer", "Damage", 91), "Layla": ("Priest", "Healer", 34),
    "Joe": ("Rogue", "Damage", 83), "Panko": ("Warrior", "Tank", 48), "Yavo": ("Priest", "Healer", 36),
    "Cirilo": ("Engineer", "Damage", 93), "Vilon": ("Warlock", "Damage", 97), "Anzo": ("Warrior", "Tank", 44),
    "Zelea": ("Rogue", "Damage", 83),
}
AVERAGE_BASE_DAMAGE = 68


_learned: tuple[float, dict] = (0.0, {})


def _catalog_heroes() -> dict[str, dict]:
    """Heroes as the bot read them in the game (firebot_web/collection.py), with the code it matched each to."""
    global _learned
    from firebot_web.collection import CATALOG_DIR
    path = CATALOG_DIR / "catalog.json"
    try:
        mtime = path.stat().st_mtime
        if mtime != _learned[0]:
            import json
            _learned = (mtime, json.loads(path.read_text()).get("heroes", {}))
    except (OSError, ValueError):
        return {}
    return _learned[1]


def hero_name(code: int, default: str | None = None) -> str:
    """A hero's name: the built-in table, else the name the bot read in the game for this code (new heroes)."""
    if code in HERO_NAMES:
        return HERO_NAMES[code]
    learned = next((n for n, h in _catalog_heroes().items() if h.get("code") == code), None)
    return learned or (default if default is not None else f"Hero {code}")


def hero_info(name: str) -> tuple:
    """(class, role, base damage): the built-in table, else class and specialization as read in the game."""
    if name in HERO_INFO:
        return HERO_INFO[name]
    h = _catalog_heroes().get(name)
    if h:
        return (str(h.get("class", "")).title() or None, str(h.get("specialization", "")).title() or None,
                AVERAGE_BASE_DAMAGE)
    return (None, None, AVERAGE_BASE_DAMAGE)


def damage_weight(name: str, gears: list[dict], soulstones: list[dict] | None = None) -> float:
    """How much of the party's damage this hero deals, relative to the others: base damage x weapon x its
    damage soulstone (slot 0: 1 + rarity x level, analytics/upgrades.py)."""
    weight = float(hero_info(name)[2])
    weapon = next((g for g in gears if g["s"] == 0), None)
    if weapon and weapon.get("r"):
        weight *= (rarity_mult(weapon["r"], 0) or 1) * LEVEL_MULT[min(weapon.get("e", 0), len(LEVEL_MULT) - 1)]
    stone = next((x for x in soulstones or [] if x.get("s") == 0 and x.get("r")), None)
    if stone:
        weight *= 1 + (rarity_mult(stone["r"], 0) or 0) * LEVEL_MULT[min(stone.get("e", 0), len(LEVEL_MULT) - 1)]
    return weight


def enchant_cost(level: int, tier: int) -> tuple[int, bool]:
    """Void crystals to go from `level` to `level + 1`, and whether the number is confirmed in-game. Doubles up to
    level 7, then x1.5 a level (a soulstone, priced like gear, cost 5,760 at 8 -> 9 on 2026-12-13: 3,840 x 1.5).
    The game's Gear enchanting tab (2026-12-14, Talia): epic weapon 5 -> 6 960, legendary chest 6 -> 7 1,920,
    legendary belt 6 -> 7 3,840, legendary wrist 8 -> 9 11,520, epic ring and relic 6 -> 7 7,680: all as here."""
    if level <= 7:
        return 15 * 2 ** level * TIER_COST[tier], True
    return round(15 * 2 ** 7 * TIER_COST[tier] * 1.5 ** (level - 7)), level == 8


def level_ratio(level: int) -> float:
    if level + 1 >= len(LEVEL_MULT):
        return 2.0
    return LEVEL_MULT[level + 1] / LEVEL_MULT[level] if LEVEL_MULT[level] else 2.0


def milestone_info(level: int) -> dict:
    """Next gold-level milestone and its effect, with log10 of the gold it costs."""
    target = (level // 25 + 1) * 25
    factor = 2.0 * (1.5 if target % 100 == 0 else 1.0)
    log_cost_last = 2 + (target - 2) * math.log10(1.12)            # cost of the last level, 100*1.12^(L-1)
    log_cost = log_cost_last + math.log10(1 / (1 - 1 / 1.12)) if target - level > 1 else log_cost_last
    return {"target": target, "levels": target - level, "multiplier": factor, "log10_cost": round(log_cost, 2)}


def _decode_list(data, key):
    for item in data or []:
        if isinstance(item, dict) and key in item:
            return item[key]
    return None


def gear_mult(rarity: int, level: int, slot: int) -> float | None:
    """What an item multiplies its stat by: rarity multiplier x level multiplier (module docstring)."""
    mult = rarity_mult(rarity, slot)
    if not mult:
        return None
    return mult * LEVEL_MULT[min(max(level, 0), len(LEVEL_MULT) - 1)]


# A held seal raises the item by itself once it is enchanted this far: epic -> legendary at 6, legendary ->
# mythic at 9 (rarity before the seal: level needed).
SEAL_LEVEL = {4: 6, 5: 9}


def held_seals(hero: dict, slot: int) -> set[int]:
    """Rarities the seals held for this slot raise an item to (gearSealsRaw)."""
    raw = hero.get("gearSealsRaw") or {}
    return {SEAL_RARITY[k] for k in SEAL_RARITY if slot in (raw.get(k) or [])}


def enchant_step(rarity: int, level: int, slot: int, seals: set[int]) -> tuple[int, int, float] | None:
    """The next enchant of an item: (rarity after, level after, what the item's multiplier is multiplied by),
    a held seal's rarity jump included; None when the item can't be enchanted further."""
    if rarity == 0 or level >= 2 * rarity:
        return None
    new_rarity = rarity + 1 if rarity + 1 in seals and level + 1 >= SEAL_LEVEL.get(rarity, 99) else rarity
    before, after = gear_mult(rarity, level, slot), gear_mult(new_rarity, level + 1, slot)
    ratio = after / before if before and after else level_ratio(level)
    return new_rarity, level + 1, ratio


# What gold is worth next to damage in the upgrade plans: on par (x2 gold counts as x2 damage, the player's call,
# 2026-12-18). Gold buys hero levels, and more levels reach further stages, which bring more gold and Firestones;
# a model of hero levels alone (each level x1.12 dearer, x2 damage every 25, x1.5 every 100) put x2 gold at only
# ~+21% damage, which kept every Ring at the bottom of the list. The plans can also count one of them alone (FOCUS).
GOLD_WORTH = 1.0
FOCUS = {"both": (1.0, GOLD_WORTH), "damage": (1.0, 0.0), "gold": (0.0, 1.0)}


def gold_gain(slot: int, ratio: float) -> float:
    """log of the gold multiplier from an item multiplied by `ratio` (the Ring: all gold earnings)."""
    return math.log(ratio) if "gold" in SLOTS[slot][3] else 0.0


def progress(damage_log: float, gold_log: float, focus: str = "both") -> float:
    """What a plan counts: damage and gold together (gold weighed by GOLD_WORTH), or one of them alone."""
    wd, wg = FOCUS[focus]
    return wd * damage_log + wg * gold_log


def gain_fields(damage_log: float, gold_log: float) -> dict:
    return {"damage_pct": round((math.exp(damage_log) - 1) * 100, 1),
            "gold_pct": round((math.exp(gold_log) - 1) * 100, 1)}


def damage_gain(slot: int, ratio: float, code: int, shares: dict) -> float:
    """log of the party damage multiplier from an item multiplied by `ratio` on hero `code`."""
    _, _, scope, attr = SLOTS[slot]
    if "damage" not in attr:
        return 0.0
    if scope == "all":
        return math.log(ratio)
    if code in shares:
        return math.log(1 + (ratio - 1) * shares[code])
    return 0.0


def upgrade_plan(heroes: list[dict], party: list[int], crystals: int, steps: int = 10,
                 focus: str = "both") -> list[dict]:
    """The next `steps` enchants in the order that gains the most progress (party damage and gold, on par; or
    one of them alone: `focus`) per void crystal, each chosen
    after the ones before it (an enchanted item costs more and may gain more or less next time; a weapon
    enchant shifts the party's damage shares). Running totals say how far the crystals you have reach."""
    heroes = [dict(h, gearsRaw=[dict(g) for g in h.get("gearsRaw", [])]) for h in heroes]

    def shares() -> dict:
        w = {h["code"]: damage_weight(hero_name(h["code"], ""), h["gearsRaw"], h.get("soulstonesRaw"))
             for h in heroes if h["code"] in party}
        total = sum(w.values()) or 1.0
        return {c: x / total for c, x in w.items()}

    plan, spent, total = [], 0, 0.0
    for _ in range(steps):
        sh, best = shares(), None
        for h in heroes:
            for g in h["gearsRaw"]:
                if g.get("s") not in SLOTS:
                    continue
                step = enchant_step(g.get("r", 0), g.get("e", 0), g["s"], held_seals(h, g["s"]))
                if step is None:
                    continue
                dmg, gold = damage_gain(g["s"], step[2], h["code"], sh), gold_gain(g["s"], step[2])
                gain = progress(dmg, gold, focus)
                if gain <= 0:
                    continue
                cost, confirmed = enchant_cost(g.get("e", 0), SLOTS[g["s"]][1])
                if best is None or gain / cost > best[0]:
                    best = (gain / cost, h, g, step, gain, cost, confirmed, dmg, gold)
        if best is None:
            break
        _, h, g, (r2, e2, ratio), gain, cost, confirmed, dmg, gold = best
        spent += cost
        total += gain
        plan.append({"hero": hero_name(h["code"]), "in_party": h["code"] in party, "slot": SLOTS[g["s"]][0],
                     "scope": SLOTS[g["s"]][2], "rarity": RARITY.get(g.get("r", 0)), "from": g.get("e", 0),
                     "to": e2, "becomes": RARITY.get(r2) if r2 != g.get("r", 0) else None,
                     "cost": cost, "cost_confirmed": confirmed,
                     # the item's own effect as the game shows it (+1,463,900% -> +2,927,900%)
                     "effect_from": round((gear_mult(g.get("r", 0), g.get("e", 0), g["s"]) - 1) * 100),
                     "effect_to": round((gear_mult(r2, e2, g["s"]) - 1) * 100),
                     "gain_pct": round((math.exp(gain) - 1) * 100, 1), **gain_fields(dmg, gold),
                     "per_1000": round((math.exp(gain * 1000 / cost) - 1) * 100, 1),
                     "total_cost": spent, "total_gain_pct": round((math.exp(total) - 1) * 100, 1),
                     "affordable": spent <= crystals})
        g["r"], g["e"] = r2, e2
    return plan


def _apply_changes(heroes: list[dict], changes: list[dict], shares: dict) -> list[dict]:
    """Apply gear changes made since the heroes were loaded to `heroes` (in place), oldest first, and return
    what each one did, newest first."""
    by_code = {h["code"]: h for h in heroes}
    out = []
    for c in changes:
        hero = by_code.get(c.get("hero"))
        if hero is None or c.get("slot") not in SLOTS:
            continue
        gear = next((g for g in hero.setdefault("gearsRaw", []) if g["s"] == c["slot"]), None)
        if gear is None:
            gear = {"s": c["slot"], "r": 0, "e": 0}
            hero["gearsRaw"].append(gear)
        r0, e0 = gear.get("r", 0), gear.get("e", 0)
        if c["kind"] == "enchant":
            gear["e"] = c["level"]
            what = f"enchant {e0} → {c['level']}"
        elif c["kind"] == "seal":
            gear["r"] = c["rarity"] if c.get("rarity") and c["rarity"] > r0 else r0 + 1
            what = f"seal {RARITY.get(r0, r0)} → {RARITY.get(gear['r'], gear['r'])}"
        elif c["kind"] == "item":
            if c["rarity"] <= r0:
                continue           # a duplicate: nothing changes
            gear["r"] = c["rarity"]
            what = f"new {RARITY.get(c['rarity'], c['rarity'])} item (was {RARITY.get(r0, r0)})"
        else:
            continue
        gear["e"] = min(gear.get("e", 0), 2 * gear["r"])
        before, after = gear_mult(r0, e0, c["slot"]), gear_mult(gear["r"], gear["e"], c["slot"])
        name, tier, scope, attr = SLOTS[c["slot"]]
        ratio = after / before if before and after else None
        gain = None
        if ratio and "damage" in attr:
            if scope == "all":
                gain = (ratio - 1) * 100
            elif hero["code"] in shares:
                gain = (ratio - 1) * shares[hero["code"]] * 100
            else:
                gain = 0.0
        out.append({"t": c["t"], "hero": hero_name(hero["code"]), "slot": name,
                    "what": what, "boosts": ("all heroes: " if scope == "all" else "this hero: ") + attr,
                    "multiplier": round(ratio, 2) if ratio else None,
                    "party_damage_pct": round(gain, 1) if gain is not None else None})
    return list(reversed(out))


def _other_plans(store, heroes, party, currencies, jobs=None) -> dict:
    """Jewel and soulstone plans (analytics/upgrades.py); none if their data is odd, so the report still shows."""
    from firebot_web.analytics import upgrades
    try:
        return upgrades.plans(store, heroes, party, {c["c"]: c["q"] for c in currencies if c.get("t", "Currency") == "Currency"},
                              jobs)
    except Exception as e:     # noqa: BLE001 - one plan must not take the whole report down
        print(f"[analytics] jewel/soulstone plans failed: {e}")
        return {}


def _goals(store, heroes, crystals) -> dict:
    """Titan missions' gear power and the next map rank (analytics/goals.py); empty if their data is odd."""
    from firebot_web.analytics import goals
    from firebot_web.analytics.runs import LOG_DIR
    try:
        return goals.build(store, heroes, crystals, LOG_DIR)
    except Exception as e:     # noqa: BLE001 - a goal must not take the whole report down
        print(f"[analytics] goals failed: {e}")
        return {}


def _machines(store, heroes) -> dict:
    """Each hero's war machine, jewels and soulstones, and the machines (analytics/machines.py); empty if that fails."""
    from firebot_web.analytics import machines
    try:
        return machines.build(store, heroes)
    except Exception as e:     # noqa: BLE001 - this part must not take the whole report down
        print(f"[analytics] war machines and stones failed: {e}")
        return {}


def _buffs(heroes) -> dict:
    """Where hero damage, gold and the firestone buffs come from (analytics/buffs.py); empty if that fails."""
    from firebot_web.analytics import buffs, runs
    try:
        return buffs.build(heroes, buffs.latest_stats(runs.LOG_DIR))
    except Exception as e:     # noqa: BLE001 - this part must not take the whole report down
        print(f"[analytics] buff sources failed: {e}")
        return {}


def build_report(store, live=None, jobs=None) -> dict:
    """The Analytics and War machines tabs' data. `jobs`: the war machines' jobs the player chose (machine code ->
    "damage" or "toughness"), for the jewel advice."""
    heroes_msg = store.get("SetHeroesReply")
    character = store.get("CharacterLoad") or []
    currencies = _decode_list(store.get("CurrenciesLoadReply"), "curs") or []
    if not heroes_msg:
        return {"ready": False, "reason": "No game data yet. Use 'Refresh data' (the game reloads once)."}

    heroes = [dict(h, gearsRaw=[dict(g) for g in h.get("gearsRaw", [])]) for h in _decode_list(heroes_msg, "list") or []]
    battle = next((x for x in character if isinstance(x, dict) and "heroInSlot" in x), {})
    party = [h for h in battle.get("heroInSlot", []) if h is not None and h >= 0]
    leader = battle.get("leaderId")
    gold_levels = {h["id"]: h.get("MBGoldLvl", 1) for h in (_decode_list(character, "heroSaved") or [])}
    # Newer than the game load: the game's own saves while it plays (analytics/live.py).
    entry = getattr(store, "messages", {}).get("SetHeroesReply")
    loaded_at = entry.get("t", 0) if isinstance(entry, dict) else 0
    live_now = live.state if live is not None and live.updated > loaded_at else {}
    party = live_now.get("party") or party
    leader = live_now.get("leader", leader)
    gold_levels.update(live_now.get("levels", {}))
    changes_raw = [c for c in (live.changes if live is not None else []) if c["t"] > loaded_at]
    # Game numbers are mantissa x 10^exponent and can exceed float range (gold 6.8e558): keep log10.
    stats = {s["id"]: math.log10(s["num"]["MA"]) + s["num"]["EX"] if s["num"]["MA"] > 0 else 0.0
             for s in (_decode_list(character, "stats") or [])}
    big = {b["id"]: (b["num"]["MA"], b["num"]["EX"]) for b in (_decode_list(character, "bigCurSaved") or [])}
    crystals = next((c["q"] for c in currencies if c["c"] == VOID_CRYSTALS), 0)

    def party_shares() -> dict:
        weights = {h["code"]: damage_weight(hero_name(h["code"], ""), h.get("gearsRaw", []), h.get("soulstonesRaw"))
                   for h in heroes if h["code"] in party}
        total = sum(weights.values()) or 1.0
        return {code: w / total for code, w in weights.items()}

    changes = _apply_changes(heroes, changes_raw, party_shares())
    # Void crystals are only sent at load, and gear from chests turns into crystals without a message: a balance
    # read off the Hall of heroes since then is better. Take off what the enchants after it cost.
    crystals_at = loaded_at
    seen = getattr(live, "crystals", None) or {}
    if seen.get("t", 0) > loaded_at:
        crystals, crystals_at = seen["q"], seen["t"]
    crystals = max(0, crystals - sum(enchant_cost(c["level"] - 1, SLOTS[c["slot"]][1])[0]
                                     for c in changes_raw if c["kind"] == "enchant" and c.get("slot") in SLOTS
                                     and c["t"] > crystals_at))
    shares = party_shares()

    hero_rows, options, seals = [], [], []
    for h in heroes:
        code = h["code"]
        name = hero_name(code)
        in_party = code in party
        gear = []
        for g in sorted(h.get("gearsRaw", []), key=lambda g: g["s"]):
            slot_name, tier, scope, attr = SLOTS[g["s"]]
            rarity, level = g.get("r", 0), g.get("e", 0)
            cap = 2 * rarity
            gear.append({"slot": slot_name, "s": g["s"], "r": rarity, "rarity": RARITY.get(rarity, str(rarity)),
                         "level": level, "cap": cap, "scope": scope, "attribute": attr})
            # gearSealsRaw lists, per seal, the slots that hold it (ls legendary, ms mythic, ...). A held seal raises
            # the item by itself once it is one rarity below and enchanted far enough: no epic item at enchant 6+
            # sits in a slot holding a legendary seal (2026-12-12, 19 heroes). Astrid's wrist (epic, 6, no seal)
            # was shown with a seal badge though the game shows none: only held seals get the badge now.
            held = [RARITY[SEAL_RARITY[k]] for k in SEAL_RARITY
                    if g["s"] in (h.get("gearSealsRaw") or {}).get(k, []) and SEAL_RARITY[k] > rarity]
            if held:
                gear[-1]["seals_held"] = held
            for need_rarity, need_level, to, seal in ((4, 6, "Legendary", "legendary seal"),
                                                      (5, 9, "Mythic", "mythic seal")):
                if rarity == need_rarity and level >= need_level and to not in held:
                    gear[-1]["seal_needed"] = to
                    now, after = rarity_mult(rarity, g["s"]), rarity_mult(rarity + 1, g["s"])
                    seals.append({"hero": name, "in_party": in_party, "slot": slot_name, "scope": scope,
                                  "attribute": attr, "from": RARITY[rarity], "to": to, "seal": seal,
                                  "multiplier": round(after / now, 2) if now and after else None,
                                  "new_cap": 2 * (rarity + 1)})
            step = enchant_step(rarity, level, g["s"], held_seals(h, g["s"]))
            if step is None:
                continue
            ratio = step[2]                                    # a held seal's rarity jump included
            cost, confirmed = enchant_cost(level, tier)
            dmg, gold = damage_gain(g["s"], ratio, code, shares), gold_gain(g["s"], ratio)
            gain = progress(dmg, gold)
            gear[-1]["next"] = {"multiplier": round(ratio, 2), "cost": cost, "affordable": cost <= crystals,
                                "party_damage_pct": round((math.exp(dmg) - 1) * 100, 1),
                                "progress_pct": round((math.exp(gain) - 1) * 100, 1)}
            options.append({
                "hero": name, "in_party": in_party, "slot": slot_name, "tier": tier, "scope": scope,
                "attribute": attr, "level": level, "cap": cap, "rarity": RARITY.get(rarity, str(rarity)),
                "multiplier": round(ratio, 2), "cost": cost, "cost_confirmed": confirmed,
                "affordable": cost <= crystals,
                "party_damage_gain_pct": round((math.exp(dmg) - 1) * 100, 1),
                "gold_gain_pct": round((math.exp(gold) - 1) * 100, 1),
                "progress_pct": round((math.exp(gain) - 1) * 100, 1),
                "progress_per_1000_crystals": round(gain / cost * 1000 * 100, 3),   # % (log) per 1000 crystals
            })
        hero_rows.append({
            "code": code, "name": name, "in_party": in_party, "leader": code == leader,
            "class": hero_info(name)[0], "role": hero_info(name)[1],
            "damage_share_pct": round(shares[code] * 100, 1) if code in shares else None,
            "gold_level": gold_levels.get(code, 1),
            "milestone": milestone_info(gold_levels.get(code, 1)) if in_party else None,
            "slot_index": party.index(code) if in_party else None,
            "gear": gear,
        })

    extra = _machines(store, heroes)
    for row in hero_rows:
        row.update((extra.get("hero_stones") or {}).get(row["code"], {}))

    damage_plan = sorted((o for o in options if o["progress_pct"] > 0),
                         key=lambda o: -o["progress_per_1000_crystals"])
    other = sorted((o for o in options if o["progress_pct"] == 0),
                   key=lambda o: (o["cost"], o["hero"]))
    gold = big.get("BIGCUR001")
    gold_log10 = None if not gold or gold[0] <= 0 else round(math.log10(gold[0]) + gold[1], 2)
    if live_now.get("gold_log10") is not None:
        gold_log10 = round(live_now["gold_log10"], 2)
    firestones = None if "BIGCUR002" not in big else f"{big['BIGCUR002'][0]:.2f}e{big['BIGCUR002'][1]}"
    if live_now.get("firestones_log10") is not None:
        exp = math.floor(live_now["firestones_log10"])
        firestones = f"{10 ** (live_now['firestones_log10'] - exp):.2f}e{exp}"
    samples = live.samples if live is not None else []
    history = {"t": [x["t"] for x in samples], "stage": [x.get("stage") for x in samples],
               "heroes": {hero_name(c): [x["levels"].get(c) for x in samples] for c in party}}
    return {
        "ready": True,
        "updated": store.updated,
        "live_updated": live.updated if live is not None and live_now else None,
        "stage": live_now.get("stage"),
        "changes": changes[:30],
        "history": history,
        "void_crystals": crystals,
        "void_crystals_at": crystals_at,
        "gold_log10": gold_log10,
        "temple_firestones": firestones,
        "max_stage": live_now.get("max_stage") or (round(10 ** stats["STA002"]) if "STA002" in stats else None),
        "empowerments": round(10 ** stats["STA007"]) if "STA007" in stats else None,
        "party": [hero_name(c, str(c)) for c in party], "leader": hero_name(leader, str(leader)),
        "heroes": sorted(hero_rows, key=lambda r: (not r["in_party"], r["name"])),
        "war_machines": extra.get("war_machines", []),
        "damage_plan": damage_plan[:15],
        "upgrade_plan": upgrade_plan(heroes, party, crystals),
        "upgrade_plan_damage": upgrade_plan(heroes, party, crystals, focus="damage"),
        "upgrade_plan_gold": upgrade_plan(heroes, party, crystals, focus="gold"),
        **_other_plans(store, heroes, party, currencies, jobs),
        "goals": _goals(store, heroes, crystals),
        "buff_sources": _buffs(heroes),
        "other_enchants": other[:15],
        "seal_upgrades": sorted(seals, key=lambda x: (x["scope"] != "all", "damage" not in x["attribute"],
                                                      not x["in_party"])),
        "notes": [
            "One enchant level roughly doubles that item's effect, so the plan ranks by progress gained per void "
            "crystal: party damage and gold, on par (x2 gold counts as much as x2 damage). The filter above the "
            "plan ranks by damage only or gold only.",
            "Wrist and Relic boost all heroes from any hero, party or bench, and each item multiplies on its own "
            "(measured: one 480-crystal relic enchant on a bench hero doubled every hero's damage).",
            "A party hero's share of the damage is its base damage (community sheet) x its own weapon; "
            "hero levels are left out.",
            "Costs above enchant level 8 come from the fan wiki and are estimates.",
        ],
    }
