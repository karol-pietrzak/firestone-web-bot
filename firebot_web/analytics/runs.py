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
from collections import Counter
from datetime import date, datetime, timedelta
from pathlib import Path

from firebot_web.config import ROOT

LOG_DIR = ROOT / "logs"
RUNS_FILE = ROOT / "data" / "runs.jsonl"

_EMPOWER = re.compile(r'lastEmpowermentTimestamp\\*"\s*:\s*([\d.]+)')
_STAGE = re.compile(r'curStage\\*"\s*:\s*(\d+)')
_LEVEL = re.compile(r'visualLevel\\*"\s*:\s*(\d+)')
_BIG = r'{id}\\*"\s*,\s*\\*"num\\*"\s*:\s*\{{\\*"MA\\*"\s*:\s*([\d.eE+-]+)\s*,\s*\\*"EX\\*"\s*:\s*(\d+)'
_GOLD = re.compile(_BIG.format(id="BIGCUR001"))
_FIRESTONES = re.compile(_BIG.format(id="BIGCUR002"))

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
    ("chests opened", ("OpenGearChest", "OpenJewelChest", "OpenCelestialChest")),
    ("gem speed-ups", ("DoMapMissionSpeedUp",)),
    ("missions cancelled", ("CancelMapMission",)),
]
MILESTONES = (100, 500, 1000, 1500, 2000)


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
    actions: Counter = Counter()
    by_bot: Counter = Counter()
    for row in _rows(start, end + 30, log_dir):   # the save right after `end` carries the new firestones
        text, t = row["data"], row["t"]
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

    return {
        "start": datetime.fromtimestamp(start).isoformat(timespec="seconds"),
        "end": datetime.fromtimestamp(end).isoformat(timespec="seconds"),
        "duration": fmt_span(end - start),
        "best_stage": best,
        "stages_per_hour": round(best / ((end - start) / 3600), 1) if best and end > start else None,
        "reached": reached,
        "longest_on_one_stage": {"stage": longest[1], "for": fmt_span(longest[0])} if longest[1] else None,
        "level": f"{levels[0]} → {levels[-1]}" if levels and levels[0] != levels[-1] else (levels[-1] if levels else None),
        "gold_peak": fmt_big(gold_peak),
        "firestones": _firestones(firestones, end),
        "actions": counts,
        "bot_events": dict(events),
    }


def _firestones(values: list[tuple[float, float]], end: float) -> dict | None:
    """Firestone total before the empowerment and right after it (the save that starts the next run)."""
    before = [f for t, f in values if t < end - 1]
    after = [f for t, f in values if t >= end - 1]
    if not before or not after:
        return None
    b, a = before[-1], after[0]
    gained = a + math.log10(1 - 10 ** (b - a)) if a > b else None
    return {"before": fmt_big(b), "after": fmt_big(a), "gained": fmt_big(gained)}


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
            out.append(json.loads(line))
        except ValueError:
            pass
    return out


def record(summary: dict, path: Path = RUNS_FILE) -> bool:
    """Add a summary unless that run is already there. Returns whether it was added."""
    if any(r.get("end") == summary["end"] for r in load(path)):
        return False
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a") as f:
        f.write(json.dumps(summary) + "\n")
    return True


def backfill(path: Path = RUNS_FILE, log_dir: Path = LOG_DIR, bot_log: Path | None = None,
             now: float | None = None) -> list[dict]:
    """Summarise every finished run in the message logs that isn't in the file yet. Returns the new ones."""
    files = sorted(log_dir.glob("ws-*.jsonl"))
    if not files:
        return []
    first = datetime.fromisoformat(files[0].stem[3:]).timestamp()
    now = now or datetime.now().timestamp()
    done = {r["end"] for r in load(path)}
    times = empowerments(first, now, log_dir)
    new = []
    for start, end in zip(times, times[1:]):
        if datetime.fromtimestamp(end).isoformat(timespec="seconds") in done:
            continue
        s = summarise(start, end, log_dir, bot_log)
        if record(s, path):
            new.append(s)
    return new
