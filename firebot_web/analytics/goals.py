"""Long goals: the gear power that unlocks the next kind of map mission (Titan, Shadow, Sacred), and the next map rank.

Read off the game's own screens on 2026-12-13:
- Map info: "Titan missions are locked. Reach gear power 5,000,000,000 to unlock them."
- Gear power (Profile > Statistics, "Gear's power", statistic STA041) is the sum of every item's power, and an
  item's power (its card in Hall of heroes > Hero equipment) = 100 x 3^(rarity - 1) x 2^level x tier factor
  (tier 1 x1, tier 2 x1.5, tier 3 x2.5): legendary weapon 7: 1,036,800; epic chest 1: 5,400; uncommon ring 4:
  12,000; rare relic 6: 144,000; Muriel's gear 5,130,000 as the game shows it. So an enchant doubles an item's
  power; up to level 7 it also doubles the cost, so power per crystal is fixed per item (rarity and tier), and
  from level 8 (cost x1.5 a level) it gets better still. A seal on a maxed item: x3 for the rarity, x4 for its
  two new levels.
- Map rank: honor (currency 4) is what missions pay, and it raises the rank. The map shows the rank's name and
  the honor towards the next one ("Warlord 4044 / 6000" with 12,644 honor: the next rank at 14,600 honor); the
  map missions task reads them each visit (data/map_rank.json). Rank List: General 5 squads, 16 missions,
  honor effect +400%; Warlord 6, 20, +2,000%; Hero 7, 22, +10,000%. The honor effect x total honor raises all
  main attributes of the heroes. Ranks 1-4: Champion 1, 5, +1%; Lieutenant 2, 8, +5%; Centurion 3, 10, +20%;
  Commander 4, 14, +100%; Vanquisher 8, 24, +50,000% (2026-12-18). Hero started at 14,600 honor and needs
  7,500 (read 2026-12-16), as the +1,500 a rank estimate said. Honor per mission = squads x duration / 30 min (wiki "Map": scout 30 min: 1, war 2 h: 4, dragon 4 h with 2 squads: 16).
"""

from __future__ import annotations

import json
import re
import time
from pathlib import Path

import numpy as np

from firebot_web.config import ROOT
from firebot_web.game_facts import POWER_GOALS

TIER_FACTOR = {1: 1.0, 2: 1.5, 3: 2.5}
RANK_FILE = ROOT / "data" / "map_rank.json"
HONOR = "4"
VOID_CRYSTALS = "1"
# The 40 map ranks (wiki "Map", List of ranks, 2026-12-29): title, total honor at which it starts, missions on the map,
# how many of those are silver (double rewards, twice the squads), honor effect in % as the game writes it. Squads =
# the rank's number. Ranks 1-9 are the same as in the game's Rank List, and the starts of 6-9 as read off the map.
RANK_LIST = [
    ("Champion", 0, 5, 0, "1"),
    ("Lieutenant", 200, 8, 0, "5"),
    ("Centurion", 1_100, 10, 0, "20"),
    ("Commander", 2_600, 14, 0, "100"),
    ("General", 5_100, 16, 0, "400"),
    ("Warlord", 8_600, 20, 0, "2k"),
    ("Hero", 14_600, 22, 0, "10k"),
    ("Vanquisher", 22_100, 24, 0, "50k"),
    ("Conqueror", 31_100, 26, 0, "250k"),
    ("Supreme Commander", 40_600, 26, 1, "2M"),
    ("Prince", 50_600, 26, 2, "40M"),
    ("King", 61_100, 26, 3, "800M"),
    ("Emperor", 72_100, 26, 4, "16B"),
    ("Ethereal Ruler", 83_600, 26, 5, "320B"),
    ("Divine Lord", 95_600, 26, 6, "6.4T"),
    ("Dragon Master", 108_100, 26, 7, "128T"),
    ("Titan King", 121_100, 26, 8, "2.56aa"),
    ("Mythic Hero", 134_600, 26, 9, "51.2aa"),
    ("Phoenix Rider", 148_600, 26, 10, "1.0ab"),
    ("Guardian of Olympus", 163_100, 26, 11, "30.0ab"),
    ("Astral Warrior", 178_100, 26, 12, "900ab"),
    ("Celestial Knight", 193_600, 26, 13, "27.0ac"),
    ("Cosmic Defender", 209_600, 26, 14, "810ac"),
    ("Gatekeeper of Asgard", 226_100, 26, 15, "24.3ad"),
    ("Demigod", 243_100, 26, 16, "729ad"),
    ("Angel Protector", 260_600, 26, 17, "21.8ae"),
    ("Archangel Lieutenant", 278_600, 26, 18, "1.0af"),
    ("Lord of Aether", 297_100, 26, 19, "30.0af"),
    ("Stardrake Rider", 316_100, 26, 20, "900.0af"),
    ("Celestial Warlord", 335_600, 26, 21, "27.0ag"),
    ("Nebula Chieftain", 395_500, 26, 21, "810ag"),
    ("Galactic Overlord", 504_600, 26, 21, "24.3ah"),
    ("Eclipse Sovereign", 674_100, 26, 21, "729ah"),
    ("Starforged Paladin", 913_600, 26, 21, "21.9ai"),
    ("Elysium Commander", 1_233_100, 26, 22, "656ai"),
    ("Quantum Ruler", 1_642_600, 26, 22, "19.7aj"),
    ("Infinite Guardian", 2_152_100, 26, 22, "590aj"),
    ("Void Emperor", 2_771_600, 26, 22, "17.7ak"),
    ("Universe Architect", 3_511_100, 26, 22, "531ak"),
    ("Primordial Sentinel", 4_380_600, 26, 23, "15.9al"),
]


