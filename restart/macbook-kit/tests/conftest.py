from __future__ import annotations

from pathlib import Path

import pytest

from fengge.config import AppConfig, ConfigStore
from fengge.db import init_db


@pytest.fixture
def store(tmp_path: Path) -> ConfigStore:
    cfg = AppConfig(
        data_dir=tmp_path,
        settings_file=tmp_path / "settings.json",
        sqlite_path=tmp_path / "t.db",
        append_log=tmp_path / "audit.log",
        last_run_dir=tmp_path / "runtime",
        whitelist=["AAPL", "TSLA", "SPY"],
        watchlist=["AAPL", "TSLA", "SPY"],
        position_tags={"AAPL": "长期", "TSLA": "波段"},
        review_seconds_stock=180,
        review_seconds_same_day_option=60,
        mock_ibkr=True,
        mock_claude=True,
        rss_feeds=[],
    )
    cfg.resolve()
    init_db(cfg.sqlite_path)
    return ConfigStore(cfg)
