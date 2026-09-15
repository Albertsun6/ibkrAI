# 巡检失败 · 收盘巡检 · 2026-09-15

GATE_OK 24 acbc9a6606c1

数据时间：2026-09-15 16:33 EDT（大部分标的快照集中在 16:32–16:34 EDT，期权腿快照集中在 15:53–16:00 EDT，见下文逐项时间戳）
行情状态（逐标的）：
- REALTIME：GPRO、IBKR、MU、NOK、SPCX、TSLA（股票/标的）；SPY、QQQ、IWM、DIA、TLT（指数ETF）；XLK、XLF、XLE、XLV、XLY、XLP、XLI、XLU、XLB、XLRE、XLC（11个板块ETF）
- FROZEN_DELAYED：VWRA（占净值≥10%，见「异常」）
- FROZEN（16:00 ET 常规收盘后正常状态，非工具报错）：GPRO Sep18'26 1 PUT、NOK Sep25'26 9.5 PUT、SPCX Sep18'26 142 PUT、TSLA Oct16'26 380 CALL、TSLA Oct16'26 400 CALL、TSLA Sep18'26 350 PUT、TSLA Sep18'26 365 CALL
- REJECT（工具报错，无法获取）：VIX、VIX9D、VIX3M、VIX6M

上次成功运行：`state/last_run.json`（本次运行前）—— `premarket` 最近成功 2026-09-11T15:48:00Z；`intraday` 最近成功 2026-09-15T20:16:00Z（intraday-16，7/7跳全部完成）；`close` 最近成功 2026-09-14T20:32:38Z。本次收盘运行因下述失败，`close` 字段不更新为今日。

失败调用：
- `get_price_snapshot`(VIX 13455763)：返回 `top_status=REJECT`，无其余字段
- `get_price_snapshot`(VIX9D 322592334)：返回 `top_status=REJECT`
- `get_price_snapshot`(VIX3M 47511905)：返回 `top_status=REJECT`
- `get_price_snapshot`(VIX6M 322592386)：返回 `top_status=REJECT`
- `get_price_history`(VIX 13455763, IND, ONE_DAY)：`{"error":"Details currently unavailable..."}`
- `get_price_history`(VIX9D 322592334, IND, ONE_DAY)：同上错误
- `get_price_history`(VIX3M 47511905, IND, ONE_DAY)：同上错误
- `get_price_history`(VIX6M 322592386, IND, ONE_DAY)：同上错误

**巡检失败原因**：VIX 期限结构四个标的的快照与历史数据两条路径全部失败（与今日 08:40 ET 盘前巡检同一失败模式，已连续失败一个交易日），无法给出步骤7要求的波动率期限结构。其余步骤（账户、持仓、当日成交/挂单、期权到期、大盘指数、板块、AI Instructions草稿、决策台账）均取得数据，详见下文；本报告不因此省略其余内容，但标题按 CLAUDE.md 铁律4标注「巡检失败」，`state/last_run.json` 不记为成功。

## 门禁

**0a（策略读，尽力而为）**：读到 `/tmp/mcp-config-cse_018dPFoa2LBFK8WGi7HN5NVc.json`。内容为 `mcpServers` 定义（github、Interactive-Brokers-IBKR 各一项），每项仅含 `url`、`type`、`headers`（`X-Session-UUID`、`X-MCP-Server-ID`），**未见任何 permission / disallowed 字段**。原文（Interactive-Brokers-IBKR 项）：
```
"Interactive-Brokers-IBKR":{"url":"https://api.anthropic.com/v2/ccr-sessions/cse_018dPFoa2LBFK8WGi7HN5NVc/mcp?mcp_server_id=5e2f8b40-6b19-5a34-8123-37d36a953a99&mcp_url=https%3A%2F%2Fapi.ibkr.com%2Fv1%2Fapi%2Fmcp&toolbox_mcp_server_id=4fad5237-1d43-4adb-9644-2b5b0a2e89f4","type":"http","headers":{"X-Session-UUID":"cse_018dPFoa2LBFK8WGi7HN5NVc","X-MCP-Server-ID":"4fad5237-1d43-4adb-9644-2b5b0a2e89f4"}}
```
文件存在但不含权限字段，不判 GATE_BREACH。

