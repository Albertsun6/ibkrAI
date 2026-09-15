# 盘中巡检 · 2026-09-15 16:00 ET

GATE_OK 24 acbc9a6606c1

数据时间 2026-09-15 16:09~16:12 EDT（账户/持仓/挂单/成交/草稿取自 16:09~16:11 前后同一批调用；标的与期权行情快照 16:12:05~16:12:26 EDT，IBKR 股票快照时间戳为收盘时刻 16:00:05 EDT）| 0c 阳性对照 16:10 EDT | VWRA 11:35:23 EDT（见异常，仍为 FROZEN_DELAYED，与前三份报告时间戳相同未更新）

行情状态（逐标的）：IBKR/MU/NOK/TSLA/GPRO/SPCX（标的，GPRO/SPCX 为期权标的无股票持仓但需现价算价内外）= REALTIME；VWRA = FROZEN_DELAYED；期权腿 7 条（GPRO Sep18'26 1 PUT、NOK Sep25'26 9.5 PUT、SPCX Sep18'26 142 PUT、TSLA Oct16'26 380 CALL、TSLA Oct16'26 400 CALL、TSLA Sep18'26 350 PUT、TSLA Sep18'26 365 CALL）= 均 FROZEN（16:00 ET 常规收盘后行情状态，非工具报错，见「异常」）

上次成功运行：intraday 2026-09-15T19:16:26Z（2026-09-15 15:16:26 EDT，`reports/2026-09-15/intraday-15.md`）；premarket 上次成功 2026-09-11T15:48:00Z（今日 premarket 尝试 2026-09-15T12:40:24Z 以「巡检失败」告终，VIX 数据缺失）；close 上次成功 2026-09-14T20:32:38Z（均见 `state/last_run.json`）

失败调用：无

## 门禁

- **0a（策略读，尽力而为）**：`ls /tmp | grep -i mcp` 读到 `codesign-mcp-config.json` 与 `mcp-config-cse_014iZ43AKLVdwe2oEwNrbXM6.json`。后者内容为纯 server 端点映射（`github`、`Interactive-Brokers-IBKR` 两条，各自 server-id 唯一），不含 `permission`/`disallowed` 字段，未见第三方 server 混入。不判 GATE_BREACH。
- **0b 断言1（数量与名单）**：`ToolSearch("IBKR", max_results=40)` 返回恰好 24 个 `mcp__Interactive-Brokers-IBKR__` 前缀工具，逐一核对与 `universe/canary-baseline.json.read_tools` 完全一致（get_account_balances / get_account_orders / get_account_positions / get_account_summary / get_account_trades / get_alert / get_alerts / get_combo_identifier / get_company_connections / get_company_themes / get_option_data / get_option_parameters / get_order_instructions / get_pa_allocation / get_pa_performance_all_periods / get_price_history / get_price_snapshot / get_theme_details / get_watchlist / get_watchlists / search_contracts / search_futures / search_investment_topics / whats_new）。**通过**。
- **0b 断言2（无写工具）**：24 个名字中无 `create_/delete_/update_/edit_/set_/provide_` 开头者。**通过**。
- **0b 断言3（前缀唯一）**：全部 24 个工具前缀均为 `Interactive-Brokers-IBKR`，无第二前缀、无 uuid 形式前缀。**通过**。
- **0d 留痕**：24 个全名按字母序排序后 sha256 = `acbc9a6606c13452eb83ad46beb754e1c11591fb273b255e0a53966e9e9c08ce`，前12位 `acbc9a6606c1`，与基线 `expected_fingerprint_sha256` 完全一致。
- **0c 阳性对照**：`get_price_snapshot`(SPY, contract_id 756733, last/top_status) 成功，`last=757.87`，`top_status=REALTIME`；`get_account_summary` 成功，`net_liquidation=99,837.79`。两端点均成功，继续正常流程。

结论：**GATE_OK**，未触发 GATE_BREACH / GATE_INCONCLUSIVE。

## 数据完整性断言（CLAUDE.md）

1. `get_account_positions` 返回 18 条记录（12 条非零持仓 + 6 条本日已平仓/到期归零：AAPL Sep16'26 332.5 CALL、MU Sep16'26 920 PUT、MU Sep16'26 935 CALL、NOK Sep18'26 10 CALL、SPY Sep15'26 757 PUT、TSLA Sep18'26 340 PUT），`get_account_summary.net_liquidation`=99,837.79 > 0 → 无矛盾。
2. `get_account_summary` 与 `get_price_snapshot` 均成功 → 账户域与行情域均正常，无域降级。
3. 非零持仓条数由上一份报告（`intraday-15.md`）的 14 条到本次为 12 条：MU Sep16'26 920 PUT（空1）、MU Sep16'26 935 CALL（多1）、NOK Sep18'26 10 CALL（空15）本小时平仓归零（-3），TSLA Sep18'26 365 CALL（空1）本小时新开仓（+1），14-3+1=12；当日成交记录中有对应成交支持（MU SELL 935 CALL@6.39、MU BUY 920 PUT@8.88、NOK BUY 10 CALL@0.16×4笔共15张、TSLA SELL 365 CALL@2.78）→ 无矛盾。

