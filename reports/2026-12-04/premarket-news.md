# 盘前新闻（持仓+选股+关注）· 2026-12-04 周五（常规完整交易日）

> 降级说明：ListMachines 约 **21:41 HKT 2026-12-04** 再查：Mac mini（machineId 072d4fa3-…）**离线**，MacBook（machineId 6720f21c-…）**在线**，iPhone Duo（machineId 5b285246-…）**离线**。合天引擎 Gateway 默认在 Mac mini，本档未能现场读取。按既有口径**未使用、未重启、未硬连 MacBook 上的引擎**，未 SSH、未重建 /tmp/asst_get.py。持仓股数沿用 **2026-10-10 05:07 HKT** 快照（IBKR 3.5761 / INTC 401 / NOK 11010 / SPCX 1，STK；无期权行）；**不能把读不到的实盘持仓当成已清仓**；快照后若有成交，股数可能不准。选股 64 只为本地副本（generated_at 2026-10-04T21:09:08+08:00，sha256 `dad4b148699bfd8cf231ba7a05257e34f2fe761fb0edb6b197fbc082f4860a40`，data_as_of 2026-10-02），**本档未现场复核**。Mac mini 35 只名单（sha256 `76bec485…`）**不用**。关注列表 **暂不可用**；不以 11/25 05:20 HKT 缓存（watch=NOK）当作本档已读，亦不计入新票。股票池去重 **67**（4 持仓 + 64 选股 − 重叠 SPCX）。Finnhub：**本档无密钥文件**（/tmp/finnhub_key.txt 不存在；未从钥匙串或 git 历史恢复），**未跑** company-news / general / quote，不伪造计数。Yahoo 1 分钟 includePrePost（BRK.B 按 BRK-B）符号 **78/78**。个股 regularMarketPrice 多为周四官方收盘；本档**有**周五盘前 1 分钟成交（持仓四只均有；67 只中 60 只有周五盘前棒，AES / BEP / RGLD / SIG / SII / WAL / ZION 本档未见盘前成交），Yahoo preMarketPrice 字段多为空，**以周五 1 分钟盘前棒为准，不能把周四收盘或周四盘后 last 写成今日盘前**。指数现价仍停在周四官方收，无周五盘前 1 分钟棒。股指期货、VIX、十年期美债、原油、黄金本档约 08:27–08:32 ET 有有效价。EDGAR **67/67**，命中 29，持仓 0。官方页主脚本合计 **200×110、404×49、403×5、500×2**。本窗首次核到劳工统计局 11 月就业形势官方印发（USDL-26-1747，08:30 ET），故 **SHORT**。

