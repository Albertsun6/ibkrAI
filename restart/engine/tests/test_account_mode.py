from __future__ import annotations

import pytest

from helpers import write_user_settings
from ibkr_engine.config import ConfigError, load_config, resolve_account_mode
from ibkr_engine.constants import (
    ACCOUNT_MODE_ZH_LIVE,
    ACCOUNT_MODE_ZH_LIVE_TRADING,
    DEFAULT_CLIENT_ID,
    PORT_GATEWAY_LIVE,
    PORT_GATEWAY_PAPER,
    READONLY_CONFIRMED_NOTE,
    READONLY_UNCONFIRMED_WARNING,
)
from ibkr_engine.ib.readonly import (
    evaluate_readonly,
    is_readonly_confirmation,
    loud_warning_lines,
    parse_ib_error,
)


def test_code_default_is_paper_without_dual_live():
    assert resolve_account_mode("paper", "live") == "paper"
    assert resolve_account_mode("live", None) == "paper"
    assert resolve_account_mode("live", "") == "paper"
    assert resolve_account_mode("live", "paper") == "paper"
    assert resolve_account_mode("live", "live") == "live"


def test_load_without_env_live_falls_back_to_paper(tmp_path, monkeypatch, isolate_from_deployment_env):
    monkeypatch.setenv("IBKR_ENGINE_ACCOUNT_MODE", "")
    monkeypatch.delenv("IBKR_ENGINE_ACCOUNT_MODE", raising=False)
    monkeypatch.setenv("IBKR_ENGINE_PANEL_TOKEN", "t")
    monkeypatch.setenv("IBKR_ENGINE_ASSISTANT_TOKEN", "a")
    monkeypatch.delenv("IBKR_ENGINE_IB_PORT", raising=False)
    cfg = load_config(data_dir=tmp_path, load_dotenv=False)
    assert cfg.account_mode == "paper"
    assert cfg.ib_port == PORT_GATEWAY_PAPER
    assert cfg.account_mode_zh == "PAPER 模拟"


def test_dual_live_uses_gateway_4001(tmp_path, monkeypatch, isolate_from_deployment_env):
    write_user_settings(tmp_path)
    monkeypatch.setenv("IBKR_ENGINE_ACCOUNT_MODE", "live")
    monkeypatch.setenv("IBKR_ENGINE_PANEL_TOKEN", "t")
    monkeypatch.setenv("IBKR_ENGINE_ASSISTANT_TOKEN", "a")
    monkeypatch.delenv("IBKR_ENGINE_IB_PORT", raising=False)
    cfg = load_config(data_dir=tmp_path, load_dotenv=False)
    assert cfg.account_mode == "live"
    assert cfg.ib_port == PORT_GATEWAY_LIVE
    assert cfg.trading_enabled is False
    assert cfg.account_mode_zh == ACCOUNT_MODE_ZH_LIVE
    assert cfg.account_mode_zh == "真实"
    assert cfg.account_mode_banner == "live"
    assert cfg.read_only_required is True
    assert cfg.ib_client_id == DEFAULT_CLIENT_ID == 71
    assert cfg.master_client_id == 71
    assert cfg.reconcile_sec == 60
    assert cfg.heartbeat_sec == 30


def test_live_trading_enabled_shows_order_label(tmp_path, monkeypatch, isolate_from_deployment_env):
    write_user_settings(tmp_path)
    monkeypatch.setenv("IBKR_ENGINE_ACCOUNT_MODE", "live")
    monkeypatch.setenv("IBKR_ENGINE_TRADING_ENABLED", "true")
    monkeypatch.setenv("IBKR_ENGINE_PANEL_TOKEN", "t")
    monkeypatch.setenv("IBKR_ENGINE_ASSISTANT_TOKEN", "a")
    monkeypatch.delenv("IBKR_ENGINE_IB_PORT", raising=False)
    cfg = load_config(data_dir=tmp_path, load_dotenv=False)
    assert cfg.account_mode == "live"
    assert cfg.trading_enabled is True
    assert cfg.account_mode_zh == "真实"
    assert cfg.account_mode_zh != ACCOUNT_MODE_ZH_LIVE_TRADING
    assert "真实·可下单" not in cfg.account_mode_zh
    assert cfg.account_mode_banner == "live"
    monkeypatch.setenv("IBKR_ENGINE_ACCOUNT_MODE", "paper")
    paper = load_config(data_dir=tmp_path, load_dotenv=False)
    assert paper.trading_enabled is True
    assert paper.is_paper
    assert paper.account_mode_zh == "PAPER 模拟"
    assert paper.account_mode_banner == "paper"


