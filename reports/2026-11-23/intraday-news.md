# 盘中新闻 · 2026-11-23（#134 · 模式：盘中定时 · 第六档 · 部分降级 · 静默）

数据时间（美东）：**2026-11-23 约 13:35 ET – 约 14:40 ET**（港时约 **02:35 HKT – 03:40 HKT 11/24**；本档触发 **2026-11-23T19:40:27.007Z ≈ 14:40:27 ET / 03:40:27 HKT**，较 :34 目标约 **晚 6 分 27 秒**；与 OBS-036 同类，**仍是盘中第六档（周一最后一档），timing exact / lateMinutes 约 6，勿改 cron**；**周一盘中第六档**（感恩节缩短交易周的常规周一交易日）；**美东冬令时 EST=UTC−5**。上档盘中第五档已覆盖 11/23 约 12:39 ET – 约 13:35 ET，那段已报项本档一律标「续」，**勿再抬、勿再短推**。窗止以触发时刻为准；取样：Yahoo 个股/股指约 **14:43–14:44 ET**（略晚于窗止 14:40:27，落在取样缓冲，已标明），股指期货与油价约 **14:34 ET**，VIX / 10 年期约 **14:29 ET**，Finnhub 报价约 **14:43:37–14:43:47 ET**（取样缓冲，已标明），官方页约 **14:43–14:47 ET**，EDGAR 与 Finnhub 公司新闻检索上沿至 14:55 ET，分类以触发 14:40:27 ET 为窗止。）
行情状态：文中价位、涨跌幅为 Yahoo Finance 公开页 / Finnhub quote 口径，**非** Gateway 持仓估值。个股与股指相对**周五 RTH 收盘**计算。本窗为开盘后约第六小时、仍在常规交易时段；**价量单独不够抬**。相对上档约 13:38 ET 样本，主要股指与持仓股仍较周五大涨，但自日内高位继续回落（SPCX 由约 +6.3% 收窄至约 +4.9%），只作市场背景，**不另抬**。
上次运行：intraday_news = 2026-11-23T18:35:20.756Z（11/23 盘中第五档，**SILENT** · 劳工部受托规则提案与财政部伊朗影子银行行动只记不抬；本窗起点约 13:35 ET）；premarket_news = 2026-11-23T13:34:26.807Z（11/23 盘前，**SILENT**）；intraday_range = 2026-11-21 05:00 HKT 收盘后区间（ok_degraded，基于 11/20 周五收盘、供 11/23 周一，**SILENT**）。第四档已 SHORT 的俄勒冈与弗吉尼亚州检诉讼、第一档已 SHORT 的英伟达 8-K，后续档标续。

