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


def game_with(beer):
    return SimpleNamespace(socket=SimpleNamespace(beer=SimpleNamespace(beer=beer)))


def test_goes_only_when_a_trade_is_possible(monkeypatch):
    now = [1_000_000.0]
    monkeypatch.setattr(tavern.time, "time", lambda: now[0])
    t = TavernBeer()
    assert t.needed(game_with(None))                       # unknown: look
    assert t.needed(game_with(1500))
    t._looked = now[0]
    assert not t.needed(game_with(1499))
    now[0] += 12 * 3600
    assert t.needed(game_with(10))                         # twice a day anyway (beer from rewards)
