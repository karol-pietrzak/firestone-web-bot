"""New versions: comparing versions, reading GitHub's answer, a safe download and unpack, the swap script."""

import hashlib
import io
import json
import subprocess
import sys
import zipfile
from pathlib import Path

import pytest

from firebot_web import updater as u


def test_versions():
    assert u.parse("v0.25.2") == (0, 25, 2) and u.parse("0.25.2-3-gabc-dirty") == (0, 25, 2)
    assert u.parse("dev") is None and u.parse("abc1234") is None
    assert u.is_newer("v0.26.0", "v0.25.2") and u.is_newer("v0.25.10", "v0.25.9")
    assert not u.is_newer("v0.25.2", "v0.25.2") and not u.is_newer("v0.25.2", "v0.25.2-3-gabc")
    assert not u.is_newer("v1.0.0", "dev")   # a source checkout without tags is never nagged


class Resp(io.BytesIO):
    def __init__(self, body: bytes, url="https://github.com/x", headers=None):
        super().__init__(body)
        self.headers, self._url = headers or {"Content-Length": str(len(body))}, url

    def geturl(self):
        return self._url

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False


def test_fetch_latest_reads_assets_and_digest(monkeypatch):
    body = {"tag_name": "v0.26.0", "body": "## What's Changed\n* Updates by @x in https://github.com/p/1",
            "html_url": "https://github.com/r/releases/tag/v0.26.0",
            "assets": [{"name": "FirestoneBot-mac.dmg", "browser_download_url": "https://github.com/a.dmg",
                        "size": 3, "digest": "sha256:abc"}]}
    monkeypatch.setattr(u.urllib.request, "urlopen", lambda req, timeout, context=None: Resp(json.dumps(body).encode()))
    info = u.fetch_latest()
    assert info["version"] == "v0.26.0" and info["assets"]["FirestoneBot-mac.dmg"]["sha256"] == "abc"


def test_check_marks_newer_and_missing_asset(monkeypatch):
    monkeypatch.setattr(u, "version", lambda: "v0.25.2")
    up = u.Updater()
    monkeypatch.setattr(u, "fetch_latest", lambda: {"version": "v0.26.0", "notes": "", "url": "x",
                                                    "assets": {}, "published": None})
    view = up.check()
    assert view["available"] and view["latest"] == "v0.26.0" and not view["asset_ready"]
    assert not view["can_install"]   # no way to quit/restart this one (command line)

    def offline():
        raise OSError("no network")
    monkeypatch.setattr(u, "fetch_latest", offline)
    assert "Couldn't reach GitHub" in up.check()["error"]


def test_download_checks_host_and_checksum(monkeypatch, tmp_path):
    data = b"new app"
    monkeypatch.setattr(u.urllib.request, "urlopen", lambda req, timeout, context=None: Resp(data))
    seen = []
    u.download("https://github.com/a.zip", tmp_path / "a.zip", hashlib.sha256(data).hexdigest(),
               lambda d, t: seen.append((d, t)))
    assert (tmp_path / "a.zip").read_bytes() == data and seen[-1] == (len(data), len(data))
    with pytest.raises(ValueError, match="checksum"):
        u.download("https://github.com/a.zip", tmp_path / "b.zip", "0" * 64, lambda d, t: None)
    assert not (tmp_path / "b.zip").exists() and not (tmp_path / "b.zip.part").exists()
    with pytest.raises(ValueError, match="unexpected"):
        u.download("https://evil.example/a.zip", tmp_path / "c.zip", None, lambda d, t: None)
    monkeypatch.setattr(u.urllib.request, "urlopen",
                        lambda req, timeout, context=None: Resp(data, url="https://evil.example/x"))
    with pytest.raises(ValueError, match="redirected"):
        u.download("https://github.com/a.zip", tmp_path / "d.zip", None, lambda d, t: None)


def test_unpack_windows(tmp_path):
    good = tmp_path / "good.zip"
    with zipfile.ZipFile(good, "w") as z:
        z.writestr("Firestone Bot/Firestone Bot.exe", b"exe")
        z.writestr("Firestone Bot/_internal/x.dll", b"dll")
    assert (u.unpack_windows(good, tmp_path / "w") / "_internal" / "x.dll").read_bytes() == b"dll"
    bad = tmp_path / "bad.zip"
    with zipfile.ZipFile(bad, "w") as z:
        z.writestr("../evil.txt", b"x")
    with pytest.raises(ValueError):
        u.unpack_windows(bad, tmp_path / "w2")
    assert not (tmp_path / "evil.txt").exists()


