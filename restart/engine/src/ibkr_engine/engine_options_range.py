"""日内高低点期权选优、策略缓存与安全受控预览编排模块（从 runtime.py 拆出）。"""

from __future__ import annotations

import secrets
import threading
import time
from datetime import date
from typing import Any

from ibkr_engine.option_range_pricer import PricerConfig, remaining_session_minutes, score_option_range, trading_minutes_to_expiry
from ibkr_engine.order_ticket import clean_symbol


def _quote_top_status(rt: Any, sym: str, quote: Any) -> str:
    fn = getattr(rt.broker, "quote_status", None)
    if callable(fn):
        try:
            st = str(fn(sym) or "").strip().upper()
            if st:
                return st
        except Exception:
            pass
    if quote is None:
        return "MISSING"
    if getattr(quote, "delayed", False):
        return "DELAYED"
    if getattr(quote, "frozen", False):
        return "FROZEN"
    ts = getattr(quote, "ts", None)
    if ts is not None:
        try:
            now = rt.clock.now_utc()
            ts_utc = ts if ts.tzinfo is not None else ts.replace(tzinfo=now.tzinfo)
            age = abs((now - ts_utc).total_seconds())
            max_age = float(getattr(rt.cfg, "quote_max_age_sec", 120.0) or 120.0)
            if age > max_age:
                return "STALE"
        except Exception:
            pass
    return "REALTIME"


def _spot_from_quote(quote: Any) -> float:
    if quote is None:
        return 0.0
    bid = float(getattr(quote, "bid", 0) or 0.0)
    ask = float(getattr(quote, "ask", 0) or 0.0)
    last = float(getattr(quote, "last", 0) or 0.0)
    close = float(getattr(quote, "close", 0) or 0.0)
    if bid > 0 and ask >= bid:
        return 0.5 * (bid + ask)
    if last > 0:
        return last
    return close if close > 0 else 0.0


def _plan_store(rt: Any) -> dict[str, dict[str, Any]]:
    lock = getattr(rt, "_range_lock", None)
    if lock is None:
        lock = threading.Lock()
        rt._range_lock = lock
    cache = getattr(rt, "_range_plans", None)
    if cache is None:
        cache = {}
        rt._range_plans = cache
    return cache


def _extract_cached_events(rt: Any, sym: str) -> tuple[float, date | None, date | None]:
    """仅读取本地已缓存公司档案中的除息与财报日期（绝不阻塞发起网络请求）。"""
    store = getattr(rt, "store", None)
    if store is None or not hasattr(store, "get_meta"):
        return 0.0, None, None
    try:
        import json

        raw = store.get_meta(f"dossier:{sym}", "")
        if not raw:
            return 0.0, None, None
        doc = json.loads(raw)
        if not isinstance(doc, dict):
            return 0.0, None, None
        div_cash = float(doc.get("dividend_cash") or 0.0)
        ex_div = None
        earn = None
        if doc.get("ex_dividend_date"):
            ex_div = date.fromisoformat(str(doc["ex_dividend_date"])[:10])
        if doc.get("earnings_date"):
            earn = date.fromisoformat(str(doc["earnings_date"])[:10])
        return div_cash, ex_div, earn
    except Exception:
        return 0.0, None, None


