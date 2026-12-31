---
status: Accepted
date: 2026-12-12
decision-makers:
  - 峰哥
supersedes:
  - ADR-0019 (局部演进替代)
superseded-by: []
tags:
  - reports
  - bookkeeping
  - flex
  - fifo
  - desk-ui
---

# ADR-0024：「报告 / 历史 / 记账」三合二收敛与统一归属核算架构（v11）

> **一句结论**：将左侧独立「历史」(`#trades`) 并入「报告」(`#returns`)，统一「归属」配置（全局非空+唯一默认+有账只停用不强迁+左栏设置页集中管理）与跨日 FIFO / IBKR Flex 自动分红数据源，并把「记账」(`#bookkeeping`) 重构为消费统一真源的标准「总账（只读可折叠盯市表）+ 明细账（自动凭证 + 手工补录弹窗 + 批量改归属）」双视图，彻底消灭历史数据篡改风险与双源口径分歧。
>
> **2026-12-30 修订（融资利息口径，替代 §3.1.1「Flex 融资利息」与 §3.3.1「非重叠已核定利息」）**：费用只认报表 `CashTransaction` 里真实的 `Broker Interest Paid / Received` 行，按 `transactionID` 去重，跳过汇总行，按入账日归集；外币没有汇率的标待复核、不计入。每日计提（`InterestAccruals`）只留底，不算费用，也不再进「待复核」。原因：报表每天同步，计提区间互相重叠，期初冲回又会抵掉当期计提，按计提算几乎不会入账，入了也不等于实际扣款。盈透每月另记一笔借券费汇总扣款，借券费已按每日明细入账，所以跳过描述含 `BORROW` 的行。旧计提上设过的归属保留，对应月份的扣款首次入账时沿用。报表里没有扣款行时，页面写明「报表里没有利息扣款」。

---

## 1. 本会话唯一目标与已澄清边界（Context & Scope）

- **唯一目标**：在不破坏既有下单链路、风控守护与 ADR-0019 四条 UI/安全铁律的前提下，按已拍板的 **v11 原型与规格**，完成「报告 / 历史 / 记账」3 合 2 的全栈重构（Flex 自动分红同步与利息凭证、全动态多归属与只停用不强迁、FIFO 钻取明细页、挂单成交弹窗、美东总账/明细账双视图与左栏设置页归属管理）。
- **已拍板业务口径**：
  1. **术语、归属与守恒铁律**：
     - 全站统一称 **`归属`**（严禁 `归属人`）；非空必填，始终存在唯一有效的 **`默认归属`**。
     - **零数据损毁删除契约**：至少保留 1 个有效归属；有历史成交/分红/分录/结算足迹的成员**仅允许「停用」**（保留历史全部原归属真相与 `owners` 展示，仅从新录入与批改下拉中隐藏），**仅零足迹成员允许物理删除**（内置 `partner`/`me` 禁物理删除）。彻底杜绝跨人财务转移与回滚丢失。
     - 成交对账三态文案统一 **`已对账 / 待结单 / 补齐`**（严格 Flex 自动核平，前端不设手工改对账开关；后端保留 `source_zh` 兼容）。
     - 成交明细最右 **`状态`** 列值为 **`已平仓` / `持仓中` / `已平仓 · 持仓中` / `—`**；全站按钮零箭头（`→`），行尾 drilldown 纯文本为 `明细` / `已平仓` / `持仓中`。
     - 总账禁现 `一二三四` 与 `（自动/手动）`；按定稿将 **`股票未实现盈亏`（标注截至当前实时累计浮动，不作跨期相加）** 计入「交易与投资收益」再扣经营费用得出 `当期净利润（含实时浮动）`，**同时严格以 `realized_net_profit_usd`（不含浮盈的已实现净利润）作为可分配利润基准** 并单列分割显示 `已实现未分配参考` 与 `未分配利润`。
     - **全部归属 == 个体之和**：所有确认数值先以未舍入求和建 `all`、拆分配比统一用最大余数法按分分配尾差；待核项在 `all` 与个体中对称剔除并单列。
  2. **时间口径**：股票平仓在「报告」与「记账」统一按 `equity_trade_date`（`20:00 ET` 盘后日切、界面标明「股票按券商交易日」）归集；手工记账（含周六/周日）与分红成本按美东自然日归集。
  3. **路由与默认展示**：前端「报告」默认展示 **`全部归属`** 与 `[已实现 | 未实现 | 成交明细 | 时段]`；后端 `/api/reports/subbook` 未传 `trader` 时维持既有默认向下兼容（若停用仍可查历史）。左栏去 `历史`；`#trades` 在 `desk-nav.js` 用 `replaceState` 兼容重定向 `#returns?tab=fills`。左栏 `设置` (`#fly-reports`) 增加 `归属管理` 并收口至 `#page-status` 的 `#owner-settings-box`（兼容 `#settings`）。

