"""How fast the run climbs at each stage, per guardian, from the game's own saves (no screen).

Ankaa's area attack clears whole waves while it kills every enemy in one hit. Where that stops depends on her
damage, so it moves from run to run (2026-12-17: about stage 1930 in a run kept on Ankaa, while the fixed switch
was at 1550). The bot compares her climb with the climb the late guardians made at the same stage in the last
runs: while she is as fast, she stays.

The game saves every few seconds (outgoing UpdateCharacter) with the stage, the active guardian and the run's
start. Between two saves of the same run and guardian the time and the stages gained go into a bucket of
BUCKET stages. Only guardians other than Ankaa are learned; the last RUNS_KEPT runs of a bucket count.
"""

from __future__ import annotations

import json
import time
from collections import deque
from pathlib import Path

from firebot_web.config import ROOT

PATH = ROOT / "data" / "stage_pace.json"
BUCKET = 50
GAP = 120            # seconds: a longer pause between saves (game closed, reload) is not climbing time
FASTEST = 1.5        # seconds a stage: a faster jump is offline progress after a reload, not climbing
RUNS_KEPT = 3
MIN_STAGES = 10      # a bucket needs this many stages climbed to be trusted
ANKAA = 2


class StagePace:
    def __init__(self, path: Path = PATH):
        self.path = path
        self.buckets: dict[str, list[list[float]]] = {}    # bucket -> [[run, seconds, stages], ...]
        try:
            self.buckets = json.loads(path.read_text()).get("late", {})
        except (OSError, ValueError, AttributeError):
            pass
        self._last: tuple[float, int, int | None, float | None] | None = None
        self._saved = time.time()
        # This run's climb, for the guardian now active: (time, stage, guardian, run).
        self.recent: deque[tuple[float, int, int | None, float | None]] = deque(maxlen=400)

    def add(self, t: float, stage: int, guardian: int | None, run: float | None) -> None:
        """One save of the game's: stage, active guardian, start of the run."""
        last, self._last = self._last, (t, stage, guardian, run)
        self.recent.append(self._last)
        if last is None:
            return
        t0, s0, g0, r0 = last
        if r0 != run or g0 != guardian or guardian is None or guardian == ANKAA or run is None:
            return
        if not 0 < t - t0 <= GAP or stage < s0 or (stage - s0) * FASTEST > t - t0:
            return
        runs = self.buckets.setdefault(str(s0 // BUCKET), [])
        if not runs or runs[-1][0] != run:
            runs.append([run, 0.0, 0])
            del runs[:-RUNS_KEPT]
        runs[-1][1] += t - t0
        runs[-1][2] += stage - s0
        if t - self._saved > 300:
            self.save()

    def save(self) -> None:
        self._saved = time.time()
        try:
            self.path.parent.mkdir(parents=True, exist_ok=True)
            self.path.write_text(json.dumps({"late": self.buckets}))
        except OSError:
            pass

    def late_seconds_per_stage(self, stage: int) -> float | None:
        """Seconds a stage took the late guardians around this stage in the last runs; None if not learned."""
        runs = self.buckets.get(str(stage // BUCKET)) or []
        seconds, stages = sum(r[1] for r in runs), sum(r[2] for r in runs)
        return seconds / stages if stages >= MIN_STAGES else None

    def seconds_per_stage_now(self, guardian: int, run: float | None, window: float, now: float) -> float | None:
        """Seconds a stage took in the last `window` seconds of this run, with `guardian` active all along."""
        samples = [s for s in self.recent if s[3] == run]
        if not samples or samples[-1][2] != guardian:
            return None
        start = None
        for t, stage, g, _ in reversed(samples):
            if g != guardian:
                break
            start = (t, stage)
            if t <= now - window:
                break
        if start is None or start[0] > now - window:
            return None             # not with her that long yet
        gained = samples[-1][1] - start[1]
        return (now - start[0]) / gained if gained > 0 else None


def backfill(log_dir: Path, days: int = 3, path: Path = PATH) -> StagePace | None:
    """Learn from the message logs once, when nothing was learned yet. Returns the store, or None if it existed."""
    if path.exists():
        return None
    from firebot_web.net.socket import last_empowerment, run_guardian, run_stage

    pace = StagePace(path)
    guardian = run = None
    for f in sorted(log_dir.glob("ws-*.jsonl"))[-days:]:
        for line in f.open():
            if '"out"' not in line or "UpdateCharacter" not in line:
                continue
            try:
                row = json.loads(line)
            except ValueError:
                continue
            text = row.get("data") or ""
            run = last_empowerment(text) or run
            g = run_guardian(text)
            guardian = g if g is not None else guardian
            stage = run_stage(text)
            if stage is not None:
                pace.add(row["t"], stage, guardian, run)
    pace.save()
    return pace
