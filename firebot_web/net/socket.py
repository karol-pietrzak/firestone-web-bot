"""Listens to the game's WebSocket through DevTools. Read-only: nothing is ever sent to the game server.

Every message is appended to logs/ws-YYYY-MM-DD.jsonl (raw text) so formats not handled yet can be learned
later, and handed to subscribers as a parsed Message.
"""

from __future__ import annotations

import base64
import json
import re
import time
from collections import deque
from datetime import date
from pathlib import Path
from typing import Callable

from firebot_web.config import ROOT
from firebot_web.net.protocol import ARG_SEP, Message, parse_incoming, parse_outgoing
from firebot_web.net.protocol import TAIL_SEP as ARG_SEP_TAIL

LOG_DIR = ROOT / "logs"


def _payload(response: dict) -> str:
    data = response.get("payloadData", "")
    if response.get("opcode") == 2:  # binary frame: DevTools gives base64
        try:
            return base64.b64decode(data).decode("utf-8", errors="replace")
        except ValueError:
            return data
    return data


SECRET_COMMANDS = {"AuthenticateUser"}
SECRET_REPLIES = ("SetUserAuthenticated", "SetAuthQueueNumber")


def redact(incoming: bool, text: str) -> str:
    """What may be written to the log: outgoing commands without the session and user ids, and no login
    messages at all (they carry tokens)."""
    if incoming:
        return "<login message removed>" if any(name in text[:200] for name in SECRET_REPLIES) else text
    body, sep, tail = text.partition(ARG_SEP_TAIL)
    parts = body.split(ARG_SEP)
    if parts[0] in SECRET_COMMANDS:
        return f"{parts[0]}<arguments removed>"
    if len(parts) >= 3:
        parts[1] = parts[2] = "-"
    return ARG_SEP.join(parts) + sep + tail


# Commands the game sends by itself, without anyone clicking (heartbeats, saves, periodic refreshes).
AUTOMATIC_COMMANDS = {
    "UpdateCharacter", "UpdateAchievement", "UpdateOnlineStatus", "TavernAskForBeers", "AskForMeteorites",
    "GetSocialsOnlineStatus", "GetOnlineUsers", "GetAllLeaderboardData", "EditLeaderboardData",
    "SetUserAnalyticsResourceUsage", "SetUserAnalyticsDeviceInfo", "EditHDSAccountData", "LoadSpecialOffers",
    "AuthenticateUser", "LoadUserData", "LoadAchievements", "PostInstallEvents", "UpdateUnclaimedFreePickaxes",
}


_VISUAL_LEVEL = re.compile(r'visualLevel\\*"\s*:\s*(\d+)')


def visual_level(text: str) -> int | None:
    """Character level carried by a raw message: the login snapshot (CharacterLoad) and the game's own
    periodic save (UpdateCharacter, every few minutes) both include "visualLevel"."""
    if "visualLevel" not in text:
        return None
    m = _VISUAL_LEVEL.search(text)
    return int(m.group(1)) if m else None


_CUR_STAGE = re.compile(r'curStage\\*"\s*:\s*(\d+)')


def run_stage(text: str) -> int | None:
    """Stage the current run is on: in the login data (CharacterLoad) and in the game's own periodic save
    (outgoing UpdateCharacter), which includes it only when it changed. Other players' data (inspections,
    leaderboards) carries the same key, so only those two are read."""
    own = text.startswith("UpdateCharacter") or text.startswith('{"Function":"CharacterReplies","SubFunction":"CharacterLoad"')
    if not own or "curStage" not in text:
        return None
    m = _CUR_STAGE.search(text)
    return int(m.group(1)) if m else None


_EMPOWERED = re.compile(r'lastEmpowermentTimestamp\\*"\s*:\s*([\d.]+)')


def last_empowerment(text: str) -> float | None:
    """When the temple was last empowered (the current run's start), from our own save or login data."""
    if "lastEmpowermentTimestamp" not in text:
        return None
    if not (text.startswith("UpdateCharacter") or text.startswith('{"Function":"CharacterReplies","SubFunction":"CharacterLoad"')):
        return None
    m = _EMPOWERED.search(text)
    return float(m.group(1)) if m else None


