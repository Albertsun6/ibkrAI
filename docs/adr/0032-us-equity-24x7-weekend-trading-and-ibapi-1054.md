# ADR-0032：美股 24/7 周末全天候交易协议、`ibapi 1054.01` 升级与时段状态机重构

- **状态**：`Accepted`
- **决策日期**：2026-12-19
- **关联模块**：支撑域（`vendor/ibapi` 协议 / 时段状态机 / K 线分桶 / 行情展示 / 看门狗）/ 模块 3（报单预设 / 预检 / `submit.py` / 改撤 / 语音与 AI）/ 前端交易票据
- **承接与演进关系**：承接 [ADR-0002](0002-physical-order-isolation-and-four-gate-safety.md) 与 [ADR-0010](0010-us-equity-23x5-and-api-contract-watchdog.md)（不改写 `ADR-0010` 历史正文，在其 `SMART` 单轨基础上演进升级为 `24/7` 全天候协议）

---

## 一、背景与驱动力

1. **美股市场规则演进（2026-12）**：
   - 美股交易所 `23×5` 架构（2026-12-06 生效）：周日 `21:00 ET` 至周五 `20:00 ET` 连续交易，周一至周四 `20:00–21:00 ET` 休市 1 小时。
   - IBKR `24/7` 美股/ETF 周末交易（2026-12-17 生效）：覆盖近 13,000 只美股/ETF，**周五 `20:00 ET` 至周一 `20:00 ET`**（含周六、周日）及周一至周四 `20:00–21:00 ET` 通过 `Contract.exchange="SMART"` 自动路由至 **Bruce Markets ATS（`BRUCE`）** / `IBEOS`（严禁直连 `BRUCE` 或废弃的 `OVERNIGHT`）。仅支持正股（`STK`）整股限价单（`LMT`）+ `DAY`/`GTC`；**美股法定节假日 Bruce Markets ATS 休市**。
2. **底层协议与 SDK 缺口**：
   - 官方于 2026-12-17 发布 **TWS API `1054.01`**（`ibapi.__version__ == "1054.1"`，`MAX_CLIENT_VER = UNIFIED_VERSION_EARLY_SESSION = 228`），在 `Order` 中引入 `includeEarly`（Protobuf field `146`）与 `conditionsIncludeEarly`（field `147`），在 `OrderState` 中引入 `ticketOwnerSession` 等字段。
   - 合天原内置 `vendor/ibapi-10.50.02` 握手上限仅 `226`，无法显式表达 `includeEarly`，导致周末挂单回显被降级映射且 `clientId=0` 手动单绑定改价时可能丢失 Protobuf field `146/147`。
3. **面板与看门狗缺口**：
   - 原 `us_session.py` 将周五 `20:00` – 周日 `21:00 ET` 与工作日 `20:00–21:00 ET` 一律判为 `closed=True`，导致周末行情与分时冻结、无法直连看盘。
   - 原 `session_bands.py::_session_of` 仅按钟点不按交易日分桶，周六白天若收到 Bruce ATS 分钟柱会误标为 `"rth"` 污染盘中技术指标。

---

## 二、最终决策

### 2.1 底层协议与 SDK（`vendor/ibapi-10.54.01`）
- 将内置官方源码包由 `vendor/ibapi-10.50.02` 升级至 **`vendor/ibapi-10.54.01`**（`MAX_CLIENT_VER = 228`，配套 `protobuf==7.36.2`）。
- 唯一报单出口 `restart/engine/src/ibkr_engine/trading/submit.py::_send_place` 按网关协商版本 `serverVersion()` 自动适配：
  - `serverVersion >= 228`（或未连测试桩 `0`）：原生发送 `Order.includeEarly` / `Order.conditionsIncludeEarly`（Protobuf field `146/147`）；
  - `0 < serverVersion < 228`：自动降级映射至 `includeOvernight` / `conditionsIncludeOvernight` 并清零 `includeEarly`，避免触发 `ibapi 1054.1` 客户端低版本拒单。
- 入站解码 `ib/ibapi_orders_execs.py` 兼容 `includeEarly`、`includeOvernight`、`ticketOwnerSession` 与复合 `tif`（`OVERNIGHT + DAY` / `EARLY + DAY` / `EPD` / `ERL` / `OND` / `OVT`），改单一致性核验 `trading/order_checks.py::verify_amend_outbound_parity` 认可 `DAY + include_early` 与上述回显等价。

