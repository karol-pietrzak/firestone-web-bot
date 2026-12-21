"""Run summaries: what happened between two temple empowerments (one "run"), from the game's own messages.

The game logs nothing special when the temple is empowered, but its next save (outgoing UpdateCharacter)
carries a new `lastEmpowermentTimestamp`, the stage back at 1 and the new firestone total. Everything in a
summary comes from the raw message log (logs/ws-<day>.jsonl) and the bot's log (logs/bot.log), so past runs
can be summarised as well as the one that just ended.
"""

from __future__ import annotations

import json
import math
import re
import threading
from collections import Counter
from datetime import date, datetime, timedelta
from pathlib import Path

from firebot_web.analytics import loot
from firebot_web.config import ROOT

LOG_DIR = ROOT / "logs"
RUNS_FILE = ROOT / "data" / "runs.jsonl"
_LOCK = threading.RLock()     # the startup backfill and the one after an empowerment may overlap

_EMPOWER = re.compile(r'lastEmpowermentTimestamp\\*"\s*:\s*([\d.]+)')
_STAGE = re.compile(r'curStage\\*"\s*:\s*(\d+)')
_LEVEL = re.compile(r'visualLevel\\*"\s*:\s*(\d+)')
_BIG = r'{id}\\*"\s*,\s*\\*"num\\*"\s*:\s*\{{\\*"MA\\*"\s*:\s*([\d.eE+-]+)\s*,\s*\\*"EX\\*"\s*:\s*(\d+)'
_GOLD = re.compile(_BIG.format(id="BIGCUR001"))
_FIRESTONES = re.compile(_BIG.format(id="BIGCUR002"))
# The server's answer to an empowerment: ["1", firestones gained, new total], both as log10 (seen 2026-12-08:
# 333.98 before, "334.5156" gained, "334.6257" after). The next save can come over a minute later.
_EMPOWER_REPLY = '{"Function":"CharacterReplies","SubFunction":"EmpowermentReply"'
VERSION = 4   # summaries older than this are made again from the logs, while the logs are still there

# What the summary counts, by the command the game sends (label, commands).
ACTIONS = [
    ("map missions claimed", ("CompleteMapMission",)),
    ("map missions started", ("StartMapMission",)),
    ("research claimed", ("CompleteFirestoneResearch",)),
    ("research started", ("StartFirestoneResearch",)),
    ("expeditions claimed", ("ClaimExpedition",)),
    ("rituals claimed", ("ClaimRitual",)),
    ("experiments claimed", ("CompleteAlchemyExperiment",)),
    ("guardian trainings", ("GuardianTraining",)),
    ("engineer tools", ("ClaimTools",)),
    ("warfront loot", ("ClaimWarfrontCampaignLoot",)),
    ("free pickaxes", ("ClaimFreePickaxes",)),
    ("expeditions started", ("StartExpedition",)),
    ("rituals started", ("StartRitual",)),
    ("experiments started", ("StartAlchemyExperiment",)),
    ("chests opened", ("OpenGearChest", "OpenJewelChest", "OpenCelestialChest", "OpenMysteryBox", "OpenOraclesGift",
                       "OpenPharaohsVault")),
    ("mail claimed", ("ClaimSystemMail",)),
    # Every speed-up, the free ones in a timer's last minutes too: the game sends both the same way, so the message
    # can't tell them apart (the bot only ever presses the free ones).
    ("speed-ups", ("DoMapMissionSpeedUp", "DoFirestoneResearchSpeedUp", "DoExperimentSpeedUp")),
    ("missions cancelled", ("CancelMapMission",)),
]
_CHEST_OPENINGS = next(names for label, names in ACTIONS if label == "chests opened")
_INVENTORY_REPLY = '{"Function":"PlayerInventoryReplies"'
MILESTONES = (100, 500, 1000, 1500, 2000)


