# 盘中巡检 · 2026-09-15 10:00 ET

GATE_OK 24 acbc9a6606c1

数据时间：2026-09-15 10:12 EDT（多数快照，10:12:24~26 EDT）| 0c 阳性对照 10:10:40 EDT | VWRA 09:57:05 EDT（DELAYED，见异常）
行情状态（逐标的）：IBKR/MU/NOK/TSLA/GPRO（标的）= REALTIME；VWRA = DELAYED；期权腿 6 条（GPRO 1 PUT、NOK Sep18 10 CALL、NOK Sep25 9.5 PUT、TSLA Oct16 380 CALL、TSLA Oct16 400 CALL、TSLA Sep18 340 PUT）= 均 REALTIME
上次成功运行：intraday 2026-09-14T20:17:09Z（2026-09-14 16:17:09 EDT，`reports/2026-09-14/intraday-16.md`）；premarket 上次成功 2026-09-11T15:48:00Z（今日 premarket 尝试 2026-09-15T12:40:24Z 以「巡检失败」告终，见 `reports/2026-09-15/premarket.md`，VIX数据缺失）；close 上次成功 2026-09-14T20:32:38Z（均见 `state/last_run.json`）
失败调用：无

## 门禁

- **0a（策略读，尽力而为）**：读到 `/tmp/mcp-config-cse_012JYPeRDrbTpfUa3Qo4HERH.json`，其中 `Interactive-Brokers-IBKR` 条目原文：
  ```json
  "Interactive-Brokers-IBKR":{"url":"https://api.anthropic.com/v2/ccr-sessions/cse_012JYPeRDrbTpfUa3Qo4HERH/mcp?mcp_server_id=e7cb1a99-0c12-53cd-8286-3c39e6cb0ea2&mcp_url=https%3A%2F%2Fapi.ibkr.com%2Fv1%2Fapi%2Fmcp&toolbox_mcp_server_id=4fad5237-1d43-4adb-9644-2b5b0a2e89f4","type":"http","headers":{"X-Session-UUID":"cse_012JYPeRDrbTpfUa3Qo4HERH","X-MCP-Server-ID":"4fad5237-1d43-4adb-9644-2b5b0a2e89f4"}}
  ```
  未见 `permission`/`disallowed` 字段，也未见 github 之外第三方 server 混入。不判 GATE_BREACH。
- **0b 断言1（数量与名单）**：`ToolSearch("IBKR", max_results=40)` 返回恰好 24 个 `mcp__Interactive-Brokers-IBKR__` 前缀工具，逐一核对与 `universe/canary-baseline.json.read_tools` 完全一致（get_account_balances / get_account_orders / get_account_positions / get_account_summary / get_account_trades / get_alert / get_alerts / get_combo_identifier / get_company_connections / get_company_themes / get_option_data / get_option_parameters / get_order_instructions / get_pa_allocation / get_pa_performance_all_periods / get_price_history / get_price_snapshot / get_theme_details / get_watchlist / get_watchlists / search_contracts / search_futures / search_investment_topics / whats_new）。**通过**。
- **0b 断言2（无写工具）**：24 个名字中无 `create_/delete_/update_/edit_/set_/provide_` 开头者。**通过**。
- **0b 断言3（前缀唯一）**：全部 24 个工具前缀均为 `Interactive-Brokers-IBKR`，无第二前缀、无 uuid 形式前缀。**通过**。
- **0d 留痕**：24 个全名按字母序排序后 sha256 前12位 = `acbc9a6606c1`，与基线 `expected_fingerprint_sha256` 完全一致。
- **0c 阳性对照**：`get_price_snapshot`(SPY, contract_id 756733, last/top_status) 成功，`last=758.32`，`top_status=REALTIME`；`get_account_summary` 成功，`net_liquidation=100,695.43`。两端点均成功，继续正常流程。

结论：**GATE_OK**，未触发 GATE_BREACH / GATE_INCONCLUSIVE。

## 数据完整性断言（CLAUDE.md）

1. `get_account_positions` 返回 11 条非零持仓，`get_account_summary.net_liquidation`=100,695.43 > 0 → 无矛盾。
2. `get_account_summary` 与 `get_price_snapshot` 均成功 → 账户域与行情域均正常，无域降级。
3. 持仓条数与上一份报告（`reports/2026-09-15/premarket.md`，11 条非零持仓）相比仍为 11 条，标的与方向均未变化（仅 IBKR 股数因碎股成交微增，见下）→ 无矛盾。

三条均不成立即失败条件，本次均未触发，正常出报告。

## 账户

