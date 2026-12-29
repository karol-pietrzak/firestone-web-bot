"""The game's WebSocket message formats.

Server -> game: JSON  {"Function": ..., "SubFunction": ..., "Data": [...]}; Data items are often JSON
strings themselves.
Game -> server: text  Command|==|session|==|user|==|arg1|==|arg2...|-+-|Server|-+-|version
"""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from typing import Any

ARG_SEP = "|==|"
TAIL_SEP = "|-+-|"


@dataclass(frozen=True)
class Message:
    t: float
    incoming: bool
    name: str                       # SubFunction or Function (incoming), Command (outgoing)
    function: str = ""              # incoming only
    data: list[Any] = field(default_factory=list)   # incoming Data, with JSON strings decoded
    args: list[str] = field(default_factory=list)   # outgoing arguments after session/user


def _decode_item(item: Any) -> Any:
    if isinstance(item, str) and item[:1] in "{[":
        try:
            return json.loads(item)
        except ValueError:
            return item
    return item


def parse_incoming(t: float, text: str) -> Message | None:
    try:
        raw = json.loads(text)
    except ValueError:
        return None
    if not isinstance(raw, dict) or "Function" not in raw:
        return None
    data = raw.get("Data")
    if raw.get("SubFunction") == "GetSystemMailsReply":
        data = raw.get("ListedData") or data            # mails come in a list of their own
    data = [_decode_item(x) for x in data] if isinstance(data, list) else [data]
    return Message(t, True, raw.get("SubFunction") or raw["Function"], raw["Function"], data)


def parse_outgoing(t: float, text: str) -> Message | None:
    body = text.split(TAIL_SEP, 1)[0]
    parts = body.split(ARG_SEP)
    if not parts or not parts[0]:
        return None
    # parts[1] and parts[2] are session and user ids: never kept.
    return Message(t, False, parts[0], args=parts[3:])
