---
status: Accepted
date: 2026-12-07
decision-makers:
  - 峰哥
supersedes:
  - ADR-0012（前台期权链 one_shot 即用即撤传输章节）
superseded-by: []
tags:
  - options
  - option-catalog
  - websocket
  - pacing
  - ib-gateway-10.53
  - safety
---

# ADR-0013：期权链两阶段真值目录、视口差分流与双层限流线数账本

> **一句结论**：针对 `CRWV` 实盘期权链反复出现「超过每分钟预算 120」「后半段含 ATM 整行 `--`」「`usopt` 农场 `2108→2119` 反复冷启动」「`OI` 长期 `--`」及隐藏的错 `conId` 串台、撤盘 `-1` 旧价滞留与 `101` 满线崩溃，确立四层根治架构——**两阶段真值合约目录（`reqSecDefOptParams` + 单到期日 `reqContractDetails`）+ 按 `conId` 隔离的视口差分流（共享内存池 + 只读 `/api/ws/panel` 推送）+ 三态盘口/参考价安全门 + 双层令牌桶限流与原子线数账本**，局部取代 [ADR-0012](0012-panel-readonly-websocket-and-ondemand-options.md) 前台期权链每次交互 `one_shot=1` 即用即撤的传输决策。

---

## 1. 背景与问题陈述（Context & Problem Statement）

2026-12-07 实盘查看 `CRWV` T 型期权链（10 档 `43.5–48`，`46.5` 为 ATM）时，暴露出多轮局部修补叠加引发的系统性缺陷：

1. **自设 `120/min` 保险丝与 `one_shot` 40 条/次放大的正面对撞**：
   - `pacing.py` 将 `cancelMktData` 与心跳全部计入 `120/min` 预算（IBKR 官方硬限为 `50 msg/s`，无 `120/min` 限制），而 `one_shot=1` 单次拉 10 档产生 `20 开 + 20 撤 = 40` 条出站消息；3 次交互即打爆 `120/min`。
   - 开流按行权价从低到高升序发射且被拒即弃，导致预算耗尽后直接截断 `46.0–48.0`（含 `46.5 ATM`），前端又静默渲染为 `--`；且 `skip_snapshots` 与 `pacer_per_min` 告警永不自动复位，`error_counts` 按进程终身累加导致 3 次只读确认 `321` 误锁全站 30 秒。
2. **短命流导致 `usopt` 农场冷启动与慢字段 `OI` 饥饿**：
   - `one_shot` 结束后立即全撤令活跃期权线归零，IB Gateway 将 `usopt` 置为按需休眠（`2108`），下次点击唤醒（`2119`）耗时 ~2.0s 吃干 2.2s 超时；`genericTick 101` 的 `OI`（`tickSize 27/28`）晚于 BBO 到达，在 `0.3s` 宽限内被截断，全表呈 `0/--`。
3. **合约真值与资金安全隐患**：
   - `reqSecDefOptParams` 返回全到期日笛卡尔并集，切远期到期日会产生幽灵行权价（`Error 200`）并丢弃非同名 `tradingClass` 周权；
   - `option_single_quote` 命中链池时未校验 `con_id`，存在同 strike/right 多 `conId` 报价串台风险；`resolve_option_contract` 未校验 `contractDetailsEnd` 即写 1 小时正缓存；
   - `_on_opt_pool_tick` 用 `price > 0` 忽略做市商撤盘 `-1.0` 哨兵，既让无盘口腿傻等满超时，又在常驻流中保留过期旧价；同时丢弃 `TICK_CLOSE(9/75)`、`tickOptionComputation(13/83)` 理论价 `optPrice`；
   - `_release_page_market_line` 存在未定义变量 `md_type`/`delayed` 隐患且 `_mkt_line_cap` 误设成纯股票线数永不复位；`engine_options_range` 传 `owner=""` 绕过 `takeover=False` 抢占前台期权池。

---

## 2. 决策驱动因素与硬约束（Decision Drivers）

- **资金安全红线**：严守 [ADR-0002](0002-physical-order-isolation-and-four-gate-safety.md)，`ws_panel.py` 保持结构性只读隔离；无有效双边盘口（仅昨收 `close` 或理论价 `model_px`）时，`Mid` 保持 `--` 且订单票据**严禁自动预填限价单价格**；所有单腿与链池复用严格校验 `conId`。
- **防死锁与容量约束**：承接 [ADR-0011](0011-ib-gateway-anti-deadlock-and-l7-freeze-guard.md)，总出站滚动 1 秒严格 `<= 40 msg/s`（行情新开 `<= 35 msg/s`，退订与心跳优先）；全引擎活跃行情线原子受控 `<= 95` 线（UI 期权视口最多 10 档 20 线，预留至少 5 线给正股/持仓）。
- **低延迟与零轮询体验**：延续 [ADR-0012](0012-panel-readonly-websocket-and-ondemand-options.md) 前端零 `setInterval` 轮询原则；可见视口期间维持热流零重复开撤（视口不变 `cancelMktData == 0`），切离 Tab / 隐藏 `10s` / 断连 `3s` 后释放归零。

