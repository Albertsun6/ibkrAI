"""期权链 T 型报价视图、视口租约同步与纯内存推送模块（从 engine_order_ticket.py 拆出）。"""

from __future__ import annotations

from datetime import date
from typing import Any


def option_chain_view(
    rt: Any,
    symbol: str,
    expiry: str = "",
    *,
    center_strike: float = 0.0,
    owner: str = "",
    takeover: bool = True,
    strict_expiry: bool = False,
    window: int = 16,
    one_shot: bool = False,
    cache_only: bool = False,
    timeout: float | None = None,
) -> dict:
    """返回标的期权链到期日列表与当前选中到期日的 T 型报价（真值目录过滤、ATM 向外开流、持仓标记与主池租约）。"""
    from ibkr_engine.ib.option_catalog import option_session_meta
    from ibkr_engine.order_ticket import clean_symbol

    sym = clean_symbol(symbol)
    if not sym:
        return {"ok": False, "message": "标的要填美股代码"}
    params_fn = getattr(rt.broker, "option_chain_params", None)
    if not callable(params_fn):
        return {"ok": False, "message": "当前连接不支持期权链查询"}
    stk_quote = rt._book_quote(sym)
    und_last = float(getattr(stk_quote, "last", 0) or 0) if stk_quote is not None else 0.0
    params = params_fn(sym)
    if params.get("error") or not params.get("expirations"):
        return {
            "ok": False,
            "symbol": sym,
            "expirations": [],
            "rows": [],
            "message": str(params.get("error") or "没有期权链数据"),
        }
    now_et = rt.clock.now_et() if hasattr(rt.clock, "now_et") else rt.clock.now_utc()
    today = now_et.date()
    sess_meta = option_session_meta(now_et)
    exp_items: list[dict] = []
    for raw_exp in params.get("expirations") or []:
        s = str(raw_exp).replace("-", "")
        if len(s) != 8 or not s.isdigit():
            continue
        try:
            d = date(int(s[:4]), int(s[4:6]), int(s[6:8]))
        except ValueError:
            continue
        dte = (d - today).days
        if dte < 0:
            continue
        exp_items.append({"value": s, "label": f"{s[:4]}-{s[4:6]}-{s[6:8]} ({dte}D)", "dte": dte})
    if not exp_items:
        return {"ok": False, "symbol": sym, "expirations": [], "rows": [], "message": "没有未到期合约"}
    want_exp = str(expiry or "").replace("-", "").strip()
    if want_exp and not any(item["value"] == want_exp for item in exp_items):
        if strict_expiry:
            return {
                "ok": False,
                "symbol": sym,
                "expirations": exp_items,
                "expiry": want_exp,
                "rows": [],
                "message": f"{sym} 没有到期日 {want_exp} 的期权链",
            }
        want_exp = exp_items[0]["value"]
    elif not want_exp:
        want_exp = exp_items[0]["value"]
    selected_dte = next((item["dte"] for item in exp_items if item["value"] == want_exp), 0)

    series_map = params.get("series_by_expiry") or {}
    exp_series = series_map.get(want_exp) if isinstance(series_map, dict) else None
    all_strikes = sorted(
        float(x)
        for x in ((exp_series.get("strikes") if isinstance(exp_series, dict) and exp_series.get("strikes") else None) or params.get("strikes") or [])
    )
    strikes_verified = False
    contracts_by_leg: dict[tuple[float, str], dict[str, Any]] | None = None
    cat_fn = getattr(rt.broker, "option_expiry_catalog", None)
    if callable(cat_fn):
        try:
            cat = cat_fn(
                sym,
                want_exp,
                underlying_con_id=int(params.get("underlying_con_id") or 0),
                timeout=0.0 if cache_only else 2.2,
            )
            if isinstance(cat, dict) and cat.get("verified") and cat.get("strikes"):
                all_strikes = sorted(float(x) for x in cat["strikes"])
                contracts_by_leg = dict(cat.get("contracts") or {})
                strikes_verified = True
        except Exception:
            pass

    atm_strike = None
    if all_strikes and und_last > 0:
        atm_strike = all_strikes[min(range(len(all_strikes)), key=lambda i: abs(all_strikes[i] - und_last))]
    try:
        want_center = float(center_strike or 0.0)
    except (TypeError, ValueError):
        want_center = 0.0
    win = max(4, min(16, int(window or 16)))
    half = win // 2
    lo = 0
    hi = len(all_strikes)
    if all_strikes:
        if want_center > 0:
            target_idx = min(range(len(all_strikes)), key=lambda i: abs(all_strikes[i] - want_center))
        elif und_last > 0:
            target_idx = min(range(len(all_strikes)), key=lambda i: abs(all_strikes[i] - und_last))
        else:
            target_idx = len(all_strikes) // 2
        lo = max(0, target_idx - half)
        hi = min(len(all_strikes), lo + win)
        lo = max(0, hi - win)
        sliced = all_strikes[lo:hi]
    else:
        sliced = []

    held_map: dict[str, dict[str, float]] = {}
    if rt.broker.is_connected():
        try:
            for pos in rt.broker.positions() or []:
                if (
                    str(getattr(pos, "symbol", "") or "").upper() == sym
                    and str(getattr(pos, "sec_type", "") or "").upper() == "OPT"
                    and str(getattr(pos, "expiry", "") or "").replace("-", "") == want_exp
                    and abs(float(getattr(pos, "qty", 0) or 0)) > 1e-9
                ):
                    st_key = f"{float(getattr(pos, 'strike', 0) or 0):g}"
                    r_key = str(getattr(pos, "right", "") or "").upper()[:1]
                    if r_key in {"C", "P"}:
                        held_map.setdefault(st_key, {})[r_key] = float(pos.qty)
        except Exception:
            pass

    qres: dict[str, Any] = {"rows": [], "md_type": 0}
    if cache_only:
        cfn = getattr(rt.broker, "option_chain_cached_quotes", None)
        if callable(cfn):
            qres = cfn(sym, want_exp, sliced, owner=owner, max_strikes=win)
        else:
            qfn = getattr(rt.broker, "option_chain_quotes", None)
            if callable(qfn):
                try:
                    qres = qfn(sym, want_exp, sliced, timeout=0.0, owner=owner, takeover=False, one_shot=False, max_strikes=win)
                except TypeError:
                    qres = qfn(sym, want_exp, sliced)
    else:
        qfn = getattr(rt.broker, "option_chain_quotes", None)
        if callable(qfn):
            ref_px = want_center if want_center > 0 else und_last
            kw_extra: dict[str, Any] = {
                "owner": owner,
                "takeover": takeover,
                "one_shot": one_shot,
                "max_strikes": win,
                "ref_price": ref_px,
                "contracts_by_leg": contracts_by_leg,
            }
            if timeout is not None:
                kw_extra["timeout"] = float(timeout)
            try:
                qres = qfn(sym, want_exp, sliced, **kw_extra)
            except TypeError:
                try:
                    qres = qfn(
                        sym,
                        want_exp,
                        sliced,
                        owner=owner,
                        takeover=takeover,
                        one_shot=one_shot,
                        max_strikes=win,
                    )
                except TypeError:
                    try:
                        qres = qfn(sym, want_exp, sliced, owner=owner, takeover=takeover)
                    except TypeError:
                        qres = qfn(sym, want_exp, sliced)

    rows_by_strike = {round(float(r["strike"]), 4): r for r in (qres.get("rows") or [])}
    rows: list[dict] = []
    throttled_count = 0
    latest_bbo_at = ""
    for st in sliced:
        item = rows_by_strike.get(round(st, 4)) or {"strike": st, "call": {}, "put": {}}
        for side_key in ("call", "put"):
            leg = dict(item.get(side_key) or {})
            if contracts_by_leg:
                c_meta = contracts_by_leg.get((round(st, 4), "C" if side_key == "call" else "P"))
                if c_meta:
                    if int(c_meta.get("con_id") or 0) > 0:
                        leg.setdefault("con_id", int(c_meta["con_id"]))
                    if c_meta.get("min_tick"):
                        leg.setdefault("min_tick", float(c_meta["min_tick"]))
            bid = float(leg.get("bid") or 0)
            ask = float(leg.get("ask") or 0)
            olast = float(leg.get("last") or 0)
            if bid > 0 and ask > 0 and ask >= bid:
                mid = round((bid + ask) / 2.0, 4)
                leg["mid"] = round(mid, 2) if abs(mid - round(mid, 2)) < 1e-6 else mid
                leg["spread_pct"] = round((ask - bid) / mid * 100.0, 1) if mid > 0 else None
            else:
                leg.pop("mid", None)
                leg["spread_pct"] = None
            if not leg.get("quote_status"):
                if leg.get("throttled"):
                    leg["quote_status"] = "throttled"
                elif bid > 0 and ask > 0 and ask >= bid:
                    leg["quote_status"] = "ok"
                elif bid > 0 or ask > 0 or olast > 0:
                    leg["quote_status"] = "partial"
                elif leg.get("error"):
                    leg["quote_status"] = "error"
                elif leg.get("bid_state") == "no_quote" or leg.get("ask_state") == "no_quote" or leg.get("close") or leg.get("model_px"):
                    leg["quote_status"] = "no_market"
                else:
                    leg["quote_status"] = "none"
            if leg.get("quote_status") == "throttled":
                throttled_count += 1
            if not leg.get("quote_at") and leg.get("bbo_at"):
                leg["quote_at"] = str(leg["bbo_at"])
            elif not leg.get("quote_at") and leg.get("updated_at"):
                leg["quote_at"] = str(leg["updated_at"])
            leg.setdefault("quote_at", "")
            cand_ts = str(leg.get("bbo_at") or leg.get("quote_at") or "")
            if cand_ts and cand_ts > latest_bbo_at:
                latest_bbo_at = cand_ts
            item[side_key] = leg
        st_held = held_map.get(f"{st:g}")
        if st_held:
            item["held"] = st_held
        rows.append(item)
    lower_center = all_strikes[max(0, lo - half)] if lo > 0 else None
    upper_center = all_strikes[min(len(all_strikes) - 1, hi + max(0, half - 1))] if hi < len(all_strikes) else None
    msg = str(qres.get("error") or "")
    if not msg and throttled_count > 0:
        msg = "部分远端行权价受行情线或速率保护暂未展开，平值核心档已优先加载"
    quote_at_out = latest_bbo_at or str(qres.get("quote_at") or (qres.get("fetched_at") if one_shot else "") or "")
    out = {
        "ok": True,
        "symbol": sym,
        "underlying_con_id": int(params.get("underlying_con_id") or 0),
        "underlying_last": und_last or None,
        "expirations": exp_items[:24],
        "selected_expiry": want_exp,
        "selected_dte": selected_dte,
        "atm_strike": atm_strike,
        "center_strike": sliced[len(sliced) // 2] if sliced else None,
        "window": win,
        "one_shot": bool(one_shot),
        "market_open": bool(sess_meta["market_open"]),
        "session_label_zh": str(sess_meta["session_label_zh"]),
        "strikes_verified": bool(strikes_verified),
        "throttled_count": throttled_count,
        "quote_at": quote_at_out,
        "fetched_at": str(qres.get("fetched_at") or ""),
        "window_start": lo,
        "window_end": hi,
        "all_strikes_count": len(all_strikes),
        "has_lower": lo > 0,
        "has_upper": hi < len(all_strikes),
        "lower_center": lower_center,
        "upper_center": upper_center,
        "held_map": held_map,
        "md_type": int(qres.get("md_type") or 0),
        "owner": str(qres.get("owner") or owner or ""),
        "owner_conflict": bool(qres.get("owner_conflict")),
        "rows": rows,
        "message": msg,
    }
    if cache_only and not qres.get("owner_conflict") and (qres.get("pool_missing") or int(qres.get("missing_legs") or 0) > 0):
        out["_pool_needs_sync"] = True
    return out


def sync_option_chain_viewport(
    rt: Any,
    *,
    tab_id: str,
    symbol: str,
    expiry: str = "",
    center_strike: float = 0.0,
    window: int = 10,
    takeover: bool = True,
) -> dict:
    """供只读 WS 声明期权链视口租约：短超时差分开撤流，不阻塞事件循环。"""
    owner = f"{str(tab_id or '').strip()}_chain_tab" if str(tab_id or "").strip() else "ws_chain_tab"
    return option_chain_view(
        rt,
        symbol,
        expiry=expiry,
        center_strike=center_strike,
        owner=owner,
        takeover=takeover,
        window=max(4, min(16, int(window or 10))),
        one_shot=False,
        cache_only=False,
        timeout=0.2,
    )


def build_option_chain_push(
    rt: Any,
    *,
    tab_id: str,
    symbol: str,
    expiry: str = "",
    center_strike: float = 0.0,
    window: int = 10,
) -> dict | None:
    """供只读 WS 推送泵纯内存读取当前期权视口状态（零 IB 出站、零阻塞）。"""
    owner = f"{str(tab_id or '').strip()}_chain_tab" if str(tab_id or "").strip() else "ws_chain_tab"
    win = max(4, min(16, int(window or 10)))
    res = option_chain_view(
        rt, symbol, expiry=expiry, center_strike=center_strike,
        owner=owner, takeover=False, window=win, one_shot=False, cache_only=True,
    )
    if not isinstance(res, dict) or not res.get("ok"):
        return None
    if res.pop("_pool_needs_sync", False) and not res.get("owner_conflict"):
        healed = option_chain_view(
            rt, symbol, expiry=expiry, center_strike=center_strike,
            owner=owner, takeover=False, window=win, one_shot=False, cache_only=False, timeout=0.0,
        )
        if isinstance(healed, dict) and healed.get("ok"):
            healed.pop("_pool_needs_sync", None)
            res = healed
    return res


def release_option_chain(rt: Any, owner: str = "") -> dict:
    fn = getattr(rt.broker, "release_option_chain_pool", None)
    if not callable(fn):
        return {"ok": True, "released": 0}
    try:
        cnt = fn(owner=owner)
    except TypeError:
        cnt = fn()
    return {"ok": True, "released": int(cnt or 0)}
