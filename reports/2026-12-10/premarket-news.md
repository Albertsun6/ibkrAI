# 盘前新闻（持仓+选股+关注）· 2026-12-10 周四

> 降级说明：ListMachines 约 **21:36 HKT 2026-12-10** 当场再查：Mac mini（machineId 072d4fa3-50eb-4a0a-9cbe-791dc8dec7e5）**离线**，iPhone Duo（machineId 5b285246-18d4-4dfa-a0bc-b02f24f652f6）**离线**，MacBook Pro（machineId 6720f21c-8259-4c20-8b58-44e78fdb6418）**在线**。沿用前档口径「引擎在 mini 上，MacBook 在线也不用 MacBook Gateway」：历史脚本/报告中未见之前档位用过的 MacBook 只读持仓/关注读取路径，**未用 MacBook，未硬连、未 SSH、未重建 /tmp/asst_get.py**，未用 IBKR MCP。持仓股数沿用 **2026-10-10 05:07 HKT** 快照（IBKR 3.5761 / INTC 401 / NOK 11010 / SPCX 1，STK；无期权行）；**不能把读不到的实时持仓当成已清仓**；快照后若有成交，股数可能不准。选股 64 只为本地副本（generated_at 2026-10-04T21:09:08+08:00，sha256 `dad4b148699bfd8cf231ba7a05257e34f2fe761fb0edb6b197fbc082f4860a40`），**本档未现场复核**。Mac mini 35 只名单**不用**。关注列表 **暂不可用**；不以 2026-11-25 05:20 HKT 缓存（follow 空、watch=NOK，NOK 已在持仓）当作本档已读，亦不计入新票。股票池去重 **67**（4 持仓 + 64 选股 − 重叠 SPCX）。Finnhub：**本盒无密钥文件**（/tmp/finnhub_key.txt 不存在；未从钥匙串或 git 历史取回），**未跑** company-news / quote，不伪造计数；本档新闻以 **EDGAR + 公开宏观官网** 为准。Yahoo 1 分钟 includePrePost（BRK.B 按 BRK-B）主采集 **78/79**（NBIS 超时），NBIS 单独重试成功，合计 **79/79**（67 + 12 指数/期货/商品）。持仓 `preMarketPrice` 为空，**周四盘前价以 1 分钟 includePrePost 棒为准**。对照分母用**周三 12/09 官方收**：IBKR 79.73 / INTC 57.55 / NOK 7.99 / SPCX 137.98。EDGAR **67/67**，脚本窗命中 31（其中 6 条已被上一档收盘后区间记录），**持仓 0**。官方页主日志合计 **200×92、403×14、404×43、500×2、302×1、400×1、000×1**（含 7 个 HEAD；000 为 Fed press_monetary RSS 主日志 TLS 失败，同 RSS 由 FOMC 探测脚本取到 200，与上一档逐字节相同）。BLS 官网本档 **CPI 发布页、实际收入页、12 月日程页均 200**，news.release 索引页 403，不把 403 页编成事实。

模式：**盘前新闻**（定时 Mon–Fri 美东 08:35，OBS-036）· 运行与成稿约 2026-12-10 21:31–21:50 HKT / 08:31–08:50 ET
触发：2026-12-10T13:30:08.401Z = 08:30:08 ET / 21:30:08 HKT，较计划点 08:35 ET（13:35:00Z）**提前约 292 秒**；late_seconds≈−292（early_seconds≈292），lateMinutes=0，仍属盘前（开盘 09:30 ET）。**OBS-036：如实记录偏差秒数，勿改 cron。**
窗口：12/09 **约 16:07/16:24 ET → 12/10 约 08:35/08:50 ET**（隔夜 + 周四盘前；承接上一成功档 2026-12-10 约 05:00 HKT 收盘后区间的新闻窗终点：触发约 16:07 ET、成稿约 16:24 ET）。脚本 EDGAR 窗 12/09 16:07:00–12/10 08:50:00 ET。前档已 SHORT 或已只记、且本窗数字/页面指纹未变的事项标「续」，不重抬、不再短推。
日历（本档再核）：NYSE hours-calendars 未列 12/10 休市；近期为 **12/24 周四提前收盘 13:00 ET**、**12/25 周五圣诞节休市**。Nasdaq 假期表同：12/24 Early Close 1:00 p.m.、12/25 Closed。本档按 **12/10 周四常规全日交易（09:30–16:00 ET）**。Nasdaq Trader 日历页本档 302，未采用。

