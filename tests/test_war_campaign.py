"""War machine campaign: battle results from the server's reply, progress per difficulty, the task on real screenshots."""

import json
from pathlib import Path
from types import SimpleNamespace

import cv2

from firebot_web.analytics.battles import outcome
from firebot_web.net.protocol import Message
from firebot_web.net.socket import WarfrontState
from firebot_web.tasks.war_crews import MISSION
from firebot_web.tasks.warfront import WarCampaign
from firebot_web.vision import vision as v

FIX = Path(__file__).parent / "fixtures"


def img(name):
    return cv2.imread(str(FIX / f"{name}.png"))


def squad(hp, enemy=False):
    return json.dumps({"warMachineList": [{"code": "PC" if enemy else i, "HT": f"{h}e+0", "slot": i}
                                          for i, h in enumerate(hp)]})


def battle(entries, ours=(100, 100), theirs=(50, 50), lvl=7, dif=1):
    return [squad(ours), squad(theirs, enemy=True), json.dumps({"battleLogEntries": entries}),
            json.dumps({"lvl": str(lvl), "dif": str(dif)}), False]


WIN = [{"A": 1, "SA": 0, "ST": 0, "D": "60e+0", "H": "-10e+0"},
       {"A": 0, "SA": 1, "ST": 0, "D": "30e+0", "H": "70e+0"},
       {"A": 1, "Type": "SP", "SA": 1, "STS": [1], "DS": ["70e+0"], "HS": ["-20e+0"]}]
# The enemy hits hard, one of ours heals: a heal lands on its own side, not on the enemy.
LOSS = [{"A": 1, "SA": 0, "ST": 0, "D": "20e+0", "H": "30e+0"},
        {"A": 0, "SA": 0, "ST": 0, "D": "100e+0", "H": "0e+0"},
        {"A": 1, "Type": "Heal", "SA": 1, "ST": 1, "Heal": "5e+0", "H": "100e+0"},
        {"A": 0, "SA": 1, "STS": [1], "DS": ["120e+0"], "HS": ["-20e+0"]}]


def test_outcome_of_a_won_and_a_lost_battle():
    assert outcome([json.loads(x) if isinstance(x, str) else x for x in battle(WIN)]) == (True, 0.0)
    won, left = outcome(battle(LOSS))
    assert not won and left == 80 / 100          # 30 + 50 of the enemy's 100 left


def test_outcome_unreadable_or_unfinished():
    assert outcome([]) is None
    assert outcome(battle([{"A": 1, "SA": 0, "ST": 0, "D": "1e+0", "H": "49e+0"}])) is None


def reply(data, t=100.0):
    return Message(t, True, "StartCampaignBattleReply", "WarfrontReplies",
                   [json.loads(x) if isinstance(x, str) else x for x in data])


def test_campaign_progress_from_the_load_and_the_battles_won():
    state = WarfrontState()
    assert state.campaign_next() is None
    state.on_message(Message(1.0, True, "LoadWarfrontReply", "WarfrontReplies",
                             [{}, {"easy": ["0", "1", "2"], "normal": ["0"], "hard": []}, 0, {"missionIds": []}]))
    assert state.campaign_next() == [("easy", 3), ("normal", 1), ("hard", 0)]
    state.on_message(reply(battle(LOSS, lvl=1, dif=1)))
    assert state.campaign_next()[1] == ("normal", 1) and state.last_battle["won"] is False
    state.on_message(reply(battle(WIN, lvl=1, dif=1)))
    assert state.campaign_next()[1] == ("normal", 2) and state.last_battle["won"] is True


def test_a_liberation_battle_is_not_a_campaign_mission():
    state = WarfrontState()
    state.on_message(Message(1.0, True, "LoadWarfrontReply", "WarfrontReplies",
                             [{}, {"easy": ["0"]}, 0, {"missionIds": []}]))
    data = battle(WIN)
    data[3] = json.dumps({"dif": "2"})                  # liberation: no "lvl"
    state.on_message(reply(data))
    assert state.campaign_next() == [("easy", 1)] and state.last_battle is None


class FakeGame:
    """Campaign map (Easy) -> (mission) "Easy - Mission 44" -> (Fight) battle reply -> back on the map."""

    def __init__(self, missions, results):
        self.socket = SimpleNamespace(warfront=SimpleNamespace(campaign_next=lambda: missions))
        self.results = list(results)
        self.screen_img = None
        self.clicks, self.went, self.shots, self.said, self.fights = [], [], [], [], 0
        self.say = self.said.append
        self.reply = None

    def go(self, target):
        self.went.append(target)
        self.screen_img = img("warfront")

    def click(self, point, wait=None):
        self.clicks.append(point)
        if point == MISSION and self.screen() == "warfront":
            self.screen_img = img("wm_mission")
        elif self.screen() == "wm_mission" and abs(point[1] - 478) < 30:     # Fight
            self.fights += 1
            self.reply = SimpleNamespace(data=battle(WIN if self.results.pop(0) else LOSS))
            self.screen_img = img("warfront")

    def shot(self):
        return self.screen_img

    def screen(self):
        return v.recognise(self.screen_img)

    def wait_for(self, screen, timeout=4):
        return self.screen() == screen

    def wait_for_message(self, name, since, timeout=4):
        return self.reply if name == "StartCampaignBattleReply" else None

    def sleep(self, s):
        pass

    def home(self):
        pass

    def save_shot(self, label, img=None):
        self.shots.append(label)
        return label


def test_fights_the_next_mission_until_the_tries_run_out():
    game = FakeGame([("easy", 43)], [False, False])
    WarCampaign({"enabled": True, "tries": 2}).run(game)
    assert game.fights == 2 and game.shots == []
    assert "easy 44: lost 2x, the enemy kept at least 80% of its health" in game.said[-1]


def test_a_win_goes_on_to_the_next_mission_after_checking_its_title():
    game = FakeGame([("easy", 43)], [True])
    WarCampaign({"enabled": True}).run(game)
    # The fake map still shows mission 44, so mission 45 is not fought: never a mission other than the expected one.
    assert game.fights == 1 and "war-campaign-other-mission" in game.shots
    assert "easy 44: won" in game.said[-1]


def test_never_fights_a_mission_it_did_not_expect():
    game = FakeGame([("easy", 50)], [True])
    WarCampaign({"enabled": True}).run(game)
    assert game.fights == 0 and game.shots == ["war-campaign-other-mission"]


def test_a_mission_without_a_chance_is_not_fought(monkeypatch):
    from firebot_web.analytics import campaign
    chances = {"easy": 0, "normal": None}
    monkeypatch.setattr(campaign, "chance", lambda store, name, mission: chances[name])
    game = FakeGame([("easy", 43)], [True])
    WarCampaign({"enabled": True}).run(game)
    assert game.fights == 0 and game.went == []              # nothing to fight: the campaign isn't opened
    assert "not fought, no chance to win yet: easy 44" in game.said[-1]
    chances["easy"] = 1
    game = FakeGame([("easy", 43)], [False])
    WarCampaign({"enabled": True, "tries": 1}).run(game)
    assert game.fights == 1


def test_the_chance_is_unknown_without_measured_machines():
    from firebot_web.analytics import campaign
    assert campaign.chance(None, "easy", 1) is None and campaign.chance({}, "easy", 1) is None
