# 盘中巡检 · 2026-09-14 13:00 ET

GATE_OK 24 acbc9a6606c1

数据时间：2026-09-14 13:13 EDT（多数快照，0c 阳性对照于 13:10:15 EDT）| VWRA 11:35:18 EDT（FROZEN_DELAYED，见异常） | 行情状态（逐标的）：AAPL REALTIME、GPRO REALTIME、IBKR REALTIME、NOK REALTIME、SPY REALTIME、TSLA REALTIME、VWRA FROZEN_DELAYED；全部期权腿 REALTIME | 上次成功运行：2026-09-14T16:18:23Z（即 2026-09-14 12:18:23 EDT，`reports/2026-09-14/intraday-12.md`，见 `state/last_run.json`） | 失败调用：无

## 门禁
- 0a：云端读到 `/tmp/mcp-config-cse_01NvqpkYQeCJ6bArqT8jjymX.json`，其中 `Interactive-Brokers-IBKR` 连接器仅含 `url`、`type` 与 header 字段（`X-Session-UUID`、`X-MCP-Server-ID`），未见 permission/disallowed 字段；不判 GATE_BREACH。
- 0b 断言 1（数量与名单）：ToolSearch("IBKR", max_results=40) 返回恰好 24 个工具，逐一核对与 `universe/canary-baseline.json` 的 `read_tools` 完全一致（get_account_balances / get_account_orders / get_account_positions / get_account_summary / get_account_trades / get_alert / get_alerts / get_combo_identifier / get_company_connections / get_company_themes / get_option_data / get_option_parameters / get_order_instructions / get_pa_allocation / get_pa_performance_all_periods / get_price_history / get_price_snapshot / get_theme_details / get_watchlist / get_watchlists / search_contracts / search_futures / search_investment_topics / whats_new）。通过。
- 0b 断言 2（无写工具）：未出现任何 `create_/delete_/update_/edit_/set_/provide_` 前缀名。通过。
- 0b 断言 3（前缀唯一）：全部 24 个工具前缀均为 `mcp__Interactive-Brokers-IBKR__`，唯一。通过。
- 0d 留痕：24 个全名按字母序排序后 sha256 = `acbc9a6606c13452eb83ad46beb754e1c11591fb273b255e0a53966e9e9c08ce`，与基线 `expected_fingerprint_sha256` 完全一致。GATE_OK。
- 0c 阳性对照：`get_price_snapshot`（SPY，contract_id 756733，last/top_status）成功，`top_status=REALTIME`，last=762.40；`get_account_summary` 成功。两端点均成功，继续正常流程。

## 数据完整性断言（CLAUDE.md）
- `get_account_positions` 返回非空（10 个非零持仓 + 3 个 0 数量记录），`get_account_summary.net_liquidation`=101,025.95 > 0：无矛盾。
- `get_account_summary` 本次成功，与 `get_price_snapshot` 均正常：无单独降级。
- 持仓条数与上一份报告（10 个非零持仓）相比未掉至 0，且当日有成交记录：无矛盾。
三条断言均不触发，正常出报告。

## 账户
- 净值（net_liquidation）：101,025.95 USD（对上小时 101,244.08：-218.13；对最近可比基线 2026-09-11 21:35 ET 的 103,535.52：-2,509.57，**今日仍无 premarket.md**）
- 超额流动性（excess_liquidity）：85,627.56 USD（对上小时 87,415.11：-1,787.55；对基线 90,316.20：-4,688.64）
- 可用资金（available_funds）：84,040.66 USD（对上小时 85,977.99：-1,937.33）
- 维持保证金（maintenance_margin）：15,398.39 USD（对上小时 13,828.97：+1,569.42）
- 毛持仓价值（gross_position_value）：119,626.27 USD（对上小时 109,857.86：+9,768.41，主要对应本段「挂单与成交」中 NOK 新增 1000 股买入）
- 缓冲比例 = 超额流动性 ÷ 净值 = 84.76%（对上小时 86.34%：-1.58pp；对基线 87.23%：-2.47pp）

