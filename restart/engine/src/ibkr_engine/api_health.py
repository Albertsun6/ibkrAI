"""API 协议契约漂移与异常跟踪自愈模块（ADR-0010，纯只读追踪与安全自愈，绝不触碰报单边界）。

职责：
1. 握手基线嗅探：比对 IB Gateway `serverVersion` 与本机 `ibapi` 版本及 `Order` 能力字段，发现协议漂移即告警。
2. 时段契约漂移检测：校验 `SMART` `ContractDetails.tradingHours` 是否过期（旧版 `0400-2000` 16h 缓存自动失效）
   或发生上游结构漂移（如未来升级 24×5 取消 `20:00–21:00` 停盘窗）。
3. IB 错误码分类台账与单流隔离记录：归类已知错误、捕获未知新错误码，记录自动自愈动作与修复建议。
4. 外部依赖接口异常与活跃流静默断流监控：汇集本机 `18081`/`18082`、Flex XML 契约异常与活跃时段 0-Tick 僵死检测。
"""

from __future__ import annotations

import re
import threading
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from ibkr_engine.atomic_json import atomic_write_json, read_json_safe

# 2026-12-06 21:00 ET（美股 23×5 正式切换 UTC 时间戳：2026-12-07T02:00:00Z）
CUTOVER_23X5_EPOCH = 1796608800.0
# IB Gateway 10.53+ 引入 23×5 EARLY 协议（includeEarly）的服务端最低版本号
GATEWAY_INCLUDE_OVERNIGHT_SERVER_VER = 189
GATEWAY_23X5_SERVER_VER = 228
MAX_ANOMALIES = 100
TRANSIENT_ALARM_ACTIVE_TTL_SEC = 1800.0
_STREAM_STALL_KEY = "ibkr_stream:STREAM_SILENT_STALL:global"
STREAM_STALL_SEC = 300.0
STREAM_STALL_COOLDOWN_SEC = 300.0
STREAM_GRACE_AFTER_CONNECT_SEC = 90.0
HEAL_COOLDOWN_SEC = 15.0
ESCALATE_354_WINDOW_SEC = 60.0
ESCALATE_354_MIN_STREAMS = 3

