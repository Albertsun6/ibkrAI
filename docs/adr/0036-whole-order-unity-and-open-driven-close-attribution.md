---
status: Accepted
date: 2026-12-26
decision-makers:
  - 峰哥
supersedes: []
superseded-by: []
tags:
  - reports
  - attribution
  - whole-order
  - fifo
  - manual-matching
  - bookkeeping
---

# ADR-0036：原始挂单整单归属统一、开仓驱动平仓分项核算与期初缺口防膨胀加固

> **一句结论**：将「原始挂单归属」与「已实现配对核算」严格解耦——原始挂单层按 `order_key` 统一整单归属并显式标定历史冲突（绝不静默猜改原数据），已实现配对核算层将自动 FIFO 平仓与空头借券费由旧平仓腿口径改为**按所匹配的开仓归属与数量分项核算**且绝不改写原始平仓单归属，并对无历史开仓记录的期初缺口按平仓单归属兜底且严防 `realized_pnl == 0` 正常开仓膨胀计入缺口。

---

## 1. 背景与问题陈述（Context & Problem Statement）

在 [ADR-0024](0024-reports-history-bookkeeping-3to2-consolidation.md) 与 [ADR-0033](0033-reports-manual-lot-matching-and-residual-fifo.md) 实盘运行过程中，单 IBKR 账户多人分账暴露出三类根因耦合的核算失真：

1. **拆单归属分裂与旧 `close_leg` 残留**：同一张原始挂单（如 200 股拆成 6 笔成交）允许逐笔标记不同归属，或反手/历史成交在 `ledger_owner_assignments` 中同时残留 `exec` 与 `close_leg` 两种相互矛盾归属，导致同一挂单被拆给不同人（例如 `2026-11-27` `SNDK 空 149`、`SPCX 空 78`）。
2. **平仓腿口径与分账目标冲突**：`ADR-0024` 第 3.2.2 条约定「同一账户 FIFO 闭环归平仓腿归属」，导致当某成员的开仓单（多或空）已明确归「我」、但平仓单未单独改属（默认「合作」）或含旧 `close_leg` 残留时，报告与总账把已实现盈亏及空头借券费错误计入「合作」，出现「开仓和成交明细显示我，但平仓和汇总显示合作」的割裂。
3. **期初缺口周期内 `realized_pnl == 0` 开仓重复计入**：在含早期未观测期初缺口且同合约存在人工匹配的长连通 FIFO 周期内，`_unbacked_open_gap_cap` 未排除 `realized_pnl == 0` 的正常开仓成交，导致 FIFO 偏移量在多轮开平中被重复累加进 `gap_qty`，扭曲隐含期初成本 `p_gap`。

---

## 2. 决策驱动因素与硬约束（Decision Drivers）

- **安全与数据红线**：严禁触碰唯一报单边界 `restart/engine/src/ibkr_engine/trading/submit.py` 与受保护根文件；严禁在上线或读取阶段静默猜测、改写或覆盖真实账本 `ledger_owner_assignments` 中的历史归属记录。
- **整单统一与已实现分项并存**：同一原始挂单的所有拆分成交必须共享唯一整单归属；当一笔平仓单同时匹配多位归属的开仓批次时，已实现结果必须按匹配开仓归属与数量分项核算，但绝不拆分或篡改该平仓单自身的整单归属。
- **财务守恒与多视图同源**：全账户（`all`）已实现、未实现与手续费总额必须严格等于各归属之和；报告（`#returns`）、最佳时段（`/api/reports/pnl-time`）与财务总账/明细账（`#bookkeeping`）消费同一套切片结果。
- **历史 ADR 不可变原则**：不原地改写已采纳的 `ADR-0024` 与 `ADR-0033` 正文，以本 ADR 正式声明局部修订与演进关系。

---

## 3. 备选方案对比（Considered Options）

