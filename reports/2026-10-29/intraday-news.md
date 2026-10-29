# 盘中新闻 · 2026-10-29（#134 · 模式：盘中定时 · 部分降级）

接昨日末档指针：`intraday_news_window_et` ≈ 2026-10-28T14:36 / 2026-10-28T15:43；报告 `reports/2026-10-28/intraday-news.md`（commit `1ca90de`；state `8a41a31`）。**今日无盘前档**（10/29 premarket 未跑）→ 本档为今日**第一档**盘中新闻（新建文件；窗含隔夜+开盘）。


## 盘中 · 2026-10-29 约 09:40 ET（21:40 HKT）· 定时 · 盘中新闻 · 第一档

模式：**盘中新闻 · 定时**（#134 · 部分降级；今日**第一档**盘中；slot=`first ~09:40 ET / 21:40 HKT`；**接昨日第六/末档**；触发 UTC `2026-10-29T13:34:49Z`；今日首跑，**OBS-038 同周期旗标不适用**；OBS-036：目标约 09:34 ET / 21:34 HKT，本档取样约 09:40 ET / 21:40 HKT，**略晚约 6 分钟**，只记录不改 cron）
时间窗（美东）：**2026-10-28 15:43 – 约 2026-10-29 09:40 ET**（港时 03:43 – 约 21:40 HKT 10/29；接昨日第六/末档终点 ≈ 15:43 ET；含隔夜盘后财报 + 今早开盘）
行情状态：指数/油价/持仓以 Yahoo Finance chart 为准（取样约 **21:38 HKT / ~09:38 ET**）；昨日第五/六档已报 FOMC/Warsh 只写「续」；**不复用昨日正文当本窗新发现**，本窗条目均重新拉源判定。

数据源状态：
- ❌ **MacBook 离线**（`6720f21c-…` ListMachines `connected=false`）→ **Finnhub 不可用**（钥匙串仅在 MacBook；本窗 calls=0）
- ✅ **Mac mini 在线**（`072d4fa3-…`）· Gateway **disconnected**（`connected=false`、`positions=[]`、port 4001；本档 ~21:41 HKT HMAC `/assistant/v1/positions`+`/status` 再验）→ 持仓**沿用 2026-10-10 05:07 HKT 快照**（IBKR 3.5761、INTC 401、NOK 11,010、SPCX 1；快照后若有成交股数可能不准）
- 选股：复用 GitHub main / 引擎 `stock_picks.json` **64**（Mac mini 现场 `stock_picks` 主表截断为 **35** 且 `generated_at=2026-10-04` 周末 provisional——**OBS：引擎选股名单偏旧/截断**，本档仍按既有口径用 64，记给 Eve；未在本档修选股）
- ❌ **Finnhub**：MacBook 离线 → keychain 不可读；本窗 **0 调用 / window_hits=0**；已改走 EDGAR + 公开 RSS/Yahoo/GNews/WebSearch
- SEC EDGAR ✅：15:43 ET（10/28）起申报，**67/67 读取成功**，本窗 **62** 份（acceptance→ET）；持仓四标的 **0**；非例行含 GOOGL 8-K/10-Q、MSFT 8-K/10-Q、CAT/LLY/MRK/XEL/AES 8-K、KGC/AEM 6-K 等（见下）
- 公开 RSS ✅：CNBC Top / Tech / Markets / Economy（含 GDP、Alphabet、ECB、油价）；**Fed press_all 0**、**press_monetary 0**（昨日声明/发布会已报，本窗无新 Fed RSS）
- 补充 ✅：Yahoo 个股 RSS、Google News RSS、Yahoo chart 报价；WebSearch（Nokia IR / IBKR IR / NVDA×SPCX 13F 核验）；Exa **未强制**
- 关注：HMAC `/assistant/v1/watchlist` → follow=0、watch=NOK → **关注列表暂不可用**（面板 follow=0；引擎峰哥关注 watch=NOK）

股票池：去重 **67**（持仓 4 快照 + 选股 64 + 关注 NOK）。

