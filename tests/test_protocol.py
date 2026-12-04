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