上一成功档：2026-12-10 约 05:00 HKT 收盘后区间（基于 12/09 周三常规收盘·供 12/10 周四，SILENT），报告 `reports/2026-12-10/intraday-range.md`，report `8569de0` / state body `d8caf31` / tip body `14698b4` / tip `76cc92e` / tip record `74b1f12`。`intraday_runs` 已为 162，本档盘前**不改**该计数。

---

## 股票池（universe = 持仓 + 选股 + 关注，去重）

| 来源 | 数量 | 说明 |
| --- | --- | --- |
| 持仓 | 4 | 快照 2026-10-10 05:07 HKT：IBKR 3.5761、INTC 401、NOK 11010、SPCX 1（STK，无期权行）。mini 离线，MacBook 在线但无之前档位用过的只读持仓路径，未现场读取。 |
| 选股 | 64 | 本地副本 sha256 `dad4b148…`，generated_at 2026-10-04T21:09:08+08:00；未现场复核。 |
| 关注 | 暂不可用 | mini 离线；不以 11/25 05:20 HKT 缓存当作本档已读。 |
| 去重合计 | **67** | 4+64−重叠 SPCX。 |

---

## 1. 宏观（本窗；官方节点优先）

- **BLS 11 月 CPI【本窗新发布，重大宏观 → SHORT】**：BLS 官网本档 200，已读官方原文：`news.release/cpi.htm`、`news.release/cpi.nr0.htm`、`news.release/archives/cpi_12102026.htm`、PDF `news.release/pdf/cpi.pdf`（Last-Modified `Thu, 10 Dec 2026 12:53:52 GMT` = 07:53:52 ET，页面仍带「embargoed until 8:30 a.m. (ET) Thursday, December 10, 2026」字样）。发布号 **USDL-26-1764**，标题 **CONSUMER PRICE INDEX – NOVEMBER 2026**。本档抓取约 08:32 ET，已过 08:30 ET 发布时点；BLS 首页同日更新为「CPI for all items decreases 0.1% in November; gasoline falls」。官方原文要点：
  - 总体 CPI-U **11 月环比 −0.1%（季调）**，此前 10 月 +0.4%、9 月 +0.6%；**同比 +3.7%**（未季调）。
  - 能源指数**环比 −4.6%**（10 月 +0.7%）；汽油**环比 −8.6%**，是当月总体下降的最大贡献项，抵消了其他主要分项的上涨；食品**环比 +0.5%**（食品在家 +0.6%、外出就餐 +0.3%）。
  - **核心 CPI（剔除食品和能源）环比 +0.2%**，此前连续 3 个月各 +0.3%；住房（shelter）**环比 +0.4%**；二手车 −1.6%、服装 −0.1% 为少数下降的主要分项。
  - 同比：核心 **+2.9%**；能源 +13.9%（汽油 +22.2%）；食品 +3.4%。
  - 注：BLS 注明 2025 年 11 月数据因 2025 年拨款中断不可用。
  - 预期对比（媒体线索，非官方）：CNBC 08:31 ET「U.S. consumer prices dip in November, but annual rate still 3.7%」称总体环比、同比及核心环比、核心同比「均符合 Dow Jones 共识」；CNBC 12/09 16:38 ET 前瞻稿曾写核心环比 Dow Jones 共识为 +0.3%。
