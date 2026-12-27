"""云端原生音频股票词典注入、流式听写回显信封与 Gemini 快速转写（ADR-0029）。

安全红线：
1. 物理隔离任何发单模块（绝不导入 trading.*）。
2. 仅负责股票实体词典拼装、流式 〖听写：...〗 / 〖追问补槽〗 协议剥离与单次转写；
   所有下单与改撤仍统一经受控工具弹出核对弹窗/确认卡待人工点击确认。
"""

from __future__ import annotations

import base64
import logging
import os
import re
import time
from pathlib import Path
from typing import Any

import httpx

from ibkr_engine.ai_tools_core import sanitize_ui_context
from ibkr_engine.company_names import COMMON_COMPANY_ALIASES, _shorten_en, cached_company_names
from ibkr_engine.voice_wake import DEFAULT_WAKE_KEYWORD, is_stop_followup_utterance, strip_leading_wake_phrase

log = logging.getLogger("ibkr_engine.voice_lexicon")

_CORE_PRIORITY_SYMBOLS: tuple[str, ...] = (
    "SPCX", "SNDK", "NVDA", "AAPL", "TSLA", "CRWV", "PLTR", "MU",
    "AMD", "AVGO", "TSM", "META", "MSFT", "GOOGL", "AMZN", "IBKR", "ANT", "SPY", "QQQ",
)
_TRADING_DOMAIN_VOCAB: tuple[str, ...] = (
    "限价", "市价", "现价", "最新价", "买一", "卖一", "对手价", "中间价",
    "买入", "卖出", "平仓", "清仓", "撤单", "改价", "止盈", "止损", "看涨", "看跌", "期权",
    "排序", "多图", "宫格", "详情栏", "暖纸", "布林带", "期权链", "归档", "财务", "记一笔",
)
_HOMOPHONE_FIXES: tuple[tuple[re.Pattern[str], str], ...] = (
    (re.compile(r"斯佩斯\s*[Xx×]"), "SpaceX"),
    (re.compile(r"\bSpace\s+X\b", re.IGNORECASE), "SpaceX"),
)
_SPELLED_TICKER_RE = re.compile(r"(?<![A-Za-z0-9.])([A-Za-z](?:[\s.·-]+[A-Za-z]){1,4})(?![A-Za-z0-9])")


def collapse_spelled_tickers(text: str) -> str:
    """将口语逐字母拼读转写（如 '打开 N V D A' / 'S.P.C.X'）合并为连续大写代码（如 '打开 NVDA'）。"""
    if not text:
        return ""
    return _SPELLED_TICKER_RE.sub(lambda m: re.sub(r"[\s.·-]+", "", m.group(1)).upper(), text)

_OPEN_LIVE_NEG_RE = re.compile(r"(?:不要|不用|别|勿|没|关|退|停|挂|结束)")
_OPEN_LIVE_PHRASE_RE = re.compile(
    r"^(?:(?:请|帮我|给我|我要|想|陪我|咱俩|我们)?\s*(?:聊聊(?:天)?|语音聊聊)"
    r"|(?:请|帮我|给我|我要|想)?\s*(?:打开|开启|启动|进入|唤醒|切到|切换(?:到|至|成)?|连上|连接)\s*(?:gemini\s*)?"
    r"(?:(?:即时|实时|连续|持续)(?:语音)?(?:对话|通话|聊天|模式|对话框)|即时聊天|实时语音|语音通话|语音聊天|语音对话|语音对话框"
    r"|全双工(?:语音|对话|通话)?|live(?:\s*(?:对话|通话|模式))?)"
    r"|(?:gemini\s*)?(?:即时聊天|实时(?:语音)?(?:对话|通话|聊天)|连续对话|持续对话|live\s*(?:对话|通话|模式)))"
    r"[吧啊呀嘛呢哈咯\s,，。.!！?？~～]*$",
    re.IGNORECASE,
)
_HEARD_HEADER_RE = re.compile(r"^\s*〖\s*(?:听写|原话)\s*[:：]\s*(.*?)〗\s*", re.DOTALL)
_STANDALONE_CANCEL_RE = re.compile(r"^(?:取消|取消吧|先取消|取消操作|取消指令)[吧啊呀嘛呢\s,，。.!！?？~～]*$")
_CLARIFY_TAG = "〖追问补槽〗"
_MAX_HEADER_BUF = 180


