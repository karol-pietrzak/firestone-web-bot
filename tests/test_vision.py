"""Regression tests on real game screenshots (tests/fixtures, 1280x720)."""

from datetime import timedelta
from pathlib import Path

import cv2
import pytest

from firebot_web.net.protocol import parse_incoming, parse_outgoing
from firebot_web.tasks.map_missions import _panel_entries
from firebot_web.vision import vision as v

F = Path(__file__).parent / "fixtures"


def img(name):
    return cv2.imread(str(F / f"{name}.png"))


@pytest.mark.parametrize("shot,screen", [
    ("back3", "main"), ("main_desert", "main"), ("main_shifted", "main"), ("after_close", "town"), ("map", "map"),
    ("mission_preview", "mission_preview"), ("library", "library"), ("magic", "magic_quarter"),
    ("alchemist", "alchemist"), ("rituals", "oracle"), ("engineer", "engineer_menu"), ("engineer2", "engineer"),
    ("guild", "guild"), ("expeditions2", "expeditions"), ("market", "store"), ("store_weekly", "store"), ("store_checkin", "store"), ("warfront", "warfront"),
    ("town", "chaos_rift"),  # (named town, but it is the Chaos Rift boss screen)
    # A reward tooltip over the preview's title: the preview's own X still tells it from the map.
    ("mission_preview_tooltip", "mission_preview"), ("mission_preview_running_tooltip", "mission_preview"),
    ("map_gem_confirm", None),  # a gem confirmation over the map is not the map
])
def test_recognise(shot, screen):
    assert v.recognise(img(shot)) == screen


@pytest.mark.parametrize("shot,rect,want", [
    ("engineer2", (1003, 478, 1160, 512), "1:49:50"),
    ("magic", (678, 530, 860, 565), "1:51:11"),
    ("warfront", (20, 520, 185, 555), "1:59:11"),
    ("mission_preview", (660, 527, 810, 555), "4:02:13"),
    ("library", (160, 662, 300, 688), "0:52:45"),
    ("map", (40, 684, 275, 710), "5:59:14"),
])
def test_timers(shot, rect, want):
    assert str(v.read_duration(img(shot), rect)) == want


def test_map_panel():
    got = [str(r) for _, r in _panel_entries(img("mission2_started"))]
    assert got == ["0:52:23", "2:57:16", "4:01:50"]
    assert [str(r) for _, r in _panel_entries(img("map_live"))] == ["0:31:35", "2:36:29", "3:41:03"]


def test_buttons():
    assert not v.is_active(img("engineer2"), (1003, 450, 1160, 515))       # claim on cooldown
    assert v.is_green(img("mission_preview"), (640, 572, 815, 628))         # free start
    assert not v.is_green(img("mission_preview"), (840, 572, 1015, 628))    # paid "complete instantly"
    assert v.has(img("map"), "map_idle_banner") and not v.has(img("mission2_started"), "map_idle_banner")


def test_close_button_prefers_popup():
    assert v.find_close_button(img("mission_preview")) == (1023, 148)
    assert v.find_close_button(img("back3")) is None


def test_warfront_recognised_at_any_campaign_level():
    # The reference picture once held the level's number: at level 20 the screen was lost (2026-12-30).
    for shot in ("warfront", "warfront_level20"):
        assert v.recognise(img(shot)) == "warfront"
        assert max(v.match(img(shot), f"screen_{n}")[0] for n in ("warfront", "warfront_alt")) > 0.95
    assert v.recognise(img("wm_daily")) == "wm_daily"          # the popup over it, with the words dimmed


def test_pin_candidates_cover_idle_missions():
    pins = v.find_pin_candidates(img("map"))
    for x, y in [(387, 382), (581, 306), (543, 244), (440, 509), (613, 408), (705, 539), (820, 200)]:
        assert any(abs(p.x - x) < 12 and abs(p.y - y) < 12 for p in pins), (x, y)


def test_map_framing():
    from firebot_web.tasks.map_missions import LABEL_HOME, land_centre, zoom_knob_x

    framed = img("map_framed")
    score, point = v.match(framed, "map_label")
    assert score > 0.95 and point == LABEL_HOME
    assert zoom_knob_x(framed) is None                      # fully zoomed out
    assert 950 <= zoom_knob_x(img("map_zoomed_in")) <= 1010
    assert zoom_knob_x(img("map_slightly_zoomed")) == 899   # 8 px of zoom: the fill hides under the knob
    for shot in ("map", "map_label_covered", "map_live", "map_pushed_up", "map_raised", "map_rank_vanquisher"):
        assert zoom_knob_x(img(shot)) is None, shot
    assert v.match(img("map_pushed_up"), "map_label")[0] > 0.95   # still found when the map is off-centre
    assert land_centre(framed) is not None
    assert not any(p.x < 200 for p in v.find_pin_candidates(framed))   # nothing under the panel


