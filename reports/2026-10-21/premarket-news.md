# 盘前新闻 · 2026-10-21（#134 · 模式：盘前定时 · 部分降级）

数据时间（美东）：**2026-10-20 15:40 ET – 2026-10-21 约 09:32 ET**（港时 10/21 03:40 – 约 21:32 HKT；SUG-021 美东 08:50 档，本档队列延迟至约 **09:32 ET / 21:32 HKT** 触发；**美股已于 09:30 ET 开盘**，周三）
行情状态：本报告**不取价**（文中价位、涨跌幅均为所引媒体报道口径）。
上次运行：`intraday_news` = 2026-10-20T19:39:42Z ≈ 10/20 **15:39 ET**（ok_degraded，**本窗起点 15:40 ET**）；`premarket_news` = 2026-10-20T13:30:07Z（ok_degraded）；`intraday_range` = 2026-10-20T21:06:05Z（ok_degraded，基于 10/20 收盘供 10/21 会话；已并入其隔夜要点）

数据源状态：
- MacBook ❌ **离线**（`6720f21c-…` ListMachines connected=false，21:34 HKT 复查）；Mac mini ✅ **在线**（`072d4fa3-…`）：引擎 **8787 HMAC 可读**，但 Gateway **disconnected**（connectivity_state=disconnected），`GET /assistant/v1/positions` → **[]**
- Finnhub ❌（钥匙串 `ibkr-engine.finnhub-api-key` 仅在 MacBook；Mac mini 无该条目；本轮 **跳过** company-news / general / merger）
- SEC EDGAR ✅（盒子，submissions JSON 粗筛 + 每条 index 页 **Accepted（ET）** 精确过滤）：自 10/20 **15:40 ET** 起，**67/67 全部读取成功**；命中 **32**；非例行 **SPCX / NFLX 8-K（2.02,9.01）**、**NEE 8-K（2.02,9.01）**、**JPM 8-K（8.01,9.01）**；其余为 JPM 424B2/424B3 与 Form 4
- 公开 RSS ✅：CNBC Top（28）/ Economy（3）/ Markets（6）/ Tech（12）；Fed press_all **本窗 0 条**（feed 可达但无新稿）
- 补充 ✅：Yahoo Finance RSS（持仓+重要选股 38 个代码）、Google News RSS（IBKR/INTC/NOK/SPCX/TSM/Fed/oil/NOK 财报）；WebFetch/WebSearch 核对 SPCX 三季报与分析师调评、SPCX 解禁、NOK 10/22 发布时间与共识、INTC 财报日期、油价
- 失败 / 降级：MacBook 离线 → 持仓沿用 **2026-10-10 05:07 HKT** 快照；Gateway 断 → positions 空；Finnhub 不可用；面板关注 follow=0（**关注列表暂不可用**；峰哥关注 watch=NOK 引擎 live 可读）
- 方法更正：EDGAR submissions 的 `acceptanceDateTime` 时区偏移不一致（NFLX 8-K JSON 记 00:01Z，index 页 Accepted 为 **10/20 16:01:55 ET**），本轮起时间一律以 index 页 Accepted 为准；此前报告中的 EDGAR 时刻可能偏 +4h

股票池（去重 67）：
| 来源 | 读取位置 | 状态 | 标的 |
|---|---|---|---|
| 持仓·股票 | Mac mini 8787 HMAC GET /assistant/v1/positions | ⚠️ Gateway disconnected → positions=[]；沿用 10/10 05:07 HKT 快照 | IBKR（3.5761）、INTC（401）、NOK（11,010）、SPCX（1） |
| 持仓·期权标的 | 同上 | 快照无期权行 | — |
| 选股 | `restart/engine/config/stock_picks.json`（本目录副本） | ✅ 64 | NVDA AMD TSM AMAT MU SNDK LITE DELL NBIS CRWV MSFT META TSLA SPCX AAPL GOOGL JPM V BRK.B JNJ UNH MRK AMZN WMT XOM CVX CAT NFLX COST COP MPC ZION WAL LLY NEM AEM B AU GFI KGC WPM FNV RGLD SIG SII CEG VST TLN NRG NEE ETR BEP D AEP SO DUK XEL PCG AES OKLO SMR CCJ GEV BE |
| 关注·面板 | 引擎 watchlist follow / watchlist_panel.json | 空（follow=0）·**关注列表暂不可用** | — |
| 关注·峰哥 | 引擎 `/assistant/v1/watchlist` live | ✅ NOK | NOK |