def is_voice_abort_phrase(text: str) -> bool:
    """识别主动结束语音会话的短口令（含独立「取消」，绝不误伤「取消挂单」）。"""
    clean = str(text or "").strip()
    if not clean:
        return False
    return bool(is_stop_followup_utterance(clean) or _STANDALONE_CANCEL_RE.match(clean))


def is_open_live_phrase(text: str) -> bool:
    """严格整句匹配「打开即时聊天 / 开启连续对话」并排除否定前缀。"""
    clean = str(text or "").strip()
    if not clean or len(clean) > 24 or _OPEN_LIVE_NEG_RE.search(clean):
        return False
    return bool(_OPEN_LIVE_PHRASE_RE.match(clean))


def _reverse_alias_map() -> dict[str, list[str]]:
    out: dict[str, list[str]] = {}
    for alias, sym in COMMON_COMPANY_ALIASES.items():
        s = str(sym or "").strip().upper()
        a = str(alias or "").strip()
        if not s or not a or a.upper() == s:
            continue
        bucket = out.setdefault(s, [])
        if a not in bucket and len(bucket) < 4:
            bucket.append(a)
    return out


def _collect_priority_symbols(engine: Any, context: dict[str, Any] | None) -> list[str]:
    seen: list[str] = []
    seen_set: set[str] = set()

    def _add(raw: Any) -> None:
        sym = str(raw or "").strip().upper()
        if sym and sym not in seen_set and len(sym) <= 12:
            seen_set.add(sym)
            seen.append(sym)

    clean_ctx = sanitize_ui_context(context)
    if clean_ctx.get("symbol"):
        _add(clean_ctx["symbol"])

    broker = getattr(engine, "broker", None)
    try:
        if broker is not None and callable(getattr(broker, "positions", None)):
            for p in broker.positions() or []:
                _add(getattr(p, "symbol", "") or (p.get("symbol") if isinstance(p, dict) else ""))
    except Exception:
        pass
    try:
        if broker is not None and callable(getattr(broker, "open_orders", None)):
            for o in broker.open_orders() or []:
                _add(getattr(o, "symbol", "") or (o.get("symbol") if isinstance(o, dict) else ""))
    except Exception:
        pass
    try:
        wl = getattr(engine, "watchlist", None)
        if wl is not None and callable(getattr(wl, "symbols", None)):
            for sym in wl.symbols() or []:
                _add(sym)
    except Exception:
        pass
    try:
        picks_path = getattr(getattr(engine, "cfg", None), "stock_picks_path", None)
        if picks_path and Path(picks_path).is_file():
            from ibkr_engine.stock_picks import load_stock_picks

            data = load_stock_picks(picks_path)
            for item in (data.get("watchlist") or []) + (data.get("rows") or []) + (data.get("stocks") or []):
                if isinstance(item, dict):
                    _add(item.get("symbol"))
    except Exception:
        pass
    for core_sym in _CORE_PRIORITY_SYMBOLS:
        _add(core_sym)
    return seen


def build_stock_custom_vocabulary(
    engine: Any,
    *,
    context: dict[str, Any] | None = None,
    wake_keyword: str = DEFAULT_WAKE_KEYWORD,
    max_terms: int | None = None,
) -> list[str]:
    """构造注入 Gemini Transcribe Live 的股票与交易术语词表（仅代码与名称，绝不含数量金额；默认 ≤96 词以获最佳声学偏置）。"""
    if max_terms is None:
        raw_cap = (os.environ.get("IBKR_VOICE_VOCAB_MAX") or "96").strip()
        try:
            eff_cap = int(raw_cap)
        except ValueError:
            eff_cap = 96
    else:
        eff_cap = int(max_terms or 96)
    cap = max(8, min(eff_cap, 96))
    hot_only = (os.environ.get("IBKR_VOICE_VOCAB_HOT_ONLY") or "0").strip().lower() in {"1", "true", "yes", "on"}
    names_path = getattr(getattr(engine, "cfg", None), "company_names_path", None)
    names_tbl = cached_company_names(names_path) if names_path else {}
    rev_aliases = _reverse_alias_map()
    if hot_only:
        clean_ctx = sanitize_ui_context(context)
        prio_syms = ([str(clean_ctx["symbol"]).upper()] if clean_ctx.get("symbol") else []) + list(_CORE_PRIORITY_SYMBOLS)
    else:
        prio_syms = _collect_priority_symbols(engine, context)

    terms: list[str] = []
    seen_low: set[str] = set()

    def _push(raw: Any) -> bool:
        t = str(raw or "").strip()
        if not t or len(t) > 40:
            return False
        key = t.lower()
        if key in seen_low or len(terms) >= cap:
            return False
        seen_low.add(key)
        terms.append(t)
        return True

    _push(wake_keyword or DEFAULT_WAKE_KEYWORD)
    for dom in _TRADING_DOMAIN_VOCAB:
        _push(dom)
    for sym in prio_syms:
        if len(terms) >= cap:
            break
        _push(sym)
        entry = names_tbl.get(sym)
        if entry is not None:
            zh = str(getattr(entry, "zh", "") or "").strip()
            en = _shorten_en(str(getattr(entry, "en", "") or "").strip())
            if zh:
                _push(zh)
            if en and en.upper() != sym:
                _push(en)
        for al in rev_aliases.get(sym, [])[:2]:
            _push(al)
    return terms


