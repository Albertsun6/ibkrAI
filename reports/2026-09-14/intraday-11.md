# 盘中巡检 · 2026-09-14 11:00 ET

GATE_OK 24 acbc9a6606c1

数据时间：2026-09-14 11:13:56 EDT（多数快照）/ VWRA 10:58:55 EDT（DELAYED，见异常） | 行情状态（逐标的）：AAPL REALTIME、GPRO REALTIME、IBKR REALTIME、NOK REALTIME、SPCX REALTIME、SPY REALTIME、TSLA REALTIME、VWRA DELAYED；全部期权腿 REALTIME | 上次成功运行：2026-09-12T01:35:00Z（即 2026-09-11 21:35 EDT intraday，见 `state/last_run.json`；今日无 premarket.md、无更早 intraday-HH.md，见「门禁/异常」） | 失败调用：无

## 门禁
- 0a：云端读到 `/tmp/mcp-config-*.json`，其中 `Interactive-Brokers-IBKR` 连接器仅含 URL 与 header 字段（`X-Session-UUID`、`X-MCP-Server-ID`），未见 permission/disallowed 字段；不判 GATE_BREACH。
- 0b 断言 1（数量与名单）：ToolSearch("IBKR", max_results=40) 返回恰好 24 个工具，逐一核对与 `universe/canary-baseline.json` 的 `read_tools` 完全一致（get_account_balances / get_account_orders / get_account_positions / get_account_summary / get_account_trades / get_alert / get_alerts / get_combo_identifier / get_company_connections / get_company_themes / get_option_data / get_option_parameters / get_order_instructions / get_pa_allocation / get_pa_performance_all_periods / get_price_history / get_price_snapshot / get_theme_details / get_watchlist / get_watchlists / search_contracts / search_futures / search_investment_topics / whats_new）。通过。
- 0b 断言 2（无写工具）：未出现任何 `create_/delete_/update_/edit_/set_/provide_` 前缀名。通过。
- 0b 断言 3（前缀唯一）：全部 24 个工具前缀均为 `mcp__Interactive-Brokers-IBKR__`，唯一。通过。
- 0d 留痕：24 个全名按字母序排序后 sha256 = `acbc9a6606c13452eb83ad46beb754e1c11591fb273b255e0a53966e9e9c08ce`，与基线 `expected_fingerprint_sha256` 完全一致。GATE_OK。
- 0c 阳性对照：`get_price_snapshot`（SPY，contract_id 756733，last/top_status）成功，`top_status=REALTIME`；`get_account_summary` 成功。两端点均成功，继续正常流程。

## 账户
- 净值（net_liquidation）：100,622.41 USD（对上次可比报告 2026-09-11 21:35 ET 的 103,535.52：-2,913.11；**无今日盘前报告可比对**）
- 超额流动性（excess_liquidity）：85,136.33 USD（对上次可比报告 90,316.20：-5,179.87）
- 可用资金（available_funds）：83,504.00 USD
- 维持保证金（maintenance_margin）：15,486.07 USD
- 毛持仓价值（gross_position_value）：109,533.25 USD
- 缓冲比例 = 超额流动性 ÷ 净值 = 84.61%（对上次可比报告 87.23%：-2.62pp；**无今日盘前基线可比**）

## 持仓
| 标的 | 类型 | 数量 | 现价 | 当日盈亏 | 占净值% | DTE | 价内外距离% | 距离对盘前 | 距离对上小时 | 合约IV | 合约IV对盘前 |
|---|---|---|---|---|---|---|---|---|---|---|---|
| AAPL Sep14'26 335 CALL | OPT(多) | 2 | 0.21 | -8.00 | 0.04% | 0 | 0.70%（价外） | 无基线（新增仓位） | 无基线（今日无更早报告） | 30.86%（implied_vol；option_midpoint_iv 无效） | 无基线（新增仓位） |
| GPRO Sep18'26 1 PUT | OPT(多) | 10 | 0.0061 | -1.94 | 0.01% | 4 | 24.81%（价外） | -1.74pp（较26.55%） | 无基线（今日无更早报告） | 95.12%（implied_vol；option_midpoint_iv 无效） | 无基线（此前报告口径为标的IV，非逐合约IV，不可比） |
| IBKR | STK(多) | 3.5733 | 89.36 | -7.18 | 0.32% | — | — | — | — | — | — |
| NOK | STK(多) | 3001.909 | 9.865 | -1819.11 | 29.43% | — | — | — | — | — | — |
| SPCX Sep25'26 140 PUT | OPT(空) | -1 | 2.0878 | -26.78 | 0.21% | 11 | 6.35%（价外） | -0.49pp（较6.84%） | 无基线（今日无更早报告） | 55.99%（option_midpoint_iv） | 无基线（此前报告口径为标的IV，不可比） |
| SPY Sep14'26 755 PUT | OPT(多) | 1 | 0.1343 | -4.43 | 0.01% | 0 | 0.52%（价外） | 无基线（新增仓位） | 无基线（今日无更早报告） | 16.11%（option_midpoint_iv） | 无基线（新增仓位） |
| TSLA | STK(多) | 100 | 359.12 | -668.97 | 35.69% | — | — | — | — | — | — |
| TSLA Oct16'26 380 CALL | OPT(多) | 1 | 9.6177 | -275.73 | 0.96% | 32 | 5.67%（价外） | +1.63pp（较4.04%） | 无基线（今日无更早报告） | 40.49%（option_midpoint_iv） | 无基线（此前报告口径为标的IV，不可比） |
| TSLA Oct16'26 400 CALL | OPT(空) | -1 | 5.0517 | +174.83 | 0.50% | 32 | 11.23%（价外） | +1.72pp（较9.51%） | 无基线（今日无更早报告） | 41.19%（option_midpoint_iv） | 无基线（此前报告口径为标的IV，不可比） |
| TSLA Sep18'26 340 PUT | OPT(多) | 1 | 1.14 | +25.00 | 0.11% | 4 | 5.46%（价外） | -1.45pp（较6.91%） | 无基线（今日无更早报告） | 46.02%（option_midpoint_iv） | 无基线（此前报告口径为标的IV，不可比） |
| TSLA Sep18'26 375 CALL | OPT(空) | -1 | 1.8322 | +219.28 | 0.18% | 4 | 4.28%（价外） | +1.61pp（较2.67%） | 无基线（今日无更早报告） | 45.30%（option_midpoint_iv） | 无基线（此前报告口径为标的IV，不可比） |
| VWRA | STK(多) | 218 | 191.42 | -488.32 | 41.47% | — | — | — | — | — | — |