# The game's own summary of your stats, sent each time the best stage passes a multiple of 25
# ("AttributesValidationSnapshot"). Multipliers come as 10^x and are kept as x; the rest as plain numbers.
STATS_MESSAGE = "AttributesValidationSnapshot"
_STAT = re.compile(r"([A-Za-z]+)=(10\^-?[\d.]+(?:[eE][-+]?\d+)?|-?[\d.]+(?:[eE][-+]?\d+)?)")
# (key, label, kind): "x" a multiplier (10^x), "less" a reduction (10^x below 1), "pct" an addend shown in %,
# "temple" a multiplier the game shows in % (the Temple of eternals: 10^2.71 is "5.132e4%"), "plain" as it is.
STATS = [
    ("BasicDamageForAllHeroes", "Hero damage", "x"),
    ("BasicMaximumHealthForAllHeroes", "Hero health", "x"),
    ("BasicArmorForAllHeroes", "Hero armor", "x"),
    ("GuardianDamageCommonMultiplier", "Guardian damage", "x"),
    ("WaveGoldMultiplier", "Gold", "x"),
    ("FirestonesBonusMultiplier", "Firestones found", "x"),
    ("FirestoneEffectTotal", "Firestone effect", "temple"),   # the temple's "Firestone effect": 10^x × 100 %
    ("MissionsAllBasicAttributesMultiplier", "Honor (map missions)", "x"),
    ("TeamBonusMultiplier", "Team bonus", "x"),
    ("LeadershipMultiplier", "Leadership", "x"),
    ("SpecializationDamageMultiplier", "Damage heroes", "x"),
    ("SpecializationTankMultiplier", "Tank heroes", "x"),
    ("SpecializationHealerMultiplier", "Healer heroes", "x"),
    ("AttackStyleMeleeMultiplier", "Melee heroes", "x"),
    ("AttackStyleRangedMultiplier", "Ranged heroes", "x"),
    ("AttackStyleSpellcasterMultiplier", "Spellcaster heroes", "x"),
    ("ResourceRageMultiplier", "Rage heroes", "x"),
    ("ResourceManaMultiplier", "Mana heroes", "x"),
    ("ResourceEnergyMultiplier", "Energy heroes", "x"),
    ("EnemyHealthReduction", "Enemy health", "less"),
    ("BossHealthReduction", "Boss health", "less"),
    ("EnemyDamageMultiplier", "Enemy damage", "less"),
    ("BossDamageMultiplier", "Boss damage", "less"),
    ("BasicAttackSpeedMultiplier", "Attack speed multiplier", "plain"),
    ("BasicCriticalChanceAddend", "Critical chance", "pct"),
    ("BasicCriticalDamageAddend", "Critical damage", "pct"),
    ("BasicDodgeAddend", "Dodge", "pct"),
]
_STAT_KEYS = {k for k, _, _ in STATS}


def read_stats(text: str) -> dict | None:
    """The stats in one of the game's summaries (its battleAttributes part), or None if it has too few."""
    if not text.startswith(STATS_MESSAGE):
        return None
    part = text.split("battleAttributes@", 1)[-1].split("|", 1)[0]
    values = {}
    for key, raw in _STAT.findall(part):
        if key in _STAT_KEYS:
            values[key] = float(raw[3:]) if raw.startswith("10^") else float(raw)
    stage = re.search(r"ThisRunStageMax=(\d+)", text)
    if len(values) < len(STATS) // 2:      # a partial one (seen: a single value), not worth keeping
        return None
    return {"stage": int(stage.group(1)) if stage else None, "values": values}


def stats_in(start: float, end: float, log_dir: Path = LOG_DIR) -> dict | None:
    """The last of the game's stat summaries between start and end, with when it came."""
    found = None
    for row in _rows(start, end, log_dir):
        if row["dir"] == "out" and row["data"].startswith(STATS_MESSAGE):
            got = read_stats(row["data"])
            if got:
                found = {"at": datetime.fromtimestamp(row["t"]).isoformat(timespec="seconds"), **got}
    return found


def _pct_text(log10: float) -> str:
    """A percentage written as the game writes big ones: 51,320% as "5.132e4%"."""
    if log10 < 4:
        return f"{10 ** log10:,.0f}%"
    exp = math.floor(log10)
    return f"{10 ** (log10 - exp):.3f}e{exp}%"


def _stat_text(kind: str, v: float) -> str:
    if kind == "temple":
        return _pct_text(v + 2)
    if kind == "x":
        return "×" + (f"{10 ** v:,.3g}" if v < 3 else fmt_big(v))
    if kind == "less":
        return f"{(10 ** v - 1) * 100:+.1f}%"
    if kind == "pct":
        return f"{v * 100:+.1f}%"
    return f"{v:.3f}"


