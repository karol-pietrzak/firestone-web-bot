"""Chrome left running with every window closed gets a game tab again before the bot attaches."""

import json
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path

from firebot_web.browser.chrome import ensure_window, start_chrome
from firebot_web.config import BrowserConfig


def _fake_chrome(targets):
    opened = []

    class Handler(BaseHTTPRequestHandler):
        def do_GET(self):
            body = json.dumps(targets).encode()
            self.send_response(200)
            self.end_headers()
            self.wfile.write(body)

        def do_PUT(self):
            opened.append(self.path)
            self.send_response(200)
            self.end_headers()
            self.wfile.write(b"{}")

        def log_message(self, *args):
            pass

    server = HTTPServer(("127.0.0.1", 0), Handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    cfg = BrowserConfig("https://example.com/game/1", "chrome", Path("."), server.server_address[1], 1340, 1000)
    return server, cfg, opened


def test_no_window_opens_the_game():
    server, cfg, opened = _fake_chrome([{"type": "service_worker", "url": "x"}])
    try:
        assert start_chrome(cfg) is False
        assert opened == ["/json/new?https://example.com/game/1"]
    finally:
        server.shutdown()


def test_open_window_is_left_alone():
    server, cfg, opened = _fake_chrome([{"type": "page", "url": "https://example.com/game/1"}])
    try:
        assert ensure_window(cfg) is False
        assert opened == []
    finally:
        server.shutdown()


def test_unreachable_chrome_is_not_an_error():
    cfg = BrowserConfig("https://example.com/", "chrome", Path("."), 1, 1340, 1000)
    assert ensure_window(cfg) is False