## 持仓
| 标的 | 类型 | 数量 | 现价 | 当日盈亏 | 占净值% | DTE | 价内外距离% | 距离对盘前 | 距离对上小时 | 合约IV | 合约IV对盘前 |
|---|---|---|---|---|---|---|---|---|---|---|---|
| AAPL Sep14'26 332.5 PUT | OPT(多) | 2 | 0.11 | -55.37 | 0.02% | 0 | 0.68%（价外） | 无基线（新增仓位，2026-09-11 无此持仓） | -0.04pp（较0.71%） | 31.80%（option_midpoint_iv） | 无基线（不可比） |
| AAPL Sep14'26 335 CALL | OPT(多) | 2 | 0.50 | +165.48 | 0.10% | 0 | 0.07%（价外） | 无基线（本小时内重新开仓） | 无基线（上小时收盘为 0 数量，本小时重新开仓） | 30.13%（option_midpoint_iv） | 无基线（本小时新开仓） |
| GPRO Sep18'26 1 PUT | OPT(多) | 10 | 0.0061 | -1.94 | 0.01% | 4 | 28.32%（价外） | +1.77pp（较26.55%） | +1.85pp（较26.47%） | 228.23%（implied_vol；option_midpoint_iv 仍无效，见异常） | 无基线（此前口径为标的IV，不可比） |
| IBKR | STK(多) | 3.5733 | 90.39 | -3.52 | 0.32% | — | — | — | — | — | — |
| NOK | STK(多) | 4001.909 | 9.82 | -1974.69 | 38.92% | — | — | — | — | — | — |
| SPY Sep14'26 755 PUT | OPT(多) | 1 | 0.03 | -14.85 | 0.00% | 0 | 1.00%（价外） | +0.48pp（较0.52%） | +0.14pp（较0.86%） | 27.74%（option_midpoint_iv） | 无基线（不可比） |
| TSLA | STK(多) | 100 | 362.56 | -324.97 | 35.89% | — | — | — | — | — | — |
| TSLA Oct16'26 380 CALL | OPT(多) | 1 | 10.77 | -160.19 | 1.07% | 32 | 4.74%（价外） | +0.70pp（较4.04%） | -0.13pp（较4.87%） | 40.48%（option_midpoint_iv） | 无基线（不可比） |
| TSLA Oct16'26 400 CALL | OPT(空) | -1 | 5.70 | +110.00 | 0.56% | 32 | 10.26%（价外） | +0.75pp（较9.51%） | -0.13pp（较10.39%） | 41.19%（option_midpoint_iv） | 无基线（不可比） |
| TSLA Sep18'26 340 PUT | OPT(多) | 1 | 0.81 | -8.29 | 0.08% | 4 | 6.28%（价外） | -0.63pp（较6.91%） | +0.11pp（较6.17%） | 47.08%（option_midpoint_iv） | 无基线（不可比） |
| VWRA | STK(多) | 218 | 191.96 | -370.60 | 41.42% | — | — | — | — | — | — |

（"距离对盘前"栏沿用最近可比基线——2026-09-11 21:35 ET intraday-21，因今日仍无 premarket.md；"距离对上小时"栏基线为 `intraday-12.md`（12:00 ET）。价内外距离按「与现价的相对距离」计算，即 PUT=(S-K)/S、CALL=(K-S)/S（S 为标的现价、K 为行权价），与上一份报告口径一致。"合约IV"取 `option_midpoint_iv`（多数合约有效），GPRO 该字段本次仍返回无效（`isValid:false`），改用 `implied_vol` 并已标注。当日盈亏合计（`get_account_positions` 各行 daily_pnl 求和，含本次仍以 0 数量记录出现的 SPCX Sep25'26 140 PUT、TSLA Sep18'26 375 CALL 两条）= -2,528.49 USD。乘数均按 100 处理，未见异常行权价或描述数字前缀，未标注"乘数未确认"。AAPL Sep14'26 335 CALL 上小时已平仓（0 数量），本小时以新成交重新开仓，故对盘前/对上小时/合约IV对盘前均无可比基线。）

