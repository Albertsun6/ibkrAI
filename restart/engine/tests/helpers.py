"""测试里临时启用示例策略。live 文件本身保持 enabled: false。"""

from __future__ import annotations

from pathlib import Path

from ibkr_engine.signal.example_yaml import ExampleYamlStrategy

ROOT = Path(__file__).resolve().parents[1]
EXAMPLE_YAML = ROOT / "config" / "example_strategy.yaml"


def enabled_example_strategy(dest: Path) -> ExampleYamlStrategy:
    text = EXAMPLE_YAML.read_text(encoding="utf-8").replace("enabled: false", "enabled: true")
    dest.parent.mkdir(parents=True, exist_ok=True)
    dest.write_text(text, encoding="utf-8")
    return ExampleYamlStrategy(dest)
