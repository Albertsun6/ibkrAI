---
status: Accepted
date: 2026-12-09
decision-makers:
  - 峰哥
supersedes: []
superseded-by: []
tags:
  - trading
  - order-ticket
  - flatten
  - client-id-0
  - what-if
---

# ADR-0015：单标的独立平仓 `clientId=0` 受控绑定代撤与交易票据 v7 统一架构

> **一句结论**：在严格保持主观察连接 `client_id=71` 只读隔离且绝不以 `reqGlobalCancel` 替代单标的撤单的前提下，决定采用「独立 `平仓` 模式（`intent="flatten"`）锁死总持仓 + 在 `ib/safe_client.py` 唯一守卫内封装受 `SubmitPermit(action="bind_cancel", channel="panel")` 约束的短连接 `clientId=0` 单标的精准绑定代撤 + 撤单后强制重读持仓收敛 + 买卖双向整单 `What-If`「最多」测算」，放弃「仅撤引擎单并阻断含手动单标的」的保守路径，同时保持 `ADR-0002` 原文不变。

---

## 1. 背景与问题陈述（Context & Problem Statement）

1. **平仓被在途挂单与外部手动单阻塞**：现有下单区将平仓与普通卖出混用，且受 `available_close_qty` 冻结限制；当标的存在既有限价卖单、止损单或峰哥本人在 TWS / IBKR Mobile 挂出的手动单时，一键平仓直接报错无法成交，耽误关键行情离场时机。
2. **部分平仓误撤风险**：若允许在平仓模式下随意改小数量同时全撤所有挂单，会导致部分减仓时误杀反向买单或撤掉剩余持仓的止损保护单。
3. **满仓/最大可买可卖测算缺失**：单人操盘常需按当前融资/融券真实保证金一键填入「最多」股数（含跨零轴反手场景），前端硬算固定杠杆极易因个股保证金率差异或未扣现有持仓/在途单导致拒单。
4. **前端样式孤岛与信息冗余**：`order-ticket.css` 曾重声明浅色主题变量，导致暗色主页面下弹出的下单抽屉色差明显；同时票据存在 `[股]` 美元切换、重复单位（`股`、`USD`）、中英叠词及 7 项组合有效期下拉等冗余元素。

---

## 2. 决策驱动因素与硬约束（Decision Drivers）

- **安全 / 资金红线**：
  - 严禁使用 `reqGlobalCancel` 替代单标的精准撤单，绝不误伤账户内其他股票的挂单；
  - `placeOrder(`、`.transmit = True`、`reqGlobalCancel(` 物理唯一入口保持在 `restart/engine/src/ibkr_engine/trading/submit.py`；
  - `reqOpenOrders(` 物理唯一允许出现在 `restart/engine/src/ibkr_engine/ib/safe_client.py`，无有效 `SubmitPermit(action="bind_cancel", channel="panel")` 时必须抛出 `WriteAccessForbidden`；
  - AI 副驾与语音通道（`intent="close"`）不得触发 `clientId=0` 绑定代撤，仅允许人工面板二次确认触发。
- **延迟 / 性能 / 稳定性要求**：
  - 平仓前置撤单必须等待 `202 / Cancelled` 终态回执并重读最新净持仓，防止撤单窗口内旧单成交引发超卖反手；
  - 双向「最多」测算最多执行 2–3 次整单 `What-If` 并配 `3s` 短缓存，严防触发 IB Gateway 50 msg/s 限流。
- **运维成本 / 单人使用体验约束**：
  - 面向单人高频操盘，「平仓」必须一步锁死总持仓并自动清场，避免人工切去 TWS/App 逐笔撤单。
- **与既有模块或测试门禁的兼容性**：
  - 保留 `ADR-0002` 原文与 `test_no_place_order.py` 全量守卫；保留既有 `intent="close"` 兼容 AI/语音/期权展期测试。

---

## 3. 备选方案对比（Considered Options）

