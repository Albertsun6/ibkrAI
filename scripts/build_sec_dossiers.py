#!/usr/bin/env python3
"""半自动从 SEC EDGAR 官方 API 拉取财务与申报事实并合并至 stock_dossiers.json。

用法示例：
  python3 scripts/build_sec_dossiers.py --symbols CRWV,NVDA,GOOGL,TSLA --dry-run
  python3 scripts/build_sec_dossiers.py --symbols CRWV,NVDA,GOOGL,TSLA --write
  python3 scripts/build_sec_dossiers.py --from-watchlist --write
"""

from __future__ import annotations

import argparse
import json
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
SRC_DIR = REPO_ROOT / "restart" / "engine" / "src"
if str(SRC_DIR) not in sys.path:
    sys.path.insert(0, str(SRC_DIR))

from ibkr_engine.sec_edgar_dossier import (  # noqa: E402
    COMPANYFACTS_URL,
    SUBMISSIONS_URL,
    atomic_write_dossiers,
    build_edgar_draft,
    fetch_sec_json,
    fetch_ticker_map,
    merge_dossier,
)

DEFAULT_DOSSIERS = REPO_ROOT / "restart" / "engine" / "config" / "stock_dossiers.json"
DEFAULT_WATCHLIST = REPO_ROOT / "restart" / "engine" / "config" / "watchlist_panel.json"


def _load_symbols(args: argparse.Namespace) -> list[str]:
    out: list[str] = []
    if args.symbols:
        for raw in args.symbols.split(","):
            sym = raw.strip().upper()
            if sym and sym not in out:
                out.append(sym)
    if args.from_watchlist:
        wl_path = Path(args.watchlist_path)
        if wl_path.exists():
            data = json.loads(wl_path.read_text(encoding="utf-8"))
            for item in data.get("symbols") or []:
                sym = str(item.get("symbol") if isinstance(item, dict) else item).strip().upper()
                if sym and sym not in out:
                    out.append(sym)
    return out


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="从 SEC EDGAR 官方 API 半自动生成/更新投研档案草案")
    parser.add_argument("--symbols", default="", help="逗号分隔美股代码，如 CRWV,NVDA,GOOGL,TSLA")
    parser.add_argument("--from-watchlist", action="store_true", help="从 watchlist_panel.json 追加标的")
    parser.add_argument("--dossiers-path", default=str(DEFAULT_DOSSIERS), help="stock_dossiers.json 路径")
    parser.add_argument("--watchlist-path", default=str(DEFAULT_WATCHLIST), help="watchlist_panel.json 路径")
    parser.add_argument("--user-agent", default=None, help="SEC EDGAR 合规 User-Agent")
    parser.add_argument("--refresh-periods", action="store_true", help="强制刷新已有标的的申报与财务期数据")
    parser.add_argument("--overwrite", action="store_true", help="整条覆盖已有档案（默认非破坏式合并）")
    parser.add_argument("--write", action="store_true", help="写入 stock_dossiers.json")
    parser.add_argument("--dry-run", action="store_true", help="仅打印摘要，不落盘")
    args = parser.parse_args(argv)

    symbols = _load_symbols(args)
    if not symbols:
        print("错误：请通过 --symbols 或 --from-watchlist 指定至少一个标的。", file=sys.stderr)
        return 2

    dossiers_path = Path(args.dossiers_path)
    if dossiers_path.exists():
        doc = json.loads(dossiers_path.read_text(encoding="utf-8"))
    else:
        doc = {"note": "", "updated_at": "", "dossiers": {}}
    dossiers = doc.setdefault("dossiers", {})

    ticker_map = fetch_ticker_map(user_agent=args.user_agent)
    today_iso = datetime.now(timezone.utc).date().isoformat()
    summary: list[dict[str, object]] = []

    for sym in symbols:
        meta = ticker_map.get(sym)
        if not meta:
            print(f"[跳过] {sym}: SEC company_tickers.json 未找到对应 CIK", file=sys.stderr)
            continue
        cik = meta["cik"]
        time.sleep(0.18)
        submissions = fetch_sec_json(SUBMISSIONS_URL.format(cik=cik), user_agent=args.user_agent)
        time.sleep(0.18)
        facts = fetch_sec_json(COMPANYFACTS_URL.format(cik=cik), user_agent=args.user_agent)
        draft = build_edgar_draft(sym, cik=cik, submissions=submissions, companyfacts=facts, today_iso=today_iso)
        merged = merge_dossier(
            dossiers.get(sym),
            draft,
            refresh_periods=args.refresh_periods,
            overwrite=args.overwrite,
        )
        dossiers[sym] = merged
        summary.append(
            {
                "symbol": sym,
                "cik": cik,
                "last_form": (merged.get("last_filing") or {}).get("form"),
                "period_end": (merged.get("last_filing") or {}).get("period_end"),
                "periods_count": len(merged.get("periods") or []),
                "annualized_revenue_usd": merged.get("annualized_revenue_usd"),
            }
        )

    doc["updated_at"] = today_iso
    print(json.dumps(summary, ensure_ascii=False, indent=2))
    if args.write and not args.dry_run:
        atomic_write_dossiers(dossiers_path, doc)
        print(f"已写入 {dossiers_path}（共 {len(dossiers)} 只投研档案）")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
