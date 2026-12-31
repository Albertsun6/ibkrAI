"""IbapiBroker IB 错误路由、农场告警与延时降级自愈 Mixin（从 ibapi_session.py 拆出）。"""

from __future__ import annotations

import logging
import time
from typing import Any

from ibkr_engine.api_health import _is_hmds_connected_notice
from ibkr_engine.constants import (
    ACCOUNT_SUMMARY_HARD_CAP,
    IB_ERR_ACCOUNT_SUMMARY_MAX,
    IB_ERR_CLIENTID_IN_USE,
    IB_ERR_CONNECTIVITY_LOST,
    IB_ERR_CONNECTIVITY_RESTORED_DATA_KEPT,
    IB_ERR_CONNECTIVITY_RESTORED_DATA_LOST,
    IB_ERR_DELAYED_SWITCH,
    IB_ERR_FARM_BROKEN,
    IB_ERR_FARM_OK,
    IB_ERR_MAX_TICKERS,
    IB_ERR_PACING,
    IB_ERR_READONLY_REJECT,
    IB_ERR_SECDEF_FARM_BROKEN,
    MKT_DATA_DELAYED_FROZEN,
    MKT_DATA_FROZEN,
)
from ibkr_engine.ib.readonly import is_readonly_confirmation, parse_ib_error

log = logging.getLogger("ibkr_engine.ib")


