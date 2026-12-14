---
status: Accepted
date: 2026-12-14
decision-makers:
  - 峰哥
supersedes: []
superseded-by: []
tags:
  - trading
  - amend-qty
  - bracket
  - oca
  - client-id-0
  - ibkr-parity
---

# ADR-0028：解除括号与 OCA 关联单改量锁定，按 IBKR 原生单腿规则执行原地改数量

> **一句结论**：响应 `ADR-0017` 第 8 节重开条件且严守 `ADR-0002` 报单物理隔离，决定解除括号单与 OCA 关联单的人工 `关联单锁定`，全面采纳 **IBKR TWS / TWS API 原生单笔 `orderId` 原地改量**（否决非原子跨单自动级联改量），并配套落地 `oca_type`（1/2/3）全链路保真、目标腿独立 `filled` 与实盘 `orig_qty` 令牌比对、按腿局部回滚、`reconcile seq_ok` 权威收敛、`clientId=0` 拓扑三元组校验与前端超敞口反向开仓预警。

---

## 1. 背景与问题陈述（Context & Problem Statement）

1. **人工锁阻断 IBKR 原生分批调仓操作**：`ADR-0017` 首版将所有括号单（主单/止盈/止损）与 OCA 关联单的委托数量硬锁定（`AMEND_LINKED_QTY_BLOCK_ZH` / 前端「关联单锁定」），导致实盘中无法像 IBKR TWS 一样直接对单个止盈/止损子腿原地改量（例如持仓叠加挂单后将 `#66` 止盈单 `100 → 50` 分批止盈，或单独调整主单与子单数量），必须撤单重下。
2. **原有底层字段与回滚粒度不足以支撑关联单改量**：
   - `models.py::ObservedOrder` 与 `ib/ibapi_orders_execs.py` 仅采集 `oca_group` 未采集 `oca_type`，`submit.py::_build_leg_order` 对非空 OCA 组硬编码 `ocaType=1`，若关联腿原为 `ocaType=2/3`（部分成交减量联动）会被静默篡改为全撤语义；
   - `runtime.py::issue_confirm_token` 与 `submit.py::amend_confirmed_order` 在子腿改单时直接读取父单 `draft.filled_qty`，主单成交 `100` 股后子单自身未成交却无法减量；
   - `order_ack.py::finalize_amend_ack` 异步拒单时整块恢复 `extra["legs"]` 可能覆盖并发已成功他腿；`reconcile.py` 的 `reconciled_amend_applied` 未校验 `seq_ok` 可能将本地乐观缓存误判为网关回执。

---

## 2. 决策驱动因素与硬约束（Decision Drivers）

- **安全 / 资金红线**：
  - 严格保留 `ADR-0002` 与 `ADR-0016` 物理边界（`placeOrder(` 与 `.transmit = True` 仅限 `trading/submit.py`，`reqOpenOrders(` 仅限 `ib/safe_client.py`）；
  - 绝不原地改写已采纳 `ADR-0017` 的历史正文，以本 ADR 演进替代其「括号/OCA 关联单禁止改量」条款；
  - 实盘非空 `oca_group` 且无法确认 `oca_type in {1, 2, 3}` 时 Fail-Closed 拒绝改单，严禁静默回退 `1`；
  - 保持 `trading/submit.py < 1950` 行、`runtime.py < 1780` 行单向行数棘轮。
- **IBKR 协议对齐与无死锁体验**：
  - 遵循 IBKR TWS 委托表与 TWS API 原生规则：每一笔活动可改价订单（`orderId` / `permId`）独立支持原地改量，不加服务端死锁（避免先缩主单后缩子单被互相卡死）；
  - 仅在前端改单弹窗实时比对「平仓关联单剩余数量 vs 同标的相反方向持仓 + 关联未成交主单剩余量」，超出时高亮琥珀色反向开仓风险提醒（非阻断）。

---

## 3. 备选方案对比（Considered Options）

| 方案 | 核心思路 | 优点 | 缺点与风险 | 结论 |
|---|---|---|---|---|
| **方案 A（入选）** | 100% IBKR 原生单笔 `orderId` 原地改量 + 5 项单腿安全加固（`oca_type` 保真、子腿独立 `filled`/实盘 `orig_qty`、按腿局部回滚、`seq_ok` 对账、`clientId=0` 拓扑三元组校验）+ 弹窗超敞口预警 | 与 IBKR TWS 完全一致；零跨多单非原子级联半失败风险；代码精简不触及 `submit.py` 行数棘轮；无先缩主单被死锁痛点 | 主单改量后若需同步子单须逐笔操作（弹窗明确提示） | **采纳** |
| **方案 B（否决）** | 改未成交主单时后端 `sync_children` 自动级联重报全部子腿 | 一次点击改多腿 | Claude+Codex 写前双审指出 5 条 P0：IBKR 无跨单原子事务，主单半成交、回执未验数量、中途崩溃缺 WAL、先缩主单失败致中间态子单超卖反手开仓，且逼近 `submit.py` 行数上限 | 否决 |
| **方案 C（否决）** | 维持 `ADR-0017` 全量禁止关联单改量 | 实现零改动 | 持续违背 IBKR 原生规则与实盘分批止盈需求 | 否决 |

---

## 4. 最终决策与理由（Decision Outcome）

