---
status: Accepted
date: 2026-12-07
decision-makers:
  - 峰哥
supersedes: []
superseded-by: []
tags:
  - range-pricer
  - options
  - 0dte
  - price-condition
  - bracket-order
  - safety
---

# ADR-0008：Range Pricer v2（日内短周期选权与双向正股触发期权括号联单）

> **一句结论**：在严格保持 [ADR-0001](0001-local-engine-and-ib-gateway-runtime.md) 与 [ADR-0002](0002-physical-order-isolation-and-four-gate-safety.md) 物理报单隔离不变的前提下，将 Range Pricer 升级为面向**日内了结（默认 `DAY` · `0DTE` / `≤3D` / `≤5D`）**的定量选权与**双向正股价格云端触发期权括号联单**架构，同步堵死正股 `conId` 回退期权、子腿条件冻结丢失、改单丢条件误成交与面板伪造 AI 来源等安全隐患。

---

## 1. 背景与问题陈述（Context & Problem Statement）

操盘人在盘中实战的高频期权场景是：**锚定正股日内高低点与指定行权价/近到期期权，由正股价格自动触发期权买卖**——例如“正股跌到 `100` 时触发买 `102 Call`，涨到 `105` 时触发卖 `102 Call`，并可选附带止损保护，默认当天日内了结”。

一期 Range Pricer 存在 5 类实质性缺口与隐患（经代码审校与跨模型只读评审确认）：
1. **单边断链**：`conditional_entry` 仅下买入条件单，卖出端只留文本提示；`bracket_auto_exit` 则立即挂买单且强制期权止损。
2. **到期与行权控制僵化**：写死扫描 `DTE ≤ 21` 与中心 16 档行权价，不支持 `0DTE / ≤3D / ≤5D` 快捷切换，也不支持锁定指定行权价（如 `102`）。
3. **短周期定价失真**：未扣减等触达入场的时间衰减、未按可成交滑点/IV 回落出保守卖价、0DTE 尾盘兜底仍留假时间价值且缺双障碍概率。
4. **既有链条 P0 隐患**：`order_ticket.py` 在 `is_underlying=True` 时若缺正股 `conId` 会静默回退期权自身 `conId`；`order_preview.py` 未冻结每条腿的条件与 `stop_loss_order_type`；`trading/submit.py::_build_leg_order` 与改单流未编译保留逐腿 `conditions`；`routes_options.py` 轻信客户端 `ai_initiated`。
5. **0DTE 收盘风险**：15:44 测算可跨过 15:45 窗口再预览，且若 `DAY` 子腿未成交或未触发止盈，价内 0DTE 合约存在收盘自动行权风险。

---

## 2. 决策驱动因素与硬约束（Decision Drivers）

- **日内了结主导（默认 `DAY`）**：聚焦 `0DTE` 与 `1–5D` 短周期，显式提示 `DAY` 委托收盘失效与 0DTE 行权敞口。
- **物理安全与零自动发单**：一切测算与预览仍走服务端 `OrderPreviewStore` 摘要锁与面板 1 秒冷静期确认弹窗；唯一报单口仍仅限 `trading/submit.py`。
- **正股条件真值隔离**：任何 `is_underlying=True` 条件的正股 `conId` 必须由服务端解析锁定并校验 `!= 期权 con_id`，绝不信任客户端传参或回退期权自身 `conId`。
- **止损绝不代猜、条件绝不静默丢失**：系统仅提供只读参考止损位；若配置正股触价止损 `LMT`，在预览、冻结、发单、改单和 `verify_amend_outbound_parity` 全链强制绑定正股条件，一旦缺条件立即硬拒（防止低价保护限价直接按市价成交）。

---

## 3. 备选方案对比（Considered Options）

| 方案 | 核心思路 | 优点 | 缺点与风险 | 结论 |
|---|---|---|---|---|
| **方案 A（入选）：IB 原生括号单 + 逐腿云端正股 `PriceCondition`（止盈 `LMT` + 可选止损二选一）** | 主腿 `BUY LMT` 挂正股入场条件（0DTE 默认叠加入场截止时间），子腿 `take_profit SELL LMT` 挂正股止盈条件，止损可选 (1) 正股触价 `SELL LMT` 或 (2) 期权 `STP LMT`（禁用条件防 Error 148），均由 IB 服务端托管 OCA | 本地断网照常云端执行、父单成交后子腿才激活、结构完整复用 `bracket.py` 与 `#orders` | IB 对「父子多腿均带跨合约 `PriceCondition` 的 `whatIf`/括号组合」实际接收度须开盘 Paper `4002` 实单探针确认 | **采纳** |
| **方案 B（否决）：本地引擎轮询股价盯盘再分两步下单** | 本地收到父单成交回报后再发平仓条件单 | 绕开子腿条件兼容性风险 | 本地进程休眠或断网期间即丧失止盈止损保护，违背云端风控初衷 | 否决 |
| **方案 C（保留观察）：期权自身 `LMT` 止盈 + `STP LMT` 止损（无正股出场条件）** | 保留 `bracket_auto_exit` 与旧方式 | 适用不以正股点位为出场基准的场景 | 无法表达「正股到 105 卖 102 Call」语义 | **保留作并列执行模式** |