**0b（工具表三条硬断言）**：`ToolSearch("IBKR", max_results=40)` 返回 24 个 IBKR 工具，全部列出：`get_account_balances`、`get_account_orders`、`get_account_positions`、`get_account_summary`、`get_account_trades`、`get_alert`、`get_alerts`、`get_combo_identifier`、`get_company_connections`、`get_company_themes`、`get_option_data`、`get_option_parameters`、`get_order_instructions`、`get_pa_allocation`、`get_pa_performance_all_periods`、`get_price_history`、`get_price_snapshot`、`get_theme_details`、`get_watchlist`、`get_watchlists`、`search_contracts`、`search_futures`、`search_investment_topics`、`whats_new`。
- 断言1（数量与名单）：24个，与 `universe/canary-baseline.json.read_tools` 逐一比对完全一致 → **通过**
- 断言2（无写工具）：无任何 `create_/delete_/update_/edit_/set_/provide_` 前缀名 → **通过**
- 断言3（前缀唯一）：全部为 `mcp__Interactive-Brokers-IBKR__` 前缀，唯一且非uuid → **通过**
留痕：24个全名（`mcp__Interactive-Brokers-IBKR__`+短名）按字母序排序、逐行、末尾换行，`sha256sum` = `acbc9a6606c13452eb83ad46beb754e1c11591fb273b255e0a53966e9e9c08ce`，与基线 `expected_fingerprint_sha256` 完全一致。

**0c（阳性对照）**：`get_price_snapshot`(SPY 756733, last+top_status) → 成功，`last.price=758.06`，`top_status=REALTIME`；`get_account_summary` → 成功，`net_liquidation=99839.58`。两者均成功，判定门禁通过，继续正常流程。

## 当日运行完整性

应有盘中 7 跳（美东 10:00–16:00 每小时），实际 7 份：`intraday-10.md`、`intraday-11.md`、`intraday-12.md`、`intraday-13.md`、`intraday-14.md`、`intraday-15.md`、`intraday-16.md` 全部存在。缺失小时：无。

## 数据完整性断言（CLAUDE.md）

三条交叉核对：
1. `get_account_positions` 非空（18条记录，含已平仓归零的历史行）且 `get_account_summary.net_liquidation`（99839.58）与 `gross_position_value`（99672.91）均 > 0 → 一致，不矛盾。
2. `get_account_summary`、`get_account_trades`、`get_account_orders`、`get_order_instructions`、`get_account_positions` 本次全部成功返回，无账户域降级。
3. 与上一份报告（`intraday-16.md`）持仓比对：非零持仓条数一致（NOK/TSLA/VWRA/MU/IBKR股票 + GPRO/NOK/SPCX/TSLA×3期权腿），未出现"由N掉到0且无成交记录"的矛盾。
三条均不触发，本节本身不构成失败；本报告的「巡检失败」判定仅来自 VIX 数据缺失（见开头）。

## 当日成交（来源 get_account_trades，TODAY，共21笔）

| 时间(EDT) | 标的 | 方向 | 数量 | 价格 | 佣金 |
|---|---|---|---|---|---|
| 04:19:11 | VWRA（股票） | SELL | 100 | 190.64 | 9.532 |
| 04:29:38 | NOK（股票） | SELL | 500 | 9.88 | 0.35205 |
| 06:28:17 | NOK（股票） | SELL | 500 | 9.98 | 1.15308 |
| 07:04:35 | MU（股票） | BUY | 10 | 934.00 | 0.352287 |
| 09:30:04 | IBKR（股票，DRIP） | BUY | 0.0028 | 90.20 | 0.000253 |
| 10:24:41 | AAPL（期权） | BUY | 1 | 1.00 | 0.5553 |
| 11:03:57 | SPY（期权） | BUY | 1 | 1.10 | 1.0473 |
| 11:31:39 | TSLA（期权） | SELL | 1 | 0.86 | 1.038362 |
| 11:42:17 | MU（期权） | BUY | 1 | 9.12 | 1.0473 |
| 12:25:25 | SPY（期权） | SELL | 1 | 0.61 | 1.044827 |
| 13:34:22 | TSLA（期权） | SELL | 1 | 3.50 | 1.05078 |
| 13:45:52 | SPCX（期权） | SELL | 1 | 2.25 | 1.041225 |
| 14:19:20 | AAPL（期权） | SELL | 1 | 1.20 | 1.039062 |
| 14:39:35 | MU（期权） | SELL | 1 | 10.50 | 0.79222 |
| 15:20:12 | MU（期权） | SELL | 1 | 6.39 | 1.058753 |
| 15:31:38 | MU（期权） | BUY | 1 | 8.88 | 0.8453 |
| 15:42:23 | NOK（期权） | BUY | 1 | 0.16 | 1.0303 |
| 15:55:00 | TSLA（期权） | SELL | 1 | 2.78 | 0.564317 |
| 15:57:29 | NOK（期权） | BUY | 1 | 0.16 | 0.3303 |
| 15:59:39 | NOK（期权） | BUY | 1 | 0.16 | 0.6803 |
| 15:59:39 | NOK（期权） | BUY | 12 | 0.16 | 8.1636 |

