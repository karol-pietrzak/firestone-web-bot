"""Release notes come from CHANGELOG.md (2026-12-12): one section per version, readable by players."""
import importlib.util
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location("release_notes", ROOT / "tools/release_notes.py")
rn = importlib.util.module_from_spec(spec)
spec.loader.exec_module(rn)

LOG = """# Changelog

## 0.2.0 — 2026-12-12

### New
- Languages.

### Fixed
- A fix.

## 0.1.0 — 2026-12-01

### New
- First.
"""


def test_section_of_one_version():
    out = rn.notes("v0.2.0", LOG)
    assert out.startswith("### New\n- Languages.") and "- A fix." in out and "First" not in out
    assert "Download **FirestoneBot-mac.dmg**" in out and "SignPath" not in out
    assert rn.notes("0.1.0", LOG).startswith("### New\n- First.")


def test_no_release_without_a_section():
    with pytest.raises(SystemExit):
        rn.notes("v9.9.9", LOG)


def test_the_newest_tag_has_a_section():
    import subprocess
    tag = subprocess.run(["git", "describe", "--tags", "--abbrev=0"], capture_output=True, text=True,
                         cwd=ROOT).stdout.strip()
    if tag:
        assert rn.section((ROOT / "CHANGELOG.md").read_text(encoding="utf-8"), tag)
