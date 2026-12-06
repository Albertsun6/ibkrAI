from __future__ import annotations

from pathlib import Path

from ibkr_engine.decision.engine import decide
from ibkr_engine.models import Quote
from ibkr_engine.signal.example_yaml import ExampleYamlStrategy
from helpers import EXAMPLE_YAML, enabled_example_strategy

STRATEGY = Path(__file__).resolve().parents[1] / "config" / "example_strategy.yaml"


def test_yaml_is_labelled_example_and_disabled():
    text = STRATEGY.read_text(encoding="utf-8")
    assert "EXAMPLE ONLY" in text or "示例策略" in text
    assert "不是峰哥的真实交易规则" in text
    assert "enabled: false" in text
    assert text.count("enabled: true") == 0
    assert EXAMPLE_YAML == STRATEGY


def test_disabled_file_emits_nothing():
    strategy = ExampleYamlStrategy(STRATEGY)
    sigs = strategy.evaluate({"AAPL": Quote("AAPL", 265598, last=190.0)}, {})
    assert sigs == []


def test_cheap_aapl_targets_10(tmp_path):
    strategy = enabled_example_strategy(tmp_path / "on.yaml")
    sigs = strategy.evaluate({"AAPL": Quote("AAPL", 265598, last=190.0)}, {})
    aapl = [x for x in sigs if x.symbol == "AAPL"][0]
    assert aapl.example
    assert aapl.target_qty == 10
    assert "不是峰哥的真实交易规则" in aapl.note


def test_decision_reason_mentions_example(clock, tmp_path):
    strategy = enabled_example_strategy(tmp_path / "on.yaml")
    sigs = strategy.evaluate({"AAPL": Quote("AAPL", 265598, last=190.0)}, {})
    intents = decide(sigs, [], clock)
    assert intents
    assert "这不是峰哥的真实交易规则" in intents[0].reason
    assert intents[0].side == "BUY"
