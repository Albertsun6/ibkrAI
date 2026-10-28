# 盘中新闻 · 2026-10-28（#134 · 模式：盘中定时 · 部分降级）

接盘前指针：`premarket_news_window_et` ≈ 2026-10-27T15:40 / 2026-10-28T09:38；报告 `reports/2026-10-28/premarket-news.md`（commit `44fcc15`；state `18c0765`）。

上一档指针：第五档 window ≈ 2026-10-28T13:38 / 2026-10-28T14:36；报告同文件（commit `4c8d2a0`；state `933fa4b` / amend `76cffca`）；本档为今日**第六/末档**盘中新闻（置顶追加；**OBS-038 同周期六次跑旗标**）。


## 盘中 · 2026-10-28 约 15:43 ET（03:43 HKT 10/29）· 定时 · 盘中新闻 · 第六/末档

模式：**盘中新闻 · 定时**（#134 · 部分降级；今日**第六/末档**盘中；slot=`sixth ~15:43 ET / 03:43 HKT 10/29`；**接第五档**；触发 UTC `2026-10-28T19:43:50.784Z`；**OBS-038 同周期六次跑旗标**；OBS-036：目标约 03:34 HKT / 15:34 ET，本档触发约 03:43 HKT，**晚约 9 分钟**，只记录不改 cron）
时间窗（美东）：**2026-10-28 14:36 – 约 15:43 ET**（港时 02:36 – 约 03:43 HKT 10/29；接第五档终点 ≈ 14:36 ET）
行情状态：指数/油价/持仓以 Yahoo Finance chart 为准（取样约 **03:46 HKT 10/29 / ~15:46 ET**）；盘前与第一–五档已报事项只写「续」；**不复用第一–五档新闻正文当本窗新发现**，本窗条目均重新拉源判定。

数据源状态：
- ✅ **MacBook 在线**（`6720f21c-…`）；✅ **Mac mini 在线**（`072d4fa3-…`）· Gateway **disconnected**（`connected=false`、`positions=[]`、port 4001；本档 ~03:45 HKT HMAC 再验）→ 持仓**沿用 2026-10-10 05:07 HKT 快照**（IBKR 3.5761、INTC 401、NOK 11,010、SPCX 1；快照后若有成交股数可能不准）；选股复用引擎 `stock_picks.json`（64，与上档一致）
- ✅ **Finnhub**：MacBook 钥匙串 `ibkr-engine.finnhub-api-key` 可读；本窗 company-news **43 调用 + general 1 / 44×HTTP 200 / 0×429**；窗口命中 **1**（持仓侧 **0**；general 1＝Gundlach/Fed 暂停与 Warsh 减投票会议旁注）；抽样选股 company-news 本窗时间戳无新增索引条目
- SEC EDGAR ✅：14:36 ET 起申报，**67/67 读取成功**，本窗 **9** 份（**JPM 424B2 ×9**；acceptance→ET；约 **14:40–15:22**）；**持仓四标的 0**；无持仓侧 8-K / 6-K；SPCX 无实质新申报
- 公开 RSS ✅：CNBC Top 10 / Tech 4 / Markets 1 / Economy 0；**Fed press_all 0**、**press_monetary 0**（声明已在第五档 14:00 窗内上线；本窗无新 Fed RSS 条目）；`monetary20261028a.htm` / `a1` 续在线；**Warsh 新闻发布会**（约 14:30 ET 起）本窗有 CNBC live / 官方 transcript PDF（`FOMCpresconf20261028.pdf` last-modified ~19:06 UTC ≈ 15:06 ET）与会议日程改革硬事实
- 补充 ✅：Yahoo 个股 RSS、Google News RSS、Yahoo chart 报价；WebSearch / CNBC live（FOMC 记者会）；Exa **未强制**

股票池：去重 **67**（持仓 4 快照 + 选股 64 + 关注 NOK）。**关注列表暂不可用**（面板 follow=0；引擎峰哥关注 watch=NOK，Mac mini HMAC 可读）。

### 1. 宏观
1. **【重大】FOMC 主席 Warsh 新闻发布会 · 本窗新硬事实（会议日程改革）→ `major_macro=true`**：第五档已报正式声明（维持 3.75%–4.00%、10–2、Implementation Note）并短推；第五档当时注明发布会「进行中/刚开，不另作独立硬事实抬升」。**本窗**（约 14:36–15:43 ET）发布会口径落地：
   - **会议日程改革（新）**：仍维持每年 **8** 次 FOMC 会议；**2027** 起其中 **1** 次专做广义货币政策战略讨论、**不投票、不出政策声明**；**2028** 起战略会 **2** 次、政策设定会 **6** 次（CNBC live 约 **15:33 ET** 头条；NBC / Yahoo Finance video 约 **15:04–15:20 ET**；Fed 官方 transcript PDF）。
   - **口径要点（新于声明正文）**：通胀仍高、就业「quite positive」、Q3 GDP 或 >3%、不愿给常态 forward guidance；强调「accumulation of more information」；金融条件自 9 月加息后对部分主体收紧但「不愿称整体 tight」；利率对 AI 资本开支「有影响」。
   - **利率决定本身**：仍为第五档已报的维持 3.75%–4.00%（10–2）——标「续」，不重复抬升；**本窗抬升依据是发布会日程改革 + 新口径硬事实**。
2. **三大指数声明/发布会后偏正收窄**：Yahoo chart 约 15:46 ET：道指 **$52,494.15（+0.22%）**、标普 **$7,739.27（+0.22%）**、纳指 **$26,509.21（+0.12%）**。相对第五档约 14:41（道 +0.26% / 标普 +0.28% / 纳 +0.17%）：涨幅略收。**重大宏观信号以发布会硬事实为准，而非指数波动。**
3. **油价续强**：Yahoo futures 约：WTI **$102.85（+2.95%）**、Brent **$111.68（+2.07%）**（第五档约 +2.83% / +1.98%）。GNews 中东/航运叙事续——相对盘前/第一–五档「油价偏强」为续。**非独立突发系统性冲击（已被发布会覆盖 major_macro）。**
4. **利率曲线 / 波动**：Yahoo ^TNX 约 **$5.045（+1.04%）**；VIX 约 **$17.08（-2.51%）**。长端维持抬升、波动续压。
5. **AI / 芯片情绪续**：存储/设备续强（Yahoo MU **$984.49（+6.00%）**、AMAT **$416.26（+5.13%）**、SNDK **$1,398.20（+7.15%）**、AMD **$576.46（+2.89%）**）；NVDA 偏弱 **$214.75（-1.47%）**；CRWV **$63.67（+6.88%）**、NBIS **$181.42（+6.42%）**。CNBC：**Oracle 约 +12%**（长期收入与融资澄清，旁注，ORCL 不在股票池）；**MSFT 今夜盘后**临近。
6. **旁注**：Gundlach「What are you waiting for?」（CNBC **15:43** / Finnhub general **15:05**）；Apple 触控 Mac（约 **14:44**）；FTC 个性化定价数据索取（约 **14:51**）——不进主线。

### 2. 公司（与股票池求交）

#### 持仓命中
1. <span style="color:red">**【持仓】INTC**</span>（快照 401 股）· **Classiq（续）+ Intel×Oracle（续）+ 财报前瞻**：
   - **价量**：Yahoo chart 约 **$95.25（+1.61%）**（第五档约 +1.49% / $95.14：**涨幅再扩**）。
   - **Classiq（续）**：本窗 GNews `INTC_Classiq` **0**；Yahoo/Finnhub 本窗 **0** 新公司硬专稿。官方 definitive agreement 仍为 **10/26**；**官方金额与条款无本窗新监管/IR 硬事实** → 标「续」，**不算 material_new**。
   - **Intel×Oracle（续）**：本窗 GNews `INTC_Oracle` **0**。财报仍 **10/29 盘后**。**无新 EDGAR。** Finnhub 持仓窗命中 **0**。
