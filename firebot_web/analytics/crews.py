"""War machine crews: who should sit on which machine, from the heroes' jewels.

The aim: the most damage from the whole squad while Goliath stays the toughest. Every machine has its own base
damage (its level, blueprints, rarity...), and a crew multiplies it, so the strongest damage heroes go on the
machines with the highest base. The bases are measured in the campaign battles (see measure_bases); the player can
put the machines in their own order instead (the crew task's "Machine order" setting). Until a battle has been
seen, the older rule applies: Thunderclap deals the most damage, Goliath is the toughest, the other machines keep
their crews.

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
- A machine's hit in a campaign battle is its damage minus the enemy's armour, the same for every hit of that
  battle (2026-12-16: 263 battles in the logs, every hit of a machine alike). Against the weakest enemies (the
  daily missions' first battles, ~1,560 health) the armour is next to nothing, so a hit there is the machine's
  whole damage: today Thunderclap 232M, Golden horned 98M, Cloudfist 57M, Goliath 50M, the healer 13M. Divided by
  the crew's damage sum (above) that gives the machine's base: Golden horned (Aegis) 718k is as strong as Thunderclap 725k,
  only its crew is weaker.
"""

from __future__ import annotations

import itertools
import json
import math

from firebot_web.analytics.model import hero_info, hero_name as _hero_name

GOLIATH, THUNDERCLAP = 0, 2
# The game's code for each machine (the same on every account), matched on 2026-12-26 by the cards of the Squad
# screen's machine list (in code order) against the pictures of the wiki's "War Machines" list. Codes 1, 5, 8, 10
# and 12 are Earthshatterer, Fortress, Harvester, Hunter and Judgement in some order: not owned yet, not seen.
MACHINE_NAMES = {0: "Goliath", 2: "Thunderclap", 3: "FireCracker", 4: "Aegis", 6: "Curator", 7: "Sentinel",
                 9: "Talos", 11: "Cloudfist"}
OLD_NAMES = {"golden horned": 4, "healer": 7}   # the names the bot used before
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


# Seats on each war machine by engineer level (wiki "Engineer"): 4, 5 from level 30, 6 from level 60.
SEATS = ((60, 6), (30, 5), (1, 4))


def machine_level(xp: float) -> int:
    """A war machine's level from its xp: 100 xp for level 2, 10 more for each level after (wiki "War Machines")."""
    level = 1
    while 100 * level + 5 * level * (level - 1) <= xp:
        level += 1
    return level


def engineer_level(engineer_xp: float) -> int:
    """The engineer's level from its xp: 600 for level 2, 50 more for each level after (wiki "Engineer")."""
    level = 1
    while 600 * level + 25 * level * (level - 1) <= engineer_xp:
        level += 1
    return level


def seats_for(level: int | None) -> int | None:
    return None if level is None else next(n for at, n in SEATS if level >= at)


def engineer_of(store) -> int | None:
    """The engineer's level from the saved data: 100 engineer xp for every level a war machine gained, with the
    upgrades since the load. None without war machine data."""
    warfront = store.get("LoadWarfrontReply")
    machines = next((x["warMachineList"] for x in warfront or [] if isinstance(x, dict) and "warMachineList" in x),
                    None)
    if not machines:
        return None
    ups = {str(k): int(v) for k, v in (store.get("MachineUpgrades") or {}).items()}
    xp = {str(m.get("id")): float(m.get("xp") or 0) for m in machines}
    for machine, count in ups.items():
        xp[machine] = xp.get(machine, 0.0) + 100 * count
    return engineer_level(100 * sum(machine_level(x) - 1 for x in xp.values()))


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


LOW_HP = 1e5   # enemies this weak have next to no armour: a hit against them is the machine's whole damage


