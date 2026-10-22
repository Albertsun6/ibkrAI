# 盘中新闻 · 2026-10-22（#134 · 模式：盘中定时 · 部分降级）

接盘前指针：`premarket_news_window_et` ≈ 2026-10-21T15:38 / 2026-10-22T09:32；报告 `reports/2026-10-22/premarket-news.md`（commit `3001e85`；state `31776bf`）；今日已有**第一档**（约 10:43 ET）、**第二档**（约 11:36 ET，置顶）。

## 盘中 · 2026-10-22 约 11:36 ET（23:36 HKT）· 定时 · 盘中新闻 · 第二档

模式：**盘中新闻 · 定时**（#134 · 部分降级；slot=`second ~11:36 ET / 23:36 HKT 10/22`）
时间窗（美东）：**2026-10-22 10:43 – 约 11:36 ET**（港时 22:43 – 23:36 HKT 10/22；接第一档终点）
触发：`2026-10-22T15:36:37.513Z`
行情状态：本报告**不取价**；涨跌幅只引用新闻稿原文（各源时点不一）。

数据源状态：
- ❌ **MacBook 离线**（`6720f21c-…` ListMachines connected=false）；✅ **Mac mini 在线**（`072d4fa3-…`）· 8787 HMAC **OK** 但 `positions=[]`（Gateway 断）→ 持仓**沿用 2026-10-10 05:07 HKT 快照**（IBKR 3.5761、INTC 401、NOK 11,010、SPCX 1）；选股复用种子（`universe.json` / `stock_picks.json`）
- ❌ **Finnhub**：钥匙串只在 MacBook，本档**无法取钥** → 降级
- SEC EDGAR ✅：10:43 ET 起申报，**67/67 读取成功**，本窗 **10** 份，全为 **JPM 424B2**（10:44–11:32 ET，例行定价补充）；**无 8-K / 6-K / Form 4 / 144**；持仓四标的 **0**（第一档已报 JPM 424B2×2、DELL 144 不复述）
- 公开 RSS ✅：CNBC Top 9 / Markets 1 / Tech 2 / Economy 0；Fed press_all **0**
- 补充 ✅：Yahoo 个股 RSS（持仓 + 34 只焦点选股；SPCX 一次 SSL 失败，GNews 补）、Google News、WebFetch（CNBC 直播页仍停在 10:30 ET 更新、24/7 Wall St）、WebSearch（AP / Investing.com / Reuters / WSJ / Intel IR / Invezz / Kalkine）

股票池：去重 **67**（持仓 4 快照 + 选股 64 种子 + 关注 NOK）。**关注列表暂不可用**（面板 follow=0；峰哥关注 NOK 沿用第一档 Mac mini 读数）。

### 1. 宏观
1. **指数跌幅小幅扩大（新）**：AP 10:45 ET：标普 **−1.4%**、纳指 **−2.2%**、道指 **−0.6%（−295 点）**；Investing.com 10:35：标普 −1.4% 至 7,648.23、道指 −0.6% 至 52,535.67。Reuters：VIX 三连跌后回升，11 个板块中 6 个下跌，科技领跌、必需消费/医疗为最强防御板块。（CNBC 10:30 纳指 −2.1% 已报，续）
2. **油价（续，新增口径）**：AP 称原油触及**5 月以来最高**，约 **$111.60**；Reuters 补充胡塞武装再袭沙特加剧供应担忧。AAA：汽油全国均价降 6 美分但原油逼近 $100（WTI）。伊朗打击计划报道（NYT）续。
3. **美债（续）**：WSJ 直播：10 年期收益率 **−11bp 至约 5.01%**（避险买盘；第一档 CNBC 口径 5.048%）。
4. **AI 资金链（新稿）**：Yahoo 11:26「Nvidia CEO 警告 AI 融资放缓，科技股走低」；CNBC 11:35「债券收益率飙升、股价下跌，CoreWeave 市场信心受侵蚀」；Yahoo「投资者撤出科技基金」。
5. Fed press_all 本窗 **0**（10/28 议息前静默）；本窗无新经济数据。

### 2. 公司（与股票池求交）

