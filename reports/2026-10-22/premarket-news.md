# 盘前新闻 · 2026-10-22（#134 · 模式：盘前定时 · 部分降级）

数据时间（美东）：**2026-10-21 15:38 ET – 2026-10-22 约 09:32 ET**（港时 10/22 03:38 – 约 21:32 HKT；SUG-021 美东 08:50 档，本档队列延迟至约 **09:32 ET / 21:32 HKT** 触发；**美股已于 09:30 ET 开盘**，周四）
行情状态：本报告**不取价**（文中价位、涨跌幅均为所引媒体报道口径）。
上次运行：`intraday_news` = 2026-10-21T19:38:10Z ≈ 10/21 **15:38 ET**（第六档，**本窗起点 15:38 ET**）；`premarket_news` = 2026-10-21T13:32:19Z（ok_degraded）；`intraday_range` = 2026-10-22 05:09 HKT 收盘后区间（ok_degraded，已并入其隔夜要点）

数据源状态：
- MacBook ❌ **离线**（`6720f21c-…` ListMachines connected=false，21:34 HKT 复查）；Mac mini ✅ **在线**（`072d4fa3-…`）：引擎 **8787 HMAC 可读**（status / positions / watchlist 均 ok），但 Gateway **disconnected**（connectivity_state=disconnected，account_ready=false），`GET /assistant/v1/positions` → **[]**
- Finnhub ❌（钥匙串 `ibkr-engine.finnhub-api-key` 仅在 MacBook；本轮 **跳过** company-news / general / merger）
- SEC EDGAR ✅（盒子，submissions 粗筛 + index 页 **Accepted（ET）** 精确过滤）：自 10/21 **15:38 ET** 起，**67/67 读取成功**，miss 0；命中 **37**（粗筛 68）；非例行 **7** 条（见 §2 末）
- 公开 RSS ✅：CNBC Top（29）/ Economy（2）/ Markets（5）/ Tech（10）；Fed press_all **本窗 0 条**（脚本 urllib 取 404，改 curl 取到 feed，最新稿为 10/16，FOMC 前静默期）
- 补充 ✅：Yahoo Finance RSS（持仓+重要选股 38 个代码）、Google News RSS（SPCX/NOK/INTC/IBKR/TSM/Fed/oil/chips/NOK 财报/TSLA/META）；WebSearch 核对 Nokia 官方三季报与共识、SPCX 解禁与分析师、TSLA/META 财报、油价与期货、今日盘后财报日历
- 失败 / 降级：MacBook 离线 → 持仓沿用 **2026-10-10 05:07 HKT** 快照（快照后若有成交，股数可能不准）；Gateway 断 → positions 空；Finnhub 不可用；面板关注 follow=0（**关注列表暂不可用**；峰哥关注 watch=NOK 引擎 live 可读）

股票池（去重 67）：
| 来源 | 读取位置 | 状态 | 标的 |
|---|---|---|---|
| 持仓·股票 | Mac mini 8787 HMAC GET /assistant/v1/positions | ⚠️ Gateway disconnected → positions=[]；沿用 10/10 05:07 HKT 快照 | IBKR（3.5761）、INTC（401）、NOK（11,010）、SPCX（1） |
| 持仓·期权标的 | 同上 | 快照无期权行 | — |
| 选股 | `restart/engine/config/stock_picks.json`（与 main 同版副本） | ✅ 64 | NVDA AMD TSM AMAT MU SNDK LITE DELL NBIS CRWV MSFT META TSLA SPCX AAPL GOOGL JPM V BRK.B JNJ UNH MRK AMZN WMT XOM CVX CAT NFLX COST COP MPC ZION WAL LLY NEM AEM B AU GFI KGC WPM FNV RGLD SIG SII CEG VST TLN NRG NEE ETR BEP D AEP SO DUK XEL PCG AES OKLO SMR CCJ GEV BE |
| 关注·面板 | 引擎 watchlist follow / watchlist_panel.json | 空（follow=0）·**关注列表暂不可用** | — |
| 关注·峰哥 | 引擎 `/assistant/v1/watchlist` live | ✅ NOK | NOK |