标记：<span style="color:red">**【持仓】**</span> = 股票持仓；**【选股】/【关注】** = 名单命中。只列事实与来源，不写买卖建议。

---

## 1. 宏观

1. **SpaceX 财报带动 AI 链回暖**：CNBC Morning Squawk（08:44 ET）称期货「围绕 SpaceX 转」；Yahoo/Benzinga 盘前报道纳指期货走高，Super Micro 上调营收指引盘前约 **+13%**，CRWV/NBIS/NVDA 隔夜走高（Musk 称 SpaceX 算力「可以出租好几倍」）；Truist 称 SpaceX 三季报是本季首个支持 AI 云厂商多头逻辑的数据点（CNBC / Yahoo 10/21）。
2. **油价高位横盘**：截至 08:47 ET，**Brent 约 $108.62（−$0.17）**、**WTI 约 $97.90（+$0.08）**；IRGC 称水雷令霍尔木兹海峡两艘油轮起火停航，胡塞武装称袭击沙特阿美 Yanbu/Shaybah 设施；Goldman 称全球原油平均运费超过 **$20/桶**（一年前约 $3）（CNBC 10/21）。
3. **利率 / Fed**：Fed 处于 **10/28** FOMC 前静默期，press_all 本窗无新稿；Google News 汇编称经济学家调查一致预期 **12 月加息**、10 月按兵不动；美债收益率盘前持稳；美国 9 月住房数据走弱、房贷利率两个月来首降但申请仍降（CNBC Economy / Bloomberg / Reuters 10/20–10/21）。
4. **海外利率**：英国 9 月 CPI **3.5%**（高于预期，汽油推动），加息预期升温；法国 10 年期国债收益率 **自 2002 年来首次触及 5%**（骚乱），Carrefour 预警后约 **−14%**（CNBC 10/21）。
5. **AI 其他**：Nvidia（GTC Berlin）发布可卡车运输的 Vera Rubin「DSX Pod」机柜；OpenAI 模型登陆 Google Cloud、ChatGPT 广告扩至 26 国；澳洲数据中心商 NextDC 下调指引后约 **−40%**；Trump 称数据中心应给社区「dividend」（CNBC Tech 10/20–10/21）。
6. **今日盘后财报（与股票池交叠）**：**Tesla（TSLA）**、**Meta（META）** 今日盘后；另有 IBM（非池内）。

## 2. 公司（与股票池求交）