def test_client_id_zero_rejected(tmp_path, monkeypatch, isolate_from_deployment_env):
    monkeypatch.setenv("IBKR_ENGINE_PANEL_TOKEN", "t")
    monkeypatch.setenv("IBKR_ENGINE_ASSISTANT_TOKEN", "a")
    monkeypatch.setenv("IBKR_ENGINE_IB_CLIENT_ID", "0")
    with pytest.raises(ConfigError, match="不能是 0"):
        load_config(data_dir=tmp_path, load_dotenv=False)


def test_master_client_id_zero_rejected(tmp_path, monkeypatch, isolate_from_deployment_env):
    monkeypatch.setenv("IBKR_ENGINE_PANEL_TOKEN", "t")
    monkeypatch.setenv("IBKR_ENGINE_ASSISTANT_TOKEN", "a")
    monkeypatch.setenv("IBKR_ENGINE_MASTER_CLIENT_ID", "0")
    with pytest.raises(ConfigError, match="不能是 0"):
        load_config(data_dir=tmp_path, load_dotenv=False)


def test_env_example_targets_paper():
    text = ( __import__("pathlib").Path(__file__).resolve().parents[1] / ".env.example").read_text(encoding="utf-8")
    # 注释掉：写死在环境变量里会盖住网页向导的设置。没写就是模拟盘。
    assert "\n# IBKR_ENGINE_ACCOUNT_MODE=paper\n" in text
    assert "\nIBKR_ENGINE_ACCOUNT_MODE=" not in text
    assert "\nIBKR_ENGINE_ACCOUNT_MODE=live\n" not in text


def test_readonly_unconfirmed_is_grey_note_not_alarm():
    status = evaluate_readonly(capability_requested=True, confirmed=False)
    assert not status.confirmed
    assert status.software_guard
    assert status.warning == READONLY_UNCONFIRMED_WARNING
    assert "无法自动确认" in status.warning
    assert "!!!!" not in loud_warning_lines(status)


def test_readonly_confirmed_shows_321_note():
    status = evaluate_readonly(capability_requested=True, confirmed=True)
    assert status.ok
    assert status.warning == READONLY_CONFIRMED_NOTE


def test_parse_ib_error_old_and_new_signatures():
    assert parse_ib_error(-1, 321, "API接口现处于只读模式") == (-1, 321, "API接口现处于只读模式")
    assert parse_ib_error(-1, 1_728_000_000, 321, "Read-Only mode") == (-1, 321, "Read-Only mode")
    assert parse_ib_error(reqId=7, errorCode=322, errorString="too many") == (7, 322, "too many")
    # 10.50 始终传 5 参。errorTime 还没有时第二位是 0，不能当成错误码。
    warning = "Your API version does not support fractional share size rules. Please upgrade to a minimum version 163."
    assert parse_ib_error(8, 0, 2176, warning, "") == (8, 2176, warning)
    assert parse_ib_error(4, 1_700_000_000_000, 201, "Order rejected", '{"error":1}') == (4, 201, "Order rejected")


def test_321_readonly_text_en_and_zh():
    assert is_readonly_confirmation(321, "Error validating request: API interface is currently in Read-Only mode")
    assert is_readonly_confirmation(321, "Error validating request.-'bAutoBind' : cause - The API interface is currently in Read-Only mode")
    assert is_readonly_confirmation(321, "错误验证请求：API接口现处于只读模式")
    assert is_readonly_confirmation(321, "API接口现处于只读模式")
    assert is_readonly_confirmation(321, "当前为只读模式，无法执行该请求")
    assert not is_readonly_confirmation(321, "Error validating request.-'sid' : cause - Invalid strike")
    assert not is_readonly_confirmation(322, "Maximum number of account summary requests exceeded")
    assert not is_readonly_confirmation(200, "No security definition")
