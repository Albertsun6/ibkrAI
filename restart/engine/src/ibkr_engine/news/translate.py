"""把标题和摘要译成简体中文。英文原文留在原字段。

密钥和模型地址跟新闻分析同一套：``IBKR_ENGINE_NEWS_LLM_API_KEY``
（钥匙串 ``ibkr-engine.news-llm-api-key``）、``IBKR_ENGINE_NEWS_LLM_BASE``、
``IBKR_ENGINE_NEWS_LLM_MODEL``。不要求打开 ``IBKR_ENGINE_NEWS_LLM``。
``IBKR_ENGINE_NEWS_TRANSLATE=0`` 时不调用模型。

译过的结果按 URL（没有 URL 就用标题）和正文哈希记在数据目录
``news_translations.json``。刷新时已有译文不再请求模型。
失败或没配密钥时中文栏留空，页面改显示英文。
``IBKR_ENGINE_NEWS_FIXTURE`` 打开时不访问模型，只用条目上现成的译文。
"""

from __future__ import annotations

import hashlib
import json
import logging
import os
import re
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import httpx

from ibkr_engine.news.ai_budget import AiBudgetSpent, row_id, shared_budget
from ibkr_engine.news.analyze import GEMINI_NEWS_MODELS, llm_settings, news_gemini_api_key
from ibkr_engine.news.fetch import _fixture_mode
from ibkr_engine.news.items import MAX_CONTENT, NewsItem

log = logging.getLogger("ibkr_engine.news")

_FENCE = re.compile(r"^```(?:json)?\s*|\s*```$", re.I)
_CJK = re.compile(r"[\u4e00-\u9fff]")
_LATIN = re.compile(r"[A-Za-z]")
_BATCH = 8
_MAX_BATCHES = 3
_CACHE_LIMIT = 400


def has_cjk(text: str) -> bool:
    return bool(_CJK.search(text or ""))


def _mostly_zh(text: str) -> bool:
    raw = text or ""
    if not raw.strip():
        return True
    cjk = len(_CJK.findall(raw))
    latin = len(_LATIN.findall(raw))
    return cjk >= 2 and cjk >= latin


def cache_key(item: NewsItem) -> str:
    ident = (item.url or "").strip() or (item.title or "").strip()
    digest = hashlib.sha256(f"{item.title}\n{item.summary}".encode()).hexdigest()[:16]
    return hashlib.sha256(f"{ident}\n{digest}".encode()).hexdigest()


def _usable(translated: str, source: str) -> bool:
    text = (translated or "").strip()
    if not text:
        return False
    if has_cjk(text):
        return True
    return not _LATIN.search(source or "")


def _same(a: str, b: str) -> bool:
    return bool(a.strip()) and a.split() == b.split()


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


