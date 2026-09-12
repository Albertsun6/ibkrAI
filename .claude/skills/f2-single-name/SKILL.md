---
name: f2-single-name
description: 单标的分析与期权链分析（F2）。给一个美股 ticker，用 IBKR connector 输出价格与趋势、波动率（IV/HV/IV 百分位）、期权链切片（含 bid/ask/IV/OI）、主题与关联公司。可给观察与情景，不写买卖指令。触发："分析一下 XXX" / "看看 XXX 的期权链" / "/f2-single-name XXX"。
---

# F2 单标的分析

不写"应买 / 应卖"；情景只用条件句描述。持仓相关数值从 `get_account_positions` 读，不臆测。

## 步骤
1. `search_contracts(query=ticker)`，选 symbol 精确匹配、sections 含 OPT 的美国主上市行，取 `underlying_contract_id`。
2. `get_price_snapshot`，字段 `["last","bid_ask","change","top_status","volume","avg_90d_usd_volume","misc_statistics","implied_vol_underlying","implied_volatility_percentile","historical_vol","cumulative_perf_1w","cumulative_perf_1m","cumulative_perf_ytd","cumulative_perf_1y","dividend_yield","underlying_today_option_volume","underlying_avg_option_volume"]`。
3. `get_price_history`(security_type=STK, step=ONE_DAY, period=SIX_MONTHS, outside_rth=false)：算 20/50/120 日均线位置、6 个月高低、近 5 日涨跌。
4. `get_option_parameters(underlying_contract_id)`：取 DTE ≥ 3 的最近 1 个周度 + 最近 2 个 regular 月度到期；同一日期有多个 trading_class 时选标准的（如 TSLA 而非 2TSLA）。
5. 每个到期 `get_option_data(expiration_id, min_strike, max_strike)`，范围 = 现价 ×(1±5%)；链有 2.5 美元中间档时只取 5 美元网格，现价上下各 3 档。
6. 对切片里每张 call 与 put 调 `get_price_snapshot`（字段 `["bid_ask","last","top_status","implied_vol","option_open_interest","option_volume"]`），总数 ≤ 40 次；超出则缩到上下各 3 档。
7. `get_company_themes` 与 `get_company_connections` 各一次。
7b. **相对 SPY**：对 SPY（contract_id 756733，已在 `universe/contracts.json` 缓存）调一次 `get_price_history`，与第 3 步的日线序列做差，给出近 5 日、1 月、YTD 的超额收益。做法与 F4 的 QQQ−SPY 减法相同。只多 1 次调用。
7c. **事件**：本机随问面用 WebSearch 查该标的最近与下一次财报日；查不到、或在云端无联网时，按规格的降级写法固定写「财报日：未知（未接外部源）」。**不允许省略这一段**——规格作者正是预见到接不到源，才要求把不确定性显式摆出来。IV 百分位的解释高度依赖是否临近财报。
8. 若账户持有该标的或其期权，附「本账户持仓」段（数量、均价、盈亏、期权 DTE 与价内外）。

## 输出模板
```
# 单标的 · TICKER · YYYY-MM-DD HH:MM ET
数据时间 | 行情状态 | 失败调用
## 价格与趋势
现价 / 当日% / 1周 / 1月 / YTD / 1年；52 周高低与位置%；6 个月高低；20/50/120 日均线相对位置；90 日日均成交额
## 波动率
IV / HV / IV−HV；IV 百分位 13w/26w/52w；今日期权成交量 vs 均值
## 期权链切片
每个到期一张表：| 行权 | Call bid/ask | Call IV | Call OI | Put bid/ask | Put IV | Put OI |
## 相对 SPY
近 5 日 / 1 月 / YTD 的超额收益（个股 − SPY）
## 事件
财报日：<日期> 或「未知（未接外部源）」；其它已知事件
## 主题与关联
## 本账户持仓（若有）
## 情景（条件句，不含指令）
## 说明
```

## 已知数据行为（2026-09-11 实测，样例见 tests/samples/）
- 股票的 `cumulative_perf_*` **对个股极不可靠**：TSLA 盘前全空；2026-09-11 收盘后 F3 实测 56 个个股 56/56 全空。ETF 正常。单标的分析里 1 周 / 1 月 / YTD 一律改用 `get_price_history` 日线计算（单标的只多 1 次调用，值得）。
- **美股期权为实时权限（2026-09-12 实测）**：期权合约快照 `top_status` 返回 `FROZEN`（休市定格）而非 `FROZEN_DELAYED`，报价与 IV 可按实时对待。**非美股上市标的仍是延迟**：VWRA(LSEETF) 返回 `FROZEN_DELAYED` 且 `bid-ask` 为空对象，涉及此类标的必须显著标注。
- 盘前或盘后期权快照：`last.is_close=true`、`option-volume` 为 0、bid/ask 仍有报价；报告用 bid/ask，注明 last 为前收。
- 同一行权价的 Call 与 Put 返回相同 `implied-vol`，OI 分别在 `callInterest` / `putInterest`。
- 一次完整运行的调用量：1 快照 + 1 日线 + 1 到期表 + 3 链 + 32 合约快照 = 38 次，并行发出约 1 分钟。

