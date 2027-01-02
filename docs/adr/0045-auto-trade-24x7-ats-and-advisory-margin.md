---
status: Accepted
date: 2027-01-02
decision-makers:
  - 峰哥
supersedes: []
superseded-by: []
tags: [auto-trade, 24x7, margin, advisory]
---

# ADR-0045：自动交易放开正股 24/7 时段，保证金改为开框试算与仅提醒不拦

> **一句结论**：正股自动交易在周末 `24/7` 及工作日/假日早段（`ats_only=True`）改发 `LMT + DAY + includeEarly` 限价单并由本机盯盘主动平仓止损；保证金校验从全链路硬拦截改为开框双端 `whatIf` 精准展示可买/可卖上限、提交及运行仅提醒不锁按钮，真不够由盈透服务器拒单处理。

---

## 1. 背景与问题陈述（Context & Problem Statement）

2027-01-02 实盘排查确认拦截自动交易提交的两处限制：
1. **时段限制**：`grid/auto_trade.py` 原将所有 `ats_only=True`（周末 `24/7` 与工作日美东 `20:00–21:00`）一律判为停盘拒单，即使盈透已通过 Bruce Markets ATS 开放正股 `24/7` 限价成交。
2. **保证金硬拦截**：`ADR-0042` 第 2.1 节要求提交确认框、服务端保存接口、盘中改单及启动前均须 `whatIf` 试算初始保证金够用，否则锁按钮或拒跑；而表单上的「可买 / 可卖」仍使用写死的 `25% / 30%` 粗算，与盈透实际保证金口径脱节。

---

## 2. 决策驱动因素与硬约束（Decision Drivers）

- **安全 / 资金红线**：不修改手动报单出口 `trading/submit.py` 与自动交易发单出口 `papertrader/guard.py`；严禁在 `24/7` 时段发送盈透不支持的 `GTC`/`GTD`/`STP LMT`/`MKT` 订单（遵循 `ADR-0035` 实盘取证）。保留 `ADR-0041` 模拟盘专有的账户余量（`ExcessLiquidity`）断路保护（`guard.py` `brakes=True`），仅移除 `ADR-0042` 第 2.1 节跨实盘/模拟盘的 `whatIf` 初始保证金硬拦截。
- **风险透明**：取消合天侧保证金硬拦截后，仍须向用户准确展示当前双端可买/可卖股数、保证金率与差额提醒。
- **向下兼容**：不破坏 `23×5` 常规时段原有的服务器端附带止盈、止损与到点平仓组单逻辑，不破坏老 `live.db` 的 `pickle` 账本加载。

---

## 3. 备选方案对比（Considered Options）

| 方案 | 核心思路 | 优点 | 缺点与风险 | 结论 |
|---|---|---|---|---|
| **方案 A（入选）** | 正股 `24/7` 发 `LMT + DAY + includeEarly`，止损改由本机盯盘主动平仓；开框双端适中股数 `whatIf` 反推可买/可卖；全链路保证金改为仅提醒不拦 | 周末可即时交易；开框即见准确双端上限，不受大单集中度加收失真影响；不误锁确认按钮 | `24/7` 期间盈透服务器端无止损兜底，本机需保持联网运行 | **采纳** |
| **方案 B（否决）** | 传超大股数（如十万股）做 `whatIf` 探测上限 | 思路直观 | 会触发盈透大仓位集中度惩罚保证金或单笔规模上限拦截，反而得不到准确上限 | 否决 |
| **方案 C（否决）** | 保持周末禁用与保证金硬拦截 | 无本机断网裸敞口 | 无法在 `24/7` 活跃窗口运行计划，且表单估算与真实门槛体验割裂 | 否决 |

---

## 4. 最终决策与理由（Decision Outcome）

1. **放开正股 `24/7` 自动交易（修订 `ADR-0041` 第 4.4 节时段条款）**：
   - `grid/auto_trade.py` 区分真实休市（`_halt`）与交易日美东 `20:00` 日切边界（`_rollover`）：放行周末 `24/7`、假日周末及早段 `20:00–21:00`（假日 `18:00–21:00`）正股计划，但仍禁止跨越休市日、提前收盘 13:00 及交易日 20:00 日切。
   - `papertrader/gateway.py` 为 `early=True` 订单统一设置 `tif="DAY"` 与 `includeEarly=True`（`serverVersion < 228` 自动降级为 `includeOvernight=True`）；补全 `tickType=4`（`LAST`）实时成交价接收，配合 `trader.py::_delayed_bars` 在无 5 秒 `realtimeBar` 的 `24/7` 时段用实时成交/报价拼柱驱动策略。
   - `papertrader/runner.py` 新增 `Order.early: bool = False` 与 `Runner.ats` 属性：`ats=True` 时进场与止盈均发独立 `DAY + includeEarly` 限价单，不附带 `STP LMT` 止损与 `MKT` 到点单；触及止损价时由 `_watch` 立即触发平仓（不等 5 秒）；`closing.py` 在 `ats=True` 时不补发 `solo` 止损单。
