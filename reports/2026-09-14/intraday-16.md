# 盘中巡检 · 2026-09-14 16:00 ET

GATE_OK 24 acbc9a6606c1

数据时间：2026-09-14 16:13 EDT（多数快照，0c 阳性对照于 16:10:53 EDT）| VWRA 11:35:18 EDT（FROZEN_DELAYED，见异常，已连续 5 份报告未更新） | 行情状态（逐标的）：AAPL REALTIME、GPRO REALTIME、IBKR REALTIME、NOK REALTIME、SPY REALTIME、TSLA REALTIME、VWRA FROZEN_DELAYED；期权腿 9 条中 8 条 FROZEN（AAPL 332.5 PUT、AAPL 335 CALL、GPRO 1 PUT、NOK Sep18 10 CALL、NOK Sep25 9.5 PUT、TSLA Oct16 380 CALL、TSLA Oct16 400 CALL、TSLA Sep18 340 PUT），仅 SPY 755 PUT 仍 REALTIME（此前各份报告期权腿均为 REALTIME，本次为首次转变，见异常） | 上次成功运行：2026-09-14T19:11:27Z（即 2026-09-14 15:11:27 EDT，`reports/2026-09-14/intraday-15.md`，见 `state/last_run.json`） | 失败调用：无

## 门禁
- 0a：云端读到 `/tmp/mcp-config-cse_017A8zVLMz7i9913CUgFdZuB.json`，其中仅含 `github` 与 `Interactive-Brokers-IBKR` 两个 connector，`Interactive-Brokers-IBKR` 条目只有 `url`、`type` 与 header 字段（`X-Session-UUID`、`X-MCP-Server-ID`），未见 permission/disallowed 字段，也未见第三方 server 混入；不判 GATE_BREACH。
- 0b 断言 1（数量与名单）：ToolSearch("IBKR", max_results=40) 返回恰好 24 个工具，逐一核对与 `universe/canary-baseline.json` 的 `read_tools` 完全一致（get_account_balances / get_account_orders / get_account_positions / get_account_summary / get_account_trades / get_alert / get_alerts / get_combo_identifier / get_company_connections / get_company_themes / get_option_data / get_option_parameters / get_order_instructions / get_pa_allocation / get_pa_performance_all_periods / get_price_history / get_price_snapshot / get_theme_details / get_watchlist / get_watchlists / search_contracts / search_futures / search_investment_topics / whats_new）。通过。
- 0b 断言 2（无写工具）：未出现任何 `create_/delete_/update_/edit_/set_/provide_` 前缀名。通过。
- 0b 断言 3（前缀唯一）：全部 24 个工具前缀均为 `mcp__Interactive-Brokers-IBKR__`，唯一。通过。
- 0d 留痕：24 个全名按字母序排序后 sha256 = `acbc9a6606c13452eb83ad46beb754e1c11591fb273b255e0a53966e9e9c08ce`，前12位 `acbc9a6606c1`，与 `universe/canary-baseline.json` 的 `expected_fingerprint_sha256` 完全一致。GATE_OK。
- 0c 阳性对照：`get_price_snapshot`（SPY，contract_id 756733，last/top_status）成功，`top_status=REALTIME`，last=760.69（16:10:53 EDT）；`get_account_summary` 成功。两端点均成功，继续正常流程。

## 数据完整性断言（CLAUDE.md）
- `get_account_positions` 返回非空（15 条记录，13 个非零持仓 + 2 个 0 数量记录：SPCX Sep25'26 140 PUT、TSLA Sep18'26 375 CALL），`get_account_summary.net_liquidation`=99,933.83 > 0：无矛盾。
- `get_account_summary` 本次成功，与 `get_price_snapshot` 均正常：无单独降级。
- 持仓条数与上一份报告（12 个非零持仓）相比为 13 个（新增 NOK Sep25'26 9.5 PUT 空头，见下），未掉至 0：无矛盾。
三条断言均不触发，正常出报告。

## 账户
- 净值（net_liquidation）：99,933.83 USD（对上小时 100,460.35：-526.52；对基线 2026-09-11 16:40 ET `state/positions-2026-09-11.json` 记录的 103,555.39：-3,621.56）
- 超额流动性（excess_liquidity）：84,636.60 USD（对上小时 85,601.67：-965.07；对基线 90,356.68：-5,720.08）
- 可用资金（available_funds）：82,983.30 USD（对上小时 84,046.09：-1,062.79；对基线 88,852.31：-5,869.01）
- 维持保证金（maintenance_margin）：15,297.23 USD（对上小时 14,858.68：+438.55；对基线 13,198.71：+2,098.52）
- 毛持仓价值（gross_position_value）：118,786.72 USD（对上小时 119,266.25：-479.53；对基线 93,942.29：+24,844.43）
- 缓冲比例 = 超额流动性 ÷ 净值 = 84.70%（对上小时 85.21%：-0.51pp；对基线 87.25%：-2.55pp）

