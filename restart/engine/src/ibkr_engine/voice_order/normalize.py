"""中文口语数字、金额、期权方向与日期规范化。"""

from __future__ import annotations

import re
from datetime import date, datetime, timezone

_CN_DIGITS = {
    "零": 0,
    "〇": 0,
    "一": 1,
    "二": 2,
    "两": 2,
    "俩": 2,
    "三": 3,
    "四": 4,
    "五": 5,
    "六": 6,
    "七": 7,
    "八": 8,
    "九": 9,
}
_CN_UNITS = {"十": 10, "百": 100, "千": 1000, "万": 10000}

_CN_NUM_TOKEN = re.compile(r"[零〇一二两俩三四五六七八九十百千万]+(?:(?:点|块)[零〇一二两三四五六七八九]+(?:毛|角)?)?")
_PCT_PREFIX = re.compile(r"百分之\s*([零〇一二两俩三四五六七八九十百千万点0-9.]+)")
_PCT_DIAN = re.compile(r"([0-9]+(?:\.[0-9]+)?)\s*个点")
_FULL_DATE = re.compile(r"(20\d{2})\s*[年\-/\.]\s*(\d{1,2})\s*[月\-/\.]\s*(\d{1,2})\s*[日号]?")
_MD_DATE = re.compile(r"(?<!\d)(\d{1,2})\s*月\s*(\d{1,2})\s*[日号]")
_COMPACT6_DATE = re.compile(r"(?<!\d)(\d{2})(0[1-9]|1[0-2])([0-2]\d|3[01])(?!\d)")
_COMPACT8_DATE = re.compile(r"(?<!\d)(20\d{2})(0[1-9]|1[0-2])([0-2]\d|3[01])(?!\d)")


def cn_int(text: str) -> int | None:
    if not text:
        return None
    if all(ch in _CN_DIGITS for ch in text):
        val = 0
        for ch in text:
            val = val * 10 + _CN_DIGITS[ch]
        return val
    total = 0
    section = 0
    num = 0
    for ch in text:
        if ch in _CN_DIGITS:
            num = _CN_DIGITS[ch]
        elif ch in _CN_UNITS:
            unit = _CN_UNITS[ch]
            if unit == 10000:
                section = (section + num) * unit
                total += section
                section = 0
                num = 0
            else:
                if num == 0 and unit == 10 and section == 0:
                    num = 1
                section += num * unit
                num = 0
        else:
            return None
    return total + section + num


def cn_number_to_str(token: str) -> str:
    if "块" in token:
        left, right = token.split("块", 1)
        iv = cn_int(left)
        if iv is None:
            return token
        if not right:
            return f"{iv}块"
        frac = "".join(str(_CN_DIGITS[c]) for c in right if c in _CN_DIGITS)
        return f"{iv}.{frac}块" if frac else f"{iv}块"
    if "点" in token:
        left, right = token.split("点", 1)
        iv = cn_int(left)
        if iv is None:
            return token
        frac = "".join(str(_CN_DIGITS[c]) for c in right if c in _CN_DIGITS)
        return f"{iv}.{frac}" if frac else str(iv)
    iv = cn_int(token)
    return str(iv) if iv is not None else token


def normalize_spoken_text(raw: str) -> str:
    """把中文口语数字、百分比和常见符号统一成可解析文本。"""
    text = (raw or "").strip()
    if not text:
        return ""
    text = text.replace("％", "%").replace("，", ",").replace("。", " ").replace("：", ":")

    def _pct_repl(match: re.Match[str]) -> str:
        inner = match.group(1)
        if re.fullmatch(r"[0-9]+(?:\.[0-9]+)?", inner):
            return f"{inner}%"
        return f"{cn_number_to_str(inner)}%"

    text = _PCT_PREFIX.sub(_pct_repl, text)

    def _repl(match: re.Match[str]) -> str:
        return cn_number_to_str(match.group(0))

    text = _CN_NUM_TOKEN.sub(_repl, text)
    text = _PCT_DIAN.sub(lambda m: f"{m.group(1)}%", text)
    return re.sub(r"\s+", " ", text).strip()


def extract_expiry(text: str, *, now: datetime | None = None) -> str:
    """从规范化文本里提取期权到期日 YYYYMMDD。缺年份时取最近未来年份。"""
    ref_day = (now or datetime.now(timezone.utc)).date()
    m8 = _COMPACT8_DATE.search(text)
    if m8:
        return f"{m8.group(1)}{m8.group(2)}{m8.group(3)}"
    mf = _FULL_DATE.search(text)
    if mf:
        return f"{int(mf.group(1)):04d}{int(mf.group(2)):02d}{int(mf.group(3)):02d}"
    mmd = _MD_DATE.search(text)
    if mmd:
        month = int(mmd.group(1))
        day = int(mmd.group(2))
        if 1 <= month <= 12 and 1 <= day <= 31:
            year = ref_day.year
            try:
                cand = date(year, month, day)
            except ValueError:
                return ""
            if cand < ref_day:
                year += 1
            return f"{year:04d}{month:02d}{day:02d}"
    m6 = _COMPACT6_DATE.search(text)
    if m6:
        return f"20{m6.group(1)}{m6.group(2)}{m6.group(3)}"
    return ""
