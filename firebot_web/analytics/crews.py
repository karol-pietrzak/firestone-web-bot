"""War machine crews: who should sit on which machine, from the heroes' jewels.

The aim (the player's): Thunderclap deals the most damage, Goliath is the toughest; the other machines get the
best of the rest.

The model, checked against the player's own campaign battles on 2026-12-06 (every formation change moved the
machines' health and damage exactly as predicted):
- A machine's stat = its base x (1 + the sum of its crew's bonuses). A hero's bonus to a stat is the sum of the
  jewel values in that stat's slots: damage 0, 3, 4; health 1, 3, 5; armour 2, 4, 5. A hero adds 40% more in
  their own role (damage hero -> damage, healer -> health, tank -> armour). Jewel values: the community sheet's
  JewelData (rarity x enchant level).
- An enemy hit takes off its attack minus the machine's armour. So Goliath's toughness is
  health / (enemy attack - armour). Both numbers come from the latest campaign battle: all enemies of a mission hit
  alike, the hardest hit is taken as their attack (a machine with almost no armour takes it), and Goliath's
  armour is that minus what Goliath took.
- The healer machine's heals grow with its crew's damage, like the damage machines.
"""

from __future__ import annotations

import itertools
import json
import math

from firebot_web.analytics.model import hero_info, hero_name as _hero_name

GOLIATH, THUNDERCLAP = 0, 2
MACHINE_NAMES = {0: "Goliath", 2: "Thunderclap", 4: "Golden horned", 7: "Healer (green crystal)", 11: "Cloudfist"}
DAMAGE, HEALTH, ARMOUR = 0, 1, 2
STAT_SLOTS = {DAMAGE: (0, 3, 4), HEALTH: (1, 3, 5), ARMOUR: (2, 4, 5)}
ROLE_STAT = {"Damage": DAMAGE, "Healer": HEALTH, "Tank": ARMOUR}
ROLE_BONUS = 1.4
FALLBACK_ARMOUR_SHARE = 0.18   # Goliath's armour / enemy attack, seen on 2026-12-06, when no battle is known
WORTH_IT = 0.005               # recommend a change only when it gains at least 0.5%

# JewelData (community sheet "Firestone 7.7.0 by VisWiz"): JEWEL[level][rarity - 1], rarity 1 = common.
JEWEL = [
    [2, 4, 8, 16, 32, 64, 128], [3.5, 5.5, 9.5, 17.5, 33.5, 65.5, 129.5], [4, 6, 10, 18, 34, 66, 130],
    [None, 7, 11, 19, 35, 67, 131], [None, 8, 12, 20, 36, 68, 132], [None, None, 14, 22, 38, 70, 134],
    [None, None, 16, 24, 40, 72, 136], [None, None, None, 28, 44, 76, 140], [None, None, None, 32, 48, 80, 144],
    [None, None, None, None, 54, 86, 150], [None, None, None, None, 64, 96, 160],
    [None, None, None, None, None, 112, 176], [None, None, None, None, None, 128, 192],
    [None, None, None, None, None, None, 224], [None, None, None, None, None, None, 256],
]


def jewel_value(rarity: int, level: int) -> float:
    try:
        return JEWEL[level][rarity - 1] or 0.0
    except IndexError:
        return 0.0


def hero_name(code: int) -> str:
    return _hero_name(code)


def hero_bonuses(heroes: list[dict]) -> dict[int, tuple[float, float, float]]:
    """(damage, health, armour) bonus each hero gives the machine it sits on."""
    out = {}
    for h in heroes:
        values = {j["s"]: jewel_value(j.get("r", 0), j.get("e", 0)) for j in h.get("jewelsRaw", [])}
        role = ROLE_STAT.get(hero_info(_hero_name(h["code"], ""))[1])
        out[h["code"]] = tuple(sum(values.get(s, 0) for s in STAT_SLOTS[stat]) * (ROLE_BONUS if role == stat else 1)
                               for stat in (DAMAGE, HEALTH, ARMOUR))
    return out


def _num(text) -> float:
    try:
        return float(text)
    except (TypeError, ValueError):
        return 0.0


