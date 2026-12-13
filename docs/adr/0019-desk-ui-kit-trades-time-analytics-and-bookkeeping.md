---
status: Accepted
date: 2026-12-10
decision-makers:
  - 峰哥
supersedes: []
superseded-by:
  - ADR-0024 (局部演进替代)
tags:
  - ui-kit
  - trades-history
  - time-analytics
  - bookkeeping
---

# ADR-0019：公共 UI 组件库 `DeskUI`、极简挂单交易历史、美东最佳时间分析与独立多人记账架构

> **一句结论**：先建立继承 `desk-tokens.css` 的公共 UI 组件库 `window.DeskUI`（强制顶部 `≤ 2` 紧凑行、零常驻帮助文案、统一 `data-tip` 鼠标悬停提示），再将「极简交易历史（`#trades`）」「盈亏与美东最佳时间报告（`#returns`）」「独立多人记账管理（`#bookkeeping`）」物理拆分为三个互不干扰的一级页面。

---

## 1. 背景与问题陈述（Context & Problem Statement）

1. **交易历史颗粒度失真与噪音过多**：原 `trader_reports._build_close_round_trips` 按 `(trade_date, symbol, sec_type, direction, trader_id)` 将同日多笔交易强行合并，丢失逐笔挂单时间与时段表现；同时原成交视图混杂香港时间、冗余字段，无法像专业券商终端那样按同一笔挂单收起并点击展开分批成交。
2. **缺乏按美东时间筛选与最佳交易时间分析**：原报告仅支持日期区间筛选，无法按美东交易时段（盘前/开盘/盘中/尾盘/盘后/夜盘）或具体钟点筛选，也无法客观统计各时段盈利、亏损与胜率。
3. **缺少独立多人记账工具**：既有子账本硬编码双人 `{"partner", "me"}`，无法管理多位成员，也无法手动记录费用支出、股票分红、返佣收入及人员往来并与同期交易已实现盈亏汇总综合净收益。
4. **前端组件复用不足与顶部空间浪费**：各业务页长期手写私有筛选条、卡片与表格，易导致顶部多行折行、常驻说明文字堆砌。

---

## 2. 决策驱动因素与硬约束（Decision Drivers）

- **安全与资金红线**：严禁触碰 `trading/submit.py` 及任何报单/改撤链路；所有新增写接口无条件启用 `guard_panel_write(..., strict_csrf=True)` 并记入 `panel_audit`；CSV 全列经 `safe_csv_cell` 防公式注入。
- **商业软件四大 UI 铁律**：
  1. 组件库优先：业务页必须 100% 从 `window.DeskUI` 选用组件，缺失时先扩展组件库；
  2. 零常驻帮助文案：业务单据、表头与表单内严禁常驻教程提示语与举例式长 `placeholder`；
  3. 悬停帮助提示：口径解释、时段范围与操作提示统一收敛至 `data-tip`（`#tipx`）鼠标悬停气泡或 `#help` 说明页；
  4. 顶部高密度限高：页面顶部（统计 + 筛选）严控在 `≤ 2` 紧凑行内，低频自定义日期/钟点按需展开。
- **既有契约兼容**：保留 `/api/reports/subbook` 原有 `round_trips` / `fills` / CSV 表头及 `ledger.js < 1230` 行、`desk.js < 1500` 行、`test_nav_more.py` 旧版 `TOP`/`MORE` 与 `test_order_pages.py` 禁用 `data-nav="fills"` 门禁 100% 通过。

---

## 3. 备选方案对比（Considered Options）

| 方案 | 核心思路 | 优点 | 缺点与风险 | 结论 |
|---|---|---|---|---|
| **方案 A（入选）** | 先建 `desk-ui.css` + `desk-ui.js` 组件库，物理拆分为 `#trades`（极简挂单历史）、`#returns`（盈亏与最佳时间）、`#bookkeeping`（独立多人记账）三页，独立建表 `bookkeeping_people` / `bookkeeping_entries` | 三页职责完全 MECE；零污染既有双人子账本测试；`ledger.js` 与 `desk.js` 保持轻量；组件库可供后续所有页面复用 | 新增 4 个前端静态文件与 2 个后端模块，需纳入索引与门禁 | **采纳** |
| **方案 B（否决）** | 将手动记账、多人卡片、最佳时间与逐笔成交全部塞入 `#returns` 报告页，并改造 `trader.config` 为多人 JSON | 入口少 | 界面臃肿、券商真账与手动记账混杂、高风险破坏双人子账本旧单测 | 否决 |

---

## 4. 最终决策与理由（Decision Outcome）

