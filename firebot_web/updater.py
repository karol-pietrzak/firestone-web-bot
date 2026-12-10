"""New versions: ask GitHub for the latest release, and in the packaged app install it on request.

Checking sends one anonymous request to GitHub's public API (no account, nothing about the user). Installing:
1. download the release's file for this computer (FirestoneBot-mac.dmg / FirestoneBot-windows.zip) into the
   data folder and check it against the SHA-256 GitHub lists for it;
2. unpack the new app next to it (Mac: from the disk image, Windows: from the zip);
3. start a small script that waits for this app to quit, puts the new app where the old one is (the old one
   is kept as "... (old)" until the new one starts), and opens it;
4. quit. Settings, logs and the game's data are in the data folder and stay as they are.
"""

from __future__ import annotations

import hashlib
import json
import logging
import os
import re
import shutil
import ssl
import subprocess
import sys
import threading
import time
import urllib.request
import zipfile
from pathlib import Path
from typing import Callable

from firebot_web.config import FROZEN, ROOT
from firebot_web.version import version

REPO = "karol-pietrzak/firestone-web-bot"
LATEST = f"https://api.github.com/repos/{REPO}/releases/latest"
RELEASES = f"https://github.com/{REPO}/releases"
ASSET = {"darwin": "FirestoneBot-mac.dmg", "win32": "FirestoneBot-windows.zip"}
DOWNLOAD_HOSTS = ("https://github.com/", "https://objects.githubusercontent.com/",
                  "https://release-assets.githubusercontent.com/")
CHECK_EVERY = 6 * 3600
FIRST_CHECK = 60                     # after the app starts
WORK = ROOT / "data" / "update"
UPDATED = ROOT / "data" / "updated.json"   # {from, to}: written before restarting, read by the new app
AGENT = "FirestoneBot-updater"
log = logging.getLogger(__name__)


def _tls() -> ssl.SSLContext:
    """The packaged app's Python has no system certificate store (GitHub then fails with
    CERTIFICATE_VERIFY_FAILED): use certifi's bundle when it is there."""
    try:
        import certifi
        return ssl.create_default_context(cafile=certifi.where())
    except ImportError:
        return ssl.create_default_context()


def parse(v: str | None) -> tuple[int, int, int] | None:
    """(0, 25, 2) from "v0.25.2", "0.25.2" or "v0.25.2-3-gabc123-dirty"; None for "dev" or a bare hash."""
    m = re.match(r"^v?(\d+)\.(\d+)\.(\d+)", (v or "").strip())
    return tuple(map(int, m.groups())) if m else None  # type: ignore[return-value]


def is_newer(latest: str | None, current: str | None) -> bool:
    new, cur = parse(latest), parse(current)
    if new is None or cur is None:
        return False
    # A build ahead of its tag ("v0.25.2-3-g...") is newer than v0.25.2 but not than v0.25.3.
    return new > cur


def app_location() -> Path | None:
    """The installed app this process runs from: the .app bundle on a Mac, the app's folder on Windows."""
    if not FROZEN:
        return None
    exe = Path(sys.executable).resolve()
    if sys.platform == "darwin":
        for p in exe.parents:
            if p.suffix == ".app":
                return p
        return None
    if sys.platform == "win32":
        return exe.parent
    return None


def install_blocker(location: Path | None = None) -> str | None:
    """Why this app can't replace itself, in words for the user; None if it can."""
    if not FROZEN:
        return "Running from the source code: update with git pull."
    if sys.platform not in ASSET:
        return "Updates install themselves only on macOS and Windows."
    location = location or app_location()
    if location is None:
        return "Couldn't find where the app is installed."
    text = location.as_posix()
    if text.startswith("/Volumes/"):
        return "The app runs from the disk image: drag it to Applications first, then open it from there."
    if "AppTranslocation" in text:
        return ("macOS runs the app from a temporary copy: move it to Applications (or another folder) with "
                "Finder, then open it again.")
    if not os.access(location.parent, os.W_OK):
        return f"The app's folder can't be written to ({location.parent})."
    return None


def fetch_latest(timeout: float = 15) -> dict:
    req = urllib.request.Request(LATEST, headers={"Accept": "application/vnd.github+json", "User-Agent": AGENT})
    with urllib.request.urlopen(req, timeout=timeout, context=_tls()) as r:
        data = json.load(r)
    assets = {a.get("name"): {"url": a.get("browser_download_url"), "size": a.get("size"),
                              "sha256": (a.get("digest") or "").removeprefix("sha256:") or None}
              for a in data.get("assets", []) if isinstance(a, dict)}
    return {"version": data.get("tag_name"), "notes": (data.get("body") or "")[:4000],
            "url": data.get("html_url") or RELEASES, "published": data.get("published_at"), "assets": assets}