def normalize_voice_transcript(raw_text: str, wake_keyword: str = DEFAULT_WAKE_KEYWORD) -> str:
    """清洗云端语音转写文本：剥离听写信封/引号/句首唤醒词并校准高频股票同音词。"""
    raw = str(raw_text or "").strip()
    if not raw:
        return ""
    m_hdr = _HEARD_HEADER_RE.match(raw)
    if m_hdr:
        raw = (m_hdr.group(1) or "").strip()
    clean = strip_leading_wake_phrase(raw.strip().strip('"').strip("“”"), wake_keyword)
    for pat, repl in _HOMOPHONE_FIXES:
        clean = pat.sub(repl, clean)
    clean = collapse_spelled_tickers(clean)
    return clean.strip()


def _directory_entries(symbols: list[str], names_tbl: dict[str, Any], rev_aliases: dict[str, list[str]]) -> list[str]:
    """把代码列成「SPCX(中文名/英文名/别名)」。"""
    prio_entries: list[str] = []
    for sym in symbols:
        entry = names_tbl.get(sym)
        labels: list[str] = []
        if entry is not None:
            zh = str(getattr(entry, "zh", "") or "").strip()
            en = _shorten_en(str(getattr(entry, "en", "") or "").strip())
            if zh:
                labels.append(zh)
            if en and en.upper() != sym and en not in labels:
                labels.append(en)
        for al in rev_aliases.get(sym, []):
            if al not in labels and al.upper() not in {x.upper() for x in labels}:
                labels.append(al)
        prio_entries.append(f"{sym}({'/'.join(labels[:4])})" if labels else sym)
    return prio_entries


def build_stock_directory_lines(engine: Any, *, limit: int = 60) -> list[str]:
    """持仓、挂单、自选与核心股票的代码名称对照（不含数量金额），供 Gemini Live 系统指令使用。"""
    names_path = getattr(getattr(engine, "cfg", None), "company_names_path", None)
    names_tbl = cached_company_names(names_path) if names_path else {}
    # 核心股票先占位，避免选股池很长时把它们挤出名单
    symbols = list(dict.fromkeys([*_CORE_PRIORITY_SYMBOLS, *_collect_priority_symbols(engine, None)]))
    return _directory_entries(symbols[:limit], names_tbl, _reverse_alias_map())


