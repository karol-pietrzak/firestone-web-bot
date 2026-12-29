import cv2
import pytest

from firebot_web.analytics import crews, squad
from firebot_web.tasks.war_crews import machine_card, machine_ticked

FIXTURES = "tests/fixtures/"


def machine(code, level=50, damage_bp=55, rarity=1):
    return {"code": code, "level": level, "rarity": rarity, "blueprints": [damage_bp, 0, 0]}


@pytest.fixture
def names(monkeypatch):
    monkeypatch.setattr(squad, "NAMES", {0: "Goliath", 2: "Thunderclap", 11: "Cloudfist", 3: "Judgement",
                                         6: "Fortress", 9: "Sentinel"})
    monkeypatch.setattr(squad, "KINDS", {7: "healer"})


def test_level_blueprints_and_rarity_each_add_five_percent(names):
    base = squad.estimate(machine(11, level=1, damage_bp=0, rarity=0))
    assert base == 880
    assert squad.estimate(machine(11, level=2, damage_bp=1, rarity=1)) == pytest.approx(880 * 1.05 ** 3)
    assert squad.estimate(machine(42)) is None          # a machine the bot can't name has no estimate


def test_an_unmeasured_machine_is_scaled_by_the_measured_ones(names):
    owned = [machine(0), machine(11), machine(3)]
    bases = {0: 2 * squad.estimate(owned[0]), 11: 2 * squad.estimate(owned[1])}
    power = squad.strengths(owned, bases)
    assert power[0] == (bases[0], "measured")
    assert power[3] == (pytest.approx(2 * squad.estimate(owned[2])), "estimated")


def test_a_clearly_stronger_bench_machine_of_the_same_kind_takes_the_weakest_place(names):
    owned = [machine(0), machine(2, damage_bp=10), machine(11), machine(3, damage_bp=40), machine(7), machine(6)]
    bases = {c: squad.estimate(m) for c, m in ((m["code"], m) for m in owned) if c in (0, 2, 11)}
    bases[7] = 100.0
    got = squad.choose(owned, [0, 2, 7, 11], bases)
    assert got["swaps"] == [(2, 3)]                     # Judgement for the weak Thunderclap; Fortress (tank) stays out
    assert got["squad"] == [0, 3, 7, 11]


def test_an_estimate_needs_a_clear_margin(names):
    owned = [machine(0), machine(2), machine(3)]
    bases = {0: squad.estimate(owned[0]), 2: squad.estimate(owned[1])}
    # Judgement hits 3% harder than Thunderclap but has 10% less health: not stronger.
    assert squad.choose(owned, [0, 2], bases)["swaps"] == []
    owned[2] = machine(3, damage_bp=60)                 # 15% stronger overall: under the 25% an estimate needs
    assert squad.choose(owned, [0, 2], bases)["swaps"] == []
    bases[3] = squad.estimate(owned[2])                 # once measured, that is enough
    assert squad.choose(owned, [0, 2], bases)["swaps"] == [(2, 3)]


def test_strength_is_the_games_power_rating(names):
    assert squad.rating(100, 5000, 20) == pytest.approx(1000 ** 0.7 + 5000 ** 0.7 + 200 ** 0.7)
    m = dict(machine(2, level=1, rarity=0), blueprints=[0, 10, 20])
    power = squad.overall([m], {2: 2100.0}, {2: 6000.0}, armour=3.0, crew=(2.0, 3.0, 4.0))[2][0]
    assert power == pytest.approx(squad.rating(4200, 18000, 3 * 100 * 1.05 ** 20 * 4))


def test_health_and_armour_blueprints_count(names):
    bases = {2: 1000.0}
    power = [squad.overall([dict(machine(2), blueprints=b)], bases)[2][0] for b in ([55, 0, 0], [55, 20, 0], [55, 0, 20])]
    assert power[1] > power[0] and power[2] > power[0]


def test_a_tougher_machine_of_equal_damage_takes_the_place(names):
    owned = [machine(0), machine(2), dict(machine(11), blueprints=[59, 40, 35])]
    bases = {m["code"]: squad.estimate(m) for m in owned}
    got = squad.choose(owned, [0, 2], bases)
    assert got["swaps"] == [(2, 11)]
    assert next(r for r in got["machines"] if r["code"] == 11)["blueprints"] == [59, 40, 35]


def test_measured_health_wins_over_the_estimate(names):
    owned = [machine(0), machine(2)]
    bases = {0: 1.0, 2: 1.0}
    health = {0: 100.0, 2: 400.0}
    power = squad.overall(owned, bases, health, armour=1e-9)
    assert power[2][0] == pytest.approx(squad.rating(1, 400, 0), rel=1e-3)


