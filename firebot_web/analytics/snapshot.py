"""The latest copy of the game data the server sends at login, kept on disk.

The server sends a full account snapshot (heroes and their gear, character, currencies, research, guardians…)
only when the game loads. This store remembers the newest copy of each of those messages, saves them to
data/snapshot.json, and is what the analytics read. Nothing secret is stored: only game-state messages.
"""

from __future__ import annotations

import json
import threading
import time

from firebot_web.config import ROOT
from firebot_web.net.protocol import Message

PATH = ROOT / "data" / "snapshot.json"

# Messages that describe account state (by SubFunction / Function name).
KEEP = {
    "SetHeroesReply", "CharacterLoad", "CurrenciesLoadReply", "SetGuardiansReply", "LoadFirestoneResearchReply",
    "LoadAlchemistReply", "LoadOracleReply", "LoadScarabGameReply", "LoadMapMissionsReply", "GetExpeditionsReply",
    "LoadWarfrontReply", "GetToLPersonalUpgradesReply", "GetToLGuildUpgradesReply", "LoadInventoryItemsReply",
    "AccountDataLoad", "LoadAchievementsReply",
}


class SnapshotStore:
    def __init__(self, path=PATH):
        self.path = path
        self._lock = threading.Lock()
        self.messages: dict[str, dict] = {}
        self.updated: float = 0.0
        self._load()

    def _load(self) -> None:
        try:
            raw = json.loads(self.path.read_text())
            self.messages, self.updated = raw.get("messages", {}), raw.get("updated", 0.0)
        except (OSError, ValueError):
            pass

    def on_message(self, msg: Message) -> None:
        if msg.incoming and msg.name in KEEP:
            with self._lock:
                self.messages[msg.name] = {"t": msg.t, "data": msg.data}
                self.updated = time.time()
                self.path.parent.mkdir(exist_ok=True)
                tmp = self.path.with_suffix(".tmp")
                tmp.write_text(json.dumps({"updated": self.updated, "messages": self.messages}))
                tmp.replace(self.path)

    def get(self, name: str):
        with self._lock:
            entry = self.messages.get(name)
            return None if entry is None else entry["data"]

    def import_capture(self, path) -> int:
        """Load the state messages from a raw capture file (tools/capture_ws.py output)."""
        from firebot_web.net.protocol import parse_incoming

        count = 0
        for line in open(path):
            row = json.loads(line)
            if row.get("dir") != "in":
                continue
            msg = parse_incoming(row["t"], row["data"])
            if msg is not None and msg.name in KEEP:
                self.on_message(msg)
                count += 1
        return count
