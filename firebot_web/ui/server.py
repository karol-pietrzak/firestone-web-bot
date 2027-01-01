"""The settings page: a small local web server (127.0.0.1 only) in a background thread.

  GET  /                 the page
  GET  /api/schema       settings sections and fields
  GET  /api/config       current settings
  POST /api/config       {section_key: {field: value}} -> saved to config.yaml, applied on the next loop
  GET  /api/status       task table, level, paused, recent log lines
  POST /api/pause        POST /api/resume
  POST /api/run/<task>   run a task as soon as possible
  POST /api/upgrade      {kind, hero, slot, from}: make this one upgrade (analytics/enchants.py)
  POST /api/queue        {name, action: at|delay|before|after|hold|release, value}: change when a task runs
  POST /api/open-game    open the bot's Chrome on the game page
  GET  /api/prefs        what the reader picked on the page     POST /api/prefs  {key: value}: keep some of it
  GET  /api/knowledge    what the bot knows of the game (beasts, artifacts, heroes, war machines), owned ones marked
  GET  /api/specials     an event's special map missions: how many appeared, were taken, were missed
  GET  /api/daily        day by day: how the account grew each of the last 7 days
  GET  /api/analytics    progress report, upgrade plan and war machine crews from the latest game data
  GET  /api/messages     newest messages to and from the game server (?limit=&q=&dir=in|out)
  POST /api/refresh-data reload the game once to get fresh data
  POST /api/report       make a problem report zip (data folder/reports), show it in Finder/Explorer
  POST /api/open-issues  open the project's GitHub issues in the default browser
  GET  /api/update       this version, the latest release, whether it can install itself
  POST /api/update/check ask GitHub now     POST /api/update/install  download, swap in and restart
  POST /api/update/dismiss  hide the "updated" note     POST /api/open-release  release page in the browser
"""

from __future__ import annotations

import json
import re
import threading
from dataclasses import asdict
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from firebot_web.scheduler import Control
from firebot_web.settings import SECTIONS, Settings
from firebot_web.updater import Updater, dismiss_updated

PAGE = Path(__file__).with_name("page.html")
I18N = Path(__file__).with_name("i18n")


def game_sci_notation(store) -> bool:
    """The game's "Scientific notation" setting (AccountDataLoad, sciNot); on when not known yet."""
    for part in store.get("AccountDataLoad") or []:
        if isinstance(part, dict) and "sciNot" in part:
            return bool(part["sciNot"])
    return True
MAX_BODY = 64 * 1024
ISSUES = "https://github.com/karol-pietrzak/firestone-web-bot/issues/new"


def schema() -> list[dict]:
    return [{"key": s.key, "title": s.title, "help": s.help, "fields": [asdict(f) for f in s.fields]}
            for s in SECTIONS]


