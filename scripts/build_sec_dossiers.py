#!/usr/bin/env python3
"""半自动从 SEC EDGAR 官方 API 拉取财务与申报事实并合并至 stock_dossiers.json。

用法示例：
  python3 scripts/build_sec_dossiers.py --symbols CRWV,NVDA,GOOGL,TSLA --dry-run
  python3 scripts/build_sec_dossiers.py --from-picks --dry-run
  python3 scripts/build_sec_dossiers.py --from-picks --write
  python3 scripts/build_sec_dossiers.py --from-watchlist --write
"""

from __future__ import annotations

import argparse
import concurrent.futures
import json
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

REPO_ROOT = Path(__file__).resolve().parents[1]
SRC_DIR = REPO_ROOT / "restart" / "engine" / "src"
if str(SRC_DIR) not in sys.path:
    sys.path.insert(0, str(SRC_DIR))

from ibkr_engine.sec_edgar_dossier import (  # noqa: E402
    COMPANYFACTS_URL,
    SUBMISSIONS_URL,
    SecNotFoundError,
    atomic_write_dossiers,
    build_edgar_draft,
    fetch_sec_json,
    fetch_ticker_map,
    merge_dossier,
    resolve_ticker_meta,
)

DEFAULT_DOSSIERS = REPO_ROOT / "restart" / "engine" / "config" / "stock_dossiers.json"
DEFAULT_WATCHLIST = REPO_ROOT / "restart" / "engine" / "config" / "watchlist_panel.json"
DEFAULT_PICKS = REPO_ROOT / "restart" / "engine" / "config" / "stock_picks.json"


def _append_symbol(out: list[str], raw: Any) -> None:
    sym = str(raw.get("symbol") if isinstance(raw, dict) else raw).strip().upper()
    if sym and sym not in out:
        out.append(sym)


def _load_symbols(args: argparse.Namespace) -> list[str]:
    out: list[str] = []
    if getattr(args, "symbols", ""):
        for raw in args.symbols.split(","):
            _append_symbol(out, raw)
    if getattr(args, "from_picks", False):
        picks_path = Path(args.picks_path)
        if picks_path.exists():
            data = json.loads(picks_path.read_text(encoding="utf-8"))
            for item in data.get("stocks") or []:
                _append_symbol(out, item)
            for item in data.get("watchlist") or []:
                _append_symbol(out, item)
    if getattr(args, "from_watchlist", False):
        wl_path = Path(args.watchlist_path)
        if wl_path.exists():
            data = json.loads(wl_path.read_text(encoding="utf-8"))
            for item in data.get("symbols") or []:
                _append_symbol(out, item)
    return out


