"""Which of the player's war machines belong in the squad (up to 5), not only who crews them.

A machine's damage = its base x (1 + level bonus) x (1 + blueprint bonus) x (1 + rarity bonus) x ... x its crew
(wiki "War Machines", 2026-12-26): each level, each damage blueprint level and each rarity level of the machine
adds 5% multiplicatively, and the base differs per machine (the wiki's list, below). What the formula leaves out
(sacred cards, inscriptions, artifacts, the engineer) is either the same for every machine or not in the game's
data, so one factor is fitted from the machines the bot has measured (crews.measure_bases): on 2026-12-26
Goliath and Cloudfist gave the same factor, Thunderclap 18% less. So a machine that hasn't fought is only
estimated, and it takes a squad place only when its estimate beats the machine it replaces by a clear margin;
once it has fought, its measured strength counts, and the choice is made again.

Health and armour follow the same formula, each with its own blueprints (checked 2026-12-29 on the machines' health
and the enemy hits they took in the logged battles: one factor fits all five machines within 10%, with 4 to 55
blueprint levels). A machine's strength is the game's own power rating (wiki "War Machines", Power, 2026-12-29):
(10 x damage)^0.7 + health^0.7 + (10 x armour)^0.7, here with the same crew on every machine (the squad's average).

A machine swaps only for one of the same kind (damage for damage, healer for healer, tank for tank): the squad
keeps its shape, and the tank stays in front. A machine whose name (so kind and base) the bot doesn't know is
shown as unknown and never swapped; the most it could deal (as if it had the strongest base) is still shown, so a
machine far behind is seen to be behind whatever it is. The game's codes for the machines are the same on every account.
"""

from __future__ import annotations

import statistics

from firebot_web.analytics import crews as crew_model

# Base damage, health, armour and kind of every machine (wiki "War Machines", list of war machines, 2026-12-26).
STATS = {
    "Aegis": (890, 5100, 115, "damage"), "Cloudfist": (880, 6500, 125, "damage"),
    "FireCracker": (910, 4900, 110, "damage"), "Talos": (860, 6000, 130, "damage"),
    "Harvester": (960, 5500, 125, "damage"), "Judgement": (1080, 4700, 90, "damage"),
    "Thunderclap": (1050, 5200, 100, "damage"), "Curator": (380, 4100, 150, "healer"),
    "Hunter": (400, 4900, 130, "healer"), "Sentinel": (390, 4400, 170, "healer"),
    "Earthshatterer": (510, 10500, 270, "tank"), "Fortress": (460, 11000, 300, "tank"),
    "Goliath": (430, 12000, 280, "tank"),
}
# The game's code for each machine, as far as it is known (crews.MACHINE_NAMES).
NAMES = crew_model.MACHINE_NAMES
DAMAGE, HEALTH, ARMOUR = crew_model.DAMAGE, crew_model.HEALTH, crew_model.ARMOUR   # also the blueprints' types
# Machines whose name isn't known but whose kind is seen in the battles (none at the moment).
KINDS: dict[int, str] = {}
SQUAD_SIZE = 5
ESTIMATE_MARGIN = 0.25   # an unmeasured machine takes a place only when estimated 25% stronger
MEASURED_MARGIN = 0.02   # a measured one when 2% stronger, so equal machines don't swap back and forth


def owned(store) -> list[dict]:
    """The machines the player has (LoadWarfrontReply), with the upgrades made since the load."""
    warfront = store.get("LoadWarfrontReply")
    machines = next((x["warMachineList"] for x in warfront or [] if isinstance(x, dict) and "warMachineList" in x),
                    None) or []
    ups = {str(k): int(v) for k, v in (store.get("MachineUpgrades") or {}).items()}
    new_blueprints = store.get("MachineBlueprints") or {}
    out = []
    for m in machines:
        try:
            code = int(m["code"])
        except (KeyError, TypeError, ValueError):
            continue
        xp = float(m.get("xp") or 0) + 100 * ups.get(str(m.get("id")), 0)
        blueprints = {int(b.get("c", 0)): int(b.get("l", 0)) for b in m.get("blueprintUpgradesRaw") or []}
        for kind, count in (new_blueprints.get(str(m.get("id"))) or {}).items():
            blueprints[int(kind)] = blueprints.get(int(kind), 0) + count
        out.append({"code": code, "level": crew_model.machine_level(xp), "rarity": int(m.get("rarity") or 0),
                    "blueprints": [blueprints.get(i, 0) for i in range(3)]})
    return sorted(out, key=lambda m: m["code"])


