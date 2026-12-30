"""Engine Flex 同步与调度协作模块（纯只读历史净值/出入金/成交拉取，不触发任何报单动作）。"""

from __future__ import annotations

import logging
import os
import threading
from datetime import datetime, timedelta
from typing import Any

from ibkr_engine.flex import FlexClient, FlexError, FlexNotConfigured, redact_account_ids
from ibkr_engine.models import ObservedExecution

log = logging.getLogger("ibkr_engine")

PAPER_FLEX_DISABLED_REASON = "模拟盘（paper）模式已硬禁用 Flex 同步，防止误拉实盘账单。"


def effective_flex_report_meta(engine: Any, *, nav_count_fallback: int = 0) -> dict[str, Any]:
    """返回报表与账本使用的 Flex 覆盖与同步元数据；paper 模式下强制清空历史残留字段。"""
    is_paper = bool(getattr(getattr(engine, "cfg", None), "is_paper", True))
    if is_paper:
        return {
            "coverage_from": "",
            "coverage_to": "",
            "last_ok_at": "",
            "nav_count": 0,
            "query_id": "",
            "trade_confirm_query_id": "",
            "tc_last_ok_at": "",
            "disabled_in_paper": True,
        }
    store = engine.store
    qid_fn = getattr(engine, "_flex_query_id", None)
    tc_fn = getattr(engine, "_flex_trade_confirm_query_id", None)
    return {
        "coverage_from": store.get_meta("flex.coverage_from") or "",
        "coverage_to": store.get_meta("flex.coverage_to") or "",
        "last_ok_at": store.get_meta("flex.last_ok_at") or "",
        "nav_count": int(store.get_meta("flex.nav_count") or nav_count_fallback or 0),
        "query_id": qid_fn() if callable(qid_fn) else (store.get_meta("flex.query_id") or ""),
        "trade_confirm_query_id": (
            tc_fn() if callable(tc_fn) else (store.get_meta("flex.trade_confirm_query_id") or "")
        ),
        "tc_last_ok_at": store.get_meta("flex.tc_last_ok_at") or "",
        "disabled_in_paper": False,
    }


