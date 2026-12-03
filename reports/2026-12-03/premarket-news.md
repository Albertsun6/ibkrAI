# 盘前新闻（持仓+选股+关注）· 2026-12-03 周四（常规完整交易日）

> 降级说明：ListMachines 约 **21:37 HKT 2026-12-03** 再查：Mac mini（machineId 072d4fa3-…）**离线**，MacBook（machineId 6720f21c-…）**离线**，iPhone Duo（machineId 5b285246-…）**离线**。**不要硬连**。未 SSH、未硬连、未重建 /tmp/asst_get.py。合天引擎 Gateway 与 HMAC 助手脚本本档均未能现场读取。持仓股数沿用 **2026-10-10 05:07 HKT** 快照（IBKR 3.5761 / INTC 401 / NOK 11010 / SPCX 1，STK；无期权行）；**不能把读不到的实盘持仓当成已清仓**；快照后若有成交，股数可能不准。选股 64 只为本地副本（generated_at 2026-10-04T21:09:08+08:00，sha256 `dad4b148699bfd8cf231ba7a05257e34f2fe761fb0edb6b197fbc082f4860a40`，data_as_of 2026-10-02），**本档未现场复核**。Mac mini 35 只名单（sha256 `76bec485…`）**不用**。关注列表 **暂不可用**；不以 11/25 05:20 HKT 缓存（watch=NOK）当作本档已读，亦不计入新票。股票池去重 **67**（4 持仓 + 64 选股 − 重叠 SPCX）。Finnhub：**本档无密钥文件**（/tmp/finnhub_key.txt 不存在；三台离线，未从钥匙串或 git 历史恢复），**未跑** company-news / general / quote，不伪造计数。Yahoo 1 分钟 includePrePost（BRK.B 按 BRK-B）符号 **78/78**。个股 regularMarketPrice 仍为周三官方收盘；本档**有**周四盘前 1 分钟成交（持仓四只均有；67 只中 63 只有周四盘前棒，AES / ETR / SIG / SO 本档未见盘前成交），Yahoo preMarketPrice 字段多为空，**以周四 1 分钟盘前棒为准，不能把周三收盘或周三盘后 last 写成今日盘前**。指数现价仍停在周三官方收，无周四盘前 1 分钟棒。GC=F 本档约 08:29 ET 有有效价 3795.0。EDGAR **67/67**，命中 47，持仓 0。官方页主脚本合计 **200×95、404×39、403×5、500×1**。ADP 官方新闻稿（逗号版路径）200，ITEMDATE 未变；GDPNow 幻灯片与模型表 HEAD/GET 200，Last-Modified 未变；SpaceX Trump Account PDF 200，Last-Modified 未变。CNBC 12/03 live / 日页本档 **404**（改用 RSS；12/02 live 页本档 200，12/02 日页 404）。spacex.com / updates 本档 HTTP 200，可见正文几乎为空（仅 “SpaceX”），不能当成新的官网更新；IR 列表 / press-releases / Trump Account 详情页 **404**，IR 首页 200，可见正文主要是订阅表单，**不是新的 IR 稿**。FCC 头条页 200，可见 12/02 有设备有条件批准等例行公告；DA-26-1273 声明页仍为 Page Not Found，PDF 可取，仍为已报同一节点。newsroom.intel.com 403；intel.com 新闻稿列表 200，哈希与可见正文与收盘后区间档相同，可见最新仍为 11/23。Nokia 新闻室列表页 404，但具名稿可取。IBKR press 403，IR 首页 200，可见月度指标下载日期仍为 12/01。BLS 假期总表 404，就业形势日程页 200。商务部新闻/新闻稿 403。BEA 新闻稿索引页仍 404。ISM 制造业专页本档体积很小，按既有口径不能当成新印发。联邦公报 Public Inspection 带 [is] 的 12/03 路径仍为 500；available_on=2026-12-03（不带 [is]）为 200 且 **count=0**；12/02 已刊 count 仍为 68；12/03 已刊 count=117（例行日刊，不是非农/CPI/FOMC）。本窗持仓无新的 8-K 或 6-K，亦无新的重大官方宏观印发，故 **SILENT**。