def kind_of(code: int) -> str | None:
    name = NAMES.get(code)
    return STATS[name][3] if name in STATS else KINDS.get(code)


def growth(machine: dict, stat: int = DAMAGE) -> float:
    """5% more for each level, blueprint level of this stat and rarity level."""
    return 1.05 ** (machine["level"] - 1 + machine["blueprints"][stat] + machine["rarity"])


def estimate(machine: dict, stat: int = DAMAGE) -> float | None:
    """The machine's damage (or health, armour) before the common factor: its base x its growth. None when its
    name, so its base, isn't known."""
    name = NAMES.get(machine["code"])
    if name not in STATS:
        return None
    return STATS[name][stat] * growth(machine, stat)


def ceiling(machine: dict) -> float:
    """The most a machine whose name isn't known could deal: as if it had the strongest base of all machines."""
    return max(v[0] for v in STATS.values()) * growth(machine)


def _factor(machines: list[dict], measured: dict[int, float], stat: int) -> float | None:
    """What the formula leaves out: the median of measured / estimate over the machines that have both."""
    ratios = [measured[m["code"]] / e for m in machines if m["code"] in measured and (e := estimate(m, stat))]
    return statistics.median(ratios) if ratios else None


def strengths(machines: list[dict], bases: dict[int, float]) -> dict[int, tuple[float, str]]:
    """{code: (damage per crew point, "measured" or "estimated")}; machines neither measured nor estimable are left
    out. The estimate's factor is the median of measured / estimate over the machines that have both."""
    factor = _factor(machines, bases, DAMAGE)
    out = {}
    for m in machines:
        if m["code"] in bases:
            out[m["code"]] = (bases[m["code"]], "measured")
        elif factor and (e := estimate(m)):
            out[m["code"]] = (factor * e, "estimated")
    if factor:
        for m in machines:
            if m["code"] not in out:
                out[m["code"]] = (factor * ceiling(m), "at most")
    return out


def rating(damage: float, health: float, armour: float) -> float:
    """The game's power rating of a machine (wiki "War Machines", Power)."""
    return (10 * damage) ** 0.7 + health ** 0.7 + (10 * armour) ** 0.7


def overall(machines: list[dict], bases: dict[int, float], health: dict[int, float] | None = None,
            armour: float | None = None, crew: tuple[float, float, float] = (1.0, 1.0, 1.0)
            ) -> dict[int, tuple[float, str]]:
    """{code: (power rating with this crew, how its damage is known)}. `health`: measured per crew point, estimated
    for the others. `armour`: Goliath's measured armour / its estimate (armour_factor), used for every machine.
    `crew`: the crew's (damage, health, armour) sums. A stat never measured takes the damage's factor."""
    health = health or {}
    damage_factor = _factor(machines, bases, DAMAGE) or 1.0
    factors = (damage_factor, _factor(machines, health, HEALTH) or damage_factor, armour or damage_factor)
    damages = strengths(machines, bases)
    out = {}
    for m in machines:
        code = m["code"]
        if code not in damages:
            continue
        damage, how = damages[code]

        def power(stats) -> float:
            hp = health.get(code) or factors[HEALTH] * stats[HEALTH] * growth(m, HEALTH)
            return rating(damage * crew[DAMAGE], hp * crew[HEALTH],
                          factors[ARMOUR] * stats[ARMOUR] * growth(m, ARMOUR) * crew[ARMOUR])
        stats = STATS.get(NAMES.get(code))
        if stats is not None:
            out[code] = (power(stats), how)
        elif how == "at most":
            out[code] = (power([max(v[i] for v in STATS.values()) for i in range(3)]), how)
        else:      # measured damage of a machine without a name: its health and armour are a middling machine's
            out[code] = (power([statistics.median(v[i] for v in STATS.values()) for i in range(3)]), how)
    return out


