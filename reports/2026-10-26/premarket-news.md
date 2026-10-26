# 盘前新闻 · 2026-10-26（#134 · 模式：盘前定时 · 部分降级）

数据时间（美东）：**2026-10-23 15:40 ET – 2026-10-26 约 09:43 ET**（港时 10/24 03:40 – 约 21:43 HKT；SUG-021 美东 08:35 档，本档队列延迟至约 **09:43 ET / 21:43 HKT** 触发；**周一，美股已于 09:30 ET 开盘**；隔周末覆盖周五收盘→周一盘前/开盘）
行情状态：本报告**主体不取价**（文中价位、涨跌幅均为所引媒体报道或 Yahoo Finance 公开盘中页口径，**非** Gateway 持仓估值）。
上次运行：`intraday_news` = 2026-10-23T19:40:34Z ≈ 10/23 **15:40 ET**（第六档，**本窗起点 15:40 ET**）；`intraday_range` = 2026-10-24 周六收盘后区间（ok_degraded，基于 10/23 周五收盘）；`premarket_news` = 2026-10-23T13:40:33Z（上周五盘前）

数据源状态：
- MacBook ❌ **离线**（`6720f21c-…` ListMachines connected=false，21:45 HKT）；Mac mini ✅ **在线**（`072d4fa3-…`）：引擎 **8787 HMAC 可读**（status / positions / watchlist 均 ok），但 Gateway **disconnected**（connectivity_state=disconnected，account_ready=false），`GET /assistant/v1/positions` → **[]**
- Finnhub ❌（钥匙串仅在 MacBook；本轮 **跳过** company-news / general）
- SEC EDGAR ✅（盒子，submissions 粗筛 + index 页 **Accepted（ET）** 精确过滤）：自 10/23 **15:40 ET** 至约 10/26 **09:43 ET**，**67/67 读取成功**，miss 0；命中 **29**（粗筛=精确）；非例行 **2**（SPCX 8-K、META S-3ASR）；持仓 **SPCX** 有 8-K Item 8.01
- 公开 RSS ✅：CNBC Top（29）/ Economy（1）/ Markets（10）/ Tech（14）；Fed press_all **本窗 0 条**（FOMC **10/28** 前静默期）
- 补充 ✅：Yahoo Finance chart 公开价（持仓+部分选股，开盘后约 09:47 ET 取样）；Google News / Yahoo RSS（窗口过滤偏旧，作线索）；WebSearch + StockTitan 8-K 全文核对 SPCX；Panke / Market Matrix / Motley Fool 解禁日程
- 失败 / 降级：MacBook 离线 → 持仓沿用 **2026-10-10 05:07 HKT** 快照（快照后若有成交，股数可能不准）；Gateway 断 → positions 空；Finnhub 不可用；面板关注 follow=0（**关注列表暂不可用**；峰哥关注 watch=NOK 引擎 live 可读）

股票池（去重 67）：
| 来源 | 读取位置 | 状态 | 标的 |
|---|---|---|---|
| 持仓·股票 | Mac mini 8787 HMAC GET /assistant/v1/positions | ⚠️ Gateway disconnected → positions=[]；沿用 10/10 05:07 HKT 快照 | IBKR（3.5761）、INTC（401）、NOK（11,010）、SPCX（1） |
| 持仓·期权标的 | 同上 | 快照无期权行 | — |
| 选股 | GitHub main `restart/engine/config/stock_picks.json`（本档现拉 64） | ✅ 64 | NVDA AMD TSM AMAT MU SNDK LITE DELL NBIS CRWV MSFT META TSLA SPCX AAPL GOOGL JPM V BRK.B JNJ UNH MRK AMZN WMT XOM CVX CAT NFLX COST COP MPC ZION WAL LLY NEM AEM B AU GFI KGC WPM FNV RGLD SIG SII CEG VST TLN NRG NEE ETR BEP D AEP SO DUK XEL PCG AES OKLO SMR CCJ GEV BE |
| 关注·面板 | 引擎 watchlist follow / watchlist_panel.json | 空（follow=0）·**关注列表暂不可用** | — |
| 关注·峰哥 | 引擎 `/assistant/v1/watchlist` live | ✅ NOK | NOK |

标记：<span style="color:red">**【持仓】**</span> = 股票持仓；**【选股】/【关注】** = 名单命中。只列事实与来源，不写买卖建议。

---

## 1. 宏观