_INFO_CODES = frozenset({2100, 2104, 2106, 2107, 2108, 2119, 2150, 2151, 2158})
_CODE_TAXONOMY: dict[int, tuple[str, str, str]] = {
    200: ("contract_def", "warn", "检查合约代码/主交易所或是否误用已废弃的 OVERNIGHT 路由，优先改用 SMART"),
    478: ("contract_def", "warn", "请求合约参数与网关合约定义冲突或标的代码无效，请核对股票代码与交易所"),
    201: ("exchange_rule_reject", "alarm", "委托被交易所/券商拒单（检查盘外 LULD ±20% 价格带、订单类型与 TIF 规则）"),
    202: ("exchange_rule_reject", "info", "委托已撤销"),
    103: ("exchange_rule_reject", "warn", "重复订单号，检查 nextValidId 同步状态"),
    413: ("deprecated_or_invalid_param", "warn", "whatIf 预览参数校验失败，核查 transmit 与合约字段"),
    148: ("deprecated_or_invalid_param", "warn", "条件单与当前订单类型不兼容（IB Error 148）"),
    321: ("deprecated_or_invalid_param", "alarm", "IB API 请求参数校验失败（可能为上游接口字段变更或只读模式拒收）"),
    399: ("order_attribute_notice", "hint", "委托单排队或时段提示消息（如休市期间暂存至开盘报出），属正常回执"),
    2109: ("order_attribute_notice", "hint", "盘外交易属性（Outside RTH）在当前委托上被忽略"),
    2137: ("order_attribute_notice", "hint", "同标的反向挂单交叉提示（Cross Side Warning）"),
    2148: ("margin_notice", "warn", "账户维持保证金合规，但保证金缓冲（Margin Cushion）低于要求上方 10%"),
    2168: ("deprecated_or_invalid_param", "warn", "检测到已废弃订单属性 EtradeOnly"),
    2169: ("deprecated_or_invalid_param", "warn", "检测到已废弃订单属性 FirmQuoteOnly"),
    10268: ("deprecated_or_invalid_param", "alarm", "检测到已废弃订单属性 eTradeOnly，请检查 OutboundOrder 兼容层"),
    10269: ("deprecated_or_invalid_param", "alarm", "检测到已废弃订单属性 firmQuoteOnly，请检查 OutboundOrder 兼容层"),
    354: ("subscription_perm", "hint", "该标的无实时行情权限或路由已废弃，已单流隔离避免污染全局实时通道"),
    10089: ("subscription_perm", "hint", "该标的缺少实时行情订阅，已回退延时或降级显示"),
    10090: ("subscription_perm", "hint", "部分行情权限缺失，检查账户 Market Data Subscription"),
    10167: ("subscription_perm", "hint", "当前返回延时行情，检查实时行情订阅"),
    10186: ("subscription_perm", "hint", "行情需附加订阅权限，已单流隔离"),
    10197: ("subscription_perm", "warn", "存在竞争行情会话（同一账户多端登录），已进入退避"),
    100: ("pacing_or_cap", "alarm", "触发每秒消息节奏上限（50 msg/s），检查订阅风暴"),
    101: ("pacing_or_cap", "warn", "触发账户同时行情线数上限，已自动裁剪选股/关注订阅线"),
    162: ("pacing_or_cap", "warn", "历史 K 线服务异常或 Pacing 限流，已按退避窗口延后重试"),
    165: ("connectivity", "hint", "历史行情服务（HMDS）查询/连接状态通知，网关自动重连恢复"),
    322: ("pacing_or_cap", "alarm", "触发账户摘要并发上限（max 2），检查长订阅泄漏"),
    365: ("pacing_or_cap", "hint", "扫描器订阅已取消或过期，忽略迟到回报"),
    366: ("pacing_or_cap", "hint", "历史请求已取消或过期，忽略迟到回报"),
    300: ("pacing_or_cap", "hint", "已取消行情流的迟到错误回报"),
    1100: ("connectivity", "severe", "与 IBKR 服务器连接丢失，等待自动恢复"),
    1101: ("connectivity", "warn", "连接恢复但行情/订阅数据丢失，引擎已自动重订并对账"),
    1102: ("connectivity", "info", "连接恢复且数据保留，已补拉未成交单"),
    326: ("connectivity", "severe", "clientId 已被占用，请检查是否重复启动引擎实例"),
    502: ("connectivity", "warn", "无法连接 IB Gateway 本地端口（网关未启动、重启中或等待 2FA）"),
    2103: ("connectivity", "warn", "行情农场短暂断开，持续超时将触发告警"),
    2105: ("connectivity", "warn", "历史数据农场短暂断开，持续超时将触发告警"),
    2110: ("connectivity", "warn", "IB Gateway 与 IBKR 服务器连接短暂中断，将自动恢复"),
    2157: ("connectivity", "warn", "合约定义农场（secdef）短暂断开，恢复（2158）前暂停写入合约负缓存"),
    10106: ("deprecated_or_invalid_param", "hint", "新版 IB Gateway/TWS 不支持登录态设置 readonly，请以网关 UI Read-Only API 勾选为准"),
    10326: ("exchange_rule_reject", "warn", "IBKR 不允许直接修改已有挂单的 OCA 分组属性，请保持原 OCA 组号或撤单重挂"),
    10052: ("exchange_rule_reject", "warn", "委托有效期（TIF）与当前时段或路由不兼容（如 24/7 含周末仅支持当日 DAY，不支持 GTC），请核对有效期与时段组合"),
}

_SPAN_RE = re.compile(r"(\d{8}):(\d{4})-(?:(\d{8}):)?(\d{4})")
_ACCOUNT_ID_RE = re.compile(r"\b(?:DU|DF|[DUF])\d{5,}\b")
_IB2148_TTL_SEC = 12 * 3600.0


def _redact_account_ids(text: str) -> str:
    return _ACCOUNT_ID_RE.sub("[账户]", str(text or ""))


def _is_hist_query_cancelled(code: int, message: str) -> bool:
    """识别主动 cancelHistoricalData 触发的正常回执 162，避免误算入 Pacing 告警。"""
    if int(code) != 162:
        return False
    low = str(message or "").lower()
    return "historical data query cancelled" in low or "query cancelled" in low


def _is_hmds_connected_notice(code: int, message: str) -> bool:
    """识别 HMDS 历史行情服务连接成功的正常回执 165，避免误入异常台账。"""
    if int(code) != 165:
        return False
    low = str(message or "").lower()
    return "connection was successful" in low or "连接成功" in low