---

## 3. 备选方案对比（Considered Options）

| 方案 | 核心思路 | 优点 | 缺点与风险 | 结论 |
|---|---|---|---|---|
| **方案 A（入选）：真值目录 + 视口差分流 + 只读 WS 推送 + 双层限流** | `reqSecDefOptParams` + 单到期日 `reqContractDetails` 拿真实 `conId`；前台可见视口经 `/api/ws/panel` 声明 `option_chain`，后端按 ATM 向外差分开流并推 `options` 帧；扫链走独立批量池 | 消灭 40 条/次开撤放大与 `usopt` 冷启动；迟到 `OI`/Greeks 自动补齐；对齐 `NautilusTrader`/`LEAN`/`TWS`；严守 ADR-0002 只读边界 | 需局部取代 ADR-0012 前台 `one_shot=1` 口径；大标的单到期日目录需加行数与超时保护 | **采纳** |
| **方案 B（降级兜底）：后端驻留池 + 前端维持 HTTP 手动拉取** | 后端保留热流但前端不走 WS 推送 | 改动较小，作为 WS 断开时的自然降级路径 | 迟到 `OI` 与实时盘口需人工点刷新才可见 | **仅作降级通道** |
| **方案 C（否决）：继续修补 `one_shot=1` 或改原生 `snapshot=True`** | 延长快拍等待或改 IB 原生快照 | 表面看平时零占线 | 原生 `snapshot=True` 禁带 `100,101`（报 `321` 自触发退避）；短命流仍反复 `20 开 + 20 撤` 并让 `usopt` 休眠 | **否决** |

---

## 4. 最终决策与理由（Decision Outcome）

1. **双层限流与原子线数账本（`pacing.py` / `constants.py` / `ibapi_book_tape.py` / `ibapi_session.py`）**：
   - 秒级 `<= 40/s`（新开 `<= 35/s`）硬顶不变；默认分钟新开预算调为 `360/min` 且**仅计新开行情/快照请求**（`cancel*` 与心跳不占分钟新开预算），新增单合约 60s 重复开撤抖动保护；
   - 窗口回落后自动复位 `skip_snapshots` 与瞬态告警；`error_counts` 退避改按 60s 滚动窗口且排除 `readonly-321` (`kind="hint"`)；
   - 删除 `_release_page_market_line` 误粘贴的未定义变量分支，`_mkt_line_cap` 按全引擎实际占线统计并在重连/`2104`/300s 后自动复位；开流统一在锁内原子预占席位。
2. **两阶段真值合约目录与 ATM 向外成对调度（`ib/option_catalog.py` / `ib/ibapi_options_pool.py`）**：
   - `reqSecDefOptParams` 保留全部合法 `SMART` 系列并按到期日映射候选行权价；选中单到期日时单飞调用 `reqContractDetails`（设 1200 行上限与 `contractDetailsEnd` 完整性校验）缓存 30 分钟真实 `(strike, right) -> conId` 目录，超时/限流时平滑回退并标 `strikes_verified=False`；
   - 所有期权开流按 `|strike - ATM|` 由近及远、`C/P` 成对发射，截断时只弃翼部保 ATM；单腿复用严格校对 `con_id`。
3. **三态盘口、`-1` 哨兵与休市参考价安全门（`ibapi_options_pool.py` / `desk-options.js` / `order-ticket-opt.js` / `order-ticket.js`）**：
   - `Bid/Ask <= 0`（`-1` 哨兵）立即清除旧价并标记 `no_quote`，允许快拍早退；完整捕获 `TICK_CLOSE(9/75)`、`tickOptionComputation(13/83)` 的 `optPrice` 与 `10090` 非终止部分权限；
   - 前端 `md_type=0` 不再误标「实时期权」；无有效双边 BBO 时 `Mid` 保持 `--` 仅弱展示 `收 / 理` 参考价，点击进入交易抽屉**绝不自动预填限价**。
4. **共享视口差分流、多标签页单主租约与只读 WS 推送（`ws_panel.py` / `panel-live.js` / `desk-options.js` / `engine_options_range.py`）**：
   - `/api/ws/panel` `sync` 白名单新增只读 `option_chain` 视口声明与 `options` 推送帧（`pump_once` 仅纯内存读取，零阻塞）；多标签页同链共享流、异链由最新聚焦页接管且旧页冻结提示；
   - `engine_options_range` 迁至独立 `_opt_batch_by_req` 批量通道，优先零成本复用前台池重合腿并按 `right_filter` 减半开流，绝不抢占前台 UI 池。

---

## 5. 影响、后果与风险缓解（Consequences）

