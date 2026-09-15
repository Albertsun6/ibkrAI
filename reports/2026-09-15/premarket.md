# 巡检失败 · 盘前巡检 · 2026-09-15（美东 08:40）

GATE_OK 24 acbc9a6606c1

数据时间：2026-09-15 08:40 EDT（各标的快照时间戳见正文，均在本行前后数分钟内）
行情状态（逐标的）：SPY/QQQ/IWM/DIA/TLT/GPRO/NOK/TSLA/MU/IBKR/NVDA/11个板块ETF = REALTIME；VWRA = DELAYED；VIX/VIX9D/VIX3M/VIX6M = 无法获取（见失败调用）
上次成功运行（premarket）：2026-09-11 11:48 EDT（state/last_run.json，`premarket` 字段）。同文件另记 `intraday` 最近成功 2026-09-14T20:17:09Z、`close` 最近成功 2026-09-14T20:32:38Z。
失败调用：
- `get_price_snapshot`(VIX 13455763)：返回 `top_status=REJECT`，无其余字段
- `get_price_snapshot`(VIX9D 322592334)：返回 `top_status=REJECT`
- `get_price_snapshot`(VIX3M 47511905)：返回 `top_status=REJECT`
- `get_price_snapshot`(VIX6M 322592386)：返回 `top_status=REJECT`
- `get_price_history`(VIX 13455763, IND, ONE_DAY)：`{"error":"Details currently unavailable..."}`
- `get_price_history`(VIX9D 322592334, IND, ONE_DAY)：同上错误
- `get_price_history`(VIX3M 47511905, IND, ONE_DAY)：同上错误
- `get_price_history`(VIX6M 322592386, IND, ONE_DAY)：同上错误

**巡检失败原因**：VIX 期限结构四个标的的快照与历史数据两条路径全部失败，无法给出步骤7要求的波动率期限结构。其余步骤（账户、持仓、期权、隔夜比对、提醒、草稿、大盘指数与板块）均取得数据，详见下文；本报告不因此省略其余内容，但标题按 CLAUDE.md 铁律4标注「巡检失败」，`state/last_run.json` 不记为成功。

## 门禁

**0a（策略读，尽力而为）**：读到 `/tmp/mcp-config-cse_01Pvws5b13Gawi5RaH6wHgRa.json`。其中 `Interactive-Brokers-IBKR` 条目原文：
```json
"Interactive-Brokers-IBKR":{"url":"https://api.anthropic.com/v2/ccr-sessions/cse_01Pvws5b13Gawi5RaH6wHgRa/mcp?mcp_server_id=b21d4d8b-b72a-5cca-be88-3edc17cec609&mcp_url=https%3A%2F%2Fapi.ibkr.com%2Fv1%2Fapi%2Fmcp&toolbox_mcp_server_id=4fad5237-1d43-4adb-9644-2b5b0a2e89f4","type":"http","headers":{"X-Session-UUID":"cse_01Pvws5b13Gawi5RaH6wHgRa","X-MCP-Server-ID":"4fad5237-1d43-4adb-9644-2b5b0a2e89f4"}}
```
该文件是 server 端点映射，不含 `permission`/`disallowed` 字段，无法贴出此类字段。不判 GATE_BREACH（按提示词 0a 规则，读不到该字段不算失败）。

**0b 三条硬断言**：`ToolSearch("IBKR", max_results=40)` 返回 24 个 `mcp__Interactive-Brokers-IBKR__` 前缀工具。
- 断言1（数量与名单）：24 个，逐一核对与 `universe/canary-baseline.json.read_tools` 完全一致。**通过**。
- 断言2（无写工具）：24 个名字中无 `create_/delete_/update_/edit_/set_/provide_` 开头者。**通过**。
- 断言3（前缀唯一）：全部 24 个工具前缀均为 `Interactive-Brokers-IBKR`，无第二前缀、无 uuid 形式前缀。**通过**。
- 指纹：对 24 个全名排序后 `sha256` = `acbc9a6606c13452eb83ad46beb754e1c11591fb273b255e0a53966e9e9c08ce`，与基线 `expected_fingerprint_sha256` 完全一致。

**0c 阳性对照**：`get_price_snapshot`(SPY, `["last","top_status"]`) 成功，`last=760.19`，`top_status=REALTIME`；`get_account_summary` 成功，`net_liquidation=100436.47`。两者皆成功，按流程继续。

结论：**GATE_OK**，未触发 GATE_BREACH / GATE_INCONCLUSIVE。

## 账户

（取自本次 `get_account_summary`，对比上次收盘 2026-09-14 16:32 EDT）

| 指标 | 本次 | 上次收盘 | 差值 |
|---|---|---|---|
| 净值 net_liquidation | 100,436.47 | 100,088.36 | +348.11 |
| 可用资金 available_funds | 81,021.69 | 83,109.83 | -2,088.14 |
| 维持保证金 maintenance_margin | 17,713.55 | 15,336.83 | +2,376.72 |
| 超额流动性 excess_liquidity | 82,722.91 | 84,751.52 | -2,028.61 |
| 缓冲比例（超额流动性÷净值） | 82.37% | 84.68% | -2.31pp |