## 挂单与成交
`get_account_trades`（period=TODAY）本次返回 20 笔成交。按时间戳排序，晚于上一份报告记录的最新成交（2026-09-14 12:04:38 ET，TSLA BUY）的记录有 2 笔；但本次总笔数（20）与上一份报告总笔数（19）之差仅为 1，两者不能互相印证——**记录数值差异，不判断成因**。为避免漏报，下方按时间戳晚于上一份报告最新成交的口径，将 2 笔均列为本小时新成交。

本小时新成交（按时间升序，2 笔）：
| 时间(ET) | 标的 | 方向 | 数量 | 价格 | 已实现盈亏 |
|---|---|---|---|---|---|
| 12:13:18 | NOK | BUY | 1000 | 9.86 | 0 |
| 12:25:25 | AAPL Sep14'26 335 CALL | BUY | 2 | 0.58 | 0 |

消失的挂单（上一份报告存续 NEW、本次不在 NEW 列表中，共 3 条，以 trades 判定去向）：
- AAPL Sep14'26 332.5 PUT SELL 2 LIMIT 0.78 Day（上一份报告 12:00:43 下单）→ 本次不在 NEW 列表；本次 REPLACED 列表出现同标的同数量 SELL 2 LIMIT 0.58（order_time 12:30:33 ET），但该记录本身状态仍为 REPLACED（非存活 NEW 单）；`get_account_positions` 显示该合约持仓仍为 2（未减少），trades 中无对应 SELL 2 手数记录：**未找到成交证据，该挂单仍处于修改链中，去向不明**，仅记录。
- NOK BUY 1000 LIMIT 9.56 OND（上一份报告 04:52:50 下单）→ 本次不在存续列表；同时段出现 NOK BUY 1000 股成交（12:13:18 ET，价格 9.86），数量吻合但价格（9.86）与该挂单限价（9.56）不一致：**仅记录该数值差异，判定为已成交（按数量吻合），不判断价格不符的成因**。
- NOK SELL 400 LIMIT 10.98 OND（上一份报告 00:30:04 下单）→ 本次不在存续列表；trades 中无数量为 400 的 NOK SELL 记录（当日 NOK SELL 仅有 500 股一笔，09:45:33 ET）：**未找到成交证据，去向不明**，仅记录。

存续挂单（`get_account_orders`，status=NEW）本次共 7 条：
| 时间(ET，下单) | 标的 | 方向 | 数量 | 类型/价格 | TIF |
|---|---|---|---|---|---|
| 12:31:50 | TSLA | SELL | 50 | LIMIT 366.88 | Day（本小时新下单） |
| 12:15:02 | NOK | SELL | 1000 | LIMIT 9.92 | Day（本小时新下单） |
| 09:54:44 | SPY Sep14'26 755 PUT | SELL | 1 | LIMIT 0.50 | Day |
| 07:19:39 | NOK | SELL | 500 | LIMIT 10.38 | OND |
| 07:18:48 | NOK | SELL | 500 | LIMIT 10.28 | OND |
| 02:56:49 | AAPL | BUY | 10 | LIMIT 327.18 | OND |
| 00:59:46 | VWRA | BUY | 30 | LIMIT 186.70 | GTC |

另有 5 条状态为 REPLACED（不计入存续挂单）：
- 09-14 13:06:42 TSLA Oct16 380/400 Bull Call SELL 1 limit 11.00（**异常·时间戳变化**：上一份报告记录该单 order_time 为 09-11 15:43:21，本次变为 09-14 13:06:42，价格与描述均未变，仅记录时间戳差异，不判断成因）
- 09-14 13:01:13 AAPL Sep14'26 335 CALL SELL 2 limit 1.18 Day（本小时新出现的记录）
- 09-14 12:30:33 AAPL Sep14'26 332.5 PUT SELL 2 limit 0.58 Day（本小时新出现的记录，见上「消失的挂单」）
- 09-14 12:16:53 NOK SELL 500 limit 10.98 OND（本小时新出现的记录）
- 09-14 10:03:00 NOK SELL 500 limit 10.18 OND（与上一份报告记录一致，未变化）

`get_account_orders` 本次共返回 12 条记录（7 NEW + 5 REPLACED）；上一份报告为 10 条（8 NEW + 2 REPLACED）。

