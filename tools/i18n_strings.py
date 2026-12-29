"""List the English texts the app shows, for the translations in firebot_web/ui/i18n/.

    python tools/i18n_strings.py > en.json

Texts come from the page (markup, and string literals in its script), the settings (labels, help, options) and
the bot's log lines (report()/print() f-strings, with each {expression} made a {0}, {1}… placeholder). Texts
written by the page with ${…} become patterns the same way. Prints a JSON object: English -> "" (to fill).
"""
from __future__ import annotations

import ast
import json
import re
import sys
from html.parser import HTMLParser
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
WORDS = re.compile(r"[A-Za-z]{3,}")
NOT_TEXT = {"bitems", "face nopic", "pic nopic", "rsec", "sw rest", "WaveGoldMultiplier", "FirestonesBonusMultiplier", "FirestoneEffectTotal", "t bparts", "margin:0 0 4px", "buff-card", "buffcols", "margin:8px 0 0", "BasicDamageForAllHeroes", "t buffs", "#settings, .help, option", "chip bonus", "sealline need", "next none", "margin:0 0 6px", "margin:4px 0", "t plan", "Content-Type", "shots/", ", minute:", "}. Every 25 levels doubles a hero"}
NAMES = {"English", "Polski", "Português", "Español", "Deutsch", "Українська", "tlhIngan Hol (Klingon)", "Firestone Bot",
         "Guardian of Olympus", "Gatekeeper of Asgard", "Lord of Aether", "World Domination"}   # map ranks and an event, as the game writes them


def css(t: str) -> bool:
    """'font-size:12px; padding:4px': every part is a property: value (a sentence with a ';' and a ':' is not)."""
    parts = [p for p in t.split(";") if p.strip()]
    return ";" in t and all(re.fullmatch(r"\s*[a-z-]+\s*:[^:]*", p) for p in parts)


def keep(t: str) -> bool:
    t = t.strip()
    if not t or not WORDS.search(t) or len(t) > 1500:
        return False
    if re.fullmatch(r"[\w.#:\-\[\]=>*~ ]+", t) and (" " not in t or t.startswith(("#", "."))) and not t[:1].isupper():
        return False                                   # ids, classes, selectors, keys
    if re.search(r"^(/api|https?:|var\(|rgba?\(|translate|matrix|M\d|\d+px)", t) or "=>" in t or "${" in t:
        return False
    if re.fullmatch(r"(\{\d\}[\s:·,/()\-–+×%]*)+", t):
        return False
    if css(t) or t.startswith(("[", ".", "/", "{0}.json")) or re.fullmatch(r"[A-Z]{2,10}", t) \
            or re.fullmatch(r"[a-z]+/[a-z+.-]+|[\w-]+:\s*\S+|[a-z-]+ [a-z-]*r|\w+-\w+ .*", t) or t in NOT_TEXT:
        return False                                   # css, selectors, mime types, tag and class names
    if t in NAMES:
        return False
    return len(re.sub(r"\{\d\}", "", t).strip()) >= 3


def placeholders(template: str, rx: re.Pattern) -> str:
    n = iter(range(10))
    return rx.sub(lambda m: "{%d}" % next(n, 9), template)


class Markup(HTMLParser):
    def __init__(self):
        super().__init__()
        self.out, self.skip = [], 0

    def handle_starttag(self, tag, attrs):
        if tag in ("script", "style"):
            self.skip += 1
        for k, v in attrs:
            if k in ("title", "placeholder", "aria-label") and v:
                self.out.append(v)

    def handle_endtag(self, tag):
        if tag in ("script", "style"):
            self.skip -= 1

    def handle_data(self, data):
        if not self.skip:
            self.out.append(" ".join(data.split()))


def page_texts() -> list[str]:
    html = (ROOT / "firebot_web/ui/page.html").read_text(encoding="utf-8")
    m = Markup()
    m.feed(html)
    texts = list(m.out)
    script = "\n".join(re.findall(r"<script[^>]*>(.*?)</script>", html, re.S))
    script = re.sub(r"^\s*//.*$", "", script, flags=re.M)
    script = re.sub(r"'\s*\+\s*\n\s*'", "", script)          # 'a long text ' +\n 'goes on' is one text
    for q in ("'", '"'):
        texts += [t.replace("\\'", "'") for t in re.findall(rf"{q}((?:[^{q}\\\n]|\\.)*){q}", script)]
    for t in re.findall(r"`([^`]*)`", script):
        texts.append(placeholders(t, re.compile(r"\$\{(?:[^{}]|\{[^{}]*\})*\}")))
    return texts


def settings_texts() -> list[str]:
    sys.path.insert(0, str(ROOT))
    from firebot_web.settings import SECTIONS
    out = []
    for s in SECTIONS:
        out += [s.title, s.help]
        for f in s.fields:
            # An "order" field's options are game names (Firestone researches): they stay as the game writes them.
            out += [f.label, f.help] + ([] if f.kind == "order" else [label for _, label in f.options])
    return out


def _strings(arg) -> list[str]:
    """The texts an argument can be: a string, an f-string ({expression} -> {0}…), either side of an if-else."""
    if isinstance(arg, ast.Constant) and isinstance(arg.value, str):
        return [arg.value]
    if isinstance(arg, ast.IfExp):
        return _strings(arg.body) + _strings(arg.orelse)
    if isinstance(arg, ast.JoinedStr):
        parts, n = [], 0
        for v in arg.values:
            if isinstance(v, ast.Constant):
                parts.append(str(v.value))
            else:
                parts.append("{%d}" % min(n, 9))
                n += 1
        return ["".join(parts)]
    return []


