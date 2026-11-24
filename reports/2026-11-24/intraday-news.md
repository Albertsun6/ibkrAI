# 盘中新闻 · 2026-11-24（#134 · 模式：盘中定时 · 第一档 · 部分降级 · SILENT）

数据时间（美东）：**2026-11-24 约 08:32 ET – 约 09:40 ET**（港时约 **21:32 – 22:40 HKT**；本档触发 **2026-11-24T14:40:47.066Z ≈ 09:40:47 ET / 22:40:47 HKT**，较 :34 目标约 **晚 6 分 47 秒**；与 OBS-036 同类，**仍是盘中第一档，timing exact / lateMinutes 约 7，勿改 cron**；**周二盘中第一档**（感恩节缩短交易周的常规周二交易日），含 09:30 ET 开盘后约 10 分钟；**美东冬令时 EST=UTC−5**。上档盘前已覆盖 11/23 约 14:40 ET – 11/24 约 08:32 ET，那段已报项本档标「续」，勿再抬。窗止以触发时刻为准；取样略晚：Yahoo 个股/股指约 **09:42–09:43 ET**，股指期货与油价、黄金约 **09:32–09:33 ET**，VIX 约 **09:25 ET**，10 年期约 **09:28 ET**，Finnhub 报价约 **09:44 ET**，官方页在本档拉取。）
行情状态：文中价位、涨跌幅为 Yahoo Finance 公开页 / Finnhub quote 口径，**非** Gateway 持仓估值。个股与股指相对**周一 RTH 收盘**计算。本窗含开盘价量；**价量单独不够抬**。
上次运行：`premarket_news` = 2026-11-24T13:32:32.698Z（11/24 盘前，**SILENT** · Williams 讲稿已在 05:00 区间档 SHORT 不重抬，劳工部提案公报与财政部行动只记不抬，**本窗起点**）；`intraday_range` = 2026-11-24 05:00 HKT 收盘后区间（ok_degraded，基于 11/23 周一收盘、供 11/24 周二，**SHORT** · Williams《The Economic Mixdown》）；`intraday_news` = 11/23 第六档 ~14:40 ET（**SILENT**）；11/23 第四档 **SHORT**（俄勒冈与弗吉尼亚州检对 SpaceX 等的消费者保护诉讼）；11/23 第一档 **SHORT**（英伟达 8-K CEO 更迭）。

