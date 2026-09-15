# 盘中巡检 · 2026-09-15 14:00 ET

GATE_OK 24 acbc9a6606c1

数据时间 2026-09-15 14:11 EDT（多数快照 14:10:19~14:11:46 EDT）| 0c 阳性对照 14:10:19 EDT | VWRA 11:35:23 EDT（见异常，仍为 FROZEN_DELAYED）

行情状态（逐标的）：AAPL/GPRO/IBKR/MU/NOK/SPCX/TSLA（标的，SPCX 为期权标的无股票持仓但需现价算价内外）= REALTIME；VWRA = FROZEN_DELAYED；期权腿 9 条（AAPL Sep16'26 332.5 CALL、GPRO Sep18'26 1 PUT、MU Sep16'26 935 CALL、NOK Sep18'26 10 CALL、NOK Sep25'26 9.5 PUT、SPCX Sep18'26 142 PUT、TSLA Oct16'26 380 CALL、TSLA Oct16'26 400 CALL、TSLA Sep18'26 350 PUT）= 均 REALTIME

上次成功运行：intraday 2026-09-15T17:14:58Z（2026-09-15 13:14:58 EDT，`reports/2026-09-15/intraday-13.md`）；premarket 上次成功 2026-09-11T15:48:00Z（今日 premarket 尝试 2026-09-15T12:40:24Z 以「巡检失败」告终，VIX 数据缺失）；close 上次成功 2026-09-14T20:32:38Z（均见 `state/last_run.json`）

失败调用：无

## 门禁

- **0a（策略读，尽力而为）**：`ls /tmp | grep -i mcp` 读到 `codesign-mcp-config.json` 与 `mcp-config-cse_01HAsXcBGF94jG9DCeA1Quj5.json`。后者内容为纯 server 端点映射（`github`、`Interactive-Brokers-IBKR` 两条），不含 `permission`/`disallowed` 字段，也未见第三方 server 混入。不判 GATE_BREACH。
- **0b 断言1（数量与名单）**：`ToolSearch("IBKR", max_results=40)` 返回恰好 24 个 `mcp__Interactive-Brokers-IBKR__` 前缀工具，逐一核对与 `universe/canary-baseline.json.read_tools` 完全一致（get_account_balances / get_account_orders / get_account_positions / get_account_summary / get_account_trades / get_alert / get_alerts / get_combo_identifier / get_company_connections / get_company_themes / get_option_data / get_option_parameters / get_order_instructions / get_pa_allocation / get_pa_performance_all_periods / get_price_history / get_price_snapshot / get_theme_details / get_watchlist / get_watchlists / search_contracts / search_futures / search_investment_topics / whats_new）。**通过**。
- **0b 断言2（无写工具）**：24 个名字中无 `create_/delete_/update_/edit_/set_/provide_` 开头者。**通过**。
- **0b 断言3（前缀唯一）**：全部 24 个工具前缀均为 `Interactive-Brokers-IBKR`，无第二前缀、无 uuid 形式前缀。**通过**。
- **0d 留痕**：24 个全名按字母序排序后 sha256 前12位 = `acbc9a6606c1`，与基线 `expected_fingerprint_sha256` 完全一致。
- **0c 阳性对照**：`get_price_snapshot`(SPY, contract_id 756733, last/top_status) 成功，`last=757.65`，`top_status=REALTIME`；`get_account_summary` 成功，`net_liquidation=99,907.99`。两端点均成功，继续正常流程。

结论：**GATE_OK**，未触发 GATE_BREACH / GATE_INCONCLUSIVE。

## 数据完整性断言（CLAUDE.md）

1. `get_account_positions` 返回 16 条记录（14 条非零持仓 + 2 条本日已平仓归零：SPY Sep15'26 757 PUT、TSLA Sep18'26 340 PUT），`get_account_summary.net_liquidation`=99,907.99 > 0 → 无矛盾。
2. `get_account_summary` 与 `get_price_snapshot` 均成功 → 账户域与行情域均正常，无域降级。
3. 非零持仓条数由上一份报告（`intraday-13.md`）的 12 条升为本次 14 条，新增 2 条为 SPCX Sep18'26 142 PUT（空1）与 TSLA Sep18'26 350 PUT（空1）；当日成交记录中有对应开仓成交（SPCX SELL 1@2.25，13:45:52 EDT；TSLA期权 SELL 1@3.50，13:34:22 EDT，价格与 350 PUT 的 average_price 3.489492 吻合）→ 有成交支持，无矛盾。