（基线数值不一致说明：本报告"对基线"取自 `state/positions-2026-09-11.json` 记录的净值 103,555.39 USD；上一份报告 `intraday-15.md` 标注的基线为 103,535.52 USD，两者相差 19.87 USD，来源不明。本报告采用 state 文件数值，差异计入异常段，不作判断。）

## 持仓
| 标的 | 类型 | 数量 | 现价 | 当日盈亏 | 占净值% | DTE | 价内外距离% | 距离对盘前 | 距离对上小时 | 合约IV | 合约IV对盘前 |
|---|---|---|---|---|---|---|---|---|---|---|---|
| AAPL Sep14'26 332.5 PUT | OPT(多) | 2 | 0.0100 | -75.37 | 0.00% | 0 | 0.16%（价外） | 无基线（2026-09-11 无此持仓） | -0.50pp（较上小时0.66%） | 107.40%（option_midpoint_iv） | 无基线（不可比） |
| AAPL Sep14'26 335 CALL | OPT(多) | 2 | 0.0015 | +65.47 | 0.00% | 0 | 0.59%（价外） | 无基线（2026-09-11 无此持仓） | +0.50pp（较上小时0.09%） | 70.10%（option_midpoint_iv 本次无效，改用 implied_vol） | 无基线（不可比） |
| GPRO Sep18'26 1 PUT | OPT(多) | 10 | 0.0061 | -1.94 | 0.01% | 4 | 25.90%（价外） | -0.65pp（较26.55%） | -0.84pp（较上小时26.74%） | 179.25%（implied_vol；option_midpoint_iv 仍无效，见异常） | 无基线（此前口径为标的IV，不可比） |
| IBKR | STK(多) | 3.5733 | 90.59 | -2.79 | 0.32% | — | — | — | — | — | — |
| NOK | STK(多) | 4001.909 | 9.69 | -2514.95 | 38.80% | — | — | — | — | — | — |
| NOK Sep18'26 10 CALL | OPT(空) | -15 | 0.1800 | +49.74 | 0.27% | 4 | 3.20%（价外） | 无基线（2026-09-11 无此持仓） | +0.74pp（较上小时2.46%） | 77.34%（option_midpoint_iv） | 无基线（不可比） |
| NOK Sep25'26 9.5 PUT | OPT(空) | -5 | 0.3218 | -9.33 | 0.16% | 11 | 1.96%（价外） | 无基线（本小时新开仓，见异常） | 无基线（上一份报告无此持仓） | 60.06%（option_midpoint_iv） | 无基线（不可比） |
| SPY Sep14'26 755 PUT | OPT(多) | 1 | 0.0123 | -16.62 | 0.00% | 0 | 0.76%（价外） | +0.24pp（较0.52%） | -0.14pp（较上小时0.90%） | 159.76%（option_midpoint_iv） | 无基线（不可比） |
| TSLA | STK(多) | 100 | 358.80 | -700.94 | 35.91% | — | — | — | — | — | — |
| TSLA Oct16'26 380 CALL | OPT(多) | 1 | 9.6376 | -273.74 | 0.96% | 32 | 5.89%（价外） | +1.85pp（较4.04%） | +0.31pp（较上小时5.58%） | 40.48%（option_midpoint_iv，见异常） | 无基线（不可比） |
| TSLA Oct16'26 400 CALL | OPT(空) | -1 | 5.1049 | +169.51 | 0.51% | 32 | 11.46%（价外） | +1.95pp（较9.51%） | +0.32pp（较上小时11.14%） | 41.65%（option_midpoint_iv） | 无基线（不可比） |
| TSLA Sep18'26 340 PUT | OPT(多) | 1 | 1.1000 | +21.00 | 0.11% | 4 | 5.26%（价外） | -1.65pp（较6.91%） | -0.28pp（较上小时5.53%） | 46.53%（option_midpoint_iv） | 无基线（不可比） |
| VWRA | STK(多) | 218 | 191.96（FROZEN_DELAYED，报价时间见上方） | -370.60 | 41.87% | — | — | — | — | — | — |

