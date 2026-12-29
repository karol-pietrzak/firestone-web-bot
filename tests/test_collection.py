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
    cat.save_picture("beast-3-art", beast[:10, :10])
    for h in ({"name": "Boris", "class": "warrior", "attack_style": "melee", "specialization": "tank", "resource": "rage"},
              {"name": "Talia", "class": "warrior", "attack_style": "melee", "specialization": "damage", "resource": "rage"}):
        cat.put_hero(h)
    cat.save()
    again = c.Catalog(tmp_path)
    assert again.stale("beasts", {3: (2, 10), 7: (1, 8)}) == [7]                  # 7: no picture yet
    assert again.stale("beasts", {3: (2, 11)}) == []      # levelled up: the game knowledge has its bonuses
    r = c.report(again, party={"Talia"})
    assert [h["hero"] for h in r["heroes"]] == ["Boris", "Talia"]
    boost = r["heroes"][0]["boosts"][0]
    assert len(r["heroes"][0]["boosts"]) == 1 and {k: boost[k] for k in ("item", "kind", "title", "value")} == {
        "item": "Golden monkey", "kind": "beast", "title": "Tank specialization", "value": "2,494%"}
    assert boost["picture"].startswith("/catalog/pictures/beast-3-art.png") and boost["icon"].endswith("tank-specialization.png")
    assert r["heroes"][1]["in_party"] and not r["heroes"][1]["boosts"]
    assert r["items"][0]["bonuses"][0]["heroes"] == [] and r["items"][0]["bonuses"][1]["heroes"] == ["Boris"]


def test_task_runs_only_for_something_new(monkeypatch, tmp_path):
    monkeypatch.setattr(c, "CATALOG_DIR", tmp_path)
    task = Collection({"enabled": True})
    owned = SimpleNamespace(beasts={3: (2, 10)}, artifacts=None, heroes={0, 2})
    game = SimpleNamespace(socket=SimpleNamespace(collection=owned))
    assert task.needed(game)
    task.catalog.put_item("beasts", 3, 2, 10, "Golden monkey", "Uncommon", [])
    task.catalog.save_picture("beast-3-art", img("beasts")[:10, :10])
    for name in ("Boris", "Talia"):
        task.catalog.put_hero({"name": name, "class": "warrior", "attack_style": "melee", "specialization": "x",
                               "resource": "rage"})
        assert task.needed(game)                                      # a hero without a picture: look again
        task.catalog.save_picture(f"hero-{name}-art", img("beasts")[:10, :10])
    assert not task.needed(game)
    owned.beasts[3] = (2, 11)                    # levelled up: no screen, the game knowledge gives the new values
    assert not task.needed(game)
    entry = task.catalog.data["beasts"]["3"]
    assert (entry["name"], entry["l"], entry["from"]) == ("Golden Monkey", 11, "knowledge")
    assert {"icon": "attribute-damage", "value": "7,681%", "number": 7681.23} in entry["bonuses"]     # 15 x 1.1^10 x 2 - 1


def test_pictures_are_the_clean_card_art(tmp_path):
    beast = img("beasts")
    pic = c.art(beast, c.ART["beasts"])
    assert pic.shape == (250, 250, 3)
    assert c.art(img("hero_detail"), c.HERO_ART).shape == (320, 220, 3)
    cat = c.Catalog(tmp_path)
    cat.put_item("beasts", 3, 2, 10, "Golden monkey", "Uncommon", [])
    assert cat.stale("beasts", {3: (2, 10)}) == [3]                 # read, but no picture yet
    cat.save_picture("beast-3-art", pic)
    assert cat.stale("beasts", {3: (2, 10)}) == []
    assert c.report(cat)["items"][0]["picture"].startswith("/catalog/pictures/beast-3-art.png?v=")


