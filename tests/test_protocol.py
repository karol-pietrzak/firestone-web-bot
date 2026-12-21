from firebot_web.net.socket import redact
from firebot_web.net.protocol import parse_incoming, parse_outgoing


def test_redact_outgoing_ids_and_logins():
    assert redact(False, "StartMapMission|==|SESSION|==|USER|==|16|-+-|Srv|-+-|914") == \
        "StartMapMission|==|-|==|-|==|16|-+-|Srv|-+-|914"
    assert redact(False, "AuthenticateUser|==|a|==|b|==|TOKEN|-+-|x") == "AuthenticateUser<arguments removed>"
    assert redact(True, '{"Function":"SetUserAuthenticated","Data":["tok"]}') == "<login message removed>"
    assert redact(True, '{"Function":"X","Data":[1]}') == '{"Function":"X","Data":[1]}'


def test_visual_level_from_raw_messages():
    from firebot_web.net.socket import visual_level

    incoming = '{"Function":"CharacterLoad","Data":["{\\"version\\":914,\\"visualLevel\\":233}"]}'
    outgoing = 'UpdateCharacter|==|-|==|-|==|False|==|["Misc!--!{\\"visualLevel\\":244,\\"x\\":1}"]|-+-|S|-+-|914'
    assert visual_level(incoming) == 233
    assert visual_level(outgoing) == 244
    assert visual_level('{"Function":"Other","Data":[1]}') is None


def test_run_stage_only_from_own_save():
    from firebot_web.net.socket import run_stage

    own = 'UpdateCharacter|==|-|==|-|==|False|==|["Run!--!{\\"curStage\\":1037,\\"curWave\\":4}"]'
    assert run_stage(own) == 1037
    assert run_stage('{"Function":"InspectUserReply","Data":["{\\"curStage\\":25}"]}') is None
    login = '{"Function":"CharacterReplies","SubFunction":"CharacterLoad","Data":["{\\"curStage\\":826}"]}'
    assert run_stage(login) == 826


def test_stage_from_saved_snapshot():
    from firebot_web.net.socket import stage_in_data

    assert stage_in_data(["{\"maxStage\":1141,\"curStage\":1038}"]) == 1038
    assert stage_in_data(None) is None


def test_map_state_tracks_waiting_missions():
    from firebot_web.net.socket import MapState

    state = MapState()
    assert state.idle is None
    listing = ('{"Function":"MapMissionsReplies","SubFunction":"LoadMapMissionsReply","Data":["{\\"currentMissions\\":'
               '[{\\"T\\":20,\\"Q\\":0,\\"D\\":1890},{\\"T\\":44,\\"Q\\":0,\\"D\\":5832}],\\"runningMissions\\":[]}",1]}')
    state.on_message(parse_incoming(1.0, listing))
    assert state.idle == {20: 1890, 44: 5832}
    state.on_message(parse_incoming(2.0, '{"Function":"MapMissionsReplies","SubFunction":"StartMapMissionReply","Data":[44]}'))
    assert state.idle == {20: 1890}
    state.on_message(parse_outgoing(3.0, "StartMapMission|==|-|==|-|==|20|-+-|S|-+-|915"))   # only replies count
    assert state.idle == {20: 1890}


def test_redact_email():
    msg = '{"Data":["{\\"ss\\":1,\\"email\\":\\"someone.x90@example.com\\"}"],"Function":"SettingsReplies"}'
    assert "example.com" not in redact(True, msg) and "<email removed>" in redact(True, msg)


def test_map_state_end_times(tmp_path):
    from firebot_web.net.socket import MapState

    state = MapState(path=tmp_path / "speed.json")
    listing = ('{"Function":"MapMissionsReplies","SubFunction":"LoadMapMissionsReply","Data":["{\\"currentMissions\\":'
               '[{\\"T\\":20,\\"D\\":1800}],\\"runningMissions\\":[{\\"T\\":32,\\"D\\":600,\\"TS\\":1000}]}",1]}')
    state.on_message(parse_incoming(5.0, listing))
    assert state.ends == {32: 1600.0}
    state.on_message(parse_incoming(2000.0, '{"Function":"MapMissionsReplies","SubFunction":"StartMapMissionReply","Data":[20]}'))
    assert state.ends == {32: 1600.0, 20: 3800.0} and state.idle == {}
    state.on_message(parse_incoming(2001.0, '{"Function":"MapMissionsReplies","SubFunction":"CompleteMapMissionReply","Data":[32,"{}"]}'))
    assert state.ends == {20: 3800.0}
    state.on_message(parse_incoming(2002.0, '{"Function":"MapMissionsReplies","SubFunction":"StartMapMissionReply","Data":[99]}'))
    assert state.ends is None            # unknown duration: back to the screen


