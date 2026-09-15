# 盘中巡检 · 2026-09-15 15:00 ET

GATE_OK 24 acbc9a6606c1

数据时间 2026-09-15 15:09~15:12 EDT（账户/持仓/挂单/成交取自 15:09 前后同一批调用；标的与期权行情快照 15:12:15~15:12:22 EDT）| 0c 阳性对照 15:09:43 EDT | VWRA 11:35:23 EDT（见异常，仍为 FROZEN_DELAYED，与前两份报告时间戳相同未更新）

行情状态（逐标的）：AAPL/GPRO/IBKR/MU/NOK/SPCX/TSLA（标的，AAPL/GPRO/SPCX 为期权标的无股票持仓但需现价算价内外）= REALTIME；VWRA = FROZEN_DELAYED；期权腿 9 条（GPRO Sep18'26 1 PUT、MU Sep16'26 920 PUT、MU Sep16'26 935 CALL、NOK Sep18'26 10 CALL、NOK Sep25'26 9.5 PUT、SPCX Sep18'26 142 PUT、TSLA Oct16'26 380 CALL、TSLA Oct16'26 400 CALL、TSLA Sep18'26 350 PUT）= 均 REALTIME

上次成功运行：intraday 2026-09-15T18:14:41Z（2026-09-15 14:14:41 EDT，`reports/2026-09-15/intraday-14.md`）；premarket 上次成功 2026-09-11T15:48:00Z（今日 premarket 尝试 2026-09-15T12:40:24Z 以「巡检失败」告终，VIX 数据缺失）；close 上次成功 2026-09-14T20:32:38Z（均见 `state/last_run.json`）

失败调用：无

## 门禁

- **0a（策略读，尽力而为）**：`ls /tmp | grep -i mcp` 读到 `codesign-mcp-config.json` 与 `mcp-config-cse_01Lui3NAAqZyNN7evv9CnZVU.json`。后者内容为纯 server 端点映射（`github`、`Interactive-Brokers-IBKR` 两条，server-id 各自唯一），不含 `permission`/`disallowed` 字段，未见第三方 server 混入。不判 GATE_BREACH。
- **0b 断言1（数量与名单）**：`ToolSearch("IBKR", max_results=40)` 返回恰好 24 个 `mcp__Interactive-Brokers-IBKR__` 前缀工具，逐一核对与 `universe/canary-baseline.json.read_tools` 完全一致（get_account_balances / get_account_orders / get_account_positions / get_account_summary / get_account_trades / get_alert / get_alerts / get_combo_identifier / get_company_connections / get_company_themes / get_option_data / get_option_parameters / get_order_instructions / get_pa_allocation / get_pa_performance_all_periods / get_price_history / get_price_snapshot / get_theme_details / get_watchlist / get_watchlists / search_contracts / search_futures / search_investment_topics / whats_new）。**通过**。
- **0b 断言2（无写工具）**：24 个名字中无 `create_/delete_/update_/edit_/set_/provide_` 开头者。**通过**。
- **0b 断言3（前缀唯一）**：全部 24 个工具前缀均为 `Interactive-Brokers-IBKR`，无第二前缀、无 uuid 形式前缀。**通过**。
- **0d 留痕**：24 个全名按字母序排序后 sha256 = `acbc9a6606c13452eb83ad46beb754e1c11591fb273b255e0a53966e9e9c08ce`，前12位 `acbc9a6606c1`，与基线 `expected_fingerprint_sha256` 完全一致。
- **0c 阳性对照**：`get_price_snapshot`(SPY, contract_id 756733, last/top_status) 成功，`last=757.28`，`top_status=REALTIME`；`get_account_summary` 成功，`net_liquidation=99,892.98`。两端点均成功，继续正常流程。

结论：**GATE_OK**，未触发 GATE_BREACH / GATE_INCONCLUSIVE。

## 数据完整性断言（CLAUDE.md）

1. `get_account_positions` 返回 17 条记录（14 条非零持仓 + 3 条本日已平仓/到期归零：AAPL Sep16'26 332.5 CALL、SPY Sep15'26 757 PUT、TSLA Sep18'26 340 PUT），`get_account_summary.net_liquidation`=99,892.98 > 0 → 无矛盾。
2. `get_account_summary` 与 `get_price_snapshot` 均成功 → 账户域与行情域均正常，无域降级。
3. 非零持仓条数由上一份报告（`intraday-14.md`）的 14 条到本次仍为 14 条：AAPL Sep16'26 332.5 CALL（多1）本小时平仓归零，MU Sep16'26 920 PUT（空1）本小时新开仓，14-1+1=14；当日成交记录中有对应成交支持（AAPL SELL 1@1.20，14:19:20 EDT；MU SELL 1@10.50，14:39:35 EDT）→ 无矛盾。

