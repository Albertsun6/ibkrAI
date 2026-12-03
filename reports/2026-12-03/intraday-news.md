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
