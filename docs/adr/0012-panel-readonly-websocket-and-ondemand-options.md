---
status: Accepted
date: 2026-12-07
decision-makers:
  - 峰哥
supersedes: []
superseded-by:
  - ADR-0013（仅替代前台期权链 one_shot 传输章节）
tags:
  - websocket
  - options
  - ib-gateway-10.53
  - panel-push
  - security
---

# ADR-0012：面板只读 WebSocket 长连接总控、期权零轮询按需快拍与 IB Gateway 10.53 加固

> **一句结论**：针对单人主观交易面板的高频轮询瓶颈与新版 IB Gateway 10.53.1b 适配问题，采纳「严格只读单通道 `/api/ws/panel` 长连接 + `one_shot` 10 档期权按需快拍 + 混合限流/错误码与退市合约持久化收敛」方案，放弃继续叠补 2 秒 HTTP 轮询与引入双向可下单 WebSocket 或第三方收费期权源。

---

## 1. 背景与问题陈述（Context & Problem Statement）

实盘接入新版 IB Gateway `10.53.1b`（端口 `4001`，美股 `23×5` 时段）后，全链路体检暴露出两类架构性与运行态问题：

1. **前端多路 HTTP 短轮询与租约竞态**：
   - 看板依赖 `/api/stream`（SSE）+ `2s` `/api/picks/quotes` + `25s` `/api/picks/presence` / `/api/watchlist/presence` 心跳保活，受浏览器 HTTP/1.1 同域 6 连接上限挤压，且切页/休眠期间易发生 `sendBeacon` 跨标签页误踢与 `32` 路后台僵尸行情线长期占线；
   - `desk-options.js`（`2.5s`）与 `order-ticket.js`（`3s` / `2.5s` 展期成交轮询）持续占线期权实时流；对于单人主观交易面板，期权下单前只需在交互触发时获取即时报价与希腊字母（Greeks），无需后台高频自动轮询。
2. **网关 10.53 边界漏洞与冗余开销**：
   - `RequestMonitor.admit()` 在同一秒混入退订与新订或 `now is not None` 确定性测试路径下会越过每秒 `40` 次软上限（实测达 `41/s`）；
   - 新版错误码 `502` / `2157`（`secdef` 农场断开）/ `10106`（只读态触发订单查询）尚无精准分类；`api_anomalies.json` 仍残留旧 `unknown_new_code` 且 `note_handshake` 未识别 `ibapi 10.50.2` 的 `MAX_CLIENT_VER=226` 客户端封顶；
   - 已退市标的（如 2026-12-02 退市的 `AES`）在健康状态下重复触发 `code=200`（`No security definition`），重启后若无持久化负缓存会继续打网关；对账基线 `30s` 对主观交易偏密，同代强刷缺 `2s` 去重。

---

## 2. 决策驱动因素与硬约束（Decision Drivers）

- **安全 / 资金红线**：必须承接 [ADR-0002](0002-physical-order-isolation-and-four-gate-safety.md)，`/api/ws/panel` 与 `PanelWsHub` 通过冻结 `PanelWsDeps` 实行结构性只读隔离，严禁持有 `Engine` 引用或调用任何报单/改撤能力；WebSocket 握手必须在 `accept()` 前完成 CSWSH `Origin` / `Sec-Fetch-Site` 与 `check_panel_connection_gate` 校验。
- **延迟 / 性能 / 稳定性要求**：期权 `one_shot` 快拍等待禁止持有后端池锁，结束后在 `finally` 立即 `cancelMktData` 并写入 `60s` 墓碑；WebSocket 无 `visible` 订阅者时推进循环必须做到 `O(0)` 零快照/报价序列化，异步泵通过 `asyncio.to_thread` 卸载阻塞 I/O，并以 `Queue(maxsize=4)` 背压保护防慢客户端 OOM。
- **运维成本 / 单人使用体验约束**：保留 `/api/stream` SSE 与 HTTP 兜底以应对浏览器/网络降级；期权链默认渲染 `10` 档并锁定首次 `center_strike` 防正股波动引起窗口漂移，超过 `15s` 提示快照陈旧并支持一键手动刷新。
- **与既有模块或测试门禁的兼容性**：保留后端 `/api/options/chain` 默认参数 `window=16`、`one_shot=False` 以向后兼容既有契约测试，前端显式传 `window=10&one_shot=1`；严守 `desk.js < 1500`、`order-ticket.js < 1200`、`web/app.py < 480` 与 `desk.css` 字体门禁。

---

## 3. 备选方案对比（Considered Options）

