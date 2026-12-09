"""The app's version: written into _version.py by the build (the git tag), else asked from git, else "dev"."""

from __future__ import annotations

import subprocess
from pathlib import Path


def version() -> str:
    try:
        from firebot_web._version import VERSION  # type: ignore[import-not-found]
        return VERSION
    except ImportError:
        pass
    try:
        out = subprocess.run(["git", "describe", "--tags", "--always", "--dirty"], capture_output=True,
                             text=True, timeout=3, cwd=Path(__file__).resolve().parent)
        return out.stdout.strip() or "dev"
    except (OSError, subprocess.SubprocessError):
        return "dev"
