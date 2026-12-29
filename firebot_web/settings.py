"""All user settings in one place: their defaults, labels and help, for the bot and the settings page.

Settings live in config.yaml. Missing keys fall back to the defaults here, so an old or partial config.yaml
keeps working; the settings page writes the file back in full.
"""

from __future__ import annotations

import copy
import os
import threading
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import yaml

from firebot_web.analytics import research
from firebot_web.config import CONFIG_PATH


@dataclass(frozen=True)
class Field:
    key: str
    label: str
    kind: str                 # bool | int | float | text | choice | multi | order (multi, in the order picked)
    default: Any
    help: str = ""
    options: list[tuple[Any, str]] = field(default_factory=list)   # for choice / multi / order
    min: float | None = None
    max: float | None = None


@dataclass(frozen=True)
class Section:
    key: str                  # "bot", "tasks.<name>" or "browser"
    title: str
    fields: list[Field]
    help: str = ""


def _enabled(default: bool = False) -> Field:
    return Field("enabled", "Enabled", "bool", default)


SECTIONS: list[Section] = [
    Section("bot", "General", [
        Field("scan_interval", "Check for due tasks every (s)", "float", 5, min=5, max=3600),
        Field("interaction_delay", "Wait after each click (s)", "float", 1.0, min=0.5, max=5),
        Field("wait_while_playing", "Wait while I'm playing", "bool", True,
              help="The bot stays out of the way until you've left the game alone for 10 minutes. "
                   "Off: it acts while you play. \"Resume now\" at the top skips one wait."),
        Field("free_speedup_seconds", "Free speed-up window (s)", "float", 170, min=0, max=180,
              help="Timers under this many seconds can be finished for free; the bot comes back that early."),
        Field("language", "Language", "choice", "en",
              options=[("en", "English"), ("pl", "Polski"), ("pt", "Português"), ("es", "Español"),
                       ("de", "Deutsch"), ("uk", "Українська"), ("tlh", "tlhIngan Hol (Klingon)")]),
        Field("number_format", "Big numbers", "choice", "game",
              help="Letters are the game's own short form: K, M, B, T, then aa = 1e15, ab = 1e18 … (42aa = 4.2e16).",
              options=[("game", "Same as the game"), ("scientific", "Scientific (3.80e990)"),
                       ("letters", "Letters (3.8mn)")]),
        Field("keep_screen_on", "Keep the screen on", "bool", False,
              help="While the bot runs (not paused), the displays don't go to sleep. Not needed when the game's "
                   "Chrome was started by the bot (Open game): it keeps drawing with the displays off. Turn it on "
                   "if the log says the game isn't drawing."),
        Field("ui_port", "Settings page port", "int", 8787, min=1024, max=65535,
              help="Takes effect after a restart."),
        Field("check_updates", "Check for new versions", "bool", True,
              help="Asks GitHub every 6 hours whether a newer version is out (one anonymous request; nothing "
                   "about you is sent). The app shows it; installing waits for your click."),
    ]),
    Section("tasks.map_missions", "Map missions", [
        _enabled(True),
        Field("mission_time_order", "Start missions", "choice", "desc",
              options=[("desc", "Longest first"), ("asc", "Shortest first")]),
    ]),
    Section("tasks.daily_rewards", "Daily rewards", [_enabled(True)],
            help="Free mystery box, daily check-in and the Oracle's daily gift."),
    Section("tasks.engineer_tools", "Engineer tools", [_enabled(True)], help="Needs level 50."),
    Section("tasks.warfront_loot", "Warfront loot", [_enabled(True)], help="Needs level 50."),
    Section("tasks.war_machine_missions", "War machines: daily missions", [_enabled(True)],
            help="Needs level 50. Plays the daily liberation missions and the dungeon (from 70 stars) of the "
                 "war machine campaign after the daily reset (10:00 in Poland); a lost one is tried again 3 hours later."),
    Section("tasks.war_campaign", "War machines: campaign", [
        _enabled(True),
        Field("tries", "Tries per difficulty", "int", 3, min=1, max=10,
              help="Lost battles in a row before the bot leaves that difficulty until the next visit."),
    ],
            help="Needs level 50. Every 3 hours tries the next campaign mission of each difficulty (easy, normal, "
                 "hard, and any new one); after a win it goes on to the following mission. A mission with a 0% chance "
                 "to win (War machines tab) is not fought. Battles cost nothing."),
    Section("tasks.war_machine_crews", "War machines: adjust crews", [
        _enabled(False),
        Field("machine_order", "Machine priority", "text", "",
              help="Set on the War machines tab. Empty: the bot ranks the machines by the damage it measures in "
                   "the campaign battles. Otherwise machines most important first, each with its job, e.g. "
                   "\"4:damage, 0:sustain, 2:damage\" (numbers or names from the War machines tab)."),
        Field("choose_machines", "Choose the machines too", "bool", False,
              help="Also swaps a machine in the squad for a stronger one of the same kind (damage, healer, tank) "
                   "that you own, as shown under Machines on the War machines tab, then crews it. A machine that "
                   "hasn't fought yet must be estimated 25% stronger first. Off: only the crews change."),
    ],
            help="Needs level 50. When better war machine crews exist (see Analytics), the bot moves the heroes on "
                 "the Squad screen by itself (checked every hour). Off: only the 'Apply best crews' button on the "
                 "Analytics tab does it."),
    Section("tasks.enchant_jewels", "War machines: enchant jewels", [
        _enabled(False),
        Field("max_per_run", "Enchants per visit (at most)", "int", 10, min=1, max=50),
    ],
            help="Needs level 50. Every 3 hours spends jewel dust on the enchants listed under Jewel upgrades on "
                 "the War machines tab, best for the dust first, following the jobs chosen there. When the next one "
                 "costs more dust than there is, the bot waits for it rather than spending the dust on a lesser "
                 "one. Off: only the 'Enchant now' button on the War machines tab does it."),
    Section("tasks.guardian_training", "Guardian training", [
        _enabled(True),
        Field("guardian_index", "Guardian", "choice", None,
              options=[(None, "Whoever is selected"), (0, "Vermilion"), (1, "Grace"), (2, "Ankaa"), (3, "Azhar")]),
    ]),
    Section("tasks.guardian_switch", "Guardian: Ankaa early in a run", [
        _enabled(True),
        Field("follow_pace", "Keep Ankaa while she keeps up", "bool", True,
              help="Ankaa stays as long as the run climbs as fast with her as it did with your other guardians at "
                   "the same stage in the last runs, and hands over when she is slower or stuck on a stage for 3 "
                   "minutes. So the switch follows her damage, not a fixed stage. Off: the stage below."),
        Field("switch_stage", "Switch away from Ankaa at stage", "int", 1300, min=1, max=100000,
              help="Where Ankaa stops killing the enemies in one hit (used when the option above is off)."),
        Field("late_guardian", "Then use", "choice", "strongest",
              options=[("strongest", "The one with the most damage"), (1, "Vermilion"), (0, "Grace"), (3, "Azhar")]),
    ], help="Ankaa's area attack clears whole waves early in a run. Early in a run the bot makes Ankaa the "
            "active guardian, then (see above) the guardian with the most damage (Magic quarter, Main attributes); "
            "after each switch the new guardian is upgraded to max. Guardians you haven't unlocked (grey portrait) are "
            "never picked; without Ankaa the active guardian is left as it is early in a run. Checked from the "
            "game's data, so it only "
            "opens the Magic quarter when a switch is due."),
    Section("tasks.tavern_beer", "Tavern: beer for game tokens", [_enabled(True)],
            help="Tavern's market, 1500 beer for 5 game tokens, as often as the beer allows. The game's data says "
                 "how much beer there is (it is kept across restarts), so the bot goes only when a trade is possible, "
                 "or when the count hasn't been refreshed for half a day. "
                 "The offers paid with gems are never pressed."),
    Section("tasks.level_xp", "Level experience: measure it per run", [_enabled(True)],
            help="Every 30 minutes, and right after the bot empowers, the bot opens your profile and reads the "
                 "experience bar under your level. The game doesn't send it, so this is the only way to know it. "
                 "Analytics then shows each run's experience gained. Runs without two readings show it as unknown."),
    Section("tasks.scarab_token", "Scarab's game: free Pharaoh's token", [_enabled(True)],
            help="Once a day after the reset: the free Pharaoh's token in the Scarab's game market (Daily deals)."),
    Section("tasks.collection", "Beasts, artifacts and heroes: learn their bonuses", [_enabled(True)],
            help="When the game shows a beast, ancient artifact or hero the bot hasn't read yet (or a new level or "
                 "rarity), it opens it once and reads its name and bonuses, and each bonus's meaning from its "
                 "tooltip. The Analytics tab then shows which heroes they boost. It never presses Upgrade or "
                 "Rarity."),
    Section("tasks.scarab_play", "Scarab's game: play the coins", [_enabled(True)],
            help="Every 3 hours: spin the Scarab's game while there are coins for a spin. The bet per spin is "
                 "left as you set it in the game."),
    Section("tasks.chaos_rift", "Chaos rift: free hits", [_enabled(True)],
            help="Once a day after the reset: the day's free hits on the guild's boss. Rift tokens are never "
                 "spent."),
    Section("tasks.expeditions", "Guild expeditions", [_enabled(True)]),
    Section("tasks.free_pickaxes", "Free pickaxes", [
        _enabled(True),
        Field("pickaxe_claim_threshold", "Claim when at least", "int", 30, min=1, max=30,
              help="30 waits for the maximum."),
    ], help="Needs level 50."),
    Section("tasks.arcane_crystal", "Arcane crystal", [_enabled(True)],
            help="Needs level 50. Every hour: hits the guild's arcane crystal with all your pickaxes (20 per hit)."),
    Section("tasks.firestone_research", "Firestone research", [
        _enabled(True),
        Field("priority", "Research first", "order", [], options=research.kinds(),
              help="Most wanted first, the same for every tree. When one is still locked, the bot researches what "
                   "unlocks it first. Researches not listed follow, left to right."),
    ],
            help="Claims finished research and keeps both slots busy: scrolls each tree and tries the other "
                 "trees when the current one has nothing to research."),
    Section("tasks.alchemist", "Alchemist", [
        _enabled(False),
        Field("resources", "Use", "multi", [],
              options=[(0, "Dragon blood"), (1, "Strange dust"), (2, "Exotic coin")]),
    ], help="Needs level 120. Only starts an experiment you can afford."),
    Section("tasks.oracle_rituals", "Oracle rituals", [_enabled(True)], help="Needs level 200."),
    Section("tasks.quests", "Quests", [_enabled(True)],
            help="Claims finished daily and weekly quests, every hour."),
    Section("tasks.battle_pass", "Battle pass", [_enabled(True)],
            help="Claims every reached battle pass reward (golden and free). It looks after each daily reset, "
                 "when the pass challenges move in the game's data, and otherwise twice a day. Once every milestone "
                 "is claimed it stops looking until the next pass starts."),
    Section("tasks.event_prizes", "Event prizes", [_enabled(True)],
            help="Claims rewards waiting in the mailbox (leaderboard prizes) and finished event challenges."),
    Section("tasks.open_chests", "Open chests", [_enabled(True)],
            help="Every hour opens what is in the bag's Chests tab: gear, jewel and celestial chests, mystery boxes, "
                 "Oracle's gifts and Pharaoh's vaults (all free to open)."),
    Section("tasks.temple", "Temple: new run (prestige)", [
        _enabled(False),
        Field("slowdown", "Empower when the gain slows down", "bool", True,
              help="Once the stage stops climbing, the bot reads the offered gold gain every 15 minutes and empowers "
                   "when the last half hour added less than an average half hour of this run: staying longer would "
                   "make every hour worth less. Off: it empowers as soon as the gain below is reached."),
        Field("min_gain_percent", "Only when gold gain is at least (%)", "float", 50, min=1, max=1e9,
              help="Empowering ends the run. 100% means the next runs earn twice the gold."),
        Field("min_run_hours", "And the run lasted at least (h)", "float", 1, min=0, max=720),
        Field("max_run_hours", "Run at most (h)", "float", 8, min=0.5, max=720,
              help="With the slowdown rule: empower at this length even if the gain still grows (if it is above "
                   "the minimum)."),
    ], help="Off by default: empowering resets your heroes and stage."),
    Section("tasks.auto_upgrade", "Auto upgrade (between tasks)", [
        _enabled(False),
        Field("slots", "Upgrade", "multi", [0, 1, 2, 3, 4, 5, 6],
              options=[(i, f"Card {i + 1}") for i in range(7)],
              help="Cards along the bottom bar, left to right."),
        Field("strategy", "How", "choice", "milestone",
              options=[("milestone", "Cheapest next milestone first"), ("all", "Click every chosen card")],
              help="Milestones multiply a hero's attributes, so reaching them cheapest-first gives the most "
                   "damage per gold."),
        Field("interval_seconds", "Every (s)", "float", 10, min=2, max=600),
        Field("max_minutes_after_empower", "Upgrade max after empowering (min)", "float", 15, min=0, max=240,
              help="Early in a run a hero can take thousands of levels at once: for this long after an "
                   "empowerment every card is bought with \"Upgrade max\". 0 = never."),
    ]),
    Section("tasks.auto_skill", "Auto skill (between tasks)", [
        _enabled(False),
        Field("combo", "Combo", "text", "1", help="Skill buttons to press in order, e.g. 1,2,3 (max 10 steps)."),
    ]),
]


