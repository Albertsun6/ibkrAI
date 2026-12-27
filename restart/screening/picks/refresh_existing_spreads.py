#!/usr/bin/env python3
"""美股常规交易时段（RTH）无损刷新现有 stock_picks.json 真实买卖点差。

与 run_picks.py（仅输出 30 只规则名单）不同，本脚本原地保留 stock_picks.json 中全部
既有标的、分组（含银行、黄金 11 只、AI 电力基建 19 只等手工组）与顺序，仅在美股常规
时段（美东周一至周五 09:30–16:00）采样真实 Bid/Ask 买卖点差并更新 spread_pct 与
spread_source / spread_status，绝不在非开盘时段写入伪造点差。

默认优先直采本机运行中的合天实盘引擎（http://127.0.0.1:8787，IBKR SMART 真实全市场 NBBO），
规避免费 Yahoo Ticker.info 在盘中返回失真宽点差的问题，并按小批次隔离租约安全释放行情线。
"""

from __future__ import annotations

import argparse
import datetime as dt
import json
import math
import os
import statistics
import sys
import time
import urllib.parse
import urllib.request
from pathlib import Path
from typing import Any, Callable

HERE = Path(__file__).resolve().parent
_ENGINE = HERE.parents[1] / "engine"
# 面板启动过就写它读的个人目录（ADR-0037），否则写仓库里的旧位置。
_USER = Path(os.environ.get("IBKR_ENGINE_DATA_DIR") or _ENGINE / "data") / "user"
DEFAULT_PICKS = (_USER if _USER.is_dir() else _ENGINE / "config") / "stock_picks.json"
DEFAULT_BASE_URL = "http://127.0.0.1:8787"
SAMPLER_TAB_ID = "spread_refresh_sampler"
MAX_VALID_SPREAD_PCT = 5.0


def _http_json(
    url: str,
    *,
    method: str = "GET",
    payload: dict[str, Any] | None = None,
    timeout: float = 8.0,
) -> dict[str, Any]:
    data = None
    headers = {"Accept": "application/json"}
    if payload is not None:
        data = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        headers["Content-Type"] = "application/json"
    req = urllib.request.Request(url, data=data, headers=headers, method=method)
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        raw = resp.read().decode("utf-8")
    obj = json.loads(raw)
    return obj if isinstance(obj, dict) else {}


def _calc_spread_pct(bid: Any, ask: Any, *, max_pct: float = MAX_VALID_SPREAD_PCT) -> float | None:
    try:
        b = float(bid)
        a = float(ask)
    except (TypeError, ValueError):
        return None
    if not (math.isfinite(b) and math.isfinite(a) and b > 0 and a >= b):
        return None
    mid = (a + b) / 2.0
    if not (math.isfinite(mid) and mid > 0):
        return None
    pct = (a - b) / mid * 100.0
    if not math.isfinite(pct) or pct < 0 or pct > max_pct:
        return None
    return pct


