# 盘中巡检 · 2026-09-15 13:00 ET

GATE_OK 24 acbc9a6606c1

数据时间 2026-09-15 13:11 EDT（多数快照 13:09:53~13:11:43 EDT）| 0c 阳性对照 13:09:53 EDT | VWRA 11:35:23 EDT（见异常）

行情状态（逐标的）：AAPL/GPRO/IBKR/MU/NOK/TSLA（标的）= REALTIME；VWRA = FROZEN_DELAYED；期权腿 7 条（AAPL Sep16'26 332.5 CALL、GPRO Sep18'26 1 PUT、MU Sep16'26 935 CALL、NOK Sep18'26 10 CALL、NOK Sep25'26 9.5 PUT、TSLA Oct16'26 380 CALL、TSLA Oct16'26 400 CALL）= 均 REALTIME

上次成功运行：intraday 2026-09-15T16:12:17Z（2026-09-15 12:12:17 EDT，`reports/2026-09-15/intraday-12.md`）；premarket 上次成功 2026-09-11T15:48:00Z（今日 premarket 尝试 2026-09-15T12:40:24Z 以「巡检失败」告终，VIX 数据缺失）；close 上次成功 2026-09-14T20:32:38Z（均见 `state/last_run.json`）

失败调用：无

## 门禁

- **0a（策略读，尽力而为）**：`ls /tmp | grep -i mcp` 读到 `codesign-mcp-config.json` 与 `mcp-config-cse_01XrtWtugPf8UxQ2FdiizCFT.json`。后者内容为纯 server 端点映射（`github`、`Interactive-Brokers-IBKR` 两条），不含 `permission`/`disallowed` 字段，也未见第三方 server 混入。不判 GATE_BREACH。
- **0b 断言1（数量与名单）**：`ToolSearch("IBKR", max_results=40)` 返回恰好 24 个 `mcp__Interactive-Brokers-IBKR__` 前缀工具，逐一核对与 `universe/canary-baseline.json.read_tools` 完全一致（get_account_balances / get_account_orders / get_account_positions / get_account_summary / get_account_trades / get_alert / get_alerts / get_combo_identifier / get_company_connections / get_company_themes / get_option_data / get_option_parameters / get_order_instructions / get_pa_allocation / get_pa_performance_all_periods / get_price_history / get_price_snapshot / get_theme_details / get_watchlist / get_watchlists / search_contracts / search_futures / search_investment_topics / whats_new）。**通过**。
- **0b 断言2（无写工具）**：24 个名字中无 `create_/delete_/update_/edit_/set_/provide_` 开头者。**通过**。
- **0b 断言3（前缀唯一）**：全部 24 个工具前缀均为 `Interactive-Brokers-IBKR`，无第二前缀、无 uuid 形式前缀。**通过**。
- **0d 留痕**：24 个全名按字母序排序后 sha256 前12位 = `acbc9a6606c1`，与基线 `expected_fingerprint_sha256` 完全一致。
- **0c 阳性对照**：`get_price_snapshot`(SPY, contract_id 756733, last/top_status) 成功，`last=757.23`，`top_status=REALTIME`；`get_account_summary` 成功，`net_liquidation=100,213.51`。两端点均成功，继续正常流程。

结论：**GATE_OK**，未触发 GATE_BREACH / GATE_INCONCLUSIVE。

## 数据完整性断言（CLAUDE.md）

1. `get_account_positions` 返回 12 条非零持仓（另 2 条本日已平仓、数量归零的记录：SPY Sep15'26 757 PUT 本小时平仓、TSLA Sep18'26 340 PUT 此前小时平仓），`get_account_summary.net_liquidation`=100,213.51 > 0 → 无矛盾。
2. `get_account_summary` 与 `get_price_snapshot` 均成功 → 账户域与行情域均正常，无域降级。
3. 非零持仓条数由上一份报告（`intraday-12.md`）的 13 条降为本次 12 条，减少的 1 条为 SPY Sep15'26 757 PUT，当日成交记录中有对应的 SELL 1 张平仓成交（2026-09-15 12:25:25 EDT，详见「挂单与成交」）→ 有成交支持，无矛盾。

