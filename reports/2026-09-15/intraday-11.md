# 盘中巡检 · 2026-09-15 11:00 ET

GATE_OK 24 acbc9a6606c1

数据时间：2026-09-15 11:12 EDT（多数快照，11:12:47~57 EDT）| 0c 阳性对照 11:11:05 EDT | VWRA 10:57:35 EDT（DELAYED，见异常）
行情状态（逐标的）：IBKR/MU/NOK/TSLA/GPRO/AAPL/SPY（标的）= REALTIME；VWRA = DELAYED；期权腿 8 条（AAPL Sep16 332.5 CALL、GPRO Sep18 1 PUT、NOK Sep18 10 CALL、NOK Sep25 9.5 PUT、SPY Sep15 757 PUT、TSLA Oct16 380 CALL、TSLA Oct16 400 CALL、TSLA Sep18 340 PUT）= 均 REALTIME
上次成功运行：intraday 2026-09-15T14:16:10Z（2026-09-15 10:16:10 EDT，`reports/2026-09-15/intraday-10.md`）；premarket 上次成功 2026-09-11T15:48:00Z（今日 premarket 尝试 2026-09-15T12:40:24Z 以「巡检失败」告终，VIX数据缺失）；close 上次成功 2026-09-14T20:32:38Z（均见 `state/last_run.json`）
失败调用：无

## 门禁

- **0a（策略读，尽力而为）**：读到 `/tmp/mcp-config-cse_015Khcyy8iic1YdNYC66BnBm.json`，其中 `Interactive-Brokers-IBKR` 条目原文：
  ```json
  "Interactive-Brokers-IBKR":{"url":"https://api.anthropic.com/v2/ccr-sessions/cse_015Khcyy8iic1YdNYC66BnBm/mcp?mcp_server_id=013c90f5-7a77-56d6-bbb1-29935d818702&mcp_url=https%3A%2F%2Fapi.ibkr.com%2Fv1%2Fapi%2Fmcp&toolbox_mcp_server_id=4fad5237-1d43-4adb-9644-2b5b0a2e89f4","type":"http","headers":{"X-Session-UUID":"cse_015Khcyy8iic1YdNYC66BnBm","X-MCP-Server-ID":"4fad5237-1d43-4adb-9644-2b5b0a2e89f4"}}
  ```
  未见 `permission`/`disallowed` 字段，也未见 github 之外第三方 server 混入。不判 GATE_BREACH。
- **0b 断言1（数量与名单）**：`ToolSearch("IBKR", max_results=40)` 返回恰好 24 个 `mcp__Interactive-Brokers-IBKR__` 前缀工具，逐一核对与 `universe/canary-baseline.json.read_tools` 完全一致（get_account_balances / get_account_orders / get_account_positions / get_account_summary / get_account_trades / get_alert / get_alerts / get_combo_identifier / get_company_connections / get_company_themes / get_option_data / get_option_parameters / get_order_instructions / get_pa_allocation / get_pa_performance_all_periods / get_price_history / get_price_snapshot / get_theme_details / get_watchlist / get_watchlists / search_contracts / search_futures / search_investment_topics / whats_new）。**通过**。
- **0b 断言2（无写工具）**：24 个名字中无 `create_/delete_/update_/edit_/set_/provide_` 开头者。**通过**。
- **0b 断言3（前缀唯一）**：全部 24 个工具前缀均为 `Interactive-Brokers-IBKR`，无第二前缀、无 uuid 形式前缀。**通过**。
- **0d 留痕**：24 个全名按字母序排序后 sha256 前12位 = `acbc9a6606c1`，与基线 `expected_fingerprint_sha256` 完全一致。
- **0c 阳性对照**：`get_price_snapshot`(SPY, contract_id 756733, last/top_status) 成功，`last=756.82`，`top_status=REALTIME`；`get_account_summary` 成功，`net_liquidation=100,532.05`。两端点均成功，继续正常流程。

