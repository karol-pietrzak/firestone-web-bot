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
    "AccountDataLoad", "LoadAchievementsReply", "StartCampaignBattleReply", "TavernLoadReply",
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
        # Besides the snapshot itself, what the player changes before the next one (for the crew advice):
        # the war machine crews they save, jewels and soulstones they enchant (hero, slot) and machine upgrades.
        self._count(msg)
        full_load = True
        if msg.incoming and msg.name in KEEP:
            name, data = msg.name, msg.data
            if name == "CurrenciesLoadReply":
                from firebot_web.analytics import purse
                data, full_load = purse.merge_load(self.get(name), data)
        elif msg.incoming and msg.name == "GetSystemMailsReply":
            from firebot_web.analytics import purse
            found = purse.mails(msg.data)
            if not found:
                return
            name, data = "MailRewards", {**(self.get("MailRewards") or {}), **found}
        elif not msg.incoming and msg.name == "WarmachineRarityLevelUp":
            name, data = "RarityAsked", msg.args[:2]            # machine code, the rarity it gets
        elif msg.incoming and msg.name == "WarmachineRarityLevelUpReply":
            try:
                code, rarity = (int(x) for x in self.get("RarityAsked") or [])
            except ValueError:
                return
            name, data = "MachineRarities", {**(self.get("MachineRarities") or {}), str(code): rarity}
        elif not msg.incoming and msg.name == "ChangeWarMachinesFormation":
            name, data = msg.name, msg.args
        elif msg.incoming and msg.name in ("EnchantJewelReply", "EnchantSoulstoneReply"):
            try:
                hero, slot = (int(x) for x in msg.data[:2])
            except (TypeError, ValueError):
                return
            name = "JewelEnchants" if msg.name == "EnchantJewelReply" else "SoulstoneEnchants"
            data = (self.get(name) or []) + [[hero, slot]]
        elif msg.incoming and msg.name == "WarMachineComponentUpgradeReply":
            # A war machine upgraded since the load: [machine id, upgrades], 100 xp each (for the engineer level).
            try:
                machine, count = str(int(msg.data[0])), int(msg.data[1])
            except (TypeError, ValueError, IndexError):
                return
            name, data = "MachineUpgrades", dict(self.get("MachineUpgrades") or {})
            data[machine] = data.get(machine, 0) + count
        elif msg.incoming and msg.name == "WarMachineBlueprintUpgradeReply":
            # Blueprints upgraded since the load: [machine id, type (0 damage, 1 health, 2 armour), levels].
            try:
                machine, kind, count = str(int(msg.data[0])), str(int(msg.data[1])), int(msg.data[2])
            except (TypeError, ValueError, IndexError):
                return
            name = "MachineBlueprints"
            data = {k: dict(v) for k, v in (self.get(name) or {}).items()}
            data.setdefault(machine, {})[kind] = data.get(machine, {}).get(kind, 0) + count
        else:
            return
        bases = self._measure(data) if name == "StartCampaignBattleReply" else None
        won = self._campaign_win(data) if name == "StartCampaignBattleReply" else None
        with self._lock:
            self.messages[name] = {"t": msg.t, "data": data}
            if won:
                self.messages["CampaignWins"] = {"t": msg.t, "data": won}
            if bases:
                self.messages["MachineBases"] = {"t": msg.t, "data": bases}
            if name == "CurrenciesLoadReply" and full_load:
                self.messages.pop("Earned", None)
            if name == "SetHeroesReply":
                self.messages.pop("JewelEnchants", None)
                self.messages.pop("SoulstoneEnchants", None)
            if name == "LoadWarfrontReply":
                self.messages.pop("ChangeWarMachinesFormation", None)
                self.messages.pop("MachineUpgrades", None)
                self.messages.pop("MachineBlueprints", None)
                self.messages.pop("MachineRarities", None)
                self.messages.pop("CampaignWins", None)
                self.messages.pop("RarityAsked", None)
            self._write()

    def _write(self) -> None:
        self.updated = time.time()
        self.path.parent.mkdir(exist_ok=True)
        tmp = self.path.with_suffix(".tmp")
        tmp.write_text(json.dumps({"updated": self.updated, "messages": self.messages}))
        tmp.replace(self.path)

    def _count(self, msg: Message) -> None:
        """Add the tools, blueprints and dust a message gives or takes to "Earned", the change since the load."""
        if not msg.incoming:
            return
        from firebot_web.analytics import purse, squad
        got = purse.change(self, msg)
        if not got:
            return
        earned = dict(self.get("Earned") or {})
        for code, n in got.items():
            loaded = squad.currency(self, code, counted=False) or 0
            earned[code] = max(-loaded, earned.get(code, 0) + n)      # spent more than was counted: some gain was missed
        with self._lock:
            self.messages["Earned"] = {"t": msg.t, "data": earned}
            self._write()

    def _campaign_win(self, battle) -> dict | None:
        """The missions won in each difficulty (its number -> how many) after a campaign battle just won."""
        from firebot_web.analytics.battles import outcome
        try:
            dif, count = str(int(battle[3]["dif"])), int(battle[3]["lvl"]) + 1
            if not outcome(battle)[0]:
                return None
        except (KeyError, IndexError, TypeError, ValueError):      # a daily mission has no "lvl"
            return None
        wins = dict(self.get("CampaignWins") or {})
        return {**wins, dif: max(count, wins.get(dif, 0))}

    def _measure(self, battle) -> dict | None:
        """Each war machine's base damage from a campaign battle just fought (for the crew advice), kept with
        the earlier measurements: crews and jewels change later, the bases only when a machine is upgraded."""
        from firebot_web.analytics import crews
        try:
            return crews.merge_bases(self.get("MachineBases"), crews.battle_measurement(self, battle))
        except Exception:   # advice only: never lose the battle itself
            return None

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