---

## 2. 备选方案对比（Considered Options）

| 方案 | 核心思路 | 优点 | 缺点与风险 | 结论 |
|---|---|---|---|---|
| **方案 1（3 合 2 + 动态归属 + 有账仅停用，入选）** | 撤左栏「历史」并入 `#returns`；「报告」专注复盘与钻取；「记账」重构总账/明细账；归属入全局设置且有历史成员仅支持停用 | 消除三页割裂；总账单表看清净收益与可分配留存；多人扩展与 Flex 分红全自动打通；零历史资金篡改风险 | 需兼容存量 `ADR-0019`、`subbook`、`nav` 测试与分润表合流 | **采纳** |
| **方案 2（删除归属时强制迁移历史账目）** | 物理删除成员并原地改写其历史成交与分润给继任者 | 表面成员数减少 | 永久破坏合伙分账与已结分润凭证，需高危回滚与延迟补单冲突 | 否决 |

---

## 3. 最终架构与数据契约（Decision Outcome）

### 3.1 后端数据层、Flex 同步与唯一事务 (`db.py`, `flex.py`, `engine_flex.py`, `store_ledger_reports.py`)
1. **单账户前置铁律与多币种稳健解析（从根源消灭跨户串账）**：
   - **明确单一 IBKR 账户范围**：本系统仅接入单个真实 IBKR 账户与单个 Flex Query ID（保持既有 `ibExecID`、`flex:` 与 `fee_key` 主键格式零变更、绝不引发存量重键重复）。解析原生 `<FlexStatement>` 时校验证书所含不重复非占位 `accountId` 数量：若超过 1 个不同账户直接拒收报错并告警「不支持多账户并入同一账本」；若为脱敏 `last.xml`（`U00000000`）或缺失账户标记，则由单户上下文仅作单户顺序处理，彻底杜绝两户同掩码/同费用键在 FIFO 或借券表前覆盖。
   - **Flex XML 股息/预扣税（`flex_dividends`）**：仅解析 `CashTransaction` 中 `DETAIL` 或未标明细节级别的分红/`Payment In Lieu`/预扣税行（跳过 `SUMMARY`），同步解析可关联 `OpenDividendAccruals`/`ChangeInDividendAccruals` 中的 `exDate`；**绝不因 NAV-only 或缺节报文覆盖删除历史分红**。`div_key` **优先使用唯一 `transactionID`**（绝不用 `actionID`，`actionID` 仅作关联列）；缺 ID 先用 `(account_masked, reportDate, settleDate, dateTime, symbol, conId, tx_type, currency, round(raw_amount, 6), desc_norm)` + 同指纹序 `occ_idx`，后续出现同指纹正式 `transactionID` 行时原地升级保留归属。保留原币种、原额、`currency`、`fx_rate` 及其来源；缺少有效汇率（仅对非 USD 且无有效正 `fx_rate` 时）或未知本位币标 `pending_reconcile`。
   - **Flex 融资利息（`flex_interest_vouchers`）**：区分期间发生额（`interestAccrued + accrualReversal`）与期末余额，仅当同币种、同发生额口径且**完整包含**旧窗口时替代；部分交叉重叠保留双凭证并置 `pending_reconcile=True`（总账与可分配基数同步标示未核定、对称剔除确认扣减，待覆盖两者的完整月报到达时一次核平替换全部被覆盖子窗）。`EngineFlexMixin` 使用 `flex.subbook_v2_mtime` 幂等回填 `last.xml`。
