"""Special map missions (an event's, "M": 1): counted when they appear, are taken and are missed."""

import time

from firebot_web.analytics import specials
from firebot_web.analytics.specials import SpecialLog
from firebot_web.net.protocol import Message
from firebot_web.net.socket import MapState


def listed(*missions, name="ReloadMapMissionsReply"):
    return Message(time.time(), True, name, data=[{"currentMissions": [
        {"T": t, "Q": 0, "D": d, **({"M": 1} if special else {})} for t, d, special in missions]}])


def test_specials_counted_from_the_servers_own_lists(tmp_path):
    log = SpecialLog(tmp_path / "s.jsonl", tmp_path / "e.json")
    state = MapState(path=tmp_path / "speed.json", specials=log)
    state.on_message(listed((25, 12528, False), (64, 285, True)))         # pushed by the server (2026-12-23)
    assert state.idle == {25: 12528, 64: 285} and set(state.special) == {64}
    state.bot_acting = False
    state.on_message(Message(time.time(), True, "DoMapMissionSpeedUpReply", data=[64, {"rewards": []}]))
    assert 64 not in state.idle and state.special == {}
    state.on_message(listed((25, 12528, False), (70, 285, True), name="LoadMapMissionsReply"))
    state.bot_acting = True
    state.on_message(Message(time.time(), True, "StartMapMissionReply", data=[70]))
    state.on_message(listed((25, 12528, False), (71, 285, True)))
    state.on_message(listed((25, 12528, False)))                           # gone untaken
    s = specials.summary(log, since=0)
    assert (s["seen"], s["by_bot"], s["by_you"], s["missed"]) == (3, 1, 1, 1)


def test_a_mission_listed_again_after_a_restart_counts_once(tmp_path):
    log = SpecialLog(tmp_path / "s.jsonl", tmp_path / "e.json")
    MapState(path=tmp_path / "speed.json", specials=log).on_message(listed((64, 285, True)))
    MapState(path=tmp_path / "speed.json", specials=log).on_message(listed((64, 285, True)))
    assert specials.summary(log, since=0)["seen"] == 1


def test_the_event_window_comes_from_the_mini_event_with_special_missions(tmp_path):
    now = time.time()
    data = [{"events": [{"c": 5, "s": now + 1800, "e": now + 86400}, {"c": 6, "s": now + 9e5, "e": now + 1e6}]},
            False, {"miniChallenges": []}, {"effects": [{"ID": "MysteryBoxMission", "free": 1, "paid": 4}]}]
    assert specials.event_window(data) == (now + 1800, now + 86400)    # starts within the hour: on already
    assert specials.event_window(data[:3]) is None                       # no special missions in it
    log = SpecialLog(tmp_path / "s.jsonl", tmp_path / "e.json")
    state = MapState(path=tmp_path / "speed.json", specials=log)
    state.on_message(Message(now, True, "GetMiniEventReply", data=data))
    assert log.event_on() and not log.event_on(now + 2 * 86400)
