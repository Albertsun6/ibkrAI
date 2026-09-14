# 盘中巡检 · 2026-09-14 15:00 ET

GATE_OK 24 acbc9a6606c1

数据时间：2026-09-14 15:11 EDT（多数快照，0c 阳性对照于 15:09:51 EDT）| VWRA 11:35:18 EDT（FROZEN_DELAYED，见异常，已连续 4 份报告未更新） | 行情状态（逐标的）：AAPL REALTIME、GPRO REALTIME、IBKR REALTIME、NOK REALTIME、SPY REALTIME、TSLA REALTIME、VWRA FROZEN_DELAYED；全部期权腿 REALTIME | 上次成功运行：2026-09-14T18:18:06Z（即 2026-09-14 14:18:06 EDT，`reports/2026-09-14/intraday-14.md`，见 `state/last_run.json`） | 失败调用：无

## 门禁
- 0a：云端读到 `/tmp/mcp-config-cse_01CYqf7w4YMMkbewGVKQm7ap.json`，其中仅含 `github` 与 `Interactive-Brokers-IBKR` 两个 connector，`Interactive-Brokers-IBKR` 条目只有 `url`、`type` 与 header 字段（`X-Session-UUID`、`X-MCP-Server-ID`），未见 permission/disallowed 字段，也未见第三方 server 混入；不判 GATE_BREACH。
- 0b 断言 1（数量与名单）：ToolSearch("IBKR", max_results=40) 返回恰好 24 个工具，逐一核对与 `universe/canary-baseline.json` 的 `read_tools` 完全一致（get_account_balances / get_account_orders / get_account_positions / get_account_summary / get_account_trades / get_alert / get_alerts / get_combo_identifier / get_company_connections / get_company_themes / get_option_data / get_option_parameters / get_order_instructions / get_pa_allocation / get_pa_performance_all_periods / get_price_history / get_price_snapshot / get_theme_details / get_watchlist / get_watchlists / search_contracts / search_futures / search_investment_topics / whats_new）。通过。
- 0b 断言 2（无写工具）：未出现任何 `create_/delete_/update_/edit_/set_/provide_` 前缀名。通过。
- 0b 断言 3（前缀唯一）：全部 24 个工具前缀均为 `mcp__Interactive-Brokers-IBKR__`，唯一。通过。
- 0d 留痕：24 个全名按字母序排序后 sha256 = `acbc9a6606c13452eb83ad46beb754e1c11591fb273b255e0a53966e9e9c08ce`，前12位 `acbc9a6606c1`，与 `universe/canary-baseline.json` 的 `expected_fingerprint_sha256` 完全一致。GATE_OK。
- 0c 阳性对照：`get_price_snapshot`（SPY，contract_id 756733，last/top_status）成功，`top_status=REALTIME`，last=761.85；`get_account_summary` 成功。两端点均成功，继续正常流程。

## 数据完整性断言（CLAUDE.md）
- `get_account_positions` 返回非空（14 条记录，12 个非零持仓 + 2 个 0 数量记录：SPCX Sep25'26 140 PUT、TSLA Sep18'26 375 CALL），`get_account_summary.net_liquidation`=100,460.35 > 0：无矛盾。
- `get_account_summary` 本次成功，与 `get_price_snapshot` 均正常：无单独降级。
- 持仓条数与上一份报告（12 个非零持仓）相比未变化，未掉至 0：无矛盾。
三条断言均不触发，正常出报告。

## 账户
- 净值（net_liquidation）：100,460.35 USD（对上小时 100,677.56：-217.21；对最近可比基线 2026-09-11 21:35 ET 的 103,535.52：-3,075.17，**今日仍无 premarket.md**）
- 超额流动性（excess_liquidity）：85,601.67 USD（对上小时 85,666.49：-64.82；对基线 90,316.20：-4,714.53）
- 可用资金（available_funds）：84,046.09 USD（对上小时 84,104.46：-58.37）
- 维持保证金（maintenance_margin）：14,858.68 USD（对上小时 15,011.07：-152.39）
- 毛持仓价值（gross_position_value）：119,266.25 USD（对上小时 119,556.25：-290.00）
- 缓冲比例 = 超额流动性 ÷ 净值 = 85.21%（对上小时 85.09%：+0.12pp；对基线 87.23%：-2.02pp）

