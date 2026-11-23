# 盘前新闻 · 2026-11-23（#134 · 模式：盘前定时 · 部分降级 · SILENT）

数据时间（美东）：**2026-11-20 约 14:35 ET – 2026-11-23 约 08:34 ET**（港时 11/21 约 03:35 – **约 21:34 HKT**；SUG-021 美东 **08:35** 档，本档触发 **2026-11-23T13:34:26.807Z ≈ 08:34:26 ET / 21:34:26 HKT**，较 08:35 目标约 **早 34 秒**；与 OBS-036 同类，**仍是盘前档，timing exact / lateMinutes 0，勿改 cron**；**周一盘前**（感恩节缩短交易周），距 09:30 ET 开盘约 56 分钟；**美东冬令时 EST=UTC−5**。上档为 11/20 周五盘中第六档，窗口至 **约 14:35 ET**，本窗从其收口起覆盖周五尾盘后、周末与周一盘前；已报项本档标「续」，勿再抬。）
行情状态：本报告**主体不取价**（文中价位、涨跌幅均为所引媒体报道或 Yahoo Finance 公开页/期货口径，**非** Gateway 持仓估值）。个股 Yahoo chart 的 `regularMarketPrice` 仍是**周五 RTH 收盘锚点**（`preMarketPrice` 字段本档仍为空）；盘前价改用 1 分钟 K（`includePrePost`）约 **08:34–08:36 ET** 最后一笔，相对周五收盘计算涨跌。股指期货与油价取样约 **08:26 ET**，VIX / 10 年期约 **08:21 ET**。SNDK 本档 1 分钟序列与周五收盘 79.24 / prev 94.395 对齐，未见上周五那种未调整拆盘假数字。
上次运行：`intraday_range` = 2026-11-21 05:00 HKT 收盘后区间（ok_degraded，基于 11/20 周五收盘、供 11/23 周一，**SILENT**）；`intraday_news` = 11/20 第六档 ~14:35 ET（**SILENT**，本窗起点）；11/20 第四档 **SHORT**（库克讲稿 cook20261120a）；`premarket_news` = 2026-11-20T13:38:56.715Z（11/20 盘前，**SILENT** · Waller 开场致辞只记不抬）；11/19 盘前 **SHORT**（BIS IFR 联邦公报正式刊登）；11/19 第一档 **SHORT**（杰斐逊讲稿）；11/18 第五档 **SHORT**（巴尔讲稿）、第六档 **SHORT**（FOMC 纪要）；11/16 盘中第一档 **SHORT**（BIS IFR 宣布）

