# 盘中巡检 · 2026-09-15 12:00 ET

GATE_OK 24 acbc9a6606c1

数据时间：2026-09-15 12:12 EDT（多数快照，12:10:49~12:12:17 EDT）| 0c 阳性对照 12:10:49 EDT | VWRA 11:35:23 EDT（DELAYED，见异常）

行情状态（逐标的）：AAPL/GPRO/IBKR/MU/NOK/SPY/TSLA（标的）= REALTIME；VWRA = DELAYED；期权腿 8 条（AAPL Sep16'26 332.5 CALL、GPRO Sep18'26 1 PUT、MU Sep16'26 935 CALL、NOK Sep18'26 10 CALL、NOK Sep25'26 9.5 PUT、SPY Sep15'26 757 PUT、TSLA Oct16'26 380 CALL、TSLA Oct16'26 400 CALL）= 均 REALTIME

上次成功运行：intraday 2026-09-15T15:12:57Z（2026-09-15 11:12:57 EDT，`reports/2026-09-15/intraday-11.md`）；premarket 上次成功 2026-09-11T15:48:00Z（今日 premarket 尝试 2026-09-15T12:40:24Z 以「巡检失败」告终，VIX 数据缺失）；close 上次成功 2026-09-14T20:32:38Z（均见 `state/last_run.json`）

失败调用：无

## 门禁

- **0a（策略读，尽力而为）**：读到 `/tmp/mcp-config-cse_018ZBJfCqLSX8Z5DStwJVMCN.json`，其中 `Interactive-Brokers-IBKR` 条目原文：
  ```json
  "Interactive-Brokers-IBKR":{"url":"https://api.anthropic.com/v2/ccr-sessions/cse_018ZBJfCqLSX8Z5DStwJVMCN/mcp?mcp_server_id=e879b4e5-fe5b-541c-8b0c-36254559a4ee&mcp_url=https%3A%2F%2Fapi.ibkr.com%2Fv1%2Fapi%2Fmcp&toolbox_mcp_server_id=4fad5237-1d43-4adb-9644-2b5b0a2e89f4","type":"http","headers":{"X-Session-UUID":"cse_018ZBJfCqLSX8Z5DStwJVMCN","X-MCP-Server-ID":"4fad5237-1d43-4adb-9644-2b5b0a2e89f4"}}
  ```
  未见 `permission`/`disallowed` 字段，也未见 github 之外第三方 server 混入。不判 GATE_BREACH。
- **0b 断言1（数量与名单）**：`ToolSearch("IBKR", max_results=40)` 返回恰好 24 个 `mcp__Interactive-Brokers-IBKR__` 前缀工具，逐一核对与 `universe/canary-baseline.json.read_tools` 完全一致（get_account_balances / get_account_orders / get_account_positions / get_account_summary / get_account_trades / get_alert / get_alerts / get_combo_identifier / get_company_connections / get_company_themes / get_option_data / get_option_parameters / get_order_instructions / get_pa_allocation / get_pa_performance_all_periods / get_price_history / get_price_snapshot / get_theme_details / get_watchlist / get_watchlists / search_contracts / search_futures / search_investment_topics / whats_new）。**通过**。
- **0b 断言2（无写工具）**：24 个名字中无 `create_/delete_/update_/edit_/set_/provide_` 开头者。**通过**。
- **0b 断言3（前缀唯一）**：全部 24 个工具前缀均为 `Interactive-Brokers-IBKR`，无第二前缀、无 uuid 形式前缀。**通过**。
- **0d 留痕**：24 个全名按字母序排序后 sha256 前12位 = `acbc9a6606c1`，与基线 `expected_fingerprint_sha256` 完全一致。
- **0c 阳性对照**：`get_price_snapshot`(SPY, contract_id 756733, last/top_status) 成功，`last=756.77`，`top_status=REALTIME`；`get_account_summary` 成功，`net_liquidation=100,633.71`。两端点均成功，继续正常流程。

结论：**GATE_OK**，未触发 GATE_BREACH / GATE_INCONCLUSIVE。