def attacks_in_battle(battle: list) -> tuple[dict[int, float], float] | None:
    """({machine code: its normal hit}, the enemies' lowest health) from a StartCampaignBattleReply, or None."""
    try:
        ours = {m["slot"]: m["code"] for m in battle[0]["warMachineList"]}
        enemy_hp = min(_num(m.get("HT")) for m in battle[1]["warMachineList"])
        log = battle[2]["battleLogEntries"]
    except (IndexError, KeyError, TypeError, ValueError):
        return None
    hits: dict[int, float] = {}
    for e in log:
        code = ours.get(e.get("SA"))
        if e.get("A") == 1 and e.get("Type") is None and code is not None and "D" in e:
            hits[code] = max(hits.get(code, 0.0), _num(e.get("D")))
    return hits, enemy_hp


def measure_bases(heroes: list[dict], formation: dict[int, list[int]], battle: list) -> dict | None:
    """Each machine's base damage (its hit / its crew's damage sum) and base health (its full health / its crew's
    health sum) from a battle fought with this formation."""
    seen = attacks_in_battle(battle)
    if not seen:
        return None
    hits, enemy_hp = seen
    bonus = hero_bonuses(heroes)
    bases = {code: hit / _crew_sum(bonus, formation.get(code, []), DAMAGE) for code, hit in hits.items() if hit > 0}
    health = {m["code"]: _num(m.get("HT")) / _crew_sum(bonus, formation.get(m["code"], []), HEALTH)
              for m in battle[0]["warMachineList"]}
    if not bases and not any(health.values()):
        return None
    out = {"bases": {str(c): b for c, b in bases.items()}, "enemy_hp": enemy_hp}
    if any(health.values()):
        out["health"] = {str(c): h for c, h in health.items() if h > 0}
    return out


def merge_bases(old: dict | None, new: dict | None) -> dict | None:
    """Only battles against the weakest enemies count: against strong ones a hit is less their armour (a
    3.4-billion-health mission showed Golden horned at a tenth of its damage). A machine that didn't hit in the new
    battle (the enemies fell first) keeps its old base. The machines' own health shows in every battle."""
    if not new:
        return old
    health = {**(old or {}).get("health", {}), **new.get("health", {})}
    if new["enemy_hp"] > LOW_HP:
        return {**(old or {"bases": {}, "enemy_hp": new["enemy_hp"]}), "health": health} if health else old
    out = {"bases": {**(old or {}).get("bases", {}), **new["bases"]}, "enemy_hp": new["enemy_hp"]}
    return {**out, "health": health} if health else out


JOBS = ("damage", "toughness")   # a machine's job: deal damage, or last (health, and armour against each hit)
JOB_WORDS = {"damage": "damage", "dmg": "damage", "toughness": "toughness", "sustain": "toughness",
             "sustainability": "toughness", "tank": "toughness", "tough": "toughness"}


def default_job(code: int) -> str:
    return "toughness" if code == GOLIATH else "damage"


def parse_order(text) -> list[tuple[int, str]]:
    """(machine code, job) from the "Machine priority" setting, most important first: names (as on the War machines
    tab) or codes, each with an optional ":damage" or ":sustain", e.g. "Aegis:damage, 0:sustain"."""
    by_name = OLD_NAMES | {n.lower(): c for c, n in MACHINE_NAMES.items()}
    out: list[tuple[int, str]] = []
    for part in str(text or "").replace(";", ",").split(","):
        name, _, job = part.partition(":")
        name = name.strip().lower()
        if not name:
            continue
        code = by_name.get(name)
        if code is None:
            digits = name.removeprefix("machine").strip()
            code = int(digits) if digits.isdigit() else None
        if code is not None and code not in [c for c, _ in out]:
            out.append((code, JOB_WORDS.get(job.strip().lower(), default_job(code))))
    return out


def format_order(order: list[tuple[int, str]]) -> str:
    return ", ".join(f"{c}:{'sustain' if j == 'toughness' else 'damage'}" for c, j in order)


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