| 方案 | 核心思路 | 优点 | 缺点与风险 | 结论 |
|---|---|---|---|---|
| **方案 A（入选）** | 单通道只读 `/api/ws/panel`（WS 主通道 + SSE/HTTP 兜底）+ 期权 `one_shot` 10 档按需快拍 + Gateway 10.53 加固 | 消除 `2s` 报价与 `25s` presence 轮询及 HTTP/1.1 占线；期权平时零占线；结构性保持 ADR-0002 安全边界；支持 `10s` 切后台迟滞与 `3s` 断线防抖 | 需维护前后端双协议状态机与传输出口基线 delta 状态；需补充跨标签租约保护 | **采纳** |
| **方案 B（否决）** | 保留 SSE，仅把前端定时器调慢并补 `document.hidden` 判断 | 改动小 | 仍受 HTTP/1.1 6 连接池拥塞、`sendBeacon` 跨页竞争及每页多套独立定时器累积误差影响 | 否决 |
| **方案 C（否决）** | 改为双向可写 WebSocket 控制面并接入第三方期权行情 API | 理论吞吐高、链条不断线 | 双向可写协议显著扩大资金误操作与 CSWSH 攻击面；第三方行情引入额外费用且与 IB 合约映射存在一致性裂口 | 否决 |

---

## 4. 最终决策与理由（Decision Outcome）

1. **严格只读 WebSocket 推送总控（`web/ws_panel.py` + `panel-live.js`）**：
   - 协议 `ibkr-panel-ws-v1`：服务端推 `hello`、`snapshot`（保留首个全量基线，`fills.digest` 未变且真正发出后瘦身为 `fills_omitted=true`）、按订阅去重聚合的 `quotes`、按单标签视图元组隔离的 `stock` 与 `15s` `ping`；客户端仅允许发送 `<= 16KB` JSON 文本帧 `pong` 与白名单 `sync`（`tab_id`、`visible`、`desk`、`watchlist`、`detail`），任何未知 `type`、二进制帧或超大帧直接以 `1008` 关停。
   - **发送频率（2026-12-30 补）**：后端每连接 `10s` 最多收 `60` 帧。网页在唯一出口 `panel-live.js` 控制：内容和上次一样不发，连续变化合并成每 `200ms` 一帧，到点发当时最新的（`10s` 最多 `50` 帧），满 `25s` 仍可续期。万一超限，后端用 `1013`（稍后再试）关，不用 `1008`：网页会自动重连，重连第一帧带完整的最后状态。原先超限也用 `1008`，网页当成鉴权失效、不再重连，连按上下键约 `20` 下实时推送就停了。没选「丢掉多余的帧再请客户端补发」，因为要加一种新消息，旧页面也不认识；`1013` 走现成的重连路径。
   - **安全门禁与认证退避**：在 `websocket.accept()` 前校验 `check_panel_connection_gate` 与 `valid_panel_ws_origin`（拦截跨站 `Origin` 与 `Origin: null`）；客户端收到关闭码 `1008` 或 `4403` 时立即停止重连且不回退 SSE 空转。
   - **连接生命周期与零空转**：`visible=False` 后保留 `10s` 迟滞再释放本连接租约；断线触发 `3s` 按 `(tab_id, conn_gen)` 防抖清理，阻止重连窗口竞态或旧 HTTP beacon 误踢存活标签页；`500ms` 合并推送窗口配合无 `visible` 订阅者即短路 `O(0)` 空转。
2. **期权零轮询与按需快拍（`ibapi_options_pool.py` / `desk-options.js` / `order-ticket.js`）**：
   - 移除 `desk-options.js` `2.5s`、`order-ticket.js` `3s` 与展期 `2.5s` 所有后台 `setInterval`；展期第 2 步改由 `PanelLive.subscribeSnapshot` 响应实时快照成交量。
   - 前端交互显式带 `one_shot=1`（T 型链额外带 `window=10`）与 `500ms` 防抖；后端池在不持锁前提下等待快拍补齐 bid/ask/Greeks（整链至多 `2.2s`、单腿至多 `1.5s`），无行情时保持未知 `md_type=0`，结束后 `finally` 立即 `cancelMktData` 并记 `60s` 墓碑；`resolve_option_contract` 增加 `5min` 失败负缓存（排除 `ambiguous`/断线/`2157`/超时/限流）。
3. **Gateway 10.53 与缓存收敛（`pacing.py` / `api_health.py` / `detail_feed.py` / `ibapi_orders_execs.py`）**：
   - 修复 `RequestMonitor.admit()` 同秒溢出问题；补充 `502`/`2157`/`10106` 分类、磁盘历史误标自动迁出与客户端 `MAX_CLIENT_VER=226` 封顶标识；`DetailFeed` 对 `secdef` 健康且非持仓股的精确 `code=200` 落盘 `24h` 负缓存并保留已有历史 K 线；默认 `reconcile_sec` 调至 `60s` 并加同代 `2s` 强刷去重及部分限流尾随重试。