模式：**盘前新闻**（定时 Mon–Fri 美东 08:35，OBS-036 / SUG-021，峰哥 2026-10-25 定；timing exact / lateMinutes 0）· 运行时刻 2026-12-04 21:41 HKT / 08:41 ET
触发：2026-12-04T13:39:49.465Z ≈ 08:39:49 ET / 21:39:49 HKT，较 08:35 约晚 **289 秒**，仍在盘前卡点（timing exact / lateMinutes 0），**OBS-036 勿改 cron**。
窗口：12/03 约 **17:00 ET → 12/04 约 08:35/08:50 ET**（上一档收盘后区间 run1204e 新闻窗/EDGAR 截至 17:00 ET 12/03；触发 08:39:49 ET，抓取约 08:41–08:44 ET 起，脚本截止 08:50 ET；已报事项标续，不重抬）。
行情口径：**2026-12-04 周五为常规完整交易日，不是休市，也不是提前收盘日**。官方日历再核：[NYSE hours-calendars](https://www.nyse.com/markets/hours-calendars) 与 [Nasdaq 假期表](https://www.nasdaq.com/market-activity/stock-market-holiday-schedule)。对照周四 2026-12-03 常规收盘（与区间档一致，**不是今日盘前**）：IBKR **77.15（+0.70%）**、INTC **63.06（+4.23%）**、NOK **8.235（+3.20%）**、SPCX **138.74（−0.81%）**。本档 Yahoo regularMarketPrice：IBKR 77.15、INTC 63.06、NOK **8.24**、SPCX 138.74；对照盘前涨跌以区间档官方收为准，NOK 不用 8.24 作分母。**AES 例外**：Yahoo regularMarketTime 仍为 **2026-12-03 09:32 ET**、价 **15.04**，本档亦无周五盘前 1 分钟棒；**不得把 15.04 写成 12/03 官方 16:00 ET 收盘，也不得写成今日盘前**。周四盘后 last（本档 1 分钟棒，不是今日盘前）：IBKR 77.30（18:16 ET）、INTC 63.0886（19:59 ET）、NOK 8.2499（19:55 ET）、SPCX 138.93（19:59 ET）。**周五盘前 1 分钟**（抓取约 08:41–08:42 ET）：IBKR **76.27**（08:13 ET，相对周四官方收约 **−1.14%**）、INTC **60.2051**（08:42 ET，约 **−4.53%**）、NOK **7.8993**（08:42 ET，相对官方收 8.235 约 **−4.08%**，相对本档 Yahoo 显示 8.24 约 **−4.13%**）、SPCX **136.14**（08:42 ET，约 **−1.87%**）。INTC 周四 16:00 ET 的 1 分钟收为 63.16，官方收为 **63.06**，对照盘前用官方收。指数现价仍停在周四官方收：道指 **51,156.87（−0.20%）**，标普 500 **7,405.98（+0.06%）**，纳斯达克综指 **24,773.02（+0.34%）**，无周五盘前 1 分钟棒。股指期货用约 **08:32 ET 12/04** 的 regularMarketPrice：YM=F **51,364（+0.25%，prev 51,238）**，ES=F **7,386.25（−0.39%，prev 7,415.5）**，NQ=F **27,278.5（−1.37%，prev 27,656.5）**。十年期美债收益率约 08:27 ET **5.074%**（相对周四官方收 5.076 约 **−0.04%**）。WTI 约 08:32 ET **82.20**（相对周四官方收 **84.27** 约 **−2.46%**；Yahoo prev 84.36，不用该 prev 作唯一分母）。布伦特 Yahoo BZ=F 约 08:32 ET **87.88**（相对周四官方收 **90.12** 约 **−2.49%**；本档 Yahoo prev 为 **92.94**，与区间档已指出的结算修订问题同类，**不把 92.94 当作今日涨跌分母**）。VIX 约 08:27 ET **19.93**（相对周四官方收 **18.42** 约 **+8.20%**；Yahoo prev 18.46，meta 约 +7.96%）。GC=F 约 08:32 ET **3,722.2**（相对周四 16:00 ET 1 分钟 3,767.7 约 **−1.21%**，相对 Yahoo prev 3,770.9 约 **−1.29%**）。期货 / VIX / 油价 / 金价 / 盘前涨跌为隔夜波动，**不是周五股票日K，单独不够抬**。

上一档：`reports/2026-12-04/intraday-range.md` 收盘后区间（基于 12/03 周四常规收盘·供 12/04 周五，**SHORT**；白宫官方确认签署 H.R. 2347；报告 commit 046173a；state body d3d7178；tip body 5eb966b；tip f0dc4db；tip record ad3e4cf）。上一盘前：`reports/2026-12-03/premarket-news.md` **SILENT**（commit 820752a）。本窗已报事项标续，不重抬。

## 股票池（universe = 持仓 + 选股 + 关注，去重）

| 来源 | 读取位置 | 状态 | 数量 | 标的 |
|---|---|---|---:|---|
| 持仓 | Mac mini 离线，未读 Gateway / HMAC；MacBook 在线但未用其引擎；沿用快照 2026-10-10 05:07 HKT（STK；无期权行）；空结果不当清仓、不硬连 | 降级·快照 | 4 | IBKR, INTC, NOK, SPCX |
| 选股 | 本地 64 只副本（sha256 dad4b148…，generated_at 2026-10-04），本档未现场复核 | 本地副本 | 64 | 见既有名单 |
| 关注 | Mac mini 离线，HMAC 关注列表本档不可读；不以 11/25 05:20 HKT 缓存当作本档已读 | **暂不可用** | — | — |
| **去重合计** | — | — | **67** | 重叠：持仓∩选股 SPCX；关注不可用，不计入新票 |

---

## 1. 宏观（本窗；官方节点优先）

- **新 · 劳工统计局 11 月就业形势（USDL-26-1747，本窗首次核到官方印发，升格）：** 官方新闻稿 [Employment Situation Summary](https://www.bls.gov/news.release/empsit.nr0.htm)、[现行完整稿](https://www.bls.gov/news.release/empsit.htm)、[12/04 档案页](https://www.bls.gov/news.release/archives/empsit_12042026.htm) 与 [PDF](https://www.bls.gov/news.release/pdf/empsit.pdf) 本档均为 HTTP 200。标题为 **THE EMPLOYMENT SITUATION — NOVEMBER 2026**；稿面写明 embargo 至 **8:30 a.m. (ET) Friday, December 4, 2026**，编号 **USDL-26-1747**。可见官方数字：非农就业 11 月基本持平，计 **−6,000**；失业率变动不大，为 **4.0%**；失业人数 **690 万**，变动不大（一年前失业率 4.5%、失业人数 780 万）。前 12 个月平均每月增加 67,000。劳动参与率变动不大，为 **61.8%**；就业人口比不变，为 **59.3%**。因经济原因从事非全日制工作的人数减少 384,000，至 450 万；不在劳动力、但目前想工作的人数减少 547,000，至 550 万；灰心失业者减少 120,000，至 328,000。私营部门全体雇员平均时薪增加 8 美分或 **0.2%**，至 **38.10 美元**，同比 **+3.0%**；生产与非管理雇员时薪同样增加 8 美分或 0.2%，至 32.86 美元。全体雇员平均工时仍为 **34.4 小时**；制造业工时不变，为 40.5 小时，加班增加 0.1 小时至 3.2 小时。修订：9 月由 **+60,000 下修至 +3,000**（−57,000），10 月由 **+165,000 下修至 +144,000**（−21,000），两月合计较此前少 **78,000**。各大主要行业 11 月就业变动不大；医疗保健继续上行（+17,000，慢于前 12 个月平均 +30,000），制造业继续上行（+13,000）。下次就业形势（2026 年 12 月数据）日程为 **2027 年 1 月 8 日 08:30 ET**。这是本窗新的重大官方宏观印发，**升格短推**。CNBC 经济 RSS 08:35 ET 标题与官方 −6,000 / 失业率 4% 相符，以 BLS 官网稿为准，不把媒体稿当作印发点。CNBC 12/04 live / 日页 / jobs 专题本档 **404**。

- **续 · 白宫许可改革已签署 H.R. 2347 / BAAJA：** 官方简报 [Congressional Bill H.R. 2347 Signed into Law](https://www.whitehouse.gov/briefings-statements/2026/12/congressional-bill-h-r-2347-signed-into-law/) 本档 HTTP 200，`datePublished` 仍为 **2026-12-03T20:09:01+00:00**（**15:09:01 ET**），`dateModified` 仍为 **2026-12-03T20:09:02+00:00**。事实清单 `datePublished` 仍为 **2026-12-03T20:17:30+00:00**（**15:17:30 ET**），`dateModified` 仍为 **20:17:31+00:00**。已在 12/04 收盘后区间 SHORT，本档标续，**无新打印点**。

- **续 · ADP 11 月全国就业报告：** 官方新闻稿 [ADP National Employment Report: Private-Sector Employment Increased by 76,000 Jobs in November](https://mediacenter.adp.com/2026-12-02-ADP-National-Employment-Report-Private-Sector-Employment-Increased-by-76,000-Jobs-in-November) 本档 HTTP 200；页面注释仍为 `ITEMDATE: 2026-12-02 08:15:00 EST`。可见数字未变：私营部门 11 月新增 **76,000**，10 月由 **86,000 下修至 67,000**；基本薪酬同比 **+3.3%**，总薪酬同比 **+4.8%**。已在 12/02 盘前 SHORT，本档标续。这不是非农。不带逗号的备用路径本档仍 404。

- **续 · GDPNow 3.1%：** [亚特兰大联储 GDPNow 专页](https://www.atlantafed.org/cqer/research/gdpnow) 可见正文仍为 **3.1%** Fourth-Quarter GDPNow Estimate for 2026:Q4，**Updated: December 01, 2026**，**Next update: December 08, 2026**。官方跟踪幻灯片 Last-Modified 仍为 **2026-12-01 15:55:09 GMT**，模型表仍为 **2026-12-01 16:13:58 GMT**。已 SHORT，本档标续，**无新打印点**。

- **续 · ISM 11 月服务业 PMI 55.8% 与制造业 PMI 55.4、标普全球美国制造业 PMI 53.8：** 已在此前 SHORT，本档标续。未见新的官网印发点。

- **续 / 只记 · EIA 天然气周报与 WPSR：** [NGS 官方页](https://ir.eia.gov/ngs/ngs.html) HTTP 200，Last-Modified 仍为 **Thu, 03 Dec 2026 14:36:41 GMT**，库存仍为 **3,834 Bcf / −24 Bcf**（周截止 11/27，12/03 10:30 ET 印发）。WPSR overview.pdf Last-Modified 仍为 **Wed, 02 Dec 2026 14:35:26 GMT**。标续，不重抬。

- **续 / 只记 · 联储 H.4.1：** 现行页标题为 **H.4.1 — December 03, 2026**，即周四常规更新，已在收盘后区间只记不抬，本档标续。12/04 货币/其他新闻稿探测路径均为 404；Fed RSS 本窗 0 条。未见新的利率决议。媒体关于电话或利率路径的转述，无对应官方印发，只记不抬。

- **交易日历（官方再核，写入口径而非短推）：** 今日（12/04 周五）与昨日（12/03 周四）均为常规完整交易日。表中仍可见 **12/24** 提前收盘、**12/25** 休市。是已知日历，**不够抬**。

- **只记 · 联邦公报：** 12/04 已刊 count=**112**（例行日刊，不是非农/CPI/FOMC，不够抬）。12/04 Public Inspection available_on count=**0**；带 [is] 的路径本档仍为 **500**。12/03 已刊 count=118。

---

## 2. 持仓公司（本窗）

- **IBKR（续）：** 本窗无新 8-K。IR 首页可见月度指标下载日期仍为 **December 1, 2026**。press-releases.php 本档 404，events 页 403。周五盘前 76.27（08:13 ET），相对周四官方收约 −1.14%，价量不够抬。
- **INTC（续）：** newsroom.intel.com 403；intc.com 新闻稿列表 200。本窗无新 8-K。第三方关于 CFO、晶圆代工或 AI 芯片、OpenAI 收入的报道无对应发行人申报或官网新稿，不抬。周五盘前 60.2051，相对周四官方收 63.06 约 −4.53%，价量单独不够抬。
- **NOK（续）：** 本窗无新 6-K。威胁情报报告新闻稿 JSON-LD `datePublished` 仍为 **2026-12-03T08:00:00+01:00**（02:00 ET），已在 12/03 盘前只记，本档标续，不是 8-K/6-K，不抬。新闻室列表旧路径 404，新闻室首页 200。Utility Connect、2027 财务日历、Neysa、Nokia+NVIDIA/T-Mobile AI-RAN 已报稿维持只记/标续。媒体标题中的 Nokian Tyres 不是诺基亚本公司，不计入。周五盘前 7.8993，相对官方收 8.235 约 −4.08%，价量单独不够抬。
- **SPCX（续）：** Trump Account 官方 PDF Last-Modified 仍为 **2026-11-25 19:15:25 GMT**。IR 首页 200，不是新稿；详情/列表页 404。spacex.com / updates 可见正文几乎为空（仅 “SpaceX”）。特斯拉/SpaceX 并购、OpenAI 收入、分析师评论等媒体转述无 IR/8-K，不抬。周五盘前 136.14，相对周四官方收约 −1.87%，价量单独不够抬。

---

## 3. 选股摘记（不构成持仓短推）

- **TSLA（选股只记，8-K Item 5.07）：** 8-K 受理 **2026-12-03 21:36:52 ET**，填写日 2026-12-04（[0001628280-26-077324](https://www.sec.gov/Archives/edgar/data/1318605/000162828026077324/0001628280-26-077324-index.htm)）。事项为 **Item 5.07 Submission of Matters to a Vote of Security Holders**。正文称 2026 年 12 月 3 日年度股东大会三项提案：第 1 项选出 Class I 董事 Elon Musk、Robyn Denholm、JB Straubel；第 2 项以非约束咨询方式批准高管薪酬，获通过；第 3 项批准续聘 PricewaterhouseCoopers LLP 为截至 2026 年 12 月 31 日财年的独立注册会计师事务所，获通过。落款 Date: December 3, 2026。这是选股侧例行股东大会投票结果 8-K，只记，不抬持仓。此前 12/02 的 DEFA14A 已在前档只记。周五盘前约 419.80（08:42 ET），相对周四收 424.76 约 −1.17%，不够抬。

- **AES（选股只记，不是持仓）：** 本窗 Form 4 ×15，受理均在 **2026-12-04 06:04 ET**。私有化 8-K 已在前档只记。本档 Yahoo 仍无 12/03 官方 16:00 收盘，亦无周五盘前棒；不得把 15.04 写成收盘或今日盘前。

- 其余本窗 EDGAR 以例行为主，只记不抬：JPM 424B2 ×7；COP Form 4 ×4（12/03 17:00 ET，落在本窗起点）；AAPL Form 4 ×1；CRWV Form 4 ×1。

- 选股盘前（相对各自 Yahoo regularMarketPrice，不是持仓短推）：NVDA 约 144.10（08:42 ET，相对周四收 150.57 约 −4.30%），AMD 约 469.49（约 −4.27%），MU 约 729.70（约 −4.13%），LITE 约 579.46（约 −5.42%），MSFT 约 455.78（约 −2.43%），NBIS 约 108.00（约 −5.96%），CRWV 约 50.81（约 −6.98%），SNDK 约 98.1908（约 −2.90%）。价量单独不够抬。第三方关于 OpenAI 收入、芯片股的报道无对应发行人官方新稿，不抬持仓。

---

## 4. 推送判断

- material_new_holding_event = **false**（持仓四只本窗 EDGAR 0；NOK 威胁情报报告已在前档只记，datePublished 未变；IBKR / INTC / SPCX 无新的 8-K 或 IR 新稿；盘前涨跌单独不够抬）
- major_macro = **true**（本窗首次核到 BLS 11 月就业形势官方印发，USDL-26-1747，08:30 ET：非农 −6,000，失业率 4.0%，9 月与 10 月合计下修 78,000。白宫 H.R. 2347、ADP、GDPNow、ISM、EIA、H.4.1 均已报，本档标续，不再因同一打印点短推。）
- should_push_user = **true**（重大官方宏观新印发 → **SHORT**）
- wake_parent = **true**（文字+语音短推峰哥）
- 本档只做盘前新闻。盘中提示（不构成额外短推）：今日无已核的新联储决议；GDPNow 下次更新日仍为 12/08；12 月就业形势日程为 2027-01-08 08:30 ET。

---

### 数据源与方法备注

- 触发 2026-12-04T13:39:49.465Z ≈ 08:39:49 ET / 21:39:49 HKT，较 08:35 约晚 289 秒，**OBS-036 勿改 cron**。
- Finnhub：本档无密钥文件，未跑 company-news / general / quote，不伪造计数。
- EDGAR 抽查（data.sec.gov，17:00 ET 12/03–08:50 ET 12/04，受理时间转到 ET）：持仓 IBKR/INTC/NOK/SPCX **0** 条新申报。选股侧见上文 TSLA 8-K Item 5.07、AES Form 4 ×15 及例行 424B2/Form 4。命中 29 条，读取 67/67，缺失 0、错误 0。
- 官方抓取主脚本合计 **200×110、404×49、403×5、500×2**；另核 GDPNow 资产头 200（Last-Modified 未变），SpaceX PDF 200（Last-Modified 未变），BLS 11 月就业形势现行稿/新闻稿/档案/PDF 200，诺基亚威胁情报新闻稿 200，TSLA 8-K 索引与正文 200。Exa 未用。
- 个股周五盘前以 1 分钟 includePrePost 棒为准，不是周四收盘或盘后 last，也不是 IB Gateway 估值；持仓股数为 10/10 快照。BRK.B 按 BRK-B，78/78。67 只中 60 只有周五盘前棒。INTC 对照盘前用官方收 63.06，不用 16:00 ET 1 分钟 63.16。布伦特对照用周四官方收 90.12，不用本档 Yahoo prev 92.94。
- ADP 11 月全国就业、GDPNow 3.1%、ISM 55.8 / 55.4 与 S&P 53.8、PCE/GDP、FCC DA-26-1273、SpaceX IR Trump Account、EIA NGS 与 WPSR、白宫 H.R. 2347 签署、IBKR 11 月指标、H.4.1 12/03 更新，本档均标续或只记，不重抬。