---

## 4. 最终决策与理由（Decision Outcome）

1. **安全与协议契约底座**：
   - `trading/conditions.py` 新增 `DEFAULT_UNDERLYING_TRIGGER_METHOD = 3`、`extract_ib_conditions` 与 `canonical_conditions_key`；对 `is_underlying=True` 禁止回退期权 `default_con_id` 并增加 `forbid_con_id` 冲突拒绝。
   - `models.py`（`ObservedOrder.conditions_raw`）与 `ibapi_session.py` 同步采集 IB 原生结构化条件明细。
   - `order_ticket.py` 与 `chat/checks.py` 仅对 **`OPT BUY LMT`（`intent="open"`、`not conditions_cancel_order`、`not conditions_ignore_rth`）** 开放逐腿正股 `PriceCondition`，强制校验正股触发单调方向（Call: `sl < entry < tp`，Put: `tp < entry < sl`）与止损方式互斥（正股条件 `LMT` vs 期权 `STP LMT`）。
   - `order_preview.py` 与 `trading/confirm_token.py` 将子腿条件、`stop_loss_order_type` 与全条件指纹纳入摘要锁与令牌校验，保证 `prepare_ticket(frozen_payload_from_prepared(...))` 往返完全保真；`confirm_id.py` 对条件单强制核对口述条件与期权要素。
   - `trading/submit.py` 在 `_submit_bracket` 发送首腿前先原子预编译全组 `OutboundOrder`；`_build_leg_order` 统一编译 `leg.conditions` 且对缺条件的条件止损 `LMT` 抛出 `OrderSubmitForbidden`；`amend_confirmed_order` 修复条件止损 `LMT` 被误标 `protective_stop=True` 转为 `STP LMT` 的漏洞；`trading/order_checks.py::verify_amend_outbound_parity` 对主/子腿执行结构化 `conditions_raw` 逐字段一致性拦截。
2. **短周期定量模型升级（`option_range_pricer.py`）**：
   - 支持 `max_dte`（含 `0`/`3`/`5`/`14`/`21`）、`target_strike`（不被 16 档截断丢弃）与 `right_filter`。
   - 建立严格单调三段剩余交易时间 `tau_out < tau_entry <= tau_in`，并修正 0DTE 收盘兜底为真实内在价值（`rem_eod_min = 0`）。
   - 同时给出透明理论卖价 `sell_price` 与保守可成交卖价 `sell_price_executable`（`max(_MIN_IV, iv_solved - 0.02)` + 滑点缓冲），倒挂或无正收益候选硬剔除；改用非对称 IV 压力测试与双障碍先触达概率 `p_tp_before_sl`，提供只读 `suggested_underlying_stop` 与 `est_option_at_stop`。
3. **编排、路由与界面闭环**：
   - `engine_options_range.py` 新增 `execution_plan="conditional_bracket"`，锁死 `plan_id` 快照校验与过期拒绝、0DTE 15:45 预览复检、0DTE 默认 15:30 入场截止与不设止损二次确认门槛。
   - `web/routes_options.py` 对面板 `/api/options/range-preview` 硬编码 `ai_initiated=False`，彻底堵死客户端伪造 AI 来源；AI 副驾工具升级支持 `max_dte` / `target_strike` / `conditional_bracket`。
   - `desk-range-pricer.js` / `desk-options.js` / `order-ticket.js` / `order-ticket.css` 上线周期下拉（默认 `≤5天`）、行权价输入、Top 5 候选切换表、双向联单主按钮与止损模式切换面板。

---

## 5. 影响、后果与风险缓解（Consequences）

- **正向收益**：把「设定正股低/高点 + 选 0DTE/短周期或指定行权价 + 双向正股触发期权联单」完整打通，同时根除了既有正股触发 `conId` 回退与子腿条件冻结丢失两大底层隐患。
- **引入的新代价与限制**：非 `OPT BUY LMT`（如正股括号单、期权卖方开仓括号单）继续禁止叠加触发条件；部分 IBKR 模拟账户/交易所组合对子腿带跨合约 `PriceCondition` 的真实接受行为需盘中首测验真。
- **针对性缓解措施**：核对窗明示触发后未成交与 0DTE 收盘行权风险；0DTE 无止损需显式勾选确认；盘后/休市自动标示非盘中参考提示。

