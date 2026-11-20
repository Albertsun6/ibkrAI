# 盘前新闻 · 2026-11-20（#134 · 模式：盘前定时 · 部分降级 · SILENT）

数据时间（美东）：**2026-11-19 约 16:20 ET – 2026-11-20 约 08:3x ET**（港时 11/20 约 05:20 – **约 21:3x HKT**；SUG-021 美东 **08:35** 档，本档触发 **2026-11-20T13:38:56.715Z ≈ 08:38:56 ET / 21:38:56 HKT**，较 08:35 目标约 **晚 3 分 57 秒**；与 OBS-036 同类，**仍是盘前档，timing exact / lateMinutes 约 4，勿改 cron**；**周五盘前**，距 09:30 ET 开盘约 51 分钟；**美东冬令时 EST=UTC−5**。上档区间已覆盖 11/19 **约 14:35–16:20 ET** 及周四收盘与盘后，那段已报项本档标「续」，勿再抬。本窗含联储理事 Waller 08:25 ET 挂出的 College Fed Challenge 决赛开场致辞官网稿。）
行情状态：本报告**主体不取价**（文中价位、涨跌幅均为所引媒体报道或 Yahoo Finance 公开页/期货口径，**非** Gateway 持仓估值）。个股 Yahoo chart 的 `regularMarketPrice` 仍是**周四 RTH 收盘锚点**（`preMarketPrice` 字段本档仍为空）；盘前价改用 1 分钟 K（`includePrePost`）约 **08:39–08:42 ET** 最后一笔，相对周四收盘计算涨跌。股指期货与油价取样约 **08:32 ET**，VIX / 10 年期约 **08:27 ET**。SNDK 的 1 分钟末笔约 86.61（相对周四收盘 755.16 会算出约 −88%）是 Yahoo 盘前序列异常，媒体亦有「看起来跌了 87%、实际不是」的说明，**不以该数字当作真实盘前价**。
上次运行：`intraday_range` = 2026-11-20 05:00 HKT 收盘后区间（ok_degraded，基于 11/19 周四收盘、供 11/20 周五，**SILENT**，**本窗起点**）；`intraday_news` = 11/19 第六档 ~14:35 ET（**SILENT**）；11/19 第一档 **SHORT**（杰斐逊讲稿）；`premarket_news` = 2026-11-19T13:38:26.350Z（11/19 盘前，**SHORT** · BIS IFR 联邦公报正式刊登并即日生效）；11/18 第五档 **SHORT**（巴尔讲稿）、第六档 **SHORT**（FOMC 纪要）；11/16 盘中第一档 **SHORT**（BIS IFR 宣布）

