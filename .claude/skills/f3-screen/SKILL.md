---
name: f3-screen
description: 选股筛选（F3）。按用户给的条件（如 IV 百分位、距 52 周高点距离、1 月表现、日均成交额、股息率）用 IBKR 快照逐个筛选候选池（universe/core.csv，单次 ≤ 60 个标的），输出候选表，不给评级。触发："帮我筛一下" / "选股" / "哪些标的 IV 高" / "找找接近 52 周新高的" / "/f3-screen"。
---

# F3 选股筛选

## 边界
- 只用 IBKR connector 自带数据，没有全市场扫描器；候选池来自 `universe/core.csv`（或用户临时给的列表），**单次 ≤ 60 个标的**。
- 只报数值、只做排序过滤，**不给评级、不给买卖建议**。用户要建议时转到 F2（单标的）或 F5（组合）。
- 快照逐个调用，每个标的 1 次；不取期权链（那是 F2 的事）。

## 输入
| 项 | 说明 | 缺失时 |
|---|---|---|
| 筛选条件 | 一个或多个，见下表 | 必问 |
| 排序字段 | 按哪个指标排、升序还是降序 | 默认按第一个条件的字段 |
| 候选池 | 默认 `universe/core.csv` 的 `symbol` 列；用户可给自定义列表或按 `group` 列筛子集 | 默认全池 |

可用指标（全部来自 `get_price_snapshot`，字段名在括号里）：

| 指标 | 字段 | 说明 |
|---|---|---|
| 现价、当日% | `last`、`change` | |
| 距 52 周高点 % | `misc_statistics` | (high_52w − last) ÷ high_52w |
| 52 周位置 % | `misc_statistics` | (last − low_52w) ÷ (high_52w − low_52w) |
| 1 周 / 1 月 / YTD / 1 年 % | `cumulative_perf_1w/1m/ytd/1y` | **股票在盘前可能为空**（F2 实测），为空写「—」，不用 0 |
| IV、HV、IV−HV | `implied_vol_underlying`、`historical_vol` | 年化 |
| IV 百分位 13w/26w/52w | `implied_volatility_percentile` | 0 到 1 的分数，报告乘 100 |
| 日均成交额（90 日） | `avg_90d_usd_volume` | 美元 |
| 股息率 | `dividend_yield` | |
| 行情状态 | `top_status` | REALTIME / DELAYED |

## 步骤
1. 读 `universe/core-contracts.json`（symbol → contract_id、exchange 的缓存）。候选池里没有缓存的标的，用 `search_contracts` 解析：取 `symbol` 精确匹配、`country_code` 为 US、sections 含 STK 的主上市行，**把结果追加写回缓存文件**。
2. 对候选池每个标的调一次 `get_price_snapshot`，`market_data_names` 只带筛选与排序用到的字段，外加 `["last","change","top_status"]`。一次并行发出。
3. 按条件过滤，按排序字段排序。条件里用到的字段缺失的标的**不静默丢弃**，单独列在「数据缺失」段。
4. 输出。

## 输出
```
# 筛选 · YYYY-MM-DD HH:MM ET
候选池：<来源与个数> | 条件：<原样复述> | 排序：<字段, 升/降> | 行情状态：<REALTIME n 个 / DELAYED n 个> | 失败调用 <n>

## 命中（n 个）
| 代码 | 现价 | 当日% | <条件字段…> | <排序字段> | 状态 |

## 未命中（n 个）
只列代码与被哪个条件排除

## 数据缺失（n 个）
代码 + 缺哪个字段

## 说明
调用量、缓存新增的合约、DELAYED 的标的
```

## 已知数据行为
- `cumulative_perf_*` 对股票在盘前常为空，ETF 正常；盘中大多有值。为空不要用历史 K 线补算（那会让 56 个标的的调用量翻倍），写「—」。
- `implied_volatility_percentile` 的三个窗口都是"高于该值的比例"式分数，报告时统一乘 100 并注明窗口。
- 盘前或盘后 `last.is_close=true` 的标的没有 `change`，写「前收」。