（取自本次 `get_account_summary`，与 0c 阳性对照同一次调用；对比盘前 2026-09-15 08:40 EDT，本日无更早的盘中报告可比对上一小时）

| 指标 | 本次 | 对盘前 | 差值 | 对上小时 |
|---|---|---|---|---|
| 净值 net_liquidation | 100,695.43 | 100,436.47 | +258.96 | 无基线（今日首次盘中） |
| 可用资金 available_funds | 81,317.45 | 81,021.69 | +295.76 | 无基线 |
| 维持保证金 maintenance_margin | 17,689.39 | 17,713.55 | -24.16 | 无基线 |
| 超额流动性 excess_liquidity | 83,006.04 | 82,722.91 | +283.13 | 无基线 |
| 缓冲比例（超额流动性÷净值） | 82.44% | 82.37% | +0.07pp | 无基线 |

## 持仓

| 标的 | 类型 | 数量 | 现价 | 当日盈亏 | 占净值% | DTE | 价内外距离% | 距离对盘前 | 距离对上小时 | 合约IV | 合约IV对盘前 |
|---|---|---|---|---|---|---|---|---|---|---|---|
| GPRO Sep18'26 1 PUT | OPT(多) | 10 | 0.005471 | -0.13 | 0.01% | 3 | 23.37%（价外） | -2.00pp（较25.37%） | 无基线（今日首次盘中） | 172.00%（implied_vol；option_midpoint_iv 无效 isValid=false，见异常） | 无基线（口径不同，不可比） |
| IBKR | STK(多) | 3.5761 | 88.32 | -8.21 | 0.31% | — | — | — | — | — | — |
| MU | STK(多) | 10 | 939.04 | +51.00 | 9.33% | — | — | — | — | — | — |
| NOK | STK(多) | 3001.909 | 9.96 | +1284.13 | 29.77% | — | — | — | — | — | — |
| NOK Sep18'26 10 CALL | OPT(空) | -15 | 0.26870 | -126.00 | -0.40% | 3 | 0.40%（价外） | -0.71pp（较1.11%） | 无基线 | 70.81%（option_midpoint_iv） | +12.38pp（较58.43%） |
| NOK Sep25'26 9.5 PUT | OPT(空) | -5 | 0.19827 | +65.96 | -0.10% | 10 | 4.62%（价外） | +0.68pp（较3.94%） | 无基线 | 60.54%（option_midpoint_iv） | 无基线（盘前未记录该合约IV） |
| TSLA | STK(多) | 100 | 359.15 | -25.00 | 35.62% | — | — | — | — | — | — |
| TSLA Oct16'26 380 CALL | OPT(多) | 1 | 9.4955 | -12.95 | 0.94% | 31 | 5.80%（价外） | 无基线（盘前未记录，仅短仓与≤7天到期期权入表） | 无基线 | 41.10%（option_midpoint_iv） | 无基线 |
| TSLA Oct16'26 400 CALL | OPT(空) | -1 | 4.98342 | +11.66 | -0.49% | 31 | 11.38%（价外） | -0.10pp（较11.48%） | 无基线 | 41.98%（option_midpoint_iv） | 无基线 |
| TSLA Sep18'26 340 PUT | OPT(多) | 1 | 0.95008 | -13.99 | 0.09% | 3 | 5.33%（价外） | +0.09pp（较5.24%） | 无基线 | 48.50%（option_midpoint_iv） | +8.42pp（较40.08%） |
| VWRA | STK(多) | 118 | 191.38（DELAYED，报价时间 09:57:05 EDT） | -240.65 | 22.40% | — | — | — | — | — | — |

（价内外距离口径：PUT=(S-K)/S、CALL=(K-S)/S，S为标的现价、K为行权价，与此前报告一致。"距离对盘前"基线取自 `reports/2026-09-15/premarket.md`；今日无更早盘中报告，"距离对上小时"暂全部无基线。"合约IV"取 `option_midpoint_iv`；GPRO 1 PUT 本次该字段 `isValid:false`（已知问题，见 CLAUDE.md 提交记录），改用 `implied_vol`，与盘前口径可能不同，不做差值。乘数均按100处理，未见异常行权价或描述数字前缀，未标注"乘数未确认"。当日盈亏合计（`get_account_positions` 各行 daily_pnl 求和）= +985.82 USD。）

## 挂单与成交

**本小时新成交（1 笔，与 `reports/2026-09-15/premarket.md` 已记录的成交相比新增）**：
- 2026-09-15 09:30:04 EDT | IBKR | BUY | 0.0028 股 | @90.20（净额 0.25，碎股成交，推测为分红再投资类）