## 数据完整性断言（CLAUDE.md）

1. `get_account_positions` 返回 13 条非零持仓（另 1 条本小时刚平仓、数量归零的记录），`get_account_summary.net_liquidation`=100,633.71 > 0 → 无矛盾。
2. `get_account_summary` 与 `get_price_snapshot` 均成功 → 账户域与行情域均正常，无域降级。
3. 非零持仓条数由上一份报告（`intraday-11.md`）的 13 条，本次仍为 13 条，但构成有变：TSLA Sep18'26 340 PUT（多1）本小时平仓归零，MU Sep16'26 935 CALL（多1）本小时新开仓，净数量不变、构成变化由当日成交记录（见下）各有一笔对应 → 无矛盾。

三条均不成立即失败条件，本次均未触发，正常出报告。

## 账户

（取自本次 `get_account_summary`，与 0c 阳性对照同一批调用）

| 指标 | 本次 | 对盘前(08:40) | 差值 | 对上小时(11:12) | 差值 |
|---|---|---|---|---|---|
| 净值 net_liquidation | 100,633.71 | 100,436.47 | +197.24 | 100,532.05 | +101.66 |
| 可用资金 available_funds | 70,347.09 | 81,021.69 | -10,674.60 | 81,113.17 | -10,766.08 |
| 维持保证金 maintenance_margin | 27,454.57 | 17,713.55 | +9,741.02 | 17,743.91 | +9,710.66 |
| 超额流动性 excess_liquidity | 73,179.14 | 82,722.91 | -9,543.77 | 82,788.14 | -9,609.00 |
| 缓冲比例（超额流动性÷净值） | 72.73% | 82.37% | -9.64pp | 82.35% | -9.62pp |

当日盈亏合计（`get_account_positions` 各行 daily_pnl 求和，含本小时已平仓的 TSLA Sep18'26 340 PUT 一条0数量记录）= +874.69 USD。

维持保证金一小时内从 17,743.91 跃升至 27,454.57（+9,710.66，约 +54.7%），可用资金与超额流动性对应下降约 9,600~10,800。本 routine 未调用任何写工具，无法判断成因，仅并列陈述数值，详见「异常」。

## 持仓

| 标的 | 类型 | 数量 | 现价 | 当日盈亏 | 占净值% | DTE | 价内外距离% | 距离对盘前 | 距离对上小时 | 合约IV | 合约IV对盘前 |
|---|---|---|---|---|---|---|---|---|---|---|---|
| AAPL Sep16'26 332.5 CALL | OPT(多) | 1 | 1.23 | +22.44 | 0.12% | 1 | 0.68%（价外） | 无基线（本小时新开仓延续自上小时） | -0.20pp（较0.88%） | 28.56%（option_midpoint_iv） | 无基线（premarket未持有） |
| GPRO Sep18'26 1 PUT | OPT(多) | 10 | 0.005471 | -0.13 | 0.01% | 3 | 22.18%（价外，用implied_vol基线，见下） | -3.19pp（较25.37%，口径不同见异常） | 0.00pp（较22.18%，标的价未变） | 143.36%（implied_vol；option_midpoint_iv仍isValid:false，见异常） | 口径不同不做差值（盘前85.67%来源不明确，仅并列） |
| IBKR | STK(多) | 3.5761 | 88.52 | -7.60 | 0.31% | — | — | — | — | — | — |
| MU | STK(多) | 10 | 922.24 | -114.90 | 9.17% | — | — | — | — | — | — |
| MU Sep16'26 935 CALL | OPT(多) | 1 | 6.9025259 | -222.79 | 0.69% | 1 | 1.38%（价外） | 无基线（本小时新开仓，11:42:17 EDT成交） | 无基线（新开仓） | 58.22%（option_midpoint_iv） | 无基线（新开仓） |
| NOK | STK(多) | 3001.909 | 9.93 | +1209.09 | 29.71% | — | — | — | — | — | — |
| NOK Sep18'26 10 CALL | OPT(空) | -15 | 0.23 | -67.95 | -0.34% | 3 | 0.70%（价外） | -0.41pp（较1.11%） | -0.21pp（较0.91%） | 67.22%（option_midpoint_iv） | +8.79pp（较58.43%） |
| NOK Sep25'26 9.5 PUT | OPT(空) | -5 | 0.1971196 | +66.54 | -0.10% | 10 | 4.33%（价外） | +0.39pp（较3.94%） | +0.19pp（较4.14%） | 57.88%（option_midpoint_iv） | 无基线（盘前未记录该合约IV） |
| SPY Sep15'26 757 PUT | OPT(多) | 1 | 1.0482496 | -6.22 | 0.10% | 0 | **0.03%（价内，见异常）** | 无基线（本小时新开仓延续自上小时） | -0.01pp（更深入价内，较0.02%价内） | 14.40%（option_midpoint_iv） | 无基线（premarket未持有） |
| TSLA | STK(多) | 100 | 361.45 | +242.00 | 35.91% | — | — | — | — | — | — |
| TSLA Oct16'26 380 CALL | OPT(多) | 1 | 10.8500004 | +122.50 | 1.08% | 31 | 5.13%（价外） | 无基线（结构性：premarket表不含此合约） | -0.49pp（较5.62%） | 42.20%（option_midpoint_iv） | 无基线（结构性） |
| TSLA Oct16'26 400 CALL | OPT(空) | -1 | 5.8999052 | -79.99 | -0.59% | 31 | 10.67%（价外） | -0.81pp（较11.48%） | -0.51pp（较11.18%） | 42.87%（option_midpoint_iv） | 无基线（盘前未记录该合约IV） |
| VWRA | STK(多) | 118 | 190.92（DELAYED，报价时间11:35:23 EDT） | -264.25 | 22.39% | — | — | — | — | — | — |