2. <span style="color:red">**【持仓】SPCX**</span>（亦在选股；快照 1 股）· **Apollo / Fitch（续）+ 诉讼软稿（续）+ 价量仍弱但跌幅收**：
   - **价量**：Yahoo chart 约 **$145.72（-1.92%）**（第五档约 −2.52% / $144.84：**跌幅收窄、仍负**）。
   - **Apollo / Fitch（续）**：本窗 GNews `SPCX_Apollo` **0**；无新承诺函/评级变更硬事实。
   - GNews/Yahoo 本窗旁注：最大 unlock 仍 ahead（约 **14:58**）、Putin/Musk 卫星谈（约 **15:15**）、Anthropic 零售可用性旁注（约 **15:44**）——串题软续。**无本窗新 EDGAR**；价量 alone + 软稿不够抬 material_new。Finnhub 持仓窗命中 **0**。
3. <span style="color:red">**【持仓】NOK**</span>（亦在关注；快照 11,010 股）· **除息已过 + LTTS/AI-RAN（续）**：
   - **价量**：Yahoo chart 约 **$9.22（+3.71%）**（第五档约 +3.26% / $9.18：**涨幅再扩**）。
   - 除息日 **10/27 已过**；LTTS 五年印度 R&D 仍为 **10/26** 口径。GNews 约 **15:19**「Starlink And AI Deals」情绪稿为软续。**无新 EDGAR 6-K。** Finnhub 持仓窗命中 **0**。
4. <span style="color:red">**【持仓】IBKR**</span>（快照 3.5761 股）· **本窗安静偏强**：Yahoo chart 约 **$83.54（+1.57%）**（第五档约 +1.19%：**涨幅再扩**）。Yahoo 约 **14:45** 经纪成交量/监管 24h 市场前瞻稿；GNews Coinbase vs IBKR 比较稿（约 **15:26**）——分析软续，**非**新监管/IR 硬事实。**无新 EDGAR。** Finnhub 持仓窗命中 **0**。

#### 选股 / 关注命中（摘要）
5. **【选股】MU / AMD / AMAT / SNDK / NVDA** · 存储/设备续强：Yahoo MU **$984.49（+6.00%）**、AMAT **$416.26（+5.13%）**、SNDK **$1,398.20（+7.15%）**、AMD **$576.46（+2.89%）**、NVDA **$214.75（-1.47%）**。
6. **【选股】GEV** · 盘前/第一–五档已报 Q3；Yahoo 约 **$882.78（-1.37%）**；**EDGAR 本窗无新 GEV**。
7. **【选股】MSFT / GOOGL / AMZN / META / AAPL** · 今夜/本周财报前瞻续；CNBC MSFT 盘后焦点裁员与现金流（约 **15:33**）；Yahoo：GOOGL **$324.82（+1.32%）**、META **$611.56（-1.39%）**、MSFT **$529.67（-0.31%）**、AMZN **$254.64（+0.61%）**、AAPL **$344.22（-0.83%）**。
8. **【选股】TSLA** · Yahoo 约 **$403.28（-1.03%）**；SpaceX 合并叙事旁注续。
9. **【选股】JPM** · EDGAR 例行 **424B2 ×9**（本窗）；Yahoo 约 **$339.13（+0.99%）**。
10. **【选股】CRWV / NBIS** · Yahoo：CRWV **$63.67（+6.88%）**、NBIS **$181.42（+6.42%）**。
11. **【选股】XOM / CVX** · 油价抬升：Yahoo XOM **$182.53（+1.46%）**、CVX **$229.90（+0.73%）**。
12. **【关注】NOK** · 见持仓条。

#### SEC EDGAR（14:36–约 15:43 ET，67/67）
- JPM：424B2 ×9（Accepted 约 **14:40–15:22** ET，例行定价补充）。
- **持仓公司无新申报；无持仓侧 8-K / 6-K。**

### 3. 盘中突发提示
- 持仓侧：**INTC** 约 **+1.6%**——Classiq / Oracle 软续 + 财报仍 **10/29** → **续**，**不抬 material_new**。**SPCX** 约 **−1.9%**——Apollo/Fitch 续 + 软稿续 → **不抬 material_new**。**NOK** 约 **+3.7%**（除息后 / LTTS 续）。**IBKR** 约 +1.6%（安静）。本窗无持仓公司新 EDGAR；Finnhub 持仓窗命中 **0**。
- 宏观：**Warsh 新闻发布会本窗落地**——**2027/2028 减少利率投票会议**（战略会不投票/不出声明）+ 通胀仍高/少 forward guidance 等新口径 → **`major_macro=true`**（利率维持本身为第五档已报续）。
- **推送判定**：`material_new_holding_event=false`（Classiq/Apollo/LTTS/除息/Intel×Oracle/诉讼软稿均为续；价量 alone 不够）；`major_macro=true`（FOMC 记者会日程改革+新口径）→ **`should_push_user=true`**。
- 降级说明：Gateway 断 → 持仓为 10/10 快照；Finnhub 本档可用（窗命中 1 / 持仓 0）；**关注列表暂不可用**（峰哥关注 NOK）；Exa 未用；**OBS-038 同周期六次跑旗标**已写，未复用第一–五档正文当新发现；**OBS-036** 相对 03:34 目标晚约 9 分钟（只记录）。
- 本日盘中新闻档次结束（第六/末档）；下一例程视收盘/盘后安排（留意 MSFT 盘后与 INTC 10/29 财报）。

---
来源：SEC EDGAR（submissions acceptance→ET）、Finnhub company-news（MacBook keychain；本窗 1 hit / 持仓 0）、CNBC RSS / live blog、Fed press RSS / press_monetary（本窗 0 新条）、Fed transcript PDF FOMCpresconf20261028.pdf、Yahoo 个股 RSS / chart、Google News RSS、WebSearch / CNBC（Warsh 记者会）。Exa 未用。只读，不下单，不含买卖建议。


## 盘中 · 2026-10-28 约 14:36 ET（02:36 HKT 10/29）· 定时 · 盘中新闻 · 第五档

模式：**盘中新闻 · 定时**（#134 · 部分降级；今日**第五档**盘中；slot=`fifth ~14:36 ET / 02:36 HKT 10/29`；**接第四档**；触发 UTC `2026-10-28T18:36:40.132Z`；**OBS-038 同周期五次跑旗标**）
时间窗（美东）：**2026-10-28 13:38 – 约 14:36 ET**（港时 01:38 – 约 02:36 HKT 10/29；接第四档终点 ≈ 13:38 ET）
行情状态：指数/油价/持仓以 Yahoo Finance chart 为准（取样约 **02:41 HKT 10/29 / ~14:41 ET**）；盘前与第一+二+三+四档已报事项只写「续」；**不复用第一/二/三/四档新闻正文当本窗新发现**，本窗条目均重新拉源判定。

数据源状态：
- ✅ **MacBook 在线**（`6720f21c-…`）；✅ **Mac mini 在线**（`072d4fa3-…`）· Gateway **disconnected**（`connected=false`、`positions=[]`、port 4001；父代理 ~02:37 HKT 再验）→ 持仓**沿用 2026-10-10 05:07 HKT 快照**（IBKR 3.5761、INTC 401、NOK 11,010、SPCX 1；快照后若有成交股数可能不准）；选股复用 GitHub main `stock_picks.json`（64）
- ✅ **Finnhub**：MacBook 钥匙串 `ibkr-engine.finnhub-api-key` 可读；本窗 company-news **39 调用 + general 1 / 40×HTTP 200 / 0×429**；窗口命中 **16**（持仓侧 **INTC×1**；NOK/IBKR/SPCX 0；抽样选股含 NVDA/MU/MSFT/META/AAPL/GOOGL/WMT/LLY/GEV 等）；general 本窗 1（GEV 旁注）
- SEC EDGAR ✅：13:38 ET 起申报，**67/67 读取成功**，本窗 **3** 份（**JPM 424B2 ×2 + JPM FWP ×1**；acceptance→ET；约 **14:10–14:32**）；**持仓四标的 0**；无持仓侧 8-K / 6-K；SPCX 无实质新申报
- 公开 RSS ✅：CNBC Top 10 / Tech 2 / Markets 1 / Economy 0；**Fed press_all 1**、**press_monetary 1**（均为 **14:00 ET**「Federal Reserve issues FOMC statement」）；`monetary20261028a.htm` **HTTP 200**（正式声明）；`monetary20261028a1.htm` **HTTP 200**（**Implementation Note**）；federalreserve.gov FOMC 日历 **October 27-28 已挂 Statement HTML + Implementation Note** → **本窗正式公布**
- 补充 ✅：Yahoo 个股 RSS、Google News RSS、Yahoo chart 报价；WebSearch / CNBC（FOMC 利率决定）；Exa **未强制**