def sample_ibkr_engine_quotes(
    symbols: list[str],
    *,
    base_url: str = DEFAULT_BASE_URL,
    batch_size: int = 20,
    warmup_s: float = 3.0,
    samples: int = 3,
    sample_gap_s: float = 2.0,
    batch_cooldown_s: float = 1.5,
    http_json_fn: Callable[..., dict[str, Any]] | None = None,
    sleep_fn: Callable[[float], None] = time.sleep,
) -> dict[str, Any]:
    """通过本机合天引擎隔离租约分批采样 IBKR SMART 盘中实时 NBBO 买卖点差。"""
    req_fn = http_json_fn or _http_json
    base = str(base_url or DEFAULT_BASE_URL).rstrip("/")

    probe = req_fn(f"{base}/api/picks/quotes", method="GET")
    session = probe.get("session") if isinstance(probe.get("session"), dict) else {}
    if not probe.get("ok") or not probe.get("connected"):
        raise RuntimeError("本机合天引擎未连接 IB Gateway，无法采集 IBKR 实时点差")
    if str(session.get("kind") or "").lower() != "rth" or bool(session.get("closed")):
        return {
            "source": "ibkr",
            "taken_at_utc": dt.datetime.now(dt.timezone.utc).isoformat(),
            "session_date": str(session.get("trade_date") or ""),
            "samples": samples,
            "market_states": [str(session.get("kind") or "CLOSED").upper()],
            "requested": len(symbols),
            "quotes": {},
        }

    unique_syms: list[str] = []
    for raw in symbols:
        s = str(raw or "").strip().upper()
        if s and s not in unique_syms:
            unique_syms.append(s)

    per: dict[str, list[float]] = {s: [] for s in unique_syms}
    step = max(1, min(40, int(batch_size)))
    n_samples = max(1, int(samples))

    for start in range(0, len(unique_syms), step):
        batch = unique_syms[start : start + step]
        try:
            pres_resp = req_fn(
                f"{base}/api/picks/presence",
                method="POST",
                payload={
                    "active": True,
                    "symbols": batch,
                    "indices": False,
                    "book": "",
                    "tab_id": SAMPLER_TAB_ID,
                },
            )
            granted = pres_resp.get("symbols") if isinstance(pres_resp.get("symbols"), list) else None
            missing_by_budget = (
                [s for s in batch if s not in {str(x).strip().upper() for x in granted}]
                if granted is not None
                else []
            )
            if missing_by_budget:
                # 既有浏览器选股页占用部分 40 线额度时，改走单标的详情只读订阅（/api/stock/{sym}）补采余量，采样后立刻 DELETE /api/stock/watch 退订
                for miss_sym in missing_by_budget:
                    wid = f"{SAMPLER_TAB_ID}_{miss_sym}"
                    try:
                        req_fn(f"{base}/api/stock/{urllib.parse.quote(miss_sym)}?watch=1&watch_id={urllib.parse.quote(wid)}&chart=day", method="GET")
                        if warmup_s > 0:
                            sleep_fn(warmup_s)
                        for k in range(n_samples):
                            if k > 0 and sample_gap_s > 0:
                                sleep_fn(sample_gap_s)
                            det = req_fn(f"{base}/api/stock/{urllib.parse.quote(miss_sym)}?watch=0&watch_id={urllib.parse.quote(wid)}&chart=day", method="GET")
                            if not det.get("ok"):
                                break
                            q_det = det.get("quote") if isinstance(det.get("quote"), dict) else {}
                            if q_det.get("delayed"):
                                continue
                            pct = _calc_spread_pct(q_det.get("bid"), q_det.get("ask"))
                            if pct is not None:
                                per[miss_sym].append(pct)
                    finally:
                        try:
                            req_fn(f"{base}/api/stock/watch?symbol={urllib.parse.quote(miss_sym)}&watch_id={urllib.parse.quote(wid)}", method="DELETE")
                        except Exception:
                            pass
            batch_in_presence = [s for s in batch if s not in set(missing_by_budget)]
            if batch_in_presence:
                if warmup_s > 0:
                    sleep_fn(warmup_s)
                qs = urllib.parse.urlencode({"symbols": ",".join(batch_in_presence)})
                for k in range(n_samples):
                    if k > 0 and sample_gap_s > 0:
                        sleep_fn(sample_gap_s)
                    snap = req_fn(f"{base}/api/picks/quotes?{qs}", method="GET")
                    if not snap.get("ok") or not snap.get("connected"):
                        raise RuntimeError("采样过程中合天引擎或 IB Gateway 断连，中止点差刷新")
                    snap_session = snap.get("session")
                    if isinstance(snap_session, dict):
                        snap_kind = str(snap_session.get("kind") or "").lower()
                        snap_date = str(snap_session.get("trade_date") or "")
                        if snap_kind != "rth" or bool(snap_session.get("closed")) or (
                            session.get("trade_date") and snap_date and snap_date != str(session.get("trade_date"))
                        ):
                            raise RuntimeError("采样过程中美股离开 RTH 常规交易时段，中止点差刷新")
                    rows = snap.get("rows") if isinstance(snap.get("rows"), list) else []
                    seen_in_round: set[str] = set()
                    batch_set = set(batch_in_presence)
                    for row in rows:
                        if not isinstance(row, dict):
                            continue
                        sym = str(row.get("symbol") or "").strip().upper()
                        if sym not in batch_set or sym not in per or sym in seen_in_round:
                            continue
                        seen_in_round.add(sym)
                        if row.get("delayed") or row.get("stale"):
                            continue
                        pct = _calc_spread_pct(row.get("bid"), row.get("ask"))
                        if pct is not None:
                            per[sym].append(pct)
        finally:
            try:
                req_fn(
                    f"{base}/api/picks/presence",
                    method="POST",
                    payload={
                        "active": False,
                        "symbols": [],
                        "indices": False,
                        "book": "",
                        "tab_id": SAMPLER_TAB_ID,
                    },
                )
            except Exception:
                pass
        if start + step < len(unique_syms) and batch_cooldown_s > 0:
            sleep_fn(batch_cooldown_s)

    quotes = {
        sym: {"spread_pct": float(statistics.median(vals)), "n": len(vals)}
        for sym, vals in per.items()
        if vals
    }
    return {
        "source": "ibkr",
        "taken_at_utc": dt.datetime.now(dt.timezone.utc).isoformat(),
        "session_date": str(session.get("trade_date") or ""),
        "samples": n_samples,
        "market_states": ["REGULAR"],
        "requested": len(unique_syms),
        "quotes": quotes,
    }


