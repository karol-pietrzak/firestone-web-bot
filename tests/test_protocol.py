from firebot_web.net.socket import redact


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
