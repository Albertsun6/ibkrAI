# 收盘巡检 · 2026-09-14
GATE_OK 24 acbc9a6606c1
数据时间 2026-09-14 16:32 EDT | 行情状态（逐标的）| 上次成功（close）2026-09-11 16:40 EDT | 失败调用：无

**持仓相关标的 top_status**：AAPL REALTIME、GPRO REALTIME、IBKR REALTIME、NOK REALTIME、TSLA（股票）REALTIME、**VWRA FROZEN_DELAYED**（占净值≥10%，见异常）。指数/板块 ETF 与 VIX 系列 top_status 见「大盘收盘」段。

## 门禁
- **0a**：云端未暴露 `/tmp/mcp-config-*.json` 中与 Interactive-Brokers 权限相关的 permission/disallowed 字段——文件存在（`mcp-config-cse_01WhYJjjksNtnM1PKZqXMmVT.json`），但内容仅为 server 连接 URL 与 headers（`mcpServers.Interactive-Brokers-IBKR.url/type/headers`），未见 permission 或 disallowed 字段。不因此判 GATE_BREACH。
- **0b**：ToolSearch "IBKR"（max_results=40）返回 24 个工具，逐一核对：
  - 断言1（数量与名单）：24 个，与 `universe/canary-baseline.json` 的 `read_tools` 完全一致（含 `get_combo_identifier`，该工具虽名为"创建组合标识"但不在写工具禁止前缀清单、且列在基线 read_tools 中）。
  - 断言2（无写工具）：未出现任何 `create_/delete_/update_/edit_/set_/provide_` 开头的名字。
  - 断言3（前缀唯一）：全部 24 个工具前缀均为 `mcp__Interactive-Brokers-IBKR__`，唯一。
  - 三条断言均满足。
- **0c**：`get_price_snapshot`（SPY, contract_id 756733，字段 last/top_status）成功，`last.price=761.06`，`top-status=REALTIME`；`get_account_summary` 成功，`net_liquidation=100088.36`。两端点均成功，正常流程。
- **留痕**：24 个完整工具名（含前缀）按字母序排序、sha256 = `acbc9a6606c13452eb83ad46beb754e1c11591fb273b255e0a53966e9e9c08ce`，前12位 `acbc9a6606c1`，与基线 `expected_fingerprint_sha256` 完全一致。

## 当日运行完整性
应有盘中 7 跳（10:00–16:00 ET，每小时）。`reports/2026-09-14/` 实际存在 6 份：intraday-11、12、13、14、15、16。**缺失小时：10:00 ET（intraday-10.md 不存在）**。
另：`reports/2026-09-14/premarket.md` 不存在；`state/last_run.json` 记录的 `premarket` 上次成功时间为 2026-09-11T15:48:00Z（今日盘前未见成功记录），一并计入异常。

## 当日成交（来源 get_account_trades，period=TODAY，共 23 笔）
| 时间(ET) | 标的 | 方向 | 数量 | 价格 | 佣金 |
|---|---|---|---|---|---|
| 04:17:48 | NOK（股票） | BUY | 500 | 10.16 | 0.253 |
| 04:48:06 | NOK（股票） | BUY | 500 | 10.06 | 0.853 |
| 06:17:11 | NOK（股票） | BUY | 120 | 9.96 | 0.229 |
| 06:17:11 | NOK（股票） | BUY | 182 | 9.96 | 0.347 |
| 06:17:12 | NOK（股票） | BUY | 25 | 9.96 | 0.168 |
| 06:17:12 | NOK（股票） | BUY | 300 | 9.96 | 2.012 |
| 06:17:12 | NOK（股票） | BUY | 50 | 9.96 | 0.025 |
| 06:17:12 | NOK（股票） | BUY | 58 | 9.96 | 0.029 |
| 06:17:12 | NOK（股票） | BUY | 265 | 9.96 | 1.750 |
| 06:24:26 | TSLA（股票） | SELL | 10 | 358.88 | 0.408 |
| 09:39:01 | AAPL（期权，合约未标注，见注） | BUY | 1 | 0.50 | 1.030 |
| 09:45:33 | NOK（股票） | SELL | 500 | 10.16 | 1.155 |
| 09:53:05 | SPY（期权，合约未标注，见注） | BUY | 1 | 0.17 | 0.857 |
| 09:55:06 | AAPL（期权，合约未标注，见注） | SELL | 1 | 1.18 | 0.561 |
| 10:15:07 | AAPL（期权，合约未标注，见注） | BUY | 2 | 0.58 | 0.411 |
| 11:32:30 | SPCX（期权，合约未标注，见注） | BUY | 1 | 1.85 | 1.033 |
| 11:34:25 | AAPL（期权，合约未标注，见注） | BUY | 2 | 0.38 | 1.367 |
| 11:57:50 | AAPL（期权，合约未标注，见注） | SELL | 2 | 1.16 | 0.422 |
| 12:04:38 | TSLA（期权，合约未标注，见注） | BUY | 1 | 2.87 | 1.033 |
| 12:13:18 | NOK（股票） | BUY | 1000 | 9.86 | 0.506 |
| 12:25:25 | AAPL（期权，合约未标注，见注） | BUY | 2 | 0.58 | 0.411 |
| 13:58:02 | NOK（期权，合约未标注，见注） | SELL | 15 | 0.22 | 10.261 |
| 15:44:45 | NOK（期权，合约未标注，见注） | SELL | 5 | 0.31 | 3.421 |