股票池：去重 **67**（持仓 4 快照 + 选股 64 + 关注 NOK）。**关注列表暂不可用**（面板 follow=0；引擎峰哥关注 watch=NOK，Mac mini HMAC 可读）。

### 1. 宏观
1. **【重大】FOMC day2 正式声明已出（约 14:00 ET）→ 维持联邦基金目标区间 3.75%–4.00%（3-3/4 to 4 percent）**：Fed 官方 `monetary20261028a.htm` **200**；press_all / press_monetary **14:00 ET** 上线；FOMC 日历 Oct 27-28 **已挂 Statement + Implementation Note**。投票 **10–2**：Lisa D. Cook、Beth M. Hammack 反对，主张加息 **25 bp**。声明要点：经济活动「strong pace」；通胀「remains elevated」；「accumulation of more information」再定下一步；继续维持充足准备金。**Implementation Note**（`monetary20261028a1.htm`）：IORB **3.90%**（自 10/29 起）；ON RP **4.0%**；ON RRP **3.75%**（对手方限额 $160B/日）。CNBC / GNews / Reuters / AP / Bloomberg 同步「Fed holds rates steady」。**→ `major_macro=true`。** 主席 Warsh 新闻发布会约 **14:30 ET**（本档取样时进行中/刚开，不另作独立硬事实抬升）。
2. **三大指数声明后偏正（相对第四档略抬）**：Yahoo chart 约 14:41 ET：道指 **$52,513.54（+0.26%）**、标普 **$7,743.97（+0.28%）**、纳指 **$26,522.63（+0.17%）**。相对第四档约 13:41（道 +0.24% / 标普 +0.17% / 纳 −0.02%）：三大指数均转/续正。CNBC live「S&P 500 remains higher as Fed leaves rates steady」。幅度仍温和；**重大宏观信号以利率决议本身为准，而非指数波动。**
3. **油价续强略收**：Yahoo futures 约：WTI **$102.73（+2.83%）**、Brent **$111.58（+1.98%）**（第四档约 +2.94% / +2.09%）。GNews / WSJ / OilPrice 伊朗外交与沙特/也门叙事混杂——相对盘前/第一–四档「油价偏强」为续。**非独立突发系统性冲击（已被 FOMC 决议覆盖 major_macro）。**
4. **利率曲线 / 波动**：Yahoo ^TNX 约 **$5.05（+1.04%）**；VIX 约 **$17.35（-0.97%）**。声明后长端略抬、波动续压。
5. **AI / 芯片情绪续**：存储/设备续强（Yahoo MU **$975.78（+5.06%）**、AMAT **$419.16（+5.87%）**、SNDK **$1,398.20（+7.15%）**、AMD **$574.72（+2.58%）**）；NVDA 略弱 **$217.30（-0.29%）**；CRWV **$63.29（+6.24%）**、NBIS **$179.00（+5.00%）**。Big Tech **今夜盘后**临近。
6. **旁注（非股票池主线）**：Anthropic IPO 保险风险披露（CNBC **14:32**）；Apple 触控 MacBook Pro（约 **13:47–14:02**）；TEC Summit 旁注——不进主线。

### 2. 公司（与股票池求交）

#### 持仓命中
1. <span style="color:red">**【持仓】INTC**</span>（快照 401 股）· **Classiq（续）+ Intel×Oracle（续）+ 财报前瞻**：
   - **价量**：Yahoo chart 约 **$95.14（+1.49%）**（第四档约 +0.33% / $94.05：**涨幅再扩**）。
   - **Classiq（续）**：本窗 GNews `INTC_Classiq` **0**；TIKR 二次「$2.3B Quantum Buy」叙事（约 **13:39**，窗沿）与「Fell 24% in a Month」前瞻稿（约 **14:09**）为分析/情绪续写；官方 definitive agreement 仍为 **10/26**；**官方金额与条款无本窗新监管/IR 硬事实** → 标「续」，**不算 material_new**。
   - **Intel×Oracle（续）**：Finnhub/Yahoo 约 **13:47**「Oracle has a spending question its new chip deals can’t answer」为代工/开支叙事软续，**非**新合作条款/监管硬事实。财报仍 **10/29 盘后**。**无新 EDGAR。** Finnhub 持仓窗命中 **INTC×1**（同上 Oracle 软稿）。
2. <span style="color:red">**【持仓】SPCX**</span>（亦在选股；快照 1 股）· **Apollo / Fitch（续）+ 路易斯安那诉讼软稿（续）+ 价量仍弱**：
   - **价量**：Yahoo chart 约 **$144.84（-2.52%）**（第四档约 −2.96% / $144.18：**跌幅略收、仍负**）。
   - **Apollo / Fitch（续）**：本窗 GNews `SPCX_Apollo` **0**；无新承诺函/评级变更硬事实。
   - **路易斯安那太空港 / PILOT 诉讼（续）**：本窗无新于第四档之后的硬诉讼进展稿；**无本窗新 EDGAR**；价量 alone + 软诉讼稿不够抬 material_new。
   - Yahoo/GNews 本窗旁注：SA 分析师升降级串题（约 **14:14**，含 SPCX）、Anthropic IPO 零售旁注（Yahoo **14:10**，非 SPCX 本体）——串题软续。**无新 EDGAR。** Finnhub 持仓窗命中 **0**。
3. <span style="color:red">**【持仓】NOK**</span>（亦在关注；快照 11,010 股）· **除息已过 + LTTS/AI-RAN（续）**：
   - **价量**：Yahoo chart 约 **$9.18（+3.26%）**（第四档约 +2.06% / $9.07：**涨幅再扩**）。
   - 除息日 **10/27 已过**；LTTS 五年印度 R&D 仍为 **10/26** 口径。GNews/Yahoo/Finnhub **无**本窗新公司专稿硬事实。**无新 EDGAR 6-K。**
4. <span style="color:red">**【持仓】IBKR**</span>（快照 3.5761 股）· **本窗安静偏强**：Yahoo chart 约 **$83.23（+1.19%）**（第四档约 +0.83%：**涨幅再扩**）。Yahoo/GNews/Finnhub 本窗 **0** 新公司硬专稿。**无新 EDGAR。**

#### 选股 / 关注命中（摘要）
5. **【选股】MU / AMD / AMAT / SNDK / NVDA** · 存储/设备续强：Yahoo MU **$975.78（+5.06%）**、AMAT **$419.16（+5.87%）**、SNDK **$1,398.20（+7.15%）**、AMD **$574.72（+2.58%）**、NVDA **$217.30（-0.29%）**。
6. **【选股】GEV** · 盘前/第一–四档已报 Q3；Finnhub/Yahoo 约 **13:46**「posts strong earnings — but power is the new AI bottleneck」多为续/评论；Yahoo 约 **$882.94（-1.36%）**；**EDGAR 本窗无新 GEV**。
7. **【选股】MSFT / GOOGL / AMZN / META / AAPL** · 今夜/本周财报前瞻续；Yahoo：GOOGL **$324.62（+1.26%）**、META **$612.28（-1.28%）**、MSFT **$528.78（-0.48%）**、AMZN **$253.43（+0.13%）**、AAPL **$344.68（-0.70%）**。
8. **【选股】TSLA** · Yahoo 约 **$403.62（-0.94%）**；SpaceX 合并叙事旁注续。
9. **【选股】JPM** · EDGAR 例行 **424B2 ×2 + FWP ×1**（本窗）；Yahoo 约 **$339.76（+1.18%）**。
10. **【选股】CRWV / NBIS** · Yahoo：CRWV **$63.29（+6.24%）**、NBIS **$179.00（+5.00%）**。
11. **【选股】XOM / CVX** · 油价抬升：Yahoo XOM **$182.14（+1.24%）**、CVX **$230.14（+0.84%）**。
12. **【关注】NOK** · 见持仓条。