def test_durations():
    assert v.parse_duration("2:00", short_is_hm=True) == timedelta(hours=2)
    assert v.parse_duration("52:23") == timedelta(minutes=52, seconds=23)
    assert v.parse_duration("6d 14:31", short_is_hm=True) == timedelta(days=6, hours=14, minutes=31)


def test_protocol():
    m = parse_incoming(0, '{"Function":"MapMissionsReplies","SubFunction":"StartMapMissionReply","Data":[16]}')
    assert (m.name, m.data) == ("StartMapMissionReply", [16])
    m = parse_incoming(0, '{"Function":"X","SubFunction":"Y","Data":["{\\"a\\":1}", 5]}')
    assert m.data == [{"a": 1}, 5]
    m = parse_outgoing(0, "StartMapMission|==|SESSION|==|USER|==|16|-+-|Server|-+-|914")
    assert (m.name, m.args) == ("StartMapMission", ["16"])


# --- added with the remaining tasks -------------------------------------------------------------

from firebot_web.tasks.fillers import AutoSkill, SKILL_BUTTONS, SKILL_READY_BRIGHTNESS
from firebot_web.tasks.more import Alchemist, available_talents, free_window


def test_more_screens():
    assert v.recognise(img("supplies")) == "guild_market"
    assert v.recognise(img("guild_market")) == "guild_market"
    assert v.recognise(img("research_free")) == "library"


def test_green_buttons_only_free_ones():
    assert v.find_green_buttons(img("mission_preview"), (250, 130, 1030, 640)) == [(727, 600)]   # not the gem one
    assert v.find_green_buttons(img("map_rewards"), (255, 135, 1025, 485)) == [(639, 430)]       # Okay
    assert v.find_green_buttons(img("research_claim"), (10, 600, 925, 712))                       # Claim
    assert v.find_green_buttons(img("research_preview"), (420, 492, 870, 570)) == [(525, 527)]   # Research only
    assert v.find_green_buttons(img("library"), (10, 600, 925, 712)) == []                        # paid speed-ups


def test_research_talents():
    assert v.has(img("research_free"), "research_select") and not v.has(img("library"), "research_select")
    assert len(available_talents(img("research_free"), (100, 120, 1140, 590))) == 2
    assert available_talents(img("library"), (100, 120, 1140, 590)) == []   # both running (gold)


def test_research_tree_two_with_short_bars():
    # Skip stage 4/20 and All main attributes 9/50: almost no yellow fill; Firestone Finder is running.
    shot = img("research_tree2")
    assert v.recognise(shot) == "library" and v.has(shot, "research_select")
    assert available_talents(shot, (100, 120, 1140, 590)) == [(252, 173), (252, 347)]


def test_library_on_meteorite_tab():
    shot = img("research_meteorite")
    assert v.recognise(shot) == "meteorite"
    assert available_talents(shot, (100, 120, 1140, 590)) == []


def test_skill_brightness():
    lit = [v.brightness(img("back3"), (x - 14, y - 16, x + 14, y + 16)) > SKILL_READY_BRIGHTNESS
           for x, y in SKILL_BUTTONS]
    assert lit == [True, False, False]


def test_settings_parsing():
    assert AutoSkill({"combo": "1, 2,x,3,9"}).combo == [1, 2, 3]
    assert Alchemist({"resources": [0, 2, 5]}).resources == [0, 2]
    assert free_window({"free_speedup_seconds": 999}).total_seconds() == 180


@pytest.mark.parametrize("shot,rect,safe", [
    ("mission_preview", (640, 572, 815, 628), True),     # green Start mission
    ("mission_preview", (840, 572, 1015, 628), False),   # orange gem "Complete instantly"
    ("research_preview", (420, 492, 632, 562), True),    # green Research
    ("research_preview", (650, 492, 860, 562), False),   # orange gem "Complete instantly"
    ("library", (335, 615, 450, 695), False),            # orange gem "Speed up"
    ("alchemist", (555, 490, 698, 565), False),          # orange gem "Speed up" on a running experiment
    ("alchemist", (795, 500, 953, 548), False),          # grey: can't afford
    ("engineer2", (1003, 450, 1160, 515), False),        # grey: cooling down
    ("store_checkin", (852, 604, 976, 640), False),      # grey: already checked in
    ("research_claim", (335, 628, 450, 682), True),      # green Claim
])
def test_free_button(shot, rect, safe):
    assert v.is_free_button(img(shot), rect) is safe


