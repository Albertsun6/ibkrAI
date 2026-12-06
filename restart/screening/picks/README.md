# 选股脚本（issue #50）

生成引擎「选股」页用的 `restart/engine/config/stock_picks.json`。只读公开数据，**不连 IBKR、不下单**。

## 规则（峰哥 2026-10-04 20:52、20:58 HKT 确认）

- 30 只 = **AI 产业链 15 只** + **分散底仓 15 只**；另有「峰哥关注」栏，不占名额。
- AI 产业链：从 `ai_universe.yaml`（40 只，9 个环节）挑。MU、NVDA、SPCX、TSLA 点名必进，不参加排名；其余要流动性 ≥6 分，先给还没有股票的环节各取 1 只（该环节日均成交额最高），再按日均成交额补满 15 只，每个环节最多 2 只（点名的也算）。可以是在美上市的外国公司（ADR 等）。
- 分散底仓：标普 500 ∪ 纳指 100，按日均成交额前 300 只为股票池；名额 科技2/金融3/医疗3/消费2/能源2/工业1 + 基本面 2（不同板块）；板块内按 流动性评分→日均成交额；已选进 AI 的排除，AI 清单里落选的可以进。
- 流动性评分（峰哥已确认）：日均成交额 60% + 买卖点差 30% + 日均成交股数 10%，池内排名十分位换算 1–10 分；≤5 分排除（点名必进不受限）。不在股票池里的 AI/关注股（如 TSM、NOK）用同一把尺子打分，不挤掉原有股票。
- 新股不满 63 个交易日按实有天数算（至少 20 日），不再让脚本报错停下。

## 文件

| 文件 | 作用 |
|---|---|
| `run_picks.py` | 脚本 |
| `ai_universe.yaml` | AI 产业链候选清单（加减 AI 股只改这里） |
| `watchlist.yaml` | 峰哥关注（首批 NOK） |
| `verified_profiles.json` | 网络核对过的公司名、总部、CEO（含中文 `headquarters_zh`、`ceo_zh`，是脚本输入，重跑不丢） |
| `译名依据.md` | 中文译名的出处和把握 |
| `output/` | 每次生成的明细：`pool_scores.csv`（股票池算分）、`ai_candidates.csv`（AI 候选）、`fundamentals_screen_log.csv`、`选股结果.md` |
| `cache/` | 下载缓存（不入库） |
| `tests/` | 测试（不联网） |

## 怎么跑

```bash
cd restart/screening/picks
python3 -m venv .venv && .venv/bin/pip install -r requirements.txt   # 或 uv venv / uv pip

# 1) 美股交易时段（香港时间 21:30–04:00；11 月初美国冬令时后 22:30–05:00）先抓真实买卖报价：
.venv/bin/python run_picks.py --quotes      # 抓 3 次、每次隔 10 分钟，取中间值，存 cache/quotes.json（约半小时）
# 2) 生成名单（写 ../../engine/config/stock_picks.json 和 output/）：
.venv/bin/python run_picks.py               # 用缓存；缺的股票只补下载缺的
.venv/bin/python run_picks.py --refresh     # 全部重新下载（成分股、行情、公司资料、财报、上市目录）

# 测试
.venv/bin/python -m pytest -q tests
```

**点差口径**：有够新（距行情截止日 ≤7 天）、覆盖 ≥90% 的 `cache/quotes.json` 时用盘中真实报价（个别缺的用估算并逐只注明）；否则**全部**用日线高低价估算，`stock_picks.json` 里 `spread_status` 写「点差为估算，待开盘实测重跑」，不混用两种口径。`--quotes` 在非交易时段直接退出、不写文件。

新入选的股票如果不在 `verified_profiles.json` 里，脚本会打印「未经核对」警告，并在理由里注明；要先上网核对公司名/总部/CEO（含中文）再补进去。

## 数据源（全部免费，不用账号，不订付费数据）

- Wikipedia：标普 500、纳指 100 成分股名单
- Yahoo Finance（yfinance）：日线、公司资料、年报、买卖报价（非官方接口，偶尔限流）
- nasdaqtrader.com 全美上市股票目录：核对交易所、是否 ADR