class IbapiErrorsAlarmsMixin:
    def on_ib_error(self, *args: Any, **kwargs: Any) -> None:
        req_id, code, message = parse_ib_error(*args, **kwargs)
        now = time.monotonic()
        if req_id is not None and self._handle_ib_news_error(int(req_id), int(code), str(message or "")):
            return
        if int(code) == 502:
            self._saw_502_on_connect = True
            self.freeze_detector.note_tcp_refused()
            self.monitor.clear_alarm("gateway-frozen")
        handled_order = False
        if req_id is not None and int(req_id) > 0:
            rid = int(req_id)
            msg_str = str(message or "")
            if self._handle_whatif_error(rid, int(code), msg_str):
                handled_order = True
            elif self._note_order_ack_error(rid, int(code), msg_str):
                handled_order = True
        if is_readonly_confirmation(code, message):
            first = False
            with self._lock:
                if not self._readonly_confirmed:
                    self._readonly_confirmed = True
                    first = True
            self.monitor.note_error(code, key="readonly-321", message=f"321 只读确认：{message}", kind="hint")
            if first:
                log.info("Read-Only API 已确认（error %s req=%s）：%s", code, req_id, message)
            return
        if handled_order:
            err_txt = f"{code} {message}".strip()
            self.note_order_message(int(req_id), err_txt)
            if int(code) in {200, 201, 203} or (204 <= int(code) < 300):
                self._attach_order_reject(int(req_id), err_txt)
            self.api_health.record_ib_error(code, message, req_id=req_id, symbol="")
            log.warning("ibapi order error req=%s code=%s %s", req_id, code, message)
            if int(code) == 103:  # 单号重复：别的程序用到更大的号了。重新问一次，下一张就能发
                self._send("reqIds", -1)
            return
        if req_id is not None and req_id >= 0 and self._symbol_search_error(int(req_id), code, message):
            return
        if req_id is not None and req_id >= 0 and self._opt_param_error(int(req_id), code, message):
            return
        if req_id is not None and req_id >= 0 and self._chat_contract_error(int(req_id), code, message):
            return
        if code in (300, 10168) and req_id is not None and int(req_id) > 0 and int(req_id) != self._book_tape_req:
            cancelled_method = self._consume_recent_cancel(int(req_id), now)
            if cancelled_method is not None:
                self._suppressed_late_cancel_errors += 1
                log.debug("忽略已取消行情/逐笔的迟到回报 req=%s method=%s code=%s count=%s", req_id, cancelled_method, code, self._suppressed_late_cancel_errors)
                return
        if int(code) in (162, 366) and req_id is not None and int(req_id) > 0:
            cancelled_method = self._consume_recent_cancel(int(req_id), now)
            low_msg = str(message or "").lower()
            if (
                cancelled_method in {"cancelHistoricalData", "cancelScannerSubscription"}
                or "historical data query cancelled" in low_msg
                or "scanner subscription cancelled" in low_msg
            ):
                if self.detail.owns(int(req_id)):
                    self.detail.drop_cancelled_req(int(req_id))
                self._suppressed_late_cancel_errors += 1
                log.debug(
                    "忽略已取消查询/扫描的迟到回报 req=%s method=%s code=%s count=%s",
                    req_id,
                    cancelled_method or "cancelHistoricalData",
                    code,
                    self._suppressed_late_cancel_errors,
                )
                return
        if int(code) == 365 and req_id is not None and int(req_id) > 0:
            rid = int(req_id)
            cancelled_method = self._consume_recent_cancel(rid, now)
            low_msg = str(message or "").lower()
            with self._lock:
                active_scanner = rid in getattr(self, "_scanner_reqs", {})
            if cancelled_method == "cancelScannerSubscription" or (
                not active_scanner and "no scanner subscription found" in low_msg
            ):
                self._suppressed_late_cancel_errors += 1
                log.debug(
                    "忽略已取消扫描器的迟到回报 req=%s method=%s code=%s count=%s",
                    req_id,
                    cancelled_method or "cancelScannerSubscription",
                    code,
                    self._suppressed_late_cancel_errors,
                )
                return
        if req_id is not None and int(req_id) > 0 and self._on_scanner_error(int(req_id), int(code), message):
            return
        if self._note_book_error(req_id, code, message, now=now):
            book_hint = int(code) in {200, 354, 478, 10089, 10090, 10092, 10167, 10186, 10189, 10190}
            self.monitor.note_error(code, key=f"book-{code}", message=f"盘口 req={req_id}：{message}", kind="hint" if book_hint else "alarm")
            return
        if req_id is not None and req_id >= 0:
            handled, label = self.detail.on_error_with_label(req_id, code, message)
            if handled:
                tag = label or f"req={req_id}"
                from ibkr_engine.ib.detail_feed import is_early_benign_detail_error
                is_bg_200 = int(code) in (200, 478) or is_early_benign_detail_error(label, code, message)
                self.monitor.note_error(code, key=f"detail-{code}", message=f"详情页请求 {tag} req={req_id}：{message}", kind="hint" if is_bg_200 else "alarm", detail_label=label)
                log.info("详情页请求 %s req=%s code=%s %s", label or "-", req_id, code, message)
                return
        if code == IB_ERR_ACCOUNT_SUMMARY_MAX:
            self._acct_summary_live = max(self._acct_summary_live, ACCOUNT_SUMMARY_HARD_CAP)
            self.monitor.note_error(322, key="err-322", message=message)
            log.warning("ibapi error req=%s code=322 %s", req_id, message)
            return
        if code == IB_ERR_PACING:
            self.monitor.note_error(100, key="err-100", message=message)
            log.warning("ibapi pacing 100：%s", message)
            return
        if code == IB_ERR_MAX_TICKERS and req_id is not None and int(req_id) > 0:
            hit_page = self._release_page_market_line(int(req_id))
            hit_opt = False if hit_page else self._release_opt_market_line(int(req_id))
            if hit_page or hit_opt:
                if hit_opt:
                    with self._lock:
                        self._mkt_line_cap = max(0, min(95, int(self._used_market_lines_locked())))
                        self._mkt_line_cap_ts = now
                self.monitor.note_error(101, key="err-101", message=message or "行情线数已满")
                log.warning("行情线数已满，退回行情订阅 req=%s %s", req_id, message)
                return
        if req_id is not None and int(req_id) > 0 and self._opt_pool_error(int(req_id), code, message):
            return
        if code == IB_ERR_CLIENTID_IN_USE:
            self.monitor.note_error(326, key="err-326", message="clientId 已被占用，不会轮换 id")
            log.error("clientId=%s 已被占用（326）。不会改 id，退避后重试。", self.cfg.ib_view_client_id)
            self.monitor.backoff_until = now + max(self.cfg.reconnect_initial_sec, 5.0)
            return
        if code == IB_ERR_CONNECTIVITY_LOST:
            with self._lock:
                self._degraded = True
                self._us_mkt_degraded = True
            self.monitor.note_error(1100, key="err-1100", message="与 IBKR 的连接丢失（1100）", kind="severe")
            log.warning("1100 连接丢失，进入降级")
            return
        if code == IB_ERR_CONNECTIVITY_RESTORED_DATA_LOST:
            with self._lock:
                self._degraded = False
                self._us_mkt_degraded = self._is_us_mkt_degraded_locked()
            self._unsubscribed_354_until.clear()
            self._mkt_line_cap = None
            self._mkt_line_cap_ts = None
            self.monitor.clear_alarm("err-1100", retire=False)
            self.api_health.note_connectivity_restored()
            log.warning("1101 连接恢复但数据丢失，重订流并对账")
            self._resubscribe_after_data_loss(now)
            self._news_on_reconnect_1101()
            return
        if code == IB_ERR_CONNECTIVITY_RESTORED_DATA_KEPT:
            with self._lock:
                self._degraded = False
                self._us_mkt_degraded = self._is_us_mkt_degraded_locked()
            self._unsubscribed_354_until.clear()
            self._mkt_line_cap = None
            self._mkt_line_cap_ts = None
            self.monitor.clear_alarm("err-1100", retire=False)
            self.api_health.note_connectivity_restored()
            log.info("1102 连接恢复且数据仍在，不重订行情，补拉未成交单")
            self.request_open_orders(now=now, force=True)
            self._recover_degraded_streams(now)
            return
        if code in IB_ERR_FARM_OK:
            with self._lock:
                self._clear_farm_down_locked(int(code), message)
                if code == 2158:
                    self._secdef_farm_down_since = None
            if code == 2104:
                self._unsubscribed_354_until.clear()
                self._mkt_line_cap = None
                self._mkt_line_cap_ts = None
                self._recover_degraded_streams(now)
            elif code == 2158:
                self._opt_contract_neg_cache.clear()
                self._opt_expiry_catalog_cache.clear()
            log.info("ibapi farm ok code=%s %s", code, message)
            return
        if int(code) in (2107, 2108):
            broken_code = 2105 if int(code) == 2107 else 2103
            with self._lock:
                self._clear_farm_down_locked(int(code), message, broken_override=broken_code)
            if broken_code == 2103:
                self._recover_degraded_streams(now)
            log.info("ibapi farm on-demand code=%s %s", code, message)
            return
        if int(code) == 2119 or _is_hmds_connected_notice(code, message):
            log.info("ibapi farm/hmds connecting or restored code=%s %s", code, message)
            return
        if int(code) == IB_ERR_SECDEF_FARM_BROKEN:
            with self._lock:
                if self._secdef_farm_down_since is None:
                    self._secdef_farm_down_since = now
            self.api_health.record_ib_error(code, message, req_id=req_id)
            log.warning("ibapi secdef farm broken code=%s %s", code, message)
            return
        if code in IB_ERR_FARM_BROKEN:
            with self._lock:
                self._note_farm_broken_locked(int(code), message, now)
            log.warning("ibapi farm broken code=%s %s", code, message)
            return
        if int(code) == 10106 and (req_id is None or int(req_id) < 0) and "readonly" in str(message or "").lower():
            self.api_health.record_ib_error(code, message, req_id=req_id)
            log.info("ibapi info req=%s code=10106 %s", req_id, message)
            return
        if code in IB_ERR_DELAYED_SWITCH:
            req_i = int(req_id) if req_id is not None else -1
            sym = ""
            if req_i > 0:
                with self._lock:
                    sym = self._req_symbols.get(req_i, "") or self._overnight_req.get(req_i, "")
            if self.api_health.note_354_and_should_escalate(req_i, sym, now_mono=now):
                self._switch_delayed_once(now, message)
                self.api_health.record_ib_error(code, message, req_id=req_i, symbol=sym, auto_fix_applied="升级全局延时冻结通道(MKT_DATA_DELAYED_FROZEN)")
            else:
                release_page_req = False
                with self._lock:
                    self._md_by_req[req_i] = MKT_DATA_DELAYED_FROZEN
                    if sym and (not self._degraded) and (not self._farm_down_since):
                        self._unsubscribed_354_until[sym] = now + 1800.0
                        for owned_map in (self._watch_owned, self._picks_owned, self._index_owned):
                            if owned_map.get(sym) == req_i:
                                owned_map.pop(sym, None)
                                release_page_req = True
                        if release_page_req and self._req_symbols.get(req_i) == sym:
                            self._req_symbols.pop(req_i, None)
                            self._degraded_mkt_reqs.discard(req_i)
                if release_page_req and req_i > 0:
                    self._send("cancelMktData", req_i, now=now)
                self.api_health.record_ib_error(code, message, req_id=req_i, symbol=sym, auto_fix_applied="单流隔离(不降级全局实时通道)")
                log.info("单流 %s(%s) 无实时权限(%s)，已单流隔离不降级全局实时通道：%s", sym or "-", req_i, code, message)
            return
        if code == IB_ERR_READONLY_REJECT:
            self.monitor.note_error(321, key="err-321-other", message=message)
            log.info("ibapi error req=%s code=321 %s", req_id, message)
            return
        if code in (300, 10168) and req_id is not None and int(req_id) > 0:
            cancelled_method = self._consume_recent_cancel(int(req_id), now)
            if cancelled_method is not None:
                self._suppressed_late_cancel_errors += 1
                log.debug("忽略已取消行情的迟到回报 req=%s method=%s code=%s count=%s", req_id, cancelled_method, code, self._suppressed_late_cancel_errors)
                return
        if req_id is not None and int(req_id) > 0 and (message or "").strip():
            err_txt = f"{code} {message}".strip()
            self.note_order_message(int(req_id), err_txt)
            if int(code) in {200, 201, 203} or (204 <= int(code) < 300):
                self._attach_order_reject(int(req_id), err_txt)
        sym_hint = ""
        if req_id is not None and int(req_id) > 0:
            with self._lock:
                sym_hint = self._req_symbols.get(int(req_id), "")
        self.api_health.record_ib_error(code, message, req_id=req_id, symbol=sym_hint)
        log.warning("ibapi error req=%s code=%s %s", req_id, code, message)

    def check_farm_alarms(self, now: float | None = None) -> None:
        t = time.monotonic() if now is None else now
        limit = float(self.cfg.farm_down_alarm_sec)
        with self._lock:
            for code, since in list(self._farm_down_since.items()):
                key = f"farm-down-{code}"
                if t - since >= limit and not self.monitor.has_alarm(key):
                    self.monitor.note_error(
                        code,
                        key=key,
                        message=f"行情农场 {code} 已中断超过 {limit:.0f}s",
                    )
            if (
                self._secdef_farm_down_since is not None
                and (t - self._secdef_farm_down_since >= limit)
                and not self.monitor.has_alarm("farm-down-2157")
            ):
                self.monitor.note_error(
                    IB_ERR_SECDEF_FARM_BROKEN,
                    key="farm-down-2157",
                    message=f"合约定义农场 2157 已中断超过 {limit:.0f}s",
                )

    def _switch_delayed_once(self, now: float, message: str) -> None:
        if self._delayed_switched:
            return
        self._delayed_switched = True
        self._unsubscribed_354_until.clear()
        self.monitor.note_error(354, key="delayed-354", message=f"无实时权限，改用延时冻结：{message}", kind="hint")
        self._send("reqMarketDataType", MKT_DATA_DELAYED_FROZEN, now=now)
        self._mkt_data_type = MKT_DATA_DELAYED_FROZEN

    def reset_delayed_mode(self, now: float | None = None, *, force: bool = False) -> bool:
        """安全自愈：恢复实时/冻结行情通道（纸盘全局 0-Tick 354 升级态默认不盲目强切，除非 force=True）。"""
        if not force and self.api_health.is_globally_unsubscribed_delayed():
            return False
        t = time.monotonic() if now is None else float(now)
        self._delayed_switched = False
        self._unsubscribed_354_until.clear()
        self.monitor.clear_alarm("delayed-354")
        self.api_health.clear_global_delayed_escalation()
        self._send("reqMarketDataType", MKT_DATA_FROZEN, now=t)
        self._mkt_data_type = MKT_DATA_FROZEN
        return True

    def ib_alarms(self) -> list[dict]:
        return self.monitor.active_alarms()

    def take_retired_alarms(self) -> list[str]:
        return self.monitor.take_retired_alarms()

    def snapshot_alarm_sync(self) -> tuple[list[dict], dict[str, int], dict[str, int]]:
        return self.monitor.snapshot_alarm_sync()

    def ack_alarm_sync(self, retired_seq: dict[str, int], cleared_edge_seq: dict[str, int]) -> None:
        self.monitor.ack_alarm_sync(retired_seq, cleared_edge_seq)
