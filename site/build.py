"""Build the GitHub Pages site: site/src/page.html filled with each language's texts (site/src/i18n/*.json) into
OUT/index.html (English) and OUT/pl/index.html, plus site/assets. Each <img> gets its picture's real size (the
screenshots are taken at 2x, so half of it), so the page doesn't jump while they load.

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


def build(out: Path) -> None:
    if out.exists():
        shutil.rmtree(out)
    shutil.copytree(SITE / "assets", out / "assets")
    for lang, folder in LANGS.items():
        target = out / folder / "index.html"
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(render(lang, out), encoding="utf-8")
    (out / ".nojekyll").write_text("")
    print(f"built {out}")


if __name__ == "__main__":
    build(Path(sys.argv[1] if len(sys.argv) > 1 else "_site").resolve())
