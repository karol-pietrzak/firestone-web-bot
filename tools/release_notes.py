"""Release notes for one version, from CHANGELOG.md: that version's section, then where to download it.

    python tools/release_notes.py v0.28.1 > notes.md

The release workflow uses this for the GitHub release, and the app's "What's new" shows its "- " lines.
Exits with an error when CHANGELOG.md has no section for the version, so a release is never made without one.
"""
from __future__ import annotations

import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
FOOTER = ("Download **FirestoneBot-mac.dmg** (macOS) or **FirestoneBot-windows.zip** (Windows) below. "
          "[All changes](https://github.com/karol-pietrzak/firestone-web-bot/blob/main/CHANGELOG.md) · "
          "[Privacy](https://github.com/karol-pietrzak/firestone-web-bot#privacy)")


def section(changelog: str, version: str) -> str | None:
    """The text under "## <version> — <date>" up to the next "## ", without the heading."""
    version = version.lstrip("v")
    m = re.search(rf"^## {re.escape(version)}\b.*?$\n(.*?)(?=^## |\Z)", changelog, re.M | re.S)
    return m.group(1).strip() if m else None


def notes(version: str, changelog: str | None = None) -> str:
    text = section(changelog if changelog is not None else (ROOT / "CHANGELOG.md").read_text(encoding="utf-8"),
                   version)
    if not text:
        raise SystemExit(f"CHANGELOG.md has no section for {version}: add one before tagging.")
    return f"{text}\n\n{FOOTER}\n"


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    print(notes(sys.argv[1]), end="")
