"""相关新闻的利好 / 利空 / 中性。

默认用规则，不需要密钥。``IBKR_ENGINE_NEWS_ANALYZER=stub`` 产出固定样例字段。
``IBKR_ENGINE_NEWS_LLM=1`` 时走 OpenAI 兼容接口；密钥、地址或模型缺失，或调用失败，退回规则。
结论只描述标题里的字样，不写买卖指令。
"""

from __future__ import annotations

import json
import logging
import os
import re
import time
from typing import Any

import httpx

from ibkr_engine.news.items import NewsItem
from ibkr_engine.secrets import resolve_secret

log = logging.getLogger("ibkr_engine.news")

_BULL = (
    "beats",
    "beat",
    "surge",
    "surges",
    "surged",
    "rally",
    "upgrade",
    "upgraded",
    "raises guidance",
    "raise guidance",
    "record revenue",
    "tops estimates",
    "利好",
    "上调",
    "超预期",
    "大涨",
    "创新高",
)
_BEAR = (
    "miss",
    "misses",
    "missed",
    "plunge",
    "plunges",
    "downgrade",
    "downgraded",
    "cuts guidance",
    "cut guidance",
    "lawsuit",
    "bankruptcy",
    "利空",
    "下调",
    "不及预期",
    "大跌",
    "破产",
    "裁员",
)
_FENCE = re.compile(r"^```(?:json)?\s*|\s*```$", re.I)


def _hit(text: str, words: tuple[str, ...]) -> bool:
    lowered = text.lower()
    for word in words:
        if re.search(r"[\u4e00-\u9fff]", word):
            if word in text:
                return True
            continue
        if " " in word:
            if word.lower() in lowered:
                return True
            continue
        if re.search(rf"(?<![a-z]){re.escape(word)}(?![a-z])", lowered):
            return True
    return False


def _stance(text: str) -> tuple[str, str]:
    bull = _hit(text, _BULL)
    bear = _hit(text, _BEAR)
    if bull and not bear:
        return "bullish", "利好"
    if bear and not bull:
        return "bearish", "利空"
    return "neutral", "中性"


def _symbols(item: NewsItem) -> list[str]:
    return [str(row.get("symbol") or "") for row in item.matches if row.get("symbol")]


def _held(item: NewsItem) -> bool:
    return "position" in item.buckets


def _conclusion(symbols: list[str], stance: str) -> str:
    names = "、".join(symbols) or "相关标的"
    if stance == "bullish":
        return f"{names}：标题或摘要里有超预期、上调一类表述。"
    if stance == "bearish":
        return f"{names}：标题或摘要里有下调、不及预期一类表述。"
    return f"{names}：标题和摘要里没有明确的利好或利空字样。"


def rule_analysis(item: NewsItem, *, via: str = "rule") -> dict:
    stance, stance_zh = _stance(f"{item.title}\n{item.summary}")
    symbols = _symbols(item)
    important = bool(_held(item) and stance != "neutral")
    return {
        "stance": stance,
        "stance_zh": stance_zh,
        "symbols": symbols,
        "conclusion": _conclusion(symbols, stance),
        "important": important,
        "via": via,
    }


class RuleAnalyzer:
    name = "rule"

    def annotate(self, items: list[NewsItem]) -> None:
        for item in items:
            item.analysis = rule_analysis(item) if item.relevant else None


class StubAnalyzer:
    """不访问模型。相关条带上固定形状的样例结论，方便没有密钥时做测试。"""

    name = "stub"

    def annotate(self, items: list[NewsItem]) -> None:
        for item in items:
            if not item.relevant:
                item.analysis = None
                continue
            lowered = item.title.lower()
            if "利空" in item.title or "downgrade" in lowered or "miss" in lowered:
                stance, stance_zh = "bearish", "利空"
            elif "利好" in item.title or "beat" in lowered or "surge" in lowered:
                stance, stance_zh = "bullish", "利好"
            else:
                stance, stance_zh = "neutral", "中性"
            symbols = _symbols(item)
            important = bool(_held(item) and stance != "neutral") or "IMPORTANT" in item.title
            item.analysis = {
                "stance": stance,
                "stance_zh": stance_zh,
                "symbols": symbols,
                "conclusion": "样例：" + (item.title[:48] or "无标题"),
                "important": important,
                "via": "stub",
            }


def llm_api_key() -> str:
    return resolve_secret("IBKR_ENGINE_NEWS_LLM_API_KEY", "news-llm-api-key")


def llm_settings() -> tuple[str, str, str]:
    key = llm_api_key()
    base = (os.environ.get("IBKR_ENGINE_NEWS_LLM_BASE") or "").strip().rstrip("/")
    model = (os.environ.get("IBKR_ENGINE_NEWS_LLM_MODEL") or "").strip()
    return key, base, model


def _parse_array(text: str) -> list:
    raw = _FENCE.sub("", (text or "").strip())
    start = raw.find("[")
    end = raw.rfind("]")
    if start < 0 or end <= start:
        raise ValueError("no json array")
    data = json.loads(raw[start : end + 1])
    if not isinstance(data, list):
        raise ValueError("not a list")
    return data


def _normalize_stance(raw: object) -> tuple[str, str]:
    text = str(raw or "").strip().lower()
    if text in {"bullish", "利好"}:
        return "bullish", "利好"
    if text in {"bearish", "利空"}:
        return "bearish", "利空"
    return "neutral", "中性"


