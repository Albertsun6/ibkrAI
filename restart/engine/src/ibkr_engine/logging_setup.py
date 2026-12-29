"""按日轮转日志配置与底层 ibapi 噪音日志级别收敛。"""

from __future__ import annotations

import logging
import sys
from logging.handlers import TimedRotatingFileHandler
from pathlib import Path


def setup_logging(log_dir: Path, retain_days: int = 30, *, name: str = "ibkr_engine") -> logging.Logger:
    log_dir.mkdir(parents=True, exist_ok=True)
    logger = logging.getLogger(name)
    if logger.handlers:
        return logger
    logger.setLevel(logging.INFO)
    fmt = logging.Formatter(
        "%(asctime)s [%(levelname)s] %(name)s: %(message)s",
        datefmt="%Y-%m-%dT%H:%M:%S%z",
    )
    file_handler = TimedRotatingFileHandler(
        log_dir / "engine.log",
        when="midnight",
        interval=1,
        backupCount=max(1, int(retain_days)),
        encoding="utf-8",
        utc=False,
    )
    file_handler.suffix = "%Y-%m-%d"
    file_handler.setFormatter(fmt)
    stream = logging.StreamHandler()
    if not sys.stderr.isatty():  # 后台跑时标准错误进 launchd.err.log，那份不轮转，只留要紧的；全的在 engine.log
        stream.setLevel(logging.WARNING)
    stream.setFormatter(fmt)
    logger.addHandler(file_handler)
    logger.addHandler(stream)
    logger.propagate = False
    # ibapi 对每条 execDetails 打 INFO「ANSWER」。全量回放时几十条成交会把日志打满。
    logging.getLogger("ibapi").setLevel(logging.WARNING)
    return logger