def _is_recent_iso(iso_text: str, *, ttl_sec: float = _IB2148_TTL_SEC, now_utc: datetime | None = None) -> bool:
    s = str(iso_text or "").strip()
    if not s:
        return True
    try:
        dt_val = datetime.fromisoformat(s.replace("Z", "+00:00"))
        if dt_val.tzinfo is None:
            dt_val = dt_val.replace(tzinfo=timezone.utc)
        now = now_utc or datetime.now(timezone.utc)
        return (now - dt_val).total_seconds() <= ttl_sec
    except Exception:
        return True


def _is_active_transient_alarm(rec: dict[str, Any], *, now_utc: datetime | None = None) -> bool:
    """判断非未知错误码告警是否仍处于活跃窗（已显式恢复或超过 30 分钟未复发则退出 watch 计数）。"""
    if rec.get("category") == "unknown_new_code":
        return False
    if rec.get("severity") not in {"alarm", "severe"}:
        return False
    if str(rec.get("resolved_at") or "").strip():
        return False
    return _is_recent_iso(str(rec.get("last_at") or ""), ttl_sec=TRANSIENT_ALARM_ACTIVE_TTL_SEC, now_utc=now_utc)


def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def _detect_ibapi_info(order_cls: Any = None) -> tuple[str, dict[str, bool], int]:
    ver = ""
    max_client_ver = 226
    cls = order_cls
    try:
        import ibapi
        from ibapi import server_versions

        ver = str(getattr(ibapi, "__version__", "") or "")
        max_client_ver = int(getattr(server_versions, "MAX_CLIENT_VER", 226) or 226)
        if cls is None:
            from ibapi.order import Order

            cls = Order
    except Exception:
        pass
    caps = {
        "outsideRth": False,
        "includeOvernight": False,
        "includeEarly": False,
        "conditionsIgnoreRth": False,
        "conditionsIncludeEarly": False,
    }
    if cls is not None:
        try:
            inst = cls()
            for k in list(caps):
                caps[k] = hasattr(inst, k)
        except Exception:
            pass
    return ver, caps, max_client_ver