### 2.2 下单默认档位与安全门禁
- 保持 `Contract.exchange="SMART"` 单轨不变，严禁直连 `BRUCE` 或 `OVERNIGHT`。
- 正股限价单（`STK` 非 `VWRA` + 整股 `LMT` + `DAY/GTC`）全局默认设为 **`24/7 含周末`**（`outside_rth=True, include_early=True`）。
- 切至 `STP LMT` / `GTD` 自动降为 `23×5 盘外`（`outside_rth=True, include_early=False`）；切至 `OPT` / `MKT` / `IOC` / `OPG` / `Adaptive` 自动降为 `仅盘中`（`outside_rth=False, include_early=False`）。
- 括号单仅主单（`LMT`）允许开启 `24/7`，止损子腿（`STP` / `STP LMT`）强制 `include_early=False`。
- `order_ticket.py`、`order_policy.py`、`order_preview.py`、`order_ticket_unifier.py`、`voice_order/parser.py`、`ai_actions.py` 全链路携带 `include_early` 并纳入预览摘要锁。

### 2.3 时段状态机、K 线分桶、行情与看门狗
- `us_session.py` 新增 `ats_only: bool` 语义字段：
  - 非美股法定节假日的周末（周五 `20:00 ET` – 周日 `21:00 ET`）：返回 `kind="weekend_24_7", label="24/7·周末", closed=False, extended=True, show_ext=True, ats_only=True`。
  - 工作日 `20:00–21:00 ET`（非假日前夜）：返回 `kind="early", label="24/7·夜盘", closed=False, extended=True, show_ext=True, ats_only=True`。
  - 美股法定节假日（含周五或周一为法定假日所覆盖的假日窗口）：保持 `kind="holiday", closed=True, ats_only=False`。
- `session_bands.py::_session_of` 对非美股交易日（周六/周日/假日）及 `20:00–21:00 ET` 统一归入 `"overnight"`，杜绝周末柱混入 `"rth"`。
- 正股在 `24/7` 时段保持非冻结实时估值（主列保留上一常规收盘价，盘外列与分时 `60s` 刷新 `SMART` 报价）；期权（`OPT`）周末仍按休市收盘估值置灰。
- `runtime.py` 将 `ats_only=True` 纳入 `session_closed` 静默判定，豁免 5 分钟 `0-Tick` 误告警；`api_health.py` 认可 24/7 合约时段不再误报 `TRADING_HOURS_SCHEMA_CHANGED`。

---

## 三、可证伪验证门禁

1. `ibapi.__version__ == "1054.1"`、`MAX_CLIENT_VER == 228`、`Order` 具备 `includeEarly`/`conditionsIncludeEarly`；单元测试实测 Protobuf field `146/147` 编码与 `serverVersion < 228` 自动降级。
2. 物理安全门禁不变：`placeOrder(`、`.transmit = True`、`reqGlobalCancel(` 仅存在于 `trading/submit.py`；行数门禁与 `code_index.py check-flows` 全部通过。
3. 全量 `pytest` `0` 失败，前端 JS `node --check` 全绿，独立沙盒浏览器 E2E 实测 `24/7·周末` 胶囊、`盘外 + 24/7` 票据联动与核对弹窗，并通过 L 级双盲评审。

---

## 四、重开条件

- IBKR 将周末交易扩展至期权（`OPT`）、碎股或 `STP LMT` 订单类型时；
- TWS API 引入新的 `MAX_CLIENT_VER` 或变更 `includeEarly` / `ticketOwnerSession` 线协议契约时；
- 美股法定节假日 ATS 开放政策变更时。

## 2027-01-02 补记 · 1.43.1 行情日历校正

以下更新第 2.3 节的行情显示口径，保留原始决策记录。

- 按 [IBKR 周末及节假日说明](https://www.interactivebrokers.com/support/faq/content/24-7-us-stock-trading-1797953473) 和 [Bruce ATS 营运时间](https://www.brucemarkets.com/bruce-ats/)，周五 20:00 至周一 04:00 ET 有周末交易。周一正常开市时，周日 21:00 起优先标为普通夜盘。周一休市时，周日 21:00 后至周一 04:00 仍属周末时段。
- [IBKR 夜盘早段假期规则](https://www.interactivebrokers.com/support/faq/content/will-us-early-trading-available-377201257)按次日判断。次日开市则工作日从 20:00、休市日从 18:00 开始，21:00 转普通夜盘。周末时段独立判断。
- [NYSE 日历](https://www.nyse.com/trade/hours-calendars)覆盖至 2029 年。提前收盘日 13:00 结束常规交易，按部分市场的晚市时间显示盘后至 17:00。分钟柱从 13:00 起不算入常规时段。
- 1.43.1 修订仅更新行情时段判定。顶栏使用服务端下发的三个美东自然日的切换点。订单预设、语音及网格使用 `for_orders=True`，保留假日周末和提前收盘的保守边界。市场时段不能替代个券的交易资格及停牌检查。
- `session_bands.py::_session_of` 优先采用合约明确的夜盘窗口。节假日、提前收盘日及 20:00 后的 SMART 分钟柱按行情时钟归类，停盘期间的柱保留并标记为停盘，不更新盘后或夜盘价。
