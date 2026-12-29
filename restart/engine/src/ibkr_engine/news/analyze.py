"""相关新闻的利好 / 利空 / 中性。

默认用规则，不需要密钥。``IBKR_ENGINE_NEWS_ANALYZER=stub`` 产出固定样例字段。
``IBKR_ENGINE_NEWS_LLM=1`` 时走 OpenAI 兼容接口；密钥、地址或模型缺失，或调用失败，退回规则。
结论只描述标题里的字样，不写买卖指令。
"""

from __future__ import annotations

from collections import OrderedDict
import hashlib
import json
import logging
import os
from pathlib import Path
import re
import threading
import time
from typing import Any

import httpx

from ibkr_engine import features
from ibkr_engine.atomic_json import atomic_write_json, read_json_safe
from ibkr_engine.news.ai_budget import AiBudgetSpent, row_id, shared_budget
from ibkr_engine.news.fetch import _fixture_mode
from ibkr_engine.news.items import NewsItem
from ibkr_engine.secrets import resolve_secret

log = logging.getLogger("ibkr_engine.news")

_LLM_MEMO_MAX = 300
AI_ANALYSIS_CACHE_FILE = "news_ai_analysis.json"
GEMINI_NEWS_MODELS: tuple[str, ...] = ("gemini-3.5-flash-lite", "gemini-4-hydrogen", "gemini-2.5-flash")

# 单一真源：后端兼容字段 stance_zh（利好/利空/中性）与展示/播报字段 stance_label（利多/利空/中性）1:1 严格映射
STANCE_TO_ZH: dict[str, str] = {"bullish": "利好", "bearish": "利空", "neutral": "中性"}
STANCE_TO_LABEL: dict[str, str] = {"bullish": "利多", "bearish": "利空", "neutral": "中性"}
_TIER_RANK: dict[str, int] = {"B": 0, "A": 1, "S": 2}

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
    "骤降",
    "重挫",
    "闪崩",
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
        return "bullish", STANCE_TO_ZH["bullish"]
    if bear and not bull:
        return "bearish", STANCE_TO_ZH["bearish"]
    return "neutral", STANCE_TO_ZH["neutral"]


def stance_label_for(stance: str) -> str:
    return STANCE_TO_LABEL.get(str(stance or "").strip().lower(), "中性")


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


def _strip_imperative_orders(text: str) -> str:
    from ibkr_engine.ai_tts import _ORDER_INJECT_RE

    return _ORDER_INJECT_RE.sub("", str(text or "")).strip()


def _quick_spoken_brief(item: NewsItem, *, tier: str, dim: str, stance_label: str, symbols: list[str]) -> str:
    """T+0 首跳极速简明快播稿（<=110字），保障盯盘毫秒级实效。"""
    headline = str(item.title_zh or item.title or "").strip()
    if dim == "macro":
        prefix = f"突发宏观{stance_label}" if stance_label in {"利多", "利空"} else "突发宏观快讯"
    elif dim == "open_order":
        sym_txt = "、".join(symbols[:2]) or "挂单标的"
        prefix = f"挂单标的{sym_txt}{stance_label}" if stance_label in {"利多", "利空"} else f"挂单标的{sym_txt}快讯"
    elif dim == "position":
        sym_txt = "、".join(symbols[:2]) or "持仓标的"
        prefix = f"持仓{sym_txt}{stance_label}" if stance_label in {"利多", "利空"} else f"持仓{sym_txt}快讯"
    elif dim == "chain":
        sym_txt = "、".join(symbols[:2]) or "产业链"
        prefix = f"产业链{sym_txt}{stance_label}" if stance_label in {"利多", "利空"} else f"产业链{sym_txt}动态"
    else:
        sym_txt = "、".join(symbols[:2]) or "市场"
        prefix = f"{sym_txt}{stance_label}" if stance_label in {"利多", "利空"} else f"{sym_txt}快讯"
    from ibkr_engine.ai_tts import format_spoken_brief

    return format_spoken_brief(f"{prefix}：{headline}", max_chars=110)


