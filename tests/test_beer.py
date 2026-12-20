"""Beer from the game's data: the Tavern is visited only when a trade is possible (messages as seen 2026-12-17)."""

import json
from types import SimpleNamespace

from firebot_web.net.protocol import parse_incoming
from firebot_web.net.socket import BeerState
from firebot_web.tasks import tavern
from firebot_web.tasks.tavern import TavernBeer


def reply(sub, data):
    return parse_incoming(0.0, json.dumps({"Function": "TavernReplies", "SubFunction": sub, "Data": data}))


CURRENCIES = json.dumps({"Function": "CurrenciesReplies", "SubFunction": "CurrenciesLoadReply", "Data": [
    json.dumps({"curs": [{"c": "13", "q": 229465, "t": "Currency"}, {"c": "14", "q": 1517, "t": "Currency"},
                         {"c": "14", "q": 0, "t": "GearChest"}]})]})


def test_counts_loads_deliveries_and_trades():
    b = BeerState()
    b.on_message(reply("TavernAskForBeersReply", [json.dumps({"q": 43, "c": 0, "t": 0})]))
    assert b.beer is None                                  # nothing known before the currency list
    b.on_message(parse_incoming(0.0, CURRENCIES))
    assert b.beer == 1517
    b.on_message(reply("TavernAskForBeersReply", [json.dumps({"q": 43, "c": 0, "t": 0})]))
    assert b.beer == 1560
    b.on_message(reply("TavernTradeBeersReply", [1]))
    assert b.beer == 60


def game_with(beer, known_at=1_000_000.0):
    return SimpleNamespace(socket=SimpleNamespace(beer=SimpleNamespace(beer=beer, known_at=known_at)))


def test_goes_only_when_a_trade_is_possible(monkeypatch):
    now = [1_000_000.0]
    monkeypatch.setattr(tavern.time, "time", lambda: now[0])
    t = TavernBeer()
    assert t.needed(game_with(None, None))                 # unknown: look
    assert t.needed(game_with(1500))
    assert not t.needed(game_with(1499))
    now[0] += 11 * 3600
    assert not t.needed(game_with(10))                     # a restart or a few hours change nothing
    now[0] += 3600
    assert t.needed(game_with(10))                         # not exact for half a day: look (beer from rewards)


def test_the_count_is_kept_across_restarts_and_the_market_is_believed(tmp_path):
    path = tmp_path / "beer.json"
    b = BeerState(path)
    b.on_message(parse_incoming(500.0, CURRENCIES))
    again = BeerState(path)
    assert (again.beer, again.known_at) == (1517, 500.0)
    assert BeerState().beer is None                        # without a path nothing is read
    again.seen_below_a_trade(900.0)                        # the market offered no trade after all
    assert (BeerState(path).beer, BeerState(path).known_at) == (1499, 900.0)