1. **周一开盘偏强、油价回落**：Reuters / Investing.com 盘前约道指期货 **+200～+257 点（约 +0.4%～+0.5%）**、标普期货约 **+0.1%～+0.3%**、纳指 100 期货约 **平～+0.5%**；AP 称开盘后三大指数约 **+0.3%** 一带。Business Insider 盘前页约：道指期货 **52,612（+218 / +0.42%）**、纳指 100 期货 **29,266（+148 / +0.51%）**、标普期货 **7,681.75（+22 / +0.29%）**（约 09:17 ET 口径）。
2. **油价**：周五 Brent 曾冲近六月高位后，周一回落。CNBC「Oil prices fall as Saudi defense minister travels to Iran…」；盘前口径 Brent 约 **$114.5–$115.8（约 −0.8%～−1.7%）**、WTI 约 **$101–$101.7（约 −1.5%～−2%）**（Reuters / Quartz / Markets Insider）。背景：卡塔尔调停、沙特防长访伊、特朗普称将很快决定与伊朗「成交或了结」（CNBC Top 07:49 ET）。
3. **利率 / Fed**：FOMC **10/28** 决议前仍静默；press_all 本窗 **0** 条。10 年期收益率盘中有回落报道（AP）。
4. **AI / 融资 / neocloud**：CNBC Tech — Meta 宣布约 **$95B** 股票发行募资扩 AI（08:42 ET；EDGAR 同日 S-3ASR / 424B5 / FWP）；Anthropic IPO 动态续（称上半年亏损约 **$80.7B** 口径，CNBC 09:42 ET）；Musk 称逾 **200** 家 neocloud 面临「guppy-level death」，相关股盘前承压（CNBC 09:43 ET）；SoftBank 据报道拟对马来西亚「AI 国家」投约 **$50B**（CNBC Tech）。
5. **海外 / 其他**：巴西大选 Lula 胜选、股市承压（CNBC）；Verizon 上调全年指引并签逾 **$20 亿** AWS AI 基建协议（CNBC 09:35 ET）；Apollo 拟购 Mubadala Capital 近 **10%** 股权（CNBC）。
6. **本周日历（与股票池交叠）**：FOMC **10/28**；**Intel 10/29 盘后**；美股财报周（含大型科技）。周五收盘回顾（区间日报）：IBKR **$80.28**、INTC **$86.96**、NOK **$8.14**、SPCX **$147.49**（Yahoo）。

## 2. 公司（与股票池求交）

### 持仓命中
1. <span style="color:red">**【持仓】SPCX**</span>（亦在选股；快照 1 股）· **本窗重大新申报**：EDGAR **8-K Item 8.01** · 10/26 **08:00:18 ET** · AccNo `0001104659-26-118614`（index Accepted）。内容（8-K / StockTitan）：10/24 与 **Apollo Global Management** 管理实体签署有约束力承诺函，拟签订主融资租赁，由出租方采购 GPU pods 及相关设备租给 SpaceX 用于其选定数据中心；预期各档租期约 **5～5.25 年**，租金按季预付；公司预期租约档期内合计本金约 **$40B**；正式主租约仍待交割条件、预计年底前关闭；租约档预计 **2027 上半年** GPU 交付后起租。CNBC Tech 标题侧有「SpaceX closes $40 billion debt deal for AI chips, Elon Musk says」（09:06 ET，媒体口径，以 8-K 为准）。**同日解禁**：Day-135（10/24 周六）起约 **至多 3.284 亿股** 周一 10/26 起可交易（Panke / Market Matrix / Motley Fool；≠必然卖出）。Yahoo 约 09:47 ET 约 **$146.40（约 −0.74%）** vs 周五收盘 $147.49。续：乌克兰 Starlink 限速争议（CNBC Tech 10/25 14:18 ET）；周五蜂窝基站/塔类故事与 10-Q/S-8 已在上周五档报过。
2. <span style="color:red">**【持仓】NOK**</span>（亦在关注；快照 11,010 股）· **续：Q3 后修复交易日**。Investing.com 06:14 ET：芬兰 IndeRes 自 **Sell→Reduce**、目标 **€6.5→€7**，强调 Q3 调整营业利润超预期与光/IP 网络能见度；并提 Nvidia GTC Berlin AI-RAN（约 20 家运营商试点）、Northland 上调全年 EPS 估计、**10/27 除息** 或有分红捕捉买盘。CNBC Tech 10/23 **16:52 ET**（本窗内）：乌克兰与 **Nokia × ICEYE** 合作寻找 Starlink 替代（上周五第六档已点到，本档保留一句）。TokenPost 盘前称 NOK 领涨名单约 **+3.6%**。Yahoo 约 09:47 ET 约 **$8.44（约 +3.69%）** vs 周五 $8.14；Public.com 盘前约 **$8.38（约 +2.95%）**。本窗 **无新 EDGAR 6-K**。
3. <span style="color:red">**【持仓】INTC**</span>（快照 401 股）· **财报仍 10/29 盘后**（Intel IR；电话会约 17:00 ET / 14:00 PDT）。本窗硬新闻有限：芯片情绪随开盘回暖，Yahoo 约 **$87.61（约 +0.75%）** vs 周五 $86.96；无新 EDGAR。分析师目标/评级调整多为上周五前后存量（Susquehanna / JPM 等已在前档）。
4. <span style="color:red">**【持仓】IBKR**</span>（快照 3.5761 股）· 本窗无新公司级硬申报/重大头条；Yahoo 约 **$79.97（约 −0.39%）** vs 周五 $80.28。Q3 / Autonomous Trading 仍为既有背景（前档已报）。本窗 **无新 EDGAR**。

