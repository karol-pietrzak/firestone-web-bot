"""The site (site/): both languages have every text, and the build fills every placeholder and picture size."""

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "site"))
import build  # noqa: E402


def test_both_languages_have_the_same_texts():
    en = json.loads((ROOT / "site/src/i18n/en.json").read_text(encoding="utf-8"))
    pl = json.loads((ROOT / "site/src/i18n/pl.json").read_text(encoding="utf-8"))
    assert set(en) == set(pl)


def test_the_build_fills_every_placeholder(tmp_path):
    build.build(tmp_path / "out")
    for page in (tmp_path / "out/index.html", tmp_path / "out/pl/index.html"):
        text = page.read_text(encoding="utf-8")
        assert "{{" not in text and "/Users/" not in text
        for src in build._IMG.findall(text):
            assert (page.parent / src).resolve().exists(), src