def toughness_model(bonus: dict, formation: dict, code: int, battle: list | None) -> tuple[float, float]:
    """(enemy attack, the machine's armour without its crew) for a machine that has to last. Goliath's comes from
    the latest battle; any other machine's armour is taken, like Goliath's before a battle, as 18% of the attack."""
    if code == GOLIATH:
        return armour_model(bonus, formation[GOLIATH], battle)[:2]
    return 1.0, FALLBACK_ARMOUR_SHARE / _crew_sum(bonus, formation.get(code, []), ARMOUR)


def recommend(heroes: list[dict], formation: dict[int, list[int]], battle: list | None = None,
              bases: dict[int, float] | None = None, order: list[int] | None = None, seats: int | None = None,
              fill=()) -> dict:
    """The best crews for the machines in `formation` (machine code -> hero codes on it now).

    `bases`: each machine's measured base damage (measure_bases); `order`: the player's machine order, best first.
    With either, every machine counts by its damage; without, only Thunderclap and Goliath do. `seats`: how many
    heroes a machine can take (engineer level); a crewed machine with fewer is filled up to it. `fill`: machines
    just put into the squad with no crew yet, crewed like the others (any other empty machine stays empty)."""
    bonus = hero_bonuses(heroes)
    fill = set(fill)
    full = seats or max((len(c) for c in formation.values()), default=4) or 4
    sizes = {code: max(len(crew), seats or 0) if crew else (full if code in fill else 0)
             for code, crew in formation.items()}
    if GOLIATH not in sizes:
        return {"ready": False, "reason": "Goliath isn't built yet."}
    goliath_now = formation[GOLIATH]
    attack, base_armour, armour_note = armour_model(bonus, goliath_now, battle)

    def toughness(crew) -> float:
        return toughness_of(bonus, crew, attack, base_armour)

    bases = {c: b for c, b in (bases or {}).items() if c in formation}
    crewed = [c for c in formation if formation[c] or c in fill]   # an empty machine (the airship) stays as it is
    order = [(c, j) for c, j in ((o, default_job(o)) if isinstance(o, int) else o for o in (order or []))
             if c in crewed]
    jobs = {c: default_job(c) for c in formation} | dict(order)
    models = {c: toughness_model(bonus, formation, c, battle) for c in crewed if jobs[c] == "toughness"}

    def tough(code: int, crew) -> float:
        attack_, armour_ = models[code]
        return toughness_of(bonus, crew, attack_, armour_)

    shown = {c: bases.get(c) for c in formation}
    if order:
        plan, rank = _plan_by_priority(bonus, formation, crewed, bases, order, jobs, tough, sizes)
        return _result(bonus, formation, plan, tough, armour_note, "order", shown, rank, jobs)
    if all(c in bases for c in crewed):
        plan, weight = _plan_by_damage(bonus, formation, crewed, bases, toughness, sizes)
        rank = sorted(formation, key=lambda c: (c != GOLIATH, -weight.get(c, 0), c))
        return _result(bonus, formation, plan, tough, armour_note, "measured", shown, rank, jobs)
    if THUNDERCLAP not in sizes:
        return {"ready": False, "reason": "Goliath or Thunderclap isn't built yet."}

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
        if formation[code] or code in fill:       # an empty machine (the airship) stays as the player left it
            gap = sizes[code] - len(plan[code])
            plan[code], free = plan[code] + free[:gap], free[gap:]

    rank = sorted(formation, key=lambda c: (c != THUNDERCLAP, c != GOLIATH, c))
    return _result(bonus, formation, plan, tough, armour_note, "classic", {}, rank, jobs)