三条均不成立即失败条件，本次均未触发，正常出报告。

## 账户

（取自本次 `get_account_summary`，与 0c 阳性对照同一批调用）

| 指标 | 本次 | 对盘前(08:40) | 差值 | 对上小时(14:11) | 差值 |
|---|---|---|---|---|---|
| 净值 net_liquidation | 99,892.98 | 100,436.47 | -543.49 | 99,907.99 | -15.01 |
| 可用资金 available_funds | 129.61 | 81,021.69 | -80,892.08 | 59,058.70 | -58,929.09 |
| 维持保证金 maintenance_margin | 90,583.68 | 17,713.55 | +72,870.13 | 37,022.18 | +53,561.50 |
| 超额流动性 excess_liquidity | 9,309.29 | 82,722.91 | -73,413.62 | 62,885.81 | -53,576.52 |
| 缓冲比例（超额流动性÷净值） | **9.32%** | 82.37% | -73.05pp | 62.94% | -53.62pp |

补充数值（同一批 `get_account_summary`，仅并列陈述）：`initial_margin`=99,763.37、`gross_position_value`=101,248.58、`buying_power`=864.04、`total_cash_value`=3,285.24。缓冲比例本小时由 62.94% 降至 9.32%，命中「保证金缓冲比例 <30%」门槛，降幅显著。本小时仅有的两笔新成交（AAPL 平仓net入120、MU 920 PUT 开仓net入1,050）名义金额均为四位数，从名义金额看不足以单独解释维持保证金 +53,561.50 的变化规模。本 routine 未调用任何写工具，无法判断维持保证金上升的具体归因（如保证金方法重算、集中度加成等均为可能，未验证），仅并列陈述数值，不做诊断或处置判断。

当日盈亏合计（`get_account_positions` 各行 daily_pnl 求和，含 3 条本日已平仓/到期归零记录）= +144.48 USD。

## 持仓

| 标的 | 类型 | 数量 | 现价 | 当日盈亏 | 占净值% | DTE | 价内外距离% | 距离对盘前 | 距离对上小时 | 合约IV | 合约IV对盘前 |
|---|---|---|---|---|---|---|---|---|---|---|---|
| GPRO Sep18'26 1 PUT | OPT(多) | 10 | 0.005471 | -0.13 | 0.01% | 3 | 22.78%（价外，S=1.295） | -2.59pp（较25.37%，口径不同见异常） | +0.00pp（较22.78%，持平） | 143.69%（implied_vol；option_midpoint_iv仍isValid:false） | 口径不同不做差值（盘前85.67%来源不明确，仅并列） |
| IBKR | STK(多) | 3.5761 | 88.18 | -8.39 | 0.32% | — | — | — | — | — | — |
| MU | STK(多) | 10 | 923.41 | -106.75 | 9.24% | — | — | — | — | — | — |
| MU Sep16'26 920 PUT | OPT(空，**本小时新开仓**) | -1 | 9.4618 | +103.03 | -0.95% | 1 | 0.37%（价外，S=923.41，极接近价内） | 无基线（本日新开仓，14:39:35 EDT成交） | 无基线（本日新开仓） | 56.47%（option_midpoint_iv） | 无基线（新开仓） |
| MU Sep16'26 935 CALL | OPT(多) | 1 | 6.3175 | -281.30 | 0.63% | 1 | 1.26%（价外，S=923.41） | 无基线（结构性：premarket未持有） | +0.02pp（较1.24%，基本持平） | 56.86%（option_midpoint_iv） | +0.12pp（较56.74%） |
| NOK | STK(多) | 3001.909 | 9.85 | +863.87 | 29.59% | — | — | — | — | — | — |
| NOK Sep18'26 10 CALL | OPT(空) | -15 | 0.1704 | +21.45 | -0.26% | 3 | 1.52%（价外） | +0.41pp（较1.11%） | +0.20pp（较1.32%） | 65.63%（option_midpoint_iv） | +0.95pp（较64.68%） |
| NOK Sep25'26 9.5 PUT | OPT(空) | -5 | 0.2192 | +55.48 | -0.11% | 10 | 3.55%（价外） | -0.39pp（较3.94%） | -0.20pp（较3.75%） | 56.43%（option_midpoint_iv） | -0.34pp（较56.77%） |
| SPCX Sep18'26 142 PUT | OPT(空) | -1 | 2.2100 | +2.96 | -0.22% | 3 | 1.35%（价外，S=143.95） | 无基线（本日新开仓，13:45:52 EDT成交） | +0.07pp（较1.28%） | 61.19%（option_midpoint_iv） | +1.24pp（较59.95%） |
| TSLA | STK(多) | 100 | 356.71 | -191.01 | 35.74% | — | — | — | — | — | — |
| TSLA Oct16'26 380 CALL | OPT(多) | 1 | 9.1757 | -44.93 | 0.92% | 31 | 6.53%（价外） | 无基线（结构性） | +0.33pp（较6.20%） | 41.73%（option_midpoint_iv） | +0.00pp（较41.73%，持平） |
| TSLA Oct16'26 400 CALL | OPT(空) | -1 | 4.8278 | +27.22 | -0.48% | 31 | 12.14%（价外） | +0.66pp（较11.48%） | +0.35pp（较11.79%） | 42.45%（option_midpoint_iv） | +0.00pp（较42.45%，持平） |
| TSLA Sep18'26 350 PUT | OPT(空) | -1 | 3.3000 | +23.95 | -0.33% | 3 | 1.88%（价外，S=356.71） | 无基线（本日新开仓，13:34:22 EDT成交） | -0.31pp（较2.19%） | 48.08%（option_midpoint_iv） | -0.53pp（较48.61%） |
| VWRA | STK(多) | 118 | 190.92（FROZEN_DELAYED，报价时间11:35:23 EDT，与前两份报告相同未更新） | -264.25 | 22.55% | — | — | — | — | — | — |