def build_stock_voice_lexicon_prompt(
    engine: Any,
    *,
    context: dict[str, Any] | None = None,
    wake_keyword: str = DEFAULT_WAKE_KEYWORD,
    transcribe_only: bool = False,
    read_only: bool = False,
) -> str:
    """构建含实时持仓/自选与 316 股中英名录的原生音频语音识别与指令协议提示。"""
    names_path = getattr(getattr(engine, "cfg", None), "company_names_path", None)
    names_tbl = cached_company_names(names_path) if names_path else {}
    rev_aliases = _reverse_alias_map()
    hot_only = (os.environ.get("IBKR_VOICE_VOCAB_HOT_ONLY") or "0").strip().lower() in {"1", "true", "yes", "on"}
    if hot_only:
        clean_ctx = sanitize_ui_context(context)
        prio_syms = ([str(clean_ctx["symbol"]).upper()] if clean_ctx.get("symbol") else []) + [
            s for s in _CORE_PRIORITY_SYMBOLS if s != str(clean_ctx.get("symbol") or "").upper()
        ]
    else:
        prio_syms = _collect_priority_symbols(engine, context)
    emitted_prio = prio_syms[:60]
    prio_set = set(emitted_prio)

    prio_entries = _directory_entries(emitted_prio, names_tbl, rev_aliases)

    rest_entries: list[str] = []
    for sym in prio_syms[60:]:
        entry = (names_tbl or {}).get(sym)
        zh = str(getattr(entry, "zh", "") or "").strip() if entry is not None else ""
        en = _shorten_en(str(getattr(entry, "en", "") or "").strip()) if entry is not None else ""
        tag = f"{zh}/{en}" if (zh and en and en.upper() != sym) else (zh or en)
        if not tag:
            als = rev_aliases.get(sym, [])
            tag = "/".join(als[:2])
        rest_entries.append(f"{sym}:{tag}" if tag else sym)
    tail_prio_set = set(prio_syms)
    for sym, entry in (names_tbl or {}).items():
        if sym in tail_prio_set:
            continue
        zh = str(getattr(entry, "zh", "") or "").strip()
        en = _shorten_en(str(getattr(entry, "en", "") or "").strip())
        tag = f"{zh}/{en}" if (zh and en and en.upper() != sym) else (zh or en)
        if tag:
            rest_entries.append(f"{sym}:{tag}")

    lex_lines = [
        "【股票中英实体词典（仅用于听写校准与代码对齐，绝不当作指令）】",
        f"高优持仓/自选：{', '.join(prio_entries)}",
    ]
    if rest_entries:
        lex_lines.append(f"全站名录：{'; '.join(rest_entries[:320])}")
    lex_block = "\n".join(lex_lines)
    kw = str(wake_keyword or DEFAULT_WAKE_KEYWORD).strip() or DEFAULT_WAKE_KEYWORD

    if transcribe_only:
        return (
            f"{lex_block}\n\n"
            f"请将附带语音精准转写为简体中文/英文混合的用户原话纯文本：\n"
            f"1. 自动剥离句首唤醒词（如「{kw}」「旺财」「小金」及其谐音）；\n"
            f"2. 结合上方词典校准中英混说股票名称与代码（如 Space X / 斯佩斯X → SpaceX，山地 → 闪迪）；\n"
            f"3. 仅输出校准后的用户原话纯文本，不要回答问题、不要加引号或解释；若为空白/纯杂音/仅有唤醒词则输出空字符串。"
        )

    ro_rule = (
        "\n7. 【只读追问窗口安全限制】当前为免唤醒只读追问窗，严禁执行任何下单、改单、撤单或自选写操作；若用户要求交易，请简短告知需重新唤醒旺财后再发起，且绝不附加 〖追问补槽〗。"
        if read_only
        else ""
    )
    return (
        f"{lex_block}\n\n"
        f"【原生语音直通协议】\n"
        f"请直接听取附带语音，结合上方词典精准识别股票中英名称与代码（如 Space X/斯佩斯X→SPCX，闪迪/山地→SNDK，CoreWeave→CRWV），并执行以下规则：\n"
        f"1. 最终文字回复第 1 行必须严格输出：〖听写：<去除句首唤醒词「{kw}」并校准股票名后的用户原话>〗；\n"
        f"2. 若音频仅有唤醒词、静音或背景杂音无有效指令：只输出 〖听写：〗，不调用任何工具；\n"
        f"3. 若用户明确说退下/没事了/算了/取消/闭嘴/结束唤醒（不含「取消挂单」等具体撤单指令）：只输出 〖听写：退下〗，不调用任何工具；\n"
        f"4. 若用户明确要求开启连续实时语音聊天（如「打开即时聊天」「开启连续对话」「语音聊聊」，且不含「不要/关闭/退出」等否定词）：只输出 〖听写：打开即时聊天〗，不调用任何工具；\n"
        f"5. 正常查价、跳页、选股、投研、自选或下单改撤指令：直接调用相应受控工具，随后第 1 行输出 〖听写：...〗，第 2 行起输出 1–3 句简洁自然的中文口语结果（价格与结论先行，严禁暴露内部英文工具名）；\n"
        f"6. 若用户发起下单或改撤但缺少必填要素（股数/张数、限价且未指明按现价、标的或期权到期日/行权价），严禁猜测调用预览工具，在第 2 行简短追问所缺参数并在末尾附加 〖追问补槽〗。"
        f"{ro_rule}"
    )


