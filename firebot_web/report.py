""""Report a problem": one zip with what is needed to debug the bot on someone else's computer.

The zip stays on the user's computer (data folder/reports) until they choose to send it, and it holds
nothing that identifies them or their game account:
- bot.log of the last few days, the error screenshots of those days, the settings, the queue, a summary of
  each task (runs, failures, last error), the version, the OS and the app's crash reports;
- the home folder in every path becomes "~", e-mail addresses become "<email>";
- screenshots have the player's portrait and name (top left) and the chat (bottom left) blacked out.
Never included: the game's message logs (ws-*.jsonl: session tokens, chat, account ids), the game data
snapshots, the Chrome profile.
"""

from __future__ import annotations

import json
import platform
import re
import subprocess
import sys
import zipfile
from collections import Counter
from datetime import datetime, timedelta
from pathlib import Path

import cv2

from firebot_web.config import CONFIG_PATH, ROOT
from firebot_web.version import version

DAYS = 3
MAX_SHOTS = 30
# Screenshots the bot keeps as a record of a normal step; errors (route, *-error, lost, ...) go first.
ROUTINE = ("temple-empowered", "mystery-box-claimed", "rituals-acted", "expeditions-acted", "map-pin-not-startable",
           "crews", "guardian")
REPORTS = ROOT / "reports"
# In the game's 1280x720 picture: the player's portrait, name and level; the chat button and its last line.
MASKS = [(0, 0, 112, 108), (0, 430, 135, 600)]
EMAIL = re.compile(r"[\w.+-]+@[\w-]+\.[\w.-]+")
LOG_LINE = re.compile(r"^\[(\d\d)-(\d\d) (\d\d):(\d\d):(\d\d)\] (.*)$")
README = """Firestone Bot problem report ({made})

What is in here: the bot's log of the last {days} days (bot.log), the screenshots it saved when something
went wrong (shots/), the settings (config.yaml), the queue (schedule.json), a summary per task
(tasks.json), the app version and operating system (system.json) and the app's crash reports (crashes/).

Removed: your home folder's name in paths ("~"), e-mail addresses, and on the screenshots your portrait,
name and the chat. Not included: the game's network logs, game data, the browser profile, passwords.

Look through it before you send it. Attach it to an issue on
https://github.com/karol-pietrzak/firestone-web-bot/issues
"""


def scrub(text: str) -> str:
    home = str(Path.home())
    text = text.replace(home, "~").replace(home.replace("\\", "/"), "~")
    text = re.sub(r"/Users/[^/\s]+", "/Users/USER", text)
    text = re.sub(r"(?i)C:\\Users\\[^\\\s]+", r"C:\\Users\\USER", text)
    return EMAIL.sub("<email>", text)


def mask(img):
    """Black out the player's name/portrait and the chat; the rectangles scale with the picture."""
    img = img.copy()
    h, w = img.shape[:2]
    sx, sy = w / 1280, h / 720
    for x1, y1, x2, y2 in MASKS:
        img[int(y1 * sy):int(y2 * sy), int(x1 * sx):int(x2 * sx)] = 0
    return img


def recent_log(path: Path, now: datetime, days: int = DAYS) -> list[str]:
    """The log lines of the last `days` days (lines carry month-day only: the year is the one that keeps
    them in the past), with the lines that continue them."""
    if not path.exists():
        return []
    since, keep, out = now - timedelta(days=days), False, []
    for line in path.read_text(encoding="utf-8", errors="replace").splitlines():
        m = LOG_LINE.match(line)
        if m:
            mo, d, hh, mm, ss = map(int, m.groups()[:5])
            try:
                t = datetime(now.year, mo, d, hh, mm, ss)
            except ValueError:
                continue
            if t > now + timedelta(days=1):
                t = t.replace(year=now.year - 1)
            keep = t >= since
        if keep:
            out.append(line)
    return out