def make_handler(settings: Settings, control: Control, updater: Updater | None = None):
    updater = updater or Updater()

    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *args) -> None:  # keep the console for the bot's own log
            pass

        def _send(self, code: int, body: bytes, ctype: str = "application/json") -> None:
            self.send_response(code)
            self.send_header("Content-Type", ctype)
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            self.wfile.write(body)

        def _json(self, data, code: int = 200) -> None:
            self._send(code, json.dumps(data).encode())

        def _allowed_hosts(self) -> set[str]:
            port = self.server.server_address[1]
            return {f"127.0.0.1:{port}", f"localhost:{port}"}

        def _trusted(self) -> bool:
            """Requests must be addressed to this machine by name (blocks DNS rebinding, where another
            website points its own domain at 127.0.0.1) and, if they say where they come from, come from
            this page (blocks other websites posting to it)."""
            host = self.headers.get("Host", "")
            if host not in self._allowed_hosts():
                return False
            origin = self.headers.get("Origin")
            return origin is None or origin == f"http://{host}"

        def do_GET(self) -> None:
            if not self._trusted():
                self._json({"error": "forbidden"}, 403)
                return
            if self.path == "/":
                self._send(200, PAGE.read_bytes(), "text/html; charset=utf-8")
            elif self.path == "/api/schema":
                self._json(schema())
            elif self.path == "/api/config":
                self._json(settings.snapshot())
            elif self.path == "/api/status":
                self._json(control.view())
            elif self.path == "/api/display":
                # The page's language and number format; "game": the game's own "Scientific notation" setting.
                from firebot_web.analytics.snapshot import SnapshotStore
                bot = settings.snapshot().get("bot", {})
                numbers = bot.get("number_format", "game")
                if numbers == "game":
                    numbers = "scientific" if game_sci_notation(control.snapshot or SnapshotStore()) else "letters"
                self._json({"language": bot.get("language", "en"), "numbers": numbers})
            elif re.fullmatch(r"/i18n/[a-z]{2,3}\.json", self.path):
                path = I18N / self.path[len("/i18n/"):]
                if path.is_file():
                    self._send(200, path.read_bytes(), "application/json; charset=utf-8")
                else:
                    self._json({"error": "not found"}, 404)
            elif self.path == "/api/update":
                self._json(updater.view())
            elif self.path == "/api/daily":
                from firebot_web.analytics import daily
                self._json(daily.days(7))
            elif self.path == "/api/runs":
                from firebot_web.analytics import runs, xp
                self._json(list(reversed(xp.with_xp(runs.with_buffs(runs.load())[-30:]))))
            elif self.path == "/api/prefs":
                from firebot_web.ui import prefs
                self._json(prefs.load())
            elif self.path == "/api/knowledge":
                from firebot_web import collection
                from firebot_web.analytics.snapshot import SnapshotStore
                self._json(collection.knowledge_view(collection.Catalog(), control.snapshot or SnapshotStore()))
            elif self.path == "/api/specials":
                from firebot_web.analytics import specials
                self._json(specials.summary())
            elif self.path.split("?", 1)[0] == "/api/messages":
                from urllib.parse import parse_qs, urlsplit

                from firebot_web.net import messages
                args = {k: v[0] for k, v in parse_qs(urlsplit(self.path).query).items()}
                try:
                    limit = max(1, min(1000, int(args.get("limit", 200))))
                except ValueError:
                    limit = 200
                direction = args.get("dir", "") if args.get("dir") in ("in", "out") else ""
                self._json(messages.recent(limit, args.get("q", ""), direction))
            elif re.fullmatch(r"/catalog/(icons|pictures)/[A-Za-z0-9_.~-]+\.png(\?v=\d+)?", self.path):
                # Pictures the bot took from the player's own game screens (data/catalog), for Analytics. ?v= is
                # the file's time, so a picture taken again is fetched again rather than kept from the cache.
                from firebot_web.collection import CATALOG_DIR
                path = CATALOG_DIR / self.path[len("/catalog/"):].split("?")[0]
                if path.is_file():
                    body = path.read_bytes()
                    self.send_response(200)
                    self.send_header("Content-Type", "image/png")
                    self.send_header("Content-Length", str(len(body)))
                    self.send_header("Cache-Control", "max-age=300")
                    self.end_headers()
                    self.wfile.write(body)
                else:
                    self._json({"error": "not found"}, 404)
            elif self.path == "/api/analytics":
                from firebot_web.analytics import crews
                from firebot_web.analytics.model import build_report
                from firebot_web.analytics.snapshot import SnapshotStore
                store = control.snapshot or SnapshotStore()
                priority = settings.section("tasks.war_machine_crews").get("machine_order")
                report = build_report(store, getattr(control, "live", None), dict(crews.parse_order(priority)))
                try:
                    from firebot_web import collection
                    report["collection"] = collection.report(collection.Catalog(), party=set(report.get("party") or []))
                    pictures = collection.Catalog()
                    for hero in report.get("heroes", []):
                        hero["picture"] = pictures.picture_url(f"hero-{hero.get('name')}-art")
                        for g in hero.get("gear", []):
                            g["picture"] = pictures.picture_url(f"gear-{hero.get('name')}-{g.get('s')}")
                except Exception as e:   # extra view only: the rest of the report still shows
                    report["collection"] = {"items": [], "heroes": [], "known_heroes": 0, "error": str(e)}
                try:
                    from firebot_web.analytics import squad
                    report["machines"] = squad.from_store(store)
                except Exception as e:   # advice only
                    report["machines"] = {"ready": False, "reason": f"Could not work out the machines: {e}"}
                try:
                    from firebot_web.analytics import campaign
                    report["campaign"] = campaign.outlook(store)
                except Exception as e:   # advice only
                    report["campaign"] = {"ready": False, "error": str(e)}
                try:
                    report["crews"] = crews.from_store(store, priority)
                except Exception as e:   # advice only: the rest of the report still shows
                    report["crews"] = {"ready": False, "reason": f"Could not work out the crews: {e}"}
                report["upgrades_asked"] = list(control.upgrades)
                self._json(report)
            else:
                self._json({"error": "not found"}, 404)

        def do_POST(self) -> None:
            if not self._trusted():
                self._json({"error": "forbidden"}, 403)
                return
            try:
                length = int(self.headers.get("Content-Length") or 0)
            except ValueError:
                length = -1
            if length < 0 or length > MAX_BODY:
                self._json({"error": "bad length"}, 413)
                return
            body = self.rfile.read(length) if length else b""
            if self.path == "/api/prefs":
                from firebot_web.ui import prefs
                try:
                    changes = json.loads(body or b"{}")
                except ValueError:
                    self._json({"error": "bad json"}, 400)
                    return
                if not isinstance(changes, dict):
                    self._json({"error": "expected an object"}, 400)
                    return
                self._json(prefs.update(changes))
            elif self.path == "/api/config":
                if not (self.headers.get("Content-Type") or "").startswith("application/json"):
                    self._json({"error": "expected application/json"}, 415)
                    return
                try:
                    changes = json.loads(body or b"{}")
                except ValueError:
                    self._json({"error": "bad json"}, 400)
                    return
                if not isinstance(changes, dict):
                    self._json({"error": "expected an object"}, 400)
                    return
                self._json(settings.update(changes))
            elif self.path == "/api/pause":
                control.set_paused(True)
                self._json({"paused": True})
            elif self.path == "/api/resume":
                control.set_paused(False)
                self._json({"paused": False})
            elif self.path == "/api/resume-now":
                control.resume_now()
                self._json({"ignore_player": True})
            elif self.path == "/api/refresh-data":
                control.refresh_requested = True
                self._json({"refreshing": True})
            elif self.path == "/api/open-game":
                if callable(control.open_game):
                    threading.Thread(target=control.open_game, daemon=True).start()
                self._json({"opening": True})
            elif self.path == "/api/report":
                from firebot_web import report
                try:
                    path = report.make_report()
                except Exception as e:   # a report must never take the page down
                    self._json({"error": f"{type(e).__name__}: {e}"}, 500)
                    return
                report.reveal(path)
                self._json({"path": report.scrub(str(path)), "files": report.contents(path),
                            "size": path.stat().st_size})
            elif self.path == "/api/open-issues":
                import webbrowser
                webbrowser.open(ISSUES)
                self._json({"opened": True})
            elif self.path == "/api/update/check":
                self._json(updater.check())
            elif self.path == "/api/update/install":
                self._json(updater.start_install())
            elif self.path == "/api/update/dismiss":
                dismiss_updated()
                self._json(updater.view())
            elif self.path == "/api/open-release":
                import webbrowser
                webbrowser.open(updater.view().get("url") or ISSUES)
                self._json({"opened": True})
            elif self.path == "/api/queue":
                try:
                    edit = json.loads(body or b"{}")
                    name, action = str(edit["name"]), str(edit["action"])
                except (ValueError, KeyError, TypeError):
                    self._json({"error": "expected {name, action, value}"}, 400)
                    return
                if action not in ("at", "delay", "before", "after", "hold", "release"):
                    self._json({"error": "unknown action"}, 400)
                    return
                control.request_edit(name, action, edit.get("value"))
                self._json({"queued": [name, action]})
            elif self.path == "/api/upgrade":
                from firebot_web.analytics import enchants
                try:
                    order = enchants.order(json.loads(body or b"{}"))
                except ValueError:
                    order = None
                if order is None:
                    self._json({"error": "expected {kind, hero, slot, from}"}, 400)
                    return
                control.request_upgrade(order)
                self._json({"asked": order})
            elif self.path.startswith("/api/run/"):
                name = self.path.removeprefix("/api/run/")
                control.request_run(name)
                self._json({"requested": name})
            else:
                self._json({"error": "not found"}, 404)

    return Handler


def start(settings: Settings, control: Control, port: int, updater: Updater | None = None) -> ThreadingHTTPServer:
    """Serve the page. `updater` (with its checks started by the caller) answers /api/update*."""
    server = ThreadingHTTPServer(("127.0.0.1", port), make_handler(settings, control, updater))
    threading.Thread(target=server.serve_forever, name="settings-page", daemon=True).start()
    return server