### 1. 宏观
1. **【重大】美国 Q3 GDP 好于预期 +3.4%，同时 9 月通胀加快（约 09:08 ET）→ `major_macro=true`**：CNBC Economy / Top **09:08 ET**「Third-quarter U.S. GDP increases a better-than-expected 3.4% as September inflation accelerates」。这是 FOMC（10/28）维持 3.75%–4.00% 并强调「accumulation of more information」之后的**首批硬数据落地**。昨日 Warsh 发布会已预告「Q3 GDP 或 >3%」——增速本身接近预告、**标「部分预告」**；**本窗抬升依据是 BEA 正式读数 +「通胀加快」同题硬事实**，非指数波动。
2. **开盘：Alphabet 盘后大跌拖累纳指（市场主驱动，公司财报≠独立 major_macro 再抬一次）**：Yahoo chart 约 09:38 ET：道指 **$52,247.12（−0.43%）**、标普 **$7,698.67（−0.59%）**、纳指 **$26,072.36（−1.8%）**。CNBC：Alphabet 盘后 miss / 搜索承压 / 2026 capex 不加、GOOGL 盘前约 −11%、开盘约 **−13.6%**（Yahoo **$280.86**）；「AI build-out hits snag as Google and Microsoft put off raising capex forecasts」。**重大宏观旗标以 GDP/通胀硬数据为准；Alphabet 记入开盘驱动与选股条。**
3. **FOMC / Warsh（续）**：利率维持 3.75%–4.00%（10–2）与会议日程改革（2027 起战略会不投票等）均为昨日第五/六档已报 → **续**，不重复抬升。CNBC 分析 Warsh「keeping options open」（约 08:38）为评论续。
4. **油价回落（续/外交缓和叙事）**：Yahoo futures 约：WTI **$100.48（−2.24%）**、Brent **$109.59（−1.84%）**。CNBC / Reuters / OilPrice：伊朗和谈希望升温、供应担忧缓和——相对昨日「油价偏强」为方向反转但仍属地缘叙事续写，**非独立突发系统性冲击（已被 GDP 覆盖 major_macro）**。
5. **利率 / 波动**：Yahoo ^TNX 约 **$4.991（−1.07%）**；VIX 约 **$16.95（+0.24%）**。长端回落、波动略抬。
6. **ECB（旁注）**：CNBC **09:30** 欧央行维持 2.5%；拉加德卸任人选讨论——非美股主线。
7. **AI / 芯片开盘偏弱**：Yahoo：NVDA **$213.00（−1.11%）**、AMD **$568.13（−1.78%）**、MU **$952.45（−3.13%）**、AMAT **$411.95（−0.97%）**、SNDK **$1,353.11（−3.68%）**、CRWV **$60.36（−5.58%）**、NBIS **$170.48（−6.51%）**——随 Alphabet/MSFT capex 叙事与三星利润 miss 外溢。

### 2. 公司（与股票池求交）

#### 持仓命中
1. <span style="color:red">**【持仓】INTC**</span>（快照 401 股）· **Classiq（续）+ Intel×Oracle（续）+ 今夜盘后财报前瞻**：
   - **价量**：Yahoo chart 约 **$92.25（−3.44%）**（昨日末档约 +1.6% / $95.25：**翻绿走弱**，随芯片开盘）。
   - **Classiq（续）**：Yahoo **08:17** / GNews TipRanks **05:27** 等仍复述 **$2.3B** 收购收购收购收购；官方 definitive agreement 仍为 **10/26**；**无本窗新监管/IR 金额条款硬事实** → 标「续」，**不算 material_new**。
   - **Intel×Oracle（续）**：GNews/Yahoo 软稿续（云芯片/代工叙事）；**非**新合作条款。
   - 财报仍 **10/29 盘后（tonight AH）**。**无新 EDGAR。** Finnhub 不可用。
2. <span style="color:red">**【持仓】SPCX**</span>（亦在选股；快照 1 股）· **Apollo / Fitch（续）+ 价量续弱 + NVDA 持股软稿（非新披露）**：
   - **价量**：Yahoo chart 约 **$141.65（−2.47%）**（昨日末档约 −1.9% / $145.72：**跌幅再扩、仍负**）。
   - **Apollo / Fitch（续）**：GNews `SPCX_Apollo` **0**；无新承诺函/评级变更。
   - Yahoo/Motley Fool **09:30**「Nvidia Just Disclosed an $18 Billion Stake in SpaceX」——经核验为 **2026-08-14 13F**（当时约 $21B）市值复述，**非本窗新 13F/监管披露** → 软续。Alphabet 财报「How SpaceX Hurt Alphabet’s Q3」串题软稿。**无本窗新 EDGAR。** 价量 alone + 软稿不够抬 material_new。
3. <span style="color:red">**【持仓】NOK**</span>（亦在关注；快照 11,010 股）· **除息已过 + LTTS/AI-RAN（续）+ 旧 Microsoft 合作被闪讯误报**：
   - **价量**：Yahoo chart 约 **$9.11（−1.41%）**（昨日末档约 +3.7%：**翻绿**）。
   - 除息 **10/27 已过**；LTTS / NVIDIA AI-RAN 仍为既有口径。
   - GMT EIGHT 等闪讯称「扩大与 Microsoft 合作、盘前约 +5%」——经查 Nokia 官方为 **2026-09-17** Data Suite × Microsoft Fabric 稿，**非今日新公告**；今日价量亦为负 → **不采信为新硬事实**。**无新 EDGAR 6-K。**
4. <span style="color:red">**【持仓】IBKR**</span>（快照 3.5761 股）· **Autonomous Trading 产品稿（续，非今日首发）**：
   - **价量**：Yahoo chart 约 **$83.36（−0.22%）**。
   - Yahoo **05:11 / 06:15**「IBKR Autonomous Trading」分析稿——官方首发为 **2026-10-21** BusinessWire / IBKR media，**非本窗新 IR** → 标「续」。**无新 EDGAR。**

