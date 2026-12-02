# 盘前新闻（持仓+选股+关注）· 2026-12-02 周三（常规完整交易日）

> 降级说明：ListMachines 约 **21:38 HKT 2026-12-02** 再查：Mac mini（machineId 072d4fa3-…）**离线**，MacBook（machineId 6720f21c-…）**离线**，iPhone Duo（machineId 5b285246-…）**离线**。**不要硬连**。未 SSH、未硬连、未重建 /tmp/asst_get.py。合天引擎 Gateway 与 HMAC 助手脚本本档均未能现场读取。持仓股数沿用 **2026-10-10 05:07 HKT** 快照（IBKR 3.5761 / INTC 401 / NOK 11010 / SPCX 1，STK；无期权行）；**不能把读不到的实盘持仓当成已清仓**；快照后若有成交，股数可能不准。选股 64 只为本地副本（generated_at 2026-10-04T21:09:08+08:00，sha256 `dad4b148699bfd8cf231ba7a05257e34f2fe761fb0edb6b197fbc082f4860a40`，data_as_of 2026-10-02），**本档未现场复核**。Mac mini 35 只名单（sha256 `76bec485…`）**不用**。关注列表 **暂不可用**；不以 11/25 05:20 HKT 缓存（watch=NOK）当作本档已读，亦不计入新票。股票池去重 **67**（4 持仓 + 64 选股 − 重叠 SPCX）。Finnhub：**本档无密钥文件**（/tmp/finnhub_key.txt 不存在；三台离线，未从钥匙串或 git 历史恢复），**未跑** company-news / general / quote，不伪造计数。Yahoo 1 分钟 includePrePost（BRK.B 按 BRK-B）符号 **78/78**。个股 regularMarketPrice 仍为周二官方收盘；本档**有**周三盘前 1 分钟成交（持仓四只均有；67 只中 59 只有周三盘前棒，AES / BEP / ETR / SII / SO / WAL / XEL / ZION 本档未见盘前成交），Yahoo preMarketPrice 字段多为空，**以周三 1 分钟盘前棒为准，不能把周二收盘或周二盘后 last 写成今日盘前**。指数现价仍停在周二官方收，无周三盘前 1 分钟棒。GC=F 本档约 08:30 ET 有有效价 3672.5。EDGAR **67/67**，命中 90，持仓 0。官方页主脚本合计 **200×80、403×3、404×30、500×1、000×1**（IBKR IR 首次超时，随后重试 200）；另补 ADP 官方新闻稿 / 媒体中心 / 研究页均为 200，GDPNow 幻灯片与模型表 HEAD/GET 200，SpaceX Trump Account PDF 200。CNBC 12/02 live / 日页本档 **404**（改用 RSS；12/01 live 页本档 200）。spacex.com / updates 本档 HTTP 200，但可见正文几乎为空（仅 “SpaceX”），不能当成新的官网更新；IR 列表 / press-releases / Trump Account 详情页 **404**，IR 首页 200（与上一档可见文本差仅在订阅表单校验/验证码报错缺省，**不是新的 IR 稿**）。FCC 头条页 200，可见最新仍为 11/30；DA-26-1273 声明页与轨道数据中心页 HTTP 200 但正文为 Page Not Found；PDF 本档可取（真实 PDF，sha256 `88bca7023cd899919fa2ac4383e3677117792fa1c4d05ca0bc79c5268efe5f3b`），仍为已 SHORT 同一节点，不把首次取到正文当成新印发。newsroom.intel.com 403；intel.com 新闻稿列表 200，文件哈希与可见正文与上一档相同，可见最新仍为 11/23。Nokia 新闻室列表页 404，但具名稿可取，可见正文与已报稿一致。IBKR press 404，IR 首页重试后 200，可见月度指标下载日期仍为 12/01。BLS 假期总表 404，但就业形势日程页 200。商务部新闻/新闻稿 403。BEA 新闻稿索引页仍 404。ISM 制造业专页本档 HTTP 200 但为验证码页，不能当成新印发。联邦公报 Public Inspection 带 [is] 的 12/02 路径仍为 500；available_on=2026-12-02（不带 [is]）为 200 且 **count=0**；12/02 已刊 count=68。本窗持仓无新硬事件；ADP 11 月全国就业报告为新的官方就业印发，故 **SHORT**。