def _plan_by_damage(bonus: dict, formation: dict, crewed: list[int], bases: dict, toughness, sizes: dict):
    """Crews for the most squad damage with the toughest Goliath: log(total damage) + log(Goliath's toughness).

    For a given Goliath crew the rest is exact: the total is a sum of base x crew sum, so the strongest damage
    heroes go on the machines that multiply them most, seat by seat."""
    rank = sorted((c for c in crewed if c != GOLIATH), key=lambda c: -bases[c])
    weight = dict(bases)
    by_damage = sorted(bonus, key=lambda h: -bonus[h][DAMAGE])

    def fill(goliath) -> dict:
        plan = {GOLIATH: list(goliath)}
        free = [h for h in by_damage if h not in goliath]
        for c in rank:
            n = sizes[c]
            plan[c], free = free[:n], free[n:]
        return plan

    def score(plan) -> float:
        total = sum(weight[c] * _crew_sum(bonus, plan.get(c, []), DAMAGE) for c in crewed)
        return math.log(total) + math.log(toughness(plan[GOLIATH]))

    size = sizes[GOLIATH]
    by_health = sorted(bonus, key=lambda h: -bonus[h][HEALTH])[:size + 6]
    by_armour = sorted(bonus, key=lambda h: -bonus[h][ARMOUR])[:size + 6]
    candidates = sorted(set(by_health) | set(by_armour) | set(formation[GOLIATH]))
    best = max((fill(g) for g in itertools.combinations(candidates, size)), key=score)
    now = {c: list(formation[c]) for c in crewed}
    if score(best) - score(now) < WORTH_IT:
        best = now
    for c in formation:
        best.setdefault(c, list(formation[c]))
    return best, weight


def _plan_by_priority(bonus: dict, formation: dict, crewed: list[int], bases: dict, order: list[tuple[int, str]],
                      jobs: dict, tough, sizes: dict) -> tuple[dict, list[int]]:
    """The player's priority: machine by machine, most important first, each takes the best heroes left for its
    job (the strongest damage, or the crew that lasts longest). Machines not listed follow, strongest first.
    A machine keeps its crew when the best one left is less than 0.5% better, so equal heroes don't swap."""
    listed = [c for c, _ in order]
    rank = listed + sorted((c for c in crewed if c not in listed), key=lambda c: (c != GOLIATH, -bases.get(c, 0)))
    free = set(bonus)
    plan: dict[int, list[int]] = {}
    for c in rank:
        n, now = sizes[c], list(formation[c])
        if jobs[c] == "toughness":
            by_health = sorted(free, key=lambda h: -bonus[h][HEALTH])[:n + 6]
            by_armour = sorted(free, key=lambda h: -bonus[h][ARMOUR])[:n + 6]
            pool = sorted(set(by_health) | set(by_armour))
            best = list(max(itertools.combinations(pool, min(n, len(pool))), key=lambda crew: tough(c, crew)))
            value = lambda crew: math.log(tough(c, crew))        # noqa: E731
        else:
            best = sorted(free, key=lambda h: (-bonus[h][DAMAGE], h not in now))[:n]
            value = lambda crew: math.log(_crew_sum(bonus, crew, DAMAGE))   # noqa: E731
        if set(now) <= free and value(best) - value(now) < WORTH_IT:
            # Keep the crew; a seat it doesn't fill (a new one, engineer level) still takes a hero, even one
            # adding nothing to this job.
            extra = [h for h in best if h not in now]
            best = now + (extra + sorted(free - set(now) - set(extra), key=lambda h: -sum(bonus[h])))[:n - len(now)]
        plan[c] = best
        free -= set(best)
    for c in formation:
        plan.setdefault(c, list(formation[c]))
    return plan, rank + [c for c in formation if c not in rank]


def _result(bonus: dict, formation: dict, plan: dict, tough, armour_note: str, ranked_by: str,
            bases: dict, rank: list[int], jobs: dict) -> dict:
    by_damage = sorted(bonus, key=lambda h: -bonus[h][DAMAGE])
    top = max((b for b in bases.values() if b), default=None)
    machines = []
    for code in rank:
        now, new = formation[code], plan[code]
        row = {"code": code, "name": MACHINE_NAMES.get(code, f"Machine {code}"), "job": jobs[code],
               "codes_now": list(now),
               "codes_best": list(new),
               "now": [hero_name(h) for h in now], "best": [hero_name(h) for h in new],
               "add": [hero_name(h) for h in new if h not in now],
               "remove": [hero_name(h) for h in now if h not in new]}
        if bases.get(code):
            row["base"] = round(bases[code])
            row["base_pct"] = round(100 * bases[code] / top)
            row["hit"] = round(bases[code] * _crew_sum(bonus, new, DAMAGE))
        if now:
            row["damage"] = round(_crew_sum(bonus, new, DAMAGE) / _crew_sum(bonus, now, DAMAGE), 3)
        if jobs[code] == "toughness" and now:
            row["health"] = round(_crew_sum(bonus, new, HEALTH) / _crew_sum(bonus, now, HEALTH), 3)
            row["armour"] = round(_crew_sum(bonus, new, ARMOUR) / _crew_sum(bonus, now, ARMOUR), 3)
            row["toughness"] = round(tough(code, new) / tough(code, now), 3)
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
        "ranked_by": ranked_by,
        "priority": format_order([(c, jobs[c]) for c in rank if formation[c] or plan[c]]),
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