#### 选股 / 关注命中（摘要）
5. **【选股】GOOGL** · **盘后 8-K/10-Q + 开盘大跌**：EDGAR GOOGL **8-K（2.02）** 约 **10-28 16:01**、**10-Q** 约 **10-28 20:29**；Yahoo 约 **$280.86（−13.55%）**。搜索承压 / capex 不加为开盘主线。
6. **【选股】MSFT** · 盘后 beat 但 capex 展望克制：EDGAR MSFT **8-K×2 + 10-Q**（约 10-28 16:04–16:11）；Yahoo 约 **$530.32（−0.13%）**。CNBC：分析师偏正、与 Alphabet 分化。
7. **【选股】AMZN / META / AAPL** · Yahoo：AMZN **$241.43（−5.17%）**（今夜盘后临近）、META **$619.54（+1.15%）**、AAPL **$349.81（+1.74%）**。
8. **【选股】CAT** · EDGAR **8-K 2.02** 约 **10-29 06:33**；营收不及预期 / 展望失望 → 开盘大跌（Yahoo/GNews 约 −9%–−12% 标题）。
9. **【选股】LLY / MRK** · EDGAR 8-K 2.02（约 07:03 / 06:43）；LLY 大超预期并上调展望（CNBC）。
10. **【选股】MU / AMD / NVDA / SNDK / CRWV / NBIS** · 见宏观 AI/芯片条；随 Alphabet/capex 叙事偏弱。
11. **【选股】GEV** · Yahoo 约 **$891.0（+1.41%）**；GNews/Yahoo 有 Trench Group ~$9bn 收购叙事（约 04:56）——选股侧摘要，未当持仓事件。
12. **【选股】JPM** · EDGAR 例行 **424B2 ×24 + 424B3 ×12 + FWP ×4**（本窗大宗）；Yahoo 约 **$344.66（+1.52%）**。
13. **【选股】XOM / CVX** · 油价回落中仍偏正：Yahoo XOM **$183.37（+0.72%）**、CVX **$231.93（+1.15%）**。
14. **【关注】NOK** · 见持仓条。

#### SEC EDGAR（10/28 15:43 – 约 10/29 09:40 ET，67/67）
- JPM：424B2 ×24、424B3 ×12、FWP ×4（例行定价补充，大宗）。
- GOOGL：8-K 2.02（约 16:01）+ 10-Q（约 20:29）。
- MSFT：8-K 2.02/8.01 + 10-Q + PX14A6G（约 16:04–17:12）。
- CAT / LLY / MRK / XEL / AES：8-K（财报或事项）。
- KGC ×3 / AEM：6-K；META 4 / 424B5；NBIS/NEM Form 4。
- **持仓公司无新申报；无持仓侧 8-K / 6-K。**

### 3. 盘中突发提示
- 持仓侧：INTC 约 **−3.4%**——Classiq/Oracle **续** + 今夜 AH 财报 → **不抬 material_new**。SPCX 约 **−2.5%**——Apollo **续** + NVDA 13F 复述软稿 → **不抬**。NOK 约 **−1.4%**——除息/LTTS **续**；Microsoft 闪讯为 9/17 旧稿 → **不抬**。IBKR 安静（Autonomous Trading 10/21 续）。本窗无持仓新 EDGAR；Finnhub 不可用。
- 宏观：**Q3 GDP +3.4%（好于预期）+ 9 月通胀加快**（约 09:08 ET）→ **`major_macro=true`**。FOMC/Warsh **续**。Alphabet 开盘大跌为市场驱动（已写入宏观/选股，不二次抬旗）。油价回落为外交缓和续写。
- **推送判定**：`material_new_holding_event=false`（Classiq/Apollo/LTTS/除息/Intel×Oracle/IBKR AT/NVDA×SPCX 13F 复述均为续；价量 alone 不够）；`major_macro=true`（GDP+通胀硬数据）→ **`should_push_user=true`**。
- 降级说明：Gateway 断 → 持仓为 10/10 快照；**MacBook 离线 → Finnhub 0**；**关注列表暂不可用**（峰哥关注 NOK）；引擎现场选股主表 35 vs 口径 64（OBS 记 Eve，未修）；Exa 未用；今日无盘前档；OBS-036 相对 09:34 目标略晚约 6 分钟（只记录）。

---
来源：SEC EDGAR（submissions acceptance→ET）、CNBC RSS、Fed press RSS / press_monetary（本窗 0）、Yahoo 个股 RSS / chart、Google News RSS、WebSearch（Nokia.com 2026-09-17 Microsoft Fabric；IBKR 2026-10-21 Autonomous Trading；NVDA SpaceX 13F 2026-08-14）。Finnhub 本窗不可用（MacBook 离线）。Exa 未用。只读，不下单，不含买卖建议。
