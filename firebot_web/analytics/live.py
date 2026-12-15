"""The team as it is now, between game loads, from what the game sends while it plays.

The full account data (heroes, gear) comes only when the game loads (snapshot.py). While it plays:
- the game saves (outgoing UpdateCharacter, about every 13 s) the party, the leader, every hero's level, the
  stage, gold and firestones;
- each gear change has its own message: EnchantGearReply [hero, slot, new level], a seal (outgoing
  UseGearSealOfPower hero|slot|rarity, then its reply), and new items from a gear chest
  (OpenGearChestReply gearsRaw [{h, s, r}]; one of a higher rarity than the hero has replaces it).
This keeps those, a sample of the party's levels and the stage every 2 minutes of the current run, and the
gear changes in order, in data/live.json. All seen on 2026-12-08.
"""

from __future__ import annotations

import json
import threading
import time
from pathlib import Path

from firebot_web.config import ROOT
from firebot_web.net.protocol import Message, parse_incoming, parse_outgoing

PATH = ROOT / "data" / "live.json"
SAMPLE_EVERY = 120.0      # seconds between level samples
SAVE_EVERY = 60.0         # seconds between writes of the file
MAX_SAMPLES = 400         # over 13 h at one sample per 2 minutes
MAX_CHANGES = 200


def _log10(num: dict) -> float | None:
    import math
    try:
        return math.log10(num["MA"]) + num["EX"] if num["MA"] > 0 else None
    except (KeyError, TypeError, ValueError):
        return None


def parse_save(args: list[str]) -> dict | None:
    """The parts of an UpdateCharacter that show progress, or None."""
    try:
        sections = json.loads(args[1])
    except (IndexError, ValueError, TypeError):
        return None
    out: dict = {}
    for item in sections:
        if not isinstance(item, str):
            continue
        key, _, body = item.partition("!--!")
        if key not in ("MainBattle", "HeroUpgrades", "BigCurrencies"):
            continue
        try:
            data = json.loads(body)
        except ValueError:
            continue
        if key == "MainBattle":
            out["party"] = [h for h in data.get("heroInSlot", []) if isinstance(h, int) and h >= 0]
            out["leader"] = data.get("leaderId")
            out["stage"] = data.get("curStage")
            out["max_stage"] = data.get("maxStage")
        elif key == "HeroUpgrades":
            out["levels"] = {int(h["id"]): int(h.get("MBGoldLvl", 1)) for h in data.get("heroSaved", [])
                             if isinstance(h, dict) and "id" in h}
        else:
            big = {b.get("id"): _log10(b.get("num", {})) for b in data.get("bigCurSaved", []) if isinstance(b, dict)}
            out["gold_log10"] = big.get("BIGCUR001")
            out["firestones_log10"] = big.get("BIGCUR002")
    return out if "stage" in out or "levels" in out else None