class TranslationCache:
    def __init__(self, path: Path) -> None:
        self.path = path
        self._rows: dict[str, dict] = {}
        self._load()

    def get(self, key: str) -> dict | None:
        row = self._rows.get(key)
        if not isinstance(row, dict):
            return None
        title = str(row.get("title_zh") or "").strip()
        summary = str(row.get("summary_zh") or "").strip()
        if not title and not summary:
            return None
        return {"title_zh": title, "summary_zh": summary}

    def put(self, key: str, title_zh: str, summary_zh: str) -> None:
        self._rows.pop(key, None)
        self._rows[key] = {"title_zh": title_zh, "summary_zh": summary_zh}
        if len(self._rows) > _CACHE_LIMIT:
            extra = len(self._rows) - _CACHE_LIMIT
            for old in list(self._rows)[:extra]:
                self._rows.pop(old, None)
        self._save()

    def _load(self) -> None:
        try:
            raw = json.loads(self.path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            return
        if not isinstance(raw, dict):
            return
        for key, row in raw.items():
            if isinstance(row, dict):
                self._rows[str(key)] = {
                    "title_zh": str(row.get("title_zh") or ""),
                    "summary_zh": str(row.get("summary_zh") or ""),
                }

    def _save(self) -> None:
        try:
            self.path.parent.mkdir(parents=True, exist_ok=True)
            blob = json.dumps(self._rows, ensure_ascii=False, indent=2)
            tmp = self.path.with_suffix(".json.tmp")
            tmp.write_text(blob + "\n", encoding="utf-8")
            os.replace(tmp, self.path)
        except OSError:
            log.exception("新闻译文缓存写不了")


class NewsTranslator:
    def __init__(self, data_dir: Path | str, client=None, cache: TranslationCache | None = None) -> None:
        self.data_dir = Path(data_dir)
        self._client = client
        self.cache = cache if cache is not None else TranslationCache(self.data_dir / "news_translations.json")
        self._down_until = 0.0
        self.budget = shared_budget(data_dir)

    def _free_mode(self) -> bool:
        if _fixture_mode():
            return False
        flag = (os.environ.get("IBKR_ENGINE_NEWS_TRANSLATE") or "").strip().lower()
        return flag == "free"

    def enabled(self) -> bool:
        if _fixture_mode():
            return False
        flag = (os.environ.get("IBKR_ENGINE_NEWS_TRANSLATE") or "").strip().lower()
        if flag in {"0", "false", "off", "no"}:
            return False
        if flag == "free":
            return True
        key, base, model = llm_settings()
        if key and base.lower().startswith("https://") and model:
            return True
        return bool(news_gemini_api_key())

    def apply_cached(self, items: list[NewsItem]) -> list[NewsItem]:
        """T+0 零网络快路径：仅应用已有中文与磁盘译文缓存，返回待异步翻译的英文条目列表。"""
        pending: list[NewsItem] = []
        for item in items:
            if (item.title_zh or "").strip():
                continue
            if _mostly_zh(item.title) and _mostly_zh(item.summary):
                item.title_zh = item.title
                item.summary_zh = item.summary
                if item.content and not item.content_zh and _mostly_zh(item.content):
                    item.content_zh = item.content
                continue
            key = cache_key(item)
            cached = self.cache.get(key)
            if cached:
                item.title_zh = cached["title_zh"]
                item.summary_zh = cached["summary_zh"]
                continue
            if self.budget.paused(key):
                continue
            pending.append(item)
        return pending

    def translate_items(self, pending: list[NewsItem]) -> None:
        if not pending or not self.enabled():
            return
        try:
            key, base, model = llm_settings()
            if key and base.lower().startswith("https://") and model:
                self._translate(pending[: _BATCH * _MAX_BATCHES])
            elif news_gemini_api_key():
                self._translate_gemini(pending[: _BATCH * _MAX_BATCHES])
            elif self._free_mode():
                self._translate_free(pending[: _BATCH * _MAX_BATCHES])
        except AiBudgetSpent:
            return
        except Exception:
            log.exception("新闻翻译失败，这些条目仍显示英文")

    def _keep(self, item: NewsItem, title_zh: str, summary_zh: str) -> bool:
        """译文能用就填上并记住。标题全是专有名词时模型会原样返回，这也算译完，不再问。"""
        if not _usable(title_zh, item.title) and not _same(title_zh, item.title):
            return False
        if item.summary and summary_zh and not _usable(summary_zh, item.summary) and not _same(summary_zh, item.summary):
            summary_zh = ""
        item.title_zh = title_zh
        item.summary_zh = summary_zh
        self.cache.put(cache_key(item), title_zh, summary_zh)
        return True

    def _keep_rows(self, chunk: list[NewsItem], rows: list, summary_cap: int) -> None:
        by_id: dict[int, dict] = {}
        for row in rows:
            rid = row_id(row.get("id")) if isinstance(row, dict) else None
            if rid is not None:
                by_id[rid] = row
        for index, item in enumerate(chunk):
            row = by_id.get(index) or {}
            title_zh = str(row.get("title_zh") or "").strip()[:300]
            summary_zh = str(row.get("summary_zh") or "").strip()[:summary_cap]
            if self._keep(item, title_zh, summary_zh):
                self.budget.succeeded(cache_key(item))
            else:
                self.budget.failed(cache_key(item))

    def _unreadable(self, chunk: list[NewsItem], exc: Exception | None) -> None:
        """模型回了但整段看不懂：算这几条各失败一次。连不上不算。"""
        if isinstance(exc, ValueError):
            for item in chunk:
                self.budget.failed(cache_key(item))

    def apply(self, items: list[NewsItem]) -> None:
        """填 title_zh / summary_zh。任何失败都留下英文，不抛到页面。"""
        pending = self.apply_cached(items)
        self.translate_items(pending)

    def translate_text(self, text: str) -> str:
        """按需分段翻译整篇英文新闻正文为简体中文（覆盖至 MAX_CONTENT，全部段成功后再返回完整译文）。"""
        raw = str(text or "").strip()[:MAX_CONTENT]
        if not raw or _mostly_zh(raw):
            return raw
        if not self.enabled():
            return ""
        gem_key = news_gemini_api_key()
        if not gem_key:
            return ""
        from ibkr_engine.gemini_live import _resolve_external_proxy

        # 按自然段切分为 <= 5500 字块，确保 8001~12000 字长文末尾不丢失
        paras = [p.strip() for p in re.split(r"\n{2,}", raw) if p.strip()]
        chunks: list[str] = []
        cur = ""
        for p in paras:
            if cur and len(cur) + len(p) + 2 > 5500:
                chunks.append(cur)
                cur = ""
            if len(p) > 5500:
                for pos in range(0, len(p), 5500):
                    chunks.append(p[pos : pos + 5500])
            else:
                cur = f"{cur}\n\n{p}" if cur else p
        if cur:
            chunks.append(cur)

        proxy_url = _resolve_external_proxy()
        kw = {"timeout": 10.0}
        if proxy_url:
            kw["proxy"] = proxy_url
        headers = {"x-goog-api-key": gem_key, "Content-Type": "application/json"}
        translated_parts: list[str] = []
        for piece in chunks:
            req_body = {
                "systemInstruction": {
                    "parts": [{"text": "你是专业美股财经翻译。将以下英文新闻正文完整译为流畅简体中文，保留段落换行、公司名、股票代码与数字，不删减内容，不加评论。"}]
                },
                "contents": [{"role": "user", "parts": [{"text": piece}]}],
            }
            part_out = ""
            for cand in GEMINI_NEWS_MODELS:
                url = f"https://generativelanguage.googleapis.com/v1beta/models/{cand}:generateContent"
                try:
                    self.budget.take()
                except AiBudgetSpent:
                    return ""
                try:
                    if self._client is not None:
                        resp = self._client.post(url, headers=headers, json=req_body, timeout=10.0)
                    else:
                        with httpx.Client(**kw) as client:
                            resp = client.post(url, headers=headers, json=req_body)
                    if getattr(resp, "status_code", 200) in {404, 429, 503} and cand != GEMINI_NEWS_MODELS[-1]:
                        continue
                    resp.raise_for_status()
                    data = resp.json()
                    cands = data.get("candidates") if isinstance(data, dict) else None
                    if isinstance(cands, list) and cands and isinstance(cands[0], dict):
                        parts = ((cands[0].get("content") or {}).get("parts")) or []
                        out = "".join(str(p.get("text") or "") for p in parts if isinstance(p, dict) and p.get("text") and not p.get("thought")).strip()
                        if _usable(out, piece):
                            part_out = out
                            break
                except Exception:
                    continue
            if not part_out:
                return ""
            translated_parts.append(part_out)
        return "\n\n".join(translated_parts)[:MAX_CONTENT]

    def _translate_gemini(self, items: list[NewsItem]) -> None:
        from ibkr_engine.gemini_live import _resolve_external_proxy

        if time.monotonic() < self._down_until:
            return
        gem_key = news_gemini_api_key()
        if not gem_key:
            return
        proxy_url = _resolve_external_proxy()
        kw = {"timeout": 6.5}
        if proxy_url:
            kw["proxy"] = proxy_url
        for start in range(0, len(items), _BATCH):
            chunk = items[start : start + _BATCH]
            payload = [{"id": i, "title": it.title[:300], "summary": it.summary[:500]} for i, it in enumerate(chunk)]
            req_body = {
                "systemInstruction": {"parts": [{"text": "你只做财经新闻英译中。只输出合法 JSON 数组。"}]},
                "contents": [
                    {
                        "role": "user",
                        "parts": [
                            {
                                "text": "把每条 title 和 summary 译成简体中文，保留股票代码与数字。字段：id、title_zh、summary_zh。\n"
                                + json.dumps(payload, ensure_ascii=False)
                            }
                        ],
                    }
                ],
                "generationConfig": {"responseMimeType": "application/json"},
            }
            headers = {"x-goog-api-key": gem_key, "Content-Type": "application/json"}
            rows = None
            last_exc: Exception | None = None
            for cand in GEMINI_NEWS_MODELS:
                url = f"https://generativelanguage.googleapis.com/v1beta/models/{cand}:generateContent"
                self.budget.take()
                try:
                    if self._client is not None:
                        resp = self._client.post(url, headers=headers, json=req_body, timeout=6.5)
                    else:
                        with httpx.Client(**kw) as client:
                            resp = client.post(url, headers=headers, json=req_body)
                    if getattr(resp, "status_code", 200) in {404, 429, 503} and cand != GEMINI_NEWS_MODELS[-1]:
                        continue
                    resp.raise_for_status()
                    data = resp.json()
                    cands = data.get("candidates") if isinstance(data, dict) else None
                    content = ""
                    if isinstance(cands, list) and cands and isinstance(cands[0], dict):
                        parts = ((cands[0].get("content") or {}).get("parts")) or []
                        content = "".join(str(p.get("text") or "") for p in parts if isinstance(p, dict) and p.get("text") and not p.get("thought"))
                    rows = _parse_array(content)
                    break
                except Exception as exc:
                    last_exc = exc
                    continue
            if rows is None:
                log.debug("Gemini 新闻翻译熔断退回英文: %s", last_exc)
                self._unreadable(chunk, last_exc)
                self._down_until = time.monotonic() + 120.0
                return
            self._keep_rows(chunk, rows, 600)

    def _free_one(self, text: str) -> str:
        raw = (text or "").strip()
        if not raw or _mostly_zh(raw):
            return raw
        params = {"client": "gtx", "sl": "en", "tl": "zh-CN", "dt": "t", "q": raw[:400]}
        url = "https://translate.googleapis.com/translate_a/single"
        if self._client is not None and hasattr(self._client, "get"):
            response = self._client.get(url, params=params, timeout=6.0)
        else:
            with httpx.Client(timeout=6.0) as client:
                response = client.get(url, params=params)
        response.raise_for_status()
        data = response.json()
        if not isinstance(data, list) or not data or not isinstance(data[0], list):
            return ""
        return "".join(str(seg[0]) for seg in data[0] if isinstance(seg, list) and seg and seg[0]).strip()

    def _translate_free(self, items: list[NewsItem]) -> None:
        def _job(item: NewsItem) -> tuple[NewsItem, str, str]:
            try:
                title_zh = self._free_one(item.title)[:300]
                summary_zh = self._free_one(item.summary[:240])[:500] if item.summary else ""
                return item, title_zh, summary_zh
            except Exception:
                return item, "", ""

        with ThreadPoolExecutor(max_workers=4) as pool:
            results = list(pool.map(_job, items))
        for item, title_zh, summary_zh in results:
            self._keep(item, title_zh, summary_zh)

    def _translate(self, items: list[NewsItem]) -> None:
        if time.monotonic() < self._down_until:
            return
        key, base, model = llm_settings()
        for start in range(0, len(items), _BATCH):
            chunk = items[start : start + _BATCH]
            try:
                rows = self._ask(chunk, key=key, base=base, model=model)
            except AiBudgetSpent:
                raise
            except Exception as exc:
                log.exception("新闻翻译这一批失败")
                self._unreadable(chunk, exc)
                self._down_until = time.monotonic() + 120.0
                return
            self._keep_rows(chunk, rows, 800)

    def _ask(self, items: list[NewsItem], *, key: str, base: str, model: str) -> list:
        payload = []
        for index, item in enumerate(items):
            payload.append(
                {
                    "id": index,
                    "title": item.title[:300],
                    "summary": item.summary[:500],
                }
            )
        body = {
            "model": model,
            "temperature": 0,
            "messages": [
                {
                    "role": "system",
                    "content": "你只做英译中。不写买卖指令。只输出 JSON 数组。",
                },
                {
                    "role": "user",
                    "content": (
                        "把每条的 title 和 summary 译成简体中文。代码、数字、专有名词可以保留。"
                        "输出字段只有 id、title_zh、summary_zh。\n"
                        + json.dumps(payload, ensure_ascii=False)
                    ),
                },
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
        content = ""
        choices = data.get("choices") if isinstance(data, dict) else None
        if isinstance(choices, list) and choices and isinstance(choices[0], dict):
            message = choices[0].get("message")
            if isinstance(message, dict):
                content = str(message.get("content") or "")
        return _parse_array(content)