def analyze_intraday_option_range(rt: Any, raw: dict[str, Any]) -> dict[str, Any]:
    """根据用户估算股票当日高低点，读取最多 3 个近期到期期权链并计算收益/稳健方案。"""
    data = dict(raw or {})
    sym = clean_symbol(data.get("symbol"))
    if not sym:
        return {"ok": False, "error": "请输入合法美股代码（如 NVDA、AAPL）"}

    try:
        low_px = float(data.get("low_price") or 0)
        high_px = float(data.get("high_price") or 0)
    except (TypeError, ValueError):
        return {"ok": False, "error": "高低点必须是数字"}

    q = rt._book_quote(sym)
    spot = _spot_from_quote(q)
    if spot <= 0:
        return {"ok": False, "error": f"暂无 {sym} 有效正股报价，无法基准计算"}
    q_status = _quote_top_status(rt, sym, q)

    params_fn = getattr(rt.broker, "option_chain_params", None)
    if not callable(params_fn):
        return {"ok": False, "error": "当前连接不支持期权链查询"}
    params = params_fn(sym)
    if params.get("error") or not params.get("expirations"):
        return {"ok": False, "error": str(params.get("error") or f"没有 {sym} 期权链数据")}

    now_et = rt.clock.now_et() if hasattr(rt.clock, "now_et") else rt.clock.now_utc()
    today_et = now_et.date()
    include_0dte = bool(data.get("include_0dte"))
    allow_extreme = bool(data.get("allow_extreme_range"))
    include_earnings = bool(data.get("include_earnings"))
    want_expiry = str(data.get("expiry") or "").replace("-", "").strip()

    raw_max_dte = data.get("max_dte")
    if raw_max_dte in (None, ""):
        max_dte = 21
    else:
        try:
            max_dte = max(0, min(60, int(raw_max_dte)))
        except (TypeError, ValueError):
            return {"ok": False, "error": "max_dte 必须是整数"}
        if max_dte == 0:
            include_0dte = True

    target_strike: float | None = None
    if data.get("target_strike") not in (None, "", 0, "0"):
        try:
            ts_val = float(data.get("target_strike"))
            if ts_val <= 0:
                return {"ok": False, "error": "指定行权价必须大于 0"}
            target_strike = ts_val
        except (TypeError, ValueError):
            return {"ok": False, "error": "指定行权价必须是数字"}

    right_filter = str(data.get("right") or data.get("right_filter") or "").strip().upper()[:1]
    if right_filter and right_filter not in {"C", "P"}:
        return {"ok": False, "error": "期权方向过滤仅支持 C 或 P"}

    try:
        qty = max(1, int(data.get("qty") or 1))
    except (TypeError, ValueError):
        qty = 1
    try:
        hold_fraction = max(0.1, min(0.95, float(data.get("hold_fraction") or 0.50)))
    except (TypeError, ValueError):
        hold_fraction = 0.50
    try:
        entry_wait_fraction = (
            0.20
            if data.get("entry_wait_fraction") in (None, "")
            else max(0.0, min(0.45, float(data.get("entry_wait_fraction"))))
        )
    except (TypeError, ValueError):
        entry_wait_fraction = 0.20
    try:
        budget_usd = max(0.0, float(data.get("budget_usd") or 0.0))
    except (TypeError, ValueError):
        budget_usd = 0.0

    cfg = PricerConfig(
        hold_fraction=hold_fraction,
        entry_wait_fraction=entry_wait_fraction,
        include_0dte=include_0dte,
        allow_extreme_range=allow_extreme,
        include_earnings=include_earnings,
        qty=qty,
        budget_usd=budget_usd,
        max_dte=max_dte,
        target_strike=target_strike,
        right_filter=right_filter,
    )

    exp_list: list[tuple[str, int]] = []
    auto_relaxed_exp: str = ""
    all_future_exps: list[tuple[str, int]] = []
    for raw_exp in params.get("expirations") or []:
        s = str(raw_exp).replace("-", "").strip()
        if len(s) != 8 or not s.isdigit():
            continue
        try:
            d = date(int(s[:4]), int(s[4:6]), int(s[6:8]))
        except ValueError:
            continue
        dte = (d - today_et).days
        if dte < 0:
            continue
        if want_expiry and s != want_expiry:
            continue
        if dte == 0 and not include_0dte:
            continue
        all_future_exps.append((s, dte))
        if dte > cfg.max_dte:
            continue
        exp_list.append((s, dte))
        if len(exp_list) >= cfg.max_expiries:
            break

    if not exp_list and not want_expiry and cfg.max_dte > 0 and all_future_exps:
        fallback_exps = [(s, dte) for s, dte in all_future_exps if dte <= max(14, cfg.max_dte)]
        if not fallback_exps:
            fallback_exps = all_future_exps[:1]
        exp_list = fallback_exps[: cfg.max_expiries]
        if exp_list:
            auto_relaxed_exp = f"{exp_list[0][0]}（{exp_list[0][1]}D）"
            effective_max_dte = max(cfg.max_dte, max(d for _, d in exp_list))
            cfg = PricerConfig(
                hold_fraction=cfg.hold_fraction,
                entry_wait_fraction=cfg.entry_wait_fraction,
                include_0dte=cfg.include_0dte,
                allow_extreme_range=cfg.allow_extreme_range,
                include_earnings=cfg.include_earnings,
                qty=cfg.qty,
                budget_usd=cfg.budget_usd,
                max_dte=effective_max_dte,
                target_strike=cfg.target_strike,
                right_filter=cfg.right_filter,
            )

    if not exp_list:
        return {"ok": False, "error": f"{sym} 在当前约束（DTE ≤ {cfg.max_dte}{'，含0DTE' if include_0dte else '，不含0DTE'}）下无可选到期日"}

    all_strikes = sorted(float(x) for x in (params.get("strikes") or []))
    center = 0.5 * (low_px + high_px) if low_px > 0 and high_px > low_px else spot
    lo_bound = min(low_px, spot) * 0.90 if low_px > 0 else spot * 0.90
    hi_bound = max(high_px, spot) * 1.10 if high_px > 0 else spot * 1.10
    range_truncated = False
    if target_strike is not None:
        matched_strikes = [st for st in all_strikes if abs(st - target_strike) <= 1e-4]
        if not matched_strikes:
            return {"ok": False, "error": f"{sym} 期权链中未找到指定行权价 {target_strike:g}"}
        target_strikes = [matched_strikes[0]]
    else:
        target_strikes = [st for st in all_strikes if lo_bound <= st <= hi_bound]
        if len(target_strikes) > 16:
            idx_c = min(range(len(target_strikes)), key=lambda i: abs(target_strikes[i] - center))
            s_lo = max(0, idx_c - 8)
            target_strikes = target_strikes[s_lo : s_lo + 16]
            range_truncated = True
        elif not target_strikes and all_strikes:
            idx_c = min(range(len(all_strikes)), key=lambda i: abs(all_strikes[i] - center))
            s_lo = max(0, idx_c - 8)
            target_strikes = all_strikes[s_lo : s_lo + 16]

    batch_fn = getattr(rt.broker, "option_range_batch_quotes", None)
    qfn = getattr(rt.broker, "option_chain_quotes", None)
    if not callable(batch_fn) and not callable(qfn):
        return {"ok": False, "error": "当前连接不支持期权链报价查询"}

    chain_snapshots: list[dict[str, Any]] = []
    coverage_note = ""
    if callable(batch_fn):
        bres = batch_fn(
            sym,
            exp_list,
            {exp_str: target_strikes for exp_str, _ in exp_list},
            right_filter=cfg.right_filter,
            spot=spot,
        )
        if not bres.get("ok"):
            return {"ok": False, "error": str(bres.get("error") or "期权链批量扫描失败")}
        chain_snapshots = list(bres.get("snapshots") or [])
        req_n = int(bres.get("requested_legs") or 0)
        adm_n = int(bres.get("admitted_legs") or 0)
        if req_n > 0 and adm_n < req_n:
            coverage_note = f"当前行情线余量受限，本次覆盖 {adm_n}/{req_n} 条核心腿（已按平值优先）"
    else:
        for exp_str, dte in exp_list:
            try:
                qres = qfn(sym, exp_str, target_strikes, owner="range_pricer", takeover=False, one_shot=True)
            except TypeError:
                try:
                    qres = qfn(sym, exp_str, target_strikes, owner="range_pricer", takeover=False)
                except TypeError:
                    qres = qfn(sym, exp_str, target_strikes)
            if qres.get("owner_conflict") and not qres.get("rows"):
                return {"ok": False, "error": str(qres.get("error") or "期权链行情当前被占用，请稍后重试")}
            chain_snapshots.append(
                {
                    "expiry": exp_str,
                    "dte": dte,
                    "rows": list(qres.get("rows") or []),
                }
            )

    div_cash, ex_div_date, earn_date = _extract_cached_events(rt, sym)
    result = score_option_range(
        symbol=sym,
        spot=spot,
        low_price=low_px,
        high_price=high_px,
        chain_snapshots=chain_snapshots,
        now_et=now_et,
        config=cfg,
        dividend_cash=div_cash,
        ex_dividend_date=ex_div_date,
        earnings_date=earn_date,
        quote_status=q_status,
    )
    if not result.get("ok"):
        return result

    if range_truncated:
        result.setdefault("notes", []).append("高低点覆盖行权价超过 16 档，已按中心放宽对齐最多 16 档扫链")
    if coverage_note:
        result.setdefault("notes", []).append(coverage_note)
    if auto_relaxed_exp:
        result.setdefault("notes", []).append(f"当前 DTE ≤ {max_dte} 内无可用到期日，已自动顺延至最近到期日 {auto_relaxed_exp}")

    is_rth = remaining_session_minutes(now_et, today_et) > 0
    result["is_rth"] = is_rth
    result["max_dte"] = max_dte
    result["include_0dte"] = include_0dte
    result["target_strike"] = target_strike
    result["auto_strike"] = target_strike is None
    rec_strike = None
    for bkey in ("call_range_edge", "put_range_edge", "call_current_spot", "put_current_spot"):
        bkt = (result.get("scenarios") or {}).get(bkey) or {}
        top_c = bkt.get("best_roi") or bkt.get("best_expected")
        if isinstance(top_c, dict) and top_c.get("strike") is not None:
            rec_strike = top_c.get("strike")
            break
    result["recommended_strike"] = rec_strike
    if not is_rth:
        result.setdefault("notes", []).append("当前非美股盘中常规时段，期权与正股报价可能不同步，测算仅供参考")

    cand_map: dict[str, dict[str, Any]] = {}
    for bucket in (result.get("scenarios") or {}).values():
        for c in (bucket.get("candidates") or []):
            if c.get("candidate_id"):
                cand_map[str(c["candidate_id"])] = c
        for k_special in ("best_roi", "best_expected"):
            sp = bucket.get(k_special)
            if isinstance(sp, dict) and sp.get("candidate_id"):
                cand_map[str(sp["candidate_id"])] = sp

    plan_id = "rng_" + secrets.token_hex(8)
    result["plan_id"] = plan_id
    cache = _plan_store(rt)
    now_mono = time.monotonic()
    with rt._range_lock:
        expired_keys = [k for k, v in cache.items() if now_mono - float(v.get("ts") or 0) > 300.0]
        for k in expired_keys:
            cache.pop(k, None)
        cache[plan_id] = {
            "ts": now_mono,
            "symbol": sym,
            "spot": spot,
            "low_price": low_px,
            "high_price": high_px,
            "cand_map": cand_map,
            "result": result,
        }
    return result


