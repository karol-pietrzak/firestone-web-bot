"""Build the Firestone research index from the community wiki.

    python -m tools.wiki_research            # fetch the wiki, write firebot_web/data/firestone_research.json
    python -m tools.wiki_research --check    # fetch and compare, write nothing (exit 1 if it changed)

The wiki (firestone-idle-rpg.fandom.com, text under CC BY-SA) lists every Firestone research tree: for
each column its researches (name, description, max level, effect at max) and how many levels the
previous column needs before the column opens, plus how long a level takes. Only that text is kept;
no images are downloaded (the icon file name is kept, it names the research's kind across trees).

The game numbers the trees from 0 (`LoadFirestoneResearchReply` Data[2]); the wiki from 1, and after
tree 21 three trees A, B, C repeat. The game's `firestoneResearches` list holds the levels in the
wiki's order (column by column, top to bottom): checked on 2026-12-23, when game tree 1, almost done,
read [20, 50, 40, 15, 15, 30, 30, 50, 15, 50, 15, 50, 50, 30, 30, 28]: the max levels of wiki Tree 2.
"""
from __future__ import annotations

import argparse
import json
import re
import sys
import time
import urllib.parse
import urllib.request
from pathlib import Path

from firebot_web.updater import _tls

API = "https://firestone-idle-rpg.fandom.com/api.php"
PAGE = "https://firestone-idle-rpg.fandom.com/wiki/"
FIXED = 21
CYCLE = ("A", "B", "C")
OUT = Path(__file__).resolve().parent.parent / "firebot_web" / "data" / "firestone_research.json"

# The research kind the game sends (StartFirestoneResearch's id), by the wiki's icon. Read from the
# bot's own socket logs: which list entry rose after the bot started that id. Kinds not seen yet are
# left out, never guessed.
GAME_IDS = {
    "AttributeDamage.png": 0,
    "AttributeHealth.png": 1,
    "AttributeArmor.png": 2,
    "GuardianPower.png": 4,
    "RainingGold.png": 6,
    "EnemyHealthDecrease.png": 9,
    "BossHealthDecrease.png": 10,
    "RageHeroes.png": 16,
    "ManaHeroes.png": 17,
    "EnergyHeroes.png": 18,
    "MeteoriteHunter.png": 23,
    "FirestoneEffect.png": 24,
    "MeleeHeroes.png": 3,          # seen 2026-12-25 (Fist Fight, tree 3)
    "RangedHeroes.png": 25,        # seen 2026-12-26 (Precision, tree 3)
    "SpellcasterHeroes.png": 26,   # seen 2026-12-26 (Magic Spells, tree 3)
}


def fetch(page: str) -> str:
    query = urllib.parse.urlencode({"action": "parse", "page": page, "prop": "wikitext", "format": "json"})
    req = urllib.request.Request(f"{API}?{query}", headers={"User-Agent": "firestone-web-bot research index"})
    with urllib.request.urlopen(req, timeout=30, context=_tls()) as resp:
        return json.load(resp)["parse"]["wikitext"]["*"]


def _cells(row: str) -> list[str]:
    return [line.strip()[1:].strip() for line in row.strip().splitlines() if line.strip().startswith("|")]


def parse_tree(text: str) -> dict:
    """One tree page's wikitext -> {columns: [...], duration: {...} | None, total_two_slots: str | None}."""
    table = text[text.index("{|"):text.index("|}")]
    columns: list[dict] = []
    for row in table.split("|-")[1:]:
        cells = _cells(row)
        if len(cells) == 1 and "Column" in cells[0]:
            columns.append({"column": len(columns) + 1, "needs": None, "research": []})
        elif len(cells) >= 5:
            if not columns:  # Tree 5's page has no "1st Column" header
                columns.append({"column": 1, "needs": None, "research": []})
            icon = re.search(r"File:([^|\]]+)", cells[0])
            effect = cells[4]
            columns[-1]["research"].append({
                "name": cells[1],
                "description": cells[2],
                "max_level": int(cells[3]),
                "effect_at_max": effect.rstrip("*").strip(),
                "additive": effect.endswith("*"),
                "icon": icon.group(1).strip() if icon else None,
            })
    for m in re.finditer(r"Column (\d+) requires ([\d/]+) levels? in", text):
        n = int(m.group(1))
        if 1 <= n <= len(columns):
            columns[n - 1]["needs"] = [int(x) for x in m.group(2).split("/")]
    slot = 0
    for col in columns:
        for r in col["research"]:
            r["slot"] = slot
            r["game_id"] = GAME_IDS.get(r["icon"])
            slot += 1
    dur = re.search(r"starts at ([^.]+?) for level 1 and increases gradually over the next (\d+) levels"
                    r" up to ([^.]+?)\.", text)
    total = re.search(r"total time required to finish all researches with 2 research slots is ([^.]+)\.", text)
    return {
        "columns": columns,
        "duration": {"level_1": dur.group(1), "over_levels": int(dur.group(2)), "max": dur.group(3)}
        if dur else None,
        "total_two_slots": total.group(1) if total else None,
    }


def build(get=fetch, pause: float = 0.5) -> dict:
    trees = []
    for name in [str(n) for n in range(1, FIXED + 1)] + list(CYCLE):
        page = f"Firestone_Research_Tree_{name}"
        tree = {"tree": name, "page": PAGE + page, **parse_tree(get(page))}
        if name in CYCLE:
            first = FIXED + CYCLE.index(name)
            tree["game_index"] = None
            tree["repeats"] = f"game index {first}, {first + 3}, {first + 6}, ... (tree {first + 1}, {first + 4}, ...)"
            tree["note"] = "Each repeat takes 1 hour longer per level than the one before (wiki)."
        else:
            tree["game_index"] = int(name) - 1
        trees.append(tree)
        time.sleep(pause)
    return {
        "source": PAGE + "Library#Firestone_Research",
        "license": "Text from the Firestone Idle RPG wiki (Fandom), CC BY-SA.",
        "built": time.strftime("%Y-%m-%d"),
        "unlock_rule": ("A column opens once the column before it has the levels in `needs` (wiki: 'Column N "
                        "requires X levels in the previous research(es)'). One number for a column whose "
                        "previous column has several researches is not explained there (each one, or any one); "
                        "a list such as [6, 4, 4] gives one number per previous research, top to bottom."),
        "game_ids": "game_id is the research kind StartFirestoneResearch sends; null = not seen yet.",
        "trees": trees,
    }


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--check", action="store_true", help="compare with the saved index, write nothing")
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
    print(f"{len(data['trees'])} trees, {sum(len(c['research']) for t in data['trees'] for c in t['columns'])} "
          f"researches -> {OUT}" + ("" if not same else " (unchanged)"))
    return 0


if __name__ == "__main__":
    sys.exit(main())