2. **SAVEPOINT 嵌套事务、单调缓存与默认归属版本历史 (`owner_default_history`)**：
   - **数据库层强制嵌套安全 & 单调序列失效**：为 `db.transaction()` 增加线程本地嵌套深度栈——最外层 `COMMIT`/`ROLLBACK`，任何内层嵌套自动改用 SQLite `SAVEPOINT`（严禁内层提前提交），从数据库机制层根除分润双写或复合变更半途提交漏洞。每次账本写操作均走唯一入口在提交前后递进持久化单调序列 **`meta["ledger.seq"]`** 与 **`store._trader_method_rev`**（含 `ai_actions` 对 `replace_manual_pairings_for_close` 的内部调用），`trader_report_stamp()` 直接消费此序列与版本号，抛弃 `PRAGMA data_version` 与条数计数。
   - **唯一默认归属真相源 & 完整历史分段种子**：`bookkeeping_people` 新增 `is_default INTEGER NOT NULL DEFAULT 0` 列及局部唯一索引 `WHERE is_default = 1`；首次升级迁移时，历史解析快照优先按 **`[1900-01-01, coop_start_date)` → `pre_start_trader`**、**`[coop_start_date, now)` → `trader.config["default_trader"]` + `symbol_defaults` + `SELF_DEFAULT_SYMBOLS(IBKR→me)`** 分段写入 **`owner_default_history`**（所有 `effective_from_ts` 统一按 `America/New_York` 或真实 UTC 归一化为带时区 UTC ISO），**并以迁移前后全部历史成交逐笔 `resolve_trader_id` 一致性自检守卫确保历史权益毫厘不变**；`is_default` 取显式已配置的 `meta["trades.default_person"]` 或回落 `default_trader`。停用非零记录成员时同一事务自动为指向该成员的 `symbol_defaults` 及默认规则写入由继任者接替的新版本行（历史解析保持原貌，新成交不再落入已停用成员）。
   - **零数据损毁清理 & 分润合流**：首次迁移前先对**仅限账本相关表**（`bookkeeping_*`, `trader_settlements`, `exec_trader_assignments`, `flex_borrow_fees`, 账本相关 `meta`）创建固定命名带版本基线 JSON/SQL 快照至 `.gitignore` 忽略目录 `data/backups/`（绝不覆盖 `submit_log`、`drafts`、`replay_nonces` 等实盘报单安全表！）；一次性迁入存量空 `person_id=""`（若存在则先记录统计数与逐行前像）；`bookkeeping_entries(kind='payout')` 为分润与 `settled_by_trader` 唯一权威源，增 `legacy_settlement_id INTEGER UNIQUE`、`idempotency_key` 局部唯一索引（同键同参 200 / 同键异参 409）与 `superseded_by_key`，对 `trader_settlements` 迁移后加 SQLite 触发器冻结防孤立写入（旧路由读写全部转调统一服务并透传归档），疑似同人±1天同额组标 `needs_review` 单列待核而不盲删合；旧手工分红仅在同 `(symbol, currency, sign, owner_id, pay_date±3d, abs(diff)<0.02)` 唯一 1 对 1 匹配时标 `superseded_by_key`，多候选标待核。

### 3.2 统一多归属、FIFO 钻取与状态建模 (`trader_reports.py`, `routes_traders.py`, `routes_bookkeeping.py`, `ai_local_tools.py`)
1. **消灭 `partner/me` 硬编码**：`resolve_trader_id`、`_simulate_all_subbooks`、`_allocate_borrow_fees`、`cards`/`owners` 动态兼容所有 `bookkeeping_people`（含已停用 `active=0` 有金额成员），彻底支持第三人及任意数量成员。
2. **复合主键兼容 `flex:` 与腿级隔离**：新建 **`ledger_owner_assignments(target_kind, target_id, owner_id, updated_at, PRIMARY KEY(target_kind, target_id))`**（`target_kind ∈ {'exec','close_leg','div','bf','int'}`），自动将存量 `exec_trader_assignments` 转为 `'exec'` 并**原样保留含冒号/分号的 `flex:...` ID**；单腿 `'exec'` 镜像同步旧表，反手 `'close_leg'` 与 `'exec'` 双行共存互不覆盖。反手「平多 60 + 开空 40」按配对数量与比例分摊佣金；同一账户 FIFO 闭环归平仓腿归属、余量留原开仓归属（详情双显双方）；`round_trip` 详情页与请求按 `close_exec_ids` 锚定定位（改归属后原位刷新稳留原页）。
3. **事实派生状态与分红归属**：`fills` 基于 `close_matched_qty`、`open_added_qty`、`remaining_open_qty`、`reconcile_complete` 派生 `position_status`（`closed/open/partial/none`），`broker_rpnl == 0` 的有效 FIFO 闭环照常入表；缺期初开仓致配对冲突时保留券商金额、绝不伪造空仓、独立标 `pairing_flag="pending_reconcile"`。分红按 `显式('div', key) -> action_id 主分红已解析比例 -> ex_date 前一日收盘 FIFO 持仓（最大余数法按符号分配） -> 若缺 ex_date 则标明 pending_reconcile 提示待确认，或单人仅含默认时按历史默认`。旧路由 `/api/trades/assign-trader` 与 `routes_traders.py`、`routes_bookkeeping.py` 委托同一事务校验与服务；`ai_local_tools.py` 禁用删停归属/改默认，写分润走确认卡与统一服务。