模式：**盘前新闻**（定时 Mon–Fri 美东 08:35，OBS-036 / SUG-021，峰哥 2026-10-25 定；timing exact / lateMinutes 0）· 运行时刻 2026-12-02 21:38 HKT / 08:38 ET
触发：2026-12-02T13:35:38.336Z ≈ 08:35:38 ET / 21:35:38 HKT，较 08:35 约晚 **38 秒**，仍在盘前卡点（timing exact / lateMinutes 0），**OBS-036 勿改 cron**。
窗口：12/01 约 **17:00 ET → 12/02 约 08:35/08:50 ET**（上一档收盘后区间 run1202e 新闻窗约终于 17:00 ET 12/01；触发 08:35:38 ET，抓取约 08:40 ET 起，脚本截止 08:50 ET；已报事项标续，不重抬）。
行情口径：**2026-12-02 周三为常规完整交易日，不是休市，也不是提前收盘日**。官方日历再核：[NYSE hours-calendars](https://www.nyse.com/markets/hours-calendars) 页面哈希与 12/02 收盘后区间档相同；[Nasdaq 假期表](https://www.nasdaq.com/market-activity/stock-market-holiday-schedule) 原始哈希与可见文本略有差异，只多出页头 “Search Nasdaq.com / Data is currently not available” 一类提示，假期表正文未变：Thanksgiving **11/26** 休市；**11/27** 提前于 **1:00 p.m. ET** 收盘；**12/24** 提前收盘、**12/25** 休市；表中无 12/01 或 12/02 假期。对照周二 2026-12-01 常规收盘（与区间档一致，**不是今日盘前**）：IBKR **76.00（−3.86%）**、INTC **62.54（+5.64%）**、NOK **8.145（+2.97%）**、SPCX **137.50（−0.30%）**。周二盘后 last（本档 1 分钟棒，不是今日盘前）：IBKR 76.28（19:41 ET）、INTC 61.8506（19:59 ET）、NOK 8.07（19:59 ET）、SPCX 136.61（19:59 ET）。区间档另记约 16:08 ET 的 AH 打印（IBKR 76.00、INTC 62.10、NOK 8.14、SPCX 136.58），同样不是周三日K，也不是今日盘前。**周三盘前 1 分钟**（抓取约 08:40 ET）：IBKR **76.05**（08:40 ET，相对周二官方收约 **+0.07%**）、INTC **60.745**（08:40 ET，约 **−2.87%**）、NOK **7.9599**（08:40 ET，约 **−2.27%**）、SPCX **136.3984**（08:40 ET，约 **−0.80%**）。指数现价仍停在周二官方收：道指 **50,935.33（+0.22%）**，标普 500 **7,404.20（+0.81%）**，纳斯达克综指 **24,800.05（+1.31%）**，无周三盘前 1 分钟棒。股指期货用约 **08:30 ET 12/02** 的 regularMarketPrice：YM=F **51,282（+0.59%，prev 50,980）**，ES=F **7,427.00（+0.16%，prev 7,415.25）**，NQ=F **27,453（−0.40%，prev 27,563.25）**。十年期美债收益率约 08:25 ET **5.048%**（相对 prev 5.054 约 **−0.12%**；周二官方收 5.054%）。WTI 约 08:30 ET **87.13（+0.83%，prev 86.41）**；周二官方收 86.22。布伦特 Yahoo BZ=F 约 08:30 ET **95.35（+0.59%，prev 94.79）**；本档可见周二 1 分钟常规时段末约 92.06（15:59 ET），周二官方收 92.01——不把不同口径混成同一隔夜涨跌。VIX 约 08:25 ET **19.20**（相对 prev 19.26 约 **−0.31%**；周二官方收 19.31，相对已修订的 11/30 收 21.96 约 −12.07%；不要再用未修订的 21.68）。GC=F 约 08:30 ET **3,672.5（+1.23%，prev 3,627.7）**。期货 / VIX / 油价 / 盘前涨跌为隔夜波动，**不是周三股票日K，单独不够抬**。

上一档：`reports/2026-12-02/intraday-range.md` 收盘后区间（基于 12/01 周二常规收盘·供 12/02 周三，**SILENT**；报告 commit 1fa09a9；state body e83cfb8；tip body 8b143e1；tip 224ddbc；tip record ffc252c）。上一盘前：`reports/2026-12-01/premarket-news.md` **SILENT**（commit 5407919）。12/01 盘中第六档/末档：`reports/2026-12-01/intraday-news.md` **SILENT**（commit eff3c59）。本窗已报事项标续，不重抬。

## 股票池（universe = 持仓 + 选股 + 关注，去重）

| 来源 | 读取位置 | 状态 | 数量 | 标的 |
|---|---|---|---:|---|
| 持仓 | Mac mini、MacBook 本档均离线，未读 Gateway / HMAC；沿用快照 2026-10-10 05:07 HKT（STK；无期权行）；空结果不当清仓、不硬连 | 降级·快照 | 4 | IBKR, INTC, NOK, SPCX |
| 选股 | 本地 64 只副本（sha256 dad4b148…，generated_at 2026-10-04），本档未现场复核 | 本地副本 | 64 | 见既有名单 |
| 关注 | 三台离线，HMAC 关注列表本档不可读；不以 11/25 05:20 HKT 缓存当作本档已读 | **暂不可用** | — | — |
| **去重合计** | — | — | **67** | 重叠：持仓∩选股 SPCX；关注不可用，不计入新票 |

---

## 1. 宏观（本窗；官方节点优先）

- **【SHORT】ADP 全国就业报告，官方新闻稿 2026-12-02 08:15 EST：** [ADP National Employment Report: Private-Sector Employment Increased by 76,000 Jobs in November](https://mediacenter.adp.com/2026-12-02-ADP-National-Employment-Report-Private-Sector-Employment-Increased-by-76,000-Jobs-in-November)（HTTP 200；页面注释 `ITEMDATE: 2026-12-02 08:15:00 EST`；落款 ROSELAND, N.J., Dec. 2, 2026 / PRNewswire）。ADP Research 与斯坦福数字经济实验室合作：美国私营部门 11 月新增就业 **76,000**；10 月由原先的 **86,000 下修至 67,000**。基本薪酬同比 **+3.3%**，总薪酬同比 **+4.8%**。商品生产部门 **+3,000**（其中建筑 +12,000，制造业 −5,000，自然资源与采矿 −4,000），服务业 **+73,000**（教育与卫生 +40,000，休闲酒店 +18,000，金融活动 +13,000，专业与商务服务 −5,000）。小企业 +28,000、中型企业 +37,000、大企业 +13,000。东北部 −7,000，中西部 +25,000，南部 +52,000，西部 +7,000。官方写明下一期（12 月报告）将于 **2027-01-06 08:15 a.m. ET** 发布。这是 ADP 官方就业印发，不是劳工统计局非农，也不是联储利率决议。CNBC RSS 约 08:23 ET 已见转述，引用落到上述官网稿。

- **交易日历（官方再核，写入口径而非短推）**：[NYSE hours-calendars](https://www.nyse.com/markets/hours-calendars) 与 [Nasdaq 假期表](https://www.nasdaq.com/market-activity/stock-market-holiday-schedule) 再确认 Thursday, November 26, 2026 感恩节休市；Friday, November 27, 2026 提前于 1:00 p.m. ET 收盘（合资格期权 1:15 p.m.）；December 24, 2026 提前收盘，December 25, 2026 休市。表中无 12/01 或 12/02 假期。今日为常规完整交易日，是已知日历，**不够抬**。

- **续 · GDPNow 3.1%：** [亚特兰大联储 GDPNow 专页](https://www.atlantafed.org/cqer/research/gdpnow) 可见正文仍为 **3.1%** Fourth-Quarter GDPNow Estimate for 2026:Q4，**Updated: December 01, 2026**，**Next update: December 08, 2026**（去脚本后可见文本与 12/02 区间档相同）。官方跟踪幻灯片 Last-Modified 仍为 **2026-12-01 15:55:09 GMT**，模型表仍为 **2026-12-01 16:13:58 GMT**。已在 12/01 第三档 SHORT，本档标续，**无新打印点**。

- **续 · ISM 11 月制造业 PMI 55.4% 与标普全球美国制造业 PMI 53.8：** 已在 12/01 第二档 SHORT。ISM 专页本档为验证码页，不能当成新印发；未见服务业 PMI 官网新稿。

- **续 · 十月 PCE 与第三季度 GDP 第二次估计：** BEA 对应页哈希与可见正文与区间档相同，标续。

- **记录、不作为本档新节点 · 劳工统计局十月 JOLTS：** 本档 [JOLTS 新闻稿页](https://www.bls.gov/news.release/jolts.htm) 与档案页 `jolts_12012026.htm` 均为 200，可见正文相同。官方写明 **For release 10:00 a.m. (ET) Tuesday, December 1, 2026**，USDL-26-1744：10 月职位空缺 **7.7 million**（变动不大），招聘 **5.4 million**，离职合计 **5.2 million**，其中辞职 3.3 million、裁员与解雇 1.6 million；9 月职位空缺上修 2,000 至 7.5 million。先前多档官网 403，未能核原文；**印发时点在 12/01 10:00 ET，早于本窗 17:00 ET 起点，不作为本档新的 major_macro**。12/02 档案路径 404。

- **续 · EIA Petroleum Marketing Monthly：** 页哈希与区间档相同，第五档已只记不抬，标续。

- **续 · FedNow / Regulation J：** 理事会官方新闻稿 other20261201a（16:00 EST / 12/01）已在 12/02 收盘后区间只记不抬。本窗 12/02 货币政策 / other / enforcement / bcreg 探测均为 404，Fed RSS 0 条。12/02 日历可见例行 H.15 等，未见新的证词或利率决议。Bowman 12/01 证词标续（不是利率决议）。

- **联邦公报：** 12/02 已刊 count=**68**，Public Inspection available_on=2026-12-02 count=**0**（带 [is] 的路径 500）。例行 Notice / Rule 不够抬。USTR 新闻稿列表哈希未变，301 等已报项标续。

- **今日尚未印发：** BLS 就业形势日程页写明 11 月非农为 **Dec. 04, 2026 08:30 AM**，本档尚未到点，不能把日历写成已印发。ISM 服务业常见于随后交易日，本档未见官网新稿。

- 期货、VIX、油价与盘前涨跌单独不够抬。媒体转述（巴菲特去世、英伟达芯片流向、众议院通过 BAAJA 等）无对应官方宏观印发，不抬。

---

## 2. 持仓公司（IBKR / INTC / NOK / SPCX）

- **四只合计：** 本窗 EDGAR 持仓新申报 **0**。material_new_holding_event = **false**。
- **IBKR（续）：** 11 月经纪业务指标官方新闻稿已在 12/01 第四档 SHORT（PDF sha256 `6a94bfc74c82bb160be5d1dd38462b10abaf827bdf7f8e6bbf7cf5ebfed6f393`）。本档 IR 首页可见正文与区间档相同，月度指标下载日期仍为 December 1, 2026。12/8 高盛会议预告标续。press 页 404。周三盘前 76.05，相对周二官方收约 +0.07%，价量不够抬。
- **INTC（续）：** intel.com 新闻稿列表哈希与可见正文未变，可见最新仍为 11/23 投资人会议预告。newsroom.intel.com 403。本窗无新 8-K。周三盘前 60.745，相对周二官方收约 −2.87%，价量不够抬。
- **NOK（续 / 只记维持）：** 本窗无新 6-K。Utility Connect、2027 财务日历、Neysa、Nokia+NVIDIA/T-Mobile AI-RAN 官网商业稿可见正文与已报稿一致，维持只记/标续，不重抬。周三盘前 7.9599，相对周二官方收 8.145 约 −2.27%，价量不够抬。
- **SPCX（续）：** Trump Account 官方 PDF Last-Modified 仍为 **2026-11-25 19:15:25 GMT**。IR 首页 200，不是新稿；详情页 404。FCC DA-26-1273 已 SHORT，本档声明页为 Page Not Found，PDF 可取但仍为同一已报节点，不把 200/取到正文当成新印发。特斯拉/SpaceX 并购、Starlink/伊朗、Bloom/轨道算力等媒体转述无 IR/8-K，不抬。周三盘前 136.3984，相对周二官方收约 −0.80%，价量不够抬。

---

## 3. 选股摘记（不构成持仓短推）

- **SIG（Signet Jewelers，选股只记）：** 8-K（items 2.02、9.01）受理 12/02 06:55 ET，10-Q 受理 08:30 ET。官方附件新闻稿：[Signet Jewelers Reports Third Quarter Fiscal 2027 Results，并更新 2027 财年指引](https://www.sec.gov/Archives/edgar/data/832988/000083298826000290/fy27ex99112x02x26pressrele.htm)，落款 Hamilton, Bermuda, December 2, 2026。销售额 13 亿美元，同店销售较 2026 财年第三季 −2.2%；稀释 EPS 1.30 美元（上年同期 0.49 美元），调整后稀释 EPS 1.32 美元（上年同期 0.63 美元）；公司称上调调整后 EPS 指引中值。Yahoo 周三盘前约 96.60（08:20 ET），相对周二收 107.97 约 −10.53%。这是选股发行人业绩稿，**不是持仓四只的硬事件，不抬本档持仓判断**。
- **GFI（Gold Fields，选股只记）：** 6-K 受理 12/02 06:01 ET，Sens 公告：12 月 2 日向 Northern Star Resources 董事会提交修订后的非约束、指示性、附条件提议，对价为每股 0.3125 股 Gold Fields 普通股另加 9.75 澳元现金（现金部分较首轮提议增加 2.50 澳元），并称隐含价值约 29.50 澳元、较首轮现时隐含价值高 10.3%。选股侧只记，不抬持仓。
- **LITE（Lumentum，选股只记）：** 425 受理 12/01 17:20 ET，称 12 月 1 日在投资者关系网站更新了与 Marvell 合并交易的演示材料。选股侧只记；盘前约 −4.88% 单独不够抬。
- **TSLA（选股只记）：** DEFA14A 受理 12/01 17:15 ET，为 2026 年股东大会相关的补充征求材料（称 12 月 1 日在 X 发布附件）。例行补充代理材料，只记。
- 其余本窗 EDGAR 以例行为主，只记不抬：JPM 424B2 ×35、FWP ×31、424B3 ×14；MSFT Form 4 ×2；OKLO 144 ×2；TLN 144 ×1。
- 选股盘前（相对各自 Yahoo regularMarketPrice，不是持仓短推）：除 SIG / LITE 外，SNDK 约 −4.95%，金矿股如 GFI / AU / NEM 盘前上涨，芯片股偏弱。价量单独不够抬。媒体有巴菲特去世等报道，BRK.B 本窗 EDGAR 无新申报，无发行人 8-K，不抬。

---

## 4. 推送判断

- material_new_holding_event = **false**（持仓四只本窗无发行人 8-K / 6-K，也无可引用的官网新硬声明。IBKR 11 月指标、INTC 新闻稿列表、NOK 已报商业稿与财务日历、SpaceX IR Trump Account 与 PDF Last-Modified、FCC DA-26-1273 均标续。SIG / GFI / LITE 为选股侧文件，不构成持仓硬事件。周三盘前价量不够抬。）
- major_macro = **true**（本窗新的官方就业印发：ADP 11 月全国就业报告，2026-12-02 08:15 EST，私营部门 +76,000，10 月从 86,000 下修至 67,000。这不是非农，也不是利率决议，但是任务口径下可引用的官方就业印发。GDPNow 3.1% / Updated Dec 01 / Next Dec 08 已 SHORT 并标续，幻灯片与模型表 Last-Modified 未变。ISM 55.4 与 S&P 53.8、PCE/GDP、EIA PMM、FedNow/Reg J、FCC 均标续。JOLTS 官网本档已能打开，但官方印发时点为 12/01 10:00 ET，不在本窗，不作为本档新节点。12/04 非农尚未印发。期货、VIX、油价与盘前涨跌单独不够抬。）
- should_push_user = **true**（有新的重大官方宏观 → **SHORT**）
- wake_parent = **true**
- 短推正文见 `short_push.txt`（不写买卖建议）。盘中提示（不另构成第二条短推）：今日无已核的新联储决议；11 月非农官方日程为 **12/04 08:30 ET**；GDPNow 下次更新日仍为 12/08。本档只做盘前新闻。

---

### 数据源与方法备注

- 触发 2026-12-02T13:35:38.336Z ≈ 08:35:38 ET / 21:35:38 HKT，较 08:35 约晚 38 秒，**OBS-036 勿改 cron**。
- Finnhub：本档无密钥文件，未跑 company-news / general / quote，不伪造计数。
- EDGAR 抽查（data.sec.gov，17:00 ET 12/01–08:50 ET 12/02，受理时间转到 ET）：持仓 IBKR/INTC/NOK/SPCX **0** 条新申报。选股侧见上文 SIG 8-K/10-Q、GFI 6-K、LITE 425、TSLA DEFA14A 及例行 424B2/FWP/Form 4/144。命中 90 条，读取 67/67，缺失 0、错误 0。
- 官方抓取主脚本合计 200×80、403×3、404×30、500×1、000×1；IBKR IR 重试 200；另补 ADP 官网稿 200，GDPNow 资产头 200，SpaceX PDF 200。SpaceX 官方 PDF Last-Modified 未变；GDPNow、NYSE 假期页哈希与上一档区间相同。Exa 未用。
- 个股周三盘前以 1 分钟 includePrePost 棒为准，不是周二收盘，也不是 IB Gateway 估值；持仓股数为 10/10 快照。BRK.B 按 BRK-B，78/78。GC=F 本档有有效价。
- IBKR 11 月指标、GDPNow 3.1%、ISM 55.4 与 S&P 53.8、PCE/GDP、FCC DA-26-1273、SpaceX IR Trump Account、USTR 301、NOK 已报稿、FedNow/Reg J、EIA PMM、Bowman 证词、IBKR 12/8 高盛预告 → 本档标续或维持只记，勿再抬。
- 只读，不下单，不写买卖建议。

---

生成：2026-12-02 约 21:46 HKT · #134 盘前新闻（定时·部分降级·三台离线·持仓快照·关注暂不可用·选股本地副本未现场复核·无 Finnhub·EDGAR 67/67·12/02 周三常规完整交易日·SHORT · ADP 11 月全国就业报告） · 只读
