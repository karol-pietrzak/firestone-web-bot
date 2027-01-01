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


def test_unlisted_pages_are_built_but_linked_from_nowhere(tmp_path):
    out = tmp_path / "out"
    build.build(out)
    names = [p.stem for p in (ROOT / "site/src/unlisted").glob("*.md")]
    for name in names:
        text = (out / name / "index.html").read_text(encoding="utf-8")
        assert "noindex" in text and "{{" not in text
        for other in out.rglob("*"):
            if other.suffix in (".html", ".js", ".css") and other.parent.name != name:
                assert name not in other.read_text(encoding="utf-8"), other


def test_markdown_tables_lists_and_escapes():
    title, body = build.markdown("# A & B\n\n| # | Who |\n|---:|---|\n| 1 | <x> |\n| | **All** |\n\n- one\n  more\n- two")
    assert title == "A & B" and "<h1>A &amp; B</h1>" in body
    assert '<td class="amount">1</td><td>&lt;x&gt;</td>' in body
    assert '<td class="amount"></td><td><strong>All</strong></td>' in body
    assert "<li>one more</li><li>two</li>" in body