### 3.3 记账总账明细账与全栈 UI (`bookkeeping.py`, `desk-ui.js`, `ledger*.js`, `bookkeeping.js`, `owner-settings.js`, `desk-nav.js`, `dashboard.html`)
1. **统一真源、双口径防双扣与安全门禁**：总账直接消费 `_simulate_all_subbooks` 纯交易净盈亏（**不含借券费**），`资金与借券成本` 单汇借券费 + 非重叠已核定利息 + 手工成本，杜绝借券费双扣；实时持仓按合约严格传参进入估值。`POST /api/bookkeeping/entries/batch-owner` 对只读汇总/共享行返回 HTTP 400 并重验实时 FIFO。所有写路由（含 `/api/reports/traders/*`、`/api/bookkeeping/*`、`/api/trades/assign-trader`）强制无条件 `strict_csrf=True` + `panel_audit`；所有 CSV 经 `safe_csv_cell` 消毒。
2. **前端 3 合 2 与体积红线**：100% `window.DeskUI` 装配，`desk-ui.css` 零基础 Token 重声明；顶栏 `1 ≤ .dui-top-row ≤ 2`，零禁止文案，`placeholder ≤ 6`，全控件 `data-tip=`；拆出 `ledger-detail.js` 与 `owner-settings.js` 保 `ledger.js < 1230`、`desk.js < 1500`、`web/app.py < 650`、`runtime.py < 2100`。

---

## 4. 明确不做（Out-of-Scope）

- 严禁修改 `CLAUDE.md`、`.mcp.json`、交易下单链路（`trading/submit.py`）与 AI 语音唤醒/路由器（`voice_wake.py`、`ai-wake.*`、`ai_tier0.py`、`ai_actions.py`）。
- 严禁删改旧版 `<nav class="page-nav">` 顶部结构与 `fly-reports` 既有菜单项（仅增补 `归属管理`）；禁止在「成交明细」增加人工改对账状态的开关或后门。

---

## 5. 可观测验收标准 & 三阶段验证清单

1. **阶段 A（多归属基础 + 腿级隔离 + 单测）**：`p_xxxx` 在已实现/未实现/借券/分润全链路生效、`all == sum(owners)` 精确到分；停用保留历史且仅零足迹成员允许删除；`owner_default_history` 统一 UTC 时区且改默认前后及晚到 Flex 补录同构；`ledger_owner_assignments` 兼容 `flex:` 及反手 `60/40` 与零盈亏 `40+60` 拆分；停用当前默认同事务原子切继任者。
2. **阶段 B（Flex 分红/利息与总账/安全门禁）**：Flex `DETAIL/SUMMARY` 过滤、NAV-only 不误删分红、同 `actionID` 股息+税、缺汇率/部分重叠利息标记 `pending_reconcile`、`last.xml` v2 回填；`settlements` 正负号及疑似重复标记与双入口删除防复活；总账无借券费双扣且与报告 `trade_net_pnl` 严格相等、全写路由严格 CSRF 403 与 CSV 防注入、周末记账与 `batch-owner` 400。
3. **阶段 C（前端 3 合 2 与端到端验真）**：左栏去 `历史`、`#trades` `replaceState` 跳转 `#returns?tab=fills`、设置页 `归属管理` 全流程；`#returns` / 详情子页 / 弹窗与 `#bookkeeping` 总账折叠/明细账全绿通过 `node --check`、Node VM 门禁、全量 `pytest`（同步更新相关旧测试 CSRF）及沙盒浏览器 `browser` 子代理 E2E 截图验收。

---

## 6. 风险与回滚预案

- **最大致败风险**：1）历史迁移与分润合流改动存量 SQLite 数据；2）前端/后端重构超越体积红线或破坏既有契约测试；3）异步切归属/过滤竞态。
- **缓解与回滚**：首次 schema 升级前仅对账本相关表创建带版本号隔离的冷备快照于 `.gitignore` 忽略目录 `data/backups/`（校验完整性且不参与轮转），**任何账本回滚操作绝不触碰或覆盖 `submit_log`、`drafts`、`replay_nonces` 等实盘交易安全表**；有历史记录成员仅停用禁删迁从根源防数据污染；前端独立拆分模块并以递增 `reqSeq` 废弃过期响应。
