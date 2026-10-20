# 盘前新闻 · 2026-10-20（#134 · 模式：盘前定时 · 部分降级）

数据时间（美东）：**2026-10-19 09:35 ET – 2026-10-20 约 09:30 ET**（港时 10/19 21:35 – 约 21:30 HKT；SUG-021 美东 08:50 档，本档队列延迟至约 **09:30 ET / 21:30 HKT** 触发；**美股刚于 09:30 ET 开盘**）
行情状态：本报告**不取价**。
上次运行：`premarket_news` = 2026-10-19T13:45:00Z ≈ 10/19 **09:45 ET**（ok_degraded，**本窗起点约 09:35 ET**）；`intraday_news` = 2026-10-19T19:47:56Z ≈ 10/19 **15:48 ET**（ok_degraded）；`intraday_range` = 2026-10-19T21:05:18Z（ok_degraded，基于 10/19 收盘供 10/20 会话）

数据源状态：
- MacBook ❌ **离线**（`6720f21c-…` ListMachines connected=false）；Mac mini ✅ **在线**（`072d4fa3-…`）：引擎 **8787 HMAC 可读**，但 Gateway **disconnected**，`GET /assistant/v1/positions` → **[]**
- Finnhub ❌（钥匙串 `ibkr-engine.finnhub-api-key` 仅在 MacBook；Mac mini 无该条目；本轮 **跳过** company-news / general）
- SEC EDGAR ✅（盒子，submissions JSON）：自 10/19 **09:35 ET** 起，**67/67 全部读取成功**；命中 **87**；非例行 **ZION / WAL / RGLD 8-K（2.02,9.01）**、**AES 8-K（8.01）**；另有 TSLA DEF 14A / DEFA14A / ARS、大量 **JPM 424B2** / FWP / Form 4/144；**持仓四标的本窗无新 EDGAR**
- 公开 RSS ✅：CNBC Top（30）/ Economy（1）/ Markets（8）/ Tech（14）；Fed press_all **本窗 0 条**（feed 可达但无新稿）
- 补充 ✅：Yahoo Finance RSS（持仓+重要选股）、Google News RSS（IBKR/INTC/NOK/SPCX/Fed/oil/chips）、WebSearch 核对 SPCX 10/20 盘后财报+webcast、NOK 10/22 共识、INTC JPM 上调/Kiryat Gat、IBKR 财报后目标价、宏观油价/AI 信用
- 失败 / 降级：MacBook 离线 → 持仓沿用 **2026-10-10 05:07 HKT** 快照；Gateway 断 → positions 空；Finnhub 不可用；面板关注 follow=0（**关注列表暂不可用**；峰哥关注 watch=NOK 引擎 live 可读）

股票池（去重 67）：
| 来源 | 读取位置 | 状态 | 标的 |
|---|---|---|---|
| 持仓·股票 | Mac mini 8787 HMAC GET /assistant/v1/positions | ⚠️ Gateway disconnected → positions=[]；沿用 10/10 05:07 HKT 快照 | IBKR（3.5761）、INTC（401）、NOK（11,010）、SPCX（1） |
| 持仓·期权标的 | 同上 | 快照无期权行 | — |
| 选股 | `restart/engine/config/stock_picks.json`（本目录副本） | ✅ 64 | NVDA AMD TSM AMAT MU SNDK LITE DELL NBIS CRWV MSFT META TSLA SPCX AAPL GOOGL JPM V BRK.B JNJ UNH MRK AMZN WMT XOM CVX CAT NFLX COST COP MPC ZION WAL LLY NEM AEM B AU GFI KGC WPM FNV RGLD SIG SII CEG VST TLN NRG NEE ETR BEP D AEP SO DUK XEL PCG AES OKLO SMR CCJ GEV BE |
| 关注·面板 | 引擎 watchlist follow / watchlist_panel.json | 空（follow=0）·**关注列表暂不可用** | — |
| 关注·峰哥 | 引擎 `/assistant/v1/watchlist` live（watch=1） | ✅ NOK | NOK |

标记：<span style="color:red">**【持仓】**</span> = 股票持仓；**【选股】/【关注】** = 名单命中。只列事实与来源，不写买卖建议。

---

## 1. 宏观

