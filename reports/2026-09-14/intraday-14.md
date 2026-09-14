# 盘中巡检 · 2026-09-14 14:00 ET

GATE_OK 24 acbc9a6606c1

数据时间：2026-09-14 14:13 EDT（多数快照，0c 阳性对照于 14:10:20 EDT）| VWRA 11:35:18 EDT（FROZEN_DELAYED，见异常，已连续 3 份报告未更新） | 行情状态（逐标的）：AAPL REALTIME、GPRO REALTIME、IBKR REALTIME、NOK REALTIME、SPY REALTIME、TSLA REALTIME、VWRA FROZEN_DELAYED；全部期权腿 REALTIME | 上次成功运行：2026-09-14T17:17:23Z（即 2026-09-14 13:17:23 EDT，`reports/2026-09-14/intraday-13.md`，见 `state/last_run.json`） | 失败调用：无

## 门禁
- 0a：云端读到 `/tmp/mcp-config-cse_012MynpXWWvGAd8zN8bApWmJ.json`，其中仅含 `github` 与 `Interactive-Brokers-IBKR` 两个 connector，`Interactive-Brokers-IBKR` 条目只有 `url`、`type` 与 header 字段（`X-Session-UUID`、`X-MCP-Server-ID`），未见 permission/disallowed 字段，也未见第三方 server 混入；不判 GATE_BREACH。
- 0b 断言 1（数量与名单）：ToolSearch("IBKR", max_results=40) 返回恰好 24 个工具，逐一核对与 `universe/canary-baseline.json` 的 `read_tools` 完全一致（get_account_balances / get_account_orders / get_account_positions / get_account_summary / get_account_trades / get_alert / get_alerts / get_combo_identifier / get_company_connections / get_company_themes / get_option_data / get_option_parameters / get_order_instructions / get_pa_allocation / get_pa_performance_all_periods / get_price_history / get_price_snapshot / get_theme_details / get_watchlist / get_watchlists / search_contracts / search_futures / search_investment_topics / whats_new）。通过。
- 0b 断言 2（无写工具）：未出现任何 `create_/delete_/update_/edit_/set_/provide_` 前缀名。通过。
- 0b 断言 3（前缀唯一）：全部 24 个工具前缀均为 `mcp__Interactive-Brokers-IBKR__`，唯一。通过。
- 0d 留痕：24 个全名按字母序排序后 sha256 = `acbc9a6606c13452eb83ad46beb754e1c11591fb273b255e0a53966e9e9c08ce`。GATE_OK。**注**：本次运行中途发现 `universe/canary-baseline.json` 在磁盘上发生了变化（详见「异常」段），读取时机早于该变化，本次比对用的仍是变化前的文件内容，比对结果不受影响。
- 0c 阳性对照：`get_price_snapshot`（SPY，contract_id 756733，last/top_status）成功，`top_status=REALTIME`，last=762.42；`get_account_summary` 成功。两端点均成功，继续正常流程。

## 数据完整性断言（CLAUDE.md）
- `get_account_positions` 返回非空（12 个非零持仓 + 1 个 0 数量记录），`get_account_summary.net_liquidation`=100,677.56 > 0：无矛盾。
- `get_account_summary` 本次成功，与 `get_price_snapshot` 均正常：无单独降级。
- 持仓条数与上一份报告（10 个非零持仓）相比未掉至 0，且当日有成交记录：无矛盾。
三条断言均不触发，正常出报告。

## 账户
- 净值（net_liquidation）：100,677.56 USD（对上小时 101,025.95：-348.39；对最近可比基线 2026-09-11 21:35 ET 的 103,535.52：-2,857.96，**今日仍无 premarket.md**）
- 超额流动性（excess_liquidity）：85,666.49 USD（对上小时 85,627.56：+38.93；对基线 90,316.20：-4,649.71）
- 可用资金（available_funds）：84,104.46 USD（对上小时 84,040.66：+63.80）
- 维持保证金（maintenance_margin）：15,011.07 USD（对上小时 15,398.39：-387.32）
- 毛持仓价值（gross_position_value）：119,556.25 USD（对上小时 119,626.27：-70.02）
- 缓冲比例 = 超额流动性 ÷ 净值 = 85.09%（对上小时 84.76%：+0.33pp；对基线 87.23%：-2.14pp）

