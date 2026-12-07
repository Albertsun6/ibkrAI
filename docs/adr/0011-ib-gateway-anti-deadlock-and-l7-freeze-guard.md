---
status: Accepted
date: 2026-12-07
decision-makers:
  - 峰哥
supersedes: []
superseded-by: []
tags:
  - ib-gateway
  - deadlock
  - pacing
  - multi-tab
  - watchdog
---

# ADR-0011：IB Gateway 防死锁四层加固、多标签页订阅隔离与 L7 假死熔断机制

> **一句结论**：针对闭源 IB Gateway（`10.53` / Java `25.0.5`）在高频请求洪峰下 `JTS-EMsgPacer` 与 `JTS-ushmdsDispatcher` 的 AB-BA 死锁缺陷，确立四层防御架构——**IBC 重启窗口校准（L1）+ 多标签页租约隔离/权限负缓存/客户端出站硬限流（L2）+ 逐笔纯实时流 `num_ticks=0` 物理绕行（L3）+ 保免 2FA 会话的 L7 假死探针与 `kill -3` 低频熔断（L4）**，放弃依赖网关侧 `+PACEAPI` 与激进自动 `SIGKILL`。

---

## 1. 背景与问题陈述（Context & Problem Statement）

2026-12-07 实盘运行期间发生两次 IB Gateway 锁死/断连事故，经 `JTS-DeadlockMonitor-2` 线程栈与引擎 `engine.log`、`/healthz` 交叉取证确认：
1. **闭源网关内部 AB-BA 死锁**：`JTS-ushmdsDispatcherS37` 持有 `jhmds.tickbytick` 映射锁 `HashMap@3cf5992a` 等待 API 会话锁 `jextend.dH@1ea962e2`，同时网关限流线程 `JTS-EMsgPacer` 持有网关全局核心锁 `Object@3bf0c362` 与 `jextend.dH@1ea962e2` 反向等待 `HashMap@3cf5992a`。全局锁被抱死后，`CCPDispatcher` 与 `usfarmDispatcher` 全部冻结，而 TCP `4001` 仍能完成三次握手但新连接握手卡死，引擎每 17 秒超时重连在网关堆出数百个 `JTS-EServerSocket` 死线程，且维护窗内静默盲等了 48 分钟。
2. **引擎侧请求风暴诱因**：后台留存 5 个面板标签页连接，因关注页 `/api/watchlist/presence` 缺少 `tab_id` 租约、期权池 `owner` 跨标签页重名（`ot_1` / `chain_tab`）、选股租约按续租 `ts` 倒序互相挤占，以及 `RequestMonitor.admit(now=...)` 未对非快照方法硬拦截反倒拦截了带 `skippable=True` 的期权 `cancelMktData`，导致 6 分钟内向网关轰炸 `1359` 次 `reqMktData` 与 `1309` 次 `cancelMktData`（峰值 `485 条/分钟`），直接激活 `JTS-EMsgPacer`。
3. **IBC 冬令时偏移**：`restart/gateway/ibc.env` 原 `IBC_AUTO_RESTART_TIME="12:15 PM"` 在美东冬令时（EST）对应 `23:15 ET`，早于合天维护窗（`00:15–01:45 ET`）整整 1 小时。

---

## 2. 决策驱动因素与硬约束（Decision Drivers）

- **安全 / 资金红线**：不触碰 `trading/submit.py` 报单边界；任何假死恢复重连后必须先完成未结订单、成交与持仓全量对账；严禁误杀正常 2FA 登录或短暂网络抖动（`1100/2110`）。
- **稳定性要求**：客户端总出站速率滚动 1 秒严格 `<= 40 msg/s`（其中行情新开订阅 `<= 35 msg/s`），永不触发网关 `50 msg/s` `EMsgPacer`；稳态多标签页并发下 `cancelMktData` 抖动归零。
- **运维成本 / 单人使用体验约束**：实盘周内依赖免 2FA 热重启会话（`Restart=OK`），必须避免因看门狗盲目 `SIGKILL` 导致工作日在无手机看守时被强制要求重新点 2FA。
- **兼容性**：保持既有单标签页无 `tab_id` API 调用、行数红线（`runtime.py < 2100`、`app.py < 650`、`desk.js < 1500`）与全量 `pytest` 兼容。

---

## 3. 备选方案对比（Considered Options）