数据源状态：
- MacBook ✅ **在线**（`6720f21c-…`；引擎 8787 在听、PID 2692，`/tmp/asst_get.py` HMAC 可读），但 IB Gateway **4001 未监听**，`/assistant/v1/positions=[]`，`connected=false` / `values_trustworthy=false` / `account_ready=false` / `connectivity_state=disconnected` → **不能当成已清仓**。Mac mini ❌ **离线**（`072d4fa3-…`）→ **不要硬连**。持仓股数沿用 **2026-10-10 05:07 HKT** 快照（IBKR 3.5761 / INTC 401 / NOK 11010 / SPCX 1，STK；无期权行）；**快照后若有成交，股数可能不准**。
- 关注列表 ✅ **可读**（MacBook HMAC `/assistant/v1/watchlist`；面板 follow 空，watch=NOK，NOK 已在持仓）。
- 选股：64 只，与 MacBook `/Users/yongqian/ibkr-engine/config/stock_picks.json` 及上档区间种子一致（sha256 `dad4b148…`，generated_at 2026-10-04）。宇宙去重 **67**。
- Finnhub ✅（盒子已有 `/tmp/finnhub_key.txt`，密钥未写入工作目录/仓库）：company-news **67/67**、fail 0（7 只初拉 429 已补成功：VST / WAL / WMT / WPM / XEL / XOM / ZION）；calls **102**；本窗命中 **511**；持仓窗内 **44**（SPCX 36 / INTC 7 / NOK 1 / IBKR 0；**genuine 发行人官方稿 0**，均为第三方媒体或板块误挂）；general **16**。源站公司新闻索引最晚约 **08:06 ET**，general 最晚约 **08:29 ET**。
- SEC EDGAR ✅ **67/67**（UA「ibkrAI research albert@example.com」；受理时间转 EST）：本窗命中 **37**，**持仓新申报 0**；选股侧非例行见下，含 D **8-K Item 8.01**（Accepted **11/20 08:00 ET**）、SNDK **8-K Item 5.03/9.01**（Accepted **11/19 17:10 ET**）、NEE/D **425**、TSLA **DEFA14A**。
- 补充：CNBC / Fed RSS（press_all / press_monetary 本窗无新货币政策声明；讲稿 RSS 本窗新挂出 Waller 开场致辞一条）、Yahoo Finance chart / 期货公开价（BRK.B Yahoo 代码 404，其余 77/78 成功）、Yahoo/Google News RSS、Federal Register API（0694-AK50 仍为已报的 11/19 那 1 条；11/20 当日列表可见多条公务员规则、信息征集等例行文件，未见新的该规则节点或理事会/FOMC 级打印）、Fed 11 月日历与 2026 讲稿目录、英特尔官网新闻室（intel.com newsroom 200；newsroom.intel.com 与 releases URL 403）、诺基亚新闻室 200（页体主要为前端壳，未核到可引用的 11/19–11/20 新官方稿）、IBKR IR 200（未见本窗新稿；press URL 实为 404 页）、`spacex.com/updates` 本档盒子 curl 为 **200** 但页体很短、无可引用的新官方更新正文。CNBC 11/20 live updates / 日页 URL **404**；11/19 live 页 200。BLS 日历 404；commerce.gov 403；Tesla IR 403。纽联储 Nowcast 专页本档仍无新的可引用打印（页上仍有 10/30 技术推迟说明）。亚特兰大联储 GDPNow 仍为 **2026:Q4 3.2%**（Updated November 18, Next update November 25）。白宫简报室可见已报的 11/19 三边声明与 ICYMI 访谈等，**未见 11/20 新稿**；媒体所称更换国家网络主任，本档未在简报室核到对应官方稿。Exa 本档未用。WebSearch / WebFetch。

股票池：持仓 4 + 选股 64 + 关注 1，去重 **67**（重叠：持仓∩选股 SPCX；关注已在持仓 NOK）。

---

## 1. 宏观