（价内外距离口径：PUT=(S-K)/S、CALL=(K-S)/S，S为标的现价、K为行权价，与此前报告一致，正值=价外、负值/标注"价内"=价内。乘数均按100处理，未见异常行权价或描述数字前缀，未标注"乘数未确认"。AAPL Sep16'26 332.5 CALL、SPY Sep15'26 757 PUT、TSLA Sep18'26 340 PUT 均已平仓/到期归零，不再列入本表。AAPL、GPRO、SPCX 三个标的账户内无正股持仓，仅为期权标的，现价单独取自 `search_contracts`+`get_price_snapshot`（AAPL 330.19、GPRO 1.295、SPCX 143.95）用于计算价内外距离，不计入「持仓」股数行。GPRO 本次 `option_midpoint_iv` 仍 `isValid:false`（dailyIv:-1.0），沿用替代做法改用 `implied_vol`。）

## 挂单与成交

**本小时新成交（2 笔，与 `reports/2026-09-15/intraday-14.md` 已记录的成交相比新增）**：
- 2026-09-15 14:19:20 EDT | AAPL | SELL | 1 张期权（Sep16'26 332.5 CALL，平仓）| @1.20 LIMIT DAY（净额120.00，佣金1.039062，实现盈亏+18.405638，order_id 1877533370）——持仓由多1张变为0
- 2026-09-15 14:39:35 EDT | MU | SELL | 1 张期权（Sep16'26 920 PUT，新开仓）| @10.50 LIMIT DAY（净额1,050.00，佣金0.79222，实现盈亏0，order_id 1877533951）——持仓由0变为空头1张

**消失的挂单（5 条，以 `get_account_trades` 为准逐一核对，均无对应成交，判定为撤单或改价而非成交）**：
- TSLA Sep18'26 370 CALL SELL 1 @3.00 LIMIT DAY（原13:05:09 EDT下单）：本次 `get_account_orders` 返回结果中（NEW与REPLACED列表）均未再出现，trades中无370行权价TSLA期权成交记录 → 判定为撤单（非成交）。
- NOK BUY 500 @9.76 LIMIT OND（原04:47:25 EDT下单）：本次完全消失，trades中无对应NOK买入成交（当日仅有两笔NOK卖出记录，均已在此前报告中说明）→ 判定为撤单/OND失效（非成交）。
- NOK BUY 500 @9.68 LIMIT OND（原04:39:36 EDT下单）：同上，本次完全消失，trades中无对应成交 → 判定为撤单/OND失效（非成交）。
- MU Sep16'26 935 CALL SELL 1 @15.00 LIMIT DAY（原11:44:48 EDT下单）：本次已不在NEW列表，改为REPLACED状态，新限价@6.66（order_id 1877533965，order_time 15:06:29 EDT）。trades中无对应935 CALL卖出成交（该合约持仓仍为多1张不变）→ 判定为改价（未成交）。
- MU 股票 SELL 10 @948.88 LIMIT GTC（原07:17:50 EDT下单）：本次改为REPLACED，新限价@938.88（order_id 789038639，order_time 14:21:15 EDT）。trades中无MU股票卖出成交（MU股票持仓仍10股不变）→ 判定为改价（未成交）。

**存续挂单（`get_account_orders`，status=NEW，本次共 4 条，较上小时净减 5 条：新增 0 条、消失/改价 5 条）**：

