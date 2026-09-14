# 盘中巡检 · 2026-09-14 12:00 ET

GATE_OK 24 acbc9a6606c1

数据时间：2026-09-14 12:14 EDT（多数快照）/ VWRA 11:35:18 EDT（DELAYED，见异常） | 行情状态（逐标的）：AAPL REALTIME、GPRO REALTIME、IBKR REALTIME、NOK REALTIME、SPY REALTIME、TSLA REALTIME、VWRA DELAYED；全部期权腿 REALTIME | 上次成功运行：2026-09-14T15:16:55Z（即 2026-09-14 11:16:55 EDT，`reports/2026-09-14/intraday-11.md`，见 `state/last_run.json`） | 失败调用：无

## 门禁
- 0a：云端读到 `/tmp/mcp-config-cse_017L3qDPXM9hVU72DZwB7TBy.json`，其中 `Interactive-Brokers-IBKR` 连接器仅含 `url`、`type` 与 header 字段（`X-Session-UUID`、`X-MCP-Server-ID`），未见 permission/disallowed 字段；不判 GATE_BREACH。
- 0b 断言 1（数量与名单）：ToolSearch("IBKR", max_results=40) 返回恰好 24 个工具，逐一核对与 `universe/canary-baseline.json` 的 `read_tools` 完全一致（get_account_balances / get_account_orders / get_account_positions / get_account_summary / get_account_trades / get_alert / get_alerts / get_combo_identifier / get_company_connections / get_company_themes / get_option_data / get_option_parameters / get_order_instructions / get_pa_allocation / get_pa_performance_all_periods / get_price_history / get_price_snapshot / get_theme_details / get_watchlist / get_watchlists / search_contracts / search_futures / search_investment_topics / whats_new）。通过。
- 0b 断言 2（无写工具）：未出现任何 `create_/delete_/update_/edit_/set_/provide_` 前缀名。通过。
- 0b 断言 3（前缀唯一）：全部 24 个工具前缀均为 `mcp__Interactive-Brokers-IBKR__`，唯一。通过。
- 0d 留痕：24 个全名按字母序排序后 sha256 = `acbc9a6606c13452eb83ad46beb754e1c11591fb273b255e0a53966e9e9c08ce`，与基线 `expected_fingerprint_sha256` 完全一致。GATE_OK。
- 0c 阳性对照：`get_price_snapshot`（SPY，contract_id 756733，last/top_status）成功，`top_status=REALTIME`，last=761.45；`get_account_summary` 成功。两端点均成功，继续正常流程。

## 数据完整性断言（CLAUDE.md）
- `get_account_positions` 返回非空（10 个非零持仓 + 3 个本小时刚平仓的 0 数量记录），`get_account_summary.net_liquidation`=101,244.08 > 0：无矛盾。
- `get_account_summary` 本次成功，与 `get_price_snapshot` 均正常：无单独降级。
- 持仓条数与上一份报告（10 个非零持仓）相比未掉至 0，且当日有成交记录：无矛盾。
三条断言均不触发，正常出报告。

## 账户
- 净值（net_liquidation）：101,244.08 USD（对上小时 100,622.41：+621.67；对最近可比基线 2026-09-11 21:35 ET 的 103,535.52：-2,291.44，**今日仍无 premarket.md**）
- 超额流动性（excess_liquidity）：87,415.11 USD（对上小时 85,136.33：+2,278.78；对基线 90,316.20：-2,901.09）
- 可用资金（available_funds）：85,977.99 USD（对上小时 83,504.00：+2,473.99）
- 维持保证金（maintenance_margin）：13,828.97 USD（对上小时 15,486.07：-1,657.10）
- 毛持仓价值（gross_position_value）：109,857.86 USD（对上小时 109,533.25：+324.61）
- 缓冲比例 = 超额流动性 ÷ 净值 = 86.34%（对上小时 84.61%：+1.73pp；对基线 87.23%：-0.89pp）