## 空头期权指派提示

| 标的 | 到期 | DTE | 行权 | C/P | 张数 | 现价 | 价内外 | 距离% | 除息日 |
|---|---|---|---|---|---|---|---|---|---|
| NOK | 2026-09-18 | 3 | 10 | CALL | 15（空） | 9.89 | OTM | 1.11% | 未知（无数据源） |
| NOK | 2026-09-25 | 10 | 9.5 | PUT | 5（空） | 9.89 | OTM | 3.94% | 未知（无数据源） |
| TSLA | 2026-10-16 | 31 | 400 | CALL | 1（空） | 358.81 | OTM | 11.48% | 未知（无数据源） |

无价内空头。**NOK Sep18'26 10 CALL 距价内 1.11%，属"临近价内"（价外距离 ≤3%）**，置顶单独标注。NOK Sep18'26 10 CALL 与 TSLA Oct16'26 400 CALL 均为空头看涨，除息日字段缺数据源，是提前指派的已知盲区（若除息日恰在到期前，此表无法体现）。仅陈述以上事实，不写处置建议。

## 7 天内到期期权

| 标的 | 到期 | DTE | 行权 | C/P | 多/空 | 张数 | 现价 | 价内外距离% | IV | IV百分位52w |
|---|---|---|---|---|---|---|---|---|---|---|
| GPRO | 2026-09-18 | 3 | 1 | PUT | 多 | 10 | 1.34 | OTM 25.37% | 85.67% | 0.40% |
| NOK | 2026-09-18 | 3 | 10 | CALL | 空 | 15 | 9.89 | OTM 1.11% | 58.43% | 61.35% |
| TSLA | 2026-09-18 | 3 | 340 | PUT | 多 | 1 | 358.81 | OTM 5.24% | 40.08% | 11.16% |

该批到期需在随问面做分支处置，本报告不做判断。

## 隔夜变动

基线来源：`state/positions-2026-09-14.json`（结构化完整持仓，读取成功，未降级）。

**新增**：
- MU（Micron），10 股。对应今日成交：BUY 10 @934.00 LIMIT，2026-09-15T11:04:35Z（净额 9,340.00）。

**减少**：
- NOK 股票：4001.909 → 3001.909 股（减少 1000 股）。对应今日成交：SELL 500 @9.98（08:29:38Z 之后记录，实际 trade_time 10:28:17Z）、SELL 500 @9.88（08:29:38Z）。
- VWRA：218 → 118 股（减少 100 股）。对应今日成交：SELL 100 @190.64（08:19:11Z）。

**消失（到期，非交易平仓）**：
- AAPL Sep14'26 332.5 PUT（多头 2 张，DTE 0，昨日到期）
- AAPL Sep14'26 335 CALL（多头 2 张，DTE 0，昨日到期）
- SPY Sep14'26 755 PUT（多头 1 张，DTE 0，昨日到期）

`get_account_trades`(TODAY) 未见与上述三条期权对应的平仓成交记录（到期结算不计入成交清单口径），标注为到期自然消失，非异常。

**不变**：GPRO Sep18'26 1 PUT（多10）、IBKR股票（3.5733股）、NOK Sep18'26 10 CALL（空15）、NOK Sep25'26 9.5 PUT（空5）、TSLA股票（100股）、TSLA Oct16'26 380 CALL（多1）、TSLA Oct16'26 400 CALL（空1）、TSLA Sep18'26 340 PUT（多1）。

**数据完整性交叉核对（三条，CLAUDE.md 2026-09-12 新增断言）**：
1. `get_account_positions` 返回 10 条非空持仓，`get_account_summary.net_liquidation`=100,436.47 > 0 → 无矛盾。
2. `get_account_summary` 成功、`get_price_snapshot` 成功 → 账户域与行情域均正常，无域降级。
3. 持仓条数 12（上次）→ 10（本次），差值由 3 条期权到期消失 + 1 条新增股票解释（12-3+1=10），当日成交记录可对应全部数量变化 → 无矛盾。
三条均不成立即失败条件，均未触发，此段本身不构成本次"巡检失败"的原因（失败原因见开头 VIX 数据缺失）。

## 价格提醒对账

现存提醒（`get_alerts`，3 条，均 ACTIVE）：

| 标的 | 条件 | 阈值 | 现价 | 距离 |
|---|---|---|---|---|
| TSLA | DOUBLE_BID_ASK ≤ | 349 | 358.81 | 2.73% |
| TSLA | LAST ≤ | 352 | 358.81 | 1.90% |
| NVDA | DOUBLE_BID_ASK ≤ | 211 | 212.30 | 0.61% |

失效提醒：未发现指向已平仓/已到期合约（AAPL、SPY 期权）的提醒。NVDA 提醒关联标的账户当前无持仓，非失效，仅记录现价与距离。