数据源状态：
- MacBook ❌ **离线**（`6720f21c-…`）。Mac mini ❌ **离线**（`072d4fa3-…`）→ **不要硬连**。持仓股数沿用 **2026-10-10 05:07 HKT** 快照（IBKR 3.5761 / INTC 401 / NOK 11010 / SPCX 1，STK；无期权行）；**快照后若有成交，股数可能不准**。两端离线，本档未跑 HMAC `/assistant/v1/positions`，**不能把空结果当成已清仓**。
- 关注列表 ❌ **关注列表暂不可用**（本档 MacBook 与 Mac mini 均离线，未读取 HMAC `/assistant/v1/watchlist`）。上次成功为 **2026-11-21 05:09 HKT**，当时 follow 空、watch=NOK（NOK 已在持仓）；**本档不以该缓存当作本档已读**。持仓+选股照常分析。
- 选股：64 只，沿用上次核对过的 MacBook `/Users/yongqian/ibkr-engine/config/stock_picks.json` 本地副本（sha256 `dad4b148699bfd8cf231ba7a05257e34f2fe761fb0edb6b197fbc082f4860a40`，generated_at 2026-10-04）；MacBook 离线，**本档未再现场复核**。宇宙去重 **67**（持仓∩选股 SPCX；关注未计入本档已读，NOK 已在持仓，去重只数不变）。
- Finnhub ✅（盒子已有 `/tmp/finnhub_key.txt`，密钥未写入工作目录/仓库）：company-news **67/67**、fail 0（6 只初拉 429 已补成功：VST / WAL / WMT / WPM / XEL / XOM）；calls **99**；本窗命中 **1338**；持仓窗内 **126**（SPCX 97 / INTC 27 / NOK 1 / IBKR 1；**genuine 发行人官方稿 0**，均为 Yahoo / SeekingAlpha / Benzinga 等第三方或板块误挂）；general **90**。源站公司新闻与 general 索引最晚约 **11-23 07:40 ET**。
- SEC EDGAR ✅ **67/67**（UA「ibkrAI research albert@example.com」；受理时间转 EST）：本窗命中 **52**，**持仓新申报 0**；选股侧非例行见下，含 AMD **8-K Item 5.03/9.01**（Accepted **11/20 16:19 ET**）、GOOGL **8-A12B**（Accepted **11/20 16:42 ET**）、TSLA **DEFA14A**（Accepted **11/20 17:26 ET**）。其余多为 JPM 424B2/FWP 与 Form 4 / 144。
- 补充：CNBC / Fed RSS（press_all 本窗新挂出 other20261120b「College Fed Challenge winners」，**16:15 ET**；press_monetary 本窗无新货币政策声明；讲稿 RSS 本窗无新挂出）；Yahoo Finance chart / 期货公开价（BRK.B Yahoo 代码 404，其余 77/78 成功）、Yahoo/Google News RSS、Federal Register API（11/21、11/22 周末 0 条；11/23 当日约 91 条，可见 FAA 空域、FCC、APHIS 等例行文件，**未见新的理事会/FOMC 级或 BIS 0694-AK50 新节点**）、Fed 11 月日历与 2026 讲稿目录。英特尔官网新闻室 intel.com **200**（newsroom.intel.com 与 releases URL **403**）。诺基亚新闻室 200。IBKR IR **403**，press URL HTTP 200 但页体是站点 404 页。`spacex.com` 与 `/updates` 本档均为 **403**。CNBC 11/23、11/21 live updates / 日页 URL **404**（11/22 live 页 200）。BLS 主页与日历 **403**；census.gov、commerce.gov **403**；Tesla IR **403**。纽联储 Nowcast 专页本档仍无新的可引用打印（页上仍有 10/30 技术推迟说明）。亚特兰大联储 GDPNow 仍为 **2026:Q4 3.2%**（Updated November 18, Next update November 25）。白宫简报室可见 11/20 若干稿（联邦合同行政特权事实清单/行政令、网络主任任命、法案签署、国家领养月公告等），**未见针对海外数据中心口头表态的专门书面稿，也未见新的货币政策打印**。芝加哥联储 CFNAI 专页写明通常在月末工作日 8:30 ET 发布，本档页面未见可引用的新一期打印。Exa 本档未用。

股票池：持仓 4 + 选股 64，关注本档暂不可用；去重 **67**。

---

## 1. 宏观

