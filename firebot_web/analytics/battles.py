"""War machine battles: the server works a battle out in full the moment it starts.

StartCampaignBattleReply carries both squads ([0] ours, [1] the enemy's: slot and full health "HT") and the
whole battle ([2] battleLogEntries), which the game then only plays back. Each entry is one hit by side "A"
(1 ours, 0 the enemy's) from slot "SA": on target slot "ST" with its health "H" after it, or on several
targets "STS" with their healths "HS". An entry with a "Heal" lands on the attacker's own side. The side whose
machines are all at 0 health lost (checked on every battle logged from 2026-12-13 to 12-27: each one ends so).
"""

from __future__ import annotations

import json


def _num(text) -> float:
    try:
        return float(text)
    except (TypeError, ValueError):
        return 0.0


def _part(item):
    if isinstance(item, str) and item[:1] in "{[":
        try:
            return json.loads(item)
        except ValueError:
            return None
    return item


def outcome(data: list) -> tuple[bool, float] | None:
    """(we won, share of the enemy's total health left at the end: 0.0 when won) of a battle reply's data, or
    None when it can't be read or neither side is beaten."""
    try:
        ours = _part(data[0])["warMachineList"]
        theirs = _part(data[1])["warMachineList"]
        log = _part(data[2])["battleLogEntries"]
        health = {(1, m["slot"]): _num(m.get("HT")) for m in ours}
        health.update({(0, m["slot"]): _num(m.get("HT")) for m in theirs})
        full = sum(_num(m.get("HT")) for m in theirs)
    except (IndexError, KeyError, TypeError):
        return None
    for entry in log:
        side = entry.get("A") if isinstance(entry, dict) else None
        if side not in (0, 1):
            continue
        target = side if "Heal" in entry else 1 - side
        if "ST" in entry and "H" in entry:
            health[(target, entry["ST"])] = _num(entry["H"])
        for slot, left in zip(entry.get("STS") or [], entry.get("HS") or []):
            health[(target, slot)] = _num(left)
    enemy_left = sum(max(h, 0.0) for (s, _), h in health.items() if s == 0)
    we_lost = all(h <= 0 for (s, _), h in health.items() if s == 1)
    if enemy_left <= 0 and not we_lost:
        return True, 0.0
    if we_lost:
        return False, enemy_left / full if full > 0 else 1.0
    return None
