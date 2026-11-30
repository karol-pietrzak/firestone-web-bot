from firebot_web.net.socket import redact


def test_redact_outgoing_ids_and_logins():
    assert redact(False, "StartMapMission|==|SESSION|==|USER|==|16|-+-|Srv|-+-|914") == \
        "StartMapMission|==|-|==|-|==|16|-+-|Srv|-+-|914"
    assert redact(False, "AuthenticateUser|==|a|==|b|==|TOKEN|-+-|x") == "AuthenticateUser<arguments removed>"
    assert redact(True, '{"Function":"SetUserAuthenticated","Data":["tok"]}') == "<login message removed>"
    assert redact(True, '{"Function":"X","Data":[1]}') == '{"Function":"X","Data":[1]}'
