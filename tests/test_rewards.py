"""Quests, battle pass and event prizes: what is seen as claimable on real screens."""

import json
from pathlib import Path

import cv2
import pytest

from firebot_web.net.protocol import parse_incoming
from firebot_web.net.socket import MailState
from firebot_web.tasks.rewards import EventPrizes, Quests, battle_pass_claimables, claim_point, bells
from firebot_web.vision import vision as v

F = Path(__file__).parent / "fixtures"


def img(name):
    return cv2.imread(str(F / f"{name}.png"))


@pytest.mark.parametrize("shot,screen", [
    ("profile", "profile"), ("quests_daily", "profile"), ("quests_weekly", "profile"),
    ("battle_pass_rewards", "battle_pass"), ("battle_pass_challenges", None), ("mailbox_empty", "mailbox"),
    ("events", "events"), ("main_bells", "main"),
])
def test_reward_screens(shot, screen):
    assert v.recognise(img(shot)) == screen


def test_quest_claims_only_green():
    assert v.find_green_buttons(img("quests_daily"), Quests.CLAIM_COLUMN) == [(980, 194)]
    assert v.find_green_buttons(img("quests_daily_claimed"), Quests.CLAIM_COLUMN) == []   # grey, arrow, Claimed
    assert v.find_green_buttons(img("quests_weekly"), Quests.CLAIM_COLUMN) == []


def test_battle_pass_claimables():
    assert battle_pass_claimables(img("battle_pass_rewards")) == []          # all ticked, empty slots
    assert battle_pass_claimables(img("battle_pass_unclaimed")) == [(1132, 275)]
    # Milestones 16 and 17 (two-digit numbers make each half of a hexagon smaller), seen 2026-12-08.
    assert battle_pass_claimables(img("battle_pass_two_digit")) == [(822, 275), (1009, 275)]
    shot = img("battle_pass_claim_buttons")                                  # the Claim buttons, not the cards
    assert [claim_point(shot, p) for p in battle_pass_claimables(shot)] == [(584, 373), (771, 389)]
    assert claim_point(img("battle_pass_unclaimed"), (1132, 275)) == (1132, 275)   # no button: the card


def test_event_bells_and_challenges():
    banners = [(x + EventPrizes.BANNER_BELL[0] - 640, y + EventPrizes.BANNER_BELL[1]) for x, y in EventPrizes.BANNERS]
    assert bells(img("events"), banners) == [True, False, False]
    assert v.has(img("event_packs"), "event_challenges_tab", threshold=0.8)
    assert not v.has(img("event_leaderboard"), "event_challenges_tab", threshold=0.8)
    assert v.find_green_buttons(img("event_challenges"), EventPrizes.CHALLENGE_REWARDS) == []   # all claimed


def test_mail_state():
    state = MailState()
    mail = {"id": 7, "claimed": 0, "rewards": [{"itemType": "CUR019", "quantity": 3}]}
    old = {"id": 6, "claimed": 1, "rewards": [{"itemType": "CUR019", "quantity": 3}]}
    raw = {"ListedData": [json.dumps(mail), json.dumps(old)], "Function": "SystemMailReplies",
           "SubFunction": "GetSystemMailsReply"}
    state.on_message(parse_incoming(1.0, json.dumps(raw)), raw)
    assert state.unclaimed == {7}
    state.on_message(parse_incoming(2.0, '{"Function":"SystemMailReplies","SubFunction":"ClaimSystemMailReply",'
                                         '"Data":["7"]}'))
    assert state.unclaimed == set()


def test_mails_with_rewards_are_found_by_their_mark():
    """2026-12-09: three mails at the reset; after the first was claimed it stayed on top, greyed."""
    from firebot_web.tasks.rewards import EventPrizes

    rows = EventPrizes.MAIL_ROWS
    before = cv2.imread(str(Path(__file__).parent / "fixtures" / "mailbox_now.png"))
    after = cv2.imread(str(Path(__file__).parent / "fixtures" / "mailbox_after.png"))
    assert EventPrizes.marked_rows(before) == rows[:3]
    assert EventPrizes.marked_rows(after) == rows[1:3]
    empty = cv2.imread(str(Path(__file__).parent / "fixtures" / "mailbox_empty.png"))
    assert EventPrizes.marked_rows(empty) == []


class MailGame:
    """The mailbox of 2026-12-09: a claim shows the rewards window, whose OK brings the list back."""

    def __init__(self):
        self.screens = [img("mailbox_after"), img("mailbox_reward_popup"), img("mailbox_after")]
        self.i, self.clicks = 0, []

    def shot(self):
        return self.screens[self.i]

    def click(self, point, wait=None):
        self.clicks.append(point)
        if self.i == 1:
            self.i = 2


def test_the_rewards_window_after_a_claim_is_closed_with_ok():
    game = MailGame()
    game.i = 1
    EventPrizes()._close_reward(game)
    assert game.clicks == [(790, 479)] and v.recognise(game.shot()) == "mailbox"