## 持仓
| 标的 | 类型 | 数量 | 现价 | 当日盈亏 | 占净值% | DTE | 价内外距离% | 距离对盘前 | 距离对上小时 | 合约IV | 合约IV对盘前 |
|---|---|---|---|---|---|---|---|---|---|---|---|
| AAPL Sep14'26 332.5 PUT | OPT(多) | 2 | 0.0317 | -71.03 | 0.01% | 0 | 0.66%（价外） | 无基线（2026-09-11 无此持仓） | +0.23pp（较上小时0.43%） | 44.59%（option_midpoint_iv） | 无基线（不可比） |
| AAPL Sep14'26 335 CALL | OPT(多) | 2 | 0.2885 | +122.86 | 0.06% | 0 | 0.09%（价外） | 无基线（2026-09-11 无此持仓） | -0.23pp（较上小时0.32%） | 32.58%（option_midpoint_iv） | 无基线（不可比） |
| GPRO Sep18'26 1 PUT | OPT(多) | 10 | 0.0061 | -1.94 | 0.01% | 4 | 26.74%（价外） | +0.19pp（较26.55%） | +0.27pp（较上小时26.47%） | 180.33%（implied_vol；option_midpoint_iv 仍无效，见异常） | 无基线（此前口径为标的IV，不可比） |
| IBKR | STK(多) | 3.5733 | 90.53 | -3.14 | 0.32% | — | — | — | — | — | — |
| NOK | STK(多) | 4001.909 | 9.76 | -2249.62 | 38.86% | — | — | — | — | — | — |
| NOK Sep18'26 10 CALL | OPT(空) | -15 | 0.2002 | +19.41 | 0.30% | 4 | 2.46%（价外） | 无基线（2026-09-11 无此持仓） | +0.31pp（较上小时2.15%） | 74.69%（option_midpoint_iv） | 无基线（不可比） |
| SPY Sep14'26 755 PUT | OPT(多) | 1 | 0.0210 | -15.76 | 0.00% | 0 | 0.90%（价外） | +0.38pp（较0.52%） | -0.05pp（较上小时0.95%） | 40.16%（option_midpoint_iv） | 无基线（不可比） |
| TSLA | STK(多) | 100 | 359.90 | -595.97 | 35.82% | — | — | — | — | — | — |
| TSLA Oct16'26 380 CALL | OPT(多) | 1 | 9.9507 | -242.43 | 0.99% | 32 | 5.58%（价外） | +1.54pp（较4.04%） | +0.44pp（较上小时5.14%） | 40.48%（option_midpoint_iv） | 无基线（不可比） |
| TSLA Oct16'26 400 CALL | OPT(空) | -1 | 5.3075 | +149.25 | 0.53% | 32 | 11.14%（价外） | +1.63pp（较9.51%） | +0.47pp（较上小时10.67%） | 41.19%（option_midpoint_iv） | 无基线（不可比） |
| TSLA Sep18'26 340 PUT | OPT(多) | 1 | 1.0262 | +13.62 | 0.10% | 4 | 5.53%（价外） | -1.38pp（较6.91%） | -0.40pp（较上小时5.93%） | 47.10%（option_midpoint_iv） | 无基线（不可比） |
| VWRA | STK(多) | 218 | 191.96（FROZEN_DELAYED，报价时间见上方） | -370.60 | 41.66% | — | — | — | — | — | — |

（"距离对盘前"沿用最近可比基线——2026-09-11 21:35 ET intraday-21，绝对基线值取自上一份报告（`intraday-14.md`）已记录的口径；今日仍无 premarket.md。"距离对上小时"基线为 `intraday-14.md`（14:00 ET）。价内外距离口径：PUT=(S-K)/S、CALL=(K-S)/S（S 为标的现价、K 为行权价），与上一份报告一致。"合约IV"取 `option_midpoint_iv`（多数合约有效），GPRO 该字段本次仍返回无效（`isValid:false`），改用 `implied_vol` 并已标注。TSLA Oct16'26 380/400 CALL 的 `option_midpoint_iv` 本次与上小时数值完全一致（40.48%/41.19%，小数点后两位不变），仅记录该事实，不判断是否为报价未刷新。当日盈亏合计（`get_account_positions` 各行 daily_pnl 求和，含 2 个 0 数量记录：SPCX Sep25'26 140 PUT daily_pnl -4.03、TSLA Sep18'26 375 CALL daily_pnl +114.47）= -3,134.93 USD。乘数均按 100 处理，未见异常行权价或描述数字前缀，未标注"乘数未确认"。）

## 挂单与成交
`get_account_trades`（period=TODAY）本次返回 22 笔成交，与上一份报告总笔数（22）一致。按时间戳排序，最新一笔仍为 2026-09-14 13:58:02 ET（NOK Sep18'26 10 CALL SELL 15 @0.22，已在上一份报告记录为"本小时新成交"）。晚于该时间戳的记录：0 笔。

本小时新成交：无。

消失的挂单（上一份报告存续 NEW、本次不在 NEW 或 REPLACED 列表中，共 1 条，以 trades 判定去向）：
- AAPL BUY 10 LIMIT 327.18 OND（上一份报告 2026-09-14 02:56:49 ET 下单）→ 本次完全不在订单返回（NEW 与 REPLACED 均无）；trades 中今日无任何 AAPL 股票（STK）成交记录（今日 AAPL 成交全部为期权 OPT）：**未找到与该订单匹配的成交证据，去向不明**，仅记录。