def test_server_serves_catalog_pictures_only(tmp_path, monkeypatch):
    import urllib.error
    import urllib.request

    import yaml
    from firebot_web.scheduler import Control
    from firebot_web.settings import Settings
    from firebot_web.ui import server

    monkeypatch.setattr(c, "CATALOG_DIR", tmp_path)
    (tmp_path / "pictures").mkdir()
    cv2.imwrite(str(tmp_path / "pictures" / "hero-talia.png"), img("beasts")[:10, :10])
    cfg = tmp_path / "config.yaml"
    cfg.write_text(yaml.safe_dump({"browser": {"game_url": "u"}}))
    srv = server.start(Settings(cfg), Control(), 0)
    base = f"http://127.0.0.1:{srv.server_address[1]}"
    try:
        for ok in ("/catalog/pictures/hero-talia.png", "/catalog/pictures/hero-talia.png?v=1797100000000"):
            with urllib.request.urlopen(base + ok) as r:
                assert r.headers["Content-Type"] == "image/png" and r.read()[:4] == b"\x89PNG"
        for bad in ("/catalog/pictures/../config.yaml", "/catalog/other/x.png", "/catalog/pictures/nope.png",
                    "/catalog/pictures/hero-talia.png?x=../a"):
            try:
                urllib.request.urlopen(base + bad)
                raise AssertionError(bad)
            except urllib.error.HTTPError as e:
                assert e.code == 404
    finally:
        srv.shutdown()


def test_misread_hero_names_are_corrected(tmp_path):
    known = {"Ina", "Fini", "Talia"}
    assert c.canonical_name("tna", known) == "Ina" and c.canonical_name("Fint", known) == "Fini"
    assert c.canonical_name("Yamanoth", known) == "Yamanoth"          # a hero the bot didn't know: kept
    cat = c.Catalog(tmp_path)
    for name in ("tna", "Fint"):
        cat.put_hero({"name": name, "class": "rogue", "attack_style": "ranged", "specialization": "damage",
                      "resource": "energy"})
    cat.save()
    assert set(c.Catalog(tmp_path).data["heroes"]) == {"Ina", "Fini"}


def test_gear_pictures_lose_their_enchant_number():
    hero = img("hero_detail")
    for slot in range(8):
        pic = c.gear_picture(hero, slot)
        assert pic.shape == (58, 58, 3)
        corner = cv2.cvtColor(pic[24:, 24:], cv2.COLOR_BGR2HSV)
        assert ((corner[..., 2] > 200) & (corner[..., 1] < 70)).mean() < 0.02     # no white digits left


def test_heroes_matched_to_codes_by_gear_colours(tmp_path):
    hero = img("hero_detail")                     # Talia's window, 2026-12-09
    sig = c.gear_signature(hero)
    assert sig == {0: 4, 1: 5, 2: 4, 3: 4, 4: 4, 5: 5, 6: 4, 7: 4}
    heroes = [{"code": 2, "gearsRaw": [{"s": s, "r": r} for s, r in sig.items()]},
              {"code": 12, "gearsRaw": [{"s": s, "r": 3} for s in range(8)]}]
    assert c.match_hero_code(sig, heroes, set()) == 2
    assert c.match_hero_code(sig, heroes, {2}) is None                    # taken
    assert c.match_hero_code(sig, heroes + [dict(heroes[0], code=40)], set()) is None   # two fit: unsure
    cat = c.Catalog(tmp_path)
    base = {"class": "warrior", "attack_style": "melee", "specialization": "tank", "resource": "rage"}
    cat.put_hero({"name": "Danysa", "code": 13, **base})
    cat.put_hero({"name": "Danysa", **base})                              # a later read without a match
    assert cat.data["heroes"]["Danysa"]["code"] == 13


def test_report_names_learned_heroes(tmp_path, monkeypatch):
    from firebot_web.analytics import model
    monkeypatch.setattr(c, "CATALOG_DIR", tmp_path)
    cat = c.Catalog(tmp_path)
    cat.put_hero({"name": "Danysa", "code": 13, "class": "warrior", "attack_style": "melee",
                  "specialization": "tank", "resource": "rage"})
    cat.save()
    assert model.hero_name(13) == "Danysa" and model.hero_name(0) == "Boris" and model.hero_name(99) == "Hero 99"
    assert model.hero_info("Danysa")[:2] == ("Warrior", "Tank")


def test_the_last_unmatched_hero_takes_the_last_code(monkeypatch, tmp_path):
    monkeypatch.setattr(c, "CATALOG_DIR", tmp_path)
    task = Collection({"enabled": True})
    base = {"class": "warlock", "attack_style": "spellcaster", "specialization": "damage", "resource": "mana"}
    task.catalog.put_hero({"name": "Layla", "code": 19, **base})
    task.catalog.put_hero({"name": "Joe", **base})
    snapshot = SimpleNamespace(get=lambda name: [{"list": [{"code": 19}, {"code": 20}, {"code": 0}]}])
    game = SimpleNamespace(snapshot=snapshot,
                           socket=SimpleNamespace(collection=SimpleNamespace(beasts=None, artifacts=None, heroes={19, 20})))
    task._pair_last(game)
    assert task.catalog.data["heroes"]["Joe"]["code"] == 20               # code 0 is Boris (built-in)


