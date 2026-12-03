# 盘中新闻（持仓+选股+关注）· 2026-12-03 周四第六档（当日最后一档，常规完整交易日）

> 降级说明：ListMachines 约 **03:39:59 HKT 2026-12-04** 再查：Mac mini（machineId 072d4fa3-…）**离线**，MacBook（machineId 6720f21c-…）**离线**，iPhone Duo（machineId 5b285246-…）**离线**。**不要硬连**。未 SSH、未硬连、未重建 asst_get.py。合天引擎 Gateway 与 HMAC 助手脚本本档均未能现场读取。持仓股数沿用 **2026-10-10 05:07 HKT** 快照（IBKR 3.5761 / INTC 401 / NOK 11010 / SPCX 1，STK；无期权行）；**不能把读不到的实盘持仓当成已清仓**；快照后若有成交，股数可能不准。选股 64 只为本地副本（generated_at 2026-10-04T21:09:08+08:00，sha256 dad4b148699bfd8cf231ba7a05257e34f2fe761fb0edb6b197fbc082f4860a40，data_as_of 2026-10-02），**本档未现场复核**。Mac mini 35 只名单**不用**。关注列表 **暂不可用**；不以 11/25 05:20 HKT 缓存（watch=NOK）当作本档已读，亦不计入新票。股票池去重 **67**（4 持仓 + 64 选股 − 重叠 SPCX）。Finnhub：**本档无密钥文件**（finnhub_key.txt 不存在；三台离线，未从钥匙串恢复），**未跑** company-news / general / quote，不伪造计数。Yahoo 1 分钟 includePrePost（BRK.B 按 BRK-B）符号 **78/78**（首轮 78 只均成功，无需按超时逻辑补抓；78 只均有至少一根周四 RTH 1 分钟棒）。本档已开盘、16:00 ET 尚未收盘，持仓与主要指数均有 **周四 RTH 1 分钟成交**（主采集持仓与现金指数最后棒约 **14:40 ET**），**不能把周三收盘、周四盘前 1 分钟、第一档约 09:42 ET、第二档约 10:37–10:38 ET、第三档约 11:42–11:43 ET、第四档约 12:43–12:46 ET、或第五档约 13:46 ET 的价写成现价**。**AES** 有周四 RTH 1 分钟棒，但最后有效棒仍停在 **09:46 ET、15.04（chg 0.00%）**，主采集至约 14:40 ET 及约 14:43 ET 再取，均未见更晚的 1 分钟棒，**不能把 15.04 写成约 14:40 ET 的现价**。Yahoo TNX / VIX 本档已有开盘后 1 分钟棒，最后有效棒约 **14:25 ET**。期货/原油/黄金最后棒约 **14:30 ET**。EDGAR **67/67**，命中 6（JPM 例行 424B2×5、AU 例行 144×1），持仓 0；与第五档 6 条受理号重叠 **0**，按本窗新见记录，只记不抬。官方页主脚本合计 **200×105、404×50、403×7、500×3、302×1、503×1、400×1（共 168）**；另核 GDPNow 幻灯片/模型表头 200、SpaceX 官方 PDF 头 200，劳工部初请官方 PDF GET 200（本档 HEAD 403，改以 GET 正文核对），并再取 EIA 每周天然气仓储官方页 https://ir.eia.gov/ngs/ngs.html、WPSR overview.pdf、ISM 服务业 PMI 官方稿、财政部 sb0703、白宫许可改革专页、NOK 威胁情报新闻稿、ISM 制造业 PMI 官方稿，均为 HTTP 200。SpaceX 官方 PDF Last-Modified 仍为 **2026-11-25 19:15:25 GMT**。ismworld.org 多个服务业路径本档 404/400，**不以该站失败页代替已核到的官方新闻稿**。newsroom.intel.com 本档 403；IBKR investors 主站路径本档 200，新闻稿列表路径 404，改核 interactivebrokers.com 公开新闻稿页 200。EIA wpsrsummary.pdf 与 ngs.pdf 本档仍 403。劳工部初请官方 PDF 再取 GET 200，文号与数字相对第一档未变，标续、不再短推。ISM 11 月服务业 PMI 官方稿仍为 55.8%，已在第二档 SHORT，本档标续、不再短推。第三档已只记不抬的 EIA 每周天然气仓储，本档 Last-Modified 与数字均未变，标续，不升格。H.4.1 当前页仍为 November 27, 2026，周四 16:30 ET 常规印发点尚未到，不得预记。本窗未见新的联储利率决议、非农正式印发、或与初请 / ISM 服务业 PMI 同级的重大定期宏观官方首核，故 **SILENT**。

模式：**盘中新闻**（定时约 22–23 与 0–3 点 :34 HKT 第六档 / 当日最后一档；timing exact / lateMinutes 0）· 运行时刻 2026-12-04 03:40–03:44 HKT / 14:40–14:43 ET
触发：2026-12-03T19:37:57.185Z ≈ 14:37:57 ET / 03:37:57 HKT（2026-12-04）。预期卡点 14:34:00 ET / 03:34:00 HKT。late_seconds = 237（3 分 57 秒），**lateMinutes = 0**（OBS-036 / SUG-021，勿改例程、勿改 cron）。
窗口：上一档（第五档）结束约 13:46/13:51 ET → 本档收工约 14:40–14:43 ET（Yahoo 持仓与现金指数最后棒约 14:40 ET；官方关键页约 14:40 ET；EDGAR 窗 13:46–15:30 ET；GDPNow / SpaceX 头约 14:40 ET；NOK 威胁情报稿约 14:42 ET；AES 约 14:43 ET 再取）。12/03 周四为常规完整交易日，09:30 ET 已开市，16:00 ET 尚未收盘。H.4.1 常规点是周四 16:30 ET，本档约 14:40 ET 尚未到点，不得预记。

---

### 股票池

| 来源 | 本档口径 |
| --- | --- |
| 持仓 | 快照 2026-10-10 05:07 HKT：IBKR 3.5761 / INTC 401 / NOK 11010 / SPCX 1（STK，无期权行）。三台离线，未现场读取。不能把读不到的实盘持仓当成已清仓。 |
| 选股 | 本地 64 只副本，generated_at 2026-10-04T21:09:08+08:00，sha256 dad4b148699bfd8cf231ba7a05257e34f2fe761fb0edb6b197fbc082f4860a40，data_as_of 2026-10-02。**本档未现场复核**。Mac mini 35 只名单不用。 |
| 关注 | **暂不可用**。不以 11/25 05:20 HKT 缓存（watch=NOK）当作本档已读，亦不计入新票。 |
| 去重股票池 | **67**（4 持仓 + 64 选股 − 重叠 SPCX） |

---

### 宏观

1. **续 · EIA 每周天然气仓储（NGS）：** 官方页 Weekly Natural Gas Storage Report（https://ir.eia.gov/ngs/ngs.html）本档再取 HTTP **200**（约 14:40 ET）。标题与正文仍为：**week ending November 27, 2026**，**Released: December 3, 2026 at 10:30 a.m.**，Next Release: December 10, 2026。响应头 Last-Modified 仍为 **Thu, 03 Dec 2026 14:36:41 GMT**。官方摘要仍为：截至 2026 年 11 月 27 日周五，美国本土 48 州地下工作天然气库存 **3,834 Bcf**，较前一周净减 **24 Bcf**。ngs.pdf 本档仍 403。第三档已按对 EIA WPSR 的既有口径只记不抬，本档数字与 Last-Modified 未变，**标续，不升格**。
2. **续 · EIA 每周石油库存（WPSR）：** https://ir.eia.gov/wpsr/overview.pdf 本档 HTTP **200**，Last-Modified 仍为 **Wed, 02 Dec 2026 14:35:26 GMT**。Table 1 仍为 Week Ending **11/27/2026**：商业原油 422.2（+3.3）、SPR 270.5（−3.0）、汽油 218.8（+1.1）、馏分油 106.8（+1.2）（百万桶）。数字未变。wpsrsummary.pdf 本档仍 403。今日不是常规周三 10:30 ET 石油库存印发点，标续，不抬。
3. **续 · ISM 11 月服务业 PMI：** 官方发布渠道 PR Newswire 仍为 Services PMI at 55.8%; November 2026 ISM Services PMI Report（https://www.prnewswire.com/news-releases/services-pmi-at-55-8-november-2026-ism-services-pmi-report-302955892.html），本档 HTTP 200，datePublished 仍为 **2026-12-03T15:00:00Z**（10:00 ET）。正文仍为 Services PMI **55.8%**（10 月 54.5%），商务活动 59.4%，新订单 61.9%，就业 48.9%，供应商交货 52.9%，价格 68.5%。未见更新稿。已在第二档 SHORT，本档标续，**不再短推**。
4. **续 · 每周初请失业金：** 同一官方 PDF https://www.dol.gov/ui/data.pdf 本档再取 GET HTTP **200**（约 14:40 ET；本档 HEAD 403，改以 GET 正文核对）；GET Last-Modified 为 **Thu, 03 Dec 2026 13:30:00 GMT**。文号仍为 **USDL 26-1749-NAT**；季调初请仍为截至 11 月 28 日当周 **181,000**，续请仍为截至 11 月 21 日当周 **1,730,000**，投保失业率仍 **1.1%**，四周均值仍 **194,000**。相对第一档已核实文本，未见新的修正或再发布。已在第一档 SHORT，本档标续，**不再短推**。
5. **续 · ADP 11 月全国就业报告：** ADP 媒体中心列表仍可见私营部门就业 **+76,000**（11 月）官方口径；具名稿路径 https://mediacenter.adp.com/2026-12-02-ADP-National-Employment-Report-Private-Sector-Employment-Increased-by-76,000-Jobs-in-November 本档 HTTP **200**，可见 ITEMDATE **2026-12-02 08:15:00 EST**，正文仍为 11 月 +76,000、10 月由 86,000 下修至 **67,000**。已 SHORT，本档标续，不再短推。带「Pay-Growth-Slowed」后缀的另一具名路径本档 404；无逗号的具名路径本档仍 404。adpemploymentreport.com 专页本档仍返回短壳，不以该短壳否定媒体中心已核文本。不是 BLS 非农。
6. **续 · Atlanta Fed GDPNow：** 专页仍为 **3.1%**，Fourth-Quarter GDPNow Estimate for 2026:Q4，**Updated: December 01, 2026**，**Next update: December 08, 2026**。幻灯片 HEAD Last-Modified 仍为 **Tue, 01 Dec 2026 15:55:09 GMT**，模型表仍为 **Tue, 01 Dec 2026 16:13:58 GMT**（约 14:40 ET 再核）。已 SHORT，标续。
7. **续 · ISM 制造业 PMI：** 官方发布渠道 PR Newswire 仍为 Manufacturing PMI at 55.4%; November 2026 ISM Manufacturing PMI Report（https://www.prnewswire.com/news-releases/manufacturing-pmi-at-55-4-november-2026-ism-manufacturing-pmi-report-302952974.html），本档 HTTP 200，datePublished 仍为 **2026-12-01T15:00:00Z**（10:00 ET）。本窗无新稿，已 SHORT，标续。ismworld.org 制造业/服务业栏目失败页不得代替该官方稿。
8. **未到点 · BLS 11 月非农 Employment Situation：** 官方摘要页仍写「The Employment Situation for November 2026 is scheduled to be published on **Friday, December 4, 2026, at 8:30 a.m. (ET)**」；当前摘要仍为 October 2026 / USDL-26-1632。日程页同样为 Oct. / **Nov. 06, 2026**、Nov. / **Dec. 04, 2026**，时间均为 08:30 AM。归档路径 empsit_12042026.htm 本档 404，符合尚未印发。本档是 12/03 周四下午，**未到点，不得预记、不得把日程写成已印发。**
9. **续 · 白宫许可改革：** 专页 Congress Sends Landmark Permitting Reform to President Trump’s Desk 的 datePublished 仍为 **2026-12-02T04:28:28+00:00**，dateModified 仍为 **2026-12-02T19:04:42+00:00**。标题与正文仍是送交总统案头待签，未见签署声明或日期更新，标续。CNBC 约 14:29 ET 有「Trump to sign permit reform law…」二手标题，**不是白宫官方新稿**，只记不抬，不升格。
10. **续 · 财政部 12/03 例行通话纪要：** 财政部新闻稿列表最新仍为 READOUT: Secretary of the Treasury Scott Bessent’s Call with Japanese Minister of Finance Satsuki Katayama（https://home.treasury.gov/news/press-releases/sb0703/），页面时间仍为 **2026-12-03T14:50:00Z（09:50 ET）**。列表仍以 sb0703 为首，未见更新文号。第三档已只记不抬，本档未见更新稿，标续，不抬。
11. **联储：** 本档探测 12/03 的 monetary / other / enforcement / bcreg 官方路径均为 404；press / monetary / speeches RSS 本窗无新条目（rss 解析 Fed / Fed Monetary / Fed Speeches 均为 0）。不是 FOMC 会议日（下次仍为 12/08–12/09）。H.4.1 当前页仍为 **November 27, 2026**；12 月日程写明 4:30 p.m. H.4.1 印发日为 3、10、17、24、31 日。本档采集约 14:40 ET，周四 16:30 ET 常规点尚未到，**NOT_YET_PRINTED，不得预记**。不因联储表格自动升格。
12. **续 · 联邦公报 12/03：** API 仍可见该日共 118 条，抽样仍为例行续延国家紧急状态、空域、许可申请、USTR 301 征求意见等，与上档已记录的 12/03 公报为同一日印发集合，未见新的重大监管首核。标续，不抬。

---

### 持仓与公司

