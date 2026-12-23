"""The account level's experience, read off the profile, and how much of it each run gained.

The game's messages carry only the level (visualLevel), never the experience towards the next one, so the bot
reads the bar under the level on the profile's Character tab ("569.73/6,445 XP") and keeps each reading in
data/xp.jsonl. A run's gain is the difference between the first reading in the run and the last one, counting
the levels passed in between. Without two readings in a run its gain is unknown and shows as unknown.
"""

from __future__ import annotations

import json
import re
import threading
import time
from datetime import datetime
from pathlib import Path

from firebot_web.config import ROOT

XP_FILE = ROOT / "data" / "xp.jsonl"
PROFILE_LEVEL = (196, 122, 330, 152)    # "Level: 255", profile > Character
PROFILE_XP = (205, 160, 385, 188)       # "569.73/6,445 XP", on the bar under the level
NEAR = 15 * 60                          # a reading this close to a run's start or end counts as taken there
_LOCK = threading.Lock()
_NUMBER = r"(\d[\d,]*(?:\.\d+)?(?:[eE][+-]?\d+)?)([KMB]?)"
_XP = re.compile(_NUMBER + r"/" + _NUMBER)
_SCALE = {"": 1, "K": 1e3, "M": 1e6, "B": 1e9}


def parse_xp(text: str) -> tuple[float, float] | None:
    """'569.73/6,445XP' -> (569.73, 6445.0). None for anything else, never a guess."""
    m = _XP.search(text.replace(" ", ""))
    if not m:
        return None
    try:
        have = float(m.group(1).replace(",", "")) * _SCALE[m.group(2)]
        need = float(m.group(3).replace(",", "")) * _SCALE[m.group(4)]
    except ValueError:
        return None
    if need <= 0 or have < 0 or have > need:
        return None
    return have, need


def parse_level(text: str) -> int | None:
    m = re.search(r"(\d+)\s*$", text)
    return int(m.group(1)) if m else None


def read(game, path: Path | None = None) -> dict | None:
    """Open the profile, read the level and its experience, and keep the reading. None when it can't be read."""
    from firebot_web.vision import vision as v
    game.go("profile")
    img = game.shot()
    if v.recognise(img) != "profile":
        return None
    # White text on the green bar: read as white first (seen 2026-12-22: the plain reading dropped the "," and
    # "." of "10,807.74/12,485 XP" over a mostly filled bar), the plain reading only when that fails.
    whitelist = "0123456789.,/XPeKMB"
    xp = parse_xp(v.read_white_text(img, PROFILE_XP, whitelist=whitelist)) or \
        parse_xp(v.read_text(img, PROFILE_XP, whitelist=whitelist))
    level = parse_level(v.read_text(img, PROFILE_LEVEL, whitelist="0123456789Level: "))
    if level is None:
        level = game.known_level() if hasattr(game, "known_level") else None
    if xp is None or level is None:
        game.save_shot("profile-xp-unread", img)
        return None
    have, need = xp
    # A level's size never changes: once known, it wins over a fresh reading of it (seen 2026-12-23: "12,555"
    # read as 32555 on the same level). A reading that then doesn't fit under it is dropped.
    known = sizes(load(path)).get(level)
    if known is not None and known != need:
        need = known
        if have > need:
            game.save_shot("profile-xp-unread", img)
            return None
    reading = {"t": round(time.time(), 1), "level": level, "have": have, "need": need}
    record(reading, path)
    return reading


def record(reading: dict, path: Path | None = None) -> None:
    path = path or XP_FILE
    with _LOCK:
        path.parent.mkdir(parents=True, exist_ok=True)
        with path.open("a") as f:
            f.write(json.dumps(reading) + "\n")


def load(path: Path | None = None) -> list[dict]:
    path = path or XP_FILE
    out = []
    try:
        lines = path.read_text(errors="replace").splitlines()
    except OSError:
        return []
    for line in lines:
        try:
            r = json.loads(line)
            out.append({"t": float(r["t"]), "level": int(r["level"]), "have": float(r["have"]),
                        "need": float(r["need"])})
        except (ValueError, KeyError, TypeError):
            continue
    out.sort(key=lambda r: r["t"])
    size = sizes(out)                    # one size per level, the one read most often
    return [{**r, "need": size[r["level"]]} if r["have"] <= size[r["level"]] else r for r in out]


def sizes(readings: list[dict]) -> dict[int, float]:
    """Each level's size, the one read most often on it (the earliest one on a tie)."""
    seen: dict[int, dict[float, int]] = {}
    for r in readings:
        counts = seen.setdefault(r["level"], {})
        counts[r["need"]] = counts.get(r["need"], 0) + 1
    return {level: max(counts, key=counts.get) for level, counts in seen.items()}


def between(a: dict, b: dict, readings: list[dict]) -> float | None:
    """Experience gained from reading a to reading b. A level passed in between counts whole: its size comes
    from a reading taken on it; without one the gain is unknown (None)."""
    if b["level"] < a["level"]:
        return None
    if b["level"] == a["level"]:
        return b["have"] - a["have"] if b["have"] >= a["have"] else None
    size = sizes(readings)
    total = a["need"] - a["have"] + b["have"]
    for level in range(a["level"] + 1, b["level"]):
        if level not in size:
            return None
        total += size[level]
    return total


def gained(readings: list[dict], start: float, end: float) -> dict | None:
    """A run's gain from the first and last readings taken in it (a reading up to a minute after the end
    still counts: the bot reads right after it empowers)."""
    inside = [r for r in readings if start - 60 <= r["t"] <= end + 60]
    if len(inside) < 2:
        return None
    a, b = inside[0], inside[-1]
    total = between(a, b, readings)
    if total is None or b["t"] <= a["t"]:
        return None
    hours = (b["t"] - a["t"]) / 3600
    return {
        "gained": round(total, 2),
        "per_hour": round(total / hours, 2) if hours > 0 else None,
        "from": datetime.fromtimestamp(a["t"]).isoformat(timespec="seconds"),
        "to": datetime.fromtimestamp(b["t"]).isoformat(timespec="seconds"),
        "whole": a["t"] - start <= NEAR and end - b["t"] <= NEAR,   # measured over (nearly) the whole run
        "levels": b["level"] - a["level"],
    }


def with_xp(rows: list[dict], path: Path | None = None) -> list[dict]:
    """The run summaries with each run's measured experience ("xp"), from the readings kept so far."""
    readings = load(path)
    if not readings:
        return rows
    out = []
    for r in rows:
        try:
            start = datetime.fromisoformat(r["start"]).timestamp()
            end = datetime.fromisoformat(r["end"]).timestamp()
        except (KeyError, TypeError, ValueError):
            out.append(r)
            continue
        got = gained(readings, start, end)
        out.append({**r, "xp": got} if got else r)
    return out
