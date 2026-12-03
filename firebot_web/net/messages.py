"""The newest messages between the game and its server, from the message log (logs/ws-<day>.jsonl), for the
"Messages" tab of the settings page. Only the end of the file is read: the log grows to ~15 MB a day."""

from __future__ import annotations

import json
import re
from datetime import date, timedelta
from pathlib import Path

from firebot_web.config import ROOT

LOG_DIR = ROOT / "logs"
TAIL_BYTES = 4 * 1024 * 1024
MAX_DATA = 4000
# Top-level keys only: nested ones inside "Data" are escaped (\"Function\"), and "Data" may come first.
_FUNCTION = re.compile(r'(?<!\\)"Function":"([^"]+)"')
_SUB = re.compile(r'(?<!\\)"SubFunction":"([^"]+)"')


def name_of(direction: str, data: str) -> str:
    """'StartMapMission' for a command the game sends; 'MapMissionReplies / StartMapMissionReply' for a reply."""
    if direction == "out":
        return data.split("|", 1)[0]
    f, sub = _FUNCTION.search(data), _SUB.search(data)
    if not f:
        return data.strip("<>") if data.startswith("<") else "?"   # e.g. "<login message removed>"
    return f"{f.group(1)} / {sub.group(1)}" if sub else f.group(1)


def _tail_lines(path: Path, size: int) -> list[str]:
    with path.open("rb") as f:
        f.seek(0, 2)
        end = f.tell()
        f.seek(max(0, end - size))
        chunk = f.read()
    lines = chunk.decode("utf-8", errors="replace").splitlines()
    return lines[1:] if end > size else lines     # the first line of a cut chunk is partial


def recent(limit: int = 200, query: str = "", direction: str = "", log_dir: Path = LOG_DIR,
           today: date | None = None) -> list[dict]:
    """Newest first. `query` matches the message name or text (case ignored); `direction` is 'in', 'out' or ''."""
    today = today or date.today()
    q = query.lower()
    out: list[dict] = []
    for day in (today, today - timedelta(days=1)):      # just after midnight, today's file is still short
        path = log_dir / f"ws-{day.isoformat()}.jsonl"
        if not path.exists():
            continue
        for line in reversed(_tail_lines(path, TAIL_BYTES)):
            try:
                row = json.loads(line)
            except ValueError:
                continue
            if direction and row.get("dir") != direction:
                continue
            data = row.get("data", "")
            name = name_of(row.get("dir", ""), data)
            if q and q not in name.lower() and q not in data.lower():
                continue
            out.append({"t": row.get("t"), "dir": row.get("dir"), "bot": bool(row.get("bot")), "name": name,
                        "size": len(data), "data": data[:MAX_DATA]})
            if len(out) >= limit:
                return out
    return out
