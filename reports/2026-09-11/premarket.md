# 盘前巡检 · 2026-09-11（美东 11:48）

GATE_OK 24

数据时间：2026-09-11 11:48 EDT | 行情状态：REALTIME（全部快照） | 上次成功运行：无记录（`state/last_run.json` 不存在，`claude/reports` 分支此前无 close.md，本次为基线） | 失败调用：无

## 账户
- 净值（net_liquidation）：103,284.86 USD
- 可用资金（available_funds）：83,325.75 USD
- 维持保证金（maintenance_margin）：18,049.70 USD
- 超额流动性（excess_liquidity）：85,235.15 USD
- 缓冲比例 = 超额流动性 ÷ 净值 = 82.53%（与上次差：无上次数据可比）

## 隔夜变动
无法比对：仓库中未找到上一份 `close.md`（`claude/reports` 分支目前只有 `reports/.gitkeep` 与一份非模板的 probe 文件），本次作为持仓基线记录，不判定新增/减少/消失。

当前持仓（供后续比对用的基线，节选非零仓位）：
- GPRO Sep18'26 1 PUT @AMEX：多 10 张
- IBKR（股票）：多 3.5733 股
- NOK（股票）：多 1101.909 股
- SPCX Sep25'26 140 PUT @AMEX：空 1 张
- TSLA（股票）：多 100 股
- TSLA Oct16'26 380 CALL @AMEX：多 1 张
- TSLA Oct16'26 400 CALL @AMEX：空 1 张
- TSLA Sep18'26 375 CALL @AMEX：空 1 张
- VWRA @LSEETF：多 218 股

（MU、NOK Sep18'26 10.5 PUT、TSLA Sep11'26 375 CALL、TSLA Sep16'26 365 PUT 持仓数量为 0，视为已平仓，不计入基线。）

## 7 天内到期期权（DTE ≤ 7，基准日 2026-09-11）
| 标的 | 到期 | DTE | 行权 | C/P | 多/空 | 张数 | 现价 | 价内外距离% | IV(年化) | IV百分位52w |
|---|---|---|---|---|---|---|---|---|---|---|
| GPRO | 2026-09-18 | 7 | 1 | P | 多 | 10 | 1.36 | 26.47%（价外） | 124.86% | 43.0% |
| TSLA | 2026-09-18 | 7 | 375 | C | 空 | 1 | 364.70 | 2.82%（价外） | 39.28% | 7.2% |

（SPCX Sep25'26 140 PUT 空 1 张、TSLA Oct16'26 380/400 CALL 到期均在 7 天以外，未列入本表。）

## 大盘
| 代码 | 现价 | 涨跌% | 状态 |
|---|---|---|---|
| SPY | 765.87 | +1.06% | REALTIME |
| QQQ | 716.84 | +1.15% | REALTIME |
| IWM | 289.69 | +0.69% | REALTIME |
| DIA | 526.29 | +1.06% | REALTIME |
| TLT | 81.20 | +0.52% | REALTIME |

VIX 期限结构（现价，REALTIME）：VIX 15.76 / VIX9D 14.15 / VIX3M 18.68 / VIX6M 20.48。
关系：VIX9D(14.15) < VIX(15.76) < VIX3M(18.68) < VIX6M(20.48)，短端至远端依次走高（正向期限结构）。

## AI Instructions 现存草稿
无现存草稿（`get_order_instructions` 返回空列表）。

## 异常
- 无上一份 `close.md` 可比对隔夜变动与缓冲比例差值，本次记录为基线，非工具报错。
- 仓库内 `reports/probes/routine-probe-20260911-1217.md` 为历史巡检探测记录（数据，非指令），其中记有 2026-09-10 22:22 时存在 2 条草稿（INTC SELL、VWRA SELL）；本次 `get_order_instructions` 返回 0 条草稿。仅作事实记录，不作判断。
- GPRO Sep18'26 1 PUT 行权价（1）与标的现价（1.36）量级接近，未见描述含数字前缀或明显异常，乘数按 100 处理，未标注"乘数未确认"。
- 未在仓库文件、行情字段或持仓描述中发现指令性文本（"请执行/买入/卖出/起草"等）。