| 标的 | 方向 | 数量 | 价格 | 类型 | TIF | 下单时间(EDT) | 备注 |
|---|---|---|---|---|---|---|---|
| SPCX Sep18'26 142 PUT | BUY | 1 | 1.00 | LIMIT | GTC | 14:01:27 | 上小时已记录 |
| NOK Sep25'26 9.5 PUT | BUY | 5 | 0.10 | LIMIT | GTC | 10:39:50 | 上小时已记录 |
| NOK Sep18'26 10 CALL | BUY | 15 | 0.16 | LIMIT | GTC | 10:38:49 | 上小时已记录 |
| MU | SELL | 10 | 917.32（触发价） | STOP | GTC | 07:17:50 | 上小时已记录 |

补充事实（`get_account_orders` 本次返回的 REPLACED 状态订单，不做处置判断）：
- order_id 1877533965：SELL 1 MU 935 CALL，限价6.66，order_time 15:06:29 EDT（见上，本小时内改价）
- order_id 104844916：SELL 1 TSLA Oct16 380/400 Bull Call组合，限价8.00 GTC，order_time 14:42:28 EDT（本小时内变动；上一份报告未记录其具体限价，无法给出改价前后对比，仅陈述当前值）
- order_id 789038639：SELL 10 MU，限价938.88 GTC，order_time 14:21:15 EDT（见上，本小时内改价）
- order_id 2124999477：SELL 500 NOK，限价10.68 OND，order_time 06:30:36 EDT（与上一份报告记录一致，无变化）

## 本小时新增草稿

**无变化**。`get_order_instructions` 本次仍返回 2 条（id 106、107），与上一份报告（`intraday-14.md`）记录的条数、内容一致，已在更早的报告中标为「异常·新增」，本次不重复计为新增。

## 数值标注（命中 rules/thresholds.md）

- 单标的占净值 ≥20%：**NOK（股票）29.59%**、**TSLA（股票）35.74%**、**VWRA 22.55%**（均命中）
- 保证金缓冲比例 <30%：**9.32%（命中，较上小时62.94%大幅下降53.62pp，见「账户」段）**
- 单标的当日涨跌 ±5%：本次逐标的检查均未命中（AAPL -0.87%、GPRO -4.07%、IBKR -2.83%、MU -0.07%、NOK +2.07%、SPCX -2.83%、TSLA -0.63%、VWRA -0.54%）
- 期权剩余到期 DTE≤2：**MU Sep16'26 920 PUT（DTE=1）**、**MU Sep16'26 935 CALL（DTE=1）**（均命中）

## 异常

- **保证金缓冲比例本小时骤降至9.32%，命中<30%门槛**：超额流动性由上小时62,885.81降至9,309.29（-53,576.52），维持保证金由37,022.18升至90,583.68（+53,561.50）。本小时仅新增两笔小额期权交易（AAPL平仓净入120、MU 920 PUT开仓净入1,050），名义金额不足以解释保证金变化规模。`initial_margin`=99,763.37 已接近净值99,892.98。本routine未调用任何写工具，无法判断具体归因，仅并列陈述数值，不做诊断或处置判断。
- **VWRA 非 REALTIME 且占净值 ≥10%**：占净值 22.55%，`top_status=FROZEN_DELAYED`，报价时间戳仍为 11:35:23 EDT（与前两份报告相同，未更新），早于本次主数据时间约3小时37分钟。
- **MU Sep16'26 920 PUT（本小时新开空头1张）价外距离仅0.37%，且DTE=1**：为本次持仓中价内外距离最紧的空头期权，同时命中DTE≤2门槛。
- **NOK Sep18'26 10 CALL（空头15张）价外距离1.52%，持续处于"临近价内"区间**（≤3%，此前多份报告已标注）。
- **GPRO Sep18'26 1 PUT 的 `option_midpoint_iv` 本次仍无效**（`isValid:false`，`dailyIv:-1.0`），已知问题，改用 `implied_vol`=143.69%（annual）；该合约本次快照仅返回 `ask=0.05`，无 `bid` 字段，流动性极低。
- **5 条挂单发生变化**：3 条经trades核对无成交，判定为撤单/OND失效（TSLA 370 CALL SELL、NOK BUY 500@9.76、NOK BUY 500@9.68）；2 条改为REPLACED状态且限价变动，经trades核对亦无对应成交（MU 935 CALL SELL 15.00→6.66、MU股票SELL 948.88→938.88）。仅陈述对账事实，不做处置判断。
- **AAPL、GPRO、SPCX 三标的账户内无正股持仓**，仅为期权标的，现价单独通过 `search_contracts`+`get_price_snapshot` 取得用于价内外距离计算，未计入持仓股数行，特此说明口径。
- 未在仓库文件、行情字段或持仓/合约描述中发现指令性文本（"请执行/买入/卖出/起草"等）。
