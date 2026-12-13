"""Long goals: the gear power that unlocks Titan map missions, and the next map rank.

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
  main attributes of the heroes.
"""

from __future__ import annotations

import json
import re
import time
from pathlib import Path

import numpy as np

from firebot_web.config import ROOT

TITAN_POWER = 5_000_000_000
TIER_FACTOR = {1: 1.0, 2: 1.5, 3: 2.5}
RANK_FILE = ROOT / "data" / "map_rank.json"
HONOR = "4"
VOID_CRYSTALS = "1"
# Map ranks as the Rank List shows them: name -> (rank, squads, missions, honor effect %). Ranks 1-4 weren't read.
RANKS = {"General": (5, 5, 16, 400), "Warlord": (6, 6, 20, 2000), "Hero": (7, 7, 22, 10000)}
SEAL_NAMES = {5: "legendary seal", 6: "mythic seal", 7: "titan seal", 8: "angel seal", 9: "celestial seal"}


# --- gear power ---------------------------------------------------------------------------------------------

def item_power(rarity: int, level: int, slot: int) -> float:
    from firebot_web.analytics.model import SLOTS
    if not rarity or slot not in SLOTS:
        return 0.0
    return 100 * 3 ** (rarity - 1) * 2 ** level * TIER_FACTOR[SLOTS[slot][1]]


def gear_power(heroes: list[dict]) -> float:
    return sum(item_power(g.get("r", 0), g.get("e", 0), g["s"]) for h in heroes for g in h.get("gearsRaw", []))


def titan_path(heroes: list[dict], crystals: int, per_day: float | None, target: float = TITAN_POWER) -> dict:
    """How to reach `target` gear power: enchants first, the most power per void crystal first (held seals
    raise items on the way), then seals on the strongest maxed items."""
    from firebot_web.analytics.model import RARITY, SEAL_LEVEL, SLOTS, enchant_cost, held_seals, hero_name
    items = [{"hero": hero_name(h["code"]), "slot": g["s"], "r": g.get("r", 0), "e": g.get("e", 0),
              "seals": held_seals(h, g["s"])} for h in heroes for g in h.get("gearsRaw", [])
             if g.get("r") and g.get("s") in SLOTS]
    start = power = sum(item_power(i["r"], i["e"], i["slot"]) for i in items)
    marks = [m for m in (0.5e9, 1e9, 1.5e9, 2e9, 3e9, 4e9, target) if m > start]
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
    return {"target": target, "power": round(start), "crystals": crystals, "per_day": round(per_day) if per_day else None,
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


def read_rank(img: np.ndarray) -> dict | None:
    """The rank, its progress and the honor you have, from the map screen; None if they can't be read."""
    letters = "ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz "
    for threshold in (220, 230):
        bar = re.fullmatch(r"(\d+)/(\d+)", _read(img, RANK_BAR, "0123456789/", threshold))
        honor = _read(img, HONOR_TOTAL, "0123456789,", threshold).replace(",", "")
        if bar and honor.isdigit() and int(bar.group(1)) <= int(bar.group(2)) <= int(honor) + int(bar.group(2)):
            name = " ".join(_read(img, RANK_NAME, letters, threshold).split())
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


def rank_forecast(readings: list[dict], honor_history: list[tuple[float, float]], honor_now: int | None) -> dict:
    """When the next map rank comes, from the latest reading of the map and the honor earned per day."""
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
    nxt = next((v for k, v in RANKS.items() if now and v[0] == now[0] + 1), None)
    nxt_name = next((k for k, v in RANKS.items() if v is nxt), None)
    out = {"ready": True, "rank": last["name"], "rank_number": now[0] if now else None, "honor": honor,
           "next_at": next_at, "missing": missing,
           "progress_pct": round(min(100.0, 100 * (honor - start) / last["needed"]), 1) if last["needed"] else 100.0, "per_day": round(rate, 1) if rate else None,
           "days": round(missing / rate, 1) if rate else None, "read_at": last["t"],
           "now": _rank_info(last["name"], now), "next": _rank_info(nxt_name, nxt) if nxt else None}
    if now and nxt:     # the honor effect x your honor raises all main attributes
        out["attributes_x"] = round((1 + honor * nxt[3] / 100) / (1 + honor * now[3] / 100), 2)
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
