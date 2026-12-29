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
from datetime import date, datetime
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


EMAIL = re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}")


def redact(incoming: bool, text: str) -> str:
    """What may be written to the log: outgoing commands without the session and user ids, no login
    messages at all (they carry tokens), and no email addresses (the newsletter state carries one)."""
    text = EMAIL.sub("<email removed>", text)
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
    # Sent by the game on its own at the daily reset (10:00 in Poland):
    "LoadMiniEvent", "AskServerTime", "LoadScarabGame", "LoadAmulets", "VerifyPathOfGloryDailyReset",
    "UpdateCharacter", "UpdateAchievement", "UpdateOnlineStatus", "TavernAskForBeers", "AskForMeteorites",
    "GetSocialsOnlineStatus", "GetOnlineUsers", "GetAllLeaderboardData", "EditLeaderboardData",
    "SetUserAnalyticsResourceUsage", "SetUserAnalyticsDeviceInfo", "EditHDSAccountData", "LoadSpecialOffers",
    "AuthenticateUser", "LoadUserData", "LoadNecessaryData", "LoadAchievements", "PostInstallEvents", "UpdateUnclaimedFreePickaxes",
    # Every 2-4 minutes while an event runs (seen 2026-12-21 from 01:19: taken for the player, it held the bot).
    "AskForEventCurrency",
    # Every 6 hours to the second (2026-12-21/22: 05:45:15, 11:45:16, 17:45:16, 23:45:18, 05:45:19, 11:45:20):
    # the game asks for the new guild expeditions when its renew timer runs out.
    "GetExpeditions",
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


_CUR_GUARDIAN = re.compile(r'curGuardian\\*"\s*:\s*(\d+)')


