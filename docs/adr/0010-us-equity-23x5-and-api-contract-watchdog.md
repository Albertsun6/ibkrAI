---
status: Accepted
date: 2026-12-07
decision-makers:
  - 峰哥
supersedes: []
superseded-by: []
tags:
  - us-equity-23x5
  - market-data-routing
  - risk-guards
  - api-watchdog
---

# ADR-0010：美股 23×5 全时段统一架构、`SMART` 单轨收敛与 API 契约异常跟踪自愈

> **一句结论**：面向 2026-12-06 生效的美股 23×5 交易机制，决定统一采用「`21:00–20:00 ET` 标准 23×5 + `20:00–21:00 ET` 日切停盘窗」单一时段状态机、全面收敛至 `SMART` 单轨行情/报单（彻底下线废弃的 `exchange="OVERNIGHT"` 与 `OVT`）、实施安全优先的盘外报单双护栏，并新增 `api_health.py` 对 IB Gateway / `ibapi` / 本机模型 / Flex 协议漂移与异常进行持续追踪与自动隔离自愈；放弃接入无 SIP 保护的 `20:00–21:00 ET` `EARLY` ATS 暗盘。

---

## 1. 背景与问题陈述（Context & Problem Statement）

2026-12-06 起，NYSE Arca、Nasdaq、Cboe EDGX、MEMX 等美国主流交易所与合并行情源 SIP（CTA/UTP）、清算所 DTCC/NSCC 正式上线美股 23×5 连续交易（周日 `21:00 ET` 开盘至周五 `20:00 ET` 收盘，周一至周四 `20:00–21:00 ET` 停盘 1 小时处理日切与公司行动）。IBKR 同步在 `IB Gateway 10.53` / `TWS API 10.53` 废弃旧版 `exchange="OVERNIGHT"` 报单目的地与 `OVT`/`OND` 有效期，将 23 小时交易收编至 `SMART + outsideRth=True`。

经本机实盘体检与全仓只读盘点，旧架构出现 5 类结构性断裂：
1. **时段状态机四处分裂**：`us_session.py`、`watchlist_quote.py`、`detail_feed.py`、`session_bands.py` 各自硬编码 `20:00–03:50` 与 `09:30–16:00`，将 `20:00–21:00 ET` 停盘窗误判为夜盘，且盘外分钟图缓存 TTL 退化为 6 小时。
2. **旧 `OVERNIGHT` 双订造成全局降级污染**：本机已升级 `IB Gateway 10.53`，实盘 `SMART` 合约已切为 `21:00–20:00 ET` 23 小时；继续对持仓正股额外订 `exchange="OVERNIGHT"` 触发 `Error 354` 并经 `_switch_delayed_once()` 发送会话级 `reqMarketDataType(4)` 污染全站实时流。
3. **跨午夜与昨收基准错位**：`_session_marks` 按美东自然日翻页，跨 `00:00 ET` 清空前半夜夜盘价；`fills.py`、`trader_reports.py`、`pnl_reports.py` 对夜盘成交的交易日归属互不一致。
4. **盘外报单闭环不完整且缺少正股盘外风控**：正股快捷平仓与 `OCA` 强制 `outside_rth=False`，括号单子腿写死 `outsideRth=False`，语音/本地 `18082` 不识别夜盘，且正股缺少盘外宽点差与夜盘 `±20%` LULD 价格笼子保护。
5. **缺少上游 API 契约变化与异常跟踪自愈能力**：Gateway 与 `ibapi` 版本错位（`10.53` vs `10.50.2`）、`tradingHours` 缓存过期及新增错误码无结构化监测与一键安全自愈入口。

---

## 2. 决策驱动因素与硬约束（Decision Drivers）

