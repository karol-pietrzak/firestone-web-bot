"""Day by day: how the account grew each calendar day, from the game's own messages (logs/ws-<day>.jsonl).

What a day shows, and where it comes from:
- account level (visualLevel) and the best stage, from the game's saves (outgoing UpdateCharacter);
- hero damage and gold, from the game's stat summary (AttributesValidationSnapshot, sent a few times a day
  near the run's best stage): BasicDamageForAllHeroes and WaveGoldMultiplier in the day's last summary against
  the day before's, with both stages shown, since a summary at a higher stage also holds more hero levels;
- currencies (honor, void crystals, jewel dust, soulstone dust), beasts (LoadScarabGameReply), artifacts
  (TavernLoadReply), guardians (SetGuardiansReply) and war machines (LoadWarfrontReply): the game sends these
  only when it loads, so a day shows the last load of that day and is unknown without one;
- what was done that day (beast and artifact level-ups, guardian trainings, war machine upgrades), by command;
- runs ended that day and the firestones they gained, from the run summaries (runs.jsonl).
Finished days are kept in data/daily.json; today is read again when its log has grown.
"""

from __future__ import annotations

import json
import math
import re
import threading
from collections import Counter
from datetime import date, datetime
from pathlib import Path

from firebot_web.analytics import runs as runs_mod
from firebot_web.analytics.purse import merge_load
from firebot_web.config import ROOT

CACHE = ROOT / "data" / "daily.json"
VERSION = 4
_LOCK = threading.Lock()

# Currency ids in CurrenciesLoadReply whose names are known (checked against the game's screens).
CURRENCIES = {"4": "honor", "1": "void_crystals", "19": "jewel_dust", "34": "soulstone_dust", "0": "strange_dust"}
# Commands counted per day (key, commands).
DONE = [
    ("beast_level_ups", ("BeastLevelUp",)),
    ("artifact_level_ups", ("TavernLevelUpArtifact",)),
    ("guardian_trainings", ("GuardianTraining",)),
    ("war_machine_upgrades", ("WarMachineComponentUpgrade", "WarMachineBlueprintUpgrade", "WarmachineRarityLevelUp")),
    ("gear_enchants", ("EnchantGear",)),
    ("jewel_enchants", ("EnchantJewel",)),
    ("soulstone_enchants", ("EnchantSoulstone",)),
]
_LOADS = ("CurrenciesLoadReply", "LoadScarabGameReply", "TavernLoadReply", "SetGuardiansReply", "LoadWarfrontReply")
_SNAPSHOT = "AttributesValidationSnapshot|"
_STAT = re.compile(r"(BasicDamageForAllHeroes|WaveGoldMultiplier)=10\^(-?[\d.]+(?:[eE][-+]?\d+)?)")
_RUN_STAGE = re.compile(r"ThisRunStageMax=(\d+)")


def _payload(reply: dict):
    """The first element of a reply's Data, decoded when it is JSON text."""
    data = reply.get("Data")
    first = data[0] if isinstance(data, list) and data else None
    if isinstance(first, str):
        try:
            return json.loads(first)
        except ValueError:
            return None
    return first


def read_day(path: Path) -> dict:
    """The raw facts of one day's message log (see the module docstring)."""
    level = stage = None
    loads: dict[str, object] = {}
    snap: dict | None = None
    done: Counter = Counter()
    commands = {c for _, names in DONE for c in names}
    with path.open(encoding="utf-8", errors="replace") as fh:
        for line in fh:
            if '"dir": "out"' in line:
                if "UpdateCharacter|" in line:
                    m = runs_mod._LEVEL.search(line)
                    if m:
                        level = int(m.group(1))
                    m = runs_mod._STAGE.search(line)
                    if m:
                        stage = max(stage or 0, int(m.group(1)))
                    continue
                if _SNAPSHOT in line:
                    stats = {k: float(v) for k, v in _STAT.findall(line)}
                    m = _RUN_STAGE.search(line)
                    if stats and m:
                        snap = {"stage": int(m.group(1)), **stats}
                    continue
                name = line.split('"data": "', 1)[-1].split("|", 1)[0]
                if name in commands:
                    done[name] += 1
                continue
            if not any(k in line for k in _LOADS):
                continue
            try:
                reply = json.loads(json.loads(line)["data"])
            except (ValueError, KeyError, TypeError):
                continue
            sub = reply.get("SubFunction")
            if sub == "CurrenciesLoadReply" and sub in loads:   # the daily one with a single currency is no load
                loads[sub] = merge_load([loads[sub]], [_payload(reply)])[0][0]
            elif sub in _LOADS:
                loads[sub] = _payload(reply)
    return {"level": level, "best_stage": stage, "snapshot": snap,
            "done": dict(done), **_from_loads(loads)}