def run_guardian(text: str) -> int | None:
    """The active guardian as the game numbers it (0 Grace, 1 Vermilion, 2 Ankaa, 3 Azhar: not the order of the
    portraits), from the same own data as run_stage."""
    own = text.startswith("UpdateCharacter") or text.startswith('{"Function":"CharacterReplies","SubFunction":"CharacterLoad"')
    if not own or "curGuardian" not in text:
        return None
    m = _CUR_GUARDIAN.search(text)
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
    """Map missions as the server last listed them. `idle`: missions waiting, {mission id: duration s};
    `ends`: running missions, {mission id: end time (unix)}. Both None until a list arrives (the game asks
    for one when it starts and when the missions refresh).

    The server's durations leave out the player's mission-time bonus: a mission it lists as 28:30 shows (and
    ends) at 17:33 (2026-12-08: 0.616 of it). `speed` is that share, learnt from the timer the bot reads when it
    starts a mission, and kept in data/map_speed.json across restarts."""

    PATH = ROOT / "data" / "map_speed.json"

    def __init__(self, path: Path | None = None, specials=None):
        self.path = path or self.PATH
        self.idle: dict[int, int] | None = None
        # Special missions (an event's, "M": 1) waiting now: {mission id: when first listed}. `specials` (a
        # SpecialLog) keeps when each appears, is taken or is missed; `bot_acting` says who took it.
        self.special: dict[int, float] = {}
        self.specials = specials
        self.bot_acting = False
        self.running: dict[int, tuple[float, float]] | None = None   # {mission id: (start, server duration)}
        # A list brought missions that weren't waiting before: the game fetches a new list by itself every
        # 6 hours (seen 2026-12-20 at 22:10), and the bot should start them then, not at its next planned visit.
        self.fresh = False
        # When the game brings the next set of missions (unix time): each list says how many seconds are left.
        self.refresh_at: float | None = None
        try:
            self.speed = float(json.loads(self.path.read_text())["speed"])
        except (OSError, ValueError, KeyError, TypeError):
            self.speed = 1.0

    LIST_LIFE = 6 * 3600   # the game fetches a new list every 6 hours: an older one says nothing about now

    def replay(self, log_dir: Path, now: float | None = None) -> None:
        """Catch up from the message logs of today and yesterday: the game sends its list only when it starts and
        every 6 hours, so after a restart of the bot (seen 2026-12-28 at 16:32) it knew no waiting mission, looked
        for every pin again and reported none it couldn't start. The last list, if under 6 hours old, and every
        start and end after it give the missions waiting and running now. The special missions' log is left
        alone: it saw those messages when they came."""
        now = now or time.time()
        rows = []
        today = date.today()
        for day in (date.fromordinal(today.toordinal() - 1), today):
            try:
                with (log_dir / f"ws-{day.isoformat()}.jsonl").open(errors="replace") as f:
                    for line in f:
                        if "MapMission" not in line or '"dir": "in"' not in line:
                            continue
                        try:
                            row = json.loads(line)
                            msg = parse_incoming(row["t"], row["data"])
                        except (ValueError, KeyError, TypeError):
                            continue
                        if msg is not None:
                            rows.append(msg)
            except OSError:
                continue
        lists = [i for i, m in enumerate(rows) if m.name in self.LISTS]
        if not lists or now - rows[lists[-1]].t > self.LIST_LIFE:
            return
        specials, self.specials = self.specials, None
        try:
            for msg in rows[lists[-1]:]:
                self.on_message(msg)
        finally:
            self.specials = specials
        self.fresh = False

    LISTS = ("LoadMapMissionsReply", "DoMapMissionsRefreshReply", "ReloadMapMissionsReply")

    def _list_specials(self, listed: set[int], t: float) -> None:
        for mission in listed - set(self.special):
            self.special[mission] = t
            if self.specials is not None:
                self.specials.add("seen", mission, t=t)
        for mission in set(self.special) - listed:
            del self.special[mission]
            if self.specials is not None:
                self.specials.add("missed", mission, t=t)

    @property
    def ends(self) -> dict[int, float] | None:
        if self.running is None:
            return None
        return {m: start + duration * self.speed for m, (start, duration) in self.running.items()}

    def learn_speed(self, mission: int, shown_seconds: float) -> None:
        """The mission just started shows this many seconds on its timer."""
        start, duration = (self.running or {}).get(mission, (None, 0))
        if not duration or not 0.1 <= shown_seconds / duration <= 1.05:
            return        # unknown mission, or a misread timer
        speed = round(shown_seconds / duration, 4)
        if abs(speed - self.speed) > 0.002:
            self.speed = speed
            try:
                self.path.parent.mkdir(exist_ok=True)
                self.path.write_text(json.dumps({"speed": speed}))
            except OSError:
                pass

    def on_message(self, msg: Message) -> None:
        if not msg.incoming:
            return
        if msg.name == "GetMiniEventReply" and self.specials is not None:
            from firebot_web.analytics.specials import event_window
            window = event_window(msg.data or [])
            if window:
                self.specials.keep_event(*window)
            return
        # The server also pushes a list by itself (ReloadMapMissionsReply): seen 2026-12-23 at 10:00, bringing
        # an event's special mission the bot then never knew about.
        if msg.name in ("LoadMapMissionsReply", "DoMapMissionsRefreshReply", "ReloadMapMissionsReply") \
                and msg.data and isinstance(msg.data[0], dict):
            data = msg.data[0]
            left = msg.data[1] if len(msg.data) > 1 else None
            self.refresh_at = msg.t + float(left) if isinstance(left, (int, float)) else None
            before = self.idle
            listed = [m for m in data.get("currentMissions", []) if isinstance(m, dict) and "T" in m]
            self.idle = {int(m["T"]): int(m.get("D", 0)) for m in listed}
            self._list_specials({int(m["T"]) for m in listed if m.get("M")}, msg.t)
            # Before any list (the app restarted while the game kept running, seen 2026-12-21 at 04:10) every
            # waiting mission counts as new: one visit too many at worst, never a refresh slept through.
            if set(self.idle) - set(before or ()):
                self.fresh = True
            if "runningMissions" in data or self.running is None:
                self.running = {int(m["T"]): (float(m.get("TS", 0)), float(m.get("D", 0)))
                                for m in data.get("runningMissions", []) if isinstance(m, dict) and "T" in m}
            return
        mission = _first_int(msg.data)
        if mission is None:
            return
        if msg.name in ("StartMapMissionReply", "DoMapMissionSpeedUpReply") and mission in self.special:
            # A special mission is taken with Start, or at once with its free Speed up (the player's way,
            # 2026-12-23: no Start was sent).
            del self.special[mission]
            if self.specials is not None:
                self.specials.add("taken", mission, "bot" if self.bot_acting else "you", msg.t)
            if msg.name == "DoMapMissionSpeedUpReply" and self.idle is not None:
                self.idle.pop(mission, None)
        if msg.name == "StartMapMissionReply":
            duration = self.idle.pop(mission, None) if self.idle is not None else None
            if self.running is not None:
                if duration is None:
                    self.running = None   # an end we can't know: fall back to reading the screen
                else:
                    self.running[mission] = (msg.t, float(duration))
        elif msg.name in ("CompleteMapMissionReply", "DoMapMissionSpeedUpReply") and self.running is not None:
            self.running.pop(mission, None)


