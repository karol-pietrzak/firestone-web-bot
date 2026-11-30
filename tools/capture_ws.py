"""Record the game's WebSocket messages in full, for building the state reader.

Reloads the game tab so the login burst (one load message per feature) is captured too, then records
everything for the given number of seconds. Each message's Function / SubFunction is printed live, so you
can see which messages your clicks in the game produce.

The bot only listens here; it sends nothing to the game server.

Usage:
  .venv/bin/python tools/capture_ws.py [seconds] [--no-reload]     (default 300 s)

--no-reload records the running game as is (no login burst, no start screen to click through).

Output: spike_out/ws_full.jsonl — local only, it contains your session token.
"""

from __future__ import annotations

import json
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from firebot_web.browser.session import open_game  # noqa: E402
from firebot_web.config import ROOT, load_browser_config  # noqa: E402

OUT = ROOT / "spike_out" / "ws_full.jsonl"


def label(payload: str) -> str:
    try:
        msg = json.loads(payload)
    except ValueError:
        return f"<non-json {len(payload)} chars>"
    if not isinstance(msg, dict):
        return f"<json {type(msg).__name__}>"
    return " / ".join(str(msg[k]) for k in ("Function", "SubFunction") if msg.get(k)) or "<json without Function>"


def main() -> None:
    args = [a for a in sys.argv[1:] if not a.startswith("--")]
    reload = "--no-reload" not in sys.argv
    seconds = float(args[0]) if args else 300
    OUT.parent.mkdir(exist_ok=True)
    started = time.time()
    count = 0

    with OUT.open("w", buffering=1) as log, open_game(load_browser_config(), reload=False) as session:

        def write(direction: str, url: str, payload) -> None:
            nonlocal count
            count += 1
            if isinstance(payload, bytes):
                payload = payload.decode("utf-8", errors="replace")
            log.write(json.dumps({"t": round(time.time(), 3), "dir": direction, "url": url, "data": payload}) + "\n")
            print(f"{time.time() - started:7.1f}s {'<-' if direction == 'in' else '->'} {label(payload)}", flush=True)

        def on_ws(ws) -> None:
            print(f"[ws] connected {ws.url}", flush=True)
            ws.on("framereceived", lambda p: write("in", ws.url, p))
            ws.on("framesent", lambda p: write("out", ws.url, p))

        session.page.on("websocket", on_ws)
        if reload:
            print("Reloading the game to capture the login burst...", flush=True)
            session.page.reload(wait_until="domcontentloaded")
        else:
            # The socket already exists, and Playwright only reports sockets opened after we subscribe, so
            # listen at the DevTools level for frames on any socket.
            cdp = session.context.new_cdp_session(session.page)
            cdp.send("Network.enable")
            cdp.on("Network.webSocketFrameReceived",
                   lambda e: write("in", "", e["response"]["payloadData"]))
            cdp.on("Network.webSocketFrameSent",
                   lambda e: write("out", "", e["response"]["payloadData"]))
            print("Recording the running game's socket (no reload).", flush=True)

        while time.time() - started < seconds:
            session.page.wait_for_timeout(500)

    print(f"Recorded {count} messages to {OUT}", flush=True)


if __name__ == "__main__":
    main()