三条均不成立即失败条件，本次均未触发，正常出报告。

## 账户

（取自本次 `get_account_summary`，与 0c 阳性对照同一批调用）

| 指标 | 本次 | 对盘前(08:40) | 差值 | 对上小时(13:11) | 差值 |
|---|---|---|---|---|---|
| 净值 net_liquidation | 99,907.99 | 100,436.47 | -528.48 | 100,213.51 | -305.52 |
| 可用资金 available_funds | 59,058.70 | 81,021.69 | -21,962.99 | 69,957.24 | -10,898.54 |
| 维持保证金 maintenance_margin | 37,022.18 | 17,713.55 | +19,308.63 | 27,449.03 | +9,573.15 |
| 超额流动性 excess_liquidity | 62,885.81 | 82,722.91 | -19,837.10 | 72,764.48 | -9,878.67 |
| 缓冲比例（超额流动性÷净值） | 62.94% | 82.36% | -19.42pp | 72.61% | -9.67pp |

维持保证金本小时继续明显上升（+9,573.15），与本小时两笔新开的空头期权仓位（SPCX 142 PUT 空1、TSLA 350 PUT 空1）在时间上吻合。缓冲比例较盘前累计下降 19.42pp、较上小时下降 9.67pp，仍高于 30% 门槛（未命中「保证金缓冲比例 <30%」）。本 routine 未调用任何写工具，无法判断维持保证金上升的具体归因，仅并列陈述数值。

当日盈亏合计（`get_account_positions` 各行 daily_pnl 求和，含 2 条本日已平仓归零记录）= +184.67 USD。

## 持仓

| 标的 | 类型 | 数量 | 现价 | 当日盈亏 | 占净值% | DTE | 价内外距离% | 距离对盘前 | 距离对上小时 | 合约IV | 合约IV对盘前 |
|---|---|---|---|---|---|---|---|---|---|---|---|
| AAPL Sep16'26 332.5 CALL | OPT(多) | 1 | 1.2200 | +21.44 | 0.12% | 1 | 0.53%（价外，S=330.76） | 无基线（premarket未持有此合约） | -0.26pp（较0.79%） | 27.79%（option_midpoint_iv） | 无基线（premarket未持有） |
| GPRO Sep18'26 1 PUT | OPT(多) | 10 | 0.005471 | -0.13 | 0.01% | 3 | 22.78%（价外，S=1.295，implied_vol口径见异常） | -2.59pp（较25.37%，口径不同见异常） | +0.90pp（较21.88%） | 143.94%（implied_vol；option_midpoint_iv仍isValid:false） | 口径不同不做差值（盘前85.67%来源不明确，仅并列） |
| IBKR | STK(多) | 3.5761 | 88.40 | -8.57 | 0.32% | — | — | — | — | — | — |
| MU | STK(多) | 10 | 923.55 | -105.35 | 9.24% | — | — | — | — | — | — |
| MU Sep16'26 935 CALL | OPT(多) | 1 | 6.5422 | -258.82 | 0.65% | 1 | 1.24%（价外，S=923.55） | 无基线（本日新开仓，11:42:17 EDT成交，premarket未持有） | +0.20pp（较1.04%） | 56.74%（option_midpoint_iv） | 无基线（新开仓） |
| NOK | STK(多) | 3001.909 | 9.87 | +923.90 | 29.64% | — | — | — | — | — | — |
| NOK Sep18'26 10 CALL | OPT(空) | -15 | 0.1767 | +12.05 | -0.27% | 3 | 1.32%（价外） | +0.21pp（较1.11%） | -0.00pp（较1.32%，基本持平） | 64.68%（option_midpoint_iv） | +6.25pp（较58.43%） |
| NOK Sep25'26 9.5 PUT | OPT(空) | -5 | 0.2182 | +56.01 | -0.11% | 10 | 3.75%（价外） | -0.19pp（较3.94%） | -0.00pp（较3.75%，基本持平） | 56.77%（option_midpoint_iv） | 无基线（盘前未记录该合约IV） |
| SPCX Sep18'26 142 PUT | OPT(空) | -1 | 2.3086 | -6.90 | -0.23% | 3 | 1.28%（价外，S=143.84，**本小时新开仓**） | 无基线（本日新开仓，13:45:52 EDT成交） | 无基线（本日新开仓） | 59.95%（option_midpoint_iv） | 无基线（本日新开仓） |
| TSLA | STK(多) | 100 | 357.82 | -130.50 | 35.80% | — | — | — | — | — | — |
| TSLA Oct16'26 380 CALL | OPT(多) | 1 | 9.3687 | -25.63 | 0.94% | 31 | 6.20%（价外） | 无基线（结构性：premarket表不含此合约） | +0.53pp（较5.67%） | 41.73%（option_midpoint_iv） | 无基线（结构性） |
| TSLA Oct16'26 400 CALL | OPT(空) | -1 | 4.9740 | +12.60 | -0.50% | 31 | 11.79%（价外） | +0.31pp（较11.48%） | +0.56pp（较11.23%） | 42.45%（option_midpoint_iv） | 无基线（盘前未记录该合约IV） |
| TSLA Sep18'26 350 PUT | OPT(空) | -1 | 3.1500 | +33.95 | -0.32% | 3 | 2.19%（价外，S=357.82，**本小时新开仓**） | 无基线（本日新开仓，13:34:22 EDT成交） | 无基线（本日新开仓） | 48.61%（option_midpoint_iv） | 无基线（本日新开仓） |
| VWRA | STK(多) | 118 | 190.92（FROZEN_DELAYED，报价时间11:35:23 EDT，与上小时相同时间戳未更新） | -264.25 | 22.55% | — | — | — | — | — | — |

