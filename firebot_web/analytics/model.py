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
              7: "Luana", 8: "Valerius", 9: "Astrid", 10: "Ina", 11: "Fini", 21: "Leo", 24: "Cirilo",
              28: "Rickie", 39: "Yamanoth"}   # 28, 39: matched by their gear in the Hall of heroes, 2026-12-03
RARITY = {0: "None", 1: "Common", 2: "Uncommon", 3: "Rare", 4: "Epic", 5: "Legendary", 6: "Mythic", 7: "Titan",
          8: "Angel", 9: "Celestial"}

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


def damage_weight(name: str, gears: list[dict]) -> float:
    """How much of the party's damage this hero deals, relative to the others: base damage x weapon."""
    base = HERO_INFO.get(name, (None, None, AVERAGE_BASE_DAMAGE))[2]
    weapon = next((g for g in gears if g["s"] == 0), None)
    if not weapon or not weapon.get("r"):
        return float(base)
    mult = rarity_mult(weapon["r"], 0) or 1
    level = min(weapon.get("e", 0), len(LEVEL_MULT) - 1)
    return base * mult * LEVEL_MULT[level]


def enchant_cost(level: int, tier: int) -> tuple[int, bool]:
    """Void crystals to go from `level` to `level + 1`, and whether the number is confirmed in-game."""
    if level <= 8:
        return 15 * 2 ** level * TIER_COST[tier], level <= 7
    return round(1920 * 1.5 ** (level - 7) * TIER_COST[tier]), False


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


