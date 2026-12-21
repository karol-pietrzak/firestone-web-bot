"""Day by day (analytics/daily.py): what one day's message log gives, and the change from the day before."""
import json

from firebot_web.analytics import daily


def _line(direction, data):
    return json.dumps({"t": 1.0, "dir": direction, "data": data})


def _reply(sub, payload):
    return _line("in", json.dumps({"Function": "X", "SubFunction": sub, "Data": [json.dumps(payload)]}))


def _day(path, level, stage, honor, beast_levels, damage):
    save = 'UpdateCharacter|==|-|==|-|==|False|==|["VariousVariables!--!{\\"visualLevel\\":%d,\\"curStage\\":%d}"]' % (level, stage)
    path.write_text("\n".join([
        _line("out", save),
        _line("out", f"AttributesValidationSnapshot|==|-|==|-|==|2552|==|battleAttributes@BasicDamageForAllHeroes=10^{damage};"
                     f"WaveGoldMultiplier=10^100|Battle@ThisRunStageMax={stage}"),
        _line("out", "EnchantJewel|==|-|==|-|==|1|==|2"), _line("out", "EnchantJewel|==|-|==|-|==|1|==|2"),
        _line("out", "GuardianTraining|==|-|==|-|==|3"),
        _reply("CurrenciesLoadReply", {"curs": [{"c": "4", "q": honor, "t": "Currency"}, {"c": "0", "q": 510, "t": "Currency"},
                                                {"c": "99", "q": 7, "t": "Currency"}]}),
        _reply("LoadScarabGameReply", {"beasts": [{"c": 1, "rarity": 2, "level": beast_levels}]}),
    ]) + "\n")


def test_days_show_values_and_changes(tmp_path):
    logs = tmp_path / "logs"; logs.mkdir()
    _day(logs / "ws-2026-12-20.jsonl", 352, 2300, 16000, 10, 330.0)
    _day(logs / "ws-2026-12-21.jsonl", 356, 2375, 16630, 12, 338.5)
    today, before = daily.days(7, logs, tmp_path / "daily.json", tmp_path / "runs.jsonl")
    assert today["day"] == "2026-12-21" and before["day"] == "2026-12-20"
    assert today["level"] == 356 and today["level_change"] == 4 and today["best_stage"] == 2375
    assert today["currencies"] == {"honor": {"now": 16630, "change": 630}, "strange_dust": {"now": 510, "change": 0}}
    assert today["beasts"]["levels"] == {"now": 12, "change": 2}
    assert today["damage"] == {"from": 2300, "to": 2375, "log10": 8.5}
    assert today["done"] == {"jewel_enchants": 2, "guardian_trainings": 1}
    assert before["damage"] is None and before["level_change"] is None
    assert today["artifacts"] is None            # no tavern load that day: unknown, not zero


def test_finished_days_come_from_the_cache(tmp_path):
    logs = tmp_path / "logs"; logs.mkdir()
    _day(logs / "ws-2026-12-01.jsonl", 300, 2000, 100, 5, 300.0)
    cache = tmp_path / "daily.json"
    daily.days(7, logs, cache, tmp_path / "runs.jsonl")
    (logs / "ws-2026-12-01.jsonl").write_text("")          # an old day is read once and kept
    assert daily.days(7, logs, cache, tmp_path / "runs.jsonl")[0]["level"] == 300
