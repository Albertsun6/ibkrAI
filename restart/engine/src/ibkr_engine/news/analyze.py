"""相关新闻的利好 / 利空 / 中性。

默认用规则，不需要密钥。``IBKR_ENGINE_NEWS_ANALYZER=stub`` 产出固定样例字段。
``IBKR_ENGINE_NEWS_LLM=1`` 时走 OpenAI 兼容接口；密钥、地址或模型缺失，或调用失败，退回规则。
结论只描述标题里的字样，不写买卖指令。
"""

from __future__ import annotations

from collections import OrderedDict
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

_LLM_MEMO_MAX = 512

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
    "drops sharply",
    "drop sharply",
    "tumbles",
    "tumble",
    "slumps",
    "downgrade",
    "downgraded",
    "cuts guidance",
    "cut guidance",
    "lawsuit",
    "bankruptcy",
    "recall",
    "restriction",
    "restrictions",
    "export control",
    "sanction",
    "sanctions",
    "investigation",
    "probe",
    "利空",
    "下调",
    "不及预期",
    "大跌",
    "跳水",
    "暴跌",
    "破产",
    "裁员",
    "收紧",
    "限制",
    "禁令",
    "调查",
    "召回",
    "鹰派",
)
_MACRO_ENTITY = (
    "federal reserve",
    "fomc",
    "powell",
    "cpi",
    "core cpi",
    "pce",
    "nonfarm",
    "payroll",
    "payrolls",
    "tariff",
    "tariffs",
    "export control",
    "circuit breaker",
    "trading halt",
    "government shutdown",
    "美联储",
    "鲍威尔",
    "核心cpi",
    "非农",
    "通胀",
    "关税",
    "出口管制",
    "制裁",
    "熔断",
    "停牌",
    "政府停摆",
    "空袭",
    "战争",
)
_MACRO_SHOCK = (
    "rate cut",
    "rate hike",
    "emergency",
    "surprise",
    "unexpected",
    "hotter",
    "cooler",
    "beats",
    "misses",
    "higher than expected",
    "lower than expected",
    "plunges",
    "surges",
    "jump",
    "tumbles",
    "imposes",
    "ban",
    "sanction",
    "halt",
    "加息",
    "降息",
    "意外",
    "高于预期",
    "低于预期",
    "超预期",
    "跳水",
    "暴跌",
    "飙升",
    "大涨",
    "大跌",
    "鹰派",
    "鸽派",
    "收紧",
    "禁令",
    "升级",
    "熔断",
    "停牌",
)
_CATALYST_WORDS = (
    "earnings",
    "guidance",
    "revenue",
    "8-k",
    "halt",
    "sec",
    "fda",
    "merger",
    "acquisition",
    "recall",
    "restriction",
    "export",
    "lawsuit",
    "upgrade",
    "downgrade",
    "beats",
    "misses",
    "plunges",
    "surges",
    "drops",
    "财报",
    "业绩",
    "指引",
    "营收",
    "出口",
    "限制",
    "禁令",
    "停牌",
    "收购",
    "并购",
    "调查",
    "诉讼",
    "超预期",
    "不及预期",
    "上调",
    "下调",
    "大涨",
    "大跌",
    "跳水",
)
_FENCE = re.compile(r"^```(?:json)?\s*|\s*```$", re.I)


def _hit(text: str, words: tuple[str, ...]) -> bool:
    lowered = text.lower()
    for word in words:
        if re.search(r"[\u4e00-\u9fff]", word):
            if word.lower() in lowered:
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


def _open_order(item: NewsItem) -> bool:
    return "open_order" in item.buckets


def _is_macro_high_impact(text: str) -> bool:
    return _hit(text, _MACRO_ENTITY) and _hit(text, _MACRO_SHOCK)


def _is_macro_topic(text: str) -> bool:
    return _hit(text, _MACRO_ENTITY)


def _spoken_brief(item: NewsItem, *, tier: str, dim: str, stance_zh: str, symbols: list[str]) -> str:
    headline = str(item.title_zh or item.title or "").strip()
    if dim == "macro":
        prefix = f"突发宏观{stance_zh}" if stance_zh in {"利好", "利空"} else "突发宏观预警"
    elif dim == "open_order":
        sym_txt = "、".join(symbols[:2]) or "挂单标的"
        prefix = f"挂单标的{sym_txt}{stance_zh}" if stance_zh in {"利好", "利空"} else f"挂单标的{sym_txt}突发"
    elif dim == "position":
        sym_txt = "、".join(symbols[:2]) or "持仓标的"
        prefix = f"持仓{sym_txt}{stance_zh}" if stance_zh in {"利好", "利空"} else f"持仓{sym_txt}突发"
    elif dim == "chain":
        sym_txt = "、".join(symbols[:2]) or "产业链"
        prefix = f"产业链{sym_txt}{stance_zh}" if stance_zh in {"利好", "利空"} else f"产业链{sym_txt}动态"
    else:
        sym_txt = "、".join(symbols[:2]) or "市场"
        prefix = f"{sym_txt}{stance_zh}" if stance_zh in {"利好", "利空"} else f"{sym_txt}动态"
    from ibkr_engine.ai_tts import format_spoken_brief

    return format_spoken_brief(f"{prefix}：{headline}", max_chars=96)