def _change_text(kind: str, now: float, before: float) -> str | None:
    d = now - before
    if abs(d) < 1e-9:
        return None
    if kind in ("x", "temple"):
        return "×" + (f"{10 ** d:,.3g}" if d < 3 else fmt_big(d))
    if kind == "less":
        return f"{(10 ** now - 10 ** before) * 100:+.1f} points"
    if kind == "pct":
        return f"{d * 100:+.1f} points"
    return f"{d:+.3f}"


def with_buffs(rows: list[dict]) -> list[dict]:
    """Each run (oldest first) with "buffs": its stats from the game's summary and the change since the last
    run before it that had one (enchants, research, upgrades, beasts…: what changed for good)."""
    out, last = [], None
    for r in rows:
        st = r.get("stats")
        if not st:
            out.append(r)
            continue
        before = (last or {}).get("values", {})
        buffs = []
        for key, label, kind in STATS:
            if key not in st["values"]:
                continue
            v = st["values"][key]
            buffs.append({"key": key, "label": label, "now": _stat_text(kind, v),
                          "change": _change_text(kind, v, before[key]) if key in before else None,
                          "log10_change": round(v - before[key], 4) if kind in ("x", "temple") and key in before else None})
        out.append({**r, "buffs": {"stage": st.get("stage"), "at": st.get("at"), "since": (last or {}).get("at"),
                                   "list": buffs}})
        last = st
    return out


def _log10(m: re.Match | None) -> float | None:
    if not m:
        return None
    mantissa = float(m.group(1))
    return int(m.group(2)) + math.log10(mantissa) if mantissa > 0 else None


def fmt_big(log10: float | None) -> str:
    if log10 is None:
        return "–"
    exp = math.floor(log10)
    return f"{10 ** (log10 - exp):.2f}e{exp}"