模式：**盘前新闻**（定时 Mon–Fri 美东 08:35，OBS-036 / SUG-021，峰哥 2026-10-25 定；timing exact / lateMinutes 0）· 运行时刻 2026-12-03 21:37 HKT / 08:37 ET
触发：2026-12-03T13:35:44.353Z ≈ 08:35:44 ET / 21:35:44 HKT，较 08:35 约晚 **44 秒**，仍在盘前卡点（timing exact / lateMinutes 0），**OBS-036 勿改 cron**。
窗口：12/02 约 **17:00 ET → 12/03 约 08:35/08:50 ET**（上一档收盘后区间 run1203e 新闻窗/EDGAR 截至 17:00 ET 12/02；触发 08:35:44 ET，抓取约 08:37–08:40 ET 起，脚本截止 08:50 ET；已报事项标续，不重抬）。
行情口径：**2026-12-03 周四为常规完整交易日，不是休市，也不是提前收盘日**。官方日历再核：[NYSE hours-calendars](https://www.nyse.com/markets/hours-calendars) 页面哈希与 12/03 收盘后区间档相同。对照周三 2026-12-02 常规收盘（与区间档一致，**不是今日盘前**）：IBKR **76.61（+0.80%）**、INTC **60.50（−3.26%）**、NOK **7.98**（区间档 Yahoo 为 **7.975**，约 **−2.03%/−1.97%**，本档 Yahoo regularMarketPrice 显示 7.98）、SPCX **139.87（+1.72%）**。**AES 例外**：Yahoo regularMarketTime 仍为 **2026-12-01 16:00 ET**、收 **15.04**，本档亦无 12/02 或周四盘前 1 分钟棒；**不得把 12/01 收 15.04 写成 12/02 收盘，也不得写成今日盘前**。周三盘后 last（本档 1 分钟棒，不是今日盘前）：IBKR 76.4（19:14 ET）、INTC 59.78（19:59 ET）、NOK 7.9199（19:59 ET）、SPCX 138.8（19:59 ET）。**周四盘前 1 分钟**（抓取约 08:37–08:39 ET）：IBKR **74.70**（08:39 ET，相对周三官方收约 **−2.49%**）、INTC **60.37**（08:39 ET，约 **−0.21%**）、NOK **8.0107**（08:37 ET，相对本档 Yahoo 周三收 7.98 约 **+0.38%**，相对区间档 7.975 约 **+0.45%**）、SPCX **137.66**（08:39 ET，约 **−1.58%**）。指数现价仍停在周三官方收：道指 **51,257.32（+0.63%）**，标普 500 **7,401.26（−0.04%）**，纳斯达克综指 **24,689.012（−0.45%）**，无周四盘前 1 分钟棒。股指期货用约 **08:29 ET 12/03** 的 regularMarketPrice：YM=F **50,843（−0.95%，prev 51,331）**，ES=F **7,342.75（−0.97%，prev 7,414.75）**，NQ=F **27,173.75（−0.88%，prev 27,415.00）**。十年期美债收益率约 08:24 ET **5.024%**（相对 prev 5.076 约 **−1.02%**）。WTI 约 08:29 ET **84.82（−2.49%，prev 86.99）**。布伦特 Yahoo BZ=F 约 08:28 ET **90.65（−2.17%，prev 92.66）**。VIX 约 08:24 ET **20.99**（相对 prev 18.38 约 **+14.20%**）。GC=F 约 08:29 ET **3,795.0（+3.14%，prev 3,679.5）**。期货 / VIX / 油价 / 金价 / 盘前涨跌为隔夜波动，**不是周四股票日K，单独不够抬**。

上一档：`reports/2026-12-03/intraday-range.md` 收盘后区间（基于 12/02 周三常规收盘·供 12/03 周四，**SILENT**；报告 commit 4477a4b；state body 31cf195；tip body 248e6e9；tip 90a4348；tip record eedb7cc）。上一盘前：`reports/2026-12-02/premarket-news.md` **SHORT**（ADP 11 月全国就业报告，commit 6c94ef0）。本窗已报事项标续，不重抬。

## 股票池（universe = 持仓 + 选股 + 关注，去重）

| 来源 | 读取位置 | 状态 | 数量 | 标的 |
|---|---|---|---:|---|
| 持仓 | Mac mini、MacBook 本档均离线，未读 Gateway / HMAC；沿用快照 2026-10-10 05:07 HKT（STK；无期权行）；空结果不当清仓、不硬连 | 降级·快照 | 4 | IBKR, INTC, NOK, SPCX |
| 选股 | 本地 64 只副本（sha256 dad4b148…，generated_at 2026-10-04），本档未现场复核 | 本地副本 | 64 | 见既有名单 |
| 关注 | 三台离线，HMAC 关注列表本档不可读；不以 11/25 05:20 HKT 缓存当作本档已读 | **暂不可用** | — | — |
| **去重合计** | — | — | **67** | 重叠：持仓∩选股 SPCX；关注不可用，不计入新票 |

---

## 1. 宏观（本窗；官方节点优先）

- **续 · ADP 11 月全国就业报告：** 官方新闻稿 [ADP National Employment Report: Private-Sector Employment Increased by 76,000 Jobs in November](https://mediacenter.adp.com/2026-12-02-ADP-National-Employment-Report-Private-Sector-Employment-Increased-by-76,000-Jobs-in-November) 本档 HTTP 200；页面注释仍为 `ITEMDATE: 2026-12-02 08:15:00 EST`。可见数字未变：私营部门 11 月新增 **76,000**，10 月由 **86,000 下修至 67,000**；基本薪酬同比 **+3.3%**，总薪酬同比 **+4.8%**；商品生产 **+3,000**，服务业 **+73,000**；下一期仍写 **2027-01-06 08:15 a.m. ET**。已在 12/02 盘前 SHORT，本档标续，**无新打印点**。不带逗号的备用路径本档 404，以逗号版官网稿为准。

- **交易日历（官方再核，写入口径而非短推）**：[NYSE hours-calendars](https://www.nyse.com/markets/hours-calendars) 与收盘后区间档哈希相同。今日（12/03 周四）与昨日（12/02 周三）均为常规完整交易日。表中仍可见 Thanksgiving **11/26** 休市、**11/27** 提前收盘，以及 **12/24** 提前收盘、**12/25** 休市。是已知日历，**不够抬**。

- **续 · GDPNow 3.1%：** [亚特兰大联储 GDPNow 专页](https://www.atlantafed.org/cqer/research/gdpnow) 可见正文仍为 **3.1%** Fourth-Quarter GDPNow Estimate for 2026:Q4，**Updated: December 01, 2026**，**Next update: December 08, 2026**（该段可见文本与 12/03 收盘后区间档相同）。官方跟踪幻灯片 Last-Modified 仍为 **2026-12-01 15:55:09 GMT**，模型表仍为 **2026-12-01 16:13:58 GMT**。已 SHORT，本档标续，**无新打印点**。

- **续 · ISM 11 月制造业 PMI 55.4% 与标普全球美国制造业 PMI 53.8：** 已在此前 SHORT。ISM 专页本档不能当成新印发；未见服务业 PMI 官网新稿。

- **续 · 十月 PCE 与第三季度 GDP 第二次估计：** BEA 对应页（十月 PCE）哈希与收盘后区间档相同，标续。

- **续 / 只记 · 劳工统计局县区工资与都会区就业：** [县区就业与工资](https://www.bls.gov/news.release/cewqtr.htm) 仍为 USDL-26-1745，For release 10:00 a.m. (ET) Wednesday, December 2, 2026；[都会区就业与失业](https://www.bls.gov/news.release/metro.htm) 仍为 USDL-26-1746，同样 12/02 10:00 ET。不是非农。印发时点早于本窗 17:00 ET 起点，已在收盘后区间只记，本档标续。

- **续 · 十月 JOLTS：** [JOLTS 新闻稿页](https://www.bls.gov/news.release/jolts.htm) 哈希与收盘后区间档相同。印发时点仍是 12/01 10:00 ET，不作为本档新节点。12/02 档案路径仍 404。

- **续 · EIA Petroleum Marketing Monthly 与每周石油库存：** PMM 页哈希与收盘后区间档相同。Weekly 页可见文本与收盘后区间档相同。WPSR 供应页日期字段由脚本填充，静态页可见周次下拉以 December 2, 2026 起（与既报「周截止 11/27」的周三印发口径相符）；未见本窗 17:00 ET 之后的新周报印发。标续或维持只记。summary PDF 本档 403。

- **续 / 只记 · 白宫许可改革：** [国会将跨党派许可改革法案送达总统案头](https://www.whitehouse.gov/releases/2026/12/most-significant-bipartisan-victory-in-decades-congress-sends-landmark-permitting-reform-to-president-trumps-desk/) 本档 HTTP 200，页面哈希与收盘后区间档**相同**；datePublished 仍为 2026-12-02T04:28:28+00:00（即 12/01 23:28 ET），dateModified 仍为 2026-12-02T19:04:42+00:00（12/02 14:04 ET，早于本窗起点）。仍为送达案头表述，未见本档可核的签署。只记不抬。

- **Fed：** 本窗理事会 press_all / monetary / speeches RSS **0** 条；press_all.xml 哈希与收盘后区间档相同。12/03 货币政策 / other / enforcement / bcreg 路径探测均为 404。12 月日历可见 **12/08–12/09** FOMC 与新闻发布会预告，12/03、12/04 无新的已核决议或证词印发。不是本档新的利率决议。

- **联邦公报：** 12/02 已刊 count 仍为 **68**；12/03 已刊 count=**117**（可见条目含国家紧急状态延续等例行总统文件与部门规则）；Public Inspection available_on=2026-12-03 count=**0**（带 [is] 的路径 500）。例行日刊不够抬。

- **记录、不作为重大宏观 · FCC 12/02 例行公告：** 头条页可见 12/02「Conditional Approvals for Certain Devices」等；另取到 DA-26-1275 文本（Released: December 2, 2026），将 RETN US LLC 部分通信服务列入 Covered List。不见精确钟点；不是非农、CPI 或 FOMC，亦非持仓四只的公司事件，只记不抬。DA-26-1273（SpaceX 轨道数据中心）仍为已报节点，标续。

- **今日尚未印发：** BLS 就业形势日程页写明 11 月非农为 **Dec. 04, 2026 08:30 AM**；现行 [Employment Situation](https://www.bls.gov/news.release/empsit.htm) 仍是 **十月**报告（USDL-26-1632，非农 +165,000），并写明 11 月报告定于 12/04 发布。档案路径 `empsit_12042026.htm` 本档 **404**。**未到点，不能写成已公布。** ISM 服务业常见于随后交易日，本档未见官网新稿。

- 期货、VIX、油价、金价与盘前涨跌单独不够抬。媒体转述（加密/量子安全、英伟达黄仁勋国会听证、Salesforce 业绩等）无对应官方宏观印发，不抬。

---

## 2. 持仓公司（IBKR / INTC / NOK / SPCX）

- **四只合计：** 本窗 EDGAR 持仓新申报 **0**。material_new_holding_event = **false**。
- **IBKR（续 / 只记维持）：** 本窗无新 8-K。12/02 16:01 ET 董事 Lori A. Conkling 按 10b5-1 买入 25 股 Class A、价 81.20 的 Form 4 已在收盘后区间只记不抬，受理时间早于本窗 17:00 ET 起点，本档 EDGAR 不再计入。IR 首页可见月度指标下载日期仍为 **December 1, 2026**。12/8 高盛金融科技会议预告（周二 10:00 a.m. ET）标续。press 页本档 403。周四盘前 74.70，相对周三官方收约 −2.49%，价量不够抬。
- **INTC（续）：** intel.com 新闻稿列表哈希与可见正文与收盘后区间档相同，可见最新仍为 11/23 投资人会议预告。newsroom.intel.com 403。本窗无新 8-K。第三方关于特斯拉芯片合作的报道无对应发行人申报或官网新稿，不抬。周四盘前 60.37，相对周三官方收 60.50 约 −0.21%，价量不够抬。
- **NOK（官网新稿，只记不抬）：** 本窗无新 6-K。诺基亚新闻室 2026-12-03 发布 [Nokia study finds AI agents now instigating network attacks as threats broaden](https://www.nokia.com/newsroom/nokia-study-finds-ai-agents-now-instigating-network-attacks-as-threats-broaden/)（HTTP 200；JSON-LD datePublished **2026-12-03T08:00:00+01:00**，即 02:00 ET；落款 Espoo, Finland, 03 December 2026 | 08:00 AM Europe/Amsterdam）。这是第 12 期年度 Threat Intelligence Report 新闻稿，摘要包括：58% 电信运营商称过去一年最严重事件需要一周或更久才能遏制并恢复；已知成本的勒索软件中 83%、living-off-the-land 攻击中 75% 损失达到或超过 50 万美元；以及 AI/量子相关准备度落后等。这是持仓公司官网研究报告新闻稿，**不是 8-K 或 6-K，不构成实质性新公司硬事件，不抬**。Utility Connect、2027 财务日历、Neysa、Nokia+NVIDIA/T-Mobile AI-RAN 已报稿维持只记/标续。周四盘前 8.0107，相对本档 Yahoo 周三收 7.98 约 +0.38%，价量不够抬。
- **SPCX（续）：** Trump Account 官方 PDF Last-Modified 仍为 **2026-11-25 19:15:25 GMT**。IR 首页 200，不是新稿；详情页 404。spacex.com / updates 可见正文几乎为空。特斯拉/SpaceX 并购赔率、Cathie Wood 调仓、AT&T 频谱等媒体转述无 IR/8-K，不抬。周四盘前 137.66，相对周三官方收约 −1.58%，价量不够抬。

---

## 3. 选股摘记（不构成持仓短推）

- **LITE（Lumentum，选股只记）：** 425 受理 **2026-12-02 21:44:52 ET**（[0001193125-26-485724](https://www.sec.gov/Archives/edgar/data/1633978/000119312526485724/0001193125-26-485724-index.htm)）。正文为 Lumentum 于 12/02 在投资者关系网站发布的 UBS 全球科技与人工智能大会炉边谈话逐字稿，嘉宾为 Marvell 董事长兼首席执行官 Matt Murphy 与 Lumentum 总裁兼首席执行官 Michael Hurlston，内容围绕已宣布的双方交易。选股侧只记，不抬持仓。周四盘前约 585.50（08:38 ET），相对周三收 587.32 约 −0.31%，价量单独不够抬。此前 12/01 17:20 ET 的另一份 425 已在前档只记。
- **TSLA（选股只记）：** DEFA14A 受理 **2026-12-02 17:15:08 ET**（[0001104659-26-133875](https://www.sec.gov/Archives/edgar/data/1318605/000110465926133875/0001104659-26-133875-index.htm)）。称 12/02 在 X 发布附件，作为 2026 年股东大会相关的补充征求材料。例行补充代理材料，只记。周四盘前约 418.47，相对周三收 424.59 约 −1.44%，不够抬。
- **AES（选股只记，不是持仓）：** 私有化 8-K 已在前档只记。本档无新申报。Yahoo 仍无 12/02 完整日K，亦无周四盘前棒；不得把 12/01 收 15.04 写成 12/02 收盘或今日盘前。
- 其余本窗 EDGAR 以例行为主，只记不抬：JPM 424B2 ×17、FWP ×4、424B3 ×5；ETR Form 4 ×10；GEV Form 4 ×2；GOOGL Form 4 ×2；NBIS Form 4 ×2；BE、META Form 4 各 ×1；NVDA Form 3 ×1。
- 选股盘前（相对各自 Yahoo regularMarketPrice，不是持仓短推）：NVDA 约 147.5499（08:39 ET，相对周三收 151.72 约 −2.75%），MSFT 约 467.5386（约 −1.89%），MU 约 732.9447（约 +1.87%），SNDK 约 91.73（约 +1.84%）。价量单独不够抬。

---

## 4. 推送判断

- material_new_holding_event = **false**（持仓四只本窗 EDGAR 0；NOK 官网威胁情报报告是新闻稿不是 8-K/6-K；IBKR Form 4 已在上一档只记且不在本窗）
- major_macro = **false**（ADP / GDPNow 数字与 Last-Modified 未变，标续；11 月非农官方日程仍为 12/04 08:30 ET，尚未印发；未见新的 CPI 或 FOMC 利率决议。期货、VIX、油价、金价与盘前涨跌单独不够抬。日程预告不是本档新印发。）
- should_push_user = **false**（无持仓硬事件、无新的重大官方宏观 → **SILENT**；不向用户推送「无变化」）
- wake_parent = **false**
- 本档只做盘前新闻。盘中提示（不构成短推）：今日无已核的新联储决议；11 月非农官方日程为 **12/04 08:30 ET**；GDPNow 下次更新日仍为 12/08。

---

### 数据源与方法备注

- 触发 2026-12-03T13:35:44.353Z ≈ 08:35:44 ET / 21:35:44 HKT，较 08:35 约晚 44 秒，**OBS-036 勿改 cron**。
- Finnhub：本档无密钥文件，未跑 company-news / general / quote，不伪造计数。
- EDGAR 抽查（data.sec.gov，17:00 ET 12/02–08:50 ET 12/03，受理时间转到 ET）：持仓 IBKR/INTC/NOK/SPCX **0** 条新申报。选股侧见上文 LITE 425、TSLA DEFA14A 及例行 424B2/FWP/Form 4/Form 3。命中 47 条，读取 67/67，缺失 0、错误 0。
- 官方抓取主脚本合计 200×95、404×39、403×5、500×1；另核 GDPNow 资产头 200，SpaceX PDF 200，诺基亚威胁情报新闻稿 200，LITE/TSLA 申报索引与正文 200。SpaceX 官方 PDF Last-Modified 未变；GDPNow Last-Modified 与 NYSE 假期页、Intel 新闻稿列表、白宫许可改革页、十月 PCE、JOLTS、ADP ITEMDATE 未变。Exa 未用。
- 个股周四盘前以 1 分钟 includePrePost 棒为准，不是周三收盘或盘后 last，也不是 IB Gateway 估值；持仓股数为 10/10 快照。BRK.B 按 BRK-B，78/78。GC=F 本档有有效价。INTC 周三 16:00 ET 的 1 分钟收为 60.26，官方 regularMarketPrice / 区间档收盘为 **60.50**，对照盘前用官方收，不用该 1 分钟棒冒充收盘。
- ADP 11 月全国就业、GDPNow 3.1%、ISM 55.4 与 S&P 53.8、PCE/GDP、FCC DA-26-1273、SpaceX IR Trump Account、EIA PMM 与周截止 11/27 的 WPSR、BLS 县区/都会区、白宫许可改革送达案头、IBKR 11 月指标与 12/8 高盛预告、AES 私有化 8-K → 本档标续或维持只记，勿再抬。
- 只读，不下单，不写买卖建议。

---

生成：2026-12-03 约 21:44 HKT · #134 盘前新闻（定时·部分降级·三台离线·持仓快照·关注暂不可用·选股本地副本未现场复核·无 Finnhub·EDGAR 67/67·12/03 周四常规完整交易日·SILENT） · 只读