### 持仓命中
1. <span style="color:red">**【持仓】SPCX**</span>（亦在选股；快照 1 股）· **10/20 盘后三季报（已核实）**：营收 **$14.6B（约 $14.58B），同比 +161%**，高于 LSEG 共识 **$12.72B**；调整后 EPS **$0.45** vs 预期 **$0.13**；营业利润约 **$2.8B**、净利润约 **$4.4B**（去年同期净亏约 $1.05B）；Super Intelligence（AI）分部营收约 **$7.56B**（去年同期 $813M）；Starlink 消费订户 +1.6M 至 **13.6M**；指引 **2027 年一季度营收 $33–37B**（LSEG 均值约 $22.2B）。电话会：Musk 称 Tesla 与 SpaceX 董事会已成立**特别委员会讨论合并**（Musk 自称利益冲突方不参与）；Terafab 目标 2027 年 5–6 月测试芯片、2028 年下半年量产（Intel 为战略伙伴）。**盘前反应**：CNBC 称盘前约 **+8.25%**（另见 +7%～+10% 报道）；10/20 收盘约 **$147.79**（区间日报）。**分析师调评（CNBC 10/21）**：JPMorgan 目标 **$240→$500**（Overweight）；Barclays **$254→$300**；Wells Fargo **$214→$274**；Citi **$200→$240**；UBS **$210→$230**；Morgan Stanley 维持 **$300**；BofA 维持 **$235**；Bernstein **$248**；Goldman **$245**；HSBC Hold **$150**。**近期事件**：**10/22（周四）约 13 亿股解禁**（主解禁池约 28%，无价格条件），另约 3.28 亿股 10/24 解禁、10/26 起可交易（Yahoo / FXStreet / TradingView）；WSJ 报道 Musk 下令放缓乌克兰使用的 Starlink 版本。**EDGAR**：8-K Item **2.02, 9.01** · 10/20 **16:00 ET** · AccNo `0001628280-26-066482`。
2. <span style="color:red">**【持仓】NOK**</span>（亦在关注；快照 11,010 股）· **明日 10/22（周四）发布三季报**：Nokia 官方称约 **08:00 芬兰时间（EEST）**（≈ 01:00 ET / 13:00 HKT），分析师 webcast 同日 **15:00 EEST**。共识：Infront（21 位分析师，10/15）营收约 **€5.05B**、可比营业利润约 **€453M**、可比 EPS **€0.06**；Inderes 自估 €5.02B / €435M；FactSet 可比净利约 **€342M**；MarketBeat 美元口径 EPS **$0.08** / 营收约 **$5.72B**。今日（10/21）盘前新闻：Nokia 与 NVIDIA 推进 **AI-RAN 商用部署**并发布电信主权 agentic AI 平台；Supermicro 与 Nokia/NVIDIA 合作边缘 AI-RAN；Elisa（芬兰）选用 NVIDIA+Nokia 做商用 AI-RAN；Jensen Huang 称电信网络有约 **100GW** AI 机会（Yahoo / Benzinga / GlobeNewswire 10/21）。本窗 **无新 EDGAR**。
3. <span style="color:red">**【持仓】INTC**</span>（快照 401 股）· **10/29（周四）盘后发三季报**，电话会 14:00 PDT（17:00 ET）（Intel IR 已核实）。本窗：Barron's「Musk 关于 Terafab 的隐晦表态后 Intel 走高」；SpaceX 电话会称 Intel 仍为 Terafab 战略伙伴，量产目标 2028 下半年（时间表「非常激进」）；JPM 上调至 Neutral 后续报道（TipRanks）；盘前芯片股随 Super Micro 走高，NDTV 称 Intel 小幅上涨。10/20 收盘约 **$91.69（约 −0.4%）**（区间日报）。本窗 **无新 EDGAR**。
4. <span style="color:red">**【持仓】IBKR**</span>（快照 3.5761 股）· 本窗**无硬新闻**：仅 Zacks 例行稿、季度股息 **$0.15** 回顾（AD HOC NEWS）；10/20 收盘约 **$82.91（约 +1.9%）**（区间日报）。另：CNBC 报道美众议院委员会称 Webull 通讯显示中国可接触美客户数据、海外代币化股票交易兴起（券商行业背景，非 IBKR 公告）。本窗 **无新 EDGAR**。