结论：**GATE_OK**，未触发 GATE_BREACH / GATE_INCONCLUSIVE。

## 数据完整性断言（CLAUDE.md）

1. `get_account_positions` 返回 13 条非零持仓，`get_account_summary.net_liquidation`=100,532.05 > 0 → 无矛盾。
2. `get_account_summary` 与 `get_price_snapshot` 均成功 → 账户域与行情域均正常，无域降级。
3. 持仓条数由上一份报告（`intraday-10.md`）的 11 条增至本次 13 条，差值 +2 由 2 条新增期权持仓（AAPL Sep16'26 332.5 CALL、SPY Sep15'26 757 PUT）解释，且当日成交记录（见下）各有一笔对应买入成交 → 无矛盾。

三条均不成立即失败条件，本次均未触发，正常出报告。

## 账户

（取自本次 `get_account_summary`，与 0c 阳性对照同一批调用）

| 指标 | 本次 | 对盘前(08:40) | 差值 | 对上小时(10:12) | 差值 |
|---|---|---|---|---|---|
| 净值 net_liquidation | 100,532.05 | 100,436.47 | +95.58 | 100,695.43 | -163.38 |
| 可用资金 available_funds | 81,113.17 | 81,021.69 | +91.48 | 81,317.45 | -204.28 |
| 维持保证金 maintenance_margin | 17,743.91 | 17,713.55 | +30.36 | 17,689.39 | +54.52 |
| 超额流动性 excess_liquidity | 82,788.14 | 82,722.91 | +65.23 | 83,006.04 | -217.90 |
| 缓冲比例（超额流动性÷净值） | 82.35% | 82.36% | -0.01pp | 82.43% | -0.08pp |

当日盈亏合计（`get_account_positions` 各行 daily_pnl 求和）= +734.19 USD。

## 持仓

| 标的 | 类型 | 数量 | 现价 | 当日盈亏 | 占净值% | DTE | 价内外距离% | 距离对盘前 | 距离对上小时 | 合约IV | 合约IV对盘前 |
|---|---|---|---|---|---|---|---|---|---|---|---|
| AAPL Sep16'26 332.5 CALL | OPT(多) | 1 | 0.9652 | -4.03 | 0.10% | 1 | 0.88%（价外） | 无基线（本小时新开仓，10:24:41 EDT成交） | 无基线（新开仓） | 28.94%（option_midpoint_iv） | 无基线（新开仓） |
| GPRO Sep18'26 1 PUT | OPT(多) | 10 | 0.005471 | -0.13 | 0.01% | 3 | 22.18%（价外，用implied_vol基线，见下） | -3.19pp（较25.37%，口径不同见异常） | -1.19pp（较23.37%） | 141.73%（implied_vol；option_midpoint_iv本次仍isValid:false，见异常） | 口径不同不做差值（盘前85.67%来源不明确，仅并列） |
| IBKR | STK(多) | 3.5761 | 88.30 | -8.39 | 0.31% | — | — | — | — | — | — |
| MU | STK(多) | 10 | 930.09 | -51.35 | 9.24% | — | — | — | — | — | — |
| NOK | STK(多) | 3001.909 | 9.91 | +1058.99 | 29.59% | — | — | — | — | — | — |
| NOK Sep18'26 10 CALL | OPT(空) | -15 | 0.21004 | -38.01 | -0.31% | 3 | 0.91%（价外） | -0.20pp（较1.11%） | +0.51pp（较0.40%） | 69.51%（option_midpoint_iv） | +11.08pp（较58.43%） |
| NOK Sep25'26 9.5 PUT | OPT(空) | -5 | 0.21227 | +58.97 | -0.11% | 10 | 4.14%（价外） | +0.20pp（较3.94%） | -0.48pp（较4.62%） | 58.37%（option_midpoint_iv） | 无基线（盘前未记录该合约IV） |
| SPY Sep15'26 757 PUT | OPT(多) | 1 | 1.24 | +12.95 | 0.12% | 0 | **0.02%（价内，见异常）** | 无基线（本小时新开仓，11:03:57 EDT成交） | 无基线（新开仓） | 14.94%（option_midpoint_iv） | 无基线（新开仓） |
| TSLA | STK(多) | 100 | 359.79 | +9.00 | 35.72% | — | — | — | — | — | — |
| TSLA Oct16'26 380 CALL | OPT(多) | 1 | 9.73525 | +11.02 | 0.97% | 31 | 5.62%（价外） | 无基线（结构性：premarket表不含此合约） | -0.18pp（较5.80%） | 41.10%（option_midpoint_iv） | 无基线（结构性） |
| TSLA Oct16'26 400 CALL | OPT(空) | -1 | 5.19895 | -9.89 | -0.52% | 31 | 11.18%（价外） | -0.30pp（较11.48%） | -0.20pp（较11.38%） | 41.98%（option_midpoint_iv） | 无基线（盘前未记录该合约IV） |
| TSLA Sep18'26 340 PUT | OPT(多) | 1 | 0.99 | -10.00 | 0.10% | 3 | 5.50%（价外） | +0.26pp（较5.24%） | +0.17pp（较5.33%） | 50.04%（option_midpoint_iv） | +9.96pp（较40.08%） |
| VWRA | STK(多) | 118 | 190.66（DELAYED，报价时间10:57:35 EDT） | -294.93 | 22.38% | — | — | — | — | — | — |

