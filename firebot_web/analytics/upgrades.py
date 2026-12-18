"""Upgrade plans for jewels and soulstones, like the gear plan in model.py: the next enchants in the order that
gains the most per dust, each chosen after the ones before it.

Read off the game's Hall of heroes enchanting screens on 2026-12-13 (every number below matched what it showed):
- Soulstones are priced and scaled like gear. Slot 0 raises this hero's damage, 1 its health, 2 its armor (the
  tier-1 gear multipliers: rare level 0 +2,800% = 28 x 1, rare 6 +168,000% = 28 x 60, epic 8 +2,200,000% = 88 x 250);
  slot 3 all gold earnings (the Ring's), 4 the Firestones you find, 5 damage, health and armor of all heroes and
  guardians (the Relic's: uncommon 4 +35,250% = 23.5 x 15). The effect is rarity x level with no "- 1", unlike
  gear. Cost in soulstone dust (currency 34): slots 0-2 like tier-1 gear (30, 1,920 at 6, 5,760 at 8), slots 3-5
  like the Relic (1,920 at 4).
- Jewels raise the war machine their hero crews (crews.py: a machine's stat = base x (1 + its crew's bonuses)),
  each machine valued by its job as the crew advice values it (Thunderclap damage, Goliath toughness).
  Their values are the community sheet's JewelData (rare 4 -> 5: +1,200% -> +1,400%). Cost in jewel dust
  (currency 19): 30 x 2^level for one-stat jewels (slots 0-2: 480 at 4, 960 at 5), twice that for two-stat ones
  (slots 3-5: 480 at 3, 3,840 at 6), as tier-1 and tier-2 gear.
"""

from __future__ import annotations

import math

from firebot_web.analytics import crews as crew_model
from firebot_web.analytics.model import (LEVEL_MULT, RARITY, damage_weight, enchant_cost, gain_fields, hero_info,
                                         hero_name, progress, rarity_mult)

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


def soulstone_plan(heroes: list[dict], party: list[int], dust: int, steps: int = 10,
                   focus: str = "both") -> list[dict]:
    """The next soulstone enchants by progress per soulstone dust: party damage (slot 0 of a party hero by its
    share of the damage, slot 5 for every hero) and gold (slot 3), on par as model.GOLD_WORTH weighs them, or
    one of them alone (`focus`)."""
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
                if slot not in (0, 3, 5) or not rarity or level >= 2 * rarity:
                    continue
                before, after = soulstone_mult(rarity, level, slot), soulstone_mult(rarity, level + 1, slot)
                if not before or not after:
                    continue
                ratio = after / before
                dmg = math.log(ratio) if slot == 5 else (math.log(1 + (ratio - 1) * sh[h["code"]])
                                                         if slot == 0 and h["code"] in sh else 0.0)
                gold = math.log(ratio) if slot == 3 else 0.0
                gain = progress(dmg, gold, focus)
                if gain <= 0:
                    continue
                cost, confirmed = soulstone_cost(level, slot)
                if best is None or gain / cost > best[0]:
                    best = (gain / cost, h, st, gain, cost, confirmed, before, after, dmg, gold)
        if best is None:
            break
        _, h, st, gain, cost, confirmed, before, after, dmg, gold = best
        spent += cost
        total += gain
        name, scope, attr, _, _ = SOULSTONE_SLOTS[st["s"]]
        plan.append(_step({"hero": hero_name(h["code"]), "in_party": h["code"] in party, "slot": name,
                           "scope": scope, "rarity": RARITY.get(st.get("r", 0)), "from": st.get("e", 0),
                           "to": st.get("e", 0) + 1, "becomes": None, "cost_confirmed": confirmed,
                           "effect_from": round((before - 1) * 100), "effect_to": round((after - 1) * 100),
                           **gain_fields(dmg, gold)},
                          spent, total, dust, gain, cost))
        st["e"] = st.get("e", 0) + 1
    return plan


# What each war machine is for, as the crew advice (crews.py) values it: the jewels of its crew are ranked by
# how much they help that. Machines not named here deal damage.
MACHINE_JOBS = {
    crew_model.THUNDERCLAP: ("damage", "Damage dealer", "The strongest hitter: only damage counts."),
    crew_model.GOLIATH: ("toughness", "Tank",
                         "Takes the hits: health, and armor that cuts what each enemy hit takes off."),
    7: ("damage", "Healer", "Its heals grow with its damage, so damage counts."),
}
DEFAULT_JOB = ("damage", "Damage", "Damage counts.")
SUSTAIN_JOB = ("toughness", "Sustain", "Has to last: health, and armor that cuts what each enemy hit takes off.")