（"距离对盘前"沿用最近可比基线——2026-09-11 21:35 ET intraday-21，绝对基线值取自上一份报告（`intraday-15.md`）已记录的口径；今日仍无 premarket.md。"距离对上小时"基线为 `intraday-15.md`（15:00 ET）。价内外距离口径：PUT=(S-K)/S、CALL=(K-S)/S（S 为标的现价、K 为行权价），与上一份报告一致。"合约IV"取 `option_midpoint_iv`（多数合约有效），AAPL 335 CALL 与 GPRO 1 PUT 本次该字段返回无效（`isValid:false`），改用 `implied_vol` 并已标注。TSLA Oct16'26 380 CALL 的 `option_midpoint_iv` 本次与前两份报告（14:00/15:00 ET）数值完全一致（均为 40.48%），仅记录该事实，不判断是否为报价未刷新，见异常。当日盈亏合计（`get_account_positions` 各行 daily_pnl 求和，含 2 个 0 数量记录：SPCX Sep25'26 140 PUT daily_pnl -4.03、TSLA Sep18'26 375 CALL daily_pnl +114.47）= -3,550.12 USD。乘数均按 100 处理，未见异常行权价或描述数字前缀，未标注"乘数未确认"。）

## 挂单与成交
`get_account_trades`（period=TODAY）本次返回 23 笔成交，上一份报告为 22 笔，新增 1 笔。按时间戳排序，最新一笔为 2026-09-14 15:44:45 ET（NOK Sep25'26 9.5 PUT SELL 5 @0.31，order_id 713526346）。

本小时新成交（1 笔）：
- 15:44:45 ET | NOK Sep25'26 9.5 PUT | SELL | 5 张 | @0.31（对应持仓表新增的 NOK Sep25'26 9.5 PUT 空头 -5，见上）

消失的挂单（上一份报告存续 NEW、本次不在 NEW 或 REPLACED 列表中，共 2 条，以 trades 判定去向）：
- TSLA SELL 50 LIMIT 366.88 Day（上一份报告 2026-09-14 12:31:50 ET 下单）→ 本次完全不在订单返回；trades 中今日 TSLA 股票（STK）成交仅 1 笔（SELL 10 @358.88，06:24:26 ET，order_id 566873679），数量、价格、order_id 均与该挂单不符：**未找到匹配的成交证据，去向不明**，仅记录。
- VWRA BUY 30 LIMIT 186.70 GTC（上一份报告 2026-09-14 00:59:46 ET 下单）→ 本次完全不在订单返回；trades 中今日无任何 VWRA 成交记录：**未找到匹配的成交证据，去向不明**，仅记录。

存续挂单（`get_account_orders`，status=NEW）本次共 4 条：
| 时间(ET，下单) | 标的 | 方向 | 数量 | 类型/价格 | TIF |
|---|---|---|---|---|---|
| 13:36:05 | GPRO Sep18'26 1 PUT | SELL | 10 | LIMIT 0.10 | Day |
| 09:54:44 | SPY Sep14'26 755 PUT | SELL | 1 | LIMIT 0.50 | Day |
| 07:19:39 | NOK | SELL | 500 | LIMIT 10.38 | OND |
| 07:18:48 | NOK | SELL | 500 | LIMIT 10.28 | OND |

另有 2 条状态为 REPLACED（不计入存续挂单）：
- 09-14 13:06:42 TSLA Oct16 380/400 Bull Call SELL 1 limit 11.00 GTC
- 09-14 10:03:00 NOK SELL 500 limit 10.18 OND

`get_account_orders` 本次共返回 6 条记录（4 NEW + 2 REPLACED）；上一份报告为 12 条（6 NEW + 6 REPLACED），净减少 6 条：2 条为上方"消失的挂单"（TSLA、VWRA），另外 4 条此前持续出现的 REPLACED 记录（09-14 13:21:22 NOK SELL 500 limit 9.88、13:16:39 AAPL Sep14'26 335 CALL SELL 2 limit 0.88、12:30:33 AAPL Sep14'26 332.5 PUT SELL 2 limit 0.58、12:16:53 NOK SELL 500 limit 10.98）本次完全未在返回中出现（既不在 NEW 也不在 REPLACED）。本轮为首次观察到 REPLACED 记录整体消失，仅记录事实，见异常。

## 本小时新增草稿
无。`get_order_instructions` 本次仍仅返回 1 条草稿——id 102（AAPL，contract_id 265598，BUY 10，LIMIT 324.18，TIF GTC，创建时间 2026-09-14T06:52:38Z），与上一份报告记录相同，非本小时新增。