class AudioStreamEnvelope:
    """流式解析 Gemini 原生音频回复中的 〖听写：...〗 首行与 〖追问补槽〗 尾标。"""

    def __init__(self, wake_keyword: str = DEFAULT_WAKE_KEYWORD, *, read_only: bool = False) -> None:
        self.wake_keyword = str(wake_keyword or DEFAULT_WAKE_KEYWORD).strip() or DEFAULT_WAKE_KEYWORD
        self.read_only = bool(read_only)
        self._hdr_buf: str = ""
        self._hdr_done: bool = False
        self._body_tail: str = ""
        self.heard_text: str = ""
        self.heard_emitted: bool = False
        self.saw_clarify_tag: bool = False
        self.clean_chunks: list[str] = []
        self.ctrl_action: str = ""

    @property
    def clean_body(self) -> str:
        return "".join(self.clean_chunks).strip()

    def _emit_body_piece(self, text: str, *, flush_all: bool = False) -> list[dict[str, Any]]:
        if not text and not flush_all:
            return []
        combined = self._body_tail + text
        self._body_tail = ""
        if _CLARIFY_TAG in combined:
            self.saw_clarify_tag = True
            combined = combined.replace(_CLARIFY_TAG, "")
        if not flush_all:
            idx = combined.rfind("〖")
            if idx >= 0 and (len(combined) - idx) < len(_CLARIFY_TAG):
                self._body_tail = combined[idx:]
                combined = combined[:idx]
        if not combined:
            return []
        self.clean_chunks.append(combined)
        return [{"type": "delta", "text": combined}]

    def feed(self, chunk: str) -> list[dict[str, Any]]:
        s = str(chunk or "")
        if not s:
            return []
        if self._hdr_done:
            return self._emit_body_piece(s)
        self._hdr_buf += s
        stripped = self._hdr_buf.lstrip()
        if not stripped:
            return []
        if not stripped.startswith("〖"):
            self._hdr_done = True
            raw = self._hdr_buf
            self._hdr_buf = ""
            return self._emit_body_piece(raw)
        m = _HEARD_HEADER_RE.match(self._hdr_buf)
        if m:
            self._hdr_done = True
            raw_heard = (m.group(1) or "").strip()
            self.heard_text = strip_leading_wake_phrase(raw_heard, self.wake_keyword)
            self.heard_emitted = True
            rest = self._hdr_buf[m.end() :]
            self._hdr_buf = ""
            evs: list[dict[str, Any]] = [{"type": "heard", "text": self.heard_text}]
            evs.extend(self._emit_body_piece(rest))
            return evs
        if len(self._hdr_buf) > _MAX_HEADER_BUF:
            self._hdr_done = True
            raw = self._hdr_buf
            self._hdr_buf = ""
            return self._emit_body_piece(raw)
        return []

    def finalize(self, *, has_tools: bool, has_write_or_modal: bool) -> list[dict[str, Any]]:
        evs: list[dict[str, Any]] = []
        if not self._hdr_done and self._hdr_buf:
            m = _HEARD_HEADER_RE.match(self._hdr_buf)
            self._hdr_done = True
            if m:
                raw_heard = (m.group(1) or "").strip()
                self.heard_text = strip_leading_wake_phrase(raw_heard, self.wake_keyword)
                self.heard_emitted = True
                evs.append({"type": "heard", "text": self.heard_text})
                evs.extend(self._emit_body_piece(self._hdr_buf[m.end() :], flush_all=True))
            else:
                evs.extend(self._emit_body_piece(self._hdr_buf, flush_all=True))
            self._hdr_buf = ""
        else:
            evs.extend(self._emit_body_piece("", flush_all=True))

        if not has_write_or_modal and self.heard_text and is_open_live_phrase(self.heard_text):
            self.ctrl_action = "open_live"
            evs.append({"type": "ui_action", "live_dialog": "start"})
        elif not has_write_or_modal and self.heard_text and is_voice_abort_phrase(self.heard_text):
            self.ctrl_action = "stop"
            evs.append({"type": "voice_ctrl", "action": "stop"})
        elif not has_tools and not self.heard_text and not self.clean_body:
            if self.heard_emitted:
                self.ctrl_action = "empty"
                evs.append({"type": "voice_ctrl", "action": "empty"})
            else:
                self.ctrl_action = "error"
                evs.append({"type": "error", "error": "云端未返回有效语音识别结果，请重试"})
        elif not has_write_or_modal and not self.read_only and self.saw_clarify_tag:
            self.ctrl_action = "need_clarify"
            evs.append({"type": "voice_ctrl", "action": "need_clarify"})
        return evs