def _conclusion(symbols: list[str], stance: str, *, dim: str = "general") -> str:
    if dim == "macro":
        if stance == "bullish":
            return "宏观重磅偏多：关注大盘风险偏好与股指快速波动。"
        if stance == "bearish":
            return "宏观重磅承压：注意大盘系统性波动与持仓敞口风险。"
        return "宏观重磅事件：关注盘面与股指即时反应。"
    names = "、".join(symbols) or "相关标的"
    if stance == "bullish":
        return f"{names}：标题或摘要里有超预期、上调一类表述。"
    if stance == "bearish":
        return f"{names}：标题或摘要里有下调、不及预期一类表述。"
    return f"{names}：标题和摘要里没有明确的利好或利空字样。"


def rule_analysis(item: NewsItem, *, via: str = "rule") -> dict:
    text = f"{item.title}\n{item.summary}"
    stance, stance_zh = _stance(text)
    symbols = _symbols(item)
    held = _held(item)
    has_order = _open_order(item)
    has_watch = "watch" in item.buckets
    has_chain = "chain" in item.buckets
    macro_high = _is_macro_high_impact(text)
    macro_any = _is_macro_topic(text)
    has_catalyst = _hit(text, _CATALYST_WORDS) or stance != "neutral"

    # 确定性 S / A / B 分级（防 Prompt Injection：严格由本地规则锁定上限）
    if (held or has_order) and has_catalyst and stance != "neutral":
        tier = "S"
        dim = "open_order" if (has_order and not held) else "position"
    elif macro_high:
        tier = "S"
        dim = "macro"
    elif (held or has_order) and has_catalyst:
        tier = "A"
        dim = "open_order" if (has_order and not held) else "position"
    elif (has_watch or has_chain) and has_catalyst and stance != "neutral":
        tier = "A"
        dim = "chain" if (has_chain and not has_watch) else "watch"
    elif macro_any:
        tier = "A"
        dim = "macro"
    else:
        tier = "B"
        dim = "position" if held else ("open_order" if has_order else ("watch" if has_watch else ("chain" if has_chain else "general")))

    important = bool(tier == "S")
    return {
        "stance": stance,
        "stance_zh": stance_zh,
        "symbols": symbols,
        "conclusion": _conclusion(symbols, stance, dim=dim),
        "important": important,
        "severity_tier": tier,
        "dimension": dim,
        "spoken_brief": _spoken_brief(item, tier=tier, dim=dim, stance_zh=stance_zh, symbols=symbols),
        "via": via,
    }


class RuleAnalyzer:
    name = "rule"

    def annotate(self, items: list[NewsItem]) -> None:
        for item in items:
            text = f"{item.title}\n{item.summary}"
            if item.relevant or _is_macro_topic(text):
                item.analysis = rule_analysis(item)
            else:
                item.analysis = None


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
        self._memo: OrderedDict[tuple, dict] = OrderedDict()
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
            base_rule = rule_analysis(item)
            row = by_id.get(index)
            if row is None:
                item.analysis = base_rule
                continue
            stance, stance_zh = _normalize_stance(row.get("stance"))
            symbols = [sym for sym in _as_symbols(row.get("symbols")) if sym in allowed[index]]
            if not symbols:
                symbols = _symbols(item)
            # 防 Prompt Injection：LLM 只能解释或降级，绝不可越权将分级升超过本地规则上限
            base_tier = str(base_rule.get("severity_tier") or "B")
            tier = base_tier
            if base_tier == "S" and not row.get("important") and stance == "neutral":
                tier = "A"
            important = bool(tier == "S") or (_held(item) and stance != "neutral")
            conclusion = _one_line(row.get("conclusion"))
            if not re.search(r"[\u4e00-\u9fff]", conclusion):
                conclusion = _conclusion(symbols, stance, dim=str(base_rule.get("dimension") or "general"))
            analysis = {
                "stance": stance,
                "stance_zh": stance_zh,
                "symbols": symbols,
                "conclusion": conclusion,
                "important": important,
                "severity_tier": tier,
                "dimension": str(base_rule.get("dimension") or "general"),
                "spoken_brief": str(base_rule.get("spoken_brief") or ""),
                "via": "llm",
            }
            item.analysis = analysis
            mkey = self._key(item)
            self._memo[mkey] = dict(analysis)
            self._memo.move_to_end(mkey)
            while len(self._memo) > _LLM_MEMO_MAX:
                self._memo.popitem(last=False)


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