class ApiHealthTracker:
    """跨模块共享的 API 协议契约漂移与异常跟踪自愈器。"""

    def __init__(self, data_dir: Path | str | None = None) -> None:
        self._lock = threading.RLock()
        self._path: Path | None = (Path(data_dir) / "api_anomalies.json") if data_dir else None
        self._handshake: dict[str, Any] = {
            "gateway_server_version": 0,
            "ibapi_version": "",
            "order_capabilities": {},
            "checked_at": "",
        }
        self._drifts: dict[str, dict[str, Any]] = {}
        self._anomalies: dict[str, dict[str, Any]] = {}
        self._auto_healed_caches: int = 0
        self._auto_isolated_354: int = 0
        self._heal_history: list[dict[str, Any]] = []
        self._connected_since_mono: float = 0.0
        self._last_stream_tick_mono: float = 0.0
        self._last_stall_heal_mono: float = 0.0
        self._last_manual_heal_mono: float = 0.0
        self._live_tick_count: int = 0
        self._recent_354: dict[str, float] = {}
        self._global_delayed_escalated: bool = False
        self._has_unresolved_stall: bool = False
        self._load_disk()

    def _load_disk(self) -> None:
        if self._path is None:
            return
        raw = read_json_safe(self._path, {})
        if not isinstance(raw, dict):
            return
        migrated = False
        anoms = raw.get("anomalies")
        if isinstance(anoms, list):
            for item in anoms[-MAX_ANOMALIES:]:
                if not isinstance(item, dict) or not item.get("key"):
                    continue
                rec = dict(item)
                code_str = str(rec.get("code") or "").strip()
                if rec.get("source") == "ibkr" and code_str.isdigit():
                    code_i = int(code_str)
                    if (
                        code_i in _INFO_CODES
                        or _is_hist_query_cancelled(code_i, str(rec.get("sample_message") or ""))
                        or _is_hmds_connected_notice(code_i, str(rec.get("sample_message") or ""))
                    ):
                        migrated = True
                        continue
                    known = _CODE_TAXONOMY.get(code_i)
                    if known is not None and rec.get("category") == "unknown_new_code":
                        rec["category"], rec["severity"], rec["remediation_zh"] = known
                        migrated = True
                raw_msg = str(rec.get("sample_message") or "")
                clean_msg = _redact_account_ids(raw_msg)
                if clean_msg != raw_msg:
                    rec["sample_message"] = clean_msg[:240]
                    migrated = True
                self._anomalies[str(rec["key"])] = rec
        heals = raw.get("heal_history")
        if isinstance(heals, list):
            self._heal_history = [dict(x) for x in heals[-20:] if isinstance(x, dict)]
        self._auto_healed_caches = int(raw.get("auto_healed_caches") or 0)
        self._auto_isolated_354 = int(raw.get("auto_isolated_354") or 0)
        stall = self._anomalies.get(_STREAM_STALL_KEY)
        self._has_unresolved_stall = bool(stall and not str(stall.get("resolved_at") or "").strip())
        if migrated:
            with self._lock:
                self._save_disk_locked()

    def _save_disk_locked(self) -> None:
        if self._path is None:
            return
        rows = sorted(
            self._anomalies.values(),
            key=lambda x: str(x.get("last_at") or ""),
            reverse=True,
        )[:MAX_ANOMALIES]
        payload = {
            "updated_at": _now_iso(),
            "handshake": dict(self._handshake),
            "drifts": list(self._drifts.values()),
            "anomalies": rows,
            "auto_healed_caches": self._auto_healed_caches,
            "auto_isolated_354": self._auto_isolated_354,
            "heal_history": list(self._heal_history[-20:]),
        }
        try:
            atomic_write_json(self._path, payload)
        except Exception:
            pass

    def _resolve_anomaly_locked(self, key: str, *, resolution_zh: str, resolved_at: str = "") -> bool:
        rec = self._anomalies.get(key)
        if not rec or str(rec.get("resolved_at") or "").strip():
            return False
        updated = dict(rec)
        updated["resolved_at"] = resolved_at or _now_iso()
        if resolution_zh:
            updated["resolution_zh"] = resolution_zh
        self._anomalies[key] = updated
        if key == _STREAM_STALL_KEY:
            self._has_unresolved_stall = False
        return True

    def note_connected(self, now_mono: float | None = None) -> None:
        t = time.monotonic() if now_mono is None else float(now_mono)
        with self._lock:
            self._connected_since_mono = t
            self._last_stream_tick_mono = t
            self._live_tick_count = 0
            self._recent_354.clear()
            self._global_delayed_escalated = False
            now_iso = _now_iso()
            changed = self._resolve_anomaly_locked(
                _STREAM_STALL_KEY,
                resolution_zh="重连后流监控已重置",
                resolved_at=now_iso,
            )
            for k, rec in list(self._anomalies.items()):
                if rec.get("source") == "ibkr" and str(rec.get("code") or "") == "1100":
                    if self._resolve_anomaly_locked(k, resolution_zh="连接已恢复", resolved_at=now_iso):
                        changed = True
            self._has_unresolved_stall = False
            if changed:
                self._save_disk_locked()

    def note_connectivity_restored(self) -> bool:
        """连接恢复（1101/1102）时仅消警 1100，不误重置流量计、354 升级或静默断流检测。"""
        with self._lock:
            now_iso = _now_iso()
            changed = False
            for k, rec in list(self._anomalies.items()):
                if rec.get("source") == "ibkr" and str(rec.get("code") or "") == "1100":
                    if self._resolve_anomaly_locked(k, resolution_zh="连接已恢复", resolved_at=now_iso):
                        changed = True
            if changed:
                self._save_disk_locked()
            return changed

    def note_stream_activity(self, *, is_live: bool = False, now_mono: float | None = None) -> None:
        t = time.monotonic() if now_mono is None else float(now_mono)
        with self._lock:
            self._last_stream_tick_mono = t
            if is_live:
                self._live_tick_count += 1
            if self._has_unresolved_stall:
                if self._resolve_anomaly_locked(_STREAM_STALL_KEY, resolution_zh="行情流已恢复活跃 Tick 推送"):
                    self._save_disk_locked()
                else:
                    self._has_unresolved_stall = False

    def note_354_and_should_escalate(
        self,
        req_id: int | None,
        symbol: str = "",
        now_mono: float | None = None,
    ) -> bool:
        """单流 354/10186 隔离计数；若 60s 内 >=3 个不同流触发且本会话 0 条 live Tick（纸盘全无订阅），升级为全局延时回退。"""
        if req_id is None or int(req_id) <= 0:
            with self._lock:
                self._global_delayed_escalated = True
            return True
        t = time.monotonic() if now_mono is None else float(now_mono)
        stream_key = str(symbol or "").strip().upper() or f"req:{int(req_id)}"
        with self._lock:
            cutoff = t - ESCALATE_354_WINDOW_SEC
            self._recent_354 = {k: ts for k, ts in self._recent_354.items() if ts >= cutoff}
            self._recent_354[stream_key] = t
            if self._live_tick_count == 0 and len(self._recent_354) >= ESCALATE_354_MIN_STREAMS:
                self._global_delayed_escalated = True
                return True
            return False

    def is_globally_unsubscribed_delayed(self) -> bool:
        with self._lock:
            return self._global_delayed_escalated

    def clear_global_delayed_escalation(self) -> None:
        with self._lock:
            self._global_delayed_escalated = False
            self._recent_354.clear()

    def can_heal(self, *, now_mono: float | None = None, cooldown_sec: float = HEAL_COOLDOWN_SEC) -> tuple[bool, float]:
        t = time.monotonic() if now_mono is None else float(now_mono)
        with self._lock:
            if self._last_manual_heal_mono > 0:
                elapsed = t - self._last_manual_heal_mono
                if elapsed < cooldown_sec:
                    return False, round(max(0.1, cooldown_sec - elapsed), 1)
            self._last_manual_heal_mono = t
            return True, 0.0

    def note_handshake(
        self,
        server_version: int,
        *,
        ibapi_version: str = "",
        order_cls: Any = None,
    ) -> dict[str, Any]:
        """连接握手后记录网关服务端版本与本地 ibapi 能力集，识别协议版本漂移与协商上限。"""
        detected_ver, caps, max_client_ver = _detect_ibapi_info(order_cls=order_cls)
        sdk_ver = str(ibapi_version or detected_ver or "")
        sv = int(server_version or 0)
        now = _now_iso()
        at_cap = bool(max_client_ver > 0 and sv >= max_client_ver and sv < GATEWAY_23X5_SERVER_VER and not caps.get("includeEarly"))
        cap_note = ""
        if at_cap:
            cap_note = (
                f"握手已达本机 ibapi={sdk_ver or 'unknown'} 上限（MAX_CLIENT_VER={max_client_ver}），"
                "远端 Gateway 是否支持 24/7 includeEarly 暂无法从握手版本判定；标准 23×5（SMART + outsideRth）不受影响"
            )
        with self._lock:
            self._handshake = {
                "gateway_server_version": sv,
                "ibapi_version": sdk_ver,
                "client_max_server_version": max_client_ver,
                "negotiated_at_client_cap": at_cap,
                "cap_note_zh": cap_note,
                "order_capabilities": caps,
                "checked_at": now,
            }
            if sv >= GATEWAY_23X5_SERVER_VER and not caps.get("includeEarly"):
                self._drifts["IBAPI_SDK_BEHIND_GATEWAY"] = {
                    "code": "IBAPI_SDK_BEHIND_GATEWAY",
                    "kind": "protocol_drift",
                    "severity": "hint",
                    "detected_at": now,
                    "message": (
                        f"IB Gateway serverVersion={sv}（支持 24/7 includeEarly 协议），"
                        f"本机 ibapi={sdk_ver or 'unknown'} 暂缺 includeEarly 字段；"
                        "标准 23×5（SMART + outsideRth）不受影响，24/7 周末与 20:00–21:00 时段需升级 ibapi >= 1054.01"
                    ),
                    "remediation_zh": "请升级 .venv 中 ibapi 至 ./vendor/ibapi-10.54.01 以启用原生 24/7 includeEarly",
                }
            else:
                self._drifts.pop("IBAPI_SDK_BEHIND_GATEWAY", None)
            if 0 < sv < GATEWAY_23X5_SERVER_VER and caps.get("includeEarly"):
                if sv < GATEWAY_INCLUDE_OVERNIGHT_SERVER_VER:
                    msg_old = (
                        f"当前 IB Gateway 协议版本过旧（serverVersion={sv} < {GATEWAY_INCLUDE_OVERNIGHT_SERVER_VER}），"
                        f"落后于本机引擎（ibapi={sdk_ver or '1054.1'}）；不支持 24/7 / includeOvernight（含 DAY 与 GTC 均不可用），"
                        "看盘与标准 23×5 盘外不受影响，请取消勾选 24/7 或尽快升级 IB Gateway 至 10.54+"
                    )
                else:
                    msg_old = (
                        f"当前 IB Gateway 协议版本过旧（serverVersion={sv} < {GATEWAY_23X5_SERVER_VER} / 10.54），"
                        f"落后于本机引擎（ibapi={sdk_ver or '1054.1'}）；24/7 含周末将降级走旧版 includeOvernight 协议，"
                        "看盘与标准 23×5 盘外不受影响，请尽快升级 IB Gateway 至 10.54+"
                    )
                self._drifts["GATEWAY_BEHIND_IBAPI_SDK"] = {
                    "code": "GATEWAY_BEHIND_IBAPI_SDK",
                    "kind": "protocol_drift",
                    "severity": "alarm",
                    "detected_at": now,
                    "message": msg_old,
                    "remediation_zh": "请安装并切换至 IB Gateway 10.54+，重连握手达 v228 后告警将自动解除",
                }
            else:
                self._drifts.pop("GATEWAY_BEHIND_IBAPI_SDK", None)
            self._save_disk_locked()
            return dict(self._handshake)

    def inspect_contract_schedule(
        self,
        symbol: str,
        trading_hours: str,
        *,
        fetched_at: float = 0.0,
        from_cache: bool = False,
        now_wall: float | None = None,
    ) -> dict[str, Any]:
        """检测 SMART 合约 tradingHours 是否为过期的旧 16h 缓存或发生新上游时段契约漂移。"""
        sym = str(symbol or "").strip().upper()
        text = str(trading_hours or "").strip()
        wall = time.time() if now_wall is None else float(now_wall)
        if not text:
            return {"stale_cache": False, "drift": False, "reason": ""}

        spans = _SPAN_RE.findall(text)
        has_23x5 = any(hm1 == "2100" and hm2 == "2000" for _d1, hm1, _d2, hm2 in spans)
        has_old_16h = any(hm1 == "0400" and hm2 == "2000" for _d1, hm1, _d2, hm2 in spans)
        has_24h_no_pause = any(
            (d2 and d2 != d1 and hm1 == "2000" and hm2 == "2000") or (hm1 == "0000" and hm2 == "2359")
            for d1, hm1, d2, hm2 in spans
        )

        # 1) 磁盘旧缓存自愈：2026-12-06 切换前缓存或仍是 0400-2000 旧 16h 格式
        if from_cache and wall >= CUTOVER_23X5_EPOCH:
            if (fetched_at and fetched_at < CUTOVER_23X5_EPOCH) or (has_old_16h and not has_23x5 and not has_24h_no_pause):
                with self._lock:
                    self._auto_healed_caches += 1
                    self._save_disk_locked()
                return {
                    "stale_cache": True,
                    "drift": False,
                    "reason": f"{sym} 本地合约缓存仍为旧版 16h 时段（04:00–20:00），已自动失效并重拉 24/7 合约",
                }

        # 2) ADR-0032 已正式接入 IBKR 24/7（含周末与 20:00–21:00 ET），24h 连续段属预期契约，清除历史漂移记录
        if not from_cache and has_24h_no_pause:
            with self._lock:
                if self._drifts.pop("TRADING_HOURS_SCHEMA_CHANGED", None) is not None:
                    self._save_disk_locked()
            return {"stale_cache": False, "drift": False, "reason": ""}

        return {"stale_cache": False, "drift": False, "reason": ""}

    def record_ib_error(
        self,
        code: int,
        message: str,
        *,
        req_id: int | None = None,
        symbol: str = "",
        method: str = "",
        auto_fix_applied: str = "",
    ) -> dict[str, Any] | None:
        code_i = int(code or 0)
        if code_i in _INFO_CODES or _is_hist_query_cancelled(code_i, message) or _is_hmds_connected_notice(code_i, message):
            return None
        sym = str(symbol or "").strip().upper()
        known = _CODE_TAXONOMY.get(code_i)
        if known is not None:
            category, severity, remediation = known
        else:
            category = "unknown_new_code"
            severity = "alarm"
            remediation = f"捕获未登记 IB 错误码 {code_i}，疑似上游 API 新行为，请核查日志与 IBKR 发布说明"

        key = f"ib:{code_i}:{sym or method or 'global'}"
        now = _now_iso()
        with self._lock:
            if code_i in {354, 10186} and auto_fix_applied:
                self._auto_isolated_354 += 1
            prev = self._anomalies.get(key)
            if prev is None:
                rec = {
                    "key": key,
                    "source": "ibkr",
                    "category": category,
                    "severity": severity,
                    "code": str(code_i),
                    "symbol": sym,
                    "method": str(method or ""),
                    "req_id": int(req_id) if req_id is not None else None,
                    "count": 1,
                    "first_at": now,
                    "last_at": now,
                    "sample_message": _redact_account_ids(message)[:240],
                    "auto_fix_applied": str(auto_fix_applied or ""),
                    "remediation_zh": remediation,
                }
            else:
                rec = dict(prev)
                rec.pop("resolved_at", None)
                rec.pop("resolution_zh", None)
                rec["category"] = category
                rec["severity"] = severity
                rec["remediation_zh"] = remediation
                rec["count"] = int(prev.get("count") or 0) + 1
                rec["last_at"] = now
                if message:
                    rec["sample_message"] = _redact_account_ids(message)[:240]
                if auto_fix_applied:
                    rec["auto_fix_applied"] = str(auto_fix_applied)
            self._anomalies[key] = rec
            if len(self._anomalies) > MAX_ANOMALIES:
                oldest = sorted(self._anomalies.values(), key=lambda x: str(x.get("last_at") or ""))
                for drop in oldest[: len(self._anomalies) - MAX_ANOMALIES]:
                    self._anomalies.pop(str(drop.get("key") or ""), None)
            self._save_disk_locked()
            return dict(rec)

    def record_external_anomaly(
        self,
        source: str,
        code: str,
        message: str,
        *,
        severity: str = "warn",
        symbol: str = "",
        auto_fix_applied: str = "",
        remediation_zh: str = "",
    ) -> dict[str, Any]:
        src = str(source or "external").strip().lower()
        code_s = str(code or "ERR").strip()
        sym = str(symbol or "").strip().upper()
        key = f"{src}:{code_s}:{sym or 'global'}"
        now = _now_iso()
        with self._lock:
            prev = self._anomalies.get(key)
            if prev is None:
                rec = {
                    "key": key,
                    "source": src,
                    "category": "external_contract",
                    "severity": severity,
                    "code": code_s,
                    "symbol": sym,
                    "method": src,
                    "req_id": None,
                    "count": 1,
                    "first_at": now,
                    "last_at": now,
                    "sample_message": _redact_account_ids(message)[:240],
                    "auto_fix_applied": str(auto_fix_applied or ""),
                    "remediation_zh": str(remediation_zh or "核查对应依赖服务版本与返回字段契约"),
                }
            else:
                rec = dict(prev)
                rec.pop("resolved_at", None)
                rec.pop("resolution_zh", None)
                rec["category"] = "external_contract"
                rec["severity"] = severity
                if remediation_zh:
                    rec["remediation_zh"] = str(remediation_zh)
                rec["count"] = int(prev.get("count") or 0) + 1
                rec["last_at"] = now
                if message:
                    rec["sample_message"] = _redact_account_ids(message)[:240]
                if auto_fix_applied:
                    rec["auto_fix_applied"] = str(auto_fix_applied)
            self._anomalies[key] = rec
            if key == _STREAM_STALL_KEY:
                self._has_unresolved_stall = True
            self._save_disk_locked()
            return dict(rec)

    def check_stream_liveness(
        self,
        *,
        connected: bool,
        session_closed: bool,
        in_maintenance: bool,
        active_stream_count: int,
        now_mono: float | None = None,
    ) -> bool:
        """活跃交易时段监测是否连接假活且全部行情流超过 5 分钟 0-Tick 僵死。"""
        if not connected or session_closed or in_maintenance or int(active_stream_count or 0) <= 0:
            return False
        t = time.monotonic() if now_mono is None else float(now_mono)
        with self._lock:
            if self._connected_since_mono <= 0:
                self._connected_since_mono = t
                self._last_stream_tick_mono = t
                return False
            if t - self._connected_since_mono < STREAM_GRACE_AFTER_CONNECT_SEC:
                return False
            last_tick = self._last_stream_tick_mono or self._connected_since_mono
            if t - last_tick < STREAM_STALL_SEC:
                return False
            if self._last_stall_heal_mono > 0 and t - self._last_stall_heal_mono < STREAM_STALL_COOLDOWN_SEC:
                return False
            self._last_stall_heal_mono = t
        self.record_external_anomaly(
            "ibkr_stream",
            "STREAM_SILENT_STALL",
            f"活跃交易时段已订阅 {active_stream_count} 路行情流但连续超过 {int(STREAM_STALL_SEC)} 秒无任何 Tick 更新",
            severity="alarm",
            auto_fix_applied="已触发自动重订行情流与对账自愈",
            remediation_zh="如持续无推送请点击状态页「一键自愈重同步」或检查 IB Gateway 行情农场状态",
        )
        return True

    def record_heal(self, actions: list[str], *, actor: str = "panel") -> dict[str, Any]:
        entry = {
            "at": _now_iso(),
            "actor": str(actor or "panel"),
            "actions": [str(a) for a in (actions or []) if str(a).strip()],
        }
        with self._lock:
            self._heal_history.append(entry)
            if len(self._heal_history) > 20:
                self._heal_history = self._heal_history[-20:]
            self._resolve_anomaly_locked(
                _STREAM_STALL_KEY,
                resolution_zh="已执行一键自愈重同步",
                resolved_at=entry["at"],
            )
            self._save_disk_locked()
        return entry

    def known_retired_unknown_keys(self) -> list[str]:
        """返回所有已纳管 IB 状态码对应的历史 api-unknown:* 告警键，供重启同步自动退役。"""
        return [f"api-unknown:{c}" for c in sorted(_INFO_CODES | set(_CODE_TAXONOMY))]

    def alarm_items(
        self,
        *,
        has_engine_margin_alarm: bool = False,
        cushion: float | None = None,
    ) -> list[dict[str, Any]]:
        """将未决契约漂移、IB 2148 保证金缓冲提醒或未知新错误码转为面板告警项。"""
        out: list[dict[str, Any]] = []
        has_ib2148 = False
        with self._lock:
            for code, item in self._drifts.items():
                out.append(
                    {
                        "key": f"api-drift:{code}",
                        "code": 0,
                        "kind": "hint" if item.get("severity") == "hint" else "alarm",
                        "message": str(item.get("message") or code),
                    }
                )
            for rec in self._anomalies.values():
                if rec.get("category") == "unknown_new_code":
                    out.append(
                        {
                            "key": f"api-unknown:{rec.get('code')}",
                            "code": int(rec.get("code") or 0) if str(rec.get("code") or "").isdigit() else 0,
                            "kind": "alarm",
                            "message": f"捕获未知 API 错误码 {rec.get('code')}：{rec.get('sample_message')}",
                        }
                    )
                elif (
                    not has_ib2148
                    and rec.get("source") == "ibkr"
                    and str(rec.get("code") or "") == "2148"
                    and _is_recent_iso(str(rec.get("last_at") or ""))
                ):
                    has_ib2148 = True
        if has_ib2148 and (not has_engine_margin_alarm) and (cushion is None or float(cushion) < 0.105):
            out.append(
                {
                    "key": "ib-2148:cushion",
                    "code": 2148,
                    "kind": "alarm",
                    "message": "账户保证金缓冲低于要求上方 10%（IB 2148，当前账户仍维持合规）",
                }
            )
        return out

    def summary(self) -> dict[str, Any]:
        with self._lock:
            anoms = list(self._anomalies.values())
            drifts = list(self._drifts.values())
            unknown_cnt = sum(1 for a in anoms if a.get("category") == "unknown_new_code")
            active_alarm_cnt = sum(1 for a in anoms if _is_active_transient_alarm(a))
            status = "degraded" if (unknown_cnt > 0 or any(d.get("severity") == "alarm" for d in drifts)) else (
                "watch" if (drifts or active_alarm_cnt > 0) else "ok"
            )
            return {
                "status": status,
                "gateway_server_version": int(self._handshake.get("gateway_server_version") or 0),
                "ibapi_version": str(self._handshake.get("ibapi_version") or ""),
                "negotiated_at_client_cap": bool(self._handshake.get("negotiated_at_client_cap")),
                "drift_count": len(drifts),
                "anomaly_count": len(anoms),
                "active_alarm_count": active_alarm_cnt,
                "unknown_code_count": unknown_cnt,
                "auto_healed_caches": self._auto_healed_caches,
                "auto_isolated_354": self._auto_isolated_354,
                "last_heal_at": str(self._heal_history[-1]["at"]) if self._heal_history else "",
            }

    def snapshot(self) -> dict[str, Any]:
        with self._lock:
            rows = sorted(
                self._anomalies.values(),
                key=lambda x: str(x.get("last_at") or ""),
                reverse=True,
            )[:50]
            return {
                "ok": True,
                "summary": self.summary(),
                "handshake": dict(self._handshake),
                "drifts": list(self._drifts.values()),
                "anomalies": [dict(r) for r in rows],
                "heal_history": list(self._heal_history[-10:]),
            }
