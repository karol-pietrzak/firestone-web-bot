"""Special map missions ("Mystery mission"): they come with the 6-hourly set of missions, not at random during
an event (the player, 2026-12-24). The server marks them with "M" in its mission list, the number of mystery boxes they give ({"T": 69, "Q": 0,
"D": 342, "M": 4}); the map shows them as an orange pin with a gift, the preview as a "Mystery mission". They
are ordinary missions: one squad starts them, and they stay listed until taken. Each one is kept in data/special_missions.jsonl when it appears, when
it is taken (by the bot or by the player) and when it leaves the list untaken, for the count on the Bot tab.

The event that brings them is a mini event whose effects list "MysteryBoxMission"; its window comes from the
game's GetMiniEventReply and is kept in data/special_event.json across restarts of the bot.
"""

from __future__ import annotations

import json
import threading
import time
from pathlib import Path

from firebot_web.config import ROOT

LOG_FILE = ROOT / "data" / "special_missions.jsonl"
EVENT_FILE = ROOT / "data" / "special_event.json"
EFFECT = "MysteryBoxMission"
# The first one came at 10:00, an hour before the event's own start (11:00, seen 2026-12-23): the window opens
# this much earlier.
EARLY = 3600
_LOCK = threading.Lock()


class SpecialLog:
    def __init__(self, path: Path | None = None, event_path: Path | None = None):
        self.path = path or LOG_FILE
        self.event_path = event_path or EVENT_FILE

    def add(self, what: str, mission: int, by: str | None = None, t: float | None = None) -> None:
        if what == "seen":
            # After a restart of the bot the game's next list shows a mission already counted: once only.
            mine = [r for r in self.rows() if r.get("mission") == mission]
            if mine and mine[-1]["what"] == "seen":
                return
        row = {"t": round(t or time.time(), 1), "mission": mission, "what": what}
        if by:
            row["by"] = by
        with _LOCK:
            try:
                self.path.parent.mkdir(parents=True, exist_ok=True)
                with self.path.open("a") as f:
                    f.write(json.dumps(row) + "\n")
            except OSError:
                pass

    def rows(self) -> list[dict]:
        try:
            lines = self.path.read_text(errors="replace").splitlines()
        except OSError:
            return []
        out = []
        for line in lines:
            try:
                r = json.loads(line)
                if isinstance(r, dict) and "what" in r:
                    out.append(r)
            except ValueError:
                continue
        return out

    def keep_event(self, start: float, end: float) -> None:
        try:
            self.event_path.parent.mkdir(parents=True, exist_ok=True)
            self.event_path.write_text(json.dumps({"start": start, "end": end}))
        except OSError:
            pass

    def event(self) -> dict | None:
        try:
            e = json.loads(self.event_path.read_text())
            return {"start": float(e["start"]), "end": float(e["end"])}
        except (OSError, ValueError, KeyError, TypeError):
            return None

    def event_on(self, now: float | None = None) -> bool:
        e = self.event()
        now = now or time.time()
        return e is not None and e["start"] - EARLY <= now <= e["end"]


def event_window(data: list) -> tuple[float, float] | None:
    """The window of the mini event that brings special missions, from a GetMiniEventReply's data: the event
    running now (or starting within the hour), when the reply's effects list MysteryBoxMission. None otherwise."""
    dicts = [d for d in data if isinstance(d, dict)]
    effects = [e for d in dicts for e in d.get("effects", []) if isinstance(e, dict)]
    if not any(e.get("ID") == EFFECT for e in effects):
        return None
    now = time.time()
    for d in dicts:
        for ev in d.get("events", []):
            try:
                s, e = float(ev["s"]), float(ev["e"])
            except (KeyError, TypeError, ValueError):
                continue
            if s - EARLY <= now <= e:
                return s, e
    return None


def summary(log: SpecialLog | None = None, since: float | None = None) -> dict:
    """How many appeared, were taken by the bot, by the player, and were missed; since the event's start when
    one is known."""
    log = log or SpecialLog()
    e = log.event()
    if since is None and e is not None:
        since = e["start"] - EARLY
    rows = [r for r in log.rows() if since is None or r.get("t", 0) >= since]
    count = lambda what, by=None: sum(1 for r in rows if r["what"] == what and (by is None or r.get("by") == by))
    return {
        "seen": count("seen"),
        "by_bot": count("taken", "bot"),
        "by_you": count("taken", "you"),
        "missed": count("missed"),
        "last_seen": max((r["t"] for r in rows if r["what"] == "seen"), default=None),
        "event": e,
        "event_on": log.event_on(),
    }