def test_dimmed_screen_is_not_recognised():
    dim = (img("back3") * 0.45).astype("uint8")   # what a popup's dark overlay does to the screen behind
    assert v.recognise(dim) is None


def test_map_claim_button_not_progress_bar():
    shot = img("map_claim_and_running")
    from firebot_web.tasks.map_missions import CLAIM_MIN_HEIGHT, PANEL_AREA
    assert v.find_green_buttons(shot, PANEL_AREA, min_height=CLAIM_MIN_HEIGHT) == [(116, 214)]  # "Claim"
    # A running mission's green bar joined to its round icon is not a Claim (overnight: it opened previews).
    assert v.find_green_buttons(img("map_running_bars"), PANEL_AREA, min_height=CLAIM_MIN_HEIGHT) == []
    # The running mission's preview offers only red Cancel and orange gem Speed up: nothing to press.
    assert v.find_green_buttons(shot, (255, 135, 1025, 570)) == []
    assert not v.is_free_button(shot, (636, 496, 818, 560))                        # red Cancel
    assert not v.is_free_button(shot, (836, 496, 1018, 560))                       # gem Speed up


def test_expedition_and_ritual_timers():
    e = img("expedition_running")
    assert str(v.read_duration(e, (300, 222, 630, 250))) == "0:40:58"
    assert str(v.read_duration(e, (690, 95, 790, 122), short_is_hm=True)) == "2:05:09"
    assert v.find_green_buttons(e, (250, 130, 1030, 670)) == []    # grey Claim / Start, red X: nothing
    r = img("rituals_running")
    assert str(v.read_duration(r, (950, 315, 1210, 360))) == "0:39:55"
    assert v.find_green_buttons(r, (940, 385, 1220, 620)) == []    # grey Start: nothing


def test_upgrade_milestone_reading():
    from firebot_web.tasks.fillers import UPGRADE_CARDS, card_affordable, card_cost, parse_cost
    m, x10 = img("upgrade_milestone"), img("upgrade_x10")
    assert v.has(m, "upgrade_mode_milestone", (1100, 600, 1280, 720))
    assert not v.has(x10, "upgrade_mode_milestone", (1100, 600, 1280, 720))
    assert [card_affordable(x10, c) for c in UPGRADE_CARDS] == [True] * 6 + [False]
    assert round(card_cost(m, UPGRADE_CARDS[0]), 3) == round(parse_cost("1.3e431"), 3)
    assert parse_cost("7.1e433") > parse_cost("1.3e431") > parse_cost("12500")


def test_temple_reading():
    from firebot_web.tasks.temple import CONFIRM, EMPOWER, POPUP_EMPOWER, RUN_TIME, popup_gain
    t = img("temple")
    assert v.recognise(t) == "temple"
    assert v.find_green_buttons(t, EMPOWER) == [(914, 336)]
    # The game's own offer decides: +0% on the popups the bot wrongly accepted on 2 Dec, +384.3% on 3 Dec.
    assert popup_gain(img("temple_popup_zero")) == 0
    assert popup_gain(img("temple_popup_gain")) == 384.3
    assert v.is_green(img("temple_popup_gain"), POPUP_EMPOWER)
    assert v.find_green_buttons(img("temple_confirm"), CONFIRM) == [(739, 479)]
    # "30:34" on the temple timer is 30 minutes (it was read as 30 hours).
    assert v.read_duration(img("temple_popup_zero"), RUN_TIME) == __import__("datetime").timedelta(minutes=30, seconds=34)


def test_offline_progress_popup_has_only_a_free_claim():
    shot = img("offline_progress")
    from firebot_web.game import POPUP_AREA
    assert v.find_close_button(shot) is None
    assert v.find_green_buttons(shot, POPUP_AREA) == [(639, 618)]


def test_upgrade_costs_read_on_every_card():
    from firebot_web.tasks.fillers import UPGRADE_CARDS, card_cost

    shot = img("main_fresh_run")     # after a new run: heroes at level 5, prices 69 / 33 / 2.8e430
    costs = [card_cost(shot, c) for c in UPGRADE_CARDS]
    assert [round(c, 2) for c in costs] == [1.84, 1.84, 1.84, 1.84, 1.52, 1.52, 430.45]