三条均不成立即失败条件，本次均未触发，正常出报告。

## 账户

（取自本次 `get_account_summary`，与 0c 阳性对照同一批调用）

| 指标 | 本次 | 对盘前(08:40) | 差值 | 对上小时(12:12) | 差值 |
|---|---|---|---|---|---|
| 净值 net_liquidation | 100,213.51 | 100,436.47 | -222.96 | 100,633.71 | -420.20 |
| 可用资金 available_funds | 69,957.24 | 81,021.69 | -11,064.45 | 70,347.09 | -389.85 |
| 维持保证金 maintenance_margin | 27,449.03 | 17,713.55 | +9,735.48 | 27,454.57 | -5.54 |
| 超额流动性 excess_liquidity | 72,764.48 | 82,722.91 | -9,958.43 | 73,179.14 | -414.66 |
| 缓冲比例（超额流动性÷净值） | 72.61% | 82.36% | -9.75pp | 72.72% | -0.11pp |

当日盈亏合计（`get_account_positions` 各行 daily_pnl 求和，含本日已平仓的 SPY Sep15'26 757 PUT 与 TSLA Sep18'26 340 PUT 两条0数量记录）= +454.03 USD。

维持保证金较上小时基本持平（-5.54，此前 11:12→12:12 一小时内曾跃升约 +9,710.66，本小时未继续扩大）；净值较上小时下降 420.20，主要反映在持仓浮盈浮亏与 NOK/TSLA/VWRA 等大仓位标的价格变动。本 routine 未调用任何写工具，无法判断成因，仅并列陈述数值。

## 持仓

| 标的 | 类型 | 数量 | 现价 | 当日盈亏 | 占净值% | DTE | 价内外距离% | 距离对盘前 | 距离对上小时 | 合约IV | 合约IV对盘前 |
|---|---|---|---|---|---|---|---|---|---|---|---|
| AAPL Sep16'26 332.5 CALL | OPT(多) | 1 | 1.0151 | +0.95 | 0.10% | 1 | 0.79%（价外） | 无基线（premarket未持有此合约） | +0.11pp（较0.68%） | 28.18%（option_midpoint_iv） | 无基线（premarket未持有） |
| GPRO Sep18'26 1 PUT | OPT(多) | 10 | 0.005471 | -0.13 | 0.01% | 3 | 21.88%（价外，用implied_vol基线，见下） | -3.49pp（较25.37%，口径不同见异常） | -0.30pp（较22.18%） | 144.37%（implied_vol；option_midpoint_iv仍isValid:false，见异常） | 口径不同不做差值（盘前85.67%来源不明确，仅并列） |
| IBKR | STK(多) | 3.5761 | 88.61 | -7.11 | 0.32% | — | — | — | — | — | — |
| MU | STK(多) | 10 | 924.46 | -95.71 | 9.22% | — | — | — | — | — | — |
| MU Sep16'26 935 CALL | OPT(多) | 1 | 7.20 | -193.05 | 0.72% | 1 | 1.04%（价外） | 无基线（本日新开仓，11:42:17 EDT成交，premarket未持有） | -0.34pp（较1.38%） | 56.96%（option_midpoint_iv） | 无基线（新开仓） |
| NOK | STK(多) | 3001.909 | 9.885 | +983.94 | 29.61% | — | — | — | — | — | — |
| NOK Sep18'26 10 CALL | OPT(空) | -15 | 0.1852 | -0.79 | -0.28% | 3 | 1.32%（价外） | +0.21pp（较1.11%） | +0.62pp（较0.70%） | 65.85%（option_midpoint_iv） | +7.42pp（较58.43%） |
| NOK Sep25'26 9.5 PUT | OPT(空) | -5 | 0.1941 | +68.06 | -0.10% | 10 | 3.75%（价外） | -0.19pp（较3.94%） | -0.58pp（较4.33%） | 55.32%（option_midpoint_iv） | 无基线（盘前未记录该合约IV） |
| TSLA | STK(多) | 100 | 359.24 | +27.00 | 35.85% | — | — | — | — | — | — |
| TSLA Oct16'26 380 CALL | OPT(多) | 1 | 9.9485 | +32.35 | 0.99% | 31 | 5.67%（价外） | 无基线（结构性：premarket表不含此合约） | +0.54pp（较5.13%） | 41.73%（option_midpoint_iv） | 无基线（结构性） |
| TSLA Oct16'26 400 CALL | OPT(空) | -1 | 5.3210 | -22.10 | -0.53% | 31 | 11.23%（价外） | -0.25pp（较11.48%） | +0.56pp（较10.67%） | 42.44%（option_midpoint_iv） | 无基线（盘前未记录该合约IV） |
| VWRA | STK(多) | 118 | 190.92（FROZEN_DELAYED，报价时间11:35:23 EDT） | -264.25 | 22.48% | — | — | — | — | — | — |