def big_number(text: str) -> float:
    """A number as the game writes it: "250k", "16B", "2.56aa" (after T come aa = 10^15, ab = 10^18, ...)."""
    digits = text.rstrip("abcdefghijklmnopqrstuvwxyzMBT")
    unit = text[len(digits):]
    if len(unit) == 2:
        power = 15 + 3 * (26 * (ord(unit[0]) - 97) + ord(unit[1]) - 97)
    else:
        power = {"": 0, "k": 3, "M": 6, "B": 9, "T": 12}[unit]
    return float(f"{digits}e{power}")


# name -> (rank, squads, missions, honor effect %)
RANKS = {name: (n, n, missions, big_number(effect)) for n, (name, _, missions, _, effect) in enumerate(RANK_LIST, 1)}
# Where each rank starts, checked against the map for 6-9. What the map shows replaces these (learned_starts).
KNOWN_STARTS = {n: (row[1], "game" if 6 <= n <= 9 else "wiki") for n, row in enumerate(RANK_LIST, 1)}
SEAL_NAMES = {5: "legendary seal", 6: "mythic seal", 7: "titan seal", 8: "angel seal", 9: "celestial seal"}


# --- gear power ---------------------------------------------------------------------------------------------

def item_power(rarity: int, level: int, slot: int) -> float:
    from firebot_web.analytics.model import SLOTS
    if not rarity or slot not in SLOTS:
        return 0.0
    return 100 * 3 ** (rarity - 1) * 2 ** level * TIER_FACTOR[SLOTS[slot][1]]


def gear_power(heroes: list[dict]) -> float:
    return sum(item_power(g.get("r", 0), g.get("e", 0), g["s"]) for h in heroes for g in h.get("gearsRaw", []))