class EngineFlexMixin:
    _flex_thread: threading.Thread | None = None

    def _flex_blocked_in_paper(self) -> bool:
        account = getattr(self, "account", None)
        return bool(getattr(self.cfg, "is_paper", True)) or (account is not None and account.flex_blocked())

    def _after_hhmm(self, raw: str, default: tuple[int, int]) -> bool:
        now = self.clock.now_et()
        try:
            hh_s, mm_s = (raw or "").split(":", 1)
            threshold = (int(hh_s), int(mm_s[:2]))
        except (TypeError, ValueError):
            threshold = default
        return (now.hour, now.minute) >= threshold

    def _flex_query_id(self) -> str:
        if self._flex_blocked_in_paper():
            return ""
        env_qid = str(self.cfg.flex_query_id or "").strip()
        if env_qid:
            return env_qid
        return str(self.store.get_meta("flex.query_id") or "").strip()

    def _flex_trade_confirm_query_id(self) -> str:
        if self._flex_blocked_in_paper():
            return ""
        env_qid = str(os.environ.get("IBKR_ENGINE_FLEX_TRADE_CONFIRM_QUERY_ID") or "").strip()
        if env_qid:
            return env_qid
        return str(self.store.get_meta("flex.trade_confirm_query_id") or "").strip()

    def _flex(self) -> FlexClient:
        if self._flex_blocked_in_paper():
            return FlexClient("", "")
        if self._flex_client is None:
            self._flex_client = FlexClient(
                self.cfg.flex_token,
                self._flex_query_id(),
                timeout=self.cfg.flex_timeout_sec,
                poll_sec=self.cfg.flex_poll_sec,
                poll_attempts=self.cfg.flex_poll_attempts,
            )
        return self._flex_client

    def _apply_flex_trades(self, trades: tuple | list) -> int:
        count = 0
        for tr in trades or ():
            when = None
            if tr.time_iso and getattr(tr, "has_exact_time", True):
                try:
                    when = datetime.fromisoformat(tr.time_iso)
                except ValueError:
                    when = None
            acct_masked = getattr(tr, "account_masked", "") or getattr(self, "_account_masked", "") or ""
            ex = ObservedExecution(
                exec_id=tr.exec_id,
                ib_order_id=int(tr.ib_order_id or 0),
                symbol=tr.symbol,
                side=tr.side,
                qty=float(tr.qty),
                price=float(tr.price),
                time=when,
                con_id=int(tr.con_id or 0),
                perm_id=0,
                client_id=0,
                exchange=tr.exchange,
                account=acct_masked,
                commission=float(tr.commission),
                realized_pnl=(float(tr.realized_pnl) if tr.realized_pnl is not None else None),
                currency=tr.currency,
                multiplier=float(tr.multiplier or 1.0),
                sec_type=tr.sec_type,
                order_ref="flex",
                client_known=True,
                contract_desc=str(getattr(tr, "contract_desc", "") or ""),
                fx_rate_to_base=float(getattr(tr, "fx_rate_to_base", 1.0) or 1.0),
                trade_date=str(getattr(tr, "trade_date", "") or ""),
            )
            self.store.observe_execution(ex, now=None, from_request=True)
            count += 1
        return count

    def _apply_flex_extras(self, result) -> None:
        bf = getattr(result, "borrow_fees", ()) or ()
        if bf and hasattr(self.store, "merge_flex_borrow_fees"):
            self.store.merge_flex_borrow_fees(bf)
        self.store.merge_flex_splits(getattr(result, "splits", ()) or ())
        divs = getattr(result, "dividends", ()) or ()
        if divs and hasattr(self.store, "merge_flex_dividends"):
            self.store.merge_flex_dividends(divs)
        iv = getattr(result, "interest_vouchers", ()) or ()
        if iv and hasattr(self.store, "merge_flex_interest_vouchers"):
            self.store.merge_flex_interest_vouchers(iv)
        cash = getattr(result, "interest_cash", ()) or ()
        if cash and hasattr(self.store, "merge_flex_interest_cash"):
            self.store.merge_flex_interest_cash(cash)
        interest = getattr(result, "interest_summary", None)
        if isinstance(interest, dict) and interest:
            self.store.save_interest_summary(interest)

    def _hydrate_local_flex_if_needed(self) -> None:
        """若本地已有 flex/last.xml 且尚未按现在的规则读过（期权归到股票、利息扣款等），启动时幂等回填一次。"""
        if self._flex_blocked_in_paper():
            return
        try:
            xml_path = self.cfg.data_dir / "flex" / "last.xml"
            if not xml_path.exists():
                return
            mtime_tag = str(xml_path.stat().st_mtime_ns)
            if self.store.get_meta("flex.subbook_v3_mtime", "") == mtime_tag:
                return
            from ibkr_engine.flex import parse_flex_statement

            parsed = parse_flex_statement(xml_path.read_text(encoding="utf-8"))
            self._apply_flex_trades(getattr(parsed, "trades", ()))
            self._apply_flex_extras(parsed)
            self.store.set_meta("flex.subbook_v3_mtime", mtime_tag)
            log.info(
                "本地 Flex 元数据回填完成：trades=%s, borrow_fees=%s, dividends=%s",
                len(getattr(parsed, "trades", ())),
                len(getattr(parsed, "borrow_fees", ())),
                len(getattr(parsed, "dividends", ())),
            )
        except Exception:
            log.exception("本地 Flex 元数据回填失败（不影响主流程）")

    def sync_flex_now(self, query_id: str = "", trade_confirm_query_id: str = "") -> dict:
        if self._flex_blocked_in_paper():
            return {
                "ok": False,
                "disabled_in_paper": True,
                "kind": "paper_disabled",
                "error": PAPER_FLEX_DISABLED_REASON,
                "flex": self._flex_snapshot(),
            }
        qid = str(query_id or "").strip()
        if qid:
            if not qid.isdigit() or len(qid) < 4 or len(qid) > 12:
                return {"ok": False, "error": "Activity Query ID 应为 4–12 位纯数字", "flex": self._flex_snapshot()}
            self.store.set_meta("flex.query_id", qid)
            self._flex_client = None
        tc_qid_in = str(trade_confirm_query_id or "").strip()
        if tc_qid_in:
            if not tc_qid_in.isdigit() or len(tc_qid_in) < 4 or len(tc_qid_in) > 12:
                return {"ok": False, "error": "成交确认 Query ID 应为 4–12 位纯数字", "flex": self._flex_snapshot()}
            self.store.set_meta("flex.trade_confirm_query_id", tc_qid_in)
        client = self._flex()
        if not client.configured():
            return {"ok": False, "error": "尚未配置 Flex Token 或 Query ID", "flex": self._flex_snapshot()}
        now = self.clock.now_utc().isoformat()
        self.store.set_meta("flex.last_try_at", now)
        try:
            result = client.fetch()
            nav_rows = [(d.isoformat(), n) for d, n in result.nav]
            flow_rows = [(d.isoformat(), a) for d, a in result.flows]
            inserted_nav = self.store.merge_flex_nav(nav_rows, flow_rows)
            trade_count = self._apply_flex_trades(getattr(result, "trades", ()))
            self._apply_flex_extras(result)
            self._save_flex_xml(result.raw_redacted)

            tc_trade_count = 0
            tc_error = ""
            tc_qid = self._flex_trade_confirm_query_id()
            if tc_qid and tc_qid != self._flex_query_id() and self.cfg.flex_token:
                try:
                    tc_client = FlexClient(
                        self.cfg.flex_token,
                        tc_qid,
                        timeout=self.cfg.flex_timeout_sec,
                        poll_sec=self.cfg.flex_poll_sec,
                        poll_attempts=self.cfg.flex_poll_attempts,
                    )
                    tc_res = tc_client.fetch()
                    tc_trade_count = self._apply_flex_trades(getattr(tc_res, "trades", ()))
                    self.store.set_meta("flex.tc_last_ok_at", now)
                    self.store.set_meta("flex.tc_trade_count", str(tc_trade_count))
                except Exception as tc_exc:
                    tc_error = redact_account_ids(str(tc_exc))
                    log.warning("Trade Confirmation Flex 同步失败：%s", tc_error)

            self.store.set_meta("flex.last_ok_at", now)
            self.store.set_meta("flex.last_ok_day", self.clock.today_et().isoformat())
            self.store.set_meta("flex.last_result", "ok")
            self.store.set_meta("flex.last_error", "")
            self.store.set_meta("flex.coverage_from", result.from_date.isoformat() if result.from_date else "")
            self.store.set_meta("flex.coverage_to", result.to_date.isoformat() if result.to_date else "")
            self.store.set_meta("flex.nav_count", str(len(result.nav)))
            self.store.set_meta("flex.inserted", str(inserted_nav))
            self.store.set_meta("flex.trade_count", str(trade_count + tc_trade_count))
            log.info(
                "Flex 手动同步成功：%s 条净值，%s 笔历史成交，%s 笔当日确认成交，覆盖 %s–%s",
                len(result.nav),
                trade_count,
                tc_trade_count,
                result.from_date,
                result.to_date,
            )
            return {
                "ok": True,
                "nav_count": len(result.nav),
                "inserted_nav": inserted_nav,
                "trade_count": trade_count + tc_trade_count,
                "tc_trade_count": tc_trade_count,
                "tc_error": tc_error,
                "from_date": result.from_date.isoformat() if result.from_date else "",
                "to_date": result.to_date.isoformat() if result.to_date else "",
                "flex": self._flex_snapshot(),
            }
        except FlexError as exc:
            err_msg = redact_account_ids(str(exc))
            self.store.set_meta("flex.last_result", exc.kind)
            self.store.set_meta("flex.last_error", err_msg)
            log.warning("Flex 手动同步失败（%s）：%s", exc.kind, err_msg)
            return {"ok": False, "error": err_msg, "kind": exc.kind, "flex": self._flex_snapshot()}
        except Exception:
            self.store.set_meta("flex.last_result", "error")
            self.store.set_meta("flex.last_error", "Flex 同步出现未分类错误")
            log.exception("Flex 手动同步未分类错误")
            return {"ok": False, "error": "Flex 同步出现未分类错误", "flex": self._flex_snapshot()}

    def _expected_flex_cov_day(self, today_dt) -> str:
        """推算当前时刻 Activity Flex 应已覆盖到的最近美股交易日。"""
        wd = today_dt.weekday()
        if wd == 5:  # 周六 ET -> 周五应出
            return (today_dt - timedelta(days=1)).isoformat()
        if wd == 6:  # 周日 ET -> 周五应出
            return (today_dt - timedelta(days=2)).isoformat()
        if self._after_hhmm(self.cfg.flex_fetch_after_et, (21, 30)):
            return today_dt.isoformat()
        if wd == 0:  # 周一 21:30 ET 前 -> 上周五应出
            return (today_dt - timedelta(days=3)).isoformat()
        return (today_dt - timedelta(days=1)).isoformat()

    def _has_live_rpnl_gap(self) -> bool:
        """检查实时账户当日已实现盈亏与本地实时成交是否存在 >= 2 USD 缺口。"""
        try:
            if not (hasattr(self, "broker") and self.broker.is_connected()):
                return False
            pnl_obj = self.broker.pnl()
            acct_rpnl = getattr(pnl_obj, "realized_pnl", None)
            if acct_rpnl is None:
                return False
            from ibkr_engine.trader_reports import infer_us_trade_date

            rows = self.store.list_observed_executions()
            if not rows:
                return abs(float(acct_rpnl)) >= 2.0
            by_day: dict[str, float] = {}
            for r in rows:
                d = dict(r)
                td = infer_us_trade_date(
                    {"trade_date": d.get("trade_date") or "", "exec_time": d.get("exec_time") or "", "at": d.get("at") or ""}
                )
                rp = d.get("realized_pnl")
                if td and rp is not None:
                    fx = float(d.get("fx_rate_to_base") or 1.0) or 1.0
                    by_day[td] = by_day.get(td, 0.0) + float(rp) * (1.0 if (d.get("currency") or "USD") == "USD" else fx)
            if not by_day:
                return abs(float(acct_rpnl)) >= 2.0
            latest_day = max(by_day.keys())
            return abs(float(acct_rpnl) - by_day[latest_day]) >= 2.0
        except Exception:
            return False

    def _should_fetch_flex(self) -> bool:
        if self._flex_blocked_in_paper():
            return False
        client = self._flex()
        if not client.configured():
            return False
        today_dt = self.clock.today_et()
        today = today_dt.isoformat()
        last_result = self.store.get_meta("flex.last_result")
        last_try = self.store.get_meta("flex.last_try_at")
        age: float | None = None
        if last_try:
            try:
                tried = datetime.fromisoformat(last_try)
                if tried.tzinfo is None:
                    tried = tried.replace(tzinfo=self.clock.now_utc().tzinfo)
                age = (self.clock.now_utc() - tried.astimezone(self.clock.now_utc().tzinfo)).total_seconds()
            except ValueError:
                age = None
        if last_result == "token" and last_try.startswith(today):
            return False
        if age is not None and last_result in {"error", "network", "rate_limit", "retry"} and age < self.cfg.flex_fail_backoff_sec:
            return False
        if not self.store.get_meta("flex.coverage_from"):
            return True

        cov_to = str(self.store.get_meta("flex.coverage_to") or "").strip()
        expected_day = self._expected_flex_cov_day(today_dt)
        # 若对账单覆盖日落后于应出交易日（例如周六白天追周五日结单），每 30 分钟自动重试直至补齐
        if cov_to and cov_to < expected_day:
            return age is None or age >= 1800

        # 若已配 T+0 成交确认 Flex 且当前存在实时漏单缺口，每 15 分钟自动拉取补漏
        tc_qid = self._flex_trade_confirm_query_id()
        if tc_qid and tc_qid != self._flex_query_id() and self._has_live_rpnl_gap():
            return age is None or age >= 900

        if self.store.get_meta("flex.last_ok_day") == today:
            return False
        return self._after_hhmm(self.cfg.flex_fetch_after_et, (21, 30))

    def _maybe_fetch_flex(self) -> None:
        try:
            # 当检测到实时成交与账户当日已实现盈亏存在缺口时，优先触发一次 Gateway 全量成交回放（5 分钟冷却）
            if self._has_live_rpnl_gap():
                now_mono = self.clock.now_utc().timestamp()
                last_full = float(getattr(self, "_last_gap_full_replay_ts", 0.0) or 0.0)
                if now_mono - last_full >= 300.0:
                    self._last_gap_full_replay_ts = now_mono
                    rec_fn = getattr(getattr(self, "broker", None), "reconcile", None)
                    if callable(rec_fn):
                        try:
                            rec_fn(force=True, full_replay=True)
                        except TypeError:
                            pass
            if self._flex_blocked_in_paper() or not self._should_fetch_flex():
                return
            if self._flex_thread is not None and self._flex_thread.is_alive():
                return
            now = self.clock.now_utc().isoformat()
            self.store.set_meta("flex.last_try_at", now)
        except Exception:
            log.exception("Flex 没排上")
            return
        # 对方慢的时候要等几分钟，不能占着心跳
        self._flex_thread = threading.Thread(target=self._fetch_flex, args=(now,), name="flex-fetch", daemon=True)
        self._flex_thread.start()

    def _fetch_flex(self, now: str) -> None:
        try:
            result = self._flex().fetch()
            nav_rows = [(d.isoformat(), n) for d, n in result.nav]
            flow_rows = [(d.isoformat(), a) for d, a in result.flows]
            inserted = self.store.merge_flex_nav(nav_rows, flow_rows)
            trade_count = self._apply_flex_trades(getattr(result, "trades", ()))
            self._apply_flex_extras(result)
            self._save_flex_xml(result.raw_redacted)
            tc_trade_count = 0
            tc_qid = self._flex_trade_confirm_query_id()
            if tc_qid and tc_qid != self._flex_query_id() and self.cfg.flex_token:
                try:
                    tc_client = FlexClient(
                        self.cfg.flex_token,
                        tc_qid,
                        timeout=self.cfg.flex_timeout_sec,
                        poll_sec=self.cfg.flex_poll_sec,
                        poll_attempts=self.cfg.flex_poll_attempts,
                    )
                    tc_res = tc_client.fetch()
                    tc_trade_count = self._apply_flex_trades(getattr(tc_res, "trades", ()))
                    self.store.set_meta("flex.tc_last_ok_at", now)
                    self.store.set_meta("flex.tc_trade_count", str(tc_trade_count))
                except Exception as tc_exc:
                    log.warning("后台 Trade Confirmation Flex 同步失败：%s", redact_account_ids(str(tc_exc)))
            self.store.set_meta("flex.last_ok_at", now)
            self.store.set_meta("flex.last_ok_day", self.clock.today_et().isoformat())
            self.store.set_meta("flex.last_result", "ok")
            self.store.set_meta("flex.last_error", "")
            self.store.set_meta("flex.coverage_from", result.from_date.isoformat() if result.from_date else "")
            self.store.set_meta("flex.coverage_to", result.to_date.isoformat() if result.to_date else "")
            self.store.set_meta("flex.nav_count", str(len(result.nav)))
            self.store.set_meta("flex.inserted", str(inserted))
            self.store.set_meta("flex.trade_count", str(trade_count + tc_trade_count))
            log.info(
                "Flex 拉取成功：%s 条净值，覆盖 %s–%s，新写入 %s 天，成交 %s 笔",
                len(result.nav),
                result.from_date,
                result.to_date,
                inserted,
                trade_count + tc_trade_count,
            )
        except FlexNotConfigured:
            return
        except FlexError as exc:
            self.store.set_meta("flex.last_result", exc.kind)
            self.store.set_meta("flex.last_error", redact_account_ids(str(exc)))
            log.warning("Flex 拉取失败（%s）：%s", exc.kind, redact_account_ids(str(exc)))
        except Exception:
            self.store.set_meta("flex.last_result", "error")
            self.store.set_meta("flex.last_error", "Flex 拉取出现未分类错误")
            log.exception("Flex 拉取未分类错误")

    def _save_flex_xml(self, redacted: str) -> None:
        if not redacted:
            return
        folder = self.cfg.data_dir / "flex"
        folder.mkdir(parents=True, exist_ok=True)
        (folder / "last.xml").write_text(redacted, encoding="utf-8")

    def _flex_snapshot(self) -> dict:
        if self._flex_blocked_in_paper():
            return {
                "enabled": False,
                "configured": False,
                "disabled_in_paper": True,
                "query_id": "",
                "trade_confirm_query_id": "",
                "has_token": False,
                "tc_last_ok_at": "",
                "tc_trade_count": "",
                "last_ok_at": "",
                "last_try_at": "",
                "last_result": "disabled_paper",
                "last_error": "",
                "coverage_from": "",
                "coverage_to": "",
                "nav_count": "",
                "note": PAPER_FLEX_DISABLED_REASON,
            }
        status = self._flex().status()
        last_result = self.store.get_meta("flex.last_result")
        last_error = self.store.get_meta("flex.last_error")
        coverage_from = self.store.get_meta("flex.coverage_from")
        coverage_to = self.store.get_meta("flex.coverage_to")
        if last_result == "ok":
            note = "上次拉取成功。"
        elif last_error:
            note = last_error
        else:
            note = status.get("note") or ""
        status.update(
            {
                "query_id": self._flex_query_id(),
                "trade_confirm_query_id": self._flex_trade_confirm_query_id(),
                "tc_last_ok_at": self.store.get_meta("flex.tc_last_ok_at"),
                "tc_trade_count": self.store.get_meta("flex.tc_trade_count"),
                "last_ok_at": self.store.get_meta("flex.last_ok_at"),
                "last_try_at": self.store.get_meta("flex.last_try_at"),
                "last_result": last_result,
                "last_error": last_error,
                "coverage_from": coverage_from,
                "coverage_to": coverage_to,
                "nav_count": self.store.get_meta("flex.nav_count"),
                "note": note,
            }
        )
        return status