def apply_live_spreads(
    picks_doc: dict[str, Any],
    quotes_doc: dict[str, Any],
    *,
    now_hkt: dt.datetime | None = None,
) -> tuple[dict[str, Any], int, int]:
    """将盘中采样 quotes_doc 无损合并到现有 stock_picks.json 结构中，返回 (新文档, 更新数, 总数)。"""
    updated_doc = json.loads(json.dumps(picks_doc, ensure_ascii=False))
    quotes = quotes_doc.get("quotes") if isinstance(quotes_doc, dict) else {}
    if not isinstance(quotes, dict):
        quotes = {}
    session_date = str(quotes_doc.get("session_date") or "").strip()
    samples = int(quotes_doc.get("samples") or 3)
    is_ibkr = str(quotes_doc.get("source") or "").strip().lower() == "ibkr"

    def _source_label(n_cnt: int) -> str:
        if is_ibkr:
            return (
                f"IBKR 盘中实时报价（{session_date} 美东，{n_cnt} 次取中间值）"
                if session_date
                else "IBKR 盘中实时报价"
            )
        return (
            f"盘中报价（{session_date} 美东，{n_cnt} 次取中间值）"
            if session_date
            else "盘中真实报价"
        )

    updated_cnt = 0
    total_cnt = 0
    for section in ("stocks", "watchlist"):
        rows = updated_doc.get(section)
        if not isinstance(rows, list):
            continue
        for item in rows:
            if not isinstance(item, dict):
                continue
            sym = str(item.get("symbol") or "").strip().upper()
            if not sym:
                continue
            total_cnt += 1
            q = quotes.get(sym) or quotes.get(sym.replace(".", "-"))
            if not isinstance(q, dict):
                continue
            sp = q.get("spread_pct")
            try:
                sp_f = float(sp)
            except (TypeError, ValueError):
                continue
            if not math.isfinite(sp_f) or sp_f < 0 or sp_f > MAX_VALID_SPREAD_PCT:
                continue
            try:
                sym_n = max(1, int(q.get("n") or samples))
            except (TypeError, ValueError):
                sym_n = max(1, samples)
            item["spread_pct"] = round(sp_f, 4)
            item["spread_source"] = _source_label(sym_n)
            updated_cnt += 1

    if updated_cnt > 0:
        hkt = dt.timezone(dt.timedelta(hours=8))
        stamp = (now_hkt or dt.datetime.now(hkt)).astimezone(hkt).replace(microsecond=0).isoformat()
        updated_doc["generated_at"] = stamp
        if session_date:
            updated_doc["spread_as_of"] = session_date
        prefix = "点差为 IBKR 盘中实时报价" if is_ibkr else "点差为盘中真实报价"
        updated_doc["spread_status"] = (
            f"{prefix}（{session_date}，覆盖 {updated_cnt}/{total_cnt} 只）"
            if session_date
            else f"{prefix}（覆盖 {updated_cnt}/{total_cnt} 只）"
        )
    return updated_doc, updated_cnt, total_cnt


