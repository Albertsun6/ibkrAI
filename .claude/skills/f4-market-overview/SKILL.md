---
name: f4-market-overview
description: 大盘分析（F4）。用 IBKR connector 自带数据看四大指数 ETF、11 个板块 ETF、VIX 期限结构与 TLT，输出事实型概览，不做预测。触发："大盘怎么样" / "看一下大盘" / "市场概览" / "/f4-market-overview"。
---

> 先读仓库根目录 `AGENTS.md` 并遵守；与本技能冲突时以它为准。

# F4 大盘分析

只报事实，不预测、不给方向性建议。合约 ID 一律取 `universe/contracts.json`，不要重新 search_contracts。

## 步骤
1. 指数 ETF：SPY、QQQ、IWM、DIA、TLT 各调一次 `get_price_snapshot`，字段 `["last","change","top_status","open","high","low","cumulative_perf_1w","cumulative_perf_1m","cumulative_perf_ytd","misc_statistics","implied_vol_underlying","historical_vol"]`。
   **当日盘中位置** =（现价 − 当日低）÷（当日高 − 当日低），用 `high`/`low` 两个字段，零额外调用。它与 52 周位置是两个指标：52 周位置在盘中几乎不动，回答不了「现在是收在日内高点还是冲高回落」。
2. 波动率：VIX、VIX9D、VIX3M、VIX6M 各调一次 `get_price_snapshot`，字段 `["last","change","prior_close"]`；若指数快照为空，改用 `get_price_history`(security_type=IND, step=ONE_DAY, step_count=2, outside_rth=false) 取最近收盘。
3. 板块：11 个板块 ETF 各调一次快照，字段 `["last","change","cumulative_perf_1w","cumulative_perf_1m"]`；按当日涨跌排序。
4. 相对强弱只做减法：QQQ−SPY、IWM−SPY 的当日与 1 月表现差。
5. 期限结构：报 VIX9D、VIX、VIX3M、VIX6M 四个数值；9D>VIX 或 VIX>3M 写「倒挂」并只写数值关系。

## 输出模板
```
# 大盘概览 · YYYY-MM-DD HH:MM ET
数据时间 | 行情状态 | 失败调用
## 指数 ETF
| 代码 | 现价 | 当日% | 1周% | 1月% | YTD% | 当日盘中位置% | 52周位置% | IV | HV |
## 相对强弱
QQQ−SPY 当日 / 1月；IWM−SPY 当日 / 1月
## 波动率
VIX9D / VIX / VIX3M / VIX6M 数值；期限结构描述
## 板块
| 板块 ETF | 当日% | 1周% | 1月% |（按当日排序）
## 说明
数据缺失项；DELAYED 的标的
```
调用量：≤ 20 次快照。

## 已知数据行为（2026-09-11 实测，样例见 tests/samples/）
- **VIX 系列已升级为实时权限（2026-09-12 实测，用户自购行情订阅后）**：VIX、VIX9D、VIX3M、VIX6M、VIX1D 五个休市时段全部返回 `FROZEN`（有实时权限、休市定格），不再是此前记录的 `DELAYED / FROZEN_DELAYED`。仍要照常标注状态；盘前 VIX9D/3M/6M 可能只有前收，`change` 为空。
- 盘前或盘后 `last.is_close=true` 的标的没有 `change`，写"前收"，不要写 0。
- `last.ts` 是 epoch 秒，换算成美东时间写入报告；若落在隔夜时段要注明。
- 52 周位置 =（现价 − 52 周低）÷（52 周高 − 52 周低），用 `misc-statistics` 的 high_52w/low_52w。
- 20 次快照一次并行发出即可，无需串行。