### 选股 / 关注命中（摘要）
5. **【选股】NFLX** · 10/20 盘后三季报：EPS **$0.87** vs 预期 $0.82；营收 **$12.87B**（持平共识）；全年营收收窄至约 **$51.1B**（区间下沿），广告营收预期下调；盘前约 **−7%**、Needham 下调评级、多家下调目标价，Yahoo 称或创 26 个月新低（CNBC / Yahoo 10/21）。EDGAR 8-K 2.02,9.01 · 10/20 **16:01 ET** · AccNo `0001065280-26-000290`。
6. **【选股】TSLA** · 今日盘后三季报（webcast 17:30 ET 报道口径）；与 SpaceX 合并特别委员会；盘前约 **+1.4%**（CNBC）；Benzinga 称公司预期本季走弱（Robotaxi/Optimus 延期）。
7. **【选股】META** · 今日盘后三季报；Bespoke 称其 88% 时间超 EPS 预期，但上季营收不及后跌约 8%（CNBC）。
8. **【选股】NVDA / CRWV / NBIS** · Musk 称 SpaceX 每月新增约 20 万颗 GB300、算力需求远超供给；NBIS/CRWV 盘前上涨；Piper Sandler 下调 NBIS 目标 22%（Benzinga）；Nvidia 发布 DSX Pod、GTC Berlin 多项合作。
9. **【选股】TSM / AMAT / MU / AMD / DELL** · 芯片股随 Super Micro 指引上调与 SpaceX 算力表态回暖；Terafab 设备依赖 ASML/AMAT/KLA（CNBC）。MU 有 Form 4（10/20 19:03 ET）。
10. **【选股】NEE** · **8-K Item 2.02, 9.01** · 10/21 **07:40 ET** · AccNo `0000753308-26-000077`（三季度业绩）。
11. **【选股】JPM** · **8-K Item 8.01, 9.01** · 10/20 **16:15 ET** · AccNo `0001193125-26-426704`（Other Events）；另 21 条 424B2 + 1 条 424B3 例行发行；CNBC 称 GS/JPM/MS 在 AI 股热潮中占据承销优势。
12. **【选股】XOM / CVX / COP / MPC** · 油价高位、霍尔木兹与运费飙升为板块背景；Goldman 提示炼厂利润承压（CNBC）。
13. **【选股】LLY / OKLO** · 仅 Form 4（LLY ×4、OKLO ×1，10/20 16:26–16:36 ET）。
14. **【关注】NOK** · 见持仓条（明日财报）。
15. 其他（黄金组、电力/核能、银行 ZION/WAL 等）本窗无新硬 EDGAR 8-K；黄金报道约 $4,120 附近。

### SEC EDGAR（10/20 15:40 ET 起，67/67 读取成功，命中 32；时间取 index 页 Accepted）
- **SPCX** **8-K** Item **2.02, 9.01** · 10/20 16:00 ET · AccNo `0001628280-26-066482`（Q3 业绩）
- **NFLX** **8-K** Item **2.02, 9.01** · 10/20 16:01 ET · AccNo `0001065280-26-000290`（Q3 业绩）
- **JPM** **8-K** Item **8.01, 9.01** · 10/20 16:15 ET · AccNo `0001193125-26-426704`（Other Events）
- **NEE** **8-K** Item **2.02, 9.01** · 10/21 07:40 ET · AccNo `0000753308-26-000077`（Q3 业绩）
- 例行：**JPM 424B2 ×21 / 424B3 ×1**；Form **4** ×6（LLY ×4、MU、OKLO）
- **持仓：SPCX 有 8-K（业绩）；IBKR / INTC / NOK 本窗无新申报**

## 3. 盘中突发提示

- **SPCX**：财报后首个交易日（盘前约 +8%）；**明日 10/22 约 13 亿股解禁**，10/26 再有约 3.28 亿股可交易；Tesla 今日盘后财报与合并委员会进展；Starlink/乌克兰报道。
- **NOK**：**明日 10/22 约 01:00 ET / 13:00 HKT 发布三季报**（webcast 15:00 EEST ≈ 08:00 ET / 20:00 HKT）；今日 AI-RAN 系列合作新闻。
- **INTC**：10/29 盘后财报仍远；Terafab 叙事随 SpaceX/Tesla 波动。
- **IBKR**：本窗平静。
- 宏观：油价（Brent ~$108–109）、10/28 FOMC 前静默期、英法利率走高、AI 链情绪随 SpaceX 回暖；今日盘后 **TSLA / META**。
- **Gateway/引擎 positions 仍空**：持仓为 10/10 快照；若已有成交，持仓段可能过时。
- **区间可手动重跑**（完整 ATR 区间例程为 Tue–Sat 05:00 HKT）。
- Finnhub 本轮缺失，公司新闻以 EDGAR + 公开 RSS/Web 为主；MacBook 上线后可补全 company-news。

---
来源：SEC EDGAR（submissions + filing index）、CNBC RSS 与正文（SpaceX 财报/分析师、Morning Squawk、油价）、Yahoo Finance RSS、Google News RSS、WebSearch（Nokia 官方新闻稿、Inderes/Infront、MarketBeat、Intel IR、FXStreet/TradingView 解禁）。Finnhub 本轮不可用（MacBook 离线）。只读，不下单，不含买卖建议。