1. **AI 卖压回潮、周二开盘偏弱叙事**：周一标普约 **+0.4%** / 纳约 **+1.1%** / 道约 **−0.1%** 的「买跌」后，周二盘前 CNBC/Reuters 称 AI 链再承压——**CoreWeave / Nebius** 盘前各约 **−4.9%** 量级报道；韩国数据中心 IPO **Elice** 首日约 **−30%** 拖累情绪；Nasdaq 100 期货盘前约 **−0.4%～−0.8%** 区间报道，开盘后 CNBC Live 标题称「Nasdaq falls as AI trade resumes sell-off」（CNBC Top / Markets / Reuters 10/20）。
2. **油价再冲高**：Houthi 袭击沙特相关设施/船舶与海湾通航担忧推升供应风险溢价；媒体称 **WTI** 回升至约 **$104–$109**、**Brent** 约 **$110–$111** 五个月高位量级（CNBC / WSJ / Reuters / Saxo Morning Brew 10/20）。
3. **Fed 静默期 + 路径定价**：距 **10/28** FOMC 决策处于 blackout；多家汇编称约 **80%** 概率本月按兵不动，**12 月加息**定价仍高；10 年期美债收益率报道约 **5.09%–5.14%**；Warsh/FOMC 与通胀叙事续（Saxo / River Rose / Google News Fed 条）。
4. **AI 信用 / 新云**：HSBC 称 CoreWeave 股份或再跌 **30%+**（「neocloud 结构性担忧」）；Goldman 周一「买跌/并非所有 neocloud 同等」叙事仍在；信用利差/CDS 压力为盘中敏感轴（CNBC Markets 10/20）。
5. **本周财报日历（与股票池交叠）**：**SpaceX（SPCX）今日盘后** + **Netflix** 同日盘后；**Meta / Tesla** 周三；另有 GM 收窄全年指引、Halliburton 超预期等个股事件（CNBC / Reuters）。
6. **其他**：OpenAI 加速融资/估值叙事 vs Anthropic 预期上市；黄金报道约 **$4,130** 量级；Apple Loop Capital 下调与钛供应/产品日预告并行（CNBC Tech）。

## 2. 公司（与股票池求交）

### 持仓命中
1. <span style="color:red">**【持仓】IBKR**</span>（快照 3.5761 股）· **10/15 三季报后消化延续**：GAAP 稀释 EPS **$0.69** / 净营收约 **$1.91B**；股息 **$0.0875→$0.15**。周一收盘约 **$81.35（约 −1.6%）**（区间日报）。分析师目标价分化仍在：BMO Outperform 目标 **$105→$100**；Barclays Overweight **$115→$117**；Jefferies 目标上调至约 **$118**（Buy）；Goldman 维持约 **$111**；共识目标约 **$104–$107** 量级（stockanalysis / MarketScreener / ad-hoc 10/16–10/20）。本窗 **无新 EDGAR**。
2. <span style="color:red">**【持仓】INTC**</span>（快照 401 股）· **周一主线延续至开盘前**：JPMorgan 自 Underweight **上调至 Neutral**、目标约 **$85**（执行/AI 负载叙事）；周一收盘约 **$92.03（约 +2.4%）**。并行：**Kiryat Gat / Fab 28** 10/14 爆炸致死后续，周一当地再报 NF3 泄漏/就地避险（产出影响仍未披露）；下季报媒体日程约 **10/29 AMC**。TD Cowen 等维持/调目标报道并存。本窗 **无新 EDGAR**。
3. <span style="color:red">**【持仓】NOK**</span>（亦在关注；快照 11,010 股）· **10/22（周四）三季报临近**（盘前；芬兰时间约 08:00 / 分析师 webcast 同日）：共识因数据商而异——先前 FactSet 欧元口径约 **€5.06B 营收 / €462M 调整 EBIT**；美元口径汇编约 **$5.1–$5.9B 营收 / $0.06–$0.08 EPS**（MarketBeat / Backpack / FXEmpire）。市场盯 AI/云与无线订单、光网络与组件供应、中长期指引；BofA 维持 EUR **16.00** 目标报道（ad-hoc）。本窗 **无新 EDGAR**。
4. <span style="color:red">**【持仓】SPCX**</span>（亦在选股；快照 1 股）· **今日（10/20）盘后发三季报**；IR：**webcast 16:30 ET**（音频；ir.spacex.com；亦直播 X @SpaceX）。CNBC Live 开盘前已开「earnings live updates」：LSEG 共识营收约 **$12.72B**、EPS 约 **$0.13**；分项叙事含 AI 营收约 **$6.47B** / 连接约 **$4.84B** / 航天约 **$1.41B**（StreetAccount 口径报道）。RBC 目标约 **$225**（Buy 等价）与 Starlink Mobile/频谱叙事。周末–周一：**Musk 称明年向「每个美国孩子」赠一股 SpaceX**（「first of many」；机制未披露；媒体按约 **$146**×约 7300 万未成年人粗算约 **$100 亿** 量级）（AP / CNBC / NYT / Axios）。Tesla–SpaceX 合并投机与 Roadster 演示续。本窗 **无 SPCX EDGAR**（公司 ticker 映射可能缺席）。