def preview_range_order(
    rt: Any,
    raw: dict[str, Any],
    *,
    ai_initiated: bool = False,
    ai_run_id: str = "",
) -> dict[str, Any]:
    """把高低点测算选定合约与执行方式转为受服务端预览锁定的票据，绝不绕过确认直接报单。"""
    data = dict(raw or {})
    sym = clean_symbol(data.get("symbol"))
    if not sym:
        return {"ok": False, "message": "缺少股票代码"}

    plan_id = str(data.get("plan_id") or "").strip()
    candidate_id = str(data.get("candidate_id") or "").strip()
    cand_snap: dict[str, Any] | None = None
    snap_spot = 0.0
    plan_low = 0.0
    plan_high = 0.0
    if plan_id:
        cache = _plan_store(rt)
        with rt._range_lock:
            cached = cache.get(plan_id)
        if not cached or time.monotonic() - float(cached.get("ts") or 0) > 300.0:
            return {"ok": False, "message": "测算方案已过期或不存在，请重新测算后再预览"}
        if str(cached.get("symbol") or "").upper() != sym:
            return {"ok": False, "message": "预览标的与测算方案不一致"}
        snap_spot = float(cached.get("spot") or 0.0)
        plan_low = float(cached.get("low_price") or 0.0)
        plan_high = float(cached.get("high_price") or 0.0)
        cand_map = cached.get("cand_map") or {}
        if candidate_id:
            cand_snap = cand_map.get(candidate_id)
        if cand_snap is None:
            scenarios = (cached.get("result") or {}).get("scenarios") or {}
            for bucket in scenarios.values():
                for c in (bucket.get("candidates") or []):
                    if c.get("candidate_id") == candidate_id:
                        cand_snap = c
                        break
                if cand_snap:
                    break
        if cand_snap is None:
            return {"ok": False, "message": "未找到对应的测算候选合约，请重新测算后再预览"}

    if cand_snap is not None:
        exp_in = str(data.get("expiry") or "").replace("-", "").strip()
        right_in = str(data.get("right") or "").strip().upper()[:1]
        st_in = data.get("strike")
        cid_in = int(data.get("con_id") or 0)
        if exp_in and exp_in != str(cand_snap.get("expiry") or ""):
            return {"ok": False, "message": "到期日与测算候选快照不一致，请重新测算"}
        if right_in and right_in != str(cand_snap.get("right") or ""):
            return {"ok": False, "message": "期权方向与测算候选快照不一致，请重新测算"}
        if st_in not in (None, "", 0) and abs(float(st_in) - float(cand_snap.get("strike") or 0)) > 1e-4:
            return {"ok": False, "message": "行权价与测算候选快照不一致，请重新测算"}
        if cid_in > 0 and int(cand_snap.get("con_id") or 0) > 0 and cid_in != int(cand_snap.get("con_id") or 0):
            return {"ok": False, "message": "合约号与测算候选快照不一致，请重新测算"}
        expiry = str(cand_snap.get("expiry") or "").replace("-", "").strip()
        right = str(cand_snap.get("right") or "").strip().upper()[:1]
        strike = float(cand_snap.get("strike") or 0.0)
        con_id = int(cand_snap.get("con_id") or 0)
    else:
        expiry = str(data.get("expiry") or "").replace("-", "").strip()
        right = str(data.get("right") or "").strip().upper()[:1]
        try:
            strike = float(data.get("strike") or 0.0)
            con_id = int(data.get("con_id") or 0)
        except (TypeError, ValueError):
            return {"ok": False, "message": "期权合约要素格式无效"}

    exit_price_mode = str(data.get("exit_price_mode") or "executable").strip().lower()
    default_sell_snap = (
        (cand_snap or {}).get("sell_price")
        if exit_price_mode == "theoretical"
        else ((cand_snap or {}).get("sell_price_executable") or (cand_snap or {}).get("sell_price") or 0.0)
    )
    try:
        qty = int(data.get("qty") or (cand_snap or {}).get("qty") or 0)
        buy_px = float(data.get("buy_price") or data.get("limit_price") or (cand_snap or {}).get("buy_price") or 0.0)
        sell_px = float(data.get("sell_price") or data.get("take_profit_price") or default_sell_snap or 0.0)
    except (TypeError, ValueError):
        return {"ok": False, "message": "下单数值参数格式无效"}

    if not expiry or right not in {"C", "P"} or strike <= 0:
        return {"ok": False, "message": "缺少期权合约要素（expiry / strike / right）"}
    if qty <= 0:
        return {"ok": False, "message": "委托数量必须明确且大于 0"}
    if buy_px <= 0:
        return {"ok": False, "message": "买入限价必须大于 0"}

    # 0DTE 收盘前 15 分钟截止复检（封堵 15:44 测算、15:46 预览的窗口漏洞）
    now_et = rt.clock.now_et() if hasattr(rt.clock, "now_et") else rt.clock.now_utc()
    today_et_str = now_et.date().strftime("%Y%m%d")
    if expiry == today_et_str:
        rem_0dte, is_0dte_day, past_cutoff = trading_minutes_to_expiry(now_et, expiry)
        if is_0dte_day and (past_cutoff or rem_0dte <= 0):
            return {"ok": False, "message": "0DTE 临近收盘前 15 分钟已停开新仓（或已收盘），禁止生成预览"}

    # 1. 新鲜度与实盘盘口检查（实时拉取最新快照比对）
    fresh_q = rt._book_quote(sym)
    fresh_spot = _spot_from_quote(fresh_q)
    q_status = _quote_top_status(rt, sym, fresh_q)
    if str(getattr(rt.cfg, "account_mode", "")).lower() == "live" and q_status != "REALTIME":
        return {"ok": False, "message": f"实盘模式当前正股行情为 {q_status}，禁止自动推入交易预览"}
    if snap_spot > 0 and fresh_spot > 0:
        drift_pct = abs(fresh_spot - snap_spot) / snap_spot * 100.0
        if drift_pct > 1.0:
            return {"ok": False, "message": f"正股已从测算价 {snap_spot:.2f} 波动至 {fresh_spot:.2f}（偏离 {drift_pct:.2f}% > 1%），请重新测算后再预览"}

    # 2. 业务级重复委托检查（防语音/双击重复挂同合约同方向单）
    allow_dup = bool(data.get("allow_duplicate"))
    if rt.broker.is_connected() and not allow_dup:
        try:
            open_list = list(rt.broker.open_orders() or [])
        except Exception:
            return {"ok": False, "message": "无法读取券商活动挂单，禁止跳过重复单检查"}
        for oo in open_list:
            oo_sym = str(getattr(oo, "symbol", "") or "").upper()
            oo_sec = str(getattr(oo, "sec_type", "") or "").upper()
            oo_cid = int(getattr(oo, "con_id", 0) or 0)
            oo_exp = str(getattr(oo, "expiry", "") or "").replace("-", "")
            oo_st = float(getattr(oo, "strike", 0) or 0)
            oo_r = str(getattr(oo, "right", "") or "").upper()[:1]
            oo_side = str(getattr(oo, "side", "") or "").upper()
            same_contract = (con_id > 0 and oo_cid == con_id) or (
                oo_sym == sym and oo_sec == "OPT" and oo_exp == expiry and abs(oo_st - strike) < 1e-4 and oo_r == right
            )
            if same_contract and oo_side == "BUY":
                return {
                    "ok": False,
                    "duplicate_order": True,
                    "message": f"今日已有 {sym} {expiry} {strike:g}{right} 买入在途单（#{getattr(oo, 'ib_order_id', '')}），请核对或勾选允许加单",
                }

    exec_plan = str(data.get("execution_plan") or "conditional_entry").strip().lower()
    manual_edit_tag = ""
    if cand_snap is not None:
        if abs(buy_px - float(cand_snap.get("buy_price") or buy_px)) > 1e-4 or (
            sell_px > 0 and abs(sell_px - float(default_sell_snap or sell_px)) > 1e-4
        ):
            manual_edit_tag = "[手改价格] "
    utterance = str(data.get("utterance") or f"{manual_edit_tag}高低点区间选权 {sym} {expiry} {strike:g}{right}").strip()[:120]

    payload: dict[str, Any] = {
        "symbol": sym,
        "sec_type": "OPT",
        "side": "BUY",
        "intent": "open",
        "qty": qty,
        "order_type": "LMT",
        "limit_price": buy_px,
        "expiry": expiry,
        "strike": strike,
        "right": right,
        "tif": "DAY",
        "outside_rth": False,
        "source": "ai_preview" if ai_initiated else "ticket",
        "utterance": utterance,
    }
    if con_id > 0:
        payload["con_id"] = con_id

    def _resolve_entry_und_trig() -> tuple[dict[str, Any] | None, str]:
        trig = data.get("underlying_trigger") or (cand_snap or {}).get("underlying_trigger")
        if isinstance(trig, dict) and trig.get("price") not in (None, ""):
            trig_px = float(trig["price"])
            trig_op = str(trig.get("op") or ("le" if right == "C" else "ge")).lower()
            if fresh_spot > 0 and ((trig_op == "le" and fresh_spot <= trig_px) or (trig_op == "ge" and fresh_spot >= trig_px)):
                payload["utterance"] = f"[条件已即时满足现价{fresh_spot:.2f}] {utterance}"[:120]
            return {
                "op": trig_op,
                "price": trig_px,
                "trigger_method": int(trig.get("trigger_method") or 3),
            }, ""
        low_fb = float(data.get("low_price") or plan_low or 0.0)
        high_fb = float(data.get("high_price") or plan_high or 0.0)
        t_px = low_fb if right == "C" else high_fb
        if t_px <= 0:
            return None, "正股到点条件买入需指定触发目标价"
        return {"op": "le" if right == "C" else "ge", "price": t_px, "trigger_method": 3}, ""

    if exec_plan == "bracket_auto_exit":
        try:
            sl_px = float(data.get("stop_loss_price") or 0.0)
            sl_lmt = float(data.get("stop_loss_limit") or sl_px)
            sl_und_px = float(data.get("stop_loss_underlying_price") or 0.0)
        except (TypeError, ValueError):
            return {"ok": False, "message": "止损价格格式无效"}
        if sell_px <= buy_px:
            return {"ok": False, "message": "目标卖出止盈价必须高于买入价"}
        payload["take_profit"] = True
        payload["take_profit_price"] = sell_px
        tp_und_px = float(data.get("take_profit_underlying_price") or 0.0)
        if tp_und_px > 0:
            payload["take_profit_underlying_trigger"] = {
                "op": "ge" if right == "C" else "le",
                "price": tp_und_px,
                "trigger_method": 3,
            }
        if sl_und_px > 0 and sl_px > 0:
            return {"ok": False, "message": "正股触发止损与期权止损触发价请二选一，不可同时传入"}
        if sl_und_px > 0:
            if float(data.get("stop_loss_limit") or 0.0) <= 0:
                return {"ok": False, "message": "正股触价止损 LMT 必须提供明确的保护卖出限价，禁止系统代猜止损"}
            payload["stop_loss"] = True
            payload["stop_loss_order_type"] = "LMT"
            payload["stop_loss_limit"] = float(data["stop_loss_limit"])
            payload["stop_loss_underlying_trigger"] = {
                "op": "le" if right == "C" else "ge",
                "price": sl_und_px,
                "trigger_method": 3,
            }
        else:
            if sl_px <= 0:
                return {"ok": False, "message": "立即限价+自动平仓括号单必须提供明确的期权止损触发价，禁止系统代猜止损"}
            payload["stop_loss"] = True
            payload["stop_loss_order_type"] = "STP LMT"
            payload["stop_loss_price"] = sl_px
            payload["stop_loss_limit"] = sl_lmt
    elif exec_plan == "conditional_bracket":
        ent_trig, ent_err = _resolve_entry_und_trig()
        if ent_err or ent_trig is None:
            return {"ok": False, "message": ent_err or "缺少入场正股触发价"}
        if sell_px <= buy_px:
            return {"ok": False, "message": "目标卖出止盈限价必须高于买入限价"}
        tp_exit_snap = (cand_snap or {}).get("exit_underlying_trigger") or {}
        try:
            tp_und_px = float(
                data.get("take_profit_underlying_price")
                or ((data.get("take_profit_underlying_trigger") or {}).get("price") if isinstance(data.get("take_profit_underlying_trigger"), dict) else 0)
                or tp_exit_snap.get("price")
                or (plan_high if right == "C" else plan_low)
                or 0.0
            )
        except (TypeError, ValueError):
            return {"ok": False, "message": "止盈正股触发价格式无效"}
        if tp_und_px <= 0:
            return {"ok": False, "message": "双向正股触发联单必须明确止盈正股触发价"}

        payload["underlying_trigger"] = ent_trig
        payload["take_profit"] = True
        payload["take_profit_price"] = sell_px
        payload["take_profit_underlying_trigger"] = {
            "op": "ge" if right == "C" else "le",
            "price": tp_und_px,
            "trigger_method": 3,
        }

        # 0DTE 默认附加盘中入场截止时间（防尾盘 15:30 后被动成交无法日内了结），可显式关闭
        if expiry == today_et_str:
            cutoff_cfg = data.get("entry_cutoff_et", "15:30")
            cutoff_str = str(cutoff_cfg or "").strip()
            if cutoff_str:
                hhmm = cutoff_str[:5]
                cur_hhmm = now_et.strftime("%H:%M")
                if cur_hhmm < hhmm:
                    payload["conditions"] = [{"k": "time", "op": "le", "v": f"{today_et_str} {hhmm}:00 US/Eastern", "conj": "and"}]

        try:
            sl_und_px = float(
                data.get("stop_loss_underlying_price")
                or ((data.get("stop_loss_underlying_trigger") or {}).get("price") if isinstance(data.get("stop_loss_underlying_trigger"), dict) else 0)
                or 0.0
            )
            sl_px = float(data.get("stop_loss_price") or 0.0)
            sl_lmt_raw = float(data.get("stop_loss_limit") or 0.0)
        except (TypeError, ValueError):
            return {"ok": False, "message": "止损参数格式无效"}
        if sl_und_px > 0 and sl_px > 0:
            return {"ok": False, "message": "正股触发止损（LMT）与期权自身止损（STP LMT）请二选一，不可同时传入"}
        if sl_und_px > 0:
            if sl_lmt_raw <= 0:
                return {"ok": False, "message": "选择正股触价止损 LMT 时必须填写明确的期权保护卖出限价，禁止系统代猜"}
            payload["stop_loss"] = True
            payload["stop_loss_order_type"] = "LMT"
            payload["stop_loss_limit"] = sl_lmt_raw
            payload["stop_loss_underlying_trigger"] = {
                "op": "le" if right == "C" else "ge",
                "price": sl_und_px,
                "trigger_method": 3,
            }
        elif sl_px > 0:
            payload["stop_loss"] = True
            payload["stop_loss_order_type"] = "STP LMT"
            payload["stop_loss_price"] = sl_px
            payload["stop_loss_limit"] = sl_lmt_raw if sl_lmt_raw > 0 else sl_px
        elif expiry == today_et_str and not bool(data.get("allow_no_stop_0dte")):
            return {
                "ok": False,
                "need_stop_confirm": True,
                "message": "0DTE 末日周期未设止损风险极高，请先配置止损腿或显式勾选确认不设止损",
            }
    elif exec_plan == "conditional_entry":
        ent_trig, ent_err = _resolve_entry_und_trig()
        if ent_err or ent_trig is None:
            return {"ok": False, "message": ent_err or "正股到点条件买入需指定触发目标价"}
        payload["underlying_trigger"] = ent_trig
        if sell_px > 0:
            payload["planned_take_profit_price"] = sell_px
    else:
        return {"ok": False, "message": f"未知执行方案：{exec_plan}"}

    res = rt.order_ticket_preview(payload, ai_initiated=ai_initiated, ai_run_id=ai_run_id)
    if res.get("ok") and sell_px > 0 and exec_plan == "conditional_entry":
        sheet = res.get("sheet") or {}
        rows = list(sheet.get("rows") or [])
        rows.append(["计划卖出目标", f"成交后建议挂 SELL LMT {sell_px:.2f}（需成交后二次确认防悬空）"])
        sheet["rows"] = rows
    return res
