from __future__ import annotations

import logging
from pathlib import Path

from ibkr_engine.logging_setup import setup_logging

ROOT = Path(__file__).resolve().parents[1]


def test_rotating_log_written(tmp_path):
    log = setup_logging(tmp_path, retain_days=14, name="ibkr_engine_test_log")
    log.info("hello-engine")
    for h in log.handlers:
        h.flush()
    content = (tmp_path / "engine.log").read_text(encoding="utf-8")
    assert "hello-engine" in content
    from logging.handlers import TimedRotatingFileHandler

    rotating = [h for h in log.handlers if isinstance(h, TimedRotatingFileHandler)]
    assert rotating
    assert rotating[0].backupCount == 14
    assert logging.getLogger("ibapi").level == logging.WARNING


def test_readme_has_required_sections():
    text = (ROOT / "README.md").read_text(encoding="utf-8")
    for needle in (
        "待确认",
        "Read-Only API",
        "LIVE 只读",
        "真实·可下单",
        "小灰标",
        "placeOrder",
        "launchd",
        "tailscale serve",
        "Tailscale 内网免登录",
        "Tailscale Funnel",
        "Cloudflare",
        "mermaid",
        "炒股小助",
        "使用者必须自己做",
        "4001",
    ):
        assert needle in text, needle
    assert text.index("tailscale serve") < text.index("Cloudflare")


def test_no_submit_in_readme_as_feature():
    """文首写默认不报单，并写明三把条件。不许再写成「从不报单」。"""
    text = (ROOT / "README.md").read_text(encoding="utf-8")
    head = text.split("## 目录", 1)[0]
    assert "默认不向 IBKR 报单" in head
    assert "IBKR_ENGINE_TRADING_ENABLED" in head
    assert "trading.enabled" in head
    assert "从不向 IBKR 报单" not in head
    assert "也不会去调 `placeOrder`" not in head
    main_py = (ROOT / "src" / "ibkr_engine" / "__main__.py").read_text(encoding="utf-8")
    assert "默认不报单" in main_py
    assert "从不报单" not in main_py
    engine_yaml = (ROOT / "defaults" / "engine.yaml").read_text(encoding="utf-8")
    assert "加载器不读" in engine_yaml
    assert "加载器忽略此项" in engine_yaml