def _ai_followup_brief(*, dim: str, stance_label: str, symbols: list[str], reason: str) -> str:
    """T+1~3s AI 归因完成后的专属追加播报稿（不重复读标题，直接补充多空定性与理由）。"""
    clean_reason = _strip_imperative_orders(reason)
    if not clean_reason:
        return ""
    if dim == "macro":
        subj = "宏观事件"
    else:
        subj = "、".join(symbols[:2]) or "该事件"
    from ibkr_engine.ai_tts import format_spoken_brief

    return format_spoken_brief(f"AI解读补充：{subj}判定{stance_label}。理由：{clean_reason}", max_chars=260, full=True)


def _spoken_brief(
    item: NewsItem,
    *,
    tier: str,
    dim: str,
    stance_zh: str,
    symbols: list[str],
    reason: str = "",
) -> str:
    stance_label = "利多" if stance_zh in {"利好", "利多"} else ("利空" if stance_zh == "利空" else "中性")
    quick = _quick_spoken_brief(item, tier=tier, dim=dim, stance_label=stance_label, symbols=symbols)
    clean_reason = _strip_imperative_orders(reason)
    if not clean_reason:
        return quick
    from ibkr_engine.ai_tts import format_spoken_brief

    return format_spoken_brief(f"{quick}。判断理由：{clean_reason}", max_chars=260, full=True)


def _rule_reason(text: str, symbols: list[str], stance: str, *, dim: str = "general") -> str:
    low = text.lower()
    names = "、".join(symbols[:3])
    prefix = f"{names}：" if names and dim != "macro" else ""
    if dim == "macro":
        if stance == "bullish":
            return "宏观数据或政策信号偏鸽/提振风险偏好，短期有助于缓和利率与估值压力。"
        if stance == "bearish":
            return "宏观通胀、利率或政策冲击偏紧/承压，短期易引发大盘与高估值板块波动放大。"
        if _hit(low, ("sofr", "利率", "收益率", "联邦基金", "fed", "fomc", "powell", "美联储")):
            return "涉及美联储利率或美元流动性指标变化，暂未见单边超预期方向，需跟踪美债收益率与股指即时反应。"
        if _hit(low, ("cpi", "pce", "通胀", "非农", "payroll", "gdp", "关税", "tariff")):
            return "涉及宏观通胀、就业或贸易政策披露，当前多空信号尚未单边明朗，维持中性观察。"
        return "属宏观事件常规进展披露，暂未触发单边流动性或盈利预期冲击，维持中性判断。"
    if stance == "bullish":
        if _hit(low, ("beat", "beats", "tops estimates", "超预期", "record revenue", "创新高")):
            return f"{prefix}财报业绩或营收指引超预期，强化盈利增长确定性，对估值形成正向催化。"
        if _hit(low, ("upgrade", "upgraded", "raises guidance", "上调")):
            return f"{prefix}获机构评级上调或公司上调业绩指引，提升市场基本面预期。"
        return f"{prefix}出现积极经营或市场催化信号，短期提振标的预期与资金关注度。"
    if stance == "bearish":
        if _hit(low, ("miss", "misses", "downgrade", "downgraded", "cuts guidance", "下调", "不及预期")):
            return f"{prefix}面临机构评级/指引下调或业绩不及预期，短期对盈利预期与估值形成压制。"
        if _hit(low, ("recall", "lawsuit", "probe", "sec ", "export", "管制", "调查", "诉讼", "召回", "关税")):
            return f"{prefix}涉及监管调查、出口限制或合规风险事件，短期放大经营不确定性与风险溢价。"
        return f"{prefix}出现业绩或外部环境承压信号，短期可能压制市场风险偏好（涉及预期下调风险）。"
    if _hit(low, ("merger", "acquire", "acquisition", "合并", "收购", "取消")):
        return f"{prefix}属资本运作或并购架构变动消息，短期多空影响相互抵消，维持中性并可点击 AI 解读结合全文深析。"
    return f"{prefix}属常规经营或市场资讯披露，未见业绩指引、评级或监管实质冲击，暂维持中性判断。"