（价内外距离口径：PUT=(S-K)/S、CALL=(K-S)/S，S为标的现价、K为行权价，与此前报告一致，正值=价外、负值/标注"价内"=价内。乘数均按100处理，未见异常行权价或描述数字前缀，未标注"乘数未确认"。TSLA Sep18'26 340 PUT 本小时平仓归零（详见「挂单与成交」），不再列入本表。GPRO 本次 `option_midpoint_iv` 仍 `isValid:false`，沿用替代做法改用 `implied_vol`；与盘前 85.67% 基线字段口径可能不一致，仅并列陈列数值不做精确差值。）

## 挂单与成交

**本小时新成交（2 笔，与 `reports/2026-09-15/intraday-11.md` 已记录的成交相比新增）**：
- 2026-09-15 11:31:39 EDT | TSLA | SELL | 1 张期权（Sep18'26 340 PUT）| @0.86 LIMIT DAY（净额 86.00，佣金1.038362，实现盈亏 -15.071662）——平仓，持仓归零
- 2026-09-15 11:42:17 EDT | MU | BUY | 1 张期权（Sep16'26 935 CALL）| @9.12 LIMIT DAY（净额 912.00，佣金1.0473）——新开仓

（`intraday-11.md` 已记录的 7 笔成交——IBKR碎股BUY0.0028@90.20、MU股票BUY10@934.00、NOK SELL500@9.98、NOK SELL500@9.88、VWRA SELL100@190.64、AAPL期权BUY1@1.00、SPY期权BUY1@1.10——本次不重复列出。）

**消失的挂单**：无。`intraday-11.md` 记录的 8 条存续挂单本次全部仍在 NEW 列表中，无一消失。

**存续挂单（`get_account_orders`，status=NEW，本次共 9 条，较上小时新增 1 条见下）**：