- **BLS 11 月实际收入【本窗新发布，与 CPI 同一时点，并入上述宏观】**：官方 PDF `news.release/pdf/realer.pdf`（Last-Modified 12:06:30 GMT = 07:06:30 ET，USDL-26-1766）及 `news.release/realer.htm` 200。所有雇员实际平均时薪 **10 月→11 月 +0.3%（季调）**，源于名义平均时薪 +0.2% 与 CPI-U −0.1%；实际平均周薪环比 +0.3%（平均工时无变化）。**同比（2025-11→2026-11）实际平均时薪 −0.7%**，实际平均周薪 −0.4%。
- **劳工部初请失业金【本窗新发布，例行，只记不抬】**：`dol.gov/ui/data.pdf` 本档已更新为 **8:30 A.M. (ET) Thursday, December 10, 2026** 版（上一档为 12/03 版）。截至 **12/05 当周**季调初请 **193,000**，较前周未修订值 181,000 **+12,000**；4 周均值 **191,750**（−2,250）。截至 11/28 当周续请 **1,661,000**（−51,000），投保失业率 1.1%。未见异常。
- **BEA 州级实际 PCE 与实际个人收入 2025【本窗新发布，州级年度数据，例行，只记不抬】**：BEA 首页当前发布更新为 **December 10, 2026**「Real Personal Consumption Expenditures by State and Real Personal Income by State, 2025」：州级实际 PCE 在 47 个州及特区上升，变动幅度从佛罗里达 +5.6% 到内布拉斯加与犹他 −0.1%，全国 +2.6%；州级实际个人收入在 47 个州及特区上升，西弗吉尼亚 +5.7% 至艾奥瓦 −0.6%，全国 +2.5%。BEA 日程页「Page last modified on 12/10/26」，下一档为 **12/18 8:30 AM**「U.S. International Transactions and Investment Position, 3rd Quarter 2026」。
- **BLS 12 月日程（本档 200）**：12/10 周四 08:30 AM CPI 与实际收入（11 月）——已发布；**12/15 周二 08:30 AM PPI（11 月）**；日程页 Last Modified Date 仍为 December 07, 2026。
- **FOMC 12/08–12/09 决议【续，12/09 盘中第六档已 SHORT，不再短推】**：Fed press_all RSS 与上一档逐字节相同，最新两条仍为 19:00:00 GMT（14:00 ET）的 FOMC 声明与 SEP；press_monetary RSS（探测脚本 200）与上一档逐字节相同；讲稿 RSS 与上一档相同，最新仍为 11/30 Bowman。12/09 会议纪要路径 `fomcminutes20261209.htm` 仍 **404**；Fed 新闻活动页「FOMC Minutes」仍列 October 27-28, 2026 纪要。决议与 SEP 数字不变（12–0 加息 1/4 至 4%–4.25%；SEP 联邦基金利率中位数 2027 年底 4.6%、2026 年底 4.1%）。
- **FOMC 发布会文字稿【续，上一档收盘后区间读后判续】**：文字稿 PDF `/mediacenter/files/FOMCpresconf20261209.pdf` 本档 200，Last-Modified 仍为 `Wed, 09 Dec 2026 20:46:44 GMT`（15:46:44 ET），与上一档**逐字节相同（md5 一致）**，仍为 6 页「Transcript of Chairman Warsh's Press Conference Opening Statement」，页眉 PRELIMINARY，结尾为「…to take any questions you might have」，**仍不含问答**。变化仅为页面链接：发布会页（Last-Modified 21:22:47 GMT = 16:22:47 ET）「Related Information」新增「Press Conference Transcript (PDF)」指向同一 PDF；FOMC 日历页 December 8-9 条目新增「Press Conference」链接；新闻活动页「FOMC Press Conference」栏由 October 27-28 会议改为 December 8-9 会议（该页 PDF 链接文字仍为「Opening Statement (PDF)」）。**完整问答文字稿未新挂出，无新政策信号**，标续。
- **Atlanta Fed GDPNow 1.5%【续】**：专页当前卡片仍为 **1.5%** Fourth-Quarter GDPNow Estimate for 2026:Q4，**Updated: December 09, 2026**，**Next update: December 16, 2026**；跟踪幻灯片 Last-Modified 仍 `Wed, 09 Dec 2026 15:42:26 GMT`，模型数据表仍 `Wed, 09 Dec 2026 15:42:02 GMT`。标续。
- **联邦公报【只记不抬】**：12/10 正式刊登 documents count **132**（上一档为 0，为每日例行刊登批次），多为 FAA 适航指令、CFPB Regulation Z 年度门槛调整、信息收集通知等；含联邦公报办公室「Publication Procedures for Federal Register Documents During a Funding Hiatus」通知。12/10 公开审查（PI）count **0**；12/09 PI count 仍 **135**。非 CPI/就业/利率决议级宏观数据。
- **白宫 / 财政部 / EIA / Fed H.15 / H.4.1 / 纽联储【续】**：白宫 news / briefing 最新仍为 12/09 稿（前档已记）；财政部新闻列表最新仍为 12/09「FATF Report Recognizes U.S. Leadership…」；EIA NGS 仍为截至 November 27, 2026 当周，Released December 3, 2026，Next Release December 10, 2026（周四 10:30 ET，本档未到点）；H.4.1 现行页仍为 December 03, 2026，`h41_20261210.htm` 404（周四 16:30 ET）；Fed H.15、纽联储新闻页可见文本与上一档无差异。
- 指数与风险资产（Yahoo；周三官方收/16:00 棒为对照；周四盘前用 1 分钟 includePrePost 棒。**期货与商品 1 分钟棒本档最后一根停在约 08:25–08:27 ET（数据延迟），为 CPI 发布前**）：股指现货无周四盘前棒，停在周三官方收：道指 **50,735.17**、标普 **7,258.07**、纳指 **24,063.38**。股指期货周四约 08:27 ET：ES=F **7,235.75**（周三 16:00 棒 7,279.0，约 −0.59%）、NQ=F **26,725**（周三 16:00 棒 26,981，约 −0.95%）、YM=F **50,462**（周三 16:00 棒 50,843，约 −0.75%）。**^VIX** 周四约 08:22 ET **21.03**（周三 16:00 棒 20.56）。十年期美债（^TNX）周四约 08:22 ET **4.955**（周三 4.937）。WTI（CL=F）约 08:27 ET **82.83**（周三 16:00 棒 82.29，约 +0.66%）；布伦特（BZ=F）**90.53**（周三 16:00 棒 88.08，约 +2.78%）；黄金（GC=F）**3,826.8**（周三 16:00 棒 3,878.1，约 −1.32%）。价量单独不够抬。