1. **联储理事 Waller 开场致辞（08:25 ET 官网已挂出，官方已核，只记不抬）**：理事会官网发布 Governor Christopher J. Waller *Opening Remarks*，在华盛顿理事会举行的 2026 College Fed Challenge 决赛上致欢迎辞（[waller20261120a](https://www.federalreserve.gov/newsevents/speech/waller20261120a.htm)；Fed speeches RSS 时间戳为 **11/20 08:25 ET**；日历条目为 8:25 a.m. Speech，Welcoming Remarks）。正文祝贺 7 支决赛队伍（加州大学洛杉矶分校、芝加哥大学、克利夫兰州立大学、哈佛学院、马里兰大学学院公园分校、宾夕法尼亚州立大学、圣劳伦斯大学），并回顾竞赛与 FOMC 都要基于公开数据提出政策建议、重视对外沟通；提到委员会将在 **12 月 8 日**陈述经济展望、**12 月 9 日**陈述政策立场（这是已公布的下次例会日程，不是新的会议安排）。全文是赛事开场欢迎辞，**没有对当前利率、通胀或就业给出新的政策立场或经济判断**；脚注写明仅为个人观点。这是理事会成员的官方讲稿节点，但属于仪式性开场、不含可执行的政策新信息，**只记不抬，不把开场致辞单独抬成 major_macro**。
2. **续 · 商务部 BIS 临时最终规则 RIN 0694-AK50**：已在 **11/16 盘中第一档 SHORT**；联邦公报于 **11/19** 正式刊登并即日生效（[2026-23529 / 91 FR 74970](https://www.federalregister.gov/documents/2026/11/19/2026-23529/addressing-remote-access-to-advanced-semiconductors)），已在 **11/19 盘前 SHORT / 补记**。本档 Federal Register API 检索 0694-AK50 **仍为 1 条**，与已报文本一致，未见新的该规则节点。11/20 当日公报列表可见公务员规则修订、信息征集、海事与哈瓦那法案实施等例行或非货币政策文件，**不是新的该类宏观打印**。**续、不重抬**。
3. **续 · 副主席杰斐逊 11/19 讲稿 / 巴尔 11/18 讲稿 / 10 月 27–28 日 FOMC 纪要**：杰斐逊已在 **11/19 盘中第一档 SHORT**（[jefferson20261119a](https://www.federalreserve.gov/newsevents/speech/jefferson20261119a.htm)）；巴尔已在 **11/18 第五档 SHORT**（[barr20261118a](https://www.federalreserve.gov/newsevents/speech/barr20261118a.htm)）；纪要已在 **11/18 第六档 SHORT**（[monetary20261118a](https://www.federalreserve.gov/newsevents/pressreleases/monetary20261118a.htm) / [fomcminutes20261028](https://www.federalreserve.gov/monetarypolicy/fomcminutes20261028.htm)）。本档 press_all / press_monetary **无新的货币政策声明**；`jefferson20261120a/b`、`barr20261120a/b`、`monetary20261120a/b` 均为 **404**。**不重抬**。
4. **续 · 美联储对 Harding 的执法处分 / 白宫三边声明 / 十月 LEI / 初请失业金 / 费城联储 / FinCEN 拟议规则**：已在 11/19 盘中各档只记不抬或类型勘误。白宫简报室本档仍可见已报的 11/19 三边声明与 ICYMI 访谈转载，**未见 11/20 新的官方宏观打印**。**续、不抬**。
5. **续 · 亚特兰大联储 GDPNow / 纽约联储 Staff Nowcast**：GDPNow 专页仍为 **2026:Q4 3.2%**，Updated: November 18, 2026，Next update: November 25, 2026；FAQ 仍写明不是亚特兰大联储或 FOMC 的官方预测。Nowcast 专页本档再查，未见新的可引用点值（仍有 10/30 技术推迟说明）。**续**。
6. **只记不抬 · 盘前期指、VIX 与 Anthropic 上市次日（媒体+价量）**：Yahoo 约 08:32 ET，YM=F **48966**（期货自身约 −0.44%；周四现金道指收盘 49097.06），ES=F **7119**（约 −1.09%），NQ=F **26056**（约 −2.05%）；VIX 约 08:27 ET 为 **31.04**（相对周四收盘 28.32 约 **+9.14%**）；10 年期美债收益率 **4.976%**（约 −1.50%）；WTI **82.31**、布伦特 **89.08**。CNBC 约 08:36 ET 标题写「Nasdaq futures drop as Anthropic shares tumble; Dow nears correction territory」。Anthropic 上市次日的媒体数字与期指/VIX 波动不是持仓发行人 8-K，也不是政府宏观打印；「接近调整」是媒体措辞，不以媒体口径当作官方定义。**价量与 IPO 媒体报道 alone 不够抬**。
7. **只记不抬 · 其他媒体项**：CNBC 约 11/19 22:56 ET 有参议院通过 BAAJA 能源许可改革法案的标题；约 11/19 19:53 ET 议员转述商务部对华芯片许可数量（上档区间已只记不抬）；约 11/19 17:27 ET / 05:59 ET 有白宫更换国家网络主任的媒体稿，本档未在白宫简报室核到对应官方稿。这些都不是理事会/FOMC 级讲稿或新的官方宏观打印，**只记不抬**。
8. **今日尚待（不预判）**：据 [美联储 2026 年 11 月日历](https://www.federalreserve.gov/newsevents/2026-november.htm)，理事 Barr **14:15 ET** 在 FinRegLab 2026 AI Symposium 作人工智能讨论（日历标明 Discussion / Watch Live；`barr20261120a/b` 本档 **404**）。媒体与周历还提到密歇根大学 11 月消费者情绪终值约 **10:00 ET**，本档取样时尚未到点，官网终值未核，**不预判未公布内容**。本档探测的 11/20 Powell / Williams / Warsh / Jefferson / Kashkari / Bowman / Cook / Hammack / Musalem / Schmid 讲稿页与 `monetary20261120a/b` 均为 **404**。

---

## 2. 公司（并集命中；持仓标红）

### 持仓

- **【持仓】INTC**：本窗 **无 8-K、无新闻室新的 18A 客户官方稿**。英特尔官网新闻室仍只见已报的 11/19 解释性稿「Intel and Microsoft: AI PC security」与「Quantum Computing Explained」= **续**；`newsroom.intel.com` 与 releases 页本档 403。媒体本窗继续转述 18A 首位外部客户、微软 Azure / EMIB 等，这不是本窗新的发行人申报或新闻室新闻稿，**不抬 material_new**。Finnhub 持仓窗内 INTC 7 条，均为 Yahoo / SeekingAlpha 第三方或误挂，genuine 0。盘前 1 分钟最后一笔约 **08:42 ET、52.60**，相对周四 RTH 收盘 55.72 约 **−5.60%**。价量 alone 不够抬。
- **【持仓】SPCX**：本窗 **无 8-K**。`spacex.com/updates` 本档 200 但页体很短，无可引用新官方更新。Finnhub 窗内 36 条，多为 Anthropic 对照、特斯拉合并传闻、债务与卡梅伦县税收的媒体稿或板块误挂，genuine 0。卡梅伦县税收减免已在 11/19 第六档按媒体转述只记不抬；本窗 Yahoo/GNews 续有「County Rejects … Tax Break」「Wins Permit … Tax Break Rejected」等标题，仍不是发行人官方更新。媒体还有「约 320 亿美元 AI 芯片相关债务」、出借人限制芯片入轨（FT 转述）等，本窗 **无对应 8-K**，不以媒体稿代替官方条款。已 SHORT 的 $74B Updates / Starshield / Qualcomm = **续**。盘前约 **08:42 ET、128.61**，相对周四收盘 138.43 约 **−7.09%**。价量与媒体复述不够抬。
- **【持仓】NOK**：本窗 **无 8-K、未核到官网新稿**。Finnhub 窗内 1 条为第三方估值评论，genuine 0。GNews 里部分「NOK」命中实为挪威克朗或 Equinor 股息，不是诺基亚。盘前约 **08:42 ET、7.21**，相对周四收盘 7.51 / Yahoo RTH 7.50 约 **−3.87%**。不够抬。
- **【持仓】IBKR**：本窗 **无 8-K、IR 页未见新稿**（press URL 仍为站点 404 页）。Finnhub 窗内 0 条。盘前约 **08:39 ET、73.55**，相对周四收盘 75.65 约 **−2.78%**。不够抬。

### 选股（摘记，不抬持仓）

- **D / NEE**：Dominion Energy **8-K Item 8.01**（Accepted 11/20 08:00 ET），见 [EDGAR 索引](https://www.sec.gov/Archives/edgar/data/715957/000119312526469339/0001193125-26-469339-index.htm)；另有 D 与 NEE 于 11/19 18:47 ET 的 **425** 沟通文件。这是选股侧申报，不是持仓事件。
- **SNDK**：**8-K Item 5.03/9.01**（Accepted 11/19 17:10 ET），见 [EDGAR 索引](https://www.sec.gov/Archives/edgar/data/2023554/000162828026075127/0001628280-26-075127-index.htm)。Yahoo 本档 1 分钟盘前末笔约 86.61 相对周四收盘 755.16 会出现约 −88% 的假数字，属源站序列异常，不以该价报盘前跌幅。
- **TSLA**：DEFA14A（Accepted 11/19 17:15 ET），委托补充文件，不是持仓 8-K 硬事件。与 SpaceX 合并的分析师/媒体评论只记在选股侧。
- **JPM**：本窗多份 424B2 / 424B3 定价补充，属例行发行文件。另有 GOOGL FWP、多只 Form 4 / 144。
- **AMD**：媒体续报 Hunterbrook 空头报告（11/19 盘中已只记），盘前 1 分钟约 08:42 ET、455.92，相对周四收盘 489.19 约 −6.80%。不是持仓发行人事件。
- **NVDA / 其他芯片与云**：盘前随 AI 股与 Anthropic 次日波动（如 NVDA 约 08:42 ET 140.52，相对周四收盘 145.98 约 −3.74%）。黄仁勋去留、临时 CEO Kress 与 11/16 官方 8-K 为 **续**。不是持仓发行人事件。

---

## 3. 持仓四点（本窗）

- 四只均无本窗新的发行人 8-K 或可核到的官网硬声明。EDGAR 持仓新申报 0；Finnhub 持仓窗内 44 条 genuine 0。
- INTC 新闻室本窗可见条目仍是已报的 AI PC 安全与量子解释性稿；18A 客户仍为会议讲话或媒体转述。
- SPCX 的税收、债务、合并传闻均为第三方媒体；不要写成 SpaceX 自己的 8-K 或官网更新。
- 盘前价来自 Yahoo 1 分钟盘前成交（无 `preMarketPrice` 字段），以实际成交价为准，不是 Gateway 估值；SNDK 盘前 1 分钟序列异常，已单独排除。

---

## 4. 推送判断

- `material_new_holding_event` = **false**（持仓四只本窗无发行人 8-K / 新的官网硬声明；EDGAR 持仓新申报 0；Finnhub 持仓窗内 44 条均为第三方媒体，genuine 0；INTC 18A 客户为会议讲话或媒体转述，不是本窗新闻室稿或 8-K；解释性官网稿已在前档记入；SPCX / NOK / IBKR 无新官方稿；盘前价量单独不够抬。）
- `major_macro` = **false**（本窗新挂出的官方稿是 Waller **开场欢迎辞**，已核全文，不含新的利率或经济判断，只记不抬；无新的官方宏观数据打印或新的货币政策声明；BIS IFR 联邦公报见报已在 11/19 盘前 SHORT → 续；杰斐逊 / 巴尔讲稿与 FOMC 纪要已 SHORT → 续；执法处分、白宫三边声明、十月 LEI、初请、费城联储、FinCEN 拟议规则只记不抬 → 续；GDPNow 3.2% / Nowcast 未见新点；11/20 联邦公报例行文件与 Anthropic/期指/VIX 价量不够抬；密歇根大学情绪终值与 Barr 14:15 ET 讨论尚未公布，不预判；十月 PPI/CPI/NFP 为续。）
- `should_push_user` = **false**（**SILENT**：material_new 与 major_macro 均为假；已 SHORT 或已处理的杰斐逊讲稿 / 巴尔讲稿 / FOMC 纪要 / BIS IFR / NVDA 8-K CEO 更迭 / SPCX $74B Updates / Starshield / 十月 PPI、CPI、NFP 不重复短推；Waller 开场致辞只记不抬；不向峰哥短推「无变化」。）

---

生成：2026-11-20 21:4x HKT · #134 盘前新闻（定时·部分降级·MacBook在线但Gateway未连、Mac mini离线·持仓快照·关注可读·Finnhub 67/67·EDGAR 67/67·SILENT） · 只读
