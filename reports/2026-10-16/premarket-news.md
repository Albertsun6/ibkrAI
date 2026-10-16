# 盘前新闻 · 2026-10-16（#134 · 模式：盘前定时 · 部分降级）

数据时间（美东）：**2026-10-15 15:35 ET – 2026-10-16 约 09:32 ET**（港时 10/16 03:35 – 约 21:32 HKT；例程 21:30 档，实际约 21:32 HKT 触发；美股已于 09:30 ET 开盘）
行情状态：本报告**不取价**。
上次运行：`intraday_news` = 2026-10-15T19:35:27Z ≈ 10/15 **15:35 ET**（ok_degraded，本窗起点）；`premarket_news` 上次 = 2026-10-15T13:52:00Z（ok_degraded）；`intraday_range` = 2026-10-16 05:05 HKT 档（ok_degraded，reports/2026-10-16/intraday-range.md）

数据源状态：
- MacBook ❌ **离线**（`6720f21c-…` ListMachines connected=false）；Mac mini ✅ **在线**（`072d4fa3-…`）但引擎端口 8780/8790/4001 无响应、无 Finnhub 钥匙串条目
- Finnhub ❌（钥匙串 `ibkr-engine.finnhub-api-key` 仅在 MacBook；本轮 **跳过** company-news / general）
- SEC EDGAR ✅（盒子，submissions JSON）：自 10/15 **15:35 ET** 起，**67/67 全部读取成功**；命中 **73**；非例行 **IBKR 8-K（2.02,9.01）**、**NOK 6-K**、**XOM 8-K（7.01）**、**CAT 8-K（5.02,8.01,9.01）**；另有多份 Form **144**；其余多为 **424B2** / Form **4**
- 公开 RSS ✅：CNBC Top（27）/ Markets（8）/ Tech（12）；Economy 本窗 0；Fed press_all **404**（URL 失效，降级）
- 补充 ✅：Yahoo Finance RSS（持仓+重要选股）、Google News RSS（IBKR/INTC/NOK/SPCX/TSM/CRWV + Fed/芯片）、WebSearch / IR 原文核对 IBKR 三季报、NOK 6-K、宏观 Warsh/芯片
- 失败 / 降级：MacBook 离线 → 持仓沿用 **2026-10-10 05:07 HKT** 快照；Finnhub 不可用；面板关注空（follow=0）；Fed RSS 404；引擎 HMAC 在 mini 可读但服务未监听

股票池（去重 67）：
| 来源 | 读取位置 | 状态 | 标的 |
|---|---|---|---|
| 持仓·股票 | MacBook 引擎 GET /assistant/v1/positions | ⚠️ MacBook 离线，沿用 10/10 05:07 HKT 快照 | IBKR（3.5761）、INTC（401）、NOK（11,010）、SPCX（1） |
| 持仓·期权标的 | 同上 | 快照无期权行 | — |
| 选股 | `restart/engine/config/stock_picks.json`（run1016e 副本 / main 同源） | ✅ 64 | NVDA AMD TSM AMAT MU SNDK LITE DELL NBIS CRWV MSFT META TSLA SPCX AAPL GOOGL JPM V BRK.B JNJ UNH MRK AMZN WMT XOM CVX CAT NFLX COST COP MPC ZION WAL LLY NEM AEM B AU GFI KGC WPM FNV RGLD SIG SII CEG VST TLN NRG NEE ETR BEP D AEP SO DUK XEL PCG AES OKLO SMR CCJ GEV BE |
| 关注·面板 | `watchlist_panel.json` | 空（symbols=[]） | — |
| 关注·峰哥 | stock_picks → watchlist / 种子 | ⚠️ **关注列表暂不可用**（seed NOK） | NOK |

标记：<span style="color:red">**【持仓】**</span> = 股票持仓；**【选股】/【关注】** = 名单命中。只列事实与来源，不写买卖建议。

---

## 1. 宏观

