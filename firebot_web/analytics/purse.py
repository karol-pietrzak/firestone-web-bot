"""Tools, blueprints, jewel dust and soulstone dust earned and spent since the game last loaded.

The game sends what the player has only when it loads (CurrenciesLoadReply), so in between the bot counts: what the
engineer, the campaign loot, won missions, chests, gifts, mail and the daily liberation quest give, less what upgrades
cost. Checked 2026-12-29 against two weeks of logs (135 loads): the tools agree at every one, the blueprints at 111 and
at all of the last three days'. A jewel or soulstone the player already has turns into dust; that count is a little low
at some loads, mostly for jewels. A new load corrects everything (for example, anything bought in a shop).
"""

from __future__ import annotations

import re

from firebot_web.analytics import campaign, squad, upgrades

BLUEPRINTS, TOOLS = squad.BLUEPRINTS, squad.TOOLS
ITEMS = {"CUR024": BLUEPRINTS, "CUR034": TOOLS}   # in rewards their numbers are one higher than in the balance
_REWARDS = re.compile(r"^(Open|Claim|Complete|Do)\w+Reply$")   # not Get...Reply: those list rewards still to be won
LIBERATION_QUEST = "6"
DUPLICATE = (0, 10, 30, 90, 270)   # dust for a spare jewel or soulstone, by rarity (1 = Common)
# Kind of stone -> (its list in the messages, the enchants made since the heroes loaded, its dust, an enchant's cost).
STONES = {"Jewel": ("jewelsRaw", "JewelEnchants", upgrades.JEWEL_DUST, upgrades.jewel_cost),
          "Soulstone": ("soulstonesRaw", "SoulstoneEnchants", upgrades.SOULSTONE_DUST, upgrades.soulstone_cost)}
# Blueprints for the first mission of each difficulty; 10 more for each mission after it (wiki "Warfront Campaign").
FIRST_WIN = {"easy": 100, "normal": 315, "hard": 620, "insane": 1130, "nightmare": 1600, "merciless": 2500}


def rewards(data) -> dict[str, int]:
    """The tools and blueprints anywhere in a message's reward lists."""
    out: dict[str, int] = {}
    if isinstance(data, dict):
        code = ITEMS.get(str(data.get("itemType") or data.get("SKU") or data.get("Code")))
        if code:
            out[code] = int(data.get("quantity", data.get("q", data.get("Quantity", 0))) or 0)
        data = list(data.values())
    for item in data if isinstance(data, list) else []:
        for code, n in rewards(item).items():
            out[code] = out.get(code, 0) + n
    return out


def mails(data) -> dict[str, dict[str, int]]:
    """The listed mails that hold tools or blueprints: {mail id: what it holds}."""
    return {str(m["id"]): got for m in data or [] if isinstance(m, dict) and "id" in m
            and (got := rewards(m.get("rewards")))}


def loot(store) -> int:
    """Blueprints in one campaign loot, and in the daily liberation quest: 100, and 2 more for every 5 stars."""
    return 100 + 2 * (sum(n for _, n in campaign.progress(store) or []) // 5)


def _blueprint_level(store, machine: str, kind: str) -> int:
    front = next((x for x in store.get("LoadWarfrontReply") or [] if isinstance(x, dict) and "warMachineList" in x), {})
    for m in front.get("warMachineList") or []:
        if str(m.get("id")) == machine:
            level = next((int(b.get("l", 0)) for b in m.get("blueprintUpgradesRaw") or []
                          if str(b.get("c", 0)) == kind), 0)
            return level + ((store.get("MachineBlueprints") or {}).get(machine) or {}).get(kind, 0)
    return 0


def _stone(store, key: str, hero: int, slot: int) -> dict:
    heroes = next((x["list"] for x in store.get("SetHeroesReply") or [] if isinstance(x, dict) and "list" in x), [])
    return next((x for h in heroes if h.get("code") == hero for x in h.get(key) or [] if x.get("s") == slot), {})


def _enchant(store, kind: str, hero: int, slot: int) -> dict[str, int]:
    key, done, dust, cost = STONES[kind]
    level = _stone(store, key, hero, slot).get("e", 0) + (store.get(done) or []).count([hero, slot])
    return {dust: -cost(level, slot)[0]}


def _spares(store, data) -> dict[str, int]:
    """Dust from a chest: each stone that isn't better than the one worn, or the worn one it replaces."""
    out: dict[str, int] = {}
    for key, _, dust, _ in STONES.values():
        for part in data:
            for x in (part.get(key) or []) if isinstance(part, dict) else []:
                worn = int(_stone(store, key, int(x["h"]), int(x["s"])).get("r", 0))
                rarity, count = int(x["r"]), int(x.get("q", 1))
                gain = DUPLICATE[rarity] * count if rarity <= worn else DUPLICATE[worn] + DUPLICATE[rarity] * (count - 1)
                out[dust] = out.get(dust, 0) + gain
    return out


def change(store, msg) -> dict[str, int]:
    """What an incoming message adds or takes: {currency code: amount}. `store`: the data as it was before it."""
    name, data = msg.name, msg.data
    try:
        if name == "ClaimToolsReply":
            return {TOOLS: int(data[1])}
        if name == "ClaimWarfrontCampaignLootReply":
            return {BLUEPRINTS: loot(store)}
        if name == "QuestClaimReply":
            return {BLUEPRINTS: loot(store)} if str(data[0]) == LIBERATION_QUEST else {}
        if name == "ClaimSystemMailReply":
            return dict((store.get("MailRewards") or {}).get(str(data[0])) or {})
        if name == "WarMachineBlueprintUpgradeReply":
            level = _blueprint_level(store, str(data[0]), str(data[1]))
            return {BLUEPRINTS: -sum(squad.blueprint_cost(level + n) for n in range(int(data[2])))}
        if name == "WarmachineRarityLevelUpReply":
            _, rarity = store.get("RarityAsked") or (None, None)
            return {TOOLS: -squad.RARITIES[int(rarity)][1]} if rarity is not None else {}
        if name == "StartCampaignBattleReply":
            info = data[3] if len(data) > 3 and isinstance(data[3], dict) else {}
            if "lvl" not in info or not (campaign.outcome(data) or (False,))[0]:
                return {}                                       # a daily mission, or a lost battle
            return {BLUEPRINTS: list(FIRST_WIN.values())[int(info["dif"])] + 10 * int(info["lvl"])}
        if name in ("EnchantJewelReply", "EnchantSoulstoneReply"):
            return _enchant(store, name[len("Enchant"):-len("Reply")], int(data[0]), int(data[1]))
        if _REWARDS.match(name):
            return {**rewards(data), **_spares(store, data)}
    except (KeyError, IndexError, TypeError, ValueError):
        pass
    return {}


def merge_load(old, new):
    """The balance after a CurrenciesLoadReply, and whether it was a full load. Once a day the game sends one with a
    single event currency: that one updates the balance instead of replacing it."""
    try:
        before, now = old[0]["curs"], new[0]["curs"]
    except (KeyError, IndexError, TypeError):
        return new, True
    if 2 * len(now) >= len(before):
        return new, True
    fresh = {(c.get("c"), c.get("t")) for c in now}
    return [{**old[0], "curs": [c for c in before if (c.get("c"), c.get("t")) not in fresh] + now}, *old[1:]], False