class TimerState:
    """Timers and facts the server states, so tasks need not read them off the screen.

    `guardians`: codes of the guardians the player owns (SetGuardiansReply lists only those, each with
    "unlocked"). `research` / `alchemy`: {slot: START time} of running Firestone research and alchemy
    experiments, local unix time; a slot absent is empty. The server gives no end or duration (the "t" of a
    slot and both times in a start reply are the moment it started, checked 2026-12-11), so these say which
    slots run, not when they end. All None until the game sends its list (at login and whenever that screen
    loads). Times arrive in server time: `offset` (server minus local clock) comes from AskServerTimeReply.
    `research_tree` / `research_levels`: the Firestone research tree the player is on (the game counts from
    0) and its levels, in the wiki's order (see analytics/research.py), from the same list reply.
    `research_kinds` ({slot: research kind}) and `research_gains` ({kind: levels finished}) keep those levels
    current: the game sends the list only now and then (seen 2026-12-26: once at 14:39, then never again that
    day), while every finished research (claimed, or ended by a free speed up) is one level more.
    """

    def __init__(self, log_dir: Path | None = None) -> None:
        self.guardians: set[int] | None = None
        self.research: dict[int, float] | None = None
        self.alchemy: dict[int, float] | None = None
        self.research_tree: int | None = None
        self.research_levels: list[int] | None = None
        self.research_kinds: dict[int, int] = {}
        self.research_gains: dict[int, int] = {}
        self.offset = 0.0
        if log_dir is not None:
            self.replay(log_dir)

    def replay(self, log_dir: Path) -> None:
        """Catch up on the research from the message logs of today and yesterday. After a restart of the bot the
        game keeps running and doesn't send its research list again for hours: on 2026-12-27 the bot restarted at
        12:42, knew no levels, and started Guardian Power and Rage Heroes instead of the researches that unlock
        the next column. The last list and every research finished after it give today's levels."""
        today = date.today()
        for day in (date.fromordinal(today.toordinal() - 1), today):
            try:
                with (log_dir / f"ws-{day.isoformat()}.jsonl").open(errors="replace") as f:
                    for line in f:
                        if ("FirestoneResearch" not in line and "AskServerTime" not in line) \
                                or '"dir": "in"' not in line:
                            continue
                        try:
                            row = json.loads(line)
                            msg = parse_incoming(row["t"], row["data"])
                        except (ValueError, KeyError, TypeError):
                            continue
                        if msg is not None:
                            self.on_message(msg)
            except OSError:
                continue

    SLOTS = {   # list reply: (attribute, key of the slots list); start / complete replies per attribute
        "LoadFirestoneResearchReply": ("research", "firestoneResearchesSlots"),
        "LoadAlchemistReply": ("alchemy", "alchemyExperimentSlots"),
    }
    STARTS = {"StartFirestoneResearchReply": "research", "StartAlchemyExperimentReply": "alchemy"}
    ENDS = {"CompleteFirestoneResearchReply": "research", "DoFirestoneResearchSpeedUpReply": "research",
            "CompleteAlchemyExperimentReply": "alchemy", "DoExperimentSpeedUpReply": "alchemy"}

    def on_message(self, msg: Message) -> None:
        if not msg.incoming:
            return
        data = msg.data or []
        try:
            if msg.name == "AskServerTimeReply":
                self.offset = float(data[0]) - msg.t
            elif msg.name == "SetGuardiansReply" and isinstance(data[0], dict):
                self.guardians = {int(g["code"]) for g in data[0].get("list", [])
                                  if isinstance(g, dict) and g.get("unlocked", True)}
            elif msg.name in self.SLOTS:
                if msg.name == "LoadFirestoneResearchReply":
                    self._research_levels(data)
                attr, key = self.SLOTS[msg.name]
                slots = next((d[key] for d in data if isinstance(d, dict) and key in d), None)
                if slots is not None:
                    setattr(self, attr, {i: float(sl["t"]) - self.offset for i, sl in enumerate(slots)
                                         if isinstance(sl, dict) and int(sl.get("c", -1)) >= 0 and sl.get("t")})
            elif msg.name in self.STARTS:
                if msg.name == "StartFirestoneResearchReply":
                    self.research_kinds[int(data[0])] = int(data[1])     # [slot, kind, start, start]
                if getattr(self, self.STARTS[msg.name]) is not None:
                    getattr(self, self.STARTS[msg.name])[int(data[0])] = float(data[2]) - self.offset
            elif msg.name in self.ENDS:
                if self.ENDS[msg.name] == "research":
                    kind = self.research_kinds.pop(int(data[0]), None)
                    if kind is not None:
                        self.research_gains[kind] = self.research_gains.get(kind, 0) + 1
                if getattr(self, self.ENDS[msg.name]) is not None:
                    getattr(self, self.ENDS[msg.name]).pop(int(data[0]), None)
        except (IndexError, KeyError, TypeError, ValueError):
            pass

    def _research_levels(self, data: list) -> None:
        """Data: ['{"firestoneResearches": [...]}', '{"firestoneResearchesSlots": ...}', tree, ...]; the
        first two may come as JSON text or already parsed."""
        parts = [json.loads(d) if isinstance(d, str) and d.startswith("{") else d for d in data]
        levels = next((d["firestoneResearches"] for d in parts if isinstance(d, dict)
                       and "firestoneResearches" in d), None)
        tree = next((d for d in parts if isinstance(d, int) and not isinstance(d, bool)), None)
        if isinstance(levels, list) and tree is not None:
            self.research_levels = [int(x) for x in levels]
            self.research_tree = tree
            self.research_gains = {}
            slots = next((d["firestoneResearchesSlots"] for d in parts if isinstance(d, dict)
                          and "firestoneResearchesSlots" in d), None) or []
            self.research_kinds = {i: int(sl["c"]) for i, sl in enumerate(slots)
                                   if isinstance(sl, dict) and int(sl.get("c", -1)) >= 0}