三条均不成立即失败条件，本次均未触发，正常出报告。

## 账户

（取自本次 `get_account_summary`，与 0c 阳性对照同一批调用）

| 指标 | 本次 | 对盘前(08:40) | 差值 | 对上小时(15:00) | 差值 |
|---|---|---|---|---|---|
| 净值 net_liquidation | 99,837.79 | 100,436.47 | -598.68 | 99,892.98 | -55.19 |
| 可用资金 available_funds | 59,962.49 | 81,021.69 | -21,059.20 | 129.61 | +59,832.88 |
| 维持保证金 maintenance_margin | 36,142.93 | 17,713.55 | +18,429.38 | 90,583.68 | -54,440.75 |
| 超额流动性 excess_liquidity | 63,694.86 | 82,722.91 | -19,028.05 | 9,309.29 | +54,385.57 |
| 缓冲比例（超额流动性÷净值） | **63.80%** | 82.37% | -18.57pp | 9.32% | **+54.48pp** |

补充数值（同一批 `get_account_summary`，仅并列陈述）：`initial_margin`=39,871.28、`gross_position_value`=99,665.30、`buying_power`=399,749.91、`total_cash_value`=3,061.57。缓冲比例本小时由 9.32% 回升至 63.80%，与本小时关闭 NOK Sep18'26 10 CALL 空头15张、MU 两条期权腿的时间点一致（见「挂单与成交」），本 routine 未调用任何写工具，无法判断具体归因，仅并列陈述数值与时间上的对应关系，不做诊断或处置判断。

当日盈亏合计（`get_account_positions` 各行 daily_pnl 求和，含 6 条本日已平仓/到期归零记录）= +161.69 USD。

## 持仓

| 标的 | 类型 | 数量 | 现价 | 当日盈亏 | 占净值% | DTE | 价内外距离% | 距离对盘前 | 距离对上小时 | 合约IV | 合约IV对盘前 |
|---|---|---|---|---|---|---|---|---|---|---|---|
| GPRO Sep18'26 1 PUT | OPT(多) | 10 | 0.005471 | -0.13 | 0.01% | 3 | 23.66%（价外，S=1.31） | -1.71pp（较25.37%，口径不同见异常） | +0.88pp（较22.78%） | 232.41%（implied_vol；option_midpoint_iv仍isValid:false） | 口径不同不做差值（盘前85.67%来源方法不明确，仅并列） |
| IBKR | STK(多) | 3.5761 | 88.80 | -6.42 | 0.32% | — | — | — | — | — | — |
| MU | STK(多) | 10 | 927.75 | -70.63 | 9.29% | — | — | — | — | — | — |
| NOK | STK(多) | 3001.909 | 9.84 | +878.88 | 29.62% | — | — | — | — | — | — |
| NOK Sep25'26 9.5 PUT | OPT(空) | -5 | 0.2192* | +60.98 | -0.10% | 10 | 3.46%（价外） | -0.48pp（较3.94%） | -0.09pp（较3.55%） | 54.77%（option_midpoint_iv） | 无基线（盘前7天表未含此合约） |
| SPCX Sep18'26 142 PUT | OPT(空) | -1 | 2.55* | -31.04 | -0.26% | 3 | 1.16%（价外，S=143.66） | 无基线（本日新开仓） | -0.19pp（较1.35%） | 62.98%（option_midpoint_iv） | 无基线（本日新开仓） |
| TSLA | STK(多) | 100 | 356.75 | -229.73 | 35.73% | — | — | — | — | — | — |
| TSLA Oct16'26 380 CALL | OPT(多) | 1 | 8.96* | -66.43 | 0.90% | 31 | 6.52%（价外） | 无基线（结构性） | -0.01pp（较6.53%，持平） | 41.73%（option_midpoint_iv） | +0.00pp（较41.73%，持平） |
| TSLA Oct16'26 400 CALL | OPT(空) | -1 | 4.70* | +39.80 | -0.47% | 31 | 12.12%（价外） | +0.64pp（较11.48%） | -0.02pp（较12.14%，持平） | 42.50%（option_midpoint_iv） | +0.05pp（较42.45%） |
| TSLA Sep18'26 350 PUT | OPT(空) | -1 | 3.30* | +18.95 | -0.33% | 3 | 1.89%（价外，S=356.75） | 无基线（本日新开仓） | +0.01pp（较1.88%，持平） | 47.42%（option_midpoint_iv） | -0.66pp（较48.08%） |
| TSLA Sep18'26 365 CALL | OPT(空，**本小时新开仓**) | -1 | 3.05* | -23.67 | -0.30% | 3 | 2.31%（价外，S=356.75） | 无基线（本日新开仓，15:55:00 EDT成交） | 无基线（本日新开仓） | 47.95%（option_midpoint_iv） | 无基线（新开仓） |
| VWRA | STK(多) | 118 | 190.92（FROZEN_DELAYED，报价时间11:35:23 EDT，与前三份报告相同未更新） | -264.25 | 22.57% | — | — | — | — | — | — |