def _get(d: dict, dotted: str) -> dict:
    for part in dotted.split("."):
        d = d.setdefault(part, {})
    return d


def coerce(f: Field, value: Any) -> Any:
    """Turn a value from YAML or the settings page into the field's type, clamped; bad input -> default."""
    try:
        if f.kind == "bool":
            return value if isinstance(value, bool) else str(value).lower() in ("1", "true", "yes", "on")
        if f.kind in ("int", "float"):
            n = int(float(value)) if f.kind == "int" else float(value)
            if f.min is not None:
                n = max(f.min, n)
            if f.max is not None:
                n = min(f.max, n)
            return int(n) if f.kind == "int" else float(n)
        if f.kind == "choice":
            allowed = {str(k): k for k, _ in f.options}
            return allowed.get(str(value), f.default) if value is not None else (
                None if None in allowed.values() else f.default)
        if f.kind in ("multi", "order"):
            allowed = {str(k): k for k, _ in f.options}
            items = value if isinstance(value, list) else str(value).split(",")
            out = []
            for item in items:
                k = allowed.get(str(item).strip())
                if k is not None and k not in out:
                    out.append(k)
            return out
        return "" if value is None else str(value)
    except (TypeError, ValueError, OverflowError):
        return copy.deepcopy(f.default)


