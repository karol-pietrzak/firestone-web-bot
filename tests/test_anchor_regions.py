"""Screen anchors are looked for only near where they sit: the positions must match the template cutter."""

import sys
from pathlib import Path

import cv2

from firebot_web.vision import vision as v

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tools"))
import make_templates  # noqa: E402


def test_every_screen_anchor_has_its_place():
    cut = {name: rect for name, _, rect in make_templates.TEMPLATES if name.startswith("screen_")}
    assert v.anchors() == cut


def test_anchored_search_finds_the_same_screen_as_a_full_search():
    for name in ("alchemist_free", "main_bells", "map_running_bars", "library", "guild"):
        img = cv2.imread(str(ROOT / "tests" / "fixtures" / f"{name}.png"))
        anchored = v.recognise(img)
        place = v.anchor_region
        v.anchor_region = lambda _name: None
        try:
            assert v.recognise(img) == anchored, name
        finally:
            v.anchor_region = place
