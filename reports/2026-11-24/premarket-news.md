# 盘前新闻 · 2026-11-24（#134 · 模式：盘前定时 · 部分降级 · SILENT）

数据时间（美东）：**2026-11-23 约 14:40 ET – 2026-11-24 约 08:32 ET**（港时 11/24 约 03:40 – **约 21:32 HKT**；SUG-021 美东 **08:35** 档，本档触发 **2026-11-24T13:32:32.698Z ≈ 08:32:32 ET / 21:32:32 HKT**，较 08:35 目标约 **早 2 分 27 秒**；与 OBS-036 同类，**仍是盘前档，timing exact / lateMinutes 0，勿改 cron**；**周二盘前**（感恩节缩短交易周），距 09:30 ET 开盘约 57 分钟；**美东冬令时 EST=UTC−5**。上档盘中为 11/23 周一第六档，窗口至 **约 14:40 ET**，本窗从其收口起覆盖周一尾盘后至周二盘前。其间 11/24 05:00 HKT 收盘后区间已对窗内纽约联储主席 Williams 官网讲稿 **SHORT**，本档标「续」，勿再抬。）
行情状态：本报告**主体不取价**（文中价位、涨跌幅均为所引媒体报道或 Yahoo Finance 公开页/期货口径，**非** Gateway 持仓估值）。个股 Yahoo chart 的 `regularMarketPrice` 仍是**周一 RTH 收盘锚点**（`preMarketPrice` 字段本档仍为空）；盘前价改用 1 分钟 K（`includePrePost`）约 **08:30–08:34 ET** 最后一笔，相对周一收盘计算涨跌。股指期货与油价、黄金取样约 **08:23–08:24 ET**，VIX 约 **08:19 ET**。10 年期美债收益率 `^TNX` 本档未见新的盘前成交时间戳，仍为周一约 **4.918%**。VIX 盘前约 **30.30**；周一官方收盘按 11/24 收盘后区间为 **27.14**（Yahoo 本档 `chartPreviousClose` 为 26.62，**不用该字段代替周一官方收**）。11/23 VIX 日K 低点疑似坏点的口径见区间报告，本档不以该低点作结构依据。
上次运行：`intraday_range` = 2026-11-24 05:00 HKT 收盘后区间（ok_degraded，基于 11/23 周一收盘、供 11/24 周二，**SHORT** · Williams《The Economic Mixdown》）；`intraday_news` = 11/23 第六档 ~14:40 ET（**SILENT**，本窗起点）；11/23 第四档 **SHORT**（俄勒冈与弗吉尼亚州检对 SpaceX 等的消费者保护诉讼）；11/23 第一档 **SHORT**（英伟达 8-K CEO 更迭）；`premarket_news` = 2026-11-23T13:34:26.807Z（11/23 盘前，**SILENT**）；11/23 第五档已记不抬的劳工部受托规则提案与财政部伊朗影子银行行动，本档继续标续（联邦公报 11/24 正式刊登见下，仍只记不抬）。