---

## 6. 跨模型 / 异构评审结论（Claude + Codex 联合审校，2026-12-07）

- **Claude P0/P1/P2 全部吸收**：修复正股 `conId` 静默回退期权 `conId`、修复 `frozen_payload` 丢条件及把条件止损 `LMT` 改判为 `STP LMT`、补齐改单保真与 `OrderSubmitForbidden` 物理禁令、增加 `0DTE` 入场截止 `TimeCondition` 与未设止损确认门槛、统一 `trigger_method=3` 与 15:45 预览复检、锁死客户端快照篡改并修复 `best_expected` 缓存覆盖与 `_MIN_IV` 钳制。
- **Codex P0/P1/P2 全部吸收**：打通 `_build_leg_order` 与改单流共用逐腿条件编译、`draft_fingerprint` 与 `confirm_id` 纳入条件与合约要素校验、修复 `amend_confirmed_order` 中 `LMT` 止损腿误设 `protective_stop=True`、升级 `verify_amend_outbound_parity` 至结构化 `conditions_raw` 比对、修复 `routes_options.py` 与前端伪造 `ai_initiated`、实现 `entry_wait_fraction` 严格单调与 `sell_price_executable` 倒挂剔除。

---

## 7. 可证伪的验证门禁（Verification & Gates）

- [x] `test_range_pricer_v2_conditional_bracket.py` 与 `test_option_range_pricer.py` 全绿：覆盖 P0 正股 `conId` 隔离、冻结载荷往返保真、令牌防篡改、双向 2/3 腿 `conditional_bracket` 提交与改单保真、0DTE 截止复检、面板 `ai_initiated` 防伪造、量化短周期边界与 Node VM 前端校验。
- [x] 全量 `pytest` 零失败、`node --check` 零报错、`test_no_place_order.py` 与文件行数/CSS 门禁全绿。
- [x] 隔离沙盒 Chromium 浏览器 E2E 验收通过（0 console error / 0 非预期 HTTP >= 400）。
- [ ] **美股开盘后 Paper `4002` 实单探针（待盘中执行）**：
  1. 在隔离纸盘 `4002` 下 1 组 `conditional_bracket`（父腿 `BUY LMT` + 止盈 `SELL LMT` 各带正股 `PriceCondition`，及含条件止损 `LMT` 的 3 腿单）；
  2. 回读 `openOrder()` 验证三腿均在场且各自 `conditions` 含正确正股 `conId` 与方向阈值；
  3. 对止盈腿执行 1 次改价后再次回读，确认正股触发条件完整保留未丢失；
  4. 执行整组撤单验证清理完成。

---

## 8. 重开条件（Reopen Triggers）

1. 若美股开盘 Paper `4002` 实单探针发现 IB Gateway 对「括号子腿挂载跨合约 `PriceCondition`」报 Error 148 或在父单成交前拒绝携带条件，则立刻退回并重开评估「父单成交回调后由引擎托管发单 + 告警兜底（方案 B）」。
2. 若后续需要开放**多日波段 `GTC` 跨夜期权条件联单**，须新开 ADR 单独设计跨日除息、事件日历与夜盘后触发重置机制。

---

## 9. 关联文档与代码指针

- 关联 ADR：[ADR-0001](0001-local-engine-and-ib-gateway-runtime.md) · [ADR-0002](0002-physical-order-isolation-and-four-gate-safety.md) · [ADR-0007](0007-ai-engine-order-action-preview.md)
- 操作手册：[合天操作手册 · 5.3 个股深度详情](../合天操作手册.md#53-个股深度详情stock代码机会研判核心页)
- 关键实现：`../../restart/engine/src/ibkr_engine/option_range_pricer.py`、`../../restart/engine/src/ibkr_engine/engine_options_range.py`、`../../restart/engine/src/ibkr_engine/order_ticket.py`、`../../restart/engine/src/ibkr_engine/order_preview.py`、`../../restart/engine/src/ibkr_engine/chat/checks.py`、`../../restart/engine/src/ibkr_engine/trading/conditions.py`、`../../restart/engine/src/ibkr_engine/trading/submit.py`、`../../restart/engine/src/ibkr_engine/trading/order_checks.py`、`../../restart/engine/src/ibkr_engine/trading/confirm_token.py`、`../../restart/engine/src/ibkr_engine/trading/confirm_id.py`、`../../restart/engine/src/ibkr_engine/web/routes_options.py`、`../../restart/engine/src/ibkr_engine/web/static/desk-range-pricer.js`
- 核心测试：`../../restart/engine/tests/test_range_pricer_v2_conditional_bracket.py`、`../../restart/engine/tests/test_option_range_pricer.py`
