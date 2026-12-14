"""Where your lasting buffs come from: the game's own totals, split into the parts the bot can work out.

The game sends its totals in a stat summary (runs.STATS_MESSAGE) each time the best stage passes a multiple of 25.
Of those, the gear and soulstones are known item by item (model.gear_mult, upgrades.soulstone_mult): every
all-heroes item multiplies the total by its own factor, so its share is log10(factor) out of log10(total). What
is left comes from everything else the game counts (Firestone research, beasts, artifacts, guild, …), which it
only sends as part of the total.
"""
from __future__ import annotations

import math
import time
from pathlib import Path

from firebot_web.analytics import model, runs, upgrades

# (stat key, label, [(kind, slot, label)]): the item slots that multiply that total for every hero.
BUFFS = [
    ("BasicDamageForAllHeroes", "Hero damage", [("gear", 3, "Wrists"), ("gear", 7, "Relics"),
                                                ("soulstone", 5, "All-heroes soulstones")]),
    ("WaveGoldMultiplier", "Gold", [("gear", 6, "Rings"), ("soulstone", 3, "Gold soulstones")]),
    ("FirestonesBonusMultiplier", "Firestones found", []),
    ("FirestoneEffectTotal", "Firestone effect", []),
]
_cache: dict = {}


def latest_stats(log_dir: Path = runs.LOG_DIR, days: float = 3) -> dict | None:
    """The newest stat summary in the message logs of the last few days (cached by the logs' sizes)."""
    files = sorted(log_dir.glob("ws-*.jsonl"))[-int(days) - 1:]
    key = tuple((f.name, f.stat().st_size) for f in files)
    if _cache.get("key") != key:
        now = time.time()
        _cache.update(key=key, value=runs.stats_in(now - days * 86400, now, log_dir))
    return _cache["value"]


def _items(heroes: list[dict], kind: str, slot: int) -> list[dict]:
    out = []
    for h in heroes:
        raw = h.get("gearsRaw" if kind == "gear" else "soulstonesRaw") or []
        for it in raw:
            if it.get("s") != slot:
                continue
            r, e = it.get("r", 0), it.get("e", 0)
            m = model.gear_mult(r, e, slot) if kind == "gear" else upgrades.soulstone_mult(r, e, slot)
            if m and m > 1:
                out.append({"hero": model.hero_name(h.get("code"), "?"), "rarity": model.RARITY.get(r, str(r)), "level": e,
                            "log10": math.log10(m)})
    return sorted(out, key=lambda x: -x["log10"])


def build(heroes: list[dict], stats: dict | None) -> dict:
    """For each buff: the game's total, and the share of each known source and of the rest."""
    if not stats:
        return {"ready": False}
    values = stats.get("values", {})
    out = []
    for key, label, sources in BUFFS:
        total = values.get(key)
        if total is None:
            continue
        parts, known = [], 0.0
        for kind, slot, name in sources:
            items = _items(heroes, kind, slot)
            log = sum(i["log10"] for i in items)
            known += log
            parts.append({"label": name, "log10": round(log, 2), "count": len(items),
                          "items": [{**i, "log10": round(i["log10"], 2),
                                     "share_pct": round(100 * i["log10"] / total, 1) if total > 0 else None}
                                    for i in items]})
        rest = total - known
        for p in parts:
            p["share_pct"] = round(100 * p["log10"] / total, 1) if total > 0 else None
        shown = runs._stat_text(next(k for kk, _, k in runs.STATS if kk == key), total)
        out.append({"key": key, "label": label, "log10": round(total, 2), "shown": shown, "parts": parts,
                    "rest_log10": round(rest, 2),
                    "rest_share_pct": round(100 * rest / total, 1) if total > 0 else None})
    return {"ready": True, "stage": stats.get("stage"), "at": stats.get("at"), "buffs": out}