标记：<span style="color:red">**【持仓】**</span> = 股票持仓；**【选股】/【关注】** = 名单命中。只列事实与来源，不写买卖建议。

---

## 1. 宏观

1. **AI 链普跌、期货走低**：Reuters/Bloomberg 报道道指期货约 **−0.7%**、标普约 **−1.0%**、纳指 100 约 **−1.7%**；Lam Research 虽超预期但提「供应链限制」、早盘约 **−7%**，拖累芯片股；Meta、Tesla 财报后盘前下跌；Dow Jones 早报称 SpaceX、Nvidia、Intel、Micron、CoreWeave 盘前均走低；对冲基金减持 AI 仓位、CSI 300 进入熊市（Reuters / Bloomberg / Dow Jones / CNBC 10/22）。
2. **油价新高**：**Brent 约 $112（+约 3%，五个月高位）**、WTI 约 $99；胡塞武装袭击沙特达曼机场与油田，美国撤离驻沙特非紧急人员，CNBC 报道美以据称考虑中期选举后再打击伊朗（CNBC 00:35 / 09:34 ET；AP；Morningstar/Dow Jones）。
3. **利率 / Fed**：避险买盘令美 10 年期收益率回落约 **7bp**（Bloomberg 口径约 5.0%）；美元指数三周低位；首申失业金 **19.4 万**（接近 1960 年代以来低位，CNBC 09:21 ET）；Fed **10/28** FOMC 前静默期，press_all 本窗无新稿。
4. **海外**：法德 10 年期利差 **175bp**（2011 年来最高）；挪威主权基金季度亏损约 $300 亿；Hermès 盘中约 −7%（Bloomberg / CNBC 10/22）。
5. **AI 其他**：黄仁勋称 neocloud 需求「爆表」但资金稀缺，并称看不到 2029 年存储过剩迹象；CoreWeave 债券收益率走高、股价承压（CNBC 10/21–10/22）；IBM 三季报超预期（非池内）。
6. **今日盘后财报（与股票池交叠，财报日历口径，待公司确认）**：**NEM（Newmont）**、**BE（Bloom Energy）**；另 WDC 等非池内（Earnings Whispers 10/22）。

## 2. 公司（与股票池求交）

