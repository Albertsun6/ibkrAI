# 盘中新闻 · 2026-10-21（#134 · 模式：盘中定时 · 部分降级）

接盘前指针：`premarket_news_window_et` ≈ 2026-10-20T15:40 / 2026-10-21T09:32；报告 `reports/2026-10-21/premarket-news.md`（commit `34d0b66`）；本节为今日**第一档**。

## 盘中 · 2026-10-21 约 10:42 ET（22:42 HKT）· 定时 · 盘中新闻 · 第一档

模式：**盘中新闻 · 定时**（#134 · 部分降级；slot=`first ~10:42 ET / 22:42 HKT 10/21`）
时间窗（美东）：**2026-10-21 09:32 – 约 10:42 ET**（港时 21:32 – 22:42 HKT；接盘前新闻终点）
触发：`2026-10-21T14:42:20.816Z`
行情状态：本报告**不取价**；涨跌幅只引用新闻稿原文。

数据源状态：
- ❌ **MacBook 离线**（ListMachines connected=false）；✅ **Mac mini 在线** · 8787 HMAC **OK** 但 Gateway **disconnected**（`connectivity_state=disconnected`，`positions=[]`）→ 持仓**沿用 2026-10-10 05:07 HKT 快照**（IBKR 3.5761、INTC 401、NOK 11,010、SPCX 1）
- ❌ **Finnhub**：钥匙串只在 MacBook，本档无法取钥 → 降级为 EDGAR + 公开源
- SEC EDGAR ✅：09:32 ET 起，**67/67 读取成功**，本窗 **6** 份（JPM 424B2 ×4、AEP Form 4 ×2；**无 8-K / 无 Form 144**；持仓四标的 **0**）
- 公开 RSS ✅：CNBC Top 6 / Markets 1 / Tech 2 / Economy 0；Fed press_all **0**
- 补充 ✅：Yahoo 个股 RSS（持仓+34 只焦点选股）、Google News、WebFetch（IBKR 新闻稿原文）、WebSearch（Reuters / CNBC / WSJ / Bloomberg 开盘口径）

股票池：去重 **67**（持仓 4 快照 + 选股 64 + 关注种子 NOK）。**关注列表暂不可用**（面板 follow=0；引擎 watch=NOK）。

### 1. 宏观
1. **开盘：SpaceX 财报带动 AI 交易回暖**：Reuters 开盘口径道 **+157（+0.30%）至 52,652.85**、标普 **+0.31% 至 7,736.43**、纳 **+0.67% 至 26,601.73**。CNBC 直播约 **10:19 ET** 口径收窄：纳 **+0.4%**、标普约**平**、道 **−26 点（−0.1%）**；AMD、NVDA 各约 +2%，SMH 约 +1%+。Bloomberg 记芯片指数约 **+1.4%**。只记来源数字，不调和。
2. **风险提示类**：WSJ 约 10:08 记法国借贷成本升至 **24 年高位**；Ken Griffin 称 AI 行情中「almost certainly bubbles」；Bloomberg 记 BlackRock Fink 提数据中心建设放缓的通胀风险；CNBC 约 09:44 neocloud 商业模式质疑（Nebius 回应算力价格上涨）。
3. **原油 / 地缘**：Yahoo 盘前口径 Brent 约 **$109**、WTI 约 **$98**；EIA 原油库存降幅超预期题头（约 10:36）。CNBC 约 10:30 俄乌和谈（Witkoff 奥斯陆言论）。Fed press_all 本窗 **0**（10/28 前静默期）。
4. **日历**：TSLA、META **今日盘后**财报；NOK 明日 10/22 约 08:00 芬兰时间（≈13:00 HKT）三季报；SPCX 约 13 亿股 10/22 解禁（盘前档已报）；美国中期选举 11/3（Alpine Macro 题头）。

### 2. 公司（与股票池求交）