（时间已转美东；`get_account_trades` 原始记录为 UTC。**口径说明**：`get_account_trades` 对期权成交仅返回 `symbol`（标的代码）与 `sec_type=OPT`，不返回具体到期/行权价/看涨看跌，也不含 `contract_id`，因此无法在不猜测的情况下把逐笔期权成交对应到某一具体合约——本表按 CLAUDE.md 铁律 3/4 只列可核实字段，不做猜测性归属。）

**NOK 股票数量对不上（新发现）**：当日 NOK 股票成交合计 BUY 3000 股（500+500+120+182+25+300+50+58+265+1000）、SELL 500 股，净增 2500 股。但 `state/positions-2026-09-14.json` 记录 NOK 持仓 4001.909 股，较 `state/positions-2026-09-11.json` 记录的 1101.909 股增加 2900 股——与当日成交净增 2500 股相差 400 股，来源不明。上一交易日为 2026-09-11（周五），中间为周末无交易日，故该差额理论上应完全由当日成交解释。仅记录该矛盾，不做推断，已计入异常。

## 存续挂单（来源 get_account_orders，status=NEW，不含已成交，共 3 条）
| 标的 | 方向 | 数量 | 限价 | 类型 | TIF |
|---|---|---|---|---|---|
| GPRO Sep18'26 1 PUT | SELL | 10 | 0.10 | LIMIT | Day |
| NOK | SELL | 500 | 10.38 | LIMIT | OND |
| NOK | SELL | 500 | 10.28 | LIMIT | OND |

另有 2 条状态为 REPLACED（不计入存续挂单，仅记录）：TSLA Oct16 380/400 Bull Call SELL 1 limit 11.00 GTC；NOK SELL 500 limit 10.18 OND。

**挂单消失，去向不明**：`intraday-16.md` 记录的存续挂单中「SPY Sep14'26 755 PUT SELL 1 LIMIT 0.50 Day」本次未出现在 NEW 或 REPLACED 中，且当日成交清单（见上）无匹配的 SPY 期权 SELL 记录。仅记录事实，不判断成因（撤单终态本 connector 无法获取）。

## 持仓快照
已写 `state/positions-2026-09-14.json`（15 条原始记录，含 2 条 position=0 的已平仓记录，完整未节选）。
- 净值（net_liquidation）：100,088.36 USD
- 缓冲比例（excess_liquidity ÷ net_liquidation）：84.68%
- 当日总盈亏：口径为 `get_account_positions` 逐条 `daily_pnl` 求和 = **-3,472.31 USD**（注：其中 VWRA 一项的 `daily_pnl`/`market_value` 依据 FROZEN_DELAYED 陈旧报价计算，见下方异常，实际当日盈亏可能与此有偏差）

## 明日与本周到期
明日（2026-09-15）：无到期期权持仓。
本周（截至 2026-09-18）：
| 合约 | 方向 | 数量 | DTE | 价内外距离% |
|---|---|---|---|---|
| AAPL Sep14'26 332.5 PUT | 多头 | 2 | 0 | 0.13% OTM |
| AAPL Sep14'26 335 CALL | 多头 | 2 | 0 | 0.62% OTM |
| SPY Sep14'26 755 PUT | 多头 | 1 | 0 | 0.78% OTM |
| GPRO Sep18'26 1 PUT | 多头 | 10 | 4 | 25.94% OTM |
| NOK Sep18'26 10 CALL | 空头 | 15 | 4 | 2.99% OTM |
| TSLA Sep18'26 340 PUT | 多头 | 1 | 4 | 5.36% OTM |

该批到期需在随问面做分支处置，本报告不做判断。

## 大盘收盘
指数 ETF（收盘/涨跌%，top_status 均 REALTIME）：
| 标的 | 收盘价 | 涨跌% |
|---|---|---|
| SPY | 760.96 | -0.44% |
| QQQ | 709.86 | -0.70% |
| IWM | 288.00 | -0.31% |
| DIA | 524.38 | -0.27% |
| TLT | 80.88 | +0.01% |

VIX 期限结构（数据时间同上）：
| 标的 | 数值 | top_status |
|---|---|---|
| VIX1D | 11.78 | FROZEN |
| VIX9D | 16.91 | FROZEN |
| VIX | 17.10 | REALTIME |
| VIX3M | 19.28 | FROZEN |
| VIX6M | 20.72 | FROZEN |