数据源状态：
- MacBook ❌ **离线**（`6720f21c-…`）。Mac mini ❌ **离线**（`072d4fa3-…`）→ **不要硬连**。持仓股数沿用 **2026-10-10 05:07 HKT** 快照（IBKR 3.5761 / INTC 401 / NOK 11010 / SPCX 1，STK；无期权行）；**快照后若有成交，股数可能不准**。两端离线，本档未跑 HMAC `/assistant/v1/positions`，**不能把空结果当成已清仓**。
- 关注列表 ❌ **关注列表暂不可用**（本档 MacBook 与 Mac mini 均离线，未读取 HMAC `/assistant/v1/watchlist`）。上次成功为 **2026-11-21 05:09 HKT**，当时 follow 空、watch=NOK（NOK 已在持仓）；**本档不以该缓存当作本档已读**。持仓+选股照常分析。
- 选股：64 只，沿用上次核对过的 MacBook `/Users/yongqian/ibkr-engine/config/stock_picks.json` 本地副本（sha256 `dad4b148699bfd8cf231ba7a05257e34f2fe761fb0edb6b197fbc082f4860a40`，generated_at 2026-10-04）；MacBook 离线，**本档未再现场复核**。宇宙去重 **67**（持仓∩选股 SPCX；关注未计入本档已读，NOK 已在持仓，去重只数不变）。
- Finnhub ✅（盒子已有 `/tmp/finnhub_key.txt`，密钥未写入工作目录/仓库）：company-news **67/67**、fail 0（7 只初拉 429 已补成功：VST / WAL / WMT / WPM / XEL / XOM / ZION）；calls **102**；本窗命中 **658**；持仓窗内 **55**（SPCX 39 / INTC 14 / IBKR 2 / NOK 0；**genuine 发行人官方稿 0**，均为 Yahoo / SeekingAlpha 等第三方或板块误挂）；general **27**。源站公司新闻索引最晚约 **11-24 08:05 ET**，general 约 **11-24 08:22 ET**。
- SEC EDGAR ✅ **67/67**（UA「ibkrAI research albert@example.com」；受理时间转 EST）：本窗命中 **70**，**持仓新申报 0**；选股侧非例行见下（V **8-K 5.02**、AMD **S-3ASR**、GOOGL **CERT**、LITE **8-K 5.07**、META **8-K 8.01**、TSLA **DEFA14A**）。其余多为 JPM 424B2/FWP 与 Form 4 / 144。
- 补充：CNBC / Fed RSS（press_all、press_monetary、讲稿 RSS 本窗**均无新条目**）；Yahoo Finance chart / 期货公开价（BRK.B Yahoo 代码 404，其余 **77/78** 成功）、Yahoo/Google News RSS、Federal Register API（11/23 约 91 条；**11/24 约 122 条**，含劳工部提案正式刊登与 SEC 关于 CAT 治理的拟议规则，其余多为 FAA/海岸警卫队/商务部反倾销等例行文件，**未见理事会/FOMC 级新打印**）、Fed 11 月日历与 2026 讲稿目录。11/24 理事会 `monetary/enforcement/other/bcreg` 与各理事讲稿探测页均为 **404**。英特尔官网新闻室 intel.com **200**（newsroom.intel.com、releases URL 与两篇 11/23 详页本档 **403**）。诺基亚新闻室 200，未见 11/23–11/24 新日期条目。IBKR IR 本档 **200**（上档区间曾 403），未见可引用的新稿日期。`spacex.com/updates` 本档 HTTP **200**，但页体是前端壳，**无可引用的新官方更新正文**。CNBC 11/24 日页 URL **404**。BLS 主页本档 **200**（上档区间曾 403）。纽联储 Nowcast 专页未见新的可引用打印。亚特兰大联储 GDPNow 仍待 **11/25** 更新（本档未把未到日期的下次打印预判为已公布）。白宫简报室可见 11/23 若干稿（法案签署、死刑执行事实清单、赦免相关声明、感恩节空管 ICYMI、火鸡赦免投票等），**不是货币政策打印**。Exa 本档未用。

股票池：持仓 4 + 选股 64，关注本档暂不可用；去重 **67**。

---

## 1. 宏观