# Jewel slots whose stats a job needs (crews.STAT_SLOTS: damage 0, 3, 4; health 1, 3, 5; armor 2, 4, 5).
JOB_SLOTS = {"damage": (0, 3, 4), "toughness": (1, 2, 3, 4, 5)}


def machine_job(code: int, jobs: dict | None = None) -> tuple[str, str, str]:
    """(job, role, why) of a machine: the player's choice on the War machines tab (`jobs`), else its usual one."""
    usual = MACHINE_JOBS.get(code, DEFAULT_JOB)
    job = (jobs or {}).get(code, usual[0])
    return usual if job == usual[0] else SUSTAIN_JOB if job == "toughness" else DEFAULT_JOB


def jewel_plan(heroes: list[dict], formation: dict[int, list[int]], dust: int, battle: list | None = None,
               steps: int = 5, jobs: dict | None = None) -> dict:
    """The jewel enchants that help the war machines most for their jewel dust, by machine.

    A jewel raises the stats of the machine its hero crews (a machine's stat = base x (1 + its crew's bonuses)).
    Each machine counts the stat its job needs (MACHINE_JOBS): Thunderclap and the others their damage, Goliath
    its toughness (health / what an enemy hit takes off, the hit from the latest campaign battle). One list across
    all machines, as they spend the same dust; heroes on no machine gain nothing until they crew one."""
    heroes = [dict(h, jewelsRaw=[dict(j) for j in h.get("jewelsRaw", [])]) for h in heroes]
    machine_of = {hero: m for m, crew in formation.items() for hero in crew}
    start = crew_model.hero_bonuses(heroes)
    armour_note = (crew_model.armour_model(start, formation[crew_model.GOLIATH], battle)[2]
                   if crew_model.GOLIATH in formation else "")
    models = {m: crew_model.toughness_model(start, formation, m, battle) for m in formation
              if formation[m] and machine_job(m, jobs)[0] == "toughness"}

    def job_value(bonus: dict, machine: int) -> float:
        crew = formation[machine]
        if machine in models:
            return math.log(crew_model.toughness_of(bonus, crew, *models[machine]))
        return math.log(crew_model._crew_sum(bonus, crew, crew_model.DAMAGE))

    def greedy(machine: int) -> list[dict]:
        """This machine's next jewel enchants, best for the dust first, each after the ones before it."""
        crew_heroes = [dict(h, jewelsRaw=[dict(j) for j in h["jewelsRaw"]]) for h in heroes
                       if machine_of.get(h["code"]) == machine]
        others = crew_model.hero_bonuses([h for h in heroes if machine_of.get(h["code"]) != machine])
        out, total = [], 0.0
        for _ in range(steps):
            bonus, best = {**others, **crew_model.hero_bonuses(crew_heroes)}, None
            for h in crew_heroes:
                for j in h["jewelsRaw"]:
                    slot, rarity, level = j.get("s"), j.get("r", 0), j.get("e", 0)
                    if slot not in JEWEL_NAMES or not rarity or level >= 2 * rarity:
                        continue
                    if crew_model.jewel_value(rarity, level + 1) <= crew_model.jewel_value(rarity, level):
                        continue
                    j["e"] = level + 1                  # try it: the machine's job with this jewel one level up
                    trial = {**bonus, h["code"]: crew_model.hero_bonuses([h])[h["code"]]}
                    j["e"] = level
                    gain = job_value(trial, machine) - job_value(bonus, machine)
                    if gain <= 1e-12:
                        continue
                    cost, confirmed = jewel_cost(level, slot)
                    if best is None or gain / cost > best[0]:
                        stats = {STAT_NAMES[st]: round((crew_model._crew_sum(trial, formation[machine], st)
                                                        / crew_model._crew_sum(bonus, formation[machine], st) - 1)
                                                       * 100, 1)
                                 for st, slots in crew_model.STAT_SLOTS.items() if slot in slots}
                        best = (gain / cost, h, j, stats, gain, cost, confirmed)
            if best is None:
                break
            eff, h, j, stats, gain, cost, confirmed = best
            total += gain
            value = crew_model.jewel_value
            out.append({"hero": hero_name(h["code"]), "hero_code": h["code"], "slot_index": j["s"],
                        "in_party": True, "slot": JEWEL_NAMES[j["s"]],
                        "scope": "machine", "rarity": RARITY.get(j.get("r", 0)), "from": j.get("e", 0),
                        "to": j.get("e", 0) + 1, "becomes": None, "cost": cost, "cost_confirmed": confirmed,
                        "machine_code": machine, "machine": crew_model.MACHINE_NAMES.get(machine, f"War machine {machine}"),
                        "stats": stats, "fits": j["s"] in JOB_SLOTS[machine_job(machine, jobs)[0]],
                        "gain_pct": round((math.exp(gain) - 1) * 100, 1),
                        "per_1000": round((math.exp(gain * 1000 / cost) - 1) * 100, 1),
                        "machine_total_pct": round((math.exp(total) - 1) * 100, 1), "_eff": eff,
                        "effect_from": round(value(j["r"], j.get("e", 0)) * 100),
                        "effect_to": round(value(j["r"], j.get("e", 0) + 1) * 100)})
            j["e"] = j.get("e", 0) + 1
        return out

    by_machine = {m: greedy(m) for m in formation if formation[m]}
    # One order across the machines (they spend the same dust): best for the dust first.
    plan = sorted((x for steps_ in by_machine.values() for x in steps_), key=lambda x: -x.pop("_eff"))
    spent = 0
    for i, x in enumerate(plan, 1):
        spent += x["cost"]
        x.update(order=i, total_cost=spent, affordable=spent <= dust, total_gain_pct=x["machine_total_pct"])

    bonus = crew_model.hero_bonuses([dict(h, jewelsRaw=h["jewelsRaw"]) for h in heroes])
    machines = []
    order = sorted(formation, key=lambda c: (c != crew_model.THUNDERCLAP, c != crew_model.GOLIATH, c))
    for code in order:
        if not formation[code]:
            continue
        job, role, why = machine_job(code, jobs)
        machines.append({
            "code": code, "name": crew_model.MACHINE_NAMES.get(code, f"War machine {code}"),
            "job": job, "role": role, "why": why, "crew": [hero_name(c) for c in formation[code]],
            "bonus_pct": {STAT_NAMES[s]: round((crew_model._crew_sum(bonus, formation[code], s) - 1) * 100)
                          for s in (crew_model.DAMAGE, crew_model.HEALTH, crew_model.ARMOUR)},
            "steps": by_machine.get(code, []),
            "fits": [JEWEL_NAMES[x] for x in JOB_SLOTS[job]],
        })
    return {"steps": plan, "machines": machines, "note": armour_note}