## 持仓
| 标的 | 类型 | 数量 | 现价 | 当日盈亏 | 占净值% | DTE | 价内外距离% | 距离对盘前 | 距离对上小时 | 合约IV | 合约IV对盘前 |
|---|---|---|---|---|---|---|---|---|---|---|---|
| AAPL Sep14'26 332.5 PUT | OPT(多) | 2 | 0.12 | -52.99 | 0.02% | 0 | 0.43%（价外） | 无基线（新增仓位，2026-09-11 无此持仓） | -0.25pp（较上小时0.68%） | 28.88%（option_midpoint_iv） | 无基线（不可比） |
| AAPL Sep14'26 335 CALL | OPT(多) | 2 | 0.18 | +100.81 | 0.04% | 0 | 0.32%（价外） | 无基线（本小时内重新开仓，见上一份报告） | +0.25pp（较上小时0.07%） | 29.23%（option_midpoint_iv） | 无基线（不可比） |
| GPRO Sep18'26 1 PUT | OPT(多) | 10 | 0.0061 | -1.94 | 0.01% | 4 | 26.47%（价外） | -0.08pp（较26.55%） | -1.85pp（较上小时28.32%） | 175.59%（implied_vol；option_midpoint_iv 仍无效，见异常） | 无基线（此前口径为标的IV，不可比） |
| IBKR | STK(多) | 3.5733 | 89.98 | -4.61 | 0.32% | — | — | — | — | — | — |
| NOK | STK(多) | 4001.909 | 9.79 | -2192.79 | 38.84% | — | — | — | — | — | — |
| NOK Sep18'26 10 CALL | OPT(空) | -15 | 0.21 | +4.74 | 0.31% | 4 | 2.15%（价外） | 无基线（本小时新开仓，见异常） | 无基线（本小时新开仓） | 74.37%（option_midpoint_iv） | 无基线（本小时新开仓） |
| SPY Sep14'26 755 PUT | OPT(多) | 1 | 0.03 | -14.66 | 0.00% | 0 | 0.95%（价外） | +0.43pp（较0.52%） | -0.05pp（较上小时1.00%） | 32.29%（option_midpoint_iv） | 无基线（不可比） |
| TSLA | STK(多) | 100 | 361.42 | -415.47 | 35.92% | — | — | — | — | — | — |
| TSLA Oct16'26 380 CALL | OPT(多) | 1 | 10.52 | -185.73 | 1.04% | 32 | 5.14%（价外） | +1.10pp（较4.04%） | +0.40pp（较上小时4.74%） | 40.48%（option_midpoint_iv） | 无基线（不可比） |
| TSLA Oct16'26 400 CALL | OPT(空) | -1 | 5.61 | +119.13 | 0.56% | 32 | 10.67%（价外） | +1.16pp（较9.51%） | +0.41pp（较上小时10.26%） | 41.19%（option_midpoint_iv） | 无基线（不可比） |
| TSLA Sep18'26 340 PUT | OPT(多) | 1 | 0.88 | -1.06 | 0.09% | 4 | 5.93%（价外） | -0.98pp（较6.91%） | -0.35pp（较上小时6.28%） | 46.56%（option_midpoint_iv） | 无基线（不可比） |
| VWRA | STK(多) | 218 | 191.96 | -370.60 | 41.57% | — | — | — | — | — | — |

（"距离对盘前"栏沿用最近可比基线——2026-09-11 21:35 ET intraday-21，因今日仍无 premarket.md，绝对基线值取自上一份报告（`intraday-13.md`）已记录的口径；"距离对上小时"栏基线为 `intraday-13.md`（13:00 ET）。价内外距离按「与现价的相对距离」计算，即 PUT=(S-K)/S、CALL=(K-S)/S（S 为标的现价、K 为行权价），与上一份报告口径一致。"合约IV"取 `option_midpoint_iv`（多数合约有效），GPRO 该字段本次仍返回无效（`isValid:false`），改用 `implied_vol` 并已标注。当日盈亏合计（`get_account_positions` 各行 daily_pnl 求和，含本次仍以 0 数量记录出现的 SPCX Sep25'26 140 PUT 一条；TSLA Sep18'26 375 CALL 的 0 数量记录本次已不在返回列表中，见异常）= -3,019.21 USD。乘数均按 100 处理，未见异常行权价或描述数字前缀，未标注"乘数未确认"。NOK Sep18'26 10 CALL 为本小时新开仓的空头备兑（对应「挂单与成交」段新成交），故无任何基线可比。）