1. **续 · 纽约联储主席 Williams 讲稿《The Economic Mixdown》（已 SHORT，不重抬）**：官网稿 [wil261123](https://www.newyorkfed.org/newsevents/speeches/2026/wil261123) 仍为 200。该稿已在 **11/24 05:00 HKT 收盘后区间 SHORT**（CNBC 当时 datePublished 16:00:01 ET，落在上档区间窗 14:40–16:04 ET 内）。本窗覆盖同一官方节点及之后的媒体复述，包括 CNBC 约 **11/24 08:33 ET** 标题「Fed's John Williams indicates higher interest rates likely 'over time' to address inflation」，与已核讲稿中的「take actions over time」表述同一事件，**不重抬**。理事会路径 `williams20261123a.htm` 本档仍为 **404**（讲稿在纽联储站点，不在理事会讲稿路径），属预期情形。本档 Fed press / monetary / speeches RSS **0**；11/24 全部新闻稿与讲稿探测页 **404**，**无新的货币政策声明或新的理事会/主席政策讲稿**。
2. **续 · 劳工部受托规则提案（第五档只记不抬；本档见联邦公报正式刊登，仍只记不抬）**：劳工部新闻稿页仍列 11/23 条目 [ebsa20261123](https://www.dol.gov/newsroom/releases/ebsa/ebsa20261123)（提案更新受托规则、强调 ERISA 专一目的）。该节点已在 **11/23 盘中第五档只记不抬**；CNBC 约 11/23 14:46 ET 的 401(k) ESG 标题是同一提案的媒体稿，落在本窗起点附近，**不新抬**。本档核到联邦公报 **2026-11-24** 正式刊登拟议规则 *Loyalty and the Exclusive Purpose Rule in Selecting Plan Investments and Exercising Shareholder Rights*（[2026-23936](https://www.federalregister.gov/documents/2026/11/24/2026-23936/loyalty-and-the-exclusive-purpose-rule-in-selecting-plan-investments-and-exercising-shareholder)）。这是已记录提案的公报节点，**不是** FOMC/理事会讲稿或新的官方宏观数据打印，**维持只记不抬，不把刊登本身抬成 major_macro**。
3. **续 · 财政部「Operation Economic Outcast」/伊朗影子银行行动（第五档只记不抬）**：财政部新闻稿页本档仍可见 11/23 的 Operation Economic Outcast（打击伊朗影子银行网络）及约 150 亿美元潜在关联规模的识别稿；该对节点已在 **11/23 第五档只记不抬**。CNBC 约 11/24 00:05 ET「Iran says three tankers hit mines in Hormuz… Treasury widens sanctions」为后续媒体报道，本档未核到一份足以单独抬升的、新的财政部官方打印。**续，只记不抬**。
4. **续 · 英伟达董事会恢复黄仁勋职务 / 11/23 第一档已 SHORT 的 8-K**：NVIDIA 新闻室仍挂 *NVIDIA Board Reinstates Jensen Huang as President, CEO and Board Director*，与已 SHORT 的 8-K 为同一官方节点，**不重抬**。同页另有 11/23 节庆产品稿 *Merry Making: Play, Build and Create With NVIDIA Technologies This Holiday Season*，属产品/节日沟通，只记在选股侧、不抬宏观或持仓。
5. **只记不抬 · 联邦公报 11/24 其他条目与白宫 11/23 书面稿**：11/24 公报约 122 条，除上述劳工部提案外，较醒目的还有证交会拟议规则 *Restructuring the Governance and Funding Model of the Consolidated Audit Trail*（[2026-23951](https://www.federalregister.gov/documents/2026/11/24/2026-23951/restructuring-the-governance-and-funding-model-of-the-consolidated-audit-trail)），属市场微观结构，不是货币政策或宏观数据打印。其余多为空域安全区、商务部反倾销/反补贴与外贸区等例行文件。白宫简报室 11/23 可见法案签署说明、死刑执行事实清单、与加州赦免相关的声明、感恩节空管 ICYMI、国家感恩节火鸡赦免投票等，**不是理事会/FOMC 级讲稿，也不是新的官方宏观数据打印**。
6. **续 · 亚特兰大联储 GDPNow / 纽约联储 Staff Nowcast / Barr 11/20 讨论仍未挂稿**：GDPNow 下次更新仍为 **11/25**，本档不预判。Nowcast 专页未见新的可引用点值。美联储 11 月日历仍列 Barr 讨论/讲稿条目；`barr20261120a/b` 本档仍为 **404**，讲稿 RSS 无对应新条目。维持「时间已过、官网稿仍 404、不预判、不抬」。
7. **只记不抬 · 商业地产与地缘媒体标题**：CNBC/Finnhub general 可见「Commercial real estate activity falls 14% in October」及霍尔木兹/伊朗油轮、爱沙尼亚等报道。本档未在 BLS/Census 官方页核到对应的新一期政府数据打印，不以媒体标题代替官方宏观打印。期指约 08:24 ET：YM **49373（−0.61%）**、ES **7167.75（−1.20%）**、NQ **26245.25（−2.10%）**；WTI **80.56（+0.49%）**、布伦特 **87.29（+0.70%）**；黄金 **3628.1（−0.64%）**；VIX 约 08:19 ET **30.30**（相对周一官方收 27.14 约 **+11.6%**）。**价量与媒体标题 alone 不够抬。**

---

## 2. 公司（并集命中；持仓标红）

### 持仓

- **【持仓】INTC**：本窗 **无 8-K**。英特尔官网新闻室（intel.com **200**）列出 **November 23, 2026** 的「Upcoming investor conferences」（[新闻室条目](https://www.intel.com/content/www/us/en/newsroom/news/corporate/investor-conferences-december-2026.html)；详页本档 **403**）。Finnhub 经 Yahoo 转载的同题稿时间戳约 **11/23 16:30 ET**，落在本窗、且晚于 05:00 区间档收口，属发行人 IR 日程沟通，**不是 8-K 或财报硬事件，只记不抬**。同页「Viettel Turns Complex Data Into Real-time Insight」客户案例，11/23 盘中第六档已记其 newsroom 日期约 03:00 ET（本窗之前）= **续**。`newsroom.intel.com` 与 releases URL 本档 403。Finnhub 持仓窗内 INTC 14 条，均为 Yahoo 第三方或板块误挂，genuine 0。盘前 1 分钟最后一笔约 **08:34 ET、55.88**，相对周一 RTH 收盘 59.66 约 **−6.34%**。价量 alone 不够抬。
- **【持仓】SPCX**：本窗 **无 8-K**。`spacex.com/updates` 本档 HTTP 200，但页体是前端壳，**没有可引用的新官方更新正文**。Finnhub 窗内 39 条，多为特斯拉与 SpaceX 潜在合并（媒体称董事层接触、约 3.5 万亿美元、FT 报道等）、ETF 流入、分析师或 Cathie Wood 评论，以及黄仁勋回归的板块误挂，genuine 0。**本档未核到发行人 8-K 或官网对合并传闻的正式确认**，不以媒体标题代替官方披露，**只记不抬，不抬 material_new**。已 SHORT 的俄勒冈/弗吉尼亚州检诉讼本档未见新的官方节点（法院进展、发行人 8-K 或官网正式回应）= **续**。盘前约 **08:34 ET、130.63**，相对周一收盘 133.35 约 **−2.04%**。价量与未证实媒体稿不够抬。
- **【持仓】NOK**：本窗 **无 8-K**。新闻室与新闻稿页未见 11/23–11/24 新日期条目。Finnhub 持仓窗内 **0** 条。盘前约 **08:34 ET、7.31**，相对周一收盘 7.55 约 **−3.18%**。不够抬。
- **【持仓】IBKR**：本窗 **无 8-K**。IR 页本档 **200**（上档区间曾 403），未见可引用的新稿日期；press 页亦未见新日期条目。Finnhub 窗内 2 条为 Yahoo 第三方比较/板块稿，genuine 0。盘前约 **08:30 ET、75.04**，相对周一收盘 76.47 约 **−1.87%**。不够抬。

### 选股（摘记，不抬持仓）

- **V**：**8-K Item 5.02**（Accepted **11/23 16:13 ET**），见 [EDGAR 索引](https://www.sec.gov/Archives/edgar/data/1403161/000140316126000143/0001403161-26-000143-index.htm)。正文：薪酬委员会于 **2026-11-18** 批准向 CEO Ryan McInerney 授予覆盖 **378,940** 股 A 类普通股的绩效股票期权，授予日价值约 **5,000 万美元**，行权价为授予日收盘价，期限 10 年。这是选股侧申报，不是持仓事件。
- **AMD**：**S-3ASR**（Accepted **11/23 16:15 ET**），见 [EDGAR 索引](https://www.sec.gov/Archives/edgar/data/2488/000119312526472370/0001193125-26-472370-index.htm)。招股说明书写明由售股股东登记转售或处置最多合计 **336,934,324** 股普通股，并涉及 Taalas 收购对价中的可交换优先股；属 WKSI 自动货架登记，**不是本公司本次直接发行新股的招股说明**。这是选股侧申报，不是持仓事件。
- **GOOGL**：**CERT**（Accepted **11/23 16:21 ET**），说明为 *ALPHABET BONDS - NOVEMBER 2026*，见 [EDGAR 索引](https://www.sec.gov/Archives/edgar/data/1652044/000135445726001111/0001354457-26-001111-index.htm)。债券上市证明类文件，不是持仓事件。
- **LITE**：**8-K Item 5.07**（Accepted **11/23 16:49 ET**），见 [EDGAR 索引](https://www.sec.gov/Archives/edgar/data/1633978/000162828026075535/0001628280-26-075535-index.htm)。记录 **2026-11-18** 年度股东大会投票结果（董事选举与高管薪酬咨询投票等）。选股侧例行大会结果。
- **META**：**8-K Item 8.01**（Accepted **11/23 16:54 ET**），见 [EDGAR 索引](https://www.sec.gov/Archives/edgar/data/1326801/000162828026075541/0001628280-26-075541-index.htm)。公司表示，因特拉华衡平法院 Class C 再资本化诉讼（*In Re Meta Platforms, Inc. Class C Reclassification Litigation*，庭审定于 **2027-04-19**），在审前及庭审期间**不会发行任何 Class C 普通股**（含股利或其他方式）；Zuckerberg 对 *Founder Alignment Agreement* 中股票股利最迟支付时点作了豁免（豁免最迟至 2027-06-30 等条件）；此前宣布的 ATM 计划将等到 Class C 开始交易、股票股利支付之后再启动。这是选股侧官方 8-K，**不是持仓事件，不抬持仓**。
- **TSLA**：**DEFA14A**（Accepted **11/23 17:15 ET**），见 [EDGAR 索引](https://www.sec.gov/Archives/edgar/data/1318605/000110465926131169/0001104659-26-131169-index.htm)。年度股东大会（**2026-12-03**）追加征求材料：股东信请对 Class I 董事 Elon Musk、Robyn Denholm、JB Straubel 及全部议案投赞成票。委托补充文件，不是持仓 8-K 硬事件。与 SpaceX 合并的分析师/媒体评论只记在选股侧，未见发行人确认。
- **JPM / 其他例行**：本窗多份 424B2 / FWP 与 Form 4 / 144（含 SIG 等），属例行发行或内部人表格。
- **NVDA / 其他芯片**：盘前随周一反弹后的回吐（NVDA 约 08:34 ET **155.75**，相对周一收盘 165.05 约 **−5.63%**；AMD 约 **428.87**，约 **−5.42%**）。黄仁勋职务恢复已 SHORT = **续**。媒体还有 Megaspeed 被列入贸易限制名单、国会对董事会治理的批评等，本档未见持仓或 NVDA 新的 8-K 硬事件，**只记在选股侧、不抬持仓**。

---

## 3. 持仓四点（本窗）

- 四只均无本窗新的发行人 8-K；EDGAR 持仓新申报 0；Finnhub 持仓窗内 55 条 genuine 0。
- INTC 新闻室本窗新可见的是投资者会议日程沟通（详页 403），Viettel 客户稿已在 11/23 较早档记录、日期在本窗之前。
- SPCX 的合并传闻均为第三方媒体，官网 updates 无正文可引，州检诉讼无新官方节点；不要写成 SpaceX 自己的 8-K 或官网确认。
- 盘前价来自 Yahoo 1 分钟盘前成交（无 `preMarketPrice` 字段），以实际成交价为准，不是 Gateway 估值；两端机器离线，持仓股数仍为 10/10 快照。

---

## 4. 推送判断

- `material_new_holding_event` = **false**（持仓四只本窗无发行人 8-K / 可引用的官网硬声明；EDGAR 持仓新申报 0；Finnhub 持仓窗内 55 条均为第三方媒体，genuine 0；INTC 投资者会议日程只记不抬，Viettel 稿为续；SPCX 合并为未证实媒体、updates 无正文、州检诉讼无新节点；NOK 无新官方稿；IBKR IR 虽恢复 200 但无新稿；盘前价量单独不够抬。）
- `major_macro` = **false**（Williams 讲稿已在 05:00 区间档 SHORT → 续，不重抬；本窗 Fed RSS 无新稿，11/24 探测页全 404，无新的货币政策声明；劳工部受托规则提案已在第五档只记不抬，11/24 联邦公报正式刊登维持只记不抬；财政部伊朗影子银行行动已在第五档只记不抬 → 续；无新的官方宏观数据打印；Barr 11/20 讨论仍 404、不预判；GDPNow / Nowcast 续；白宫 11/23 书面稿不是货币政策打印；SEC CAT 拟议规则只记不抬；期指回落与盘前价量不够抬；NVDA 8-K / SpaceX 州检诉讼已 SHORT → 续。）
- `should_push_user` = **false**（**SILENT**：material_new 与 major_macro 均为假；已 SHORT 的 Williams 讲稿 / NVDA 8-K / 州检诉讼不重复短推；劳工部提案公报与财政部行动维持只记不抬；不向峰哥短推「无变化」。）

---

生成：2026-11-24 21:42 HKT · #134 盘前新闻（定时·部分降级·MacBook离线、Mac mini离线·持仓快照·关注列表暂不可用·Finnhub 67/67·EDGAR 67/67·SILENT） · 只读