| 方案 | 核心思路 | 优点 | 缺点与风险 | 结论 |
|---|---|---|---|---|
| **方案 A（路径 1 · 入选）** | 在 `ib/safe_client.py` 封装受 `SubmitPermit(action="bind_cancel", channel="panel")` 保护的短连接 `clientId=0` 绑定代撤，严格按 `permId` + `conId` 仅撤目标标的挂单；遇 `Error 326` 或非 0 第三方 `clientId` 则 Fail-Closed 中止 | 真正实现一键全撤该票引擎单 + TWS/App 手动单并平仓，绝不误撤他票；权限边界可静态与单测证伪 | IBKR 协议层 `reqOpenOrders()` 会顺带给账户内其他未绑定手工单分配 API `orderId`；本机若已有其他工具占用 `clientId=0` 会触发 `Error 326` | **采纳** |
| **方案 B（路径 2 · 否决）** | 保持外部手动单完全只读，平仓仅撤引擎自建单（`clientId=71`）；发现 TWS 手动单时阻断并提示人工去 TWS 撤单 | 零改动 `safe_client.py` 绑定逻辑，完全不触碰其他标的手动单 `orderId` | 存在 TWS/App 手动挂单时无法在面板一键平仓，紧急行情下耽误成交 | 否决 |
| **方案 C（全局全撤 · 否决）** | 平仓前直接调用 `reqGlobalCancel()` | 实现简单 | 会误撤账户中全部其他股票的止损单与限价挂单，资金风险不可接受 | 否决 |

---

## 4. 最终决策与理由（Decision Outcome）

1. **三态彻底解耦（`买入 / 卖出 / 平仓`）**：
   - `买入` / `卖出`（`intent="open"`）职责纯粹，部分减仓直接走普通卖出/买入，绝不触发全撤；
   - 独立 `平仓`（`intent="flatten"`，仅持仓时可用）锁死数量为 `abs(position_qty)`（服务端强校验防篡改），只允许改订单类型、价格与有效期/盘外，提交前按 `(account_mode, con_id)` 串行锁定并执行「校验待撤集合 → 先撤引擎单与 `clientId=0` 绑定手动单 → 等 `202/Cancelled` 终态 → 重读最新净持仓按 `min(锁定量, |最新持仓|)` 收敛 → 发平仓单」。
2. **受控 `clientId=0` 短连接绑定代撤**：
   - 主观察与报单会话保持 `client_id=71` 不变；
   - 仅在人工面板确认 `flatten` 或内嵌挂单栏单笔手动单撤单（`POST /api/order-ticket/manual-order/{perm_id}/cancel`）时，由 `trading/submit.py` 临时武装 `SubmitPermit(action="bind_cancel", channel="panel")`，调用 `safe_client.bind_and_cancel_manual_orders_client0` 短连 `clientId=0` 执行 `reqOpenOrders()`，严格匹配 `target_perm_ids` 与 `target_con_id` 后发送 `cancelOrder`，完成后立刻 `disconnect()` 并 `clear_submit()`。
3. **买卖双向「最多」整单 `What-If` 校准（选项 A 允许跨零轴反手）**：
   - `POST /api/order-ticket/max-qty` 将跨零轴方向拆为 `flatten_qty + open_qty`，经 2–3 次整单 `What-If` 探测真实单股开仓保证金增量并留 `0.5%`（市价/触发单 `1.5%`）+ 佣金安全垫；卖空受限时开空增量安全降级为 `0` 并明示；前端本地缓存单股保证金率支持改价 0ms 联动重算。
4. **前端单真源样式与商业零冗余**：
   - 全站子样式表禁止重声明 `--c-*` / `--fs-*` / `--fw-*` / `--lb-*` 变量，由 `test_structural_unification.py` 强制拦截；有效期拆分为 IBKR 原生 `TIF (DAY/GTC/GTD/IOC)` + `盘外` 复选框；`OrderModal` 升级为 `4px` 方向色条 + 置顶大字看板 + `46px` 高主确认按钮。


> **2026-12-30 修订**：撤单挪到「确认提交」里，顺序改为「先过只读检查（实时价、时段、风控、保证金缓冲、令牌）→ 撤单 → 按最新持仓收数量 → 发单」。检查没过时一张挂单都不撤；保证金缓冲低时第二次确认才撤。
> 撤单回 `10147 / 10148` 时以盈透报的状态为准，已是 `Cancelled` 算成功（二选一单会连带撤掉）。数量按整股向下取，并扣掉撤单期间新到的成交。重连后以这一轮 `positionEnd` 为准删掉没报到的持仓，读完之前不撤单、不平仓（最多等 10 秒）。
> 实现见 `trading/flatten_gate.py` 的 `clear_way_for_flatten`，测试见 `tests/test_flatten_safety.py`。

---

## 5. 影响、后果与风险缓解（Consequences）