数据源状态：
- MacBook ❌ **离线**（`6720f21c-…`）。Mac mini ❌ **离线**（`072d4fa3-…`）→ **不要硬连**。持仓股数沿用 **2026-10-10 05:07 HKT** 快照（IBKR 3.5761 / INTC 401 / NOK 11010 / SPCX 1，STK；无期权行）；**快照后若有成交，股数可能不准**。两端离线，本档未跑 HMAC `/assistant/v1/positions`，**不能把空结果当成已清仓**。
- 关注列表 ❌ **关注列表暂不可用**（本档 MacBook 与 Mac mini 均离线，未读取 HMAC `/assistant/v1/watchlist`）。上次成功为 **2026-11-21 05:09 HKT**，当时 follow 空、watch=NOK（NOK 已在持仓）；**本档不以该缓存当作本档已读**。持仓+选股照常分析。
- 选股：64 只，沿用上次核对过的 MacBook `/Users/yongqian/ibkr-engine/config/stock_picks.json` 本地副本（sha256 `dad4b148699bfd8cf231ba7a05257e34f2fe761fb0edb6b197fbc082f4860a40`，generated_at 2026-10-04）；MacBook 离线，**本档未再现场复核**。宇宙去重 **67**（持仓∩选股 SPCX；关注未计入本档已读，NOK 已在持仓，去重只数不变）。
- Finnhub ✅（盒子已有 `/tmp/finnhub_key.txt`，密钥未写入工作目录/仓库）：company-news **67/67**、fail 0（7 只初拉 429：VST / WAL / WMT / WPM / XEL / XOM / ZION；其中 6 只脚本内补成功，WMT 初拉 429 后再超时，本档额外补拉成功）；calls **103**；本窗命中 **35**；持仓窗内 **3**（SPCX 2 / INTC 1 / IBKR 0 / NOK 0；**genuine 发行人官方稿 0**，均为 Yahoo / ChartMill 等第三方或板块误挂）；general **2**。源站公司新闻索引最晚约 **11-24 08:57 ET**，general 约 **11-24 09:09 ET**（开盘后公司新闻索引仍有滞后）。
- SEC EDGAR ✅ **67/67**（UA「ibkrAI research albert@example.com」；受理时间转 EST）：本窗命中 **28**，全部为 JPM **424B2** 定价补充说明书，**持仓新申报 0**，**未见选股侧非例行 8-K / 其他非常规表格**。
- 补充：CNBC / Fed RSS（Top 本窗 10 条，Economy 0，Markets 1，Tech 1；Fed press_all / press_monetary / speeches RSS 本窗**均无新条目**）；Yahoo Finance chart / 期货公开价（**76/78** 成功：BRK.B Yahoo 代码 **404**，AES SSL 握手超时；持仓与主要股指均成功）、Yahoo/Google News RSS、Federal Register API（11/24 条目与盘前已记的劳工部提案正式刊登、SEC 关于 CAT 治理的拟议规则及 FAA/海岸警卫队/商务部反倾销等例行文件同日，**不是新的理事会/FOMC 级打印**）、Fed 11 月日历与 2026 讲稿目录。11/24 理事会 `monetary/enforcement/other/bcreg` 与各理事讲稿探测页均为 **404**。英特尔官网新闻室 intel.com **200**（newsroom.intel.com、releases URL 本档 **403**），最新可见日期仍为 **11/23**（投资者会议日程、Viettel 客户稿，已在上档记录）。诺基亚新闻室与新闻稿页 **200**，未见 11/23–11/24 新日期条目。IBKR IR 与 press 本档 **200**，未见可引用的新稿日期。`spacex.com/updates` HTTP **200**，但页体是前端壳，**无可引用的新官方更新正文**。英伟达新闻室 **200**，可见 11/23 恢复黄仁勋职务稿（已 SHORT）。CNBC 11/24 日页与 `stock-market-today-live-updates` URL 本档 **404**（Top RSS 仍有 11/24 盘中标题）。特斯拉 IR **403**。商务部新闻/新闻稿 **403**；BIS 新闻页本档无有效响应、新闻稿页 **404**。BLS 日程页 **404**（首页 **200**，未见 11/24 新数据打印）。纽联储 Nowcast 专页未见新的可引用打印。亚特兰大联储 GDPNow 仍待 **11/25** 更新。白宫简报室本档可见条目时间戳最晚仍为 **11/23**，**不是货币政策打印**。Treasury 新闻稿页最新仍为 11/23 Operation Economic Outcast。Exa 本档未用。

股票池：持仓 4 + 选股 64，关注本档暂不可用；去重 **67**。

---

## 1. 宏观