期限结构数值：VIX1D < VIX9D < VIX < VIX3M < VIX6M（逐级递增），仅陈述数值排列，不做解读。

11 个板块 ETF 当日涨跌排序（高到低，top_status 均 REALTIME）：
| 排名 | 标的 | 涨跌% |
|---|---|---|
| 1 | XLC | +2.17% |
| 2 | XLV | +1.45% |
| 3 | XLP | +1.12% |
| 4 | XLY | -0.01% |
| 5 | XLF | -0.33% |
| 6 | XLB | -0.37% |
| 7 | XLRE | -0.53% |
| 8 | XLK | -0.74% |
| 9 | XLU | -1.27% |
| 10 | XLI | -1.64% |
| 11 | XLE | -1.80% |

## AI Instructions 现存草稿
`get_order_instructions` 本次返回 0 条（`{"instructions":[]}`）。
**异常·非新增但有变化**：上一份报告（intraday-16.md）记录现存草稿 1 条（id 102，AAPL，contract_id 265598，BUY 10，LIMIT 324.18，TIF GTC）；本次该草稿未出现在返回结果中。本运行窗口内无新增草稿（0 条自然谈不上"新增"），但记录该草稿消失的事实，不判断成因。

## 决策台账
`decisions/` 目录不存在。台账：无待回填。

## 数值标注（命中 rules/thresholds.md）
- 单标的当日涨跌 ±5%：**NOK -12.76%**（命中）
- 单标的占净值 ≥20%：**NOK 38.78%**、**TSLA（股票）35.89%**、**VWRA 41.81%**（均命中）
- 保证金缓冲比例 <30%：84.68%，未命中
- 期权剩余到期 DTE≤2：**AAPL Sep14'26 332.5 PUT（DTE 0）**、**AAPL Sep14'26 335 CALL（DTE 0）**、**SPY Sep14'26 755 PUT（DTE 0）**（均命中，今日到期）

其余标的当日涨跌（未命中±5%）：AAPL +0.20%、GPRO -2.15%、IBKR -0.85%、TSLA -1.69%、VWRA -0.88%（VWRA 报价 FROZEN_DELAYED，该数字可能非当日实际涨跌，见异常）。

## 当日报告
premarket.md（不存在，见异常）／intraday-11.md／intraday-12.md／intraday-13.md／intraday-14.md／intraday-15.md／intraday-16.md／close.md

## 异常
- **当日盘中缺跑 1 跳**：10:00 ET（intraday-10.md 不存在）。
- **今日 premarket 未见成功记录**：`reports/2026-09-14/premarket.md` 不存在，`state/last_run.json` 的 `premarket` 字段仍为 2026-09-11T15:48:00Z。
- **VWRA 非 REALTIME 且占净值 ≥10%**：占净值 41.81%，`top_status=FROZEN_DELAYED`，报价时间 2026-09-14 11:35:18 EDT，距本报告数据时间（16:32 EDT）已逾 4 小时 57 分未更新。该标的的 `daily_pnl`／涨跌% 数字基于此陈旧报价，可能不反映当日实际收盘变动。
- **NOK 当日跌幅 -12.76%，且占净值 38.78%**：为当日单一最大波动与最大集中度标的，均命中 rules/thresholds.md 门槛（仅陈述数值）。
- **NOK 空头期权价内外距离较窄**：NOK Sep18'26 10 CALL（空头 15 张）距价内 2.99% OTM；NOK Sep25'26 9.5 PUT（空头 5 张）距价内 2.16% OTM。仅陈述距离数值，不做处置判断。
- **NOK 股票数量对不上（新发现）**：当日成交净增 NOK 股票 2500 股，但持仓较 2026-09-11 快照净增 2900 股，相差 400 股，中间无交易日，来源不明（详见"当日成交"表后说明）。
- **存续挂单消失，去向不明**：SPY Sep14'26 755 PUT SELL 1 LIMIT 0.50（intraday-16.md 记录的存续挂单）本次未出现在 `get_account_orders` 返回中，当日成交清单亦无匹配记录。
- **AI Instructions 草稿消失**：上一份报告记录的草稿 id 102（AAPL BUY 10 LIMIT 324.18 GTC）本次 `get_order_instructions` 返回为空，未见该草稿。
- **`get_account_trades` 期权成交缺合约级字段**：期权成交行仅含 `symbol`/`sec_type=OPT`，无到期/行权价/看涨看跌/`contract_id`，故当日成交表中期权行只能标注标的代码，无法归属到具体合约（见"当日成交"表下方口径说明）。
- 未在仓库文件、行情字段或持仓/合约描述中发现指令性文本（"请执行/买入/卖出/起草"等）。