def test_map_state_learns_the_mission_time_bonus(tmp_path):
    """Seen 2026-12-08: the server listed mission 50 at 1710 s, its timer showed 17:33 (1053 s)."""
    from firebot_web.net.socket import MapState

    state = MapState(path=tmp_path / "speed.json")
    state.on_message(parse_incoming(5.0, '{"Function":"MapMissionsReplies","SubFunction":"LoadMapMissionsReply",'
                                         '"Data":["{\\"currentMissions\\":[{\\"T\\":50,\\"D\\":1710}],'
                                         '\\"runningMissions\\":[{\\"T\\":8,\\"D\\":16271,\\"TS\\":0}]}",1]}'))
    state.on_message(parse_incoming(100.0, '{"Function":"MapMissionsReplies","SubFunction":"StartMapMissionReply","Data":[50]}'))
    state.learn_speed(50, 1053)
    assert abs(state.ends[50] - 1153) < 1 and abs(state.ends[8] - 10016) < 10    # 2:46:56 shown for mission 8
    state.learn_speed(50, 30)                                                     # a misread timer is ignored
    assert abs(state.speed - 0.6158) < 0.001
    assert abs(MapState(path=tmp_path / "speed.json").speed - 0.6158) < 0.001      # kept across restarts


def test_warfront_daily_missions_done_today():
    from datetime import datetime, timezone

    from firebot_web.net.protocol import parse_incoming, parse_outgoing
    from firebot_web.net.socket import WarfrontState, last_daily_reset

    before = datetime(2026, 12, 6, 8, 59, tzinfo=timezone.utc).timestamp()   # 09:59 in Poland
    after = datetime(2026, 12, 6, 9, 5, tzinfo=timezone.utc).timestamp()
    assert last_daily_reset(after) == datetime(2026, 12, 6, 9, tzinfo=timezone.utc).timestamp()
    assert last_daily_reset(before) == datetime(2026, 12, 5, 9, tzinfo=timezone.utc).timestamp()

    def load(t, ids):
        import json
        data = ["{}", "{}", "1", json.dumps({"missionIds": ids}), "1", "0", "True"]
        return parse_incoming(t, json.dumps({"Function": "WarfrontReplies", "SubFunction": "LoadWarfrontReply",
                                             "Data": data}))

    w = WarfrontState()
    assert w.done_today(after) is None
    w.on_message(load(before, ["LM0", "LM1", "LM2", "LM3", "LM4"]))
    assert len(w.done_today(before)) == 5
    assert w.done_today(after) is None           # listed before today's reset: not known for today
    w.on_message(load(after, []))
    assert w.done_today(after + 1) == set()
    w.on_message(parse_outgoing(after + 10, "StartNonCampaignBattle|==|s|==|u|==|LM4|-+-|S|-+-|915"))
    w.on_message(parse_incoming(after + 11, '{"Function":"WarfrontReplies","SubFunction":"StartCampaignBattleReply","Data":[]}'))
    assert w.done_today(after + 20) == {"LM4"}


def test_daily_claims_from_server_replies():
    import json
    import time

    from firebot_web.net.protocol import parse_incoming
    from firebot_web.net.socket import DailyClaims, last_daily_reset

    now = time.time()
    reset = last_daily_reset(now)
    daily = DailyClaims()
    assert not daily.waiting("oracle_gift", now)          # unknown: nothing to claim yet

    def reply(sub, data):
        return parse_incoming(now, json.dumps({"Function": "X", "SubFunction": sub, "Data": data}))

    # The Oracle's data, as the game loads it: the gift's claim time is the fourth item.
    daily.on_message(reply("LoadOracleReply", ['{"currentMissions":[]}', reset + 50, '{"blessings":[1]}',
                                               reset - 3600, 125]))
    assert daily.oracle_gift == reset - 3600 and daily.waiting("oracle_gift", now)
    daily.on_message(reply("OraclesGiftDailyClaimReply", [reset + 60]))
    assert not daily.waiting("oracle_gift", now)
    daily.on_message(reply("MysteryBoxDailyClaimReply", [reset - 10]))
    assert daily.waiting("mystery_box", now)


def test_map_state_marks_new_missions_fresh():
    from firebot_web.net.socket import MapState

    def listing(ids):
        missions = ",".join('{\\"T\\":%d,\\"Q\\":0,\\"D\\":1800}' % i for i in ids)
        return parse_incoming(1.0, '{"Function":"MapMissionsReplies","SubFunction":"LoadMapMissionsReply","Data":'
                                   '["{\\"currentMissions\\":[' + missions + '],\\"runningMissions\\":[]}",1]}')

    state = MapState()
    state.on_message(listing([20, 44]))
    assert state.fresh                # the first list after starting: may be a refresh the game kept running into
    state.fresh = False
    state.on_message(listing([20]))
    assert not state.fresh            # one started elsewhere: nothing new
    state.on_message(listing([]))
    state.on_message(listing([3, 7]))
    assert state.fresh                # the 6-hourly refresh


def test_event_currency_poll_is_not_the_player():
    """The game asks for the event currency every few minutes by itself: that must not hold the bot."""
    from firebot_web.net.socket import AUTOMATIC_COMMANDS

    assert "AskForEventCurrency" in AUTOMATIC_COMMANDS