def _collect_doc_symbols(doc: dict[str, Any], *, normalize_fn: Callable[[str], str] | None = None) -> list[str]:
    syms: list[str] = []
    for section in ("stocks", "watchlist"):
        for item in doc.get(section) or []:
            if isinstance(item, dict) and item.get("symbol"):
                raw = str(item["symbol"]).strip().upper()
                s = normalize_fn(raw) if normalize_fn else raw
                if s and s not in syms:
                    syms.append(s)
    return syms


def refresh_file(
    picks_path: Path = DEFAULT_PICKS,
    *,
    source: str = "auto",
    base_url: str = DEFAULT_BASE_URL,
    batch_size: int = 20,
    warmup_s: float = 3.0,
    samples: int = 3,
    interval_s: int = 600,
    sample_gap_s: float = 2.0,
    market_open_fn: Callable[[], bool] | None = None,
    sampler_fn: Callable[..., dict[str, Any]] | None = None,
) -> int:
    """在美股常规交易时段采集真实买卖点差并无损写回 picks_path。"""
    doc = json.loads(picks_path.read_text(encoding="utf-8"))
    src_mode = str(source or "auto").strip().lower()

    if sampler_fn is not None:
        if market_open_fn is not None and not market_open_fn():
            print("现在不是美股常规交易时段（美东周一至周五 09:30–16:00），跳过点差刷新。")
            return 2
        syms = _collect_doc_symbols(doc)
        qdoc = sampler_fn(syms, samples=samples, interval_s=interval_s)
    elif src_mode in {"auto", "ibkr"}:
        if market_open_fn is not None and not market_open_fn():
            print("现在不是美股常规交易时段（美东周一至周五 09:30–16:00），跳过点差刷新。")
            return 2
        syms = _collect_doc_symbols(doc)
        try:
            qdoc = sample_ibkr_engine_quotes(
                syms,
                base_url=base_url,
                batch_size=batch_size,
                warmup_s=warmup_s,
                samples=samples,
                sample_gap_s=sample_gap_s,
            )
        except Exception as exc:
            if src_mode == "ibkr":
                print(f"IBKR 实盘引擎点差采样失败：{exc}")
                return 1
            print(f"IBKR 实盘引擎不可用（{exc}），请确认 8787 服务在线或显式指定 --source yahoo。")
            return 1
    else:
        sys.path.insert(0, str(HERE))
        import run_picks  # noqa: PLC0415

        is_open = market_open_fn or run_picks.us_market_open
        if not is_open():
            print("现在不是美股常规交易时段（美东周一至周五 09:30–16:00），跳过点差刷新。")
            return 2
        syms = _collect_doc_symbols(doc, normalize_fn=run_picks.yf_sym)
        qdoc = run_picks.sample_quotes(syms, samples=samples, interval_s=interval_s)

    states = qdoc.get("market_states") or []
    if states and "REGULAR" not in states:
        print("当前报价状态非 REGULAR，放弃写回：", states)
        return 2

    merged, updated_cnt, total_cnt = apply_live_spreads(doc, qdoc)
    if updated_cnt == 0:
        print("未采集到有效盘中买卖点差，保留原文件不变。")
        return 1

    tmp_path = picks_path.with_suffix(".json.refresh.tmp")
    tmp_path.write_text(json.dumps(merged, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    tmp_path.replace(picks_path)
    print(f"已无损刷新盘中真实点差：{updated_cnt}/{total_cnt} 只 -> {picks_path}")
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="美股 RTH 盘中无损刷新 stock_picks.json 真实买卖点差")
    parser.add_argument("--source", choices=("auto", "ibkr", "yahoo"), default="auto")
    parser.add_argument("--base-url", default=DEFAULT_BASE_URL)
    parser.add_argument("--batch-size", type=int, default=20)
    parser.add_argument("--warmup", type=float, default=3.0)
    parser.add_argument("--samples", type=int, default=3)
    parser.add_argument("--sample-gap", type=float, default=2.0)
    parser.add_argument("--interval", type=int, default=600)
    args = parser.parse_args(argv)
    return refresh_file(
        source=args.source,
        base_url=args.base_url,
        batch_size=args.batch_size,
        warmup_s=args.warmup,
        samples=args.samples,
        sample_gap_s=args.sample_gap,
        interval_s=args.interval,
    )


if __name__ == "__main__":
    raise SystemExit(main())