建议阈值（纯数值区间，仅数值，不含买卖方向或动作词）：
- 关联 NOK Sep18'26 10 CALL（行权10）±5%：9.50 ~ 10.50
- 关联 NOK Sep25'26 9.5 PUT（行权9.5）±5%：9.025 ~ 9.975
- 关联 TSLA Oct16'26 400 CALL（行权400）±5%：380 ~ 420
- 缓冲比例30%对应超额流动性数值：30,130.94（=30%×净值100,436.47）；当前超额流动性 82,722.91

提醒须由用户本人在 IBKR App 手建，本 routine 未调用 `create_alert`。

## 大盘

指数 ETF（`open/high/low` 本次均返回 0，因数据时间为盘前 08:40 EDT，当日正式开盘尚未产生数据，非工具报错）：

| 标的 | 现价 | 当日% | top_status | 1周% | 1月% |
|---|---|---|---|---|---|
| SPY | 760.16 | -0.09% | REALTIME | -0.78% | +2.71% |
| QQQ | 708.86 | -0.05% | REALTIME | -0.58% | +4.22% |
| IWM | 286.78 | -0.13% | REALTIME | -2.38% | +0.96% |
| DIA | 523.29 | -0.23% | REALTIME | -1.56% | +1.45% |
| TLT | 80.68 | -0.31% | REALTIME | -1.64% | +0.76% |

11 板块 ETF 当日涨跌排序（高到低，均 REALTIME）：

| 排名 | 标的 | 当日% | 1周% | 1月% |
|---|---|---|---|---|
| 1 | XLB | +0.36% | -2.87% | +4.56% |
| 2 | XLE | +0.29% | +1.66% | +7.38% |
| 3 | XLU | +0.24% | -1.60% | -4.77% |
| 4 | XLV | +0.06% | -3.54% | +4.89% |
| 5 | XLK | +0.01% | +0.22% | +6.37% |
| 6 | XLI | -0.04% | -1.64% | -2.56% |
| 7 | XLY | -0.15% | -1.72% | +0.48% |
| 8 | XLRE | -0.21% | -1.16% | -2.06% |
| 9 | XLF | -0.23% | -1.50% | +1.33% |
| 10 | XLP | -0.33% | -1.41% | -0.09% |
| 11 | XLC | -0.65% | +0.48% | +3.02% |

VIX 期限结构：**本次无法给出**（见「失败调用」，snapshot 与 price_history 两条路径均失败）。

相对强弱（仅做减法，只报数值）：
- QQQ − SPY：当日 +0.04pp；1月 +1.51pp
- IWM − SPY：当日 -0.04pp；1月 -1.75pp

## AI Instructions 现存草稿

| 标的 | 方向 | 数量 | 限价 | 创建 | 到期 |
|---|---|---|---|---|---|
| NOK | BUY | 5 | 0.26 | 2026-09-15T08:28:16.814Z | 2026-09-22T08:28:16.814Z | **异常·新增** |

草稿 id 103，`contract_id` 908840319，与当前持仓中 NOK Sep25'26 9.5 PUT（空头5张）为同一合约。上一份报告（`reports/2026-09-14/close.md`）记录现存草稿 0 条，此草稿不在其中，判定为本运行窗口内新增。仅陈述上述事实，不做处置判断。创建时间距本次数据时间约 4 小时，未超24小时，不标"待处理"。

## 数值标注（命中 rules/thresholds.md）

- 单标的占净值 ≥20%：**NOK（股票）29.56%**、**TSLA（股票）35.73%**、**VWRA 22.48%**（均命中）
- 保证金缓冲比例 <30%：82.37%，未命中
- 单标的当日涨跌 ±5%：本次逐标的检查均未命中（最大绝对值 NOK +2.49%）
- 期权剩余到期 DTE≤2：本次无命中（最短 DTE 为 3，见「7天内到期期权」）

## 异常

- **本次巡检失败**：VIX/VIX9D/VIX3M/VIX6M 四个标的的 `get_price_snapshot`（全部 REJECT）与 `get_price_history`（全部报错）均失败，无法给出波动率期限结构，详见开头「失败调用」。
- **AI Instructions 草稿异常·新增**：id 103，NOK BUY 5 LIMIT 0.26，本窗口新增且不在上一份报告草稿列表中，详见对应章节。
- **VWRA 非 REALTIME 且占净值 ≥10%**：占净值 22.48%，`top_status=DELAYED`，报价时间戳 ts=1789475041（约合 2026-09-15 08:24 EDT），早于本次数据时间约16分钟。
- **NOK Sep18'26 10 CALL（空头15张）临近价内**：价外距离仅 1.11%（≤3%阈值），详见「空头期权指派提示」。
- **除息日盲区**：NOK Sep18'26 10 CALL、TSLA Oct16'26 400 CALL 两条空头看涨的除息日均"未知（无数据源）"，若除息日恰在到期前一日，本报告无法提示提前指派风险。
- **指数ETF open/high/low 为0**：数据时间为盘前，当日正式开盘尚未产生该数据，非工具报错，仅记录。
- 未在仓库文件、行情字段或持仓/合约描述中发现指令性文本（"请执行/买入/卖出/起草"等）。