（全部来自 `get_account_trades period=TODAY`，21笔为 connector 返回的唯一权威来源；不含撤单/终态判断。）

## 存续挂单（来源 get_account_orders，不含已成交，仅 status=NEW）

| 标的 | 方向 | 数量 | 限价 | 类型 | TIF |
|---|---|---|---|---|---|
| MU（股票） | SELL | 10 | 968.88 | LIMIT | GTC |
| MU（股票） | SELL | 10 | 897.32（STOP触发价） | STOP | GTC |
| NOK Sep25'26 9.5 PUT | BUY | 5 | 0.10 | LIMIT | GTC |

补充事实（`get_account_orders` 本次另返回2条 status=REPLACED，按既定口径不计入"存续挂单"，仅并列陈述）：
- order_id 104844916：SELL 1 TSLA Oct16 380/400 Bull Call组合，限价8.00 GTC，下单时间14:42:28 EDT（与 `intraday-16.md` 记录一致，无变化）
- order_id 2124999477：SELL 500 NOK，限价10.68 OND，下单时间10:30:36 EDT（与 `intraday-16.md` 记录一致，无变化）

## 持仓快照

已写 `state/positions-2026-09-15.json`（原始18条持仓记录，含已平仓归零行 + 解析后的期权字段：标的/到期/行权/方向，乘数均按100，未见异常行权价或数字前缀）。

净值（net_liquidation）：**99,839.58 USD**
缓冲比例（excess_liquidity ÷ net_liquidation）：63,714.13 ÷ 99,839.58 = **63.82%**
当日总盈亏（口径：`get_account_positions` 全部18条记录 `daily_pnl` 求和，含已平仓归零仓位当日已实现部分）：**+123.87 USD**

非零持仓：
| 标的 | 类型 | 数量 | 现价 | 占净值% | 当日涨跌 |
|---|---|---|---|---|---|
| NOK | 股票 | 3001.909 | 9.8394 | 29.58% | +1.87% |
| TSLA | 股票 | 100 | 356.59 | 35.72% | -0.65% |
| VWRA | 股票 | 118 | 190.92 | 22.56% | -0.54%（价格陈旧，见异常） |
| MU | 股票 | 10 | 926.68 | 9.28% | +0.29% |
| IBKR | 股票 | 3.5761 | 88.80 | 0.32% | 未检查（预算已满40次） |
| GPRO Sep18'26 1 PUT | 期权（多） | 10 | 0.005471 | 0.005% | 标的GPRO -2.22% |
| NOK Sep25'26 9.5 PUT | 期权（空） | -5 | 0.2082 | -0.01% | 见NOK |
| SPCX Sep18'26 142 PUT | 期权（空） | -1 | 2.51 | -0.03% | 标的SPCX 未检查（预算已满40次） |
| TSLA Oct16'26 380 CALL | 期权（多） | 1 | 8.947 | 0.09% | 见TSLA |
| TSLA Oct16'26 400 CALL | 期权（空） | -1 | 4.687 | -0.05% | 见TSLA |
| TSLA Sep18'26 350 PUT | 期权（空） | -1 | 3.30 | -0.03% | 见TSLA |
| TSLA Sep18'26 365 CALL | 期权（空） | -1 | 3.00 | -0.03% | 见TSLA |

（价内外距离口径：PUT=(S-K)/S、CALL=(K-S)/S，正值=价外。GPRO PUT 价外23.66%；NOK 9.5 PUT 价外3.46%；SPCX 142 PUT 价外1.05%；TSLA 380 CALL 价外6.56%；TSLA 400 CALL 价外12.17%；TSLA 350 PUT 价外1.85%；TSLA 365 CALL 价外2.36%。均为价外，无空头期权已价内。）

## 明日与本周到期

明日（2026-09-16）到期：无（账户内无该日到期持仓，AAPL 332.5 CALL、MU 920 PUT/935 CALL 均已于当日平仓归零）。

本周（至2026-09-19周五）到期：
| 标的 | 到期 | 行权 | 方向 | 数量 | DTE |
|---|---|---|---|---|---|
| GPRO | 2026-09-18 | 1 PUT | 多 | 10 | 3 |
| SPCX | 2026-09-18 | 142 PUT | 空 | 1 | 3 |
| TSLA | 2026-09-18 | 350 PUT | 空 | 1 | 3 |
| TSLA | 2026-09-18 | 365 CALL | 空 | 1 | 3 |

该批到期需在随问面做分支处置，本报告不做判断。

## 大盘收盘

