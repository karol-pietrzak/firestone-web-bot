"""Upgrade plans for jewels and soulstones, like the gear plan in model.py: the next enchants in the order that
gains the most per dust, each chosen after the ones before it.

Read off the game's Hall of heroes enchanting screens on 2026-12-13 (every number below matched what it showed):
- Soulstones are priced and scaled like gear. Slot 0 raises this hero's damage, 1 its health, 2 its armor (the
  tier-1 gear multipliers: rare level 0 +2,800% = 28 x 1, rare 6 +168,000% = 28 x 60, epic 8 +2,200,000% = 88 x 250);
  slot 3 all gold earnings (the Ring's), 4 the Firestones you find, 5 damage, health and armor of all heroes and
  guardians (the Relic's: uncommon 4 +35,250% = 23.5 x 15). The effect is rarity x level with no "- 1", unlike
  gear. Cost in soulstone dust (currency 34): slots 0-2 like tier-1 gear (30, 1,920 at 6, 5,760 at 8), slots 3-5
  like the Relic (1,920 at 4).
- Jewels raise the war machine their hero crews (crews.py: a machine's stat = base x (1 + its crew's bonuses)).
  Their values are the community sheet's JewelData (rare 4 -> 5: +1,200% -> +1,400%). Cost in jewel dust
  (currency 19): 30 x 2^level for one-stat jewels (slots 0-2: 480 at 4, 960 at 5), twice that for two-stat ones
  (slots 3-5: 480 at 3, 3,840 at 6), as tier-1 and tier-2 gear.
"""

from __future__ import annotations

import math

from firebot_web.analytics import crews as crew_model
from firebot_web.analytics.model import (LEVEL_MULT, RARITY, damage_weight, enchant_cost, hero_info, hero_name,
                                         rarity_mult)

JEWEL_DUST, SOULSTONE_DUST = "19", "34"
SOULSTONE_SLOTS = {   # slot: (name, scope, attribute, gear slot whose multipliers it uses, cost tier)
    0: ("Damage soulstone", "hero", "damage", 0, 1),
    1: ("Health soulstone", "hero", "health", 0, 1),
    2: ("Armor soulstone", "hero", "armor", 0, 1),
    3: ("Gold soulstone", "all", "gold", 6, 3),
    4: ("Firestone soulstone", "all", "firestones", None, 3),
    5: ("All-heroes soulstone", "all", "damage+health+armor", 7, 3),
}
STAT_NAMES = {crew_model.DAMAGE: "damage", crew_model.HEALTH: "health", crew_model.ARMOUR: "armor"}
JEWEL_NAMES = {0: "Damage jewel", 1: "Health jewel", 2: "Armor jewel", 3: "Damage + health jewel",
               4: "Damage + armor jewel", 5: "Health + armor jewel"}


def soulstone_mult(rarity: int, level: int, slot: int) -> float | None:
    """What a soulstone multiplies its stat by: 1 + rarity multiplier x level multiplier."""
    gear_slot = SOULSTONE_SLOTS.get(slot, (None,) * 4)[3]
    mult = rarity_mult(rarity, gear_slot) if gear_slot is not None and rarity else None
    return None if not mult else 1 + mult * LEVEL_MULT[min(max(level, 0), len(LEVEL_MULT) - 1)]


def soulstone_cost(level: int, slot: int) -> tuple[int, bool]:
    return enchant_cost(level, SOULSTONE_SLOTS[slot][4])


def jewel_cost(level: int, slot: int) -> tuple[int, bool]:
    return enchant_cost(level, 1 if slot < 3 else 2)


def _with_enchants(heroes: list[dict], key: str, enchants: list) -> tuple[list[dict], list[tuple[int, int, int]]]:
    """Copies of the heroes with `key` items raised by the enchants made since the game loaded, and those
    enchants as (hero, slot, level before)."""
    heroes = [dict(h, **{key: [dict(x) for x in h.get(key, [])]}) for h in heroes]
    by_code = {h["code"]: h for h in heroes}
    done = []
    for hero, slot in enchants or []:
        item = next((x for x in by_code.get(hero, {}).get(key, []) if x["s"] == slot), None)
        if item is not None:
            done.append((hero, slot, item.get("e", 0)))
            item["e"] = item.get("e", 0) + 1
    return heroes, done


def _step(row: dict, spent: int, total: float, have: int, gain: float, cost: int) -> dict:
    return dict(row, cost=cost, gain_pct=round((math.exp(gain) - 1) * 100, 1),
                per_1000=round((math.exp(gain * 1000 / cost) - 1) * 100, 1),
                total_cost=spent, total_gain_pct=round((math.exp(total) - 1) * 100, 1), affordable=spent <= have)


