"""The level's experience: reading the profile's bar and each run's gain."""

from datetime import datetime

import cv2

from firebot_web.analytics import xp

T0 = datetime(2026, 12, 22, 12, 0).timestamp()


def at(minutes, level, have, need):
    return {"t": T0 + minutes * 60, "level": level, "have": have, "need": need}


def test_parse_xp():
    assert xp.parse_xp("569.73/6,445XP") == (569.73, 6445.0)
    assert xp.parse_xp("1.5K/2M XP") == (1500.0, 2e6)
    assert xp.parse_xp("12/") is None and xp.parse_xp("9/5") is None and xp.parse_xp("") is None


def test_profile_fixture_reads():
    from firebot_web.vision import vision as v
    img = cv2.imread("tests/fixtures/profile.png")
    assert xp.parse_xp(v.read_text(img, xp.PROFILE_XP, whitelist="0123456789.,/XPeKMB")) == (569.73, 6445.0)
    assert xp.parse_level(v.read_text(img, xp.PROFILE_LEVEL, whitelist="0123456789Level: ")) == 255


def test_a_mostly_filled_bar_reads():
    from firebot_web.vision import vision as v
    img = cv2.imread("tests/fixtures/profile_xp_big.png")      # only the level and the bar kept
    assert xp.parse_xp(v.read_white_text(img, xp.PROFILE_XP, whitelist="0123456789.,/XPeKMB")) == (10807.74, 12485.0)
    assert xp.parse_level(v.read_text(img, xp.PROFILE_LEVEL, whitelist="0123456789Level: ")) == 361


def test_gain_in_one_level_and_across_levels():
    rs = [at(0, 360, 100, 1000), at(120, 360, 700, 1000)]
    g = xp.gained(rs, T0, T0 + 120 * 60)
    assert g["gained"] == 600 and g["per_hour"] == 300 and g["whole"] and g["levels"] == 0
    rs = [at(0, 360, 900, 1000), at(60, 361, 500, 1100), at(240, 362, 50, 1200)]
    assert xp.gained(rs, T0, T0 + 240 * 60)["gained"] == 100 + 1100 + 50


def test_unknown_without_two_readings_or_a_skipped_level_size():
    assert xp.gained([at(0, 360, 100, 1000)], T0, T0 + 3600) is None
    rs = [at(0, 360, 900, 1000), at(240, 362, 50, 1200)]          # level 361's size never read
    assert xp.gained(rs, T0, T0 + 240 * 60) is None


def test_partial_runs_marked_and_attached(tmp_path):
    path = tmp_path / "xp.jsonl"
    for r in [at(60, 360, 100, 1000), at(90, 360, 400, 1000), at(300, 360, 900, 1000)]:
        xp.record(r, path)
    runs = [{"start": datetime.fromtimestamp(T0).isoformat(), "end": datetime.fromtimestamp(T0 + 4 * 3600).isoformat()},
            {"start": datetime.fromtimestamp(T0 + 4 * 3600).isoformat(),
             "end": datetime.fromtimestamp(T0 + 8 * 3600).isoformat()}]
    a, b = xp.with_xp(runs, path)
    assert a["xp"]["gained"] == 300 and not a["xp"]["whole"]    # first reading an hour in
    assert "xp" not in b                                         # one reading only: unknown


def test_a_misread_level_size_gives_way_to_the_one_read_most(tmp_path):
    f = tmp_path / "xp.jsonl"
    for r in [at(0, 362, 5000, 12555), at(30, 362, 6000, 12555), at(60, 362, 7000, 12555), at(90, 362, 8000, 32555)]:
        xp.record(r, f)
    assert {r["need"] for r in xp.load(f)} == {12555}
    assert xp.sizes(xp.load(f)) == {362: 12555}