#### 持仓命中
1. <span style="color:red">**【持仓】IBKR**</span>（快照 3.5761 股）· **新：公司发布「IBKR Autonomous Trading」**（Business Wire **10:00 ET**）：合资格客户可授权已连接的 AI 平台，在独立的「AI Partition」子账户内按客户自定规则监控 75,000+ 股票/期权/ETF 并**无需逐笔确认**提交订单；资金从主账户划入，上线初期有资金和资格限制。原有 AI Integration（MCP 接 ChatGPT/Claude/Grok 等，生成指令后人工审核提交）保留。**无新 EDGAR**。
2. <span style="color:red">**【持仓】INTC**</span>（快照 401 股）· **新：目标价下调**：TD Cowen 目标价 **$115 → $95**（AD HOC NEWS 约 10:26）；Susquehanna 芯片财报前瞻调高 AMD/QCOM、**下调 INTC/COHR**（Stocktwits 约 10:30）。Musk 在 SpaceX 电话会谈 Terafab（SpaceX/Tesla/Intel 合作芯片项目）目标，媒体口径分化：Yahoo 约 09:39「Intel Stock Rises」、Barron's 约 10:05「Intel Stock Is Under Pressure」。财报 10/29 盘后。**无新 EDGAR**。
3. <span style="color:red">**【持仓】NOK**</span>（亦在关注种子；快照 11,010 股）· **静、等明日财报**：BofA 维持 €16 目标价（AD HOC NEWS 约 09:46）；NVIDIA GTC Berlin AI-RAN 题头（约 10:04）。**无新 6-K**。
4. <span style="color:red">**【持仓】SPCX**</span>（亦在选股；快照 1 股）· **续（财报后首个交易日大涨）**：CNBC 约 10:19 记约 **+11%**、CNBC Top 约 10:21「jumps 8%」、Forbes 约 10:35「Surges 10%」、Yahoo 约 10:14「best day in 2 months」。JPMorgan 称股价「will triple」（CNBC Markets 约 09:52；目标价 $500 盘前档已报）。Musk 确认 SpaceX/Tesla 已设特别委员会讨论合并（NYT 约 09:53）。**EDGAR 本窗无** SPCX 新申报（8-K 业绩盘前档已报）。

#### 选股 / 关注命中（摘要）
5. **【选股】TSLA / META** · 今日盘后财报；TSLA 随合并题材盘中约 +2%（CNBC 10:19），Optimus/Robotaxi 前瞻；META CapEx 前瞻（多篇 Yahoo 约 09:33–10:33）。
6. **【选股】NFLX** · 财报后约 **−5%+**（Yahoo 约 10:05）；广告收入预期下调约 10%；DB 称「buy the dip」、另有券商下调（Yahoo 约 09:43）。
7. **【选股】NVDA / AMD / CRWV / NBIS / DELL** · NVDA 约 +2%，GTC Berlin 发布模块化 AI 工厂；AMD 约 +2%，Susquehanna 调高目标；CRWV/NBIS neocloud 商业模式争论续。
8. **【选股】JPM** · EDGAR 仅例行 **424B2 ×4**；CNBC 约 09:30 三大投行 AI 行情股票交易收入题头。
9. **【选股】AEP** · EDGAR **Form 4 ×2**（内部人持股变动申报，例行）。
10. **【关注】NOK** · 见持仓条。

#### SEC EDGAR（09:32 ET 起，67/67）
- JPM：424B2 ×4（09:39–10:28 ET），例行。
- AEP：Form 4 ×2（09:42、09:48 ET）。
- **持仓公司无新申报；无 8-K、无 Form 144。**

### 3. 盘中突发提示
- 持仓侧：**IBKR** 发布 AI 自主交易新功能（公司新闻稿）；**INTC** 遭 TD Cowen（$115→$95）、Susquehanna 下调目标价；**SPCX** 财报后首日约 +8%～+11%（各源口径）；**NOK** 明日财报前平静。
- 宏观：AI/芯片带动纳指走强，道指开盘小涨后约 10:19 转小跌；法债收益率 24 年高、Griffin 泡沫警告；TSLA/META 盘后。
- 降级说明：MacBook 离线 → 持仓为 10/10 快照、Finnhub 不可用；Mac mini Gateway 断；**关注列表暂不可用**（种子 NOK）。
- 区间可手动重跑。

---
来源：SEC EDGAR、CNBC RSS、Fed press RSS、Yahoo 个股 RSS、Google News RSS、Business Wire（经 Yahoo）、Reuters/CNBC/WSJ/Bloomberg（经 WebSearch）。Finnhub 本档不可用。只读，不下单，不含买卖建议。
