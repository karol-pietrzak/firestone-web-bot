"""The page's choices kept by the bot (data/ui_prefs.json)."""

from firebot_web.ui import prefs


def test_known_keys_kept_across_loads_the_rest_ignored(tmp_path):
    f = tmp_path / "ui_prefs.json"
    assert prefs.load(f) == {}
    prefs.update({"dailyHidden": '["Gold"]', "dailyFlip": "1", "other": "x", "folded": 5}, f)
    prefs.update({"dailyFlip": "0"}, f)
    assert prefs.load(f) == {"dailyHidden": '["Gold"]', "dailyFlip": "0"}
    prefs.update({"folded": "x" * (prefs.MAX_VALUE + 1)}, f)
    assert "folded" not in prefs.load(f)