| 方案 | 核心思路 | 优点 | 缺点与风险 | 结论 |
|---|---|---|---|---|
| **方案 A（入选）：原始挂单层与已实现配对层解耦** | 原始挂单层按 `order_key` 唯一归属、冲突标待确认；已实现层人工匹配按匹配组归属、自动 FIFO 与空头借券费按匹配开仓归属与数量分项切片，不改写原始平仓单 | 同时满足整单统一与多空开仓驱动分账；反手单天然解耦（平仓随所匹配开仓、新开仓随反手单自身）；总额严格守恒且不篡改历史库 | 需在部分平仓/反手共享场景下禁止已实现行内盲改原单，改为引导至详情关联单或人工匹配 | **采纳** |
| **方案 B（否决）：沿用平仓腿口径并在写入时自动同步平仓单归属** | 保留 `ADR-0024` 平仓腿规则，改开仓归属时顺带改写平仓单归属 | 改动面较小 | 单笔平仓匹配不同归属开仓时必然破坏整单唯一归属；且反手单平仓腿与新开仓腿直接冲突 | 否决 |
| **方案 C（否决）：读取时按时间戳静默覆盖历史冲突行** | 遇到历史同单 `exec` 与 `close_leg` 冲突时自动以较新行覆盖旧行 | 页面不显示待确认标记 | 违背「不静默猜改真实归属」审计铁律，无法区分历史误操作与真实意图 | 否决 |

---

## 4. 最终决策与理由（Decision Outcome）

### 4.1 原始挂单层：整单统一归属与冲突显式待确认
- **唯一 `order_key` 识别边界**（`pnl_reports.py::_compute_order_key`）：优先按 `(account, contract_key, side, perm_id)` 归并（支持跨交易日 GTC 同一原始挂单）；缺失 `perm_id` 时仅在具备交易日且同 `client_id` 条件下按 `ib_order_id` 归并，否则回落 `exec_family` / `exec_id`，信息不足时绝不静默猜测合并。
- **读取不猜改、冲突显式标定**（`store_owner_ledger.py::resolve_whole_order_owners`）：同单内存在相互矛盾的归属记录（含历史残留 `close_leg` 与 `exec` 不一致）或跨多个 `order_key` 的歧义未观测孤儿别名时，保留数据库原始记录不变，显式标记 `owner_conflict=True` 与 `conflict_owners` 并在报告、成交明细、持仓与总账透传待确认提示。
- **写入与重置原子一致**（`store_owner_ledger.py::assign_ledger_owners` / `expand_whole_order_targets`）：改属与重置均开启 `strict_observed=True` 按 `order_key` 展开整单，同事务清理该单残留 `close_leg` 与唯一可证孤儿别名；缺表、未知成交或跨单孤儿别名歧义时直接拒绝并整批回滚。

### 4.2 已实现配对核算层：开仓驱动分项核算（局部修订 `ADR-0024` 第 3.2.2 条）
- **自动 FIFO 分项切片**（`manual_matching.py::allocate_residual_close_slices` / `build_close_fill_records`、`trade_time_analytics.py::build_pnl_time_report`）：人工匹配组继续按 `match_owner_id` 核算；自动 FIFO 残余平仓按所匹配的开仓成交归属 `of["trader_id"]` 与匹配数量 `pq` 拆分为分项切片，各切片独立计算加权开仓均价、价差、佣金与入场时段，并归一化保证净盈亏与手续费总额严格守恒；原始平仓单在 `成交明细` 与 `linked_orders` 中仍展示其真实原始整单归属。
- **空头借券费对称归属**（`trader_reports.py::_simulate_all_subbooks`）：空头借券费区间归属由平仓腿改为跟随匹配开仓归属 `of["trader_id"]`，与多头分红归属保持对称。
- **反手单分层**：反手挂单的平仓部分按所匹配的旧开仓归属核算已实现结果，反向新开仓部分与整单归属均保持反手单自身整单归属。
- **行内改属安全门禁**（`manual_matching.py::resolve_round_trip_switch_targets`、`ledger.js`、`ledger-detail.js`）：自动 FIFO 已实现行仅当其贡献开仓整单 100% 独占消耗于该闭环（无剩余未平量且非反手单）时才开放行内改属，否则展示只读徽章并禁用批量勾选，防止误改部分未平开仓单或原始平仓单。

### 4.3 历史开仓缺口兜底与防膨胀守卫
- **历史开仓缺口兜底**：当平仓成交早于本地/Flex 可观测开仓历史导致存在无匹配开仓批次的缺口股数（`gap_qty > 0`）时，仅该缺口部分回退按**平仓单自身归属**兜底，并标记 `pairing_flag="pending_reconcile"`；同笔平仓中已匹配本地开仓的部分仍按匹配开仓归属分项。
- **`rpnl == 0` 防膨胀守卫**（`manual_matching.py::_unbacked_open_gap_cap`）：仅当成交自带非零券商 `realized_pnl`（`abs(realized_pnl) > EPS`）时才允许计入隐式期初缺口上限，彻底杜绝期初缺口周期内后续正常新开仓（`realized_pnl == 0`）被重复累加导致隐含期初成本失真。

