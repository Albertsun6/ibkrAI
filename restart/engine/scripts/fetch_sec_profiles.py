#!/usr/bin/env python3
"""从 SEC EDGAR 免费公开数据刷新 config/company_profiles.json（详情页「公司概况」用）。

只读公开网页，不碰 IB、不碰下单。SEC 要求请求带能联系到人的 User-Agent：
    SEC_USER_AGENT="你的名字 you@example.com" python scripts/fetch_sec_profiles.py [代码 ...]
不给代码就取个人目录（没有则 config/）stock_picks.json 里的全部股票。SEC 限每秒 10 次，这里每次间隔 0.25 秒。
手填的 headquarters / headquarters_zh / ceo / ceo_zh / description 保留不覆盖。
"""
from __future__ import annotations

import datetime as dt
import json
import os
import sys
import time
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
_USER = Path(os.environ.get("IBKR_ENGINE_DATA_DIR") or ROOT / "data") / "user"
PICKS = (_USER if _USER.is_dir() else ROOT / "config") / "stock_picks.json"
OUT = ROOT / "config" / "company_profiles.json"
TICKERS_URL = "https://www.sec.gov/files/company_tickers.json"
SUBMISSIONS_URL = "https://data.sec.gov/submissions/CIK{cik}.json"
MANUAL_FIELDS = ("headquarters", "headquarters_zh", "ceo", "ceo_zh", "description")


def _get(url: str, ua: str) -> dict:
    req = urllib.request.Request(url, headers={"User-Agent": ua, "Accept-Encoding": "identity"})
    with urllib.request.urlopen(req, timeout=30) as resp:
        return json.loads(resp.read().decode("utf-8"))


_US_CODES = set(
    "AL AK AZ AR CA CO CT DE DC FL GA HI ID IL IN IA KS KY LA ME MD MA MI MN MS MO MT NE NV NH NJ NM NY NC ND OH OK "
    "OR PA RI SC SD TN TX UT VT VA WA WV WI WY PR GU VI AS MP".split()
)


def _address(addr: dict) -> str:
    code = str(addr.get("stateOrCountry") or "").upper()
    # SEC 有时对外国公司不给 isForeignLocation / country（如 NOK：stateOrCountry=H9），按州代码判断。
    foreign = bool(addr.get("isForeignLocation")) or bool(code and code not in _US_CODES)
    parts = [addr.get("street1"), addr.get("street2"), addr.get("city")]
    state_zip = " ".join(x for x in ((None if foreign else code), addr.get("zipCode")) if x)
    parts.append(state_zip)
    country = addr.get("country") or (addr.get("stateOrCountryDescription") if foreign else "United States")
    parts.append(country)
    return ", ".join(str(p).strip() for p in parts if p and str(p).strip())


def profile_from_submissions(sub: dict, today: str) -> dict:
    biz = (sub.get("addresses") or {}).get("business") or {}
    return {
        "cik": str(sub.get("cik") or "").zfill(10),
        "sec_name": sub.get("name") or "",
        "business_address": _address(biz) if biz else "",
        "sic": sub.get("sic") or "",
        "sic_description": sub.get("sicDescription") or "",
        "fiscal_year_end": sub.get("fiscalYearEnd") or "",
        "state_of_incorporation": sub.get("stateOfIncorporationDescription") or sub.get("stateOfIncorporation") or "",
        "website": sub.get("website") or "",
        "description": sub.get("description") or "",
        "fetched_at": today,
    }


def main(argv: list[str]) -> int:
    ua = os.environ.get("SEC_USER_AGENT", "").strip()
    if not ua or "@" not in ua:
        print("请先设置 SEC_USER_AGENT=\"名字 邮箱\"（SEC 规定）", file=sys.stderr)
        return 2
    symbols = [s.upper() for s in argv]
    if not symbols:
        picks = json.loads(PICKS.read_text(encoding="utf-8"))
        symbols = [str(r.get("symbol") or "").upper() for r in picks.get("stocks") or [] if r.get("symbol")]
    existing = json.loads(OUT.read_text(encoding="utf-8")) if OUT.is_file() else {}
    profiles = existing.get("profiles") or {}
    tickers = _get(TICKERS_URL, ua)
    cik_by_ticker = {str(v["ticker"]).upper(): str(v["cik_str"]).zfill(10) for v in tickers.values()}
    today = dt.date.today().isoformat()
    for sym in symbols:
        cik = cik_by_ticker.get(sym) or cik_by_ticker.get(sym.replace(".", "-"))
        if not cik:
            print(f"{sym}: SEC 没有这个代码，跳过")
            continue
        time.sleep(0.25)
        try:
            sub = _get(SUBMISSIONS_URL.format(cik=cik), ua)
        except Exception as exc:  # noqa: BLE001
            print(f"{sym}: 取不到（{exc}）")
            continue
        new = profile_from_submissions(sub, today)
        old = profiles.get(sym) or {}
        for key in MANUAL_FIELDS:
            if old.get(key):
                new[key] = old[key]
        profiles[sym] = {**old, **new}
        print(f"{sym}: {new['sec_name']} 已更新")
    existing["profiles"] = dict(sorted(profiles.items()))
    existing["generated_at"] = today
    OUT.write_text(json.dumps(existing, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"写入 {OUT}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