---

## 2. 持仓公司（本窗）

- **SPCX（Space Exploration Technologies Corp.）【续，已在 12/07 盘前 SHORT】**：EDGAR SPCX 最新申报仍为 **2026-12-07 07:28:24 ET** 受理的 8-K Item 8.01（`0001628280-26-077534`），**之后无新申报**。spacex.com 首页/updates 与 SpaceX IR 首页可见文本与上一档无实质差异（IR 首页仅多出邮件订阅表单校验提示）；IR 列表/详情 404；Trump Account 官方 PDF Last-Modified 仍为 `Wed, 25 Nov 2026 19:15:25 GMT`。本窗媒体：亚利桑那县批准 500 亿美元超算园区用地（Bloomberg 02:34 ET、Yahoo 05:54 ET 等）、SpaceX 回应 AT&T 关于 Starlink Mobile 频谱的说法（00:35 ET 等）、Starbase 批准税收减免协议、合并谈判后续分析。**均为媒体转述或地方政府程序，未见对应发行人 8-K/IR 新稿**，只作线索不抬。周四盘前 1 分钟棒 **138.8708**（08:37 ET），相对周三官方收 **137.98** 约 **+0.65%**；CPI 前 08:29 ET 棒 138.84。`preMarketPrice` 空。价量单独不够抬。
- **IBKR**：本窗 EDGAR 无新申报（最新仍为 2026-12-02 16:01 ET Form 4 `0001381197-26-000165`）。IBKR 新闻稿列表最新仍为 **December 7, 2026**「Interactive Brokers Adds US Exchange Routing to Overnight Trading…」（前档已记）；IBKR IR 首页本档 403，未采用。媒体为 Zacks/Motley Fool 对比与行情稿，二手。周四盘前 1 分钟棒 **78.58**（08:33 ET，CPI 后），相对周三官方收 **79.73** 约 **−1.44%**；此前 05:15 ET 棒 79.21。价量单独不够抬。
- **INTC**：本窗 EDGAR 无新申报（最新仍为 2026-11-16 13F-HR）。intc.com 新闻稿列表最新仍为 **Nov 23, 2026**「Intel Corporation to Participate in Upcoming Investor Conferences」；intel 新闻室 403。媒体为股价预测、AI CPU 需求与供应约束等评论，无新 8-K。周四盘前 1 分钟棒 **56.05**（08:37 ET），相对周三官方收 **57.55** 约 **−2.61%**；CPI 前 08:29 ET 棒 56.36。价量单独不够抬。
- **NOK**：本窗 EDGAR 无新 6-K（最新仍为 **2026-12-08 12:26:54 ET** 6-K `0001104659-26-135481`，12/08 已只记的自有股例行公告，标续）。Nokia 新闻室「Latest news」最新仍为 **December 09, 2026**「Nokia and SK Telecom collaborate on RAN Digital Twin using NVIDIA technology…」（前档已见）；releases 列表 403。周四盘前 1 分钟棒 **7.9205**（08:37 ET），相对周三官方收 **7.99** 约 **−0.87%**；CPI 前 08:29 ET 棒 7.94。价量单独不够抬。