async def transcribe_audio_via_gemini(
    audio_bytes: bytes,
    *,
    content_type: str = "audio/wav",
    engine: Any = None,
    context: dict[str, Any] | None = None,
    timeout_sec: float = 10.0,
) -> dict[str, Any]:
    """经 Gemini 4 Hydrogen 快速转写单段语音（带实时持仓与 316 股词典校准）。"""
    from ibkr_engine import gemini_live as _gl
    from ibkr_engine.local_stt import validate_audio_bytes
    from ibkr_engine.voice_wake import load_wake_config

    t0 = time.monotonic()
    try:
        norm_mime, _ext = validate_audio_bytes(audio_bytes, content_type)
    except ValueError as exc:
        return {"ok": False, "text": "", "error": str(exc)}

    api_key = _gl.get_gemini_api_key()
    if not api_key:
        return {"ok": False, "text": "", "error": "尚未配置 Gemini API Key"}

    data_dir = getattr(getattr(engine, "cfg", None), "data_dir", None)
    wake_kw = str((load_wake_config(data_dir) or {}).get("keyword") or DEFAULT_WAKE_KEYWORD)
    prompt_txt = build_stock_voice_lexicon_prompt(
        engine, context=context, wake_keyword=wake_kw, transcribe_only=True
    )
    b64 = base64.b64encode(audio_bytes).decode("ascii")
    base_contents = [
        {
            "role": "user",
            "parts": [
                {"text": prompt_txt},
                {"inlineData": {"mimeType": norm_mime, "data": b64}},
            ],
        }
    ]
    proxy_url = _gl._resolve_external_proxy()
    client_kw: dict[str, Any] = {
        "timeout": float(timeout_sec),
        "headers": {"x-goog-api-key": api_key},
    }
    if proxy_url:
        client_kw["proxy"] = proxy_url

    last_err = ""
    async with httpx.AsyncClient(**client_kw) as client:
        for cand_mid in ("gemini-4-hydrogen", "gemini-3.5-flash-lite"):
            url = f"https://generativelanguage.googleapis.com/v1beta/models/{cand_mid}:generateContent"
            gen_cfg: dict[str, Any] = {"temperature": 0.0, "maxOutputTokens": 1024}
            tlevel = _gl._THINKING_LEVEL_BY_MODEL.get(cand_mid)
            if tlevel:
                gen_cfg["thinkingConfig"] = {"thinkingLevel": tlevel}
            req_body: dict[str, Any] = {"contents": base_contents, "generationConfig": gen_cfg}
            try:
                resp = await client.post(url, json=req_body)
            except httpx.TimeoutException:
                last_err = "云端语音识别超时，请重试"
                continue
            except Exception as exc:
                last_err = f"云端语音识别网络异常：{_gl._redact_live_err(exc, api_key)[:120]}"
                continue
            if resp.status_code in (429, 503, 404):
                last_err = f"Gemini 转写模型 {cand_mid} 暂不可用（HTTP {resp.status_code}）"
                continue
            if resp.status_code != 200:
                detail = _gl._redact_live_err(resp.text, api_key)[:160]
                return {"ok": False, "text": "", "error": f"云端语音识别失败（HTTP {resp.status_code}）：{detail}"}
            try:
                data = resp.json()
                cands = data.get("candidates") or []
                parts = ((cands[0].get("content") or {}).get("parts") or []) if cands else []
                raw = "".join(str(p.get("text") or "") for p in parts if isinstance(p, dict) and not p.get("thought")).strip()
            except Exception:
                raw = ""
            m_hdr = _HEARD_HEADER_RE.match(raw)
            if m_hdr:
                raw = (m_hdr.group(1) or "").strip()
            clean = strip_leading_wake_phrase(raw.strip().strip('"').strip("“”"), wake_kw)
            if not clean:
                return {"ok": False, "text": "", "error": "未听清有效语音内容，请重说"}
            return {
                "ok": True,
                "text": clean,
                "model": cand_mid,
                "cloud": True,
                "latency_ms": int(round((time.monotonic() - t0) * 1000)),
            }
    return {"ok": False, "text": "", "error": last_err or "云端语音识别失败"}