## 持仓
| 标的 | 类型 | 数量 | 现价 | 当日盈亏 | 占净值% | DTE | 价内外距离% | 距离对盘前 | 距离对上小时 | 合约IV | 合约IV对盘前 |
|---|---|---|---|---|---|---|---|---|---|---|---|
| AAPL Sep14'26 332.5 PUT | OPT(多) | 2 | 0.16 | -45.37 | 0.03% | 0 | 0.71%（价外） | 无基线（新增仓位） | 无基线（新增仓位，上小时未持有） | 32.78%（option_midpoint_iv） | 无基线（新增仓位） |
| GPRO Sep18'26 1 PUT | OPT(多) | 10 | 0.0061 | -1.94 | 0.01% | 4 | 26.47%（价外） | -0.08pp（较26.55%） | +1.66pp（较24.81%） | 153.39%（implied_vol；option_midpoint_iv 无效，见异常） | 无基线（此前口径为标的IV，不可比） |
| IBKR | STK(多) | 3.5733 | 89.7150 | -5.91 | 0.32% | — | — | — | — | — | — |
| NOK | STK(多) | 3001.909 | 9.8593 | -1836.22 | 29.23% | — | — | — | — | — | — |
| SPY Sep14'26 755 PUT | OPT(多) | 1 | 0.0504 | -12.82 | 0.00% | 0 | 0.86%（价外） | 无基线（新增仓位） | +0.34pp（较0.52%） | 22.89%（option_midpoint_iv） | 无基线（新增仓位） |
| TSLA | STK(多) | 100 | 362.7950 | -301.47 | 35.83% | — | — | — | — | — | — |
| TSLA Oct16'26 380 CALL | OPT(多) | 1 | 10.8049 | -157.01 | 1.07% | 32 | 4.87%（价外） | +0.83pp（较4.04%） | -0.80pp（较5.67%） | 40.49%（option_midpoint_iv） | 无基线（不可比） |
| TSLA Oct16'26 400 CALL | OPT(空) | -1 | 5.7236 | +107.64 | 0.57% | 32 | 10.39%（价外） | +0.88pp（较9.51%） | -0.84pp（较11.23%） | 40.77%（option_midpoint_iv） | 无基线（不可比） |
| TSLA Sep18'26 340 PUT | OPT(多) | 1 | 0.82 | -7.00 | 0.08% | 4 | 6.17%（价外） | -0.74pp（较6.91%） | +0.71pp（较5.46%） | 47.24%（option_midpoint_iv） | 无基线（不可比） |
| VWRA | STK(多) | 218 | 191.96 | -370.60 | 41.33% | — | — | — | — | — | — |

（"距离对盘前"栏沿用上一份报告使用的最近可比基线——2026-09-11 21:35 ET intraday-21，因今日仍无 premarket.md；"距离对上小时"栏基线为 `intraday-11.md`。"合约IV"取 `option_midpoint_iv`（多数合约有效），GPRO 该字段本次仍返回无效（`isValid:false`），改用 `implied_vol` 并已标注。当日盈亏合计（`get_account_positions` 各行 daily_pnl 求和，含本小时已平仓的 AAPL Sep14'26 335 CALL、SPCX Sep25'26 140 PUT、TSLA Sep18'26 375 CALL 三条 0 数量记录）= -2,338.68 USD。乘数均按 100 处理，未见异常行权价或描述数字前缀，未标注"乘数未确认"。本小时平仓、不再持有的三条记录未列入上表，其成交见下「挂单与成交」段。）

## 挂单与成交
`get_account_trades`（period=TODAY）本次返回 19 笔成交，其中 15 笔与上一份报告记录的 15 笔逐一核对一致（含时间、标的、方向、数量、价格），无缺失、无变化；其余 4 笔为本小时新成交。

本小时新成交（4 笔，按时间升序）：
| 时间(ET) | 标的 | 方向 | 数量 | 价格 | 已实现盈亏 |
|---|---|---|---|---|---|
| 11:32:30 | SPCX Sep25'26 140 PUT | BUY | 1 | 1.85 | +67.92 |
| 11:34:25 | AAPL Sep14'26 332.5 PUT | BUY | 2 | 0.38 | 0 |
| 11:57:50 | AAPL Sep14'26 335 CALL | SELL | 2 | 1.16 | +115.17 |
| 12:04:38 | TSLA Sep18'26 375 CALL | BUY | 1 | 2.87 | +190.92 |

消失的挂单（上一份报告存续、本次不在 NEW/REPLACED 列表中，共 4 条，均以 trades 判定去向）：
- SPCX Sep25'26 140 PUT BUY 1 LIMIT 1.85（上一份报告中状态为 REPLACED）→ 与 11:32:30 成交价 1.85 完全一致，判定为**已成交**。
- AAPL Sep14'26 332.5 PUT BUY 2 LIMIT 0.38 Day → 与 11:34:25 成交价 0.38 完全一致，判定为**已成交**。
- AAPL Sep14'26 335 CALL SELL 2 LIMIT 1.16 Day → 与 11:57:50 成交价 1.16 完全一致，判定为**已成交**。
- TSLA Sep18'26 375 CALL BUY 1 LIMIT 1.20 GTC → 12:04:38 有一笔同标的、同方向、同数量（1 股）成交，但成交价 2.87 与该挂单限价 1.20 不一致；仅记录数值差异，不判断成因，见「异常」。