| 方案 | 核心思路 | 优点 | 缺点与风险 | 结论 |
|---|---|---|---|---|
| **方案 A（入选）：L1–L4 引擎防洪隔离 + 逐笔 `num_ticks=0` + 保守 L7 假死熔断** | 客户端彻底消灭风暴并绕开 `jhmds.tickbytick` 历史锁；L7 确认假死后 `kill -3` 无阻塞留证 + `120s→300s` 退避 + 紧急告警，不自动 `SIGKILL` | 根治风暴诱因；零 `HMDS` 逐笔锁接触；不破坏周内免 2FA 热重启会话；实现简洁可全量单测覆盖 | 极端真死锁时仍需峰哥介入重启网关（或在后续显式授权软重启） | **采纳** |
| **方案 B（否决）：激进看门狗自动 `SIGKILL` + `jstack` + 扩堆至 `2GB`** | 发现超时即跑 `jstack` 并 `SIGKILL` 由 `launchd+IBC` 重拉起 | 理论上可无人值守重启 | 异构红队指出：`SIGKILL` 破坏免 2FA 会话反而造成需人工 2FA 的长期停机；死锁 JVM 上 `jstack` 自身会挂起；堆仅用 30% 盲扩反而拉长 GC 停顿 | 否决 |
| **方案 C（保留观察）：`reqTickByTickData(num_ticks=0)` + 独立 `reqHistoricalTicks` 首屏补 20 笔** | 实时流与历史回补拆为两条独立请求 | 保留切股瞬间的首屏 20 笔历史逐笔 | 增加额外状态机与历史限流复杂度，当前先以纯实时流换取最高稳定性 | 暂不采用 |

---

## 4. 最终决策与理由（Decision Outcome）

1. **L1（IBC 配置校准）**：`restart/gateway/ibc.env` 默认主版本对齐 `10.53`，`IBC_AUTO_RESTART_TIME` 改为 `"01:35 PM"`（香港 `13:35`，美东冬令时 `00:35 ET`、夏令时 `01:35 ET`，全年精准落入 `00:15–01:45 ET` 维护窗）；保持 `ibgateway.vmoptions` 现行 `768m + G1GC`，运行层面建议关闭网关 UI 的 *Show API messages in log window*。
2. **L2（多标签页租约隔离 + 权限负缓存 + 硬限流）**：
   - 关注页 `/api/watchlist/presence` 与 `engine_watchlist.py` 落地按 `tab_id` 合并的 60s 租约，前端 `watchlist.js` 仅在真正处于 `#follow` 时发租约心跳与离开退订；
   - 期权池 `order-ticket.js` / `desk-options.js` 的 `owner` 强制拼入标签页唯一 `__DESK_TAB_ID`，后端 `ibapi_options_pool.py` 维护 60s 退订墓碑吸收迟到 `354/300`；
   - 选股池多标签页合并改按首次建立时间 `first_ts` 升序稳定截断 40 路；
   - 行情农场正常时对单流 `354` 无权限标的写入 30 分钟会话级负缓存并立即释放无效占线（重连/农场恢复 `2104`/`1101`/`1102` 时清空），主动退订后加同标的 `2.0s` 重订防抖；
   - 修复 `RequestMonitor.admit`：滚动 1 秒硬顶 `40 msg/s`（新开行情请求上限 `35 msg/s`，预留 `5 msg/s` 给退订与核心心跳），超每分钟 120 预算时仅拦截新开行情与快照，**绝不饿死 `cancel*` 与 `reqCurrentTime`**。
3. **L3（物理绕开网关逐笔死锁分支）**：`ibapi_book_tape.py` 统一使用 `reqTickByTickData(..., "AllLast", 0, False)` 纯实时流，不再并发触发 `jhmds.tickbytick` 历史回补锁；强化同标的 15 秒冷却（含 `cancel` 后保护）并对 `321` 直接入退避不二次重发。
4. **L4（L7 假死探针与维护窗活性验证）**：新增 `ib/gateway_freeze.py`（`GatewayFreezeDetector`），区分 `502`、`needs-2fa` 与 L7 握手超时；连续 2 次 TCP 通但无 `nextValidId` 即进入 `gateway_frozen`，拉长重连退避至 `120s → 300s`，发送无阻塞 `SIGQUIT`（`kill -3`，15 分钟节流）留栈，并通过 `EVENT_GATEWAY_FROZEN`（维护窗内不屏蔽）告警；休市维护窗内心跳连续静默 `>=90s` 时主动断开重握手验证活性；重连恢复后强制执行 `reconcile(force=True)`。