1. **只记不抬 · 美联储公布 College Fed Challenge 获奖队伍（11/20 16:15 ET 官方已核）**：理事会新闻稿 [other20261120b](https://www.federalreserve.gov/newsevents/pressreleases/other20261120b.htm)，For release at **4:15 p.m. EST**，标题为 *Federal Reserve announces College Fed Challenge winners*（press_all RSS 时间戳 **11/20 16:15 ET**，落在本窗、上档 14:35 收口之后）。正文宣布加州大学洛杉矶分校获得第 23 届全国赛冠军，芝加哥大学第二、马里兰大学学院公园分校第三，并列出其他决赛与荣誉提名队伍；主席 Kevin Warsh 的引述是祝贺参赛学生「面对我们政策制定者同样面对的大问题」，称赞其才干与思考货币政策、经济的态度。全文是学生竞赛结果与祝贺，**没有对当前利率、通胀或就业给出新的政策立场或经济判断**，也不是货币政策声明。与已在 11/20 盘前只记不抬的 Waller 开场欢迎辞同属该赛事节点，**只记不抬，不把竞赛结果稿单独抬成 major_macro**。
2. **续 · 联储理事库克讲稿 / Waller 开场致辞 / 高级财务官调查 / 密歇根大学 11 月情绪终值**：库克 *The U.S. Economy in Global Context*（[cook20261120a](https://www.federalreserve.gov/newsevents/speech/cook20261120a.htm)，RSS **11/20 12:15 ET**）已在 **11/20 盘中第四档 SHORT**，本窗之前，**不重抬**。Waller College Fed Challenge 开场致辞（[waller20261120a](https://www.federalreserve.gov/newsevents/speech/waller20261120a.htm)，08:25 ET）已在 **11/20 盘前只记不抬**，**续**。高级财务官调查（[other20261120a](https://www.federalreserve.gov/newsevents/pressreleases/other20261120a.htm)，11/20 10:00 ET）与密歇根大学 11 月消费者情绪终值已在 **11/20 盘中第二档只记不抬**，**续**。
3. **续 · 商务部 BIS 临时最终规则 RIN 0694-AK50 / 杰斐逊 11/19 讲稿 / 巴尔 11/18 讲稿 / 10 月 27–28 日 FOMC 纪要**：BIS IFR 已在 **11/16 盘中第一档 SHORT**，联邦公报 **11/19** 正式刊登并即日生效已在 **11/19 盘前 SHORT / 补记**。杰斐逊已在 **11/19 盘中第一档 SHORT**；巴尔 11/18 讲稿已在 **11/18 第五档 SHORT**；纪要已在 **11/18 第六档 SHORT**。本档 press_monetary **无新的货币政策声明**；11/20–11/23 的 `monetary*a/b` 探测页除已报节点外均为 **404**；11/21–11/23 各理事讲稿探测页均为 **404**。**不重抬**。
4. **待公布仍未挂出（不预判、不抬）· 理事 Barr 11/20 14:15 ET FinRegLab 讨论**：据 [美联储 2026 年 11 月日历](https://www.federalreserve.gov/newsevents/2026-november.htm)，Barr 在 FinRegLab 2026 AI Symposium 作人工智能讨论（日历标明 Discussion / Watch Live）。讨论时间已过，但 `barr20261120a/b` 本档仍为 **404**，讲稿 RSS 仍无对应条目。上档第六档已写明「时间已过、官网稿仍 404、不预判」。本档维持同一口径，**不把「尚未挂出」本身当成事件抬升**。
5. **续 · 亚特兰大联储 GDPNow / 纽约联储 Staff Nowcast**：GDPNow 专页仍为 **2026:Q4 3.2%**，Updated: November 18, 2026，Next update: **November 25, 2026**；FAQ 仍写明不是亚特兰大联储或 FOMC 的官方预测。Nowcast 专页本档再查，未见新的可引用点值（仍有 10/30 技术推迟说明）。**续**。
6. **只记不抬 · 11/20 白宫书面稿（人事/行政，非货币政策打印）**：白宫简报室本窗可见 11/20 的联邦合同行政特权事实清单与行政令、Kirsten Davies 出任国家网络主任的任命稿、若干法案签署说明、国家领养月公告，以及「Bring Home Billions…」类事实清单。其中网络主任一事，11/20 盘前曾记「媒体有更换网络主任的报道、当时未在简报室核到对应官方稿」；本档已能核到 [白宫任命稿](https://www.whitehouse.gov/releases/2026/11/president-trump-taps-pentagon-cyber-chief-kirsten-davies-as-national-cyber-director/)。这些不是理事会/FOMC 级讲稿，也不是新的官方宏观数据打印。特朗普关于阻止美国公司在海外建数据中心、威胁征税的口头表态，上档已按媒体+口头、白宫书面稿未核到而只记不抬；本档简报室标题中仍**未见专门对应的书面稿**，**续、不抬**。
7. **只记不抬 · 联邦公报例行文件**：11/21–11/22 周末 0 条；11/23 当日约 91 条，抽样可见 FAA 空域修订、FCC 提议、APHIS 马匹保护规则延期等，**不是新的该类宏观打印**。0694-AK50 未见新节点。**只记不抬**。
8. **只记不抬 · 盘前期指反弹（媒体+价量）**：周五现金指数收盘（Yahoo，11/20 16:00 ET）标普 500 **6910.39**（相对周四约 **−3.70%**）、纳斯达克综合 **22617.73**（约 **−5.28%**）、道指 **48147.33**（约 **−1.93%**），与上档区间所记周五大跌一致。周一约 08:26 ET，YM=F **49077**（相对 prev 48216 约 **+1.79%**），ES=F **7112**（相对 prev 6935 约 **+2.55%**），NQ=F **25988.5**（相对 prev 25126.5 约 **+3.43%**）。CNBC 约 08:15 ET 标题写「Nasdaq 100 futures rebound sharply to rise 3%，kick-starting shortened week after tech rout」。WTI 约 **81.73**（相对 prev 83.41 约 **−2.01%**），布伦特约 **88.10**（约 **−2.06%**）。VIX 约 08:21 ET Yahoo **30.90**（与当时 `regularMarketPrice` 相同；prev 28.44 更接近周四锚点，本档**不以 +8.65% 当作相对周五收盘的涨幅**）。10 年期美债收益率约 **4.934%**。期指/VIX/油价波动不是持仓发行人 8-K，也不是政府宏观打印；「反弹」「缩短交易周」是媒体与价量描述，**价量 alone 不够抬**。
9. **今日尚待（不预判）**：据联储 11 月日历，下次已标出的正式打印是 **11/25 14:00 ET 褐皮书**；GDPNow 下次更新也标在 **11/25**。本档取样时两者均未到点，**不预判未公布内容**。11/26 为感恩节，当日原定统计释放改在 11/27。本档未见 11/23 理事会讲稿或货币政策声明排期。CFNAI 专页称通常在月末工作日 8:30 ET 发布，本档未见可引用的新一期数字，不把「尚未见到」写成已发布或未发布的结论性预判。

---

## 2. 公司（并集命中；持仓标红）

### 持仓

- **【持仓】INTC**：本窗 **无 8-K**。英特尔官网新闻室可见已报的 11/19 解释性稿「Intel and Microsoft: Building security for the AI PC, together」（同一 URL `microsoft-ai-pc-security.html`，页内日期仍为 **November 19, 2026**）= **续**；另有 **November 20, 2026** 日期的活动页「Supercomputing 2026」（[新闻室](https://www.intel.com/content/www/us/en/newsroom/news/client-computing/supercomputing-2026.html)），属展会/客户沟通页，不是 8-K 或财报，11/21 区间巡检的降级说明里已见该标题，**只记不抬**。`newsroom.intel.com` 与 releases 页本档 403。媒体本窗续有 18A 首位外部客户、以及「宣布更多裁员、员工减少约 7,300」等第三方标题，**本档新闻室与 EDGAR 均未见对应的新官方新闻稿或 8-K**，不以媒体标题代替发行人声明，**不抬 material_new**。Finnhub 持仓窗内 INTC 27 条，均为 Yahoo / SeekingAlpha / Benzinga 第三方或板块误挂，genuine 0。盘前 1 分钟最后一笔约 **08:36 ET、54.21**，相对周五 RTH 收盘 51.28 约 **+5.72%**。价量 alone 不够抬。
- **【持仓】SPCX**：本窗 **无 8-K**。`spacex.com` 与 `/updates` 本档均为 **403**，无可引用的新官方更新正文。Finnhub 窗内 97 条，多为债务/芯片限制、锁定期、与特斯拉合并或 Anthropic 对照的媒体稿或板块误挂，genuine 0。约 320 亿美元 AI 芯片相关债务、出借人限制芯片入轨、卡梅伦县税收等均为已报媒体线的续，本窗 **无对应 8-K**，不以媒体稿代替官方条款。已 SHORT 的 $74B Updates / Starshield / Qualcomm = **续**。CNBC 约 **11/23 07:40 ET** 标题为「SpaceX sued by Oregon and Virginia over AI deepfake porn, Grok safety claims」（[链接](https://www.cnbc.com/2026/11/23/oregon-virginia-spacex-grok-deepfake-lawsuits.html)）；Grok 是 xAI 产品，本档未核到发行人 8-K 或 SpaceX 官网声明，也不把媒体标题里的被告主体当成已核对的法院文书，**只记不抬**。另有 Jefferies 等分析师目标价媒体稿，不是官方披露。盘前约 **08:36 ET、131.04**，相对周五收盘 127.79 约 **+2.54%**。价量与媒体稿不够抬。
- **【持仓】NOK**：本窗 **无 8-K**。新闻室可见的「AI Gigafactory Northern consortium」官方稿 datePublished 为 **2026-11-16T08:00:00+01:00**，落在本窗之前，**不是本窗新稿**。其余 11 月条目（如 Aalto 大学捐赠等）未在本档逐条核到位于本窗内的新发布时间，不以首页未标日期的卡片当作本窗新声明。Finnhub 窗内 1 条为 Yahoo 第三方比较稿，genuine 0。盘前约 **08:36 ET、7.17**，相对周五收盘 6.88 约 **+4.22%**。不够抬。
- **【持仓】IBKR**：本窗 **无 8-K**。IR 页本档 403，press URL 仍为站点 404 页，未见可引用新稿。Finnhub 窗内 1 条为 Yahoo「高增长股票」列表类稿，genuine 0。盘前约 **08:34 ET、73.98**，相对周五收盘 71.19 约 **+3.92%**。不够抬。

### 选股（摘记，不抬持仓）

- **AMD**：**8-K Item 5.03/9.01**（Accepted **11/20 16:19 ET**），见 [EDGAR 索引](https://www.sec.gov/Archives/edgar/data/2488/000000248826000218/0000002488-26-000218-index.htm)。这是选股侧申报，不是持仓事件。盘前 1 分钟约 08:36 ET、443.58，相对周五收盘 424.39 约 +4.52%。
- **GOOGL**：**8-A12B**（Accepted **11/20 16:42 ET**），见 [EDGAR 索引](https://www.sec.gov/Archives/edgar/data/1652044/000119312526470391/0001193125-26-470391-index.htm)。另有 424B2。不是持仓事件。
- **TSLA**：**DEFA14A**（Accepted **11/20 17:26 ET**），见 [EDGAR 索引](https://www.sec.gov/Archives/edgar/data/1318605/000110465926130698/0001104659-26-130698-index.htm)。委托补充文件，不是持仓 8-K 硬事件。与 SpaceX 合并的分析师/媒体评论只记在选股侧。
- **JPM**：本窗多份 424B2 / FWP 定价补充，属例行发行文件。另有多只 Form 4 / 144（如 LITE、CRWV、CEG、NBIS、AMZN）。
- **NVDA / 其他芯片与云**：盘前随上周五大跌后的期货反弹（如 NVDA 约 08:36 ET 136.48，相对周五收盘 125.53 约 +8.72%；MU 约 626.15，约 +5.32%）。黄仁勋去留、临时 CEO Kress 与 11/16 官方 8-K 为 **续**。媒体还有黄仁勋将在参议院银行委员会公开作证、以及与出口管制相关的调查报道，本档未见持仓或 NVDA 新的 8-K 硬事件，**只记在选股侧、不抬持仓**。Anthropic 上市后波动仍是媒体+价量。
- **SNDK**：本档 Yahoo 周五收盘 79.24、prev 94.395，盘前约 08:36 ET 83.78（相对周五约 +5.73%），与 11/21 区间报告按 8 倍回向对齐后的口径一致，未见再出现未调整的 755 价假数字。

---

## 3. 持仓四点（本窗）

- 四只均无本窗新的发行人 8-K 或可核到的官网硬声明。EDGAR 持仓新申报 0；Finnhub 持仓窗内 126 条 genuine 0。
- INTC 新闻室本窗可见条目仍是已报的 AI PC 安全解释性稿，外加 11/20 Supercomputing 活动页；媒体所述 18A 客户与裁员未见对应官方稿或 8-K。
- SPCX 的债务、锁定期、合并传闻及 CNBC 诉讼标题均为第三方媒体；本档官网 403，不要写成 SpaceX 自己的 8-K 或官网更新。
- 盘前价来自 Yahoo 1 分钟盘前成交（无 `preMarketPrice` 字段），以实际成交价为准，不是 Gateway 估值；两端机器离线，持仓股数仍为 10/10 快照。

---

## 4. 推送判断

- `material_new_holding_event` = **false**（持仓四只本窗无发行人 8-K / 新的官网硬声明；EDGAR 持仓新申报 0；Finnhub 持仓窗内 126 条均为第三方媒体，genuine 0；INTC 新闻室为已报解释性稿与 Supercomputing 活动页，18A/裁员为媒体转述；SPCX 诉讼与债务等为媒体标题，官网 403、无 8-K；NOK 可见的 Gigafactory 官方稿日期在本窗之前；IBKR 无新官方稿；盘前价量单独不够抬。）
- `major_macro` = **false**（本窗新挂出的官方稿是 College Fed Challenge 获奖公告，已核全文，属学生竞赛结果与祝贺，不含新的利率或经济判断，只记不抬；无新的官方宏观数据打印或新的货币政策声明；Barr 11/20 14:15 讨论仍未挂出官网稿，不预判、不抬；库克讲稿已 SHORT → 续；Waller 开场致辞、密歇根终值、高级财务官调查只记不抬 → 续；BIS IFR / 杰斐逊 / 巴尔讲稿 / FOMC 纪要已 SHORT → 续；GDPNow 3.2% 续、Nowcast 未见新点；白宫 11/20 任命与行政令不是货币政策打印；联邦公报周一例行文件不够抬；期指反弹与周五收盘价量不够抬；褐皮书与 GDPNow 下次更新在 11/25，不预判。）
- `should_push_user` = **false**（**SILENT**：material_new 与 major_macro 均为假；已 SHORT 或已处理的库克讲稿 / 杰斐逊讲稿 / 巴尔讲稿 / FOMC 纪要 / BIS IFR / NVDA 8-K CEO 更迭 / SPCX $74B Updates / Starshield / 十月 PPI、CPI、NFP 不重复短推；College Fed Challenge 获奖稿只记不抬；不向峰哥短推「无变化」。）

---

生成：2026-11-23 21:4x HKT · #134 盘前新闻（定时·部分降级·MacBook离线、Mac mini离线·持仓快照·关注列表暂不可用·Finnhub 67/67·EDGAR 67/67·SILENT） · 只读