def fmt_span(seconds: float) -> str:
    minutes = int(seconds // 60)
    return f"{minutes // 60}h{minutes % 60:02d}m" if minutes >= 60 else f"{minutes}m"


def _rows(start: float, end: float, log_dir: Path):
    """Message-log rows with start <= t <= end, oldest first."""
    day = date.fromtimestamp(start)
    while day <= date.fromtimestamp(end):
        path = log_dir / f"ws-{day.isoformat()}.jsonl"
        if path.exists():
            with path.open(errors="replace") as f:
                for line in f:
                    try:
                        row = json.loads(line)
                    except ValueError:
                        continue
                    if start <= row["t"] <= end:
                        yield row
        day += timedelta(days=1)


def _own(row: dict) -> bool:
    """The player's own state: our save going out, or our login data coming in (not other players' data)."""
    text = row["data"]
    return (row["dir"] == "out" and text.startswith("UpdateCharacter")) or \
        (row["dir"] == "in" and text.startswith('{"Function":"CharacterReplies","SubFunction":"CharacterLoad"'))


def empowerments(start: float, end: float, log_dir: Path = LOG_DIR) -> list[float]:
    """Times of the empowerments seen in the message log between start and end, oldest first."""
    found: list[float] = []
    for row in _rows(start, end, log_dir):
        if _own(row):
            m = _EMPOWER.search(row["data"])
            if m:
                t = float(m.group(1))
                if (not found or t > found[-1] + 1) and t <= end:
                    found.append(t)
    return found


def summarise(start: float, end: float, log_dir: Path = LOG_DIR, bot_log: Path | None = None) -> dict:
    """What happened in the run from `start` (an empowerment) to `end` (the next one, or now)."""
    stages: list[tuple[float, int]] = []
    levels: list[int] = []
    gold_peak = None
    firestones: list[tuple[float, float]] = []
    empowered = None   # (gained, total) as log10, from the server's EmpowermentReply
    actions: Counter = Counter()
    by_bot: Counter = Counter()
    loot_bot: Counter = Counter()          # what the chests the bot opened held
    bot_opened = -1.0                      # when the bot last sent a chest opening
    stats = None                           # the game's last stat summary in the run
    for row in _rows(start, end + 30, log_dir):   # the save right after `end` carries the new firestones
        text, t = row["data"], row["t"]
        if row["dir"] == "out" and t <= end and text.startswith(STATS_MESSAGE):
            got = read_stats(text)
            if got:
                stats = {"at": datetime.fromtimestamp(t).isoformat(timespec="seconds"), **got}
            continue
        if row["dir"] == "in" and t >= end - 1 and empowered is None and text.startswith(_EMPOWER_REPLY):
            try:
                data = json.loads(text)["Data"]
                empowered = (float(data[1]), float(data[2]))
            except (ValueError, KeyError, IndexError, TypeError):
                pass
            continue
        if row["dir"] == "in" and t <= end + 10 and text.startswith(_INVENTORY_REPLY) and t - bot_opened < 10:
            try:
                data = json.loads(text)
                if str(data.get("SubFunction", "")).startswith("Open"):
                    loot_bot += loot.contents(data.get("Data"))
                    bot_opened = -1.0
            except ValueError:
                pass
            continue
        if _own(row):
            if t <= end + 1:
                m = _STAGE.search(text)
                if m:
                    stages.append((t, int(m.group(1))))
                m = _LEVEL.search(text)
                if m:
                    levels.append(int(m.group(1)))
                g = _log10(_GOLD.search(text))
                if g is not None and (gold_peak is None or g > gold_peak):
                    gold_peak = g
            f = _log10(_FIRESTONES.search(text))
            if f is not None:
                firestones.append((t, f))
        elif row["dir"] == "out" and t <= end:
            name = text.split("|", 1)[0]
            actions[name] += 1
            if row.get("bot"):
                by_bot[name] += 1
                if name in _CHEST_OPENINGS:
                    bot_opened = t

    # The first save of a run still shows the stage the old run ended on for a moment: start from stage 1.
    stages = [(t, s) for t, s in stages if t > start + 2 or s <= 5]
    best = max((s for _, s in stages), default=None)
    reached = {}
    for goal in MILESTONES:
        hit = next((t for t, s in stages if s >= goal), None)
        if hit is not None:
            reached[str(goal)] = fmt_span(hit - start)
    # Longest time on one stage: from the save that showed it to the next change (or the end).
    longest = (0.0, None)
    for (t1, s1), (t2, _) in zip(stages, stages[1:] + [(end, None)]):
        if t2 - t1 > longest[0]:
            longest = (t2 - t1, s1)

    counts = {}
    for label, names in ACTIONS:
        n = sum(actions[x] for x in names)
        if n:
            bot = sum(by_bot[x] for x in names)
            counts[label] = f"{n} ({bot} by the bot)" if by_bot else n

    events = Counter()
    if bot_log is not None and bot_log.exists():
        for line in bot_log.read_text(errors="replace").splitlines():
            m = re.match(r"\[(\d\d-\d\d) (\d\d:\d\d:\d\d)\] (.*)", line)
            if not m:
                continue
            t = datetime.strptime(f"{date.fromtimestamp(start).year}-{m.group(1)} {m.group(2)}", "%Y-%m-%d %H:%M:%S")
            if start <= t.timestamp() <= end:
                msg = m.group(3)
                if "FAILED" in msg:
                    events["task failures"] += 1
                elif msg.startswith("reloading the game to get the run moving"):
                    events["reloads for a stuck run"] += 1
                elif msg.startswith("the run has been on stage"):
                    events["stuck warnings"] += 1

    fs = _firestones(firestones, end, empowered)
    if fs and fs.get("gained_log10") is not None and end > start:
        fs["per_hour"] = fmt_big(fs["gained_log10"] - math.log10((end - start) / 3600))
    return {
        "version": VERSION,
        "start": datetime.fromtimestamp(start).isoformat(timespec="seconds"),
        "end": datetime.fromtimestamp(end).isoformat(timespec="seconds"),
        "duration": fmt_span(end - start),
        "best_stage": best,
        "end_stage": next((s for t, s in reversed(stages) if t < end), None),
        "stages_per_hour": round(best / ((end - start) / 3600), 1) if best and end > start else None,
        "reached": reached,
        "longest_on_one_stage": {"stage": longest[1], "for": fmt_span(longest[0])} if longest[1] else None,
        "level": f"{levels[0]} → {levels[-1]}" if levels and levels[0] != levels[-1] else (levels[-1] if levels else None),
        "gold_peak": fmt_big(gold_peak),
        "firestones": fs,
        "actions": counts,
        "bot_events": dict(events),
        "chest_loot": loot.describe(loot_bot) or None,
        "stats": stats,
    }


def _firestones(values: list[tuple[float, float]], end: float,
                empowered: tuple[float, float] | None = None) -> dict | None:
    """Firestone total before the empowerment and after it: from the server's answer to the empowerment, or
    else from the save that starts the next run."""
    before = [f for t, f in values if t < end - 1]
    after = [f for t, f in values if t >= end - 1]
    b = before[-1] if before else None
    if empowered:
        gained, a = empowered
    elif b is not None and after:
        a = after[0]
        gained = a + math.log10(1 - 10 ** (b - a)) if a > b else None
    else:
        return None
    return {"before": fmt_big(b), "after": fmt_big(a), "gained": fmt_big(gained),
            "gained_log10": round(gained, 4) if gained is not None else None}


def headline(s: dict) -> str:
    """One line for the bot's log."""
    parts = [f"run ended after {s['duration']}", f"best stage {s['best_stage']}"]
    if s.get("firestones") and s["firestones"]["gained"] != "–":
        parts.append(f"firestones +{s['firestones']['gained']}")
    if s.get("longest_on_one_stage"):
        lo = s["longest_on_one_stage"]
        parts.append(f"longest on one stage: {lo['stage']} for {lo['for']}")
    return "; ".join(parts)


# --- the file of summaries -------------------------------------------------------------------------------

def load(path: Path = RUNS_FILE) -> list[dict]:
    if not path.exists():
        return []
    out = []
    for line in path.read_text(errors="replace").splitlines():
        try:
            r = json.loads(line)
        except ValueError:
            continue
        acts = r.get("actions")
        if isinstance(acts, dict) and "gem speed-ups" in acts:   # older summaries called every speed-up a gem one
            r["actions"] = {("speed-ups" if k == "gem speed-ups" else k): v for k, v in acts.items()}
        out.append(r)
    return out


def record(summary: dict, path: Path = RUNS_FILE) -> bool:
    """Add a summary unless that run is already there. Returns whether it was added."""
    with _LOCK:
        return _record(summary, path)


def _record(summary: dict, path: Path) -> bool:
    if any(r.get("end") == summary["end"] for r in load(path)):
        return False
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a") as f:
        f.write(json.dumps(summary) + "\n")
    return True


def backfill(path: Path = RUNS_FILE, log_dir: Path = LOG_DIR, bot_log: Path | None = None,
             now: float | None = None) -> list[dict]:
    """Summarise every finished run in the message logs that isn't in the file yet. Returns the new ones."""
    with _LOCK:
        return _backfill(path, log_dir, bot_log, now)


def _backfill(path: Path, log_dir: Path, bot_log: Path | None, now: float | None) -> list[dict]:
    files = sorted(log_dir.glob("ws-*.jsonl"))
    if not files:
        return []
    first = datetime.fromisoformat(files[0].stem[3:]).timestamp()
    now = now or datetime.now().timestamp()
    old = load(path)
    done = {r["end"]: r for r in old}
    times = empowerments(first, now, log_dir)
    new, redone = [], {}
    for start, end in zip(times, times[1:]):
        key = datetime.fromtimestamp(end).isoformat(timespec="seconds")
        if key in done:
            if done[key].get("version", 1) < VERSION:
                redone[key] = summarise(start, end, log_dir, bot_log)
            continue
        s = summarise(start, end, log_dir, bot_log)
        if record(s, path):
            new.append(s)
    for (start, end) in zip(times, times[1:]):
        key = datetime.fromtimestamp(end).isoformat(timespec="seconds")
        r = done.get(key)
        if r is not None and "stats" not in r and key not in redone:
            redone[key] = {**r, "stats": stats_in(start, end, log_dir)}
    if redone:   # rewrite the file with the remade summaries in their places
        rows = [redone.get(r.get("end"), r) for r in load(path)]
        tmp = path.with_suffix(".tmp")
        tmp.write_text("".join(json.dumps(r) + "\n" for r in rows))
        tmp.replace(path)
    return new