_POG = re.compile(r'loclaPogChallenges\\*"\s*:\s*(\[[^\]]*\])')


class PassProgress:
    """When the battle pass challenges last moved: the game's own save carries their counters
    (loclaPogChallenges). The pass's points aren't in the data, so a change here is the sign that a milestone
    may have been reached. `changed_at` is None until a change is seen."""

    def __init__(self) -> None:
        self._last: str | None = None
        self.changed_at: float | None = None
        self.claimed: int | None = None          # rewards claimed in this pass, free and golden together
        self.new_pass_at: float | None = None    # when the game said a new pass started

    def on_message(self, msg: Message) -> None:
        """LoadPathOfGloryReply (at login and after the daily reset): the claimed rewards, and monthlyReset true
        on the day a new pass starts (seen 2026-12-01: both lists empty). Fewer claimed than before also means a
        new pass."""
        if not msg.incoming or msg.name != "LoadPathOfGloryReply":
            return
        data = next((d["pathOfGloryData"] for d in msg.data or [] if isinstance(d, dict) and "pathOfGloryData" in d),
                    None)
        if not isinstance(data, dict):
            return
        claimed = len(data.get("freeRewardsClaimed") or []) + len(data.get("goldenRewardsClaimed") or [])
        if data.get("monthlyReset") is True or (self.claimed is not None and claimed < self.claimed):
            self.new_pass_at = msg.t
        self.claimed = claimed

    def on_save(self, now: float, text: str) -> None:
        if "loclaPogChallenges" not in text or not text.startswith("UpdateCharacter"):
            return
        m = _POG.search(text)
        if not m:
            return
        if self._last is not None and m.group(1) != self._last:
            self.changed_at = now
        self._last = m.group(1)


class BeerState:
    """The Tavern's beer, from the game's own data (no screen). The currency list at login, after each daily
    reset and at every reload of the game (CurrenciesLoadReply) gives the amount; beer delivered while playing
    (TavernAskForBeersReply, "q") is added and each trade (TavernTradeBeersReply) takes BEER_PER_TRADE. Beer is
    currency 14 (checked against every load, delivery and trade of 2026-12-14..17). None until the list arrives.

    Beer also comes from things the bot does not follow (event exchanges, prizes, the daily reset...): replayed
    over 2026-12-14..20, the count between two lists was never too high but often too low (by 20 to 1,158), so
    it is a lower bound, and `known_at` says when it was last exact (a list, or the Tavern's market seen).
    With a `path` it is kept across restarts of the bot (the game itself keeps running in Chrome)."""

    CURRENCY = "14"
    PER_TRADE = 1500
    PATH = ROOT / "data" / "beer.json"

    def __init__(self, path: Path | None = None) -> None:
        self.path = path
        self.beer: int | None = None
        self.known_at: float | None = None
        if path is not None:
            try:
                saved = json.loads(path.read_text())
                self.beer, self.known_at = int(saved["beer"]), float(saved["known_at"])
            except (OSError, ValueError, KeyError, TypeError):
                pass

    def _save(self) -> None:
        if self.path is None or self.beer is None:
            return
        try:
            self.path.parent.mkdir(parents=True, exist_ok=True)
            self.path.write_text(json.dumps({"beer": self.beer, "known_at": self.known_at}))
        except OSError:
            pass

    def seen_below_a_trade(self, now: float) -> None:
        """The Tavern's market offers no trade: there is less than one trade's beer."""
        self.beer = min(self.beer if self.beer is not None else 0, self.PER_TRADE - 1)
        self.known_at = now
        self._save()

    def on_message(self, msg: Message) -> None:
        if not msg.incoming or not msg.data:
            return
        first = msg.data[0]
        try:
            if msg.name == "CurrenciesLoadReply" and isinstance(first, dict):
                for c in first.get("curs") or []:
                    if c.get("t") == "Currency" and str(c.get("c")) == self.CURRENCY:
                        self.beer, self.known_at = int(c["q"]), msg.t
            elif self.beer is None:
                return
            elif msg.name == "TavernAskForBeersReply" and isinstance(first, dict):
                self.beer += int(first.get("q") or 0)
            elif msg.name == "TavernTradeBeersReply":
                self.beer = max(0, self.beer - self.PER_TRADE * (int(first) if int(first) > 0 else 1))
            else:
                return
            self._save()
        except (TypeError, ValueError, KeyError):
            pass