1. **Fed 主席 Warsh 不预判路径**：曼谷 IMF/世行场合称不「prejudge」10 月与 12 月会议，并称经济仍有韧性、AI 投资潮同时推升通胀；市场解读为 **削弱 10 月加息押注**，美元回落（CNBC / WSJ / AP / Reuters 盘前期货报道）。
2. **通胀余波**：周四 **PPI** 被报道为约 2022 年以来最大月度/同比升幅之一（能源驱动、伊朗局势溢价）；此前 CPI 偏热叙事仍在；核心 PCE 后续仍被盯（CNBC「5 things」10/16）。
3. **指数期货与周线**：盘前 Dow/S&P 期货小幅偏多、Nasdaq 期货偏弱；周线叙事仍是 AI/芯片抛售后 Nasdaq 承压、Dow 相对抗跌（Reuters / CNBC 开盘前后更新）。
4. **AI 融资担忧续压**：CoreWeave CDS/债券收益率走高与「neocloud」债务叙事延续；盘前 CRWV 再跌约 **4%+** 量级报道；Huang 表态「乐观」、拒绝「救助」叙事与股权反弹并存（CNBC Tech / Reuters / Yahoo）。
5. **能源与地缘**：Brent 仍高位（约 **$100–105** 量级报道）但油价盘前回落约 **1%**；Starshield/乌克兰限制续报；IEA 释储等头条出现（AP / TradingKey 盘前综述）。
6. **其他盘前焦点**：Tesla 延宕已久的 **Roadster** 亮相（含「飞行」叙事）推升 TSLA；欧洲「SpaceX 对手」因 Starshield 限制担忧大涨约 **19%** 报道；Apple 折叠机预售售罄稿；Nike 印度校园等（CNBC Top）。

## 2. 公司（与股票池求交）

### 持仓命中
1. <span style="color:red">**【持仓】IBKR**</span>（快照 3.5761 股）· **10/15 盘后已出三季报**：GAAP 稀释 EPS **$0.69**、调整后 **$0.67**（对齐共识约 $0.67）；GAAP 净营收 **$1.91B**（共识约 $1.86B）、调整后净营收 **$1.87B**。佣金收入同比 **+12%** 至 **$602M**（DART +18%）；净利息收入 **+19%** 至 **$1.15B**；期货成交量 **+13%**，股票成交量 **−24%**、期权 **−1%**。客户账户 **558 万**（+35%）、客户权益约 **$964.7B**（+27%）。董事会将季度股息自 **$0.0875** 提至 **$0.15**（除权 12/1、派息 12/14）。媒体称盘后股价约 **−2%** 量级（「营收交易项偏弱/成交结构」讨论）。**EDGAR 8-K Item 2.02,9.01** · 10/15 **20:01 ET** · AccNo `0001381197-26-000154`（公司 IR 新闻稿）。
2. <span style="color:red">**【持仓】INTC**</span>（快照 401 股）· 周四收盘报道约 **−2.8%** 至约 **$95.37**（Kiryat Gat 爆炸伤亡后续 + 芯片抛售）；产出影响仍未披露；下季报日程媒体指 **10/29 AMC**。盘前续弱于芯片链；另有 TSMC「若 Intel 先进封装产能不足可 backing」竞争压力解读稿；OCP 上 Crescent Island 双 GPU 液冷 OAM 展示（Wccftech / TipRanks / Stocktwits）。本窗 **无新 EDGAR 申报**。
3. <span style="color:red">**【持仓】NOK**</span>（亦在关注种子；快照 11,010 股）· **EDGAR 6-K** · 10/15 **17:37 ET** · AccNo `0001104659-26-116141`：公司持有股向股权激励计划参与者无偿过户 **2,142,361** 股；过户后公司自持股 **81,161,716**；另有多名高管 share-based incentive 收受披露。媒体：下周财报日程讨论、零售「催化剂」评论稿（非公司硬指引）。
4. <span style="color:red">**【持仓】SPCX**</span>（亦在选股；快照 1 股）· Starshield：**Reuters 独家**称限制乌方使用的指令来自白宫内部消息源；GOP 参议员施压五角大楼；Musk/美方控制叙事续；CNBC「What to know about Starshield」。盘前：Evercore ISI「买 SpaceX ahead of earnings」分析师稿；预测市场 Tesla–SpaceX 合并早期 2027 概率 **>50%** 报道；欧洲竞品因 Starshield 限制担忧涨约 **19%**；SpaceX 政策经理将就 NYC AI 安全听证作证；另有 Space Force 机密载荷发射稿。本窗 **无 SPCX EDGAR**。