def download(url: str, dest: Path, sha256: str | None, progress: Callable[[int, int], None]) -> None:
    if not url or not url.startswith(DOWNLOAD_HOSTS):
        raise ValueError(f"unexpected download address: {url}")
    dest.parent.mkdir(parents=True, exist_ok=True)
    part = dest.with_suffix(dest.suffix + ".part")
    digest = hashlib.sha256()
    req = urllib.request.Request(url, headers={"User-Agent": AGENT})
    with urllib.request.urlopen(req, timeout=60, context=_tls()) as r, open(part, "wb") as f:
        if not r.geturl().startswith(DOWNLOAD_HOSTS):
            raise ValueError(f"download redirected to an unexpected address: {r.geturl()}")
        total, done = int(r.headers.get("Content-Length") or 0), 0
        while chunk := r.read(1 << 20):
            f.write(chunk)
            digest.update(chunk)
            done += len(chunk)
            progress(done, total)
    if sha256 and digest.hexdigest() != sha256.lower():
        part.unlink(missing_ok=True)
        raise ValueError("the download doesn't match its checksum: try again later")
    part.replace(dest)


def unpack_mac(dmg: Path, out: Path) -> Path:
    """Copy "Firestone Bot.app" out of the disk image into `out`."""
    mount = out / "mnt"
    shutil.rmtree(out / "Firestone Bot.app", ignore_errors=True)
    mount.mkdir(parents=True, exist_ok=True)
    subprocess.run(["hdiutil", "attach", "-nobrowse", "-readonly", "-noautoopen", "-mountpoint", str(mount),
                    str(dmg)], check=True, capture_output=True, timeout=120)
    try:
        src = mount / "Firestone Bot.app"
        if not src.is_dir():
            raise ValueError("the disk image has no Firestone Bot.app")
        subprocess.run(["ditto", str(src), str(out / "Firestone Bot.app")], check=True, capture_output=True,
                       timeout=300)
    finally:
        subprocess.run(["hdiutil", "detach", str(mount), "-force"], capture_output=True, timeout=60)
        try:
            mount.rmdir()
        except OSError:
            pass
    return out / "Firestone Bot.app"


def unpack_windows(archive: Path, out: Path) -> Path:
    """Extract the zip (one "Firestone Bot" folder) into `out`."""
    target = out / "new"
    shutil.rmtree(target, ignore_errors=True)
    with zipfile.ZipFile(archive) as z:
        for name in z.namelist():            # nothing may land outside the folder
            p = (target / name).resolve()
            if not str(p).startswith(str(target.resolve())):
                raise ValueError(f"unexpected path in the zip: {name}")
        z.extractall(target)
    folder = target / "Firestone Bot"
    if not (folder / "Firestone Bot.exe").exists():
        raise ValueError("the zip has no Firestone Bot\\Firestone Bot.exe")
    return folder


def swap_script(new: Path, current: Path, pid: int) -> tuple[Path, list[str]]:
    """A script that waits for `pid` to end, swaps `new` in for `current` and starts it. Returns (script,
    command to run it)."""
    old = current.with_name(current.name + " (old)")
    if sys.platform == "win32":
        exe = current / "Firestone Bot.exe"
        script = WORK / "swap.cmd"
        # The WebView2 helpers can hold files for a few seconds after the app quits: retry the move. ("timeout"
        # needs a console, which this detached script has not: "ping" waits instead.)
        script.write_text("\r\n".join([
            "@echo off",
            ":wait",
            f'tasklist /FI "PID eq {pid}" | find " {pid} " >nul && (ping -n 2 127.0.0.1 >nul & goto wait)',
            f'rmdir /s /q "{old}" 2>nul',
            "set tries=0",
            ":move",
            f'move "{current}" "{old}" >nul 2>&1 && goto place',
            "set /a tries+=1",
            "if %tries% geq 30 goto fail",
            "ping -n 2 127.0.0.1 >nul",
            "goto move",
            ":place",
            f'move "{new}" "{current}" >nul 2>&1 || (move "{old}" "{current}" & goto fail)',
            f'start "" "{exe}"',
            "ping -n 21 127.0.0.1 >nul",
            f'rmdir /s /q "{old}"',
            "exit /b 0",
            ":fail",
            f'start "" "{exe}"',
        ]) + "\r\n", encoding="utf-8")
        return script, ["cmd", "/c", str(script)]
    script = WORK / "swap.sh"
    script.write_text(f"""#!/bin/sh
while kill -0 {pid} 2>/dev/null; do sleep 1; done
rm -rf "{old}"
if mv "{current}" "{old}"; then
  if mv "{new}" "{current}"; then
    xattr -dr com.apple.quarantine "{current}" 2>/dev/null
    open "{current}"
    sleep 20
    rm -rf "{old}"
    exit 0
  fi
  mv "{old}" "{current}"
fi
open "{current}"
""", encoding="utf-8")
    script.chmod(0o755)
    return script, ["/bin/sh", str(script)]