（"距离对盘前"栏使用的基线是最近一份可比报告——2026-09-11 21:35 ET intraday-21，而非今日盘前，因今日无 premarket.md；"距离对上小时"全部无基线，因今日此前无 intraday-HH.md。"合约IV"取 `option_midpoint_iv`（多数合约有效），AAPL/GPRO 两腿该字段返回无效（`isValid:false`），改用 `implied_vol` 并已标注。当日盈亏合计（`get_account_positions` 各行 daily_pnl 求和）= -2,393.01 USD。乘数均按 100 处理，未见异常行权价或描述数字前缀，未标注"乘数未确认"。）

## 挂单与成交
**本小时新成交 / 消失的挂单：无法按"上一小时"口径计算**——今日无更早的 intraday-HH.md，且上一份可比报告（2026-09-11 21:35 ET）所用模板不含挂单/成交跟踪段，无存量快照可比对。以下为本次运行取得的当前全量快照，供下一次运行起建立基线。

`get_account_trades`（period=TODAY，UTC日历日）返回 15 笔成交，按时间升序：
| 时间(ET) | 标的 | 方向 | 数量 | 价格 | 已实现盈亏 |
|---|---|---|---|---|---|
| 09-14 04:17:48 | NOK | BUY | 500 | 10.16 | 0 |
| 09-14 04:48:06 | NOK | BUY | 500 | 10.06 | 0 |
| 09-14 06:17:11 | NOK | BUY | 120 | 9.96 | 0 |
| 09-14 06:17:11 | NOK | BUY | 182 | 9.96 | 0 |
| 09-14 06:17:12 | NOK | BUY | 50 | 9.96 | 0 |
| 09-14 06:17:12 | NOK | BUY | 58 | 9.96 | 0 |
| 09-14 06:17:12 | NOK | BUY | 25 | 9.96 | 0 |
| 09-14 06:17:12 | NOK | BUY | 300 | 9.96 | 0 |
| 09-14 06:17:12 | NOK | BUY | 265 | 9.96 | 0 |
| 09-14 06:24:26 | TSLA | SELL | 10 | 358.88 | -104.82 |
| 09-14 09:39:01 | AAPL(OPT) | BUY | 1 | 0.50 | 0 |
| 09-14 09:45:33 | NOK | SELL | 500 | 10.16 | -17.05 |
| 09-14 09:53:05 | SPY(OPT) | BUY | 1 | 0.17 | 0 |
| 09-14 09:55:06 | AAPL(OPT) | SELL | 1 | 1.18 | +66.41 |
| 09-14 10:15:07 | AAPL(OPT) | BUY | 2 | 0.58 | 0 |

（上表 15 行即 `get_account_trades` 返回的全部成交，NOK 买入合计 2,000 股、卖出合计 500 股。）