- **IBKR：** 本窗无新的 8-K/6-K。investors.interactivebrokers.com 主站路径本档 200；新闻稿列表路径 404。公开新闻稿页可见最新正式稿仍为 **December 1, 2026** 的 11 月经纪指标，以及已报的 **December 8** 高盛金融会议（10:00 a.m. ET）预告；同日还有 12/01 的 Prediction Markets / Cboe KPI Binary Options 产品稿，不是本窗新印发。无 12/03 新官方稿。
- **INTC：** 本窗无新的 8-K/6-K。投资者新闻稿列表最新正式稿仍为 **Nov 23, 2026 4:30 PM EST** 的投资者会议预告、Nov 12、Oct 29 三季报等，无 12/03 新官方稿。newsroom.intel.com 403。周四 RTH 约 14:40 ET 报 **62.117（+2.67%）**，较第五档约 13:46 ET 的 61.926 略升，**价量单独不够抬**。
- **NOK：** 本窗无新的 8-K/6-K。威胁情报报告新闻稿仍为 [Nokia study finds AI agents now instigating network attacks as threats broaden](https://www.nokia.com/newsroom/nokia-study-finds-ai-agents-now-instigating-network-attacks-as-threats-broaden/)（本档再取 HTTP 200，约 14:42 ET；JSON-LD datePublished 仍为 **2026-12-03T08:00:00+01:00**，合 02:00 ET；dateModified 仍为 **2026-12-02T18:39:52+01:00**），盘前已只记，不是 8-K/6-K，本档标续不抬。about-us 新闻室/列表路径 404。已报 Utility Connect / 2027 财务日历等官网稿日期未显示新节点。
- **SPCX / SpaceX：** 官方 IR PDF Last-Modified 仍为 **Wed, 25 Nov 2026 19:15:25 GMT**（HEAD 与 GET 一致，约 14:40 ET 再核），标续。CNBC 约 14:14 ET 及 Yahoo/Google 本窗可见「Tesla and SpaceX aiming to announce merger by Christmas, sources tell CNBC」等二手稿，以及「给孩子 SpaceX 股份」等对已报 Trump Accounts / IR 节点的复述，**都不是官方 IR 或 8-K 硬声明**，只记不抬，不升格。无新官方硬声明。
- 期权只挂在标的下。本档快照无期权行。

---

### EDGAR

脚本窗口 **2026-12-03T13:46:00–15:30:00 ET**（受理时间转到 ET），读取 **67/67**，缺失 0、错误 0。命中 **6**：JPM 例行 **424B2**×5（13:59、14:10、14:16、14:16、14:16 ET；定价补充 / 初步定价补充；受理号 0001213900-26-126356、0001918704-26-038357、0001918704-26-038358、0001918704-26-038359、0001918704-26-038360），以及 AU 例行 **144**×1（14:03 ET；受理号 0001959173-26-008557）。持仓 IBKR / INTC / NOK / SPCX **0** 条。与第五档窗口 12:43–14:00 ET 的 6 条受理号重叠 **overlap_with_fifth_slot = 0**。其中 JPM 0001213900-26-126356 受理时间为 **13:59:41 ET**，落在第五档时间窗 12:43–14:00 内，但未出现在第五档已记录的 6 个受理号中（第五档 EDGAR 约 13:47 ET 读完），本档按新见记录。例行 424B2 / 144 不够抬，**只记不抬**。

---

### 行情（Yahoo 1 分钟 includePrePost，主采集约 14:40 ET）

对照为周三官方/Yahoo 收盘，现价为周四 RTH 1 分钟 last print，不是盘前 last，也不是第一档约 09:42 ET、第二档约 10:37–10:38 ET、第三档约 11:42–11:43 ET、第四档约 12:43–12:46 ET、或第五档约 13:46 ET 的价。

| 标的 | 周三收（对照） | 周四 RTH（约 14:40 ET，除非另注） | 涨跌 |
| --- | --- | --- | --- |
| IBKR | 76.61 | 77.22（约 14:40 ET；高/低 78.08 / 75.515，成交 2,179,563） | +0.80% |
| INTC | 60.50 | 62.117（约 14:40 ET；高/低 63.92 / 60.95，成交 71,315,514） | +2.67% |
| NOK | 7.98（Yahoo prev） | 8.24（约 14:40 ET；高/低 8.388 / 8.08，成交 51,791,300） | +3.26% |
| SPCX | 139.87 | 139.42（约 14:40 ET；高/低 140.75 / 137.71，成交 51,130,488） | −0.32% |
| ^DJI | 51257.32 | 51124.4（约 14:40 ET；高/低 51166.55 / 50736.04） | −0.26% |
| ^GSPC | 7401.26 | 7395.2（约 14:40 ET） | −0.08% |
| ^IXIC | 24689.012 | 24715.861（约 14:40 ET） | +0.11% |
| ^VIX | 18.38 | **18.69**（最后有效棒 **14:25 ET**） | +1.69% |
| ^TNX | 5.0759997 | **5.07%**（最后有效棒 **14:25 ET**） | −0.12% |
| YM=F | 51331 | 51196（最后棒 **14:30 ET**） | −0.26% |
| ES=F | 7414.75 | 7404.5（14:30 ET） | −0.14% |
| NQ=F | 27415 | 27587.5（14:30 ET） | +0.63% |
| CL=F | 86.99 | 84.34（1 分钟 last print，14:30 ET） | −3.05% |
| BZ=F | 92.66 | 90.26（14:30 ET） | −2.59% |
| GC=F | 3679.5 | 3781.5（14:30 ET） | +2.77% |

第五档约 13:46 ET 对照见下文，不把第五档价写成同一时刻。期货/油金最后棒约 14:30 ET，TNX / VIX 最后有效棒约 14:25 ET，略早于持仓主采集，已在表中标明，不混用。AES 最后有效 1 分钟棒 **09:46 ET、15.04**，约 14:43 ET 再取仍无更晚棒，不写入上表当作 14:40 现价。价量、期货、VIX、油金单独不够抬。本档 Yahoo 首轮即 78/78，无超时补抓。

---

### 判断与是否短推

- material_new_holding_event = **false**（本窗持仓无新的 8-K/6-K 或官网硬声明。EDGAR 持仓新申报 0。NOK 12/03 威胁情报稿已在盘前只记不抬，本档再取 200、datePublished 未变，标续。IBKR 11 月指标与 12/8 预告标续，无 12/03 新官方稿。SpaceX IR PDF Last-Modified 未变；媒体「特斯拉与 SpaceX 拟圣诞节前宣布合并」是匿名消息源二手稿，「给孩子股份」是对已报节点的复述，只记不抬。INTC 无新官网硬声明；价量单独不够抬。）
- major_macro = **false**（第一档已 SHORT 的初请 USDL 26-1749-NAT、第二档已 SHORT 的 ISM 服务业 PMI 55.8%，文号与数字未变，标续、不再短推。第三档已只记不抬的 EIA NGS 3,834 Bcf / −24 Bcf，Last-Modified 未变，标续、不升格。ADP、GDPNow 3.1%、ISM 制造业 55.4%、白宫许可改革未签署、EIA WPSR 11/27 周数字未变、财政部 Bessent 通话纪要，均标续。CNBC「特朗普将签署许可改革」不是白宫官方新稿，只记不抬。BLS 非农日程仍 12/04 08:30 ET，未到点。H.4.1 仍为 November 27, 2026，16:30 ET 尚未到点。不是联储利率决议。价量、二手媒体、例行 424B2 / 144 不够抬。）
- should_push_user = **false**（无持仓新硬事件且无重大宏观 → **SILENT**，不短推，不发「无变化」填充）
- wake_parent = **false**

---

### 数据源与方法备注

- 触发 2026-12-03T19:37:57.185Z ≈ 14:37:57 ET / 03:37:57 HKT，较 :34 约晚 3 分 57 秒，late_seconds=237，**lateMinutes=0，OBS-036 勿改 cron**。本档为 12/03 盘中新闻第六档、当日最后一档。
- Finnhub：本档无密钥文件，未跑 company-news / general / quote，不伪造计数。
- EDGAR 抽查（data.sec.gov，13:46–15:30 ET 12/03，受理时间转到 ET）：持仓 IBKR/INTC/NOK/SPCX **0** 条新申报。命中 6 条（JPM 424B2×5、AU 144×1），读取 67/67，缺失 0、错误 0；与第五档 6 条受理号重叠 0。
- 官方抓取主脚本合计 200×105、404×50、403×7、500×3、302×1、503×1、400×1（共 168）。另核 GDPNow 资产头 200，SpaceX PDF 头 200，劳工部初请 PDF GET 200（HEAD 403），EIA NGS 官方页 200，WPSR overview.pdf 200，ISM 服务业官方稿 200，ISM 制造业官方稿 200，财政部 sb0703 200，白宫许可改革专页 200，NOK 威胁情报稿 200。关键页脚本另计 GET 200×17、403×2、404×1；append 200×14、403×6、404×6、400×1、505×1（TreasuryDirect 拍卖页 505）。本档主脚本未见 000。SpaceX 官方 PDF Last-Modified 未变；GDPNow Last-Modified、白宫许可改革 dateModified、初请文号与数字、ISM 服务业 PMI 55.8% 稿、ISM 制造业 PMI 55.4% 稿、EIA NGS / WPSR 数字均未变。Exa 未用。
- 个股与指数 1 分钟已见 12/03 开盘后成交（持仓与现金指数约 14:40 ET），不是 IB Gateway 估值；持仓股数为 10/10 快照。周三收盘、盘前 1 分钟、第一至第五档价仅作对照。Yahoo 首轮 78/78。期货/VIX/国债最后棒时点已在正文标明。AES 最后有效棒 09:46 ET，不把该价写成 14:40 现价。
- 初请 USDL 26-1749-NAT、ISM 服务业 55.8%、ADP、GDPNow 3.1%、ISM 制造业 55.4%、PCE/GDP、FCC / SpaceX IR、IBKR 11 月指标与 12/8 预告、NOK 已报稿、EIA WPSR 既有 11/27 周、EIA NGS 既有 11/27 周、白宫许可改革未签署、财政部 sb0703 → 本档标续或维持只记，勿再抬。
- 只读，不下单，不写买卖建议。

---

生成：2026-12-04 约 03:45 HKT · #134 盘中新闻第六档（定时·当日最后一档·部分降级·三台离线·持仓快照·关注暂不可用·选股本地副本未现场复核·无 Finnhub·EDGAR 67/67·12/03 周四常规完整交易日·已短推宏观与 EIA 仓储均标续·H.4.1 未到点·SILENT） · 只读

---

# 盘中新闻（持仓+选股+关注）· 2026-12-03 周四第五档（常规完整交易日）

> 降级说明：ListMachines 约 **02:46 HKT 2026-12-04** 再查：Mac mini（machineId 072d4fa3-…）**离线**，MacBook（machineId 6720f21c-…）**离线**，iPhone Duo（machineId 5b285246-…）**离线**。**不要硬连**。未 SSH、未硬连、未重建 asst_get.py。合天引擎 Gateway 与 HMAC 助手脚本本档均未能现场读取。持仓股数沿用 **2026-10-10 05:07 HKT** 快照（IBKR 3.5761 / INTC 401 / NOK 11010 / SPCX 1，STK；无期权行）；**不能把读不到的实盘持仓当成已清仓**；快照后若有成交，股数可能不准。选股 64 只为本地副本（generated_at 2026-10-04T21:09:08+08:00，sha256 dad4b148699bfd8cf231ba7a05257e34f2fe761fb0edb6b197fbc082f4860a40，data_as_of 2026-10-02），**本档未现场复核**。Mac mini 35 只名单**不用**。关注列表 **暂不可用**；不以 11/25 05:20 HKT 缓存（watch=NOK）当作本档已读，亦不计入新票。股票池去重 **67**（4 持仓 + 64 选股 − 重叠 SPCX）。Finnhub：**本档无密钥文件**（finnhub_key.txt 不存在；三台离线，未从钥匙串恢复），**未跑** company-news / general / quote，不伪造计数。Yahoo 1 分钟 includePrePost（BRK.B 按 BRK-B）符号 **78/78**（首轮 78 只均成功，无需按超时逻辑补抓；78 只均有至少一根周四 RTH 1 分钟棒）。本档已开盘，持仓与主要指数均有 **周四 RTH 1 分钟成交**（主采集持仓与现金指数最后棒约 **13:46 ET**），**不能把周三收盘、周四盘前 1 分钟、第一档约 09:42 ET、第二档约 10:37–10:38 ET、第三档约 11:42–11:43 ET、或第四档约 12:43–12:46 ET 的价写成现价**。**AES** 有周四 RTH 1 分钟棒，但最后有效棒仍停在 **09:46 ET、15.04（chg 0.00%）**，主采集至约 13:46 ET 及约 13:48 ET 再取，均未见更晚的 1 分钟棒，**不能把 15.04 写成约 13:46 ET 的现价**。Yahoo TNX / VIX 本档已有开盘后 1 分钟棒，最后有效棒约 **13:31 / 13:32 ET**。期货/原油/黄金最后棒约 **13:35–13:37 ET**。EDGAR **67/67**，命中 6（均为 JPM 例行 424B2），持仓 0；与第四档 4 条受理号重叠 **0**，按本窗新见记录，只记不抬。官方页主脚本合计 **200×102、404×51、403×8、500×3、302×1、000×1、503×1、400×1（共 168）**；另核 GDPNow 幻灯片/模型表头 200、SpaceX 官方 PDF 头 200，劳工部初请官方 PDF GET 200（本档 HEAD 403，改以 GET 正文核对），并再取 EIA 每周天然气仓储官方页 https://ir.eia.gov/ngs/ngs.html、WPSR overview.pdf、ISM 服务业 PMI 官方稿、财政部 sb0703、白宫许可改革专页、NOK 威胁情报新闻稿、ISM 制造业 PMI 官方稿，均为 HTTP 200。SpaceX 官方 PDF Last-Modified 仍为 **2026-11-25 19:15:25 GMT**。ismworld.org 多个服务业路径本档 404/400/302，**不以该站失败页代替已核到的官方新闻稿**。newsroom.intel.com 本档 403；IBKR investors 主站路径本档 403，append 再取 200，新闻稿列表路径 404，改核 interactivebrokers.com 公开新闻稿页 200。EIA wpsrsummary.pdf 与 ngs.pdf 本档仍 403。劳工部初请官方 PDF 再取 GET 200，文号与数字相对第一档未变，标续、不再短推。ISM 11 月服务业 PMI 官方稿仍为 55.8%，已在第二档 SHORT，本档标续、不再短推。第三档已只记不抬的 EIA 每周天然气仓储，本档 Last-Modified 与数字均未变，标续，不升格。本窗未见新的联储利率决议、非农正式印发、或与初请 / ISM 服务业 PMI 同级的重大定期宏观官方首核，故 **SILENT**。

模式：**盘中新闻**（定时约 22–23 与 0–3 点 :34 HKT 第五档；timing exact / lateMinutes 0）· 运行时刻 2026-12-04 02:46–02:51 HKT / 13:46–13:51 ET
触发：2026-12-03T18:43:46.859Z ≈ 13:43:46 ET / 02:43:46 HKT（2026-12-04）。预期卡点 13:34:00 ET / 02:34:00 HKT。late_seconds = 586（9 分 46 秒），**lateMinutes = 0**（OBS-036 / SUG-021，勿改例程、勿改 cron）。
窗口：上一档（第四档）结束约 12:43/12:50 ET → 本档收工约 13:46–13:51 ET（Yahoo 持仓与现金指数最后棒约 13:46 ET；官方关键页约 13:47 ET；EDGAR 窗 12:43–14:00 ET 约 13:47 ET 读完；GDPNow / SpaceX 头约 13:47 ET；NOK 威胁情报稿约 13:50 ET）。12/03 周四为常规完整交易日，09:30 ET 已开市，16:00 ET 尚未收盘。H.4.1 常规点是周四 16:30 ET，本档尚未到点，不得预记。

---

### 股票池

| 来源 | 本档口径 |
| --- | --- |
| 持仓 | 快照 2026-10-10 05:07 HKT：IBKR 3.5761 / INTC 401 / NOK 11010 / SPCX 1（STK，无期权行）。三台离线，未现场读取。不能把读不到的实盘持仓当成已清仓。 |
| 选股 | 本地 64 只副本，generated_at 2026-10-04T21:09:08+08:00，sha256 dad4b148699bfd8cf231ba7a05257e34f2fe761fb0edb6b197fbc082f4860a40，data_as_of 2026-10-02。**本档未现场复核**。Mac mini 35 只名单不用。 |
| 关注 | **暂不可用**。不以 11/25 05:20 HKT 缓存（watch=NOK）当作本档已读，亦不计入新票。 |
| 去重股票池 | **67**（4 持仓 + 64 选股 − 重叠 SPCX） |

---

### 宏观

1. **续 · EIA 每周天然气仓储（NGS）：** 官方页 Weekly Natural Gas Storage Report（https://ir.eia.gov/ngs/ngs.html）本档再取 HTTP **200**（约 13:47 ET）。标题与正文仍为：**week ending November 27, 2026**，**Released: December 3, 2026 at 10:30 a.m.**，Next Release: December 10, 2026。响应头 Last-Modified 仍为 **Thu, 03 Dec 2026 14:36:41 GMT**。官方摘要仍为：截至 2026 年 11 月 27 日周五，美国本土 48 州地下工作天然气库存 **3,834 Bcf**，较前一周净减 **24 Bcf**。ngs.pdf 本档仍 403。第三档已按对 EIA WPSR 的既有口径只记不抬，本档数字与 Last-Modified 未变，**标续，不升格**。eia.gov naturalgas/weekly 本档 HEAD 503，不以该站失败页代替已核官方页。
2. **续 · EIA 每周石油库存（WPSR）：** https://ir.eia.gov/wpsr/overview.pdf 本档 HTTP **200**，Last-Modified 仍为 **Wed, 02 Dec 2026 14:35:26 GMT**。Table 1 仍为 Week Ending **11/27/2026**：商业原油 422.2（+3.3）、SPR 270.5（−3.0）、汽油 218.8（+1.1）、馏分油 106.8（+1.2）（百万桶）。数字未变。wpsrsummary.pdf 本档仍 403。今日不是常规周三 10:30 ET 石油库存印发点，标续，不抬。
3. **续 · ISM 11 月服务业 PMI：** 官方发布渠道 PR Newswire 仍为 Services PMI at 55.8%; November 2026 ISM Services PMI Report（https://www.prnewswire.com/news-releases/services-pmi-at-55-8-november-2026-ism-services-pmi-report-302955892.html），本档 HTTP 200，datePublished 仍为 **2026-12-03T15:00:00Z**（10:00 ET）。正文仍为 Services PMI **55.8%**（10 月 54.5%），商务活动 59.4%，新订单 61.9%，就业 48.9%，供应商交货 52.9%，价格 68.5%。未见更新稿。已在第二档 SHORT，本档标续，**不再短推**。
4. **续 · 每周初请失业金：** 同一官方 PDF https://www.dol.gov/ui/data.pdf 本档再取 GET HTTP **200**（约 13:47 ET；本档 HEAD 403，改以 GET 正文核对）；文号仍为 **USDL 26-1749-NAT**；季调初请仍为截至 11 月 28 日当周 **181,000**，续请仍为截至 11 月 21 日当周 **1,730,000**，投保失业率仍 **1.1%**，四周均值仍 **194,000**。相对第一档已核实文本，未见新的修正或再发布。已在第一档 SHORT，本档标续，**不再短推**。
5. **续 · ADP 11 月全国就业报告：** ADP 媒体中心列表仍可见私营部门就业 **+76,000**（11 月）官方口径；具名稿路径（URL 含 76,000）本档 HTTP **200**，可见 ITEMDATE **2026-12-02 08:15:00 EST**，正文仍为 11 月 +76,000、10 月由 86,000 下修至 **67,000**。已 SHORT，本档标续，不再短推。adpemploymentreport.com 专页本档仍返回短壳，不以该短壳否定媒体中心已核文本。无逗号的另一具名路径本档仍 404。不是 BLS 非农。
6. **续 · Atlanta Fed GDPNow：** 专页仍为 **3.1%**，Fourth-Quarter GDPNow Estimate for 2026:Q4，**Updated: December 01, 2026**，**Next update: December 08, 2026**。幻灯片 HEAD Last-Modified 仍为 **Tue, 01 Dec 2026 15:55:09 GMT**，模型表仍为 **Tue, 01 Dec 2026 16:13:58 GMT**（约 13:47 ET 再核）。已 SHORT，标续。
7. **续 · ISM 制造业 PMI：** 官方发布渠道 PR Newswire 仍为 Manufacturing PMI at 55.4%; November 2026 ISM Manufacturing PMI Report（https://www.prnewswire.com/news-releases/manufacturing-pmi-at-55-4-november-2026-ism-manufacturing-pmi-report-302952974.html），本档 HTTP 200，datePublished 仍为 **2026-12-01T15:00:00Z**（10:00 ET）。本窗无新稿，已 SHORT，标续。ismworld.org 制造业/服务业栏目失败页不得代替该官方稿。
8. **未到点 · BLS 11 月非农 Employment Situation：** 官方摘要页仍写「The Employment Situation for November 2026 is scheduled to be published on **Friday, December 4, 2026, at 8:30 a.m. (ET)**」；当前摘要仍为 October 2026 / USDL-26-1632（2026-11-06）。日程页同样为 Oct. / **Nov. 06, 2026**、Nov. / **Dec. 04, 2026**、Dec. / **Jan. 08, 2027**，时间均为 08:30 AM。归档路径 empsit_12042026.htm 本档 404，符合尚未印发。**未到点，不得预记、不得把日程写成已印发。**
9. **续 · 白宫许可改革：** 专页 Congress Sends Landmark Permitting Reform to President Trump’s Desk 的 datePublished 仍为 **2026-12-02T04:28:28+00:00**，dateModified 仍为 **2026-12-02T19:04:42+00:00**。正文仍是送交总统案头待签，未见签署，标续。
10. **续 · 财政部 12/03 例行通话纪要：** 财政部新闻稿列表最新仍为 READOUT: Secretary of the Treasury Scott Bessent’s Call with Japanese Minister of Finance Satsuki Katayama（https://home.treasury.gov/news/press-releases/sb0703/），页面时间仍为 **2026-12-03T14:50:00Z（09:50 ET）**。第三档已只记不抬，本档未见更新稿，标续，不抬。
11. **联储：** 本档探测 12/03 的 monetary / other / enforcement / bcreg 官方路径均为 404；press / monetary / speeches RSS 本窗无新条目（rss 解析 Fed / Fed Monetary / Fed Speeches 均为 0）。讲话 RSS 最新仍为 Bowman 12/01 证词，未见 12/03 新讲稿。12/01 的 FedNow 中介转账规则（other20261201a.htm）本档路径 200，印发点已在此前窗口，标续。H.4.1 当前页仍为 **November 27, 2026**，周四 16:30 ET 常规点尚未到，不得预记。不是 FOMC 会议日（下次仍为 12/08–12/09）。不抬。
12. **续 · 联邦公报 12/03：** API 仍可见该日共 118 条，抽样仍为例行续延国家紧急状态、空域、许可申请、USTR 301 征求意见等，与上档已记录的 12/03 公报为同一日印发集合，未见新的重大监管首核。标续，不抬。

---

### 持仓与公司

- **IBKR：** 本窗无新的 8-K/6-K。investors.interactivebrokers.com 主站路径本档 403，append 再取 200；新闻稿列表路径 404。公开新闻稿页可见最新正式稿仍为 **December 1, 2026** 的 11 月经纪指标，以及已报的 **December 8** 高盛金融会议（10:00 a.m. ET）预告；同日还有 12/01 的 Prediction Markets / Cboe KPI Binary Options 产品稿，不是本窗新印发。无 12/03 新官方稿。Yahoo「IBKR Sees 21% Y/Y Rise in November 2026 Client DARTs」仍是对已报 11 月指标的媒体复述，只记不抬。
- **INTC：** 本窗无新的 8-K/6-K。投资者新闻稿列表最新正式稿仍为 **Nov 23, 2026 4:30 PM EST** 的投资者会议预告、Nov 12、Oct 29 三季报等，无 12/03 新官方稿。newsroom.intel.com 403。周四 RTH 约 13:46 ET 报 **61.926（+2.36%）**，较第四档约 12:43 ET 的 63.323 回落，**价量单独不够抬**。
- **NOK：** 本窗无新的 8-K/6-K。威胁情报报告新闻稿仍为 [Nokia study finds AI agents now instigating network attacks as threats broaden](https://www.nokia.com/newsroom/nokia-study-finds-ai-agents-now-instigating-network-attacks-as-threats-broaden/)（本档再取 HTTP 200，约 13:50 ET；JSON-LD datePublished 仍为 **2026-12-03T08:00:00+01:00**，合 02:00 ET），盘前已只记，不是 8-K/6-K，本档标续不抬。about-us 新闻室/列表路径 404。已报 Utility Connect / 2027 财务日历等官网稿日期未显示新节点。
- **SPCX / SpaceX：** 官方 IR PDF Last-Modified 仍为 **Wed, 25 Nov 2026 19:15:25 GMT**（HEAD 与 GET 一致，约 13:47 ET 再核），标续。IR 首页 200，详情/新闻列表软 404。Yahoo/Google 本窗仍可见「给孩子 SpaceX 股份」（Elon Musk is giving kids SpaceX shares）等媒体稿，是对已报 Trump Accounts / IR 节点的复述，只记不抬。无新官方 8-K 或硬声明。
- 期权只挂在标的下。本档快照无期权行。

---

### EDGAR

脚本窗口 **2026-12-03T12:43:00–14:00:00 ET**（受理时间转到 ET），读取 **67/67**，缺失 0、错误 0。命中 **6**，全部为 JPM 例行 **424B2**（12:46、12:54、13:12、13:24、13:24、13:26 ET；定价补充 / 初步定价补充；受理号 0001918704-26-038347、0001213900-26-126328、0001918704-26-038349、0001918704-26-038351、0001918704-26-038352、0001918704-26-038353）。持仓 IBKR / INTC / NOK / SPCX **0** 条。与第四档窗口 11:42–13:00 ET 的 4 条受理号（12:08/12:12/12:14/12:40 ET）重叠 **overlap_with_fourth_slot = 0**，本窗 6 条均在 12:43 ET 之后，按新见记录，**只记不抬**。例行 424B2 不够抬。

---

### 行情（Yahoo 1 分钟 includePrePost，主采集约 13:46 ET）

对照为周三官方/Yahoo 收盘，现价为周四 RTH 1 分钟 last print，不是盘前 last，也不是第一档约 09:42 ET、第二档约 10:37–10:38 ET、第三档约 11:42–11:43 ET、或第四档约 12:43–12:46 ET 的价。

| 标的 | 周三收（对照） | 周四 RTH（约 13:46 ET，除非另注） | 涨跌 |
| --- | --- | --- | --- |
| IBKR | 76.61 | 77.01（约 13:46 ET；高/低 78.08 / 75.515，成交 1,903,861） | +0.52% |
| INTC | 60.50 | 61.926（约 13:46 ET；高/低 63.92 / 60.95，成交 63,922,391） | +2.36% |
| NOK | 7.98（Yahoo prev） | 8.22（约 13:46 ET；高/低 8.388 / 8.08，成交 47,180,576） | +3.01% |
| SPCX | 139.87 | 138.69（约 13:46 ET；高/低 140.75 / 137.71，成交 46,741,604） | −0.84% |
| ^DJI | 51257.32 | 51101.42（约 13:46 ET；高/低 51146.62 / 50736.04） | −0.30% |
| ^GSPC | 7401.26 | 7393.47（约 13:46 ET） | −0.11% |
| ^IXIC | 24689.012 | 24709.066（约 13:46 ET） | +0.08% |
| ^VIX | 18.38 | **18.72**（最后有效棒 **13:32 ET**） | +1.85% |
| ^TNX | 5.0759997 | **5.085%**（最后有效棒 **13:31 ET**） | +0.18% |
| YM=F | 51331 | 51168（最后棒 **13:36 ET**） | −0.32% |
| ES=F | 7414.75 | 7404.5（13:37 ET） | −0.14% |
| NQ=F | 27415 | 27592.75（13:36 ET） | +0.65% |
| CL=F | 86.99 | 84.98（1 分钟 last print，13:37 ET） | −2.31% |
| BZ=F | 92.66 | 90.76（13:35 ET） | −2.05% |
| GC=F | 3679.5 | 3776.8（13:37 ET） | +2.64% |

第四档约 12:43–12:46 ET 对照见下文，不把第四档价写成同一时刻。期货/油金最后棒约 13:35–13:37 ET，TNX / VIX 最后有效棒约 13:31–13:32 ET，略早于持仓主采集，已在表中标明，不混用。AES 最后有效 1 分钟棒 **09:46 ET、15.04**，约 13:48 ET 再取仍无更晚棒，不写入上表当作 13:46 现价。价量、期货、VIX、油金单独不够抬。本档 Yahoo 首轮即 78/78，无超时补抓。

---

### 判断与是否短推

- material_new_holding_event = **false**（本窗持仓无新的 8-K/6-K 或官网硬声明。EDGAR 持仓新申报 0。NOK 12/03 威胁情报稿已在盘前只记不抬，本档再取 200、datePublished 未变，标续。IBKR 11 月指标与 12/8 预告标续，无 12/03 新官方稿。SpaceX IR PDF Last-Modified 未变，媒体「给孩子股份」是对已报节点的复述，只记不抬。INTC 无新官网硬声明；价量单独不够抬。）
- major_macro = **false**（第一档已 SHORT 的初请 USDL 26-1749-NAT、第二档已 SHORT 的 ISM 服务业 PMI 55.8%，文号与数字未变，标续、不再短推。第三档已只记不抬的 EIA NGS 3,834 Bcf / −24 Bcf，Last-Modified 未变，标续、不升格。ADP、GDPNow 3.1%、ISM 制造业 55.4%、白宫许可改革未签署、EIA WPSR 11/27 周数字未变、财政部 Bessent 通话纪要，均标续。BLS 非农日程仍 12/04 08:30 ET，未到点。不是联储利率决议。价量、二手媒体、例行 424B2 不够抬。）
- should_push_user = **false**（无持仓新硬事件且无重大宏观 → **SILENT**，不短推，不发「无变化」填充）
- wake_parent = **false**

---

### 数据源与方法备注

- 触发 2026-12-03T18:43:46.859Z ≈ 13:43:46 ET / 02:43:46 HKT，较 :34 约晚 9 分 46 秒，late_seconds=586，**lateMinutes=0，OBS-036 勿改 cron**。
- Finnhub：本档无密钥文件，未跑 company-news / general / quote，不伪造计数。
- EDGAR 抽查（data.sec.gov，12:43–14:00 ET 12/03，受理时间转到 ET）：持仓 IBKR/INTC/NOK/SPCX **0** 条新申报。命中 6 条（JPM 424B2×6），读取 67/67，缺失 0、错误 0；与第四档 4 条受理号重叠 0。
- 官方抓取主脚本合计 200×102、404×51、403×8、500×3、302×1、000×1、503×1、400×1（共 168）。另核 GDPNow 资产头 200，SpaceX PDF 头 200，劳工部初请 PDF GET 200（HEAD 403），EIA NGS 官方页 200，WPSR overview.pdf 200，ISM 服务业官方稿 200，ISM 制造业官方稿 200，财政部 sb0703 200，白宫许可改革专页 200，NOK 威胁情报稿 200。关键页脚本另计 GET 200×17、403×2、404×1；append 200×13、403×6、404×6、302×1、400×1、505×1（TreasuryDirect 拍卖页 505）。nasdaqtrader 日历本档 500，fcc 文档路径超时（000），改核 NYSE/Nasdaq 日历页与已核官方稿。SpaceX 官方 PDF Last-Modified 未变；GDPNow Last-Modified、白宫许可改革 dateModified、初请文号与数字、ISM 服务业 PMI 55.8% 稿、ISM 制造业 PMI 55.4% 稿、EIA NGS / WPSR 数字均未变。Exa 未用。
- 个股与指数 1 分钟已见 12/03 开盘后成交（持仓与现金指数约 13:46 ET），不是 IB Gateway 估值；持仓股数为 10/10 快照。周三收盘、盘前 1 分钟、第一档约 09:42 ET、第二档约 10:37 ET、第三档约 11:42 ET 与第四档约 12:43 ET 价仅作对照。Yahoo 首轮 78/78。期货/VIX/国债最后棒时点已在正文标明。AES 最后有效棒 09:46 ET，不把该价写成 13:46 现价。
- 初请 USDL 26-1749-NAT、ISM 服务业 55.8%、ADP、GDPNow 3.1%、ISM 制造业 55.4%、PCE/GDP、FCC / SpaceX IR、IBKR 11 月指标与 12/8 预告、NOK 已报稿、EIA WPSR 既有 11/27 周、EIA NGS 既有 11/27 周、白宫许可改革未签署、财政部 sb0703 → 本档标续或维持只记，勿再抬。
- 只读，不下单，不写买卖建议。

---

生成：2026-12-04 约 02:52 HKT · #134 盘中新闻第五档（定时·部分降级·三台离线·持仓快照·关注暂不可用·选股本地副本未现场复核·无 Finnhub·EDGAR 67/67·12/03 周四常规完整交易日·已短推宏观与 EIA 仓储均标续·SILENT） · 只读

---

# 盘中新闻（持仓+选股+关注）· 2026-12-03 周四第四档（常规完整交易日）

> 降级说明：ListMachines 约 **01:43 HKT 2026-12-04** 再查：Mac mini（machineId 072d4fa3-…）**离线**，MacBook（machineId 6720f21c-…）**离线**，iPhone Duo（machineId 5b285246-…）**离线**。**不要硬连**。未 SSH、未硬连、未重建 asst_get.py。合天引擎 Gateway 与 HMAC 助手脚本本档均未能现场读取。持仓股数沿用 **2026-10-10 05:07 HKT** 快照（IBKR 3.5761 / INTC 401 / NOK 11010 / SPCX 1，STK；无期权行）；**不能把读不到的实盘持仓当成已清仓**；快照后若有成交，股数可能不准。选股 64 只为本地副本（generated_at 2026-10-04T21:09:08+08:00，sha256 dad4b148699bfd8cf231ba7a05257e34f2fe761fb0edb6b197fbc082f4860a40，data_as_of 2026-10-02），**本档未现场复核**。Mac mini 35 只名单**不用**。关注列表 **暂不可用**；不以 11/25 05:20 HKT 缓存（watch=NOK）当作本档已读，亦不计入新票。股票池去重 **67**（4 持仓 + 64 选股 − 重叠 SPCX）。Finnhub：**本档无密钥文件**（finnhub_key.txt 不存在；三台离线，未从钥匙串恢复），**未跑** company-news / general / quote，不伪造计数。Yahoo 1 分钟 includePrePost（BRK.B 按 BRK-B）符号 **78/78**（首轮 MU / NOK / GC=F 握手或读超时，按同一脚本逻辑补抓后 78 只均成功，且 78 只均有至少一根周四 RTH 1 分钟棒）。本档已开盘，持仓与主要指数均有 **周四 RTH 1 分钟成交**（主采集持仓与现金指数最后棒约 **12:43–12:46 ET**；NOK 因首轮超时、补抓最后棒为 **12:46 ET**），**不能把周三收盘、周四盘前 1 分钟、第一档约 09:42 ET、第二档约 10:37–10:38 ET、或第三档约 11:42–11:43 ET 的价写成现价**。**AES** 有周四 RTH 1 分钟棒，但最后有效棒仍停在 **09:46 ET、15.04（chg 0.00%）**，主采集至约 12:45 ET 未见更晚的 1 分钟棒，**不能把 15.04 写成约 12:43 ET 的现价**。Yahoo TNX / VIX 本档已有开盘后 1 分钟棒，最后有效棒约 **12:30 ET**。期货/原油最后棒约 **12:34–12:35 ET**，黄金补抓最后棒约 **12:36 ET**。EDGAR **67/67**，命中 4（均为 JPM 例行 424B2），持仓 0；与第三档 12 条受理号重叠 **0**，按本窗新见记录，只记不抬。官方页主脚本合计 **200×104、000×2、404×51、403×7、500×2、503×1、400×1（共 168）**；另核 GDPNow 幻灯片/模型表头 200、SpaceX 官方 PDF 头 200，劳工部初请官方 PDF 200，并再取 EIA 每周天然气仓储官方页 https://ir.eia.gov/ngs/ngs.html、WPSR overview.pdf、ISM 服务业 PMI 官方稿、财政部 sb0703、白宫许可改革专页、NOK 威胁情报新闻稿，均为 HTTP 200。SpaceX 官方 PDF Last-Modified 仍为 **2026-11-25 19:15:25 GMT**。ismworld.org 多个服务业路径本档 404/400，**不以该站失败页代替已核到的官方新闻稿**。newsroom.intel.com 本档 403；IBKR investors 主站路径本档 200，append 再取 403，新闻稿列表路径 404，改核 interactivebrokers.com 公开新闻稿页 200。EIA wpsrsummary.pdf 与 ngs.pdf 本档仍 403。劳工部初请官方 PDF 再取 HTTP 200，文号与数字相对第一档未变，标续、不再短推。ISM 11 月服务业 PMI 官方稿仍为 55.8%，已在第二档 SHORT，本档标续、不再短推。第三档已只记不抬的 EIA 每周天然气仓储，本档 Last-Modified 与数字均未变，标续，不升格。本窗未见新的联储利率决议、非农正式印发、或与初请 / ISM 服务业 PMI 同级的重大定期宏观官方首核，故 **SILENT**。

模式：**盘中新闻**（定时约 22–23 与 0–3 点 :34 HKT 第四档；timing exact / lateMinutes 0）· 运行时刻 2026-12-04 01:43–01:50 HKT / 12:43–12:50 ET
触发：2026-12-03T17:40:56.890Z ≈ 12:40:56 ET / 01:40:56 HKT，较 12:34:00 ET 约晚 6 分 57 秒，**late_seconds = 416**，**lateMinutes = 0**（OBS-036 / SUG-021 timing exact，不改例程）。
窗口：上一档（第三档）结束约 11:42/11:47 ET → 本档收工约 12:43–12:50 ET（Yahoo 主采集约 12:43–12:45 ET，NOK 补抓约 12:46 ET；官方关键页约 12:44–12:46 ET；EDGAR 脚本窗 11:42–13:00 ET）。12/03 周四为常规完整交易日，09:30 ET 已开市，16:00 ET 尚未收盘。

---

### 股票池

| 来源 | 本档口径 |
| --- | --- |
| 持仓 | 快照 2026-10-10 05:07 HKT：IBKR 3.5761 / INTC 401 / NOK 11010 / SPCX 1（STK，无期权行）。三台离线，未现场读取。不能把读不到的实盘持仓当成已清仓。 |
| 选股 | 本地 64 只副本，generated_at 2026-10-04T21:09:08+08:00，sha256 dad4b148699bfd8cf231ba7a05257e34f2fe761fb0edb6b197fbc082f4860a40，data_as_of 2026-10-02。**本档未现场复核**。Mac mini 35 只名单不用。 |
| 关注 | **暂不可用**。不以 11/25 05:20 HKT 缓存（watch=NOK）当作本档已读，亦不计入新票。 |
| 去重股票池 | **67**（4 持仓 + 64 选股 − 重叠 SPCX） |

---

### 宏观

1. **续 · EIA 每周天然气仓储（NGS）：** 官方页 Weekly Natural Gas Storage Report（https://ir.eia.gov/ngs/ngs.html）本档再取 HTTP **200**（约 12:44 ET）。标题与正文仍为：**week ending November 27, 2026**，**Released: December 3, 2026 at 10:30 a.m.**，Next Release: December 10, 2026。响应头 Last-Modified 仍为 **Thu, 03 Dec 2026 14:36:41 GMT**，HTML sha256 前 16 位与第三档相同。官方摘要仍为：截至 2026 年 11 月 27 日周五，美国本土 48 州地下工作天然气库存 **3,834 Bcf**，较前一周净减 **24 Bcf**。ngs.pdf 本档仍 403。第三档已按对 EIA WPSR 的既有口径只记不抬，本档数字与 Last-Modified 未变，**标续，不升格**。
2. **续 · EIA 每周石油库存（WPSR）：** https://ir.eia.gov/wpsr/overview.pdf 本档 HTTP **200**，Last-Modified 仍为 **Wed, 02 Dec 2026 14:35:26 GMT**，PDF sha 与第三档相同。Table 1 仍为 Week Ending **11/27/2026**：商业原油 422.2（+3.3）、SPR 270.5（−3.0）、汽油 218.8（+1.1）、馏分油 106.8（+1.2）（百万桶）。数字未变。wpsrsummary.pdf 本档仍 403。今日不是常规周三 10:30 ET 石油库存印发点，标续，不抬。
3. **续 · ISM 11 月服务业 PMI：** 官方发布渠道 PR Newswire 仍为 Services PMI at 55.8%; November 2026 ISM Services PMI Report（https://www.prnewswire.com/news-releases/services-pmi-at-55-8-november-2026-ism-services-pmi-report-302955892.html），本档 HTTP 200，datePublished 仍为 **2026-12-03T15:00:00Z**（10:00 ET）。正文仍为 Services PMI **55.8%**（10 月 54.5%），商务活动 59.4%，新订单 61.9%，就业 48.9%，供应商交货 52.9%，价格 68.5%。未见更新稿。已在第二档 SHORT，本档标续，**不再短推**。
4. **续 · 每周初请失业金：** 同一官方 PDF https://www.dol.gov/ui/data.pdf 本档再取 HTTP **200**（约 12:45 ET），文件 sha 与第三档相同；文号仍为 **USDL 26-1749-NAT**；季调初请仍为截至 11 月 28 日当周 **181,000**，续请仍为截至 11 月 21 日当周 **1,730,000**，投保失业率仍 **1.1%**，四周均值仍 **194,000**。相对第一档已核实文本，未见新的修正或再发布。已在第一档 SHORT，本档标续，**不再短推**。
5. **续 · ADP 11 月全国就业报告：** ADP 媒体中心列表仍可见私营部门就业 **+76,000**（11 月）官方口径。已 SHORT（ITEMDATE 2026-12-02 08:15:00 EST），本档标续，不再短推。adpemploymentreport.com 专页本档仍返回短壳（可见文本约 33 字），不以该短壳否定媒体中心已核文本。media center 具名稿路径本档 404，改核列表页。不是 BLS 非农。
6. **续 · Atlanta Fed GDPNow：** 专页仍为 **3.1%**，Fourth-Quarter GDPNow Estimate for 2026:Q4，**Updated: December 01, 2026**，**Next update: December 08, 2026**。幻灯片 HEAD Last-Modified 仍为 **Tue, 01 Dec 2026 15:55:09 GMT**，模型表仍为 **Tue, 01 Dec 2026 16:13:58 GMT**（约 12:43 ET 再核）。已 SHORT，标续。
7. **续 · ISM 制造业 PMI：** ISM 栏目仍可见 11 月制造业 PMI **55.4%**（Dec 01, 2026, 10:00 ET 官方稿），本窗无新稿，已 SHORT，标续。
8. **未到点 · BLS 11 月非农 Employment Situation：** 官方摘要页仍写 November 2026 定于 **Friday, December 4, 2026, at 8:30 a.m. (ET)** 印发；当前摘要仍为 October 2026 / USDL-26-1632（2026-11-06）。日程页同样为 Nov. 06 / Dec. 04 / Jan. 08。归档路径 empsit_12042026.htm 本档 404，符合尚未印发。**未到点，不得预记、不得把日程写成已印发。**
9. **续 · 白宫许可改革：** 专页 Congress Sends Landmark Permitting Reform to President Trump’s Desk 的 datePublished 仍为 **2026-12-02T04:28:28+00:00**，dateModified 仍为 **2026-12-02T19:04:42+00:00**，页面 sha 与第三档相同。未见签署，标续。
10. **续 · 财政部 12/03 例行通话纪要：** 财政部新闻稿列表最新仍为 READOUT: Secretary of the Treasury Scott Bessent’s Call with Japanese Minister of Finance Satsuki Katayama（https://home.treasury.gov/news/press-releases/sb0703/），页面时间仍为 **2026-12-03T14:50:00Z（09:50 ET）**。第三档已只记不抬，本档未见更新稿，标续，不抬。
11. **联储：** 本档探测 12/03 的 monetary / other / enforcement / bcreg 官方路径均为 404；press / monetary / speeches RSS 本窗无新条目（rss 解析 Fed / Fed Monetary / Fed Speeches 均为 0）。讲话 RSS 最新仍为 Bowman 12/01 证词，未见 12/03 新讲稿。12/01 的 FedNow 中介转账规则（other20261201a.htm）本档路径 200，印发点已在此前窗口，标续。H.4.1 当前页仍为 November 27, 2026，周四 16:30 ET 常规点尚未到。不是 FOMC 会议日（下次仍为 12/08–12/09）。不抬。
12. **续 · 联邦公报 12/03：** 仍可见例行续延国家紧急状态、空域、许可申请、USTR 301 征求意见等条目，与第三档已记录的 12/03 公报为同一日印发集合，未见新的重大监管首核。标续，不抬。

---

### 持仓与公司

- **IBKR：** 本窗无新的 8-K/6-K。investors.interactivebrokers.com 主站路径本档 200，append 再取 403；新闻稿列表路径 404。公开新闻稿页可见最新正式稿仍为 **December 1, 2026** 的 11 月经纪指标，以及已报的 **December 8** 高盛金融会议（10:00 a.m. ET）预告，无 12/03 新官方稿。Yahoo「IBKR Sees 21% Y/Y Rise in November 2026 Client DARTs」仍是对已报 11 月指标的媒体复述，只记不抬。
- **INTC：** 本窗无新的 8-K/6-K。投资者新闻稿列表最新正式稿仍为 Nov 23 投资者会议预告、Nov 12、Oct 29 三季报等，无 12/03 新官方稿。newsroom.intel.com 403。周四 RTH 约 12:43 ET 报 **63.323（+4.67%）**，较第三档约 11:42 ET 的 63.58 略回，**价量单独不够抬**。
- **NOK：** 本窗无新的 8-K/6-K。威胁情报报告新闻稿仍为 [Nokia study finds AI agents now instigating network attacks as threats broaden](https://www.nokia.com/newsroom/nokia-study-finds-ai-agents-now-instigating-network-attacks-as-threats-broaden/)（本档再取 HTTP 200；JSON-LD datePublished 仍为 **2026-12-03T08:00:00+01:00**，合 02:00 ET），盘前已只记，不是 8-K/6-K，本档标续不抬。about-us 新闻室/列表路径 404。已报 Utility Connect / 2027 财务日历等官网稿日期未显示新节点。
- **SPCX / SpaceX：** 官方 IR PDF Last-Modified 仍为 **Wed, 25 Nov 2026 19:15:25 GMT**（HEAD 与 GET 一致，约 12:43 ET 再核），标续。IR 首页 200，详情/新闻列表软 404。Yahoo/Google 本窗仍可见「给孩子 SpaceX 股份」等媒体稿，是对已报 Trump Accounts / IR 节点的复述，只记不抬。无新官方 8-K 或硬声明。
- 期权只挂在标的下。本档快照无期权行。

---

### EDGAR

脚本窗口 **2026-12-03T11:42:00–13:00:00 ET**（受理时间转到 ET），读取 **67/67**，缺失 0、错误 0。命中 **4**，全部为 JPM 例行 **424B2**（12:08、12:12、12:14、12:40 ET；定价补充 / 初步定价补充）。持仓 IBKR / INTC / NOK / SPCX **0** 条。与第三档窗口 10:37–12:00 ET 的 12 条受理号重叠 **overlap_with_third_slot = 0**，本窗 4 条均在 12:00 ET 之后，按新见记录，**只记不抬**。例行 424B2 不够抬。

---

### 行情（Yahoo 1 分钟 includePrePost，主采集约 12:43–12:45 ET，NOK 补抓约 12:46 ET）

对照为周三官方/Yahoo 收盘，现价为周四 RTH 1 分钟 last print，不是盘前 last，也不是第一档约 09:42 ET、第二档约 10:37–10:38 ET、或第三档约 11:42–11:43 ET 的价。

| 标的 | 周三收（对照） | 周四 RTH（约 12:43–12:45 ET，除非另注） | 涨跌 |
| --- | --- | --- | --- |
| IBKR | 76.61 | 77.40（约 12:43 ET；高/低 78.08 / 75.515，成交 1,594,292） | +1.03% |
| INTC | 60.50 | 63.323（约 12:43 ET；高/低 63.92 / 60.95，成交 52,666,004） | +4.67% |
| NOK | 7.98（Yahoo prev） | 8.285（**补抓约 12:46 ET**；高/低 8.388 / 8.08，成交 39,829,673） | +3.82% |
| SPCX | 139.87 | 139.00（约 12:45 ET；高/低 140.75 / 137.71，成交 42,508,229） | −0.62% |
| ^DJI | 51257.32 | 51115.51（约 12:45 ET；高/低 51139.43 / 50736.04） | −0.28% |
| ^GSPC | 7401.26 | 7415.66（约 12:45 ET） | +0.19% |
| ^IXIC | 24689.012 | 24836.97（约 12:45 ET） | +0.60% |
| ^VIX | 18.38 | **18.29**（最后有效棒 **12:30 ET**） | −0.49% |
| ^TNX | 5.0759997 | **5.095%**（最后有效棒 **12:30 ET**） | +0.37% |
| YM=F | 51331 | 51177（最后棒 **12:35 ET**） | −0.30% |
| ES=F | 7414.75 | 7422.00（12:35 ET） | +0.10% |
| NQ=F | 27415 | 27730.5（12:35 ET） | +1.15% |
| CL=F | 86.99 | 85.11（12:35 ET） | −2.16% |
| BZ=F | 92.66 | 90.84（12:34 ET） | −1.96% |
| GC=F | 3679.5 | 3771.4（补抓最后棒 **12:36 ET**） | +2.50% |

第三档约 11:42–11:43 ET 对照见上文，不把第三档价写成同一时刻。期货/油金最后棒约 12:34–12:36 ET，TNX / VIX 最后有效棒约 12:30 ET，略早于持仓主采集，已在表中标明，不混用。AES 最后有效 1 分钟棒 **09:46 ET、15.04**，不写入上表当作 12:43 现价。价量、期货、VIX、油金单独不够抬。

---

### 判断与是否短推

- material_new_holding_event = **false**（本窗持仓无新的 8-K/6-K 或官网硬声明。EDGAR 持仓新申报 0。NOK 12/03 威胁情报稿已在盘前只记不抬，本档再取 200、datePublished 未变，标续。IBKR 11 月指标与 12/8 预告标续。SpaceX IR PDF Last-Modified 未变，媒体「给孩子股份」是对已报节点的复述，只记不抬。INTC 无新官网硬声明；价量单独不够抬。）
- major_macro = **false**（第一档已 SHORT 的初请 USDL 26-1749-NAT、第二档已 SHORT 的 ISM 服务业 PMI 55.8%，文号与数字未变，标续、不再短推。第三档已只记不抬的 EIA NGS 3,834 Bcf / −24 Bcf，Last-Modified 未变，标续、不升格。ADP、GDPNow 3.1%、ISM 制造业 55.4%、白宫许可改革未签署、EIA WPSR 11/27 周数字未变、财政部 Bessent 通话纪要，均标续。BLS 非农日程仍 12/04 08:30 ET，未到点。不是联储利率决议。价量、二手媒体、例行 424B2 不够抬。）
- should_push_user = **false**（无持仓新硬事件且无重大宏观 → **SILENT**，不短推，不发「无变化」填充）
- wake_parent = **false**

---

### 数据源与方法备注

- 触发 2026-12-03T17:40:56.890Z ≈ 12:40:56 ET / 01:40:56 HKT，较 :34 约晚 6 分 57 秒，late_seconds=416，**lateMinutes=0，OBS-036 勿改 cron**。
- Finnhub：本档无密钥文件，未跑 company-news / general / quote，不伪造计数。
- EDGAR 抽查（data.sec.gov，11:42–13:00 ET 12/03，受理时间转到 ET）：持仓 IBKR/INTC/NOK/SPCX **0** 条新申报。命中 4 条（JPM 424B2×4），读取 67/67，缺失 0、错误 0；与第三档 12 条受理号重叠 0。
- 官方抓取主脚本合计 200×104、000×2、404×51、403×7、500×2、503×1、400×1。另核 GDPNow 资产头 200，SpaceX PDF 头 200，劳工部初请 PDF 200，EIA NGS 官方页 200，WPSR overview.pdf 200，ISM 服务业官方稿 200，财政部 sb0703 200，白宫许可改革专页 200，NOK 威胁情报稿 200。nasdaqtrader 日历与联储 speeches-testimony 页本档超时（000），改核 NYSE/Nasdaq 日历页与 speeches RSS。SpaceX 官方 PDF Last-Modified 未变；GDPNow Last-Modified、白宫许可改革 dateModified、初请文号与数字、ISM 服务业 PMI 55.8% 稿、EIA NGS / WPSR 数字均未变。Exa 未用。
- 个股与指数 1 分钟已见 12/03 开盘后成交（持仓与现金指数约 12:43–12:46 ET），不是 IB Gateway 估值；持仓股数为 10/10 快照。周三收盘、盘前 1 分钟、第一档约 09:42 ET、第二档约 10:37 ET 与第三档约 11:42 ET 价仅作对照。Yahoo 首轮 75/78，补抓后 78/78。期货/VIX/国债最后棒时点已在正文标明。AES 最后有效棒 09:46 ET，不把该价写成 12:43 现价。NOK、MU、GC=F 为补抓，NOK / 黄金时点已标明。
- 初请 USDL 26-1749-NAT、ISM 服务业 55.8%、ADP、GDPNow 3.1%、ISM 制造业 55.4%、PCE/GDP、FCC / SpaceX IR、IBKR 11 月指标与 12/8 预告、NOK 已报稿、EIA WPSR 既有 11/27 周、EIA NGS 既有 11/27 周、白宫许可改革未签署、财政部 sb0703 → 本档标续或维持只记，勿再抬。
- 只读，不下单，不写买卖建议。

---

生成：2026-12-04 约 01:50 HKT · #134 盘中新闻第四档（定时·部分降级·三台离线·持仓快照·关注暂不可用·选股本地副本未现场复核·无 Finnhub·EDGAR 67/67·12/03 周四常规完整交易日·已短推宏观与 EIA 仓储均标续·SILENT） · 只读

---

# 盘中新闻（持仓+选股+关注）· 2026-12-03 周四第三档（常规完整交易日）

> 降级说明：ListMachines 约 **00:42 HKT 2026-12-04** 再查：Mac mini（machineId 072d4fa3-…）**离线**，MacBook（machineId 6720f21c-…）**离线**，iPhone Duo（machineId 5b285246-…）**离线**。**不要硬连**。未 SSH、未硬连、未重建 asst_get.py。合天引擎 Gateway 与 HMAC 助手脚本本档均未能现场读取。持仓股数沿用 **2026-10-10 05:07 HKT** 快照（IBKR 3.5761 / INTC 401 / NOK 11010 / SPCX 1，STK；无期权行）；**不能把读不到的实盘持仓当成已清仓**；快照后若有成交，股数可能不准。选股 64 只为本地副本（generated_at 2026-10-04T21:09:08+08:00，sha256 dad4b148699bfd8cf231ba7a05257e34f2fe761fb0edb6b197fbc082f4860a40，data_as_of 2026-10-02），**本档未现场复核**。Mac mini 35 只名单**不用**。关注列表 **暂不可用**；不以 11/25 05:20 HKT 缓存（watch=NOK）当作本档已读，亦不计入新票。股票池去重 **67**（4 持仓 + 64 选股 − 重叠 SPCX）。Finnhub：**本档无密钥文件**（finnhub_key.txt 不存在；三台离线，未从钥匙串恢复），**未跑** company-news / general / quote，不伪造计数。Yahoo 1 分钟 includePrePost（BRK.B 按 BRK-B）符号 **78/78**，且 78 只均有至少一根周四 RTH 1 分钟棒。本档已开盘，持仓与主要指数均有 **周四 RTH 1 分钟成交**（主采集持仓与现金指数最后棒约 **11:42 ET**），**不能把周三收盘、周四盘前 1 分钟、第一档约 09:42 ET、或第二档约 10:37–10:38 ET 的价写成现价**。**AES** 有周四 RTH 1 分钟棒，但最后有效棒仍停在 **09:46 ET、15.04（chg 0.00%）**，主采集至约 11:43 ET 未见更晚的 1 分钟棒，**不能把 15.04 写成约 11:42 ET 的现价**。Yahoo TNX / VIX 本档已有开盘后 1 分钟棒，最后有效棒约 **11:27 / 11:28 ET**。期货/原油/黄金主采集最后棒约 **11:32–11:33 ET**。EDGAR **67/67**，命中 12（JPM 例行 424B2×11、ETR Form 144×1），持仓 0；与第二档 7 条受理号均不重复，按本窗新见记录，只记不抬。官方页主脚本合计 **200×105、404×48、403×9、500×3、503×1、302×1、400×1（共 168）**；另核 GDPNow 幻灯片/模型表头 200、SpaceX 官方 PDF 头 200，劳工部初请官方 PDF 200，并另取 EIA 每周天然气仓储官方页 https://ir.eia.gov/ngs/ngs.html 与 WPSR overview.pdf HTTP 200。SpaceX 官方 PDF Last-Modified 仍为 **2026-11-25 19:15:25 GMT**。ismworld.org 服务业十二月路径本档 HTTP 200，但落地仍非可引用的会员/验证码页，**不以该站全文代替已核到的官方新闻稿**。newsroom.intel.com 本档 403；IBKR investors 主站/新闻稿列表 403，改核 interactivebrokers.com 公开新闻稿页 200。EIA wpsrsummary.pdf 与 ngs.pdf 本档 403。劳工部初请官方 PDF 再取 HTTP 200，文号与数字相对第一档未变，标续、不再短推。ISM 11 月服务业 PMI 官方稿仍为 55.8%，已在第二档 SHORT，本档标续、不再短推。本窗首次核到 EIA 每周天然气仓储官方印发，按 12/02 对 EIA 每周石油库存（WPSR）「已核官方印发、不升格短推」同一口径，**只记不抬**，故 **SILENT**。

模式：**盘中新闻**（定时约 22–23 与 0–3 点 :34 HKT 第三档；timing exact / lateMinutes 0）· 运行时刻 2026-12-04 00:42–00:47 HKT / 11:42–11:47 ET
触发：2026-12-03T16:41:34.957Z ≈ 11:41:34 ET / 00:41:34 HKT，较 :34 约晚 **7 分 35 秒**（late_seconds=455），仍属盘中第三档（约 0–1 点 :34 HKT），**OBS-036 / SUG-021 勿改 cron**。
窗口：12/03 约 **10:37/10:41 ET → 约 11:42/11:47 ET**（第二档行情主采集约 10:37–10:38 ET，官网主脚本约 10:39:27 ET，补抓约 10:40:51 ET；本档触发 11:41:34 ET；行情主采集约 11:42–11:43 ET / 00:42–00:43 HKT，EDGAR 约 11:43 ET，GDPNow/SpaceX 头约 11:44 ET，EIA 天然气仓储官方页约 11:45 ET，官方主脚本重跑后收工并补抓约 11:47 ET / 00:47 HKT；EDGAR 脚本窗口 10:37–12:00 ET。第二档已 SHORT 的 ISM 服务业 PMI、第一档已 SHORT 的初请、以及已记/已 SHORT 事项标续，不重抬）。12/03 为**完整常规交易日**，09:30 ET 已开市，16:00 ET 尚未收盘。

行情口径：**2026-12-03 周四为常规完整交易日，不是休市，也不是提前收盘日**。官方日历再核：NYSE hours-calendars 确认感恩节 Thursday, November 26, 2026 休市，Friday, November 27, 2026 与下一档提前收盘 Thursday, December 24, 2026 均为 1:00 p.m. ET，圣诞节 Friday, December 25 休市。Nasdaq holiday schedule 同口径：12/24 Early Close 1:00 p.m.、12/25 Closed。对照周三 2026-12-02 常规收盘（**不是今日盘中现价**）：IBKR **76.61**、INTC **60.50**、NOK Yahoo prev **7.98**、SPCX **139.87**。第二档约 10:37–10:38 ET 对照（**不是本档现价**）：IBKR **77.07（+0.60%）**、INTC **62.225（+2.85%）**、NOK **8.28（+3.76%）**、SPCX **139.435（−0.31%）**。本档持仓与主要指数现价用周四开盘后 1 分钟棒（约 **11:42 ET**）。

---

### 股票池

| 来源 | 数量 | 说明 |
| --- | --- | --- |
| 持仓 | 4 | IBKR / INTC / NOK / SPCX，10/10 快照，STK，无期权行；本档未现场读取 |
| 选股 | 64 | 本地副本，generated_at 2026-10-04T21:09:08+08:00，**本档未现场复核** |
| 关注 | 0（暂不可用） | 三台离线；不以 11/25 缓存当作本档已读 |
| 去重合计 | **67** | 4 + 64 − 重叠 SPCX |

---

### 宏观

1. **已核官方印发，不升格短推 · EIA 每周天然气仓储（NGS）：** 官方页 Weekly Natural Gas Storage Report（https://ir.eia.gov/ngs/ngs.html）本档 HTTP **200**（约 11:45 ET）。标题与正文写明：**week ending November 27, 2026**，**Released: December 3, 2026 at 10:30 a.m.**，Next Release: December 10, 2026。响应头 Last-Modified **Thu, 03 Dec 2026 14:36:41 GMT**。官方摘要：截至 2026 年 11 月 27 日周五，美国本土 48 州地下工作天然气库存 **3,834 Bcf**，较前一周净减 **24 Bcf**；较去年同期少 91 Bcf，较五年均值 3,738 Bcf 高 96 Bcf，位于五年历史区间内。分区净变（Bcf）：东区 915（−4）、中西部 1,104（−13）、山地 259（−5）、太平洋 299（−3）、南中 1,257（+1）。ngs.pdf 本档 403，不以该 PDF 403 否定已取到的官方 HTML。印发点 10:30 ET 落在第二档窗口（约 10:37/10:41 ET 结束）内，但第二档只核了 EIA 每周石油库存（WPSR）并写「周四不是常规周三石油库存印发点」，**未写入天然气仓储**。本档首次核实该官方印发。按 12/02 第二档对 EIA WPSR「已核官方印发、不升格短推」的同一口径，本档 **只记不抬**，不把 major_macro 因此改为 true，也不短推。不是联储利率决议，也不是 12/04 非农，也不是今早已 SHORT 的初请或第二档已 SHORT 的 ISM 服务业 PMI。
2. **续 · EIA 每周石油库存（WPSR）：** https://ir.eia.gov/wpsr/overview.pdf 本档 HTTP **200**，Last-Modified 仍为 **Wed, 02 Dec 2026 14:35:26 GMT**。Table 1 仍为 Week Ending **11/27/2026**：商业原油 422.2（+3.3）、SPR 270.5（−3.0）、汽油 218.8（+1.1）、馏分油 106.8（+1.2）（百万桶）。数字未变。wpsrsummary.pdf 本档仍 403。今日不是常规周三 10:30 ET 石油库存印发点，标续，不抬。
3. **续 · ISM 11 月服务业 PMI：** 官方发布渠道 PR Newswire ISM 栏目仍置顶 Services PMI at 55.8%; November 2026 ISM Services PMI Report（https://www.prnewswire.com/news-releases/services-pmi-at-55-8-november-2026-ism-services-pmi-report-302955892.html），未见更新稿。已在第二档 SHORT，本档标续，**不再短推**。
4. **续 · 每周初请失业金：** 同一官方 PDF https://www.dol.gov/ui/data.pdf 本档再取 HTTP **200**（约 00:46 HKT / 11:46 ET），文号仍为 **USDL 26-1749-NAT**；季调初请仍为截至 11 月 28 日当周 **181,000**，续请仍为截至 11 月 21 日当周 **1,730,000**，投保失业率仍 **1.1%**，四周均值仍 **194,000**。相对第一档已核实文本，未见新的修正或再发布。已在第一档 SHORT，本档标续，**不再短推**。
5. **续 · ADP 11 月全国就业报告：** ADP 媒体中心列表仍可见私营部门就业 **+76,000**（11 月）官方口径。已 SHORT（ITEMDATE 2026-12-02 08:15:00 EST），本档标续，不再短推。adpemploymentreport.com 专页本档返回短壳（约 33 字可见文本），不以该短壳否定媒体中心已核文本。不是 BLS 非农。
6. **续 · Atlanta Fed GDPNow：** 专页仍为 **3.1%**，Fourth-Quarter GDPNow Estimate for 2026:Q4，**Updated: December 01, 2026**，**Next update: December 08, 2026**。幻灯片 HEAD Last-Modified 仍为 **Tue, 01 Dec 2026 15:55:09 GMT**，模型表仍为 **Tue, 01 Dec 2026 16:13:58 GMT**（约 11:44 ET 再核）。已 SHORT，标续。
7. **续 · ISM 制造业 PMI：** ISM 11 月制造业 PMI **55.4%** 已 SHORT，本窗无新稿，标续。
8. **未到点 · BLS 11 月非农 Employment Situation：** 官方页仍写 November 2026 定于 **Friday, December 4, 2026, at 8:30 a.m. (ET)** 印发；当前摘要仍为 October 2026 / USDL-26-1632（2026-11-06）。日程页同样为 Nov. 06 / Dec. 04 / Jan. 08。**未到点，不得预记。**
9. **续 · 白宫许可改革：** 专页 Congress Sends Landmark Permitting Reform to President Trump’s Desk 的 datePublished 仍为 **2026-12-02T04:28:28+00:00**，dateModified 仍为 **2026-12-02T19:04:42+00:00**。未见签署，标续。
10. **只记不抬 · 财政部 12/03 例行通话纪要：** 财政部新闻稿列表可见 READOUT: Secretary of the Treasury Scott Bessent’s Call with Japanese Minister of Finance Satsuki Katayama（https://home.treasury.gov/news/press-releases/sb0703/），页面时间 **2026-12-03T14:50:00Z（09:50 ET）**，印发点落在第二档窗口内，第二档报告未写入。本档首次记录。这是例行通话纪要，不是利率决议、也不是数据印发，**只记不抬**。
11. **联储：** 本档探测 12/03 的 monetary / other / enforcement / bcreg 官方路径均为 404；press / monetary / speeches RSS 本窗无新条目（rss 解析 Fed / Fed Monetary / Fed Speeches 均为 0）。未见 12/03 新的利率决议或新讲稿印发。不是 FOMC 会议日（下次仍为 12/08–12/09）。不抬。
12. **联邦公报 12/03：** 可见例行续延国家紧急状态、空域、许可申请等条目，未见类似此前 BIS 临时最终规则正式见报那种新的重大监管印发。只记不抬。

---

### 持仓与公司

- **IBKR：** 本窗无新的 8-K/6-K。investors.interactivebrokers.com 主站与新闻稿列表 403。公开新闻稿页可见最新正式稿仍为 **December 1, 2026** 的 11 月经纪指标，以及已报的 **December 8** 高盛金融会议（10:00 a.m. ET）预告，无 12/03 新官方稿。Yahoo 09:47 ET「IBKR Sees 21% Y/Y Rise in November 2026 Client DARTs」是对已报 11 月指标的媒体复述，且时点在本窗之前，只记不抬。
- **INTC：** 本窗无新的 8-K/6-K。投资者新闻稿列表最新正式稿仍为 Nov 23 投资者会议预告、Nov 12 RadixArk、Oct 29 三季报等，无 12/03 新官方稿。newsroom.intel.com 403。周四 RTH 约 11:42 ET 报 **63.58（+5.09%）**，较第二档约 10:37 ET 的 62.225 继续走高，但**价量单独不够抬**；Trefis 等二手稿不是官网硬声明。
- **NOK：** 本窗无新的 8-K/6-K。新闻室路径本档 200，但可见正文抽取很薄，不能当作新稿依据。盘前已只记的 12/03 02:00 ET Threat Intelligence Report 本档换用路径 404，沿用已核文本，标续。无新官网硬声明。
- **SPCX / SpaceX：** 官方 IR PDF Last-Modified 仍为 **Wed, 25 Nov 2026 19:15:25 GMT**（HEAD 与 GET 一致，约 11:44 ET 再核），标续。IR 首页 200，详情/新闻列表软 404。Yahoo/Google 本窗可见「给孩子 SpaceX 股份」等媒体稿，是对已报 Trump Accounts / IR 节点的复述，只记不抬。无新官方 8-K 或硬声明。
- 期权只挂在标的下。本档快照无期权行。

---

### EDGAR

脚本窗口 **2026-12-03T10:37:00–12:00:00 ET**（受理时间转到 ET），读取 **67/67**，缺失 0、错误 0。命中 **12**：JPM 例行 **424B2×11**（定价补充 / 初步定价补充）、ETR **Form 144×1**（10:42 ET）。持仓 IBKR / INTC / NOK / SPCX **0** 条。这 12 条与第二档 7 条（JPM 424B2×6、NEM 144×1）的受理号均不重复，按本窗新见记录，**只记不抬**。例行 424B2 与 Form 144 不够抬。

---

### 行情（Yahoo 1 分钟 includePrePost，主采集约 11:42–11:43 ET）

对照为周三官方/Yahoo 收盘，现价为周四 RTH 1 分钟 last print，不是盘前 last，也不是第一档约 09:42 ET 或第二档约 10:37–10:38 ET 的价。

| 标的 | 周三收（对照） | 周四 RTH（约 11:42 ET，除非另注） | 涨跌 |
| --- | --- | --- | --- |
| IBKR | 76.61 | 77.41（高/低 78.08 / 75.515，成交 1,321,766） | +1.04% |
| INTC | 60.50 | 63.58（高/低 63.736 / 60.95，成交 41,188,417） | +5.09% |
| NOK | 7.98（Yahoo prev） | 8.315（高/低 8.388 / 8.08，成交 31,766,513） | +4.20% |
| SPCX | 139.87 | 139.774（高/低 140.75 / 137.93，成交 32,274,649） | −0.07% |
| ^DJI | 51257.32 | 51106.04（约 11:42 ET；高/低 51114.11 / 50736.04） | −0.30% |
| ^GSPC | 7401.26 | 7407.19（约 11:42 ET） | +0.08% |
| ^IXIC | 24689.012 | 24807.553（约 11:42 ET） | +0.48% |
| ^VIX | 18.38 | **18.73**（最后有效棒 **11:28 ET**） | +1.90% |
| ^TNX | 5.0759997 | **5.086%**（最后有效棒 **11:27 ET**） | +0.20% |
| YM=F | 51331 | 51134（最后棒 **11:33 ET**） | −0.37% |
| ES=F | 7414.75 | 7408.25（11:33 ET） | −0.09% |
| NQ=F | 27415 | 27675（11:33 ET） | +0.95% |
| CL=F | 86.99 | 85.51（11:33 ET） | −1.78% |
| BZ=F | 92.66 | 91.03（11:32 ET） | −1.76% |
| GC=F | 3679.5 | 3772.7（11:33 ET） | +2.53% |

第二档约 10:37–10:38 ET 对照见上文，不把第二档价写成同一时刻。期货/油金最后棒约 11:32–11:33 ET，TNX / VIX 最后有效棒约 11:27 / 11:28 ET，略早于持仓主采集，已在表中标明，不混用。AES 最后有效 1 分钟棒 **09:46 ET、15.04**，不写入上表当作 11:42 现价。价量、期货、VIX、油金单独不够抬。

---

### 判断与是否短推

- material_new_holding_event = **false**（本窗持仓无新的 8-K/6-K 或官网硬声明。EDGAR 持仓新申报 0。NOK 12/03 威胁情报稿已在盘前只记不抬，标续。IBKR 11 月指标与 12/8 预告标续。SpaceX IR PDF Last-Modified 未变，媒体「给孩子股份」是对已报节点的复述，只记不抬。INTC 无新官网硬声明；约 +5.09% 的价量单独不够抬。）
- major_macro = **false**（本窗首次核实 EIA 每周天然气仓储官方印发，按对 EIA WPSR 的既有口径只记不升格，不构成短推。第二档已 SHORT 的 ISM 服务业 PMI 55.8%、第一档已 SHORT 的初请 USDL 26-1749-NAT 文号与数字未变，标续、不再短推。ADP、GDPNow 3.1%、ISM 制造业 55.4%、白宫许可改革未签署、EIA WPSR 11/27 周数字未变，均标续。财政部 Bessent 通话纪要只记不抬。BLS 非农日程仍 12/04 08:30 ET，未到点。不是联储利率决议。价量、二手媒体不够抬。）
- should_push_user = **false**（无持仓新硬事件且无重大宏观 → **SILENT**，不短推，不发「无变化」填充）
- wake_parent = **false**

---

### 数据源与方法备注

- 触发 2026-12-03T16:41:34.957Z ≈ 11:41:34 ET / 00:41:34 HKT，较 :34 约晚 7 分 35 秒，late_seconds=455，**lateMinutes=0，OBS-036 勿改 cron**。
- Finnhub：本档无密钥文件，未跑 company-news / general / quote，不伪造计数。
- EDGAR 抽查（data.sec.gov，10:37–12:00 ET 12/03，受理时间转到 ET）：持仓 IBKR/INTC/NOK/SPCX **0** 条新申报。命中 12 条（JPM 424B2×11、ETR 144×1），读取 67/67，缺失 0、错误 0。
- 官方抓取主脚本合计 200×105、404×48、403×9、500×3、503×1、302×1、400×1。另核 GDPNow 资产头 200，SpaceX PDF 头 200，劳工部初请 PDF 200，EIA NGS 官方页 200，WPSR overview.pdf 200。SpaceX 官方 PDF Last-Modified 未变；GDPNow Last-Modified、白宫许可改革 dateModified、初请文号与数字、ISM 服务业 PMI 55.8% 稿未变。Exa 未用。
- 个股与指数 1 分钟已见 12/03 开盘后成交（持仓与现金指数约 11:42 ET），不是 IB Gateway 估值；持仓股数为 10/10 快照。周三收盘、盘前 1 分钟、第一档约 09:42 ET 与第二档约 10:37 ET 价仅作对照。Yahoo 78/78。期货/VIX/国债最后棒时点已在正文标明。AES 最后有效棒 09:46 ET，不把该价写成 11:42 现价。
- 初请 USDL 26-1749-NAT、ISM 服务业 55.8%、ADP、GDPNow 3.1%、ISM 制造业 55.4%、PCE/GDP、FCC / SpaceX IR、IBKR 11 月指标与 12/8 预告、NOK 已报稿、EIA WPSR 既有 11/27 周、白宫许可改革未签署 → 本档标续或维持只记，勿再抬。EIA NGS 本档首次记录，只记不升格。
- 只读，不下单，不写买卖建议。

---

生成：2026-12-04 约 00:50 HKT · #134 盘中新闻第三档（定时·部分降级·三台离线·持仓快照·关注暂不可用·选股本地副本未现场复核·无 Finnhub·EDGAR 67/67·12/03 周四常规完整交易日·EIA 天然气仓储官方印发只记不升格·SILENT） · 只读

---

# 盘中新闻（持仓+选股+关注）· 2026-12-03 周四第二档（常规完整交易日）

> 降级说明：ListMachines 约 **23:37 HKT 2026-12-03** 再查：Mac mini（machineId 072d4fa3-…）**离线**，MacBook（machineId 6720f21c-…）**离线**，iPhone Duo（machineId 5b285246-…）**离线**。**不要硬连**。未 SSH、未硬连、未重建 /tmp/asst_get.py。合天引擎 Gateway 与 HMAC 助手脚本本档均未能现场读取。持仓股数沿用 **2026-10-10 05:07 HKT** 快照（IBKR 3.5761 / INTC 401 / NOK 11010 / SPCX 1，STK；无期权行）；**不能把读不到的实盘持仓当成已清仓**；快照后若有成交，股数可能不准。选股 64 只为本地副本（generated_at 2026-10-04T21:09:08+08:00，sha256 `dad4b148699bfd8cf231ba7a05257e34f2fe761fb0edb6b197fbc082f4860a40`，data_as_of 2026-10-02），**本档未现场复核**。Mac mini 35 只名单**不用**。关注列表 **暂不可用**；不以 11/25 05:20 HKT 缓存（watch=NOK）当作本档已读，亦不计入新票。股票池去重 **67**（4 持仓 + 64 选股 − 重叠 SPCX）。Finnhub：**本档无密钥文件**（`/tmp/finnhub_key.txt` 不存在；三台离线，未从钥匙串恢复），**未跑** company-news / general / quote，不伪造计数。Yahoo 1 分钟 includePrePost（BRK.B 按 `BRK-B`）符号 **78/78**，且 78 只均有至少一根周四 RTH 1 分钟棒。本档已开盘，持仓与主要指数均有 **周四 RTH 1 分钟成交**（主采集持仓最后棒约 **10:37 ET**，现金指数约 **10:38 ET**），**不能把周三收盘、周四盘前 1 分钟、或第一档约 09:42 ET 的价写成现价**。**AES** 有周四 RTH 1 分钟棒，但最后有效棒停在 **09:46 ET、15.04（chg 0.00%）**，主采集至约 10:38 ET 未见更晚的 1 分钟棒，**不能把 15.04 写成约 10:37 ET 的现价**。Yahoo TNX / VIX 本档已有开盘后 1 分钟棒，最后有效棒约 **10:23 ET**。期货/原油/黄金主采集最后棒约 **10:27–10:28 ET**。EDGAR **67/67**，命中 7（JPM 例行 424B2×6、NEM Form 144×1），持仓 0；与第一档 12 条 JPM 424B2 受理号均不重复，按本窗新见记录，只记不抬。官方页主脚本合计 **200×106、404×50、403×7、500×3、503×1、400×1（共 168）**；另核 GDPNow 幻灯片/模型表头 200、SpaceX 官方 PDF 头 200，并另取 ISM 经 PR Newswire 的 11 月服务业 PMI 官方稿 HTTP 200。SpaceX 官方 PDF Last-Modified 仍为 **2026-11-25 19:15:25 GMT**。ismworld.org 服务业十二月路径本档 HTTP 200，但落地为登录/验证码页（约 922 字节），**不以该站会员全文代替已核到的官方新闻稿**。newsroom.intel.com 403；Nokia 新闻室/列表路径 404。MBA.org 本档 403。EIA `ir.eia.gov/wpsr/wpsrsummary.pdf` 本档 403。劳工部初请官方 PDF 本档再取 HTTP 200，文号与数字相对第一档未变，标续、不再短推。本窗首次核实 ISM 11 月服务业 PMI 官方新印发（第一档窗口结束于 10:00 ET 印发点之前，当时明确未预记），故 **SHORT**。

模式：**盘中新闻**（定时约 22–23 与 0–3 点 :34 HKT 第二档；timing exact / lateMinutes 0）· 运行时刻 2026-12-03 23:37–23:41 HKT / 10:37–10:41 ET
触发：2026-12-03T15:34:40.338Z ≈ 10:34:40 ET / 23:34:40 HKT，较 :34 约晚 **40 秒**（late_seconds=40），仍属盘中第二档（约 23–00 点 :34 HKT），**OBS-036 / SUG-021 勿改 cron**。
窗口：12/03 约 **09:42/09:44 ET → 约 10:37/10:41 ET**（第一档行情主采集约 09:42 ET，官网主脚本约 09:43:52 ET，行情复核约 09:44 ET；本档触发 10:34:40 ET；行情主采集约 10:37–10:38 ET / 23:37–23:38 HKT，GDPNow/SpaceX 头约 10:37:50 ET，EDGAR 约 10:38:43 ET，ISM 官方新闻稿另取约 10:39:05 ET，官方主脚本收工约 10:39:27 ET / 23:39:27 HKT，补抓约 10:40:51 ET；EDGAR 脚本窗口 09:42–11:00 ET。第一档已 SHORT 的初请、以及已记/已 SHORT 事项标续，不重抬）。12/03 为**完整常规交易日**，09:30 ET 已开市，16:00 ET 尚未收盘。

行情口径：**2026-12-03 周四为常规完整交易日，不是休市，也不是提前收盘日**。官方日历再核：[NYSE hours-calendars](https://www.nyse.com/markets/hours-calendars) 确认感恩节 **Thursday, November 26, 2026** 休市，**Friday, November 27, 2026** 与下一档提前收盘 **Thursday, December 24, 2026** 均为 **1:00 p.m. ET**，圣诞节 **Friday, December 25** 休市（NYSE 表亦写 Christmas Day observed / Monday, December 25 的其他年份口径；2026 年圣诞节本身为周五）。[Nasdaq holiday schedule](https://www.nasdaq.com/market-activity/stock-market-holiday-schedule) 同口径：12/24 Early Close 1:00 p.m.、12/25 Closed。对照周三 2026-12-02 常规收盘（**不是今日盘中现价**）：IBKR **76.61**、INTC **60.50**、NOK Yahoo prev **7.98**、SPCX **139.87**。第一档约 09:42 ET 对照（**不是本档现价**）：IBKR **76.709（+0.13%）**、INTC **61.57（+1.77%）**、NOK **8.12（+1.82%）**、SPCX **139.58（−0.21%）**。本档持仓与主要指数现价用周四开盘后 1 分钟棒（约 **10:37–10:38 ET**）。

---

### 股票池

| 来源 | 数量 | 说明 |
| --- | --- | --- |
| 持仓 | 4 | IBKR / INTC / NOK / SPCX，10/10 快照，STK，无期权行；本档未现场读取 |
| 选股 | 64 | 本地副本，generated_at 2026-10-04T21:09:08+08:00，**本档未现场复核** |
| 关注 | 0（暂不可用） | 三台离线；不以 11/25 缓存当作本档已读 |
| 去重合计 | **67** | 4 + 64 − 重叠 SPCX |

---

### 宏观

1. **新印发 · ISM 11 月服务业 PMI（官方已核，本档短推）：** 本窗覆盖典型 **10:00 ET** 印发点（12/03 周四为 12 月第三个工作日）。第一档窗口约结束于 09:42/09:44 ET，当时明确**不得预记**尚未印发的服务业 PMI。本档核到 ISM 经其官方发布渠道 [PR Newswire](https://www.prnewswire.com/news/institute-for-supply-management/) 发布的新闻稿：[Services PMI® at 55.8%; November 2026 ISM® Services PMI® Report](https://www.prnewswire.com/news-releases/services-pmi-at-55-8-november-2026-ism-services-pmi-report-302955892.html)，HTTP **200**；JSON-LD `datePublished` **2026-12-03T15:00:00Z**（即 **10:00:00 ET**），`dateModified` **2026-12-03T15:01:28Z**；响应头 Last-Modified **Thu, 03 Dec 2026 15:03:04 GMT**。电头：TEMPE, Ariz., Dec. 3, 2026 /PRNewswire/。由 Steve Miller, CPSM, CSCP, Chair of the ISM® Services Business Survey Committee 印发。正文关键数字（均为官方稿原文口径）：**Services PMI® 55.8%**，较 10 月 **54.5%** 升 **1.3** 个百分点，连续第 **29** 个月位于扩张区间，亦高于 12 个月均值 54.5%；商务活动/Business Activity **59.4%**（10 月 53.8%，+5.6）；新订单 **61.9%**（10 月 55.9%，+6.0）；就业 **48.9%**（10 月 51.4%，−2.5，三个月来首次回到收缩）；供应商交货 **52.9%**（10 月 56.7%，−3.8，连续第 24 个月高于 50，表示交货变慢）；价格指数 **68.5%**（10 月 73.0%，−4.5）；库存 **58.9%**（10 月 55.4%，+3.5）；库存情绪 **53.8%**（10 月 52.1%，+1.7）；积压订单 **50.5%**（10 月 58.0%，−7.5）；新出口订单 **56.1%**（10 月 55.2%，+0.9）；进口 **51.1%**（10 月 54.2%，−3.1）。15 个行业报增长、3 个报收缩。Miller 称 11 月 Services PMI® 对应年化实际 GDP 约 **2.4** 个百分点的增幅。ismworld.org 服务业十二月路径（`…/ism-report-on-business/services/december/`，以及重定向后的 `ism-pmi-reports/services/december/`）本档 HTTP 200，但落地为登录/验证码页，**未取到该站会员全文**；服务业目录/十一月页/媒体室 404，日历页 400。不以二手媒体代替官网：辅助 RSS / Yahoo/Google 新闻本窗未单独作为依据。按规则，本档**首次官方核实** ISM 服务业官方 PMI 印发，判 **major_macro=true**，短推。不是联储利率决议，也不是 12/04 非农，也不是今早已 SHORT 的初请失业金。
2. **续 · 每周初请失业金：** 同一官方 PDF [https://www.dol.gov/ui/data.pdf](https://www.dol.gov/ui/data.pdf) 本档再取 HTTP **200**（约 10:39 ET），文号仍为 **USDL 26-1749-NAT**，禁令至 2026-12-03 08:30 ET；季调初请仍为截至 11 月 28 日当周 **181,000**，续请仍为截至 11 月 21 日当周 **1,730,000**，投保失业率仍 **1.1%**，四周均值仍 **194,000**。相对第一档已核实文本，未见新的修正或再发布。已在第一档 SHORT，本档标续，**不再短推**。对本 PDF 另做 HEAD 得 403，不以该次 HEAD 否定已取到的 200 文本。
3. **续 · ADP 11 月全国就业报告：** 官网稿 [ITEMDATE 仍为 2026-12-02 08:15:00 EST](https://mediacenter.adp.com/2026-12-02-ADP-National-Employment-Report-Private-Sector-Employment-Increased-by-76,000-Jobs-in-November)，私营部门就业 +76,000，10 月下修至 67,000。已 SHORT，本档标续，不再短推。不是 BLS 非农。
4. **续 · Atlanta Fed GDPNow：** 专页仍为 **3.1%**，Fourth-Quarter GDPNow Estimate for 2026:Q4，**Updated: December 01, 2026**，**Next update: December 08, 2026**。幻灯片 HEAD Last-Modified 仍为 **Tue, 01 Dec 2026 15:55:09 GMT**，模型表仍为 **Tue, 01 Dec 2026 16:13:58 GMT**（约 10:37:50 ET 再核）。已 SHORT，标续。
5. **续 · ISM / 标普全球制造业 PMI：** ISM 11 月制造业 PMI **55.4%** 官方稿 Last-Modified 仍为 **Tue, 01 Dec 2026 15:01:24 GMT**（[PR Newswire 302952974](https://www.prnewswire.com/news-releases/manufacturing-pmi-at-55-4-november-2026-ism-manufacturing-pmi-report-302952974.html)），已 SHORT，本窗无新稿，标续。
6. **未到点 · BLS 11 月非农 Employment Situation：** 官方日历仍为 **December 4, 2026 08:30 AM**。现行页仍是 **THE EMPLOYMENT SITUATION — OCTOBER 2026**，文号 **USDL-26-1632**（禁令至 2026-11-06 08:30 ET）。档案页 `empsit_12042026.htm` 本档 404。**未到点，不得预记已印发**。
7. **续 / 只记 · EIA 每周石油库存：** 通常在周三 10:30 ET 印发。本档官方每周页可见周次下拉含 **December 2, 2026**，未见可核到的周四新印发点；`ir.eia.gov/wpsr/wpsrsummary.pdf` 本档 403。不把周四误当成新印发点，标续。
8. **只记 · 联储：** 不是利率决议日。FOMC 日程仍为 **December 8–9**（12/9 14:00 ET 声明 / 14:30 ET 记者会）。本窗 Fed 新闻稿 RSS、货币政策 RSS、讲话/证词 RSS **未见 12/03 新条目**（最新新闻稿仍为 12/01 other20261201a FedNow 中介规则；Bowman 证词页为 12/01）。例行讲话即使有也不自动升格。
9. **续 · 白宫许可改革：** 专页标题仍为送达总统案头，**不是已签署成法**。`article:published_time` 仍为 **2026-12-02T04:28:28+00:00**，`article:modified_time` 仍为 **2026-12-02T19:04:42+00:00**。白宫新闻/简报列表本档仍把该条列为送达案头。标续，不升格。

---

### 公司 / 持仓

- **IBKR：** IR 主页本档 200，可见 12/01 月度指标与 12/8 高盛会议预告，已报，标续。本窗无新的 8-K。董事 Lori A Conkling 10b5-1 买 25 股的 Form 4 已在收盘后区间只记不抬，本窗未见新的 8-K/官网硬声明。
- **INTC：** newsroom.intel.com 本档 403。无本窗新的 8-K 或可引用官网硬声明。价量单独不够抬。
- **NOK：** 新闻室/releases 列表路径 404。新闻侧栏可见 **03 Dec 2026**「Nokia study finds AI agents now instigating network attacks as threats broaden」（[新闻稿](https://www.nokia.com/newsroom/nokia-study-finds-ai-agents-now-instigating-network-attacks-as-threats-broaden/)），与盘前已记、只记不抬的 12/03 02:00 ET Threat Intelligence Report 为同一类研究发布，标续，不抬。已报 Utility Connect / 2027 财务日历等官网稿标续。本窗无新的 6-K/8-K 或并购、指引重大修正、监管处罚、停牌类硬声明。
- **SPCX / SpaceX：** 官方 IR PDF Last-Modified 仍为 **Wed, 25 Nov 2026 19:15:25 GMT**（HEAD 与 GET 一致，约 10:37:50 ET 再核），标续。`spacex.com/updates` 本档 200，可见正文几乎为空；IR 首页 200，详情/新闻列表软 404。无新官方 8-K 或硬声明。
- 期权只挂在标的下。本档快照无期权行。

---

### EDGAR

脚本窗口 **2026-12-03T09:42:00–11:00:00 ET**（受理时间转到 ET），读取 **67/67**，缺失 0、错误 0。命中 **7**：JPM 例行 **424B2×6**（定价补充 / 初步定价补充）、NEM **Form 144×1**。持仓 IBKR / INTC / NOK / SPCX **0** 条。这 7 条与第一档 12 条 JPM 424B2 的受理号均不重复，按本窗新见记录，**只记不抬**。第一档 until 为 10:00/10:10 ET，但其实际采集约 09:43:50 ET；即使时间窗有交叠，也不把第一档已写条目重抬。例行 424B2 与小额 Form 144 不够抬。

---

### 行情（Yahoo 1 分钟 includePrePost，主采集约 10:37–10:38 ET）

对照为周三官方/Yahoo 收盘，现价为周四 RTH 1 分钟 last print，不是盘前 last，也不是第一档约 09:42 ET 的价。

| 标的 | 周三收（对照） | 周四 RTH（约 10:37–10:38 ET，除非另注） | 涨跌 |
| --- | --- | --- | --- |
| IBKR | 76.61 | 77.07（高/低 77.42 / 75.515，成交 819,720） | +0.60% |
| INTC | 60.50 | 62.225（高/低 62.99 / 60.95，成交 26,434,569） | +2.85% |
| NOK | 7.98（Yahoo prev） | 8.28（高/低 8.34 / 8.08，成交 16,095,810） | +3.76% |
| SPCX | 139.87 | 139.435（高/低 140.70 / 137.93，成交 22,051,937） | −0.31% |
| ^DJI | 51257.32 | 50952.83（约 10:38 ET；高/低 51052.04 / 50736.04） | −0.59% |
| ^GSPC | 7401.26 | 7367.12（约 10:38 ET） | −0.46% |
| ^IXIC | 24689.012 | 24627.979（约 10:38 ET） | −0.25% |
| ^VIX | 18.38 | **19.58**（最后有效棒 **10:23 ET**） | +6.53% |
| ^TNX | 5.0759997 | **5.06%**（最后有效棒 **10:23 ET**） | −0.32% |
| YM=F | 51331 | 51045（最后棒 **10:28 ET**） | −0.56% |
| ES=F | 7414.75 | 7383.75（10:28 ET） | −0.42% |
| NQ=F | 27415 | 27508.75（10:28 ET） | +0.34% |
| CL=F | 86.99 | 84.95（10:28 ET） | −2.35% |
| BZ=F | 92.66 | 90.63（10:27 ET） | −2.19% |
| GC=F | 3679.5 | 3785.5（10:28 ET） | +2.88% |

盘前对照（不是现价）：IBKR 09:27 ET 75.60，INTC / SPCX 09:29 ET 分别为 60.98 / 138.43，NOK 09:14 ET 8.05。第一档约 09:42 ET 对照见上文，不把第一档价写成同一时刻。期货/油金最后棒约 10:27–10:28 ET，略早于持仓主采集，已在表中标明，不混用。AES 最后有效 1 分钟棒 **09:46 ET、15.04**，不写入上表当作 10:37 现价。价量、期货、VIX、油金单独不够抬。

---

### 判断与是否短推

- `material_new_holding_event` = **false**（本窗持仓无新的 8-K/6-K 或官网硬声明。EDGAR 持仓新申报 0。NOK 12/03 威胁情报/AI agents 研究稿已在盘前只记不抬，标续。IBKR Form 4 / 11 月指标 / 12/8 预告标续。SpaceX IR PDF Last-Modified 未变，标续。INTC 无新官网硬声明。价量单独不够抬。）
- `major_macro` = **true**（ISM 11 月服务业 PMI 官方新印发，Services PMI 55.8%，官方稿 10:00 ET，本档首次核实。第一档明确未预记 10:00 印发点。今早已 SHORT 的劳工部初请失业金文号与数字未变，标续、不再短推。ADP、GDPNow 3.1%、ISM 制造业 55.4%、白宫许可改革未签署等均标续。BLS 非农日程仍 12/04 08:30 ET，未到点。不是联储利率决议。价量、二手媒体不够抬。）
- `should_push_user` = **true**（因 major_macro → **SHORT**）
- `wake_parent` = **true**
- 短推正文：

峰哥，ISM 11 月服务业 PMI 官方已印发：Services PMI 55.8%（10 月 54.5%，升 1.3 个百分点，连续第 29 个月扩张）。商务活动 59.4%，新订单 61.9%，就业 48.9%（三个月来首次回到收缩），供应商交货 52.9%，价格指数 68.5%。官方稿 2026-12-03 10:00 ET，ISM 经 PR Newswire 发布：https://www.prnewswire.com/news-releases/services-pmi-at-55-8-november-2026-ism-services-pmi-report-302955892.html
持仓四只本窗没有新的 8-K/6-K 或官网硬声明。今早已短推的劳工部初请失业金数字未变，标续。不是联储利率决议，也不是明天的非农。
完整报告：https://github.com/Albertsun6/ibkrAI/blob/claude/reports/reports/2026-12-03/intraday-news.md

---

### 数据源与方法备注

- 触发 2026-12-03T15:34:40.338Z ≈ 10:34:40 ET / 23:34:40 HKT，较 :34 约晚 40 秒，late_seconds=40，**lateMinutes=0，OBS-036 勿改 cron**。
- Finnhub：本档无密钥文件，未跑 company-news / general / quote，不伪造计数。
- EDGAR 抽查（data.sec.gov，09:42–11:00 ET 12/03，受理时间转到 ET）：持仓 IBKR/INTC/NOK/SPCX **0** 条新申报。命中 7 条（JPM 424B2×6、NEM 144×1），读取 67/67，缺失 0、错误 0。
- 官方抓取主脚本合计 200×106、404×50、403×7、500×3、503×1、400×1。另核 GDPNow 资产头 200，SpaceX PDF 头 200，劳工部初请 PDF 200，ISM 服务业官方新闻稿（PR Newswire 302955892）200。ismworld.org 十二月服务业路径 200 但为登录/验证码页。SpaceX 官方 PDF Last-Modified 未变；GDPNow Last-Modified、ADP ITEMDATE、白宫许可改革 dateModified、初请文号与数字未变。Exa 未用。
- 个股与指数 1 分钟已见 12/03 开盘后成交（持仓约 10:37 ET，现金指数约 10:38 ET），不是 IB Gateway 估值；持仓股数为 10/10 快照。周三收盘、盘前 1 分钟与第一档约 09:42 ET 价仅作对照。Yahoo 78/78。期货/VIX/国债最后棒时点已在正文标明。AES 最后有效棒 09:46 ET，不把该价写成 10:37 现价。
- 初请 USDL 26-1749-NAT、ADP、GDPNow 3.1%、ISM 制造业 55.4%、PCE/GDP、FCC / SpaceX IR、IBKR 11 月指标与 12/8 预告、NOK 已报稿、EIA 既有周报、白宫许可改革未签署 → 本档标续或维持只记，勿再抬。
- 只读，不下单，不写买卖建议。

---

生成：2026-12-03 约 23:42 HKT · #134 盘中新闻第二档（定时·部分降级·三台离线·持仓快照·关注暂不可用·选股本地副本未现场复核·无 Finnhub·EDGAR 67/67·12/03 周四常规完整交易日·ISM 服务业 PMI 官方新印发·SHORT） · 只读

---

# 盘中新闻（持仓+选股+关注）· 2026-12-03 周四第一档（常规完整交易日）

> 降级说明：ListMachines 约 **22:41 HKT 2026-12-03** 再查：Mac mini（machineId 072d4fa3-…）**离线**，MacBook（machineId 6720f21c-…）**离线**，iPhone Duo（machineId 5b285246-…）**离线**。**不要硬连**。未 SSH、未硬连、未重建 /tmp/asst_get.py。合天引擎 Gateway 与 HMAC 助手脚本本档均未能现场读取。持仓股数沿用 **2026-10-10 05:07 HKT** 快照（IBKR 3.5761 / INTC 401 / NOK 11010 / SPCX 1，STK；无期权行）；**不能把读不到的实盘持仓当成已清仓**；快照后若有成交，股数可能不准。选股 64 只为本地副本（generated_at 2026-10-04T21:09:08+08:00，sha256 `dad4b148699bfd8cf231ba7a05257e34f2fe761fb0edb6b197fbc082f4860a40`，data_as_of 2026-10-02），**本档未现场复核**。Mac mini 35 只名单（sha256 `76bec485…`）**不用**。关注列表 **暂不可用**；不以 11/25 05:20 HKT 缓存（watch=NOK）当作本档已读，亦不计入新票。股票池去重 **67**（4 持仓 + 64 选股 − 重叠 SPCX）。Finnhub：**本档无密钥文件**（`/tmp/finnhub_key.txt` 不存在；三台离线，未从钥匙串恢复），**未跑** company-news / general / quote，不伪造计数。Yahoo 1 分钟 includePrePost（BRK.B 按 `BRK-B`）符号 **78/78**。本档已开盘，持仓与主要指数均有 **周四 RTH 1 分钟成交**（主采集最后棒约 **09:42 ET**），**不能把周三收盘、周三盘后 last 或周四盘前 1 分钟价写成现价**。67 只中 66 只有周四 RTH 1 分钟棒；**AES 无周四 1 分钟棒**（亦无盘前棒），`regularMarketTime` 虽标 09:32 ET、价仍为 15.04、成交量 1，**不能把 12/01 收盘或这个无完整棒的时间戳当成今日盘中现价**。Yahoo TNX 主采集最后有效棒 **09:27 ET**、VIX **09:25 ET**，09:44 ET 再核仍无开盘后 1 分钟棒，不编造更晚的价。期货/原油/黄金主采集最后棒约 **09:32 ET**（再核约 09:34 ET）。IBKR 的 Yahoo `regularMarketDayHigh` 76.49 低于本档 last print 76.709，**以 last print 为准并注明**。EDGAR **67/67**，命中 12（全部为 JPM 例行 424B2），持仓 0。官方页主脚本合计 **200×105、404×49、403×8、500×3、503×1、400×1（共 167）**；另核 GDPNow 幻灯片/模型表头 200、SpaceX 官方 PDF 头 200、诺基亚威胁情报新闻稿 200。SpaceX 官方 PDF Last-Modified 仍为 **2026-11-25 19:15:25 GMT**；`spacex.com/updates` 本档 200 但可见正文几乎为空；IR 详情/列表软 404。newsroom.intel.com 403；intel.com 新闻稿列表 200 且哈希与盘前档相同，最新可见仍为 11/23。Nokia 新闻室/列表路径 404，已报官网稿与威胁情报新闻稿 200。IBKR IR 主页 200（可见 12/01 月度指标），press 页 404 / Access Denied。MBA.org 本档 403。ISM 服务业官网页 404 / Bad Request / 空壳，不以媒体猜测当成已印发。EIA `ir.eia.gov/wpsr/wpsrsummary.pdf` 本档后段 403（落盘为 HTML 而非 PDF）；每周页日期栏由脚本填充，未见新的一周数据印发点。本窗首次核实劳工部每周初请失业金官方新印发（盘前档未核到），故 **SHORT**。

模式：**盘中新闻**（定时约 22–23 与 0–3 点 :34 HKT 第一档；timing exact / lateMinutes 0）· 运行时刻 2026-12-03 22:41–22:45 HKT / 09:41–09:45 ET
触发：2026-12-03T14:38:59.309Z ≈ 09:38:59 ET / 22:38:59 HKT，较 :34 约晚 **4 分 59 秒**（late_seconds=299），仍属盘中第一档（约 22–23 点 :34 HKT），**OBS-036 / SUG-021 勿改 cron**。
窗口：12/03 约 **08:35/08:50 ET → 约 09:42/09:44 ET**（盘前档窗口止于约 08:35/脚本截止 08:50 ET；本档触发 09:38:59 ET；行情主采集约 09:42 ET / 22:42:43 HKT，官方主脚本收工约 09:43:52 ET / 22:43:52 HKT，EDGAR 约 09:43:50 ET / 22:43:50 HKT，GDPNow/SpaceX 头约 09:42:25 ET，再核行情约 09:44 ET；EDGAR/RSS 脚本截止 10:00/10:10 ET；已报事项标续，不重抬）。12/03 为**完整常规交易日**，09:30 ET 已开市，16:00 ET 尚未收盘。

行情口径：**2026-12-03 周四为常规完整交易日，不是休市，也不是提前收盘日**。官方日历再核：[NYSE hours-calendars](https://www.nyse.com/markets/hours-calendars) 页面哈希与 12/03 盘前档相同；[Nasdaq holiday schedule](https://www.nasdaq.com/market-activity/stock-market-holiday-schedule) 表中 Thanksgiving **11/26** Closed、**11/27** Early Close 1:00 p.m.、**12/24** Early Close 1:00 p.m.、**12/25** Closed。NYSE 脚注同样写明 11/27、12/24 提前收盘 1:00 p.m. ET。对照周三 2026-12-02 常规收盘（与区间档/盘前档一致，**不是今日盘中现价**）：IBKR **76.61**、INTC **60.50**、NOK Yahoo prev **7.975** / 区间档 **7.98**、SPCX **139.87**。本档持仓与主要指数现价用周四开盘后 1 分钟棒（约 09:42 ET）。

---

### 股票池

| 来源 | 数量 | 说明 |
| --- | --- | --- |
| 持仓 | 4 | IBKR / INTC / NOK / SPCX，10/10 快照，STK，无期权行；本档未现场读取 |
| 选股 | 64 | 本地副本，generated_at 2026-10-04T21:09:08+08:00，**本档未现场复核** |
| 关注 | 0（暂不可用） | 三台离线；不以 11/25 缓存当作本档已读 |
| 去重合计 | **67** | 4 + 64 − 重叠 SPCX |

---

### 宏观

1. **新印发 · 每周初请失业金（官方已核，盘前未报，本档短推）**：劳工部就业与培训管理局《Unemployment Insurance Weekly Claims》，禁令至 **2026 年 12 月 3 日星期四 8:30 A.M. (Eastern)**，文号 **USDL 26-1749-NAT**（[官方 PDF](https://www.dol.gov/ui/data.pdf)，本档 GET HTTP 200、9 页；[ETA 新闻稿列表](https://www.dol.gov/newsroom/releases/eta) 可见 December 3, 2026 同题条目，HTTP 200）。经季节调整：截至 **11 月 28 日**当周，初请失业金预估 **181,000**，较上周修正后水平减少 **10,000**；上周由原报 **189,000** 上修 **2,000** 至 **191,000**。四周移动平均 **194,000**，较上周修正后平均下降 **2,500**（上周平均由 196,000 上修 500 至 196,500）。截至 **11 月 21 日**当周，季调投保失业率 **1.1%**，与上周未修正水平持平；季调投保失业人数（续请）**1,730,000**，较上周修正后的 **1,686,000** 增加 **44,000**（上周由 1,697,000 下修 11,000）。未季调初请截至 11 月 28 日当周为 182,427。PDF 文件修改时间（本机 pdfinfo 转为 CST 后）为 2026-12-03 03:45:20 CST，合 2026-12-02 14:45:20 ET，属禁令前预置，印发钟点仍以文内 08:30 ET 为准。`oui.doleta.gov/unemploy/claims.asp` 本档 200，但静态页是数据入口，未见 181,000 / November 28；`dol.gov/ui/data.asp` 503，每周说明页与 wkclaims 路径 404。本档稍后对同一 PDF 再做 HEAD 曾得 403，不以该次 HEAD 否定已取到的 200 文本。08:30 ET 打印点技术上落在盘前窗，但 [12/03 盘前报告](https://github.com/Albertsun6/ibkrAI/blob/claude/reports/reports/2026-12-03/premarket-news.md)（提交 820752a）未把这份官网稿作为已 SHORT 的新官方宏观，盘前官方抓取也未取 `dol.gov/ui/data.pdf`。按规则，本档补记，并因「每周初请失业金官方新印发」判 **major_macro=true**，短推。不是联储利率决议，也不是 12/04 非农。
2. **续 · ADP 11 月全国就业报告：** 官网稿 [ITEMDATE 仍为 2026-12-02 08:15:00 EST](https://mediacenter.adp.com/2026-12-02-ADP-National-Employment-Report-Private-Sector-Employment-Increased-by-76,000-Jobs-in-November)，私营部门就业 +76,000，10 月下修至 67,000。已在 12/02 盘前 SHORT，本档标续，不再短推。不是 BLS 非农。
3. **续 · Atlanta Fed GDPNow：** 专页仍为 **3.1%**，Fourth-Quarter GDPNow Estimate for 2026:Q4，**Updated: December 01, 2026**，**Next update: December 08, 2026**。幻灯片 HEAD Last-Modified 仍为 **2026-12-01 15:55:09 GMT**，模型表仍为 **2026-12-01 16:13:58 GMT**（约 09:42:25 ET 再核）。已 SHORT，标续。
4. **续 / 只记 · ISM 与标普全球制造业 PMI；服务业未见官网新稿：** ISM 11 月制造业 PMI 55.4% 与标普全球美国制造业 PMI 53.8 已 SHORT，标续。ISM 服务业目录/十一月页/媒体室本档 404 或空壳，日历页 400（Bad Request），十二月路径为找不到页面；标普全球 PMI 发布日历本档可见加拿大、巴西、英国等 12/03 条目，**未见 12/03 美国服务业 PMI 已印发条目**（历史美国服务业条目仍停在 November 04, 14:45 UTC）。服务业 PMI 常见于当月第三个工作日 10:00 ET，本档窗口约结束于 09:42–09:44 ET，**不得把尚未印发的 10:00 稿预记为已出**。
5. **续 / 只记 · 劳工统计局就业形势与 12/04 非农日程：** 现行 [Employment Situation](https://www.bls.gov/news.release/empsit.htm) 与摘要页仍是 **十月**报告（USDL-26-1632，非农 +165,000，页面仍标 2026 M10 Results）。日程页写明十一月就业形势为 **Dec. 04, 2026 08:30 AM**；十二月日程同样把 Employment Situation November 2026 放在 12/04 08:30 AM。档案路径 `empsit_12042026.htm` 本档仍 **404**。**未到点，不能写成已公布。**
6. **续 / 只记 · 劳工统计局县区工资与都会区就业：** [县区就业与工资](https://www.bls.gov/news.release/cewqtr.htm) 仍为 USDL-26-1745，[都会区就业与失业](https://www.bls.gov/news.release/metro.htm) 仍为 USDL-26-1746，哈希与盘前档相同。印发时点为 12/02 10:00 ET，已在区间档只记，本档标续。不是非农。
7. **续 / 只记 · 十月 PCE / 三季度 GDP 第二次估计、EIA、FCC、白宫许可改革：** BEA 十月 PCE 与三季度 GDP 第二次估计专页哈希未变。EIA 每周石油库存此前已核 week ending 11/27 的官方概述，本档 `wpsrsummary.pdf` 后段 403，每周页日期栏脚本填充，未见新一周印发；今日不是常规周三 10:30 ET 印发点，不抬。FCC 头条仍可见 12/02 例行公告；DA-26-1273 已报节点标续。白宫许可改革页哈希与盘前档相同，datePublished 仍为 2026-12-02T04:28:28+00:00（12/01 23:28 ET 送达案头），dateModified 仍为 2026-12-02T19:04:42+00:00（14:04 ET），未签署，标续。
8. **Fed：** 本窗理事会 press_all / monetary / speeches RSS **0** 条。12/03 货币政策 / other / enforcement / bcreg 路径探测均为 404。12 月日历可见 **12/08–12/09** FOMC 与 12/09 新闻发布会预告；Bowman 副主席作证日历日期为 **12/01**，不是今日新印发。**不是本档利率决议日**，亦无新的已核决议或证词印发。
9. **记录、不作为重大宏观 · 联邦公报 12/03：** documents API `publication_date=2026-12-03` **count=118**（可见总统文件续延紧急状态、301 条款拟议行动征求意见等）；PI `available_on=2026-12-03` **count=113**；带 `[is]` 的 PI 路径本档 **500**。不是非农、CPI、FOMC 决议或本条初请失业金之外的新宏观打印点，只记不另抬。12/02 documents count=68、PI count=122，只作对照。
10. **交易日历（官方再核，写入口径而非短推）：** 今日（12/03 周四）与昨日（12/02 周三）、明日（12/04 周五）均为常规完整交易日。表中仍可见 Thanksgiving **11/26** 休市、**11/27** 提前收盘 13:00 ET，以及 **12/24** 提前收盘、**12/25** 休市。Nasdaq Trader 日历页本档 500。是已知日历，**不够抬**。12/04 非农日程 08:30 ET **未到点**。

---

### 公司 / 持仓

- **IBKR：** 本窗无新 8-K。IR 主页 200，仍可见 December 1 月度指标；活动页仍可见 **December 8, 2026** 高盛金融服务会议预告。press 页 404，IR press 列表 Access Denied。董事 Form 4 已在区间档只记，不抬。11 月指标与 12/8 预告只记。周四 RTH 约 09:42 ET last print **76.709（+0.13%）**，相对周三收 76.61；Yahoo 日高 76.49 低于 last print，以 last print 为准。价量单独不够抬。
- **INTC：** 本窗无新 8-K。newsroom.intel.com 403；`intc.com` 新闻稿列表 200，哈希与盘前档相同，最新可见仍为 **11/23**。周四 RTH 约 09:42 ET **61.57（+1.77%）**，相对周三收 60.50。价量单独不够抬。
- **NOK：** 本窗无新 6-K。威胁情报报告新闻稿仍为 [Nokia study finds AI agents now instigating network attacks as threats broaden](https://www.nokia.com/newsroom/nokia-study-finds-ai-agents-now-instigating-network-attacks-as-threats-broaden/)（本档再取 HTTP 200；JSON-LD datePublished 仍为 **2026-12-03T08:00:00+01:00**，合 02:00 ET），盘前已只记，不是 8-K/6-K，本档标续不抬。新闻室/列表路径 404。已报 Utility Connect / 2027 财经日历 / Neysa / NVIDIA AI-RAN 等具名稿日期未显示新节点。周四 RTH 约 09:42 ET **8.12（+1.82%）**，相对 Yahoo 周三 prev 7.975。价量单独不够抬。
- **SPCX：** 本窗无新 8-K。官方 Trump Account PDF Last-Modified 仍为 **2026-11-25 19:15:25 GMT**。IR 列表/详情软 404；updates 页 200 但可见正文几乎为空。媒体侧 Yahoo/Google News 有 OpenAI–SpaceX 等转述，**官方未核，不加抬**。周四 RTH 约 09:42 ET **139.58（−0.21%）**，相对周三收 139.87。价量单独不够抬。
- **选股侧：** 本窗 EDGAR 未见新的 LITE 425 或 TSLA DEFA14A；先前已只记不抬。例行 JPM 424B2 只记。Yahoo/Google News 中的媒体稿不作官方硬声明。

---

### EDGAR

抽查 data.sec.gov submissions（User-Agent 沿用既有脚本；受理时间转到 ET；窗口 08:35–10:00 ET 12/03，实际取回约 09:43:50 ET）：读取 **67/67**，缺失 0、错误 0。命中 **12** 条，全部为 **JPM 424B2**（约 08:57–09:32 ET 的定价补充/预定价补充/修订预定价补充），例行只记不抬。持仓 IBKR / INTC / NOK / SPCX **0** 条新申报。

---

### 行情（Yahoo 1 分钟 includePrePost，主采集约 09:42 ET）

对照为周三官方/Yahoo 收盘，现价为周四 RTH 1 分钟 last print，不是盘前 last。

| 标的 | 周三收（对照） | 周四 RTH（约 09:42 ET，除非另注） | 涨跌 |
| --- | --- | --- | --- |
| IBKR | 76.61 | 76.709（高/低 Yahoo 76.49 / 75.515，成交 345,558；日高与 last 不一致，用 last） | +0.13% |
| INTC | 60.50 | 61.57（高/低 62.39 / 60.95，成交 9,258,229） | +1.77% |
| NOK | 7.975（Yahoo prev；区间档 7.98） | 8.12（高/低 8.15 / 8.08，成交 5,262,517） | +1.82% |
| SPCX | 139.87 | 139.58（高/低 140.24 / 138.27，成交 8,549,987） | −0.21% |
| ^DJI | 51257.32 | 50863.20 | −0.77% |
| ^GSPC | 7401.26 | 7364.08 | −0.50% |
| ^IXIC | 24689.012 | 24602.85 | −0.35% |
| ^VIX | 18.38 | **20.15**（最后有效棒 **09:25 ET**，主采集与 09:44 再核均无开盘后 1 分钟棒） | +9.63% |
| ^TNX | 5.0759997 | **5.054%**（最后有效棒 **09:27 ET**；09:44 再核最后棒 09:29 ET、5.056，仍无开盘后棒） | −0.43% |
| YM=F | 51331 | 50861（最后棒 **09:32 ET**） | −0.92% |
| ES=F | 7414.75 | 7359.75（09:32 ET） | −0.74% |
| NQ=F | 27415 | 27329.25（09:32 ET） | −0.31% |
| CL=F | 86.99 | 84.99（09:32 ET） | −2.30% |
| BZ=F | 92.66 | 90.75（09:32 ET） | −2.06% |
| GC=F | 3679.5 | 3779.5（09:32 ET） | +2.72% |

盘前对照（不是现价）：IBKR 09:27 ET 75.60，INTC / NOK / SPCX 09:29 ET 分别为 60.98 / 8.09 / 138.43。指数主采集未见周四盘前 1 分钟棒。09:44 ET 再核时持仓与指数价格已变动（如 IBKR 76.22、INTC 61.74、NOK 8.159、SPCX 139.89），**正文以主采集 78/78、约 09:42 ET 为准**，不把再核价写成同一时刻。期货/油金再核约 09:34 ET，略晚于主采集，不混用。价量、期货、VIX、油金单独不够抬。

---

### 判断与是否短推

- `material_new_holding_event` = **false**（本窗持仓无新的 8-K/6-K 或官网硬声明。NOK 威胁情报新闻稿、IBKR Form 4 / 11 月指标 / 12/8 预告、SpaceX IR PDF、Intel 11/23 列表、选股侧已报申报与媒体转述，均只记或标续。价量不够。）
- `major_macro` = **true**（劳工部每周初请失业金官方新印发，USDL 26-1749-NAT，禁令至 12/03 08:30 ET；盘前档未作为已 SHORT 的新官方宏观，本档首次核实并补记。ADP / GDPNow 数字与 Last-Modified 未变，标续；11 月非农官方日程仍为 12/04 08:30 ET，尚未印发；ISM 服务业未见官网新稿，不得预记 10:00；未见新的 CPI 或 FOMC 利率决议。**不是联储利率决议日。** 期货、VIX、油价、金价与开盘涨跌单独不够抬。）
- `should_push_user` = **true**（因 major_macro → **SHORT**）
- `wake_parent` = **true**
- 短推正文见 `short_push.txt` / `short_push_voice.txt`。报告 URL：https://github.com/Albertsun6/ibkrAI/blob/claude/reports/reports/2026-12-03/intraday-news.md
- 本档只做盘中新闻。10:00 ET 若出现 ISM 服务业官方新稿，由后续盘中档再核，本档不预记。12/04 08:30 ET 非农未到点。

---

### 数据源与方法备注

- 触发 2026-12-03T14:38:59.309Z ≈ 09:38:59 ET / 22:38:59 HKT，较 :34 约晚 4 分 59 秒，late_seconds=299，**lateMinutes=0，OBS-036 勿改 cron**。
- Finnhub：本档无密钥文件，未跑 company-news / general / quote，不伪造计数。
- EDGAR 抽查（data.sec.gov，08:35–10:00 ET 12/03，受理时间转到 ET）：持仓 IBKR/INTC/NOK/SPCX **0** 条新申报。命中 12 条（JPM 424B2×12），读取 67/67，缺失 0、错误 0。
- 官方抓取主脚本合计 200×105、404×49、403×8、500×3、503×1、400×1。另核 GDPNow 资产头 200，SpaceX PDF 头 200，劳工部初请 PDF 与 ETA 列表 200，诺基亚威胁情报新闻稿 200。SpaceX 官方 PDF Last-Modified 未变；GDPNow Last-Modified、NYSE 假期页、Intel 新闻稿列表、白宫许可改革页、ADP ITEMDATE 未变。Exa 未用。
- 个股与指数 1 分钟已见 12/03 开盘后成交（约 09:42 ET），不是 IB Gateway 估值；持仓股数为 10/10 快照。周三收盘与盘前 1 分钟仅作对照。Yahoo 78/78。期货/VIX/国债最后棒时点已在正文标明。
- ADP、GDPNow 3.1%、ISM 55.4 与 S&P 53.8、PCE/GDP、FCC DA-26-1273、SpaceX IR Trump Account、IBKR 11 月指标与 12/8 预告、NOK 已报稿、BLS 县区/都会区、EIA 既有 11/27 周、白宫许可改革 → 本档标续或维持只记，勿再抬。
- 只读，不下单，不写买卖建议。

---

生成：2026-12-03 约 22:46 HKT · #134 盘中新闻第一档（定时·部分降级·三台离线·持仓快照·关注暂不可用·选股本地副本未现场复核·无 Finnhub·EDGAR 67/67·12/03 周四常规完整交易日·劳工部初请失业金官方新印发·SHORT） · 只读