def test_hero_window_resource_and_junk_names(tmp_path):
    # "Mana" was lost at 3x on every hero (2026-12-12), so none were read and the task ran every 10 minutes.
    assert c.read_hero(img("hero_detail_mana"), {"Leo"}) == {
        "name": "Leo", "class": "paladin", "attack_style": "melee", "specialization": "tank", "resource": "mana"}
    assert all(c.looks_like_name(n) for n in ("Ina", "Yamanoth", "Sir Gawain"))
    assert not any(c.looks_like_name(n) for n in ("LT", "aD", "ee eee", "eee eee", "Ab"))
    cat = c.Catalog(tmp_path)
    for name in ("Leo", "LT", "ee eee"):
        cat.put_hero({"name": name, "class": "paladin", "attack_style": "melee", "specialization": "tank",
                      "resource": "mana"})
        cat.save_picture(f"hero-{name}-art", img("hero_detail_mana")[:20, :20])
        cat.save_picture(f"gear-{name}-0", img("hero_detail_mana")[:20, :20])
    cat.save()
    again = c.Catalog(tmp_path)
    assert set(again.data["heroes"]) == {"Leo"}
    assert sorted(p.name for p in (tmp_path / "pictures").iterdir()) == ["gear-leo-0.png", "hero-leo-art.png"]


def test_hero_known_by_picture_when_the_name_is_unreadable(tmp_path):
    # "Ina" read as "eee eee" (2026-12-12): her picture, taken on an earlier visit, says who she is.
    shot = img("hero_detail_ina")
    assert c.read_hero(shot, {"Ina", "Leo"}) is None or c.read_hero(shot, {"Ina", "Leo"})["name"] != "Ina"
    cat = c.Catalog(tmp_path)
    for name, fields in (("Ina", ("rogue", "ranged", "damage", "energy")), ("Leo", ("paladin", "melee", "tank", "mana"))):
        cat.put_hero(dict(zip(("class", "attack_style", "specialization", "resource"), fields), name=name))
    cat.save_picture("hero-Ina-art", img("hero_art_ina"))                  # an earlier, different frame
    cat.save_picture("hero-Leo-art", c.art(img("hero_detail_mana"), c.HERO_ART))
    assert cat.hero_by_picture(c.art(shot, c.HERO_ART)) == "Ina"
    assert cat.hero_by_picture(c.art(img("hero_detail"), c.HERO_ART)) is None   # Talia: not known here
    assert c.read_hero(shot, name="Ina") == {"name": "Ina", "class": "rogue", "attack_style": "ranged",
                                             "specialization": "damage", "resource": "energy"}


def test_rage_bonus_skips_ranged_heroes_and_totals_add_up():
    # "rage" is 0.8 like "ranged": Rage heroes bonuses went to every ranged hero until 2026-12-26.
    rage = {"title": "Rage heroes", "text": "Increases all the main attributes of heroes with rage resource"}
    heroes = [{"class": "rogue", "attack_style": "ranged", "specialization": "damage", "resource": "energy"},
              {"class": "warrior", "attack_style": "melee", "specialization": "tank", "resource": "rage"}]
    known = c.hero_words(heroes)
    assert [c.helps(rage, h, known) for h in heroes] == [False, True]
    assert c.helps({"title": "Ragee heroes", "text": ""}, heroes[1], known)        # an OCR slip still counts
    rows = c.totals([{"item": "Criffin", "title": "Rage heroes", "value": "500%"},
                     {"item": "Emerald python", "title": "Rage heroes", "value": "2,730%"},
                     {"item": "Ice golem heart", "title": "Rage heroes", "value": "?"},
                     {"item": "Golden monkey", "title": "Spirit", "value": "3,000"}])
    assert [(r["title"], r["total"], r["unit"], r["unread"]) for r in rows] == [
        ("Rage heroes", 16880.0, "%", 1), ("Spirit", 3000.0, "", 0)]      # 6 x 28.3 - 1: they multiply
    assert [x["item"] for x in rows[0]["items"]] == ["Emerald python", "Criffin", "Ice golem heart"]