def launch_detached(cmd: list[str]) -> None:
    if sys.platform == "win32":
        flags = subprocess.DETACHED_PROCESS | subprocess.CREATE_NEW_PROCESS_GROUP | subprocess.CREATE_NO_WINDOW
        subprocess.Popen(cmd, creationflags=flags, close_fds=True)
    else:
        subprocess.Popen(cmd, start_new_session=True, close_fds=True, stdin=subprocess.DEVNULL,
                         stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)


def just_updated() -> dict | None:
    """{from, to} once after an update (until dismissed), if this app is the new version."""
    try:
        data = json.loads(UPDATED.read_text())
    except (OSError, ValueError):
        return None
    return data if isinstance(data, dict) else None


class Updater:
    """The state the page shows, a check every few hours, and the install on request."""

    def __init__(self, enabled: Callable[[], bool] = lambda: True, quit_app: Callable[[], None] | None = None,
                 say: Callable[[str], None] | None = None):
        self.enabled = enabled
        self.quit_app = quit_app
        self.say = say or log.info
        self.lock = threading.Lock()
        self.state: dict = {"current": version(), "latest": None, "available": False, "notes": "",
                            "url": RELEASES, "checked": None, "error": None, "asset_ready": False,
                            "installing": False, "progress": None, "step": None}

    def view(self) -> dict:
        with self.lock:
            out = dict(self.state)
        out["can_install"] = self.quit_app is not None and install_blocker() is None
        out["blocker"] = install_blocker() if self.quit_app is not None else "Install from the releases page."
        done = just_updated()
        out["updated"] = done if done and parse(done.get("to")) == parse(out["current"]) else None
        out["checking_enabled"] = bool(self.enabled())
        return out

    def _set(self, **kw) -> None:
        with self.lock:
            self.state.update(kw)

    def check(self) -> dict:
        try:
            info = fetch_latest()
        except Exception as e:   # offline, rate-limited, GitHub down: try again at the next check
            self._set(checked=time.time(), error=f"Couldn't reach GitHub: {e}")
            return self.view()
        asset = info["assets"].get(ASSET.get(sys.platform, ""))
        self._set(checked=time.time(), error=None, latest=info["version"], notes=info["notes"], url=info["url"],
                  available=is_newer(info["version"], self.state["current"]), asset=asset,
                  asset_ready=bool(asset and asset.get("url")))
        return self.view()

    def run_forever(self, stop: threading.Event) -> None:
        # Just updated: fetch the release notes now, for the "Updated to ..." note.
        if stop.wait(1 if just_updated() else FIRST_CHECK):
            return
        while True:
            if self.enabled():
                self.check()
            if stop.wait(CHECK_EVERY):
                return

    def start_checks(self) -> "Updater":
        threading.Thread(target=self.run_forever, args=(threading.Event(),), name="update-check",
                         daemon=True).start()
        return self

    def start_install(self) -> dict:
        with self.lock:
            if self.state["installing"]:
                return dict(self.state)
            self.state.update(installing=True, error=None, step="Starting", progress=None)
        threading.Thread(target=self._install, name="update", daemon=True).start()
        return self.view()

    def _install(self) -> None:
        try:
            blocker = install_blocker() if self.quit_app else "Install from the releases page."
            if blocker:
                raise RuntimeError(blocker)
            if not self.state.get("available"):
                self.check()
            asset = self.state.get("asset")
            if not self.state.get("available") or not asset:
                raise RuntimeError("No newer version to install for this computer yet.")
            name = ASSET[sys.platform]
            file = WORK / name
            self._set(step="Downloading", progress=0)

            def progress(done: int, total: int) -> None:
                self._set(progress=round(100 * done / total) if total else None)

            download(asset["url"], file, asset.get("sha256"), progress)
            self._set(step="Unpacking", progress=None)
            new = unpack_mac(file, WORK) if sys.platform == "darwin" else unpack_windows(file, WORK)
            current = app_location()
            assert current is not None
            _, cmd = swap_script(new, current, os.getpid())
            UPDATED.write_text(json.dumps({"from": self.state["current"], "to": self.state["latest"]}))
            self._set(step="Restarting")
            self.say(f"updating from {self.state['current']} to {self.state['latest']}: the app restarts")
            launch_detached(cmd)
            file.unlink(missing_ok=True)
            assert self.quit_app is not None
            self.quit_app()
        except Exception as e:
            self.say(f"update failed: {e}")
            self._set(installing=False, step=None, progress=None, error=f"Update failed: {e}")


def dismiss_updated() -> None:
    UPDATED.unlink(missing_ok=True)
