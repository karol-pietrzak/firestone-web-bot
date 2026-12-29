"""The war machine campaign worked out from the wiki's rules: the enemies of a mission, and how likely the squad is
to win the next one.

Enemies (wiki "Warfront Campaign", Enemies): five equal machines without abilities. Damage 260, health 1,560 and
armour 30 on Easy 1, x the difficulty's multiplier, x1.2 a mission, x3 more every 10 missions. Checked 2026-12-29
against 20 missions in the logged battles (Easy 51-57, Normal 31-37, Hard 1-6): the health is exact in all of them.

A battle (read off the same logs): 20 rounds at most. Each round the player's machines go first, from the front
one, then the enemy's. A machine attacks the first enemy still standing: damage - armour. A healer also heals the first
of its own for 200% of its damage. Then its ability may fire: 25%, +3% for each rarity above Common (wiki "War
Machines"; 29% of 13,000 attacks in the logs, mostly Uncommon machines). With the squad of 2026-12-29 this leaves the
enemy 39%, 48% and 24% of its health on average in Easy 57, Normal 37 and Hard 6; the real battles left 47%, 52%, 27%.
"""

from __future__ import annotations

import random

from firebot_web.analytics import crews, squad
from firebot_web.analytics.battles import outcome

DAMAGE, HEALTH, ARMOUR = squad.DAMAGE, squad.HEALTH, squad.ARMOUR
MISSIONS = 90
ROUNDS = 20
ENEMY = (260, 1560, 30)
# Difficulty -> (what it multiplies the enemies by, campaign stars that unlock it).
DIFFICULTIES = {"easy": (1, 0), "normal": (360, 19), "hard": (2_478_600, 79), "insane": (5.8e12, 221),
                "nightmare": (2.92e18, 318), "merciless": (7.69e29, 449)}
# Machine -> (what its ability does, % of its damage, or of its health for "self", to how many). Wiki "War Machines".
ABILITIES = {
    "Aegis": ("hit", 160, 1), "Cloudfist": ("hit", 200, 1), "FireCracker": ("hit", 150, 1), "Talos": ("hit", 200, 1),
    "Harvester": ("last", 130, 2), "Judgement": ("random", 60, 5), "Thunderclap": ("random", 120, 3),
    "Earthshatterer": ("random", 80, 5), "Fortress": ("random", 60, 2), "Goliath": ("self", 10, 1),
    "Curator": ("weakest", 300, 1), "Hunter": ("heal", 350, 2), "Sentinel": ("heal", 150, 5),
}