def stage_in_data(data) -> int | None:
    """Stage in a saved CharacterLoad (the snapshot), until the game sends a newer one."""
    m = _CUR_STAGE.search(json.dumps(data or []))
    return int(m.group(1)) if m else None


class MapState:
    """The missions waiting on the map, as the server last listed them: {mission id: duration in seconds}.
    None until a list arrives (the game asks for one when it starts and when the missions refresh)."""

    def __init__(self):
        self.idle: dict[int, int] | None = None

    def on_message(self, msg: Message) -> None:
        if not msg.incoming:
            return
        if msg.name == "LoadMapMissionsReply" and msg.data and isinstance(msg.data[0], dict):
            self.idle = {int(m["T"]): int(m.get("D", 0)) for m in msg.data[0].get("currentMissions", [])
                         if isinstance(m, dict) and "T" in m}
        elif msg.name == "StartMapMissionReply" and self.idle is not None and msg.data:
            try:
                self.idle.pop(int(msg.data[0]), None)
            except (TypeError, ValueError):
                pass


class GameSocket:
    def __init__(self, session):
        self._handlers: list[Callable[[Message], None]] = []
        self.recent: deque[Message] = deque(maxlen=500)
        self._seen: deque[tuple] = deque(maxlen=200)   # DevTools can report one frame more than once
        self.bot_busy = False            # set by the scheduler while a task or filler is acting
        self.last_player_action = 0.0    # time of the last action command sent while the bot was idle
        self.character_level: int | None = None   # from the game's own data, see visual_level
        self.stage: int | None = None             # current run's stage, see run_stage
        self.stage_since = time.time()            # when the stage last changed (or the bot started)
        self.last_empowerment: float | None = None   # start of the current run, see last_empowerment
        self.map = MapState()
        LOG_DIR.mkdir(exist_ok=True)
        cdp = session.context.new_cdp_session(session.page)
        cdp.send("Network.enable")
        cdp.on("Network.webSocketFrameReceived", lambda e: self._on_frame(True, e))
        cdp.on("Network.webSocketFrameSent", lambda e: self._on_frame(False, e))
        self._cdp = cdp

    def subscribe(self, handler: Callable[[Message], None]) -> None:
        self._handlers.append(handler)

    def _on_frame(self, incoming: bool, event: dict) -> None:
        now = time.time()
        text = _payload(event.get("response", {}))
        key = (incoming, event.get("requestId"), event.get("timestamp"), hash(text))
        if key in self._seen:
            return
        self._seen.append(key)
        level = visual_level(text)
        if level:
            self.character_level = level
        empowered = last_empowerment(text)
        if empowered:
            self.last_empowerment = empowered
        stage = run_stage(text)
        if stage is not None and stage != self.stage:
            self.stage, self.stage_since = stage, now
        with (LOG_DIR / f"ws-{date.today().isoformat()}.jsonl").open("a") as log:
            row = {"t": round(now, 3), "dir": "in" if incoming else "out", "data": redact(incoming, text)}
            if not incoming and self.bot_busy:
                row["bot"] = True   # sent while the bot was acting: run summaries tell bot and player apart
            log.write(json.dumps(row) + "\n")
        msg = parse_incoming(now, text) if incoming else parse_outgoing(now, text)
        if msg is None:
            return
        if not incoming and not self.bot_busy and msg.name not in AUTOMATIC_COMMANDS:
            # An action the bot didn't make: someone is playing.
            self.last_player_action = now
        self.recent.append(msg)
        self.map.on_message(msg)
        for handler in self._handlers:
            try:
                handler(msg)
            except Exception as e:  # a broken handler must not stop the listener
                print(f"[socket] handler failed on {msg.name}: {e}")

    def seen_since(self, t: float, name: str, incoming: bool = True) -> Message | None:
        """The first message called `name` received after time `t`, if any."""
        for msg in self.recent:
            if msg.t >= t and msg.name == name and msg.incoming == incoming:
                return msg
        return None
