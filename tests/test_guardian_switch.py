"""Active guardian by stage: Ankaa early in a run, the hardest hitter later (Magic quarter seen 2026-12-09)."""

from pathlib import Path
from types import SimpleNamespace

import cv2
import pytest

from firebot_web.net.socket import run_guardian
from firebot_web.tasks import guardian_switch as gs
from firebot_web.tasks.guardian_switch import ANKAA, GuardianSwitch
from firebot_web.vision import vision as v

GRACE = cv2.imread(str(Path(__file__).parent / "fixtures" / "magic_grace.png"))
# Evolution 5: a wider panel with Biography inside it, everything moved (the bot couldn't read it, 2026-12-09)
GRACE_WIDE = cv2.imread(str(Path(__file__).parent / "fixtures" / "magic_grace_wide.png"))


@pytest.fixture(autouse=True)
def _no_real_locked_file(monkeypatch, tmp_path):
    monkeypatch.setattr(gs, "LOCKED_FILE", tmp_path / "guardians.json")
    monkeypatch.setattr(gs, "LEFT_FILE", tmp_path / "guardian_run.json")


def test_active_guardian_from_own_saves_only():
    save = 'UpdateCharacter|==|-|==|-|==|False|==|["MainBattle!--!{\\"curStage\\":1290,\\"curGuardian\\":2}"]'
    assert run_guardian(save) == 2
    load = '{"Function":"CharacterReplies","SubFunction":"CharacterLoad","Data":[{"curGuardian":0}]}'
    assert run_guardian(load) == 0
    assert run_guardian('{"Function":"InspectReplies","Data":[{"curGuardian":1}]}') is None


def test_magic_quarter_reading():
    assert not gs.shown_is_active(GRACE) and not gs.shown_is_active(GRACE_WIDE)
    assert abs(gs.read_damage(GRACE) - 165.4786) < 0.001          # 3.01e165
    assert abs(gs.read_damage(GRACE_WIDE) - 264.6314) < 0.001     # 4.28e264
    assert v.is_green(GRACE, gs.SET_ACTIVE) and v.is_green(GRACE_WIDE, gs.SET_ACTIVE)


def _game(stage, active, empowered=1.0):
    return SimpleNamespace(socket=SimpleNamespace(stage=stage, guardian=active, last_empowerment=empowered))


def test_when_a_switch_is_needed():
    task = GuardianSwitch({"follow_pace": False, "switch_stage": 1300, "late_guardian": "strongest"})
    assert task.needed(_game(50, 0)) and not task.needed(_game(50, ANKAA))
    assert task.needed(_game(1300, ANKAA)) and not task.needed(_game(1400, 0)) and not task.needed(_game(1400, 1))
    assert not task.needed(_game(None, 0)) and not task.needed(_game(50, None))
    fixed = GuardianSwitch({"follow_pace": False, "switch_stage": 1300, "late_guardian": 1})
    assert fixed.needed(_game(1400, 0)) and not fixed.needed(_game(1400, 1))


class FakeGame:
    """The Magic quarter; every guardian shows Grace's screen, with the damage given per guardian."""

    def __init__(self, stage, active, damage):
        self.socket = SimpleNamespace(stage=stage, guardian=active, last_empowerment=1.0)
        self.damage, self.clicks, self.said, self.shots = damage, [], [], []
        self.shown, self.active = None, active
        self.say = self.said.append
        import tempfile
        self.tmp = tempfile.mkdtemp()

    def go(self, target):
        assert target == "magic_quarter"

    def home(self):
        pass

    def click(self, point, wait=None):
        self.clicks.append(point)
        for code, at in gs.PORTRAITS.items():
            if at == point:
                self.shown = code
        if point == (266, 515):                       # Set active
            self.active = self.shown

    def shot(self):
        return GRACE

    def back_to(self, screen):
        return True

    def save_shot(self, label, img=None):
        self.shots.append(label)
        return label