def _fetch_symbol_payload(
    sym: str,
    cik: str,
    *,
    user_agent: str | None,
    min_interval_sec: float,
) -> tuple[str, dict[str, Any], dict[str, Any]]:
    submissions = fetch_sec_json(
        SUBMISSIONS_URL.format(cik=cik),
        user_agent=user_agent,
        min_interval_sec=min_interval_sec,
    )
    try:
        facts = fetch_sec_json(
            COMPANYFACTS_URL.format(cik=cik),
            user_agent=user_agent,
            min_interval_sec=min_interval_sec,
        )
    except SecNotFoundError:
        facts = {"facts": {}}
    return sym, submissions, facts


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="从 SEC EDGAR 官方 API 半自动生成/更新投研档案草案")
    parser.add_argument("--symbols", default="", help="逗号分隔美股代码，如 CRWV,NVDA,GOOGL,TSLA")
    parser.add_argument("--from-picks", action="store_true", help="从 stock_picks.json (stocks + watchlist) 追加全部主池标的")
    parser.add_argument("--from-watchlist", action="store_true", help="从 watchlist_panel.json 追加标的")
    parser.add_argument("--dossiers-path", default=str(DEFAULT_DOSSIERS), help="stock_dossiers.json 路径")
    parser.add_argument("--picks-path", default=str(DEFAULT_PICKS), help="stock_picks.json 路径")
    parser.add_argument("--watchlist-path", default=str(DEFAULT_WATCHLIST), help="watchlist_panel.json 路径")
    parser.add_argument("--user-agent", default=None, help="SEC EDGAR 合规 User-Agent")
    parser.add_argument("--workers", type=int, default=4, help="并发拉取线程数（受全局限速保护，最大 6）")
    parser.add_argument("--min-interval", type=float, default=0.21, help="全局最小请求间隔秒数（默认 0.21s，<=5 req/s）")
    parser.add_argument("--refresh-periods", action="store_true", help="强制刷新已有标的的申报与财务期数据")
    parser.add_argument("--overwrite", action="store_true", help="整条覆盖已有档案（默认非破坏式合并）")
    parser.add_argument("--write", action="store_true", help="写入 stock_dossiers.json")
    parser.add_argument("--dry-run", action="store_true", help="仅打印摘要，不落盘")
    args = parser.parse_args(argv)

    symbols = _load_symbols(args)
    if not symbols:
        print("错误：请通过 --symbols、--from-picks 或 --from-watchlist 指定至少一个标的。", file=sys.stderr)
        return 2

    dossiers_path = Path(args.dossiers_path)
    if dossiers_path.exists():
        doc = json.loads(dossiers_path.read_text(encoding="utf-8"))
    else:
        doc = {"note": "", "updated_at": "", "dossiers": {}}
    dossiers = doc.setdefault("dossiers", {})

    ticker_map = fetch_ticker_map(user_agent=args.user_agent, min_interval_sec=args.min_interval)
    today_iso = datetime.now(timezone.utc).date().isoformat()

    resolved: list[tuple[str, str]] = []
    missing_cik: list[str] = []
    for sym in symbols:
        meta = resolve_ticker_meta(sym, ticker_map)
        if not meta:
            missing_cik.append(sym)
            print(f"[缺失CIK] {sym}: SEC company_tickers.json 未找到对应 CIK", file=sys.stderr)
            continue
        resolved.append((sym, meta["cik"]))

    fetched: dict[str, tuple[str, dict[str, Any], dict[str, Any]]] = {}
    fetch_errors: dict[str, str] = {}
    max_workers = max(1, min(int(args.workers), 6))

    with concurrent.futures.ThreadPoolExecutor(max_workers=max_workers) as pool:
        fut_map = {
            pool.submit(
                _fetch_symbol_payload,
                sym,
                cik,
                user_agent=args.user_agent,
                min_interval_sec=args.min_interval,
            ): (sym, cik)
            for sym, cik in resolved
        }
        for fut in concurrent.futures.as_completed(fut_map):
            sym, cik = fut_map[fut]
            try:
                _, submissions, facts = fut.result()
                fetched[sym] = (cik, submissions, facts)
            except Exception as exc:  # noqa: BLE001
                fetch_errors[sym] = str(exc)
                print(f"[拉取失败] {sym} (CIK {cik}): {exc}", file=sys.stderr)

    if missing_cik or fetch_errors:
        print(
            f"错误：共 {len(missing_cik)} 只缺失 CIK、{len(fetch_errors)} 只拉取失败，已中止写盘以防残缺覆盖。",
            file=sys.stderr,
        )
        return 1

    # 回到主线程按确定性顺序合并与写盘
    summary: list[dict[str, object]] = []
    for sym in symbols:
        cik, submissions, facts = fetched[sym]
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

    if args.from_picks:
        missing_after = sorted(set(symbols) - set(dossiers.keys()))
        if missing_after:
            print(f"错误：合并后仍缺少主池标的：{missing_after}", file=sys.stderr)
            return 1

    doc["updated_at"] = today_iso
    print(json.dumps(summary, ensure_ascii=False, indent=2))
    if args.write and not args.dry_run:
        atomic_write_dossiers(dossiers_path, doc)
        print(f"已写入 {dossiers_path}（共 {len(dossiers)} 只投研档案）")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