### 选股 / 关注命中（摘要）
5. **【选股】TSM** · 昨日创纪录三季报余波：营收指引/2026 增幅约 **44%** 叙事续；WSJ：洽谈德州扩产、与 Musk **Terafab** 相关讨论；股价「回到约一个月前」评论稿；对 2027 谨慎表态仍在。
6. **【选股】NVDA / AMD / MU / AMAT / SNDK** · 芯片抛售主线：盘前 MU/AMD/INTC 偏弱、NVDA 相对抗跌约 **+0.4%** 报道；Goldman 称中国芯片担忧「过度」但存储股仍跌；费城半导体周线回撤叙事。
7. **【选股】CRWV / NBIS** · 盘前再压：债务/CDS；CNBC「biggest movers」点名；JPMorgan 称周跌「过度」、Huang「乐观」与融资担忧并存。
8. **【选股】TSLA** · Roadster 亮相（SpaceX 推进/「飞行」叙事）盘前涨约 **4%+** 报道；与 SpaceX 合并投机升温。
9. **【选股】DELL** · 前日大跌余波；「卖出信号」技术评论稿（Yahoo）。
10. **【选股】XOM** · **8-K Item 7.01** · 10/16 **08:02 ET** · AccNo `0002115436-26-000013`（初步业绩相关披露，媒体「好坏参半」解读）。
11. **【选股】CAT** · **8-K Item 5.02/8.01/9.01** · 10/15 **19:31 ET**（Resource Industries 总裁交接：Denise Johnson 退休，Derrick York 自 2026-11-01；与昨日内新闻窗已报内容同件，本窗仍计入 EDGAR 清单）。
12. **【选股】AAPL / META / MSFT / AMZN** · Apple 折叠机预售售罄；Apple–Meta AI 合作稿；MSFT–NiSource 长期电力协议约 **1,100 MW** 等。
13. **【关注】NOK** · 见持仓条（激励股过户 6-K）。
14. 其他（黄金组、电力/核能、银行 ZION/WAL、LLY/UNH 等）本窗以宏观/轮动评论为主，无集中新硬公告。

### SEC EDGAR（10/15 15:35 ET 起，67/67 读取成功，命中 73）
- **IBKR** **8-K** Item **2.02, 9.01** · 10/15 20:01 ET · AccNo `0001381197-26-000154`（三季报）
- **NOK** **6-K** · 10/15 17:37 ET · AccNo `0001104659-26-116141`（激励股过户 + 高管交易）
- **XOM** **8-K** Item **7.01** · 10/16 08:02 ET · AccNo `0002115436-26-000013`
- **CAT** **8-K** Item **5.02, 8.01, 9.01** · 10/15 19:31 ET · AccNo `0001104659-26-116198`
- Form **144** 等若干；例行大量 **424B2**（金融发行）与 Form **4**
- **持仓：IBKR+NOK 命中；INTC/SPCX 本窗无申报**

## 3. 盘中突发提示

- **持仓硬节点已落地**：**IBKR** 三季报数字与股息上调已出，留意今日开盘后延续反应；**NOK** 6-K 为激励过户（非业绩）。
- **INTC** 仍处 Kiryat Gat 影响未披露 + 芯片抛售 + TSMC 竞争叙事；**SPCX** Starshield/白宫指令报道与分析师「ahead of earnings」并读。
- 宏观：Warsh 不指引 → 10 月加息押注回撤；AI 融资/CRWV 仍是盘中敏感点；油价高位回落。
- **Gateway/引擎仍不可达**：持仓仍为 10/10 快照；若已有成交，持仓段可能过时。
- **区间可手动重跑**（完整 ATR 区间例程为 Tue–Sat 05:00；今早已有 `reports/2026-10-16/intraday-range.md`）。
- Finnhub 本轮缺失，公司新闻以 EDGAR + 公开 RSS/Web 为主；MacBook 上线后可补全 company-news。

---
来源：SEC EDGAR、CNBC RSS、Yahoo Finance RSS、Google News RSS、WebSearch、Interactive Brokers IR 三季报新闻稿、Nokia 6-K/新闻室。Finnhub 本轮不可用（MacBook 离线）。只读，不下单，不含买卖建议。