def task_summary(lines: list[str]) -> dict:
    runs, failed, last_error = Counter(), Counter(), {}
    for line in lines:
        m = LOG_LINE.match(line)
        if not m:
            continue
        text = m.group(6)
        if (r := re.match(r"running ([a-z_]+)", text)):
            runs[r.group(1)] += 1
        elif (f := re.match(r"([a-z_]+) FAILED: (.*)", text)):
            failed[f.group(1)] += 1
            last_error[f.group(1)] = {"at": line[1:15], "error": f.group(2)[:300]}
    return {name: {"runs": runs[name], "failed": failed[name], "last_error": last_error.get(name)}
            for name in sorted(set(runs) | set(failed))}


def system_info() -> dict:
    return {"app_version": version(), "os": platform.system(), "os_version": platform.release(),
            "os_detail": platform.platform(), "machine": platform.machine(),
            "python": platform.python_version(), "frozen": bool(getattr(sys, "frozen", False))}


def crash_reports(now: datetime, days: int = DAYS) -> list[Path]:
    if sys.platform == "darwin":
        folder = Path.home() / "Library" / "Logs" / "DiagnosticReports"
        pattern = "Firestone Bot*"
    else:
        return []
    since = (now - timedelta(days=days)).timestamp()
    return sorted(p for p in folder.glob(pattern) if p.is_file() and p.stat().st_mtime >= since)


def pick_shots(folder: Path, since: float) -> list[Path]:
    """The newest screenshots since `since`, errors before routine ones, at most MAX_SHOTS."""
    if not folder.exists():
        return []
    recent = [p for p in folder.glob("*.png") if p.stat().st_mtime >= since]
    routine = lambda p: any(p.stem.endswith(r) for r in ROUTINE)  # noqa: E731
    recent.sort(key=lambda p: (routine(p), -p.stat().st_mtime))
    return recent[:MAX_SHOTS]


def make_report(now: datetime | None = None, root: Path = ROOT) -> Path:
    now = now or datetime.now()
    logs, data = root / "logs", root / "data"
    lines = recent_log(logs / "bot.log", now)
    out_dir = root / "reports"
    out_dir.mkdir(parents=True, exist_ok=True)
    path = out_dir / f"firestone-bot-report-{now:%Y%m%d-%H%M%S}.zip"
    since = (now - timedelta(days=DAYS)).timestamp()
    shots = pick_shots(logs / "shots", since)
    with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr("README.txt", README.format(made=f"{now:%Y-%m-%d %H:%M}", days=DAYS))
        z.writestr("system.json", json.dumps(system_info(), indent=2))
        z.writestr("bot.log", scrub("\n".join(lines) + "\n"))
        z.writestr("tasks.json", scrub(json.dumps(task_summary(lines), indent=2)))
        config = root / CONFIG_PATH.name
        if config.exists():
            z.writestr("config.yaml", scrub(config.read_text(encoding="utf-8", errors="replace")))
        if (data / "schedule.json").exists():
            z.writestr("schedule.json", scrub((data / "schedule.json").read_text(encoding="utf-8")))
        for shot in shots:
            img = cv2.imread(str(shot))
            if img is None:
                continue
            ok, jpg = cv2.imencode(".jpg", mask(img), [cv2.IMWRITE_JPEG_QUALITY, 80])
            if ok:
                z.writestr(f"shots/{shot.stem}.jpg", jpg.tobytes())
        for crash in crash_reports(now):
            z.writestr(f"crashes/{scrub(crash.name)}", scrub(crash.read_text(encoding="utf-8", errors="replace")))
    return path


def reveal(path: Path) -> None:
    """Show the file in Finder / Explorer."""
    try:
        if sys.platform == "darwin":
            subprocess.Popen(["open", "-R", str(path)])
        elif sys.platform == "win32":
            subprocess.Popen(["explorer", "/select,", str(path)])
        else:
            subprocess.Popen(["xdg-open", str(path.parent)])
    except OSError:
        pass


def contents(path: Path) -> list[dict]:
    with zipfile.ZipFile(path) as z:
        return [{"name": i.filename, "size": i.file_size} for i in z.infolist()]