def _conclusion(symbols: list[str], stance: str, *, dim: str = "general", text: str = "") -> str:
    return _rule_reason(text, symbols, stance, dim=dim)


def rule_analysis(item: NewsItem, *, via: str = "rule", ai_stage: str = "done") -> dict:
    # 安全红线（B-F14）：S/A/B 分级上限严格仅由可信源文本计算，绝不因 LLM 译文改写催化词而被间接抬高
    text = f"{item.title}\n{item.summary}"
    stance, stance_zh = _stance(text)
    stance_label = stance_label_for(stance)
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
    reason = _rule_reason(text, symbols, stance, dim=dim)
    return {
        "stance": stance,
        "stance_zh": stance_zh,
        "stance_label": stance_label,
        "symbols": symbols,
        "reason": reason,
        "conclusion": reason,
        "important": important,
        "severity_tier": tier,
        "dimension": dim,
        "quick_spoken_brief": _quick_spoken_brief(item, tier=tier, dim=dim, stance_label=stance_label, symbols=symbols),
        "spoken_brief": _spoken_brief(item, tier=tier, dim=dim, stance_zh=stance_zh, symbols=symbols, reason=reason),
        "ai_followup_brief": "",
        "ai_stage": ai_stage,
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


def news_gemini_api_key() -> str:
    """解析本机 Gemini API Key（fixture 模式关闭；走 secrets.resolve_secret 确保 pytest 隔离）。"""
    if _fixture_mode() or not features.on("ai"):
        return ""
    for env_name in ("IBKR_ENGINE_GEMINI_API_KEY", "GEMINI_API_KEY", "GOOGLE_API_KEY"):
        val = (os.environ.get(env_name) or "").strip()
        if val:
            return val
    return resolve_secret("IBKR_ENGINE_GEMINI_API_KEY", "gemini-api-key")


def llm_api_key() -> str:
    if not features.on("ai"):
        return ""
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
    if text in {"bullish", "利好", "利多"}:
        return "bullish", STANCE_TO_ZH["bullish"]
    if text in {"bearish", "利空"}:
        return "bearish", STANCE_TO_ZH["bearish"]
    return "neutral", STANCE_TO_ZH["neutral"]


def _content_digest(item: NewsItem, extra_text: str = "") -> str:
    body = f"{item.title}\n{item.summary}\n{item.content}\n{extra_text}"
    return hashlib.sha256(body.encode("utf-8", errors="ignore")).hexdigest()[:16]


def _clamp_tier(candidate_tier: str, rule_tier: str) -> str:
    if _TIER_RANK.get(candidate_tier, 0) > _TIER_RANK.get(rule_tier, 0):
        return rule_tier
    return candidate_tier


class LlmAnalyzer:
    """自适应 AI 归因分析器：支持显式 OpenAI 兼容接口或自动复用本机 Gemini Key（失败优雅回退规则）。"""

    name = "llm"

    def __init__(
        self,
        fallback: RuleAnalyzer | None = None,
        client: Any = None,
        data_dir: Path | str | None = None,
    ) -> None:
        self.fallback = fallback or RuleAnalyzer()
        self._client = client
        self._data_dir = Path(data_dir) if data_dir is not None else None
        self._lock = threading.Lock()
        self._memo: OrderedDict[str, dict] = OrderedDict()
        self._down_until = 0.0
        self.budget = shared_budget(data_dir)
        self._load_disk_cache()

    def _cache_path(self) -> Path | None:
        if self._data_dir is None:
            return None
        return self._data_dir / AI_ANALYSIS_CACHE_FILE

    def _load_disk_cache(self) -> None:
        path = self._cache_path()
        if path is None:
            return
        raw = read_json_safe(path, {})
        if not isinstance(raw, dict):
            return
        for k, v in raw.items():
            if isinstance(v, dict) and v.get("stance"):
                self._memo[str(k)] = dict(v)
        while len(self._memo) > _LLM_MEMO_MAX:
            self._memo.popitem(last=False)

    def _save_disk_cache(self) -> None:
        path = self._cache_path()
        if path is None:
            return
        with self._lock:
            snap = dict(self._memo)
        try:
            atomic_write_json(path, snap)
        except Exception:
            log.debug("新闻 AI 分析缓存写盘失败", exc_info=True)

    def _provider(self) -> tuple[str, str, str, str]:
        """返回 (provider_kind, api_key, base_url, model_name)。"""
        key, base, model = llm_settings()
        if key and base.lower().startswith("https://") and model:
            return ("openai", key, base, model)
        gem_key = news_gemini_api_key()
        if gem_key:
            gem_model = (os.environ.get("IBKR_ENGINE_NEWS_GEMINI_MODEL") or GEMINI_NEWS_MODELS[0]).strip()
            return ("gemini", gem_key, "", gem_model or GEMINI_NEWS_MODELS[0])
        return ("", "", "", "")

    def is_ai_ready(self) -> bool:
        if time.monotonic() < self._down_until or self.budget.spent():
            return False
        prov, _k, _b, _m = self._provider()
        return bool(prov)

    def _is_candidate(self, item: NewsItem) -> bool:
        text = f"{item.title}\n{item.summary}\n{item.title_zh}\n{item.summary_zh}"
        return bool(item.relevant or _is_macro_topic(text))

    def _cache_key(self, item: NewsItem, model: str, extra_text: str = "") -> str:
        ident = (item.url or "").strip() or (item.title or "").strip()
        syms = ",".join(str(row.get("symbol") or "") for row in item.matches)
        buckets = ",".join(item.buckets)
        digest = _content_digest(item, extra_text=extra_text)
        return hashlib.sha256(f"{ident}|{syms}|{buckets}|{digest}|{model}".encode("utf-8", errors="ignore")).hexdigest()[:28]

    @staticmethod
    def _asked_key(item: NewsItem) -> str:
        """手动点过解读的条目另记一份：它的缓存键带全文，列表每轮重算时对不上。"""
        text = f"{(item.url or '').strip()}\n{item.title}\n{item.summary}"
        return "asked:" + hashlib.sha256(text.encode("utf-8", errors="ignore")).hexdigest()[:28]

    def annotate_fast(self, items: list[NewsItem]) -> list[NewsItem]:
        """T+0 零网络快路径：命中缓存直接回填，未命中先用规则秒出结果并标 ai_stage='pending'，返回待后台 AI 富化列表。"""
        prov, _k, _b, model = self._provider()
        ai_on = bool(prov) and time.monotonic() >= self._down_until
        spent = self.budget.spent()
        pending: list[NewsItem] = []
        for item in items:
            asked = self._memo.get(self._asked_key(item)) if prov else None
            if asked is not None:
                item.analysis = dict(asked)
                continue
            if not self._is_candidate(item):
                item.analysis = None
                continue
            if ai_on:
                ckey = self._cache_key(item, model)
                with self._lock:
                    cached = self._memo.get(ckey)
                    if cached is not None:
                        self._memo.move_to_end(ckey)
                if cached is not None:
                    item.analysis = dict(cached)
                    continue
                if spent or self.budget.paused(ckey):
                    item.analysis = rule_analysis(item, ai_stage="done")
                    continue
                item.analysis = rule_analysis(item, ai_stage="pending")
                pending.append(item)
            else:
                item.analysis = rule_analysis(item, ai_stage="done")
        # 优先富化 S 级、A 级与规则判中性的歧义条目
        pending.sort(
            key=lambda it: (
                -_TIER_RANK.get(str((it.analysis or {}).get("severity_tier") or "B"), 0),
                0 if (it.analysis or {}).get("stance") == "neutral" else 1,
            )
        )
        return pending

    def enrich_batch(self, items: list[NewsItem], *, max_items: int = 8) -> list[NewsItem]:
        """后台异步批量 AI 归因：只更新传入条目并返回成功升级为 AI 结论的条目列表。"""
        if not items:
            return []
        if time.monotonic() < self._down_until:
            for it in items:
                if isinstance(it.analysis, dict):
                    it.analysis["ai_stage"] = "done"
            return []
        prov, key, base, model = self._provider()
        if not prov:
            for it in items:
                if isinstance(it.analysis, dict):
                    it.analysis["ai_stage"] = "done"
            return []
        batch = items[:max_items]
        try:
            self._fill(batch, provider=prov, key=key, base=base, model=model)
            self._save_disk_cache()
            return [it for it in batch if isinstance(it.analysis, dict) and it.analysis.get("via") == "llm"]
        except AiBudgetSpent:
            for it in batch:
                it.analysis = rule_analysis(it, ai_stage="done")
            return []
        except Exception:
            log.exception("新闻 AI 模型调用失败，退回本地规则")
            self._down_until = time.monotonic() + 120
            for it in batch:
                it.analysis = rule_analysis(it, ai_stage="done")
            return []

    def analyze_single_item(self, item: NewsItem, *, full_text: str = "") -> dict:
        """按需单条全文深度 AI 归因（供 POST /api/news/analyze 调用）。退回规则时用 ai_note 说明为什么。"""

        def _rule(note: str) -> dict:
            if (before or {}).get("via") == "llm":
                item.analysis = before  # 已有的 AI 结论比规则强，这次没成不能换掉它
                return {**before, "ai_note": note}
            item.analysis = rule_analysis(item, ai_stage="done")
            return {**item.analysis, "ai_note": note}

        before = item.analysis
        prov, key, base, model = self._provider()
        if not prov:
            return _rule("没配 AI 密钥")
        ckey = self._cache_key(item, model, extra_text=full_text)
        with self._lock:
            cached = self._memo.get(ckey)
        if cached is not None:
            item.analysis = dict(cached)
            return dict(cached)
        if self.budget.spent():
            return _rule("今天的 AI 次数用完了")
        if self.budget.paused(ckey):
            return _rule("这条连续失败，几小时后再试")
        if time.monotonic() < self._down_until:
            return _rule("AI 刚出过错，两分钟后再试")
        try:
            self._fill([item], provider=prov, key=key, base=base, model=model, full_text_map={0: full_text})
            if (item.analysis or {}).get("via") == "llm":
                with self._lock:
                    self._memo[self._asked_key(item)] = dict(item.analysis)
            self._save_disk_cache()
        except AiBudgetSpent:
            return _rule("今天的 AI 次数用完了")
        except Exception:
            log.exception("单条新闻 AI 深度分析失败，退回规则")
            self._down_until = time.monotonic() + 120
            return _rule("AI 没连上或回复看不懂")
        if (item.analysis or {}).get("via") != "llm":
            return _rule("AI 没给出结论")
        return dict(item.analysis)

    def annotate(self, items: list[NewsItem]) -> None:
        """同步全量分析（保留与既有 /api/news 与单测的完全兼容）。"""
        pending = self.annotate_fast(items)
        if not pending:
            return
        head, tail = pending[:12], pending[12:]
        for item in tail:
            item.analysis = rule_analysis(item, ai_stage="done")
        self.enrich_batch(head, max_items=12)

    def _call_openai(self, *, key: str, base: str, model: str, sys_prompt: str, user_prompt: str) -> str:
        body = {
            "model": model,
            "temperature": 0,
            "messages": [
                {"role": "system", "content": sys_prompt},
                {"role": "user", "content": user_prompt},
            ],
        }
        url = base + "/chat/completions"
        headers = {"Authorization": f"Bearer {key}", "Content-Type": "application/json"}
        self.budget.take()
        if self._client is not None:
            response = self._client.post(url, headers=headers, json=body, timeout=12.0)
        else:
            with httpx.Client(timeout=12.0) as client:
                response = client.post(url, headers=headers, json=body)
        response.raise_for_status()
        data = response.json()
        choices = data.get("choices") if isinstance(data, dict) else None
        if isinstance(choices, list) and choices and isinstance(choices[0], dict):
            message = choices[0].get("message")
            if isinstance(message, dict):
                return str(message.get("content") or "")
        return ""

    def _call_gemini(self, *, key: str, model: str, sys_prompt: str, user_prompt: str) -> str:
        """调用 Google Gemini generateContent（严禁传废弃 temperature 参数，支持代理与模型降级）。"""
        from ibkr_engine.gemini_live import _resolve_external_proxy

        models = [model] + [m for m in GEMINI_NEWS_MODELS if m != model]
        req_body: dict[str, Any] = {
            "systemInstruction": {"parts": [{"text": sys_prompt}]},
            "contents": [{"role": "user", "parts": [{"text": user_prompt}]}],
            "generationConfig": {"responseMimeType": "application/json"},
        }
        proxy_url = _resolve_external_proxy()
        client_kw: dict[str, Any] = {"timeout": 6.5}
        if proxy_url:
            client_kw["proxy"] = proxy_url
        last_exc: Exception | None = None
        for cand in models:
            url = f"https://generativelanguage.googleapis.com/v1beta/models/{cand}:generateContent"
            headers = {"x-goog-api-key": key, "Content-Type": "application/json"}
            self.budget.take()
            try:
                if self._client is not None:
                    response = self._client.post(url, headers=headers, json=req_body, timeout=6.5)
                else:
                    with httpx.Client(**client_kw) as client:
                        response = client.post(url, headers=headers, json=req_body)
                if getattr(response, "status_code", 200) in {404, 429, 503} and cand != models[-1]:
                    continue
                response.raise_for_status()
                data = response.json()
                cands = data.get("candidates") if isinstance(data, dict) else None
                if isinstance(cands, list) and cands and isinstance(cands[0], dict):
                    parts = ((cands[0].get("content") or {}).get("parts")) or []
                    texts = [str(p.get("text") or "") for p in parts if isinstance(p, dict) and p.get("text") and not p.get("thought")]
                    if texts:
                        return "".join(texts)
            except Exception as exc:
                last_exc = exc
                continue
        if last_exc is not None:
            raise last_exc
        return ""

    def _fill(
        self,
        items: list[NewsItem],
        *,
        provider: str,
        key: str,
        base: str,
        model: str,
        full_text_map: dict[int, str] | None = None,
    ) -> None:
        if not items:
            return
        payload = []
        allowed: dict[int, set[str]] = {}
        ft_map = full_text_map or {}
        for index, item in enumerate(items):
            symbols = _symbols(item)
            allowed[index] = set(symbols)
            body_text = ft_map.get(index) or item.content_zh or item.content or item.summary_zh or item.summary
            content_cap = 12000 if index in ft_map else 1800
            payload.append(
                {
                    "id": index,
                    "title": item.title_zh or item.title,
                    "summary": (item.summary_zh or item.summary)[:400],
                    "content": body_text[:content_cap],
                    "symbols": symbols,
                    "buckets": list(item.buckets),
                }
            )
        sys_prompt = "你是美股与宏观财经新闻归因分析师。严格只做客观归因与多空定性，严禁写任何买卖指令、仓位或操作要求。只输出合法 JSON 数组。"
        user_prompt = (
            "对每条新闻输出一个 JSON 对象，字段包括："
            "id（整数）、stance（只能是 bullish、bearish 或 neutral）、"
            "symbols（只能从该条 symbols 里选）、"
            "reason（必须是 1~2 句精炼简体中文，说明具体的业绩/利率/流动性/基本面传导理由，禁止英文与买卖指令）、"
            "summary_zh（可选，1~2 句简体中文核心摘要）、"
            "important（布尔；持仓/挂单相关且非中性或重大宏观冲击时为 true）。\n"
            + json.dumps(payload, ensure_ascii=False)
        )
        if provider == "openai":
            content = self._call_openai(key=key, base=base, model=model, sys_prompt=sys_prompt, user_prompt=user_prompt)
        else:
            content = self._call_gemini(key=key, model=model, sys_prompt=sys_prompt, user_prompt=user_prompt)

        ckeys = [self._cache_key(item, model, extra_text=ft_map.get(index, "")) for index, item in enumerate(items)]
        try:
            rows = _parse_array(content)
        except ValueError:
            for ckey in ckeys:
                self.budget.failed(ckey)
            raise
        by_id: dict[int, dict] = {}
        for row in rows:
            rid = row_id(row.get("id")) if isinstance(row, dict) else None
            if rid is not None:
                by_id[rid] = row
        for index, item in enumerate(items):
            base_rule = rule_analysis(item, ai_stage="done")
            row = by_id.get(index)
            if row is None:
                item.analysis = base_rule
                self.budget.failed(ckeys[index])
                continue
            stance, stance_zh = _normalize_stance(row.get("stance"))
            stance_label = stance_label_for(stance)
            symbols = [sym for sym in _as_symbols(row.get("symbols")) if sym in allowed[index]]
            if not symbols:
                symbols = _symbols(item)
            # 防 Prompt Injection：AI 合并后强制把等级压回 <= 本地规则上限
            base_tier = str(base_rule.get("severity_tier") or "B")
            tier = base_tier
            if base_tier == "S" and not row.get("important") and stance == "neutral":
                tier = "A"
            tier = _clamp_tier(tier, base_tier)
            important = bool(tier == "S") or (_held(item) and stance != "neutral")
            raw_reason = _one_line(row.get("reason") or row.get("conclusion"))
            reason = _strip_imperative_orders(raw_reason)
            if not re.search(r"[\u4e00-\u9fff]", reason):
                reason = _conclusion(
                    symbols,
                    stance,
                    dim=str(base_rule.get("dimension") or "general"),
                    text=f"{item.title}\n{item.summary}",
                )
            ai_sum = _one_line(row.get("summary_zh"))
            if ai_sum and re.search(r"[\u4e00-\u9fff]", ai_sum) and not item.summary_zh:
                item.summary_zh = ai_sum[:400]
            dim = str(base_rule.get("dimension") or "general")
            analysis = {
                "stance": stance,
                "stance_zh": stance_zh,
                "stance_label": stance_label,
                "symbols": symbols,
                "reason": reason,
                "conclusion": reason,
                "important": important,
                "severity_tier": tier,
                "dimension": dim,
                "quick_spoken_brief": _quick_spoken_brief(item, tier=tier, dim=dim, stance_label=stance_label, symbols=symbols),
                "spoken_brief": _spoken_brief(item, tier=tier, dim=dim, stance_zh=stance_zh, symbols=symbols, reason=reason),
                "ai_followup_brief": _ai_followup_brief(dim=dim, stance_label=stance_label, symbols=symbols, reason=reason),
                "ai_stage": "done",
                "via": "llm",
            }
            item.analysis = analysis
            ckey = ckeys[index]
            self.budget.succeeded(ckey)
            with self._lock:
                self._memo[ckey] = dict(analysis)
                self._memo.move_to_end(ckey)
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
    return text[:220]


def build_analyzer(data_dir: Path | str | None = None) -> object:
    mode = (os.environ.get("IBKR_ENGINE_NEWS_ANALYZER") or "").strip().lower()
    enabled = (os.environ.get("IBKR_ENGINE_NEWS_LLM") or "").strip().lower()
    if mode == "stub":
        return StubAnalyzer()
    if mode == "rule" or enabled in {"0", "false", "no", "off"}:
        return RuleAnalyzer()
    if mode == "llm" or enabled in {"1", "true", "yes", "on"}:
        return LlmAnalyzer(data_dir=data_dir)
    if news_gemini_api_key():
        return LlmAnalyzer(data_dir=data_dir)
    return RuleAnalyzer()