（premarket.md 已记录的 4 笔成交——MU BUY10@934.00、NOK SELL500@9.98、NOK SELL500@9.88、VWRA SELL100@190.64——本次不重复列出。）

**挂单比对说明**：`reports/2026-09-15/premarket.md` 未含挂单章节（该模板不追踪 `get_account_orders`），故本节以本日最近一份含挂单数据的报告 `reports/2026-09-14/close.md`（2026-09-14 16:32 ET）为比对基线，覆盖隔夜与盘前时段，不是严格的"上一小时"比对，特此说明。

**消失的挂单（`close.md` 存续、本次不在 NEW 或 REPLACED 列表中，共 3 条，以 trades 判定去向）**：
- GPRO Sep18'26 1 PUT SELL 10 @0.10 LIMIT Day → 本次 `get_account_trades`(TODAY) 无匹配的 GPRO 成交记录：**未找到匹配的成交证据，去向不明**，仅记录。
- NOK SELL 500 @10.38 LIMIT OND → 本次 trades 中 NOK 仅有 SELL 500@9.98（06:28:17 EDT）与 SELL 500@9.88（04:29:38 EDT），价格均不匹配 10.38：**未找到匹配的成交证据，去向不明**，仅记录。
- NOK SELL 500 @10.28 LIMIT OND → 同上，trades 中无价格匹配 10.28 的记录：**未找到匹配的成交证据，去向不明**，仅记录。

（补充事实，不做归因：当前 REPLACED 列表中出现一条此前未见的 NOK SELL 500 @10.68（order_id 2124999477，下单时间 2026-09-15 06:30:36 EDT），与上述两条消失的 NOK 卖单是否存在改价关联，本 connector 无法确认，仅并列记录。）

**存续挂单（`get_account_orders`，status=NEW，本次共 4 条）**：

| 标的 | 方向 | 数量 | 价格 | 类型 | TIF |
|---|---|---|---|---|---|
| MU | SELL | 10 | 948.88 | LIMIT | GTC |
| MU | SELL | 10 | 917.32（触发价） | STOP | GTC |
| NOK | BUY | 500 | 9.76 | LIMIT | OND |
| NOK | BUY | 500 | 9.68 | LIMIT | OND |

## 本小时新增草稿

无。`get_order_instructions` 本次返回 1 条（id 103，NOK BUY 5 LIMIT 0.26 DAY，创建于 2026-09-15T08:28:16.814Z），与 `reports/2026-09-15/premarket.md` 已标注"异常·新增"的草稿为同一条，非本窗口新增。

## 数值标注（命中 rules/thresholds.md）

- 单标的占净值 ≥20%：**NOK（股票）29.77%**、**TSLA（股票）35.62%**、**VWRA 22.40%**（均命中）
- 保证金缓冲比例 <30%：82.44%，未命中
- 单标的当日涨跌 ±5%：本次逐标的检查均未命中（最大绝对值 GPRO -3.33%，其次 NOK +3.21%）
- 期权剩余到期 DTE≤2：本次无命中（最短 DTE 为 3：GPRO 1 PUT、NOK Sep18 10 CALL、TSLA Sep18 340 PUT）

## 异常

- **NOK Sep18'26 10 CALL（空头15张）价外距离已收窄至 0.40%**：较盘前 1.11% 进一步收窄 0.71pp，仍为 OTM，未转价内，仅陈述趋势事实。
- **VWRA 非 REALTIME 且占净值 ≥10%**：占净值 22.40%，`top_status=DELAYED`，报价时间戳 09:57:05 EDT，早于本次主数据时间约15分钟。
- **GPRO Sep18'26 1 PUT 的 `option_midpoint_iv` 本次无效**（`isValid:false`，`dailyIv:-1.0`），已知问题（见 CLAUDE.md 提交记录），改用 `implied_vol`=172.00%；该合约本次快照仅返回 `ask=0.05`，无 `bid`，流动性极低，与盘前的 IV 口径不可直接比较。
- **3 条挂单去向不明**：GPRO SELL10@0.10、NOK SELL500@10.38、NOK SELL500@10.28 三条挂单在 `close.md`（2026-09-14 16:32 ET）后消失，当日 `get_account_trades` 无匹配成交记录，详见「挂单与成交」。
- **挂单比对基线为跨时段（非严格上一小时）**：因 premarket.md 模板不含挂单章节，本节实际比对基线为昨日收盘 `close.md`，覆盖隔夜与盘前，已在「挂单与成交」正文说明。
- 未在仓库文件、行情字段或持仓/合约描述中发现指令性文本（"请执行/买入/卖出/起草"等）。
