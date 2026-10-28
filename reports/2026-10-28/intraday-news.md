# 盘中新闻 · 2026-10-28（#134 · 模式：盘中定时 · 部分降级）

接盘前指针：`premarket_news_window_et` ≈ 2026-10-27T15:40 / 2026-10-28T09:38；报告 `reports/2026-10-28/premarket-news.md`（commit `44fcc15`；state `18c0765`）。本档为今日**第一档**盘中新闻（新建文件；**OBS-038 同周期二次跑旗标**：接盘前，未复用盘前正文当本窗新发现）。


## 盘中 · 2026-10-28 约 10:40 ET（22:40 HKT）· 定时 · 盘中新闻 · 第一档

模式：**盘中新闻 · 定时**（#134 · 部分降级；今日**第一档**盘中；slot=`first ~10:40 ET / 22:40 HKT 10/28`；**接盘前**；触发 UTC `2026-10-28T14:37:09Z`；**OBS-038 同周期二次跑旗标**）
时间窗（美东）：**2026-10-28 09:38 – 约 10:40 ET**（港时 21:38 – 约 22:40 HKT；接盘前终点 ≈ 09:38 ET）
行情状态：指数/油价/持仓以 Yahoo Finance chart 为准（取样约 **22:40 HKT / ~10:40 ET**）；盘前已报事项只写「续」；**不复用盘前新闻正文当本窗新发现**，本窗条目均重新拉源判定。

数据源状态：
- ✅ **MacBook 在线**（`6720f21c-…`）；✅ **Mac mini 在线**（`072d4fa3-…`）· 8787 HMAC **OK** 但 Gateway **disconnected**（`connected=false`、`positions=[]`、port 4001；22:39 HKT 再验）→ 持仓**沿用 2026-10-10 05:07 HKT 快照**（IBKR 3.5761、INTC 401、NOK 11,010、SPCX 1；快照后若有成交股数可能不准）；选股复用 GitHub main `stock_picks.json`（64）
- ✅ **Finnhub**：MacBook 钥匙串 `ibkr-engine.finnhub-api-key` 可读；本窗 company-news **30 调用 / 30×HTTP 200 / 0×429**；窗口命中 **19**（9 只标的有命中；持仓侧 INTC×1、SPCX×3；NOK/IBKR 窗口 0）；general 窗口 2（非主线）
- SEC EDGAR ✅：09:38 ET 起申报，**67/67 读取成功**，本窗 **7** 份（**JPM 424B2 ×6**、**AEP 10-Q ×1**；acceptance→ET）；**持仓四标的 0**；无持仓侧 8-K / 6-K
- 公开 RSS ✅：CNBC Top 10 / Markets 1 / Economy 0 / Tech 4；Fed press_all **0**（声明通常约 **14:00 ET**，本档时尚早；Fed FOMC 发布页仍止于 9/16，**未出新声明**）
- 补充 ✅：Yahoo 个股 RSS、Google News RSS、Yahoo chart 报价；WebSearch（FOMC / Classiq / SPCX Apollo·诉讼 / NOK）；Exa **未强制**

股票池：去重 **67**（持仓 4 快照 + 选股 64 + 关注 NOK）。**关注列表暂不可用**（面板 follow=0；引擎峰哥关注 watch=NOK，Mac mini HMAC 可读）。

### 1. 宏观
1. **三大指数早盘偏平（温和，非大幅波动）**：Yahoo chart 约 10:40 ET：道指 **$52,455.68（+0.15%）**、标普 **$7,729.54（+0.09%）**、纳指 **$26,452.99（−0.09%）**。相对盘前开盘约 8 分钟取样（道约 +0.05% / 标普约 +0.13% / 纳指约 +0.20%）：道指略扩、标普/纳指回吐。CNBC Top **09:50**「Fed meeting live updates: No hike expected…」；AP / 多稿「US stocks hold steady…countdown to Fed」。**幅度温和，不作重大宏观异动。**
2. **油价续强（相对盘前抬升）**：Yahoo futures 约：WTI **$102.36（+2.46%）**、Brent **$111.76（+2.15%）**（盘前约 +1.8% / +1.7%：涨幅再扩）。GNews oil 供应偏紧 / 库存 / 伊朗旁注——相对盘前「油价反弹」为续。**非突发系统性冲击。**
3. **利率 / Fed（FOMC day1 · 声明未出）**：两日会 **10/27–10/28**；**声明通常约 14:00 ET**，Fed press_all 本窗 **0**；federalreserve.gov FOMC 发布页仍止于 **9/16** → **尚未公布** → **仅作日程预告，不算 major_macro**。媒体普遍预期按兵不动（约 **3.75%–4.00%**）；CNBC / AP / FXStreet 预览续。
4. **AI / 芯片情绪续**：SK Hynix 财报后存储偏强外溢（CNBC Tech **09:48–10:21**；Yahoo MU 约 **+4.1%**、AMAT 约 **+2.8%**）；Big Tech **今夜盘后**（MSFT/GOOGL 等）临近。
5. **旁注（非股票池主线）**：Wendy's / Trian 要约约 +15%（CNBC **10:35**）；Stellantis 约 +12%（**09:48**）；Robinhood 加密拖累（Markets **10:39**）；西班牙高铁事故（**10:31**）——不进主线。

### 2. 公司（与股票池求交）

#### 持仓命中
1. <span style="color:red">**【持仓】INTC**</span>（快照 401 股）· **Classiq（续）+ 财报前瞻**：
   - **价量**：Yahoo chart 约 **$93.06（−0.73%）**（盘前约 +0.6% / $94.33：**由正转负、回吐**）。
   - **Classiq（续）**：GNews / Globes / Haaretz 本窗多为创始人/员工分配评论（约 09:58–10:12）；Yahoo **09:43**「Intel’s $2.3 billion quantum bet…」分析向；Finnhub 窗口命中同条。官方 definitive agreement 仍为 **10/26 16:30 ET**；**官方金额未披露、无新监管批准/条款变更硬事实** → 标「续」，**不算 material_new**。Intel×Oracle 软稿本窗 **0** 新命中。财报仍 **10/29 盘后**。**无新 EDGAR。**