def build_report(store) -> dict:
    heroes_msg = store.get("SetHeroesReply")
    character = store.get("CharacterLoad") or []
    currencies = _decode_list(store.get("CurrenciesLoadReply"), "curs") or []
    if not heroes_msg:
        return {"ready": False, "reason": "No game data yet. Use 'Refresh data' (the game reloads once)."}

    heroes = _decode_list(heroes_msg, "list") or []
    battle = next((x for x in character if isinstance(x, dict) and "heroInSlot" in x), {})
    party = [h for h in battle.get("heroInSlot", []) if h is not None and h >= 0]
    leader = battle.get("leaderId")
    gold_levels = {h["id"]: h.get("MBGoldLvl", 1) for h in (_decode_list(character, "heroSaved") or [])}
    # Game numbers are mantissa x 10^exponent and can exceed float range (gold 6.8e558): keep log10.
    stats = {s["id"]: math.log10(s["num"]["MA"]) + s["num"]["EX"] if s["num"]["MA"] > 0 else 0.0
             for s in (_decode_list(character, "stats") or [])}
    big = {b["id"]: (b["num"]["MA"], b["num"]["EX"]) for b in (_decode_list(character, "bigCurSaved") or [])}
    crystals = next((c["q"] for c in currencies if c["c"] == VOID_CRYSTALS), 0)

    weights = {h["code"]: damage_weight(HERO_NAMES.get(h["code"], ""), h.get("gearsRaw", []))
               for h in heroes if h["code"] in party}
    total = sum(weights.values()) or 1.0
    shares = {code: w / total for code, w in weights.items()}

    hero_rows, options, seals = [], [], []
    for h in heroes:
        code = h["code"]
        name = HERO_NAMES.get(code, f"Hero {code}")
        in_party = code in party
        gear = []
        for g in sorted(h.get("gearsRaw", []), key=lambda g: g["s"]):
            slot_name, tier, scope, attr = SLOTS[g["s"]]
            rarity, level = g.get("r", 0), g.get("e", 0)
            cap = 2 * rarity
            gear.append({"slot": slot_name, "rarity": RARITY.get(rarity, str(rarity)), "level": level, "cap": cap})
            # Seals raise rarity one step: epic -> legendary at enchant >= 6, legendary -> mythic at >= 9.
            for need_rarity, need_level, to, seal in ((4, 6, "Legendary", "legendary seal"),
                                                      (5, 9, "Mythic", "mythic seal")):
                if rarity == need_rarity and level >= need_level:
                    now, after = rarity_mult(rarity, g["s"]), rarity_mult(rarity + 1, g["s"])
                    seals.append({"hero": name, "in_party": in_party, "slot": slot_name, "scope": scope,
                                  "attribute": attr, "from": RARITY[rarity], "to": to, "seal": seal,
                                  "multiplier": round(after / now, 2) if now and after else None,
                                  "new_cap": 2 * (rarity + 1)})
            if level >= cap or rarity == 0:
                continue
            ratio = level_ratio(level)
            cost, confirmed = enchant_cost(level, tier)
            if "damage" in attr:
                if scope == "all":
                    dmg = math.log(ratio)                      # every hero's damage x ratio
                elif in_party:
                    dmg = math.log(1 + (ratio - 1) * shares.get(code, 1 / PARTY_SIZE))   # its share x ratio
                else:
                    dmg = 0.0
            else:
                dmg = 0.0
            options.append({
                "hero": name, "in_party": in_party, "slot": slot_name, "tier": tier, "scope": scope,
                "attribute": attr, "level": level, "cap": cap, "rarity": RARITY.get(rarity, str(rarity)),
                "multiplier": round(ratio, 2), "cost": cost, "cost_confirmed": confirmed,
                "affordable": cost <= crystals,
                "party_damage_gain_pct": round((math.exp(dmg) - 1) * 100, 1),
                "damage_per_1000_crystals": round(dmg / cost * 1000 * 100, 3),   # % (log) per 1000 crystals
            })
        hero_rows.append({
            "code": code, "name": name, "in_party": in_party, "leader": code == leader,
            "class": HERO_INFO.get(name, (None,))[0], "role": HERO_INFO.get(name, (None, None))[1],
            "damage_share_pct": round(shares[code] * 100, 1) if code in shares else None,
            "gold_level": gold_levels.get(code, 1),
            "milestone": milestone_info(gold_levels.get(code, 1)) if in_party else None,
            "gear": gear, "seals_legendary": h.get("gearSealsRaw", {}).get("ls", []),
        })

    damage_plan = sorted((o for o in options if o["party_damage_gain_pct"] > 0),
                         key=lambda o: -o["damage_per_1000_crystals"])
    other = sorted((o for o in options if o["party_damage_gain_pct"] == 0),
                   key=lambda o: (o["cost"], o["hero"]))
    gold = big.get("BIGCUR001")
    return {
        "ready": True,
        "updated": store.updated,
        "void_crystals": crystals,
        "gold_log10": None if not gold else round(math.log10(gold[0]) + gold[1], 2),
        "temple_firestones": None if "BIGCUR002" not in big else f"{big['BIGCUR002'][0]:.2f}e{big['BIGCUR002'][1]}",
        "max_stage": round(10 ** stats["STA002"]) if "STA002" in stats else None,
        "empowerments": round(10 ** stats["STA007"]) if "STA007" in stats else None,
        "party": [HERO_NAMES.get(c, str(c)) for c in party], "leader": HERO_NAMES.get(leader, str(leader)),
        "heroes": sorted(hero_rows, key=lambda r: (not r["in_party"], r["name"])),
        "damage_plan": damage_plan[:15],
        "other_enchants": other[:15],
        "seal_upgrades": sorted(seals, key=lambda x: (x["scope"] != "all", "damage" not in x["attribute"],
                                                      not x["in_party"])),
        "notes": [
            "One enchant level roughly doubles that item's effect, so the plan ranks by party damage gained "
            "per void crystal.",
            "Wrist and Relic boost all heroes from any hero, party or bench, and each item multiplies on its own "
            "(measured: one 480-crystal relic enchant on a bench hero doubled every hero's damage).",
            "A party hero's share of the damage is its base damage (community sheet) x its own weapon; "
            "hero levels are left out.",
            "Costs above enchant level 8 come from the fan wiki and are estimates.",
        ],
    }