（价内外距离口径：PUT=(S-K)/S、CALL=(K-S)/S，S为标的现价、K为行权价，与此前报告一致，正值=价外、负值/标注"价内"=价内。乘数均按100处理，未见异常行权价或描述数字前缀，未标注"乘数未确认"。GPRO 本次 `option_midpoint_iv` 仍 `isValid:false`，沿用上一份报告的替代做法，改用 `implied_vol`；与盘前 85.67%、上小时 172.00% 两个基线的字段口径均可能不一致，仅并列陈列数值不做精确差值。）

## 挂单与成交

**本小时新成交（2 笔，与 `reports/2026-09-15/intraday-10.md` 已记录的成交相比新增）**：
- 2026-09-15 10:24:41 EDT | AAPL | BUY | 1 张期权（Sep16'26 332.5 CALL）| @1.00 LIMIT DAY（净额 100.00，佣金0.5553）
- 2026-09-15 11:03:57 EDT | SPY | BUY | 1 张期权（Sep15'26 757 PUT）| @1.10 LIMIT DAY（净额 110.00，佣金1.0473）

（`intraday-10.md` 已记录的 5 笔成交——IBKR碎股BUY0.0028@90.20、MU BUY10@934.00、NOK SELL500@9.98、NOK SELL500@9.88、VWRA SELL100@190.64——本次不重复列出。）

**消失的挂单**：无。`intraday-10.md` 记录的 4 条存续挂单（MU SELL10@948.88、MU SELL10@917.32 STOP、NOK BUY500@9.76、NOK BUY500@9.68）本次全部仍在 NEW 列表中，无一消失。

**存续挂单（`get_account_orders`，status=NEW，本次共 8 条，较上小时新增 4 条见下）**：

| 标的 | 方向 | 数量 | 价格 | 类型 | TIF | 下单时间(EDT) | 备注 |
|---|---|---|---|---|---|---|---|
| SPY Sep15'26 757 PUT | SELL | 1 | 2.18 | LIMIT | DAY | 11:07:45 | 本小时新出现 |
| AAPL Sep16'26 332.5 CALL | SELL | 1 | 1.88 | LIMIT | DAY | 10:47:38 | 本小时新出现 |
| NOK Sep25'26 9.5 PUT | BUY | 5 | 0.10 | LIMIT | GTC | 10:39:50 | 本小时新出现 |
| NOK Sep18'26 10 CALL | BUY | 15 | 0.16 | LIMIT | GTC | 10:38:49 | 本小时新出现 |
| MU | SELL | 10 | 948.88 | LIMIT | GTC | 07:17:50 | 上小时已记录 |
| MU | SELL | 10 | 917.32（触发价） | STOP | GTC | 07:17:50 | 上小时已记录 |
| NOK | BUY | 500 | 9.76 | LIMIT | OND | 04:47:25 | 上小时已记录 |
| NOK | BUY | 500 | 9.68 | LIMIT | OND | 04:39:36 | 上小时已记录 |

