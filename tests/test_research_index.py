from firebot_web.analytics import research as r
from tools import wiki_research as w


def test_every_tree_is_indexed_with_sixteen_researches_and_unlock_needs():
    data = r.load()
    assert [t["tree"] for t in data["trees"]] == [str(n) for n in range(1, 22)] + ["A", "B", "C"]
    for t in data["trees"]:
        rows = r.researches(t)
        assert len(rows) == 16, t["tree"]
        assert [x["slot"] for x in rows] == list(range(16))
        assert all(x["name"] and x["max_level"] > 0 for x in rows)
        assert t["columns"][0]["needs"] is None
        assert all(c["needs"] for c in t["columns"][1:]), t["tree"]


def test_game_tree_index_maps_to_the_wiki_tree():
    # Game tree 1 near its end read the max levels of wiki Tree 2 (2026-12-23), last one at 28 of 30.
    seen = [20, 50, 40, 15, 15, 30, 30, 50, 15, 50, 15, 50, 50, 30, 30, 28]
    t = r.tree(1)
    assert t["tree"] == "2"
    assert [x["max_level"] for x in r.researches(t)][:15] == seen[:15]
    assert r.by_game_id(t, 18)["name"] == "Energy Heroes"
    assert r.by_game_id(r.tree(2), 4)["slot"] == 0
    assert [r.tree(i)["tree"] for i in (20, 21, 22, 23, 24)] == ["21", "A", "B", "C", "A"]


def test_column_open_needs_every_research_of_the_column_before():
    t = r.tree(1)  # Tree 2: column 2 needs 6/4/4 of column 1; column 3 needs 5 of column 2 (two researches)
    levels = [0] * 16
    assert r.column_open(t, 1, levels) is True
    assert r.column_open(t, 2, levels) is False
    levels[:3] = [6, 4, 3]
    assert r.column_open(t, 2, levels) is False
    levels[2] = 4
    assert r.column_open(t, 2, levels) is True
    levels[3:5] = [5, 2]
    assert r.column_open(t, 3, levels) is False   # one number for two researches: each needs it
    levels[4] = 5
    assert r.column_open(t, 3, levels) is True


def test_parser_reads_a_tree_page_without_a_first_column_header():
    page = """{| class="article-table"
!Icon
!Name
|-
|[[File:AttributeArmor.png|40px]]
|Attribute Armor
|Increases armor of all heroes
|60
|42%
|-
| colspan="5" align="center" | <b>2nd Column</b>
|-
|[[File:FirestoneEffect.png|40px]]
|Firestone Effect
|Increases the firestone effect
|25
|35%*
|}
* Column 2 requires 6 levels in the previous research
The research duration starts at 5 hours for level 1 and increases gradually over the next 10 levels up to 11 hours.
"""
    t = w.parse_tree(page)
    assert [[x["name"] for x in c["research"]] for c in t["columns"]] == [["Attribute Armor"], ["Firestone Effect"]]
    fe = t["columns"][1]["research"][0]
    assert (fe["slot"], fe["game_id"], fe["additive"], fe["effect_at_max"]) == (1, 24, True, "35%")
    assert t["columns"][1]["needs"] == [6]
    assert t["duration"] == {"level_1": "5 hours", "over_levels": 10, "max": "11 hours"}


def test_rank_takes_a_priority_when_open_else_what_unlocks_it():
    t = r.tree(2)   # Tree 3: col 1 Guardian Power (0), Firestone Effect (1); col 2 Rage/Mana/Energy (2-4) needs 7
    levels = [1, 1] + [0] * 14
    # Mana Heroes is locked: both researches of column 1 must reach 7 first.
    assert r.rank(t, levels, ["ManaHeroes", "FirestoneEffect"]) == [0, 1]
    levels[:2] = [7, 3]
    assert r.rank(t, levels, ["ManaHeroes"]) == [1]
    levels[1] = 7
    assert r.rank(t, levels, ["ManaHeroes", "FirestoneEffect"]) == [3, 1]
    # Locked two columns deep: the first locked column's blockers come first.
    assert r.rank(t, [1, 1] + [0] * 14, ["FirestoneEffect", "AttributeDamage"])[:2] == [1, 0]
    # Maxed priorities drop out; without levels only the order is known.
    assert r.rank(t, [60, 25] + [0] * 14, ["FirestoneEffect"]) == []
    assert r.rank(t, None, ["FirestoneEffect", "GuardianPower"]) == [1, 0]


def test_card_names_read_without_spaces_match_the_tree():
    t = r.tree(1)
    assert r.match(t, "Guardianpower")["name"] == "Guardian Power"
    assert r.match(t, "Attributeheaith")["name"] == "Attribute Health"
    assert r.match(t, "Manaherges")["name"] == "Mana Heroes"
    assert r.match(t, "GRaranWarees") is None and r.match(t, "") is None


def test_kinds_are_offered_once_with_every_name():
    labels = dict(r.kinds())
    assert labels["FirestoneEffect"] == "Firestone Effect"
    assert labels["BossHealthDecrease"] in ("Weak Boss / Expose Weakness", "Expose Weakness / Weak Boss")