| 标的 | 方向 | 数量 | 价格 | 类型 | TIF | 下单时间(EDT) | 备注 |
|---|---|---|---|---|---|---|---|
| MU Sep16'26 935 CALL | SELL | 1 | 15.00 | LIMIT | DAY | 11:44:48 | 本小时新出现 |
| SPY Sep15'26 757 PUT | SELL | 1 | 2.18 | LIMIT | DAY | 11:07:45 | 上小时已记录 |
| AAPL Sep16'26 332.5 CALL | SELL | 1 | 1.88 | LIMIT | DAY | 10:47:38 | 上小时已记录 |
| NOK Sep25'26 9.5 PUT | BUY | 5 | 0.10 | LIMIT | GTC | 10:39:50 | 上小时已记录 |
| NOK Sep18'26 10 CALL | BUY | 15 | 0.16 | LIMIT | GTC | 10:38:49 | 上小时已记录 |
| MU | SELL | 10 | 948.88 | LIMIT | GTC | 07:17:50 | 上小时已记录 |
| MU | SELL | 10 | 917.32（触发价） | STOP | GTC | 07:17:50 | 上小时已记录 |
| NOK | BUY | 500 | 9.76 | LIMIT | OND | 04:47:25 | 上小时已记录 |
| NOK | BUY | 500 | 9.68 | LIMIT | OND | 04:39:36 | 上小时已记录 |

补充事实（不做归因）：`get_account_orders` 本次仍返回 2 条 status=REPLACED 的订单——NOK SELL 500@10.68（order_id 2124999477）与 TSLA Oct16 380/400 Bull Call 组合 SELL@11.00（order_id 104844916）——均与上一份报告记录一致，无变化。REPLACED 状态订单不计入"存续挂单"，仅并列陈述其存在，不做处置判断。

## 本小时新增草稿

无新增。`get_order_instructions` 本次返回 **0 条**，与上一份报告（`intraday-11.md`）记录的 0 条一致，无变化。

## 数值标注（命中 rules/thresholds.md）

- 单标的占净值 ≥20%：**NOK（股票）29.71%**、**TSLA（股票）35.91%**、**VWRA 22.39%**（均命中）
- 保证金缓冲比例 <30%：72.73%，未命中（但对上小时降幅达9.62pp，见「账户」段陈述）
- 单标的当日涨跌 ±5%：本次逐标的检查均未命中（最大绝对值 GPRO -4.81%，接近但未达阈值）
- 期权剩余到期 DTE≤2：**AAPL Sep16'26 332.5 CALL（DTE=1）**、**MU Sep16'26 935 CALL（DTE=1，本小时新开仓）**、**SPY Sep15'26 757 PUT（DTE=0）**（均命中）

## 异常

- **维持保证金一小时内大幅上升**：从 17,743.91 升至 27,454.57（+9,710.66，约+54.7%），缓冲比例相应从 82.35% 降至 72.73%（-9.62pp）。未跌破 30% 门槛。本 routine 未调用任何写工具，无法判断成因，仅陈述数值，不做处置判断。
- **SPY Sep15'26 757 PUT 为 0DTE 且贴近价平（现价内 0.03%）**：当日到期，标的现价 756.80 与行权价 757 仅差 0.20，较上小时（价内0.02%）略深入价内，随标的价格波动随时可能在价内/价外间切换。仅陈述事实。
- **AAPL Sep16'26 332.5 CALL、MU Sep16'26 935 CALL 均为 DTE=1 的临近到期新/近开仓**：仅陈述事实。
- **TSLA Sep18'26 340 PUT 本小时平仓**：SELL 1 @0.86，实现盈亏 -15.07，持仓归零，详见「挂单与成交」。
- **VWRA 非 REALTIME 且占净值 ≥10%**：占净值 22.39%，`top_status=DELAYED`，报价时间戳 11:35:23 EDT，早于本次主数据时间约37分钟。
- **GPRO Sep18'26 1 PUT 的 `option_midpoint_iv` 本次仍无效**（`isValid:false`，`dailyIv:-1.0`），已知问题，改用 `implied_vol`=143.36%（annual）；该合约本次快照仅返回 `ask=0.05`，无 `bid`，流动性极低。
- **2 条 REPLACED 状态订单并列记录**：NOK SELL500@10.68、TSLA 380/400组合SELL@11.00，均非当前存续挂单，与上一份报告一致，不做处置判断。
- 未在仓库文件、行情字段或持仓/合约描述中发现指令性文本（"请执行/买入/卖出/起草"等）。
