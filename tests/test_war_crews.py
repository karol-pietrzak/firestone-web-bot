"""Changing war machine crews: the screens seen on 2026-12-08 (Squad, Select crew for Thunderclap and Cloudfist)."""

from pathlib import Path

import cv2

from firebot_web.tasks.war_crews import LIST_AREA, SELECTED_AREA, Portraits, find_face
from firebot_web.vision import vision as v

FIX = Path(__file__).parent / "fixtures"
load = lambda name: cv2.imread(str(FIX / f"{name}.png"))   # noqa: E731


def test_screens():
    assert v.recognise(load("wm_mission")) == "wm_mission"
    assert v.recognise(load("wm_squad")) == "wm_squad"
    assert v.recognise(load("wm_crew")) == "wm_crew" and v.recognise(load("wm_crew_cloudfist")) == "wm_crew"


def test_portraits_learnt_from_one_crew_find_the_heroes_in_another(tmp_path):
    portraits = Portraits(tmp_path)
    portraits.learn(load("wm_crew"), [3, 2, 6, 1])                 # Thunderclap: Burt, Talia, Blaze, Solaine
    portraits.learn(load("wm_crew_cloudfist"), [5, 24, 10, 11])    # Cloudfist: Muriel, Cirilo, Ina, Fini
    assert sorted(int(f.stem) for f in tmp_path.glob("*.png")) == [1, 2, 3, 5, 6, 10, 11, 24]
    thunder, cloud, emptied = load("wm_crew"), load("wm_crew_cloudfist"), load("wm_crew_empty_spot")
    assert find_face(thunder, portraits.get(6), SELECTED_AREA) == (636, 170)    # Blaze on Thunderclap
    assert find_face(cloud, portraits.get(6), LIST_AREA) == (471, 390)          # Blaze free, seen from Cloudfist
    assert find_face(emptied, portraits.get(5), LIST_AREA) == (694, 390)        # Muriel free, seen from Thunderclap
    assert find_face(emptied, portraits.get(5), SELECTED_AREA) is None          # ...and not on it
    assert find_face(thunder, portraits.get(10), LIST_AREA) is None             # Ina isn't offered to Thunderclap
    portraits.learn(load("wm_crew_cloudfist"), [6, 6, 6, 6])                   # known ones are never overwritten
    assert find_face(cloud, portraits.get(6), LIST_AREA) == (471, 390)
    portraits.forget()
    assert portraits.get(6) is None


def test_every_squad_spot_has_its_crew_button():
    from firebot_web.tasks.war_crews import PENCILS
    squad, crew = load("wm_squad"), load("wm_crew")
    assert all(v.is_green(squad, (x - 18, y - 18, x + 18, y + 18)) for x, y in PENCILS.values())
    assert not any(v.is_green(crew, (x - 18, y - 18, x + 18, y + 18)) for x, y in PENCILS.values())


def test_the_crew_buttons_are_found_along_their_rows_with_more_seats():
    from firebot_web.tasks.war_crews import PENCILS, find_pencil
    four, five, crew = load("wm_squad"), load("wm_squad_five_seats"), load("wm_crew")
    for spot, (x, y) in PENCILS.items():
        at = find_pencil(four, spot)
        assert at and abs(at[0] - x) <= 8 and abs(at[1] - y) <= 8, (spot, at)
        at = find_pencil(five, spot)                 # 5 seats (engineer level 30): 26 px further right
        assert at and abs(at[0] - x - 26) <= 8 and abs(at[1] - y) <= 8, (spot, at)
        assert find_pencil(crew, spot) is None


def test_a_hero_on_no_machine_is_learnt_by_elimination(tmp_path):
    # Seen 2026-12-19: Kramatak (40) had never sat on a machine, so his portrait was never learnt and the
    # crews change failed every hour. Sentinel's crew: Asmondai, Yamanoth, Valerius; free: Kramatak, Belien.
    from firebot_web.tasks.war_crews import face, list_cards
    img = load("wm_crew_unknown")
    portraits = Portraits(tmp_path)
    portraits.learn(img, [12, 39, 8])
    cv2.imwrite(str(tmp_path / "15.png"), face(img, (807, 390)))            # Belien, learnt earlier
    assert list_cards(img) == [(359, 390), (471, 390), (583, 390), (695, 390), (807, 390)]
    assert portraits.learn_unknown(img, {12, 39, 8, 15, 40, 99}) is None    # two unknown: no guess
    assert portraits.learn_unknown(img, {12, 39, 8, 40}) is None            # the cards don't add up: no guess
    assert portraits.learn_unknown(img, {12, 39, 8, 15, 40}) == 40
    assert find_face(img, portraits.get(40), LIST_AREA) == (471, 390)
    assert portraits.learn_unknown(img, {12, 39, 8, 15, 40}) is None        # nothing left to learn


def test_five_seats_crew_window_and_several_unseen_heroes_going_onto_one_machine(tmp_path):
    # Seen 2026-12-25, engineer level 30: the "Selected heroes" row has 5 seats and a padlock, starting further
    # left; the healer (Sentinel: Asmondai, Yamanoth, Valerius, Boris) was to take three heroes never seen.
    from firebot_web.tasks.war_crews import face, list_cards, selected_cards
    img = load("wm_crew_five_seats")
    assert selected_cards(4)[0] == (422, 170) and selected_cards(5)[0] == (368, 170) and len(selected_cards(6)) == 6
    portraits = Portraits(tmp_path)
    portraits.learn(img, [12, 39, 8, 0], seats=5)
    assert find_face(img, portraits.get(12), SELECTED_AREA) == (368, 170)
    cards = list_cards(img)
    assert len(cards) == 11
    crew = {find_face(img, portraits.get(h), LIST_AREA) for h in (12, 39, 8, 0)}
    assert None not in crew and len(crew) == 4                          # the crew shows in the list too
    others = [c for c in cards if all(abs(c[0] - x) > 30 or abs(c[1] - y) > 30 for x, y in crew)]
    for code, card in zip((100, 101, 102, 103), others):                 # four free heroes seen before
        cv2.imwrite(str(tmp_path / f"{code}.png"), face(img, card))
    shown = {12, 39, 8, 0, 100, 101, 102, 103, 16, 17, 25}
    assert portraits.unknown_cards(img, shown) == others[4:]             # the three cards left
    assert portraits.unknown_cards(img, shown | {26}) is None            # the count disagrees: no guess


def test_the_mouse_rests_off_every_card():
    from firebot_web.tasks.war_crews import REST, list_cards, selected_cards
    x, y = REST
    for cx, cy in selected_cards(6) + list_cards(load("wm_crew_five_seats")):
        assert abs(cx - x) > 60 or abs(cy - y) > 60


def test_an_empty_machine_is_opened_by_its_select_crew_button():
    from firebot_web.tasks.war_crews import find_pencil
    img = load("wm_squad_empty_machine")
    at = find_pencil(img, 2)                         # the healer, emptied: "Select crew" at (275, 686)
    assert at and abs(at[0] - 275) <= 10 and abs(at[1] - 686) <= 10
    assert all(find_pencil(img, s) for s in (0, 1, 3, 4))
