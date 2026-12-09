"""The problem report: what goes in, what is removed."""

import os
import time
import zipfile
from datetime import datetime
from pathlib import Path

import numpy as np

from firebot_web import report

NOW = datetime(2026, 12, 9, 18, 0, 0)


def test_scrub_hides_home_and_emails():
    home = str(Path.home())
    text = report.scrub(f"saved {home}/Library/x.png for someone@example.com, /Users/alice/y")
    assert home not in text and "~/Library/x.png" in text and "<email>" in text and "alice" not in text


def test_mask_blacks_out_name_and_chat_at_any_size():
    img = np.full((1440, 2560, 3), 200, np.uint8)
    out = report.mask(img)
    assert out[10, 10].sum() == 0 and out[1000, 100].sum() == 0      # portrait; chat (430..600 x2)
    assert out[700, 1280].sum() > 0 and img[10, 10].sum() > 0        # the rest, and the original untouched


def test_recent_log_keeps_the_last_days_with_continuations():
    lines = ["[12-01 10:00:00] old", "[12-07 09:00:00] running quests", "Call log:", "  detail",
             "[12-09 17:00:00] quests FAILED: Boom (x)", "[12-31 23:00:00] last year"]
    path = Path(os.environ.get("TMPDIR", "/tmp")) / f"report-test-{time.time()}.log"
    path.write_text("\n".join(lines))
    try:
        kept = report.recent_log(path, NOW)
    finally:
        path.unlink()
    assert kept == lines[1:5]
    assert report.task_summary(kept) == {"quests": {"runs": 1, "failed": 1,
                                                    "last_error": {"at": "12-09 17:00:00", "error": "Boom (x)"}}}


def test_report_contents(tmp_path):
    (tmp_path / "logs" / "shots").mkdir(parents=True)
    (tmp_path / "data").mkdir()
    now = datetime.now()
    (tmp_path / "logs" / "bot.log").write_text(f"[{now:%m-%d %H:%M:%S}] running quests\n")
    (tmp_path / "logs" / "ws-2026-12-09.jsonl").write_text('{"token": "secret"}\n')
    (tmp_path / "data" / "schedule.json").write_text("{}")
    (tmp_path / "data" / "snapshot.json").write_text('{"name": "player"}')
    (tmp_path / "config.yaml").write_text(f"chrome_path: {Path.home()}/chrome\n")
    import cv2
    img = np.full((720, 1280, 3), 120, np.uint8)
    for name in ("a-temple-empowered", "b-route"):
        cv2.imwrite(str(tmp_path / "logs" / "shots" / f"{name}.png"), img)
    path = report.make_report(root=tmp_path)
    with zipfile.ZipFile(path) as z:
        names = z.namelist()
        assert "~/chrome" in z.read("config.yaml").decode()
    assert {"README.txt", "system.json", "bot.log", "tasks.json", "config.yaml", "schedule.json"} <= set(names)
    assert not any("ws-" in n or "snapshot" in n for n in names)
    shots = [n for n in names if n.startswith("shots/")]
    assert shots == ["shots/b-route.jpg", "shots/a-temple-empowered.jpg"]     # errors first