class CollectionState:
    """What the player owns, as the server lists it: `beasts` and `artifacts` {code: (rarity, level)} and
    `heroes` (codes). None until the list arrives (at login, and when the Scarab's game / Tavern loads). The
    level-up and rarity-up replies are applied as they come, so a change shows before the next list."""

    def __init__(self) -> None:
        self.beasts: dict[int, tuple[int, int]] | None = None
        self.artifacts: dict[int, tuple[int, int]] | None = None
        self.heroes: set[int] | None = None

    @staticmethod
    def _items(raw) -> dict[int, tuple[int, int]]:
        return {int(i["c"]): (int(i.get("rarity", i.get("r", 0))), int(i.get("level", i.get("l", 0))))
                for i in raw if isinstance(i, dict) and "c" in i}

    def on_message(self, msg: Message) -> None:
        if not msg.incoming:
            return
        data = msg.data or []
        try:
            first = data[0] if data else None
            if msg.name == "LoadScarabGameReply" and isinstance(first, dict) and "beasts" in first:
                self.beasts = self._items(first["beasts"])
            elif msg.name == "TavernLoadReply" and isinstance(first, dict) and "artifacts" in first:
                self.artifacts = self._items(first["artifacts"])
            elif msg.name == "SetHeroesReply" and isinstance(first, dict):
                self.heroes = {int(h["code"]) for h in first.get("list", []) if isinstance(h, dict) and "code" in h}
            elif msg.name == "UnlockHeroReply" and self.heroes is not None:
                self.heroes.add(int(first))
            elif msg.name in ("BeastLevelUpReply", "TavernLevelUpArtifactReply", "TavernRarityUpArtifactReply"):
                items = self.beasts if msg.name.startswith("Beast") else self.artifacts
                code = int(first)
                if items is not None and code in items:
                    r, lvl = items[code]
                    items[code] = (r + 1, lvl) if "Rarity" in msg.name else (r, lvl + 1)
            elif msg.name == "TavernCraftArtifactReply" and self.artifacts is not None:
                self.artifacts.setdefault(int(first), (0, 1))
        except (IndexError, KeyError, TypeError, ValueError):
            pass


def _first_int(data) -> int | None:
    try:
        return int(data[0])
    except (IndexError, TypeError, ValueError):
        return None


DAILY_RESET_UTC_HOUR = 9   # the game's day starts at 09:00 UTC (10:00 in Poland): VerifyPathOfGloryDailyReset


def last_daily_reset(now: float) -> float:
    """Unix time of the game's latest daily reset at or before `now`."""
    from datetime import datetime, timedelta, timezone

    reset = datetime.fromtimestamp(now, timezone.utc).replace(hour=DAILY_RESET_UTC_HOUR, minute=0, second=0,
                                                                microsecond=0)
    if reset.timestamp() > now:
        reset -= timedelta(days=1)
    return reset.timestamp()