- **安全 / 资金红线**：严守 `ADR-0002` 唯一报单入口物理隔离（`placeOrder(`、`.transmit = True`、`reqGlobalCancel(` 仅限 `trading/submit.py`）；默认预设严禁自动开启 `outside_rth=True`；盘外薄流动性场景必须具备点差与限价保护笼子，且绝不自动代人下单。
- **延迟 / 性能 / 稳定性要求**：消除双倍行情线与 50% 冗余历史 K 线 Pacing 消耗；单标的 `Error 354` 必须局部隔离，严禁连坐污染全局实时行情；北美 `00:15–01:45 ET` 系统日切期间维持快速自动重连，缩短夜盘断流时长。
- **运维成本 / 单人使用体验约束**：不要求为 1 小时低流动性 ATS 暗盘强制升级全套 Python SDK；提供零散文的 `#status` API 健康看板与一键安全自愈按钮。
- **与既有模块或测试门禁的兼容性**：严守 `runtime.py < 2100`、`web/app.py < 480`、`desk.js < 1500`、`order-ticket.js < 1200`、`ibapi_session.py < 1500` 行数门禁、Mixin 方法无重名、全站 `atomic_json` 落盘与写接口严格 CSRF 校验。

---

## 3. 备选方案对比（Considered Options）

| 方案 | 核心思路 | 优点 | 缺点与风险 | 结论 |
|---|---|---|---|---|
| **方案 A（入选）** | 聚焦 `21:00–20:00 ET` 23×5 标准主干；`20:00–21:00 ET` 设为休市日切窗（`pause`）；全面收敛 `SMART` 单轨；方案 A 安全优先盘外开关 + 双护栏 + `api_health.py` 契约看门狗 | 消除双倍行情线与 `354` 全局污染；零风险避开无 SIP 的 1 小时 ATS 暗盘；交易日与 Flex 100% 同源对齐；兼容现有 `ibapi 10.50.2` 与未来 `10.53+` | 不支持周一至周四 `20:00–21:00 ET` 及周日 `18:00–21:00 ET` 的 `EARLY` ATS 撮合 | **采纳** |
| **方案 B（否决）** | 强升 `ibapi 10.53+` 并同时接入 `EARLY` ATS（`includeEarly=True` / `TIF="EPD"`）实现 24×5 | 覆盖周一至周四 `20:00–21:00 ET` 停盘空档 | 该 1 小时无 SIP 合并 NBBO 且公司行动/日切正在执行，点差与拒单风险高；账本失去干净日切边界 | 否决 |
| **方案 C（否决）** | 保留 `SMART` + `OVERNIGHT` 双轨订阅，仅打补丁修正时间点 | 改动面表面较小 | `exchange="OVERNIGHT"` 已被上游废弃，持续触发 `200`/`354` 错误并浪费 50% 行情与历史 Pacing 预算 | 否决 |

---

## 4. 最终决策与理由（Decision Outcome）

1. **统一 23×5 时段状态机与交易日（`us_session.py`）**：
   - 时段枚举：`overnight`（`21:00–04:00 ET`）、`pre`（`04:00–09:30 ET`）、`rth`（`09:30–16:00 ET`，早收盘 `13:00`）、`post`（`16:00–20:00 ET`）、`pause`（周一至周四 `20:00–21:00 ET`，`休市·日切`，`closed=True`）、`early_close`、`weekend`、`holiday`（补齐 2025–2028 年 NYSE 日历）。
   - 全栈统一 `equity_trade_date(moment)`：美东 `>= 20:00`（含周日/节假日晚 `21:00` 开盘的夜盘）顺延至下一有效美股交易日；`fills.py`、`ledger.py`、`trader_reports.py`、`pnl_reports.py`、`_session_marks` 与 IBKR Flex 官方 `tradeDate` 同源对齐。
2. **`SMART` 单轨行情/K 线收敛与缓存自愈**：
   - 下线 `ibapi_options_pool._sync_overnight_market_data` 与 `detail_feed` 的 `|ovn` 历史请求；`session_bands.py` 原生切分 `SMART` `21:00–20:00 ET` 四时段分钟柱；升版 `INTRADAY_STAMP_REV = 3` 并自动淘汰旧 `04:00–20:00` 7 天合约缓存；分钟 K 线 TTL 改用 `is_us_equity_extended_open` 保证 23 小时内每 `60s` 刷新。
