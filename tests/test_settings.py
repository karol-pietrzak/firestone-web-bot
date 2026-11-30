import yaml

from firebot_web.settings import SECTIONS, Settings, coerce, normalise


def field(section_key, key):
    section = next(s for s in SECTIONS if s.key == section_key)
    return next(f for f in section.fields if f.key == key)


def test_coerce_clamps_and_types():
    f = field("bot", "free_speedup_seconds")
    assert coerce(f, "500") == 180.0 and coerce(f, -3) == 0.0 and coerce(f, "x") == 170
    assert coerce(field("tasks.map_missions", "enabled"), "true") is True
    assert coerce(field("tasks.free_pickaxes", "pickaxe_claim_threshold"), 99) == 30


def test_coerce_choice_and_multi():
    g = field("tasks.guardian_training", "guardian_index")
    assert coerce(g, 2) == 2 and coerce(g, "2") == 2 and coerce(g, None) is None and coerce(g, 9) is None
    r = field("tasks.alchemist", "resources")
    assert coerce(r, [0, "2", 7, 0]) == [0, 2]
    assert coerce(r, "1, 2") == [1, 2]


def test_normalise_fills_defaults_and_keeps_unknown():
    out = normalise({"browser": {"game_url": "u"}, "tasks": {"map_missions": {"enabled": False}}})
    assert out["browser"] == {"game_url": "u"}
    assert out["tasks"]["map_missions"] == {"enabled": False, "mission_time_order": "desc"}
    assert out["tasks"]["alchemist"]["enabled"] is False
    assert out["bot"]["scan_interval"] == 5.0


def test_update_writes_file_and_reloads(tmp_path):
    path = tmp_path / "config.yaml"
    path.write_text(yaml.safe_dump({"browser": {"game_url": "u"}}))
    s = Settings(path)
    s.update({"tasks.alchemist": {"enabled": True, "resources": [1]}, "nonsense": {"x": 1}})
    saved = yaml.safe_load(path.read_text())
    assert saved["tasks"]["alchemist"] == {"enabled": True, "resources": [1]}
    assert saved["browser"] == {"game_url": "u"} and "nonsense" not in saved
    # An edit made by hand is picked up.
    saved["tasks"]["alchemist"]["enabled"] = False
    path.write_text(yaml.safe_dump(saved))
    import os
    os.utime(path, (1, 1))
    assert s.reload_if_changed()
    assert s.section("tasks.alchemist")["enabled"] is False


def test_bad_yaml_keeps_last_good_settings(tmp_path):
    import os
    path = tmp_path / "config.yaml"
    path.write_text(yaml.safe_dump({"bot": {"scan_interval": 30}}))
    s = Settings(path)
    path.write_text("bot: [unclosed")
    os.utime(path, (5, 5))
    assert s.reload_if_changed() is False
    assert s.section("bot")["scan_interval"] == 30.0


def test_infinite_number_falls_back():
    assert coerce(field("bot", "ui_port"), float("inf")) == 8787