def _patch(monkeypatch, game, gold=True):
    monkeypatch.setattr(gs, "LOCKED_FILE", Path(game.tmp) / "guardians.json")
    monkeypatch.setattr(gs, "locked_guardians", lambda img: set())
    monkeypatch.setattr(gs, "shown_is_active", lambda img: game.shown == game.active)
    monkeypatch.setattr(gs, "read_damage", lambda img: game.damage.get(game.shown))
    modes = []
    monkeypatch.setattr(gs, "upgrade_mode", lambda img: "milestone")
    monkeypatch.setattr(gs, "ensure_mode", lambda g, mode: modes.append(mode) or True)
    monkeypatch.setattr(gs, "card_affordable", lambda img, card: gold)
    return modes


def test_switches_to_the_strongest_and_upgrades_it_to_max(monkeypatch):
    game = FakeGame(1350, ANKAA, {gs.VERMILION: 160.0, gs.GRACE: 165.5, gs.AZHAR: None})
    modes = _patch(monkeypatch, game)
    GuardianSwitch({"follow_pace": False, "switch_stage": 1300}).run(game)
    assert game.active == gs.GRACE == 0 and game.socket.guardian == 0
    assert modes == ["max", "milestone"]              # upgrade max, then the mode it was in
    assert game.clicks[-1] == (910, 659)               # the guardian's card
    assert game.said == ["[guardian] stage 1350: Grace is now the active guardian (the most damage; damage "
                         "Grace 3.2e165, Vermilion 1.0e160); upgraded to max"]


def test_back_to_ankaa_in_a_new_run(monkeypatch):
    game = FakeGame(12, 0, {})
    _patch(monkeypatch, game, gold=False)
    GuardianSwitch({"follow_pace": False, "switch_stage": 1300}).run(game)
    assert game.active == ANKAA
    assert game.said[0].startswith("[guardian] stage 12: Ankaa is now the active guardian (Ankaa's area attack)")
    assert game.said[0].endswith("not enough gold to upgrade it")


def test_gives_up_for_the_run_when_ankaa_cannot_be_chosen(monkeypatch):
    game = FakeGame(12, 0, {})
    _patch(monkeypatch, game)
    game.back_to = lambda screen: True
    monkeypatch.setattr(GuardianSwitch, "_show", lambda self, g, code: None)
    task = GuardianSwitch({"follow_pace": False, "switch_stage": 1300})
    task.run(game)
    assert game.shots == ["guardian"] and not task.needed(game)
    game.socket.last_empowerment = 2.0                 # a new run: tries again
    assert task.needed(game)


AZHAR_LOCKED = cv2.imread(str(Path(__file__).parent / "fixtures" / "magic_azhar_locked.png"))


def test_locked_portraits_are_grey():
    assert gs.locked_guardians(AZHAR_LOCKED) == {gs.AZHAR}           # 2026-12-11: three guardians, no Azhar
    assert gs.locked_guardians(GRACE) == {ANKAA, gs.AZHAR}           # 2026-12-09, before Ankaa
    assert gs.locked_guardians(GRACE_WIDE) == {gs.AZHAR}


def test_without_ankaa_no_trip_and_the_strongest_skips_locked(monkeypatch, tmp_path):
    monkeypatch.setattr(gs, "LOCKED_FILE", tmp_path / "guardians.json")
    task = GuardianSwitch({"follow_pace": False, "switch_stage": 1300, "late_guardian": "strongest"})
    assert task.needed(_game(50, 0))                                 # nothing known yet: go and look
    game = FakeGame(50, 0, {gs.VERMILION: 160.0, gs.GRACE: 165.5})
    _patch(monkeypatch, game)
    monkeypatch.setattr(gs, "locked_guardians", lambda img: {ANKAA, gs.AZHAR})
    task.run(game)
    assert game.active == 0 and not game.said and game.clicks == []   # Ankaa locked: Grace stays, no clicks
    assert not task.needed(_game(50, 0))                             # remembered: no more trips
    fixed = GuardianSwitch({"follow_pace": False, "switch_stage": 1300, "late_guardian": gs.AZHAR})
    assert not fixed.needed(_game(1400, 0))                          # Azhar locked: not wanted either

    game = FakeGame(1350, ANKAA, {gs.VERMILION: 160.0, gs.GRACE: 150.0, gs.AZHAR: 999.0})
    _patch(monkeypatch, game)
    monkeypatch.setattr(gs, "locked_guardians", lambda img: {gs.AZHAR})
    task.run(game)
    assert game.active == gs.VERMILION and gs.PORTRAITS[gs.AZHAR] not in game.clicks