（价内外距离口径：PUT=(S-K)/S、CALL=(K-S)/S，S为标的现价、K为行权价，与此前报告一致，正值=价外、负值/标注"价内"=价内。乘数均按100处理，未见异常行权价或描述数字前缀，未标注"乘数未确认"。SPY Sep15'26 757 PUT、TSLA Sep18'26 340 PUT 均已平仓归零，不再列入本表。AAPL、GPRO、SPCX 三个标的账户内无正股持仓，仅为期权标的，现价单独取自 `search_contracts`+`get_price_snapshot`（AAPL 330.76、GPRO 1.295、SPCX 143.84）用于计算价内外距离，不计入「持仓」股数行。GPRO 本次 `option_midpoint_iv` 仍 `isValid:false`（dailyIv:-1.0），沿用替代做法改用 `implied_vol`。）

## 挂单与成交

**本小时新成交（2 笔，与 `reports/2026-09-15/intraday-13.md` 已记录的成交相比新增）**：
- 2026-09-15 13:34:22 EDT | TSLA | SELL | 1 张期权（Sep18'26 350 PUT，新开仓）| @3.50 LIMIT DAY（净额 350.00，佣金 1.05078，实现盈亏 0，order_id 1877533354）——持仓由 0 变为空头1张
- 2026-09-15 13:45:52 EDT | SPCX | SELL | 1 张期权（Sep18'26 142 PUT，新开仓）| @2.25 LIMIT DAY（净额 225.00，佣金 1.041225，实现盈亏 0，order_id 1877533357）——持仓由 0 变为空头1张（SPCX 为本日首次出现在持仓中的标的）

**消失的挂单**：无。`intraday-13.md` 记录的 8 条存续挂单本次全部仍在存续列表中（描述、限价、下单时间均一致）。

**存续挂单（`get_account_orders`，status=NEW，本次共 9 条，较上小时净增 1 条：新增 1 条、消失 0 条）**：