---

## 5. 影响、后果与风险缓解（Consequences）

- **正向收益**：彻底根除多标签页 485 条/分钟互踢风暴、`Can't find EId` 刷屏与 `ANT` 重复 `354` 报错；物理绕开已证伪的 `jhmds.tickbytick` 死锁路径；网关真假死时停止堆死线程并第一时间留栈告警。
- **引入的新复杂度或代价**：切股后逐笔成交面板从空表开始随实时成交滚动（不再预填 20 笔历史逐笔）；多标签页租约最长在关闭标签页后 60 秒自动过期回收。
- **针对性缓解措施**：`watchlist.js` 仅在页面可见时 25s 续租并在 `pagehide`/切页时立即主动 `sendBeacon` 释放；负缓存在农场恢复与重连时全量清空防误封。

---

## 6. 跨模型 / 异构评审结论

2026-12-07 落地前并发执行了 **Claude CLI** 与 **Codex CLI（`gpt-6.2-astra`）** 只读红队评审，关键纠偏已全部吸收：
- 放弃初版自动 `SIGKILL`（避免破坏实盘免 2FA 热重启会话）；
- 放弃死锁 JVM 上易挂起的 `jstack`，改用原生信号 `kill -3`（`SIGQUIT`）；
- 修正 `cancelMktData` 计入每秒 40 条硬限但免受每分钟预算饿死；
- 放弃无实证依据的 `2GB` 扩堆（日志实测堆占用仅 30%、GC 0%）；
- 修正负缓存仅在农场正常时针对 `354` 生效且随重连/农场恢复清空，不把含合约歧义的 `200` 误封 30 分钟；
- 强化逐笔同标的 15 秒冷却（对齐 IBKR 官方 `live-ticks` 规范）。

---

## 7. 可证伪的验证门禁（Verification & Gates）

- [ ] `restart/engine/tests/test_gateway_anti_deadlock.py` 全绿：覆盖 5 标签页风暴回放（稳态 `cancelMktData == 0`）、`354` 负缓存、期权退订 60s 墓碑、485 条/分钟洪峰下 `RequestMonitor` 滚动 1 秒 `<= 40`、`reqTickByTickData(num_ticks=0)` + 15s 冷却、L7 `gateway_frozen` 退避与 `SIGQUIT` 采样、维护窗 90s 活性探测与恢复对账。
- [ ] 全量 `pytest`（`restart/engine`）0 failed；所有前端静态脚本 `node --check` 0 errors。
- [ ] 行数与安全门禁全绿：`runtime.py < 2100`、`web/app.py < 650`、`web/static/desk.js < 1500`，`CLAUDE.md`/`.mcp.json` 未修改，报单入口仅在 `trading/submit.py`。

---

## 8. 重开条件（Reopen Triggers）

1. 若实盘在 `num_ticks=0` 与 `<=40 msg/s` 严格生效后仍观测到 IB Gateway `JTS-DeadlockMonitor` 锁死，则重开评估引入 IBC Command Server 软重启或带 60 分钟熔断的可控自愈；
2. 若后续用户强需求切股瞬间展示 20 笔历史逐笔，则按方案 C 增补独立低频 `reqHistoricalTicks` 通道并重新压测 `ushmds` 锁行为。

---

## 9. 关联文档与代码指针

- 关联决策：[ADR-0001](0001-local-engine-and-ib-gateway-runtime.md)、[ADR-0010](0010-us-equity-23x5-and-api-contract-watchdog.md)
- 关键实现文件：`restart/gateway/ibc.env`、`restart/engine/src/ibkr_engine/ib/pacing.py`、`restart/engine/src/ibkr_engine/ib/gateway_freeze.py`、`restart/engine/src/ibkr_engine/ib/ibapi_session.py`、`restart/engine/src/ibkr_engine/ib/ibapi_book_tape.py`、`restart/engine/src/ibkr_engine/ib/ibapi_options_pool.py`、`restart/engine/src/ibkr_engine/engine_watchlist.py`、`restart/engine/src/ibkr_engine/runtime.py`、`restart/engine/src/ibkr_engine/web/static/watchlist.js`、`restart/engine/src/ibkr_engine/web/static/order-ticket.js`、`restart/engine/src/ibkr_engine/web/static/desk-options.js`
- 关联测试文件：`restart/engine/tests/test_gateway_anti_deadlock.py`、`restart/engine/tests/test_ibapi_session.py`
