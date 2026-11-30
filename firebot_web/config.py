import os
import sys
from dataclasses import dataclass
from pathlib import Path

import yaml

# True inside the packaged app (PyInstaller). Code and images are then read-only, inside the bundle.
FROZEN = bool(getattr(sys, "frozen", False))
BUNDLE = Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parent.parent))


def _data_home() -> Path:
    """Where settings, logs, the schedule and the bot's Chrome profile live.

    Running from source: the project folder (as before). Packaged app: the user's application data folder,
    because an installed app can't write next to its own code.
    """
    if not FROZEN:
        return Path(__file__).resolve().parent.parent
    if sys.platform == "darwin":
        base = Path.home() / "Library" / "Application Support"
    elif sys.platform == "win32":
        base = Path(os.environ.get("APPDATA", Path.home()))
    else:
        base = Path(os.environ.get("XDG_DATA_HOME", Path.home() / ".local" / "share"))
    home = base / "FirestoneBot"
    home.mkdir(parents=True, exist_ok=True)
    return home


ROOT = _data_home()
CONFIG_PATH = ROOT / "config.yaml"
DEFAULT_GAME_URL = "https://armorgames.com/firestone-idle-rpg-game/18485"


def _default_chrome() -> str:
    if sys.platform == "win32":
        for base in (os.environ.get("PROGRAMFILES", r"C:\Program Files"),
                     os.environ.get("PROGRAMFILES(X86)", r"C:\Program Files (x86)"),
                     os.environ.get("LOCALAPPDATA", "")):
            for exe in (r"Google\Chrome\Application\chrome.exe", r"Microsoft\Edge\Application\msedge.exe"):
                path = Path(base) / exe
                if path.exists():
                    return str(path)
        return r"C:\Program Files\Google\Chrome\Application\chrome.exe"
    return "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome"


DEFAULT_CHROME = _default_chrome()


@dataclass(frozen=True)
class BrowserConfig:
    game_url: str
    chrome_path: str
    profile_dir: Path
    debug_port: int
    window_width: int
    window_height: int


def load_browser_config(path: Path = CONFIG_PATH) -> BrowserConfig:
    raw = (yaml.safe_load(path.read_text()) if path.exists() else None) or {}
    browser = raw.get("browser", {})
    return BrowserConfig(
        game_url=(browser.get("game_url") or DEFAULT_GAME_URL).strip(),
        chrome_path=browser.get("chrome_path") or DEFAULT_CHROME,
        profile_dir=ROOT / browser.get("profile_dir", ".chrome-profile"),
        debug_port=int(browser.get("debug_port", 9222)),
        window_width=int(browser.get("window_width", 1340)),
        window_height=int(browser.get("window_height", 1000)),
    )