def plans(store, heroes: list[dict], party: list[int], currencies: dict, jobs: dict | None = None) -> dict:
    """The jewel and soulstone plans for the report, with the dust left after the enchants since the load."""
    out = {}
    soul_heroes, soul_done = _with_enchants(heroes, "soulstonesRaw", store.get("SoulstoneEnchants"))
    soul_dust = max(0, currencies.get(SOULSTONE_DUST, 0) - sum(soulstone_cost(e, s)[0] for _, s, e in soul_done
                                                               if s in SOULSTONE_SLOTS))
    out["soulstones_plan"] = soulstone_plan(soul_heroes, party, soul_dust)
    for focus in ("damage", "gold"):
        out[f"soulstones_plan_{focus}"] = soulstone_plan(soul_heroes, party, soul_dust, focus=focus)
    out["soulstones_currency"] = soul_dust
    formation = crew_model.formation_of(store)
    if formation:
        jewel_heroes, jewel_done = _with_enchants(heroes, "jewelsRaw", store.get("JewelEnchants"))
        jewel_dust = max(0, currencies.get(JEWEL_DUST, 0) - sum(jewel_cost(e, s)[0] for _, s, e in jewel_done))
        battle = [crew_model._decode(x) for x in store.get("StartCampaignBattleReply") or []]
        jewels = jewel_plan(jewel_heroes, formation[0], jewel_dust, battle or None, jobs=jobs)
        out["jewels_plan"] = jewels["steps"]
        out["jewels_machines"] = jewels["machines"]
        out["jewels_note"] = jewels["note"]
        out["jewels_currency"] = jewel_dust
    return out