#### SEC EDGAR（13:38–约 14:36 ET，67/67）
- JPM：424B2 ×2（Accepted 约 **14:10 / 14:32** ET，例行定价补充）+ FWP ×1（约 **14:30** ET）。
- **持仓公司无新申报；无持仓侧 8-K / 6-K。**

### 3. 盘中突发提示
- 持仓侧：**INTC** 约 **+1.5%**——Classiq / Oracle 软续 + 财报仍 **10/29** → **续**，**不抬 material_new**。**SPCX** 约 **−2.5%**——Apollo/Fitch 续 + 诉讼软稿续 → **不抬 material_new**。**NOK** 约 **+3.3%**（除息后 / LTTS 续）。**IBKR** 约 +1.2%（安静）。本窗无持仓公司新 EDGAR；Finnhub 持仓窗命中仅 INTC 软稿 ×1。
- 宏观：**FOMC 正式声明约 14:00 ET 已公布**——**维持 3.75%–4.00%**，投票 **10–2**（Cook / Hammack 主张加息 25 bp）；Implementation Note 已发 → **`major_macro=true`**。
- **推送判定**：`material_new_holding_event=false`（Classiq/Apollo/LTTS/除息/Intel×Oracle/诉讼软稿均为续；价量 alone 不够）；`major_macro=true`（FOMC 正式声明+利率决定）→ **`should_push_user=true`**。
- 降级说明：Gateway 断 → 持仓为 10/10 快照；Finnhub 本档可用（窗命中 16 / 持仓 1）；**关注列表暂不可用**（峰哥关注 NOK）；Exa 未用；**OBS-038 同周期五次跑旗标**已写，未复用第一/二/三/四档正文当新发现。
- 下一档视例程（约下一小时盘中；留意 Warsh 发布会口径与盘后 Big Tech）。

---
来源：SEC EDGAR（submissions acceptance→ET）、Finnhub company-news（MacBook keychain；本窗 16 hits / 持仓 INTC×1）、CNBC RSS、Fed press RSS / press_monetary、Yahoo 个股 RSS / chart、Google News RSS、WebSearch / CNBC（FOMC）、federalreserve.gov FOMC 日历页与 monetary20261028a.htm（200）+ monetary20261028a1.htm Implementation Note（200）。Exa 未用。只读，不下单，不含买卖建议。


## 盘中 · 2026-10-28 约 13:38 ET（01:38 HKT 10/29）· 定时 · 盘中新闻 · 第四档

模式：**盘中新闻 · 定时**（#134 · 部分降级；今日**第四档**盘中；slot=`fourth ~13:38 ET / 01:38 HKT 10/29`；**接第三档**；触发 UTC `2026-10-28T17:38:15.270Z`；**OBS-038 同周期四次跑旗标**）
时间窗（美东）：**2026-10-28 12:35 – 约 13:38 ET**（港时 00:35 – 约 01:38 HKT 10/29；接第三档终点 ≈ 12:35 ET）
行情状态：指数/油价/持仓以 Yahoo Finance chart 为准（取样约 **01:41 HKT 10/29 / ~13:41 ET**）；盘前与第一+二+三档已报事项只写「续」；**不复用第一/二/三档新闻正文当本窗新发现**，本窗条目均重新拉源判定。

数据源状态：
- ✅ **MacBook 在线**（`6720f21c-…`）；✅ **Mac mini 在线**（`072d4fa3-…`）· 8787 HMAC **OK** 但 Gateway **disconnected**（`connected=false`、`positions=[]`、port 4001；父代理 ~01:39 HKT 再验）→ 持仓**沿用 2026-10-10 05:07 HKT 快照**（IBKR 3.5761、INTC 401、NOK 11,010、SPCX 1；快照后若有成交股数可能不准）；选股复用 GitHub main `stock_picks.json`（64）
- ✅ **Finnhub**：MacBook 钥匙串 `ibkr-engine.finnhub-api-key` 可读；本窗 company-news **34 调用 + general 1 / 35×HTTP 200 / 0×429**；窗口命中 **0**（持仓四标的与抽样选股最新 company-news 时间戳止于约 **12:00 ET** 及更早，已在第三档覆盖；本窗 12:35–13:38 ET **无新 Finnhub 索引条目**）；general 本窗 0
- SEC EDGAR ✅：12:35 ET 起申报，**67/67 读取成功**，本窗 **5** 份（**JPM 424B2 ×4** + **NRG SCHEDULE 13G/A ×1**；acceptance→ET；约 **13:09–13:37**）；**持仓四标的 0**；无持仓侧 8-K / 6-K；SPCX 无实质新申报
- 公开 RSS ✅：CNBC Top 6 / Tech 3 / Markets 1 / Economy 0；Fed press_all **0**、press_monetary **无 10/28 新稿**；`monetary20261028a.htm` **HTTP 404**；federalreserve.gov FOMC 日历 **October 27-28 仍无 Statement 链接**（对比 September 15-16 已挂链；最新官方声明仍为 **9/16**）→ **未出新声明**
- 补充 ✅：Yahoo 个股 RSS、Google News RSS、Yahoo chart 报价；WebSearch（FOMC / Classiq / SPCX）；Exa **未强制**

股票池：去重 **67**（持仓 4 快照 + 选股 64 + 关注 NOK）。**关注列表暂不可用**（面板 follow=0；引擎峰哥关注 watch=NOK，Mac mini HMAC 可读）。

### 1. 宏观
1. **三大指数午盘偏平（相对第三档再略回吐；仍非大幅波动）**：Yahoo chart 约 13:41 ET：道指 **$52,502.68（+0.24%）**、标普 **$7,735.59（+0.17%）**、纳指 **$26,473.79（-0.02%）**。相对第三档约 12:40（道 +0.27% / 标普 +0.19% / 纳 −0.05%）：道指与标普涨幅再收窄、纳指仍微负。CNBC / GNews / Reuters / WSJ 主线为 **FOMC 临近倒计时**（约 13:30–13:35 live「expected to hold / No hike expected…watching Warsh」）与 Big Tech 今夜盘后。**幅度温和，不作重大宏观异动。**
2. **油价续强（相对第三档略回吐仍高位）**：Yahoo futures 约：WTI **$102.84（+2.94%）**、Brent **$111.70（+2.09%）**（第三档约 +3.45% / +2.68%：涨幅略收）。GNews / OilPrice **13:30** UBS 看 Brent 年末 $110、海湾流量叙事续——相对盘前/第一二三档「油价反弹 / 供应偏紧」为续。**非突发系统性冲击。**
3. **利率 / Fed（FOMC day2 · 声明未出）**：两日会 **10/27–10/28**；**声明通常约 14:00 ET**，本档 ~13:38 ET **尚未公布**。Fed press_all 本窗 **0**；press_monetary 最新仍为 **10/13 贴现率会议纪要 / 10/7 9月纪要 / 9/16 声明**；`monetary20261028a.htm` **404**；FOMC 日历页 **October 27-28 尚无 Statement / Implementation Note 链接** → **仅作日程预告，不算 major_macro**。CNBC live（约 **13:35 ET**）「No hike expected…watching Warsh」；GNews / Reuters / WSJ / AP 预览与倒计时续；Yahoo ^TNX 约 **$5.02（+0.5%）**；VIX 约 **$17.37（-0.86%）**。
4. **AI / 芯片情绪续**：存储/设备续强（Yahoo MU **$968.36（+4.26%）**、AMAT **$413.23（+4.37%）**、SNDK **$1,379.45（+5.72%）**、AMD **$568.49（+1.47%）**）；NVDA 略弱 **$217.14（-0.37%）**。CNBC Anthropic IPO / TEC Summit 旁注；Big Tech **今夜盘后**临近。
5. **旁注（非股票池主线）**：Apple 触控 Mac 报道（CNBC **13:29**）；Anthropic IPO 风险披露（**13:26**）；关税/政治旁注（**13:39**）——不进主线。