3. **全时段报单闭环（安全优先方案 A）与正股盘外风控双护栏**：
   - 交易抽屉常驻正股「全时段（夜盘/盘前盘后）」开关（默认不勾，盘外时段黄字提醒）；解锁正股 `close` 与 `oca_tp_sl` 盘外生效；括号/OCA 子腿默认仅盘中生效，提供独立 `child_outside_rth` 可选开关并同步接入 `verify_amend_outbound_parity` 与确认指纹；清理 `order_policy.py` 废弃 `OVT`；语音与本地 `18082` 支持显式溯源识别 `"夜盘/盘前/盘后/全时段"`。
   - 正股盘外双护栏：盘外点差 `> 1.5%` 告警；语音/AI“现价/对手价”盘外点差 `> 1.0%` 禁止自动代填；盘外限价偏离参考价 `> 5%` 强警告、`> 20%` 触及交易所夜盘 LULD 价格带前置拦截。
4. **API 协议变化与异常跟踪自愈（`api_health.py`）**：
   - 实时监测握手版本/字段漂移、`ContractDetails.tradingHours` 时段契约漂移（自动失效过期缓存）、IB 错误码分类归因与未知新错误码捕获、活跃时段行情静默僵死及 `18081`/`18082`/Flex 异常；
   - `req_id > 0` 的单标的 `Error 354/10186` 改为单流隔离，严禁触发全局 `reqMarketDataType(4)`；
   - 提供 `GET /api/diagnostics/api-health` 只读诊断与 `POST /api/diagnostics/api-health/heal`（严格 CSRF，仅执行只读缓存清理/行情模式复位/对账自愈），在 `#status` 面板与 AI 诊断工具同步透出。
5. **北美 `00:15–01:45 ET` 系统日切窗优化**：
   - 保持静默抑制外部 Webhook 断线噪音，但心跳超时不再放任挂起，改为主动断开并以 `<= 5s` 短退避自动重连，保护夜盘撤改单连续性。

---

## 5. 影响、后果与风险缓解（Consequences）

- **正向收益**：彻底消除旧 `OVERNIGHT` 导致的 `Error 354` 全局降级与 50% 冗余订阅/历史 Pacing 消耗；全站行情、分时图、成交流水与双人分账在 23×5 跨午夜场景下口径完全统一；上游 API 协议变更可在毫秒级被嗅探、隔离并在面板透明告警。
- **引入的新复杂度或代价**：新增 `api_health.py` 状态持久化（`data/api_anomalies.json`）与 `order_ticket.py` `child_outside_rth` 子腿校验分支。
- **针对性缓解措施**：`api_anomalies.json` 严格经 `atomic_json` 原子写入且保留上限 100 条；`order-ticket.js` 将辅助渲染下沉至 `order-ticket-opt.js` 守住 `< 1200` 行红线；零改动 `desk.js` 守住 `< 1500` 行红线。

---

## 6. 跨模型 / 异构评审结论（可选）

本决策实施前已执行只读异构 CLI 复核（`claude -p --permission-mode plan` 完成并返回 4 条关键改进；`codex exec -s read-only --ephemeral` 在 60s 超时未返回），全部 4 条意见均已采纳并纳入实施与门禁：