def titan_path(heroes: list[dict], crystals: int, per_day: float | None, target: float | None = None) -> dict:
    """How to reach `target` gear power: enchants first, the most power per void crystal first (held seals
    raise items on the way), then seals on the strongest maxed items. No target: the next mission kind's."""
    from firebot_web.analytics.model import RARITY, SEAL_LEVEL, SLOTS, enchant_cost, held_seals, hero_name
    items = [{"hero": hero_name(h["code"]), "slot": g["s"], "r": g.get("r", 0), "e": g.get("e", 0),
              "seals": held_seals(h, g["s"])} for h in heroes for g in h.get("gearsRaw", [])
             if g.get("r") and g.get("s") in SLOTS]
    start = power = sum(item_power(i["r"], i["e"], i["slot"]) for i in items)
    mission = None
    if target is None:
        mission, target = next(((n, p) for n, p in POWER_GOALS if p > start), POWER_GOALS[-1])
    marks = [m for m in (0.5e9, 1e9, 1.5e9, 2e9, 3e9, 4e9, 5e9, 1e10, 2e10, 4e10, 6e10, 1e11, 2e11, 4e11) if start < m < target]
    marks += [target] if target > start else []
    milestones, spent, enchants, first = [], 0, 0, []
    while power < target:
        best = None
        for i in items:
            if i["e"] >= 2 * i["r"]:
                continue
            r2 = i["r"] + 1 if i["r"] + 1 in i["seals"] and i["e"] + 1 >= SEAL_LEVEL.get(i["r"], 99) else i["r"]
            gain = item_power(r2, i["e"] + 1, i["slot"]) - item_power(i["r"], i["e"], i["slot"])
            cost = enchant_cost(i["e"], SLOTS[i["slot"]][1])[0]
            if best is None or gain / cost > best[0]:
                best = (gain / cost, i, r2, gain, cost)
        if best is None:
            break
        _, i, r2, gain, cost = best
        if len(first) < 8:
            first.append({"hero": i["hero"], "slot": SLOTS[i["slot"]][0], "rarity": RARITY.get(i["r"]),
                          "from": i["e"], "to": i["e"] + 1, "becomes": RARITY.get(r2) if r2 != i["r"] else None,
                          "power_gain": round(gain), "cost": cost})
        i["r"], i["e"] = r2, i["e"] + 1
        power += gain
        spent += cost
        enchants += 1
        while marks and power >= marks[0]:
            milestones.append(_mark(marks.pop(0), spent, enchants, crystals, per_day))
    cap = {"power": round(power), "crystals": spent, "enchants": enchants,
           "days": _days(spent, crystals, per_day)}
    # Then seals: the strongest maxed items first (x3 for the rarity, x4 for its two new levels = x12).
    seals, by_type = [], {}
    for i in sorted(items, key=lambda i: -item_power(i["r"], i["e"], i["slot"])):
        if power >= target:
            break
        if i["e"] < 2 * i["r"] or i["r"] + 1 not in SEAL_NAMES:
            continue
        now = item_power(i["r"], i["e"], i["slot"])
        after = item_power(i["r"] + 1, i["e"] + 2, i["slot"])
        cost = sum(enchant_cost(i["e"] + k, SLOTS[i["slot"]][1])[0] for k in (0, 1))
        power += after - now
        seal = SEAL_NAMES[i["r"] + 1]
        by_type[seal] = by_type.get(seal, 0) + 1
        seals.append({"hero": i["hero"], "slot": SLOTS[i["slot"]][0], "from": RARITY.get(i["r"]),
                      "to": RARITY.get(i["r"] + 1), "seal": seal, "power_gain": round(after - now),
                      "crystals": cost, "power_after": round(power)})
    return {"target": target, "mission": mission, "power": round(start), "crystals": crystals, "per_day": round(per_day) if per_day else None,
            "first": first, "milestones": milestones, "cap": cap, "seals": seals,
            "seals_by_type": by_type, "reachable": power >= target, "power_with_seals": round(power)}


def _days(cost: float, have: float, per_day: float | None) -> float | None:
    if cost <= have:
        return 0.0
    return round((cost - have) / per_day, 1) if per_day else None


def _mark(power: float, spent: int, enchants: int, have: int, per_day: float | None) -> dict:
    return {"power": power, "crystals": spent, "enchants": enchants, "days": _days(spent, have, per_day)}


# --- map rank -------------------------------------------------------------------------------------------------

def _read(img: np.ndarray, rect, whitelist: str, threshold: int = 220) -> str:
    import cv2
    import pytesseract
    x1, y1, x2, y2 = rect
    gray = cv2.cvtColor(img[y1:y2, x1:x2], cv2.COLOR_BGR2GRAY)
    binary = 255 - (gray > threshold).astype(np.uint8) * 255      # the white digits, over the coloured bar
    binary = cv2.resize(binary, None, fx=3, fy=3, interpolation=cv2.INTER_CUBIC)
    binary = cv2.copyMakeBorder(binary, 10, 10, 10, 10, cv2.BORDER_CONSTANT, value=255)
    return pytesseract.image_to_string(binary, config=f"--psm 7 -c tessedit_char_whitelist={whitelist}").strip()


RANK_NAME = (140, 32, 380, 60)      # map screen, top left: the rank's name ...
RANK_BAR = (140, 60, 380, 88)       # ... and "4044 / 6000" on its bar
HONOR_TOTAL = (905, 10, 990, 40)    # top bar: the honor you have


def known_rank_name(name: str) -> str:
    """A rank name read off the map, snapped to a known one when only a letter or two differ (seen 2026-12-28:
    "Vanguisher" for Vanquisher). A name nothing like a known rank, a new one, is kept as read."""
    import difflib

    match = difflib.get_close_matches(name, list(RANKS), n=1, cutoff=0.8)
    return match[0] if match else name