# --- following Ankaa's pace (2026-12-17: she kept up with the late guardians to ~1930, the fixed switch was 1550)

from firebot_web.analytics.stage_pace import StagePace


def _pace(tmp_path, late_seconds=7.0, ankaa_seconds=5.7, run=1.0, now=100_000.0):
    """Late guardians learned at stages 1500-2100 in an earlier run; this run climbed with Ankaa to `now`."""
    pace = StagePace(tmp_path / "pace.json")
    t, stage = 10_000.0, 1500
    while stage < 2100:
        pace.add(t, stage, gs.GRACE, 0.5)
        t, stage = t + 10 * late_seconds, stage + 10
    t, stage = now - 600, 1700
    while t <= now:
        pace.add(t, stage, ANKAA, run)
        t, stage = t + 10 * ankaa_seconds, stage + 10
    return pace, stage - 10


def _follow_game(pace, stage, active=ANKAA, run=1.0, since=None):
    import time
    socket = SimpleNamespace(stage=stage, guardian=active, last_empowerment=run, pace=pace,
                             stage_since=time.time() if since is None else since)
    return SimpleNamespace(socket=socket)


def test_ankaa_stays_while_she_climbs_as_fast(monkeypatch, tmp_path):
    monkeypatch.setattr(gs.time, "time", lambda: 100_000.0)
    pace, stage = _pace(tmp_path)
    assert not GuardianSwitch({}).needed(_follow_game(pace, stage, since=99_990.0))


def test_ankaa_hands_over_when_slower_or_stuck(monkeypatch, tmp_path):
    monkeypatch.setattr(gs.time, "time", lambda: 100_000.0)
    pace, stage = _pace(tmp_path, ankaa_seconds=9.0)
    task = GuardianSwitch({})
    game = _follow_game(pace, stage, since=99_990.0)
    assert task.needed(game) and "with her" in task.ankaa_done(game)
    fast, stage = _pace(tmp_path, ankaa_seconds=5.0)
    stuck = _follow_game(fast, stage, since=100_000.0 - 200)
    assert task.needed(stuck) and task.ankaa_done(stuck).startswith("stuck on stage")


def test_ankaa_stays_where_nothing_was_learned(monkeypatch, tmp_path):
    monkeypatch.setattr(gs.time, "time", lambda: 100_000.0)
    pace = StagePace(tmp_path / "pace.json")
    assert not GuardianSwitch({}).needed(_follow_game(pace, 900, since=99_990.0))
    # early in a run without her: back to Ankaa
    assert GuardianSwitch({}).needed(_follow_game(pace, 40, active=gs.GRACE))


def test_no_way_back_to_ankaa_in_the_run_she_left(monkeypatch, tmp_path):
    monkeypatch.setattr(gs.time, "time", lambda: 100_000.0)
    pace, _ = _pace(tmp_path)
    task = GuardianSwitch({})
    task._remember_left(1.0)
    assert not task.needed(_follow_game(pace, 1800, active=gs.GRACE, run=1.0))
    assert not task.needed(_follow_game(StagePace(tmp_path / "x.json"), 900, active=gs.GRACE, run=1.0))
    assert task.needed(_follow_game(pace, 30, active=gs.GRACE, run=2.0))      # a new run: Ankaa again


def test_pace_learns_only_the_late_guardians_and_skips_offline_jumps(tmp_path):
    pace = StagePace(tmp_path / "pace.json")
    pace.add(0, 1500, ANKAA, 1.0)
    pace.add(60, 1510, ANKAA, 1.0)
    assert pace.late_seconds_per_stage(1500) is None
    pace.add(100, 1600, gs.GRACE, 2.0)
    pace.add(120, 1680, gs.GRACE, 2.0)            # 80 stages in 20 s: offline progress after a reload
    pace.add(190, 1690, gs.GRACE, 2.0)
    pace.add(260, 1700, gs.GRACE, 2.0)
    assert pace.late_seconds_per_stage(1690) == pytest.approx(7.0)
