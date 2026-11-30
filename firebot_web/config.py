from dataclasses import dataclass
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parent.parent
DEFAULT_CHROME = "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome"


@dataclass(frozen=True)
class BrowserConfig:
    game_url: str
    chrome_path: str
    profile_dir: Path
    debug_port: int
    window_width: int
    window_height: int


def load_browser_config(path: Path = ROOT / "config.yaml") -> BrowserConfig:
    raw = yaml.safe_load(path.read_text()) or {}
    browser = raw.get("browser", {})
    url = (browser.get("game_url") or "").strip()
    if not url:
        raise SystemExit(f"Set browser.game_url in {path} to the Armor Games page of the game.")
    return BrowserConfig(
        game_url=url,
        chrome_path=browser.get("chrome_path") or DEFAULT_CHROME,
        profile_dir=ROOT / browser.get("profile_dir", ".chrome-profile"),
        debug_port=int(browser.get("debug_port", 9222)),
        window_width=int(browser.get("window_width", 1340)),
        window_height=int(browser.get("window_height", 1000)),
    )
