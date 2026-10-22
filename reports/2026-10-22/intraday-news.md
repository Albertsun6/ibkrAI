# 盘中新闻 · 2026-10-22（#134 · 模式：盘中定时 · 部分降级）

接盘前指针：`premarket_news_window_et` ≈ 2026-10-21T15:38 / 2026-10-22T09:32；报告 `reports/2026-10-22/premarket-news.md`（commit `3001e85`；state `31776bf`）；本档为今日**首档**盘中新闻。

## 盘中 · 2026-10-22 约 10:43 ET（22:43 HKT）· 定时 · 盘中新闻 · 第一档

模式：**盘中新闻 · 定时**（#134 · 部分降级；今日首档盘中；slot=`first ~10:43 ET / 22:43 HKT 10/22`）
时间窗（美东）：**2026-10-22 09:32 – 约 10:43 ET**（港时 21:32 – 22:43 HKT 10/22；接今晚盘前 `premarket_news` 终点 ≈ 09:32 ET）
触发：`2026-10-22T14:43:21.175Z`
行情状态：本报告**不取价**；涨跌幅只引用新闻稿原文。

数据源状态：
- ❌ **MacBook 离线**（`6720f21c-…` ListMachines connected=false）；✅ **Mac mini 在线**（`072d4fa3-…`）· 8787 HMAC **OK** 但 Gateway **disconnected**（`connected=false`、`positions=[]`）→ 持仓**沿用 2026-10-10 05:07 HKT 快照**（IBKR 3.5761、INTC 401、NOK 11,010、SPCX 1）；选股复用盘前种子（`universe.json` / `stock_picks.json`）
- ❌ **Finnhub**：钥匙串只在 MacBook，本档**无法取钥** → 降级，正文以 CNBC/Yahoo/GNews/EDGAR/WebFetch/WebSearch 为主
- SEC EDGAR ✅：09:32 ET 起申报，**67/67 读取成功**，本窗 **3** 份（**JPM 424B2 ×2**：09:48 / 10:28 ET；**DELL Form 144 ×1**：10:10 ET）；**无 8-K / 6-K**；持仓四标的 **0**（盘前已报 NOK/TSM/NBIS 6-K、META/TSLA/PCG 8-K、DELL 8-K 5.02 **不复述**）
- 公开 RSS ✅：CNBC Top 11 / Markets 2 / Economy 1 / Tech 0；Fed press_all **0**
- 补充 ✅：Yahoo 个股 RSS（持仓 + 34 只焦点选股）、Google News（SPCX/NOK/INTC/油价/大盘）、WebFetch 核对 CNBC 直播页（更新于 **10:30 ET**）、WebSearch（StreetInsider / Investing.com / TradingKey / Reuters / Kauppalehti / Nokia 财报 PDF）

股票池：去重 **67**（持仓 4 快照 + 选股 64 种子 + 关注 NOK）。**关注列表暂不可用**（面板 follow=0；引擎峰哥关注 watch=NOK，Mac mini HMAC 实时读到）。