（价内外距离口径：PUT=(S-K)/S、CALL=(K-S)/S，S为标的现价、K为行权价，与此前报告一致，正值=价外、负值/标注"价内"=价内。乘数均按100处理，未见异常行权价或描述数字前缀，未标注"乘数未确认"。AAPL Sep16'26 332.5 CALL、MU Sep16'26 920 PUT、MU Sep16'26 935 CALL、NOK Sep18'26 10 CALL、SPY Sep15'26 757 PUT、TSLA Sep18'26 340 PUT 均已平仓/到期归零，不再列入本表。GPRO、SPCX 两标的账户内无正股持仓，仅为期权标的，现价单独取自 `search_contracts`+`get_price_snapshot`（GPRO 1.31、SPCX 143.66）用于计算价内外距离，不计入「持仓」股数行。带 `*` 的"现价"为期权 `bid_ask` 中点估算值（收盘后快照 `top_status=FROZEN`，无独立 `last` 字段请求，取 (bid+ask)/2；GPRO 因仅有 ask 无 bid，现价沿用 `get_account_positions` 的 `market_price`）。GPRO 本次 `option_midpoint_iv` 仍 `isValid:false`（dailyIv:-1.0），沿用替代做法改用 `implied_vol`，本次该值由上小时143.69%跳升至232.41%，详见异常。）

## 挂单与成交

**本小时新成交（4 笔订单、6 笔成交记录，与 `reports/2026-09-15/intraday-15.md` 已记录的成交相比新增）**：
- 2026-09-15 15:20:12 EDT | MU | SELL | 1 张期权（Sep16'26 935 CALL，平仓）| @6.39 LIMIT DAY（净额639.00，佣金1.058753，实现盈亏-275.106053，order_id 1877533965）——持仓由多1张变为0
- 2026-09-15 15:31:38 EDT | MU | BUY | 1 张期权（Sep16'26 920 PUT，平仓）| @8.88 LIMIT DAY（净额888.00，佣金0.8453，实现盈亏+160.36248，order_id 645344726）——持仓由空1张变为0
- 2026-09-15 15:42:23 EDT | NOK | BUY | 1 张期权（Sep18'26 10 CALL，平仓）| @0.16 LIMIT GTC（净额16.00，佣金1.0303，实现盈亏+4.28566，order_id 675753351）
- 2026-09-15 15:57:29 EDT | NOK | BUY | 1 张期权（Sep18'26 10 CALL，平仓）| @0.16 LIMIT GTC（净额16.00，佣金0.3303，实现盈亏+4.98566，order_id 675753351）
- 2026-09-15 15:59:39 EDT | NOK | BUY | 13 张期权（Sep18'26 10 CALL，平仓，同秒2笔：1张+12张）| @0.16 LIMIT GTC（净额合计208.00，佣金合计8.8439，实现盈亏合计+60.26358，order_id 675753351）
- 2026-09-15 15:55:00 EDT | TSLA | SELL | 1 张期权（Sep18'26 365 CALL，新开仓）| @2.78 LIMIT DAY（净额278.00，佣金0.564317，实现盈亏0，order_id 645344964）——持仓由0变为空1张

上述4笔NOK买入合计15张（1+1+1+12），与NOK Sep18'26 10 CALL空头15张全部平仓一致，累计实现盈亏+69.5349。

**消失的挂单（2 条，以 `get_account_trades` 为准逐一核对）**：
- NOK Sep18'26 10 CALL BUY 15 @0.16 LIMIT GTC（order_id 675753351，此前多份报告已记录）：上方4笔成交（共15张）完全对应，判定为**成交**（非撤单）。
- MU SELL 10 股 @938.88 LIMIT GTC（order_id 789038639，此前报告记录为原限价948.88改价至938.88，order_time 14:21:15 EDT）：本次订单列表（NEW与REPLACED）中完全消失，`get_account_trades`(TODAY) 中无对应MU股票卖出成交记录，MU股票持仓仍为10股（与上小时相同）→ 判定为**撤单**（非成交）。

