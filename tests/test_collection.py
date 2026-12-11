"""Beasts, artifacts and heroes read from the game's screens (2026-12-11) into the catalog, and who they boost."""

from pathlib import Path
from types import SimpleNamespace

import cv2

from firebot_web import collection as c
from firebot_web.net.protocol import parse_incoming
from firebot_web.net.socket import CollectionState
from firebot_web.tasks.collection import Collection

FX = Path(__file__).parent / "fixtures"


def img(name):
    return cv2.imread(str(FX / f"{name}.png"))


def test_cards_read():
    beast, artifact = img("beasts"), img("artifacts")
    card = c.BEAST_CARD
    assert c.read_words(beast, card.name) == "Golden monkey" and c.read_words(beast, card.rarity) == "Uncommon"
    assert [c.read_value(beast, r) for _, r in card.slots] == ["3,000", "2,022%", "6,974%", "4.2%", "2,730%", "2,494%"]
    card = c.ARTIFACT_CARD
    assert c.read_words(artifact, card.name).lower() == "ice seal" and c.read_words(artifact, card.rarity) == "Legendary"
    assert [c.read_value(artifact, r) for _, r in card.slots] == ["2,941%", "1,927%", "1,758%", "17,026%", "5%", "8,685%"]


def test_tooltip_and_hero_window():
    assert c.read_tooltip(img("beast_tooltip")) == (
        "Tank specialization", "Increases all the main attributes of heroes with tank specialization")
    assert c.find_tooltip(img("beasts")) is None
    assert c.read_hero(img("hero_detail")) == {"name": "Talia", "class": "warrior", "attack_style": "melee",
                                               "specialization": "damage", "resource": "rage"}


def test_ownership_from_messages():
    st = CollectionState()
    st.on_message(parse_incoming(1.0, '{"Function":"ScarabGameReplies","SubFunction":"LoadScarabGameReply","Data":['
                                      '"{\\"beasts\\":[{\\"c\\":20,\\"rarity\\":3,\\"level\\":20},{\\"c\\":7,\\"rarity\\":1,\\"level\\":7}]}"]}'))
    st.on_message(parse_incoming(2.0, '{"Function":"ScarabGameReplies","SubFunction":"BeastLevelUpReply","Data":["7"]}'))
    assert st.beasts == {20: (3, 20), 7: (1, 8)}
    st.on_message(parse_incoming(3.0, '{"Function":"TavernReplies","SubFunction":"TavernLoadReply","Data":['
                                      '"{\\"artifacts\\":[{\\"c\\":11,\\"r\\":2,\\"l\\":10}]}"]}'))
    st.on_message(parse_incoming(4.0, '{"Function":"TavernReplies","SubFunction":"TavernRarityUpArtifactReply","Data":["11"]}'))
    assert st.artifacts == {11: (3, 10)}


def test_catalog_learns_icons_and_ranks_heroes(tmp_path):
    cat = c.Catalog(tmp_path)
    beast = img("beasts")
    x1, y1, x2, y2 = c.BEAST_CARD.slots[5][0]                       # the tank-specialization icon
    crop = beast[y1:y2, x1:x2]
    assert cat.match_icon(crop) is None
    icon = cat.add_icon(crop, "Tank specialization", "Increases all the main attributes of heroes with tank specialization")
    x1, y1, x2, y2 = c.BEAST_CARD.slots[0][0]                       # another icon: not mistaken for it
    assert cat.match_icon(crop) == icon and cat.match_icon(beast[y1:y2, x1:x2]) is None
    gold = cat.add_icon(beast[y1:y2, x1:x2], "Raining gold", "Increases gold earned")
    cat.put_item("beasts", 3, 2, 10, "Golden monkey", "Uncommon",
                 [{"icon": gold, "value": "2,022%"}, {"icon": icon, "value": "2,494%"}])
    for h in ({"name": "Boris", "class": "warrior", "attack_style": "melee", "specialization": "tank", "resource": "rage"},
              {"name": "Talia", "class": "warrior", "attack_style": "melee", "specialization": "damage", "resource": "rage"}):
        cat.put_hero(h)
    cat.save()
    again = c.Catalog(tmp_path)
    assert again.stale("beasts", {3: (2, 10), 7: (1, 8)}) == [7] and again.stale("beasts", {3: (2, 11)}) == [3]
    r = c.report(again, party={"Talia"})
    assert [h["hero"] for h in r["heroes"]] == ["Boris", "Talia"]
    assert r["heroes"][0]["boosts"] == [{"item": "Golden monkey", "kind": "beast", "title": "Tank specialization",
                                         "value": "2,494%"}]
    assert r["heroes"][1]["in_party"] and not r["heroes"][1]["boosts"]
    assert r["items"][0]["bonuses"][0]["heroes"] == [] and r["items"][0]["bonuses"][1]["heroes"] == ["Boris"]


def test_task_runs_only_for_something_new(monkeypatch, tmp_path):
    monkeypatch.setattr(c, "CATALOG_DIR", tmp_path)
    task = Collection({"enabled": True})
    owned = SimpleNamespace(beasts={3: (2, 10)}, artifacts=None, heroes={0, 2})
    game = SimpleNamespace(socket=SimpleNamespace(collection=owned))
    assert task.needed(game)
    task.catalog.put_item("beasts", 3, 2, 10, "Golden monkey", "Uncommon", [])
    for name in ("Boris", "Talia"):
        task.catalog.put_hero({"name": name, "class": "warrior", "attack_style": "melee", "specialization": "x",
                               "resource": "rage"})
    assert not task.needed(game)
    owned.beasts[3] = (2, 11)                                         # levelled up: read again
    assert task.needed(game)