1. **续 · 纽约联储主席 Williams 讲稿《The Economic Mixdown》（已 SHORT，不重抬）**：官网稿 [wil261123](https://www.newyorkfed.org/newsevents/speeches/2026/wil261123) 仍为 200。该稿已在 **11/24 05:00 HKT 收盘后区间 SHORT**，11/24 盘前已标「续」（含 CNBC 约 **11/24 08:33 ET**「Fed's John Williams indicates higher interest rates likely 'over time' to address inflation」，落在本窗起点附近，同一官方节点）。本窗 CNN/媒体复述继续出现，例如约 **09:08 ET**「BlackRock Challenges Fed Rate Path as Williams Keeps Door Open to Back-to-Back Hikes」，仍是同一讲稿的后续评论，**不重抬**。本档 Fed press / monetary / speeches RSS **0**；11/24 全部新闻稿与讲稿探测页 **404**，**无新的货币政策声明或新的理事会/主席政策讲稿**。
2. **续 · 劳工部受托规则提案（第五档只记不抬；盘前已见联邦公报正式刊登，仍只记不抬）**：劳工部新闻稿页仍列 11/23 条目，联邦公报 **2026-11-24** 正式刊登拟议规则 *Loyalty and the Exclusive Purpose Rule…*（[2026-23936](https://www.federalregister.gov/documents/2026/11/24/2026-23936/loyalty-and-the-exclusive-purpose-rule-in-selecting-plan-investments-and-exercising-shareholder)）已在盘前记录。本窗未见新的官方节点，**维持只记不抬，不把刊登本身抬成 major_macro**。
3. **续 · 财政部「Operation Economic Outcast」/伊朗影子银行行动（第五档只记不抬）**：财政部新闻稿页本档最新可见条目仍为 **11/23** 的 Operation Economic Outcast 及约 150 亿美元潜在关联规模识别稿；本窗未见 11/24 新的财政部官方打印。**续，只记不抬**。
4. **续 · 英伟达 8-K 恢复黄仁勋职务（11/23 第一档已 SHORT，不重抬）**：英伟达新闻室本档仍置顶 11/23 董事会恢复黄仁勋总裁、CEO 与董事、即时生效的官方稿；本窗 **无新的 8-K**。CNBC 约 **09:09 / 09:20 ET**「Jensen Huang is back as Nvidia CEO, but investigations and risks remain」及多家媒体对周一反弹后回吐的评论，均是已 SHORT 官方节点的后续报道，**不重抬**。
5. **本窗无新的官方宏观数据打印**：BLS 首页未见 11/24 新发布；GDPNow 下次更新仍标 **11/25**；纽联储 Nowcast 专页未见新打印。联邦公报 11/24 其余可见条目（SEC CAT 治理拟议规则、FAA/海岸警卫队规则、商务部反倾销/自贸区通知等）已在盘前记录或属例行文件，**不是 FOMC/理事会讲稿或新的宏观数据打印，不抬**。白宫简报室本档未见 11/24 新条目。
6. **开盘后价量（只作背景，不够抬）**：相对周一 RTH 收盘，Yahoo 约 **09:43 ET** 标普 500 **7178.88（约 −0.81%）**，纳指 **23721.96（约 −1.53%）**，道指 **49644.70（约 +0.10%）**。股指期货约 **09:32–09:33 ET**：ES **7166.25（约 −1.22%）**，NQ **26243.75（约 −2.10%）**，YM **49475（约 −0.41%）**。WTI **81.23（约 +1.32%）**，布伦特 **87.95（约 +1.47%）**，黄金 **3616（约 −0.97%）**。10 年期美债收益率 `^TNX` 约 **09:28 ET 为 4.904%**（相对 Yahoo 所记前值 4.918%）。VIX 约 **09:25 ET 为 29.34**；周一官方收盘按 11/24 收盘后区间为 **27.14**（Yahoo 本档 `chartPreviousClose` 为 26.62，**不用该字段代替周一官方收**）。CNBC Top RSS 约 **09:39 ET** 标题为「Stocks decline as Nvidia slides, giving back part of Monday’s rally」。芯片股同步回吐（NVDA 约 **09:42 ET、155.20**，相对周一收盘 165.05 约 **−5.97%**；AMD 约 **412.95**，约 **−8.93%**；MU 约 **649.78**，约 **−8.18%**）。**价量与媒体对回吐的评论单独不够抬。**
7. **只记不抬的其他市场稿**：CNBC 约 **09:35 ET** 报道 Sanofi 同意收购 Insmed、后者股价大涨；Insmed **不在本档股票池**，不是持仓或选股官方事件，亦非宏观数据/货币政策打印。约 **08:42 ET**「Russia accuses NATO member Estonia…」为地缘政治媒体稿，本档未核到一份对应的、足以单独抬升的美国官方宏观打印。约 **08:35 ET** 分析师点评（Anthropic、SpaceX、Nvidia、Tesla 等）属第三方，不够抬。

---

## 2. 股票池（持仓优先）

- **【持仓】INTC**：本窗 **无 8-K**，EDGAR 持仓新申报 0。intel.com 新闻室 **200**，最新可见日期仍为 **11/23**（即将召开的投资者会议日程沟通、Viettel 客户稿）；这两项已在 11/23 较早档或盘前记录 = **续**。newsroom.intel.com 与 releases URL 本档 **403**。Finnhub 持仓窗内 **1** 条：ChartMill「Premarket Movers…」板块稿，genuine 0。Yahoo/第三方另有「Intel 下跌」及一条标题以「Archive Intel Launches Model Context Protocol (MCP)…」开头的转载，本档对该 URL 取回 **404**，且官方新闻室 **未见** 对应 11/24 新稿，**不以该媒体标题代替官方披露**。开盘后约 **09:42 ET、56.58**，相对周一收盘 59.66 约 **−5.16%**（当日已见区间约 55.97–57.54，成交约 1444 万股）。价量与第三方稿不够抬。
- **【持仓】SPCX**：本窗 **无 8-K**。`spacex.com/updates` HTTP **200**，页体仍是前端壳，**无可引用的新官方更新正文**。Finnhub 持仓窗内 **2** 条，均为 Yahoo 第三方合并传闻（约 **08:44 ET**「Tesla, SpaceX Reportedly Pick Board Members To Negotiate Elon Musk's Mega Merger」；约 **08:45 ET**「Why Tesla-SpaceX Merger Talks Face ‘More Friction Than People Assume’」），genuine 0。**本档未核到发行人 8-K 或官网对合并传闻的正式确认**，与盘前口径相同，**只记不抬，不抬 material_new**。已 SHORT 的俄勒冈/弗吉尼亚州检诉讼本档未见新的官方节点（法院进展、发行人 8-K 或官网正式回应）= **续**。开盘后约 **09:43 ET、129.63**，相对周一收盘 133.35 约 **−2.79%**（当日已见区间约 129.55–132.50）。
- **【持仓】NOK**：本窗 **无 8-K**。新闻室与新闻稿页未见 11/23–11/24 新日期条目。Finnhub 持仓窗内 **0** 条。开盘后约 **09:42 ET、7.355**，相对周一收盘 7.55 约 **−2.52%**。不够抬。
- **【持仓】IBKR**：本窗 **无 8-K**。IR 与 press 页本档 **200**，未见可引用的新稿日期。Finnhub 持仓窗内 **0** 条。开盘后约 **09:42 ET、75.08**，相对周一收盘 76.47 约 **−1.82%**。不够抬。

### 选股（摘记，不抬持仓）

- **JPM**：本窗 **28** 份 **424B2** 定价补充说明书（Accepted 约 08:39–09:33 ET），属例行发行文件，不是持仓事件。
- **NVDA / AMD / MU 等芯片**：开盘后随周一反弹回吐（见宏观第 6 条）。黄仁勋职务恢复已 SHORT = **续**。本窗未见 NVDA 或其他选股侧新的 8-K 硬事件。媒体对贸易限制名单、国会对董事会治理的批评等，仍只记在选股侧、不抬持仓（盘前已记口径，本窗无新的官方节点）。
- **META 等**：Yahoo/Google News 有 Muse AI 英国零售合作等第三方或产品稿，本窗 **无新的 8-K**；盘前已记的 META Class C 8-K 在本窗之前 = **续，不抬持仓**。
- **TSLA**：本窗可见与 SpaceX 合并传闻的同一组第三方稿，以及分析师评级类评论；盘前已记的 DEFA14A 在本窗之前。未见发行人确认合并。不抬持仓。

---

## 3. 持仓四点（本窗）

- 四只均无本窗新的发行人 8-K；EDGAR 持仓新申报 0；Finnhub 持仓窗内 3 条 genuine 0。
- INTC 新闻室本窗可见的最新日期仍是 11/23 的投资者会议日程与 Viettel 客户稿，均为续；所谓 MCP 媒体标题未在官网出现、源链 404，不当作官方稿。
- SPCX 的合并传闻仍为第三方媒体，官网 updates 无正文可引，州检诉讼无新官方节点；不要写成 SpaceX 自己的 8-K 或官网确认。
- 开盘后价来自 Yahoo 常规交易时段成交，不是 Gateway 估值；两端机器离线，持仓股数仍为 10/10 快照。

---

## 4. 推送判断

- `material_new_holding_event` = **false**（持仓四只本窗无发行人 8-K / 可引用的官网硬声明；EDGAR 持仓新申报 0；Finnhub 持仓窗内 3 条均为第三方媒体，genuine 0；INTC 11/23 新闻室稿为续，MCP 媒体标题未获官网或有效源链支持；SPCX 合并为未证实媒体、updates 无正文、州检诉讼无新节点；NOK 无新官方稿；IBKR 无新稿；开盘价量单独不够抬。）
- `major_macro` = **false**（Williams 讲稿已在 05:00 区间档 SHORT → 续，不重抬；本窗 Fed RSS 无新稿，11/24 探测页全 404，无新的货币政策声明；劳工部受托规则提案已在第五档只记不抬，11/24 联邦公报正式刊登已在盘前记录，维持只记不抬；财政部伊朗影子银行行动已在第五档只记不抬 → 续；无新的官方宏观数据打印；GDPNow / Nowcast 续；白宫本档未见 11/24 新稿；SEC CAT 拟议规则只记不抬；开盘后回吐与价量不够抬；NVDA 8-K / SpaceX 州检诉讼已 SHORT → 续；Sanofi–Insmed 与俄爱地缘媒体稿不抬。）
- `should_push_user` = **false**（**SILENT**：material_new 与 major_macro 均为假；已 SHORT 的 Williams 讲稿 / NVDA 8-K / 州检诉讼不重复短推；劳工部提案公报与财政部行动维持只记不抬；开盘价量不够抬；不向峰哥短推「无变化」。）

---

生成：2026-11-24 约 22:50 HKT · #134 盘中新闻第一档（定时·部分降级·MacBook离线、Mac mini离线·持仓快照·关注列表暂不可用·Finnhub 67/67·EDGAR 67/67·SILENT） · 只读

只报事实，不构成买卖建议。