def normalise(raw: dict) -> dict:
    """A complete, typed config: every known setting present, unknown sections kept as they are."""
    out = copy.deepcopy(raw) if raw else {}
    for section in SECTIONS:
        target = _get(out, section.key)
        for f in section.fields:
            target[f.key] = coerce(f, target[f.key] if f.key in target else copy.deepcopy(f.default))
    return out


class Settings:
    """Thread-safe access to config.yaml; reloads when the file changes on disk."""

    def __init__(self, path: Path = CONFIG_PATH):
        self.path = path
        self._lock = threading.Lock()          # guards _data
        self._write_lock = threading.RLock()   # serialises file reads/writes (page thread vs bot thread)
        self._mtime = -1.0
        self._data: dict = {}
        self.reload_if_changed()

    def reload_if_changed(self) -> bool:
        """Re-read config.yaml if it changed. A file that doesn't parse (a typo while editing by hand) is
        reported and ignored: the last good settings stay in effect."""
        with self._write_lock:
            mtime = self.path.stat().st_mtime if self.path.exists() else 0.0
            if mtime == self._mtime:
                return False
            try:
                raw = yaml.safe_load(self.path.read_text()) if self.path.exists() else {}
            except yaml.YAMLError as e:
                print(f"[settings] {self.path.name} has an error and was not loaded: {e}")
                self._mtime = mtime
                return False
            with self._lock:
                self._data = normalise(raw if isinstance(raw, dict) else {})
                self._mtime = mtime
            return True

    def snapshot(self) -> dict:
        with self._lock:
            return copy.deepcopy(self._data)

    def section(self, dotted: str) -> dict:
        return _get(self.snapshot(), dotted)

    def update(self, changes: dict) -> dict:
        """Apply {section_key: {field: value}} from the settings page and save the file."""
        with self._write_lock:
            self.reload_if_changed()   # don't overwrite an edit made by hand since the last read
            with self._lock:
                data = copy.deepcopy(self._data)
            return self._apply_and_save(data, changes)

    def _apply_and_save(self, data: dict, changes: dict) -> dict:
        for section in SECTIONS:
            incoming = changes.get(section.key)
            if not isinstance(incoming, dict):
                continue
            target = _get(data, section.key)
            for f in section.fields:
                if f.key in incoming:
                    target[f.key] = coerce(f, incoming[f.key])
        text = "# Firestone web bot settings. Edit here or on the settings page.\n" + \
            yaml.safe_dump(data, sort_keys=False, allow_unicode=True)
        # Write to a temporary file and swap it in, so a reader never sees a half-written file.
        tmp = self.path.with_suffix(".yaml.tmp")
        tmp.write_text(text)
        os.replace(tmp, self.path)
        with self._lock:
            self._data = data
            self._mtime = self.path.stat().st_mtime
        return data
