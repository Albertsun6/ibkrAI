# 盘前新闻 · 2026-11-19（#134 · 模式：盘前定时 · 部分降级 · SHORT）

数据时间（美东）：**2026-11-18 约 16:20 ET – 2026-11-19 约 08:3x ET**（港时 11/19 约 05:20 – **约 21:3x HKT**；SUG-021 美东 **08:35** 档，本档触发 **2026-11-19T13:38:26.350Z ≈ 08:38:26 ET / 21:38:26 HKT**，较 08:35 目标约 **晚 3 分 26 秒**；与 OBS-036 同类，**仍是盘前档，timing exact / lateMinutes 约 3，勿改 cron**；**周四盘前**，距 09:30 ET 开盘约 52 分钟；**美东冬令时 EST=UTC−5**。上档区间已覆盖 11/18 **约 14:40–16:20 ET** 及周三收盘，那段已报项本档标「续」，勿再抬。本窗含联邦公报 11/19 正式刊登商务部 BIS 临时最终规则 RIN 0694-AK50，以及 08:30 ET 官方初请失业金与费城联储制造业调查。）
行情状态：本报告**主体不取价**（文中价位、涨跌幅均为所引媒体报道或 Yahoo Finance 公开页/期货口径，**非** Gateway 持仓估值）。个股 Yahoo chart 的 `regularMarketPrice` 仍是**周三 RTH 收盘锚点**（`preMarketPrice` 字段本档仍为空）；盘前价改用 1 分钟 K（`includePrePost`）约 **08:39–08:41 ET** 最后一笔，相对周三收盘计算涨跌。股指期货与油价取样约 **08:31 ET**，VIX / 10 年期约 **08:26 ET**。
上次运行：`intraday_range` = 2026-11-19 05:00 HKT 收盘后区间（ok_degraded，基于 11/18 周三收盘、供 11/19 周四，**SILENT**，**本窗起点**）；`intraday_news` = 11/18 第六档 ~14:40 ET（**SHORT** · FOMC 纪要）；第五档 **SHORT**（巴尔讲稿）；`premarket_news` = 2026-11-18T13:35:40.062Z（11/18 盘前，**SILENT**）；11/16 盘中第一档 **SHORT**（商务部 BIS 临时最终规则 RIN 0694-AK50，当时联邦公报尚未见报）