def _from_loads(loads: dict) -> dict:
    out: dict = {}
    cur = loads.get("CurrenciesLoadReply")
    if isinstance(cur, dict):
        q = {c.get("c"): c.get("q") for c in cur.get("curs", []) if c.get("t") == "Currency"}
        out["currencies"] = {name: q[cid] for cid, name in CURRENCIES.items() if cid in q}
    beasts = loads.get("LoadScarabGameReply")
    if isinstance(beasts, dict) and isinstance(beasts.get("beasts"), list):
        out["beasts"] = {"count": len(beasts["beasts"]), "levels": sum(b.get("level", 0) for b in beasts["beasts"])}
    tavern = loads.get("TavernLoadReply")
    if isinstance(tavern, dict) and isinstance(tavern.get("artifacts"), list):
        out["artifacts"] = {"count": len(tavern["artifacts"]), "levels": sum(a.get("l", 0) for a in tavern["artifacts"])}
    guard = loads.get("SetGuardiansReply")
    if isinstance(guard, dict) and isinstance(guard.get("list"), list):
        g = [x for x in guard["list"] if x.get("unlocked", True)]
        out["guardians"] = {"evolutions": sum(x.get("evolution", 0) for x in g), "xp": sum(x.get("xp", 0) for x in g)}
    wf = loads.get("LoadWarfrontReply")
    if isinstance(wf, dict) and isinstance(wf.get("warMachineList"), list):
        wm = wf["warMachineList"]
        out["war_machines"] = {
            "rarity": sum(x.get("rarity", 0) for x in wm), "xp": sum(x.get("xp", 0) for x in wm),
            "blueprints": sum(b.get("l", 0) for x in wm for b in x.get("blueprintUpgradesRaw", [])),
        }
    return out


def _cached(log_dir: Path, cache: Path) -> dict[str, dict]:
    try:
        saved = json.loads(cache.read_text())
    except (OSError, ValueError):
        saved = {}
    if saved.get("version") != VERSION:
        saved = {"version": VERSION, "days": {}}
    days = saved["days"]
    today = date.today().isoformat()
    changed = False
    for f in sorted(log_dir.glob("ws-*.jsonl")):
        day = f.stem[3:]
        size = f.stat().st_size
        if day in days and (day < today or days[day].get("_size") == size):
            continue
        days[day] = {**read_day(f), "_size": size}
        changed = True
    if changed:
        cache.parent.mkdir(parents=True, exist_ok=True)
        tmp = cache.with_suffix(".tmp")
        tmp.write_text(json.dumps(saved))
        tmp.replace(cache)
    return days


def _log_sum(values: list[float]) -> float | None:
    if not values:
        return None
    top = max(values)
    return top + math.log10(sum(10 ** (v - top) for v in values))


def _ratio(a: dict, b: dict, key: str) -> dict | None:
    """b's last stat summary against a's: {from, to: the stages, log10: the ratio as a power of ten}."""
    x, y = a.get("snapshot") or {}, b.get("snapshot") or {}
    if key not in x or key not in y:
        return None
    return {"from": x["stage"], "to": y["stage"], "log10": round(y[key] - x[key], 3)}


def days(n: int = 7, log_dir: Path = runs_mod.LOG_DIR, cache: Path = CACHE,
         runs_file: Path = runs_mod.RUNS_FILE) -> list[dict]:
    """The last n days, newest first, each with its values and the change from the day before."""
    with _LOCK:
        raw = _cached(log_dir, cache)
    by_day: dict[str, list[dict]] = {}
    for r in runs_mod.load(runs_file):
        by_day.setdefault(str(r.get("end", ""))[:10], []).append(r)
    keys = sorted(raw)
    out = []
    for i, day in enumerate(keys):
        d, prev = raw[day], raw[keys[i - 1]] if i else {}
        ended = by_day.get(day, [])
        gained = [r["firestones"]["gained_log10"] for r in ended
                  if isinstance(r.get("firestones"), dict) and r["firestones"].get("gained_log10") is not None]
        row = {
            "day": day,
            "weekday": datetime.fromisoformat(day).strftime("%a"),
            "level": d.get("level"), "level_change": _diff(prev.get("level"), d.get("level")),
            "best_stage": d.get("best_stage"),
            "runs": len(ended),
            "firestones_gained": runs_mod.fmt_big(_log_sum(gained)) if gained else None,
            "damage": _ratio(prev, d, "BasicDamageForAllHeroes") if prev else None,
            "gold": _ratio(prev, d, "WaveGoldMultiplier") if prev else None,
            "done": {key: n for key, names in DONE if (n := sum(d.get("done", {}).get(c, 0) for c in names))},
        }
        for key in ("beasts", "artifacts", "guardians", "war_machines"):
            now, before = d.get(key), prev.get(key)
            row[key] = None if now is None else {k: {"now": v, "change": _diff((before or {}).get(k), v)}
                                                 for k, v in now.items()}
        cur, before = d.get("currencies"), prev.get("currencies") or {}
        row["currencies"] = None if cur is None else {k: {"now": v, "change": _diff(before.get(k), v)}
                                                      for k, v in cur.items()}
        out.append(row)
    return list(reversed(out[-n:]))


def _diff(a, b):
    return None if a is None or b is None else b - a