**持仓四只本窗 EDGAR 申报 0；无新的持仓官方硬事件。**

---

## 3. 选股摘记（不构成持仓短推）

脚本窗口 12/09 16:07 ET 起，**67/67**，命中 **31**，**持仓 0**；其中 TLN Form 4（16:09:49）、MSFT 8-K 5.07（16:11:18）、SO Form 144（16:13:21）、OKLO Form 4（16:21:50）、JPM 424B2 ×2（16:09:54、16:11:29）共 6 条已被上一档收盘后区间记录，标续。本窗新见 25 条：

- **NVDA 8-K Item 5.02**（2026-12-09 16:39:34 ET 受理，`0001045810-26-000100`）：薪酬委员会 12/07 批准高管薪酬调整——黄仁勋于 11/11 因违反公司行为准则与利益冲突政策辞职，当时放弃全部未归属股权（按 11/11 收盘价约 **1.89 亿美元**）；复职后委员会决定、黄仁勋同意，至 2028 财年末基本年薪降至 **1 美元**、不参加现金激励计划、2027 年 3 月高管薪酬流程中不获新股权；向 Kress、Parker、Shoquist、Teter 四名高管各授予目标价值 **1,500 万美元**留任 RSU（12/08 生效，两年按季归属）；Kress 因 11 月代理 CEO 获 **25 万美元**现金津贴及目标价值 **2,000 万美元** RSU。选股侧薪酬安排，只记不抬。
- **NVDA 10-Q**（2026-12-09 16:41:29 ET 受理，`0001045810-26-000101`，截至 10/25 的季度）：法律程序部分披露 SEC、美国司法部和商务部及多个州政府机构正在调查与 Megaspeed 或其他客户、出口管制合规、黄仁勋相关事项、内控、董事会对黄仁勋的决定及公开披露等有关的事项。选股侧，只记不抬。
- **WAL 8-K Items 8.01/9.01**（2026-12-09 20:30:24 ET，`0001628280-26-078267`，附件新闻稿）：Western Alliance 董事会授权回购最多 **4 亿美元**普通股，无到期日。只记不抬。
- **TSM 6-K**（2026-12-10 06:25:40 ET，`0001046179-26-000870`）：11 月净营收 **5,619.07 亿新台币**（2025 年 11 月 3,436.14 亿，约 +63.5%）；1–11 月累计 50,475.24 亿（约 +45.3%）。月度营收例行，只记不抬。
- **BEP 6-K**（2026-12-09 16:25:28 ET，`0001104659-26-135958`，附件「Report of Voting Results」）：12/09 特别会议 BEP 安排决议获 **99.66%** 赞成（反对 0.34%），为上一档已记的结构简化获批后续，标续。
- **例行（只记）**：COST DEF 14A / DEFA14A / ARS（16:23–16:28 ET）、V DEF 14A / DEFA14A / ARS（16:45–16:46 ET）为年度股东大会委托书与年报；JPM 424B2 ×9、424B3 ×1、FWP ×1（16:26–18:14 ET）为结构性产品补充；NVDA Form 4（Dabiri 12/07 售 439 股）、META Form 4（Olivan 12/07 售）、SNDK Form 4（Caulfield 12/07 赠与 4,500 股）为内部人例行。

