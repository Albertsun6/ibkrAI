"""读取选股 JSON，整理成面板能直接画的结构。

只读本地文件，不连 IB Gateway。文件缺失或坏掉时返回错误说明，不抛异常。
"""

from __future__ import annotations

import copy
import json
import re
from pathlib import Path
from typing import Any

from ibkr_engine import features
from ibkr_engine.personal import DEFAULTS_DIR

_PICKS_CACHE: dict[str, tuple[int, int, dict[str, Any]]] = {}

_OPEN_TO_CLOSE = {"（": "）", "(": ")"}
_LATIN = re.compile(r"[A-Za-z]")
_CJK = re.compile(r"[\u4e00-\u9fff]")

# #50：30 只 = AI 产业链 15 只 + 分散底仓 15 只（科技/金融/医疗/消费/能源/工业 + 基本面）。
# 峰哥自选分组接在后面：银行、黄金、AI 电力基建。这三组不占那 30 只。
BUCKET_ORDER = (
    "AI 产业链",
    "科技",
    "金融",
    "医疗",
    "消费",
    "能源",
    "银行",
    "工业",
    "基本面",
    "黄金",
    "AI 电力基建",
)
AI_BUCKET = "AI 产业链"


def bucket_label(bucket: str, ai_segment: str) -> str:
    """「板块」格显示：AI 产业链的写成「AI·环节」（如「AI·存储」，峰哥 2026-10-04 20:58 定），其余原样。"""
    if bucket == AI_BUCKET and ai_segment:
        return f"AI·{ai_segment}"
    return bucket


def load_stock_picks(path: Path) -> dict[str, Any]:
    """读选股文件（按 mtime_ns + size 缓存，返回深拷贝防调用方原地写列污染缓存）。失败时 ok=False，error 给人看。"""
    p = Path(path)
    if not features.on("picks"):
        p = DEFAULTS_DIR / "stock_picks.json"  # 选股关着：当成没有名单，使用者自己的文件不碰
    key = str(p)
    try:
        st = p.stat()
    except FileNotFoundError:
        return _fail(f"选股数据文件不存在：{p}")
    except OSError as exc:
        return _fail(f"选股数据文件读不了：{exc}")
    cached = _PICKS_CACHE.get(key)
    if cached is not None and cached[0] == st.st_mtime_ns and cached[1] == st.st_size:
        return copy.deepcopy(cached[2])
    try:
        raw_text = p.read_text(encoding="utf-8")
    except OSError as exc:
        return _fail(f"选股数据文件读不了：{exc}")
    try:
        raw = json.loads(raw_text)
    except json.JSONDecodeError as exc:
        return _fail(f"选股数据无法解析：{exc.msg}")
    if not isinstance(raw, dict):
        return _fail("选股数据格式不对：顶层必须是对象")
    stocks = raw.get("stocks")
    if not isinstance(stocks, list):
        return _fail("选股数据格式不对：缺少 stocks 列表")
    rows = []
    for item in stocks:
        if isinstance(item, dict):
            rows.append(_row(item))
    grouped = _group(rows)
    # 峰哥关注（#50）：顶层 watchlist，不在 stocks 里，不占 30 个名额；旧文件没有就是空。
    watch_raw = raw.get("watchlist")
    watchlist = [_watch_row(item) for item in watch_raw if isinstance(item, dict)] if isinstance(watch_raw, list) else []
    parsed = {
        "ok": True,
        "error": "",
        "title": "选股",
        "data_title": _text(raw.get("title")) or "选股",
        "generated_at": _text(raw.get("generated_at")),
        "data_as_of": _text(raw.get("data_as_of")),
        "universe": _text(raw.get("universe")),
        "method_summary": _str_list(raw.get("method_summary")),
        "provisional": _str_list(raw.get("provisional")),
        "notes": _str_list(raw.get("notes")),
        "groups": grouped,
        "rows": [row for group in grouped for row in group["rows"]],
        "count": len(rows),
        "spread_status": _text(raw.get("spread_status")),
        "watchlist": watchlist,
        "watch_count": len(watchlist),
    }
    _PICKS_CACHE[key] = (st.st_mtime_ns, st.st_size, parsed)
    return copy.deepcopy(parsed)


def format_adv_usd(value: Any) -> str:
    """美元成交额写成「亿美元」。"""
    number = _float(value)
    if number is None:
        return "—"
    yi = number / 100_000_000
    if abs(yi) >= 100:
        return f"{yi:.0f} 亿美元"
    if abs(yi) >= 10:
        return f"{yi:.1f} 亿美元"
    return f"{yi:.2f} 亿美元"