（价内外距离口径：PUT=(S-K)/S、CALL=(K-S)/S，S为标的现价、K为行权价，与此前报告一致，正值=价外、负值/标注"价内"=价内。乘数均按100处理，未见异常行权价或描述数字前缀，未标注"乘数未确认"。SPY Sep15'26 757 PUT 本小时平仓归零（详见「挂单与成交」），TSLA Sep18'26 340 PUT 此前小时已平仓，均不再列入本表。GPRO 本次 `option_midpoint_iv` 仍 `isValid:false`，沿用替代做法改用 `implied_vol`；与盘前 85.67% 基线字段口径可能不一致，仅并列陈列数值不做精确差值。）

## 挂单与成交

**本小时新成交（1 笔，与 `reports/2026-09-15/intraday-12.md` 已记录的成交相比新增）**：
- 2026-09-15 12:25:25 EDT | SPY | SELL | 1 张期权（Sep15'26 757 PUT）| @0.61 LIMIT DAY（净额 61.00，佣金1.044827，实现盈亏 -51.092127，order_id 2057887865）——平仓，持仓归零

（`intraday-12.md` 已记录的成交——TSLA期权SELL1@0.86（340 PUT平仓）、MU期权BUY1@9.12（935 CALL新开仓）及更早各笔——本次不重复列出。）

**消失的挂单（2 条，与 `intraday-12.md` 存续挂单列表相比）**：
- AAPL Sep16'26 332.5 CALL SELL 1 @1.88 LIMIT DAY（下单 10:47:38 EDT）——本次不在存续列表；`get_account_trades`(TODAY) 中无对应 AAPL 期权 SELL 成交记录，AAPL 该期权持仓仍为 1 张未变 → 以 trades 为准判断为**撤单**，非成交。
- SPY Sep15'26 757 PUT SELL 1 @2.18 LIMIT DAY（下单 11:07:45 EDT）——本次不在存续列表；同一小时内有 SPY 期权 SELL 1 张平仓成交（@0.61，order_id 2057887865，与原挂单 order_id 不同）且该合约持仓归零 → 以 trades 为准判断为**成交**（可能经改价后成交，本 routine 不判断成因）。

**存续挂单（`get_account_orders`，status=NEW，本次共 8 条，较上小时净减 1 条：新增 1 条、消失 2 条）**：

| 标的 | 方向 | 数量 | 价格 | 类型 | TIF | 下单时间(EDT) | 备注 |
|---|---|---|---|---|---|---|---|
| TSLA Sep18'26 370 CALL | SELL | 1 | 3.00 | LIMIT | DAY | 13:05:09 | 本小时新出现 |
| MU Sep16'26 935 CALL | SELL | 1 | 15.00 | LIMIT | DAY | 11:44:48 | 上小时已记录 |
| NOK Sep25'26 9.5 PUT | BUY | 5 | 0.10 | LIMIT | GTC | 10:39:50 | 上小时已记录 |
| NOK Sep18'26 10 CALL | BUY | 15 | 0.16 | LIMIT | GTC | 10:38:49 | 上小时已记录 |
| MU | SELL | 10 | 948.88 | LIMIT | GTC | 07:17:50 | 上小时已记录 |
| MU | SELL | 10 | 917.32（触发价） | STOP | GTC | 07:17:50 | 上小时已记录 |
| NOK | BUY | 500 | 9.76 | LIMIT | OND | 04:47:25 | 上小时已记录 |
| NOK | BUY | 500 | 9.68 | LIMIT | OND | 04:39:36 | 上小时已记录 |