### 持仓命中
1. <span style="color:red">**【持仓】NOK**</span>（亦在关注；快照 11,010 股）· **今日 10/22 08:00 EEST（01:00 ET / 13:00 HKT）发布三季报（官方新闻稿已核实）**：可比营收 **€5.154B（+10%，固定汇率 +9%）** vs 公司口径共识 **€5.05B**；可比营业利润 **€605M（+35%）** vs 共识 **€453M**（Bloomberg 口径 €454M）；可比营业利润率 **11.7%（+220bp）**；可比摊薄 EPS **€0.09** vs 共识 €0.06；报表营业利润 **€196M（−22%）**，因重组及相关费用 **€357M**；报表 EPS €0.03。AI & Cloud 客户营收 **+123%**、订单 **+118%（约 €1.5B）**；IP Networks +43%、Optical +18%；移动基础设施 +5%（部分为 Q4 收入提前至 Q3）。**全年财务展望不变**；但 **2026 自由现金流转换率指引由 55–75% 下调至 35–55%**（追加约 €4 亿营运资金保供、支撑 2027 增长）；净现金 **€2.584B**；CEO 称 2027 年光网络+IP 合计增长 **25–30%**（Nokia / GlobeNewswire / Reuters / Bloomberg）。**反应**：赫尔辛基开盘约 −1.7%（Kauppalehti）；美股盘前报道 −3.4%（09:30 ET Public.com 盘前末价约 **$8.54，约 −7.7%** vs 10/21 收盘 $9.25）。**EDGAR**：**6-K** · 10/22 **07:51 ET** · AccNo `0001104659-26-117972`。
2. <span style="color:red">**【持仓】SPCX**</span>（亦在选股；快照 1 股）· **今日 10/22 解禁至多约 13.14 亿股**（180 天池 28%，「可卖≠卖出」）；下一批约 3.28 亿股 10/24 解禁、10/26 起可交易（424B4 时间表，Panke / EconoTimes）。盘前报道走低：09:30 ET Public.com 盘前约 **$154.34（约 −3.1%）** vs 10/21 收盘 $159.31（10/21 当日约 +7.8%）。**分析师**：BofA 目标 **$235→$275**（Buy）；Wells Fargo **$274**（Overweight）、Stifel Buy（TipRanks / MarketBeat）；Dan Ives 称 Tesla–SpaceX 合并概率约 90%（Yahoo）。Tesla 电话会 Musk 对合并「昨天已说完」不再补充；特别委员会未达成条款（CNBC / Yahoo）。另：CNBC 报道乌克兰 Starlink 降速引发合作方风险。本窗 **无新 EDGAR**。
3. <span style="color:red">**【持仓】INTC**</span>（快照 401 股）· **10/29 盘后三季报**（此前已核实 Intel IR）。本窗：Dow Jones 早报列 Intel 盘前走低（随 Lam/芯片股回落）；BofA 称开源权重模型算力成本高利好 Nvidia/Intel 等（Seeking Alpha 摘要）；Yahoo 解读 Intel 参与 Terafab；Benzinga 财报前瞻。10/21 收盘约 **$92.96（约 +1.4%）**（区间日报）。本窗 **无新 EDGAR**。
4. <span style="color:red">**【持仓】IBKR**</span>（快照 3.5761 股）· 本窗**无硬新闻**：仅 Barron's/Yahoo 股息上调回顾稿；10/21 收盘约 **$85.33（约 +2.9%）**（区间日报）。本窗 **无新 EDGAR**。

### 选股 / 关注命中（摘要）
5. **【选股】TSLA** · 10/21 盘后三季报：调整后 EPS **$0.48** vs 预期 $0.43；营收 **$28.05B** vs $27.9B（LSEG）；汽车营收 −3% 至 $20.56B；自由现金流 **$1.53B**；**2026 capex 指引下调至约 $20B**（原 >$25B）；盘后先涨后跌，盘前约 **−3.5～−4%**（CNBC / Reuters / Bloomberg）。EDGAR **8-K 2.02, 9.01** · 10/21 **16:41 ET** · AccNo `0001628280-26-066738`；10-Q 20:12 ET。
6. **【选股】META** · 10/21 盘后三季报：营收约 **$64.6B（+26%）**，创纪录；Q4 营收指引 **$73–76B**；2026 capex 收窄至 **$135–145B**；宣布发行**无投票权 C 类股**作股息（约等于 1 拆 2，2027-01-19 生效）以支撑 AI 投入；另 CNBC 报道新墨西哥州 Cambridge Analytica 案判罚 $25B；盘前约 **−3%**（Meta IR / CNBC / WSJ / Yahoo）。EDGAR **8-K 1.01, 2.02, 8.01, 9.01** · 10/21 **16:03 ET** · AccNo `0001628280-26-066700`；PRE 14C、10-Q、Form 4。
7. **【选股】NVDA / MU / AMAT / AMD / TSM** · Lam Research 指引拖累设备与存储股盘前走低；黄仁勋看好存储需求；TSM 有 6-K（10/22 06:02 ET）；TSMC 探索稀土替代（Yahoo）。
8. **【选股】CRWV / NBIS** · CoreWeave 债券收益率上行、空头上调看空；Nebius 获 Citi **$3.5B** 融资额度并有 6-K（10/22 08:03 ET，AccNo `0001104659-26-117978`）。
9. **【选股】DELL** · **8-K Item 5.02**（高管/董事变动）· 10/21 **16:37 ET** · AccNo `0001193125-26-427920`。
10. **【选股】PCG** · **8-K Item 2.02, 7.01, 9.01**（三季度业绩）· 10/21 **21:04 ET** · AccNo `0001004980-26-000056`；同时 10-Q。
11. **【选股】NFLX** · 财报后续跌，Yahoo 称创 52 周新低；10-Q 10/21 16:01 ET。
12. **【选股】XOM / CVX / COP / MPC** · 油价五个月高位为板块背景；航空股因燃油下调指引（AAL/LUV，非池内）。
13. **【选股】NEM / BE** · 今日盘后财报（日历口径）。
14. **【选股】MSFT** · 年会材料 DEF 14A / DEFA14A / ARS（例行）。
15. **【关注】NOK** · 见持仓条。
16. 其他（黄金组、电力/核能、银行 ZION/WAL 等）本窗无新硬 EDGAR 8-K；Dow Jones 称金价跌逾 1%。