### 2. 公司（与股票池求交）

#### 持仓命中
1. <span style="color:red">**【持仓】INTC**</span>（快照 401 股）· **Classiq（续）+ Intel×Oracle（续）+ 财报前瞻**：
   - **价量**：Yahoo chart 约 **$94.05（+0.33%）**（第三档约 +0.21% / $93.94：**涨幅略扩、仍偏正**）。
   - **Classiq（续）**：GNews Hogan Lovells/Cadwalader 顾问稿（约 **12:51**）与 TIKR 二次「$2.3B quantum buy」叙事（约 **13:39**，近窗沿）均为分析/顾问向续写；官方 definitive agreement 仍为 **10/26**；**官方金额与条款无本窗新监管/IR 硬事实** → 标「续」，**不算 material_new**。Finnhub 本窗持仓命中 **0**。
   - **Intel×Oracle（续）**：本窗 GNews `INTC_Oracle` **0**。财报仍 **10/29 盘后**。**无新 EDGAR。**
2. <span style="color:red">**【持仓】SPCX**</span>（亦在选股；快照 1 股）· **Apollo / Fitch（续）+ 路易斯安那诉讼软稿（续）+ 价量偏弱**：
   - **价量**：Yahoo chart 约 **$144.18（-2.96%）**（第三档约 −2.55% / $144.78：**跌幅再扩**）。
   - **Apollo / Fitch（续）**：本窗 GNews `SPCX_Apollo` **0**；无新承诺函/评级变更硬事实。
   - **路易斯安那太空港 / PILOT 诉讼（续）**：本窗无新于第三档之后的硬诉讼进展稿；**无本窗新 EDGAR**；价量 alone + 软诉讼稿不够抬 material_new。
   - Yahoo/GNews 本窗旁注：股价回落叙事（约 **13:09–13:21**）、Starlink 频谱/FCC 前瞻软稿（约 **13:11**）、Putin/Musk 情绪稿——串题软续。**无新 EDGAR。**
3. <span style="color:red">**【持仓】NOK**</span>（亦在关注；快照 11,010 股）· **除息已过 + LTTS/AI-RAN（续）**：
   - **价量**：Yahoo chart 约 **$9.07（+2.06%）**（第三档约 +2.42% / $9.11：**涨幅略收、仍强**）。
   - 除息日 **10/27 已过**；LTTS 五年印度 R&D 仍为 **10/26** 口径。GNews/Yahoo/Finnhub **无**本窗新公司专稿硬事实。**无新 EDGAR 6-K。**
4. <span style="color:red">**【持仓】IBKR**</span>（快照 3.5761 股）· **本窗安静略强**：Yahoo chart 约 **$82.93（+0.83%）**（第三档约 +0.5%：**涨幅再扩**）。Yahoo/GNews/Finnhub 本窗 **0** 新公司硬专稿。**无新 EDGAR。**

#### 选股 / 关注命中（摘要）
5. **【选股】MU / AMD / AMAT / SNDK / NVDA** · 存储/设备续强：Yahoo MU **$968.36（+4.26%）**、AMAT **$413.23（+4.37%）**、SNDK **$1,379.45（+5.72%）**、AMD **$568.49（+1.47%）**、NVDA **$217.14（-0.37%）**。
6. **【选股】GEV** · 盘前/第一二三档已报 Q3；Yahoo 约 **$885.76（-1.04%）**；**EDGAR 本窗无新 GEV**。
7. **【选股】MSFT / GOOGL / AMZN / META / AAPL** · 今夜/本周财报前瞻续；Yahoo：GOOGL **$324.94（+1.36%）**、META **$612.34（-1.27%）**、MSFT **$527.55（-0.71%）**、AMZN **$252.57（-0.21%）**、AAPL **$345.35（-0.51%）**。
8. **【选股】TSLA** · Yahoo 约 **$401.55（-1.45%）**；SpaceX 合并叙事旁注续。
9. **【选股】JPM** · EDGAR 例行 **424B2 ×4**（本窗）；Yahoo 约 **$340.08（+1.28%）**。
10. **【选股】NRG** · EDGAR **SCHEDULE 13G/A**（约 **13:09** ET，例行持股变更）；非持仓。
11. **【选股】CRWV / NBIS** · Yahoo：CRWV **$60.57（+1.68%）**、NBIS **$171.30（+0.48%）**。
12. **【选股】XOM / CVX** · 油价抬升：Yahoo XOM **$182.52（+1.45%）**、CVX **$230.56（+1.02%）**。
13. **【关注】NOK** · 见持仓条。

#### SEC EDGAR（12:35–约 13:38 ET，67/67）
- JPM：424B2 ×4（Accepted 约 **13:34–13:37** ET，例行定价补充）。
- NRG：SCHEDULE 13G/A ×1（Accepted 约 **13:09** ET）。
- **持仓公司无新申报；无持仓侧 8-K / 6-K。**

### 3. 盘中突发提示
- 持仓侧：**INTC** 约 **+0.3%**——Classiq 顾问/二次金额叙事续 + Oracle 无新硬事实 → **续**；等 **10/29**。**SPCX** 约 **−3.0%**——Apollo/Fitch 续 + 诉讼软稿续 → **不抬 material_new**。**NOK** 约 **+2.1%**（除息后 / LTTS 续）。**IBKR** 约 +0.8%（安静）。本窗无持仓公司新 EDGAR；Finnhub 本窗持仓命中 **0**。
- 宏观：指数偏平略回吐、油价续强略收、**FOMC 声明约 14:00 ET 尚未公布**（Fed 官方页 404 / press 0）→ **未达重大宏观异动**。
- **推送判定**：`material_new_holding_event=false`（Classiq/Apollo/LTTS/除息/Intel×Oracle/诉讼软稿均为续；价量 alone 不够）；`major_macro=false` → **`should_push_user=false`（静默）**。
- 降级说明：Gateway 断 → 持仓为 10/10 快照；Finnhub 本档**可用但窗命中 0**（索引滞后于 Yahoo/GNews）；**关注列表暂不可用**（峰哥关注 NOK）；Exa 未用；**OBS-038 同周期四次跑旗标**已写，未复用第一/二/三档正文当新发现。
- 下一档视例程（约下一小时盘中；留意 **14:00 ET FOMC** 正式声明是否落地）。

---
来源：SEC EDGAR（submissions acceptance→ET）、Finnhub company-news（MacBook keychain；本窗 0 hits）、CNBC RSS、Fed press RSS / press_monetary、Yahoo 个股 RSS / chart、Google News RSS、WebSearch（FOMC / Classiq / SPCX）、federalreserve.gov FOMC 日历页与 monetary20261028a.htm（404）。Exa 未用。只读，不下单，不含买卖建议。


## 盘中 · 2026-10-28 约 12:35 ET（00:35 HKT 10/29）· 定时 · 盘中新闻 · 第三档