def test_blueprints_upgraded_since_the_load_are_added(tmp_path):
    from firebot_web.analytics.snapshot import SnapshotStore
    from firebot_web.net.protocol import Message
    store = SnapshotStore(tmp_path / "snap.json")
    front = {"warMachineList": [{"id": 77, "code": 9, "xp": 0, "blueprintUpgradesRaw": [{"c": 0, "l": 15}]}]}
    store.on_message(Message(1, True, "LoadWarfrontReply", "WarfrontReplies", [front]))
    for kind in ("0", "2", "2"):
        store.on_message(Message(2, True, "WarMachineBlueprintUpgradeReply", "WarfrontReplies", ["77", kind, 1]))
    assert squad.owned(store)[0]["blueprints"] == [16, 0, 2]
    store.on_message(Message(3, True, "LoadWarfrontReply", "WarfrontReplies", [front]))
    assert squad.owned(store)[0]["blueprints"] == [15, 0, 0]      # a fresh load already has them


def test_every_battle_measures_the_machines_health():
    old = {"bases": {"0": 1.0}, "enemy_hp": 1560}
    strong = {"bases": {"0": 0.1}, "enemy_hp": 3.4e9, "health": {"0": 50.0}}
    assert crews.merge_bases(old, strong) == {"bases": {"0": 1.0}, "enemy_hp": 1560, "health": {"0": 50.0}}
    assert crews.merge_bases(None, strong)["bases"] == {}


def test_an_unknown_machine_is_never_swapped_but_its_ceiling_is_shown():
    owned = [machine(0), machine(2), machine(5, level=60, damage_bp=60)]
    bases = {0: squad.estimate(owned[0]), 2: squad.estimate(owned[1])}
    got = squad.choose(owned, [0, 2], bases)
    assert got["swaps"] == []
    row = next(r for r in got["machines"] if r["code"] == 5)
    assert row["kind"] is None and row["source"] == "at most" and row["strength_pct"] > 100


def test_an_incoming_machine_gets_a_full_crew_and_the_outgoing_crew_is_free():
    heroes = [{"code": h, "jewelsRaw": [{"s": 0, "r": 3, "e": 2}]} for h in range(12)]
    formation = {0: [0, 1, 2, 3], 2: [4, 5, 6, 7], 7: [8, 9]}
    after = crews.swapped(formation, [(2, 3)])
    assert after == {0: [0, 1, 2, 3], 7: [8, 9], 3: []}
    plan = crews.recommend(heroes, after, seats=4, fill=[3], bases={0: 1.0, 7: 1.0, 3: 2.0})
    best = {m["code"]: m["codes_best"] for m in plan["machines"]}
    assert len(best[3]) == 4 and not set(best[3]) & set(best[0])


def test_the_machine_cards_ticks():
    img = cv2.imread(FIXTURES + "wm_squad_five_seats.png")
    # 8 machines by code (0, 2, 3, 4, 6, 7, 9, 11): in the squad 0, 2, 4, 7 and 11.
    assert [machine_ticked(img, i) for i in range(8)] == [True, True, False, True, False, True, False, True]
    old = cv2.imread(FIXTURES + "wm_squad.png")         # 7 machines then: Cloudfist on the 7th card
    assert [machine_ticked(old, i) for i in range(7)] == [True, True, False, True, False, True, True]
    assert machine_card(7) == (1110, 472)


class CardsGame:
    """The machine cards only: a click toggles a card's tick; `stuck` cards don't react."""
    def __init__(self, ticked, stuck=()):
        self.ticked, self.stuck, self.clicks = set(ticked), set(stuck), []

    def click(self, at, wait=0):
        i = next(i for i in range(8) if machine_card(i) == at)
        self.clicks.append(i)
        if i not in self.stuck:
            self.ticked ^= {i}

    def shot(self):
        return self


def test_a_swap_unticks_the_outgoing_card_then_ticks_the_incoming_one(monkeypatch):
    from firebot_web.tasks import war_crews
    monkeypatch.setattr(war_crews, "machine_ticked", lambda game, i: i in game.ticked)
    task = war_crews.WarMachineCrews(settings={})
    task.machine_codes = [0, 2, 3, 4, 6, 7, 9, 11]
    game = CardsGame({0, 1, 3, 5, 7})
    task._swap_machines(game, [(4, 6)])
    assert game.clicks == [3, 4] and game.ticked == {0, 1, 4, 5, 7}
    with pytest.raises(war_crews.CrewError, match="into the squad"):
        task._swap_machines(CardsGame({0, 1, 3, 5, 7}, stuck={4}), [(4, 6)])
    task.machine_codes = list(range(9))
    with pytest.raises(war_crews.CrewError, match="scrolls"):
        task._swap_machines(CardsGame(set()), [(4, 6)])