### SEC EDGAR（10/21 15:38 ET 起，67/67 读取成功，命中 37；时间取 index 页 Accepted）
- **NOK** **6-K** · 10/22 07:51 ET · AccNo `0001104659-26-117972`（Q3 中期报告）
- **META** **8-K** Item **1.01, 2.02, 8.01, 9.01** · 10/21 16:03 ET · AccNo `0001628280-26-066700`
- **TSLA** **8-K** Item **2.02, 9.01** · 10/21 16:41 ET · AccNo `0001628280-26-066738`
- **DELL** **8-K** Item **5.02** · 10/21 16:37 ET · AccNo `0001193125-26-427920`
- **PCG** **8-K** Item **2.02, 7.01, 9.01** · 10/21 21:04 ET · AccNo `0001004980-26-000056`
- **TSM** **6-K** · 10/22 06:02 ET · AccNo `0001046179-26-000728`
- **NBIS** **6-K** · 10/22 08:03 ET · AccNo `0001104659-26-117978`
- 例行：**JPM 424B2 ×12 / FWP ×3**；**WMT 424B5 ×2**；**10-Q ×6**（META、TSLA、JNJ、NFLX、NEE、PCG）；MSFT DEF 14A / DEFA14A / ARS；META PRE 14C；Form **4** ×3（NBIS、META、CVX）
- **持仓：NOK 有 6-K（三季报）；IBKR / INTC / SPCX 本窗无新申报**

## 3. 盘中突发提示

- **NOK**：财报后首个美股交易日（可比利润大超、FCF 转换率指引下调、重组费用 €357M；盘前报道 −3%～−8%）；分析师 webcast 15:00 EEST（≈ 08:00 ET）已过，留意盘中评级/目标价调整。
- **SPCX**：**今日解禁日（至多约 13.1 亿股）**；10/26 起再有约 3.28 亿股可交易；Tesla capex 下调与合并委员会进展。
- **INTC**：10/29 盘后财报；今日随芯片股/Lam 情绪波动。
- **IBKR**：本窗平静。
- 宏观：Brent ~$112、美撤离驻沙特人员、10/28 FOMC 前静默期、AI 链抛压；今日盘后 **NEM / BE**。
- **Gateway/引擎 positions 仍空**：持仓为 10/10 快照；若已有成交，持仓段可能过时。
- **区间可手动重跑**（完整 ATR 区间例程为 Tue–Sat 05:00 HKT）。
- Finnhub 本轮缺失，公司新闻以 EDGAR + 公开 RSS/Web 为主；MacBook 上线后可补全 company-news。

---
来源：SEC EDGAR（submissions + filing index）、Nokia 官方新闻稿 / GlobeNewswire、Reuters、Bloomberg、Dow Jones/Morningstar、CNBC RSS 与正文、AP、WSJ、Yahoo Finance RSS、Google News RSS、Public.com 盘前页、Panke（424B4 解禁表）、TipRanks/MarketBeat、Kauppalehti、Earnings Whispers。Finnhub 本轮不可用（MacBook 离线）。只读，不下单，不含买卖建议。