def soulstone_plan(heroes: list[dict], party: list[int], dust: int, steps: int = 10) -> list[dict]:
    """The next soulstone enchants by party damage per soulstone dust (slot 0 of a party hero by its share of
    the damage, slot 5 for every hero; the others add no damage)."""
    heroes = [dict(h, soulstonesRaw=[dict(x) for x in h.get("soulstonesRaw", [])]) for h in heroes]

    def shares() -> dict:
        w = {h["code"]: damage_weight(hero_name(h["code"], ""), h.get("gearsRaw", []), h["soulstonesRaw"])
             for h in heroes if h["code"] in party}
        total = sum(w.values()) or 1.0
        return {c: x / total for c, x in w.items()}

    plan, spent, total = [], 0, 0.0
    for _ in range(steps):
        sh, best = shares(), None
        for h in heroes:
            for st in h["soulstonesRaw"]:
                slot, rarity, level = st.get("s"), st.get("r", 0), st.get("e", 0)
                if slot not in (0, 5) or not rarity or level >= 2 * rarity:
                    continue
                before, after = soulstone_mult(rarity, level, slot), soulstone_mult(rarity, level + 1, slot)
                if not before or not after:
                    continue
                ratio = after / before
                gain = math.log(ratio) if slot == 5 else (math.log(1 + (ratio - 1) * sh[h["code"]])
                                                          if h["code"] in sh else 0.0)
                if gain <= 0:
                    continue
                cost, confirmed = soulstone_cost(level, slot)
                if best is None or gain / cost > best[0]:
                    best = (gain / cost, h, st, gain, cost, confirmed, before, after)
        if best is None:
            break
        _, h, st, gain, cost, confirmed, before, after = best
        spent += cost
        total += gain
        name, scope, attr, _, _ = SOULSTONE_SLOTS[st["s"]]
        plan.append(_step({"hero": hero_name(h["code"]), "in_party": h["code"] in party, "slot": name,
                           "scope": scope, "rarity": RARITY.get(st.get("r", 0)), "from": st.get("e", 0),
                           "to": st.get("e", 0) + 1, "becomes": None, "cost_confirmed": confirmed,
                           "effect_from": round((before - 1) * 100), "effect_to": round((after - 1) * 100)},
                          spent, total, dust, gain, cost))
        st["e"] = st.get("e", 0) + 1
    return plan


def jewel_plan(heroes: list[dict], formation: dict[int, list[int]], dust: int, steps: int = 10) -> list[dict]:
    """The next jewel enchants by war machine strength per jewel dust: a jewel raises the stats of the machine
    its hero crews (its damage, health or armor sum grows, so that stat grows by the same fraction). Heroes
    on no machine gain nothing until they crew one."""
    heroes = [dict(h, jewelsRaw=[dict(j) for j in h.get("jewelsRaw", [])]) for h in heroes]
    machine_of = {hero: m for m, crew in formation.items() for hero in crew}
    plan, spent, total = [], 0, 0.0
    for _ in range(steps):
        bonus, best = crew_model.hero_bonuses(heroes), None
        for h in heroes:
            machine = machine_of.get(h["code"])
            if machine is None:
                continue
            role = crew_model.ROLE_STAT.get(hero_info(hero_name(h["code"], ""))[1])
            for j in h["jewelsRaw"]:
                slot, rarity, level = j.get("s"), j.get("r", 0), j.get("e", 0)
                if slot not in JEWEL_NAMES or not rarity or level >= 2 * rarity:
                    continue
                step = crew_model.jewel_value(rarity, level + 1) - crew_model.jewel_value(rarity, level)
                if step <= 0:
                    continue
                gains = {}
                for stat, slots in crew_model.STAT_SLOTS.items():
                    if slot in slots:
                        now = crew_model._crew_sum(bonus, formation[machine], stat)
                        add = step * (crew_model.ROLE_BONUS if role == stat else 1)
                        gains[stat] = math.log((now + add) / now)
                gain = sum(gains.values())
                cost, confirmed = jewel_cost(level, slot)
                if best is None or gain / cost > best[0]:
                    best = (gain / cost, h, j, machine, gains, gain, cost, confirmed)
        if best is None:
            break
        _, h, j, machine, gains, gain, cost, confirmed = best
        spent += cost
        total += gain
        value = crew_model.jewel_value
        plan.append(_step({"hero": hero_name(h["code"]), "in_party": True, "slot": JEWEL_NAMES[j["s"]],
                           "scope": "machine", "rarity": RARITY.get(j.get("r", 0)), "from": j.get("e", 0),
                           "to": j.get("e", 0) + 1, "becomes": None, "cost_confirmed": confirmed,
                           "machine": crew_model.MACHINE_NAMES.get(machine, f"War machine {machine}"),
                           "stats": {STAT_NAMES[s]: round((math.exp(g) - 1) * 100, 1) for s, g in gains.items()},
                           "effect_from": round(value(j["r"], j.get("e", 0)) * 100),
                           "effect_to": round(value(j["r"], j.get("e", 0) + 1) * 100)},
                          spent, total, dust, gain, cost))
        j["e"] = j.get("e", 0) + 1
    return plan


def plans(store, heroes: list[dict], party: list[int], currencies: dict) -> dict:
    """The jewel and soulstone plans for the report, with the dust left after the enchants since the load."""
    out = {}
    soul_heroes, soul_done = _with_enchants(heroes, "soulstonesRaw", store.get("SoulstoneEnchants"))
    soul_dust = max(0, currencies.get(SOULSTONE_DUST, 0) - sum(soulstone_cost(e, s)[0] for _, s, e in soul_done
                                                               if s in SOULSTONE_SLOTS))
    out["soulstones_plan"] = soulstone_plan(soul_heroes, party, soul_dust)
    out["soulstones_currency"] = soul_dust
    formation = crew_model.formation_of(store)
    if formation:
        jewel_heroes, jewel_done = _with_enchants(heroes, "jewelsRaw", store.get("JewelEnchants"))
        jewel_dust = max(0, currencies.get(JEWEL_DUST, 0) - sum(jewel_cost(e, s)[0] for _, s, e in jewel_done))
        out["jewels_plan"] = jewel_plan(jewel_heroes, formation[0], jewel_dust)
        out["jewels_currency"] = jewel_dust
    return out