- **正向收益**：彻底根除 `120/min` 误杀与后半段空白、`usopt` 反复冷启动、`OI` 饥饿、幽灵行权价、`conId` 串台、`-1` 撤盘旧价滞留与 `101` 崩溃；前台停留看链期间出站消息归零、迟到 `OI`/Greeks 实时推送。
- **局部替代声明**：取代 [ADR-0012](0012-panel-readonly-websocket-and-ondemand-options.md) §4.2 / §5 中前台期权链「每次点击 `one_shot=1`、稳态占线恒为 0」的表述，演进为「可见期权链视口维持 `<=20` 路差分热流（视口不变 `cancelMktData == 0`），切离 Tab / 隐藏 `10s` / 断连 `3s` 后释放归零」；后端 `one_shot=1` 仍保留供 AI / MCP 只读查询与向后兼容。
- **风险缓解**：大标的（`SPY`/`NVDA`）单到期日 `reqContractDetails` 设 `1.2s–1.8s` 超时与 `1200` 行保护，未收齐不阻塞首屏且优雅回退并集。

---

## 6. 跨模型 / 异构评审结论

2026-12-07 落地前并发执行 **Claude CLI（`--permission-mode plan`）** 与 **Codex CLI（`gpt-6.2-astra`，read-only + 离线假时钟探针）** 异构红队复核，全部关键发现已吸收：
1. 纠正 `option_single_quote` 忽略 `con_id` 串台与 `resolve_option_contract` 未收 `End` 误缓存；
2. 纠正 `-1` 撤盘哨兵未清旧价及 `tickType=83` 延迟模型被 `80` 遮蔽问题；
3. 揪出 `_release_page_market_line` 未定义变量 `md_type`/`delayed` 崩溃与 `_mkt_line_cap` 永不复位、`engine_options_range` 空 `owner` 抢池与 `readonly-321` 污染退避计数器；
4. 确立休市参考价不自动预填限价单的资金安全门禁。

---

## 7. 可证伪的验证门禁（Verification & Gates）

- [ ] `restart/engine/tests/test_adr0013_options_architecture.py` 全绿（覆盖 6 大门禁：限流分离与自动复位、ATM 向外成对与 95 线原子并发及 `101` 修复、`conId` 隔离与 `End` 完整性、`-1` 清旧价与早退及 `close/model_px/83/OI`、`range-pricer` 零抢池、WS `option_chain` 视口差分与 Node VM 无盘口免预填限价）。
- [ ] 全量 `pytest`（`restart/engine`）0 failed；全量前端 JS `node --check` 0 errors；`test_structural_unification.py` 行数、CSS 字体、Mixin 冲突与 ADR 索引守门全绿；`test_ws_panel_structural_readonly_isolation_adr0002` 全绿。
- [ ] 独立沙盒端口（`8788`）右栏浏览器 E2E 实测确认期权链渲染、ATM 居中、OI 显示、无盘口 `收 / 理` 参考不误填限价且控制台 0 报错。

---

## 8. 重开条件（Reopen Triggers）

1. 若实盘在 `SPY`/`NVDA` 单到期日 `reqContractDetails` 上观测到持续超过 `1.5s` 的 `EReader` 回调阻塞，应重开评估按 `right` 拆分或后台异步预热目录；
2. 若未来引入多腿组合策略（Combo/BAG）或高频做市需求，需重开评估独立期权行情连接与专用 `clientId`。

---

## 9. 关联文档与代码指针

- 关联决策：[ADR-0002](0002-physical-order-isolation-and-four-gate-safety.md) · [ADR-0011](0011-ib-gateway-anti-deadlock-and-l7-freeze-guard.md) · [ADR-0012](0012-panel-readonly-websocket-and-ondemand-options.md)
- 关键实现文件：`restart/engine/src/ibkr_engine/constants.py` · `restart/engine/src/ibkr_engine/ib/pacing.py` · `restart/engine/src/ibkr_engine/ib/option_catalog.py` · `restart/engine/src/ibkr_engine/ib/ibapi_options_pool.py` · `restart/engine/src/ibkr_engine/ib/ibapi_book_tape.py` · `restart/engine/src/ibkr_engine/ib/ibapi_portfolio.py` · `restart/engine/src/ibkr_engine/ib/ibapi_session.py` · `restart/engine/src/ibkr_engine/engine_order_ticket.py` · `restart/engine/src/ibkr_engine/engine_options_range.py` · `restart/engine/src/ibkr_engine/web/ws_panel.py` · `restart/engine/src/ibkr_engine/web/app.py` · `restart/engine/src/ibkr_engine/web/static/panel-live.js` · `restart/engine/src/ibkr_engine/web/static/desk-options.js` · `restart/engine/src/ibkr_engine/web/static/order-ticket-opt.js` · `restart/engine/src/ibkr_engine/web/static/order-ticket.js`
- 关联测试文件：`restart/engine/tests/test_adr0013_options_architecture.py` · `restart/engine/tests/test_ws_panel_and_ondemand_options.py` · `restart/engine/tests/test_gateway_anti_deadlock.py` · `restart/engine/tests/test_options_p0_hardening.py` · `restart/engine/tests/test_structural_unification.py`