数据源状态：
- MacBook ❌ **离线**（machineId 6720f21c-…），Mac mini ❌ **离线**（machineId 072d4fa3-…；iPhone Duo 亦离线）→ **不要硬连**。持仓股数沿用 **2026-10-10 05:07 HKT** 快照（IBKR 3.5761 / INTC 401 / NOK 11010 / SPCX 1，STK；无期权行）；**不能把空持仓当成已清仓**；**快照后若有成交，股数可能不准**。本档 ListMachines 于约 03:40 HKT 11/24 当场再查，两端仍离线。
- 关注列表 ❌ **暂不可用**（两端机器离线，未读取 HMAC /assistant/v1/watchlist）。上次成功为 2026-11-21 05:09 HKT，当时 follow 空、watch=NOK（NOK 已在持仓）；**本档不以该缓存当作本档已读**。
- 选股：64 只，沿用本地副本（MacBook /Users/yongqian/ibkr-engine/config/stock_picks.json，generated_at 2026-10-04，sha256 dad4b148699bfd8cf231ba7a05257e34f2fe761fb0edb6b197fbc082f4860a40）；本档机器离线，**未现场复核**。宇宙去重 **67**。
- Finnhub ✅（本档使用盒子既有临时密钥完成读取，密钥**未写入工作目录/仓库**；两端机器离线，未从钥匙串现场复核）：company-news **67/67**、fail 0、calls **102**（67 只 + 7 个代码 429 补拉 + general 1 + 持仓/对照报价；429 补拉计数含重试次数）；检索上沿至 14:55 ET，分类以触发 14:40:27 ET 为窗止；本窗公司新闻命中 **0**（持仓窗内 **0**，**genuine 0**）；general **3**。源站公司新闻索引本窗无新条目（`company_index_max_et=None`；上档最晚约 **12:55 ET**，本档未见前移）。general 索引最晚约 **14:12 ET**。曾 429 后补成功：VST、WAL、WMT、WPM、XEL、XOM、ZION。
- SEC EDGAR ✅ **67/67**（UA「ibkrAI research albert@example.com」；受理时间转 EST）：检索上沿用至 14:55 ET；窗内（至 14:40:27 ET）命中 **20**，取样缓冲 **0**；**持仓新申报 0**。其中 19 条为 JPM 例行 **424B2**，1 条为选股 AMZN 例行 **Form 144**（Accepted 13:36 ET，已由上档记为取样缓冲，本档标续），见下。本窗无新的英伟达 8-K，亦无 SPCX / INTC / NOK / IBKR 新申报。
- 补充：CNBC / Fed RSS（press_all / press_monetary / speeches 本窗 **0** 条新官方条目；CNBC Top/Tech/Markets/Economy 有媒体稿，见宏观与选股）；Yahoo Finance chart / 期货公开价（**BRK.B Yahoo 代码 404**，其余 **77/78** 成功）、Yahoo/Google News RSS、联邦公报 API、持仓官网新闻室、英伟达新闻室、白宫简报室、劳工部新闻稿列表、财政部新闻稿。spacex.com/updates HTTP **403**；newsroom.intel.com 与英特尔 releases URL **403**（intel.com 新闻室 200）；IBKR IR HTTP **200**，press URL 仍 **403**；商务部新闻/新闻稿、普查局、BLS 首页与日程、特斯拉 IR **403**；CNBC 11/23 live / 日页 URL **404**（11/22 live 页 200）。11/23 联储 monetary / other / bcreg / enforcement 及 Powell / Williams / Warsh / Jefferson / Kashkari / Barr / Bowman / Hammack / Musalem / Schmid 探测页本档均为 **404**（已存在的 cook20261120a.htm、waller20261120a.htm、other20261120a.htm、other20261120b.htm 仍为 **200**，均属已报）。本档联邦公报 11/23 条目仍为前档已记的约 **91** 条例行文件，**不是新的该类宏观打印**。劳工部 EBSA 新闻稿页 `ebsa20261123` 本档 HTTP **403**（上档曾成功读取；本档新闻列表仍可见该条标题，公示件页 200）。俄勒冈司法部新闻稿/列表本档遇到人机验证页，未能取得正文；已对照上档保存页，并以起诉状 PDF 的 Last-Modified 复核。弗吉尼亚州检察长新闻稿可见正文与上档一致（HTML Last-Modified 随请求时刻变化，不作为内容更新依据），[起诉状 PDF](https://www.oag.state.va.us/files/Grok-SpaceX-Complaint-As-Filed.pdf) Last-Modified 仍为 **14:42:20 GMT**；[俄勒冈州起诉状 PDF](https://www.doj.state.or.us/wp-content/uploads/2026/11/ODOJ-Grok-Complaint-Final-Submitted-2026-11-22.pdf) Last-Modified 仍为 **15:24:38 GMT**，Content-Length 432399，与上档相同。联邦公报 Public Inspection API（11/24 available_on）本档返回 **500**，改核 [2026-23936 公示页](https://www.federalregister.gov/public-inspection/2026-23936/loyalty-and-the-exclusive-purpose-rule-in-selecting-plan-investments-and-exercising-shareholder)（Filed 11/23 8:45 am、Scheduled Publication 11/24）。Exa 本档未用。

股票池：持仓 4 + 选股 64 + 关注（本档不可用），去重 **67**（重叠：持仓∩选股 SPCX）。关注列表暂不可用。

---

## 1. 宏观

1. **【续，只记不抬】美国劳工部修订受托规则提案**：上档已记录劳工部 EBSA [新闻稿 26-1721-NAT](https://www.dol.gov/newsroom/releases/ebsa/ebsa20261123)（署期 11 月 23 日）及 [Public Inspection 2026-23936](https://www.federalregister.gov/public-inspection/2026-23936/loyalty-and-the-exclusive-purpose-rule-in-selecting-plan-investments-and-exercising-shareholder)。本档公示页仍写明 Filed **11/23/2026 8:45 am**、Scheduled Publication **11/24/2026**；11/23《联邦公报》约 91 条例行文件中仍未见该条。劳工部正文页本档 HTTP 403，新闻列表仍列出该标题。此为拟议规则、尚未生效，**续、不作为重大宏观抬升、不短推**。

2. **【续，只记不抬】财政部「经济放逐」行动 sb0699 / sb0698**：官方 `datetime=2026-11-23T18:00:00Z`（**13:00:00 ET**）已由上档记录，不在本窗。本档财政部新闻列表最新两条仍为 [sb0699](https://home.treasury.gov/news/press-releases/sb0699) 与 [sb0698](https://home.treasury.gov/news/press-releases/sb0698)，未见 13:35 ET 之后的新官方稿。**续、不抬**。

3. **【续，不重抬】英伟达董事会恢复黄仁勋职务的 8-K**：第一档已 SHORT（Accepted 08:57:54 ET，accession 0001045810-26-000090）。本窗无新的英伟达 8-K；英伟达新闻室仍置顶已报稿 [NVIDIA Board Reinstates Jensen Huang as President, CEO and Board Director](https://nvidianews.nvidia.com/news/nvidia-board-reinstates-jensen-huang-as-president-ceo-and-board-director)。CNBC / Yahoo 本窗大量跟进稿（如约 14:19 ET「Tech stocks rally after Nvidia board approves Jensen Huang's return as CEO」、约 14:12–14:39 ET 的复职与行情评论）均为已报事件的媒体跟踪，**续、不重抬**。

4. **【本窗媒体，只记不抬】CNBC：Jay Clayton 被指定为代理国家网络安全总监**：Finnhub general 与 CNBC RSS 约 **14:12 ET** 条目「DNI Jay Clayton tapped as acting national cyber director」（[CNBC](https://www.cnbc.com/2026/11/23/jay-clayton-cyber-director-kirsten-davies-trump.html)，article:published_time **2026-11-23T19:12:49Z**）。本档白宫简报室可见条目仍为已报的火鸡赦免投票公告、ICYMI 航空运行稿等，**未见**与该人事安排对应的白宫官方稿。此为媒体人事报道，不是联储政策声明或 CPI/NFP/FOMC 打印，**只记、不作为重大宏观抬升、不短推**。同窗 general 另有约 14:08 ET「ESPN, NFL to show Super Bowl 61 in Imax theaters」、约 13:52 ET 英伟达期权策略评论，均不够抬。

5. **【续】白宫已报稿**：简报室仍见 [Voting Begins for the 2026 National Thanksgiving Turkey Pardon Ceremony](https://www.whitehouse.gov/releases/2026/11/voting-begins-for-the-2026-national-thanksgiving-turkey-pardon-ceremony/) 与 ICYMI 航空运行稿（11/23），已报 = **续、只记不抬**。

6. **联储 / 数据日历**：Fed press_all、press_monetary、speeches 本窗 **0** 条新官方条目；11/23 政策/讲稿探测页仍为 404；已报的 cook20261120a、waller20261120a、other20261120a/b 仍 200。Barr 11/20 14:15 讨论稿仍 404，不预判。无新的 CPI/NFP/FOMC 打印。11/23《联邦公报》约 91 条例行文件不另抬。

---

## 2. 持仓与公司

1. **【持仓】SPCX** · **州检诉讼续，无新的官方节点**。第四档已 SHORT：俄勒冈与弗吉尼亚州检对含 Space Exploration Technologies Corp.（及 SpaceX Super Intelligence Corp./LLC、X Corp.）的消费者保护诉讼。本档复核：[弗吉尼亚州起诉状](https://www.oag.state.va.us/files/Grok-SpaceX-Complaint-As-Filed.pdf) Last-Modified 仍为 **14:42:20 GMT**；[俄勒冈州起诉状 PDF](https://www.doj.state.or.us/wp-content/uploads/2026/11/ODOJ-Grok-Complaint-Final-Submitted-2026-11-22.pdf) Last-Modified 仍为 **15:24:38 GMT**、Content-Length 432399，与上档相同。弗吉尼亚州检察长新闻稿可见正文与上档一致（页面 Last-Modified 随请求时刻变化，不作为内容更新）。俄勒冈司法部新闻页本档为人机验证，未能新取正文。spacex.com/updates 仍 **403**，本窗无 SPCX 8-K，亦未见发行人官网正式回应。指控尚未经法院认定。Finnhub 持仓窗内 **0** 条。Yahoo / Google News 本窗为第三方评论（如欧洲转向 Starlink 的意见稿、Jefferies 启动覆盖 $210 目标价续、马斯克算力相关转述），**不以媒体稿代替官方、不另抬**。Yahoo 约 14:44 ET 报 **$134.04（+4.89%）**，日内高/低约 141.86 / 133.83；Finnhub 约 14:43:47 ET 报 133.92 / 前收 127.79（+4.80%）。较上档约 13:38 ET 的 135.88（+6.33%）继续回落。价量单独不够抬。

2. **【持仓】INTC** · 本窗 **无 8-K**。英特尔新闻室 HTTP 200，列表仍见 11/23「Viettel Turns Complex Data Into Real-time Insight」客户案例（[新闻室链接](https://www.intel.com/content/www/us/en/newsroom/news/artificial-intelligence/viettel-real-time-operational-insights.html)），官方日期仍为上档已记的 **03:00 ET**，不在本窗，**续、不作为新硬事件、不抬**。Finnhub 持仓窗内 **0** 条。Yahoo 本窗条目为杠杆 ETF / 板块跟涨评论。newsroom.intel.com 与 releases URL 本档 **403**。Yahoo 约 14:44 ET 报 **$58.05（+13.20%）**，日内高/低约 59.52 / 56.66；Finnhub 约 14:43:47 ET 报 58.06 / 前收 51.28（+13.22%）。价量单独不够抬。

3. **【持仓】NOK** · Finnhub 本窗 0 条，本窗无新申报。诺基亚新闻室 / 新闻稿页 HTTP 200，可见日期最晚仍为 **11 月 18 日**（「Nokia powers CMC Networks’ EMEA-R corridor…」，09:00 AM Europe/Amsterdam），已报稿 = **续**；未见可核到位于本窗内的新官方发布时间。Yahoo RSS 本窗 0 条。Yahoo 约 14:44 ET 报 **$7.541（+9.61%）**，日内高/低约 7.715 / 7.50；Finnhub 约 14:43:46 ET 报 7.55 / 前收 6.88（+9.74%）。价量单独不够抬。

4. **【持仓】IBKR** · Finnhub 本窗 0 条，本窗无新申报。IR 页 HTTP **200**，首页可见的最新财报仍为 **11 月 2 日**「Interactive Brokers Group Reports Third Quarter 2026…」，未见 11/23 新新闻稿。press URL 仍 **403**。Yahoo RSS 本窗 0 条。Yahoo 约 14:43 ET 报 **$76.74（+7.80%）**，日内高/低约 78.06 / 75.70；Finnhub 约 14:43:37 ET 报 76.71 / 前收 71.19（+7.75%）。价量单独不够抬。

### 选股（摘记）

- **NVDA（选股，非持仓）**：见宏观第 3 条，本窗无新的官方硬事件，**续、不重抬**。Yahoo 约 14:44 ET 报 **$164.04（+30.67%）**。
- **AMZN（选股，非持仓）**：本档首次核到 About Amazon 官方稿 [Amazon to purchase Decart's AI optimization technology to advance chip and model innovation for customers](https://www.aboutamazon.com/news/company-news/amazon-decart-ai-optimization)，`article:published_time` **2026-11-23T13:46:59.474Z = 08:46:59 ET**，落在第一档窗口、早于本窗；CNBC RSS 约 **14:34 ET** 才出现媒体条目（对应稿 URL 本档 404）。官方时刻不在本窗，**不按本窗新硬事件抬升**，亦非持仓标的。press.aboutamazon.com 列表未见该条。另：AMZN 例行 **Form 144** Accepted **13:36 ET**（[0001959173-26-008213](https://www.sec.gov/Archives/edgar/data/1018724/000195917326008213/0001959173-26-008213-index.htm)）已由上档记为取样缓冲，本档标续，不够抬。
- 其他芯片与云（选股，不抬持仓）：开盘后约第六小时普遍仍较周五大涨但自高位回落，例如 AMD Yahoo 约 447.27（+5.39%）、MU 约 701.86（+18.06%）、TSLA 约 385.82（+11.57%）。本窗未见与已报英伟达 8-K 或 SPCX 诉讼同级的新发行人硬声明，**不另抬**。
- **JPM（选股，非持仓）**：本窗续有例行 **424B2** 定价补充（19 份，约 13:46–14:31 ET），例如 Accepted 14:31 ET 见 [0001918704-26-036545](https://www.sec.gov/Archives/edgar/data/19617/000191870426036545/0001918704-26-036545-index.htm)，不够抬。
- 关注列表本档暂不可用，无超出持仓的新关注代码可报。

### SEC EDGAR（11/23 约 13:35 ET – 约 14:40 ET；检索上沿用至 14:55 ET）

读取 **67/67**，窗内命中 **20**，取样缓冲 **0**，**持仓新申报 0**。其中 JPM 例行 **424B2** **19** 份（约 13:46–14:31 ET），例如 Accepted 13:46 ET 见 [0001918704-26-036524](https://www.sec.gov/Archives/edgar/data/19617/000191870426036524/0001918704-26-036524-index.htm)、Accepted 14:31 ET 见 [0001918704-26-036545](https://www.sec.gov/Archives/edgar/data/19617/000191870426036545/0001918704-26-036545-index.htm)；AMZN 例行 **Form 144** 1 份（Accepted 13:36 ET，上档已记为缓冲，见 [0001959173-26-008213](https://www.sec.gov/Archives/edgar/data/1018724/000195917326008213/0001959173-26-008213-index.htm)）。无持仓 8-K / 6-K / 10-Q，亦无新的英伟达 8-K 或 SPCX 申报。

### 行情样本（Yahoo chart，个股/股指约 14:43–14:44 ET，略晚于窗止 14:40:27、取样缓冲已标明；期货/油价约 14:34 ET；VIX / TNX 约 14:29 ET；相对周五收盘。Finnhub 持仓报价约 14:43:37–14:43:47 ET，取样缓冲已标明：IBKR 76.71、INTC 58.06、NOK 7.55、SPCX 133.92，与 Yahoo 最后一笔略有差异）

| 代码 | Yahoo | 涨跌 | 日内高/低 |
| --- | ---: | ---: | --- |
| IBKR | 76.74 | +7.80% | 78.06 / 75.70 |
| INTC | 58.05 | +13.20% | 59.52 / 56.66 |
| NOK | 7.541 | +9.61% | 7.715 / 7.50 |
| SPCX | 134.04 | +4.89% | 141.86 / 133.83 |
| NVDA | 164.04 | +30.67% | 171.50 / 156.93 |
| ^GSPC | 7229.39 | +4.62% | 7295.60 / 7152.66 |
| ^IXIC | 24037.04 | +6.28% | 24353.65 / 23794.96 |
| ^DJI | 49589.55 | +3.00% | 49810.26 / 49033.31 |

### 结论与推送

- material_new_holding_event = **false**（SPCX 州检诉讼无新的官方节点，起诉状 Last-Modified 未变，无 8-K、无官网回应，**续、不重抬**；Finnhub 持仓窗内 0 条，genuine 0；INTC / NOK / IBKR 本窗无新官方硬事件；价量单独不够抬。）
- major_macro = **false**（劳工部受托规则提案与财政部 13:00 ET 伊朗影子银行行动均已由上档记录，本窗无新官方节点，**续、只记不抬**；CNBC 14:12 ET Jay Clayton 代理国家网络安全总监为媒体人事报道，白宫简报室未见对应官方稿，不按重大宏观抬升；第一档已 SHORT 的英伟达 8-K **续、不重抬**；白宫已报 ICYMI 航空运行稿与火鸡赦免投票公告续、只记不抬；Barr 11/20 14:15 讨论稿仍 404，不预判；联邦公报当日例行文件不另抬。选股 AMZN 官方 Decart 技术购买稿的发布时刻为 08:46:59 ET，不在本窗，不抬宏观、亦非持仓。）
- 推送：**静默**（写报告并推送 claude/reports，**不向峰哥短推**）。本档部分降级原因见数据源状态（两端机器离线、持仓快照、关注列表暂不可用、选股本地副本未现场复核、部分官网 403、俄勒冈司法部门户本档人机验证、劳工部 EBSA 正文页本档 403、CNBC 11/23 live 页 404、Yahoo BRK.B 404、联邦公报 Public Inspection API 500、Finnhub 公司新闻索引本窗无新条目、Yahoo 与 Finnhub 报价取样略晚于窗止，已在文中标明）。

# 盘中新闻 · 2026-11-23（#134 · 模式：盘中定时 · 第五档 · 部分降级 · 静默）

数据时间（美东）：**2026-11-23 约 12:39 ET – 约 13:35 ET**（港时约 **01:39 HKT – 02:35 HKT 11/24**；本档触发 **2026-11-23T18:35:20.756Z ≈ 13:35:20 ET / 02:35:20 HKT**，较 :34 目标约 **晚 1 分 20 秒**；与 OBS-036 同类，**仍是盘中第五档，timing exact / lateMinutes 约 1，勿改 cron**；**周一盘中第五档**（感恩节缩短交易周的常规周一交易日）；**美东冬令时 EST=UTC−5**。上档盘中第四档已覆盖 11/23 约 11:39 ET – 约 12:39 ET，那段已报项本档一律标「续」，**勿再抬、勿再短推**。窗止以触发时刻为准；取样：Yahoo 个股/股指约 **13:37–13:38 ET**（略晚于窗止 13:35:20，落在取样缓冲，已标明），股指期货与油价约 **13:28 ET**，VIX / 10 年期约 **13:23 ET**，Finnhub 报价约 **13:38:23–13:38:41 ET**（取样缓冲，已标明），官方页约 **13:38–13:41 ET**，EDGAR 与 Finnhub 公司新闻检索上沿至 13:50 ET，分类以触发 13:35:20 ET 为窗止。）
行情状态：文中价位、涨跌幅为 Yahoo Finance 公开页 / Finnhub quote 口径，**非** Gateway 持仓估值。个股与股指相对**周五 RTH 收盘**计算。本窗为开盘后约第五小时；**价量单独不够抬**。相对上档约 12:40 ET 样本，主要股指与持仓股仍较周五大涨，但自日内高位略有回落，只作市场背景，**不另抬**。
上次运行：intraday_news = 2026-11-23T17:39:05.223Z（11/23 盘中第四档，**SHORT** · 首次核到俄勒冈与弗吉尼亚州检对含 SpaceX 主体的消费者保护诉讼，**本窗起点**；后续档标续，除非出现新的官方节点）；premarket_news = 2026-11-23T13:34:26.807Z（11/23 盘前，**SILENT**）；intraday_range = 2026-11-21 05:00 HKT 收盘后区间（ok_degraded，基于 11/20 周五收盘、供 11/23 周一，**SILENT**）

数据源状态：
- MacBook ❌ **离线**（machineId 6720f21c-…），Mac mini ❌ **离线**（machineId 072d4fa3-…；iPhone Duo 亦离线）→ **不要硬连**。持仓股数沿用 **2026-10-10 05:07 HKT** 快照（IBKR 3.5761 / INTC 401 / NOK 11010 / SPCX 1，STK；无期权行）；**不能把空持仓当成已清仓**；**快照后若有成交，股数可能不准**。本档 ListMachines 于约 02:35 HKT 11/24 当场再查，两端仍离线。
- 关注列表 ❌ **暂不可用**（两端机器离线，未读取 HMAC /assistant/v1/watchlist）。上次成功为 2026-11-21 05:09 HKT，当时 follow 空、watch=NOK（NOK 已在持仓）；**本档不以该缓存当作本档已读**。
- 选股：64 只，沿用本地副本（MacBook /Users/yongqian/ibkr-engine/config/stock_picks.json，generated_at 2026-10-04，sha256 dad4b148699bfd8cf231ba7a05257e34f2fe761fb0edb6b197fbc082f4860a40）；本档机器离线，**未现场复核**。宇宙去重 **67**。
- Finnhub ✅（本档使用盒子既有临时密钥完成读取，密钥**未写入工作目录/仓库**；两端机器离线，未从钥匙串现场复核）：company-news **67/67**、fail 0、calls **102**（67 只 + 7 个代码 429 补拉 + general 1 + 持仓/对照报价；429 补拉计数含重试次数）；检索上沿至 13:50 ET，分类以触发 13:35:20 ET 为窗止；本窗公司新闻命中 **26**（持仓窗内 **3**，均为 SPCX 第三方稿，**genuine 0**）；general **0**。源站公司新闻索引最晚约 **12:55 ET**（较上档本窗无新条目已前移）。曾 429 后补成功：VST、WAL、WMT、WPM、XEL、XOM、ZION。
- SEC EDGAR ✅ **67/67**（UA「ibkrAI research albert@example.com」；受理时间转 EST）：检索上沿用至 13:50 ET；窗内（至 13:35:20 ET）命中 **11**，取样缓冲 **1**（AMZN 例行 Form 144，Accepted 13:36 ET）；**持仓新申报 0**。窗内 8 条为 JPM 例行 **424B2**，3 条为选股 AMZN 例行 **Form 144 / 144/A**，见下。本窗无新的英伟达 8-K，亦无 SPCX / INTC / NOK / IBKR 新申报。
- 补充：CNBC / Fed RSS（press_all / press_monetary / speeches 本窗 **0** 条新官方条目；CNBC Top/Tech/Markets 有媒体稿，见宏观与持仓）；Yahoo Finance chart / 期货公开价（**BRK.B Yahoo 代码 404**，其余 **77/78** 成功）、Yahoo/Google News RSS、联邦公报 API、持仓官网新闻室、英伟达新闻室、白宫简报室、劳工部新闻稿、财政部新闻稿。spacex.com/updates HTTP **403**；newsroom.intel.com 与英特尔 releases URL **403**（intel.com 新闻室 200）；IBKR IR 本档 HTTP **200**（上档为 403），press URL 仍 **403**；商务部新闻/新闻稿、普查局、BLS 首页与日程、特斯拉 IR **403**；CNBC 11/23 live / 日页 URL **404**（11/22 live 页 200）。11/23 联储 monetary / other / bcreg / enforcement 及 Powell / Williams / Warsh / Jefferson / Kashkari / Barr / Bowman / Hammack / Musalem / Schmid 探测页本档均为 **404**（已存在的 cook20261120a.htm、waller20261120a.htm、other20261120a.htm、other20261120b.htm 仍为 **200**，均属已报）。本档联邦公报 11/23 条目仍为前档已记的约 **91** 条例行文件，**不是新的该类宏观打印**。另复核：[弗吉尼亚州检察长新闻稿](https://www.oag.state.va.us/media-center/news-releases/jay-jones/3162-attorneys-general-jones-and-rayfield-file-suit-against-spacex-parent-company-of-x-xai-and-grok-over-creation-and-promotion-of-child-exploitation-and-non-consensual-images-on-platform)、[弗吉尼亚州起诉状](https://www.oag.state.va.us/files/Grok-SpaceX-Complaint-As-Filed.pdf)（Last-Modified 仍为 14:42:20 GMT，与上档相同）、[俄勒冈州司法部新闻稿](https://www.doj.state.or.us/media-home/news-media-releases/ag-rayfield-takes-legal-action-against-grok-for-failing-to-block-child-exploitation/)、[俄勒冈州起诉状 PDF](https://www.doj.state.or.us/wp-content/uploads/2026/11/ODOJ-Grok-Complaint-Final-Submitted-2026-11-22.pdf)（Last-Modified 仍为 15:24:38 GMT，Content-Length 432399，与上档相同）。Exa 本档未用。

股票池：持仓 4 + 选股 64 + 关注（本档不可用），去重 **67**（重叠：持仓∩选股 SPCX）。关注列表暂不可用。

---

## 1. 宏观

1. **【本窗新官方，只记不抬】美国劳工部提出修订受托规则，重申 ERISA「唯一目的」条款**：劳工部雇员福利安全管理局（EBSA）[新闻稿](https://www.dol.gov/newsroom/releases/ebsa/ebsa20261123)署期 **2026 年 11 月 23 日**（Release Number **26-1721-NAT**），称「today issued」拟议修订投资职责规则，以澄清《雇员退休收入保障法》（ERISA）下的忠实义务。官方摘要写明：拟议规则旨在结束长达 32 年的不确定性，即受托人在退休计划投资中是否可考虑非财务因素，包括环境、社会与治理（ESG）以及多元化、公平与包容（DEI）；提案给出忠实义务的肯定表述，称 ERISA 要求计划受托人仅为计划参与者和受益人的利益行事，且唯一目的是提供退休收入或计划下的财务利益。劳工部长 Keith Sonderling 官方引述称，提案明确受托人必须「solely in the financial interests of workers and retirees」做投资决定，「not to advance political or social agendas」。若最终定稿，提案还将加强对受托人股东参与和代理投票的约束，避免为 ESG/DEI 目的影响公司行为；并拟取消「平局打破」（tiebreaker）测试和「参与者偏好」条款。官方写明拟议规则将刊登于 **11 月 24 日**《联邦公报》，公布后 60 日内征求公众意见。配套公示件见 [Public Inspection 2026-23936](https://www.federalregister.gov/public-inspection/2026-23936/loyalty-and-the-exclusive-purpose-rule-in-selecting-plan-investments-and-exercising-shareholder)（Loyalty and the Exclusive Purpose Rule in Selecting Plan Investments and Exercising Shareholder Rights）。劳工部页面未给出精确到分钟的发稿时刻；CNBC RSS 本窗 **13:14 ET** 有相关媒体条目「Trump administration proposes rule that could curb ESG investing in 401(k)s」。11/23《联邦公报》已出的约 91 条例行文件中**未见**该条（与「将登 11/24 版」一致）。本档为流水线首次核到该官方新闻稿。此为拟议规则、尚未生效，亦非联储政策声明或 CPI/NFP/FOMC 类数据打印，**只记、不作为重大宏观抬升、不短推**。

2. **【本窗新官方，只记不抬】财政部「经济放逐」行动两项 13:00 ET 官方稿：制裁伊朗影子银行网络，并公布 FinCEN 趋势分析**：财政部新闻列表官方 `datetime=2026-11-23T18:00:00Z`（**13:00:00 ET**），落入本窗。  
   - [sb0699 · Operation Economic Outcast Disrupts Iran’s Global Shadow Banking Networks](https://home.treasury.gov/news/press-releases/sb0699)：财政部称，作为 Operation Economic Outcast 的一部分，「Today」制裁 **二十余家**伊朗兑换所、前台公司及关键人员；依据包括 E.O. 13902（伊朗金融等行业）、经修订的 E.O. 13224（反恐）等。官方点名包括伊朗境内 Rahbar Bazargani Nesim Baharan Qeshm Company（Bank Sarmayeh 的 rahbar 公司）及其高管、Mina Fashki and Partners Exchange / Mellat Exchange，以及迪拜、土耳其、香港等地多家前台公司；并指定 Iran Center for Exchange of Currency and Gold。被指定或封锁人员在美国境内或由美国人持有/控制的财产将被冻结。该行动于 2026-08-24 由财政部长 Bessent 宣布的同一行动框架内，11/20 已有相关官方稿（「Targets Corrupt Regime Insiders…」）= **前稿为续，本条为该行动的新一轮指定**。  
   - [sb0698 · Treasury Identifies Nearly $15 Billion in Potential Iranian Shadow Banking](https://home.treasury.gov/news/press-releases/sb0698)：FinCEN 新一期 Financial Trend Analysis 识别 **约 147 亿美元**（2025 年 1 月至 2026 年 8 月）可能与伊朗影子银行相关的金融活动。官方写明最常见资金路径包括：中国内地银行至阿联酋银行约 **26 亿美元**、新加坡至阿联酋约 **9.81 亿美元**、英国至阿联酋约 **9.22 亿美元**；并提示马绍尔群岛与英属维尔京群岛注册公司被利用的风险。标题中的「近 150 亿美元」对应正文约 147 亿美元，「潜在」为官方用词，并非已确认的已制裁金额。  
   两项均为财政部/FinCEN/OFAC 官方执法与分析稿，不是联储货币政策或主要宏观数据打印，**只记、不作为重大宏观抬升、不短推**。油价本窗约 **WTI −2.84% / Brent −2.83%**（期货约 13:28 ET），价量单独不够抬，且不能把油价变动归因于上述稿件。

3. **【续，不重抬】英伟达 8-K：董事会恢复黄仁勋总裁、CEO 与董事职务**：已由 11/23 第一档 **SHORT**。Form 8-K Accession [0001045810-26-000090](https://www.sec.gov/Archives/edgar/data/1045810/000104581026000090/0001045810-26-000090-index.htm) Accepted **08:57:54 ET**，Item 5.02/9.01。本档英伟达新闻室最新仍是同一份 **November 23, 2026**「NVIDIA Board Reinstates Jensen Huang as President, CEO and Board Director」，另有同日节日博客「Merry Making: Play, Build and Create With NVIDIA Technologies This Holiday Season」，**未见本窗新的职务变动或后续官方 8-K**。本窗 EDGAR 无新的英伟达申报。CNBC / Yahoo 本窗多条跟进（含约 13:00–13:22 ET 的行情直播稿、分析师上调，以及 Yahoo 约 13:12 / 13:26 ET「Huang to testify before U.S. Senate on Dec. 3」类标题）；**未见参议院委员会官网通知，亦未见英伟达新闻室就此发稿**，不以媒体稿代替官方，**不另抬**。上档已记的总统对 CNBC 口头表态（无白宫书面稿）= **续、不重抬**。Yahoo 约 13:38 ET 报 **$164.60（+31.12%）**，日内高/低约 171.50 / 156.93；Finnhub 约 13:38:41 ET 报 164.72 / 前收 125.53（+31.22%）。价量单独不够抬。

4. **【无新打印】联储**：press_all / press_monetary / speeches RSS 本窗 **0** 条新官方条目。最新仍为 11/20 的 College Fed Challenge 获奖公告、高级财务官准备金调查、Cook「The U.S. Economy in Global Context」与 Waller 开场白，以及更早的 10/28 FOMC 纪要等，均已报 = **续**。11/23 讲稿探测页仍 404；Barr 11/20 14:15 讨论官网稿仍 404，**不预判、不抬**。GDPNow 仍为已报的 11/18 口径、下次约 11/25，无新打印点。

5. **【续，只记不抬】白宫简报室**：仍见 11/23 ICYMI 航空运行保障稿与「Voting Begins for the 2026 National Thanksgiving Turkey Pardon Ceremony」，已由前几档记录，**不重抬**。未见本窗新的白宫书面政策声明。11/20 的行政特权/联邦合同事实清单不在本窗。

6. **【续，只记不抬】联邦公报 11/23**：仍为前档已记的约 **91** 条例行文件（空域、FCC、ITC、FTZ 等），本档 newest API 未见新的劳工部受托规则（该提案官方称将登 11/24 版）。**不另抬**。

---

## 2. 持仓与公司

1. **【持仓 · 续，不重抬】SPCX** · 俄勒冈与弗吉尼亚州检对含 Space Exploration Technologies Corp. 主体的消费者保护诉讼，已由 11/23 第四档 **SHORT**。本档复核：两份起诉状 Last-Modified 与文件大小均与上档相同（弗吉尼亚 14:42:20 GMT / 810,842 字节；俄勒冈 15:24:38 GMT / 432,399 字节）；弗吉尼亚州检察长新闻列表置顶仍是同一篇诉讼稿，未见新的立案进展、新案号或追加声明。本窗 **无 SPCX 8-K**，`spacex.com/updates` 仍 **403**，未见发行人官网回应。指控尚未经法院认定。无新的官方节点，**续、不重抬、不短推**。  
    - Finnhub 持仓窗内 **3** 条，均为 Yahoo 第三方稿（约 12:55 ET Jefferies 给予买入评级与 210 美元目标价、约 12:53 ET 特斯拉并购委员会/Cybercab 评论、约 12:47 ET Dan Loeb 组合名单），**genuine 0**；Jefferies 启动覆盖已由上档记录为非官方硬事件，**续、不另抬**。Google News 约 12:58 ET 有「Britain says SpaceX restrictions in Ukraine ‘dented confidence and trust’」媒体转述，本档未见英国政府官网原文，且 Starlink / 乌克兰限制线此前已报，**不以媒体稿代替官方、不另抬**。  
    - Yahoo 约 13:38 ET 报 **$135.88（+6.33%）**，日内高/低约 141.86 / 135.23；Finnhub 约 13:38:40 ET 报 135.91 / 前收 127.79（+6.35%）。较上档约 12:40 ET 的 136.11（+6.51%）略回。价量单独不够抬。

2. **【持仓】INTC** · 本窗 **无 8-K**。英特尔新闻室 HTTP 200，列表仍见 11/23「Viettel Turns Complex Data Into Real-time Insight」客户案例（[新闻室链接](https://www.intel.com/content/www/us/en/newsroom/news/artificial-intelligence/viettel-real-time-operational-insights.html)），官方 newsroom_date 仍为上档已记的 **03:00 ET**，不在本窗，**续、不作为新硬事件、不抬**。Yahoo 本窗条目多为芯片板块跟涨评论。newsroom.intel.com 与 releases URL 本档 **403**。Finnhub 持仓窗内 **0** 条。Yahoo 约 13:38 ET 报 **$58.08（+13.25%）**，日内高/低约 59.52 / 56.66；Finnhub 约 13:38:41 ET 报 58.10 / 前收 51.28（+13.30%）。价量单独不够抬。

3. **【持仓】NOK** · Finnhub 本窗 0 条，本窗无新申报。诺基亚新闻室 / 新闻稿页 HTTP 200，可见日期最晚仍为 **11 月 18 日**（「Nokia powers CMC Networks’ EMEA-R corridor…」，09:00 AM Europe/Amsterdam），已报稿 = **续**；未见可核到位于本窗内的新官方发布时间。Yahoo RSS 本窗 0 条。Yahoo 约 13:38 ET 报 **$7.58（+10.10%）**，日内高/低约 7.715 / 7.50；Finnhub 约 13:38:41 ET 报 7.58 / 前收 6.88（+10.17%）。价量单独不够抬。

4. **【持仓】IBKR** · Finnhub 本窗 0 条，本窗无新申报。IR 页本档 HTTP **200**（上档为 403），首页可见的最新财报仍为 **11 月 2 日**「Interactive Brokers Group Reports Third Quarter 2026…」，未见 11/23 新新闻稿。press URL 仍 **403**。Yahoo RSS 本窗 0 条。Yahoo 约 13:38 ET 报 **$76.66（+7.68%）**，日内高/低约 78.06 / 75.70；Finnhub 约 13:38:23 ET 报 76.69 / 前收 71.19（+7.73%）。价量单独不够抬。

### 选股（摘记）

- **NVDA（选股，非持仓）**：见宏观第 3 条，本窗无新的官方硬事件，**续、不重抬**。
- 其他芯片与云（选股，不抬持仓）：开盘后约第五小时普遍仍较周五大涨，例如 AMD Yahoo 约 453.09（+6.76%）、MU 约 703.51（+18.33%）、TSLA 约 386.92（+11.88%）。Finnhub 窗内另有 CRWV / NBIS 等跟涨评论稿，均为价量或板块跟涨，本窗未见与已报英伟达 8-K 或 SPCX 诉讼同级的新发行人硬声明，**不另抬**。
- **JPM（选股，非持仓）**：本窗续有例行 **424B2** 定价补充（8 份，约 12:39–13:10 ET），不够抬。
- **AMZN（选股，非持仓）**：窗内例行 **Form 144 / 144/A** 3 份（Accepted 12:44、13:15、13:31 ET），另 1 份 Form 144 Accepted **13:36 ET** 为取样缓冲，不够抬。
- 关注列表本档暂不可用，无超出持仓的新关注代码可报。

### SEC EDGAR（11/23 约 12:39 ET – 约 13:35 ET；检索上沿用至 13:50 ET）

读取 **67/67**，窗内命中 **11**，取样缓冲 **1**，**持仓新申报 0**。其中 JPM 例行 **424B2** **8** 份（约 12:39–13:10 ET），例如 Accepted 13:10 ET 见 [0001213900-26-123071](https://www.sec.gov/Archives/edgar/data/19617/000121390026123071/0001213900-26-123071-index.htm)；AMZN 例行 **Form 144 / 144/A** 窗内 3 份、缓冲 1 份（缓冲 Accepted 13:36 ET，见 [0001959173-26-008213](https://www.sec.gov/Archives/edgar/data/1018724/000195917326008213/0001959173-26-008213-index.htm)）。无持仓 8-K / 6-K / 10-Q，亦无新的英伟达 8-K 或 SPCX 申报。

### 行情样本（Yahoo chart，个股/股指约 13:37–13:38 ET，略晚于窗止 13:35:20、取样缓冲已标明；期货/油价约 13:28 ET；VIX / TNX 约 13:23 ET；相对周五收盘。Finnhub 持仓报价约 13:38:23–13:38:41 ET，取样缓冲已标明：IBKR 76.69、INTC 58.10、NOK 7.58、SPCX 135.91，与 Yahoo 最后一笔略有差异）

| 代码 | Yahoo | 涨跌 | 日内高/低 |
| --- | ---: | ---: | --- |
| IBKR | 76.66 | +7.68% | 78.06 / 75.70 |
| INTC | 58.08 | +13.25% | 59.52 / 56.66 |
| NOK | 7.58 | +10.10% | 7.715 / 7.50 |
| SPCX | 135.88 | +6.33% | 141.86 / 135.23 |
| NVDA | 164.60 | +31.12% | 171.50 / 156.93 |
| ^GSPC | 7245.05 | +4.84% | 7295.60 / 7152.66 |
| ^IXIC | 24129.27 | +6.68% | 24353.65 / 23794.96 |
| ^DJI | 49658.66 | +3.14% | 49810.26 / 49033.31 |

### 结论与推送

- material_new_holding_event = **false**（SPCX 州检诉讼无新的官方节点，起诉状 Last-Modified 未变，无 8-K、无官网回应，**续、不重抬**；Finnhub 持仓 3 条均为第三方软稿，genuine 0；INTC / NOK / IBKR 本窗无新官方硬事件；价量单独不够抬。）
- major_macro = **false**（本窗有两项新的官方政策/执法稿，但均不按重大宏观抬升：劳工部 ERISA 受托规则**拟议**修订，将登 11/24《联邦公报》、60 日征求意见；财政部 13:00 ET 对伊朗影子银行的 OFAC 指定与 FinCEN 趋势分析属既有「经济放逐」行动的新一轮执法/分析，不是联储政策声明或 CPI/NFP/FOMC 打印。第一档已 SHORT 的英伟达 8-K **续、不重抬**；白宫已报 ICYMI 航空运行稿与火鸡赦免投票公告续、只记不抬；Barr 11/20 14:15 讨论稿仍 404，不预判；联邦公报当日例行文件不另抬。）
- 推送：**静默**（写报告并推送 claude/reports，**不向峰哥短推**）。本档部分降级原因见数据源状态（两端机器离线、持仓快照、关注列表暂不可用、选股本地副本未现场复核、部分官网 403、CNBC 11/23 live 页 404、Yahoo BRK.B 404、Yahoo 与 Finnhub 报价取样略晚于窗止，已在文中标明）。

---

生成：2026-11-24 约 02:50 HKT · #134 盘中新闻第五档（定时·部分降级·MacBook 与 Mac mini 离线·持仓快照·关注列表暂不可用·Finnhub 67/67·EDGAR 67/67·静默） · 只读

只报事实，不构成买卖建议。

---
# 盘中新闻 · 2026-11-23（#134 · 模式：盘中定时 · 第四档 · 部分降级 · 短推）

数据时间（美东）：**2026-11-23 约 11:39 ET – 约 12:39 ET**（港时约 **00:39 HKT – 01:39 HKT 11/24**；本档触发 **2026-11-23T17:39:05.223Z ≈ 12:39:05 ET / 01:39:05 HKT**，较 :34 目标约 **晚 5 分 5 秒**；与 OBS-036 同类，**仍是盘中第四档，timing exact / lateMinutes 约 5，勿改 cron**；**周一盘中第四档**（感恩节缩短交易周的常规周一交易日）；**美东冬令时 EST=UTC−5**。上档盘中第三档已覆盖 11/23 约 10:36 ET – 约 11:39 ET，那段已报项本档一律标「续」，**勿再抬、勿再短推**。窗止以触发时刻为准；取样：Yahoo 个股/股指约 **12:39–12:40 ET**（贴近窗止），股指期货与油价约 **12:30 ET**，VIX 约 **12:24 ET**、10 年期约 **12:25 ET**，Finnhub 报价约 **12:40:43–12:40:46 ET**（略晚于窗止，取样缓冲，已标明），官方页约 **12:39–12:42 ET**，EDGAR 与 Finnhub 公司新闻约同一时段。俄勒冈州检察长新闻稿与弗吉尼亚州立案时间早于本窗，见持仓 SPCX，**本档为流水线首次核对**。）
行情状态：文中价位、涨跌幅为 Yahoo Finance 公开页 / Finnhub quote 口径，**非** Gateway 持仓估值。个股与股指相对**周五 RTH 收盘**计算。本窗为开盘后约第四小时；**价量单独不够抬**。相对上档约 11:41 ET 样本，主要股指与芯片股继续上涨，只作市场背景，**不另抬**。
上次运行：intraday_news = 2026-11-23T16:39:27.971Z（11/23 盘中第三档，**SILENT** · 英伟达 8-K 续不重抬、白宫 ICYMI 航空运行保障稿只记不抬，**本窗起点**）；premarket_news = 2026-11-23T13:34:26.807Z（11/23 盘前，**SILENT**）；intraday_range = 2026-11-21 05:00 HKT 收盘后区间（ok_degraded，基于 11/20 周五收盘、供 11/23 周一，**SILENT**）

数据源状态：
- MacBook ❌ **离线**（machineId 6720f21c-…），Mac mini ❌ **离线**（machineId 072d4fa3-…；iPhone Duo 亦离线）→ **不要硬连**。持仓股数沿用 **2026-10-10 05:07 HKT** 快照（IBKR 3.5761 / INTC 401 / NOK 11010 / SPCX 1，STK；无期权行）；**不能把空持仓当成已清仓**；**快照后若有成交，股数可能不准**。本档 ListMachines 于约 01:39 HKT 11/24 当场再查，两端仍离线。
- 关注列表 ❌ **暂不可用**（两端机器离线，未读取 HMAC /assistant/v1/watchlist）。上次成功为 2026-11-21 05:09 HKT，当时 follow 空、watch=NOK（NOK 已在持仓）；**本档不以该缓存当作本档已读**。
- 选股：64 只，沿用本地副本（MacBook /Users/yongqian/ibkr-engine/config/stock_picks.json，generated_at 2026-10-04，sha256 dad4b148699bfd8cf231ba7a05257e34f2fe761fb0edb6b197fbc082f4860a40）；本档机器离线，**未现场复核**。宇宙去重 **67**。
- Finnhub ✅（本档使用盒子既有临时密钥完成读取，密钥**未写入工作目录/仓库**；两端机器离线，未从钥匙串现场复核）：company-news **67/67**、fail 0、calls **101**（67 只 + 6 个代码 429 补拉 + general 1 + 持仓/对照报价 13；429 补拉计数含重试次数）；检索上沿至 12:50 ET，分类以触发 12:39:05 ET 为窗止；本窗公司新闻命中 **0**（持仓窗内 0，genuine 0）；general **1**（12:24 ET，AMD 在黄仁勋回归后的跟进评论，非宏观、非新官方稿）。源站公司新闻索引本窗无新条目（上档最晚约 10:58 ET，本窗仍未见前移到 11:39 之后）；general 最晚约 **12:24 ET**。持仓相关硬事件改由州检察长官方稿与起诉状核记，见下，**不以 Finnhub 公司新闻 0 条当作无事件**。曾 429 后补成功：VST、WAL、WMT、WPM、XEL、XOM。
- SEC EDGAR ✅ **67/67**（UA「ibkrAI research albert@example.com」；受理时间转 EST）：检索上沿用至 12:50 ET；窗内（至 12:39:05 ET）命中 **8**，取样缓冲 **0**；**持仓新申报 0**；7 条为 JPM 例行 **424B2**，1 条为选股 DUK 例行 **Form 144**（Accepted 12:10:45 ET），见下。本窗无新的英伟达 8-K，亦无 SPCX / INTC / NOK / IBKR 新申报。上档已记的 JPM 424B2（含 11:40:57 ET 那份）= **续**。
- 补充：CNBC / Fed RSS（press_all / press_monetary / speeches 本窗 **0** 条新官方条目；CNBC Top/Tech/Markets 有媒体稿，见宏观与持仓）；Yahoo Finance chart / 期货公开价（**BRK.B Yahoo 代码 404**，其余 **77/78** 成功）、Yahoo/Google News RSS、联邦公报 API、持仓官网新闻室、英伟达新闻室、白宫简报室（见宏观）。spacex.com/updates HTTP **403**；newsroom.intel.com 与英特尔 releases URL **403**（intel.com 新闻室 200）；IBKR IR 与 press URL 本档均 **403**（上档 press 曾为 HTTP 200 但页内站点 404）；商务部新闻/新闻稿、普查局、BLS 首页与日程、特斯拉 IR **403**；CNBC 11/23 live / 日页 URL **404**（11/22 live 页 200）。11/23 联储 monetary / other / bcreg / enforcement 及 Powell / Williams / Warsh / Jefferson / Kashkari / Barr / Bowman / Hammack / Musalem / Schmid 探测页本档均为 **404**（已存在的 cook20261120a.htm、waller20261120a.htm、other20261120a.htm、other20261120b.htm 仍为 **200**，均属已报）。本档联邦公报 11/23 条目与前档已记的约 91 条例行文件同日，**不是新的该类宏观打印**。另核：[弗吉尼亚州检察长新闻稿](https://www.oag.state.va.us/media-center/news-releases/jay-jones/3162-attorneys-general-jones-and-rayfield-file-suit-against-spacex-parent-company-of-x-xai-and-grok-over-creation-and-promotion-of-child-exploitation-and-non-consensual-images-on-platform)、[弗吉尼亚州起诉状](https://www.oag.state.va.us/files/Grok-SpaceX-Complaint-As-Filed.pdf)、[俄勒冈州司法部新闻稿](https://www.doj.state.or.us/media-home/news-media-releases/ag-rayfield-takes-legal-action-against-grok-for-failing-to-block-child-exploitation/)、[俄勒冈州起诉状 PDF](https://www.doj.state.or.us/wp-content/uploads/2026/11/ODOJ-Grok-Complaint-Final-Submitted-2026-11-22.pdf)。Exa 本档未用。

股票池：持仓 4 + 选股 64 + 关注（本档不可用），去重 **67**（重叠：持仓∩选股 SPCX）。关注列表暂不可用。

---

## 1. 宏观

1. **【续，不重抬】英伟达 8-K：董事会恢复黄仁勋总裁、CEO 与董事职务**：已由 11/23 第一档 **SHORT**。Form 8-K Accession [0001045810-26-000090](https://www.sec.gov/Archives/edgar/data/1045810/000104581026000090/0001045810-26-000090-index.htm) Accepted **08:57:54 ET**，Item 5.02/9.01。本档英伟达新闻室最新仍是同一份 **November 23, 2026**「NVIDIA Board Reinstates Jensen Huang as President, CEO and Board Director」，另有同日节日博客「Merry Making…」，**未见本窗新的职务变动或后续官方 8-K**。本窗 EDGAR 无新的英伟达申报。CNBC 本窗 RSS 多条跟进（含「Jensen Huang reinstated… Stock skyrockets」「This establishes a bottom」以及约 12:16 ET 条目「Trump tells CNBC ‘I made the deal’ to reinstate Nvidia’s Jensen Huang」）；该 CNBC 访谈稿 datePublished 为 **2026-11-23T12:40:37+0000（07:40:37 ET，盘前窗）**，dateModified 为 **2026-11-23T16:45:31+0000（11:45:31 ET，落入本窗）**，内容为总统对 CNBC 的口头表述，白宫简报室本窗**仍无**对应书面稿（置顶仍为已报的 ICYMI 航空运行保障稿与火鸡赦免投票公告）。一律视为已报 8-K 的媒体复述或评论，**不另作独立官方源、不重抬**。价量继续上涨是该事件的市场背景，**价量单独不另抬**。
2. **本窗无新的理事会/主席政策立场级讲稿，也无新的货币政策声明**：Fed press_all / press_monetary / speeches RSS 本窗 **0** 条新条目。已存在的 waller20261120a.htm、cook20261120a.htm、other20261120a.htm、other20261120b.htm 仍为 **200**（均已报）；11/20–11/23 其余 Powell / Williams / Warsh / Jefferson / Kashkari / Barr / Bowman / Hammack / Musalem / Schmid 以及 11/23 的 monetary / other / bcreg / enforcement 探测页本档均为 **404**。11/20 14:15 ET 理事 Barr 在 FinRegLab 的讨论，官网稿仍未挂出（barr20261120a.htm 仍 404），**不预判、不抬**。库克讲稿已由 11/20 第四档 SHORT，Waller 开场致辞与 College Fed Challenge 获奖公告已由前档只记不抬，一律 **续、不重抬**。
3. **已 SHORT 或已处理的宏观（续）**：11/23 第一档英伟达恢复职务 8-K（见第 1 条）；库克讲稿 cook20261120a；BIS 临时最终规则 RIN 0694-AK50；杰斐逊 11/19 讲稿；巴尔 11/18 讲稿；10 月 27–28 日 FOMC 纪要；11/16 英伟达去职 8-K；十月 PPI/CPI/NFP、密歇根 11 月终值、高级财务官调查、十月 LEI 等，一律标续。GDPNow 官网仍写 2026:Q4 估值更新日期为 **November 18, 2026**、下次 **November 25, 2026**；纽约联储 Nowcast 本档未见新的可引用打印点。白宫 ICYMI 航空运行保障稿（11:11:31 ET）与火鸡赦免投票公告（09:47:18 ET）已由前档只记不抬，**续、不重抬**。本档白宫简报室置顶仍是这两条 11/23 稿，**无新的总统书面稿**。
4. **11/23 联邦公报例行文件（续，只记不抬）**：前档已记当日约 91 条；本档 API 仍见同类例行通知，**不是**加息/纪要/CPI/PPI 或新的出口管制类宏观规则生效，**只记不抬**。0694-AK50 本档 11/20–11/23 与 newest 检索均未见新节点。
5. **媒体市场稿（只记不抬）**：CNBC 约 12:17 ET 有 CrowdStrike 拟以约 440 亿美元收购 Zscaler 的报道（CRWD / ZS **不在**本例程 67 只股票池），非宏观官方打印，也非持仓/选股发行人官方稿，**不抬**。Yahoo 等另有分析师或基金经理对加息路径的评论，无对应联储官方稿，**不抬**。

---

## 2. 持仓与选股

1. **【持仓 · 本档首次核到的官方硬事件，短推】SPCX**：俄勒冈州检察长 Dan Rayfield 与弗吉尼亚州检察长 Jay Jones **分别**提起消费者保护诉讼，官方起诉状均将 **Space Exploration Technologies Corp.**（得州公司，起诉状中简称 SpaceX）列为被告，同时列出 SpaceX Super Intelligence Corp.、SpaceX Super Intelligence LLC 与 X Corp.。俄勒冈起诉状第 6–7 段写明：SpaceX Super Intelligence Corp.（前称 X.AI Corp.，后称 SpaceXAI Corp.）与 SpaceX Super Intelligence LLC 均为 Space Exploration Technologies Corp. 的间接全资子公司。两州检方指，Grok / X 在对外宣称安全的同时，未能防止生成非自愿性图像（含 NCII）以及儿童性剥削内容（CSAM），并提及所谓 “spicy mode”。**指控尚未经法院认定**。本窗 **无 SPCX 8-K**；spacex.com/updates 仍为 HTTP **403**，未见发行人官网回应。
   - **弗吉尼亚州**：官方起诉状首页盖印 eFiled: 2026NOV23 RICHMOND CITY CC … at 2026NOV23 09:26 CL26006135-00（**09:26 ET，落在第一档窗口**；Uploaded: 2026NOV23 07:06）。案由为《弗吉尼亚消费者保护法》（VCPA, Va. Code § 59.1-196 et seq.）。官方诉请包括：禁令（§ 59.1-203）；向消费者返还相关款项或财产（§ 59.1-205）；吐出违法所得；每项故意违规最高 2,500 美元民事罚金（§ 59.1-206(A)，项数待审）；以及费用与律师费。州检方[新闻稿](https://www.oag.state.va.us/media-center/news-releases/jay-jones/3162-attorneys-general-jones-and-rayfield-file-suit-against-spacex-parent-company-of-x-xai-and-grok-over-creation-and-promotion-of-child-exploitation-and-non-consensual-images-on-platform)标注 Published on: November 23, 2026（页上未给时刻）；起诉状 PDF：[Grok-SpaceX-Complaint-As-Filed.pdf](https://www.oag.state.va.us/files/Grok-SpaceX-Complaint-As-Filed.pdf)（HTTP Last-Modified **14:42:20 GMT = 09:42:20 ET**）。
   - **俄勒冈州**：起诉状落款 **2026 年 11 月 22 日**，案由为《不正当交易行为法》（UTPA, ORS 646.605–646.656），提交穆尔特诺马县巡回法院；诉请包括认定逐项违规、永久禁令、吐出违法所得、按 ORS 646.642(3) 计的民事罚金（金额待审）以及费用。州司法部[新闻稿](https://www.doj.state.or.us/media-home/news-media-releases/ag-rayfield-takes-legal-action-against-grok-for-failing-to-block-child-exploitation/) article:published_time **2026-11-23T15:28:54+00:00（10:28:54 ET，落在第二档窗口）**，修改约 10:30:11 ET。起诉状 PDF：[ODOJ-Grok-Complaint-Final-Submitted-2026-11-22.pdf](https://www.doj.state.or.us/wp-content/uploads/2026/11/ODOJ-Grok-Complaint-Final-Submitted-2026-11-22.pdf)（HTTP Last-Modified **15:24:38 GMT = 10:24:38 ET**）。
   - **时间归属**：上述官方立案/发稿时刻均**早于本窗 11:39 ET**（弗吉尼亚电子立案约 09:26 ET 属第一档，俄勒冈新闻稿约 10:28 ET 属第二档）。CNBC 稿 datePublished **07:40:37 ET**（盘前窗），dateModified **11:45:31 ET**（本窗）；本窗 RSS 亦收录约 11:45 ET 的更新条目与 Seeking Alpha 约 11:44 ET 标题。盘前及第一、二、三档例程**均未报、未短推**。本档首次核到两州官方新闻稿与起诉状，**现报并短推**；后续档将标「续」，除非出现新的官方节点（例如法院受理进展、发行人 8-K 或官网正式回应）。
   - Finnhub 本窗持仓公司新闻 **0** 条（索引未覆盖到本事件）。Yahoo / Google News 本窗另有 Jefferies 给予买入评级、解禁日推测及板块反弹等第三方稿，**不是发行人官方硬事件，不另抬**。Yahoo 约 12:40 ET 报 **$136.11（+6.51%）**，日内高/低约 141.86 / 135.69；Finnhub 约 12:40:45 ET 报 136.12 / 前收 127.79（+6.52%）。价量单独不够抬。
2. **【持仓】INTC** · 本窗 **无 8-K**。英特尔新闻室 HTTP 200，列表仍见 11/23「Viettel Turns Complex Data Into Real-time Insight」客户案例，官方 newsroom_date 仍为上档已记的 **03:00 ET**，不在本窗，**续、不作为新硬事件、不抬**。Yahoo / Google News 本窗「Fresh 18A Foundry Customer Win」类标题，对应的是该已记案例，**不另抬**。newsroom.intel.com 与 releases URL 本档 **403**。Finnhub 持仓窗内 **0** 条。Yahoo 约 12:40 ET 报 **$57.99（+13.09%）**，日内高/低约 59.52 / 56.66；Finnhub 约 12:40:46 ET 报 58.01 / 前收 51.28（+13.12%）。价量单独不够抬。
3. **【持仓】NOK** · Finnhub 本窗 0 条，本窗无新申报。诺基亚新闻室 / 新闻稿页 HTTP 200，可见日期最晚仍为 **11 月 18 日** 量级，已报稿 = **续**；未见可核到位于本窗内的新官方发布时间。Yahoo RSS 本窗 0 条。Yahoo 约 12:40 ET 报 **$7.61（+10.61%）**，日内高/低约 7.715 / 7.50；Finnhub 约 12:40:44 ET 报 7.62 / 前收 6.88（+10.76%）。价量单独不够抬。
4. **【持仓】IBKR** · Finnhub 本窗 0 条，本窗无新申报。IR 与 press URL 本档均 **403**，无法在本档复核官网是否有 11/23 新稿。Yahoo RSS 本窗 0 条。Yahoo 约 12:39 ET 报 **$76.81（+7.89%）**，日内高/低约 78.06 / 75.70；Finnhub 约 12:40:43 ET 报 76.83 / 前收 71.19（+7.92%）。价量单独不够抬。

### 选股（摘记）

- **NVDA（选股，非持仓）**：见宏观第 1 条，本窗无新的官方硬事件，**续、不重抬**。Yahoo 约 12:40 ET 报 **$166.05（+32.28%）**，日内高/低约 171.50 / 156.93（周五收盘 125.53）；第三档约 11:41 ET 曾记约 163.80（+30.48%）。Finnhub 约 12:40:46 ET 报 166.10（+32.32%）。
- 其他芯片与云（选股，不抬持仓）：开盘后约第四小时普遍仍上涨，例如 AMD Yahoo 约 459.93（+8.37%）、MU 约 708.83（+19.23%）、TSLA 约 389.30（+12.57%）、CRWV 约 48.15（+21.87%）。均为价量或板块跟涨，本窗未见与已报英伟达 8-K 或上述 SPCX 诉讼同级的新发行人硬声明，**不另抬**。
- **JPM（选股，非持仓）**：本窗续有例行 **424B2** 定价补充（7 份，约 11:40–12:36 ET，其中 11:40:57 ET 那份已由上档标为取样缓冲），不够抬。
- **DUK（选股，非持仓）**：Accepted **12:10:45 ET** 例行 **Form 144**（[0001959173-26-008206](https://www.sec.gov/Archives/edgar/data/1326160/000195917326008206/0001959173-26-008206-index.htm)），不够抬。
- 关注列表本档暂不可用，无超出持仓的新关注代码可报。

### SEC EDGAR（11/23 约 11:39 ET – 约 12:39 ET；检索上沿用至 12:50 ET）

读取 **67/67**，窗内命中 **8**，取样缓冲 **0**，**持仓新申报 0**。其中 JPM 例行 **424B2** **7** 份（约 11:40:57–12:36 ET），例如 Accepted 12:36 ET 见 [0001918704-26-036508](https://www.sec.gov/Archives/edgar/data/19617/000191870426036508/0001918704-26-036508-index.htm)；另 1 条为 DUK 例行 **Form 144**（Accepted 12:10:45 ET，见上）。无持仓 8-K / 6-K / 10-Q，亦无新的英伟达 8-K 或 SPCX 申报。

### 行情样本（Yahoo chart，个股/股指约 12:39–12:40 ET，贴近窗止；期货/油价约 12:30 ET；VIX 约 12:24 ET、TNX 约 12:25 ET；相对周五收盘。Finnhub 持仓报价约 12:40:43–12:40:46 ET，略晚于窗止、取样缓冲已标明：IBKR 76.83、INTC 58.01、NOK 7.62、SPCX 136.12，与 Yahoo 最后一笔略有差异）

| 代码 | Yahoo | 涨跌 | 日内高/低 |
| --- | ---: | ---: | --- |
| IBKR | 76.81 | +7.89% | 78.06 / 75.70 |
| INTC | 57.99 | +13.09% | 59.52 / 56.66 |
| NOK | 7.61 | +10.61% | 7.715 / 7.50 |
| SPCX | 136.11 | +6.51% | 141.86 / 135.69 |
| NVDA | 166.05 | +32.28% | 171.50 / 156.93 |
| ^GSPC | 7248.74 | +4.90% | 7295.60 / 7152.66 |
| ^IXIC | 24152.92 | +6.79% | 24353.65 / 23794.96 |
| ^DJI | 49661.93 | +3.15% | 49810.26 / 49033.31 |

### 结论与推送

- material_new_holding_event = **true**（本档首次核到：俄勒冈州与弗吉尼亚州检察长对包括 Space Exploration Technologies Corp. 在内的主体提起消费者保护诉讼；官方新闻稿与起诉状已核。官方立案/发稿时刻早于本窗，前几档例程未报；本窗无发行人 8-K 或官网回应。INTC / NOK / IBKR 本窗无新官方硬事件；价量单独不够抬。）
- major_macro = **false**（本窗无新的联储政策声明或理事会/主席政策立场级讲稿，亦无 CPI/PPI/NFP/FOMC 或新的出口管制类官方宏观打印。第一档已 SHORT 的英伟达 8-K **续、不重抬**；CNBC 总统口头表态无白宫书面稿，不另抬；白宫已报 ICYMI 航空运行稿与火鸡赦免投票公告续、只记不抬；Barr 11/20 14:15 讨论稿仍 404，不预判；联邦公报当日例行文件不另抬。）
- 推送：**短推**（写报告并推送 claude/reports，**向峰哥短推持仓 SPCX 官方诉讼**）。本档部分降级原因见数据源状态（两端机器离线、持仓快照、关注列表暂不可用、选股本地副本未现场复核、部分官网 403、CNBC 11/23 live 页 404、Yahoo BRK.B 404、Finnhub 公司新闻索引本窗未覆盖到该诉讼、Finnhub 报价取样略晚于窗止，已在文中标明）。

---

生成：2026-11-24 约 01:50 HKT · #134 盘中新闻第四档（定时·部分降级·MacBook 与 Mac mini 离线·持仓快照·关注列表暂不可用·Finnhub 67/67·EDGAR 67/67·短推） · 只读

只报事实，不构成买卖建议。

---
# 盘中新闻 · 2026-11-23（#134 · 模式：盘中定时 · 第三档 · 部分降级 · 静默）

数据时间（美东）：**2026-11-23 约 10:36 ET – 约 11:39 ET**（港时约 **23:36 HKT – 00:39 HKT 11/24**；本档触发 **2026-11-23T16:39:27.971Z ≈ 11:39:27 ET / 00:39:27 HKT**，较 :34 目标约 **晚 5 分 28 秒**；与 OBS-036 同类，**仍是盘中第三档，timing exact / lateMinutes 约 5，勿改 cron**；**周一盘中第三档**（感恩节缩短交易周的常规周一交易日）；**美东冬令时 EST=UTC−5**。上档盘中第二档已覆盖 11/23 约 09:37 ET – 约 10:36 ET，那段已报项本档一律标「续」，**勿再抬、勿再短推**。窗止以触发时刻为准；取样略晚：Yahoo 个股/股指约 **11:41 ET**（略晚于窗止，落在取样缓冲，已标明），股指期货与油价约 **11:31 ET**，VIX / 10 年期约 **11:26 ET**，Finnhub 报价约 **11:43:35–11:44:18 ET**（取样缓冲），官方页约 **11:41–11:42 ET**，白宫 post-55113 原文补拉约 **11:45:30 ET**，EDGAR 约 **11:43:33 ET**，Finnhub 公司新闻约 **11:44:30 ET**。）
行情状态：文中价位、涨跌幅为 Yahoo Finance 公开页 / Finnhub quote 口径，**非** Gateway 持仓估值。个股与股指相对**周五 RTH 收盘**计算。本窗为开盘后约第三小时；**价量单独不够抬**。相对上档约 10:38 ET 样本，主要股指与英伟达价格自午前高位有所回落，但仍明显高于周五收盘，只作已报 8-K 的市场背景，**不另抬**。
上次运行：`intraday_news` = 2026-11-23T15:36:54.059Z（11/23 盘中第二档，**SILENT** · 英伟达 8-K 续不重抬、白宫火鸡赦免投票公告只记不抬，**本窗起点**）；`premarket_news` = 2026-11-23T13:34:26.807Z（11/23 盘前，**SILENT** · College Fed Challenge 获奖稿只记不抬）；`intraday_range` = 2026-11-21 05:00 HKT 收盘后区间（ok_degraded，基于 11/20 周五收盘、供 11/23 周一，**SILENT**）

数据源状态：
- MacBook ❌ **离线**（`6720f21c-…`），Mac mini ❌ **离线**（`072d4fa3-…`；iPhone Duo 亦离线）→ **不要硬连**。持仓股数沿用 **2026-10-10 05:07 HKT** 快照（IBKR 3.5761 / INTC 401 / NOK 11010 / SPCX 1，STK；无期权行）；**不能把空持仓当成已清仓**；**快照后若有成交，股数可能不准**。本档 ListMachines 于约 00:41 HKT 11/24 当场再查，两端仍离线。
- 关注列表 ❌ **暂不可用**（两端机器离线，未读取 HMAC `/assistant/v1/watchlist`）。上次成功为 2026-11-21 05:09 HKT，当时 follow 空、watch=NOK（NOK 已在持仓）；**本档不以该缓存当作本档已读**。
- 选股：64 只，沿用本地副本（MacBook `/Users/yongqian/ibkr-engine/config/stock_picks.json`，generated_at 2026-10-04，sha256 `dad4b148699bfd8cf231ba7a05257e34f2fe761fb0edb6b197fbc082f4860a40`）；本档机器离线，**未现场复核**。宇宙去重 **67**。
- Finnhub ✅（本档使用盒子既有临时密钥完成读取，密钥**未写入工作目录/仓库**；两端机器离线，未从钥匙串现场复核）：company-news **67/67**、fail 0、calls **99**（67 只 + 6 个代码 429 补拉 + general 1 + 持仓/对照报价 13；429 补拉计数含重试次数）；检索上沿至 11:50 ET，分类以触发 11:39:27 ET 为窗止；本窗命中 **46**（全部落在窗内，取样缓冲 0 条）；持仓窗内 **5**（IBKR 0 / INTC 1 / NOK 0 / SPCX 4；**genuine 发行人官方稿 0**，均为 Yahoo 第三方评论或板块稿）；general **1**（11:25 ET，生活方式类，非宏观）。源站公司新闻索引最晚约 **10:58 ET**（已覆盖本窗前段，较上档仍停在约 08:55 ET 有前移），general 最晚约 **11:25 ET**。曾 429 后补成功：VST、WAL、WMT、WPM、XEL、XOM。
- SEC EDGAR ✅ **67/67**（UA「ibkrAI research albert@example.com」；受理时间转 EST）：检索上沿用至 11:50 ET；窗内（至 11:39:27 ET）命中 **12**，另 1 条 Accepted **11:40:57 ET** 落在取样缓冲、略晚于窗止（已标明）；**持仓新申报 0**；全部为 JPM 例行 **424B2**，见下。本窗无新的英伟达 8-K。上档已记的 DELL Form 144（10:23:30 ET）与 JPM 424B2（10:28:13 ET）= **续**。
- 补充：CNBC / Fed RSS（press_all / press_monetary / speeches 本窗 **0** 条新条目）；Yahoo Finance chart / 期货公开价（**BRK.B Yahoo 代码 404**，其余 **77/78** 成功）、Yahoo/Google News RSS、联邦公报 API、持仓官网新闻室、英伟达新闻室、白宫简报室（见宏观）。`spacex.com/updates` HTTP **403**；`newsroom.intel.com` 与英特尔 releases URL **403**（intel.com 新闻室 200，见持仓 INTC）；IBKR press URL 本档 HTTP **200**，但页内为站点「404 Page Not Found」，无 11/23 新闻稿；商务部新闻/新闻稿、普查局、BLS 首页与日程、特斯拉 IR **403**；CNBC 11/23 live / 日页 URL **404**（11/22 live 页 200）。11/23 联储 monetary / other / bcreg / enforcement 及 Powell / Williams / Warsh / Jefferson / Kashkari / Barr / Bowman / Hammack / Musalem / Schmid 探测页本档均为 **404**（已存在的 `cook20261120a.htm`、`waller20261120a.htm`、`other20261120a.htm`、`other20261120b.htm` 仍为 **200**，均属已报）。本档联邦公报 11/23 条目与盘前/前档已记的约 91 条例行文件同日，**不是新的该类宏观打印**。Exa 本档未用。

股票池：持仓 4 + 选股 64 + 关注（本档不可用），去重 **67**（重叠：持仓∩选股 SPCX）。关注列表暂不可用。

---

## 1. 宏观

1. **【续，不重抬】英伟达 8-K：董事会恢复黄仁勋总裁、CEO 与董事职务**：已由 11/23 第一档 **SHORT**。Form 8-K Accession [0001045810-26-000090](https://www.sec.gov/Archives/edgar/data/1045810/000104581026000090/0001045810-26-000090-index.htm) Accepted **08:57:54 ET**，Item 5.02/9.01；董事会恢复黄仁勋职务即时生效，Kress 续任 CFO；Exhibit 99.1 与[英伟达新闻室同日稿](https://nvidianews.nvidia.com/)已核。本档新闻室最新仍是同一份 **November 23, 2026**「NVIDIA Board Reinstates Jensen Huang as President, CEO and Board Director」，**未见本窗新的后续官方稿**。本窗 EDGAR 无新的英伟达申报。Yahoo / CNBC / Google News 本窗大量跟进标题（回归、问责、股价再涨或回落等）均为该已报 8-K 的媒体复述或评论，**不另作独立官方源、不重抬**。相对上档进一步的价量波动是该事件的市场背景，**价量单独不另抬**。
2. **本窗无新的理事会/主席政策立场级讲稿，也无新的货币政策声明**：Fed press_all / press_monetary / speeches RSS 本窗 **0** 条新条目。探测页方面，已存在的 `waller20261120a.htm`、`cook20261120a.htm`、`other20261120a.htm`、`other20261120b.htm` 仍为 **200**（均在上窗或更早，已报；标题仍分别为库克「The U.S. Economy in Global Context」、Waller 开场致辞、College Fed Challenge 获奖公告）；11/20–11/23 其余 Powell / Williams / Warsh / Jefferson / Kashkari / Barr / Bowman / Hammack / Musalem / Schmid 以及 11/23 的 monetary / other / bcreg / enforcement 探测页本档均为 **404**。11/20 14:15 ET 理事 Barr 在 FinRegLab 的讨论，官网稿仍未挂出（`barr20261120a.htm` 仍为「Page not Found」），**不预判、不抬**。库克讲稿已由 11/20 第四档 SHORT，Waller 开场致辞与 College Fed Challenge 获奖公告已由前档只记不抬，一律 **续、不重抬**。
3. **已 SHORT 或已处理的宏观（续）**：11/23 第一档英伟达恢复职务 8-K（见第 1 条）；库克讲稿 cook20261120a；BIS 临时最终规则 RIN 0694-AK50；杰斐逊 11/19 讲稿；巴尔 11/18 讲稿；10 月 27–28 日 FOMC 纪要；11/16 英伟达去职 8-K；十月 PPI/CPI/NFP、密歇根 11 月终值、高级财务官调查、十月 LEI 等，一律标续。GDPNow 官网仍写 2026:Q4 估值更新日期为 **November 18, 2026**、下次 **November 25, 2026**；纽约联储 Nowcast 本档未见新的可引用打印点。
4. **11/23 联邦公报例行文件（续，只记不抬）**：盘前与前档已记当日约 91 条；本档 API 仍见 FAA 空域修订、FCC 提议（包括 Connect America Fund / 高成本普遍服务等）、同类例行通知，**不是**加息/纪要/CPI/PPI 或新的出口管制类宏观规则生效，**只记不抬**。0694-AK50 本档 11/20–11/23 与 newest 检索均未见新节点。
5. **白宫 / 财政部**：白宫简报室本窗新出现一条 Releases（post-55113）：[ICYMI: “White House Convenes Elite Team To Prevent Air Traffic Outages Ahead Of Thanksgiving”](https://www.whitehouse.gov/releases/2026/11/icymi-white-house-convenes-elite-team-to-prevent-air-traffic-outages-ahead-of-thanksgiving/)，`article:published_time` **2026-11-23T16:11:31+00:00（11:11:31 ET）**（修改约 11:11:32 ET），位于本窗内；原文于约 11:45:30 ET 补拉核记。这是已核官方书面稿，体裁为 ICYMI，转述 The Daily Wire：白宫在上周五全国航班停飞故障之后组建「Transportation Technology Transformation Tiger Team」（FAA、交通部、国防部与国家情报总监办公室），本周每日开会，发言人 Allison Schuster 称旨在避免上周五情况重演、保障感恩节出行。属假期出行与航空运行安排，**不是**联储政策声明、主席/理事政策立场级讲稿、CPI/PPI/NFP/FOMC 或有广谱市场含义的已核宏观规则/数据打印，**只记不抬**。上档已核的 post-55095 感恩节火鸡赦免投票公告（`article:published_time` 09:47:18 ET）= **续、只记不抬**。简报室仍未见英伟达/黄仁勋相关书面稿，亦未见对应「特朗普对 CNBC 称曾与英伟达董事会沟通」的白宫书面稿。11/20 合同行政特权事实清单、Kirsten Davies 出任国家网络主任等 = **续**。财政部新闻稿最新仍为 11/20 条目，未见本窗可引用的新宏观打印。
6. **媒体线索（只记不抬）**：CNBC RSS 约 10:36 ET 有「科技股在英伟达董事会批准黄仁勋回归后上涨」等标题，与已报 8-K 同向；约 10:03 ET 有 CoreWeave / Oracle 跟涨标题，同为已报事件的市场复述。约 10:48 ET Yahoo 有「特朗普向英伟达董事会保证黄仁勋不构成国家安全威胁」等标题，与上档取样缓冲约 10:37–10:38 ET 的 CNBC「特朗普对 CNBC 称曾直接与英伟达董事会沟通」同向；白宫简报室**仍未见对应书面稿**，按「媒体标题无官方书面稿 = 只记不抬」处理，**续、不预判、不抬**。约 09:38 ET 的 CrowdStrike 拟收购 Zscaler 媒体标题已在上档只记，两家均不在本档 67 只股票池，**续、不抬**。
7. **期指 / 现货 / 波动 / 利率 / 油价**（Yahoo；相对周五收盘）：约 11:41 ET（取样缓冲，略晚于窗止），标普 500 `^GSPC` 约 **7212.59（+4.37%）**，纳指 `^IXIC` 约 **23987.18（+6.05%）**，道指 `^DJI` 约 **49447.20（+2.70%）**。期货约 11:31 ET：`ES=F` 约 **7270.25（+4.83%）**，`NQ=F` 约 **26854.75（+6.88%）**，`YM=F` 约 **49773（+3.23%）**。VIX 约 **27.44（−3.52%，11:26 ET）**。WTI `CL=F` 约 **$80.25（−3.79%）**，Brent `BZ=F` 约 **$86.62（−3.70%）**。10 年期美债收益率 `^TNX` 约 **4.932%（+0.41%，11:26 ET）**。相对第二档约 10:38 ET 的样本（标普约 7287、纳指约 24325、道指约 49761、英伟达约 169.31），主要股指与英伟达自午前高位回落，但仍明显高于周五收盘，是已报 8-K 的市场背景，**价量单独不另抬**。

---

## 2. 公司（并集命中；持仓标红）

### 持仓

1. **【持仓】INTC** · 本窗 **无 8-K、无新闻室新的官方硬声明**。intel.com 新闻室 HTTP 200；本档首页现可见 **November 23, 2026** 客户案例 [Viettel Turns Complex Telecom Data Into Real-time operational Insights](https://www.intel.com/content/www/us/en/newsroom/news/artificial-intelligence/viettel-real-time-operational-insights.html)（Xeon 6 / netMind 案例，非 8-K 或新闻稿级硬事件）。页内 `newsroom_date` 为 **2026-11-23T08:00:00.000Z（03:00 ET）**，早于本窗（亦早于今日第一档起点），`lastModifieddate` 为 11/17；该条在上档约 10:38 ET 的新闻室首页快照中尚未出现，本档才见于列表，但官方日期不在本窗内，**只记、不作为本窗新硬事件、不抬**。11/19–11/20 已报稿 = **续**；`newsroom.intel.com` 与 releases URL 本档 **403**。Finnhub 持仓窗内 **1** 条：10:55 ET Yahoo「台积电大涨、英特尔跟涨」板块稿，**genuine 0**。Yahoo 约 11:41 ET 报 **$57.19（+11.53%）**，日内高/低约 59.52 / 56.66；Finnhub 约 11:43:56 ET 报 57.01 / 前收 51.28（+11.17%）。价量 alone 不够抬。
2. **【持仓】SPCX** · 本窗 **无 8-K**。`spacex.com/updates` 本档 HTTP **403**，无可引用的新官方更新正文。Finnhub 持仓窗内 **4** 条，均为 Yahoo 第三方评论（10:39 ET Anthropic IPO、10:45 ET 营收规模推测、10:49 ET Cathie Wood、10:58 ET Rocket Lab / 太空股反弹），**genuine 0**，非发行人官方硬事件。Yahoo / Google News 本窗分析师上调及板块跟涨稿同口径。Yahoo 约 11:41 ET 报 **$135.98（+6.41%）**，日内高/低约 141.86 / 135.78；Finnhub 约 11:43:55 ET 报 136.09 / 前收 127.79（+6.50%）。价量 alone 不够抬。
3. **【持仓】NOK** · Finnhub 本窗 0 条，本窗无新申报。诺基亚新闻室 / 新闻稿页 HTTP 200，可见日期最晚仍为 **11 月 18 日**（CMC Networks / Fiber on the Go 等），11/16 AI Gigafactory 等已报稿 = **续**；未见可核到位于本窗内的新官方发布时间。Yahoo / Google News 本窗 0 条。Yahoo 约 11:41 ET 报 **$7.53（+9.45%）**，日内高/低约 7.715 / 7.50；Finnhub 约 11:43:55 ET 报 7.54 / 前收 6.88（+9.59%）。价量 alone 不够抬。
4. **【持仓】IBKR** · Finnhub 本窗 0 条，本窗无新申报。IR 页 HTTP 200，未见 11/23 新稿；press URL 本档 HTTP 200，但页内为站点 404，无新闻稿。Yahoo RSS 本窗 0 条；Google News 有 1 条非发行人官方稿（BMO 11/20 上调目标价），不够抬。Yahoo 约 11:41 ET 报 **$76.87（+7.98%）**，日内高/低约 78.06 / 75.70；Finnhub 约 11:43:35 ET 报 76.85 / 前收 71.19（+7.95%）。价量 alone 不够抬。

### 选股（摘记）

- **NVDA（选股，非持仓）**：见宏观第 1 条，本窗无新的官方硬事件，**续、不重抬**。Yahoo 约 11:41 ET 报 **$163.80（+30.48%）**，日内高/低约 171.50 / 156.93（周五收盘 125.53）；第二档约 10:38 ET 曾记约 169.31（+34.88%），其后自午前高位回落。Finnhub 约 11:43:56 ET 报 163.79（+30.48%）。Finnhub 本窗公司新闻 15 条均为 Yahoo 媒体跟进（回归职务、股价、特朗普向董事会表态等），**未替代已核 8-K，亦无新的发行人官方稿**。
- 其他芯片与云（选股，不抬持仓）：开盘后约第三小时普遍仍上涨，例如 AMD Yahoo 约 454.26（+7.04%）、MU 约 700.07（+17.76%）、TSLA 约 386.93（+11.89%）。均为价量或板块跟涨，本窗未见与已报英伟达 8-K 同级的新发行人硬声明，**不另抬**。
- **JPM（选股，非持仓）**：本窗及取样缓冲内多份例行 **424B2** 定价补充，不够抬；上档 10:28:13 ET 那份 = **续**。
- 上档已记的 **DELL Form 144**（Accepted 10:23:30 ET）= **续**，本窗无新的 DELL 申报。
- 关注列表本档暂不可用，无超出持仓的新关注代码可报。

### SEC EDGAR（11/23 约 10:36 ET – 约 11:39 ET；检索上沿用至 11:50 ET）

读取 **67/67**，窗内命中 **12**，取样缓冲另 **1** 条，**持仓新申报 0**。全部为 JPM 例行 **424B2** 定价/初步定价补充，例如 Accepted 10:43:28 ET 见 [0001918704-26-036460](https://www.sec.gov/Archives/edgar/data/19617/000191870426036460/0001918704-26-036460-index.htm)，Accepted 11:36:09 ET 见 [0001918704-26-036489](https://www.sec.gov/Archives/edgar/data/19617/000191870426036489/0001918704-26-036489-index.htm)。另 1 条 Accepted **11:40:57 ET**（[0001213900-26-123043](https://www.sec.gov/Archives/edgar/data/19617/000121390026123043/0001213900-26-123043-index.htm)）略晚于窗止、落在取样缓冲，同样为例行 424B2，**已标明、不够抬**。无持仓 8-K / 6-K / 10-Q，亦无新的英伟达 8-K。

### 行情样本（Yahoo chart，个股/股指约 11:41 ET，略晚于窗止、取样缓冲已标明；期货/油价约 11:31 ET；VIX / TNX 约 11:26 ET；相对周五收盘。Finnhub 持仓报价约 11:43:35–11:43:56 ET：IBKR 76.85、INTC 57.01、NOK 7.54、SPCX 136.09，与 Yahoo 最后一笔略有差异）

| 代码 | Yahoo | 涨跌 | 日内高/低 |
| --- | ---: | ---: | --- |
| IBKR | 76.87 | +7.98% | 78.06 / 75.70 |
| INTC | 57.19 | +11.53% | 59.52 / 56.66 |
| NOK | 7.53 | +9.45% | 7.715 / 7.50 |
| SPCX | 135.98 | +6.41% | 141.86 / 135.78 |
| NVDA | 163.80 | +30.48% | 171.50 / 156.93 |
| ^GSPC | 7212.59 | +4.37% | 7295.60 / 7152.66 |
| ^IXIC | 23987.18 | +6.05% | 24353.65 / 23794.96 |
| ^DJI | 49447.20 | +2.70% | 49810.26 / 49033.31 |

### 结论与推送

- `material_new_holding_event` = **false**（持仓四只本窗无发行人 8-K / 新的官网硬声明；EDGAR 持仓新申报 0；Finnhub 持仓窗内 5 条、genuine 0；INTC 新闻室本档列表出现 11/23 客户案例，但官方 `newsroom_date` 为 03:00 ET、不在本窗，且非硬事件；SPCX 官网 403、无 8-K；NOK / IBKR 无新官方稿；价量单独不够抬。）
- `major_macro` = **false**（本窗无新的联储政策声明或理事会/主席政策立场级讲稿，亦无 CPI/PPI/NFP/FOMC 或新的出口管制类官方宏观打印。第一档已 SHORT 的英伟达 8-K **续、不重抬**；白宫本窗 ICYMI 航空运行保障稿已核，只记不抬；火鸡赦免投票公告续、只记不抬；Barr 11/20 14:15 讨论稿仍 404，不预判；联邦公报当日例行文件、已报的库克讲稿 / Waller 开场致辞 / College Fed Challenge，不另抬。CNBC 等媒体标题无对应白宫书面稿，只记不抬。）
- 推送：**静默**（仍写报告并推送 `claude/reports`，**不向峰哥短推**）。本档部分降级原因见数据源状态（两端机器离线、持仓快照、关注列表暂不可用、选股本地副本未现场复核、部分官网 403、CNBC 11/23 live 页 404、Yahoo BRK.B 404、IBKR press 页为站点 404；Yahoo 个股/股指与 Finnhub 报价取样略晚于窗止，已在文中标明）。

---

生成：2026-11-24 约 00:50 HKT · #134 盘中新闻第三档（定时·部分降级·MacBook 与 Mac mini 离线·持仓快照·关注列表暂不可用·Finnhub 67/67·EDGAR 67/67·静默） · 只读

只报事实，不构成买卖建议。

---

# 盘中新闻 · 2026-11-23（#134 · 模式：盘中定时 · 第二档 · 部分降级 · 静默）

数据时间（美东）：**2026-11-23 约 09:37 ET – 约 10:36 ET**（港时约 **22:37 – 23:36 HKT**；本档触发 **2026-11-23T15:36:54.059Z ≈ 10:36:54 ET / 23:36:54 HKT**，较 :34 目标约 **晚 2 分 54 秒**；与 OBS-036 同类，**仍是盘中第二档，timing exact / lateMinutes 约 3，勿改 cron**；**周一盘中第二档**（感恩节缩短交易周的常规周一交易日）；**美东冬令时 EST=UTC−5**。上档盘中第一档已覆盖 11/23 约 08:34 ET – 约 09:37 ET，那段已报项本档一律标「续」，**勿再抬、勿再短推**。窗止以触发时刻为准；取样略晚：Yahoo 个股/股指约 **10:38 ET**，股指期货与油价约 **10:28 ET**，VIX / 10 年期约 **10:23 ET**，Finnhub 报价约 **10:39:24 ET**，官方页约 **10:38–10:39 ET**，白宫火鸡赦免稿补拉约 **10:39:53 ET**，EDGAR 约 **10:38:57 ET**。）
行情状态：文中价位、涨跌幅为 Yahoo Finance 公开页 / Finnhub quote 口径，**非** Gateway 持仓估值。个股与股指相对**周五 RTH 收盘**计算。本窗为开盘后约第二小时；**价量单独不够抬**。上档已 SHORT 的英伟达 8-K 之后，指数与芯片股继续上涨，只作该已报事件的市场背景，**不另抬**。
上次运行：`intraday_news` = 2026-11-23T14:37:07.447Z（11/23 盘中第一档，**SHORT** · 英伟达 8-K 确认董事会恢复黄仁勋总裁/CEO/董事即时生效，**本窗起点**）；`premarket_news` = 2026-11-23T13:34:26.807Z（11/23 盘前，**SILENT** · College Fed Challenge 获奖稿只记不抬）；`intraday_range` = 2026-11-21 05:00 HKT 收盘后区间（ok_degraded，基于 11/20 周五收盘、供 11/23 周一，**SILENT**）

数据源状态：
- MacBook ❌ **离线**（`6720f21c-…`），Mac mini ❌ **离线**（`072d4fa3-…`；iPhone Duo 亦离线）→ **不要硬连**。持仓股数沿用 **2026-10-10 05:07 HKT** 快照（IBKR 3.5761 / INTC 401 / NOK 11010 / SPCX 1，STK；无期权行）；**不能把空持仓当成已清仓**；**快照后若有成交，股数可能不准**。本档 ListMachines 于约 23:38 HKT 当场再查，两端仍离线。
- 关注列表 ❌ **暂不可用**（两端机器离线，未读取 HMAC `/assistant/v1/watchlist`）。上次成功为 2026-11-21 05:09 HKT，当时 follow 空、watch=NOK（NOK 已在持仓）；**本档不以该缓存当作本档已读**。
- 选股：64 只，沿用本地副本（MacBook `/Users/yongqian/ibkr-engine/config/stock_picks.json`，generated_at 2026-10-04，sha256 `dad4b148699bfd8cf231ba7a05257e34f2fe761fb0edb6b197fbc082f4860a40`）；本档机器离线，**未现场复核**。宇宙去重 **67**。
- Finnhub ✅（本档使用盒子既有临时密钥完成读取，密钥**未写入工作目录/仓库**；两端机器离线，未从钥匙串现场复核）：company-news **67/67**、fail 0、calls **102**（67 只 + 7 个代码 429 补拉 + general 1 + 持仓/对照报价 13；429 补拉计数含重试次数）；本窗命中 **0**；持仓窗内 **0**（IBKR 0 / INTC 0 / NOK 0 / SPCX 0；**genuine 发行人官方稿 0**）；general **0**。源站公司新闻索引最晚仍约 **08:55 ET**（与第一档相同，未覆盖本窗；英伟达 8-K 受理约 08:57 ET 仍未进入公司新闻索引），general 最晚约 **09:35 ET**（第一档曾记约 09:17 ET，略有前移但仍早于本窗 09:37 ET 起点）。窗内 0 条反映索引滞后，不表示公开媒体无标题；正式依据改以 EDGAR、官网与官方稿为准。曾 429 后补成功：VST、WAL、WMT、WPM、XEL、XOM、ZION。
- SEC EDGAR ✅ **67/67**（UA「ibkrAI research albert@example.com」；受理时间转 EST）：本窗命中 **2**，**持仓新申报 0**；选股侧为 DELL **Form 144**（Accepted **11/23 10:23:30 ET**）与 JPM 例行 **424B2**（Accepted **11/23 10:28:13 ET**，初步定价补充），见下。本窗无新的英伟达 8-K。
- 补充：CNBC / Fed RSS（press_all / press_monetary / speeches 本窗 **0** 条新条目）；Yahoo Finance chart / 期货公开价（**BRK.B Yahoo 代码 404**，其余 **77/78** 成功）、Yahoo/Google News RSS、联邦公报 API、持仓官网新闻室、英伟达新闻室、白宫简报室（见宏观）。`spacex.com/updates` HTTP **403**；`newsroom.intel.com` 与英特尔 releases URL **403**（intel.com 新闻室 200，未见 11/23 新稿）；IBKR press URL 本档 HTTP **200**，但页内为站点「404 Page Not Found」，无 11/23 新闻稿；商务部新闻/新闻稿、普查局、BLS 首页与日程、特斯拉 IR **403**；CNBC 11/23 live / 日页 URL **404**（11/22 live 页 200）。11/23 联储 monetary / other / bcreg / enforcement 及 Powell / Williams / Warsh / Jefferson / Kashkari / Barr / Bowman / Hammack / Musalem / Schmid 探测页本档均为 **404**（已存在的 `cook20261120a.htm`、`waller20261120a.htm`、`other20261120a.htm`、`other20261120b.htm` 仍为 **200**，均属已报）。本档联邦公报 11/23 条目与盘前/第一档已记的约 91 条例行文件同日，**不是新的该类宏观打印**。Exa 本档未用。

股票池：持仓 4 + 选股 64 + 关注（本档不可用），去重 **67**（重叠：持仓∩选股 SPCX）。关注列表暂不可用。

---

## 1. 宏观

1. **【续，不重抬】英伟达 8-K：董事会恢复黄仁勋总裁、CEO 与董事职务**：已由 11/23 第一档 **SHORT**。Form 8-K Accession [0001045810-26-000090](https://www.sec.gov/Archives/edgar/data/1045810/000104581026000090/0001045810-26-000090-index.htm) Accepted **08:57:54 ET**，Item 5.02/9.01；董事会恢复黄仁勋职务即时生效，Kress 续任 CFO；Exhibit 99.1 与[英伟达新闻室同日稿](https://nvidianews.nvidia.com/)已核。本档新闻室最新仍是同一份 **November 23, 2026**「NVIDIA Board Reinstates Jensen Huang as President, CEO and Board Director」，**未见本窗新的后续官方稿**。本窗 EDGAR 无新的英伟达申报。Yahoo / CNBC / Google News 本窗大量跟进标题（回归、问责、股价再涨等）均为该已报 8-K 的媒体复述或评论，**不另作独立官方源、不重抬**。开盘后价量继续上涨（见行情样本）是该事件的市场背景，**价量单独不另抬**。
2. **本窗无新的理事会/主席政策立场级讲稿，也无新的货币政策声明**：Fed press_all / press_monetary / speeches RSS 本窗 **0** 条新条目。探测页方面，已存在的 `waller20261120a.htm`、`cook20261120a.htm`、`other20261120a.htm`、`other20261120b.htm` 仍为 **200**（均在上窗或更早，已报）；11/20–11/23 其余 Powell / Williams / Warsh / Jefferson / Kashkari / Barr / Bowman / Hammack / Musalem / Schmid 以及 11/23 的 monetary / other / bcreg / enforcement 探测页本档均为 **404**。11/20 14:15 ET 理事 Barr 在 FinRegLab 的讨论，官网稿仍未挂出，**不预判、不抬**。库克讲稿已由 11/20 第四档 SHORT，Waller 开场致辞与 College Fed Challenge 获奖公告已由前档只记不抬，一律 **续、不重抬**。
3. **已 SHORT 或已处理的宏观（续）**：11/23 第一档英伟达恢复职务 8-K（见第 1 条）；库克讲稿 cook20261120a；BIS 临时最终规则 RIN 0694-AK50；杰斐逊 11/19 讲稿；巴尔 11/18 讲稿；10 月 27–28 日 FOMC 纪要；11/16 英伟达去职 8-K；十月 PPI/CPI/NFP、密歇根 11 月终值、高级财务官调查、十月 LEI 等，一律标续。GDPNow 官网仍写 2026:Q4 估值更新日期为 **November 18, 2026**、下次 **November 25, 2026**；纽约联储 Nowcast 本档未见新的可引用打印点。
4. **11/23 联邦公报例行文件（续，只记不抬）**：盘前与第一档已记当日约 91 条；本档 API 仍见 FAA 空域修订、FCC 提议（包括物联网网络安全标签等）、APHIS 马匹保护规则延期、ITC 通知、CFPB 顾问委员会会议等，**不是**加息/纪要/CPI/PPI 或新的出口管制类宏观规则生效，**只记不抬**。0694-AK50 未见新节点。
5. **白宫 / 财政部**：白宫简报室本档新出现一条 Releases（post-55095）：[Voting Begins for the 2026 National Thanksgiving Turkey Pardon Ceremony](https://www.whitehouse.gov/releases/2026/11/voting-begins-for-the-2026-national-thanksgiving-turkey-pardon-ceremony/)，`article:published_time` **2026-11-23T09:47:18-05:00**（修改约 09:47:59 ET），位于本窗内。正文写明：特朗普总统将于 **2026 年 11 月 24 日（周二）** 在白宫主持第 79 届全国感恩节火鸡展示与赦免仪式；今年两只火鸡经上周在线投票被命名为 Freedom 与 Feathers，在西弗吉尼亚饲养；公众可在 WhiteHouse.Gov/Thanksgiving 作最终投票，投票于 **11 月 23 日当晚 11:59** 截止；仪式后两只火鸡将在德克萨斯农工大学度过余生。这是已核官方书面稿，但属感恩节仪式安排，**不是**联储政策声明、主席/理事政策立场级讲稿、CPI/PPI/NFP/FOMC 或有广谱市场含义的已核宏观规则，**只记不抬**。简报室未见英伟达/黄仁勋相关书面稿。11/20 合同行政特权事实清单、Kirsten Davies 出任国家网络主任等 = **续**。财政部新闻稿未见本窗可引用的新宏观打印。
6. **媒体线索（只记不抬）**：CNBC RSS 约 10:24 ET 有「黄仁勋恢复职务、股价大涨」等标题，与已报 8-K 同向；约 09:38 ET 有 CrowdStrike 拟收购 Zscaler 的媒体标题（两家均不在本档 67 只股票池，未见本例程核到的发行人官方稿，**不抬**）。约 10:37–10:38 ET（略晚于窗止、落在取样缓冲内）CNBC 有「特朗普对 CNBC 称曾直接与英伟达董事会沟通」等标题；白宫简报室**未见对应书面稿**，按「媒体标题无官方书面稿 = 只记不抬」处理，**不预判、不抬**。
7. **期指 / 现货 / 波动 / 利率 / 油价**（Yahoo；相对周五收盘）：约 10:38 ET，标普 500 `^GSPC` 约 **7287.10（+5.45%）**，纳指 `^IXIC` 约 **24325.36（+7.55%）**，道指 `^DJI` 约 **49760.76（+3.35%）**。期货约 10:28 ET：`ES=F` 约 **7297.5（+5.23%）**，`NQ=F` 约 **27033（+7.59%）**，`YM=F` 约 **49736（+3.15%）**。VIX 约 **26.41（−7.14%，10:23 ET）**。WTI `CL=F` 约 **$80.64（−3.32%）**，Brent `BZ=F` 约 **$86.82（−3.48%）**。10 年期美债收益率 `^TNX` 约 **4.952%（+0.81%，10:23 ET）**。相对第一档约 09:38 ET 的样本，主要股指与英伟达价格进一步上行，是已报 8-K 的市场背景，**价量单独不另抬**。

---

## 2. 公司（并集命中；持仓标红）

### 持仓

1. **【持仓】INTC** · 本窗 **无 8-K、无新闻室新的官方稿**。intel.com 新闻室 HTTP 200，页内可见日期最晚仍为 **November 20, 2026**，11/19–11/20 已报稿 = **续**；`newsroom.intel.com` 与 releases URL 本档 **403**。Finnhub 持仓窗内 **0** 条（公司新闻索引最晚约 08:47 ET，仍是第一档已记的 Yahoo 估值评论）。Yahoo RSS 本窗有 MOS/MPU 行业报告及 Arm 相关第三方稿，**genuine 0**。Yahoo 约 10:38 ET 报 **$58.96（+14.98%）**，日内高/低约 59.52 / 56.66；Finnhub 约 10:39:24 ET 报 59.01 / 前收 51.28（+15.07%）。价量 alone 不够抬。
2. **【持仓】SPCX** · 本窗 **无 8-K**。`spacex.com/updates` 本档 HTTP **403**，无可引用的新官方更新正文。Finnhub 持仓窗内 **0** 条（索引最晚约 08:42 ET，仍是第一档已记的板块评论）。Yahoo / Google News 本窗有分析师上调及 Cathie Wood / 特斯拉相关第三方评论（Jefferies 启动覆盖等已在上窗索引出现）= **续、非官方硬事件**。Yahoo 约 10:38 ET 报 **$138.70（+8.54%）**，日内高/低约 141.86 / 137.75；Finnhub 约 10:39:24 ET 报 138.69 / 前收 127.79（+8.53%）。价量 alone 不够抬。
3. **【持仓】NOK** · Finnhub 本窗 0 条，本窗无新申报。诺基亚新闻室 HTTP 200，未见可核到位于本窗内的新官方发布时间；11/16 AI Gigafactory 等已报稿 = **续**。Yahoo / Google News 本窗 0 条。Yahoo 约 10:38 ET 报 **$7.699（+11.90%）**，日内高/低约 7.715 / 7.50；Finnhub 约 10:39:22 ET 报 7.71 / 前收 6.88（+12.06%）。价量 alone 不够抬。
4. **【持仓】IBKR** · Finnhub 本窗 0 条，本窗无新申报。IR 页 HTTP 200，未见 11/23 新稿；press URL 本档 HTTP 200，但页内为站点 404，无新闻稿。Yahoo RSS 本窗 0 条；Google News 有 1 条非发行人官方稿，不够抬。Yahoo 约 10:38 ET 报 **$77.97（+9.52%）**，日内高/低约 78.06 / 75.70；Finnhub 约 10:39:24 ET 报 77.99 / 前收 71.19（+9.55%）。价量 alone 不够抬。

### 选股（摘记）

- **NVDA（选股，非持仓）**：见宏观第 1 条，本窗无新的官方硬事件，**续、不重抬**。Yahoo 约 10:38 ET 报 **$169.31（+34.88%）**，日内高/低约 171.50 / 156.93（周五收盘 125.53）；第一档约 09:38 ET 曾记约 160.27（+27.68%），其后价格继续上行。Finnhub 约 10:39:24 ET 报 169.02（+34.65%）。Yahoo RSS 本窗 12 条多为回归职务与股价的媒体跟进，**未替代已核 8-K**。
- 其他芯片与云（选股，不抬持仓）：开盘后约第二小时普遍仍上涨，例如 AMD Yahoo 约 463.85（+9.30%）、MU 约 718.29（+20.82%）、TSLA 约 393.08（+13.67%）。均为价量或板块跟涨，本窗未见与已报英伟达 8-K 同级的新发行人硬声明，**不另抬**。
- **DELL（选股，非持仓）**：EDGAR Form **144**，Accepted 10:23:30 ET，例行拟售申报，不够抬。
- **JPM（选股，非持仓）**：EDGAR 例行 **424B2** 初步定价补充，Accepted 10:28:13 ET，不够抬。
- 关注列表本档暂不可用，无超出持仓的新关注代码可报。

### SEC EDGAR（11/23 约 09:37 ET – 约 10:36 ET；检索上沿用至 10:50 ET，实际命中为 10:23 ET 与 10:28 ET）

读取 **67/67**，本窗命中 **2**，**持仓新申报 0**。DELL **Form 144**（Accepted 10:23:30 ET），见 [EDGAR 索引](https://www.sec.gov/Archives/edgar/data/1571996/000195917326008202/0001959173-26-008202-index.htm)。JPM **424B2** 初步定价补充（Accepted 10:28:13 ET），见 [EDGAR 索引](https://www.sec.gov/Archives/edgar/data/19617/000191870426036452/0001918704-26-036452-index.htm)。无持仓 8-K / 6-K / 10-Q，亦无新的英伟达 8-K。

### 行情样本（Yahoo chart，约 10:38 ET；期货/油价约 10:28 ET；VIX / TNX 约 10:23 ET；相对周五收盘。Finnhub 持仓报价约 10:39:24 ET：IBKR 77.99、INTC 59.01、NOK 7.71、SPCX 138.69，与 Yahoo 最后一笔略有差异）

| 代码 | Yahoo | 涨跌 | 日内高/低 |
| --- | ---: | ---: | --- |
| IBKR | 77.97 | +9.52% | 78.06 / 75.70 |
| INTC | 58.96 | +14.98% | 59.52 / 56.66 |
| NOK | 7.699 | +11.90% | 7.715 / 7.50 |
| SPCX | 138.70 | +8.54% | 141.86 / 137.75 |
| NVDA | 169.31 | +34.88% | 171.50 / 156.93 |
| ^GSPC | 7287.10 | +5.45% | 7295.60 / 7152.66 |
| ^IXIC | 24325.36 | +7.55% | 24353.65 / 23794.96 |
| ^DJI | 49760.76 | +3.35% | 49810.26 / 49033.31 |

### 结论与推送

- `material_new_holding_event` = **false**（持仓四只本窗无发行人 8-K / 新的官网硬声明；EDGAR 持仓新申报 0；Finnhub 持仓窗内 0 条、genuine 0；INTC 新闻室未见 11/23 新稿；SPCX 官网 403、无 8-K；NOK / IBKR 无新官方稿；价量单独不够抬。）
- `major_macro` = **false**（本窗无新的联储政策声明或理事会/主席政策立场级讲稿，亦无 CPI/PPI/NFP/FOMC 或新的出口管制类官方宏观打印。第一档已 SHORT 的英伟达 8-K **续、不重抬**；白宫本窗感恩节火鸡赦免投票公告已核，只记不抬；Barr 11/20 14:15 讨论稿仍 404，不预判；联邦公报当日例行文件、已报的库克讲稿 / Waller 开场致辞 / College Fed Challenge，不另抬。CNBC 等媒体标题无对应白宫书面稿，只记不抬。）
- 推送：**静默**（仍写报告并推送 `claude/reports`，**不向峰哥短推**）。本档部分降级原因见数据源状态（两端机器离线、持仓快照、关注列表暂不可用、选股本地副本未现场复核、Finnhub 公司新闻索引仍约停在 08:55 ET、部分官网 403、CNBC 11/23 live 页 404、Yahoo BRK.B 404、IBKR press 页为站点 404）。

---

生成：2026-11-23 约 23:45 HKT · #134 盘中新闻第二档（定时·部分降级·MacBook 与 Mac mini 离线·持仓快照·关注列表暂不可用·Finnhub 67/67·EDGAR 67/67·静默） · 只读

只报事实，不构成买卖建议。

---

# 盘中新闻 · 2026-11-23（#134 · 模式：盘中定时 · 第一档 · 部分降级 · SHORT）

数据时间（美东）：**2026-11-23 约 08:34 ET – 约 09:37 ET**（港时约 **21:34 – 22:37 HKT**；本档触发 **2026-11-23T14:37:07.447Z ≈ 09:37:07 ET / 22:37:07 HKT**，较 :34 目标约 **晚 3 分 7 秒**；与 OBS-036 同类，**仍是盘中第一档，timing exact / lateMinutes 约 3，勿改 cron**；**周一盘中第一档**（感恩节缩短交易周的常规周一交易日），含 09:30 ET 开盘后约 7 分钟；**美东冬令时 EST=UTC−5**。上档盘前已覆盖 11/20 约 14:35 ET – 11/23 约 08:34 ET，那段已报项本档标「续」，勿再抬。窗止以触发时刻为准；取样略晚：Yahoo 个股/股指约 **09:38 ET**，股指期货与油价约 **09:28 ET**，VIX / 10 年期约 **09:23 ET**，Finnhub 报价约 **09:39:47 ET**，官方页约 **09:39 ET**。）
行情状态：文中价位、涨跌幅为 Yahoo Finance 公开页 / Finnhub quote 口径，**非** Gateway 持仓估值。个股与股指相对**周五 RTH 收盘**计算。本窗含开盘价量；**价量单独不够抬**，本档短推依据是英伟达官方 8-K，不是指数涨跌本身。
上次运行：`premarket_news` = 2026-11-23T13:34:26.807Z（11/23 盘前，**SILENT** · College Fed Challenge 获奖稿只记不抬，**本窗起点**）；`intraday_news` = 11/20 第六档 ~14:35 ET（**SILENT**）；11/20 第四档 **SHORT**（库克讲稿 cook20261120a）；`intraday_range` = 2026-11-21 05:00 HKT 收盘后区间（ok_degraded，基于 11/20 周五收盘、供 11/23 周一，**SILENT**）

数据源状态：
- MacBook ❌ **离线**（`6720f21c-…`），Mac mini ❌ **离线**（`072d4fa3-…`）→ **不要硬连**。持仓股数沿用 **2026-10-10 05:07 HKT** 快照（IBKR 3.5761 / INTC 401 / NOK 11010 / SPCX 1，STK；无期权行）；**不能把空持仓当成已清仓**；**快照后若有成交，股数可能不准**。
- 关注列表 ❌ **暂不可用**（两端机器离线，未读取 HMAC `/assistant/v1/watchlist`）。上次成功为 2026-11-21 05:09 HKT，当时 follow 空、watch=NOK（NOK 已在持仓）；**本档不以该缓存当作本档已读**。
- 选股：64 只，沿用本地副本（MacBook `/Users/yongqian/ibkr-engine/config/stock_picks.json`，generated_at 2026-10-04，sha256 `dad4b148…`）；本档机器离线，**未现场复核**。宇宙去重 **67**。
- Finnhub ✅（本档使用盒子既有临时密钥完成读取，密钥**未写入工作目录/仓库**；两端机器离线，未从钥匙串现场复核）：company-news **67/67**（XOM 首次超时，补拉成功）、fail 0、calls **98**（67 只 + 5 次 429 补拉 + XOM 超时重试 + general 1 + 持仓/对照报价 13）；本窗命中 **35**；持仓窗内 **2**（INTC 1 / SPCX 1 / NOK 0 / IBKR 0；**genuine 发行人官方稿 0**，均为 Yahoo 第三方评论或板块稿）；general **3**。源站公司新闻索引最晚约 **08:55 ET**，general 最晚约 **09:17 ET**；英伟达 8-K 受理约 **08:57 ET**，未进入本档 Finnhub 公司新闻索引，改由 EDGAR、英伟达新闻室与 Exhibit 99.1 核记。曾 429 后补成功：VST、WAL、WMT、WPM、XEL。
- SEC EDGAR ✅ **67/67**（UA「ibkrAI research albert@example.com」；受理时间转 EST）：本窗命中 **7**，**持仓新申报 0**；选股侧非例行为 NVDA **8-K Item 5.02/9.01**（Accepted **11/23 08:57:54 ET**），其余为 JPM 例行 424B2/FWP，见下。
- 补充：CNBC / Fed RSS（press_all / press_monetary / speeches 本窗 **0** 条新条目）；Yahoo Finance chart / 期货公开价（**BRK.B Yahoo 代码 404**，其余 **77/78** 成功）、Yahoo/Google News RSS、联邦公报 API、持仓官网新闻室、英伟达新闻室。`spacex.com/updates` HTTP **403**；`newsroom.intel.com` 与英特尔 releases URL **403**（intel.com 新闻室 200，未见 11/23 新稿）；IBKR press URL **403**；商务部新闻/新闻稿、普查局、BLS 首页与日程、特斯拉 IR **403**；CNBC 11/23 live / 日页 URL **404**。本档联邦公报 11/23 条目与盘前已记的约 91 条例行文件同日，**不是新的该类宏观打印**。Exa 本档未用。

股票池：持仓 4 + 选股 64 + 关注（本档不可用），去重 **67**（重叠：持仓∩选股 SPCX）。关注列表暂不可用。

---

## 1. 宏观

1. **【本档 SHORT】英伟达 8-K：董事会恢复黄仁勋总裁、CEO 与董事职务（官方，受理约 08:57 ET）**：NVIDIA Corporation **Form 8-K**（Commission File No. 000-23985；SEC Accession No. [0001045810-26-000090](https://www.sec.gov/Archives/edgar/data/1045810/000104581026000090/0001045810-26-000090-index.htm)）Accepted **2026-11-23 08:57:54 ET**，Period of Report / Date of earliest event reported **November 22, 2026**，Item **5.02** 与 **9.01**。正文写明：2026 年 11 月 22 日，董事会恢复 Jen-Hsun Huang 担任 NVIDIA 总裁、首席执行官及董事会成员，**即时生效**；恢复后，Colette M. Kress 继续担任执行副总裁兼首席财务官。文件签署人为 Kress，日期 **November 23, 2026**。Exhibit 99.1 新闻稿（日期 November 23, 2026；亦见于 [英伟达新闻室同日稿](https://nvidianews.nvidia.com/)）进一步写：董事会经与黄仁勋一系列讨论与会议后**一致表决**恢复其职务，并对黄仁勋的坦诚与领导能力感到满意；决策过程中董事会收到**美国政府高层意见**，并据此认为恢复职务**不构成国家安全风险**；董事会主席 Harvey C. Jones 将继续任主席，并感谢 Kress 在临时 CEO 任内的工作；黄仁勋声明将重返领导岗位。新闻稿还写：鉴于先前关于黄仁勋成为外国情报活动目标的报道，董事会已成立全部由独立董事组成的委员会并聘请独立法律顾问继续调查，黄仁勋表示支持并配合；董事会近期另设国家安全与出口管制委员会；公司开始招聘新的首席合规官（Chief Compliance Officer），向提名与公司治理委员会汇报；NVIDIA 将继续配合进行中的政府调查与问询。该 8-K 是选股宇宙内发行人官方硬事件，不是持仓 8-K；因属已核官方文件，且开盘后股指与芯片股出现大幅同步波动（见行情样本），按 11/12 黄仁勋去职 8-K 同一口径记为 **重大宏观并短推**。盘前档所记「黄仁勋去留、临时 CEO Kress 与既有去职 8-K」为**续**，**不覆盖**本窗这份恢复职务的新 8-K。Finnhub 约 08:51 ET 有「特朗普敦促英伟达恢复黄仁勋职务」的媒体标题；白宫简报室本档可见时间戳最晚仍为 **11/20**，**未见 11/23 对应书面稿**，不以该媒体标题当作白宫官方打印。
2. **本窗无新的理事会/主席政策立场级讲稿，也无新的货币政策声明**：Fed press_all / press_monetary / speeches RSS 本窗 **0** 条新条目。探测页方面，已存在的 `waller20261120a.htm`、`cook20261120a.htm` 仍为 **200**（均在上窗或更早，已报）；其余 11/20–11/23 的 Powell / Williams / Warsh / Jefferson / Kashkari / Barr / Bowman / Hammack / Musalem / Schmid 以及 11/23 的 monetary / other / bcreg / enforcement 探测页本档多为 **404**。11/20 14:15 ET 理事 Barr 在 FinRegLab 的讨论，官网稿仍未挂出，**不预判、不抬**。库克讲稿已由 11/20 第四档 SHORT，Waller 开场致辞与 College Fed Challenge 获奖公告已由前档只记不抬，一律 **续、不重抬**。
3. **已 SHORT 或已处理的宏观（续）**：BIS 临时最终规则 RIN 0694-AK50（11/19 盘前 SHORT）；杰斐逊 11/19 讲稿；巴尔 11/18 讲稿；10 月 27–28 日 FOMC 纪要（11/18 第六档 SHORT）；11/16 英伟达去职 8-K、十月 PPI/CPI/NFP、密歇根 11 月终值、高级财务官调查、十月 LEI 等，一律标续。GDPNow / 纽约联储 Nowcast 本档未见新的可引用打印点。
4. **11/23 联邦公报例行文件（续，只记不抬）**：盘前已记当日约 91 条；本档 API 首页仍见 FAA 空域修订、FCC 提议、APHIS 马匹保护规则延期、ITC 通知等，**不是**加息/纪要/CPI/PPI 或新的出口管制类宏观规则生效，**只记不抬**。0694-AK50 未见新节点。
5. **白宫 / 财政部**：白宫简报室本档可见条目最晚仍为 **11/20**（合同行政特权事实清单、Kirsten Davies 出任国家网络主任等，盘前已只记不抬）= **续**；未见 11/23 新书面稿。财政部新闻稿未见本窗可引用的新宏观打印。
6. **期指 / 现货 / 波动 / 利率 / 油价**（Yahoo；相对周五收盘）：开盘后约 09:38 ET，标普 500 `^GSPC` 约 **7193.08（+4.09%）**，纳指 `^IXIC` 约 **23980.64（+6.03%）**，道指 `^DJI` 约 **49151.14（+2.08%）**。期货约 09:28 ET：`ES=F` 约 **7273（+4.87%）**，`NQ=F` 约 **26878.5（+6.97%）**，`YM=F` 约 **49551（+2.77%）**。VIX 约 **26.86（−5.56%，09:23 ET）**。WTI `CL=F` 约 **$82.07（−1.61%）**，Brent `BZ=F` 约 **$88.27（−1.87%）**。10 年期美债收益率 `^TNX` 约 **4.972%（+1.22%，09:23 ET）**。CNBC RSS 约 09:24 ET / 09:38 ET 有「董事会批准黄仁勋回归、科技股反弹」等媒体标题，与上述 8-K 同向，**不另作独立官方源**。指数与波动率为该官方事件的市场背景，**价量单独不另抬**。

---

## 2. 公司（并集命中；持仓标红）

### 持仓

1. **【持仓】INTC** · 本窗 **无 8-K、无新闻室新的官方稿**。intel.com 新闻室 HTTP 200，页内可见日期最晚为 **November 20, 2026**，11/19 AI PC 安全解释性稿与 Supercomputing 活动页等均为已报 = **续**；`newsroom.intel.com` 与 releases URL 本档 **403**。Finnhub 持仓窗内 1 条：约 08:47 ET Yahoo《Intel Stock Could Have More Upside Than Its Current Valuation Suggests》，为估值评论，并误挂到 AMD/MSFT/NVDA，**genuine 0**。媒体所述 18A 客户与裁员仍未见对应本窗官方稿或 8-K，**续、不抬 material_new**。Yahoo 约 09:38 ET 报 **$58.24（+13.57%）**，日内高/低约 59.14 / 57.42；Finnhub 约 09:39:47 ET 报 58.51 / 前收 51.28（+14.10%，高/低 59.18 / 56.66）。价量 alone 不够抬。
2. **【持仓】SPCX** · 本窗 **无 8-K**。`spacex.com/updates` 本档 HTTP **403**，无可引用的新官方更新正文。Finnhub 持仓窗内 1 条：约 08:42 ET Yahoo《Space Stocks Soar. They Have a Long Way to Go.》，为板块评论，**genuine 0**。已报的超算投资 / 债务与芯片限制 / 锁定期 / 合并传闻等 = **续**。Yahoo 约 09:38 ET 报 **$139.83（+9.42%）**，日内高/低约 141.86 / 139.02；Finnhub 约 09:39:47 ET 报 140.08 / 前收 127.79（+9.62%，高/低 141.87 / 136.04）。价量 alone 不够抬。
3. **【持仓】NOK** · Finnhub 本窗 0 条，本窗无新申报。诺基亚新闻室 HTTP 200，未见可核到位于本窗内的新官方发布时间；11/16 AI Gigafactory 等已报稿 = **续**。Yahoo 约 09:38 ET 报 **$7.605（+10.54%）**，日内高/低约 7.66 / 7.53；Finnhub 约 09:39:46 ET 报 7.62 / 前收 6.88（+10.76%，高/低 7.66 / 7.42）。价量 alone 不够抬。
4. **【持仓】IBKR** · Finnhub 本窗 0 条，本窗无新申报。IR 页 HTTP 200，未见 11/23 新稿；press URL 本档 **403**。Yahoo 约 09:38 ET 报 **$76.20（+7.04%）**，日内高/低约 78.05 / 75.90；Finnhub 约 09:39:43 ET 报 76.22 / 前收 71.19（+7.07%，高/低 78.32 / 75.86）。价量 alone 不够抬。

### 选股（摘记）

- **NVDA（选股，非持仓）**：见宏观第 1 条。这是本窗官方硬事件。Yahoo 约 09:38 ET 报 **$160.27（+27.68%）**，日内高/低约 167.17 / 158.15（周五收盘 125.53）；盘前档约 08:36 ET 曾记约 136.48（+8.72%），其后 8-K 挂出，开盘后价格进一步上升。Finnhub 约 09:39:47 ET 报 160.69（+28.01%，高/低 167.20 / 151.11）。Finnhub 本窗公司新闻 14 条多为 08:34–08:55 ET 的盘前综述、UBS 评论及「特朗普敦促恢复职务」媒体稿，**未收录 8-K 本身**。
- 其他芯片与云（选股，不抬持仓）：开盘后普遍上涨，例如 AMD Yahoo 约 461.41（+8.72%）、MU 约 687.18（+15.59%）、TSLA 约 387.57（+12.07%）。均为价量或板块跟涨，本窗未见与 NVDA 8-K 同级的新发行人硬声明，**不另抬**。
- **XOM**：Finnhub 补拉后窗内 1 条 Yahoo 评论稿，不够抬。
- 关注列表本档暂不可用，无超出持仓的新关注代码可报。

### SEC EDGAR（11/23 约 08:34 ET – 约 09:37 ET；检索上沿用至 09:50 ET，实际命中均在 09:23 ET 或更早，NVDA 8-K 为 08:57:54 ET）

读取 **67/67**，本窗命中 **7**，**持仓新申报 0**。非例行：NVDA **8-K** Item 5.02/9.01（Accepted 08:57:54 ET），见 [EDGAR 索引](https://www.sec.gov/Archives/edgar/data/1045810/000104581026000090/0001045810-26-000090-index.htm)、[8-K 正文](https://www.sec.gov/Archives/edgar/data/1045810/000104581026000090/nvda-20261122.htm)、[Exhibit 99.1](https://www.sec.gov/Archives/edgar/data/1045810/000104581026000090/nov23pressrelease.htm)。其余 6 份为选股侧例行 JPM **424B2** / **FWP**（受理约 08:41–09:23 ET，定价补充 / 初步定价补充 / 事实清单）。无持仓 8-K / 6-K / 10-Q。

### 行情样本（Yahoo chart，约 09:38 ET；期货/油价约 09:28 ET；VIX / TNX 约 09:23 ET；相对周五收盘。Finnhub 持仓报价约 09:39:47 ET：IBKR 76.22、INTC 58.51、NOK 7.62、SPCX 140.08，与 Yahoo 最后一笔略有差异）

| 代码 | Yahoo | 涨跌 | 日内高/低 |
| --- | ---: | ---: | --- |
| IBKR | 76.20 | +7.04% | 78.05 / 75.90 |
| INTC | 58.24 | +13.57% | 59.14 / 57.42 |
| NOK | 7.605 | +10.54% | 7.66 / 7.53 |
| SPCX | 139.83 | +9.42% | 141.86 / 139.02 |
| NVDA | 160.27 | +27.68% | 167.17 / 158.15 |
| ^GSPC | 7193.08 | +4.09% | 7260.17 / 7181.08 |
| ^IXIC | 23980.64 | +6.03% | 24269.75 / 23911.70 |
| ^DJI | 49151.14 | +2.08% | 49510.32 / 49107.71 |

### 结论与推送

- `material_new_holding_event` = **false**（持仓四只本窗无发行人 8-K / 新的官网硬声明；EDGAR 持仓新申报 0；Finnhub 持仓窗内 2 条均为第三方媒体，genuine 0；INTC 新闻室未见 11/23 新稿；SPCX 官网 403、无 8-K；NOK / IBKR 无新官方稿；价量单独不够抬。）
- `major_macro` = **true**（英伟达 8-K Accepted 08:57:54 ET，官方确认董事会于 11/22 恢复黄仁勋总裁、CEO 与董事职务并即时生效，Exhibit 99.1 与新闻室同日稿已核；按 11/12 去职 8-K 口径作为重大宏观短推。本窗无新的联储政策讲稿或官方宏观数据打印；联邦公报当日例行文件、已报的库克讲稿 / Waller 开场致辞 / College Fed Challenge / Barr 未挂出讨论稿，不另抬。）
- 推送：**SHORT**（向峰哥短推该 8-K 要点与开盘后主要指数/英伟达价量背景；持仓四只无新官方硬事件一并说明）。本档部分降级原因见数据源状态（两端机器离线、持仓快照、关注列表暂不可用、选股本地副本未现场复核、Finnhub 公司新闻索引约停在 08:55 ET、部分官网 403、CNBC 11/23 live 页 404、Yahoo BRK.B 404）。

---

生成：2026-11-23 约 22:50 HKT · #134 盘中新闻第一档（定时·部分降级·MacBook 与 Mac mini 离线·持仓快照·关注列表暂不可用·Finnhub 67/67·EDGAR 67/67·SHORT） · 只读

只报事实，不构成买卖建议。