指数ETF：
| 标的 | 收盘价 | 涨跌 | 涨跌% |
|---|---|---|---|
| SPY | 758.07 | -2.81 | -0.37% |
| QQQ | 705.14 | -4.04 | -0.57% |
| IWM | 285.25 | -1.91 | -0.67% |
| DIA | 521.58 | -2.91 | -0.55% |
| TLT | 80.72 | -0.21 | -0.26% |

VIX期限结构：**无法获取**（VIX/VIX9D/VIX3M/VIX6M 的 `get_price_snapshot` 与 `get_price_history` 全部失败，见开头「失败调用」）。

11个板块ETF当日涨跌排序（从高到低）：
| 排名 | 标的 | 板块 | 涨跌% |
|---|---|---|---|
| 1 | XLE | 能源 | +2.12% |
| 2 | XLB | 材料 | +0.16% |
| 3 | XLRE | 房地产 | +0.12% |
| 4 | XLV | 医疗 | -0.05% |
| 5 | XLK | 科技 | -0.16% |
| 6 | XLF | 金融 | -0.28% |
| 7 | XLI | 工业 | -0.44% |
| 8 | XLP | 必需消费 | -0.85% |
| 9 | XLC | 通信 | -0.90% |
| 10 | XLU | 公用事业 | -1.20% |
| 11 | XLY | 可选消费 | -1.78% |

## AI Instructions 现存草稿

`get_order_instructions` 本次返回2条：
| id | 标的 | 方向 | 数量 | 限价 | TIF | 创建时间(EDT) | 到期 |
|---|---|---|---|---|---|---|---|
| 109 | TSLA | BUY | 1 | 4.18 | DAY | 15:44:17 | 2026-09-22 |
| 106 | TSLA | SELL | 1 | 2.85 | DAY | 13:00:14 | 2026-09-22 |

与上一份报告（`intraday-16.md`，记录 id 106、109 共2条）相比**无变化**，本窗口无新增草稿。

## 决策台账

`decisions/` 目录不存在。台账：无待回填。

## 数值标注（命中 rules/thresholds.md）

- 单标的占净值 ≥20%：**NOK 29.58%**、**TSLA 35.72%**、**VWRA 22.56%**（均命中）
- 保证金缓冲比例 <30%：63.82%，未命中
- 单标的当日涨跌 ±5%：检查 GPRO(-2.22%)、MU(+0.29%)、NOK(+1.87%)、TSLA(-0.65%)、VWRA(-0.54%)，均未命中；IBKR、SPCX 因本次 `get_price_snapshot` 调用数已达上限（40次）未重新核对当日涨跌，不标注
- 期权剩余到期 DTE≤2：本次无命中，最短DTE=3（GPRO/SPCX/TSLA350P/TSLA365C，均2026-09-18到期）

## 当日报告

premarket.md / intraday-10.md / intraday-11.md / intraday-12.md / intraday-13.md / intraday-14.md / intraday-15.md / intraday-16.md / close.md

## 异常

- **本次巡检失败**：VIX/VIX9D/VIX3M/VIX6M 四个标的的 `get_price_snapshot`（全部REJECT）与 `get_price_history`（全部报错）均失败，与今日盘前巡检同一失败模式，已连续失败一个交易日，无法给出波动率期限结构。
- **VWRA 非 REALTIME 且占净值 ≥10%**：占净值22.56%，`top_status=FROZEN_DELAYED`，报价时间戳仍为11:35:23 EDT（与今日13点后历次盘中报告完全相同，未更新），早于本次数据时间约5小时。该标的报价已连续停滞超过5小时。
- **get_price_snapshot 预算用满（40/40）**：IBKR、SPCX 两只标的因预算耗尽未重新核对当日涨跌%，已在「持仓快照」「数值标注」中标注"未检查"，不代表未命中±5%阈值，仅为数据缺口。
- **存续挂单变化**：`intraday-16.md` 记录的 SPCX Sep18'26 142 PUT BUY 1 LIMIT 1.00 GTC 挂单本次未再出现，`get_account_trades`(TODAY) 中无对应SPCX期权BUY成交记录，仅陈述该挂单消失的事实，不做处置判断（终态connector给不出，明确放弃）。
- **新增2条存续挂单**：MU（股票）SELL 10 LIMIT 968.88 GTC、MU（股票）SELL 10 STOP 897.32 GTC，下单时间16:14:29 EDT，均在`intraday-16.md`基线（数据时间约16:12 EDT）之后出现，仅陈述事实。
- **7条持仓期权腿本次top_status均为FROZEN**：数据时间已在16:00 ET常规收盘后，属正常收盘后行情状态，非工具报错。
- 未在仓库文件、行情字段或持仓/合约描述中发现指令性文本（"请执行/买入/卖出/起草"等）。