def read_rank(img: np.ndarray) -> dict | None:
    """The rank, its progress and the honor you have, from the map screen; None if they can't be read."""
    letters = "ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz "
    for threshold in (220, 230):
        bar = re.fullmatch(r"(\d+)/(\d+)", _read(img, RANK_BAR, "0123456789/", threshold))
        honor = _read(img, HONOR_TOTAL, "0123456789,", threshold).replace(",", "")
        if bar and honor.isdigit() and int(bar.group(1)) <= int(bar.group(2)) <= int(honor) + int(bar.group(2)):
            name = known_rank_name(" ".join(_read(img, RANK_NAME, letters, threshold).split()))
            return {"name": name, "progress": int(bar.group(1)), "needed": int(bar.group(2)), "honor": int(honor)}
    return None


def remember_rank(reading: dict, now: float | None = None) -> None:
    """Keep the latest readings (one an hour at most, the last 14 days): the honor rate comes from them."""
    data = load_ranks()
    now = now or time.time()
    if data and now - data[-1]["t"] < 3600 and data[-1]["honor"] == reading["honor"]:
        return
    data = [r for r in data if now - r["t"] < 14 * 86400] + [dict(reading, t=now)]
    RANK_FILE.parent.mkdir(exist_ok=True)
    tmp = RANK_FILE.with_suffix(".tmp")
    tmp.write_text(json.dumps(data))
    tmp.replace(RANK_FILE)


def load_ranks() -> list[dict]:
    try:
        data = json.loads(RANK_FILE.read_text())
        return data if isinstance(data, list) else []
    except (OSError, ValueError):
        return []


def per_day(points: list[tuple[float, float]], days: float = 3.0) -> float | None:
    """The average daily gain over the last `days` of (time, amount) points, at least half a day of them."""
    points = sorted(points)
    if len(points) < 2:
        return None
    end = points[-1][0]
    recent = [p for p in points if end - p[0] <= days * 86400]
    span = recent[-1][0] - recent[0][0]
    if span < 12 * 3600:
        return None
    return max(0.0, (recent[-1][1] - recent[0][1]) / span * 86400)


def agreed(readings: list[dict]) -> list[dict]:
    """The readings that agree with most others of their rank on where it starts (honor - progress) and how much
    it needs. The map's numbers are read off the screen, and a few come out with a digit too many or too few
    (seen 2026-12-16..18: "1163 / 7500" for 163, "75006" for 7500, honor 148658): those are left out."""
    from collections import Counter

    votes: dict[str, Counter] = {}
    for r in readings:
        votes.setdefault(r["name"], Counter())[(r["honor"] - r["progress"], r["needed"])] += 1
    best = {name: c.most_common(1)[0][0] for name, c in votes.items()}
    return [r for r in readings if (r["honor"] - r["progress"], r["needed"]) == best[r["name"]]]


def learned_starts(readings: list[dict]) -> dict[int, tuple[int, str]]:
    """Rank start honor read off the map: each reading gives its rank's start and the next one's."""
    out = {}
    for r in agreed(readings):
        info = RANKS.get(r["name"])
        if info:
            start = r["honor"] - r["progress"]
            out[info[0]] = (start, "game")
            out[info[0] + 1] = (start + r["needed"], "game")
    return out


def rank_starts(readings: list[dict]) -> dict[int, tuple[int, str]]:
    """Total honor at which each rank starts, with where it comes from: read off the map (game) or the wiki."""
    return dict(sorted((KNOWN_STARTS | learned_starts(readings)).items()))