2. **开框双端适中股数 `whatIf` 精准测算**：
   - `orderd/ask.py::probe_most` 与 `trading/side_check.py::probe_most_sides`（经 `POST /api/auto-trade/most` 暴露，3 秒缓存）使用约 `$10,000` 名义市值的适中股数（`MNQ` 1 手，正股 `10–100` 股）同时探测买/卖两端 `initMarginBefore`、`initMarginChange` 与 `equityWithLoanBefore`，按「剩余可用初始保证金 ÷ 单股新增保证金」反推最大可买、可卖股数及保证金率，避开集中度加收。
   - `auto-trade-form.js` 选定标的且有价格后异步调用并覆盖 `#at-most` 显示与悬停提示（带递增序号 `mostTurn` 防旧请求覆盖新标的），接口不可用时平滑回退至原粗算。
3. **取消 `whatIf` 初始保证金硬拦截（修订 `ADR-0042` 第 2.1 节，保留 `ADR-0041` 模拟盘余量保护）**：
   - 确认框与盘中修改框均保留非阻塞 `/api/auto-trade/check` 差额与权限提醒，但移除 `hold: !!p.live` / `dialog.hold(...)`；
   - `routes_auto_trade.py` 删除保存与盘中修改时的 `must_afford` 阻断（保留 `outdated()` 旧下单程序保护）；
   - `papertrader/trader.py` 移除 `_start`/`tick` 中的 `afford` 启动阻塞及 `command("edit")` 中的重算拒绝；真实资金不足时交由盈透拒单并经 `reason()` / `on_dead()` 中文透出。
   - `ADR-0041` 的模拟盘账户余量保护（`ExcessLiquidity` `10%/15%/5%`，`guard.py` `brakes=True`）保持不变，实盘维持 `brakes=False`。

---

## 5. 影响、后果与风险缓解（Consequences）

- **正向收益**：周末与早段夜盘可正常提交运行正股自动交易；用户开框即见基于盈透实时保证金的精确可买/可卖上限，且不再被本地试算误锁提交按钮。
- **引入的新复杂度或代价**：`24/7` 时段没有盈透服务器端止损单保护，本机休眠或断网期间仅依靠已挂的 `DAY + 24/7` 限价单。
- **针对性缓解措施**：`24/7` 计划触及止损价时零延迟触发主动限价平仓；传统 `23×5` 计划仍保留完整的服务器端 `STP LMT` 止损与 OCA 组单保护。

---

## 6. 跨模型 / 异构评审结论（可选）

写后将执行 `triad_review.py review --repo .` 复核并吸收有效 P0/P1 意见。

---

## 7. 可证伪的验证门禁（Verification & Gates）

- [ ] `guard.py` 与 `trading/submit.py` 零改动，`test_no_place_order.py` 与全量 `pytest` 全绿。
- [ ] `test_ats_24x7.py` 覆盖周末/夜盘仅发 `LMT + DAY + includeEarly`、无 `STP LMT`/`MKT`/`GTC`/`GTD`、软件止损即刻平仓、`serverVersion < 228` 降级与旧 `pickle` 兼容。
- [ ] `test_auto_trade_side_check.py`、`test_afford.py`、`test_edit.py` 验证开框 `probe_most` 计算精确、确认框不锁按钮、提交/修改/启动不再因保证金不足硬拦截。
- [ ] 静态门禁（`check_ai_entry.py`、`code_index.py sync --check`、`check-flows`、`check_desk_ui_usage.py --check`、`audit_ai_ui_coverage.py --check`、`release.py check`、`sync_facts.py --check`）全部通过。

---

## 8. 重开条件（Reopen Triggers）

1. 若 IBKR 在 `24/7` 时段开放 `STP LMT` 或 `GTC` 原生支持，则切回服务器端止损保护；
2. 若实盘运行中因取消保证金拦截导致频繁触发 `201` 拒单噪音，则按需增加用户可选的「保证金不足时拦截」开关。

---

## 9. 关联文档与代码指针

- 关联 ADR：[ADR-0035](0035-us-equity-24x7-early-session-day-only-tif.md)、[ADR-0041](0041-auto-trade-paper-execution.md)、[ADR-0042](0042-auto-trade-live-execution.md)
- 关键实现文件：`restart/engine/src/ibkr_engine/grid/auto_trade.py`、`restart/papertrader/src/papertrader/gateway.py`、`restart/papertrader/src/papertrader/runner.py`、`restart/papertrader/src/papertrader/closing.py`、`restart/papertrader/src/papertrader/trader.py`、`restart/engine/src/ibkr_engine/orderd/ask.py`、`restart/engine/src/ibkr_engine/trading/side_check.py`、`restart/engine/src/ibkr_engine/web/routes_auto_trade.py`、`restart/engine/src/ibkr_engine/web/static/auto-trade-form.js`
- 关联测试文件：`restart/papertrader/tests/test_ats_24x7.py`、`restart/engine/tests/test_auto_trade_side_check.py`、`restart/engine/tests/test_auto_trade_before_stop.py`、`restart/engine/tests/test_auto_trade_paper.py`、`restart/papertrader/tests/test_afford.py`、`restart/papertrader/tests/test_edit.py`