class WarfrontState:
    """War machine campaign: the daily liberation (LM0..) and dungeon (DM0..) missions done since the last daily reset, as the server
    listed them when the campaign loaded (LoadWarfrontReply), plus the ones started since. None until the
    campaign has loaded once.

    Also the campaign's own missions: per difficulty (LoadWarfrontReply [1]: {"easy": ["0", "1", ...], "normal":
    ..., "hard": ...}, the won missions; a difficulty's place there is its number in StartCampaignBattle) the
    next mission to win, kept up to date by the battles won since (StartCampaignBattleReply [3]: {"lvl", "dif"})."""

    def __init__(self, log_dir: Path | None = None):
        self.done: set[str] | None = None
        self.known_at = 0.0
        self._started: tuple[str, float] | None = None
        self.campaign: list[tuple[str, int]] | None = None   # (difficulty's name, next mission) by difficulty
        self.last_battle: dict | None = None                  # the latest campaign battle: dif, lvl, won, enemy_left
        if log_dir is not None:
            self.replay(log_dir)

    def replay(self, log_dir: Path) -> None:
        """Catch up from the message logs of today and yesterday: the game sends the campaign again only when it
        loads, so after a restart of the bot it would otherwise know nothing until then."""
        today = date.today()
        for day in (date.fromordinal(today.toordinal() - 1), today):
            try:
                with (log_dir / f"ws-{day.isoformat()}.jsonl").open(errors="replace") as f:
                    for line in f:
                        if ("LoadWarfrontReply" not in line and "StartCampaignBattleReply" not in line) \
                                or '"dir": "in"' not in line:
                            continue
                        try:
                            row = json.loads(line)
                            msg = parse_incoming(row["t"], row["data"])
                        except (ValueError, KeyError, TypeError):
                            continue
                        if msg is not None:
                            self.on_message(msg)
            except OSError:
                continue

    def on_message(self, msg: Message) -> None:
        if not msg.incoming:
            if msg.name == "StartNonCampaignBattle" and msg.args and msg.args[0][:2] in ("LM", "DM"):
                self._started = (msg.args[0], msg.t)
            return
        if msg.name == "LoadWarfrontReply" and len(msg.data) > 3 and isinstance(msg.data[3], dict):
            ids = msg.data[3].get("missionIds")
            if isinstance(ids, list):
                self.done, self.known_at = {str(i) for i in ids}, msg.t
        if msg.name == "LoadWarfrontReply" and len(msg.data) > 1 and isinstance(msg.data[1], dict):
            self.campaign = [(str(name), 1 + max((int(m) for m in won if str(m).isdigit()), default=-1))
                             for name, won in msg.data[1].items() if isinstance(won, list)]
        elif msg.name == "StartCampaignBattleReply":
            info = msg.data[3] if len(msg.data) > 3 and isinstance(msg.data[3], dict) else {}
            if "lvl" in info:
                self._campaign_battle(msg, info)
            elif self._started and msg.t - self._started[1] < 30:
                mission, self._started = self._started[0], None
                if self.done is not None and self.known_at >= last_daily_reset(msg.t):
                    self.done.add(mission)

    def _campaign_battle(self, msg: Message, info: dict) -> None:
        from firebot_web.analytics.battles import outcome
        try:
            dif, lvl = int(info["dif"]), int(info["lvl"])
        except (KeyError, TypeError, ValueError):
            return
        result = outcome(msg.data)
        self.last_battle = {"t": msg.t, "dif": dif, "lvl": lvl,
                            "won": result[0] if result else None, "enemy_left": result[1] if result else None}
        if result and result[0] and self.campaign and 0 <= dif < len(self.campaign):
            name, nxt = self.campaign[dif]
            self.campaign[dif] = (name, max(nxt, lvl + 1))

    def campaign_next(self) -> list[tuple[str, int]] | None:
        """(difficulty's name, the next mission to win, from 0) for each difficulty, or None before the campaign loads."""
        return list(self.campaign) if self.campaign is not None else None

    def done_today(self, now: float) -> set[str] | None:
        """Missions done since the last daily reset, or None when the server hasn't said since then."""
        if self.done is None or self.known_at < last_daily_reset(now):
            return None
        return set(self.done)


class MailState:
    """Ids of system mails whose rewards are not claimed yet, as the server last listed them. None until a
    list arrives."""

    def __init__(self):
        self.unclaimed: set[int] | None = None

    def on_message(self, msg: Message, raw: dict | None = None) -> None:
        if not msg.incoming:
            return
        if msg.name == "GetSystemMailsReply" and raw is not None:
            mails = []
            for item in raw.get("ListedData") or []:
                try:
                    mails.append(json.loads(item) if isinstance(item, str) else item)
                except ValueError:
                    continue
            self.unclaimed = {int(m["id"]) for m in mails
                              if isinstance(m, dict) and not m.get("claimed") and m.get("rewards")}
        elif msg.name == "ClaimSystemMailReply" and self.unclaimed is not None and msg.data:
            try:
                self.unclaimed.discard(int(msg.data[0]))
            except (TypeError, ValueError):
                pass


class PickaxeState:
    """The guild's free pickaxes as the server reports them (UpdateFreePickaxesStateReplyNew): how many are
    waiting and when the last one was made. The game asks for this by itself (UpdateUnclaimedFreePickaxes) each
    time one is made, every 96 minutes exactly (2026-12-20: 03:51:45, 05:27:45, 07:03:45 … 18:15:45 UTC), so
    the bot knows when the count reaches its threshold without opening the guild market."""

    EVERY = 96 * 60

    def __init__(self) -> None:
        self.waiting: int | None = None     # pickaxes ready to claim
        self.made_at: float | None = None   # unix time the last one was made

    def on_message(self, msg: Message) -> None:
        if msg.name != "UpdateFreePickaxesStateReplyNew" or not msg.data:
            return
        try:
            data = msg.data[0]
            data = json.loads(data) if isinstance(data, str) else data
            made = datetime.fromisoformat(str(data["lastFreePickaxeClaimTimeString"]).replace("Z", "+00:00"))
            self.waiting, self.made_at = int(data["pickaxesGenerated"]), made.timestamp()
        except (KeyError, TypeError, ValueError):
            pass

    def ready_at(self, threshold: int) -> float | None:
        """When at least `threshold` pickaxes will be waiting (now or earlier if there are already); None if
        nothing is known yet."""
        if self.waiting is None or self.made_at is None:
            return None
        return self.made_at + self.EVERY * max(0, threshold - self.waiting)