- **正向收益**：彻底打通单标的极速清场闭环、解决暗色主题色差、消除冗余交互、提供真实保证金口径的双向「最多」测算。
- **引入的新复杂度或代价**：
  - `clientId=0` 调用 `reqOpenOrders()` 具有 IBKR 全账户绑定副作用（会为账户内其他未绑定手工单分配 API `orderId`）；
  - 新增 `trading/flatten_max.py` 与 `web/static/order-ticket-v7.js` 模块以严守既有文件行数棘轮上限。
- **针对性缓解措施**：
  - 仅在目标合约确实存在 `client_id == 0` 手动单时才建立 `clientId=0` 短连接（纯引擎单平仓零触发 `clientId=0`）；
  - 遇到 `Error 326`、只读 `Error 321`、撤单被拒、弹窗后新挂单出现或非 0 第三方 `clientId` 一律 Fail-Closed 中止，确保 `0` 误平仓；
  - 撤单完成后强制重读持仓收敛数量，彻底消除部分成交导致反手开空的风险。

---

## 6. 跨模型 / 异构评审结论（可选）

写代码前已并发执行 `Claude Code (2.1.336)` × `OpenAI Codex CLI (gpt-6.2-astra, reasoning=high)` 只读方案双审，交叉命中的 5 项高/中危加固全部落地：
1. 平仓「先撤后平」按合约串行锁 + `expected_cancel_keys` 漂移检查 + 撤单后重读净持仓收敛防反手；
2. 双向「最多」改用整单 2–3 次 `What-If` 探测 + `3s` 缓存 + 禁空降级；
3. 内嵌挂单区固定高度内部滚动防抖动 + 全量走 `OrderModal` 与 `confirm_token` + `(symbol, side, formEpoch)` 丢弃过期异步响应；
4. 服务端强制校验 `GTD` 美东未来时间、`MOC/LOC` 非 `DAY` 拒绝、全选择器 CSS Token 门禁与 `/order-ticket` 引入 `theme_boot.html`；
5. 新增代码拆入 `trading/flatten_max.py` 与 `order-ticket-v7.js`，零触碰 `runtime.py` 与 `desk.js`。

---

## 7. 可证伪的验证门禁（Verification & Gates）

- [ ] `test_no_place_order.py` 全绿：`placeOrder(` / `.transmit = True` / `reqGlobalCancel(` 仅存在于 `submit.py`；`reqOpenOrders(` 仅存在于 `safe_client.py` 且无凭证调用必抛 `WriteAccessForbidden`；
- [ ] `test_order_ticket_v7_unification.py` 全绿：覆盖平仓先撤后平（引擎单 + `clientId=0` 手动单）、撤单窗口部分/全部成交竞态收敛、`Error 326` / 第三方 `clientId` Fail-Closed、双向「最多」整单 `What-If` 与禁空降级、`GTD` 时区门禁及前端 Node VM 全交互；
- [ ] `test_structural_unification.py` 全绿：全站 CSS Token 零重声明门禁、新路由 CSRF 强拦截、全部文件行数棘轮上限与 `code_index.py sync --check` 零漂移；
- [ ] 独立沙盒 `127.0.0.1:18788` Browser 真机 E2E 验证深/浅色同源、内嵌挂单改撤与平仓核对闭环，`0` JS 报错。

---

## 8. 重开条件（Reopen Triggers）

1. 若实盘/纸盘运行中频繁遭遇第三方本机工具长期占用 `clientId=0`（`Error 326`），需重评并切换至 IB Gateway Master API Client ID 或回退至路径 2；
2. 若交易所因 `reqOpenOrders()` 绑定其他标的未成交手工单导致排队优先级重置产生可观测成交滑点，需重开评估并隔离手工单策略。

---

## 9. 关联文档与代码指针

- 关联规格 / 手册：[ADR-0002](0002-physical-order-isolation-and-four-gate-safety.md)、[ADR-0010](0010-us-equity-23x5-and-api-contract-watchdog.md)
- 关键实现文件：`restart/engine/src/ibkr_engine/ib/safe_client.py`、`restart/engine/src/ibkr_engine/trading/submit.py`、`restart/engine/src/ibkr_engine/trading/flatten_max.py`、`restart/engine/src/ibkr_engine/order_ticket.py`、`restart/engine/src/ibkr_engine/engine_order_ticket.py`、`restart/engine/src/ibkr_engine/web/routes_orders.py`、`restart/engine/src/ibkr_engine/web/static/order-ticket-v7.js`
- 关联测试文件：`restart/engine/tests/test_order_ticket_v7_unification.py`、`restart/engine/tests/test_no_place_order.py`、`restart/engine/tests/test_structural_unification.py`
