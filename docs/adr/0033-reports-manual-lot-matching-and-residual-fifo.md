---
status: Accepted
date: 2026-12-19
decision-makers:
  - 峰哥
supersedes: []
superseded-by: []
tags:
  - reports
  - manual-matching
  - fifo
  - bookkeeping
  - desk-ui
---

# ADR-0033：报告页挂单级人工匹配、预扣除剩余 FIFO 与多归属盈亏守恒核算架构

> **一句结论**：在「报告」页（`#returns`）的「已实现详情页」与「成交明细页」提供双入口挂单级人工匹配（`manual_match_groups` / `manual_match_legs`），采用「先扣除人工匹配股数（支持单笔成交部分股数跨归属拆配），剩余未配股数再跑标准整户 FIFO」核算模型，并同步重算报告与记账总账/明细账的已实现净盈亏与剩余持仓盯市浮盈；未干预合约维持券商原值，整户清仓总额分毫不差守恒。

---

## 1. 背景与问题陈述（Context & Problem Statement）

在单 IBKR 实盘账户多归属分账架构（`ADR-0024`）下，同一标的常出现多位归属成员（如「我」与「合作」）同日或跨日并行交易甚至反向持仓的真实场景（典型案例如 `SNDK` 2026-11-27）：
1. 「我」早盘开空 200 股未动，「合作」午后独立开空、买平及反手买多，尾盘出现 270 股合单同时平掉双方仓位。
2. 既有整户 FIFO 在未分人前提下强行先匹配早盘开仓，导致「合作」平仓单串入「我」早盘成本、后续多单被误判为平空，且既有单笔 `manual_lot_pairings` 仅能在整户既定开平分类内指定更早开仓、无法拆分单笔 270 股合单跨归属配对，且改配后 `net_pnl_usd` 仍锁定 IBKR 整户 FIFO 原值，无法修正多归属分账盈亏。
3. 同时，`ADR-0024` 三合二重构后旧 `/reports` 界面退役，前端报告页缺失人工匹配操作入口。

---

## 2. 决策驱动因素与硬约束（Decision Drivers）

- **安全 / 资金红线**：严禁触碰报单写入口（`trading/submit.py`）与受保护根文件；所有人工匹配写路由必须无条件通过 `strict_csrf=True` 与面板审计；严禁新增人工篡改 Flex 对账三态的后门。
- **财务守恒铁律**：同一合约清仓完毕时，各归属人工匹配净盈亏与剩余 FIFO 净盈亏之和必须与整户券商总净盈亏严格相等（`全部归属 == 各归属之和`）；存在未平仓余量时，`已实现 + 盯市未实现` 整户守恒；未启用人工匹配的合约 100% 保持既有 `broker_rpnl_usd` 行为零回归。
- **零数据损毁与单调失效**：拥有人工匹配组的归属成员计入历史足迹（仅停用禁删）；人工匹配增删改属统一走 `db.transaction()` SAVEPOINT 并递进 `meta["ledger.seq"]` 与 `manual_pairings_stamp()`；对人工匹配组行内改归属（`target_kind = "manual_match"`）只改该匹配组归属，绝不误伤共享成交单上的其余股数。
- **前端组件与体积红线**：100% 复用 `window.DeskUI` 与 `DeskCore` Esc 栈，严守零冗余文案与各模块行数棘轮（`ledger.js < 1115`、`trader_reports.py < 1805`、`store_ledger_reports.py < 480`）。

---

## 3. 备选方案对比（Considered Options）

| 方案 | 核心思路 | 优点 | 缺点与风险 | 结论 |
|---|---|---|---|---|
| **方案 A（入选）：预扣除人工匹配组 + 剩余 FIFO + 联动重算** | 新增 `manual_match_groups` / `manual_match_legs` 锁定平衡买卖腿与归属；先扣除人工匹配股数，剩余股数再跑标准 FIFO；含人工匹配合约按配对价差扣双边分摊佣金重算净盈亏、剩余批次按真实成本盯市 | 1 组人工匹配即可自动理顺整日多空错配与合单拆分；整户清仓与未实现总额严格守恒；零干预合约 100% 零回归；完全兼容旧 `manual_lot_pairings` | 需在 `bookkeeping.py` 补充 `manual_match` 改归属目标类型与历史足迹检查 | **采纳** |
| **方案 B（否决）：仅在既有整户开平分类内改配旧 `manual_lot_pairings`** | 沿用现有 `close_exec_id -> open_exec_id` 表，不改开平分类与 `net_pnl_usd` | 改动最小 | 无法拆解一笔 270 股合单分属两人，无法修正同户多空冲抵导致的开平角色颠倒，也无法修正各归属净盈亏 | 否决 |
| **方案 C（否决）：全局默认改为按归属独立 FIFO** | 取消整户 FIFO，默认按 `trader_id` 各自独立计算 FIFO | 无需人工干预同人交易 | 当一人开仓、默认规则或他人代平时会产生大量假性未配缺口，破坏单户与 IBKR 默认对账基线 | 否决 |

---

## 4. 最终决策与理由（Decision Outcome）

1. **持久化层（`db.py` + `store_manual_matches.py`）**：新增 `manual_match_groups` 与 `manual_match_legs`，通过 `EngineManualMatchesMixin` 接入 `EngineStore`；写事务内原子校验归属有效、同账户同合约、买卖股数严格平衡及单笔 `exec_id` 跨新旧规则总占用 `<= fill.qty`。
2. **核算引擎（`manual_matching.py` + `lot_pairing.py` + `trader_reports.py` + `bookkeeping.py` + `trade_time_analytics.py`）**：
   - `simulate_contract_with_manual_groups` 先按时间序在组内双边配对（较早腿定多/空方向、较晚腿定平仓日），扣除已配股数后将其余未配股数送入标准 `_simulate_contract`；
   - `build_close_fill_records` 对含人工匹配合约统一以 `配对价差 - 按股数分摊双边佣金` 重算 `net_pnl_usd`，并对剩余未平仓批次以真实批次成本重算盯市浮盈，同源驱动报告已实现/未实现/时段与记账总账/明细账；
   - `batch_update_entry_owners` 新增 `manual_match` 目标类型，支持独立修改人工匹配组归属而不污染共享成交其余股数。
3. **双入口前端与 API（`routes_ledger.py` + `ledger-matching.js` + `ledger-detail.js` + `ledger.js`）**：提供 `GET/POST/DELETE /api/reports/manual-matches*` 全套路由，在「已实现详情页」与「成交明细页批量栏」双入口唤起挂单级人工匹配弹窗（勾选智能按差额填量、一键补齐、实时预览、单组解除与全部恢复 FIFO）。

---

## 5. 影响、后果与风险缓解（Consequences）

- **正向收益**：彻底解决单 IBKR 账户多归属并行/反向交易与合单平仓的串账痛点，报告、时段统计与财务总账单一真源实时一致。
- **引入的新复杂度**：同一 `exec_id` 可同时被 `manual_match_groups` 与剩余 FIFO（或旧 `manual_lot_pairings`）占用部分股数。
- **针对性缓解措施**：前后端双端校验并集占用容量；删除/清空匹配组立即递增 `manual_pairings_stamp()` 与 `meta["ledger.seq"]` 一键无损回滚至默认 FIFO；全量单测覆盖 `SNDK` 810 股守恒用例、未实现盯市守恒、CSRF 拦截与 Node VM 弹层栈校验。