2. <span style="color:red">**【持仓】SPCX**</span>（亦在选股；快照 1 股）· **Apollo / Fitch（续）+ 路易斯安那太空港诉讼软稿（软新，无 EDGAR）+ 价量偏弱**：
   - **价量**：Yahoo chart 约 **$143.77（−3.24%）**（盘前约 −2.2% / $145.30：**跌幅再扩**）。
   - **Apollo / Fitch（续）**：Yahoo / Finnhub **10:04**「SpaceX’s $40 billion GPU lease won’t affect its credit rating - Fitch」——盘前已记 Fitch 口径，标「续」；**无新 8-K / 承诺函变更**。
   - **路易斯安那太空港 / PILOT 诉讼（软新）**：TradingKey / StreetInsider / Investing.com 约 **10:10–10:22** 报地方 Open Meetings / 税收激励诉讼与跌幅叙事。**无本窗新 EDGAR**；属媒体法律不确定性旁注，**价量 alone + 软诉讼稿不够抬 material_new**。
   - Anthropic IPO / 零售份额旁注（Yahoo **09:57–10:30**）——串题续，非公司硬事实。**无新 EDGAR。**
3. <span style="color:red">**【持仓】NOK**</span>（亦在关注；快照 11,010 股）· **除息已过 + LTTS/AI-RAN（续）**：
   - **价量**：Yahoo chart 约 **$8.96（+0.79%）**（盘前约 +1.5% / $9.03：**涨幅收窄**）。
   - 除息日 **10/27 已过**；LTTS 五年印度 R&D 仍为 **10/26** 口径。Yahoo/GNews/Finnhub 本窗 **0** 新公司专稿。**无新 EDGAR 6-K。**
4. <span style="color:red">**【持仓】IBKR**</span>（快照 3.5761 股）· **本窗安静略弱**：Yahoo chart 约 **$81.73（−0.63%）**。Yahoo/GNews/Finnhub **0** 新公司专稿。**无新 EDGAR。**

#### 选股 / 关注命中（摘要）
5. **【选股】MU / AMD / AMAT / NVDA / SNDK** · 存储/芯片偏强：Yahoo MU **+4.08%**、AMAT **+2.77%**、AMD **+0.41%**、NVDA **−0.06%**；SK Hynix 情绪外溢（CNBC Tech）。
6. **【选股】GEV** · 盘前已报 Q3 8-K；本窗 Yahoo 多条订单/指引评论与股价波动旁注（约 09:48–10:18）；**EDGAR 本窗无新 GEV**。
7. **【选股】AEP** · 盘前已报 Q3 8-K；本窗 **10-Q** · acceptance 约 **10:17 ET**（例行季报正文，接盘前 8-K）。
8. **【选股】MSFT / GOOGL / AMZN / META / AAPL** · 今夜/本周财报前瞻续；Yahoo：GOOGL **+1.07%**、META **−1.16%**、MSFT **−0.37%**、AMZN **−0.11%**、AAPL **−0.66%**。
9. **【选股】TSLA** · Yahoo 约 **−1.97%**；SpaceX 合并叙事旁注续。
10. **【选股】JPM** · EDGAR 例行 **424B2 ×6**（本窗）；Yahoo Anthropic 零售份额旁注。
11. **【选股】CRWV / NBIS** · Yahoo 债务惊吓后企稳评论旁注。
12. **【关注】NOK** · 见持仓条。

#### SEC EDGAR（09:38–约 10:40 ET，67/67）
- JPM：424B2 ×6（Accepted 约 **09:39–10:35** ET，例行定价补充）。
- AEP：10-Q ×1（约 **10:17** ET，接盘前 8-K 的季报正文）。
- **持仓公司无新申报；无持仓侧 8-K / 6-K。**

### 3. 盘中突发提示
- 持仓侧：**INTC** 约 **−0.7%**——Classiq 媒体续转，无新金额/监管硬进展 → **续**；等 **10/29**。**SPCX** 约 **−3.2%**——Apollo/Fitch 续 + 路易斯安那诉讼软稿（无 EDGAR）→ **不抬 material_new**。**NOK** 约 **+0.8%**（除息后 / LTTS 续）。**IBKR** 约 −0.6%（安静）。本窗无持仓公司新 EDGAR。
- 宏观：开盘偏平、油价续涨、**FOMC 声明约 14:00 ET 尚未公布**；**未达重大宏观异动**。
- **推送判定**：`material_new_holding_event=false`（Classiq/Apollo/LTTS/除息均为续；路易斯安那诉讼为软稿无 EDGAR；价量 alone 不够）；`major_macro=false` → **`should_push_user=false`（静默）**。
- 降级说明：Gateway 断 → 持仓为 10/10 快照；Finnhub 本档**可用**（MacBook 钥匙串）；**关注列表暂不可用**（峰哥关注 NOK）；Exa 未用；**OBS-038 同周期二次跑旗标**已写，未复用盘前正文当新发现。
- 下一档视例程（约下一小时盘中）。

---
来源：SEC EDGAR（submissions acceptance→ET）、Finnhub company-news（MacBook keychain）、CNBC RSS、Fed press RSS、Yahoo 个股 RSS / chart、Google News RSS、WebSearch（FOMC / Classiq / SPCX / NOK）、federalreserve.gov FOMC 发布页。Exa 未用。只读，不下单，不含买卖建议。
