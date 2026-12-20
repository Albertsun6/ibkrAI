# ADR-0035：美股 24/7 周末时段（`includeEarly`）实盘契约收敛为仅限 `DAY` 与前端双向互斥联动

- **状态**：`Accepted`
- **决策日期**：2026-12-21
- **关联模块**：模块 3（报单预设 / 预检 / 策略 / 语音 / `#10052` 提示）/ 支撑域（`api_health` 协议告警与 `#399` 归类）/ 前端交易票据与默认预设设置页
- **承接与演进关系**：承接 [ADR-0002](0002-physical-order-isolation-and-four-gate-safety.md) · 局部修订 [ADR-0032](0032-us-equity-24x7-weekend-trading-and-ibapi-1054.md) 第 2.2 条中关于 `24/7` 支持 `GTC` 的条款（不改写 `ADR-0032` 历史正文）

---

## 一、背景与实盘取证

在 [ADR-0032](0032-us-equity-24x7-weekend-trading-and-ibapi-1054.md) 落地并升级本机网关至 **IB Gateway `10.54`（`serverVersion=228`）** 后，实盘 `order_change_log` 取证确认：

1. **#134（`DAY + includeEarly=True`）**：IBKR 撮合核心原生接受并回显 `"tif": "EARLY + DAY"`，周末正常成交（`Filled`）。
2. **#127（`GTC + outsideRth=True, includeEarly=False`）**：IBKR 原生接受并保持 `"tif": "GTC"`，`PreSubmitted`（`23×5` 盘外支持 `GTC`）。
3. **#139（`GTC + includeEarly=True`）**：即使在最新 `IB Gateway 10.54 (v228)` 上，IBKR OMS 底层仅存在 `EARLY + DAY` 而不存在 `EARLY + GTC`，仍确定性返回 **`10052 无效的“有效时间”:GTC`**。

此前将 `DEFAULT_ORDER_PRESETS["STK"]` 设为 `GTC + 24/7` 导致新单与快捷平仓默认命中必拒组合；同时前端票据与「交易默认预设」设置页缺乏互斥联动，且存在 `24/7` 与括号单/条件单语义不清、周末平仓状态残留等隐患。

---

## 二、最终决策

### 2.1 全链路契约收敛（仅限 `LMT + DAY`）
- `order_ticket.py::prepare_ticket`、`order_policy.py::apply_order_policy`、`voice_order/parser.py::parse_voice_order` 与前端 `order-ticket-opt.js` 统一收紧：`include_early=True` **仅允许正股（非 `VWRA`）`LMT` + `DAY`**；任何版本网关上的 `24/7 + GTC/GTD` 均在预检与策略层直接拦截，不再误归因于旧网关。
- `order_presets.py::DEFAULT_ORDER_PRESETS["STK"]` 修正为合法默认值 **`GTC + extended`（`outside_rth=True, include_early=False`）**；旧落盘预设仅在 `LMT + DAY` 时自动迁为 `24_7`，`GTC` 自动平滑降为 `extended`（`23×5` 盘外）。
- 不修改唯一报单边界 `trading/submit.py`；保留 `v189` / `v228` 握手第 0 秒双向协议漂移告警（`GATEWAY_BEHIND_IBAPI_SDK`）并修正 `189 <= sv < 228` 区间提示文案。

### 2.2 前端双向互斥与周末时段自适应
- **票据双向互切**（`order-ticket.js` / `order-ticket-v7.js`）：保持 `24/7` 在 `DAY/GTC/GTD` 限价单下可点，勾选 `24/7` 自动切换有效期为 `DAY` 并清除与 `DAY` 冲突的附加止盈止损；切有效期为 `GTC/GTD` 自动取消 `24/7` 保留 `23×5` 盘外；开启附加止盈止损自动退出 `24/7`。
- **周末/早盘时段自适应**（`engine_ticket_queries.py` 透传 `is_ats_24x7_window`）：处于 `weekend_24_7` 或 `early` 窗口且用户未手动改预设时，打开正股新单或点「平仓（`flatten`）」自动切为 `DAY + 24/7`，避免周末平仓排队等待至周日晚 `21:00 ET`。
- **条件单与设置页联动**：`order-ticket-opt.js` 透传 `conditions_include_early` 并在 `24/7` 态显示「含 24/7 盘外」；`status-audit.js` 为「交易默认预设」表单绑定 `order_type / tif / trading_session` 实时联动。

### 2.3 错误码归类收敛
- `api_health.py::_CODE_TAXONOMY` 新增 `399`（休市暂存队列正常提示，`hint`），线上 `unknown_code_count` 清零；`ib_error_zh.py` 修正 `#10052 + GTC` 中文指引为「`EARLY` 仅支持 `DAY`，不支持 `GTC`」（保留 `priority=True` 自定义规则高优覆盖）。

---

## 三、可证伪验证门禁

1. `prepare_ticket`、`apply_order_policy`、`validate_asset_preset` 与前端 `order-ticket.js` / `order-ticket-opt.js` 均无法构造或放行 `include_early=True` 且 `tif != "DAY"` 的组合；`DEFAULT_ORDER_PRESETS["STK"]` 为 `GTC + extended`。
2. `order_change_log` / 单测验证 `DAY + includeEarly=True` 正常放行，`is_ats_24x7_window=True` 下开新单与快捷平仓自动切 `DAY + 24/7`。
3. `api_health` 将 `399` 归入 `order_attribute_notice`，`unknown_code_count == 0`。
4. 全量 `pytest`、`node --check`、`code_index.py check-flows`、独立沙盒浏览器 E2E 与 M 级代码盲审全部通过。

---

## 四、重开条件

- IBKR 未来在 TWS API 中正式开放 `EARLY + GTC`（或新增 `includeEarly` 配套的 `GTC` 复合有效期）并经实盘网关验证成交/挂单回执时；
- IBKR 将 `24/7` 周末交易扩展至期权（`OPT`）或止损限价单（`STP LMT`）时。