def test_farming_arrow():
    from firebot_web.tasks.fillers import stage_forward

    assert stage_forward(img("main_farming")) is not None
    for shot in ("main_boss_next", "main_fresh_run", "back3"):
        assert stage_forward(img(shot)) is None, shot


def test_boss_retried_even_when_nothing_was_bought(monkeypatch):
    import firebot_web.tasks.fillers as fl

    clicks = []

    class FakeGame:
        def shot(self):
            return "img"

        def click(self, point, wait=None):
            clicks.append(point)

    monkeypatch.setattr(fl.v, "recognise", lambda img: "main")
    monkeypatch.setattr(fl, "stage_forward", lambda img: (808, 25))
    up = fl.AutoUpgrade({"enabled": True, "slots": [0]})
    monkeypatch.setattr(up, "_cheapest_milestones", lambda game: 0)
    up.tick(FakeGame())
    assert clicks == [(808, 25)]


def test_timer_wait_skips_polling_inside_free_window():
    from datetime import datetime, timedelta
    from firebot_web.tasks.more import after_timer

    s = {"free_speedup_seconds": 170}
    soon = after_timer(timedelta(minutes=10), s) - datetime.now()
    assert timedelta(seconds=425) < soon < timedelta(seconds=435)       # back when the free window opens
    late = after_timer(timedelta(seconds=150), s) - datetime.now()
    assert timedelta(seconds=150) < late < timedelta(seconds=160)      # inside it: back when it ends