def format_share_volume(value: Any) -> str:
    number = _float(value)
    if number is None:
        return "—"
    if abs(number) >= 100_000_000:
        return f"{number / 100_000_000:.2f} 亿股"
    if abs(number) >= 10_000:
        return f"{number / 10_000:.0f} 万股"
    return f"{number:.0f} 股"


def format_spread_pct(value: Any) -> str:
    """0.012 表示 0.012%，不再乘 100。"""
    number = _float(value)
    if number is None:
        return "—"
    return f"{number:.3f}%"


def score_view(value: Any) -> dict[str, Any]:
    number = _float(value)
    if number is None:
        return {"text": "—", "css": "", "warn": ""}
    text = str(int(number)) if number == int(number) else f"{number:g}"
    if number >= 8:
        return {"text": text, "css": "score-high", "warn": ""}
    if number <= 5:
        return {"text": text, "css": "score-low", "warn": "不符合规则"}
    return {"text": text, "css": "", "warn": ""}


def _fail(message: str) -> dict[str, Any]:
    return {
        "ok": False,
        "error": message,
        "title": "选股",
        "data_title": "选股",
        "generated_at": "",
        "data_as_of": "",
        "universe": "",
        "method_summary": [],
        "provisional": [],
        "notes": [],
        "groups": [],
        "rows": [],
        "count": 0,
        "spread_status": "",
        "watchlist": [],
        "watch_count": 0,
    }


def company_label(name: str, name_zh: str) -> str:
    """英文名加一次中文名。名字里已经写了「（中文）」就不再接一遍。"""
    name = (name or "").strip()
    name_zh = (name_zh or "").strip()
    if not name and not name_zh:
        return ""
    if not name_zh:
        return name
    if not name:
        return name_zh
    for piece in (f"（{name_zh}）", f"({name_zh})", f" · {name_zh}"):
        if piece in name:
            return name
    return f"{name}（{name_zh}）"


def plain_english(text: str) -> str:
    """从 name / ceo 里取出英文，给选股表的英文列。

    括号里带汉字的整段去掉，嵌套也算（「开市客（好市多）」）。
    括号里没有汉字的留下，例如 (SpaceX)、(Class A)、(Andrew M. O'Brien)。
    「联席 CEO：Ted Sarandos」这种冒号前是中文职务、后面是拉丁字母名字的，只留名字。
    去掉之后如果不再有拉丁字母，返回空串（英文列显示「—」，不把中文填进英文列）。
    headquarters 已经是纯英文，不用走这个函数。
    """
    raw = (text or "").strip()
    if not raw:
        return ""
    cleaned = _drop_cjk_role_prefix(_strip_cjk_parens(raw))
    cleaned = re.sub(r"\s{2,}", " ", cleaned).strip()
    cleaned = cleaned.strip("：:").strip()
    if not _LATIN.search(cleaned):
        return ""
    return cleaned


def _strip_cjk_parens(text: str) -> str:
    out: list[str] = []
    i = 0
    n = len(text)
    while i < n:
        close = _OPEN_TO_CLOSE.get(text[i])
        if close is None:
            out.append(text[i])
            i += 1
            continue
        end = _match_paren(text, i, text[i], close)
        if end < 0:
            out.append(text[i])
            i += 1
            continue
        inner = text[i + 1 : end]
        if _CJK.search(inner):
            i = end + 1
            continue
        out.append(text[i : end + 1])
        i = end + 1
    return "".join(out)


def _match_paren(text: str, start: int, open_ch: str, close_ch: str) -> int:
    depth = 0
    for i in range(start, len(text)):
        if text[i] == open_ch:
            depth += 1
        elif text[i] == close_ch:
            depth -= 1
            if depth == 0:
                return i
    return -1


def _drop_cjk_role_prefix(text: str) -> str:
    """冒号前含汉字时，英文列只留冒号后面的拉丁字母名字。

    「联席 CEO：Ted Sarandos」留名字。「联席 CEO：泰德·萨兰多斯」右边没有拉丁字母，
    英文列留空，中文整段仍在 ceo_zh。
    """
    for sep in ("：", ":"):
        if sep not in text:
            continue
        left, right = text.split(sep, 1)
        if _CJK.search(left):
            return right.strip() if _LATIN.search(right) else ""
    return text