def armour_in_battle(battle: list) -> tuple[float, float] | None:
    """(enemy attack, Goliath's armour) from a StartCampaignBattleReply, or None."""
    try:
        ours, log = battle[0]["warMachineList"], battle[2]["battleLogEntries"]
    except (IndexError, KeyError, TypeError):
        return None
    slot = next((m["slot"] for m in ours if m.get("code") == GOLIATH), None)
    hits = [(e.get("ST"), _num(e.get("D"))) for e in log
            if e.get("A") == 0 and e.get("Type") is None and _num(e.get("D")) > 0]
    on_goliath = sorted(d for t, d in hits if t == slot)
    if slot is None or not on_goliath:
        return None
    attack = max(d for _, d in hits)
    taken = on_goliath[len(on_goliath) // 2]
    return (attack, attack - taken) if attack > taken else None


def _crew_sum(bonus: dict, crew, stat: int) -> float:
    return 1 + sum(bonus.get(h, (0, 0, 0))[stat] for h in crew)


def armour_model(bonus: dict, goliath_crew, battle: list | None) -> tuple[float, float, str]:
    """(enemy attack, Goliath's armour without its crew's bonus, a note on where they come from)."""
    seen = armour_in_battle(battle) if battle else None
    if seen:
        attack, armour = seen
        return (attack, armour / _crew_sum(bonus, goliath_crew, ARMOUR),
                f"Enemy attack {attack / 1e6:.1f}M, Goliath's armour {armour / 1e6:.1f}M (latest campaign battle).")
    return (1.0, FALLBACK_ARMOUR_SHARE / _crew_sum(bonus, goliath_crew, ARMOUR),
            "No campaign battle seen yet: Goliath's armour is taken as 18% of the enemy attack.")


def toughness_of(bonus: dict, crew, attack: float, base_armour: float) -> float:
    """Health / what an enemy hit takes off (its attack minus the armour)."""
    taken = attack - base_armour * _crew_sum(bonus, crew, ARMOUR)
    return _crew_sum(bonus, crew, HEALTH) / max(taken, attack * 0.01)


def recommend(heroes: list[dict], formation: dict[int, list[int]], battle: list | None = None) -> dict:
    """The best crews for the machines in `formation` (machine code -> hero codes on it now)."""
    bonus = hero_bonuses(heroes)
    sizes = {code: len(crew) for code, crew in formation.items()}
    if GOLIATH not in sizes or THUNDERCLAP not in sizes:
        return {"ready": False, "reason": "Goliath or Thunderclap isn't built yet."}
    goliath_now = formation[GOLIATH]
    attack, base_armour, armour_note = armour_model(bonus, goliath_now, battle)

    def toughness(crew) -> float:
        return toughness_of(bonus, crew, attack, base_armour)

    def score(t_crew, g_crew) -> float:
        return math.log(_crew_sum(bonus, t_crew, DAMAGE)) + math.log(toughness(g_crew))

    everyone = sorted(bonus)
    by_damage = sorted(everyone, key=lambda h: -bonus[h][DAMAGE])
    # Thunderclap's best crews are among the strongest damage heroes; Goliath's among all the others.
    best = None
    for t_crew in itertools.combinations(by_damage[:sizes[THUNDERCLAP] + 4], sizes[THUNDERCLAP]):
        rest = [h for h in everyone if h not in t_crew]
        for g_crew in itertools.combinations(rest, sizes[GOLIATH]):
            s = score(t_crew, g_crew)
            if best is None or s > best[0]:
                best = (s, t_crew, g_crew)
    _, t_best, g_best = best
    now_score = score(formation[THUNDERCLAP], goliath_now)
    keep = best[0] - now_score < WORTH_IT
    plan = {THUNDERCLAP: list(formation[THUNDERCLAP]), GOLIATH: list(goliath_now)} if keep else \
        {THUNDERCLAP: list(t_best), GOLIATH: list(g_best)}
    # The other machines keep their crews (trading one side machine's damage for another's isn't worth the
    # player's time); a seat emptied by a hero who moves to Thunderclap or Goliath is filled with the strongest
    # free hero (the healer's heals grow with damage too), the horned machine before the healer.
    main = plan[THUNDERCLAP] + plan[GOLIATH]
    others = sorted((c for c in formation if c not in plan), key=lambda c: (c == 7, -sizes[c], c))
    for code in others:
        plan[code] = [h for h in formation[code] if h not in main]
    seated = {h for crew in plan.values() for h in crew}
    free = [h for h in by_damage if h not in seated]
    for code in others:
        if formation[code]:                       # an empty machine (the airship) stays as the player left it
            gap = sizes[code] - len(plan[code])
            plan[code], free = plan[code] + free[:gap], free[gap:]

    machines = []
    for code in sorted(formation, key=lambda c: (c != THUNDERCLAP, c != GOLIATH, c)):
        now, new = formation[code], plan[code]
        row = {"code": code, "name": MACHINE_NAMES.get(code, f"Machine {code}"), "codes_now": list(now),
               "codes_best": list(new),
               "now": [hero_name(h) for h in now], "best": [hero_name(h) for h in new],
               "add": [hero_name(h) for h in new if h not in now],
               "remove": [hero_name(h) for h in now if h not in new]}
        if now:
            row["damage"] = round(_crew_sum(bonus, new, DAMAGE) / _crew_sum(bonus, now, DAMAGE), 3)
        if code == GOLIATH:
            row["health"] = round(_crew_sum(bonus, new, HEALTH) / _crew_sum(bonus, now, HEALTH), 3)
            row["armour"] = round(_crew_sum(bonus, new, ARMOUR) / _crew_sum(bonus, now, ARMOUR), 3)
            row["toughness"] = round(toughness(new) / toughness(now), 3)
        machines.append(row)
    seated = {h for crew in plan.values() for h in crew}
    return {
        "ready": True,
        "changes": any(m["add"] for m in machines),
        "machines": machines,
        "spare": [hero_name(h) for h in by_damage if h not in seated],
        "heroes": [{"name": hero_name(h), "damage": round(bonus[h][DAMAGE], 1), "health": round(bonus[h][HEALTH], 1),
                    "armour": round(bonus[h][ARMOUR], 1)} for h in by_damage],
        "armour_note": armour_note,
    }


def _decode(item):
    if isinstance(item, str) and item[:1] in "{[":
        try:
            return json.loads(item)
        except ValueError:
            return item
    return item


def formation_of(store) -> tuple[dict[int, list[int]], dict[int, int], bool] | None:
    """(machine code -> hero codes, machine code -> squad spot, whether the order is the game's freshly loaded
    one) from the saved data: the crews the player saved since the load win."""
    warfront = store.get("LoadWarfrontReply")
    front = next((x for x in warfront or [] if isinstance(x, dict) and "formationList" in x), None)
    if not front:
        return None
    rows, fresh = front["formationList"], True
    changed = store.get("ChangeWarMachinesFormation")
    if changed:
        try:
            rows, fresh = json.loads(changed[0])["list"], False
        except (ValueError, KeyError, TypeError, IndexError):
            pass
    crews = {int(f["code"]): [int(h) for h in f["warMachineHeroCodes"]] for f in rows}
    spots = {int(f["code"]): int(f.get("spotIndex", -1)) for f in rows}
    return crews, spots, fresh


def from_store(store) -> dict:
    """The recommendation from the saved game data (analytics snapshot), with the player's later changes."""
    heroes_msg = store.get("SetHeroesReply")
    warfront = store.get("LoadWarfrontReply")
    heroes = next((x["list"] for x in heroes_msg or [] if isinstance(x, dict) and "list" in x), None)
    front = next((x for x in warfront or [] if isinstance(x, dict) and "formationList" in x), None)
    if not heroes or not front:
        return {"ready": False, "reason": "No war machine data yet. Use 'Refresh data' (the game reloads once)."}
    formation = formation_of(store)[0]   # with the player's own changes since the game loaded
    heroes = [dict(h, jewelsRaw=[dict(j) for j in h.get("jewelsRaw", [])]) for h in heroes]
    for hero, slot in store.get("JewelEnchants") or []:   # jewels enchanted since the game loaded
        for h in heroes:
            if h["code"] == hero:
                for j in h["jewelsRaw"]:
                    if j["s"] == slot:
                        j["e"] = j.get("e", 0) + 1
    battle = [_decode(x) for x in store.get("StartCampaignBattleReply") or []]
    return recommend(heroes, formation, battle or None)


def summary(result: dict) -> str | None:
    """One line for the activity log, or None when the crews are already the best."""
    if not result.get("ready") or not result.get("changes"):
        return None
    moves = [f"{', '.join(m['add'])} onto {m['name']}" for m in result["machines"] if m["add"]]
    return "[crews] better war machine crews: put " + "; ".join(moves) + " (details on the Analytics tab)"