def log_texts() -> list[str]:
    out = []
    for path in (ROOT / "firebot_web").rglob("*.py"):
        for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
            if not isinstance(node, ast.Call):
                continue
            name = getattr(node.func, "id", getattr(node.func, "attr", ""))
            if name not in ("report", "print", "RuntimeError", "log", "info", "warning", "say") or not node.args:
                continue
            out += _strings(node.args[-1])
    return [re.sub(r"^\[\{0\}\] ", "", re.sub(r"^\[[a-z_]+\] ", "", t)) for t in out]


def server_texts() -> list[str]:
    """Sentences the analytics send to the page (notes, reasons, what an upgrade does), and the labels of the
    Runs tab (actions, the bot's events, what the chests held: '3 rare gear' is the pattern '{0} rare gear')."""
    out = []
    for path in sorted((ROOT / "firebot_web/analytics").glob("*.py")):
        tree = ast.parse(path.read_text(encoding="utf-8"))
        docs = {id(n.body[0].value) for n in ast.walk(tree)
                if isinstance(n, (ast.Module, ast.FunctionDef, ast.ClassDef)) and n.body
                and isinstance(n.body[0], ast.Expr)}
        inner = {id(v) for n in ast.walk(tree) if isinstance(n, ast.JoinedStr) for v in n.values}
        for n in ast.walk(tree):
            if id(n) in docs or id(n) in inner or not isinstance(n, (ast.Constant, ast.JoinedStr)):
                continue
            for t in _strings(n):
                if len(t.split()) >= 3 and t not in SERVER_SKIP:
                    out.append(t)
    sys.path.insert(0, str(ROOT))
    from firebot_web.analytics import loot, runs
    out += [label for label, _ in runs.ACTIONS] + ["task failures", "reloads for a stuck run", "stuck warnings"]
    out += [f"{{0}} {r} {w}" for r in loot.RARITY.values() for w in ("gear", "jewel", "soulstone")]
    out += ["{0} jewel components", "{0} conduits", "{0} glyphs", "{0} consumables"]
    return out


# Analytics strings that are not shown: a tesseract option, pieces of log lines the runs are read from.
SERVER_SKIP = {"--psm 7 -c tessedit_char_whitelist={0}", "the run has been on stage",
               "reloading the game to get the run moving", "best stage {0}", "run ended after {0}",
               "longest on one stage: {0} for {1}"}


# Texts the page puts together from pieces (a name and a word, a number and a word): as patterns.
EXTRA = ["{0} (bench)", "all heroes: {0}", "this hero: {0}", "armor", "damage", "health", "gold",
         "damage+health+armor", "×{0} armor", "×{0} damage", "×{0} health", "×{0} gold", "max", "live", "running",
         "leader", "{0} → {1} ({2})", "legendary seal", "mythic seal", "Legendary seal", "Mythic seal",
         "Legendary + Mythic seal", "Data from {0}.", "{0} next at {1}", "{0} failed: {1}", "running {0}",
         "{0} done", "connected to the game", "paused from the settings page", "resumed from the settings page",
         "data refreshed", "game reloaded", "reloading the game to refresh the data",
         "reloading the game to get the run moving again", "no message from the game for {0} min: reconnecting to it", "resumed while you play (until you stop playing for a while)",
         "{0} next at {1} (after what you did in the game)", "Common", "Uncommon", "Rare", "Epic", "Mythic",
         "Titan", "Angel", "Celestial", "Damage", "Tank", "Healer", "{0}: next at {1}", "{0}: done",
         "Started {0} (you asked)", "paused", "reached", "now", "today", "unknown",
         "tomorrow {0}", "{0} (off)", "{0} jewel dust", "{0} void crystals", "· {0} void crystals", "{0} × {1}", "{0} +{1}%", "From the last game load", "connecting…",
         # analytics/upgrades.py: war machine jobs, jewel and soulstone names shown on the Next upgrades card
         "Damage dealer", "toughness", "The strongest hitter: only damage counts.",
         "Takes the hits: health, and armor that cuts what each enemy hit takes off.",
         "Its heals grow with its damage, so damage counts.", "Damage counts.", "Damage jewel", "Health jewel",
         "Armor jewel", "Damage + health jewel", "Damage + armor jewel", "Health + armor jewel", "Damage soulstone",
         "Health soulstone", "Armor soulstone", "Gold soulstone", "Firestone soulstone", "All-heroes soulstone",
         "Legendary", "(becomes {0})", "titan seal", "angel seal", "celestial seal",
         # analytics/runs.py: the buffs in the game's stat summary, on the Runs tab
         "Hero damage", "Hero health", "Hero armor", "Guardian damage", "Gold", "Firestones found",
         "Firestone effect", "Honor (map missions)", "Team bonus", "Leadership", "Damage heroes", "Tank heroes",
         "Healer heroes", "Melee heroes", "Ranged heroes", "Spellcaster heroes", "Rage heroes", "Mana heroes",
         "Energy heroes", "Enemy health", "Boss health", "Enemy damage", "Boss damage", "Attack speed multiplier",
         "Critical chance", "Critical damage", "Dodge", "{0} points",
         # analytics/buffs.py: the parts of a buff on the Analytics tab
         "Wrists", "Relics", "Rings", "All-heroes soulstones", "Gold soulstones"]


def main() -> None:
    sys.stdout.reconfigure(encoding="utf-8")        # Windows prints in its own code page otherwise
    seen: dict[str, str] = {}
    for t in page_texts() + settings_texts() + log_texts() + server_texts():
        t = " ".join(t.split())
        if keep(t):
            seen.setdefault(t, "")
    for t in EXTRA:
        seen.setdefault(t, "")
    json.dump(seen, sys.stdout, ensure_ascii=False, indent=1, sort_keys=True)
    print()


if __name__ == "__main__":
    main()
