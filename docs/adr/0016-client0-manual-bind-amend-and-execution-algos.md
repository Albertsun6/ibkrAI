---
status: Accepted
date: 2026-12-09
decision-makers:
  - 峰哥
supersedes: []
superseded-by: []
tags:
  - trading
  - client-id-0
  - manual-amend
  - price-mgmt-algo
  - adaptive-algo
---

# ADR-0016：TWS 手动单（`clientId=0`）受控绑定改价与 IBKR 原生执行算法（PMA / Adaptive）统一架构

> **一句结论**：在严格保持 `ADR-0002` / `ADR-0015` 物理边界（`reqOpenOrders(` 仅限 `ib/safe_client.py`、`placeOrder(` 与 `.transmit = True` 仅限 `trading/submit.py`）前提下，决定采用「短连接 `clientId=0` 受控绑定捕获原单 + `submit.py` 唯一守卫原地重报改价」支持全站 TWS 手动单改价，并同步落地 IBKR 原生 `usePriceMgmtAlgo`（默认开启、平仓清场默认关闭防 `2161` 截断）与 `IBAlgo Adaptive`（耐心/正常/紧急三档、盘外硬互斥）双层执行算法；放弃仅允许撤单重下与隐式依赖网关默认配置的方案。

---

## 1. 背景与问题陈述（Context & Problem Statement）

1. **TWS / IBKR Mobile 手动单只能撤不能改**：`ADR-0015` 已打通 `clientId=0` 受控绑定代撤，但峰哥在顶部常驻挂单栏与订单页看到外部手动挂单时仍无法直接改价，需切换回 TWS/App 操作。
2. **报单缺少显式价格保护与价差撮合优化**：`OutboundOrder` 既往未赋值 `usePriceMgmtAlgo`（线协议发送 `UNSET_INTEGER`）与 `algoStrategy`，完全隐式依赖无头 IB Gateway 宿主机配置；在盘前/盘后/夜盘宽价差挂单或挂远端接针单时易触发 Error `463` 拒单，且期权与盘中正股宽价差场景缺少原生 `Adaptive` 价差博弈能力。

---

## 2. 决策驱动因素与硬约束（Decision Drivers）

- **安全 / 资金红线**：
  - `placeOrder(` 与 `.transmit = True` 物理唯一入口严守在 `restart/engine/src/ibkr_engine/trading/submit.py`；
  - `reqOpenOrders(` 物理唯一允许出现在 `restart/engine/src/ibkr_engine/ib/safe_client.py`，无 `SubmitPermit(action="bind_amend", channel="panel")` 必抛 `WriteAccessForbidden`；
  - TWS 手动单改价仅限人工面板二次确认 + 90 秒一次性令牌 + 严格价格一致性校验，AI/语音通道不可触发；
  - 绝不原地改写 `ADR-0015` 历史结论。
- **延迟 / 性能 / 稳定性要求**：
  - `clientId=0` 仅按需短连并即刻 `disconnect()`，遇 `Error 326 / 321 / 201` 或终态变更一律 Fail-Closed；
  - IBKR 警告 `2161`（限价被 PMA 按监管上限截断）须归类为非阻塞 `warning`，不得误报为下单失败。
- **运维成本 / 单人使用体验约束**：
  - 顶部常驻挂单去外框去标题极简化展示，TWS 单与引擎单统一支持原地「改 / 撤」；
  - 交易票据默认勾选「价格管理算法」（状态页可配默认开关），「平仓」清场默认不勾选（显式发 `False`）防截断漏单。
- **与既有模块或测试门禁的兼容性**：
  - 保持 `engine_snapshot.py` 中 `manual=True` 的 `allowed_actions`（面向 AI/草稿守卫）不变，维持 `test_no_place_order.py` 与 `test_structural_unification.py` 全绿。

---

## 3. 备选方案对比（Considered Options）

| 方案 | 核心思路 | 优点 | 缺点与风险 | 结论 |
|---|---|---|---|---|
| **方案 A（入选）** | `safe_client.py` 封装 `open_bound_manual_order_client0` 短连捕获原单，`submit.py` 唯一守卫覆写 `lmtPrice/auxPrice` 重报；算法层落地 `usePriceMgmtAlgo`（PMA）+ `IBAlgo Adaptive`（盘外互斥） | 零破坏双物理边界；保留 TWS 原单数量/有效期/盘外等属性；同时覆盖防乌龙指/盘外防拒单与盘中宽价差省滑点 | 短连 `clientId=0` 受 `Error 326`（外部工具占用）约束 | **采纳** |
| **方案 B（否决）** | 仅支持 PMA 勾选框，TWS 改价通过「撤单 + 新下单」模拟 | 无需新增 `bind_amend` 守卫 | 撤单后重下会丢失原单排队优先级、且在快速行情下可能产生撤后重下失败风险 | 否决 |
| **方案 C（保留观察）** | 额外引入正股 `MIDPRICE` 与 `TWAP/VWAP` | 覆盖机构拆单场景 | 对当前单人机动交易台属过度设计，增加选项复杂度 | 暂不采用 |