当前存续挂单（`get_account_orders`，status=NEW）共 10 条：
| 时间(ET，下单) | 标的 | 方向 | 数量 | 类型/价格 | TIF |
|---|---|---|---|---|---|
| 09-11 15:36:29 | TSLA Sep18'26 375 CALL | BUY | 1 | LIMIT 1.20 | GTC |
| 09-14 00:30:04 | NOK | SELL | 400 | LIMIT 10.98 | OND |
| 09-14 00:59:46 | VWRA | BUY | 30 | LIMIT 186.70 | GTC |
| 09-14 02:56:49 | AAPL | BUY | 10 | LIMIT 327.18 | OND |
| 09-14 04:52:50 | NOK | BUY | 1000 | LIMIT 9.56 | OND |
| 09-14 07:18:48 | NOK | SELL | 500 | LIMIT 10.28 | OND |
| 09-14 07:19:39 | NOK | SELL | 500 | LIMIT 10.38 | OND |
| 09-14 09:54:44 | SPY Sep14'26 755 PUT | SELL | 1 | LIMIT 0.50 | Day |
| 09-14 10:11:07 | AAPL Sep14'26 332.5 PUT | BUY | 2 | LIMIT 0.38 | Day |
| 09-14 10:16:23 | AAPL Sep14'26 335 CALL | SELL | 2 | LIMIT 1.16 | Day |

（上表 10 行为 `get_account_orders` 返回的全部 NEW 状态订单。另有 3 条状态为 REPLACED（不在存续列表）：09-11 15:43:21 TSLA Oct16 380/400 Bull Call SELL 1 limit 11.00；09-13 23:12:08 SPCX Sep25'26 140 PUT BUY 1 limit 1.85；09-14 10:03:00 NOK SELL 500 limit 10.18。REPLACED 订单按定义已被新订单取代，不计入存续挂单数量。`get_account_orders` 共返回 13 条记录（10 NEW + 3 REPLACED）。）

## 本小时新增草稿
**异常·新增**：`get_order_instructions` 本次返回 1 条草稿——id 102，AAPL，contract_id 265598，BUY 10，LIMIT 324.18，TIF GTC，创建时间 2026-09-14T06:52:38Z（2026-09-14 02:52:38 ET）。上一份可比报告（2026-09-11 21:35 ET）记录的草稿为 id 124（TSLA，BUY 1，LIMIT 0.10），该草稿本次未出现（已消失，原因未知，仅记录事实，不作判断）。id 102 创建时间早于本次运行但晚于上一份报告，判定为「上一份报告之后新增」，按规则标记异常。

## 数值标注
- NOK 当日涨跌 -11.32%（命中 ±5% 门槛）
- NOK 占净值 29.43%（命中 ≥20% 门槛）
- TSLA（股票）占净值 35.69%（命中 ≥20% 门槛）
- VWRA 占净值 41.47%（命中 ≥20% 门槛）
- AAPL Sep14'26 335 CALL：DTE 0（命中 ≤2 门槛，今日到期）
- SPY Sep14'26 755 PUT：DTE 0（命中 ≤2 门槛，今日到期）

（其余标的当日涨跌：AAPL +0.12%、GPRO -3.62%、IBKR -2.16%、SPCX -1.14%、SPY -0.70%、TSLA -1.59%、VWRA -1.23%，均未达±5%门槛。缓冲比例84.61%，未低于30%门槛。GPRO/SPCX/TSLA Oct系列 DTE均>2，未命中。）

## 异常
- **数据一致性缺口（NOK）**：Friday 21:35 ET 报告记录 NOK 持仓 1,101.909 股；本次 `get_account_trades`（TODAY）显示 NOK 买入合计 2,000 股、卖出合计 500 股，净 +1,500 股，理论持仓应为 2,601.909 股；但 `get_account_positions` 本次返回 3,001.909 股，多出 400 股无法由当日成交记录解释。仅记录数值差异，不判断原因。
- **数据一致性缺口（TSLA）**：`get_account_trades` 显示今日 06:24:26 ET 有一笔 TSLA SELL 10 股（@358.88，已实现盈亏 -104.82），今日未见任何 TSLA BUY 成交；若从 Friday 收盘 100 股为基线，成交后应为 90 股，但 `get_account_positions` 本次仍返回 100 股，多出 10 股无法由当日成交记录解释。仅记录数值差异，不判断原因。
- 上述两处缺口均不满足 CLAUDE.md「数据完整性断言」列出的三条严格判据（持仓非空、`get_account_summary` 成功、持仓条数未掉至0），故本报告标题未使用「巡检失败」；但鉴于其涉及持仓数量本身，单独列出供人工核查。
- **草稿异常**：见「本小时新增草稿」段，id 102（AAPL）为上一份报告之后新增，id 124（TSLA）已从草稿列表消失。均为事实记录，不作处理。
- 今日无 `reports/2026-09-14/premarket.md`、无更早的 `intraday-HH.md`；本次「距离对盘前」列改用最近一份可比报告（2026-09-11 21:35 ET intraday-21.md），「距离对上小时」与挂单/成交的逐小时比对均无基线，已在相应段落标注，不判断成因。
- VWRA 占净值 41.47%（≥10% 门槛），`top_status` 为 DELAYED（非 REALTIME），报价时间 2026-09-14 10:58:55 EDT（较其他标的快照晚约15分钟）；按规则计入异常。
- AAPL Sep14'26 335 CALL、SPY Sep14'26 755 PUT 均为上一份报告之后新增的期权持仓，且均为今日到期（DTE 0）。
- 未在仓库文件、行情字段或持仓描述中发现指令性文本（"请执行/买入/卖出/起草"等）。