class ExpeditionState:
    """Guild expeditions as the server reports them (GetExpeditionsReply, StartExpeditionReply,
    ClaimExpeditionReply). New ones come every 6 hours after the last renewal (expeditionsTimeRefreshed):
    seen 2026-12-21/22, the game asks for them by itself 6 h after that time, to the second. The server sends no
    expedition's length, so the running one's end still comes from the screen."""

    EVERY = 6 * 3600

    def __init__(self, log_dir: Path | None = None) -> None:
        self.refreshed: float | None = None      # unix time of the last renewal
        self.waiting: int | None = None          # expeditions on the board, not started yet
        self.active_since: float | None = None   # start of the running expedition, None when none runs
        if log_dir is not None:
            self.replay(log_dir)

    def replay(self, log_dir: Path) -> None:
        """Catch up from the message logs of today and yesterday: after a restart of the bot the game keeps
        running in Chrome and sends the next board only at the next renewal, up to 6 hours later."""
        today = date.today()
        for day in (date.fromordinal(today.toordinal() - 1), today):
            try:
                with (log_dir / f"ws-{day.isoformat()}.jsonl").open(errors="replace") as f:
                    for line in f:
                        if "Expedition" not in line or '"dir": "in"' not in line:
                            continue
                        try:
                            row = json.loads(line)
                            msg = parse_incoming(row["t"], row["data"])
                        except (ValueError, KeyError, TypeError):
                            continue
                        if msg is not None:
                            self.on_message(msg)
            except OSError:
                continue

    def on_message(self, msg: Message) -> None:
        if not msg.incoming or not msg.data:
            return
        try:
            if msg.name == "GetExpeditionsReply":
                data = msg.data[0]
                data = json.loads(data) if isinstance(data, str) else data
                self.refreshed = float(data["expeditionsTimeRefreshed"])
                self.waiting = sum(1 for i in data.get("expeditionIDs") or [] if i)
                start = data.get("activeExpeditionStartTime")
                self.active_since = float(start) if start else None
            elif msg.name == "StartExpeditionReply":
                if self.waiting:
                    self.waiting -= 1
                self.active_since = float(msg.data[3]) if len(msg.data) > 3 else time.time()
            elif msg.name == "ClaimExpeditionReply":
                self.active_since = None
        except (KeyError, TypeError, ValueError, IndexError):
            pass

    def renew_at(self) -> float | None:
        """When the next expeditions come; None if no renewal was seen yet."""
        return None if self.refreshed is None else self.refreshed + self.EVERY

    def nothing_to_do(self) -> bool:
        """Known for sure: nothing runs and the board is empty, so only the next renewal brings work."""
        return self.waiting == 0 and self.active_since is None and self.refreshed is not None


class QuestState:
    """Quests not claimed yet, as the last QuestLoadReply listed them (ids; the targets aren't sent), minus those
    claimed since. Seen 2026-12-19..20: a load lists only unclaimed quests, and each QuestClaim removes one.
    When every quest listed since the last daily reset is claimed, nothing new can be claimed before the next
    reset (new dailies come with it)."""

    def __init__(self) -> None:
        self.open: set[int] | None = None
        self.loaded_at: float | None = None

    def on_message(self, msg: Message) -> None:
        if msg.name == "QuestLoadReply" and msg.incoming and msg.data:
            try:
                data = msg.data[0]
                data = json.loads(data) if isinstance(data, str) else data
                self.open = {int(q["id"]) for q in data["quests"]}
                self.loaded_at = msg.t
            except (KeyError, TypeError, ValueError):
                pass
        elif msg.name == "QuestClaim" and not msg.incoming and self.open is not None and msg.args:
            try:
                self.open.discard(int(msg.args[0]))
            except ValueError:
                pass

    def all_claimed(self, now: float) -> bool:
        return (self.open is not None and not self.open and self.loaded_at is not None
                and self.loaded_at >= last_daily_reset(now))