class LlmAnalyzer:
    """OpenAI 兼容 ``/chat/completions``。密钥不进日志。失败时用规则。"""

    name = "llm"

    def __init__(self, fallback: RuleAnalyzer | None = None, client: Any = None) -> None:
        self.fallback = fallback or RuleAnalyzer()
        self._client = client
        self._memo: dict[tuple, dict] = {}
        self._down_until = 0.0

    def annotate(self, items: list[NewsItem]) -> None:
        relevant = [item for item in items if item.relevant]
        for item in items:
            if not item.relevant:
                item.analysis = None
        if not relevant:
            return
        if time.monotonic() < self._down_until:
            self.fallback.annotate(items)
            return
        key, base, model = llm_settings()
        if not key or not base.lower().startswith("https://") or not model:
            self.fallback.annotate(items)
            return
        pending: list[NewsItem] = []
        for item in relevant:
            cached = self._memo.get(self._key(item))
            if cached is not None:
                item.analysis = dict(cached)
            else:
                pending.append(item)
        if not pending:
            return
        head, tail = pending[:12], pending[12:]
        for item in tail:
            item.analysis = rule_analysis(item)
        try:
            self._fill(head, key=key, base=base, model=model)
        except Exception:
            log.exception("新闻模型调用失败，改用规则")
            self._down_until = time.monotonic() + 180
            for item in head:
                item.analysis = rule_analysis(item)

    def _key(self, item: NewsItem) -> tuple:
        symbols = tuple(str(row.get("symbol") or "") for row in item.matches)
        return (item.url or item.title, symbols, tuple(item.buckets))

    def _fill(self, items: list[NewsItem], *, key: str, base: str, model: str) -> None:
        if not items:
            return
        payload = []
        allowed: dict[int, set[str]] = {}
        for index, item in enumerate(items):
            symbols = _symbols(item)
            allowed[index] = set(symbols)
            payload.append(
                {
                    "id": index,
                    "title": item.title,
                    "summary": item.summary[:400],
                    "symbols": symbols,
                    "buckets": list(item.buckets),
                }
            )
        body = {
            "model": model,
            "temperature": 0,
            "messages": [
                {
                    "role": "system",
                    "content": "你只做新闻归因。不写买卖指令，不写应买应卖。只输出 JSON 数组。",
                },
                {
                    "role": "user",
                    "content": (
                        "对每条输出一个对象，字段：id、stance（bullish、bearish 或 neutral）、"
                        "symbols（只能从该条 symbols 里选）、conclusion（必须是简体中文，不要英文）、"
                        "important（布尔；持仓相关且非中性时为 true）。\n"
                        + json.dumps(payload, ensure_ascii=False)
                    ),
                },
            ],
        }
        url = base + "/chat/completions"
        if self._client is not None:
            response = self._client.post(
                url,
                headers={"Authorization": f"Bearer {key}", "Content-Type": "application/json"},
                json=body,
                timeout=12.0,
            )
        else:
            with httpx.Client(timeout=12.0) as client:
                response = client.post(
                    url,
                    headers={"Authorization": f"Bearer {key}", "Content-Type": "application/json"},
                    json=body,
                )
        response.raise_for_status()
        data = response.json()
        content = ""
        choices = data.get("choices") if isinstance(data, dict) else None
        if isinstance(choices, list) and choices:
            message = choices[0].get("message") if isinstance(choices[0], dict) else None
            if isinstance(message, dict):
                content = str(message.get("content") or "")
        rows = _parse_array(content)
        by_id: dict[int, dict] = {}
        for row in rows:
            if isinstance(row, dict) and isinstance(row.get("id"), int):
                by_id[row["id"]] = row
        for index, item in enumerate(items):
            row = by_id.get(index)
            if row is None:
                item.analysis = rule_analysis(item)
                continue
            stance, stance_zh = _normalize_stance(row.get("stance"))
            symbols = [sym for sym in _as_symbols(row.get("symbols")) if sym in allowed[index]]
            if not symbols:
                symbols = _symbols(item)
            important = bool(row.get("important")) or (_held(item) and stance != "neutral")
            conclusion = _one_line(row.get("conclusion"))
            if not re.search(r"[\u4e00-\u9fff]", conclusion):
                conclusion = _conclusion(symbols, stance)
            analysis = {
                "stance": stance,
                "stance_zh": stance_zh,
                "symbols": symbols,
                "conclusion": conclusion,
                "important": important,
                "via": "llm",
            }
            item.analysis = analysis
            self._memo[self._key(item)] = dict(analysis)


def _as_symbols(raw: object) -> list[str]:
    if not isinstance(raw, list):
        return []
    out = []
    for item in raw:
        text = str(item or "").strip().upper().replace(" ", ".")
        if text:
            out.append(text)
    return out


def _one_line(raw: object) -> str:
    text = re.sub(r"\s+", " ", str(raw or "")).strip()
    return text[:180]


def build_analyzer() -> object:
    mode = (os.environ.get("IBKR_ENGINE_NEWS_ANALYZER") or "").strip().lower()
    enabled = (os.environ.get("IBKR_ENGINE_NEWS_LLM") or "").strip().lower()
    if not mode and enabled in {"1", "true", "yes", "on"}:
        mode = "llm"
    if mode == "stub":
        return StubAnalyzer()
    if mode == "llm":
        return LlmAnalyzer()
    return RuleAnalyzer()