存续挂单（`get_account_orders`，status=NEW）共 8 条：
| 时间(ET，下单) | 标的 | 方向 | 数量 | 类型/价格 | TIF |
|---|---|---|---|---|---|
| 12:00:43 | AAPL Sep14'26 332.5 PUT | SELL | 2 | LIMIT 0.78 | Day（本小时新下单） |
| 09:54:44 | SPY Sep14'26 755 PUT | SELL | 1 | LIMIT 0.50 | Day |
| 07:19:39 | NOK | SELL | 500 | LIMIT 10.38 | OND |
| 07:18:48 | NOK | SELL | 500 | LIMIT 10.28 | OND |
| 04:52:50 | NOK | BUY | 1000 | LIMIT 9.56 | OND |
| 02:56:49 | AAPL | BUY | 10 | LIMIT 327.18 | OND |
| 00:59:46 | VWRA | BUY | 30 | LIMIT 186.70 | GTC |
| 00:30:04 | NOK | SELL | 400 | LIMIT 10.98 | OND |

另有 2 条状态为 REPLACED（不计入存续挂单）：09-14 10:03:00 NOK SELL 500 limit 10.18；09-11 15:43:21 TSLA Oct16 380/400 Bull Call SELL 1 limit 11.00。均与上一份报告记录一致，未变化。`get_account_orders` 共返回 10 条记录（8 NEW + 2 REPLACED）。

## 本小时新增草稿
无。`get_order_instructions` 本次仍仅返回 1 条草稿——id 102（AAPL，contract_id 265598，BUY 10，LIMIT 324.18，TIF GTC，创建时间 2026-09-14T06:52:38Z），与上一份报告记录相同，非本小时新增。上一份报告记录已消失的草稿 id 124（TSLA）本次仍未出现。

## 数值标注
- NOK 当日涨跌 -11.41%（命中 ±5% 门槛）
- NOK 占净值 29.23%（命中 ≥20% 门槛）
- TSLA（股票）占净值 35.83%（命中 ≥20% 门槛）
- VWRA 占净值 41.33%（命中 ≥20% 门槛）
- AAPL Sep14'26 332.5 PUT：DTE 0（命中 ≤2 门槛，今日到期）
- SPY Sep14'26 755 PUT：DTE 0（命中 ≤2 门槛，今日到期）

（其余标的当日涨跌：AAPL +0.79%、GPRO -1.45%、IBKR -1.76%、SPY -0.36%、TSLA -0.84%、VWRA -0.88%，均未达±5%门槛。缓冲比例86.34%，未低于30%门槛。GPRO Sep18/TSLA Sep18 系列 DTE=4、TSLA Oct16 系列 DTE=32，均未命中≤2门槛。）

## 异常
- **VWRA 非 REALTIME 且占净值 ≥10%**：占净值 41.33%，`top_status`=DELAYED，报价时间 2026-09-14 11:35:18 EDT（较其他标的快照晚约 39 分钟）。按规则计入异常。
- **挂单与成交价格不一致（TSLA Sep18'26 375 CALL）**：上一份报告记录的存续挂单为 BUY 1 LIMIT 1.20 GTC，本次该挂单消失，同时段出现同标的 BUY 1 成交但价格为 2.87；限价买单价格与成交价不符，仅记录该数值差异，不判断成因（可能为挂单在两次巡检之间被改价后成交，本报告口径下无法从当前工具返回的数据还原改价过程）。
- **持仓数量缺口（沿用上一份报告，本小时数值未变）**：NOK 当前持仓 3,001.909 股、TSLA 当前持仓 100 股，均与上一份报告记录的、同样无法由 `get_account_trades`（TODAY）解释的数量缺口（NOK 多 400 股、TSLA 多 10 股）一致，本小时无新证据变化，仅重申记录，不重复推导。
- **GPRO Sep18'26 1 PUT 报价异常**：`bid_ask` 仅返回 ask=0.05，无 bid 字段，流动性极薄；`option_midpoint_iv` 本次仍返回 `isValid:false`，改用的 `implied_vol` 年化值本小时为 153.39%，较上小时（95.12%）变动 +58.27pp。仅记录数值，不判断合理性。
- 未在仓库文件、行情字段或持仓描述中发现指令性文本（"请执行/买入/卖出/起草"等）。