### 选股 / 关注命中（摘要）
5. **【选股】META** · 约 **$95B** 股票发行扩 AI（CNBC 08:42 ET）；EDGAR **S-3ASR** 10/26 **06:41 ET** · AccNo `0001193125-26-431009`，同日 **424B5×2**、**FWP**。Yahoo 约 **$636.13（约 −1.0%）**。
6. **【选股】TSLA** · Barclays 等「Buy Tesla ahead of potential SpaceX merger」类标题（CNBC Markets 06:49 ET）；Yahoo 约 **$389.43（约 +4.6%）**。
7. **【选股】NVDA / AMD / CRWV / NBIS** · 开盘后芯片分化：Yahoo 约 NVDA **+2.2%**、AMD **+1.2%**；neocloud 承压口径下 CRWV 约 **−2.4%**、NBIS 约 **−3.9%**（Yahoo 取样）。
8. **【选股】AAPL** · CNBC「Apple stock has become an anti-AI trade」（09:43 ET）；Yahoo 约 **−1.5%**。
9. **【选股】JPM** · 本窗大量例行 **424B2 / FWP**（过滤，不单列）。
10. **【关注】NOK** · 见持仓条。
11. 其他黄金组、电力/核能等本窗无新重大 8-K（除 META/SPCX 如上）；BRK.B / NEE 有 Form **4**（例行）。

### SEC EDGAR（10/23 15:40 ET – 10/26 09:43 ET，67/67 读取成功，命中 29；时间取 index 页 Accepted）
- **SPCX** **8-K** Item **8.01** · 10/26 08:00 ET · AccNo `0001104659-26-118614`（Apollo GPU 融资租赁承诺 · 预期本金约 $40B）
- **META** **S-3ASR** · 10/26 06:41 ET · AccNo `0001193125-26-431009`；同日 **424B5×2**、**FWP**
- 例行：**424B2 ×19**（多为 JPM）、**FWP ×4**、**424B5 ×2**、Form **4 ×2**（BRK.B、NEE）
- **持仓：SPCX 有 8-K；IBKR / INTC / NOK 本窗无新申报**

## 3. 盘中突发提示

- **SPCX**：早盘 **8-K（Apollo ~$40B GPU 租赁）** + **约 3.28 亿股解禁可交易日**；留意交割条件、AI 债务叙事与 neocloud 情绪交叉。
- **NOK**：IndeRes 微调升级 + 除息前一日；Q3 后修复仍远低于财报前高位；AI-RAN / 乌克兰合作续。
- **INTC**：倒计时至 **10/29 盘后**。
- **IBKR**：本窗安静。
- 宏观：油价自高位回落支撑风险偏好；**10/28 FOMC**；META 巨额发行与 Anthropic/neocloud 叙事主导 AI 板块情绪。
- **Gateway/引擎 positions 仍空**：持仓为 10/10 快照；若已有成交，持仓段可能过时。
- **区间可手动重跑**（完整 ATR 区间例程为 Tue–Sat 05:00 HKT）。
- Finnhub 本轮缺失，公司新闻以 EDGAR + 公开 RSS/Web 为主；MacBook 上线后可补全 company-news。

---
来源：SEC EDGAR（submissions + filing index Accepted ET）、StockTitan 8-K 全文、CNBC RSS 与标题、Reuters/Investing.com/AP/Quartz/Markets Insider、Yahoo Finance chart、Public.com 盘前、Panke unlocks / Market Matrix、Motley Fool、TokenPost、Google News RSS（线索）、区间日报 reports/2026-10-24/intraday-range.md、上周五盘前/盘中 reports/2026-10-23/*。Finnhub 本轮不可用（MacBook 离线）。只读，不下单，不含买卖建议。
