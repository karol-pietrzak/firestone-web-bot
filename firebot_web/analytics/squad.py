"""Which of the player's war machines belong in the squad (up to 5), not only who crews them.

A machine's damage = its base x (1 + level bonus) x (1 + blueprint bonus) x (1 + rarity bonus) x ... x its crew
(wiki "War Machines", 2026-12-26): each level, each damage blueprint level and each rarity level of the machine
adds 5% multiplicatively, and the base differs per machine (the wiki's list, below). What the formula leaves out
(sacred cards, inscriptions, artifacts, the engineer) is either the same for every machine or not in the game's
data, so one factor is fitted from the machines the bot has measured (crews.measure_bases): on 2026-12-26
Goliath and Cloudfist gave the same factor, Thunderclap 18% less. So a machine that hasn't fought is only
estimated, and it takes a squad place only when its estimate beats the machine it replaces by a clear margin;
once it has fought, its measured strength counts, and the choice is made again.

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
# The game's code for each machine, as far as it is known (seen in the game's data).
NAMES = {0: "Goliath", 2: "Thunderclap", 11: "Cloudfist"}
# Machines whose name isn't known yet but whose kind is seen in the battles: 4 hits enemies, 7 heals the squad.
KINDS = {4: "damage", 7: "healer"}
SQUAD_SIZE = 5
ESTIMATE_MARGIN = 0.25   # an unmeasured machine takes a place only when estimated 25% stronger
MEASURED_MARGIN = 0.02   # a measured one when 2% stronger, so equal machines don't swap back and forth


def owned(store) -> list[dict]:
    """The machines the player has (LoadWarfrontReply), with the upgrades made since the load."""
    warfront = store.get("LoadWarfrontReply")
    machines = next((x["warMachineList"] for x in warfront or [] if isinstance(x, dict) and "warMachineList" in x),
                    None) or []
    ups = {str(k): int(v) for k, v in (store.get("MachineUpgrades") or {}).items()}
    out = []
    for m in machines:
        try:
            code = int(m["code"])
        except (KeyError, TypeError, ValueError):
            continue
        xp = float(m.get("xp") or 0) + 100 * ups.get(str(m.get("id")), 0)
        blueprints = {int(b.get("c", 0)): int(b.get("l", 0)) for b in m.get("blueprintUpgradesRaw") or []}
        out.append({"code": code, "level": crew_model.machine_level(xp), "rarity": int(m.get("rarity") or 0),
                    "blueprints": [blueprints.get(i, 0) for i in range(3)]})
    return sorted(out, key=lambda m: m["code"])


def kind_of(code: int) -> str | None:
    name = NAMES.get(code)
    return STATS[name][3] if name in STATS else KINDS.get(code)


def estimate(machine: dict) -> float | None:
    """The machine's damage before the common factor: its base x 1.05 per level, damage blueprint level and
    rarity level. None when its name, so its base, isn't known."""
    name = NAMES.get(machine["code"])
    if name not in STATS:
        return None
    return STATS[name][0] * 1.05 ** (machine["level"] - 1 + machine["blueprints"][0] + machine["rarity"])


def ceiling(machine: dict) -> float:
    """The most a machine whose name isn't known could deal: as if it had the strongest base of all machines."""
    return max(v[0] for v in STATS.values()) * 1.05 ** (machine["level"] - 1 + machine["blueprints"][0] +
                                                        machine["rarity"])


def strengths(machines: list[dict], bases: dict[int, float]) -> dict[int, tuple[float, str]]:
    """{code: (damage per crew point, "measured" or "estimated")}; machines neither measured nor estimable are left
    out. The estimate's factor is the median of measured / estimate over the machines that have both."""
    ratios = [bases[m["code"]] / e for m in machines if m["code"] in bases and (e := estimate(m))]
    factor = statistics.median(ratios) if ratios else None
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


def choose(machines: list[dict], squad: list[int], bases: dict[int, float]) -> dict:
    """The swaps that make the squad stronger: [(machine out, machine in)], and a row per owned machine."""
    power = strengths(machines, bases)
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
    result = choose(machines, squad, bases)
    unknown = [r["name"] for r in result["machines"] if r["kind"] is None]
    return {"ready": True, **result, "unknown": unknown,
            "swap_names": [(crew_model.MACHINE_NAMES.get(a, f"War machine {a}"),
                            crew_model.MACHINE_NAMES.get(b, f"War machine {b}")) for a, b in result["swaps"]]}
