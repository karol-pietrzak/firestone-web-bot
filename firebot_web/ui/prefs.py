"""What the reader picks on the page (the rows of Day by day, folded cards...), kept with the bot's data like
its settings, in data/ui_prefs.json. The page's own storage alone was lost at every start of the app (its
window keeps no website data, seen 2026-12-23), and it differs between the app's window and a browser."""

from __future__ import annotations

import json
import threading
from pathlib import Path

from firebot_web.config import ROOT

PREFS_FILE = ROOT / "data" / "ui_prefs.json"
KEYS = {"dailyHidden", "dailyFlip", "folded", "upgradeFocus"}   # the page's choices; nothing else is kept
MAX_VALUE = 16 * 1024
_LOCK = threading.Lock()


def load(path: Path | None = None) -> dict[str, str]:
    try:
        data = json.loads((path or PREFS_FILE).read_text())
    except (OSError, ValueError):
        return {}
    return {k: v for k, v in data.items() if k in KEYS and isinstance(v, str)} if isinstance(data, dict) else {}


def update(changes: dict, path: Path | None = None) -> dict[str, str]:
    """Keep the known keys with string values (not too long); the rest is ignored. Returns all kept."""
    path = path or PREFS_FILE
    with _LOCK:
        prefs = load(path)
        for k, v in changes.items():
            if k in KEYS and isinstance(v, str) and len(v) <= MAX_VALUE:
                prefs[k] = v
        path.parent.mkdir(parents=True, exist_ok=True)
        tmp = path.with_suffix(".tmp")
        tmp.write_text(json.dumps(prefs, indent=1))
        tmp.replace(path)
        return prefs