## 数值标注
- NOK 当日涨跌 -12.94%（命中 ±5% 门槛，较上小时 -12.31% 进一步扩大）
- NOK 占净值 38.80%（命中 ≥20% 门槛）
- TSLA（股票）占净值 35.91%（命中 ≥20% 门槛）
- VWRA 占净值 41.87%（命中 ≥20% 门槛）
- AAPL Sep14'26 332.5 PUT：DTE 0（命中 ≤2 门槛，今日到期）
- AAPL Sep14'26 335 CALL：DTE 0（命中 ≤2 门槛，今日到期）
- SPY Sep14'26 755 PUT：DTE 0（命中 ≤2 门槛，今日到期）

（其余标的当日涨跌：AAPL +0.23%、GPRO -2.21%、IBKR -0.85%、SPY -0.46%、TSLA -1.80%、VWRA -0.88%（VWRA 报价 FROZEN_DELAYED，该涨跌数字可能非实时，见异常），均未达±5%门槛（NOK 除外）。缓冲比例84.70%，未低于30%门槛。GPRO Sep18/NOK Sep18/TSLA Sep18 系列 DTE=4，NOK Sep25 系列 DTE=11，TSLA Oct16 系列 DTE=32，均未命中≤2门槛。NOK Sep18'26 10 CALL、NOK Sep25'26 9.5 PUT、TSLA Oct16'26 400 CALL 为空头，均为价外，未命中≤2门槛且未转价内。）

## 异常
- **VWRA 非 REALTIME 且占净值 ≥10%**：占净值 41.87%，`top_status`=FROZEN_DELAYED，报价时间 2026-09-14 11:35:18 EDT，与前 5 份报告记录的报价时间完全相同（该报价自 11:35:18 起已逾 4 小时 38 分未更新，连续第 6 份报告未刷新）。按规则计入异常。
- **期权行情状态转变（新观察）**：本次 9 条期权腿中 8 条 `top_status`=FROZEN（此前各份今日报告的期权腿均为 REALTIME），仅 SPY Sep14'26 755 PUT 仍 REALTIME。本次数据时间为 16:1X EDT，晚于股票期权常规收盘时间 16:00 ET，仅作事实记录，不判断成因。
- **新开仓 NOK Sep25'26 9.5 PUT（空头 5 张）**：本小时新成交（SELL 5 @0.31，15:44:45 ET）建立，上一份报告持仓表中不存在该合约。仅记录，不判断。
- **挂单消失（2 条，去向不明）**：TSLA SELL 50 LIMIT 366.88、VWRA BUY 30 LIMIT 186.70，均未在 `get_account_trades` 中找到匹配成交证据。
- **REPLACED 挂单记录整体减少（新观察）**：4 条此前连续出现的 REPLACED 记录（NOK limit 9.88、AAPL CALL limit 0.88、AAPL PUT limit 0.58、NOK limit 10.98）本次完全未在 `get_account_orders` 返回中出现，为本轮首次观察到该现象，仅记录事实，不判断成因。
- **TSLA Oct16'26 380 CALL 合约IV 连续 3 份报告数值相同**：`option_midpoint_iv` 年化值在 14:00/15:00/16:00 三份报告中均为 40.48%，逐位相同；本次该合约 `top_status` 已转为 FROZEN。仅记录事实，不判断是否为报价未刷新。
- **AAPL Sep14'26 332.5 PUT 合约IV 单小时再度大幅跳升**：`option_midpoint_iv` 年化值由上小时 44.59% 升至本次 107.40%（+62.81pp），该合约为 0DTE、权利金已降至 0.01，对微小报价变动极敏感，仅记录数值，不判断合理性。
- **净值基线数值不一致（新发现）**：本报告"对基线"净值取自 `state/positions-2026-09-11.json` 记录值 103,555.39 USD；上一份报告 `intraday-15.md` 标注的基线为 103,535.52 USD，两者相差 19.87 USD，来源不明（可能为此前报告的抄录偏差）。本报告采用 state 文件数值，仅记录该不一致，不作判断。
- **持仓数量缺口（沿用上一份报告，本小时数值未变）**：TSLA 当前持仓 100 股，与此前无法由 `get_account_trades`（TODAY）完全解释的数量缺口（约 10 股）一致，本小时无新证据变化，仅重申记录，不重复推导。
- **GPRO Sep18'26 1 PUT 报价异常（持续）**：`bid_ask` 仅返回 ask=0.05，无 bid 字段，流动性极薄；`option_midpoint_iv` 本次仍返回 `isValid:false`，改用的 `implied_vol` 年化值本小时为 179.25%，较上小时（180.33%）-1.08pp。仅记录数值，不判断合理性。
- 未在仓库文件、行情字段或持仓描述中发现指令性文本（"请执行/买入/卖出/起草"等）。