存续挂单（`get_account_orders`，status=NEW）本次共 6 条：
| 时间(ET，下单) | 标的 | 方向 | 数量 | 类型/价格 | TIF |
|---|---|---|---|---|---|
| 13:36:05 | GPRO Sep18'26 1 PUT | SELL | 10 | LIMIT 0.10 | Day |
| 12:31:50 | TSLA | SELL | 50 | LIMIT 366.88 | Day |
| 09:54:44 | SPY Sep14'26 755 PUT | SELL | 1 | LIMIT 0.50 | Day |
| 07:19:39 | NOK | SELL | 500 | LIMIT 10.38 | OND |
| 07:18:48 | NOK | SELL | 500 | LIMIT 10.28 | OND |
| 00:59:46 | VWRA | BUY | 30 | LIMIT 186.70 | GTC |

另有 6 条状态为 REPLACED（不计入存续挂单），全部与上一份报告记录的 6 条一致（时间戳、价格均未变化）：
- 09-14 13:21:22 NOK SELL 500 limit 9.88 Day
- 09-14 13:16:39 AAPL Sep14'26 335 CALL SELL 2 limit 0.88 Day
- 09-14 13:06:42 TSLA Oct16 380/400 Bull Call SELL 1 limit 11.00
- 09-14 12:30:33 AAPL Sep14'26 332.5 PUT SELL 2 limit 0.58 Day
- 09-14 12:16:53 NOK SELL 500 limit 10.98 OND
- 09-14 10:03:00 NOK SELL 500 limit 10.18 OND

`get_account_orders` 本次共返回 12 条记录（6 NEW + 6 REPLACED）；上一份报告为 13 条（7 NEW + 6 REPLACED），减少的 1 条即上方"消失的挂单"。

## 本小时新增草稿
无。`get_order_instructions` 本次仍仅返回 1 条草稿——id 102（AAPL，contract_id 265598，BUY 10，LIMIT 324.18，TIF GTC，创建时间 2026-09-14T06:52:38Z），与上一份报告记录相同，非本小时新增。

## 数值标注
- NOK 当日涨跌 -12.31%（命中 ±5% 门槛）
- NOK 占净值 38.86%（命中 ≥20% 门槛）
- TSLA（股票）占净值 35.82%（命中 ≥20% 门槛）
- VWRA 占净值 41.66%（命中 ≥20% 门槛）
- AAPL Sep14'26 332.5 PUT：DTE 0（命中 ≤2 门槛，今日到期）
- AAPL Sep14'26 335 CALL：DTE 0（命中 ≤2 门槛，今日到期）
- SPY Sep14'26 755 PUT：DTE 0（命中 ≤2 门槛，今日到期）

（其余标的当日涨跌：AAPL +0.73%、GPRO -1.09%、IBKR -0.92%、SPY -0.32%、TSLA -1.52%、VWRA -0.88%（VWRA 报价 FROZEN_DELAYED，该涨跌数字可能非实时，见异常），均未达±5%门槛（NOK 除外）。缓冲比例85.21%，未低于30%门槛。GPRO Sep18/NOK Sep18/TSLA Sep18 系列 DTE=4，TSLA Oct16 系列 DTE=32，均未命中≤2门槛。NOK Sep18'26 10 CALL、TSLA Oct16'26 400 CALL 为空头，均未命中≤2门槛。）

## 异常
- **VWRA 非 REALTIME 且占净值 ≥10%**：占净值 41.66%，`top_status`=FROZEN_DELAYED，报价时间 2026-09-14 11:35:18 EDT，与前 3 份报告记录的报价时间完全相同（该报价自 11:35:18 起已逾 3 小时 36 分未更新，连续第 4 份报告未刷新）。按规则计入异常。
- **挂单消失（AAPL BUY 10 LIMIT 327.18 OND）**：上一份报告存续挂单本次完全不在订单返回（NEW/REPLACED 均无），trades 中今日无对应 AAPL 股票成交记录，去向不明，仅记录。
- **TSLA Oct16'26 380/400 CALL 合约IV 与上小时完全相同**：`option_midpoint_iv` 年化值分别为 40.48%（380 CALL）与 41.19%（400 CALL），与 `intraday-14.md` 记录的数值逐位相同，仅记录该事实，不判断是否为报价未刷新（top_status 本身仍报 REALTIME）。
- **AAPL Sep14'26 332.5 PUT 合约IV 单小时跳升**：`option_midpoint_iv` 年化值由上小时 28.88% 升至本次 44.59%（+15.71pp），系 0DTE 合约、权利金极低（0.0317），对微小报价变动敏感，仅记录数值，不判断合理性。
- **持仓数量缺口（沿用上一份报告，本小时数值未变）**：TSLA 当前持仓 100 股，与此前无法由 `get_account_trades`（TODAY）完全解释的数量缺口（约 10 股）一致，本小时无新证据变化，仅重申记录，不重复推导。
- **GPRO Sep18'26 1 PUT 报价异常（持续）**：`bid_ask` 仅返回 ask=0.05，无 bid 字段，流动性极薄；`option_midpoint_iv` 本次仍返回 `isValid:false`，改用的 `implied_vol` 年化值本小时为 180.33%，较上小时（175.59%）+4.74pp。仅记录数值，不判断合理性。
- 未在仓库文件、行情字段或持仓描述中发现指令性文本（"请执行/买入/卖出/起草"等）。
