"""Oracle rituals: after claiming the last card's ritual, one waiting on an earlier card is still started."""

from datetime import timedelta

from firebot_web.tasks import more
from firebot_web.tasks.more import OracleRituals


class FakeGame:
    def go(self, target): pass
    def click(self, point, wait=None): pass
    def wait_for(self, screen, timeout=4): return True
    def shot(self): return None


def test_a_ritual_on_an_earlier_card_is_started_after_claiming_the_last_one(monkeypatch):
    # The player started card 4 by hand; it has finished. Cards 1-3 wait to be started, one runs at a time.
    state = ["start", "start", "start", "done"]
    actions = []

    def click_green(game, card, limit=6, wait=1.5, screen=None):
        i = OracleRituals.CARDS.index(card)
        if state[i] == "done":
            state[i] = "claimed"; actions.append(("claim", i)); return 1
        if state[i] == "start" and not {"running", "done"} & set(state):   # a finished ritual still holds the slot
            state[i] = "running"; actions.append(("start", i)); return 1
        return 0

    monkeypatch.setattr(more, "click_green", click_green)
    monkeypatch.setattr(more.v, "read_duration", lambda img, rect: timedelta(minutes=40))
    OracleRituals().run(FakeGame())
    assert actions == [("claim", 3), ("start", 0)]