def test_knowledge_values_match_the_game():
    # Read in the game on 2026-12-26/27: Coral seahorse (rare, level 20), Volcanic claw (mythic, level 15),
    # Golden monkey (uncommon, level 10); codes are places in the wiki's lists.
    from firebot_web import knowledge as k
    seahorse = {b["id"]: b["value"] for b in k.bonuses("beasts", 20, 3, 20)}
    assert seahorse == {"spirit": "5,200", "all-main-attributes": "21,917%", "attribute-armor": "36,595%",
                        "librarian": "4.3%", "mana-heroes": "14,578%", "healer-specialization": "13,355%"}
    claw = {b["id"]: b["value"] for b in k.bonuses("artifacts", 41, 3, 15)}
    assert claw["attribute-health"] == "122,580%" and claw["alchemy"] == "6%" and claw["guardian-power"] == "23,413%"
    assert {b["id"]: b["value"] for b in k.bonuses("beasts", 3, 2, 10)}["alchemy"] == "4.2%"
    assert k.item("beasts", 99) is None and k.bonuses("artifacts", 999, 1, 1) is None
    assert k.hero("Kramatak")["class"] == "god" and k.rarity_name("artifacts", 1) == "Epic"
    groups = {b["id"]: b["group"] for b in k.item("artifacts", 41)["bonuses"]}
    assert groups["mana-heroes"] == "mana" and groups["damage-specialization"] == "damage" and groups["alchemy"] is None


def test_big_values_in_short_form_and_totals_stay_exact():
    from firebot_web import knowledge as k
    assert k.shown(35_719_611.29, True) == "3.6e7%" and k.shown(401_119, True) == "401,119%"
    rows = c.totals([{"item": "A", "title": "Attribute health", "value": "3.6e7%", "number": 35_719_611.29},
                     {"item": "B", "title": "Attribute health", "value": "100%"}])
    assert rows[0]["total"] == round(((1 + 357_196.1129) * 2 - 1) * 100, 2)


def test_knowledge_view_marks_what_is_owned(tmp_path):
    cat = c.Catalog(tmp_path)
    cat.refresh("artifacts", {41: (3, 15)})
    view = c.knowledge_view(cat)
    assert (len(view["beasts"]), len(view["artifacts"])) == (30, 63) and len(view["heroes"]) >= 38
    claw = view["artifacts"][41]
    assert claw["owned"] == {"rarity": "Mythic", "level": 15} and view["artifacts"][0]["owned"] is None
    health = next(b for b in claw["bonuses"] if b["title"] == "Attribute health")
    assert (health["base"], health["now"]) == ("1,400%", "122,580%")
    assert next(m for m in view["machines"] if m["name"] == "Aegis")["code"] == 4
    assert len(view["ranks"]) == 40 and len(view["missions"]) == 10 and view["campaign"]["stars"] is None
    assert all(m["owned"] is None for m in view["machines"]) and not any(r["reached"] for r in view["ranks"])
    data = {"LoadWarfrontReply": [{"warMachineList": [{"code": 4, "xp": 17200, "rarity": 1}], "formationList": [
                {"code": 4, "warMachineHeroCodes": [], "spotIndex": 0}]}, {"easy": [str(n) for n in range(6)]}],
            "CharacterLoad": [{"visualLevel": 130}]}
    view = c.knowledge_view(cat, data)
    assert next(m for m in view["machines"] if m["name"] == "Aegis")["owned"]["level"] == 50
    assert {m["name"]: m["unlocked"] for m in view["missions"]}["Dragon"] is True
    assert [u["name"] for u in view["campaign"]["unlocks"] if u["reached"]] == ["Stormrock"]


def test_hero_with_an_unreadable_name_known_by_its_labels(tmp_path):
    # Molly (2026-12-29): her name stays unread, but Engineer · Ranged · Damage · Energy leaves only her once
    # Fini and Cirilo are read.
    shot = img("hero_molly")
    task = Collection({"enabled": True})
    task._catalog = c.Catalog(tmp_path)
    assert task._by_fields(shot) is None                     # Fini, Cirilo and Molly all fit
    for name in ("Fini", "Cirilo"):
        task._catalog.data["heroes"][name] = {"code": 0}
    hero = task._by_fields(shot)
    assert hero["name"] == "Molly" and hero["class"] == "engineer"


def test_owned_hero_codes_have_names():
    from firebot_web.analytics.model import hero_name
    assert [hero_name(code) for code in (12, 17, 18, 25, 40)] == ["Asmondai", "Randal", "Molly", "Vilon", "Kramatak"]