def armour_factor(machines: list[dict], heroes: list[dict], formation: dict[int, list[int]],
                  battle: list | None) -> float | None:
    """Goliath's armour in the latest battle (without its crew) / its estimate; None when no battle shows it."""
    goliath = next((m for m in machines if m["code"] == crew_model.GOLIATH), None)
    if goliath is None or not battle or crew_model.armour_in_battle(battle) is None:
        return None
    _, base, _ = crew_model.armour_model(crew_model.hero_bonuses(heroes), formation.get(crew_model.GOLIATH, []), battle)
    return base / e if (e := estimate(goliath, ARMOUR)) else None


def average_crew(heroes: list[dict], formation: dict[int, list[int]]) -> tuple[float, float, float]:
    """The (damage, health, armour) sums of the squad's average crew."""
    bonus = crew_model.hero_bonuses(heroes)
    crews = [c for c in formation.values() if c]
    if not crews:
        return 1.0, 1.0, 1.0
    return tuple(statistics.mean(crew_model._crew_sum(bonus, c, stat) for c in crews)
                 for stat in (DAMAGE, HEALTH, ARMOUR))


def choose(machines: list[dict], squad: list[int], bases: dict[int, float],
           health: dict[int, float] | None = None, armour: float | None = None,
           crew: tuple[float, float, float] = (1.0, 1.0, 1.0)) -> dict:
    """The swaps that make the squad stronger: [(machine out, machine in)], and a row per owned machine."""
    power = overall(machines, bases, health, armour, crew)
    swaps: list[tuple[int, int]] = []
    now = list(squad)
    bench = [m["code"] for m in machines if m["code"] not in squad]
    for kind in ("damage", "healer"):
        while True:
            ins = sorted((c for c in bench if kind_of(c) == kind and c in power and power[c][1] != "at most"),
                         key=lambda c: -power[c][0])
            outs = sorted((c for c in now if kind_of(c) == kind and c in power and power[c][1] != "at most"),
                          key=lambda c: power[c][0])
            if not ins or not outs:
                break
            best, weakest = ins[0], outs[0]
            margin = ESTIMATE_MARGIN if power[best][1] == "estimated" else MEASURED_MARGIN
            if power[best][0] <= power[weakest][0] * (1 + margin):
                break
            swaps.append((weakest, best))
            now[now.index(weakest)] = best
            bench[bench.index(best)] = weakest
    top = max((p for p, how in power.values() if how != "at most"), default=0) or 1
    rows = []
    for m in machines:
        p = power.get(m["code"])
        rows.append({"code": m["code"], "name": crew_model.MACHINE_NAMES.get(m["code"], f"War machine {m['code']}"),
                     "kind": kind_of(m["code"]), "level": m["level"], "rarity": m["rarity"],
                     "blueprints": m["blueprints"], "in_squad": m["code"] in squad, "best": m["code"] in now,
                     "strength_pct": round(100 * p[0] / top) if p else None, "source": p[1] if p else None})
    rows.sort(key=lambda r: (not r["best"], -(r["strength_pct"] or 0), r["code"]))
    return {"swaps": swaps, "squad": now, "machines": rows}


def from_store(store) -> dict:
    """The machine advice from the saved game data; {"ready": False, ...} without war machine data."""
    formation = crew_model.formation_of(store)
    machines = owned(store)
    if not formation or not machines:
        return {"ready": False, "reason": "No war machine data yet. Use 'Refresh data' (the game reloads once)."}
    measured = store.get("MachineBases") or {}
    bases = {int(c): b for c, b in measured.get("bases", {}).items()}
    squad = sorted(formation[0])
    got = crew_model.inputs(store)
    battle = [crew_model._decode(x) for x in store.get("StartCampaignBattleReply") or []]
    # The latest battle's health until one is measured as it is fought (battles before 0.60.8).
    seen = measured.get("health") or (crew_model.battle_measurement(store, battle) or {}).get("health", {})
    health = {int(c): h for c, h in seen.items()}
    armour = armour_factor(machines, got[0], got[1], battle) if got else None
    crew = average_crew(*got) if got else (1.0, 1.0, 1.0)
    result = choose(machines, squad, bases, health, armour, crew)
    unknown = [r["name"] for r in result["machines"] if r["kind"] is None]
    return {"ready": True, **result, "unknown": unknown,
            "swap_names": [(crew_model.MACHINE_NAMES.get(a, f"War machine {a}"),
                            crew_model.MACHINE_NAMES.get(b, f"War machine {b}")) for a, b in result["swaps"]]}