class DailyClaims:
    """When the free daily gifts were last claimed, as the server reports them (unix seconds; None = not loaded
    yet). A gift is waiting when its last claim is older than the last daily reset."""

    def __init__(self) -> None:
        self.mystery_box: float | None = None   # store: free mystery box
        self.oracle_gift: float | None = None   # Oracle's market: daily gift
        # Scarab's game market: the free Pharaoh's token. The game reloads the Scarab game's data by itself
        # after the daily reset, and says there whether the token is still waiting (seen 2026-12-06..09).
        self.scarab_token: bool | None = None

    # reply name -> (attribute, index of the claim time in its data)
    SOURCES = {
        "MysteryBoxDailyClaimLoadReply": ("mystery_box", 0),
        "MysteryBoxDailyClaimReply": ("mystery_box", 0),
        "LoadOracleReply": ("oracle_gift", 3),          # [missions, ?, blessings, gift claimed at, ...]
        "OraclesGiftDailyClaimReply": ("oracle_gift", 0),
    }

    def on_message(self, msg: Message) -> None:
        if msg.name == "LoadScarabGameReply" and msg.data:
            try:
                data = msg.data[0]
                data = json.loads(data) if isinstance(data, str) else data
                self.scarab_token = bool(data["dailyFreePharaohTokenAvailable"])
            except (KeyError, TypeError, ValueError):
                pass
        elif msg.name == "ScarabGameDailyPharaohTokenClaimReply":
            self.scarab_token = False
        source = self.SOURCES.get(msg.name)
        if source is None or not msg.data:
            return
        attr, index = source
        try:
            setattr(self, attr, float(msg.data[index]))
        except (IndexError, TypeError, ValueError):
            pass

    def waiting(self, attr: str, now: float) -> bool:
        claimed = getattr(self, attr)
        return claimed is not None and claimed < last_daily_reset(now)

    def replay(self, log_dir: Path) -> None:
        """Catch up from the message logs of today and yesterday: the game loads the Oracle's data only now and then,
        so after a restart of the bot (seen 2026-12-28 at 06:35) it didn't know the gift was waiting at the 10:00
        reset, skipped it, and the gift waited until you took it yourself."""
        names = (*self.SOURCES, "LoadScarabGameReply", "ScarabGameDailyPharaohTokenClaimReply")
        today = date.today()
        for day in (date.fromordinal(today.toordinal() - 1), today):
            try:
                with (log_dir / f"ws-{day.isoformat()}.jsonl").open(errors="replace") as f:
                    for line in f:
                        if '"dir": "in"' not in line or not any(n in line for n in names):
                            continue
                        try:
                            row = json.loads(line)
                            msg = parse_incoming(row["t"], row["data"])
                        except (ValueError, KeyError, TypeError):
                            continue
                        if msg is not None:
                            self.on_message(msg)
            except OSError:
                continue


class GameSocket:
    def __init__(self, session):
        self._handlers: list[Callable[[Message], None]] = []
        self.recent: deque[Message] = deque(maxlen=500)
        self._seen: deque[tuple] = deque(maxlen=200)   # DevTools can report one frame more than once
        self.bot_busy = False            # set by the scheduler while a task or filler is acting
        self.last_player_action = 0.0    # time of the last action command sent while the bot was idle
        self.player_commands: deque[str] = deque(maxlen=200)   # names of those commands, for the scheduler
        self.character_level: int | None = None   # from the game's own data, see visual_level
        self.stage: int | None = None             # current run's stage, see run_stage
        self.stage_since = time.time()            # when the stage last changed (or the bot started)
        self.last_frame = time.time()             # when the last message to or from the game was seen
        self.last_empowerment: float | None = None   # start of the current run, see last_empowerment
        self.guardian: int | None = None          # the active guardian, see run_guardian (live data only)
        from firebot_web.analytics.specials import SpecialLog
        self.map = MapState(specials=SpecialLog())
        self.map.replay(LOG_DIR)
        self.mail = MailState()
        self.warfront = WarfrontState(LOG_DIR)
        self.daily = DailyClaims()
        self.daily.replay(LOG_DIR)
        self.pickaxes = PickaxeState()
        self.expeditions = ExpeditionState(LOG_DIR)
        self.quests = QuestState()
        self.timers = TimerState(LOG_DIR)
        self.collection = CollectionState()
        self.beer = BeerState(BeerState.PATH)
        self.battle_pass = PassProgress()
        from firebot_web.analytics.stage_pace import StagePace
        self.pace = StagePace()          # how fast each guardian climbs (guardian switch)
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
        self.last_frame = now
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
        guardian = run_guardian(text)
        if guardian is not None:
            self.guardian = guardian
        stage = run_stage(text)
        if stage is not None and stage != self.stage:
            self.stage, self.stage_since = stage, now
        if stage is not None and not incoming:
            self.pace.add(now, stage, self.guardian, self.last_empowerment)
        if not incoming:
            self.battle_pass.on_save(now, text)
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
            self.player_commands.append(msg.name)
        self.recent.append(msg)
        self.map.bot_acting = self.bot_busy
        self.map.on_message(msg)
        self.warfront.on_message(msg)
        self.daily.on_message(msg)
        self.pickaxes.on_message(msg)
        self.expeditions.on_message(msg)
        self.quests.on_message(msg)
        self.timers.on_message(msg)
        self.collection.on_message(msg)
        self.beer.on_message(msg)
        self.battle_pass.on_message(msg)
        if msg.name == "GetSystemMailsReply":
            try:
                self.mail.on_message(msg, json.loads(text))
            except ValueError:
                pass
        else:
            self.mail.on_message(msg)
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
