"""Build the bot's game knowledge (beasts, ancient artifacts, heroes) from the community wiki.

    python -m tools.wiki_knowledge            # fetch the wiki, write firebot_web/data/game_knowledge.json
    python -m tools.wiki_knowledge --check    # fetch and compare, write nothing (exit 1 if it changed)

The wiki (firestone-idle-rpg.fandom.com, text under CC BY-SA) lists every beast and artifact with its bonuses
at level 1 of its first rarity, and how levels and rarities raise them; each hero's page names its class,
attack style, specialization and resource. Only that text is kept; no images are downloaded.

Game codes: a beast's or artifact's code in the game's lists (LoadScarabGameReply.beasts, TavernLoadReply
.artifacts) is its place in the wiki's list, counted from 0: checked on 2026-12-27 against all 14 the player
owned (6 beasts, 8 artifacts), every bonus value matching to the digit. Hero codes are not in the wiki's
order: they stay learned from the game (firebot_web/collection.py).
"""

from __future__ import annotations

import argparse
import json
import re
import sys
import time
from pathlib import Path

if __package__ in (None, ""):
    sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from tools.wiki_research import API, fetch  # noqa: E402
import urllib.parse  # noqa: E402
import urllib.request  # noqa: E402

from firebot_web.updater import _tls  # noqa: E402

OUT = Path(__file__).resolve().parent.parent / "firebot_web" / "data" / "game_knowledge.json"
PAGE = "https://firestone-idle-rpg.fandom.com/wiki/"

# The wiki's bonus names -> the names the game shows (its tooltips' titles, seen 2026-12): the rest only lose
# the capital on their second word ("Raining Gold" -> "Raining gold").
GAME_TITLES = {"All Attributes": "All main attributes", "Heroes Damage": "Heroes' damage",
               "War Machine Health": "War machine's health", "War Machine Damage": "War machine's damage",
               "War Machine Armor": "War machine's armor", "Firestone Finder": "Firestone Finder"}


def game_title(wiki: str) -> str:
    if wiki in GAME_TITLES:
        return GAME_TITLES[wiki]
    first, *rest = wiki.split(" ")
    return " ".join([first] + [w.lower() for w in rest])


def slug(title: str) -> str:
    """The id the bot keeps a bonus under (its icon's id in the catalog): "War machine's health" ->
    "war-machine-s-health"."""
    return re.sub(r"[^a-z0-9]+", "-", title.lower()).strip("-")


def group(wiki: str) -> str | None:
    """The hero group a bonus is for, as the hero windows spell it: "Rage Heroes" -> "rage", "Tank
    Specialization" -> "tank". None: every hero, or the account."""
    m = re.fullmatch(r"(\w+) (Heroes|Specialization)", wiki)
    return m.group(1).lower() if m and wiki != "All Heroes" else None


def parse_items(text: str, template: str) -> list[dict]:
    out = []
    for i, body in enumerate(re.findall(r"\{\{" + template + r"\|([^}]*)\}\}", text)):
        parts = [p.strip() for p in body.split("|")]
        bonuses = []
        for name, value in zip(parts[2::2], parts[3::2]):
            title = game_title(name)
            bonuses.append({"id": slug(title), "title": title, "base": value, "group": group(name)})
        out.append({"code": i, "name": parts[0], "bonuses": bonuses})
    return out


def _api(**query) -> dict:
    query["format"] = "json"
    req = urllib.request.Request(f"{API}?{urllib.parse.urlencode(query)}",
                                 headers={"User-Agent": "firestone-web-bot research index"})
    with urllib.request.urlopen(req, timeout=30, context=_tls()) as resp:
        return json.load(resp)


def hero_pages() -> list[str]:
    got = _api(action="query", list="embeddedin", eititle="Template:Infobox/Heroes", eilimit=500)
    return sorted(m["title"] for m in got["query"]["embeddedin"] if m.get("ns") == 0)


INFOBOX = {"class": "class", "attackstyle": "attack_style", "speciality": "specialization", "resource": "resource",
           "unlocksat": "unlocks_at", "fullname": "full_name"}