模式：**盘中新闻 · 定时**（#134 · 部分降级；今日**第三档**盘中；slot=`third ~12:35 ET / 00:35 HKT 10/29`；**接第二档**；触发 UTC `2026-10-28T16:35:48.270Z`；**OBS-038 同周期三次跑旗标**）
时间窗（美东）：**2026-10-28 11:39 – 约 12:35 ET**（港时 23:39 – 约 00:35 HKT 10/29；接第二档终点 ≈ 11:39 ET）
行情状态：指数/油价/持仓以 Yahoo Finance chart 为准（取样约 **00:40 HKT 10/29 / ~12:40 ET**）；盘前与第一+二档已报事项只写「续」；**不复用第一/二档新闻正文当本窗新发现**，本窗条目均重新拉源判定。

数据源状态：
- ✅ **MacBook 在线**（`6720f21c-…`）；✅ **Mac mini 在线**（`072d4fa3-…`）· 8787 HMAC **OK** 但 Gateway **disconnected**（`connected=false`、`positions=[]`、port 4001；父代理 ~00:37 HKT 再验）→ 持仓**沿用 2026-10-10 05:07 HKT 快照**（IBKR 3.5761、INTC 401、NOK 11,010、SPCX 1；快照后若有成交股数可能不准）；选股复用 GitHub main `stock_picks.json`（64）
- ✅ **Finnhub**：MacBook 钥匙串 `ibkr-engine.finnhub-api-key` 可读；本窗 company-news **30 调用 + general 1 / 31×HTTP 200 / 0×429**；窗口命中 **13**（持仓侧 INTC×1、SPCX×3；NOK/IBKR 0；抽样选股含 NVDA/MSFT/META/GOOGL/GEV/LLY 等）；general 本窗 1（非主线）
- SEC EDGAR ✅：11:39 ET 起申报，**67/67 读取成功**，本窗 **4** 份（**JPM 424B2 ×4**；acceptance→ET；含接窗沿 **11:41** 起）；**持仓四标的 0**；无持仓侧 8-K / 6-K；SPCX 无实质新申报
- 公开 RSS ✅：CNBC Top 约 15 / Tech 4 / Economy 1 / Markets 0；Fed press_all **0**（声明通常约 **14:00 ET**，本档 ~12:35 ET 时尚早；federalreserve.gov FOMC 日历 **October 27-28 仍无 Statement 链接**，最新官方声明仍为 **9/16** → **未出新声明**）
- 补充 ✅：Yahoo 个股 RSS、Google News RSS、Yahoo chart 报价；WebSearch（FOMC / Classiq / SPCX）；Exa **未强制**

股票池：去重 **67**（持仓 4 快照 + 选股 64 + 关注 NOK）。**关注列表暂不可用**（面板 follow=0；引擎峰哥关注 watch=NOK，Mac mini HMAC 可读）。

### 1. 宏观
1. **三大指数午盘偏平（相对第二档略回吐；仍非大幅波动）**：Yahoo chart 约 12:40 ET：道指 **$52,517.39（+0.27%）**、标普 **$7,737.09（+0.19%）**、纳指 **$26,465.82（-0.05%）**。相对第二档约 11:43（道 +0.31% / 标普 +0.22% / 纳 0.0%）：涨幅略收窄、纳指由平转微负。CNBC / GNews / Reuters 主线仍为 **FOMC 倒计时**与 Big Tech 今夜盘后（MSFT/GOOGL）。**幅度温和，不作重大宏观异动。**
2. **油价续强（相对第二档再抬）**：Yahoo futures 约：WTI **$103.35（+3.45%）**、Brent **$112.34（+2.68%）**（第二档约 +2.9% / +2.4%：涨幅再扩）。GNews / Barchart **12:09** 波斯湾 / 伊朗旁注续——相对盘前/第一二档「油价反弹 / 供应偏紧」为续。**非突发系统性冲击。**
3. **利率 / Fed（FOMC day2 · 声明未出）**：两日会 **10/27–10/28**；**声明通常约 14:00 ET**，Fed press_all 本窗 **0**；FOMC 日历页 **October 27-28 尚无 Statement / Implementation Note 链接**（对比 September 15-16 已挂链）→ **尚未公布** → **仅作日程预告，不算 major_macro**。CNBC live（约 **12:28 ET**）「No hike expected…watching Warsh」；GNews / Reuters / WSJ / Investopedia 预览续；Yahoo ^TNX 约 **$5.03（+0.82%）**；VIX 约 **$17.37（-0.86%）**。
4. **AI / 芯片情绪续**：存储/设备续强（Yahoo MU **$971.87（+4.64%）**、AMAT **$414.16（+4.6%）**、SNDK **$1,379.30（+5.71%）**、AMD **$567.51（+1.29%）**）；NVDA 略弱 **$217.09（-0.39%）**。Yahoo / CNBC 芯片设备涨、SK Hynix 短缺叙事续；Big Tech **今夜盘后**临近。
5. **旁注（非股票池主线）**：Wendy's / Wingstop 等盘中异动（CNBC **12:19**）；西班牙高铁事故伤亡续（**11:41**）；英国预算续（**11:39**）；以色列债券旁注（**12:14**）——不进主线。

### 2. 公司（与股票池求交）

#### 持仓命中
1. <span style="color:red">**【持仓】INTC**</span>（快照 401 股）· **Classiq（续）+ Intel×Oracle（续）+ 财报前瞻**：
   - **价量**：Yahoo chart 约 **$93.94（+0.21%）**（第二档约 +0.3% / $94.03：**涨幅略收窄、仍偏正**）。
   - **Classiq（续）**：GNews Futurum **12:24**「Can Classiq Make Intel the Cadence of Quantum…」为分析向续写；Haaretz/Globes 同日人物/交易叙事已在更早档覆盖。官方 definitive agreement 仍为 **10/26**；**官方金额未披露、无新监管批准/条款变更硬事实** → 标「续」，**不算 material_new**。
   - **Intel×Oracle（续）**：本窗 GNews `INTC_Oracle` **0**；Finnhub/Yahoo **11:59**「Robinhood misses…IBM, Intel, and Oracle object to tokenized plans」为代币化/交易基础设施旁注，**非**代工合作新硬事实。财报仍 **10/29 盘后**。**无新 EDGAR。**
2. <span style="color:red">**【持仓】SPCX**</span>（亦在选股；快照 1 股）· **Apollo / Fitch（续）+ 路易斯安那诉讼软稿（续）+ 价量偏弱**：
   - **价量**：Yahoo chart 约 **$144.78（-2.55%）**（第二档约 −2.4% / $144.99：**跌幅略扩**）。
   - **Apollo / Fitch（续）**：GNews **11:56**「SpaceX Falls 3% Despite Fitch Holding Rating After $40B GPU Lease…」为同题续发；本窗无新承诺函/评级变更硬事实。
   - **路易斯安那太空港 / PILOT 诉讼（续）**：本窗无新于第二档之后的硬诉讼进展稿；**无本窗新 EDGAR**；价量 alone + 软诉讼稿不够抬 material_new。
   - Yahoo/Finnhub 本窗旁注：Starship 成本/降价评论（**12:00**）、Starlink 替代叙事（**11:55**）、密西西比购房软稿（**11:58**）、Seeking Alpha 情绪稿（**12:16**）——串题软续。**无新 EDGAR。**
3. <span style="color:red">**【持仓】NOK**</span>（亦在关注；快照 11,010 股）· **除息已过 + LTTS/AI-RAN（续）**：
   - **价量**：Yahoo chart 约 **$9.11（+2.42%）**（第二档约 +2.2% / $9.09：**涨幅再扩**）。
   - 除息日 **10/27 已过**；LTTS 五年印度 R&D 仍为 **10/26** 口径。GNews/Yahoo/Finnhub **无**本窗新公司专稿硬事实。**无新 EDGAR 6-K。**
4. <span style="color:red">**【持仓】IBKR**</span>（快照 3.5761 股）· **本窗安静略强**：Yahoo chart 约 **$82.66（+0.5%）**（第二档约 +0.4%：**涨幅略扩**）。Yahoo/GNews/Finnhub 本窗 **0** 新公司硬专稿。**无新 EDGAR。**

