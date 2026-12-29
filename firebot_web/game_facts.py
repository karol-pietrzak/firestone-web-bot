"""What the community wiki says about map missions and the war machine campaign, for the Knowledge tab and the goals
(pages "Map", "Gear" and "Warfront Campaign", read 2026-12-29, text under CC BY-SA). War machines are in
analytics/squad.py and analytics/campaign.py, map ranks in analytics/goals.py: the bot works with those itself."""

from __future__ import annotations

# (mission, minutes before the game's +-20%, squads, reward, what unlocks it: ("level", n) or ("power", gear power),
#  one mission in how many is of this kind: None when the rank sets it)
MISSIONS = [
    ("Scout", 30, 1, "10 Strange Dust", None, None),
    ("Adventure", 60, 1, "2 Scrolls", None, None),
    ("War", 120, 1, "Common Chest (70%), Uncommon Chest (20%), Rare Chest (10%)", None, None),
    ("Monster", 420, 2, "Epic Chest", ("level", 70), 3),
    ("Dragon", 240, 2, "50 Dragon Blood", ("level", 120), None),
    ("Naval", 420, 2, "Legendary Chest", ("level", 140), 4),
    ("Titan", 420, 2, "Mythic Chest", ("power", 5_000_000_000), 4),
    ("Shadow", 420, 2, "Titan Chest", ("power", 60_000_000_000), 4),
    ("Sacred", 420, 2, "Angel Chest", ("power", 700_000_000_000), 4),
    ("Mystery", 5, 1, "1 Mystery Box", None, None),       # only in the World Domination event
]
# Gear power goals: the missions it unlocks, lowest first.
POWER_GOALS = [(name, needs[1]) for name, _, _, _, needs, _ in MISSIONS if needs and needs[0] == "power"]
# Campaign stars (one for each mission won) -> what they unlock: ("mode" difficulty | "daily" mission | "chest", name).
CAMPAIGN_STARS = [
    (5, "daily", "Stormrock"), (10, "daily", "Mythshore"), (19, "mode", "normal"), (20, "daily", "Moonglen"),
    (40, "daily", "Maplemere"), (60, "daily", "Goldfell"), (70, "daily", "Ethereal Cavern"), (79, "mode", "hard"),
    (80, "daily", "Xandor"), (100, "chest", "Diamond Chest"), (110, "daily", "Talamer"),
    (120, "daily", "Dragon's Lair"), (145, "chest", "Opal Chest"), (155, "daily", "Hombor"),
    (190, "chest", "Emerald Chest"), (190, "daily", "Stormspire"), (221, "mode", "insane"),
    (318, "mode", "nightmare"), (319, "chest", "Platinum Chest"), (319, "daily", "Thal Badur"),
    (430, "chest", "Bloodstone Chest"), (430, "daily", "Ripfall"), (449, "mode", "merciless"),
]


def missions(level: int | None = None, power: float | None = None) -> list[dict]:
    """The mission kinds with their honor (1 per squad and 30 minutes) and emblems of courage (5 per honor), and whether
    the player has unlocked them: None when that isn't known or nothing unlocks it."""
    out = []
    for name, minutes, squads, reward, needs, one_in in MISSIONS:
        honor = max(1, squads * minutes // 30)
        have = {"level": level, "power": power}.get(needs[0]) if needs else None
        out.append({"name": name, "minutes": minutes, "squads": squads, "reward": reward, "honor": honor,
                    "emblems": 5 * honor, "needs": {"kind": needs[0], "value": needs[1]} if needs else None,
                    "one_in": one_in, "event": name == "Mystery",
                    "unlocked": have >= needs[1] if needs and have is not None else None})
    return out