def test_upgrade_burst_buys_until_nothing_is_affordable(monkeypatch):
    import firebot_web.tasks.fillers as fl

    prices = {0: 3.0, 1: 1.0, 2: 2.0}
    gold = {"left": 4}

    class FakeGame:
        clicks = []

        def shot(self):
            return "img"

        def click(self, point, wait=None):
            slot = next(i for i, c in enumerate(fl.UPGRADE_CARDS) if (c[0] + c[2]) // 2 == point[0])
            self.clicks.append(slot)
            gold["left"] -= 1
            prices[slot] += 1.5

    monkeypatch.setattr(fl.v, "recognise", lambda img: "main")
    monkeypatch.setattr(fl, "card_affordable", lambda img, c: gold["left"] > 0 and fl.UPGRADE_CARDS.index(c) in prices)
    monkeypatch.setattr(fl, "card_cost", lambda img, c: prices[fl.UPGRADE_CARDS.index(c)])
    up = fl.AutoUpgrade({"enabled": True, "slots": [0, 1, 2]})
    monkeypatch.setattr(up, "_ensure_mode", lambda game, mode: True)
    game = FakeGame()
    assert up._cheapest_milestones(game) == 4
    assert game.clicks == [1, 2, 1, 0]        # always the cheapest at that moment
    assert not up._more


def test_upgrade_mode_max_is_told_apart():
    from firebot_web.tasks.fillers import MODE_AREA

    img = cv2.imread(str(F / "upgrade_max.png"))
    assert v.has(img, "upgrade_mode_max", MODE_AREA)
    assert not v.has(img, "upgrade_mode_milestone", MODE_AREA)


def test_upgrades_use_max_early_in_a_run():
    import time
    from types import SimpleNamespace

    from firebot_web.tasks.fillers import AutoUpgrade

    up = AutoUpgrade({"max_minutes_after_empower": 15})
    calls = []
    up._max_all = lambda game: calls.append("max")
    up._cheapest_milestones = lambda game: calls.append("milestone")
    up._retry_boss = lambda game: None
    game = SimpleNamespace(socket=SimpleNamespace(last_empowerment=time.time() - 5 * 60))
    up.tick(game)
    game.socket.last_empowerment = time.time() - 20 * 60
    up._last = 0
    up.tick(game)
    up.settings["max_minutes_after_empower"] = 0
    game.socket.last_empowerment = time.time()
    up._last = 0
    up.tick(game)
    assert calls == ["max", "milestone", "milestone"]


def test_upgrade_mode_x100_is_told_apart():
    from firebot_web.tasks.fillers import MODE_AREA

    assert v.has(cv2.imread(str(F / "upgrade_x100.png")), "upgrade_mode_x100", MODE_AREA)
    for other in ("upgrade_x10_mode.png", "upgrade_max.png", "upgrade_x10.png"):
        assert not v.has(cv2.imread(str(F / other)), "upgrade_mode_x100", MODE_AREA)


def test_upgrades_go_by_100_first_then_milestones(monkeypatch):
    """x100 does the bulk; milestones finish what's left; an unreadable price doesn't hide a card."""
    import firebot_web.tasks.fillers as fl

    state = {"mode": None, "x100": 3, "milestone": 2}   # clicks each mode can still pay for
    log = []

    class FakeGame:
        def shot(self):
            return None

        def click(self, point, wait=None):
            log.append(state["mode"])
            state[state["mode"]] -= 1

    up = fl.AutoUpgrade({"enabled": True, "slots": [0]})
    monkeypatch.setattr(fl.v, "recognise", lambda img: "main")
    monkeypatch.setattr(fl, "card_affordable", lambda img, c: state[state["mode"]] > 0)
    monkeypatch.setattr(fl, "card_cost", lambda img, c: None)
    monkeypatch.setattr(up, "_ensure_mode", lambda game, mode: state.update(mode=mode) or True)
    assert up._cheapest_milestones(FakeGame()) == 5
    assert log == ["x100"] * 3 + ["milestone"] * 2
    assert not up._more


def test_guardian_screen_in_both_layouts():
    """The panel moves when the guardian shown is the active one (no "Set active" button)."""
    from datetime import timedelta

    from firebot_web.tasks.simple import GuardianTraining

    g = GuardianTraining()
    for name, left in (("magic", timedelta(hours=1, minutes=51, seconds=11)),
                       ("magic_active", timedelta(hours=2, minutes=30, seconds=29))):
        shot = img(name)
        assert v.recognise(shot) == "magic_quarter"
        button, timer = g.rects(shot)
        assert not v.is_free_button(shot, button)          # greyed out: training is running
        assert v.read_duration(shot, timer) == left


def test_map_label_covered_by_long_list_still_framed():
    from firebot_web.tasks.map_missions import LABEL_HOME, LABEL_MIN_SCORE_HOME

    score, (x, y) = v.match(img("map_label_covered"), "map_label")
    assert score >= LABEL_MIN_SCORE_HOME and abs(x - LABEL_HOME[0]) <= 8 and abs(y - LABEL_HOME[1]) <= 8


def test_preview_left_open_is_not_the_map():
    # The old "random clicks": with a preview open, its buttons and rewards looked like pins.
    assert v.recognise(img("map_preview_open")) == "mission_preview"


@pytest.mark.parametrize("shot", ["map", "map_framed", "map_label_covered", "map_zoomed_in", "map_pushed_up"])
def test_drag_starts_on_open_sea(shot):
    from firebot_web.tasks.map_missions import _ocean, drag_point

    image = img(shot)
    for move in [(0, 0), (0, 300), (-200, -150)]:
        x, y = drag_point(image, move)
        assert _ocean(image)[y - 25:y + 25, x - 25:x + 25].mean() > 0.95
        assert all(abs(p.x - x) > 40 or abs(p.y - y) > 40 for p in v.find_pin_candidates(image))


def test_research_trees():
    from firebot_web.tasks.more import FirestoneResearch as R, available_talents, has_arrow, same_view

    busy, tree1 = img("research_tree2_busy"), img("research_tree1_max")
    assert has_arrow(busy, R.ARROWS["left"]) and has_arrow(busy, R.ARROWS["right"])
    assert not has_arrow(tree1, R.ARROWS["left"]) and has_arrow(tree1, R.ARROWS["right"])
    assert available_talents(tree1, R.TREE_AREA) == []                         # all maxed
    assert len(available_talents(busy, R.TREE_AREA)) == 4                      # running (gold) ones left out
    assert available_talents(img("research_tree2_scrolled"), R.TREE_AREA) == []   # all locked
    assert same_view(busy, busy, R.TREE_AREA) and not same_view(busy, img("research_tree2_scrolled"), R.TREE_AREA)


def test_popup_close_found_in_front_of_dimmed_screen():
    # "You need to complete tree II first": the dimmed big X behind it must not hide the popup's X.
    assert v.find_close_button(img("research_tree_locked")) == (934, 232)


def test_map_offset_from_reference():
    from firebot_web.tasks.map_missions import map_offset, view_shift

    def near(got, want):
        return got is not None and abs(got[0] - want[0]) <= 3 and abs(got[1] - want[1]) <= 3

    assert near(map_offset(img("map")), (0, 0))
    assert near(map_offset(img("map_pushed_up")), (413, -454))     # label far off its place
    lowered = map_offset(img("map_lowered_far"))                   # label off-screen, below
    assert lowered is not None and lowered[1] > 400
    dx, dy = view_shift(img("map_framed"), img("map_raised"))
    assert abs(dx) <= 2 and dy in range(-202, -197)
    assert view_shift(img("map_framed"), img("map_zoomed_in")) is None


def test_pins_under_bars_are_not_clear():
    from firebot_web.tasks.map_missions import is_clear

    assert is_clear((770, 480)) and not is_clear((770, 680)) and not is_clear((600, 40)) and not is_clear((180, 400))


def test_weak_matches_are_kept_for_a_warning_and_lost_screens_say_what_they_were_close_to():
    v.take_weak()
    shifted = img("main_shifted")
    assert v.recognise(shifted) == "main" and "main" not in v.take_weak()     # the alternate matches fully
    old = v.ALTERNATES.pop("main")
    try:
        assert v.recognise(shifted) is None                                   # 0.846 alone: not recognised
        assert v.nearest(shifted)[0] == "main" and 0.84 < v.nearest(shifted)[1] < 0.85
        v.WEAK_SCORE, weak_before = 0.99, v.WEAK_SCORE
        assert v.recognise(img("main_desert")) == "main"                      # 0.981: recognised, but weak
        assert "main" in v.take_weak() and v.take_weak() == {}
    finally:
        v.ALTERNATES["main"] = old
        v.WEAK_SCORE = weak_before


def test_alchemist_paid_speedup_is_not_free():
    """The alchemist presses an experiment's Speed up only when it says Free with no gem: never the gem one."""
    from firebot_web.tasks.more import Alchemist
    shot = img("alchemist")
    for x1, x2 in Alchemist.CARDS:
        assert not v.is_free_speedup(shot, (x1 + 30, Alchemist.BUTTON_Y[0] + 10, x2 - 30, Alchemist.BUTTON_Y[1] - 15))


def test_alchemist_comes_back_for_its_short_free_window():
    """The alchemist's free claim shows only in an experiment's last minute (2026-12-14): it comes back 50 s
    before the end, not 3 minutes before as for the map and the library."""
    from datetime import datetime, timedelta
    from firebot_web.tasks.more import Alchemist, after_timer
    a = Alchemist({"free_speedup_seconds": 170})
    back = after_timer(timedelta(minutes=10), {**a.settings, "free_speedup_seconds": a.FREE_SECONDS}) - datetime.now()
    assert timedelta(minutes=9, seconds=5) < back < timedelta(minutes=9, seconds=15)


def test_alchemist_free_button():
    """2026-12-14: the exotic coin card's orange "Free" with 33 s left; the other card's gem "Speed up 121"."""
    from firebot_web.tasks.more import Alchemist
    shot = img("alchemist_free")
    rects = [(x1 + 30, Alchemist.BUTTON_Y[0] + 10, x2 - 30, Alchemist.BUTTON_Y[1] - 15) for x1, x2 in Alchemist.CARDS]
    assert [v.is_free_orange_button(shot, r) for r in rects] == [False, False, True]
    assert not any(v.is_free_orange_button(img("alchemist"), r) for r in rects)
    assert not any(v.is_free_orange_button(img(name), (335, 615, 450, 695)) for name in ("library",))


def test_void_crystals_read_off_the_hall_of_heroes():
    """Any tab of the Hall of heroes shows the balance (2,860 here matched the game's next load exactly)."""
    assert v.read_void_crystals(cv2.imread(str(F / "hall_of_heroes.png"))) == 7180
    assert v.read_void_crystals(cv2.imread(str(F / "hall_of_heroes_gear.png"))) == 2860
    assert v.read_void_crystals(cv2.imread(str(F / "main_bells.png"))) is None
    assert v.read_void_crystals(cv2.imread(str(F / "alchemist_free.png"))) is None


@pytest.mark.parametrize("shot,screen", [
    ("research_meteorite_tree4", "meteorite"),     # its panel scored 0.878 as the Firestone tab
    ("research_meteorite", "meteorite"), ("library", "library"), ("research_tree2", "library"),
    ("research_tree2_scrolled", "library"), ("research_claim", "library"), ("research_free", "library"),
    ("research_fading_in", None),                  # the Firestone tab, still dark: wait, it is not Meteorite
])
def test_library_tabs_are_told_apart_by_the_selected_ring(shot, screen):
    assert v.recognise(img(shot)) == screen