1. **全链路解除人工关联锁**：`order_checks.py::check_amend_qty_eligibility`、`engine_snapshot.py`、`manual_amend.py`、`order_checks.py::verify_bound_manual_order_terms`、`order-modal-views.js` 解除对括号单与 OCA 关联单的改量锁定，开放 `#omAmendQty` 原地改量。
2. **`oca_type`（1/2/3）全链路贯通与 Fail-Closed**：`ObservedOrder`、`ibapi_orders_execs.py`、`engine_snapshot.py`、`submit.py::_build_leg_order` 完整采集并原样透传 `oca_type`；实盘非空 `oca_group` 若 `oca_type not in {1, 2, 3}` 直接拒单。
3. **目标腿独立基准与实盘 `orig_qty` 令牌绑定**：`order_checks.py::resolve_amend_leg_target` 为子腿单独计算 `orig_qty` 与 `leg_filled`（严禁混入父单 `draft.filled_qty`）；`confirm_token.py` 绑定 `leg_role` 与签发时刻实盘 `orig_qty`，`verify_amend_outbound_parity` 以实盘 `orig_qty` 校验，兼顾 `ocaType=2/3` 自动减量后的二次改量与防并发覆盖。
4. **按腿局部回滚与 `seq_ok` 权威对账**：`order_ack.py::finalize_amend_ack` 增加 `observed.qty` 核验并在异步拒单时仅按 `amended_role` 局部恢复目标腿字段；`reconcile.py` 的 `reconciled_amend_applied` 强制要求 `seq_ok`（发包后新一代网关快照）后才清除未决记录并按腿补齐本地数量/价格。
5. **`clientId=0` 手动关联单拓扑三元组护栏与前端超敞口预警**：`manual_amend.py` 透传 `orig_parent_id / orig_oca_group / orig_oca_type`，`verify_bound_manual_order_terms` 发包前核验三元组未在外部突变；`desk-inspector.js` 在改单弹窗高亮单笔改量说明及平仓超敞口反向开仓预警。

---

## 5. 影响、后果与风险缓解（Consequences）

- **正向收益**：所有活动关联单均与 IBKR TWS 一致支持原地改量，主单成交后子单可自由分批减量，且补齐了 `ocaType=2/3` 保真、局部回滚与 `seq_ok` 权威对账三项底层可靠性短板。
- **引入的新复杂度或代价**：`ObservedOrder` 新增 `oca_type` 字段；`confirm_token` 新增 `confirm_token_orig_qty` / `confirm_token_role` 短期元数据键（核销即删）。
- **针对性缓解措施**：所有非 `placeOrder` 解析与校验下沉至 `order_checks.py`，保持 `submit.py` 行数远低于 `1950` 上限。

---

## 6. 跨模型 / 异构评审结论

编码前通过 `triad_review.py plan-review` 完成 Claude + Codex 并发只读双审（`wall=84.59s`），共检出 7 条 P0 架构风险：其中 5 条集中于非原子跨单 `sync_children` 级联，经采纳收敛为纯 IBKR 单腿原地改量全部根除；其余 2 条（`oca_type` 采集缺失、平仓超敞口反手开仓提醒）与 `seq_ok` 对账、按腿局部回滚及 `clientId=0` 拓扑核验均 100% 吸收落地。

---

## 7. 可证伪的验证门禁（Verification & Gates）

- [ ] `test_no_place_order.py` 与 `test_structural_unification.py` 全绿（含 `submit.py < 1950`、`runtime.py < 1780`、ADR 索引零遗漏）；
- [ ] `test_amend_qty_quote_config_and_voice.py` 覆盖括号主单/子单/OCA/`clientId=0` 原地改量、主单全成后子单减量、`oca_type=1/2/3` 保真与未知类型 Fail-Closed、单腿局部回滚、`reconcile seq_ok` 与前端超敞口预警；
- [ ] 独立沙盒右侧浏览器实机 E2E 与 L 级 `triad_review.py dual` + `check-gate` 通过。

---

## 8. 重开条件（Reopen Triggers）

1. 若 IBKR TWS API 未来原生提供跨主/子单原子改量协议且实盘确有强需求，再另建新 ADR 评估原子级联；
2. 若实盘因平仓子单超量多次发生误触反手开仓，则重开评估是否由「弹窗预警」升级为可配置服务端上限。

---

## 9. 关联文档与代码指针

- 关联 ADR：[ADR-0002](0002-physical-order-isolation-and-four-gate-safety.md)、[ADR-0016](0016-client0-manual-bind-amend-and-execution-algos.md)、[ADR-0017](0017-order-amend-qty-sync-and-local-voice-daemons.md)（局部演进替代其括号/OCA 改量锁定条款）
- 关键实现文件：`restart/engine/src/ibkr_engine/models.py`、`restart/engine/src/ibkr_engine/ib/ibapi_orders_execs.py`、`restart/engine/src/ibkr_engine/engine_snapshot.py`、`restart/engine/src/ibkr_engine/runtime.py`、`restart/engine/src/ibkr_engine/trading/order_checks.py`、`restart/engine/src/ibkr_engine/trading/confirm_token.py`、`restart/engine/src/ibkr_engine/trading/manual_amend.py`、`restart/engine/src/ibkr_engine/trading/submit.py`、`restart/engine/src/ibkr_engine/trading/order_ack.py`、`restart/engine/src/ibkr_engine/trading/reconcile.py`、`restart/engine/src/ibkr_engine/web/static/order-modal-views.js`、`restart/engine/src/ibkr_engine/web/static/desk-inspector.js`
- 关联测试文件：`restart/engine/tests/test_amend_qty_quote_config_and_voice.py`、`restart/engine/tests/test_ibkr_ticket_parity_and_tif_display.py`
