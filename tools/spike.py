"""Phase 0 feasibility check.

Answers, with numbers, the questions the whole design depends on:
  1. Does the game load in the bot's own Chromium, and stay logged in across restarts?
  2. Does it keep drawing while the window is covered by other windows / on another desktop?
  3. Do synthetic clicks on the canvas reach the game?
  4. Does the game's network traffic carry readable state (timers, levels)?

Usage:
  .venv/bin/python tools/start_chrome.py   # once: log in by hand, captcha included
  .venv/bin/python tools/spike.py

Then follow the prompts in the terminal. Output goes to spike_out/.
"""

from __future__ import annotations

import json
import sys
import threading
import time
from pathlib import Path

import cv2
import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from firebot_web.browser.session import GameSession, open_game  # noqa: E402
from firebot_web.config import ROOT, load_browser_config  # noqa: E402

OUT = ROOT / "spike_out"
SAMPLE_SECONDS = 2.0
MAX_PAYLOAD = 2000


def record_network(session: GameSession, log_path: Path) -> None:
    """Append every websocket frame and JSON response to a JSONL file, truncated, for later reading."""
    log = log_path.open("a", buffering=1)

    def write(kind: str, url: str, payload) -> None:
        if isinstance(payload, bytes):
            payload = f"<{len(payload)} bytes binary>"
        log.write(json.dumps({"t": time.time(), "kind": kind, "url": url, "data": str(payload)[:MAX_PAYLOAD]}) + "\n")

    def on_ws(ws) -> None:
        write("ws-open", ws.url, "")
        ws.on("framereceived", lambda p: write("ws-in", ws.url, p))
        ws.on("framesent", lambda p: write("ws-out", ws.url, p))

    def on_response(resp) -> None:
        if "json" not in (resp.headers.get("content-type") or ""):
            return
        try:
            write("http", resp.url, resp.text())
        except Exception:
            pass

    session.page.on("websocket", on_ws)
    session.page.on("response", on_response)


def wait_for_canvas(session: GameSession, timeout_s: float = 180) -> None:
    deadline = time.time() + timeout_s
    while time.time() < deadline:
        box = session.find_canvas()
        if box:
            print(f"[ok] Game canvas found: {box.width:.0f}x{box.height:.0f} at ({box.x:.0f},{box.y:.0f}) "
                  f"in frame {box.frame.url[:90]}")
            return
        session.page.wait_for_timeout(2000)
    raise SystemExit("[fail] No game canvas appeared. Is the game URL right, and did the game start?")


def liveness(session: GameSession, seconds: float, label: str) -> None:
    """Sample animation-frame rate and how much the picture changes; both should stay > 0 if alive."""
    print(f"\n--- {label}: sampling for {seconds:.0f}s ---")
    prev_raf = session.raf_count()
    prev_img = session.screenshot()
    end = time.time() + seconds
    rows = []
    while time.time() < end:
        session.page.wait_for_timeout(SAMPLE_SECONDS * 1000)
        raf = session.raf_count()
        img = session.screenshot()
        fps = None if raf is None or prev_raf is None else (raf - prev_raf) / SAMPLE_SECONDS
        diff = float(np.mean(cv2.absdiff(img, prev_img))) if img.shape == prev_img.shape else -1
        rows.append((fps, diff))
        print(f"  fps={fps if fps is None else round(fps, 1)!s:>6}  picture change={diff:6.2f}")
        prev_raf, prev_img = raf, img
    cv2.imwrite(str(OUT / f"{label.replace(' ', '_')}.png"), prev_img)
    fps_values = [f for f, _ in rows if f is not None]
    avg_fps = sum(fps_values) / len(fps_values) if fps_values else float("nan")
    moving = sum(1 for _, d in rows if d > 0.05)
    verdict = "ALIVE" if (avg_fps > 5 or moving > len(rows) // 2) else "FROZEN?"
    print(f"  => avg fps {avg_fps:.1f}, picture changed in {moving}/{len(rows)} samples: {verdict}")


def ask(prompt: str) -> str:
    return input(f"\n>>> {prompt}\n    press Enter when done (or type 'skip'): ").strip().lower()


def main() -> None:
    OUT.mkdir(exist_ok=True)
    cfg = load_browser_config()
    with open_game(cfg) as session:
        record_network(session, OUT / "network.jsonl")

        ask("In the bot's Chrome window, make sure you are logged in and the game shows the main battle "
            "screen. (If you still need to log in, do it before running this tool: tools/start_chrome.py.)")
        wait_for_canvas(session)

        liveness(session, 20, "window in front")

        if ask("Now cover the bot window completely with another app's window. Leave it covered.") != "skip":
            liveness(session, 30, "window covered")

        if ask("Now move the bot window to another macOS desktop (Space) and switch away from it.") != "skip":
            liveness(session, 30, "other desktop")

        if ask("Bring the bot window back. Next: a test click in the canvas centre.") != "skip":
            before = session.screenshot()
            c = session.canvas
            session.click(c.width / 2, c.height / 2)
            session.page.wait_for_timeout(1500)
            after = session.screenshot()
            cv2.imwrite(str(OUT / "click_before.png"), before)
            cv2.imwrite(str(OUT / "click_after.png"), after)
            print(f"  picture change after click: {float(np.mean(cv2.absdiff(before, after))):.2f} "
                  "(compare spike_out/click_before.png and click_after.png)")
            ask("Did the game react to the click (did you see something happen in the window)? Note it.")

        print(f"\nNetwork log: {OUT / 'network.jsonl'}  — share a summary, not the file (it may contain tokens).")
        print("Done. Chrome stays open; the bot only disconnected.")


if __name__ == "__main__":
    main()