1. **Paper 账户全量无订阅时的 `Error 354/10186` 升级回退（高危）**：若账户完全无实时订阅，IB Gateway 会对每个订阅 `req_id > 0` 分别回报 `354/10186`；纯单流隔离将导致纸盘永远无法回退 `MKT_DATA_DELAYED_FROZEN (4)`。**落盘方案**：保留单流隔离防止单个废路由/单标的无权限拖垮全局，同时增加确定性升级规则——若 60 秒内有 `>= 3` 个不同标的/流触发 `354/10186` 且当前会话收到 `0` 条 live `md_type == 1` Tick，则自动升级调用 `_switch_delayed_once()`；`req_id <= 0` 仍立即降级。
2. **`child_outside_rth` 改单防覆盖与 fail-closed 校验（高危）**：`trading/order_checks.py` 中 `verify_amend_outbound_parity` 对 `parent` 与子腿统一强制校验 `outside_rth`（移除 `hasattr` 静默跳过，期望 `True` 但缺失属性即 fail-closed 拒单），并在 `trading/submit.py` 改单构造路径中显式保留子腿 `outside_rth`。
3. **`POST /api/diagnostics/api-health/heal` 边界与防抖（中危）**：明确界定为「状态/会话安全自愈（绝不触碰任何报单或撤单接口）」；强制严格 `csrf_headers_error(..., require_json=True)`、15 秒冷却防抖与审计日志；若当前处于「纸盘全局 0-Tick 354 升级延时」状态，默认自愈不盲目强切 `MKT_DATA_LIVE (1)`（除非显式传入 `reset_market_data_type=True`）。
4. **`equity_trade_date` 全边界真值表（中危）**：在 `us_session.py` 与单测中全覆盖：周一至周四 `19:59 ET` 归当日、`20:00–23:59 ET` 归下一有效交易日（自动跳过节假日）；周五 `20:00 ET` 至周日 `23:59 ET` 归下一有效交易日；节假日前夜 `21:00 ET` 休市且跳过假日；节假日当晚 `21:00 ET`（如感恩节周四晚）若次日开市则进入 `overnight` 并归属次日（黑色星期五）。

---

## 7. 可证伪的验证门禁（Verification & Gates）

- [x] `ADR-0010` 登记至 `docs/adr/README.md` 且通过 `test_structural_unification.py` ADR 索引门禁；
- [x] 全量 `pytest`（含新增 `test_us_equity_23x5_and_api_health.py`）`0` 失败；
- [x] 全量静态 JS `node --check` `0` 错误，且 `desk.js < 1500`、`order-ticket.js < 1200`、`web/app.py < 480`、`runtime.py < 2100`、`ibapi_session.py < 1500`；
- [x] `POST /api/diagnostics/api-health/heal` 纳入 CSRF 403 门禁测试且 `test_no_place_order.py` 全绿；
- [x] 独立沙箱端口右侧内置浏览器 E2E 实测通过（交易抽屉全时段开关/盘外提示 + `#status` API 契约自愈面板，控制台 `0` 报错）。

---

## 8. 重开条件（Reopen Triggers）

1. 若未来美国交易所与 SIP 取消 `20:00–21:00 ET` 停盘窗并升级为 24×5 连续交易（`api_health.py` 将自动触发 `TRADING_HOURS_SCHEMA_CHANGED` 告警），则新开 ADR 取消 `pause` 时段并评估 `ibapi 10.53+` `includeEarly` 接入；
2. 若未来美股主流个股期权（`OPT`）开放 23×5 盘外交易，则新开 ADR 评估期权盘外流动性与 Greeks 定价护栏；
3. 若单流 `354` 隔离后仍观测到非权限原因导致的批量行情卡死超过 `5` 分钟，则重评活跃流自愈重试策略。

---

## 9. 关联文档与代码指针

- 关联规格 / 手册：[现行架构.md](../现行架构.md)、[合天功能规格_WBS.md](../合天功能规格_WBS.md)
- 关键实现文件：`us_session.py`、`session_bands.py`、`api_health.py`、`ib/ibapi_session.py`、`ib/ibapi_options_pool.py`、`ib/ibapi_portfolio.py`、`ib/detail_feed.py`、`quote_display.py`、`watchlist_quote.py`、`picks_market.py`、`order_ticket.py`、`order_policy.py`、`trading/submit.py`、`trading/order_checks.py`、`voice_local_intent.py`、`voice_order/parser.py`、`fills.py`、`trader_reports.py`、`pnl_reports.py`、`web/static/order-ticket.js`、`web/static/order-ticket-opt.js`
- 关联测试文件：`restart/engine/tests/test_us_equity_23x5_and_api_health.py`、`test_structural_unification.py`