### 选股 / 关注命中（摘要）
5. **【选股】CRWV / NBIS** · 周二盘前再跌叙事；HSBC 对 CRWV「再跌 30%+」结构性担忧；AI 信用轴核心外溢标的。
6. **【选股】NVDA / AMD / MU / AMAT / TSM / SNDK** · 芯片周线连跌后周一反弹、周二再压；PHLX 半导体周一约 **+1.6%** 结束八连跌后盘前再弱；TSM 利润率/AI 代工评论稿续。
7. **【选股】TSLA** · EDGAR：DEF 14A / DEFA14A×4 / ARS（10/19）；与 SpaceX 合并/Roadster 叙事；**10/21** 财报预告。
8. **【选股】ZION** · **8-K Item 2.02, 9.01** · 10/19 **20:06 ET** · AccNo `0000109380-26-000125`：Results of Operations（Q3 盈余新闻稿 + 演示附件）。
9. **【选股】WAL** · **8-K Item 2.02, 9.01** · 10/19 **20:19 ET** · AccNo `0001628280-26-066286`：Q3 盈余新闻稿 + 演示。
10. **【选股】RGLD** · **8-K Item 2.02, 9.01** · 10/20 **09:12 ET** · AccNo `0000085535-26-000044`：三季报初步财务信息与正式发布安排（pre-quarter release）。
11. **【选股】AES** · **8-K Item 8.01** · 10/19 **20:51 ET** · AccNo `0001140361-26-040117`：Other Events——此前宣布的 **Horizon Parent** 并购协议相关更新（Merger Agreement）。
12. **【选股】MSFT / META / AAPL / AMZN / GOOGL / NFLX** · META/TSLA 周三、NFLX 今日盘后；AMZN 周一约 **+5%**（MS 首选叙事）后周二情绪回摆；AAPL 下调与钛供应/10/28 活动预告。
13. **【选股】JPM** · 本窗大量例行 **424B2** / FWP；无集中新硬公告超例行发行。
14. **【选股】XOM / CVX / COP / MPC** · 油价冲高宏观外溢；Halliburton 等油服超预期为板块背景。
15. **【关注】NOK** · 见持仓条（10/22 财报临近）。
16. 其他（黄金组、电力/核能、LLY/UNH 等）本窗以宏观/轮动与个股盈余日历为主；**LLY** 等 Yahoo 条偏多但无新硬 EDGAR 8-K。

### SEC EDGAR（10/19 09:35 ET 起，67/67 读取成功，命中 87）
- **ZION** **8-K** Item **2.02, 9.01** · 10/19 20:06 ET · AccNo `0000109380-26-000125`（Q3 盈余）
- **WAL** **8-K** Item **2.02, 9.01** · 10/19 20:19 ET · AccNo `0001628280-26-066286`（Q3 盈余）
- **RGLD** **8-K** Item **2.02, 9.01** · 10/20 09:12 ET · AccNo `0000085535-26-000044`（Q3 预披露/发布安排）
- **AES** **8-K** Item **8.01** · 10/19 20:51 ET · AccNo `0001140361-26-040117`（并购协议 Other Events）
- **TSLA** DEF 14A / DEFA14A×4 / ARS · 10/19
- 例行大量 **JPM 424B2** / FWP 与 Form **4** / **144**
- **持仓：IBKR / INTC / NOK / SPCX 本窗均无新申报**

## 3. 盘中突发提示

- **SPCX（最高优先级今日）**：盯 **盘后三季报 + 16:30 ET webcast**；赠股细节未披露；开盘后至盘后波动敏感；CNBC 已开 live updates。
- **NOK**：距 **10/22** 财报约 **2** 个交易日；共识口径不一，AI/订单指引是焦点。
- **INTC**：JPM 上调后周一反弹 vs 周二 AI 卖压外溢；Kiryat Gat 产出未披露；**10/29** 季报仍远。
- **IBKR**：财报后目标价分化，周一续弱；留意佣金/NII 叙事是否再发酵。
- 宏观：AI 信用（CRWV/NBIS）、油价冲高、Fed 10/28 路径仍是盘中敏感轴。
- **Gateway/引擎 positions 仍空**：持仓为 10/10 快照；若已有成交，持仓段可能过时。
- **区间可手动重跑**（完整 ATR 区间例程为 Tue–Sat 05:00 HKT）。
- Finnhub 本轮缺失，公司新闻以 EDGAR + 公开 RSS/Web 为主；MacBook 上线后可补全 company-news。

---
来源：SEC EDGAR、CNBC RSS、Yahoo Finance RSS、Google News RSS、WebSearch、Interactive Brokers IR、SpaceX IR（ir.spacex.com）、Zions/Western Alliance/Royal Gold/AES 8-K、FactSet/MarketBeat（NOK 共识口径并存）。Finnhub 本轮不可用（MacBook 离线）。只读，不下单，不含买卖建议。