def bilingual_label(zh: str, en: str) -> str:
    """中文在前、英文原文放括号里：「美国加州库比蒂诺（Cupertino, California, USA）」。

    英文原文里已带的中文括注（如「Jensen Huang（黄仁勋）」）中文已写在前面，就不再重复。
    只有一种语言时原样返回；都没有返回空串（页面显示「—」，不编造）。
    """
    zh = (zh or "").strip()
    en = (en or "").strip()
    if zh and en:
        for left, right in (("（", "）"), ("(", ")")):
            start = en.find(left)
            while start >= 0:
                end = en.find(right, start + 1)
                if end < 0:
                    break
                inner = en[start + 1 : end].strip()
                if inner and inner in zh:
                    en = (en[:start] + en[end + 1 :]).strip()
                    start = en.find(left)
                else:
                    start = en.find(left, end + 1)
        if not en or en == zh:
            return zh
        return f"{zh}（{en}）"
    return zh or en


def _row(item: dict[str, Any]) -> dict[str, Any]:
    name = _text(item.get("name"))
    name_zh = item.get("name_zh")
    name_zh_text = _text(name_zh) if name_zh not in (None, "") else ""
    ceo = _text(item.get("ceo"))
    sources = [url for url in _str_list(item.get("sources")) if url.startswith(("http://", "https://"))]
    score = score_view(item.get("liquidity_score"))
    return {
        "rank": item.get("rank"),
        "symbol": _text(item.get("symbol")),
        "name": name,
        "name_zh": name_zh_text,
        "name_en": plain_english(name),
        "display_name": company_label(name, name_zh_text),
        "headquarters": _text(item.get("headquarters")),
        "headquarters_zh": _text(item.get("headquarters_zh")),
        "headquarters_label": bilingual_label(_text(item.get("headquarters_zh")), _text(item.get("headquarters"))),
        "ceo": ceo,
        "ceo_zh": _text(item.get("ceo_zh")),
        "ceo_en": plain_english(ceo),
        "ceo_label": bilingual_label(_text(item.get("ceo_zh")), ceo),
        "sector": _text(item.get("sector")),
        "industry": _text(item.get("industry")),
        # group 是分组用的原始名额（如「AI 产业链」）；bucket 是「板块」格显示的文字（如「AI·存储」）。
        "group": _text(item.get("bucket")) or "未分组",
        "bucket": bucket_label(_text(item.get("bucket")), _text(item.get("ai_segment"))) or "未分组",
        "ai_segment": _text(item.get("ai_segment")),
        "must_include": item.get("must_include") is True,
        "score_text": score["text"],
        "score_css": score["css"],
        "score_warn": score["warn"],
        "liquidity_score_num": _float(item.get("liquidity_score")),
        "adv_usd_num": _float(item.get("adv_usd")),
        "avg_volume_num": _float(item.get("avg_volume")),
        "spread_pct_num": _float(item.get("spread_pct")),
        "adv_usd": format_adv_usd(item.get("adv_usd")),
        "avg_volume": format_share_volume(item.get("avg_volume")),
        "spread_pct": format_spread_pct(item.get("spread_pct")),
        "spread_source": _text(item.get("spread_source")),
        "reason": _text(item.get("reason")),
        "sources": sources,
    }


def _watch_row(item: dict[str, Any]) -> dict[str, Any]:
    """关注栏一行：字段和主表一样，多「关注理由」和「是否已在 30 只里」。"""
    row = _row(item)
    row["watch_note"] = _text(item.get("watch_note"))
    row["in_main_list"] = _text(item.get("in_main_list"))
    return row


def _group(rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    buckets: dict[str, list[dict[str, Any]]] = {}
    for row in rows:
        buckets.setdefault(row["group"], []).append(row)
    ordered = []
    seen = set()
    for name in BUCKET_ORDER:
        if name in buckets:
            ordered.append({"bucket": name, "rows": _sorted(buckets[name])})
            seen.add(name)
    for name in buckets:
        if name not in seen:
            ordered.append({"bucket": name, "rows": _sorted(buckets[name])})
    return ordered


def _sorted(rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    def key(row: dict[str, Any]):
        rank = row.get("rank")
        try:
            return (0, int(rank))
        except (TypeError, ValueError):
            return (1, 0)

    return sorted(rows, key=key)


def _text(value: Any) -> str:
    if value is None:
        return ""
    return str(value).strip()


def _str_list(value: Any) -> list[str]:
    if not isinstance(value, list):
        return []
    out = []
    for item in value:
        text = _text(item)
        if text:
            out.append(text)
    return out


def _float(value: Any) -> float | None:
    if value is None or value == "":
        return None
    try:
        return float(value)
    except (TypeError, ValueError):
        return None
