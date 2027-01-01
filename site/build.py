"""Build the GitHub Pages site: site/src/page.html filled with each language's texts (site/src/i18n/*.json) into
OUT/index.html (English) and OUT/pl/index.html, plus site/assets. Each <img> gets its picture's real size (the
screenshots are taken at 2x, so half of it), so the page doesn't jump while they load.

Each site/src/unlisted/NAME.md becomes OUT/NAME/index.html: a page no other page links to, which asks search engines
not to list it. Anyone with its address, or reading this repo, can open it.

    python site/build.py [OUT]        (default: _site)
"""

from __future__ import annotations

import html
import json
import re
import shutil
import sys
from pathlib import Path

from PIL import Image

SITE = Path(__file__).resolve().parent
LANGS = {"en": "", "pl": "pl"}      # language -> folder
_KEY = re.compile(r"\{\{(\w+)\}\}")
_IMG = re.compile(r'<img src="([^"]+)" width="\d+" height="\d+"')


def texts(lang: str) -> dict[str, str]:
    return json.loads((SITE / "src" / "i18n" / f"{lang}.json").read_text(encoding="utf-8"))


def render(lang: str, out: Path) -> str:
    t = texts(lang)
    page = (SITE / "src" / "page.html").read_text(encoding="utf-8")
    missing = sorted({k for k in _KEY.findall(page) if k not in t})
    if missing:
        raise SystemExit(f"{lang}: no text for {', '.join(missing)}")
    page = _KEY.sub(lambda m: html.escape(t[m.group(1)], quote=True), page)
    root = out / LANGS[lang]

    def sized(m: re.Match) -> str:
        src = m.group(1)
        with Image.open((root / src).resolve()) as im:
            w, h = im.size
        return f'<img src="{src}" width="{w // 2}" height="{h // 2}"'

    return _IMG.sub(sized, page)


def _inline(text: str) -> str:
    return re.sub(r"\*\*(.+?)\*\*", r"<strong>\1</strong>", html.escape(text.strip(), quote=False))


def _table(lines: list[str]) -> str:
    """A Markdown table; a column whose rule ends in ":" is right-aligned (numbers)."""
    rows = [[c.strip() for c in line.strip().strip("|").split("|")] for line in lines]
    css = [' class="amount"' if c.endswith(":") else "" for c in rows[1]]

    def row(cells: list[str], tag: str) -> str:
        return "<tr>" + "".join(f"<{tag}{k}>{_inline(c)}</{tag}>" for c, k in zip(cells, css)) + "</tr>"

    body = "\n".join(row(r, "td") for r in rows[2:])
    return f'<div class="table-scroll"><table>\n<thead>{row(rows[0], "th")}</thead>\n<tbody>\n{body}\n</tbody></table></div>'


def markdown(text: str) -> tuple[str, str]:
    """(title, HTML) of the Markdown the unlisted pages use: headings, paragraphs, "- " lists, tables, bold."""
    title, out = "", []
    for block in re.split(r"\n\s*\n", text.strip()):
        lines = block.splitlines()
        if m := re.match(r"(#{1,3}) (.+)", block):
            level = len(m.group(1))
            title = title or m.group(2).strip()
            out.append(f"<h{level}>{_inline(m.group(2))}</h{level}>")
        elif block.startswith("|"):
            out.append(_table(lines))
        elif block.startswith("- "):
            items = re.split(r"\n- ", block[2:])
            out.append("<ul>" + "".join(f"<li>{_inline(' '.join(i.split()))}</li>" for i in items) + "</ul>")
        else:
            out.append(f"<p>{_inline(' '.join(block.split()))}</p>")
    return title, "\n".join(out)


def render_unlisted(source: Path) -> str:
    title, body = markdown(source.read_text(encoding="utf-8"))
    page = (SITE / "src" / "unlisted.html").read_text(encoding="utf-8")
    return page.replace("{{title}}", html.escape(title, quote=True)).replace("{{body}}", body)


def build(out: Path) -> None:
    if out.exists():
        shutil.rmtree(out)
    shutil.copytree(SITE / "assets", out / "assets")
    for lang, folder in LANGS.items():
        target = out / folder / "index.html"
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(render(lang, out), encoding="utf-8")
    for source in sorted((SITE / "src" / "unlisted").glob("*.md")):
        target = out / source.stem / "index.html"
        target.parent.mkdir()
        target.write_text(render_unlisted(source), encoding="utf-8")
    (out / ".nojekyll").write_text("")
    print(f"built {out}")


if __name__ == "__main__":
    build(Path(sys.argv[1] if len(sys.argv) > 1 else "_site").resolve())