def enemy(difficulty: str, mission: int) -> tuple[float, float, float]:
    """(damage, health, armour) of each enemy machine in this mission, counted from 1 as the game shows it."""
    times = DIFFICULTIES[difficulty][0] * 1.2 ** (mission - 1) * 3 ** ((mission - 1) // 10)
    return tuple(base * times for base in ENEMY)


def fighters(store) -> list[dict] | None:
    """The squad as it fights, front machine first; None when a machine's strength isn't known."""
    formation, got = crews.formation_of(store), crews.inputs(store)
    if not formation or not got:
        return None
    heroes, lineup = got
    bonus = crews.hero_bonuses(heroes)
    known = squad.measured_stats(store)
    rarity = {m["code"]: m["rarity"] for m in squad.owned(store)}
    out = []
    for code in sorted(lineup, key=lambda c: formation[1].get(c, 9)):
        name = squad.NAMES.get(code)
        if name not in ABILITIES or code not in known or not lineup[code]:
            return None
        damage, health, armour = (known[code][s] * crews._crew_sum(bonus, lineup[code], s)
                                  for s in (DAMAGE, HEALTH, ARMOUR))
        out.append({"code": code, "name": name, "damage": damage, "health": health, "armour": armour,
                    "healer": squad.STATS[name][3] == "healer", "chance": 0.25 + 0.03 * rarity.get(code, 0)})
    return out or None


def battle(ours: list[dict], foe: tuple[float, float, float], rng: random.Random) -> tuple[bool, float]:
    """One battle, worked out as the server does: (won, the share of the enemy's health left)."""
    damage, health, armour = foe
    mine = [m["health"] for m in ours]
    theirs = [health] * 5

    def heal(i: int, amount: float) -> None:
        mine[i] = min(ours[i]["health"], mine[i] + amount)

    for _ in range(ROUNDS):
        for i, m in enumerate(ours):
            if mine[i] <= 0:
                continue
            standing = [j for j, h in enumerate(theirs) if h > 0]
            if not standing:
                return True, 0.0
            theirs[standing[0]] -= max(0.0, m["damage"] - armour)
            alive = [k for k, h in enumerate(mine) if h > 0]
            if m["healer"]:
                heal(alive[0], 2 * m["damage"])
            if rng.random() >= m["chance"]:
                continue
            what, pct, count = ABILITIES[m["name"]]
            standing = [j for j, h in enumerate(theirs) if h > 0]
            if what == "self":
                heal(i, m["health"] * pct / 100)
            elif what == "weakest":
                heal(min(alive, key=lambda k: mine[k] / ours[k]["health"]), m["damage"] * pct / 100)
            elif what == "heal":
                for k in rng.sample(alive, min(count, len(alive))):
                    heal(k, m["damage"] * pct / 100)
            else:
                targets = {"hit": standing[:1], "last": standing[-count:]}.get(what)
                for j in rng.sample(standing, min(count, len(standing))) if targets is None else targets:
                    theirs[j] -= max(0.0, m["damage"] * pct / 100 - armour)
        if all(h <= 0 for h in theirs):
            return True, 0.0
        for h in theirs:
            front = next((k for k, own in enumerate(mine) if own > 0), None)
            if front is None:
                return False, sum(max(0.0, h) for h in theirs) / (5 * health)
            if h > 0:
                mine[front] -= max(0.0, damage - ours[front]["armour"])
    return False, sum(max(0.0, h) for h in theirs) / (5 * health)


def odds(ours: list[dict], foe: tuple[float, float, float], battles: int = 200) -> tuple[float, float]:
    """(the share of battles won, the average share of the enemy's health left), of `battles` worked out. The same
    squad and mission always give the same answer."""
    rng = random.Random(1)
    results = [battle(ours, foe, rng) for _ in range(battles)]
    return sum(won for won, _ in results) / battles, sum(left for _, left in results) / battles


def chance(store, name: str, mission: int) -> int | None:
    """The squad's chance to win a mission, in whole %, as the page shows it; None when it can't be worked out."""
    ours = fighters(store) if store is not None else None
    if not ours or name.lower() not in DIFFICULTIES:
        return None
    return round(100 * odds(ours, enemy(name.lower(), mission))[0])


def progress(store) -> list[tuple[str, int]] | None:
    """(difficulty, missions won) in the game's order, with the battles won since the load counted; None before the campaign loads."""
    warfront = store.get("LoadWarfrontReply") or []
    won = next((x for x in warfront if isinstance(x, dict) and set(x) & set(DIFFICULTIES)), None)
    if won is None:
        return None
    out = [[str(name), 1 + max((int(m) for m in done if str(m).isdigit()), default=-1)]
           for name, done in won.items() if isinstance(done, list)]
    for dif, count in (store.get("CampaignWins") or {}).items():       # won since the load (snapshot.py)
        if int(dif) < len(out):
            out[int(dif)][1] = max(out[int(dif)][1], count)
    last = [crews._decode(x) for x in store.get("StartCampaignBattleReply") or []]
    info = last[3] if len(last) > 3 and isinstance(last[3], dict) else {}
    try:
        dif, lvl = int(info["dif"]), int(info["lvl"])
        out[dif][1] = max(out[dif][1], lvl + bool((outcome(last) or (False,))[0]))
    except (KeyError, TypeError, ValueError, IndexError):
        pass
    return [(name, n) for name, n in out]


def _upgraded(ours: list[dict], code: int, stat: str | None) -> list[dict]:
    """The squad with 5 more blueprint levels of `stat` on one machine, or with its next rarity (stat None): 5% more
    for its own rarity, 5% more for every machine, and 3% more chance for its ability."""
    out = []
    for m in ours:
        m, own = dict(m), m["code"] == code
        for s in ("damage", "health", "armour"):
            if stat is None:
                m[s] *= 1.05 ** (2 if own else 1)
            elif own and s == stat:
                m[s] *= 1.05 ** 5
        if stat is None and own:
            m["chance"] += 0.03
        out.append(m)
    return out


def upgrades(store, ours: list[dict], foes: list, now: float) -> list[dict]:
    """What the owned machines can take next, best first: each one's next rarity (tools) and 5 more blueprint levels of
    the kind that helps most (the cheapest if none does). `needs_level`: the machine level a step waits for, None when
    the machine has it; those steps come last, and only for a machine with nothing to take now. `gain_pct`: how much
    less of the enemy's health is left in the squad's next missions (`now`: today). A machine on the bench doesn't
    fight: its rarity still adds 5% to every machine, its blueprints add nothing. 5 blueprint levels of any kind also raise the machine's milestone effect a step."""
    in_squad = {m["code"] for m in ours}
    out = []
    for m in squad.owned(store):
        code, options = m["code"], []
        rarity = squad.next_rarity(m)
        if rarity:
            options.append({"what": "rarity", "to": rarity["name"], "cost": rarity["tools"], "pays": "tools",
                            "needs_level": rarity["level"] if m["level"] < rarity["level"] else None})
        for i, stat in enumerate(("damage", "health", "armour")):
            level, total = m["blueprints"][i], sum(m["blueprints"])
            needs = -(-level // 5) * 5                       # the machine level whose cap allows level + 5
            if level + 5 <= squad.blueprint_cap(needs):
                options.append({"what": stat, "from": level, "to": level + 5, "pays": "blueprints",
                                "needs_level": needs if m["level"] < needs else None,
                                "cost": sum(squad.blueprint_cost(level + n) for n in range(5)),
                                "milestone": squad.MILESTONES.get(squad.NAMES.get(code)),
                                "milestone_from": squad.milestone_pct(total),
                                "milestone_to": squad.milestone_pct(total + 5)})
        for o in options:
            gain = 0.0
            if o["what"] == "rarity" or code in in_squad:       # a rarity helps every machine, blueprints only their own
                better = _upgraded(ours, code, None if o["what"] == "rarity" else o["what"])
                gain = now - sum(odds(better, foe)[1] for foe in foes) / len(foes)
            out.append({"code": code, "name": squad.NAMES.get(code, f"War machine {code}"), "in_squad": code in in_squad, "level": m["level"],
                        **o, "gain_pct": round(max(0.0, 100 * gain), 1)})
    out.sort(key=lambda o: (o["pays"] != "tools", o["needs_level"] is not None, -o["gain_pct"] / o["cost"], o["cost"]))
    best: dict = {}
    for o in out:
        best.setdefault((o["code"], o["pays"]), o)
    return list(best.values())


_cache: dict = {"key": None, "value": None}   # the last answer: it changes only when the squad or the missions do


def outlook(store) -> dict:
    """The next mission of each difficulty with its enemies, the squad's chance to win it, and the upgrades that
    would help most."""
    done = progress(store)
    if done is None:
        return {"ready": False}
    ours = fighters(store)
    key = repr((done, ours, squad.owned(store)))
    if _cache["key"] == key:
        return _cache["value"]
    stars, rows, foes, lefts = sum(n for _, n in done), [], [], []
    won = dict(done)
    for name, (_, needs) in DIFFICULTIES.items():
        mission = won.get(name, 0) + 1
        row = {"difficulty": name, "stars": needs, "open": name in won and stars >= needs, "won": won.get(name, 0),
               "mission": mission if mission <= MISSIONS else None, "chance_pct": None, "left_pct": None}
        if row["mission"]:
            foe = enemy(name, mission)
            row["enemy"] = {"damage": foe[0], "health": foe[1], "armour": foe[2]}
            if ours and row["open"]:
                win, left = odds(ours, foe)
                row["chance_pct"], row["left_pct"] = round(100 * win), round(100 * left)
                foes.append(foe)
                lefts.append(left)
        rows.append(row)
    value = {"ready": True, "stars": stars, "missions": rows,
             "upgrades": upgrades(store, ours, foes, sum(lefts) / len(lefts)) if foes else []}
    _cache.update(key=key, value=value)
    return value