### 1. 宏观
1. **指数开盘走低、科技领跌（新，重大）**：CNBC 开盘段：道指 **−218 点（−0.4%）**、标普 **−0.9%**、纳指 **−1.5%**；更新于 **10:30 ET**：纳指 **−2.1%**、标普 **−1.3%**、道指 **−279 点（−0.5%）**，标题「AI 支出担忧 + 油价跳涨，纳指大跌」（[CNBC 直播](https://www.cnbc.com/2026/10/21/stock-market-today-live-updates.html)）。Wells Fargo 交易台称 Jensen Huang 对 CNBC 说「neocloud 需求爆表但资本稀缺」引发信用端风险偏好担忧；JPM 交易台称隔夜 META 盘前转跌 + 美中期选举后伊朗军事风险传闻使周三涨势「反转」。
2. **原油跳涨（新，重大）**：《纽约时报》援引消息人士称美以计划在下月美国中期选举后再次打击伊朗；Trump 周三晚称美方「没有与德黑兰谈判」、「很快会有事发生」。CNBC 10:30：**Brent +3% 至 $112.45 以上**、**WTI +2% 至 $99.95 以上**；FXEmpire 10:23「WTI 测试 $100」。
3. **美债避险（新）**：CNBC 10:30：10 年期收益率 **下行逾 9bp 至 5.048%**，2 年期 **−9bp 至 4.733%**。
4. **数据（续）**：首申 **19.4 万**（降 6 千，低于共识 20 万），续申升 2.5 万至 173 万（劳工部，盘前档已报首申）。
5. **财报/板块（新）**：P&G 一财季超预期并上调营收指引（约 +3%）；Lockheed 超预期并上调全年指引（+3%）；American Airlines 下调全年指引（燃油）；Comcast 超预期；CME 获 JPM 上调至增持（+3%）。法国 10 年 OAT 约 5.05%（24 年高位续）；亚洲科技重挫（Kospi −3.5%、恒指 −3%、CSI 300 进入熊市）。Fed press_all 本窗 **0**（10/28 议息前静默）。

### 2. 公司（与股票池求交）

#### 持仓命中
1. <span style="color:red">**【持仓】IBKR**</span>（快照 3.5761 股）· **静（续）**：本窗 Yahoo / GNews **0** 条新稿；**无新 EDGAR**。（WebSearch 汇总称 10/21 收约 $85.33、+2.9%，Autonomous Trading 10/21 已报，属窗前。）
2. <span style="color:red">**【持仓】INTC**</span>（快照 401 股）· **随芯片大跌（新价量）**：StreetInsider 09:52 / Investing.com：早盘约 **−5.4% 至 $87.96**；TradingKey 约 10:15 ET 写 **−5.06%**；Moomoo「芯片普跌、INTC 跌超 5%」。驱动归因：TSLA 将 2026 capex 降至约 $200 亿、META 发无投票权股融资引发 AI 开支疑虑 + Susquehanna 目标价 $115→$105（Neutral；10/21 首档已报，续）。Investing.com 10:16 期权隐含 **10/29 财报**波动约 ±8.3%（注：StreetInsider/Investing 另一稿写「今日盘后财报」，与 10/29 口径冲突，以公司日程 10/29 为准待核）。**无新 EDGAR / 无 8-K**。
3. <span style="color:red">**【持仓】NOK**</span>（亦在关注；快照 11,010 股）· **财报后开盘续跌（新价量）**：StreetInsider 10:42「尽管业绩超预期，因现金流担忧股价下跌」；Investing.com 电话会文字稿页面标 NOK **约 −9.6%**（盘前 $8.53/−7.78%，前收 $9.25）；Light Reading 称约 −5%；赫尔辛基开盘约 −1.7%（Kauppalehti），各源时点不一，只记来源数字。电话会/财报补充（新）：Q3 自由现金流 **−€9,900 万**；全年重组费用预期上调至约 **€11 亿**（现金流出 €8–9 亿）；2026 年额外投入营运资金约 **€4 亿**以保供 2027 增长；Q4 销售环比 **+20~24%**；全年可比营业利润 **€21–26 亿**不变；供应链（先进制程、存储、PCB）偏紧；NI 毛利率 41.2%。**本窗无新 6-K**（07:51 ET 6-K 盘前已报）。
4. <span style="color:red">**【持仓】SPCX**</span>（亦在选股；快照 1 股）· **解禁首日走低（新价量）**：TradingKey 09:47「开盘跌 **4.22%**」；ad-hoc-news 汇总称 **−2.3%**；StocksToTrade 称约 **−3.3%**（时点不一）。StreetInsider 10:38「合并担忧与政策风险致 SPCX 下跌」；Reuters 分析（10/22）：SpaceX–Tesla 合并面临更大的政治障碍（Tesla 中国敞口 vs SpaceX 国防承包，Booker 参议员表态将监督）；Bloomberg 称合并宣布目标 2027 上半年、特委会尚未就条款达成一致；Yahoo 09:50 Musk 称 2027 年 SpaceX 营收或达「$5,000 亿至 1 万亿」。解禁：今日至多约 **13 亿股**可卖（可卖≠卖出，盘前已报），**10/24（10/26 交易）再约 3.28 亿股**，180 天主锁定 12/8 到期。**EDGAR 无** SPCX 申报。

#### 选股 / 关注命中（摘要）
5. **【选股】META** · CNBC 10:30 约 **−5%**（营收超预期、指引上调后仍跌，AI 资金需求论述压制）；新墨西哥 $250 亿罚款稿续（Yahoo 10:10/10:24）；NDTV「META 市值蒸发 $1,000 亿」。
6. **【选股】TSLA** · Bloomberg 09:32「capex 下调引发对 AI/机器人目标的疑虑」；IBD 09:45 多家上调目标价；隔夜约 −3%（Yahoo/Benzinga）。
7. **【选股】AMD / MU / NVDA / TSM / SNDK / AMAT** · CNBC 10:30：AMD 跌超 5%、MU −2%、NVDA −1%；TradingKey：TSM 约 −3.2%、SNDK 约 −3.5%、NVDA 约 −2.8%（时点不一）；Yahoo 10:10「芯片 $2.6 万亿抛售后的熊市陷阱」点评。
8. **【选股】CRWV / NBIS** · CNBC：CRWV 近 −4%（债券收益率/CDS 仍高）；Bernstein 目标价降至 $51（Yahoo 09:56/10:01）；Blackstone Jon Gray 称 CoreWeave 能「找到出路」（CNBC 10:11）；做空者在 AI 数据中心抛售中获利约 $60 亿（含 NBIS）。
9. **【选股】XOM / CVX / COP / MPC** · 能源股随油价走高（CNBC 盘前：COP 涨超 1%）。
10. **【选股】V** · 报道称 Visa 拟以约 **$25 亿**收购 Fireblocks（Yahoo 10:33，「据报道」，非公司公告）。
11. **【选股】LLY** · Richmond 新厂奠基（公司稿 10:30）。
12. **【选股】AAPL** · $1,999 iPhone Duo 周五上市、供货有限（Yahoo 09:41）。
13. **【选股】DELL** · EDGAR **Form 144** ×1（10:10 ET，拟售申报）。
14. **【选股】JPM** · EDGAR 例行 **424B2 ×2**。
15. **【选股】NEM / BE** · 今日盘后财报（续）。
16. **【关注】NOK** · 见持仓条。

#### SEC EDGAR（09:32 ET 起，67/67）
- JPM：424B2 ×2（09:48 / 10:28 ET，例行定价补充）。
- DELL：Form 144 ×1（10:10 ET）。
- **持仓公司无新申报；无 8-K / 6-K。**（盘前已报申报已过滤）

### 3. 盘中突发提示
- 持仓侧：**NOK** 财报后开盘续跌（各源约 −5%～−9.6%，焦点在 FCF 转换率下调、Q3 FCF 为负、重组费用约 €11 亿）；**SPCX** 解禁首日开盘约 −4.2%，合并政治风险稿增多；**INTC** 随芯片约 −5%；**IBKR** 本窗静。本窗无持仓公司新申报/公告。
- 宏观：**纳指 −2.1% / 标普 −1.3%（CNBC 10:30）**，AI 开支担忧 + 伊朗打击计划报道致 **Brent >$112（+3%）**，美债收益率下行约 9bp。
- 降级说明：MacBook 离线 → 持仓为 10/10 快照、Finnhub 不可用；Mac mini HMAC OK 但 Gateway 断；**关注列表暂不可用**（峰哥关注 NOK）。
- 区间可手动重跑；今日盘后 NEM / BE。

---
来源：SEC EDGAR、CNBC RSS / 直播（10:30 ET）、Fed press RSS、Yahoo 个股 RSS、Google News RSS（StreetInsider / TradingKey / Moomoo / FXEmpire / NDTV / Bloomberg）、WebSearch（Investing.com / Reuters / Kauppalehti / Light Reading / Nokia Q3 PDF / ad-hoc-news / StocksToTrade）。Finnhub 本档不可用。只读，不下单，不含买卖建议。