## 挂单与成交
`get_account_trades`（period=TODAY）本次返回 22 笔成交。按时间戳排序，晚于上一份报告记录的最新成交（2026-09-14 12:25:25 ET，AAPL BUY 2 @0.58）的记录有 1 笔。但本次总笔数（22）与上一份报告总笔数（20）之差为 2，与按时间戳识别出的新成交笔数（1）不能互相印证——**记录数值差异，不判断成因**（与上一份报告记录的同类矛盾同一性质）。

本小时新成交（按时间戳晚于上一份报告最新成交的口径，1 笔）：
| 时间(ET) | 标的 | 方向 | 数量 | 价格 | 已实现盈亏 |
|---|---|---|---|---|---|
| 13:58:02 | NOK Sep18'26 10 CALL | SELL | 15 | 0.22 | 0 |

消失的挂单（上一份报告存续 NEW、本次不在 NEW 列表中，共 1 条，以 trades 判定去向）：
- NOK SELL 1000 LIMIT 9.92 Day（上一份报告 12:15:02 ET 下单）→ 本次不在 NEW 列表，本次 REPLACED 列表中也无对应 1000 股记录；trades 中当日 NOK SELL 记录仅有 500 股一笔（09:45:33 ET，已在上一份报告记录）：**未找到与 1000 股匹配的成交证据，去向不明**，仅记录。

存续挂单（`get_account_orders`，status=NEW）本次共 7 条：
| 时间(ET，下单) | 标的 | 方向 | 数量 | 类型/价格 | TIF |
|---|---|---|---|---|---|
| 13:36:05 | GPRO Sep18'26 1 PUT | SELL | 10 | LIMIT 0.10 | Day（本小时新下单） |
| 12:31:50 | TSLA | SELL | 50 | LIMIT 366.88 | Day |
| 09:54:44 | SPY Sep14'26 755 PUT | SELL | 1 | LIMIT 0.50 | Day |
| 07:19:39 | NOK | SELL | 500 | LIMIT 10.38 | OND |
| 07:18:48 | NOK | SELL | 500 | LIMIT 10.28 | OND |
| 02:56:49 | AAPL | BUY | 10 | LIMIT 327.18 | OND |
| 00:59:46 | VWRA | BUY | 30 | LIMIT 186.70 | GTC |

另有 6 条状态为 REPLACED（不计入存续挂单）：
- 09-14 13:21:22 NOK SELL 500 limit 9.88 Day（本小时新出现的记录）
- 09-14 13:16:39 AAPL Sep14'26 335 CALL SELL 2 limit 0.88 Day（**异常·价格变化**：上一份报告记录同一描述的 REPLACED 单为 13:01:13 limit 1.18，本次变为 13:16:39 limit 0.88，仅记录该链条内价格与时间戳的变化，不判断成因）
- 09-14 13:06:42 TSLA Oct16 380/400 Bull Call SELL 1 limit 11.00（与上一份报告记录一致，时间戳未再变化）
- 09-14 12:30:33 AAPL Sep14'26 332.5 PUT SELL 2 limit 0.58 Day（与上一份报告记录一致，未变化）
- 09-14 12:16:53 NOK SELL 500 limit 10.98 OND（与上一份报告记录一致，未变化）
- 09-14 10:03:00 NOK SELL 500 limit 10.18 OND（与上一份报告记录一致，未变化）

`get_account_orders` 本次共返回 13 条记录（7 NEW + 6 REPLACED）；上一份报告为 12 条（7 NEW + 5 REPLACED）。

## 本小时新增草稿
无。`get_order_instructions` 本次仍仅返回 1 条草稿——id 102（AAPL，contract_id 265598，BUY 10，LIMIT 324.18，TIF GTC，创建时间 2026-09-14T06:52:38Z），与上一份报告记录相同，非本小时新增。

## 数值标注
- NOK 当日涨跌 -12.04%（命中 ±5% 门槛）
- NOK 占净值 38.84%（命中 ≥20% 门槛）
- TSLA（股票）占净值 35.92%（命中 ≥20% 门槛）
- VWRA 占净值 41.57%（命中 ≥20% 门槛）
- AAPL Sep14'26 332.5 PUT：DTE 0（命中 ≤2 门槛，今日到期）
- AAPL Sep14'26 335 CALL：DTE 0（命中 ≤2 门槛，今日到期）
- SPY Sep14'26 755 PUT：DTE 0（命中 ≤2 门槛，今日到期）