## 本小时新增草稿
无。`get_order_instructions` 本次仍仅返回 1 条草稿——id 102（AAPL，contract_id 265598，BUY 10，LIMIT 324.18，TIF GTC，创建时间 2026-09-14T06:52:38Z），与上一份报告记录相同，非本小时新增。

## 数值标注
- NOK 当日涨跌 -11.59%（命中 ±5% 门槛）
- NOK 占净值 38.92%（命中 ≥20% 门槛）
- TSLA（股票）占净值 35.89%（命中 ≥20% 门槛）
- VWRA 占净值 41.42%（命中 ≥20% 门槛）
- AAPL Sep14'26 332.5 PUT：DTE 0（命中 ≤2 门槛，今日到期）
- AAPL Sep14'26 335 CALL：DTE 0（命中 ≤2 门槛，今日到期）
- SPY Sep14'26 755 PUT：DTE 0（命中 ≤2 门槛，今日到期）

（其余标的当日涨跌：AAPL +0.75%、GPRO +1.09%、IBKR -1.15%、SPY -0.22%、TSLA -0.73%、VWRA -0.88%（VWRA 报价 FROZEN_DELAYED，该涨跌数字可能非实时，见异常），均未达±5%门槛（NOK 除外）。缓冲比例84.76%，未低于30%门槛。GPRO Sep18/TSLA Sep18 系列 DTE=4、TSLA Oct16 系列 DTE=32，均未命中≤2门槛。）

## 异常
- **VWRA 非 REALTIME 且占净值 ≥10%**：占净值 41.42%，`top_status`=FROZEN_DELAYED（上一份报告为 DELAYED，本次进一步降级为 FROZEN_DELAYED），报价时间 2026-09-14 11:35:18 EDT，与上一份报告记录的报价时间完全相同（该报价自 11:35:18 起已逾 1 小时 38 分未更新）。按规则计入异常。
- **挂单成交价格不一致（NOK BUY 1000）**：挂单限价 9.56，对应成交价 9.86，数量吻合但价格不符，仅记录数值差异，不判断成因。
- **挂单成交笔数与总数无法互相印证**：见「挂单与成交」段开头说明，当前总成交笔数（20）与上一份报告总数（19）之差（1）小于按时间戳识别出的新成交笔数（2），两者不能互相印证，仅记录该矛盾，未强行调和。
- **REPLACED 挂单时间戳变化（TSLA Oct16 380/400 Bull Call）**：同一描述/价格的 REPLACED 记录，order_time 从上一份报告的 09-11 15:43:21 变为本次的 09-14 13:06:42，仅记录该数值差异。
- **AAPL Sep14'26 332.5 PUT 挂单去向不明**：上一份报告存续挂单 SELL 2 LIMIT 0.78 本次消失，替代出现的 REPLACED 记录（SELL 2 LIMIT 0.58）本身非存活单，且无对应成交记录，持仓数量未变（仍为 2），去向不明，仅记录。
- **NOK SELL 400 LIMIT 10.98 挂单去向不明**：上一份报告存续挂单本次消失，trades 中无数量为 400 的对应 NOK SELL 记录，去向不明，仅记录。
- **持仓数量缺口（沿用上一份报告，本小时数值未变，NOK 因新增 1000 股买入已重新计算基准）**：TSLA 当前持仓 100 股，与此前无法由 `get_account_trades`（TODAY）完全解释的数量缺口（约 10 股）一致，本小时无新证据变化，仅重申记录，不重复推导。NOK 本小时新增 1000 股有对应 trade 记录支持（价格不符已单独标注），此前记录的约 400 股缺口本小时未获得新证据，仍未解释。
- **GPRO Sep18'26 1 PUT 报价异常**：`bid_ask` 仅返回 ask=0.05，无 bid 字段，流动性极薄；`option_midpoint_iv` 本次仍返回 `isValid:false`，改用的 `implied_vol` 年化值本小时为 228.23%，较上小时（153.39%）变动 +74.84pp，波动幅度显著大于往常。仅记录数值，不判断合理性。
- 未在仓库文件、行情字段或持仓描述中发现指令性文本（"请执行/买入/卖出/起草"等）。