---

## 4. 最终决策与理由（Decision Outcome）

1. **受控 `clientId=0` 绑定改价**：新增 `POST /api/order-ticket/manual-order/{perm_id}/amend-token` 与 `/amend`（强制 CSRF + 同源校验）；由 `trading/manual_amend.py` 校验可改价类型（`LMT / STP LMT / STP / LIT / MIT / LOC`）并量化价格，经 `trading/submit.py:execute_panel_bind_amend` 武装 `SubmitPermit(action="bind_amend", channel="panel")`，调用 `safe_client.open_bound_manual_order_client0` 捕获原单对象后仅更新 `lmtPrice` / `auxPrice` 并由 `submit.py` 调用 `placeOrder` 重报。
2. **双层原生执行算法（方案 A）**：
   - `order_algo.py` 统一校验与格式化 `use_price_mgmt_algo`、`algo_strategy="Adaptive"` 与 `adaptive_priority (Patient/Normal/Urgent)`；
   - `Adaptive` 与 `outside_rth=True`、`IOC`、括号子腿、触发条件及 `usePriceMgmtAlgo` 实施前后端双重硬互斥；
   - `order_presets.py` 为 `STK` / `OPT` 默认启用 `use_price_mgmt_algo=True`，平仓清场模式默认显式发送 `False`；`submit.py:_apply_algo_fields` 统一透传至下单、`What-If` 试算、括号/OCA 腿与改单全链路。

---

## 5. 影响、后果与风险缓解（Consequences）

- **正向收益**：全站挂单（顶部常驻、订单页、个股底栏）实现引擎单与 TWS 手动单改撤体验一致；显式掌控价格保护与自适应撮合，消除网关隐式配置漂移。
- **引入的新复杂度或代价**：新增 `order_algo.py` 与 `trading/manual_amend.py` 两个内聚小模块以严守现有大文件行数棘轮上限。
- **针对性缓解措施**：所有新增写路由纳入 `test_structural_unification.py` CSRF 强校验清单；前端挂单改撤全面切换为稳定主键 `data-ord-key`，消除实时快照重排时的错改/错撤竞态。

---

## 6. 跨模型 / 异构评审结论（可选）

沿用 Codex 只读探针检出的两项线上挂单安全加固：挂单改/撤由 `data-idx` 升级为稳定 `data-ord-key`（`draft_id` / `perm_id` / `ib_order_id`），并严格校验 `client_id != null && Number(client_id) === 0` 及引擎单 `allowed_actions.can_cancel !== false`。

---

## 7. 可证伪的验证门禁（Verification & Gates）

- [ ] `test_no_place_order.py` 全绿：`placeOrder(` / `.transmit = True` 仅在 `submit.py`；`reqOpenOrders(` 仅在 `safe_client.py`；
- [ ] `test_structural_unification.py` 全绿：全部单向行数棘轮上限、CSS Token 单真源、新路由 CSRF 拦截、ADR 索引与 `code_index.py sync --check` 零漂移；
- [ ] `test_wave0_wave1_interaction_unification.py` 全绿：覆盖 TWS `clientId=0` 绑定改价闭环（含 `Error 326` / 篡改价 Fail-Closed）、PMA/Adaptive 编码与互斥校验及 `2161` 警告分类；
- [ ] 独立沙盒 `127.0.0.1:18788` 内置浏览器 E2E 实测顶部无框挂单 TWS 改价与算法互斥交互。

---

## 8. 重开条件（Reopen Triggers）

1. 若 IB Gateway 升级导致 `clientId=0` 绑定改价在特定复合单或期权合约上出现高频 `Error 105 / 326`，需评估切换 Master Client ID 或细化合约白名单；
2. 若后续需要支持客户端本地循环追单状态机或正股 `MIDPRICE` 单，须另建新 ADR 评审。

---

## 9. 关联文档与代码指针

- 关联规格 / 手册：[ADR-0002](0002-physical-order-isolation-and-four-gate-safety.md)、[ADR-0010](0010-us-equity-23x5-and-api-contract-watchdog.md)、[ADR-0015](0015-single-symbol-flatten-bind-cancel-and-ticket-v7.md)
- 关键实现文件：`restart/engine/src/ibkr_engine/order_algo.py`、`restart/engine/src/ibkr_engine/trading/manual_amend.py`、`restart/engine/src/ibkr_engine/ib/safe_client.py`、`restart/engine/src/ibkr_engine/trading/submit.py`、`restart/engine/src/ibkr_engine/web/routes_orders.py`、`restart/engine/src/ibkr_engine/web/static/order-ticket-v7.js`、`restart/engine/src/ibkr_engine/web/static/desk-inspector.js`
- 关联测试文件：`restart/engine/tests/test_wave0_wave1_interaction_unification.py`、`restart/engine/tests/test_no_place_order.py`、`restart/engine/tests/test_structural_unification.py`