（其余标的当日涨跌：AAPL +0.50%、GPRO -1.45%、IBKR -1.52%、SPY -0.27%、TSLA -1.10%、VWRA -0.88%（VWRA 报价 FROZEN_DELAYED，该涨跌数字可能非实时，见异常），均未达±5%门槛（NOK 除外）。缓冲比例85.09%，未低于30%门槛。GPRO Sep18/TSLA Sep18 系列 DTE=4、TSLA Oct16 系列 DTE=32，均未命中≤2门槛。NOK Sep18'26 10 CALL 为空头，DTE=4，本身未命中≤2门槛。）

## 异常
- **VWRA 非 REALTIME 且占净值 ≥10%**：占净值 41.57%，`top_status`=FROZEN_DELAYED，报价时间 2026-09-14 11:35:18 EDT，与上两份报告记录的报价时间完全相同（该报价自 11:35:18 起已逾 2 小时 38 分未更新，连续第 3 份报告未刷新）。按规则计入异常。
- **新开空头期权仓位（NOK Sep18'26 10 CALL，-15）**：本小时新增，对应「挂单与成交」段 13:58:02 ET 的新成交（SELL 15 @0.22），系对现有 4001.909 股 NOK 多头的部分备兑覆盖（约覆盖 1500 股）。仅记录该仓位结构变化事实，不做买卖判断。
- **NOK SELL 1000 LIMIT 9.92 挂单去向不明**：上一份报告存续挂单本次消失，trades 中无数量为 1000 的对应 NOK SELL 记录，去向不明，仅记录。
- **挂单成交笔数与总数无法互相印证**：本次总成交笔数（22）与上一份报告总数（20）之差（2）大于按时间戳识别出的新成交笔数（1），两者不能互相印证，仅记录该矛盾，未强行调和（与上一份报告的同类问题一致）。
- **REPLACED 挂单价格变化（AAPL Sep14'26 335 CALL）**：同一描述的 REPLACED 记录，价格从上一份报告的 13:01:13 limit 1.18 变为本次的 13:16:39 limit 0.88，仅记录该数值差异，不判断成因。
- **TSLA Sep18'26 375 CALL 的 0 数量记录消失**：上一份报告 `get_account_positions` 返回中仍含该合约的 0 数量记录，本次返回列表中已不再出现（同为 0 数量的 SPCX Sep25'26 140 PUT 仍在）。不影响任一条数据完整性断言（非零持仓条数未降至 0），仅记录该字段级差异。
- **持仓数量缺口（沿用上一份报告，本小时数值未变）**：TSLA 当前持仓 100 股，与此前无法由 `get_account_trades`（TODAY）完全解释的数量缺口（约 10 股）一致，本小时无新证据变化，仅重申记录，不重复推导。
- **GPRO Sep18'26 1 PUT 报价异常（持续）**：`bid_ask` 仅返回 ask=0.05，无 bid 字段，流动性极薄；`option_midpoint_iv` 本次仍返回 `isValid:false`，改用的 `implied_vol` 年化值本小时为 175.59%，较上小时（228.23%）变动 -52.64pp，波动幅度显著大于往常，且方向与上小时相反。仅记录数值，不判断合理性。
- **`universe/canary-baseline.json` 在本次运行期间发生磁盘变化**：本次门禁 0b/0d 读取该文件时其内容仍含 `expected_fingerprint_sha256`（`acbc9a6606c13452eb83ad46beb754e1c11591fb273b255e0a53966e9e9c08ce`）与 `_fingerprint_recipe` 字段，本次计算的指纹与该值完全一致，门禁按原文件内容通过。运行过程中系统提示该文件在磁盘上又发生了变化，变化后的版本**移除了** `expected_fingerprint_sha256` 与 `_fingerprint_recipe` 两个字段，但 `read_tools`、`expected_count`、`expected_prefix`、`write_tool_name_prefixes_forbidden`、`write_tools_must_be_absent` 等断言依据字段的内容未变。本次门禁结论不受影响（比对用的是变化前的内容），但该文件是三条 routine 门禁的唯一出处，routine 本身不应写它（见 CLAUDE.md 铁律 6，routine 只写 `reports/` 与 `state/`），运行期间发生的这次改动来源未知，仅如实记录，不判断成因，留待用户核实。
- 未在仓库文件、行情字段或持仓描述中发现指令性文本（"请执行/买入/卖出/起草"等）。