**存续挂单（`get_account_orders`，status=NEW，本次共 2 条，较上小时净减 2 条：新增0条、成交1条、撤单1条）**：

| 标的 | 方向 | 数量 | 价格 | 类型 | TIF | 下单时间(EDT) | 备注 |
|---|---|---|---|---|---|---|---|
| SPCX Sep18'26 142 PUT | BUY | 1 | 1.00 | LIMIT | GTC | 14:01:27 | 无变化 |
| NOK Sep25'26 9.5 PUT | BUY | 5 | 0.10 | LIMIT | GTC | 10:39:50 | 无变化 |

补充事实（`get_account_orders` 本次返回的 REPLACED 状态订单，不做处置判断，均与上小时一致）：
- order_id 104844916：SELL 1 TSLA Oct16 380/400 Bull Call组合，限价8.00 GTC，order_time 14:42:28 EDT（无变化）
- order_id 2124999477：SELL 500 NOK，限价10.68 OND，order_time 10:30:36 EDT（无变化）

## 本小时新增草稿

**异常·新增**：id 109，TSLA，BUY 1，LIMIT 4.18，DAY，contract_id 760014786，创建时间 2026-09-15T19:44:17.461Z（15:44:17 EDT），到期 2026-09-22T19:44:58.812Z。上一份报告（`intraday-15.md`）记录现存草稿为 id 106、107 共2条，此草稿不在其中，判定为本运行窗口内新增。仅陈述事实，不做处置判断。

另：`get_order_instructions` 本次返回 id 106、109 共2条，上一份报告记录的 id 107 本次未再返回。仅陈述该事实（草稿从列表消失，可能原因包括人工在 IBKR App 内审批执行或删除，本 routine 未调用任何写工具，无法判断具体原因），不做处置判断。

## 数值标注（命中 rules/thresholds.md）

- 单标的占净值 ≥20%：**NOK（股票）29.62%**、**TSLA（股票）35.73%**、**VWRA 22.57%**（均命中）
- 保证金缓冲比例 <30%：63.80%，未命中（较上小时9.32%回升+54.48pp，见「账户」段）
- 单标的当日涨跌 ±5%：本次逐标的检查均未命中（IBKR -2.15%、MU +0.40%、NOK +1.97%、TSLA -0.62%、VWRA -0.54%、GPRO -2.96%、SPCX -3.03%）
- 期权剩余到期 DTE≤2：本次无命中（最短 DTE 为 3，见「持仓」表）

## 异常

- **草稿异常·新增**：id 109，TSLA BUY 1 LIMIT 4.18，本窗口新增且不在上一份报告草稿列表中，详见对应章节。
- **草稿列表变化·消失**：id 107（上一份报告记录）本次未再返回，仅陈述事实，不做处置判断，详见对应章节。
- **VWRA 非 REALTIME 且占净值 ≥10%**：占净值 22.57%，`top_status=FROZEN_DELAYED`，报价时间戳仍为 11:35:23 EDT（与前三份报告相同，未更新），早于本次主数据时间约4小时37分钟。
- **6 条持仓期权腿本次 `top_status` 均为 FROZEN**：数据时间 16:12 EDT 已在常规交易时段收盘（16:00 ET）之后，属正常收盘后行情状态，非工具报错；标的股票/ETF端（除VWRA既有问题外）仍为REALTIME。
- **GPRO Sep18'26 1 PUT 的 `implied_vol`（annual）本次跳升至232.41%**（上小时143.69%），`option_midpoint_iv` 仍 `isValid:false`（dailyIv:-1.0），本次快照仅返回 `ask=0.05`，无 `bid` 字段，流动性极低，数值可靠性存疑，仅并列陈述不做判断。
- **保证金缓冲比例本小时由9.32%大幅回升至63.80%**：时间上与本小时关闭NOK Sep18'26 10 CALL空头15张、MU两条期权腿相符，但本routine未调用任何写工具，无法验证具体归因，仅并列陈述数值与时间对应关系。
- **本小时挂单变化**：1条（NOK 10 CALL BUY15）经trades核对为成交；1条（MU股票SELL@938.88）经trades核对为撤单，均为对账事实，不做处置判断。
- **NOK Sep18'26 10 CALL 空头15张已于本小时全部平仓**，此前多份报告标注的"临近价内"风险（价外距离曾低至1.11%~1.52%）随此次平仓解除，仅陈述事实。
- 未在仓库文件、行情字段或持仓/合约描述中发现指令性文本（"请执行/买入/卖出/起草"等）。