class Live:
    def __init__(self, path: Path = PATH):
        self.path = path
        self._lock = threading.Lock()
        self.state: dict = {}            # the latest save: party, leader, stage, max_stage, levels, gold, firestones
        self.updated = 0.0
        self.samples: list[dict] = []    # {t, stage, levels: {hero: level}} for the party, this run
        self.changes: list[dict] = []    # {t, hero, slot, kind: enchant|seal|item, level?, rarity?}
        self.crystals: dict = {}         # the void crystal balance last read off the screen: {t, q}
        self._seal: tuple[int, int, int | None] | None = None
        self._saved = 0.0
        try:
            raw = json.loads(self.path.read_text())
            self.state, self.updated = raw.get("state", {}), raw.get("updated", 0.0)
            self.state["levels"] = {int(k): v for k, v in self.state.get("levels", {}).items()}
            self.samples = [dict(s, levels={int(k): v for k, v in s["levels"].items()}) for s in raw.get("samples", [])]
            self.changes = raw.get("changes", [])
            self.crystals = raw.get("crystals", {})
        except (OSError, ValueError, KeyError, TypeError, AttributeError):
            pass

    # --- messages ------------------------------------------------------------------------------------------

    def on_message(self, msg: Message, save: bool = True) -> None:
        if not msg.incoming and msg.name == "UpdateCharacter":
            data = parse_save(msg.args)
            if data:
                self._on_save(msg.t, data)
        elif not msg.incoming and msg.name == "UseGearSealOfPower":
            try:
                rarity = int(msg.args[2]) if len(msg.args) > 2 else None
                self._seal = (int(msg.args[0]), int(msg.args[1]), rarity)
            except (ValueError, IndexError):
                self._seal = None
        elif msg.incoming and msg.name == "UseGearSealOfPowerReply" and self._seal:
            hero, slot, rarity = self._seal
            self._seal = None
            self._change({"t": msg.t, "hero": hero, "slot": slot, "kind": "seal", "rarity": rarity})
        elif msg.incoming and msg.name == "EnchantGearReply":
            try:
                hero, slot, level = int(msg.data[0]), int(msg.data[1]), int(msg.data[2])
            except (ValueError, IndexError, TypeError):
                return
            self._change({"t": msg.t, "hero": hero, "slot": slot, "kind": "enchant", "level": level})
        elif msg.incoming and msg.name == "OpenGearChestReply":
            gears = (msg.data[0] or {}).get("gearsRaw", []) if msg.data and isinstance(msg.data[0], dict) else []
            for g in gears:
                try:
                    self._change({"t": msg.t, "hero": int(g["h"]), "slot": int(g["s"]), "kind": "item",
                                  "rarity": int(g["r"])})
                except (KeyError, ValueError, TypeError):
                    pass
        else:
            return
        if save and time.time() - self._saved > SAVE_EVERY:
            self.save()

    def note_crystals(self, t: float, quantity: int) -> None:
        """The void crystal balance read off the Hall of heroes: newer than the one the game sent at load."""
        with self._lock:
            changed = self.crystals.get("q") != quantity
            self.crystals = {"t": t, "q": quantity}
        if changed:
            self._saved = 0.0
        if time.time() - self._saved > SAVE_EVERY:
            self.save()

    def _on_save(self, t: float, data: dict) -> None:
        with self._lock:
            before = self.state.get("stage")
            # A save may list only the heroes whose level changed: merge the levels.
            levels = {**self.state.get("levels", {}), **data.get("levels", {})}
            self.state.update({k: v for k, v in data.items() if v is not None})
            self.state["levels"] = levels
            self.updated = t
            stage = data.get("stage")
            # A new run (the temple was empowered): the stage falls back to the first few.
            if stage is not None and before is not None and stage <= 5 and before > 50:
                self.samples = []
            if not self.samples or t - self.samples[-1]["t"] >= SAMPLE_EVERY:
                party = self.state.get("party", [])
                levels = self.state.get("levels", {})
                self.samples.append({"t": round(t), "stage": stage,
                                     "levels": {h: levels[h] for h in party if h in levels}})
                self.samples = self.samples[-MAX_SAMPLES:]

    def _change(self, change: dict) -> None:
        with self._lock:
            self.changes.append(change)
            self.changes = self.changes[-MAX_CHANGES:]
        self._saved = 0.0      # write a gear change straight away

    # --- the file and the logs -----------------------------------------------------------------------------

    def save(self) -> None:
        with self._lock:
            body = json.dumps({"updated": self.updated, "state": self.state, "samples": self.samples,
                               "changes": self.changes, "crystals": self.crystals})
            self._saved = time.time()
        try:
            self.path.parent.mkdir(exist_ok=True)
            tmp = self.path.with_suffix(".tmp")
            tmp.write_text(body)
            tmp.replace(self.path)
        except OSError:
            pass

    def backfill(self, log_dir: Path, since: float) -> int:
        """Read the message logs from `since` (the start of the run) and merge what they show with what this
        already has (it may be getting live messages at the same time)."""
        from datetime import date, timedelta

        old = Live(path=self.path.with_name("live-backfill-unused.json"))
        count, day = 0, date.fromtimestamp(since)
        while day <= date.today():
            path = log_dir / f"ws-{day.isoformat()}.jsonl"
            day += timedelta(days=1)
            if not path.exists():
                continue
            with path.open(errors="replace") as f:
                for line in f:
                    # Cheap check first: a day's log has tens of thousands of lines.
                    if "UpdateCharacter" not in line and "Gear" not in line:
                        continue
                    try:
                        row = json.loads(line)
                    except ValueError:
                        continue
                    if row.get("t", 0) < since:
                        continue
                    msg = (parse_outgoing if row.get("dir") == "out" else parse_incoming)(row["t"], row["data"])
                    if msg is not None:
                        old.on_message(msg, save=False)
                        count += 1
        with self._lock:
            if not self.state and old.state:
                self.state, self.updated = old.state, old.updated
            first_live = self.samples[0]["t"] if self.samples else float("inf")
            self.samples = ([x for x in old.samples if x["t"] < first_live - SAMPLE_EVERY / 2] + self.samples)[-MAX_SAMPLES:]
            seen = {(c["t"], c["hero"], c["slot"], c["kind"]) for c in self.changes}
            merged = self.changes + [c for c in old.changes if (c["t"], c["hero"], c["slot"], c["kind"]) not in seen]
            self.changes = sorted(merged, key=lambda c: c["t"])[-MAX_CHANGES:]
        self.save()
        return count