---

## 4. 推送判断

- material_new_holding_event = **false**（持仓四只本窗 EDGAR 0，四只 submissions 最近条无变化；SPCX 8-K 已在 12/07 盘前 SHORT，之后无新官方后续，亚利桑那园区县批准等为媒体转述；NOK 6-K 自有股为 12/08 已只记；IBKR / INTC / NOK 官网无本窗新硬声明。盘前涨跌单独不够抬。）
- major_macro = **true**（**BLS 12/10 08:30 ET 官方发布 11 月 CPI（USDL-26-1764）**：总体环比 −0.1%、同比 +3.7%，核心环比 +0.2%、同比 +2.9%；同日实际收入：实际平均时薪环比 +0.3%、同比 −0.7%。已读 BLS 官方原文。劳工部初请 193,000 例行；BEA 州级年度数据例行；FOMC 决议第六档已 SHORT、发布会文字稿 PDF 与上一档逐字节相同、完整问答未挂出、纪要 404，均续；GDPNow 1.5% 续。）
- should_push_user = **true**
- wake_parent = **true**
- 判定：**SHORT**，需短推峰哥（重大宏观：CPI 官方发布）。

盘中提示（不另构成短推）：今日 EIA 天然气库存 10:30 ET、Fed H.4.1 周四 16:30 ET；BLS **12/15 08:30 ET** PPI（11 月）。

---

### 数据源与方法备注

- 触发 2026-12-10T13:30:08.401Z = 08:30:08 ET / 21:30:08 HKT，较 08:35 **提前约 292 秒**，lateMinutes=0，仍在盘前；**OBS-036 勿改 cron**。
- Finnhub：本档无密钥文件，未跑，不伪造计数。
- EDGAR（data.sec.gov submissions；受理时间转 ET；窗 12/09 16:07–12/10 08:50 ET）：读取 **67/67**，缺失 0、错误 0，命中 **31**（其中 6 条上一档已记，本窗新见 25）。持仓 **0**。选股本窗新见：NVDA 8-K 5.02 ×1 / 10-Q ×1 / 4 ×1、WAL 8-K 8.01,9.01 ×1、TSM 6-K ×1、BEP 6-K ×1、COST DEF 14A/DEFA14A/ARS ×3、V DEF 14A/DEFA14A/ARS ×3、JPM 424B2 ×9 / 424B3 ×1 / FWP ×1、META 4、SNDK 4。
- BLS：CPI 发布页、CPI 存档页、CPI PDF、实际收入页/PDF、12 月日程页本档 200，官方数字取自官方原文；news.release 索引页 403，不把 403 失败页编成事实。
- Yahoo 行情：79/79（NBIS 重试后成功）。周四盘前以 1 分钟 includePrePost 棒为准（持仓约 08:33–08:37 ET）；对照分母为周三 12/09 官方收 IBKR 79.73 / INTC 57.55 / NOK 7.99 / SPCX 137.98。期货/商品/VIX/TNX 1 分钟棒最后一根约 08:22–08:27 ET，早于或接近 CPI 发布时点，不能代表 CPI 后反应。
- 官方宏观与持仓 IR 以官网/SEC 为准；媒体只作线索。
- 未改 cron、未合并 main、未下单、密钥未写入仓库或报告。`intraday_runs` 保持 162。

生成：2026-12-10 约 21:50 HKT · #134 盘前新闻（定时·部分降级·mini 离线不硬连·MacBook 在线未用·持仓快照·关注暂不可用·选股本地副本未现场复核·无 Finnhub·EDGAR 67/67 命中 31 持仓 0·BLS 11 月 CPI 官方发布 环比 −0.1%/同比 3.7%、核心环比 +0.2%/同比 2.9%·FOMC 决议第六档已 SHORT 续·发布会完整问答文字稿未挂出·GDPNow 1.5% 续·SHORT）