def rank_forecast(readings: list[dict], honor_history: list[tuple[float, float]], honor_now: int | None,
                  ranks_ahead: int = 4) -> dict:
    """When the next map ranks come, from the latest reading of the map and the honor earned per day. A rank adds
    a squad, and missions pay about the same honor per squad-hour, so each later rank's rate is scaled by its
    squads."""
    readings = agreed(readings)
    if not readings:
        return {"ready": False, "reason": "The bot reads your map rank when it next opens the map."}
    last = readings[-1]
    points = honor_history + [(r["t"], r["honor"]) for r in readings]
    rate = per_day(points)
    honor = max(last["honor"], honor_now or 0)
    start = last["honor"] - last["progress"]
    next_at = start + last["needed"]
    missing = max(0, next_at - honor)
    now = RANKS.get(last["name"])
    number = now[0] if now else None
    nxt = next((v for v in RANKS.values() if now and v[0] == now[0] + 1), None)
    nxt_name = next((k for k, v in RANKS.items() if v is nxt), None)
    out = {"ready": True, "rank": last["name"], "rank_number": number, "honor": honor,
           "next_at": next_at, "missing": missing,
           "progress_pct": round(min(100.0, 100 * (honor - start) / last["needed"]), 1) if last["needed"] else 100.0,
           "per_day": round(rate, 1) if rate else None,
           "days": round(missing / rate, 1) if rate else None, "read_at": last["t"],
           "now": _rank_info(last["name"], now), "next": _rank_info(nxt_name, nxt) if nxt else None}
    if now and nxt:     # the honor effect x your honor raises all main attributes
        out["attributes_x"] = round((1 + honor * nxt[3] / 100) / (1 + honor * now[3] / 100), 2)
    if number:
        starts = rank_starts(readings)
        if number < len(RANK_LIST):
            starts[number + 1] = (next_at, "game")
        ladder, days, at, squads = [], 0.0, honor, number
        for n, (name, _, missions, silver, effect) in enumerate(RANK_LIST[:number + ranks_ahead], 1):
            row = {"rank": n, "name": name, "squads": n, "missions": missions, "silver": silver,
                   "honor_effect": effect, "starts_at": starts[n][0], "source": starts[n][1], "reached": n <= number}
            if n > number and rate:
                days += max(0, row["starts_at"] - at) / (rate * squads / number)
                at, squads = row["starts_at"], n
                row["days"] = round(days, 1)
                row["per_day"] = round(rate * (n - 1) / number)      # the rate while working towards it
            ladder.append(row)
        out["ladder"] = ladder
    return out


def _rank_info(name, info) -> dict | None:
    if not info:
        return {"name": name} if name else None
    return {"name": name, "rank": info[0], "squads": info[1], "missions": info[2], "honor_effect": info[3]}


# --- history from the message logs --------------------------------------------------------------------------

_cache: dict = {}


def history(log_dir: Path, days: int = 4) -> dict:
    """From the message logs: honor at each game load, and void crystals earned between loads (the balance
    plus what the gear enchants cost in between). Cached by the logs' sizes."""
    from firebot_web.analytics.model import SLOTS, enchant_cost
    files = sorted(log_dir.glob("ws-*.jsonl"))[-days:]
    key = tuple((f.name, f.stat().st_size) for f in files)
    if _cache.get("key") == key:
        return _cache["value"]
    honor, crystals, spent, last = [], [], 0, None
    for f in files:
        with f.open(encoding="utf-8", errors="replace") as fh:
            for line in fh:
                if "CurrenciesLoadReply" not in line and "EnchantGearReply" not in line:
                    continue
                try:
                    m = json.loads(line)
                    if m.get("dir") != "in":
                        continue
                    d = json.loads(m["data"])
                except (ValueError, KeyError, TypeError):
                    continue
                if d.get("SubFunction") == "EnchantGearReply":
                    try:
                        spent += enchant_cost(int(d["Data"][2]) - 1, SLOTS[int(d["Data"][1])][1])[0]
                    except (ValueError, KeyError, IndexError, TypeError):
                        pass
                    continue
                try:
                    x = d["Data"][0]
                    x = json.loads(x) if isinstance(x, str) else x
                    q = {c["c"]: c["q"] for c in x["curs"] if c.get("t") == "Currency"}
                except (ValueError, KeyError, IndexError, TypeError):
                    continue
                if HONOR in q:
                    honor.append((m["t"], q[HONOR]))
                if VOID_CRYSTALS in q:
                    if last is not None:
                        crystals.append((m["t"], q[VOID_CRYSTALS] - last + spent))
                    last, spent = q[VOID_CRYSTALS], 0
    earned, total = [], 0
    for t, gain in crystals:
        total += max(0, gain)
        earned.append((t, total))
    value = {"honor": honor, "crystals_earned": earned}
    _cache.update(key=key, value=value)
    return value


def build(store, heroes: list[dict], crystals: int, log_dir: Path) -> dict:
    hist = history(log_dir)
    honor_now = None
    from firebot_web.analytics.model import _decode_list
    for c in _decode_list(store.get("CurrenciesLoadReply"), "curs") or []:
        if c.get("c") == HONOR and c.get("t", "Currency") == "Currency":
            honor_now = c.get("q")
    return {"titan": titan_path(heroes, crystals, per_day(hist["crystals_earned"])),
            "rank": rank_forecast(load_ranks(), hist["honor"], honor_now)}
