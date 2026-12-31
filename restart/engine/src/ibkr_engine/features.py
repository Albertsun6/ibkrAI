"""可选功能的开关（ADR-0039）。核心（持仓、挂单、报告、记账、手动下单）没有开关。

- 优先级：环境变量 ``IBKR_ENGINE_FEATURE_<名称>`` > 个人设置 ``features:`` > 默认全开。
- 默认全开，所以没写过 ``features:`` 的老安装升级后什么都不变。只有全新安装会写下 FRESH_DEFAULTS。
- 开关只决定功能露不露面、跑不跑，不删数据，也不参与下单确认和风控。

一个进程只服务一个 Engine，状态放在模块里（和 prompts.bind_data_dir 一样），启动时 load 一次。
"""

from __future__ import annotations

import logging
import os
import re
from typing import Any

from ibkr_engine import packaged
from ibkr_engine.personal import DEFAULT_ENGINE_YAML, read_engine_settings

log = logging.getLogger("ibkr_engine")

# 顺序就是页面上的顺序：（键，名称，做什么，需要什么；不需要就留空）。
FEATURES = (
    ("news", "新闻", "市场新闻、个股新闻，重要消息会弹窗提醒。", "中文翻译和利好利空分析需要同时打开 AI 助手。"),
    ("picks", "选股", "选股名单、分组和筛选器。关掉后这一页只留关注名单。", "市值、行业这些资料需要 Finnhub 密钥。"),
    ("owners", "分账", "和别人合用一个账户时，分开算各自的盈亏。关掉就按一个人显示。", ""),
    ("ai", "AI 助手", "用一句话查行情、看持仓、帮你填单。下单仍要你自己确认。", "需要 Google Gemini 密钥。"),
    ("voice", "语音", "按住说话填单、朗读消息。", "需要 Gemini 密钥，或本机的语音识别服务。唤醒词要同时打开 AI 助手。"),
    ("grid", "自动交易", "给一段时间的最高最低价和股数，选一套策略，看挂单价位和大约的赚亏。还在试验。提交时选实盘或模拟盘，提交后马上开始自动下单。", ""),
)
NAMES = tuple(row[0] for row in FEATURES)
LABELS = {row[0]: row[1] for row in FEATURES}
# 全新安装：不用密钥就能用的打开；要密钥的、只有合用账户才需要的、还在试验的先关着。
FRESH_DEFAULTS = {"news": True, "picks": True, "owners": False, "ai": False, "voice": False, "grid": False}

_state: dict[str, bool] = {}


def parse(value: Any) -> bool | None:
    if isinstance(value, bool):
        return value
    text = str(value if value is not None else "").strip().lower()
    if text in {"1", "true", "yes", "on"}:
        return True
    if text in {"0", "false", "no", "off"}:
        return False
    if text:
        log.warning("功能开关的值看不懂，已忽略：%r", value)
    return None


def missing(name: str) -> bool:
    """安装包里没带下单程序，自动交易点开也做不了，就不露面（ADR-0040）。"""
    return name == "grid" and packaged.active() and not (packaged.package_root() / "restart/papertrader/src/papertrader").is_dir()


def env_value(name: str) -> bool | None:
    return parse(os.environ.get(f"IBKR_ENGINE_FEATURE_{name.upper()}"))


def saved(cfg: Any) -> dict[str, bool]:
    """按现在存着的设置和环境变量，每个功能是开还是关。"""
    section = read_engine_settings(cfg.config_path, cfg.data_dir).get("features")
    section = section if isinstance(section, dict) else {}
    out = {}
    for name in NAMES:
        value = env_value(name)
        if value is None:
            value = parse(section.get(name))
        out[name] = (True if value is None else value) and not missing(name)
    return out


def load(cfg: Any) -> None:
    _state.clear()
    _state.update(saved(cfg))


def reset_runtime_state() -> None:
    _state.clear()


def on(name: str) -> bool:
    return _state.get(name, True)


def off_names() -> list[str]:
    return [name for name in NAMES if not on(name)]


def public(cfg: Any) -> list[dict[str, Any]]:
    custom = cfg.config_path.resolve() != DEFAULT_ENGINE_YAML.resolve()
    return [
        {
            "name": name, "label": label, "what": what, "needs": needs, "on": on(name),
            "locked": "env" if env_value(name) is not None else "file" if custom else "",
        }
        for name, label, what, needs in FEATURES if not missing(name)
    ]


def closed_body(name: str) -> dict[str, Any]:
    how = "安装包版还没有这个功能。" if missing(name) else "功能已关闭。可以在「设置 → 功能」里打开。"
    return {
        "ok": False, "code": "feature_off", "feature": name,
        "error": f"「{LABELS[name]}」{how}",
    }


# ---------- 接口归属：关掉后直接拒绝 ----------
# （方法，路径，需要哪些功能）。核心页面也要用的接口不列在这里，例如持仓页读的 /api/picks/quotes。
_WRITE = "POST|PUT|DELETE"
_ROUTES = tuple(
    (re.compile(methods), re.compile(path), needs)
    for methods, path, needs in (
        ("POST", r"/api/news/analyze", ("news", "ai")),
        (".*", r"/api/news(/.*)?|/assistant/v1/news", ("news",)),
        (".*", r"/api/ai/(tts|transcribe-ws)|/api/voice-order/(parse|local-transcribe)", ("voice",)),
        (".*", r"/api/ai/(live-ws|wake-config|wake-ticket|wake-ws)", ("ai", "voice")),
        (".*", r"/api/voice-order/local-dispatch", ("ai",)),
        (".*", r"/api/picks/(groups|scan|screening-config(/.*)?|universe|universe-scan)", ("picks",)),
        (".*", r"/auto-trade|/grid-forecast|/api/auto-trade/.*", ("grid",)),
        (_WRITE, r"/api/bookkeeping/(people(/.*)?|default-owner|entries/batch-owner(/.*)?)", ("owners",)),
    )
)


def closed_for(method: str, path: str) -> str:
    """这个请求要用到的功能里，第一个关着的。都开着就返回空。"""
    path = path.rstrip("/") or "/"
    if path == "/api/ai/live-ticket":  # 实时通话和语音转写共用一张票，有一个开着就给。
        return "" if on("ai") or on("voice") else "ai"
    for methods, pattern, needs in _ROUTES:
        if methods.fullmatch(method) and pattern.fullmatch(path):
            return next((name for name in needs if not on(name)), "")
    if path.startswith("/api/ai/") and not on("ai"):
        return "ai"
    return ""
