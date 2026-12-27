"""Timers and facts from the server's own messages (2026-12-11 formats), and the tasks that use them to skip trips."""

import time
from datetime import datetime, timedelta
from types import SimpleNamespace

from firebot_web.net.protocol import parse_incoming
from firebot_web.net.socket import TimerState
from firebot_web.tasks import guardian_switch as gs
from firebot_web.tasks.more import FirestoneResearch
from firebot_web.tasks.temple import Temple


def feed(state, t, text):
    state.on_message(parse_incoming(t, text))


def test_timer_state_from_server_messages():
    st = TimerState()
    now = 1_796_997_000.0
    feed(st, now, '{"Function":"AskServerTimeReply","Data":[1796997010,"false",""]}')
    assert st.offset == 10
    feed(st, now, '{"Function":"GuardiansReplies","SubFunction":"SetGuardiansReply","Data":["{\\"list\\":['
                  '{\\"code\\":0,\\"unlocked\\":true},{\\"code\\":1,\\"unlocked\\":true},'
                  '{\\"code\\":2,\\"unlocked\\":true}]}",3,"[]"]}')
    assert st.guardians == {0, 1, 2}
    feed(st, now, '{"Function":"LibraryReplies","SubFunction":"LoadFirestoneResearchReply","Data":['
                  '"{\\"firestoneResearches\\":[20,50]}","{\\"firestoneResearchesSlots\\":[{\\"c\\":23,\\"t\\":1796998010},'
                  '{\\"c\\":-1,\\"t\\":0}]}",1,69,2,false]}')
    assert st.research == {0: 1796998000.0}       # the slot's START, server time minus the 10 s offset
    assert (st.research_tree, st.research_levels) == (1, [20, 50])
    feed(st, now, '{"Function":"LibraryReplies","SubFunction":"StartFirestoneResearchReply","Data":[1,6,1796999010,1796999010]}')
    assert st.research == {0: 1796998000.0, 1: 1796999000.0}
    feed(st, now, '{"Function":"LibraryReplies","SubFunction":"CompleteFirestoneResearchReply","Data":[0,1,false]}')
    assert st.research == {1: 1796999000.0}
    assert st.research_gains == {23: 1} and st.research_kinds == {1: 6}   # slot 0 ran kind 23 (from the list)
    feed(st, now, '{"Function":"BuyPremiumProductReplies","SubFunction":"DoFirestoneResearchSpeedUpReply","Data":[1,1,false]}')
    assert st.research_gains == {23: 1, 6: 1} and st.research_kinds == {}
    feed(st, now, '{"Function":"AlchemistReplies","SubFunction":"LoadAlchemistReply","Data":['
                  '"{\\"alchemyExperiments\\":[10]}","{\\"alchemyExperimentSlots\\":[{\\"c\\":13,\\"t\\":1796997145},'
                  '{\\"c\\":-1,\\"t\\":0},{\\"c\\":-1,\\"t\\":0}]}",0,62,false]}')
    assert st.alchemy == {0: 1796997135.0}
    feed(st, now, '{"Function":"BuyPremiumProductReplies","SubFunction":"DoExperimentSpeedUpReply","Data":[0]}')
    assert st.alchemy == {}


class NoTrip:
    """A game whose screens must not be opened."""

    def __init__(self, **timers):
        self.socket = SimpleNamespace(timers=SimpleNamespace(**{"research": None, "alchemy": None, "guardians": None,
                                                                **timers}),
                                      last_empowerment=None)

    def go(self, screen):
        raise AssertionError(f"opened {screen}")


def test_research_comes_back_soon_when_a_running_slot_cannot_be_read(monkeypatch):
    """2026-12-11: one slot's timer didn't read near its end; the bot waited for the other slot (2 hours)."""
    import numpy as np
    from firebot_web.tasks import more

    class G:
        def go(self, s): pass
        def shot(self): return np.zeros((720, 1280, 3), np.uint8)
    reads = iter([None, timedelta(hours=2)])
    monkeypatch.setattr(more, "click_green", lambda *a, **k: 0)
    monkeypatch.setattr(more.v, "read_duration", lambda img, rect: next(reads))
    monkeypatch.setattr(more.v, "has", lambda img, name: False)          # no empty slot
    monkeypatch.setattr(more.v, "recognise", lambda img: "library")
    monkeypatch.setattr(more.v, "is_free_speedup", lambda img, rect: False)
    nxt = FirestoneResearch({"free_speedup_seconds": 170}).run(G())
    assert abs((nxt - datetime.now()) - timedelta(minutes=5)) < timedelta(seconds=5)


def test_research_free_button_check_rejects_the_gem_one():
    import cv2
    from pathlib import Path
    from firebot_web.vision import vision as v
    img = cv2.imread(str(Path(__file__).parent / "fixtures" / "research_tree2.png"))   # Speed up, 55 gems
    assert not any(v.is_free_speedup(img, r) for r in FirestoneResearch.SPEEDUPS)


def test_temple_waits_for_the_minimum_run_without_a_trip():
    game = NoTrip()
    game.socket.last_empowerment = time.time() - 3600                          # an hour into the run
    nxt = Temple({"min_run_hours": 3.5}).run(game)
    assert abs((nxt - datetime.now()) - timedelta(hours=2.5, minutes=1)) < timedelta(seconds=5)


def test_owned_guardians_from_data():
    game = NoTrip(guardians={0, 1, 2})
    assert gs.known_locked(game) == {gs.AZHAR}
    task = gs.GuardianSwitch({"switch_stage": 1300, "late_guardian": gs.AZHAR})
    game.socket.stage, game.socket.guardian = 1400, 0
    assert not task.needed(game)                                               # Azhar not owned: left alone


def test_research_levels_come_back_after_a_restart(tmp_path):
    # 2026-12-27: the bot restarted at 12:42; the game's last list was from 10:15, and two levels finished since.
    import json as _json
    from datetime import date
    rows = [(100.0, '{"Function":"LibraryReplies","SubFunction":"LoadFirestoneResearchReply","Data":['
                    '"{\\"firestoneResearches\\":[20,25,14]}","{\\"firestoneResearchesSlots\\":[{\\"c\\":4,\\"t\\":90},'
                    '{\\"c\\":16,\\"t\\":95}]}",2,69,2,false]}'),
            (200.0, '{"Function":"LibraryReplies","SubFunction":"CompleteFirestoneResearchReply","Data":[0,1,false]}'),
            (300.0, '{"Function":"BuyPremiumProductReplies","SubFunction":"DoFirestoneResearchSpeedUpReply","Data":[1,1,false]}')]
    with (tmp_path / f"ws-{date.today().isoformat()}.jsonl").open("w") as f:
        for t, text in rows:
            f.write(_json.dumps({"t": t, "dir": "in", "data": text}) + "\n")
        f.write(_json.dumps({"t": 400.0, "dir": "out", "data": "StartFirestoneResearch|==|-|==|-|==|2|==|4|==|21"}) + "\n")
    st = TimerState(tmp_path)
    assert (st.research_tree, st.research_levels, st.research_gains) == (2, [20, 25, 14], {4: 1, 16: 1})