def inputs(store) -> tuple[list[dict], dict[int, list[int]]] | None:
    """(the heroes with the jewels enchanted since the game loaded, the crews now) from the saved game data."""
    heroes_msg = store.get("SetHeroesReply")
    warfront = store.get("LoadWarfrontReply")
    heroes = next((x["list"] for x in heroes_msg or [] if isinstance(x, dict) and "list" in x), None)
    front = next((x for x in warfront or [] if isinstance(x, dict) and "formationList" in x), None)
    if not heroes or not front:
        return None
    formation = formation_of(store)[0]   # with the player's own changes since the game loaded
    heroes = [dict(h, jewelsRaw=[dict(j) for j in h.get("jewelsRaw", [])]) for h in heroes]
    for hero, slot in store.get("JewelEnchants") or []:   # jewels enchanted since the game loaded
        for h in heroes:
            if h["code"] == hero:
                for j in h["jewelsRaw"]:
                    if j["s"] == slot:
                        j["e"] = j.get("e", 0) + 1
    return heroes, formation


def battle_measurement(store, battle: list) -> dict | None:
    """The bases measured in this battle (just fought, so with the crews and jewels saved now)."""
    got = inputs(store)
    return measure_bases(got[0], got[1], [_decode(x) for x in battle]) if got else None


def swapped(formation: dict[int, list[int]], swaps) -> dict[int, list[int]]:
    """The squad after taking machines out and putting others in: an incoming machine has no crew yet, and the
    heroes of the outgoing one are free."""
    out = {c: list(h) for c, h in formation.items()}
    for gone, new in swaps:
        out.pop(gone, None)
        out[new] = []
    return out


def from_store(store, order=None, swaps=(), extra_bases=None) -> dict:
    """The recommendation from the saved game data (analytics snapshot), with the player's later changes.
    `order`: the "Machine order" setting (names or codes, best first). `swaps`: machines to take out of the squad
    and put in first ([(out, in)], squad.choose); `extra_bases`: strengths for machines not measured yet."""
    got = inputs(store)
    if not got:
        return {"ready": False, "reason": "No war machine data yet. Use 'Refresh data' (the game reloads once)."}
    heroes, formation = got
    formation = swapped(formation, swaps)
    battle = [_decode(x) for x in store.get("StartCampaignBattleReply") or []]
    measured = store.get("MachineBases") or {}
    bases = {int(c): b for c, b in measured.get("bases", {}).items()}
    bases = {**{int(c): b for c, b in (extra_bases or {}).items()}, **bases}
    engineer = engineer_of(store)
    result = recommend(heroes, formation, battle or None, bases=bases, order=parse_order(order),
                       seats=seats_for(engineer), fill=[new for _, new in swaps])
    if result.get("ready") and engineer is not None:
        result["engineer"], result["seats"] = engineer, seats_for(engineer)
    return result


def summary(result: dict) -> str | None:
    """One line for the activity log, or None when the crews are already the best."""
    if not result.get("ready") or not result.get("changes"):
        return None
    moves = [f"{', '.join(m['add'])} onto {m['name']}" for m in result["machines"] if m["add"]]
    return "[crews] better war machine crews: put " + "; ".join(moves) + " (details on the Analytics tab)"