---

## 5. 影响、后果与风险缓解（Consequences）

- **正向收益**：彻底消除「开仓归我、平仓和汇总归合作」以及拆单/反手单归属分裂问题；报告、最佳时段与财务总账单一真源守恒一致；历史冲突透明可见、用户一键确认即可无损收敛。
- **引入的新复杂度**：历史上存在 `exec` 与旧 `close_leg` 双行矛盾的存量挂单在用户显式确认前会展示 `pending_reconcile` / 冲突提示，并在财务总账（`#bookkeeping`）按 `ADR-0024` 审慎原则对称剔除待核项。
- **针对性缓解措施**：前端在成交明细、已实现与详情页提供明确冲突提示及整单确认入口，确认一次即同事务清除旧 `close_leg` 并自动入账；全量单测与真实只读库预演确保全账户 `all` 金额零漂移。

---

## 6. 可证伪的验证门禁（Verification & Gates）

- [x] 单测覆盖多/空开仓驱动分项、混合归属单笔平仓、部分平仓只读保护、自动 FIFO 与人工匹配切换/解绑守恒、跨日 GTC 整单统一、历史冲突不猜改、故障/缺表回滚与 `rpnl == 0` 期初缺口防膨胀回归（`pytest restart/engine/tests` 与 `restart/gateway/tests` 全绿）。
- [x] 静态检查：`node --check` 全部前端 JS 零报错、`code_index.py sync --write && code_index.py check-flows`、`build_docs_html.py --check`、`release.py check` 全绿，且 `submit.py` / `CLAUDE.md` / `.mcp.json` 零改动。
- [x] 隔离沙盒右侧自带浏览器 5 场景端到端验收通过（0 HTTP 4xx/5xx、0 JS 报错）。
- [x] 线上只读热备与重启后 `/healthz` 校验、真实表行数零篡改校验及 `2026-11-27` `SNDK 空 149` / `SPCX 空 78` 只读核对通过。

---

## 7. 重开条件（Reopen Triggers）

1. 若未来引入多 IBKR 实盘账户跨户合并核算或允许单笔挂单内按子账户拆分归属，则需新开 ADR 重新定义 `order_key` 与整单归属契约；
2. 若未来将期初历史缺口改为支持用户手工录入期初持仓成本批次，则需新开 ADR 替代本文第 4.3 节缺口兜底条款。

---

## 8. 关联文档与代码指针

- 承接与局部修订：[ADR-0024](0024-reports-history-bookkeeping-3to2-consolidation.md)（局部修订第 3.2.2 条平仓腿归属条款，不改写原文）、[ADR-0033](0033-reports-manual-lot-matching-and-residual-fifo.md)
- 关键实现文件：`restart/engine/src/ibkr_engine/manual_matching.py`、`restart/engine/src/ibkr_engine/store_owner_ledger.py`、`restart/engine/src/ibkr_engine/trader_reports.py`、`restart/engine/src/ibkr_engine/trade_time_analytics.py`、`restart/engine/src/ibkr_engine/pnl_reports.py`、`restart/engine/src/ibkr_engine/web/static/ledger.js`、`restart/engine/src/ibkr_engine/web/static/ledger-detail.js`
- 关联测试文件：`restart/engine/tests/test_manual_matching.py`、`restart/engine/tests/test_v11_reports_and_bookkeeping.py`、`restart/engine/tests/test_reports_owner_symbol_table_unify.py`、`restart/engine/tests/test_pr3_store_ledger_contracts.py`

---

## 9. 补充（2026-12-27）：共用开仓单的行改为「先预览再改」

- 归属规则不变。原先共用开仓单的已实现行在界面上只读，现可直接改：目标是整张开仓单（`owner_targets`），保存前在内存账本副本上试算，列出一起变动的行、持仓与各人合计；只想改其中一行仍用人工匹配。`switch_targets` 的独占语义保留不变。
- 平仓单归属不影响盈亏，详情页改为文字说明；反手单与期初缺口平仓单除外（`owner_effect`）。
- 每次改属在同一事务写入 `owner_change_log`（改前 / 改后），撤销为整批恢复；其中任一项之后又被改过则拒绝。
- 参考：IBKR Tax Optimizer 的先试算再保存；QuickBooks 科目批量操作的先列影响数量、执行后可撤销。差别是这里还列出金额变化。