1. **公共组件库 `window.DeskUI`（`desk-ui.css` + `desk-ui.js`）**：100% 继承 `desk-tokens.css` 变量（零重声明 `--c-*`/`--fs-*`/`--fw-*`/`--lb-*`），提供 `topPanel`（硬控 `≤ 2` 行）、`inlineStats`、`segmented`、`dateQuick`（`当天/本月/本季度/全部/自定义`）、`sessionPicker`（紧凑时段下拉 + 按需展开 `HH:MM`）、`select`/`input`/`button`、`expandableTable`、`barList`。
2. **极简交易历史（`#trades` · `data-nav="trades"`）**：仅展示 8 列（`标的` [同挂单收起可展开]、`方向`、`数量`、`时间` [仅美东 ET]、`成交价`、`成交额`、`费用`、`交易人`），顶部展示按挂单计的 `笔数`、`数量`、`成交额`、`费用` 与 `默认交易人` 设置，彻底剥离盈亏列。
3. **盈亏与美东最佳时间（`#returns` · `ledger-time.js` + `trade_time_analytics.py`）**：严格按 `(account, contract_key)` 全历史配对，`role=split` 严取 `close_qty`，排除无精确时刻与非美股样本并在 `meta` 披露，按 `us_session` 兼容 23×5 周日夜盘归周一与半日市 `13:00 ET` 早收盘；盈利与亏损分开列示并支持一键跳 `#trades`。
4. **独立多人记账（`#bookkeeping` · `bookkeeping.py` + `routes_bookkeeping.py` + `bookkeeping.js`）**：独立表 `bookkeeping_people`（软停用归档，并与 `#trades` 交易人名单互通）与 `bookkeeping_entries`（`expense / dividend / income / payout`，`payout` 单列不重复扣减综合净收益），单向只读汇总同期交易已实现盈亏。

---

## 5. 影响、后果与风险缓解（Consequences）

- **正向收益**：首屏有效数据面积大幅增加，同挂单碎单收起后可读性显著提升，多人记账与交易历史彻底解耦且数据可审计。
- **引入代价**：新增 `bookkeeping_people`、`bookkeeping_entries` 两张 SQLite 表及 `desk-ui.*`、`trades-history.js`、`ledger-time.js`、`bookkeeping.js` 静态资产。
- **缓解措施**：`db.py` 同时写入 `SCHEMA` 与 `_migrate` 保障旧库平滑升级；所有新静态文件纳入 `node --check`、结构门禁与 `?v={{ asset_v() }}` 防缓存。

---

## 6. 跨模型 / 异构评审结论

编码前并发运行了 Claude（`claude -p --permission-mode plan`）与 Codex（`codex exec -s read-only --ephemeral`）只读方案双审，已全量闭环 8 项盲区：`(account, contract_key)` 隔离配对、`role=split` 平仓量与保本平仓判定、跨时段分批开仓首笔真实 UTC 归桶、Flex 仅日期回退与非美股排除、多人软停用防漂移、结算不重复扣减损益、严格 CSRF + `DELETE require_json=False`、`ledger.js < 1230` 棘轮与单文件 Node VM 兼容。

---

## 7. 可证伪的验证门禁（Verification & Gates）

- [x] `test_adr0019_trades_time_and_bookkeeping.py` 全绿（覆盖挂单折叠、时间快筛、美东时段/半日市/夏令时/周日夜盘、多账户隔离、反手拆分、多人记账 CRUD、严格 CSRF 403、CSV 防注入与四大 UI 原则门禁）。
- [x] `node --check` 全量通过、`python3 scripts/code_index.py sync --check` 零漂移、全仓 `pytest` 0 失败。
- [x] 本地沙盒引擎 + 右侧浏览器子代理三页真实 E2E 核验通过。

---

## 8. 重开条件（Reopen Triggers）

1. 若未来引入多币种资金池独立账本（如港币/美元独立现金账户而非统一折算基准币），须新开 ADR 扩展 `bookkeeping_entries` 账户维度。
2. 若未来将 `DeskUI` 推广重构至持仓/选股/订单旧工作台，可按需新建后续 ADR 规划渐进迁移。

---

## 9. 关联文档与代码指针

- 关键后端文件：`restart/engine/src/ibkr_engine/db.py`、`trade_time_analytics.py`、`bookkeeping.py`、`web/routes_bookkeeping.py`
- 关键前端文件：`restart/engine/src/ibkr_engine/web/static/desk-ui.css`、`desk-ui.js`、`trades-history.js`、`ledger-time.js`、`bookkeeping.js`
- 关联测试文件：`restart/engine/tests/test_adr0019_trades_time_and_bookkeeping.py`