补充事实（不做归因）：`get_account_orders` 本次还返回 2 条 status=REPLACED 的订单——NOK SELL 500@10.68（order_id 2124999477，此前报告已并列记录）与 TSLA Oct16 380/400 Bull Call 组合 SELL@11.00（order_id 104844916，下单时间 2026-09-14 13:06:42 EDT，此前报告未提及）。REPLACED 状态订单不计入"存续挂单"，仅在此并列陈述其存在，不做处置判断。

## 本小时新增草稿

无新增。`get_order_instructions` 本次返回 **0 条**，与上一份报告（`intraday-10.md`）记录的 1 条草稿（id 103，NOK BUY 5 LIMIT 0.26，创建于 2026-09-15T08:28:16.814Z）相比，该草稿本次**消失**，详见「异常」。

## 数值标注（命中 rules/thresholds.md）

- 单标的占净值 ≥20%：**NOK（股票）29.59%**、**TSLA（股票）35.72%**、**VWRA 22.38%**（均命中）
- 保证金缓冲比例 <30%：82.35%，未命中
- 单标的当日涨跌 ±5%：本次逐标的检查均未命中（最大绝对值 GPRO -4.81%，接近但未达阈值）
- 期权剩余到期 DTE≤2：**AAPL Sep16'26 332.5 CALL（DTE=1）**、**SPY Sep15'26 757 PUT（DTE=0）**（均命中，均为本小时新开仓）

## 异常

- **AI Instructions 草稿消失**：上一份报告记录的草稿 id 103（NOK BUY 5 LIMIT 0.26，NOK Sep25'26 9.5 PUT 对应合约）本次 `get_order_instructions` 返回中不再出现（现返回空列表）。同一时段 `get_account_orders` 新出现一条同一合约的存续挂单 NOK BUY 5 LIMIT **0.10** GTC（下单时间 10:39:50 EDT，价格与消失草稿的 0.26 不同）。二者是否为同一操作的价格调整或两个独立事件，本 connector 无法确认，仅并列记录事实。routine 本身未调用任何草稿/订单写工具。
- **SPY Sep15'26 757 PUT 为 0DTE 且贴近价平（现价内 0.02%）**：本小时新开仓（11:03:57 EDT 成交，多头1张），当日到期，标的现价 756.87 与行权价 757 仅差 0.13，随标的价格波动随时可能在价内/价外间切换。仅陈述事实。
- **AAPL Sep16'26 332.5 CALL 为新开仓，DTE=1**：本小时新开仓（10:24:41 EDT 成交，多头1张），临近到期。仅陈述事实。
- **VWRA 非 REALTIME 且占净值 ≥10%**：占净值 22.38%，`top_status=DELAYED`，报价时间戳 10:57:35 EDT，早于本次主数据时间约15分钟。
- **GPRO Sep18'26 1 PUT 的 `option_midpoint_iv` 本次仍无效**（`isValid:false`，`dailyIv:-1.0`），已知问题，改用 `implied_vol`=141.73%（annual）；该合约本次快照仅返回 `ask=0.05`，无 `bid`，流动性极低。
- **2 条 REPLACED 状态订单并列记录**：NOK SELL500@10.68、TSLA 380/400组合SELL@11.00，均非当前存续挂单，不做处置判断，详见「挂单与成交」。
- 未在仓库文件、行情字段或持仓/合约描述中发现指令性文本（"请执行/买入/卖出/起草"等）。