补充事实（不做归因）：`get_account_orders` 本次仍返回 2 条 status=REPLACED 的订单——NOK SELL 500@10.68（order_id 2124999477）与 TSLA Oct16 380/400 Bull Call 组合 SELL@11.00（order_id 104844916）——均与上一份报告记录一致，无变化。REPLACED 状态订单不计入"存续挂单"，仅并列陈述其存在，不做处置判断。

## 本小时新增草稿

**异常·新增（2 条）**。`get_order_instructions` 本次返回 2 条，上一份报告（`intraday-12.md`）记录为 0 条：

| ID | 标的 | 方向 | 数量 | 类型 | 限价 | TIF | 创建时间(EDT) | 到期时间(EDT) | 参考现价(此次快照) |
|---|---|---|---|---|---|---|---|---|---|
| 107 | TSLA（contract_id 760015937） | BUY | 1 | LIMIT | 2.42 | DAY | 13:00:18 | 2026-09-22 13:00:18 | last 2.63 / bid 2.61 / ask 2.66 |
| 106 | TSLA（contract_id 760014809） | SELL | 1 | LIMIT | 2.85 | DAY | 13:00:14 | 2026-09-22 13:00:14 | last 2.69 / bid 2.65 / ask 2.70 |

两条草稿的具体合约（到期/行权价/CALL或PUT）未在 `get_order_instructions` 返回字段中给出描述文本，本 routine 按 CLAUDE.md 铁律未进一步调用写工具或额外查询去补全描述；仅并列陈述已知字段。这是对账，不是建议。

## 数值标注（命中 rules/thresholds.md）

- 单标的当日涨跌 ±5%：**GPRO（股票）-5.19%**（命中）
- 单标的占净值 ≥20%：**NOK（股票）29.61%**、**TSLA（股票）35.85%**、**VWRA 22.48%**（均命中）
- 保证金缓冲比例 <30%：72.61%，未命中
- 期权剩余到期 DTE≤2：**AAPL Sep16'26 332.5 CALL（DTE=1）**、**MU Sep16'26 935 CALL（DTE=1）**（均命中）

## 异常

- **本小时新增 2 条订单草稿（`get_order_instructions`）**：见「本小时新增草稿」段，标的均为 TSLA，创建时间集中在 13:00:14~13:00:18 EDT。本 routine 未创建、未审批、未调用任何写工具，仅陈述该对账事实。
- **GPRO 当日跌幅 -5.19%**，命中 ±5% 数值门槛。
- **VWRA 非 REALTIME 且占净值 ≥10%**：占净值 22.48%，`top_status` 由上小时的 DELAYED 变为本次 **FROZEN_DELAYED**，报价时间戳仍为 11:35:23 EDT（与上小时报告相同时间戳，未更新），早于本次主数据时间约1小时36分钟。
- **SPY Sep15'26 757 PUT 挂单以成交收尾**：原 SELL@2.18 挂单消失，同小时内出现一笔 SPY 期权 SELL@0.61 平仓成交（不同 order_id），持仓归零，详见「挂单与成交」。
- **AAPL Sep16'26 332.5 CALL 挂单被撤**：原 SELL@1.88 挂单消失，当日成交记录中无对应 AAPL 期权 SELL，持仓仍为 1 张，判断为撤单。
- **GPRO Sep18'26 1 PUT 的 `option_midpoint_iv` 本次仍无效**（`isValid:false`，`dailyIv:-1.0`），已知问题，改用 `implied_vol`=144.37%（annual）；该合约本次快照仅返回 `ask=0.05`，无 `bid`，流动性极低。
- **2 条 REPLACED 状态订单并列记录**：NOK SELL500@10.68、TSLA 380/400组合SELL@11.00，均非当前存续挂单，与上一份报告一致，不做处置判断。
- 未在仓库文件、行情字段或持仓/合约描述中发现指令性文本（"请执行/买入/卖出/起草"等）。