def test_blockers(monkeypatch, tmp_path):
    monkeypatch.setattr(u, "FROZEN", True)
    monkeypatch.setattr(u.sys, "platform", "darwin")
    assert "disk image" in u.install_blocker(Path("/Volumes/Firestone Bot/Firestone Bot.app"))
    assert "temporary copy" in u.install_blocker(Path("/private/var/folders/x/AppTranslocation/y/Firestone Bot.app"))
    app = tmp_path / "Firestone Bot.app"
    app.mkdir()
    assert u.install_blocker(app) is None


@pytest.mark.skipif(sys.platform == "win32", reason="the Mac script")
def test_mac_swap_script_swaps_and_keeps_old_on_failure(monkeypatch, tmp_path):
    monkeypatch.setattr(u, "WORK", tmp_path / "work")
    (tmp_path / "work").mkdir()
    current, new = tmp_path / "apps" / "Firestone Bot.app", tmp_path / "work" / "Firestone Bot.app"
    current.mkdir(parents=True)
    (current / "v").write_text("old")
    new.mkdir()
    (new / "v").write_text("new")
    script, cmd = u.swap_script(new, current, pid=999999)
    assert subprocess.run(["sh", "-n", str(script)]).returncode == 0
    # Run it without "open", "xattr" and the 20 s wait: they are replaced by no-ops.
    text = script.read_text().replace("open ", "true ").replace("sleep 20", "true").replace("xattr ", "true ")
    script.write_text(text)
    subprocess.run(cmd, check=True, timeout=20)
    assert (current / "v").read_text() == "new" and not new.exists()
    assert not current.with_name("Firestone Bot.app (old)").exists()


def test_windows_swap_script_text(monkeypatch, tmp_path):
    monkeypatch.setattr(u, "WORK", tmp_path)
    monkeypatch.setattr(u.sys, "platform", "win32")
    script, cmd = u.swap_script(Path(r"C:\data\new\Firestone Bot"), Path(r"C:\Apps\Firestone Bot"), pid=4242)
    text = script.read_text()
    assert cmd[:2] == ["cmd", "/c"] and 'find " 4242 "' in text and "timeout" not in text
    assert r'move "C:\Apps\Firestone Bot" "C:\Apps\Firestone Bot (old)"' in text
    assert 'start "" "C:\\Apps\\Firestone Bot' in text and 'Firestone Bot.exe"' in text   # (/ off Windows)


def test_updated_note_only_for_this_version(monkeypatch, tmp_path):
    monkeypatch.setattr(u, "UPDATED", tmp_path / "updated.json")
    monkeypatch.setattr(u, "version", lambda: "v0.26.0")
    (tmp_path / "updated.json").write_text(json.dumps({"from": "v0.25.2", "to": "v0.26.0"}))
    assert u.Updater().view()["updated"] == {"from": "v0.25.2", "to": "v0.26.0"}
    monkeypatch.setattr(u, "version", lambda: "v0.25.2")       # the swap failed: still the old one
    assert u.Updater().view()["updated"] is None
    u.dismiss_updated()
    assert not (tmp_path / "updated.json").exists()


def test_install_refused_from_source(monkeypatch):
    up = u.Updater(quit_app=lambda: pytest.fail("must not quit"))
    up._install()
    assert "source code" in up.view()["error"] and not up.view()["installing"]


def test_server_update_endpoints(tmp_path):
    import yaml
    from firebot_web.scheduler import Control
    from firebot_web.settings import Settings
    from firebot_web.ui import server

    cfg = tmp_path / "config.yaml"
    cfg.write_text(yaml.safe_dump({"browser": {"game_url": "u"}}))
    up = u.Updater()
    up.check = lambda: {"checked": True}
    srv = server.start(Settings(cfg), Control(), 0, up)
    base = f"http://127.0.0.1:{srv.server_address[1]}"
    try:
        with u.urllib.request.urlopen(base + "/api/update") as r:
            view = json.load(r)
        assert "current" in view and view["can_install"] is False
        req = u.urllib.request.Request(base + "/api/update/check", data=b"{}", method="POST")
        with u.urllib.request.urlopen(req) as r:
            assert json.load(r) == {"checked": True}
    finally:
        srv.shutdown()
