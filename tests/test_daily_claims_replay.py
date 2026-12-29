"""After a restart of the bot, when the free daily gifts were last claimed comes from the message logs."""

import json
import time
from datetime import date

from firebot_web.net.socket import DailyClaims, last_daily_reset


def _reply(t, function, sub, data):
    return {"t": t, "dir": "in", "data": json.dumps({"Function": function, "SubFunction": sub, "Data": data})}


def test_oracle_gift_waiting_after_restart(tmp_path):
    now = time.time()
    before_reset = last_daily_reset(now) - 3600
    rows = [_reply(before_reset, "OracleReplies", "OraclesGiftDailyClaimReply", [before_reset]),
            _reply(now - 60, "ScarabGameReplies", "LoadScarabGameReply",
                   [json.dumps({"dailyFreePharaohTokenAvailable": True})])]
    with (tmp_path / f"ws-{date.today().isoformat()}.jsonl").open("w") as f:
        for r in rows:
            f.write(json.dumps(r) + "\n")
    d = DailyClaims()
    d.replay(tmp_path)
    assert d.oracle_gift == before_reset
    assert d.waiting("oracle_gift", now)
    assert d.scarab_token is True
    assert d.mystery_box is None


def test_no_logs_knows_nothing(tmp_path):
    d = DailyClaims()
    d.replay(tmp_path / "missing")
    assert d.oracle_gift is None and not d.waiting("oracle_gift", time.time())