数据源状态：
- MacBook ✅ **在线**（`6720f21c-…`；引擎 8787 在听、PID 2692，`/tmp/asst_get.py` HMAC 可读），但 IB Gateway **4001 未监听**，`/assistant/v1/positions=[]`，`connected=false` / `values_trustworthy=false` / `account_ready=false` / `connectivity_state=disconnected` → **不能当成已清仓**。Mac mini ❌ **离线**（`072d4fa3-…`）→ **不要硬连**。持仓股数沿用 **2026-10-10 05:07 HKT** 快照（IBKR 3.5761 / INTC 401 / NOK 11010 / SPCX 1，STK；无期权行）；**快照后若有成交，股数可能不准**。
- 关注列表 ✅ **可读**（MacBook HMAC `/assistant/v1/watchlist`；面板 follow 空，watch=NOK，NOK 已在持仓）。
- 选股：64 只，与 MacBook `/Users/yongqian/ibkr-engine/config/stock_picks.json` 及上档区间种子一致（sha256 `dad4b148…`，generated_at 2026-10-04）。宇宙去重 **67**。
- Finnhub ✅（盒子已有 `/tmp/finnhub_key.txt`，密钥未写入工作目录/仓库）：company-news **67/67**、fail 0（初拉 VST 遇 SSL EOF，已补拉成功；另 4 只初拉 429 已补成功：WAL / WMT / WPM / XEL）；calls **98**；本窗命中 **681**；持仓窗内 **82**（SPCX 69 / INTC 12 / NOK 1 / IBKR 0；**genuine 发行人官方稿 0**，均为第三方媒体或板块误挂）；general **26**。源站公司新闻索引最晚约 **08:18 ET**，general 最晚约 **07:31 ET**。
- SEC EDGAR ✅ **67/67**（UA「ibkrAI research albert@example.com」；受理时间转 EST）：本窗命中 **64**，**持仓新申报 0**；选股侧非例行见下，含 SNDK **8-K Item 5.07**（Accepted **11/18 16:39 ET**）。
- 补充：CNBC / Fed RSS（press_all / press_monetary 本窗无新货币政策声明；讲稿 RSS 未见本窗新的官网讲稿条目）、Yahoo Finance chart / 期货公开价（BRK.B Yahoo 代码 404，其余 77/78 成功）、Yahoo/Google News RSS、劳工部官方初请失业金 PDF（[dol.gov/ui/data.pdf](https://www.dol.gov/ui/data.pdf)，盒子 curl 200）、费城联储 11 月制造业调查官方页与 [bos1126.pdf](https://www.philadelphiafed.org/-/media/FRBP/Assets/Surveys-And-Data/MBOS/2026/bos1126.pdf) / [bos1126t.txt](https://www.philadelphiafed.org/-/media/FRBP/Assets/Surveys-And-Data/MBOS/2026/bos1126t.txt)（WebFetch 官方 11 月报告页）、Federal Register API 与正文（RIN 0694-AK50 **本档 1 条**，[2026-23529](https://www.federalregister.gov/documents/2026/11/19/2026-23529/addressing-remote-access-to-advanced-semiconductors)）、Fed 11 月日历与 2026 讲稿目录、英特尔官网新闻室（intel.com newsroom 200；newsroom.intel.com 与 releases URL 403）、诺基亚新闻室 200（页体主要为前端壳，未核到可引用的 11/18–11/19 新官方稿）、IBKR IR 200（未见本窗新稿；press URL 实为 404 页）、`spacex.com/updates` 本档盒子 curl 为 **200** 但页体是前端壳，无可引用的新官方更新正文。CNBC 11/19 live updates / day / claims URL **404**；11/18 live 页 200。BLS 日历 404；commerce.gov 403；Tesla IR 本档请求失败（000）；BIS press URL 404。纽联储 Nowcast 专页本档仍无新的可引用打印。Exa 本档未用。WebSearch / WebFetch。

股票池：持仓 4 + 选股 64 + 关注 1，去重 **67**（重叠：持仓∩选股 SPCX；关注已在持仓 NOK）。

---

## 1. 宏观

1. **商务部 BIS 临时最终规则 RIN 0694-AK50 已在联邦公报正式刊登并即日生效（官方已核，本档抬为 major_macro）**：联邦公报 2026 年 11 月 19 日刊登 Industry and Security Bureau 临时最终规则 *Addressing Remote Access to Advanced Semiconductors*（[2026-23529](https://www.federalregister.gov/documents/2026/11/19/2026-23529/addressing-remote-access-to-advanced-semiconductors)；[官方 PDF](https://www.govinfo.gov/content/pkg/FR-2026-11-19/pdf/2026-23529.pdf)；Docket No. 261116-0005；**91 FR 74970**；RIN **0694-AK50**；修订 15 CFR 732、734、740、742、743、744、748、762、772、774）。**生效日：2026 年 11 月 19 日**；征求意见截止 **2027 年 1 月 19 日**（regulations.gov ID：BIS-2026-0628）。规则要点与 11/16 已短推的商务部文本一致，正式见报后写明：①对向总部位于 Country Group D:5 或澳门的企业远程提供大量算力的海外数据中心，新增最终用途许可（新 § 744.24(a)(1) 等；商业推荐系统除外）；在本规则刊登日前已提供此类服务、希望继续提供的数据中心，须在生效日起 **90 天内**取得许可，否则可能面临后续出口限制；②对印度尼西亚、马来西亚、新加坡、泰国、巴西（以及商务部长与国务卿或总统国家安全事务助理会商后指定的其他高转运风险目的地）出口、再出口或国内转移先进半导体新增许可，但最终母公司总部位于美国的企业在满足报告要求时可豁免；③收紧前端晶圆厂与封装厂在出口先进制程逻辑芯片时的推定例外路径；④正式废止拜登时期 AI Diffusion Rule 的实施条例（商务部 BIS 已于 2025 年 5 月宣布废止，该规则从未执行）。本档 Federal Register API 检索 0694-AK50 由上档区间的 **0 条**变为 **1 条**。——这是全国性官方出口管制规则的**联邦公报正式刊登与即日生效**，与 11/16 第一档已 SHORT 的规则宣布是前后两个官方节点；当时各档持续标注「联邦公报仍未刊登、续、不重抬」。**本档把正式见报并即日生效抬为 major_macro，作短推。**
2. **初请失业金（08:30 ET 已公布，官方已核，只记不抬）**：劳工部就业与培训管理局《Unemployment Insurance Weekly Claims》，禁令至 **2026 年 11 月 19 日星期四 8:30 A.M. (Eastern)**（[官方 PDF](https://www.dol.gov/ui/data.pdf)）。经季节调整：截至 11 月 14 日当周，初请失业金预估 **203,000**，较上周修订后水平增加 **1,000**；上周由 200,000 **上修 2,000** 至 **202,000**。四周移动平均 **197,750**，较上周修订后平均增加 **2,000**（上周平均由 195,250 上修 500 至 195,750）。截至 11 月 7 日当周，经季节调整的参保失业率 **1.1%**，与上周未修订水平持平；参保失业人数 **1,763,000**，较上周修订后水平增加 **70,000**（上周由 1,697,000 下修 4,000 至 1,693,000）；四周移动平均 **1,717,000**，增加 10,250。未经季节调整：截至 11 月 14 日当周州项目初请 197,492，减少 11,941（−5.7%），季节因子预期减少 12,534（−6.0%）；2025 年同比周为 218,228。这是每周例行失业金数据，初请仅较修订后上周多 1,000，不是 CPI / PPI / NFP 口径；**不把初请失业金单独抬成 major_macro**。
3. **费城联储 11 月制造业调查（08:30 ET 已公布，官方已核，只记不抬）**：费城联邦储备银行 November 2026 Manufacturing Business Outlook Survey（[官方报告页](https://www.philadelphiafed.org/surveys-and-data/regional-economic-analysis/mbos-2026-11) / [PDF](https://www.philadelphiafed.org/-/media/FRBP/Assets/Surveys-And-Data/MBOS/2026/bos1126.pdf)，Released November 19, 2026, at 8:30 a.m. ET；问卷回收截至 11 月 16 日，调查期 11 月 9–16 日；数据经季节调整）。当前总体活动扩散指数由 10 月 **20.9** 降至 **6.3**，为 5 月以来最低，但仍为正；36.1% 的企业报增加，29.8% 报减少，32.7% 报不变。新订单指数再降 5 点至 **−0.4**，为 5 月以来最低、连续第四个月下降。发货指数升 10 点至 **25.7**。就业指数升 3 点至 **11.6**；平均工作周指数由 7.5 升至 11.2。投入价格指数升 15 点至 **58.2**（4 月以来最高），无一企业报下降；产出价格指数升 7 点至 **47.0**（2022 年 6 月以来最高）。未来六个月总体活动指数几乎持平于 **33.6**；未来资本支出指数降 16 点至 **18.9**，为 2 月以来最低、连续第三个月下降。这是第三储备区（特拉华、南新泽西、宾州东部和中部）区域制造业定性调查，不是全国 CPI / PPI / NFP 口径；**不把费城联储调查单独抬成 major_macro**。
4. **期指 / 波动 / 利率 / 油价**（Yahoo，约 08:26–08:31 ET）：标普 500 期货 `ES=F` 约 **7421.5（+1.10%）**，纳指 100 期货 `NQ=F` 约 **27718.25（+1.95%）**，道指期货 `YM=F` 约 **50559（+0.57%）**；VIX 约 **22.26（−9.36%，08:26 ET）**。WTI `CL=F` 约 **$83.42（+1.35%）**，Brent `BZ=F` 约 **$90.07（+1.01%）**。10 年期美债收益率 `^TNX` 约 **5.099%（+0.65%）**。黄金期货 `GC=F` 约 **3725.8（−0.43%）**。价量 alone 不够另抬。周三现货收盘已在区间档记下，本档 Yahoo 现货指数最后一笔仍停在 11/18 16:00 ET，不把它写成周四开盘价。
5. **Anthropic 上市（媒体，只记不抬）**：CNBC 等本窗大量报道 Anthropic 记录规模 IPO 与纳斯达克上市安排（例如 CNBC 约 08:34 ET 标题称融资规模超过 810 亿美元、为有记录以来最大发行并超过 SpaceX）。这是选股/市场事件与媒体数字，不是持仓发行人 8-K，也不是政府宏观打印；数字以发行文件与交易所披露为准，本档不把它抬成 major_macro 或持仓硬事件。财经媒体普遍将盘前期指偏强与这笔上市安排并提。
6. **续 · 已 SHORT 或已记的宏观**：10 月 27–28 日 FOMC 纪要（11/18 第六档 SHORT）、巴尔 11/18 13:35 ET 官网讲稿（第五档 SHORT）、10 月住房开工与许可 / 零售销售 / G.17 / EIA 周报 / GDPNow 3.2%（下次 11/25）/ Nowcast 仍无新的可引用打印 / 十月 PPI、CPI、NFP，一律标续，不重抬。Fed press RSS 本窗 0 条新货币政策声明。
7. **今日尚待（不预判）**：据 [美联储 2026 年 11 月日历](https://www.federalreserve.gov/newsevents/2026-november.htm)，副主席 Jefferson **09:25 ET** 在 IMF 与巴西央行会议上作「Economic Shocks」讨论（虚拟；日历标明 Discussion，不是已发布讲稿，`jefferson20261119a` 本档 404）；理事 Barr **14:15 ET** 在 FinRegLab 2026 AI Symposium 作人工智能讨论。领先指标等其他机构日程若在 10:00 ET 之后公布，本档不预判。本档探测的 11/19 Powell / Warsh / Williams / Jefferson / Kashkari / Barr 讲稿页与 `monetary20261119a` 均为 **404**。

---

## 2. 公司（并集命中；持仓标红）

### 持仓

- **【持仓】INTC**：本窗 **无 8-K、无新闻室新的 18A 客户官方稿**。英特尔官网新闻室 11/18 可见的 Microsoft Azure 合作稿与「AI Global Impact festival Winners」已在 11/18 盘中档 / 上档区间记入 = **续**。媒体本窗（CNBC 约 11/18 20:05 ET 等）报道首席执行官陈立武在 TomorrowX 会议上称已签下 **18A 先进制程的首位外部客户**，未公布客户名称与财务条款；有报道称技术负责人随后在 X 上说明客户用的是 **18A-P**。这不是本窗新的发行人申报或新闻室新闻稿，**不抬 material_new**；只记媒体转述，不以媒体稿代替官方客户与条款。Finnhub 持仓窗内 INTC 12 条，均为第三方或误挂，genuine 0。盘前 1 分钟最后一笔约 **08:41 ET、56.92**，相对周三 RTH 收盘 54.67 约 **+4.11%**（相对前收 55.17 约 +3.16%）；价量 alone 不够抬。
- **【持仓】SPCX**：本窗 **无 8-K**。`spacex.com/updates` 本档 200 但页体为前端壳，无可引用新官方更新。Finnhub 窗内 69 条，多为 Anthropic IPO、马斯克言论或板块误挂，genuine 0。马斯克关于 Starshield / 与特斯拉「更好在一起」的媒体转述，以及已 SHORT 的 $74B Updates / Starshield / Qualcomm，均为 **续**。盘前约 **08:41 ET、145.30**，相对周三收盘 143.50 约 **+1.25%**（相对前收 141.70 约 +2.54%）。价量不够抬。
- **【持仓】NOK**：本窗 **无 8-K、未核到官网新稿**。Finnhub 窗内 1 条为第三方「北欧 AI 工厂」评论，genuine 0。盘前约 **08:41 ET、7.74**，相对周三收盘 7.59 约 **+1.98%**。不够抬。
- **【持仓】IBKR**：本窗 **无 8-K、IR 页未见新稿**。Finnhub 窗内 0 条。盘前约 **08:41 ET、78.00**，相对周三收盘 76.45 约 **+2.03%**。不够抬。

### 选股（摘记，不抬持仓）

- **SNDK**：8-K Item 5.07（Accepted 11/18 16:39 ET），股东投票结果类申报，见 [EDGAR 索引](https://www.sec.gov/Archives/edgar/data/2023554/000162828026074848/0001628280-26-074848-index.htm)。不是持仓事件。
- **WMT**：CNBC 约 08:23 ET 报道沃尔玛上调展望；盘前 1 分钟最后一笔约 08:41 ET、126.15，相对周三收盘 127.36 约 −1.08%。以公司官方稿为准，本档未把官网正文另核进持仓判断。
- **TSLA**：DEFA14A（Accepted 11/18 17:15 ET），委托补充文件，不是持仓 8-K 硬事件。
- **JPM**：本窗多份 424B2 / FWP 初步定价补充与事实说明书，属例行发行文件。
- **NVDA / AMD 等**：盘前随芯片股与 Anthropic 上市安排波动（如 NVDA 约 08:41 ET 152.80，相对周三收盘 150.96 约 +1.22%，相对前收 155.46 仍约 −1.71%；AMD 约 538.47，相对周三收盘约 +1.57% / 相对前收约 +6.96%）。黄仁勋去留、临时 CEO Kress 与 11/16 官方 8-K 为 **续**。不是持仓发行人事件。

---

## 3. 持仓四点（本窗）

- 四只均无本窗新的发行人 8-K 或可核到的官网硬声明。EDGAR 持仓新申报 0；Finnhub 持仓窗内 82 条 genuine 0。
- INTC 的 18A 首位外部客户目前只见会议讲话的媒体转述，官网本窗可见条目仍是已报的 Azure 合作稿与节日活动稿。
- SPCX 与 Anthropic IPO 的媒体关联、马斯克言论、Starshield 均为续或第三方；不要写成 SpaceX 自己的 8-K。
- 盘前价来自 Yahoo 1 分钟盘前成交（无 `preMarketPrice` 字段），以实际成交价为准，不是 Gateway 估值。

---

## 4. 推送判断

- `material_new_holding_event` = **false**（持仓四只本窗无发行人 8-K / 新的官网硬声明；EDGAR 持仓新申报 0；Finnhub 持仓窗内 82 条均为第三方媒体，genuine 0；INTC 18A 客户为会议讲话的媒体转述，不是本窗新闻室稿或 8-K；Azure 官网稿已在前档记入；SPCX / NOK / IBKR 无新官方稿；价量单独不够抬。）
- `major_macro` = **true**（**联邦公报 11/19 正式刊登商务部 BIS 临时最终规则 RIN 0694-AK50，文号 2026-23529，91 FR 74970，生效日即 11 月 19 日**。11/16 第一档已 SHORT 的是规则宣布，当时公报为 0 条；各后续档均标「尚未见报、续」。正式见报并即日生效是新的官方节点，本档抬升。初请失业金与费城联储制造业调查均为 08:30 ET 官方打印，只记不抬；FOMC 纪要 / 巴尔讲稿 / 住房、零售、G.17、EIA、GDPNow、PPI/CPI/NFP 为续；Anthropic IPO 与期指价量不是宏观打印。）
- `should_push_user` = **true**（**SHORT**：重大宏观 = 联邦公报正式刊登并即日生效的 BIS IFR；无持仓硬事件。）

---

生成：2026-11-19 21:5x HKT · #134 盘前新闻（定时·部分降级·MacBook在线但Gateway未连、Mac mini离线·持仓快照·关注可读·Finnhub 67/67·EDGAR 67/67·SHORT·BIS IFR 联邦公报正式刊登并即日生效） · 只读