def parse_hero(text: str) -> dict:
    box = text[text.index("{{Infobox/Heroes"):]
    box = box[:box.index("}}")]
    out = {}
    for line in box.splitlines():
        m = re.match(r"\s*\|\s*(\w+)\s*=\s*(.*?)\s*$", line)
        if m and m.group(1) in INFOBOX and m.group(2):
            key, value = INFOBOX[m.group(1)], re.sub(r"\[\[(?:[^|\]]*\|)?([^\]]*)\]\]", r"\1", m.group(2))
            out[key] = value if key in ("unlocks_at", "full_name") else value.lower()
    return out


RULES = {
    "beasts": {
        "rarities": ["Common", "Uncommon", "Rare", "Epic", "Legendary", "Mythic", "Titan", "Angel", "Celestial",
                     "Immortal", "Primordial"],
        "first_rarity": 1,
        "level": {"*": 1.1, "spirit": None, "alchemy": None, "librarian": None},
        "rarity": {"*": ["x", 2], "alchemy": ["+", 0.15], "librarian": ["+", 0.15]},
        "spirit": [1000, 3000, 5200, 7600, 10200, 13000, 16000, 19200, 22600, 26200, 30000],
        "wiki": ("Each level raises every bonus except spirit, alchemy and librarian by 10% (multiplied); each "
                 "rarity doubles them, alchemy and librarian +0.15%; spirit comes from the rarity."),
    },
    "artifacts": {
        "rarities": ["Epic", "Legendary", "Mythic", "Titan", "Angel", "Celestial", "Immortal", "Primordial"],
        "first_rarity": 1,
        "level": {"*": 1.06, "attribute-health": 1.1236, "attribute-armor": 1.1236, "regeneration": None,
                  "alchemy": None, "librarian": None, "explorer": None, "war-machine": None},
        "rarity": {"*": ["x", 2], "attribute-health": ["x", 4], "attribute-armor": ["x", 4],
                   "regeneration": ["+", 0.5], "alchemy": ["+", 0.5], "librarian": ["+", 0.5],
                   "explorer": ["+", 0.2], "war-machine": ["+", 5]},
        "wiki": ("Each level raises the bonuses by 6% (12.36% health and armor; none for regenerations, alchemy, "
                 "librarian, explorer and war machine bonuses), multiplied; each rarity doubles them (x4 health "
                 "and armor, +0.5% regenerations, alchemy and librarian, +0.2% explorer, +5% war machine)."),
    },
    "combine": "Bonuses of the same kind multiply across beasts and artifacts: (1 + a) x (1 + b) - 1.",
}


def build(pause: float = 0.4) -> dict:
    beasts = parse_items(fetch("Beasts"), "Beast")
    artifacts = parse_items(fetch("Ancient Artifacts"), "Artifact")
    heroes = {}
    for name in hero_pages():
        try:
            info = parse_hero(fetch(name))
        except ValueError:
            continue
        if info.get("class"):
            heroes[name] = info
        time.sleep(pause)
    return {
        "source": [PAGE + "Beasts", PAGE + "Ancient_Artifacts", PAGE + "Heroes"],
        "license": "Text from the Firestone Idle RPG wiki (Fandom), CC BY-SA.",
        "built": time.strftime("%Y-%m-%d"),
        "codes": "A beast's or artifact's code in the game's lists is its place here (code). Hero codes are learned.",
        "rules": RULES,
        "beasts": beasts,
        "artifacts": artifacts,
        "heroes": heroes,
    }


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--check", action="store_true", help="compare with the saved file, write nothing")
    args = ap.parse_args(argv)
    data = build()
    old = json.loads(OUT.read_text(encoding="utf-8")) if OUT.exists() else None
    same = old is not None and {**old, "built": ""} == {**data, "built": ""}
    if args.check:
        print("unchanged" if same else "the wiki changed")
        return 0 if same else 1
    if not same:
        OUT.parent.mkdir(parents=True, exist_ok=True)
        OUT.write_text(json.dumps(data, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
    print(f"{len(data['beasts'])} beasts, {len(data['artifacts'])} artifacts, {len(data['heroes'])} heroes -> {OUT}"
          + (" (unchanged)" if same else ""))
    return 0


if __name__ == "__main__":
    sys.exit(main())
