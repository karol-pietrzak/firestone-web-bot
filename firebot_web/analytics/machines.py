"""What the heroes bring to the war machines, and the machines themselves, for the Analytics tab.

Per hero: the war machine they crew (the formation the game loaded, with the player's changes since), their jewels
and soulstones with each one's effect (the same values as the jewel and soulstone plans in upgrades.py), and the
bonus they give their machine (crews.py: the sum of their jewels per stat, +40% in their own role).

Per machine (LoadWarfrontReply warMachineList): rarity, experience, blueprint levels, crew and the crew's bonus.
Machines without a known name are shown as "War machine <code>"; the level comes from the experience (crews.machine_level).
"""

from __future__ import annotations

from firebot_web.analytics import crews as crew_model
from firebot_web.analytics import upgrades
from firebot_web.analytics.model import RARITY, hero_name


def _machine_name(code: int) -> str:
    return crew_model.MACHINE_NAMES.get(code, f"War machine {code}")


def _pct(value: float) -> int:
    return round(value * 100)


def build(store, heroes: list[dict]) -> dict:
    """{"hero_stones": {hero code: {...}}, "war_machines": [...]}; empty parts when the data isn't there."""
    jewel_heroes, _ = upgrades._with_enchants(heroes, "jewelsRaw", store.get("JewelEnchants"))
    soul_heroes, _ = upgrades._with_enchants(heroes, "soulstonesRaw", store.get("SoulstoneEnchants"))
    souls = {h["code"]: h.get("soulstonesRaw", []) for h in soul_heroes}
    formation = crew_model.formation_of(store)
    crews = formation[0] if formation else {}
    seat = {h: code for code, crew in crews.items() for h in crew}
    bonus = crew_model.hero_bonuses(jewel_heroes)

    stones = {}
    for h in jewel_heroes:
        code = h["code"]
        jewels = []
        for j in sorted(h.get("jewelsRaw", []), key=lambda j: j.get("s", 0)):
            slot, rarity, level = j.get("s"), j.get("r", 0), j.get("e", 0)
            if slot not in upgrades.JEWEL_NAMES:
                continue
            jewels.append({"slot": upgrades.JEWEL_NAMES[slot], "s": slot, "r": rarity,
                           "rarity": RARITY.get(rarity, str(rarity)), "level": level,
                           "stats": [upgrades.STAT_NAMES[st] for st, slots in crew_model.STAT_SLOTS.items()
                                     if slot in slots],
                           "effect_pct": _pct(crew_model.jewel_value(rarity, level))})
        soulstones = []
        for st in sorted(souls.get(code, []), key=lambda x: x.get("s", 0)):
            slot, rarity, level = st.get("s"), st.get("r", 0), st.get("e", 0)
            if slot not in upgrades.SOULSTONE_SLOTS:
                continue
            name, scope, attr, _, _ = upgrades.SOULSTONE_SLOTS[slot]
            mult = upgrades.soulstone_mult(rarity, level, slot)
            soulstones.append({"slot": name, "s": slot, "r": rarity, "rarity": RARITY.get(rarity, str(rarity)),
                               "level": level, "cap": 2 * rarity, "scope": scope, "attribute": attr,
                               "effect_pct": round((mult - 1) * 100) if mult else None})
        b = bonus.get(code, (0.0, 0.0, 0.0))
        stones[code] = {
            "machine": _machine_name(seat[code]) if code in seat else None,
            "crew_bonus_pct": {"damage": _pct(b[0]), "health": _pct(b[1]), "armor": _pct(b[2])},
            "jewels": jewels, "soulstones": soulstones,
        }

    machines = []
    warfront = store.get("LoadWarfrontReply")
    front = next((x for x in warfront or [] if isinstance(x, dict) and "warMachineList" in x), None)
    for m in (front or {}).get("warMachineList", []):
        try:
            code = int(m["code"])
        except (KeyError, TypeError, ValueError):
            continue
        crew = crews.get(code, [])
        machines.append({
            "code": code, "name": _machine_name(code),
            # A machine's rarity counts from 0 = Common, gear's from 1 (see squad.RARITIES).
            "rarity": RARITY.get(int(m["rarity"]) + 1, str(m["rarity"])) if m.get("rarity") is not None else None,
            "r": m.get("rarity"), "xp": m.get("xp"),
            "level": crew_model.machine_level(float(m["xp"])) if m.get("xp") is not None else None,
            "blueprints": [b.get("l", 0) for b in sorted(m.get("blueprintUpgradesRaw") or [], key=lambda b: b.get("c", 0))],
            "crew": [hero_name(h) for h in crew],
            "crew_bonus_pct": {stat: _pct(sum(bonus.get(h, (0, 0, 0))[i] for h in crew))
                               for i, stat in enumerate(("damage", "health", "armor"))} if crew else None,
        })
    machines.sort(key=lambda x: (not x["crew"], -(x["r"] or 0), x["code"]))
    return {"hero_stones": stones, "war_machines": machines}