---

## 5. 影响、后果与风险缓解（Consequences）

- **正向收益**：稳态下期权行情流占线恒为 `0`，选股/持仓/自选不再产生 `2s` / `25s` HTTP 轮询与跨页互踢；切后台 `10s` 后与无前端连接期间引擎端推送与行情线同步静默；彻底消除 `41/s` 瞬时突发与 `AES` 退市循环查询。
- **引入的新复杂度或代价**：前后端需同时维护 WS 主通道与 SSE/HTTP 兜底两条路径；期权价格改为交互快拍后超过 `15s` 需由操作员手动点击刷新按钮触发更新。
- **针对性缓解措施**：`panel-live.js` 仅在收到有效 `onopen` 后置位 `wsReady` 接管同步，建连前暂存 `viewState` 并于建连瞬间补同步；旧 SSE 浏览器 VM 契约完全保留；期权工具条显著显示快照时间戳及 `>15s` 过期提示。

---

## 6. 跨模型 / 异构评审结论（可选）

落地前并发调用 `codex exec -s read-only`（`gpt-6.2-astra`）与 `claude -p --permission-mode plan` 完成方案级红队复核，核心采纳修正如下：
1. 期权 `one_shot` 等待期移出锁外，未回报价时默认 `md_type=0` 而非误标 live `1`；
2. 保留 `readonly` 握手兼容性，`10106` 仅降级为提示级别；
3. WebSocket 强拦截 `Origin: null`、强制 `<= 16KB` 帧限与入站速率保护（超速改用 `1013`，见 4.1）、`fills_omitted` / 个股 `chart` 基线仅在实际 `send` 完成后推进、用 `asyncio.to_thread` 隔离同步锁操作；
4. 保留后端 `window=16`、`one_shot=False` 默认行为以兼容既有全量契约单测。

---

## 7. 可证伪的验证门禁（Verification & Gates）

- [ ] 全量前端 JS 通过 `node --check`，核心文件满足行数上限（`desk.js < 1500`、`order-ticket.js < 1200`、`web/app.py < 480`、`runtime.py < 2100`、`ibapi_session.py < 1500`）。
- [ ] 全量 `pytest` 测试套件 0 失败（覆盖 `40/s` 混流压测、`2157`/`502`/`10106` 与磁盘自愈、退市股 `24h` 持久化负缓存、`60s` 对账与 `2s` 去重、期权 `one_shot` + `5min` 负缓存、WS 鉴权/CSWSH/ADR-0002 只读边界/`3s` gen 防抖/`10s` 后台迟滞/`O(0)` 空转与 Node VM 前端验证）。
- [ ] 独立沙盒端口（`8788`）右栏浏览器端到端实测确认 `/api/ws/panel` 正常建连、期权 `10` 档按需快拍无后台轮询、控制台 0 报错。

---

## 8. 重开条件（Reopen Triggers）

1. 若实盘同时打开超过 `20` 个活跃标签页且单引擎广播延迟连续超过 `1000ms`，应重开评估序列化共享与增量差异协议；
2. 若将来在单窗口内出现强高频自动做市/盘口逐笔做 T 策略需求（需要期权 Greeks 毫秒级连续刷新），可针对独立策略工作区重开局部可控期权短订阅通道；
3. 若 IBKR 上游升级 `ibapi` 至 `10.53+` 并开放更高服务端握手契约或取消 `50/s` 全局上限，需重评客户端 `MAX_CLIENT_VER` 与混流配额阈值。

---

## 9. 关联文档与代码指针

- 关联规格 / 手册：[现行架构.md](../现行架构.md) · [ADR-0011](0011-ib-gateway-anti-deadlock-and-l7-freeze-guard.md)
- 关键实现文件：`restart/engine/src/ibkr_engine/web/ws_panel.py` · `restart/engine/src/ibkr_engine/web/static/panel-live.js` · `restart/engine/src/ibkr_engine/web/static/desk-options.js` · `restart/engine/src/ibkr_engine/ib/ibapi_options_pool.py` · `restart/engine/src/ibkr_engine/ib/pacing.py` · `restart/engine/src/ibkr_engine/api_health.py` · `restart/engine/src/ibkr_engine/ib/detail_feed.py`
- 关联测试文件：`restart/engine/tests/test_ws_panel_and_ondemand_options.py` · `restart/engine/tests/test_gateway_anti_deadlock.py` · `restart/engine/tests/test_us_equity_23x5_and_api_health.py` · `restart/engine/tests/test_structural_unification.py`