#### 选股 / 关注命中（摘要）
5. **【选股】MU / AMD / AMAT / SNDK / NVDA** · 存储/设备续强：Yahoo MU **$971.87（+4.64%）**、AMAT **$414.16（+4.6%）**、SNDK **$1,379.30（+5.71%）**、AMD **$567.51（+1.29%）**、NVDA **$217.09（-0.39%）**。
6. **【选股】GEV** · 盘前/第一二档已报 Q3；Finnhub/Yahoo 本窗 Trench ~$9B 并购与订单评论（约 **11:47**）多为续/旁注；Yahoo 约 **$884.06（-1.23%）**；**EDGAR 本窗无新 GEV**。
7. **【选股】MSFT / GOOGL / AMZN / META / AAPL** · 今夜/本周财报前瞻续；Yahoo：GOOGL **$323.51（+0.91%）**、META **$613.26（-1.12%）**、MSFT **$527.58（-0.71%）**、AMZN **$252.82（-0.11%）**、AAPL **$345.72（-0.4%）**。
8. **【选股】TSLA** · Yahoo 约 **$400.95（-1.6%）**；SpaceX 合并叙事旁注续。
9. **【选股】JPM** · EDGAR 例行 **424B2 ×4**（本窗）；Yahoo 约 **$339.89（+1.22%）**；代币化交易反对旁注（约 **11:53**）。
10. **【选股】CRWV / NBIS** · Yahoo：CRWV **$60.15（+0.98%）**、NBIS **$171.61（+0.67%）**（neocloud 企稳旁注续）。
11. **【选股】XOM / CVX** · 油价抬升：Yahoo XOM **$183.40（+1.94%）**、CVX **$231.00（+1.21%）**。
12. **【关注】NOK** · 见持仓条。

#### SEC EDGAR（11:39–约 12:35 ET，67/67）
- JPM：424B2 ×4（Accepted 约 **11:41–12:18** ET，例行定价补充）。
- **持仓公司无新申报；无持仓侧 8-K / 6-K。**

### 3. 盘中突发提示
- 持仓侧：**INTC** 约 **+0.2%**——Classiq 分析续 + Oracle 旁注非代工新硬事实 → **续**；等 **10/29**。**SPCX** 约 **−2.6%**——Apollo/Fitch 续 + 诉讼软稿续 → **不抬 material_new**。**NOK** 约 **+2.4%**（除息后 / LTTS 续）。**IBKR** 约 +0.5%（安静）。本窗无持仓公司新 EDGAR；Finnhub 持仓窗命中为软旁注/续写。
- 宏观：指数偏平略回吐、油价续涨、**FOMC 声明约 14:00 ET 尚未公布**；**未达重大宏观异动**。
- **推送判定**：`material_new_holding_event=false`（Classiq/Apollo/LTTS/除息/Intel×Oracle/诉讼软稿均为续；价量 alone 不够）；`major_macro=false` → **`should_push_user=false`（静默）**。
- 降级说明：Gateway 断 → 持仓为 10/10 快照；Finnhub 本档**可用**（窗命中 13，多为选股/旁注）；**关注列表暂不可用**（峰哥关注 NOK）；Exa 未用；**OBS-038 同周期三次跑旗标**已写，未复用第一/二档正文当新发现。
- 下一档视例程（约下一小时盘中；留意 **14:00 ET FOMC**）。

---
来源：SEC EDGAR（submissions acceptance→ET）、Finnhub company-news（MacBook keychain；本窗 13 hits）、CNBC RSS、Fed press RSS、Yahoo 个股 RSS / chart、Google News RSS、WebSearch（FOMC / Classiq / SPCX）、federalreserve.gov FOMC 日历页。Exa 未用。只读，不下单，不含买卖建议。


## 盘中 · 2026-10-28 约 11:39 ET（23:39 HKT）· 定时 · 盘中新闻 · 第二档

模式：**盘中新闻 · 定时**（#134 · 部分降级；今日**第二档**盘中；slot=`second ~11:39 ET / 23:39 HKT 10/28`；**接第一档**；触发 UTC `2026-10-28T15:45:16Z`；**OBS-038 同周期二次跑旗标**）
时间窗（美东）：**2026-10-28 10:40 – 约 11:39 ET**（港时 22:40 – 约 23:39 HKT；接第一档终点 ≈ 10:40 ET）
行情状态：指数/油价/持仓以 Yahoo Finance chart 为准（取样约 **23:43 HKT / ~11:43 ET**）；盘前与第一档已报事项只写「续」；**不复用第一档新闻正文当本窗新发现**，本窗条目均重新拉源判定。

数据源状态：
- ✅ **MacBook 在线**（`6720f21c-…`）；✅ **Mac mini 在线**（`072d4fa3-…`）· 8787 HMAC **OK** 但 Gateway **disconnected**（`connected=false`、`positions=[]`、port 4001；23:40 HKT 再验）→ 持仓**沿用 2026-10-10 05:07 HKT 快照**（IBKR 3.5761、INTC 401、NOK 11,010、SPCX 1；快照后若有成交股数可能不准）；选股复用 GitHub main `stock_picks.json`（64）
- ✅ **Finnhub**：MacBook 钥匙串 `ibkr-engine.finnhub-api-key` 可读；本窗 company-news **30 调用 / 30×HTTP 200 / 0×429**；窗口命中 **0**（持仓四标的与抽样选股在 10:40–11:39 ET 无新 company-news 时间戳；晨间条目均早于本窗，已在第一档覆盖）；general 本窗 0 主线
- SEC EDGAR ✅：10:40 ET 起申报，**67/67 读取成功**，本窗 **10** 份（**JPM 424B2 ×10**；acceptance→ET；已排除 11:41 边界外 1 条；BRK.B 误映射 CIK 已剔除）；**持仓四标的 0**；无持仓侧 8-K / 6-K；SPCX 无 company_tickers CIK
- 公开 RSS ✅：CNBC Top/World 本窗约 4–5（西班牙高铁伤亡续、FEC 黑客旁注、Big Tech 盘后期权前瞻、英国预算、油价/伊朗旁注）；Economy 1 / Tech 0（Robinhood 10:50 已近窗沿）；Fed press_all **0**（声明通常约 **14:00 ET**，本档时尚早；Fed FOMC 发布页仍止于 **9/16**，**未出新声明**）
- 补充 ✅：Yahoo 个股 RSS、Google News RSS、Yahoo chart 报价；WebSearch（FOMC / Intel×Oracle / Classiq）；Exa **未强制**

股票池：去重 **67**（持仓 4 快照 + 选股 64 + 关注 NOK）。**关注列表暂不可用**（面板 follow=0；引擎峰哥关注 watch=NOK，Mac mini HMAC 可读）。

