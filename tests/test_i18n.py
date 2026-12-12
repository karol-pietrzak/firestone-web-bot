"""Languages and the game's letters for big numbers (2026-12-12)."""
import json
import re
import shutil
import subprocess
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest

from firebot_web.ui import server
from tests.test_server import call, running  # noqa: F401  (fixture)

ROOT = Path(__file__).resolve().parents[1]
I18N = ROOT / "firebot_web/ui/i18n"
LANGS = ["pl", "pt", "es", "de", "uk", "tlh"]


def english() -> dict:
    out = subprocess.run([sys.executable, str(ROOT / "tools/i18n_strings.py")], capture_output=True, text=True,
                         encoding="utf-8", check=True).stdout
    return json.loads(out)


@pytest.mark.parametrize("lang", LANGS)
def test_every_text_is_translated_with_its_placeholders(lang):
    # A text added to the page, the settings or a log line without translations fails here: run
    # tools/i18n_strings.py and translate the new keys.
    en, tr = english(), json.loads((I18N / f"{lang}.json").read_text(encoding="utf-8"))
    assert sorted(set(en) - set(tr)) == []
    ph = lambda s: sorted(re.findall(r"\{\d\}", s))
    assert [k for k, v in tr.items() if not v.strip() or ph(k) != ph(v)] == []


def js(expr: str) -> str:
    page = (ROOT / "firebot_web/ui/page.html").read_text(encoding="utf-8")
    code = re.search(r"(function letters\(.*?\n}\nfunction bigNumbers\(.*?\n})", page, re.S).group(1)
    return subprocess.run(["node", "-e", f"let NUMBERS='letters';{code};console.log({expr})"], capture_output=True,
                          text=True, encoding="utf-8", check=True).stdout.strip()


@pytest.mark.skipif(shutil.which("node") is None, reason="needs node")
def test_letters_match_the_game():
    # The game's settings: "42aa -> 4,2e16"; seen with it off: gold 3.80e990 as "3.8mn"-ish, costs "9.3mn".
    assert js("letters(4.2, 16)") == "42.0aa"
    assert js("letters(3.80, 990)") == "3.8mn"
    assert js("letters(9.3, 990)") == "9.3mn" and js("letters(2.8, 991)") == "28.0mn"
    assert js("[letters(1.5, 3), letters(2, 6), letters(7.1, 9), letters(1, 12), letters(1, 15)].join()") == \
        "1.5K,2.0M,7.1B,1.0T,1.0aa"
    assert js("letters(1, 2042)") == "100.0zz" and js("letters(1, 2043)") == "1.0aaa"
    assert js("bigNumbers('Gold 3.80e990, stage 1462, ×2.1e+5')") == "Gold 3.8mn, stage 1462, ×210.0K"


def test_display_follows_the_game_setting(running, monkeypatch):  # noqa: F811
    base, control, _ = running
    control.snapshot = SimpleNamespace(get=lambda name: [1, {"sciNot": False}] if name == "AccountDataLoad" else None)
    assert call(base + "/api/display") == (200, {"language": "en", "numbers": "letters"})
    assert call(base + "/api/config", {"bot": {"language": "pl", "number_format": "scientific"}})[0] == 200
    assert call(base + "/api/display") == (200, {"language": "pl", "numbers": "scientific"})
    status, body = call(base + "/i18n/pl.json")
    assert status == 200 and body["Settings"]
    assert call(base + "/i18n/../config.json")[0] == 404 and call(base + "/i18n/xx.json")[0] == 404
    assert server.game_sci_notation(SimpleNamespace(get=lambda name: None)) is True