#### 持仓命中
1. <span style="color:red">**【持仓】IBKR**</span>（快照 3.5761 股）· **静（续）**：本窗 Yahoo / GNews **0** 条；**无新 EDGAR**。（10/21 推出 AI 自主交易、UBS 目标价降至 $97 属窗前。）
2. <span style="color:red">**【持仓】INTC**</span>（快照 401 股）· **财报日核实（新）+ 续跌**：**Intel 官方 IR（10/6 公告）确认 Q3 财报在 10/29（周四）收盘后发布，电话会 14:00 PDT / 17:00 ET** → 第一档「今日盘后」系 StreetInsider 稿误写，**以 10/29 为准，冲突已消**。价量：Invezz（约 10:51 ET 发）称早盘 **−6.17%**（AMD −6.64%，费城半导体约 −4%）；驱动续：Lam Research 称供应链约束压低指引（LRCX −9%、AMAT −6%、ASML −4%，Yahoo 10:44）+ AI 开支疑虑 + 油价。Barchart 10:48：俄亥俄晶圆厂达成建设里程碑。**无新 EDGAR**。
3. <span style="color:red">**【持仓】NOK**</span>（亦在关注；快照 11,010 股）· **跌幅约 10%（新价量）**：24/7 Wall St 10:57「Nokia 尽管 AI 数据中心驱动利润超预期仍跌 10%」，早盘约 **$8.34**，同期 ERIC 仅 −1%（稿件判断为 NOK 自身因素：FCF 为负、FCF 转换率目标下调至 35–55%、重组费用升至 €11 亿）；Pluang 11:36 亦称 −10%。新细节：AI & Cloud 销售同比 +123%、新获 €15 亿订单、新增 2 家超大规模客户；ADR 股息每股 **$0.0337**，**10/27 登记、11/5 派发**。**本窗无新 6-K**。
4. <span style="color:red">**【持仓】SPCX**</span>（亦在选股；快照 1 股）· **解禁首日续弱，无新价位稿**：本窗未见新的盘中价位；最近口径 Reuters 09:41 **−3.9%**（第一档窗内），Kalkine 10:53 复盘：盘前 −3.21% 至约 $154（前收 $159.31、+7.79%）。新稿：CNBC 11:08「Musk 与乌克兰冲突加速对 Starlink 替代方案的需求，但替代者寥寥」；Globe and Mail 11:07 Mizuho 维持买入（10/21 目标价 $200→$205，窗前）；Motley Fool 解读 Musk「2027 年底年化营收 $1 万亿」；Starlink 15-15 发射推迟至 10/22。解禁：今日至多约 13.1 亿股、10/24（10/26 交易）约 3.28 亿股（续）。**无 EDGAR**。

#### 选股 / 关注命中（摘要）
5. **【选股】META** · Yahoo 11:12「Q3 强劲+拆股仍跌超 6%」；Seeking Alpha 11:32：有望连续第三次财报后单日跌超 5%；Morgan Stanley / BofA 维持看多论述（Muse、广告）。
6. **【选股】NVDA / AMD / AMAT / ASML / MU / TSM** · 见 INTC 条：LRCX 供应约束拖累设备股；Needham 称 MU 自 6 月高点跌 25%（Yahoo 11:28）；SOXX ETF 3 拆 1（Yahoo 11:05）。
7. **【选股】CRWV / NBIS** · Yahoo 10:47：NBIS −6%（尽管获 Citi 新融资）、CRWV −5%；CNBC 11:35 CoreWeave 信心受侵蚀。
8. **【选股】TSLA** · Yahoo 11:16「Q3 利润降 43%、运营成本上升」；capex 下调续。
9. **【选股】GOOGL** · OpenAI 模型上架 Google Cloud（Yahoo 11:10）；Eric Schmidt 否认 AI 泡沫（11:04）。
10. **【选股】CEG / NEE** · CEG 与 Google 核电协议估值稿（Simply Wall St 11:15，非新公告）。
11. **【选股】WMT** · 推出 $120/年联合会员套餐（Yahoo 11:11）。
12. **【选股】XOM / CVX / COP / MPC** · CNBC 11:16「油价再涨，能源交易下一程的冷门股」（板块随油价）。
13. **【选股】JPM** · EDGAR 例行 **424B2 ×10**。
14. **【关注】NOK** · 见持仓条。

#### SEC EDGAR（10:43 ET 起，67/67）
- JPM：424B2 ×10（10:44 / 10:46 / 10:49 / 11:00 ×2 / 11:02 / 11:03 / 11:09 / 11:16 / 11:32 ET）。
- **持仓公司无新申报；无 8-K / 6-K。**（第一档已报申报已过滤）

### 3. 盘中突发提示
- 持仓侧：**NOK** 跌幅扩至约 −10%（24/7 Wall St / Pluang）；**INTC** 约 −6%（Invezz），**财报日经 Intel IR 核实为 10/29 盘后**；**SPCX** 解禁首日续弱、本窗无新价位稿；**IBKR** 静。本窗无持仓公司新申报/公告。
- 宏观：纳指约 **−2.2%** / 标普 **−1.4%**（AP 10:45），原油 **5 月以来最高**（约 $111.60），10 年期约 **5.01%**（WSJ）；AI 融资担忧主导。
- 降级说明：MacBook 离线 → 持仓为 10/10 快照、Finnhub 不可用；Mac mini HMAC OK 但 positions 空（Gateway 断）；**关注列表暂不可用**（峰哥关注 NOK）。
- 今日盘后 NEM / BE（续）。

---
来源：SEC EDGAR、CNBC RSS / 直播页（10:30 ET）、Fed press RSS、Yahoo 个股 RSS、Google News RSS（24/7 Wall St / Pluang / Barchart / Globe and Mail / Motley Fool / AAA）、WebSearch（AP / Investing.com / Reuters / WSJ / Intel IR intc.com / Invezz / Kalkine）。Finnhub 本档不可用。只读，不下单，不含买卖建议。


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