### 1. 宏观
1. **三大指数午盘偏平略强（相对第一档道指/标普抬升，纳指走平；仍非大幅波动）**：Yahoo chart 约 11:43 ET：道指 **$52,541.05（+0.31%）**、标普 **$7,739.88（+0.22%）**、纳指 **$26,478.42（+0.0%）**。相对第一档约 10:40（道 +0.15% / 标普 +0.09% / 纳 −0.09%）：道指与标普涨幅再扩、纳指由负转平。CNBC / GNews 主线仍为 **FOMC 倒计时**与 Big Tech 今夜盘后。**幅度温和，不作重大宏观异动。**
2. **油价续强（相对第一档再抬）**：Yahoo futures 约：WTI **$102.80（+2.9%）**、Brent **$111.98（+2.35%）**（第一档约 +2.5% / +2.2%：涨幅再扩）。CNBC World **11:08**「Oil prices rise as U.S. reportedly tells Gulf countries to prepare for Iran strikes…」——相对盘前/第一档「油价反弹 / 供应偏紧」为续。**非突发系统性冲击。**
3. **利率 / Fed（FOMC day1 · 声明未出）**：两日会 **10/27–10/28**；**声明通常约 14:00 ET**，Fed press_all 本窗 **0**；federalreserve.gov FOMC 发布页仍止于 **9/16**（Last Update: September 16, 2026）→ **尚未公布** → **仅作日程预告，不算 major_macro**。CNBC live（约 **11:22 ET** 更新）「No hike expected…」；GNews FOMC **11:09–11:29** 预览续；Yahoo ^TNX 约 **$5.02（+0.62%）**；VIX 约 **$17.22（-1.71%）**。
4. **AI / 芯片情绪续**：存储/设备续强（Yahoo MU **$972.26（+4.68%）**、AMAT **$413.56（+4.45%）**、SNDK **$1,383.72（+6.05%）**、AMD **$566.83（+1.17%）**）；NVDA 约平 **$217.71（-0.11%）**。Big Tech **今夜盘后**（MSFT/GOOGL 等）临近——CNBC **11:12** 期权前瞻。
5. **旁注（非股票池主线）**：西班牙高铁事故伤亡（CNBC **11:40** 边界）；FEC 竞选财务系统遭黑客旁注（**11:09**）；英国预算（**11:39**）；Robinhood 加密拖累（约 **10:50**，近窗沿）——不进主线。

### 2. 公司（与股票池求交）

#### 持仓命中
1. <span style="color:red">**【持仓】INTC**</span>（快照 401 股）· **Classiq（续）+ Intel×Oracle 软稿（续，官方 10/27）+ 财报前瞻**：
   - **价量**：Yahoo chart 约 **$94.03（+0.31%）**（第一档约 −0.7% / $93.06：**由负转正、回升**）。
   - **Classiq（续）**：GNews / Yahoo 本窗无新于第一档之后的硬时间戳专稿；晨间 Globes/Haaretz/Yahoo 分析向已在第一档覆盖。官方 definitive agreement 仍为 **10/26**；**官方金额未披露、无新监管批准/条款变更硬事实** → 标「续」，**不算 material_new**。
   - **Intel×Oracle（续）**：官方 BusinessWire / Intel IR / Oracle 稿日期为 **10/27**（OCI X14 / Diamond Rapids 前瞻协作，无金额、无本窗 8-K）；GNews **11:21** IT Voice 等为同题转载 → **续**，**不抬 material_new**。财报仍 **10/29 盘后**。**无新 EDGAR。**
2. <span style="color:red">**【持仓】SPCX**</span>（亦在选股；快照 1 股）· **Apollo / Fitch（续）+ 路易斯安那诉讼软稿（续）+ 价量跌幅收窄**：
   - **价量**：Yahoo chart 约 **$144.99（-2.42%）**（第一档约 −3.2% / $143.77：**跌幅收窄**）。
   - **Apollo / Fitch（续）**：Finnhub/Yahoo 最新 Fitch 口径仍落在第一档窗内（约 **10:04**）；本窗无新承诺函/评级变更硬事实。
   - **路易斯安那太空港 / PILOT 诉讼（续）**：GNews / StreetInsider 约 **11:24** 等为同题续发；**无本窗新 EDGAR**；价量 alone + 软诉讼稿不够抬 material_new。
   - Yahoo 本窗旁注：Anthropic/neocloud/印度美股热（约 **10:54–11:35**）——串题续。**无新 EDGAR。**
3. <span style="color:red">**【持仓】NOK**</span>（亦在关注；快照 11,010 股）· **除息已过 + LTTS/AI-RAN（续）**：
   - **价量**：Yahoo chart 约 **$9.09（+2.19%）**（第一档约 +0.8% / $8.96：**涨幅再扩**）。
   - 除息日 **10/27 已过**；LTTS 五年印度 R&D 仍为 **10/26** 口径。GNews `NOK` 本窗多为挪威克朗「NOK」噪声或无关主体；Yahoo/Finnhub **无**本窗新公司专稿硬事实。**无新 EDGAR 6-K。**
4. <span style="color:red">**【持仓】IBKR**</span>（快照 3.5761 股）· **本窗安静略强**：Yahoo chart 约 **$82.54（+0.35%）**（第一档约 −0.6%：**由负转正**）。Yahoo/GNews/Finnhub 本窗 **0** 新公司硬专稿（晨间 Robinhood 对比稿在窗前）。**无新 EDGAR。**

#### 选股 / 关注命中（摘要）
5. **【选股】MU / AMD / AMAT / SNDK / NVDA** · 存储/设备续强：Yahoo MU **$972.26（+4.68%）**、AMAT **$413.56（+4.45%）**、SNDK **$1,383.72（+6.05%）**、AMD **$566.83（+1.17%）**、NVDA **$217.71（-0.11%）**。
6. **【选股】GEV** · 盘前/第一档已报 Q3；本窗 Finnhub 晨间 Trench ~$9B 收购评论多在窗前；Yahoo 约 **$879.35（-1.76%）**；**EDGAR 本窗无新 GEV**。
7. **【选股】MSFT / GOOGL / AMZN / META / AAPL** · 今夜/本周财报前瞻续；Yahoo：GOOGL **$323.82（+1.01%）**、META **$613.68（-1.05%）**、MSFT **$527.76（-0.67%）**、AMZN **$252.57（-0.21%）**、AAPL **$345.34（-0.51%）**。
8. **【选股】TSLA** · Yahoo 约 **$401.72（-1.41%）**；SpaceX 合并叙事旁注续。
9. **【选股】JPM** · EDGAR 例行 **424B2 ×10**（本窗）；Yahoo 约 **$339.46（+1.09%）**。
10. **【选股】CRWV / NBIS** · Yahoo：CRWV **$60.50（+1.56%）**、NBIS **$172.62（+1.26%）**（neocloud 企稳旁注续）。
11. **【选股】XOM / CVX** · 油价抬升：Yahoo XOM **$182.88（+1.65%）**、CVX **$230.96（+1.2%）**。
12. **【关注】NOK** · 见持仓条。

#### SEC EDGAR（10:40–约 11:39 ET，67/67）
- JPM：424B2 ×10（Accepted 约 **10:40–11:28** ET，例行定价补充；已排除 **11:41** 边界外 1 条）。
- **持仓公司无新申报；无持仓侧 8-K / 6-K。**

### 3. 盘中突发提示
- 持仓侧：**INTC** 约 **+0.3%**——Classiq 续 + Intel×Oracle 为 **10/27** 官方稿转载 → **续**；等 **10/29**。**SPCX** 约 **−2.4%**（跌幅较第一档收窄）——Apollo/Fitch 续 + 诉讼软稿续 → **不抬 material_new**。**NOK** 约 **+2.2%**（除息后 / LTTS 续）。**IBKR** 约 +0.4%（安静）。本窗无持仓公司新 EDGAR；Finnhub 本窗 company-news **0**。
- 宏观：指数偏平略强、油价续涨、**FOMC 声明约 14:00 ET 尚未公布**；**未达重大宏观异动**。
- **推送判定**：`material_new_holding_event=false`（Classiq/Apollo/LTTS/除息/Intel×Oracle/诉讼软稿均为续；价量 alone 不够）；`major_macro=false` → **`should_push_user=false`（静默）**。
- 降级说明：Gateway 断 → 持仓为 10/10 快照；Finnhub 本档**可用**但本窗命中 0；**关注列表暂不可用**（峰哥关注 NOK）；Exa 未用；**OBS-038 同周期二次跑旗标**已写，未复用第一档正文当新发现。
- 下一档视例程（约下一小时盘中；留意 **14:00 ET FOMC**）。

---
来源：SEC EDGAR（submissions acceptance→ET）、Finnhub company-news（MacBook keychain；本窗 0 hits）、CNBC RSS、Fed press RSS、Yahoo 个股 RSS / chart、Google News RSS、WebSearch（FOMC / Intel×Oracle / Classiq）、federalreserve.gov FOMC 发布页。Exa 未用。只读，不下单，不含买卖建议。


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