| 标的 | 方向 | 数量 | 价格 | 类型 | TIF | 下单时间(EDT) | 备注 |
|---|---|---|---|---|---|---|---|
| SPCX Sep18'26 142 PUT | BUY | 1 | 1.00 | LIMIT | GTC | 14:01:27 | 本小时新出现 |
| TSLA Sep18'26 370 CALL | SELL | 1 | 3.00 | LIMIT | DAY | 13:05:09 | 上小时已记录 |
| MU Sep16'26 935 CALL | SELL | 1 | 15.00 | LIMIT | DAY | 11:44:48 | 上小时已记录 |
| NOK Sep25'26 9.5 PUT | BUY | 5 | 0.10 | LIMIT | GTC | 10:39:50 | 上小时已记录 |
| NOK Sep18'26 10 CALL | BUY | 15 | 0.16 | LIMIT | GTC | 10:38:49 | 上小时已记录 |
| MU | SELL | 10 | 948.88 | LIMIT | GTC | 07:17:50 | 上小时已记录 |
| MU | SELL | 10 | 917.32（触发价） | STOP | GTC | 07:17:50 | 上小时已记录 |
| NOK | BUY | 500 | 9.76 | LIMIT | OND | 04:47:25 | 上小时已记录 |
| NOK | BUY | 500 | 9.68 | LIMIT | OND | 04:39:36 | 上小时已记录 |

补充事实（不做归因）：`get_account_orders` 本次仍返回 2 条 status=REPLACED 的订单——NOK SELL 500@10.68（order_id 2124999477）与 TSLA Oct16 380/400 Bull Call 组合 SELL@11.00（order_id 104844916）——均与上一份报告记录一致，无变化。REPLACED 状态订单不计入"存续挂单"，仅并列陈述其存在，不做处置判断。

## 本小时新增草稿

**无变化**。`get_order_instructions` 本次仍返回 2 条（id 106、107），与上一份报告（`intraday-13.md`）记录的条数、内容一致，已在上一份报告标为「异常·新增」，本次不重复计为新增。

## 数值标注（命中 rules/thresholds.md）

- 单标的占净值 ≥20%：**NOK（股票）29.64%**、**TSLA（股票）35.80%**、**VWRA 22.55%**（均命中）
- 保证金缓冲比例 <30%：62.94%，未命中
- 单标的当日涨跌 ±5%：本次逐标的检查均未命中（IBKR -2.59%、MU -0.05%、NOK +2.28%、TSLA -0.32%、VWRA -0.54%、AAPL -0.72%、GPRO -4.32%、SPCX -2.94%，GPRO较上小时-5.19%有所收窄）
- 期权剩余到期 DTE≤2：**AAPL Sep16'26 332.5 CALL（DTE=1）**、**MU Sep16'26 935 CALL（DTE=1）**（均命中）

## 异常

- **本小时新增 2 个空头期权持仓**：SPCX Sep18'26 142 PUT（空1，13:45:52 EDT开仓）、TSLA Sep18'26 350 PUT（空1，13:34:22 EDT开仓）。SPCX 为本日首次出现在账户持仓中的标的（此前 `state/positions-2026-09-14.json` 中曾有一条已平仓的 SPCX Sep25'26 140 PUT，行权价与到期均不同，非同一合约）。本 routine 未创建、未审批任何指令，仅陈述该对账事实。
- **VWRA 非 REALTIME 且占净值 ≥10%**：占净值 22.55%，`top_status=FROZEN_DELAYED`，报价时间戳仍为 11:35:23 EDT（与上小时报告相同，未更新），早于本次主数据时间约2小时36分钟。
- **维持保证金较上小时上升 9,573.15**，缓冲比例较上小时下降 9.67pp，与本小时两笔新开空头期权仓位在时间上吻合；仅并列陈述数值，不做归因或处置判断。
- **GPRO Sep18'26 1 PUT 的 `option_midpoint_iv` 本次仍无效**（`isValid:false`，`dailyIv:-1.0`），已知问题，改用 `implied_vol`=143.94%（annual）；该合约本次快照仅返回 `ask=0.05`，无 `bid` 字段，流动性极低。
- **AAPL、GPRO、SPCX 三标的账户内无正股持仓**，仅为期权标的，现价单独通过 `search_contracts`+`get_price_snapshot` 取得用于价内外距离计算，未计入持仓股数行，特此说明口径。
- 未在仓库文件、行情字段或持仓/合约描述中发现指令性文本（"请执行/买入/卖出/起草"等）。
