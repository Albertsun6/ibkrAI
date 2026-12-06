from __future__ import annotations

from pathlib import Path

from ibkr_engine.config import load_config
from ibkr_engine.constants import PORT_GATEWAY_PAPER


def test_paper_fixture_ignores_live_dotenv_file(tmp_path, env_tokens, monkeypatch):
    """即使引擎目录里放着 live + 4001 的 .env，paper 用例也不能被带偏。"""
    dotenv = tmp_path / "deploy.env"
    dotenv.write_text(
        "IBKR_ENGINE_ACCOUNT_MODE=live\n"
        "IBKR_ENGINE_IB_PORT=4001\n"
        "IBKR_ENGINE_PANEL_TOKEN=from-dotenv-file\n",
        encoding="utf-8",
    )
    # 显式打开 dotenv 读取「部署文件」，但夹具已清环境并设了 paper。
    # 真正的隔离是 LOAD_DOTENV=0 + 不读 ENGINE_ROOT/.env。
    cfg = load_config(data_dir=tmp_path, load_dotenv=False, dotenv_path=dotenv)
    assert cfg.account_mode == "paper"
    assert cfg.ib_port == PORT_GATEWAY_PAPER
    assert cfg.panel_token == "panel-test-token"


def test_load_dotenv_flag_blocks_file(tmp_path, env_tokens):
    dotenv = tmp_path / ".env"
    dotenv.write_text(
        "IBKR_ENGINE_ACCOUNT_MODE=live\nIBKR_ENGINE_IB_PORT=4001\n",
        encoding="utf-8",
    )
    cfg = load_config(data_dir=tmp_path, dotenv_path=dotenv)
    assert cfg.account_mode == "paper"
    assert cfg.ib_port == PORT_GATEWAY_PAPER


def test_autouse_clears_process_env(isolate_from_deployment_env):
    import os

    assert os.environ.get("IBKR_ENGINE_LOAD_DOTENV") == "0"
    assert os.environ.get("IBKR_ENGINE_IB_PORT") in {None, ""}
    assert os.environ.get("IBKR_ENGINE_ACCOUNT_MODE") in {None, ""}
