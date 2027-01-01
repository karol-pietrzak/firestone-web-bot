import json
import urllib.error
import urllib.request

import pytest
import yaml

from firebot_web.scheduler import Control
from firebot_web.settings import Settings
from firebot_web.ui import server


@pytest.fixture
def running(tmp_path):
    cfg = tmp_path / "config.yaml"
    cfg.write_text(yaml.safe_dump({"browser": {"game_url": "u"}}))
    control = Control()
    srv = server.start(Settings(cfg), control, port=0)
    base = f"http://127.0.0.1:{srv.server_address[1]}"
    yield base, control, cfg
    srv.shutdown()


def call(url, data=None, headers=None):
    headers = {"Content-Type": "application/json", **(headers or {})}
    req = urllib.request.Request(url, data=None if data is None else json.dumps(data).encode(),
                                 headers=headers, method="POST" if data is not None else "GET")
    try:
        with urllib.request.urlopen(req) as r:
            return r.status, json.loads(r.read() or b"null") if "json" in r.headers["Content-Type"] else r.read()
    except urllib.error.HTTPError as e:
        return e.code, None


def test_page_schema_status(running):
    base, control, _ = running
    assert call(base + "/")[0] == 200
    code, schema = call(base + "/api/schema")
    assert code == 200 and any(s["key"] == "tasks.map_missions" for s in schema)
    control.say("hello")
    assert "hello" in call(base + "/api/status")[1]["log"][-1]


def test_save_config(running):
    base, _, cfg = running
    code, data = call(base + "/api/config", {"tasks.alchemist": {"enabled": True, "resources": [0, 5]}})
    assert code == 200 and data["tasks"]["alchemist"]["resources"] == [0]
    assert yaml.safe_load(cfg.read_text())["tasks"]["alchemist"]["enabled"] is True


def test_controls(running):
    base, control, _ = running
    call(base + "/api/pause", {})
    assert control.paused
    call(base + "/api/resume", {})
    assert not control.paused
    call(base + "/api/run/map_missions", {})
    assert control.take_run_requests() == {"map_missions"}


def test_rejects_other_websites_and_bad_input(running):
    base, control, _ = running
    assert call(base + "/api/pause", {}, {"Origin": "https://example.com"})[0] == 403
    assert not control.paused
    req = urllib.request.Request(base + "/api/config", data=b"not json", method="POST",
                                 headers={"Content-Type": "application/json"})
    with pytest.raises(urllib.error.HTTPError) as e:
        urllib.request.urlopen(req)
    assert e.value.code == 400
    assert call(base + "/nope")[0] == 404


def test_rejects_dns_rebinding_and_form_posts(running):
    base, control, _ = running
    port = base.rsplit(":", 1)[1]
    # Another website that pointed its own domain at 127.0.0.1: Host is that domain.
    assert call(base + "/api/status", headers={"Host": f"evil.example:{port}"})[0] == 403
    assert call(base + "/api/pause", {}, {"Host": f"evil.example:{port}",
                                          "Origin": f"http://evil.example:{port}"})[0] == 403
    assert not control.paused
    # A plain HTML form post can't send JSON.
    assert call(base + "/api/config", {"bot": {}}, {"Content-Type": "text/plain"})[0] == 415
    assert call(base + "/api/status", headers={"Host": f"localhost:{port}"})[0] == 200


def test_upgrade_one_item(running):
    base, control, _ = running
    order = {"kind": "jewels", "hero": 5, "slot": 0, "from": 6}
    assert call(base + "/api/upgrade", order)[0] == 200 and control.upgrades == [order]
    for bad in ({**order, "kind": "gold"}, {**order, "slot": 9}, {"kind": "jewels"}, {**order, "hero": "x"}, []):
        assert call(base + "/api/upgrade", bad)[0] == 400
    assert control.upgrades == [order]
