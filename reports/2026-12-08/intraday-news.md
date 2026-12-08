# 盘中新闻（持仓+选股+关注）· 2026-12-08 周二第六档（常规完整交易日）

> 降级说明：ListMachines 本档再查（约 03:44 HKT）：Mac mini（machineId 072d4fa3-50eb-4a0a-9cbe-791dc8dec7e5）**离线**，MacBook（machineId 6720f21c-8259-4c20-8b58-44e78fdb6418）**离线**，iPhone Duo（machineId 5b285246-18d4-4dfa-a0bc-b02f24f652f6）**离线**。三台离线，**未硬连、未 SSH、未重建 /tmp/asst_get.py**，亦未使用 IBKR MCP。持仓股数沿用 **2026-10-10 05:07 HKT** 快照（IBKR 3.5761 / INTC 401 / NOK 11010 / SPCX 1，STK；无期权行）；**不能把读不到的实盘持仓当成已清仓**；快照后若有成交，股数可能不准。选股 64 只为本地副本（generated_at 2026-10-04T21:09:08+08:00，sha256 `dad4b148699bfd8cf231ba7a05257e34f2fe761fb0edb6b197fbc082f4860a40`），**本档未现场复核**。Mac mini 35 只名单（sha256 `76bec485…`）**不用**。关注列表 **暂不可用**；不以 2026-11-25 05:20 HKT 缓存当作本档已读，亦不计入新票。股票池去重 **67**（4 持仓 + 64 选股 − 重叠 SPCX）。Finnhub：**本盒无密钥文件**（/tmp/finnhub_key.txt 不存在），**未跑** company-news / general / quote，不伪造计数；本档新闻以 **EDGAR + 公开宏观官网** 为准，媒体只作线索。Yahoo 1 分钟 includePrePost（BRK.B 按 `BRK-B`）本档 **79/79**（既有 67+11，另加 `^VIX3M` 交叉核对），主采集与再核各一次。本档为盘中，持仓与主要指数均有 **周二 RTH 1 分钟成交**（主采集最后棒 **14:48–14:49 ET**，再核 **14:49 ET**）；**不能把第五档约 13:39/13:43 ET 的价写成现价**。**对照分母用周一 2026-12-07 官方收**：IBKR **75.76**、INTC **55.64**、NOK **7.75**、SPCX **128.20**。**不用** Yahoo 打印的 `chg_pct`（例如 INTC 打印 −11.80%/−11.82%、SPCX 打印 −1.98%/−1.95%、NOK 打印 −3.32%/−3.26%，分母不是周一官方收）。67 只中 **66** 只有周二 RTH 1 分钟棒；**AES 仍无周一/周二 1 分钟棒**，可见最后仍为 2026-12-04 **09:33 ET 15.04**，**不能把该时间戳当成今日盘中现价**。期货/原油/黄金主采集最后棒 **14:39 ET**，再核 **14:39–14:40 ET**；**^TNX / ^VIX / ^VIX3M** 主采集 **14:34 ET**、再核 **14:34–14:35 ET**。这些棒早于现金指数 14:49 ET，**不把它们写成现金盘中现价，也不用更晚的价填补**。EDGAR **67/67**，脚本窗 13:30–15:10 ET 命中 **3**（首采 2 条，03:54 HKT / 14:54 ET 再扫新增 1 条），全部为选股 JPM 例行 424B2（13:48:59–14:51:44 ET），均晚于第五档最新 JPM 13:23:35 ET，**本档新见 3 条**；**持仓 0**。官方页主日志合计 **200×66、302×3、400×1、403×36、404×44、500×2（共 152 行）**；去掉 7 个 HEAD 探测后正文抓取 **145** 个 URL（200×64、302×3、400×1、403×31、404×44、500×2）。与第五档相比：IBKR IR events 403→200（可见文本与第四/第三档相同，Conference Presentations 顶部仍为 **December 8, 2026** Goldman Sachs Financial Services Conference，第二档已作线索，续），IBKR IR 首页与两个新闻稿列表 200→403（Access Denied），IBKR investors press-releases.php 403→404，Nokia 新闻室 200→403，ISM 官网 12 月制造业页 404→302、12 月服务业页 200→302（均为空回复）、ISM 报告首页 200→404，联邦公报 fr_1207 403→200、fr_newest 200→403、12/07 PI inspection 500→403；BLS 官网本档仍全部 **403**（20 条，仅错误参考号变化）；普查新闻/指标页为 Cloudflare 拦截页；spacex.com 403。不把 403/404/302/500 页编成事实。**GDPNow 未再变**（卡片 1.6% / Updated December 08, 2026 / Next update December 09, 2026），第三档已 SHORT，本档标续，**不重抬**。**本窗新见 · 只记不抬：白宫 14:27:48 ET 第一夫人儿童医院节日探访稿**（Briefings & Statements，非市场相关）。持仓四只本窗无新的硬事件。

模式：**盘中新闻**（定时约 22–23 与 0–3 点 :34 HKT 的第四档，即当日盘中第六档、当日最后一档；timing exact / lateMinutes 0）· 运行时刻约 2026-12-09 03:44–04:00 HKT / 14:44–15:00 ET
触发：2026-12-08T19:36:40.441Z ≈ 14:36:40 ET / 2026-12-09 03:36:40 HKT，较计划点 03:34 HKT / 14:34 ET（19:34:00Z）约晚 **160.441 秒（2 分 40 秒）**，仍属盘中第六档（0–3 点 :34 HKT 的最后一档），**OBS-036 / SUG-021 勿改 cron**。
窗口：12/08 约 **13:39/13:43 ET → 约 14:49 ET（本档采集时刻）**（第五档窗口止于约 13:39/13:43 ET；本档 EDGAR 脚本窗 13:30–15:10 ET，略重叠第五档以便按 accession 去重；EDGAR 约 03:44 HKT / 14:44 ET，再扫约 03:54 HKT / 14:54 ET；官方页抓取约 03:44–03:46 HKT / 14:44–14:46 ET；GDPNow RSS 与幻灯片约 03:44–03:47 HKT；行情主采集最后棒 **14:48–14:49 ET**，再核 **14:49 ET**。已在盘前/第一至第五档报过的事项标续，不重抬）。12/08 为**完整常规交易日**，09:30 ET 已开市，16:00 ET 尚未收盘。

行情口径：**2026-12-08 周二为常规完整交易日，不是休市，也不是提前收盘日**。官方日历本档再核：[NYSE hours-calendars](https://www.nyse.com/markets/hours-calendars) 200，与第五档逐字节相同，假期表未列 12/08，近期为 **12/24 周四提前收盘**、**12/25 周五圣诞节休市**；[Nasdaq holiday schedule](https://www.nasdaq.com/market-activity/stock-market-holiday-schedule) 200，可见文本与第五档相同（12/24 Early Close 1:00 p.m.、12/25 Closed）。Nasdaq Trader 日历页本档 HTTP 500，未采用。

上一成功档：2026-12-08 盘中新闻第五档（ok_degraded SILENT），报告 `reports/2026-12-08/intraday-news.md`，report `e747dbd` / state body `8cb946d` / tip body `30047e2` / tip `ee8160d` / tip record·remote HEAD `d858cd7`。`intraday_runs` 本档由 155 记为 **156**。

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

1. **续 · Atlanta Fed GDPNow：未再变。** [GDPNow 专页](https://www.atlantafed.org/research-and-data/data/gdpnow) 本档 200（约 03:44 HKT / 14:44 ET），当前卡片仍为 **1.6%**（页面 `data-value` 写为 `1.6%%`），**Updated: December 08, 2026**，**Next update: December 09, 2026**；专页字节与第五档不同，但可见文本无变化。[GDPNow RSS](https://www.atlantafed.org/en/rss/GDPNow) 与第五档**逐字节相同**，最新一条 pubDate 仍为 **Tue, 08 Dec 2026 11:14:00 EST**「Latest Fourth-Quarter GDP Growth Estimate 1.6 Percent」。官方跟踪幻灯片 Last-Modified 仍为 **Tue, 08 Dec 2026 15:59:41 GMT**（≈ 10:59:41 ET），模型数据表仍为 **Tue, 08 Dec 2026 15:59:42 GMT**；幻灯片 PDF 与第五档逐字节相同。第三档已 SHORT（3.1%→1.6%），本档标续，**不重抬**。媒体 Econbrowser 14:25 ET 等转述只作线索。
2. **续 · 联储 / FOMC：** Fed RSS（press_all / monetary / speeches）与第五档逐字节相同；press_all 最新仍为 **Fri, 4 Dec 2026 21:30 GMT** First Bancorp；monetary 最新仍为 **Tue, 24 Nov 2026** 贴现率会议纪要；讲话最新仍为 **Mon, 30 Nov 2026** Bowman；RSS 过滤本窗 **0** 条。Fed 新闻稿列表可见文本与第五档相同。Fed FOMC 日历可见文本与第五档相同，仍列 **2026 年 12 月 8–9 日**会议（带经济预测摘要），**决议与新闻发布会在 9 日**；今天美东仍是 12/08 盘中，「会议进行中」**不是决议**。媒体（Yahoo Finance 14:00 ET「Fed meeting live updates」、Kiplinger 13:37 ET 等）只作线索。
3. **续 · EIA：** [EIA 新闻室](https://www.eia.gov/pressroom/) 可见文本与第五档相同，顶部仍为第五档已只记的 12 月 STEO 新闻稿「[EIA sees global oil stocks increasing amidst shifting dynamics for global oil trade](https://www.eia.gov/pressroom/releases/press595.php)」（December 8, 2026）；[EIA 新闻稿 RSS](https://www.eia.gov/rss/press_rss.xml) 与第五档逐字节相同，最新一条 pubDate 仍为 **Tue, 8 Dec 2026 12:00:00 EST**。月度展望，第五档已只记，本档标续不抬。
4. **续 · 联储商业票据（CP）：** [Fed CP 页](https://www.federalreserve.gov/releases/cp/default.htm) 可见文本与第五档相同，仍为 **Data as of December 7, 2026 / Posted December 8, 2026**（第五档已只记的例行日更）。
5. **续 · 财政部、劳工部：** 财政部新闻列表可见文本与第五档相同，最新仍为 **December 8, 2026** Bessent「Operation Economic Outcast」讲话稿（sb0707，第二档已只记）。劳工部新闻列表可见文本与第五档相同，最新仍为 **December 8, 2026** 401(k) 最终规则（第一档已只记；CNBC 14:44 ET 再报道只作线索）。均标续，不重抬。
6. **续 · 联邦公报：** 12/08 PI count 仍 **114**，special_filings_updated_at 仍 **11:15 ET**，最新 filed_at 仍为 11:15 ET；12/08 documents count 仍 **100**。无新增，标续。
7. **本窗新见 · 只记不抬 · 白宫：** 白宫 news / briefing-room 顶部新增「[First Lady Melania Trump Continues Holiday Tradition with Visit to Children’s National Hospital](https://www.whitehouse.gov/briefings-statements/2026/12/first-lady-melania-trump-continues-holiday-tradition-with-visit-to-childrens-national-hospital/)」（Briefings & Statements，页面 datetime **2026-12-08T14:27:48-05:00**）；第五档顶部为 12:37:53 ET 政治类发布「A Police Chief Is Dead…」，现已下移一位。非市场相关，政治/礼仪类，**只记不抬**。presidential-actions 可见文本与第五档相同。
8. **续 · BEA、USTR、NY Fed、S&P Global PMI：** BEA 新闻、USTR 新闻、S&P Global PMI 新闻列表、NY Fed news / nowcast 可见文本均与第五档相同。均标续。

指数与利率（不是持仓短推；对照周一 12/07 日K官方收）：
- 现金指数主采集 **14:49 ET**：道指 **50,688.31**（约 **+0.53%**；周一收 50,420.61），标普 **7,254.22**（约 **+0.44%**；7,222.54），纳指 **24,009.30**（约 **+0.77%**；23,826.04）。
- 再核 **14:49 ET**：道指 **50,702.54**（约 **+0.56%**），标普 **7,255.51**（约 **+0.46%**），纳指 **24,015.21**（约 **+0.79%**）。
- 期货主采集 **14:39 ET**：YM=F **50,717**，ES=F **7,259.50**，NQ=F **26,686.75**。再核 **14:39–14:40 ET**：YM=F **50,724**，ES=F **7,260.75**，NQ=F **26,689.75**。
- **^VIX** 主采集 **22.24**（14:34 ET），再核 **22.18**（14:35 ET；周一日常收 23.26）。**^VIX3M** 主采集 **23.06**（14:34 ET），再核 **23.05**（14:35 ET；周一日常收 23.80）。**不要把不同 VIX 序列混成同一根官方收。**
- **^TNX** 主采集 **4.996**（14:34 ET），再核 **4.996**（14:34 ET；周一日常收 5.004）。
- WTI（CL=F）主采集 **82.20**（14:39 ET），再核 **82.19**（14:39 ET；周一日常收 81.59）。布伦特（BZ=F）主采集 **90.72**（14:39 ET），再核 **90.67**（14:40 ET；周一日常收 89.89）。黄金（GC=F）主采集 **3,794.8**（14:39 ET），再核 **3,794.3**（14:40 ET；周一日常收 3,784.8）。
- **价量单独不够抬。**

---

## 2. 持仓公司（本窗）

主采集 **14:48–14:49 ET** 相对周一官方收；括号内为 **14:49 ET** 再核。价量单独不够抬。盘前已 SHORT 的 SPCX 8-K 不在本窗，本档标续。

- **IBKR（续）：** 本窗 EDGAR 无新申报（data.sec.gov 最近一条仍为 12/02 Form 4；另直接读取最近 15 条复核，03:54 HKT 再核无变化）。IBKR IR events 页本档由 403 恢复 **200**，可见文本与第四/第三档相同，Conference Presentations 顶部仍为 **December 8, 2026** Goldman Sachs Financial Services Conference（第二档已作媒体线索记录），**无本窗新稿**；IR 首页与两个新闻稿列表本档 403（Access Denied），investors press-releases.php 404，未能再核，不编成事实。媒体 Google News 14:13 ET「Interactive Brokers (IBKR) Stock Could Be 39% Overvalued…」（Simply Wall St 估值稿）只作线索。周二 RTH 主采集 **77.80**（14:49 ET，约 **+2.69%**），再核 **77.80**（14:49 ET，约 **+2.69%**）。日内高/低 **77.85 / 76.01**，成交量约 **160 万**。价量不够抬。
- **INTC（续）：** 本窗 EDGAR 无新申报（最近一条仍为 11/16 13F-HR）。intc.com 新闻稿列表与第五档逐字节相同，最新仍为 Nov 23, 2026；intel.com 新闻室可见文本与第五档相同，最新仍为 December 03, 2026；newsroom.intel.com 仍 403。媒体 Yahoo 13:22 ET「Intel Stocks Fall 4.90% in Chip Rout With No Company News Behind It」只作线索（其跌幅口径不是周一官方收，不采用）。周二 RTH 主采集 **55.16**（14:49 ET，约 **−0.86%**），再核 **55.15**（14:49 ET，约 **−0.88%**）。日内高/低 **56.376 / 54.08**，成交量约 **4,670 万**。价量单独不够抬。
- **NOK（续）：** 本窗 EDGAR 无新申报；data.sec.gov 最近一条仍为第二档已只记的 6-K **12:26:54 ET** `0001104659-26-135481`（「Changes in Nokia Corporation's own shares」激励计划例行交割），**不在本窗**。Nokia 威胁情报页 Latest news 可见文本与第五档相同（顶部仍为 08 Dec 自有股公告）；Nokia 新闻室本档 403，未采用。Google News 13:38 ET「Nokia Corporation reports changes in its own shares on 8 December 2026 - Nasdaq」为该 6-K 转载，标续。周二 RTH 主采集 **7.8702**（14:48 ET，约 **+1.55%**），再核 **7.875**（14:49 ET，约 **+1.61%**）。日内高/低 **7.91 / 7.72**，成交量约 **3,838 万**。价量单独不够抬。
- **SPCX（续）：** 12/07 盘前已 SHORT 的 8-K Item 8.01（2026-12-07 07:28:24 ET，`0001628280-26-077534`，特别委员会终止与特斯拉潜在合并评估）**不在本窗**；data.sec.gov 最近一条仍为该 8-K。SpaceX IR 首页与第五档逐字节相同；Trump Account 官方 PDF Last-Modified 仍为 **Wed, 25 Nov 2026 19:15:25 GMT**；spacex.com / updates 403。本窗媒体：Yahoo 14:25 ET（Motley Fool）、Google News 14:11 / 14:20 / 14:32 ET（Seeking Alpha 锁定期、Bloomberg「Sequoia’s Maguire Says Stock Math Helped Sour Tesla-SpaceX Deal」、Zacks）为 SpaceX–Tesla 合并话题后续与锁定期到期；Yahoo/Google News 13:29 ET「SpaceX Stocks Fall 2.89% as New York Times Sues Its AI Unit Over Grok」/ 13:12 ET Teslarati「SpaceX Super Intelligence sued by New York Times…」为第三方诉讼报道，**无对应新的 IR/8-K**，只作线索，单独不够抬。周二 RTH 主采集 **134.78**（14:49 ET，约 **+5.13%**），再核 **134.82**（14:49 ET，约 **+5.16%**）。日内高/低 **134.84 / 127.99**，成交量约 **5,745 万**。价量单独不够抬。

**持仓四只本窗 EDGAR 新 accession 0；无新的持仓官方硬事件。**

---

## 3. 选股摘记（不构成持仓短推）

- 本窗 EDGAR 脚本窗（13:30–15:10 ET）命中 3，全部为 **JPM 424B2 例行定价补充**，**本窗新见 · 只记不抬 ×3：**
  - 13:48:59 ET `0001213900-26-127560` PRELIMINARY PRICING SUPPLEMENT
  - 14:00:37 ET `0001918704-26-038713` PRICING SUPPLEMENT
  - 14:51:44 ET `0001213900-26-127599` PRICING SUPPLEMENT（03:54 HKT / 14:54 ET 再扫新增）
  - 第五档最新 JPM `0001918704-26-038708`（13:23:35 ET）早于本脚本窗起点 13:30 ET；持仓 NOK 6-K `0001104659-26-135481`（12:26:54 ET）亦不在本脚本窗。
- **AES（选股只记，不是持仓）：** 本档 Yahoo 仍无周一/周二 1 分钟棒；不得把 2026-12-04 09:33 ET **15.04** 写成今日盘中现价。
- 选股再核 **14:46–14:49 ET**，相对各自周一日常收（持仓按周一官方收；不是持仓短推）：下跌 BE 约 **−3.69%**、MPC 约 **−1.99%**、AMD 约 **−1.93%**、SMR 约 **−1.85%**、TSLA 约 **−1.70%**、AEP 约 **−1.56%**、MU 约 **−1.56%**、CEG 约 **−1.50%**；上涨 SPCX 约 **+5.16%**、MSFT 约 **+4.06%**、IBKR 约 **+2.69%**、GFI 约 **+2.66%**、DELL 约 **+2.60%**、OKLO 约 **+2.27%**、AMZN 约 **+1.80%**、META 约 **+1.66%**、NOK 约 **+1.61%**。价量单独不够抬。

---

## 4. 推送判断

- material_new_holding_event = **false**（持仓 IBKR / INTC / NOK / SPCX 本窗 EDGAR 0，submissions 最近条无变化；NOK 6-K `0001104659-26-135481`（12:26:54 ET）为第二档已只记的自有股例行公告，不在本窗；SPCX 8-K `0001628280-26-077534` 已在 12/07 盘前 SHORT，本窗无新的官方后续；IBKR events 页恢复 200 但与第四/第三档相同，无新稿；INTC / NOK / SPCX 官网 IR 无本窗新硬声明；媒体关于 SpaceX–Tesla 合并话题后续与 NYT 起诉 SpaceX AI 部门的报道单独不够抬）
- major_macro = **false**（GDPNow 卡片 1.6% / Updated December 08, 2026 / Next update December 09, 2026，RSS pubDate Tue, 08 Dec 2026 11:14:00 EST，幻灯片 LM Tue, 08 Dec 2026 15:59:41 GMT，均与第五档相同 → 续，第三档已 SHORT，不重抬；Fed RSS 本窗 0，FOMC 12/08–12/09 会议进行中，决议在 12/09；EIA 12 月 STEO 新闻稿、Fed CP 例行日更第五档已只记，标续；财政部 sb0707、劳工部 401(k) 最终规则、FR 12/08 PI 114 标续；白宫 14:27:48 ET 第一夫人儿童医院探访稿本窗新见，非市场相关，只记不抬）
- should_push_user = **false**（无新的持仓硬事件，亦无本窗**新的**重大宏观 → **SILENT**，不短推，不发「无变化」填充）
- wake_parent = **false**
- 本档只做盘中新闻第六档（当日最后一档）。盘中/盘后提示（不构成额外短推）：**FOMC 12/08–12/09** 两日会议进行中，决议与新闻发布会在 **12/09**；GDPNow 下次更新 **12/09**；BLS 12/10 08:30 ET CPI。

---

### 数据源与方法备注

- 触发 2026-12-08T19:36:40.441Z ≈ 14:36:40 ET / 2026-12-09 03:36:40 HKT，较 :34 约晚 160.441 秒，**OBS-036 勿改 cron**。
- Finnhub：本档无密钥文件，未跑 company-news / general / quote，不伪造计数。
- EDGAR 抽查（data.sec.gov，13:30–15:10 ET 12/08，受理时间转到 ET）：命中 3 条，全部为选股 JPM 424B2（本档新见 ×3）；持仓 IBKR/INTC/NOK/SPCX **0**（另直接读取四只 submissions 最近 15 条复核）。读取 67/67，缺失 0、错误 0。
- 官方抓取主日志 **152** 行（200×66、302×3、400×1、403×36、404×44、500×2）；去 HEAD 后 **145** 个 URL（200×64、302×3、400×1、403×31、404×44、500×2）。与第五档逐文件比对：逐字节相同 46 个、PDF 二进制不同 1 个（BLS empsit.pdf，403 错误页）、字节不同但可见文本相同 62 个；可见文本有差异的为白宫 news/briefing-room（新增 14:27:48 ET 第一夫人稿）、CNBC 直播页（媒体），其余为 403/Cloudflare 错误参考号或状态码变化。GDPNow RSS、幻灯片、Fed RSS、EIA 新闻稿 RSS 均未再变。SpaceX 官方 PDF Last-Modified 未变。
- 个股周二盘中以 1 分钟 includePrePost 的 RTH 棒为准；对照分母为周一 12/07 官方收 IBKR 75.76 / INTC 55.64 / NOK 7.75 / SPCX 128.20。不采用 Yahoo `chg_pct`。持仓股数为 10/10 快照。BRK.B 按 BRK-B，79/79。67 只中 66 只有周二 RTH 1 分钟棒。本档主采集与再核分别另存 quotes_primary.json / quotes_recheck.json，未互相覆盖。
- 未改 cron、未合并 main、未下单、密钥未写入仓库或报告。`intraday_runs` 记为 156。

生成：2026-12-09 约 04:00 HKT · #134 盘中新闻第六档（定时·部分降级·三台离线不硬连·持仓快照·关注暂不可用·选股本地副本未现场复核·无 Finnhub·EDGAR 67/67 命中 3 全为 JPM 424B2（新见 3）·持仓本窗 EDGAR 0·GDPNow 1.6% 未再变续·白宫 14:27:48 ET 第一夫人稿本窗新见只记不抬·SILENT）

---

# 盘中新闻（持仓+选股+关注）· 2026-12-08 周二第五档（常规完整交易日）

> 降级说明：ListMachines 本档再查（约 02:40 HKT）：Mac mini（machineId 072d4fa3-50eb-4a0a-9cbe-791dc8dec7e5）**离线**，MacBook（machineId 6720f21c-8259-4c20-8b58-44e78fdb6418）**离线**，iPhone Duo（machineId 5b285246-18d4-4dfa-a0bc-b02f24f652f6）**离线**。三台离线，**未硬连、未 SSH、未重建 /tmp/asst_get.py**，亦未使用 IBKR MCP。持仓股数沿用 **2026-10-10 05:07 HKT** 快照（IBKR 3.5761 / INTC 401 / NOK 11010 / SPCX 1，STK；无期权行）；**不能把读不到的实盘持仓当成已清仓**；快照后若有成交，股数可能不准。选股 64 只为本地副本（generated_at 2026-10-04T21:09:08+08:00，sha256 `dad4b148699bfd8cf231ba7a05257e34f2fe761fb0edb6b197fbc082f4860a40`），**本档未现场复核**。Mac mini 35 只名单（sha256 `76bec485…`）**不用**。关注列表 **暂不可用**；不以 2026-11-25 05:20 HKT 缓存当作本档已读，亦不计入新票。股票池去重 **67**（4 持仓 + 64 选股 − 重叠 SPCX）。Finnhub：**本盒无密钥文件**（/tmp/finnhub_key.txt 不存在），**未跑** company-news / general / quote，不伪造计数；本档新闻以 **EDGAR + 公开宏观官网** 为准，媒体只作线索。Yahoo 1 分钟 includePrePost（BRK.B 按 `BRK-B`）本档 **79/79**（既有 67+11，另加 `^VIX3M` 交叉核对），主采集与再核各一次。本档为盘中，持仓与主要指数均有 **周二 RTH 1 分钟成交**（主采集最后棒 **13:39 ET**，再核 **13:42–13:43 ET**）；**不能把第四档约 12:41/12:44 ET 的价写成现价**。**对照分母用周一 2026-12-07 官方收**：IBKR **75.76**、INTC **55.64**、NOK **7.75**、SPCX **128.20**。**不用** Yahoo 打印的 `chg_pct`（例如 INTC 打印 −12.38%/−12.24%、SPCX 打印 −2.96%/−2.87%、NOK 打印 −3.26%/−3.32%，分母不是周一官方收）。67 只中 **66** 只有周二 RTH 1 分钟棒；**AES 仍无周一/周二 1 分钟棒**，可见最后仍为 2026-12-04 **09:33 ET 15.04**，**不能把该时间戳当成今日盘中现价**。期货/原油/黄金主采集最后棒 **13:30 ET**，再核 **13:33 ET**；**^TNX / ^VIX / ^VIX3M** 主采集 **13:24–13:25 ET**、再核 **13:28 ET**。这些棒早于现金指数 13:40/13:43 ET，**不把它们写成现金盘中现价，也不用更晚的价填补**。EDGAR **67/67**，脚本窗 12:30–14:40 ET 命中 **12**，全部为选股 JPM 例行 424B2；与第四档 accession 去重后，**本档新见 8 条**（12:44:49–13:23:35 ET），另 4 条（12:35:30–12:40:34 ET）为第四档已只记；**持仓 0**。官方页主日志合计 **200×71、302×1、400×1、403×33、404×43、500×3（共 152 行）**；去掉 7 个 HEAD 探测后正文抓取 **145** 个 URL（200×69、302×1、400×1、403×28、404×43、500×3）。与第四档相比：劳工部 ui/data.pdf 403→200（与第三档/盘前逐字节相同，仍为 12/03 当周初请），IBKR 官网 press-releases.php 403→200（最新为 **December 7, 2026** 隔夜路由产品稿，12/07 第二档已只记，续），IBKR IR events 200→403，ISM 制造业 11 月页 200→404，ISM 服务业 12 月页 302→200（返回 reCAPTCHA 空壳页，无内容）、11 月页 404→302（空回复）；BLS 官网本档仍全部 **403**（仅错误参考号变化）；普查新闻/指标页为 Cloudflare 拦截页；spacex.com 403。不把 403/404/302/500 页编成事实。**GDPNow 未再变**（卡片 1.6% / Updated December 08, 2026 / Next update December 09, 2026），第三档已 SHORT，本档标续，**不重抬**。**本窗新见 · 只记不抬：EIA 12 月短期能源展望（STEO）新闻稿**，按 11/10 月度 STEO「补记不另抬」先例，不升格 major_macro。持仓四只本窗无新的硬事件。

模式：**盘中新闻**（定时约 22–23 与 0–3 点 :34 HKT 的第三档，即当日盘中第五档；timing exact / lateMinutes 0）· 运行时刻约 2026-12-09 02:39–02:50 HKT / 13:39–13:50 ET
触发：2026-12-08T18:37:49.560Z ≈ 13:37:49 ET / 2026-12-09 02:37:49 HKT，较计划点 02:34 HKT / 13:34 ET（18:34:00Z）约晚 **229.560 秒（3 分 50 秒）**，仍属盘中第五档，**OBS-036 / SUG-021 勿改 cron**。
窗口：12/08 约 **12:41/12:44 ET → 约 13:39–13:43 ET（本档采集时刻）**（第四档窗口止于约 12:41/12:44 ET；本档 EDGAR 脚本窗 12:30–14:40 ET，略重叠第四档以便去重；EDGAR 约 02:40 HKT / 13:40 ET；官方页抓取约 02:39–02:41 HKT / 13:39–13:41 ET；GDPNow RSS 与幻灯片约 02:42 HKT / 13:42 ET；行情主采集最后棒 **13:39 ET**，再核 **13:42–13:43 ET**。已在盘前/第一至第四档报过的事项标续，不重抬）。12/08 为**完整常规交易日**，09:30 ET 已开市，16:00 ET 尚未收盘。

行情口径：**2026-12-08 周二为常规完整交易日，不是休市，也不是提前收盘日**。官方日历本档再核：[NYSE hours-calendars](https://www.nyse.com/markets/hours-calendars) 200，与第四档逐字节相同，假期表未列 12/08，近期为 **12/24 周四提前收盘**、**12/25 周五圣诞节休市**；[Nasdaq holiday schedule](https://www.nasdaq.com/market-activity/stock-market-holiday-schedule) 200，可见文本与第四档相同。Nasdaq Trader 日历页本档 HTTP 500，未采用。

上一成功档：2026-12-08 盘中新闻第四档（ok_degraded SILENT），报告 `reports/2026-12-08/intraday-news.md`，report `81395a5` / state body `3beb626` / tip body `5586125` / tip `b5df1b2` / tip record·remote HEAD `3392112`。`intraday_runs` 本档由 154 记为 **155**。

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

1. **续 · Atlanta Fed GDPNow：未再变。** [GDPNow 专页](https://www.atlantafed.org/research-and-data/data/gdpnow) 本档 200（约 02:40 HKT / 13:40 ET），当前卡片仍为 **1.6%**（页面 `data-value` 写为 `1.6%%`），**Updated: December 08, 2026**，**Next update: December 09, 2026**；专页可见文本与第四档相同。[GDPNow RSS](https://www.atlantafed.org/en/rss/GDPNow) 与第四档**逐字节相同**，最新一条 pubDate 仍为 **Tue, 08 Dec 2026 11:14:00 EST**「Latest Fourth-Quarter GDP Growth Estimate 1.6 Percent」。官方跟踪幻灯片 Last-Modified 仍为 **Tue, 08 Dec 2026 15:59:41 GMT**（≈ 10:59:41 ET），模型数据表仍为 **Tue, 08 Dec 2026 15:59:42 GMT**；幻灯片 PDF 与第四档逐字节相同。第三档已 SHORT（3.1%→1.6%），本档标续，**不重抬**。
2. **续 · 联储 / FOMC：** Fed RSS（press_all / monetary / speeches）与第四档逐字节相同；press_all 最新仍为 **Fri, 4 Dec 2026 21:30 GMT** First Bancorp；讲话最新仍为 **Mon, 30 Nov 2026** Bowman；RSS 过滤本窗 **0** 条。12/07–12/08 货币/其他/执法/银行监管探测路径均为 **404**。Fed FOMC 日历可见文本与第四档相同，仍列 **2026 年 12 月 8–9 日**会议（带经济预测摘要），**决议与新闻发布会在 9 日**；今天美东仍是 12/08 盘中，「会议进行中」**不是决议**。媒体（CBS 11:47 ET、Reuters 11:42 ET、FXEmpire 13:08 ET 等）只作线索。
3. **本窗新见 · 只记不抬 · EIA 12 月短期能源展望（STEO）：** [EIA 新闻室](https://www.eia.gov/pressroom/) 本档顶部新增新闻稿「[EIA sees global oil stocks increasing amidst shifting dynamics for global oil trade](https://www.eia.gov/pressroom/releases/press595.php)」（December 8, 2026）；第四档及当日更早各档抓取的新闻室页均**没有**该条。[EIA 新闻稿 RSS](https://www.eia.gov/rss/press_rss.xml) 最新一条 pubDate 为 **Tue, 8 Dec 2026 12:00:00 EST**，RSS Last-Modified **Tue, 08 Dec 2026 16:40:27 GMT**（= 11:40:27 ET）。RSS 标注的 12:00 ET 早于第四档采集（约 12:41 ET），但第四档新闻室页未见该条，故**首次在官方新闻室页见到是本档**；实际挂网时刻无法由页面确定。内容要点（EIA 官方稿）：尽管中东仍有产量中断，EIA 估计全球石油库存正在增加；若持续，预计库存明年继续增加；**2027 年布伦特现货均价预测 $85/桶**（表列 2025 $69、2026 $96）；全球液体燃料消费今年低 **230 万桶/日**，2027 年需求增 **190 万桶/日**；美国零售汽油均价 2026 $3.84 → 2027 **$3.52**/加仑；Henry Hub 2026 $3.42 → 2027 $2.91。属月度展望预测，不是突发的宏观数据印发；参照 11/10 第五档 EIA 月度 STEO「补记、不另抬」先例，**只记不抬**，不升格 major_macro。EIA 天然气库存页与周报页与第四档逐字节相同。
4. **本窗新见 · 只记不抬 · 联储商业票据（CP）例行日更：** [Fed CP 页](https://www.federalreserve.gov/releases/cp/default.htm) 由第四档「Data as of December 4, 2026 / Posted December 7, 2026」更新为 **Data as of December 7, 2026 / Posted December 8, 2026**（新增 Dec. 7 一行）；页面 Last-Modified **Tue, 08 Dec 2026 18:00:03 GMT**（= 13:00:03 ET，在本窗内）。例行统计日更，参照 11/27「只记，不抬」先例。
5. **续 · 财政部、劳工部：** 财政部新闻列表与第四档逐字节相同，最新仍为 **December 8, 2026** Bessent「Operation Economic Outcast」讲话稿（sb0707，第二档已只记）。劳工部新闻列表可见文本与第四档相同，最新仍为 **December 8, 2026** 401(k) 最终规则（第一档已只记）。均标续，不重抬。
6. **续 · 联邦公报：** 12/08 PI count 仍 **114**，special_filings_updated_at 仍 **11:15 ET**，与第四档逐字节相同；12/08 documents count 仍 **100**；fr_newest 与第四档逐字节相同。无新增，标续。
7. **续 · 白宫：** 白宫 news / briefing-room 与第四档逐字节相同，顶部仍为第四档已只记的政治类发布「A Police Chief Is Dead…」（页面 datetime **2026-12-08T12:37:53-05:00**）；presidential-actions 可见文本与第四档相同。标续，不重抬。
8. **续 · BEA、USTR、NY Fed、S&P Global PMI：** BEA 新闻、USTR 新闻、S&P Global PMI 新闻列表、NY Fed news 可见文本均与第四档相同（NY Fed 最新仍为 Dec 7, 2026 通胀预期调查）；BEA 首页仅少了一个导航链接「Quick Guide: Price Indexes」，不是新闻。均标续。

指数与利率（不是持仓短推；对照周一 12/07 日K官方收）：
- 现金指数主采集 **13:40 ET**：道指 **50,615.41**（约 **+0.39%**；周一收 50,420.61），标普 **7,246.18**（约 **+0.33%**；7,222.54），纳指 **23,973.15**（约 **+0.62%**；23,826.04）。
- 再核 **13:43 ET**：道指 **50,604.00**（约 **+0.36%**），标普 **7,246.74**（约 **+0.34%**），纳指 **23,979.06**（约 **+0.64%**）。
- 期货主采集 **13:30 ET**：YM=F **50,663**，ES=F **7,253.00**，NQ=F **26,663.25**。再核 **13:33 ET**：YM=F **50,672**，ES=F **7,253.25**，NQ=F **26,659.25**。
- **^VIX** 主采集 **21.88**（13:25 ET），再核 **21.89**（13:28 ET；周一日常收 23.26）。**^VIX3M** 主采集 **22.99**（13:25 ET），再核 **23.00**（13:28 ET；周一日常收 23.80）。**不要把不同 VIX 序列混成同一根官方收。**
- **^TNX** 主采集 **4.983**（13:24 ET），再核 **4.983**（13:28 ET；周一日常收 5.004）。
- WTI（CL=F）主采集 **81.84**（13:30 ET），再核 **81.85**（13:33 ET；周一日常收 81.59）。布伦特（BZ=F）主采集 **90.13**（13:30 ET），再核 **90.17**（13:33 ET；周一日常收 89.89）。黄金（GC=F）主采集 **3,796.3**（13:30 ET），再核 **3,793.4**（13:33 ET；周一日常收 3,784.8）。
- **价量单独不够抬。**

---

## 2. 持仓公司（本窗）

主采集 **13:39 ET** 相对周一官方收；括号内为 **13:42–13:43 ET** 再核。价量单独不够抬。盘前已 SHORT 的 SPCX 8-K 不在本窗，本档标续。

- **IBKR（续）：** 本窗 EDGAR 无新申报（data.sec.gov 最近一条仍为 12/02 Form 4；另直接读取最近 15 条复核）。IBKR 官网 press-releases.php 本档由 403 恢复 **200**，最新为 **December 7, 2026**「Interactive Brokers Adds US Exchange Routing to Overnight Trading…」（12/07 第二档已只记的 Business Wire 产品稿），其后为 December 1, 2026 条目，**无本窗新稿**；IR 首页可见文本与第四档相同；events 页本档 403，未采用。周二 RTH 主采集 **76.97**（13:39 ET，约 **+1.60%**），再核 **77.035**（13:42 ET，约 **+1.68%**）。日内高/低 **77.58 / 76.01**，成交量约 **124 万**。价量不够抬。
- **INTC（续）：** 本窗 EDGAR 无新申报（最近一条仍为 11/16 13F-HR）。intc.com 新闻稿列表与第四档逐字节相同，最新仍为 Nov 23, 2026；intel.com 新闻室可见文本与第四档相同，最新仍为 December 03, 2026；newsroom.intel.com 仍 403。媒体 Yahoo 13:22 ET「Intel Stocks Fall 4.90% in Chip Rout With No Company News Behind It」只作线索（其跌幅口径不是周一官方收，不采用）。周二 RTH 主采集 **54.795**（13:39 ET，约 **−1.52%**），再核 **54.887**（13:43 ET，约 **−1.35%**）。日内高/低 **56.376 / 54.08**，成交量约 **4,081 万**。价量单独不够抬。
- **NOK（续）：** 本窗 EDGAR 无新申报；data.sec.gov 最近一条仍为第四档已只记的 6-K **12:26:54 ET** `0001104659-26-135481`（「Changes in Nokia Corporation's own shares」激励计划例行交割），**不在本窗**。Nokia 新闻室与威胁情报页可见文本与第四档相同（威胁情报页 Latest news 顶部仍为 08 Dec 自有股公告）。周二 RTH 主采集 **7.875**（13:39 ET，约 **+1.61%**），再核 **7.8701**（13:43 ET，约 **+1.55%**）。日内高/低 **7.91 / 7.72**，成交量约 **3,520 万**。价量单独不够抬。
- **SPCX（续）：** 12/07 盘前已 SHORT 的 8-K Item 8.01（2026-12-07 07:28:24 ET，`0001628280-26-077534`，特别委员会终止与特斯拉潜在合并评估）**不在本窗**；data.sec.gov 最近一条仍为该 8-K。SpaceX IR 首页与第四档逐字节相同；Trump Account 官方 PDF Last-Modified 仍为 **Wed, 25 Nov 2026 19:15:25 GMT**。本窗媒体：Yahoo 12:49 / 12:55 / 13:06 / 13:15 ET 与 Google News 13:29 ET（SpaceX–Tesla 合并话题后续、锁定期到期、Anthropic 指数纳入）均无对应新的 IR/8-K，只作线索。周二 RTH 主采集 **133.43**（13:39 ET，约 **+4.08%**），再核 **133.55**（13:43 ET，约 **+4.17%**）。日内高/低 **134.49 / 127.99**，成交量约 **4,931 万**。价量单独不够抬。

**持仓四只本窗 EDGAR 新 accession 0；无新的持仓官方硬事件。**

---

## 3. 选股摘记（不构成持仓短推）

- 本窗 EDGAR 脚本窗（12:30–14:40 ET）命中 12，全部为 **JPM 424B2 例行定价补充**：
  - **续 · 第四档已只记 ×4：**
    - 12:35:30 ET `0001213900-26-127533` PRICING SUPPLEMENT
    - 12:37:06 ET `0001918704-26-038691` PRELIMINARY PRICING SUPPLEMENT
    - 12:39:06 ET `0001918704-26-038692` PRICING SUPPLEMENT
    - 12:40:34 ET `0001918704-26-038693` PRICING SUPPLEMENT
  - **本窗新见 · 只记不抬 ×8：**
    - 12:44:49 ET `0001918704-26-038694` PRICING SUPPLEMENT
    - 12:45:34 ET `0001213900-26-127534` PRICING SUPPLEMENT
    - 12:47:31 ET `0001918704-26-038695` PRICING SUPPLEMENT
    - 12:49:06 ET `0001918704-26-038696` PRICING SUPPLEMENT
    - 13:04:43 ET `0001918704-26-038698` PRICING SUPPLEMENT
    - 13:21:01 ET `0001918704-26-038706` PRELIMINARY PRICING SUPPLEMENT
    - 13:21:35 ET `0001918704-26-038707` PRELIMINARY PRICING SUPPLEMENT
    - 13:23:35 ET `0001918704-26-038708` PRELIMINARY PRICING SUPPLEMENT
  - 选股 GFI 6-K `0001628280-26-077858`（11:30 ET，第三档已报）不在本脚本窗；持仓 NOK 6-K `0001104659-26-135481`（12:26:54 ET）亦不在本脚本窗。
- **AES（选股只记，不是持仓）：** 本档 Yahoo 仍无周一/周二 1 分钟棒；不得把 2026-12-04 09:33 ET **15.04** 写成今日盘中现价。
- 选股再核 **13:38–13:43 ET**，相对各自周一日常收（持仓按周一官方收；不是持仓短推）：下跌 BE 约 **−3.90%**、SMR 约 **−3.24%**、TSLA 约 **−2.82%**、AMD 约 **−1.96%**、CEG 约 **−1.91%**、MPC 约 **−1.89%**、BEP 约 **−1.80%**、SNDK 约 **−1.72%**；上涨 SPCX 约 **+4.17%**、MSFT 约 **+3.24%**、META 约 **+2.39%**、GFI 约 **+2.29%**、DELL 约 **+2.24%**、AMZN 约 **+1.76%**、IBKR 约 **+1.68%**、NOK 约 **+1.55%**。价量单独不够抬。

---

## 4. 推送判断

- material_new_holding_event = **false**（持仓 IBKR / INTC / NOK / SPCX 本窗 EDGAR 0；NOK 6-K `0001104659-26-135481`（12:26:54 ET）为第四档已只记的自有股例行公告，不在本窗；SPCX 8-K `0001628280-26-077534` 已在 12/07 盘前 SHORT，本窗无新的官方后续；IBKR 官网 press-releases.php 最新仍为 12/07 隔夜路由产品稿（12/07 已只记）；INTC / NOK / SPCX 官网 IR 无本窗新硬声明；媒体关于 SpaceX–Tesla 合并话题的后续报道单独不够抬）
- major_macro = **false**（GDPNow 卡片 1.6% / Updated December 08, 2026 / Next update December 09, 2026，RSS pubDate Tue, 08 Dec 2026 11:14:00 EST，幻灯片 LM Tue, 08 Dec 2026 15:59:41 GMT，均与第四档相同 → 续，第三档已 SHORT，不重抬；Fed RSS 本窗 0，FOMC 12/08–12/09 会议进行中，决议在 12/09；EIA 12 月 STEO 新闻稿本档首次在官方新闻室页见到（RSS pubDate 12:00 EST），属月度展望，参照 11/10 先例只记不抬；Fed CP 例行日更只记不抬；财政部 sb0707、劳工部 401(k) 最终规则、FR 12/08 PI 114、白宫 12:37:53 ET 政治类发布标续）
- should_push_user = **false**（无新的持仓硬事件，亦无本窗**新的**重大宏观 → **SILENT**，不短推，不发「无变化」填充）
- wake_parent = **false**
- 本档只做盘中新闻第五档。盘中提示（不构成额外短推）：今日 **FOMC 12/08–12/09** 两日会议进行中，决议与新闻发布会在 **12/09**；GDPNow 下次更新 **12/09**；BLS 12/10 08:30 ET CPI。

---

### 数据源与方法备注

- 触发 2026-12-08T18:37:49.560Z ≈ 13:37:49 ET / 2026-12-09 02:37:49 HKT，较 :34 约晚 229.560 秒，**OBS-036 勿改 cron**。
- Finnhub：本档无密钥文件，未跑 company-news / general / quote，不伪造计数。
- EDGAR 抽查（data.sec.gov，12:30–14:40 ET 12/08，受理时间转到 ET）：命中 12 条，全部为选股 JPM 424B2（第四档已只记 ×4 + 本档新见 ×8）；持仓 IBKR/INTC/NOK/SPCX **0**（另直接读取四只 submissions 最近 15 条复核）。读取 67/67，缺失 0、错误 0。
- 官方抓取主日志 **152** 行（200×71、302×1、400×1、403×33、404×43、500×3）；去 HEAD 后 **145** 个 URL（200×69、302×1、400×1、403×28、404×43、500×3）。与第四档逐文件比对：逐字节相同 46 个、PDF 二进制相同 4 个、字节不同但可见文本相同 65 个；可见文本有差异的为 EIA 新闻室（新增 12 月 STEO 新闻稿）、Fed CP（例行日更）、CNBC 直播页（媒体），其余为 403/Cloudflare 错误参考号或状态码变化。GDPNow 专页、RSS、幻灯片均未再变。SpaceX 官方 PDF Last-Modified 未变。
- 个股周二盘中以 1 分钟 includePrePost 的 RTH 棒为准；对照分母为周一 12/07 官方收 IBKR 75.76 / INTC 55.64 / NOK 7.75 / SPCX 128.20。不采用 Yahoo `chg_pct`。持仓股数为 10/10 快照。BRK.B 按 BRK-B，79/79。67 只中 66 只有周二 RTH 1 分钟棒。本档主采集与再核分别另存 quotes_primary.json / quotes_recheck.json，未互相覆盖。
- 未改 cron、未合并 main、未下单、密钥未写入仓库或报告。`intraday_runs` 记为 155。

生成：2026-12-09 约 02:50 HKT · #134 盘中新闻第五档（定时·部分降级·三台离线不硬连·持仓快照·关注暂不可用·选股本地副本未现场复核·无 Finnhub·EDGAR 67/67 命中 12 全为 JPM 424B2（新见 8）·持仓本窗 EDGAR 0·GDPNow 1.6% 未再变续·EIA 12 月 STEO 新闻稿本窗新见只记不抬·SILENT）

---

# 盘中新闻（持仓+选股+关注）· 2026-12-08 周二第四档（常规完整交易日）

> 降级说明：ListMachines 本档再查（约 01:41 HKT）：Mac mini（machineId 072d4fa3-50eb-4a0a-9cbe-791dc8dec7e5）**离线**，MacBook（machineId 6720f21c-8259-4c20-8b58-44e78fdb6418）**离线**，iPhone Duo（machineId 5b285246-18d4-4dfa-a0bc-b02f24f652f6）**离线**。三台离线，**未硬连、未 SSH、未重建 /tmp/asst_get.py**，亦未使用 IBKR MCP。持仓股数沿用 **2026-10-10 05:07 HKT** 快照（IBKR 3.5761 / INTC 401 / NOK 11010 / SPCX 1，STK；无期权行）；**不能把读不到的实盘持仓当成已清仓**；快照后若有成交，股数可能不准。选股 64 只为本地副本（generated_at 2026-10-04T21:09:08+08:00，sha256 `dad4b148699bfd8cf231ba7a05257e34f2fe761fb0edb6b197fbc082f4860a40`），**本档未现场复核**。Mac mini 35 只名单（sha256 `76bec485…`）**不用**。关注列表 **暂不可用**；不以 2026-11-25 05:20 HKT 缓存当作本档已读，亦不计入新票。股票池去重 **67**（4 持仓 + 64 选股 − 重叠 SPCX）。Finnhub：**本盒无密钥文件**（/tmp/finnhub_key.txt 不存在），**未跑** company-news / general / quote，不伪造计数；本档新闻以 **EDGAR + 公开宏观官网** 为准，媒体只作线索。Yahoo 1 分钟 includePrePost（BRK.B 按 `BRK-B`）本档 **79/79**（既有 67+11，另加 `^VIX3M` 交叉核对）。本档为盘中，持仓与主要指数均有 **周二 RTH 1 分钟成交**（主采集最后棒 **12:41–12:42 ET**，再核 **12:43–12:44 ET**）；**不能把第三档约 11:41/11:44 ET 的价写成现价**。**对照分母用周一 2026-12-07 官方收**：IBKR **75.76**、INTC **55.64**、NOK **7.75**、SPCX **128.20**。**不用** Yahoo 打印的 `chg_pct`（例如 INTC 打印 −12.73%/−12.76%、SPCX 打印 −2.45%/−2.32%、NOK 打印 −3.38%/−3.32%，分母不是周一官方收）。67 只中 **66** 只有周二 RTH 1 分钟棒；**AES 仍无周一/周二 1 分钟棒**，可见最后仍为 2026-12-04 **09:33 ET 15.04**，**不能把该时间戳当成今日盘中现价**。期货/原油/黄金主采集最后棒 **12:32 ET**，再核 **12:34 ET**；**^TNX / ^VIX / ^VIX3M** 主采集 **12:27 ET**、再核 **12:29 ET**。这些棒早于现金指数 12:42/12:44 ET，**不把它们写成现金盘中现价，也不用更晚的价填补**。EDGAR **67/67**，脚本窗 11:30–13:40 ET 命中 **19**（选股 GFI 6-K ×1〔第三档已报，续〕+ JPM 例行 424B2 ×17 + 持仓 NOK 6-K ×1〔内容为第二档已只记的自有股例行公告，续〕）。官方页主日志合计 **200×70、302×1、400×1、403×34、404×43、500×3（共 152 行）**；去掉 7 个 HEAD 探测后正文抓取 **145** 个 URL（200×68、302×1、400×1、403×29、404×43、500×3）。与第三档相比：IBKR IR 首页 403→200（可见文本与第三档新闻稿列表 ?f=pressReleases 相同），IBKR 官网 press-releases 200→403、IR Press Releases/press-releases.php 404→403，intel.com 新闻室 403→200（可见文本与第一档/盘前 200 时相同，最新仍为 12/03），劳工部 ui/data.pdf 200→403，联邦公报 fr_newest 403→200（与第二档 fr_newest 逐字节可见文本相同，最新仍为 12/08 已刊文件）、12/08 PI `[is]` 403→500，ISM 服务业 12 月页 404→302（跳转登录页）、11 月页 200→404；BLS 官网本档仍全部 **403**；普查新闻/指标页为 Cloudflare 拦截页；spacex.com 403。不把 403/404/302/500 页编成事实。**GDPNow 未再变**（卡片 1.6% / Updated December 08, 2026 / Next update December 09, 2026），第三档已 SHORT，本档标续，**不重抬**。持仓四只本窗无新的硬事件。

模式：**盘中新闻**（定时约 22–23 与 0–3 点 :34 HKT 的第二档，即当日盘中第四档；timing exact / lateMinutes 0）· 运行时刻约 2026-12-09 01:41–01:50 HKT / 12:41–12:50 ET
触发：2026-12-08T17:39:39.449Z ≈ 12:39:39 ET / 2026-12-09 01:39:39 HKT，较计划点 01:34 HKT / 12:34 ET（17:34:00Z）约晚 **339.449 秒（5 分 39 秒）**，仍属盘中第四档，**OBS-036 / SUG-021 勿改 cron**。
窗口：12/08 约 **11:41/11:44 ET → 约 12:41–12:44 ET（本档采集时刻）**（第三档窗口止于约 11:41/11:44 ET；本档 EDGAR 脚本窗 11:30–13:40 ET，略重叠第三档以便去重；官方页抓取约 01:41–01:43 HKT / 12:41–12:43 ET；GDPNow RSS 与幻灯片约 01:44 HKT / 12:44 ET；行情主采集最后棒 **12:41–12:42 ET**，再核 **12:43–12:44 ET**。已在盘前/第一档/第二档/第三档报过的事项标续，不重抬）。12/08 为**完整常规交易日**，09:30 ET 已开市，16:00 ET 尚未收盘。

行情口径：**2026-12-08 周二为常规完整交易日，不是休市，也不是提前收盘日**。官方日历本档再核：[NYSE hours-calendars](https://www.nyse.com/markets/hours-calendars) 200，与第三档逐字节相同，假期表未列 12/08，近期为 **12/24 周四提前收盘**、**12/25 周五圣诞节休市**；[Nasdaq holiday schedule](https://www.nasdaq.com/market-activity/stock-market-holiday-schedule) 200，可见文本与第三档相同。Nasdaq Trader 日历页本档 HTTP 500，未采用。

上一成功档：2026-12-08 盘中新闻第三档（ok_degraded SHORT，GDPNow 2026:Q4 3.1%→1.6%），报告 `reports/2026-12-08/intraday-news.md`，report `5807cb6` / state body `85cf938` / tip body `43b9ee8` / tip `71fcaf4` / tip record `c3154e6`。`intraday_runs` 本档由 153 记为 **154**。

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

1. **续 · Atlanta Fed GDPNow：未再变。** [GDPNow 专页](https://www.atlantafed.org/research-and-data/data/gdpnow) 本档 200（约 01:42 HKT / 12:42 ET），当前卡片仍为 **1.6%**（页面 `data-value` 写为 `1.6%%`），**Updated: December 08, 2026**，**Next update: December 09, 2026**；专页可见文本与第三档相同。[GDPNow RSS](https://www.atlantafed.org/en/rss/GDPNow) 与第三档**逐字节相同**，最新一条 pubDate 仍为 **Tue, 08 Dec 2026 11:14:00 EST**「Latest Fourth-Quarter GDP Growth Estimate 1.6 Percent」。官方跟踪幻灯片 Last-Modified 仍为 **Tue, 08 Dec 2026 15:59:41 GMT**（≈ 10:59:41 ET），模型数据表仍为 **Tue, 08 Dec 2026 15:59:42 GMT**；幻灯片 PDF 与第三档逐字节相同。第三档已 SHORT（3.1%→1.6%），本档标续，**不重抬**。
2. **续 · 联储 / FOMC：** Fed RSS（press_all / monetary / speeches）与第三档逐字节相同；press_all 最新仍为 **Fri, 4 Dec 2026 21:30 GMT** First Bancorp；讲话最新仍为 **Mon, 30 Nov 2026** Bowman；RSS 过滤本窗 **0** 条。12/08 货币/其他/执法/银行监管探测路径均为 **404**。Fed FOMC 日历可见文本与第三档相同，仍列 **2026 年 12 月 8–9 日**会议（带经济预测摘要），**决议与新闻发布会在 9 日**；今天美东仍是 12/08 盘中，「会议进行中」**不是决议**。媒体（Reuters 11:42 ET、CBS 11:47 ET、Kiplinger 11:36 ET 等）只作线索。
3. **续 · 财政部、劳工部：** 财政部新闻列表与第三档逐字节相同，最新仍为 **December 8, 2026** Bessent「Operation Economic Outcast」讲话稿（sb0707，第二档已只记）。劳工部新闻列表可见文本与第三档相同，最新仍为 **December 8, 2026** 401(k) 最终规则（第一档已只记）。均标续，不重抬。
4. **续 · 联邦公报：** 12/08 PI count 仍 **114**，special_filings_updated_at 仍 **11:15 ET**，文件集合与第三档相同（差异仅为 page_views 计数刷新）；12/08 documents count 仍 **100**；fr_newest 本档恢复 200，顶部与 12/08 documents 相同、与第二档 fr_newest 相同。无新增，标续。
5. **本窗新见 · 只记不抬 · 白宫：** 白宫 news / briefing-room 列表顶部新增「A Police Chief Is Dead. Minnesota Democrats Built the “Sanctuary” Where His Accused Killer Roamed Free.」（Releases，December 8, 2026，页面 datetime **2026-12-08T12:37:53-05:00**，在本窗内）；白宫 presidential-actions 未见新增。属政治类发布，不是宏观数据印发，只记不抬。
6. **续 · EIA、BEA、USTR、NY Fed、S&P Global PMI：** EIA 新闻室/天然气库存页、BEA 新闻、USTR 新闻、S&P Global PMI 新闻列表与第三档逐字节相同；NY Fed news 可见文本与第三档相同。均标续。

指数与利率（不是持仓短推；对照周一 12/07 日K官方收）：
- 现金指数主采集 **12:42 ET**：道指 **50,511.57**（约 **+0.18%**；周一收 50,420.61），标普 **7,237.77**（约 **+0.21%**；7,222.54），纳指 **23,985.28**（约 **+0.67%**；23,826.04）。
- 再核 **12:44 ET**：道指 **50,523.57**（约 **+0.20%**），标普 **7,238.39**（约 **+0.22%**），纳指 **23,990.98**（约 **+0.69%**）。
- 期货主采集 **12:32 ET**：YM=F **50,519**，ES=F **7,238.25**，NQ=F **26,605.5**。再核 **12:34 ET**：YM=F **50,536**，ES=F **7,242.25**，NQ=F **26,636.75**。
- **^VIX** 主采集 **22.38**（12:27 ET），再核 **22.33**（12:29 ET）；**^VIX3M** 主采集 **23.25**（12:27 ET），再核 **23.23**（12:29 ET）。**不要把不同 VIX 序列混成同一根官方收。**
- **^TNX** 主采集 **4.977**（12:27 ET），再核 **4.979**（12:29 ET；周一日常收 5.004）。
- WTI（CL=F）主采集 **81.58**（12:32 ET），再核 **81.57**（12:34 ET；周一日常收 81.59）。布伦特（BZ=F）主采集 **89.72**（12:32 ET），再核 **89.72**（12:34 ET；周一日常收 89.89）。黄金（GC=F）主采集 **3,799.2**（12:32 ET），再核 **3,800.6**（12:34 ET；周一日常收 3,784.8）。
- **价量单独不够抬。**

---

## 2. 持仓公司（本窗）

主采集 **12:41–12:42 ET** 相对周一官方收；括号内为 **12:44 ET** 再核。价量单独不够抬。盘前已 SHORT 的 SPCX 8-K 不在本窗，本档标续。

- **IBKR（续）：** 本窗 EDGAR 无新申报（data.sec.gov 最近一条仍为 12/02 Form 4；另直接读取最近 12 条复核）。IBKR IR 首页本档由 403 恢复 **200**，可见文本与第三档新闻稿列表（?f=pressReleases）相同，最新仍为 **December 1, 2026**；events 页可见文本与第三档相同。媒体 Yahoo 11:59 ET（BofA 对线上券商看法）、Google News 12:15 ET（IBKR 扩展隔夜交易）只作线索。周二 RTH 主采集 **76.75**（12:41 ET，约 **+1.31%**），再核 **76.73**（12:44 ET，约 **+1.28%**）。日内高/低 **77.58 / 76.01**，成交量约 **104 万**。价量不够抬。
- **INTC（续）：** 本窗 EDGAR 无新申报（最近一条仍为 11/16 13F-HR）。intc.com 新闻稿列表与第三档逐字节相同，最新仍为 Nov 23, 2026；intel.com 新闻室本档由 403 恢复 200，可见文本与第一档/盘前 200 时相同，最新仍为 December 03, 2026；newsroom.intel.com 仍 403。周二 RTH 主采集 **54.576**（12:41 ET，约 **−1.91%**），再核 **54.563**（12:44 ET，约 **−1.94%**）。日内高/低 **56.376 / 54.08**，成交量约 **3,561 万**。Yahoo 自身 `chg_pct` 不是周一官方收分母，不采用。价量单独不够抬。
- **NOK（续；本窗 EDGAR 新见 6-K，但内容为已报例行公告）：** data.sec.gov 出现新 6-K **12:26:54 ET** `0001104659-26-135481`（报告期 2026-12-08），附件为交易所公告「Changes in Nokia Corporation's own shares」（8 December 2026 at 17:00 EET = 10:00 ET）：公司持有的 **2,595,913** 股自有股无偿转让给股权激励计划参与者，转让后自有股 **77,718,746** 股。该公告第二档已只记、第三档标续；本窗只是同一公告在 EDGAR 补交 6-K，**不是新的公司硬事件**，标续，不重抬。Nokia 新闻室与威胁情报页可见文本与第三档相同（威胁情报页 Latest news 顶部仍为 08 Dec 自有股公告）。Google News 12:27 ET Stock Titan 转载该公告，只作线索。周二 RTH 主采集 **7.865**（12:42 ET，约 **+1.48%**），再核 **7.87**（12:44 ET，约 **+1.55%**）。日内高/低 **7.88 / 7.72**，成交量约 **3,132 万**。价量单独不够抬。
- **SPCX（续）：** 盘前已记、12/07 盘前已 SHORT 的 8-K Item 8.01（2026-12-07 07:28:24 ET，`0001628280-26-077534`）**不在本窗**；data.sec.gov 最近一条仍为该 8-K。SpaceX IR 首页与第三档逐字节相同；Trump Account 官方 PDF Last-Modified 仍为 **Wed, 25 Nov 2026 19:15:25 GMT**。本窗媒体：Yahoo 11:46 / 12:09 / 12:18 ET（合并话题、Space Force 任务、ARK 买入）、Google News 11:42 ET「IPO 锁定期今日到期」、12:00 ET Starship 上面级发动机试车、12:06 ET Benzinga。均无对应新的 IR/8-K，只作线索。周二 RTH 主采集 **134.13**（12:42 ET，约 **+4.63%**），再核 **134.313**（12:44 ET，约 **+4.77%**）。日内高/低 **134.38 / 127.99**（主采集时高 134.16），成交量约 **4,181 万**。价量单独不够抬。

**持仓四只本窗 EDGAR 新 accession 1（NOK 6-K，内容为第二档已只记的自有股例行公告，续）；无新的持仓官方硬事件。**

---

## 3. 选股摘记（不构成持仓短推）

- 本窗 EDGAR 脚本窗（11:30–13:40 ET）命中 19：
  - **续 · GFI（金田黄金，选股）6-K** 11:30:02 ET `0001628280-26-077858`：第三档已报（撤回对 Northern Star 的改进提议），标续。
  - **本窗新见 · JPM 424B2 例行定价补充 ×17，只记不抬：**
    - 11:44:23 ET `0001918704-26-038676` PRICING SUPPLEMENT
    - 11:44:44 ET `0001918704-26-038677` PRICING SUPPLEMENT
    - 11:45:13 ET `0001213900-26-127520` PRELIMINARY PRICING SUPPLEMENT
    - 11:45:48 ET `0001918704-26-038679` PRICING SUPPLEMENT
    - 11:45:54 ET `0001918704-26-038680` PRICING SUPPLEMENT
    - 11:47:15 ET `0001918704-26-038681` PRICING SUPPLEMENT
    - 11:47:15 ET `0001918704-26-038682` PRICING SUPPLEMENT
    - 11:48:36 ET `0001918704-26-038684` PRELIMINARY PRICING SUPPLEMENT
    - 11:48:39 ET `0001918704-26-038683` PRICING SUPPLEMENT
    - 11:48:56 ET `0001213900-26-127522` PRELIMINARY PRICING SUPPLEMENT
    - 11:50:34 ET `0001918704-26-038685` PRELIMINARY PRICING SUPPLEMENT
    - 11:52:24 ET `0001918704-26-038686` PRICING SUPPLEMENT
    - 11:53:04 ET `0001213900-26-127526` PRELIMINARY PRICING SUPPLEMENT
    - 12:35:30 ET `0001213900-26-127533` PRICING SUPPLEMENT
    - 12:37:06 ET `0001918704-26-038691` PRELIMINARY PRICING SUPPLEMENT
    - 12:39:06 ET `0001918704-26-038692` PRICING SUPPLEMENT
    - 12:40:34 ET `0001918704-26-038693` PRICING SUPPLEMENT
  - **续 · 持仓 NOK 6-K** 12:26:54 ET `0001104659-26-135481`：见第 2 节。
- **AES（选股只记，不是持仓）：** 本档 Yahoo 仍无周一/周二 1 分钟棒；不得把 2026-12-04 09:33 ET **15.04** 写成今日盘中现价。
- 选股再核 **12:43–12:44 ET**，相对各自周一日常收（不是持仓短推）：下跌 BE 约 **−5.26%**、SMR 约 **−3.70%**、SNDK 约 **−3.30%**、TSLA 约 **−2.92%**、JPM 约 **−2.00%**、INTC 约 **−1.94%**、AEP 约 **−1.91%**、NBIS 约 **−1.89%**；上涨 SPCX 约 **+4.77%**、MSFT 约 **+2.94%**、DELL 约 **+2.78%**、GFI 约 **+2.52%**、META 约 **+2.16%**、AMZN 约 **+1.83%**、NOK 约 **+1.55%**。价量单独不够抬。

---

## 4. 推送判断

- material_new_holding_event = **false**（持仓 IBKR / INTC / SPCX 本窗 EDGAR 0；NOK 本窗 EDGAR 新见 6-K `0001104659-26-135481`（12:26:54 ET），但附件是第二档已只记的「Changes in Nokia Corporation's own shares」激励计划例行交割公告，属续，不是新硬事件；SPCX 8-K 已在 12/07 盘前 SHORT，本窗无新的官方后续；IBKR / INTC / NOK / SPCX 官网 IR 无本窗新硬声明；SPCX 盘中约 +4.6%/+4.8% 与媒体转述单独不够抬）
- major_macro = **false**（GDPNow 卡片 1.6% / Updated December 08, 2026 / Next update December 09, 2026，RSS pubDate Tue, 08 Dec 2026 11:14:00 EST，幻灯片 LM Tue, 08 Dec 2026 15:59:41 GMT，均与第三档相同 → 续，第三档已 SHORT，不重抬；Fed RSS 本窗 0，FOMC 12/08–12/09 会议进行中，决议在 12/09；财政部 sb0707、劳工部 401(k) 最终规则、FR 12/08 PI 114 标续；白宫 12:37:53 ET 政治类发布只记不抬）
- should_push_user = **false**（无新的持仓硬事件，亦无本窗**新的**重大宏观 → **SILENT**，不短推，不发「无变化」填充）
- wake_parent = **false**
- 本档只做盘中新闻第四档。盘中提示（不构成额外短推）：今日 **FOMC 12/08–12/09** 两日会议进行中，决议与新闻发布会在 **12/09**；GDPNow 下次更新 **12/09**；BLS 12/10 08:30 ET CPI。

---

### 数据源与方法备注

- 触发 2026-12-08T17:39:39.449Z ≈ 12:39:39 ET / 2026-12-09 01:39:39 HKT，较 :34 约晚 339.449 秒，**OBS-036 勿改 cron**。
- Finnhub：本档无密钥文件，未跑 company-news / general / quote，不伪造计数。
- EDGAR 抽查（data.sec.gov，11:30–13:40 ET 12/08，受理时间转到 ET）：持仓 NOK 新 6-K 1 条（12:26:54 ET，内容为已报自有股例行公告，续）；IBKR/INTC/SPCX **0**（另直接读取四只 submissions 最近 12 条复核）。选股侧 GFI 6-K ×1（11:30 ET，第三档已报，续）+ JPM 424B2 ×17（11:44–12:40 ET，本窗新见）。命中 19 条，读取 67/67，缺失 0、错误 0。
- 官方抓取主日志 **152** 行（200×70、302×1、400×1、403×34、404×43、500×3）；去 HEAD 后 **145** 个 URL（200×68、302×1、400×1、403×29、404×43、500×3）。GDPNow 专页、RSS、幻灯片与模型表均未再变。SpaceX 官方 PDF Last-Modified 未变。
- 个股周二盘中以 1 分钟 includePrePost 的 RTH 棒为准；对照分母为周一 12/07 官方收 IBKR 75.76 / INTC 55.64 / NOK 7.75 / SPCX 128.20。不采用 Yahoo `chg_pct`。持仓股数为 10/10 快照。BRK.B 按 BRK-B，79/79。67 只中 66 只有周二 RTH 1 分钟棒。本档主采集与再核分别另存 quotes_primary.json / quotes_recheck.json，未互相覆盖。
- 未改 cron、未合并 main、未下单、密钥未写入仓库或报告。`intraday_runs` 记为 154。

生成：2026-12-09 约 01:50 HKT · #134 盘中新闻第四档（定时·部分降级·三台离线不硬连·持仓快照·关注暂不可用·选股本地副本未现场复核·无 Finnhub·EDGAR 67/67 命中 19·NOK 6-K 为已报自有股例行公告续·GDPNow 1.6% 未再变续·SILENT）

---

# 盘中新闻（持仓+选股+关注）· 2026-12-08 周二第三档（常规完整交易日）

> 降级说明：ListMachines 本档父侧再查：Mac mini（machineId 072d4fa3-50eb-4a0a-9cbe-791dc8dec7e5）**离线**，MacBook（machineId 6720f21c-8259-4c20-8b58-44e78fdb6418）**离线**，iPhone Duo（machineId 5b285246-18d4-4dfa-a0bc-b02f24f652f6）**离线**。三台离线，**未硬连、未 SSH、未重建 /tmp/asst_get.py**，亦未使用 IBKR MCP。持仓股数沿用 **2026-10-10 05:07 HKT** 快照（IBKR 3.5761 / INTC 401 / NOK 11010 / SPCX 1，STK；无期权行）；**不能把读不到的实盘持仓当成已清仓**；快照后若有成交，股数可能不准。选股 64 只为本地副本（generated_at 2026-10-04T21:09:08+08:00，sha256 `dad4b148699bfd8cf231ba7a05257e34f2fe761fb0edb6b197fbc082f4860a40`），**本档未现场复核**。Mac mini 35 只名单（sha256 `76bec485…`）**不用**。关注列表 **暂不可用**；不以 2026-11-25 05:20 HKT 缓存当作本档已读，亦不计入新票。股票池去重 **67**（4 持仓 + 64 选股 − 重叠 SPCX）。Finnhub：**本盒无密钥文件**（/tmp/finnhub_key.txt 不存在；三台离线，未从钥匙串或 git 历史取回），**未跑** company-news / general / quote，不伪造计数；本档新闻以 **EDGAR + 公开宏观官网** 为准，媒体只作线索。Yahoo 1 分钟 includePrePost（BRK.B 按 `BRK-B`）本档 **79/79**（既有 67+11，另加 `^VIX3M` 交叉核对）。本档为盘中，持仓与主要指数均有 **周二 RTH 1 分钟成交**（主采集最后棒 **11:41 ET**，再核 **11:44 ET**）；**不能把第二档约 10:42/10:44–10:45 ET 的价写成现价**。**对照分母用周一 2026-12-07 官方收**：IBKR **75.76**、INTC **55.64**、NOK **7.75**、SPCX **128.20**。**不用** Yahoo 打印的 `chg_pct`（例如 INTC 打印 −13.06%、SPCX 打印 −4.79%，分母不是周一官方收）。67 只中 **66** 只有周二 RTH 1 分钟棒；**AES 仍无周一/周二 1 分钟棒**，可见最后仍为 2026-12-04 **09:33 ET 15.04**，**不能把该时间戳当成今日盘中现价**。期货/原油/黄金主采集最后棒 **11:31 ET**，再核 **11:34 ET**；**^TNX / ^VIX / ^VIX3M** 主采集 **11:26 ET**、再核 **11:29 ET**。这些棒早于现金指数 11:41/11:44 ET，**不把它们写成现金盘中现价，也不用更晚的价填补**。EDGAR **67/67**，脚本窗 10:38–12:30 ET 命中 8（JPM 例行 424B2 ×6 + 选股 GFI 6-K ×2），均不在第一档/第二档 accession 列表中；持仓 0。官方页主日志合计 **200×70、403×35、404×44、500×2、400×1（共 152 行）**；去重 URL **145**（200×67、403×31、404×44、500×2、400×1）。与第二档相比：劳工部新闻列表与 ETA 列表 403→200（内容与第一档 200 时相同，最新仍为 12/08 401(k) 最终规则），IBKR IR 新闻稿列表（?f=pressReleases）403→200、events 403→200（可见文本与第一档相同），IBKR IR 首页 200→403、press-releases 403→404，Nokia 威胁情报页 403→200（顶部新增列表项「08 Dec 2026 - Changes in Nokia Corporation's own shares」，即第二档已只记的例行公告），Nokia about-us 新闻室 403→404，ISM 12 月制造业页 200→404，联邦公报 fr_newest 与 12/07 documents 200→403、12/08 PI `[is]` 500→403；BLS 官网本档仍全部 **403**；普查新闻/指标页为 Cloudflare 拦截页；spacex.com 403。不把 403/404 页编成事实。**本窗新见：Atlanta Fed GDPNow 2026:Q4 由 3.1% 下调至 1.6%**（专页 Updated December 08, 2026 / Next update December 09, 2026；GDPNow RSS 评论 pubDate **Tue, 08 Dec 2026 11:14:00 EST**；幻灯片 Last-Modified **Tue, 08 Dec 2026 15:59:41 GMT = 10:59:41 ET**，模型表 **15:59:42 GMT**）。按 11/25 第四档（3.2%→2.9%）与 12/01 第三档（2.9%→3.1%）GDPNow 改点均 SHORT 的先例，本档 **major_macro = true → SHORT**。持仓四只本窗无新硬事件。

模式：**盘中新闻**（定时约 22–23 与 0–3 点 :34 HKT 第三档；timing exact / lateMinutes 0）· 运行时刻约 2026-12-09 00:41–00:50 HKT / 11:41–11:50 ET
触发：2026-12-08T16:38:50.193Z ≈ 11:38:50 ET / 2026-12-09 00:38:50 HKT，较计划点 00:34 HKT / 11:34 ET（16:34:00Z）约晚 **290.193 秒（4 分 50 秒）**，仍属盘中第三档（约 0–3 点 :34 HKT 的第一档，即当日盘中第三档），**OBS-036 / SUG-021 勿改 cron**。
窗口：12/08 约 **10:40 ET → 约 11:41/11:44 ET（本档采集时刻）**（第二档窗口止于约 10:40 ET；本档 EDGAR 脚本窗 10:38–12:30 ET；官方页抓取约 00:41–00:43 HKT / 11:41–11:43 ET；GDPNow RSS 与幻灯片约 00:42–00:43 HKT / 11:42–11:43 ET；行情主采集最后棒 **11:41 ET**，再核 **11:44 ET**。已在盘前/第一档/第二档报过的事项标续，不重抬）。12/08 为**完整常规交易日**，09:30 ET 已开市，16:00 ET 尚未收盘。

行情口径：**2026-12-08 周二为常规完整交易日，不是休市，也不是提前收盘日**。官方日历本档再核：[NYSE hours-calendars](https://www.nyse.com/markets/hours-calendars) 200，可见文本与第二档相同，假期表未列 12/08，近期为 **12/24 周四提前收盘**、**12/25 周五圣诞节休市**；[Nasdaq holiday schedule](https://www.nasdaq.com/market-activity/stock-market-holiday-schedule) 200，同：12/24 Early Close 1:00 p.m.、12/25 Closed。Nasdaq Trader 日历页本档 HTTP 500，未采用。

上一成功档：2026-12-08 盘中新闻第二档（ok_degraded SILENT），报告 `reports/2026-12-08/intraday-news.md`，report `b588a44` / state body `5578215` / tip body `38de880` / tip `c7c5609` / tip record `2e4d089`。`intraday_runs` 本档由 152 记为 **153**。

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

1. **本窗新见 · 抬 major_macro · Atlanta Fed GDPNow：2026 年第四季度即时估计由 3.1% 下调至 1.6%。** [GDPNow 专页](https://www.atlantafed.org/research-and-data/data/gdpnow) 本档 200（约 00:41 HKT / 11:41 ET），当前卡片为 **1.6%**（页面 `data-value` 写为 `1.6%%`），**Updated: December 08, 2026**，**Next update: December 09, 2026**；第二档约 10:46 ET 再核时仍为 **3.1% / Updated: December 01, 2026 / Next update: December 08, 2026**。官方跟踪幻灯片 Last-Modified 由 **Tue, 01 Dec 2026 15:55:09 GMT** 变为 **Tue, 08 Dec 2026 15:59:41 GMT**（≈ 10:59:41 ET），模型数据表由 **Tue, 01 Dec 2026 16:13:58 GMT** 变为 **Tue, 08 Dec 2026 15:59:42 GMT**。[GDPNow RSS](https://www.atlantafed.org/en/rss/GDPNow) 最新一条 pubDate **Tue, 08 Dec 2026 11:14:00 EST**，标题「Latest Fourth-Quarter GDP Growth Estimate 1.6 Percent」：12 月 8 日为 **1.6%**，较 12 月 1 日的 **3.1%** 下降；普查局、劳工统计局、经济分析局与 ISM 近期数据发布后，四季度实际个人消费支出增速现估值由 **3.3%** 降至 **2.5%**，实际私人国内投资增速现估值由 **15.6%** 降至 **11.1%**，净出口对实际 GDP 增长贡献的变化由 **−2.15** 个百分点降至 **−2.33** 个百分点；下次更新 **Wednesday, December 9**。幻灯片演变表把 12/08 一行对应「International trade」：4-Dec 就业形势后 **1.8** → 8-Dec **1.6**。这是模型现估值，**不是**亚特兰大联储官方预测，也不是 FOMC 利率决议。先例：11/25 第四档 GDPNow 3.2%→2.9%、12/01 第三档 2.9%→3.1% 均判 major_macro 并 SHORT；本次降幅 1.5 个百分点，大于前两次，**抬 major_macro**。
2. **续 · 联储 / FOMC：** Fed RSS（press_all / monetary / speeches）文件与第二档逐字节相同；press_all 最新仍为 **Fri, 4 Dec 2026 21:30 GMT** First Bancorp；讲话最新仍为 **Mon, 30 Nov 2026** Bowman；RSS 过滤本窗 **0** 条。12/08 货币/其他/执法/银行监管探测路径均为 **404**。Fed FOMC 日历仍列 **2026 年 12 月 8–9 日**会议（带经济预测摘要），**决议与新闻发布会在 9 日**；今天美东仍是 12/08 盘中，「会议进行中」**不是决议**。媒体（CNBC 11:05 ET「Why this could be the last boring Fed meeting」、11:08 ET 盘中直播）只作线索。
3. **续 · 财政部：** 财政部新闻列表可见文本与第二档相同，最新仍为 **December 8, 2026 / Statements & Remarks / Remarks from Secretary of the Treasury Scott Bessent on Operation Economic Outcast**（sb0707，10:30 ET，第二档已只记），其下仍为 OFAC「Operation Economic Outcast Targets Major Oil Network」（sb0706，第一档已只记）。均标续，不重抬。CNBC 11:26 ET「Bessent says 'Iran is in a depression'…」为媒体转述，只作线索。
4. **续 · 劳工部：** 劳工部新闻列表与 ETA 列表本档由第二档 403 恢复 **200**，最新仍为 **December 8, 2026**「US Department of Labor finalizes landmark investment selection rule for 401(k) plan fiduciaries」（第一档已只记）。标续，不重抬。
5. **本窗新见 · 只记不抬 · 联邦公报公共查阅：** 12/08 PI count 由第二档 **111** 增至 **114**，special_filings_updated_at 变为 **11:15 ET**，新增 3 条（均 11:15 ET 挂出）：总统文件 EO 14440「John Wayne, Legacy; Renaming Geographic Features in California To Preserve」（2026-25042）、EEOC「Meetings; Sunshine Act」会议通知（2026-25028）、总统文件 Proc. 11085「National Pearl Harbor Remembrance Day」（2026-25041）。均为例行/纪念性文件，不是宏观数据印发。12/08 documents count 仍 **100**；fr_newest 与 12/07 documents 本档 403，未能再核。
6. **续 · EIA、H.4.1、BEA、白宫、USTR、NY Fed：** EIA 天然气库存页与第二档逐字节相同；H.4.1 现行页、BEA 新闻/日程/首页（逐字节相同）、白宫 news/actions/briefing、USTR 新闻、NY Fed news 可见文本均与第二档相同（NY Fed nowcast 与 Fed 日历仅脚本/Cloudflare 参数差异）。均标续。
7. **只记不抬 · S&P Global Investment Manager Index：** S&P Global PMI 站点列表在第一档之后新增「December 08 2026 15:00 UTC（= 10:00 ET）S&P Global Investment Manager Index」，第二档已可见但未单列；时间早于本窗，属基金经理情绪调查，不是宏观数据印发，只记不抬。

指数与利率（不是持仓短推；对照周一 12/07 日K官方收）：
- 现金指数主采集 **11:41 ET**：道指 **50,404.87**（约 **−0.03%**；周一收 50,420.61），标普 **7,216.55**（约 **−0.08%**；7,222.54），纳指 **23,853.28**（约 **+0.11%**；23,826.04）。
- 再核 **11:44 ET**：道指 **50,417.18**（约 **−0.01%**），标普 **7,219.48**（约 **−0.04%**），纳指 **23,863.23**（约 **+0.16%**）。
- 期货主采集 **11:31 ET**：YM=F **50,403**，ES=F **7,217.75**，NQ=F **26,503.75**。再核 **11:34 ET**：YM=F **50,426**，ES=F **7,218.75**，NQ=F **26,509**。
- **^VIX** 主采集 **22.99**（11:26 ET），再核 **22.96**（11:29 ET）；**^VIX3M** 主采集 **23.63**（11:26 ET），再核 **23.61**（11:29 ET）。**不要把不同 VIX 序列混成同一根官方收。**
- **^TNX** 主采集 **4.979**（11:26 ET），再核 **4.981**（11:29 ET；周一日常收 5.004）。
- WTI（CL=F）主采集 **81.37**（11:31 ET），再核 **81.48**（11:34 ET；周一日常收 81.59）。布伦特（BZ=F）主采集 **89.60**（11:31 ET），再核 **89.68**（11:34 ET；周一日常收 89.89）。黄金主采集 **3,802.2**（11:31 ET），再核 **3,802.3**（11:34 ET；周一日常收 3,784.8）。
- **价量单独不够抬。**

---

## 2. 持仓公司（本窗）

主采集 **11:41 ET** 相对周一官方收；括号内为 **11:44 ET** 再核。价量单独不够抬。盘前已 SHORT 的 SPCX 8-K 不在本窗，本档标续。

- **IBKR（续）：** 本窗 EDGAR 无新申报（data.sec.gov 最近一条仍为 12/02 Form 4；另直接读取最近 12 条复核）。IBKR IR 新闻稿列表（?f=pressReleases）与 events 页本档 200，可见文本与第一档相同；IR 首页本档 **403**。媒体 Google News 10:49 ET 高盛会议回顾、11:10 / 11:20 ET 目标价类稿，只作线索。周二 RTH 主采集 **76.38**（11:41 ET，约 **+0.82%**），再核 **76.49**（11:44 ET，约 **+0.96%**）。日内高/低 **77.58 / 76.01**，成交量约 **79 万**。价量不够抬。
- **INTC（续）：** 本窗 EDGAR 无新申报（最近一条仍为 11/16 13F-HR）。intc.com 新闻稿列表可见文本与第二档相同；intel.com 新闻室本档 **403**。Yahoo 本窗 10:44 / 10:45 / 11:23 ET 为评论类稿，只作线索。周二 RTH 主采集 **54.37**（11:41 ET，约 **−2.28%**），再核 **54.47**（11:44 ET，约 **−2.10%**）。日内高/低 **56.376 / 54.08**，成交量约 **3,034 万**。Yahoo 自身 `chg_pct` 不是周一官方收分母，不采用。价量单独不够抬。
- **NOK（续）：** 本窗 EDGAR 无新 6-K（最近一条仍为 12/01 6-K）。Nokia 威胁情报页本档由 403 恢复 200，顶部新增列表项「08 Dec 2026 - Changes in Nokia Corporation's own shares」，即第二档已只记的激励计划例行交割公告（17:00 EET = 10:00 ET），标续，不重抬。Nokia 新闻室可见文本与第二档相同。周二 RTH 主采集 **7.83**（11:41 ET，约 **+1.03%**），再核 **7.84**（11:44 ET，约 **+1.16%**）。日内高/低 **7.88 / 7.72**，成交量约 **2,485 万**。价量单独不够抬。
- **SPCX（续）：** 盘前已记、12/07 盘前已 SHORT 的 8-K Item 8.01（2026-12-07 07:28:24 ET，`0001628280-26-077534`）**不在本窗**；data.sec.gov 最近一条仍为该 8-K。SpaceX IR 首页可见文本与第二档相同；Trump Account 官方 PDF Last-Modified 仍为 **Wed, 25 Nov 2026 19:15:25 GMT**。本窗媒体：Yahoo 11:08 / 11:15 ET 及 Google News 11:15 ET Deutsche Bank「Tesla 合并谈判破裂利好 SpaceX」、10:42 ET、Google News 11:26 ET「Starship 2027 年 1 月从佛罗里达发射」。均无对应新的 IR/8-K，只作线索。周二 RTH 主采集 **130.92**（11:41 ET，约 **+2.12%**），再核 **130.94**（11:44 ET，约 **+2.14%**）。日内高/低 **132.59 / 127.99**，成交量约 **3,445 万**。价量单独不够抬。

**持仓四只本窗 EDGAR 申报 0；无新的持仓官方硬事件。**

---

## 3. 选股摘记（不构成持仓短推）

- 本窗 EDGAR 脚本窗（10:38–12:30 ET）命中 8，均不在第一档/第二档 accession 列表中（本窗新见）：
  - JPM 424B2 例行定价补充 ×6，只记不抬：
    - 10:43 ET `0001918704-26-038651` PRELIMINARY PRICING SUPPLEMENT
    - 10:47 ET `0001213900-26-127509` PRICING SUPPLEMENT
    - 10:47 ET `0001918704-26-038652` PRELIMINARY PRICING SUPPLEMENT
    - 10:49 ET `0001918704-26-038653` PRELIMINARY PRICING SUPPLEMENT
    - 10:50 ET `0001213900-26-127510` PRICING SUPPLEMENT
    - 10:56 ET `0001918704-26-038655` PRELIMINARY PRICING SUPPLEMENT
  - **GFI（金田黄金，选股，不是持仓）6-K ×2：**
    - 11:24:07 ET `0001628280-26-077856`：Northern Star 董事会拒绝就 Gold Fields 改进后的非约束性、指示性、附条件收购提议进行接触；Gold Fields 表示正在考虑对方回应，并续展警示（cautionary）。
    - 11:30:02 ET `0001628280-26-077858`：**Gold Fields 撤回**对 Northern Star 的改进提议并书面通知对方，同时撤回警示。
    GFI 不在持仓中，属选股侧并购提议撤回，只记不抬；周二 RTH 再核 **38.48**（11:44 ET，约 **+2.45%**；周一日常收 37.56）。
- **AES（选股只记，不是持仓）：** 本档 Yahoo 仍无周一/周二 1 分钟棒；不得把 2026-12-04 09:33 ET **15.04** 写成今日盘中现价。
- 选股再核 **11:44 ET**，相对各自周一日常收（不是持仓短推）：下跌 SMR 约 **−5.56%**、BE 约 **−5.54%**、SNDK 约 **−3.64%**、NBIS 约 **−3.37%**、TSLA 约 **−3.36%**、AMD 约 **−2.53%**、OKLO 约 **−2.48%**、CEG 约 **−2.43%**；上涨 GFI 约 **+2.45%**、MSFT 约 **+2.24%**、SPCX 约 **+2.14%**、META 约 **+1.72%**、DELL 约 **+1.71%**、AMZN 约 **+1.52%**。价量单独不够抬。

---

## 4. 推送判断

- material_new_holding_event = **false**（持仓四只本窗 EDGAR 0；SPCX 8-K 已在 12/07 盘前 SHORT，本窗无新的官方后续；IBKR / INTC / NOK 无本窗新的 8-K/6-K/IR 硬事件；NOK 自有股例行公告标续；盘中涨跌与媒体转述单独不够抬）
- major_macro = **true**（**本窗新见 Atlanta Fed GDPNow 2026:Q4 由 3.1% 下调至 1.6%**：专页 Updated December 08, 2026 / Next update December 09, 2026，RSS 评论 11:14 ET，幻灯片 Last-Modified 10:59:41 ET；按 11/25 第四档、12/01 第三档 GDPNow 改点 SHORT 先例抬升。Fed RSS 本窗 0，FOMC 12/08–12/09 会议进行中，决议在 12/09；财政部 sb0707 / OFAC sb0706 / 劳工部 401(k) 最终规则标续；FR 12/08 PI 111→114 为 11:15 ET 例行/纪念性总统文件与会议通知，只记不抬）
- should_push_user = **true**（无新的持仓硬事件，但有新的重大官方宏观打印 → **SHORT**，短推峰哥：文字 + 语音）
- wake_parent = **true**
- 短推文字（简体中文）：亚特兰大联储官网今天更新了2026年第四季度GDPNow即时估计：读数为1.6%，较12月1日的3.1%下调1.5个百分点，更新日期是12月8日，下次更新日改为12月9日。上一档（盘中第二档，约10:46 ET）该页仍为3.1%，并标注下次更新为12月8日。官方RSS评论（美东11:14）称，近期普查局、劳工统计局、经济分析局与ISM数据发布后，四季度实际个人消费支出增速现估值由3.3%降至2.5%，私人国内投资增速现估值由15.6%降至11.1%。这是模型现估值，不是联储官方预测，也不是FOMC利率决议。FOMC 12月8日至9日两日会议仍在进行，决议与新闻发布会在9日。持仓四只本窗未见新的8-K或官网硬声明。选股金田黄金（GFI）提交两份6-K，撤回对Northern Star的收购提议，只记不抬。
- 语音稿：亚特兰大联储官网今天更新了二零二六年第四季度的即时经济增速估计，读数是百分之一点六，比十二月一日的百分之三点一下调了一个半百分点。更新日期是十二月八日，下次更新改到十二月九日。上一档这个页面还是百分之三点一，并写明下次更新是十二月八日。官方评论说，近期几项数据发布后，第四季度个人消费和私人国内投资的现估值都下调了。这是模型现估值，不是美联储的官方预测，也不是利率决议。联邦公开市场委员会十二月八日到九日的两天会议还在进行，决议在九日。持仓的四只股票，这一窗没有新的公司正式公告，也没有新的官网硬声明。选股里的金田黄金撤回了对北方之星的收购提议，只记录，不单独提醒。
- 盘中提示（不构成额外短推）：今日 **FOMC 12/08–12/09** 两日会议进行中，决议与新闻发布会在 **12/09**；GDPNow 下次更新 **12/09**；BLS 12/10 08:30 ET CPI。本档只做盘中新闻第三档。

---

### 数据源与方法备注

- 触发 2026-12-08T16:38:50.193Z ≈ 11:38:50 ET / 2026-12-09 00:38:50 HKT，较 :34 约晚 290.193 秒，**OBS-036 勿改 cron**。
- Finnhub：本档无密钥文件，未跑 company-news / general / quote，不伪造计数。
- EDGAR 抽查（data.sec.gov，10:38–12:30 ET 12/08，受理时间转到 ET）：持仓 IBKR/INTC/NOK/SPCX **0** 条新申报（另直接读取四只 submissions 最近 12 条复核）。选股侧本窗 JPM 424B2 ×6（10:43–10:56 ET）+ GFI 6-K ×2（11:24、11:30 ET），全部为本窗新见。命中 8 条，读取 67/67，缺失 0、错误 0。
- 官方抓取主日志 **152** 行（200×70、403×35、404×44、500×2、400×1）；去重 URL **145**（200×67、403×31、404×44、500×2、400×1）。GDPNow 专页、RSS、幻灯片与模型表均已更新（见宏观第 1 条）。SpaceX 官方 PDF Last-Modified 未变。
- 个股周二盘中以 1 分钟 includePrePost 的 RTH 棒为准；对照分母为周一 12/07 官方收 IBKR 75.76 / INTC 55.64 / NOK 7.75 / SPCX 128.20。不采用 Yahoo `chg_pct`。持仓股数为 10/10 快照。BRK.B 按 BRK-B，79/79。67 只中 66 只有周二 RTH 1 分钟棒。本档主采集与再核分别另存 quotes_primary.json / quotes_recheck.json，未互相覆盖。
- 未改 cron、未合并 main、未下单、密钥未写入仓库或报告。`intraday_runs` 记为 153。

生成：2026-12-09 约 00:50 HKT · #134 盘中新闻第三档（定时·部分降级·三台离线不硬连·持仓快照·关注暂不可用·选股本地副本未现场复核·无 Finnhub·EDGAR 67/67 持仓 0·GDPNow 3.1%→1.6% 本窗新见·SHORT）

---

# 盘中新闻（持仓+选股+关注）· 2026-12-08 周二第二档（常规完整交易日）

> 降级说明：ListMachines 本档再查：Mac mini（machineId 072d4fa3-50eb-4a0a-9cbe-791dc8dec7e5）**离线**，MacBook（machineId 6720f21c-8259-4c20-8b58-44e78fdb6418）**离线**，iPhone Duo（machineId 5b285246-18d4-4dfa-a0bc-b02f24f652f6）**离线**。三台离线，**未硬连、未 SSH、未重建 /tmp/asst_get.py**，亦未使用 IBKR MCP。持仓股数沿用 **2026-10-10 05:07 HKT** 快照（IBKR 3.5761 / INTC 401 / NOK 11010 / SPCX 1，STK；无期权行）；**不能把读不到的实盘持仓当成已清仓**；快照后若有成交，股数可能不准。选股 64 只为本地副本（generated_at 2026-10-04T21:09:08+08:00，sha256 `dad4b148699bfd8cf231ba7a05257e34f2fe761fb0edb6b197fbc082f4860a40`），**本档未现场复核**。Mac mini 35 只名单（sha256 `76bec485…`）**不用**。关注列表 **暂不可用**；不以 2026-11-25 05:20 HKT 缓存当作本档已读，亦不计入新票。股票池去重 **67**（4 持仓 + 64 选股 − 重叠 SPCX）。Finnhub：**本盒无密钥文件**（/tmp/finnhub_key.txt 不存在；三台离线，未从钥匙串或 git 历史取回），**未跑** company-news / general / quote，不伪造计数；本档新闻以 **EDGAR + 公开宏观官网** 为准，媒体只作线索。Yahoo 1 分钟 includePrePost（BRK.B 按 `BRK-B`）本档 **79/79**（既有 67+11，另加 `^VIX3M` 交叉核对）。本档为盘中，持仓与主要指数均有 **周二 RTH 1 分钟成交**（主采集最后棒约 **10:42 ET**，再核约 **10:44–10:45 ET**）；**不能把第一档约 09:38/09:41–09:42 ET 的价写成现价**。**对照分母用周一 2026-12-07 官方收**：IBKR **75.76**、INTC **55.64**、NOK **7.75**、SPCX **128.20**。**不用** Yahoo 打印的 `chg_pct`（例如 INTC 打印 −13.14%，分母不是周一官方收）。67 只中 **66** 只有周二 RTH 1 分钟棒；**AES 仍无周一/周二 1 分钟棒**，可见最后仍为 2026-12-04 **09:33 ET 15.04**，**不能把该时间戳当成今日盘中现价**。期货/原油/黄金主采集最后棒约 **10:31–10:32 ET**，再核约 **10:34–10:35 ET**；**^TNX / ^VIX / ^VIX3M** 主采集 **10:27 ET**、再核 **10:30 ET**。这些棒早于现金指数再核 10:45 ET，**不把它们写成现金盘中现价，也不用更晚的价填补**。EDGAR **67/67**，脚本窗 09:38–11:30 ET 命中 13（全部为 JPM 例行 424B2，均不在第一档 accession 列表中），持仓 0。官方页主日志合计 **200×69、403×38、404×41、500×3、400×1（共 152 行）**；去重 URL **145**（200×66、403×34、404×41、500×3、400×1）。另抓财政部 sb0706 / sb0707 详情 200、sb0708 404；劳工部 ebsa20261208 详情 **403**。BLS 官网本档全部 **403**；劳工部新闻列表与 ETA 列表本档由第一档 200 变为 **403**；IBKR IR 新闻稿列表/press-releases、IBKR events、intel.com 新闻室、Nokia about-us 新闻室、Nokia 威胁情报页本档亦为 **403**，不把 403 页编成事实。本窗无新的持仓硬事件，亦无尚未记录且够抬的重大官方宏观新印发，故 **SILENT**。

模式：**盘中新闻**（定时约 22–23 与 0–3 点 :34 HKT 第二档；timing exact / lateMinutes 0）· 运行时刻约 2026-12-08 23:40–23:48 HKT / 10:40–10:50 ET
触发：2026-12-08T15:39:58.237Z ≈ 10:39:58 ET / 23:39:58 HKT，较计划点 23:34 HKT / 10:34 ET（15:34:00Z）约晚 **358.237 秒（5 分 58 秒）**，仍属盘中第二档（约 22–23 点 :34 HKT 的第二档），**OBS-036 / SUG-021 勿改 cron**。
窗口：12/08 约 **09:38/09:42 ET → 约 10:40 ET（本档采集时刻）**（第一档窗口止于约 09:38/09:42 ET；本档 EDGAR 脚本窗 09:38–11:30 ET；官方页抓取约 23:42–23:44 HKT / 10:42–10:44 ET；GDPNow 再核约 23:46 HKT / 10:46 ET；行情主采集约 10:42 ET / 23:43 HKT，再核约 10:44–10:45 ET / 23:45 HKT。已在第一档/盘前报过的事项标续，不重抬）。12/08 为**完整常规交易日**，09:30 ET 已开市，16:00 ET 尚未收盘。

行情口径：**2026-12-08 周二为常规完整交易日，不是休市，也不是提前收盘日**。官方日历本档再核：[NYSE hours-calendars](https://www.nyse.com/markets/hours-calendars) 200，假期表未列 12/08，近期为 **12/24 周四提前收盘**、**12/25 周五圣诞节休市**；[Nasdaq holiday schedule](https://www.nasdaq.com/market-activity/stock-market-holiday-schedule) 200，同：12/24 Early Close 1:00 p.m.、12/25 Closed。Nasdaq Trader 日历页本档 HTTP 500，未采用。

上一成功档：2026-12-08 盘中新闻第一档（ok_degraded SILENT），报告 `reports/2026-12-08/intraday-news.md`，report `a6b5e92` / state body `6de9395` / tip body `a808054` / tip `e32b03a` / tip record `066191c`。`intraday_runs` 本档由 151 记为 **152**。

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

1. **本窗新见 · 只记不抬 · 财政部「Remarks from Secretary of the Treasury Scott Bessent on Operation Economic Outcast」：** 财政部新闻列表本档相对第一档新增一条「December 8, 2026 / Statements & Remarks / Remarks from Secretary of the Treasury Scott Bessent on Operation Economic Outcast」，[sb0707](https://home.treasury.gov/news/press-releases/sb0707/) 详情 200，页内时间 **2026-12-08T15:30:00Z = 10:30 ET**（23:30 HKT），在本窗内；sb0708 404。正文为「As prepared for delivery」演讲稿：回顾 Operation Economic Outcast 前 100 天对伊朗的经济孤立（伊朗「no oil on the water」、里亚尔贬值等），称财政部官员正与土耳其、巴基斯坦、欧洲、中亚对口协调，并提及本周制裁的非法航运网络与上周对 UBL 阿联酋分行的制裁。属已记 OFAC 制裁系列（sb0706）的**讲话续篇**，没有新的数据印发，不是 CPI / PPI / NFP / FOMC 决议级别，只记不抬 major_macro。
2. **续 · 财政部 OFAC「Operation Economic Outcast Targets Major Oil Network」（sb0706，09:30 ET）：** 第一档已只记，标续，不重抬。
3. **续 · 劳工部 401(k) 投资选择最终规则：** 第一档已只记。本档劳工部新闻列表与 ETA 列表均 **403**，详情 ebsa20261208 亦 **403**，未能再核；CNBC Top 10:12 ET 再转述「401(k) alternative asset rule issued by Labor Department…」。标续，只记不抬。
4. **续 · Atlanta Fed GDPNow：** 专页可见文本与第一档相同，仍为 **3.1%**，Fourth-Quarter GDPNow Estimate for 2026:Q4，**Updated: December 01, 2026**，**Next update: December 08, 2026**（约 23:46 HKT 再核仍同）。幻灯片 Last-Modified 仍为 **Tue, 01 Dec 2026 15:55:09 GMT**，模型表仍为 **Tue, 01 Dec 2026 16:13:58 GMT**。官网写的今日更新**仍未出现**，标续。
5. **续 · 联储 / FOMC：** Fed RSS（press_all / monetary / speeches）文件与第一档逐字节相同；press_all 最新仍为 **Fri, 4 Dec 2026 21:30 GMT** First Bancorp；讲话最新仍为 **Mon, 30 Nov 2026** Bowman；RSS 过滤本窗 **0** 条。12/08 货币/其他/执法/银行监管探测路径均为 **404**。Fed 12 月日历仍列 **FOMC 两日会议 December 8–9**，决议与新闻发布会在 **9 日**。媒体（Reuters 09:44 ET、StoneX 09:47 ET、Kiplinger 10:31 ET）为「等待明日决议」类稿，无对应官方新印发，只作线索。
6. **续 · 联邦公报与公众查阅：** 12/08 PI count 仍为 **111**（regular_filings_updated_at 仍 08:45 ET），文档集合与第一档相同（新增 0）；12/08 documents count 仍 **100**；12/07 PI **106**、documents **102** 不变。fr_newest 本档 200（第一档 403），最新 20 条均为 12/08 刊发的例行通知/规则/总统文件，只记不抬。
7. **续 · EIA NGS、H.4.1、BEA、白宫、USTR、NY Fed：** EIA 天然气库存 `ir.eia.gov/ngs/ngs.html` 与第一档逐字节相同（Released December 3, 2026，Next Release December 10, 2026，总量 **3,834** Bcf）；WPSR overview.pdf Last-Modified 仍 **Wed, 02 Dec 2026 14:35:26 GMT**；H.4.1 现行页 Release Date 仍 **December 03, 2026**；BEA 新闻/日程、白宫 news/actions/briefing、USTR 新闻、NY Fed news/nowcast 可见文本均与第一档相同。均标续。

指数与利率（不是持仓短推；对照周一 12/07 日K官方收）：
- 现金指数主采集约 **10:42 ET**：道指 **50,284.53**（约 **−0.27%**；周一收 50,420.61），标普 **7,210.47**（约 **−0.17%**；7,222.54），纳指 **23,829.30**（约 **+0.01%**；23,826.04）。
- 再核约 **10:45 ET**：道指 **50,262.12**（约 **−0.31%**），标普 **7,209.32**（约 **−0.18%**），纳指 **23,828.27**（约 **+0.01%**）。第一档再核约 09:42 ET 时三指数分别约 +0.27% / +0.44% / +0.71%，本档已回落。
- 期货主采集约 **10:32 ET**：YM=F **50,513**，ES=F **7,244.25**，NQ=F **26,624.75**。再核约 **10:35 ET**：YM=F **50,534**，ES=F **7,243**，NQ=F **26,603.5**。
- **^VIX** 主采集 **22.43**（10:27 ET），再核 **22.51**（10:30 ET）；**^VIX3M** 主采集 **23.19**（10:27 ET），再核 **23.24**（10:30 ET）。**不要把不同 VIX 序列混成同一根官方收。**
- **^TNX** 主采集 **5.000**（10:27 ET），再核 **5.000**（10:30 ET；周一日常收 5.004）。
- WTI（CL=F）主采集 **81.90**（10:32 ET），再核 **81.83**（10:35 ET；周一日常收 81.59）。布伦特（BZ=F）主采集 **90.09**（10:31 ET），再核 **90.00**（10:34 ET；周一日常收 89.89）。黄金主采集 **3,796.6**（10:32 ET），再核 **3,798.5**（10:35 ET；周一日常收 3,784.8）。
- **价量单独不够抬。**

---

## 2. 持仓公司（本窗）

主采集约 10:42 ET 相对周一官方收；括号内为 10:44–10:45 ET 再核。价量单独不够抬。盘前已 SHORT 的 SPCX 8-K 不在本窗，本档标续。

- **IBKR（续）：** 本窗 EDGAR 无新申报（data.sec.gov 最近一条仍为 12/02 Form 4）。IBKR IR 首页 200，可见文本与第一档相同，仍可见 **December 1, 2026** 月度经纪指标；IBKR 新闻稿列表（investors 两个路径）与 events 页本档 **403**，未能再核。媒体 Google News 10:31 ET「Interactive Brokers Group, Inc. (IBKR) Presents at Goldman Sachs 2026 U.S. Financial Services Conference - Slideshow」为会议幻灯片转载，无对应新 8-K，只作线索。周二 RTH 主采集 **76.41**（10:42 ET，约 **+0.86%**），再核 **76.32**（10:44 ET，约 **+0.74%**）。再核所见日内高/低 **77.58 / 76.15**，成交量约 **58.5 万**。价量不够抬。
- **INTC（续）：** 本窗 EDGAR 无新申报（最近一条仍为 11/16 13F-HR）。intc.com 新闻稿列表可见文本与第一档相同；intel.com 新闻室本档 **403**。Yahoo 本窗 09:45 / 10:00 / 10:05 ET 三条为市场预测与合作伙伴稿，只作线索。周二 RTH 主采集 **54.325**（10:42 ET，约 **−2.36%**），再核 **54.495**（10:44 ET，约 **−2.06%**）。再核所见日内高/低 **56.376 / 54.23**，成交量约 **2,247 万**。Yahoo 自身 `chg_pct` 不是周一官方收分母，不采用。价量单独不够抬。
- **NOK（续；本窗新见例行交易所公告，只记不抬）：** 本窗 EDGAR 无新 6-K（data.sec.gov 最近一条仍为 12/01 6-K）。Yahoo 10:00 ET / Google News 10:09 ET 转载 Nokia 交易所公告「Changes in Nokia Corporation's own shares」（**8 December 2026 at 17:00 EET = 10:00 ET**）：公司持有的 **2,595,913** 股自有股无偿转让给股权激励计划参与者，转让后自有股 **77,718,746** 股。属例行激励计划交割公告，无对应新 6-K，只记不抬。Nokia 新闻室（nokia.com/newsroom）可见文本与第一档相同；about-us 新闻室与威胁情报页本档 **403**。周二 RTH 主采集 **7.73**（10:42 ET，约 **−0.26%**），再核 **7.74**（10:44 ET，约 **−0.13%**）。再核所见日内高/低 **7.88 / 7.72**，成交量约 **1,484 万**。价量单独不够抬。
- **SPCX（续）：** 盘前已记、12/07 盘前已 SHORT 的 8-K Item 8.01（2026-12-07 07:28:24 ET，`0001628280-26-077534`）**不在本窗**；data.sec.gov 最近一条仍为该 8-K。SpaceX IR 首页可见文本与第一档相同；Trump Account 官方 PDF Last-Modified 仍为 **Wed, 25 Nov 2026 19:15:25 GMT**。本窗媒体：Yahoo 09:46 ET「SpaceX Among Firms Targeted by Top House Democrat Over Data Centers」、09:51 / 10:03 / 10:06 ET 及 Google News 09:57 / 10:32 ET 多条 Tesla–SpaceX 合并谈判终止回顾、10:20 ET「SpaceX (SPCX) Receives a Buy from Jefferies」、10:31 ET Barchart「Mark Your Calendars for December 9」。均无对应新的 IR/8-K，只作线索。周二 RTH 主采集 **130.833**（10:42 ET，约 **+2.05%**），再核 **131.08**（10:45 ET，约 **+2.25%**）。再核所见日内高/低 **132.59 / 127.99**，成交量约 **2,640 万**。价量单独不够抬。

**持仓四只本窗 EDGAR 申报 0；无新的持仓官方硬事件。**

---

## 3. 选股摘记（不构成持仓短推）

- 本窗 EDGAR 脚本窗（09:38–11:30 ET）命中 13，全部为 JPM 例行 424B2，且均不在第一档 accession 列表中（本窗新见）：
  - 09:39 ET `0001918704-26-038632` PRELIMINARY PRICING SUPPLEMENT
  - 09:51 ET `0001918704-26-038633` PRICING SUPPLEMENT
  - 09:52 ET `0001918704-26-038634` PRICING SUPPLEMENT
  - 09:53 ET `0001918704-26-038635` PRICING SUPPLEMENT
  - 09:53 ET `0001918704-26-038636` PRICING SUPPLEMENT
  - 09:55 ET `0001918704-26-038637` PRICING SUPPLEMENT
  - 09:56 ET `0001918704-26-038638` PRICING SUPPLEMENT
  - 09:57 ET `0001918704-26-038640` PRICING SUPPLEMENT
  - 09:57 ET `0001918704-26-038641` PRICING SUPPLEMENT
  - 10:22 ET `0001213900-26-127505` PRICING SUPPLEMENT
  - 10:24 ET `0001918704-26-038648` PRELIMINARY PRICING SUPPLEMENT
  - 10:33 ET `0001918704-26-038649` PRELIMINARY PRICING SUPPLEMENT
  - 10:37 ET `0001918704-26-038650` PRELIMINARY PRICING SUPPLEMENT
  例行定价补充，只记不抬。
- **AES（选股只记，不是持仓）：** 本档 Yahoo 仍无周一/周二 1 分钟棒；不得把 2026-12-04 09:33 ET **15.04** 写成今日盘中现价。
- 选股再核约 10:44–10:45 ET，相对各自周一日常收（不是持仓短推）：下跌 BE 约 **−5.75%**、SMR 约 **−5.09%**、SNDK 约 **−5.06%**、NBIS 约 **−3.86%**、JPM 约 **−2.84%**、OKLO 约 **−2.70%**、AMD 约 **−2.60%**、TSLA 约 **−2.53%**；上涨 GFI 约 **+2.74%**、MSFT 约 **+1.95%**、META 约 **+1.14%**、AMAT 约 **+1.00%**。价量单独不够抬。

---

## 4. 推送判断

- material_new_holding_event = **false**（持仓四只本窗 EDGAR 0；SPCX 8-K 已在 12/07 盘前 SHORT，本窗无新的官方后续；IBKR / INTC 无本窗新的 8-K/IR 硬事件；NOK 本窗新见的「自有股变动」为激励计划例行交割公告，无新 6-K，只记不抬；盘中涨跌与媒体转述单独不够抬）
- major_macro = **false**（本窗新见财政部 sb0707 Bessent 讲话稿 10:30 ET，为已记 OFAC 制裁系列续篇，非数据印发，只记不抬；第一档已只记的 OFAC sb0706 与劳工部 401(k) 最终规则标续；GDPNow 3.1% / Updated Dec 01 / Next Dec 08 仍未更新，续；Fed RSS 本窗 0，FOMC 12/08–12/09 会议进行中，决议在 12/09；FR 12/08 PI 仍 111 且集合不变，续）
- should_push_user = **false**（无新的持仓硬事件，亦无新的重大宏观 → **SILENT**，不短推，不发「无变化」填充）
- wake_parent = **false**
- 本档只做盘中新闻第二档。盘中提示（不构成额外短推）：今日 **FOMC 12/08–12/09** 两日会议进行中，决议与新闻发布会在 **12/09**；GDPNow 官网写今日更新，本档仍未出现；BLS 12/10 08:30 ET CPI。

---

### 数据源与方法备注

- 触发 2026-12-08T15:39:58.237Z ≈ 10:39:58 ET / 23:39:58 HKT，较 :34 约晚 358.237 秒，**OBS-036 勿改 cron**。
- Finnhub：本档无密钥文件，未跑 company-news / general / quote，不伪造计数。
- EDGAR 抽查（data.sec.gov，09:38–11:30 ET 12/08，受理时间转到 ET）：持仓 IBKR/INTC/NOK/SPCX **0** 条新申报（另直接读取四只 submissions 最近 12 条复核）。选股侧本窗仅 JPM 424B2 ×13，全部为本窗新见。命中 13 条，读取 67/67，缺失 0、错误 0。
- 官方抓取主日志 **152** 行（200×69、403×38、404×41、500×3、400×1）；去重 URL **145**（200×66、403×34、404×41、500×3、400×1）。与第一档相比：劳工部新闻列表/ETA 200→403，IBKR IR 新闻稿列表 200→403、press-releases 404→403、events 200→403，intel.com 新闻室 200→403，Nokia about-us 新闻室 404→403、威胁情报页 200→403，ISM 服务业 12 月页 200→404；fr_newest 403→200，劳工部 ui/data.pdf 403→200（内容为 12/03 当周初请，非本窗新印发）。GDPNow 幻灯片/模型表头 Last-Modified 未变。SpaceX 官方 PDF Last-Modified 未变。
- 个股周二盘中以 1 分钟 includePrePost 的 RTH 棒为准；对照分母为周一 12/07 官方收 IBKR 75.76 / INTC 55.64 / NOK 7.75 / SPCX 128.20。不采用 Yahoo `chg_pct`。持仓股数为 10/10 快照。BRK.B 按 BRK-B，79/79。67 只中 66 只有周二 RTH 1 分钟棒。行情脚本再核时覆盖了主采集的 JSON，主采集数值取自主采集的文本输出（quotes_yahoo.out）。
- 未改 cron、未合并 main、未下单、密钥未写入仓库或报告。`intraday_runs` 记为 152。

生成：2026-12-08 约 23:48 HKT · #134 盘中新闻第二档（定时·部分降级·三台离线不硬连·持仓快照·关注暂不可用·选股本地副本未现场复核·无 Finnhub·EDGAR 67/67 持仓 0·SILENT）

---

# 盘中新闻（持仓+选股+关注）· 2026-12-08 周二第一档（常规完整交易日）

> 降级说明：ListMachines 本档再查（约 **22:44 HKT 2026-12-08**）：Mac mini（machineId 072d4fa3-50eb-4a0a-9cbe-791dc8dec7e5）**离线**，MacBook（machineId 6720f21c-8259-4c20-8b58-44e78fdb6418）**离线**，iPhone Duo（machineId 5b285246-18d4-4dfa-a0bc-b02f24f652f6）**离线**。三台离线，**未硬连、未 SSH、未重建 /tmp/asst_get.py**，亦未使用 IBKR MCP。持仓股数沿用 **2026-10-10 05:07 HKT** 快照（IBKR 3.5761 / INTC 401 / NOK 11010 / SPCX 1，STK；无期权行）；**不能把读不到的实盘持仓当成已清仓**；快照后若有成交，股数可能不准。选股 64 只为本地副本（generated_at 2026-10-04T21:09:08+08:00，sha256 `dad4b148699bfd8cf231ba7a05257e34f2fe761fb0edb6b197fbc082f4860a40`），**本档未现场复核**。Mac mini 35 只名单（sha256 `76bec485…`）**不用**。关注列表 **暂不可用**；不以 2026-11-25 05:20 HKT 缓存当作本档已读，亦不计入新票。股票池去重 **67**（4 持仓 + 64 选股 − 重叠 SPCX）。Finnhub：**本盒无密钥文件**（/tmp/finnhub_key.txt 不存在；三台离线，未从钥匙串或 git 历史取回），**未跑** company-news / general / quote，不伪造计数；本档新闻以 **EDGAR + 公开宏观官网** 为准，媒体只作线索。Yahoo 1 分钟 includePrePost（BRK.B 按 `BRK-B`）本档 **79/79**（既有 67+11，另加 `^VIX3M` 交叉核对，不把不同 VIX 序列混成同一根官方收）。本档已开盘，持仓与主要指数均有 **周二 RTH 1 分钟成交**（主采集最后棒约 **09:38 ET**，再核约 **09:41–09:42 ET**）。**对照分母用周一 2026-12-07 官方收**（收盘后区间再核）：IBKR **75.76**、INTC **55.64**、NOK **7.75**、SPCX **128.20**。**不用** Yahoo 打印的 `chg_pct`（例如 INTC 主采集打印 −10.89%、再核 −11.53%，分母不是周一官方收）。67 只中 **66** 只有周二 RTH 1 分钟棒；**AES 仍无周一/周二 1 分钟棒**，可见最后仍为 2026-12-04 **09:33 ET 15.04**，**不能把该时间戳当成今日盘中现价**。期货/原油/黄金主采集最后棒约 **09:28 ET**（开盘前），再核约 **09:32 ET**；**^TNX** 主采集 **09:23 ET**、再核 **09:27 ET**；**^VIX** 主采集 **09:23 ET**、再核 **09:25 ET**。这些棒早于现金指数再核 09:42 ET，**不把它们写成现金盘中现价，也不用更晚的价填补**。EDGAR **67/67**，命中 5（全部为 JPM 例行 424B2），持仓 0。官方页主日志合计 **200×74、404×42、403×33、500×2、400×1（共 152 行）**；去重 URL **145**（200×72、404×42、403×28、500×2、400×1）。另抓财政部 sb0706 详情 200、劳工部 ebsa20261208 详情 **403**。BLS 官网本档全部 **403**，不把 403 页编成事实；盘前已只记的生产率修订稿本档未再取 Internet Archive。本窗无新的持仓硬事件，亦无尚未记录且够抬的重大官方宏观新印发，故 **SILENT**。

模式：**盘中新闻**（定时约 22–23 与 0–3 点 :34 HKT 第一档；timing exact / lateMinutes 0）· 运行时刻约 2026-12-08 22:37–22:45 HKT / 09:37–09:45 ET
触发：2026-12-08T14:37:21.286Z ≈ 09:37:21 ET / 22:37:21 HKT，较计划点 22:34 HKT / 09:34 ET（14:34:00Z）约晚 **201.286 秒（3 分 21 秒）**，仍属盘中第一档（约 22–23 点 :34 HKT），**OBS-036 / SUG-021 勿改 cron**。
窗口：12/08 约 **08:35/08:50 ET → 约 09:38/09:42 ET**（盘前档窗口止于约 08:35/脚本截止 08:50 ET；盘前触发 2026-12-08T13:31:11.575Z，成稿约 21:46 HKT。本档触发 09:37:21 ET；行情主采集约 09:38 ET / 22:38 HKT，再核约 09:41–09:42 ET / 22:41–22:42 HKT；EDGAR 脚本窗 08:35–10:00 ET。已报事项标续，不重抬）。12/08 为**完整常规交易日**，09:30 ET 已开市，16:00 ET 尚未收盘。

行情口径：**2026-12-08 周二为常规完整交易日，不是休市，也不是提前收盘日**。官方日历沿用盘前档再核：[NYSE hours-calendars](https://www.nyse.com/markets/hours-calendars) 假期表未列 12/08，近期为 **12/24 周四提前收盘 13:00 ET**、**12/25 周五圣诞节休市**；[Nasdaq holiday schedule](https://www.nasdaq.com/market-activity/stock-market-holiday-schedule) 同：12/24 Early Close 1:00 p.m.、12/25 Closed，无 12/08 休市。Nasdaq Trader 日历页本档 HTTP 500，未采用。

上一成功档：2026-12-08 盘前新闻（ok_degraded SILENT），报告 `reports/2026-12-08/premarket-news.md`，report `627ca73` / state body `ab349d8` / tip body `26af5d6` / tip `d8c789b` / tip record `1bfa577`。`intraday_runs` 本档由 150 记为 **151**（盘前不改该计数）。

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

1. **续 · BLS 生产率和成本（修订）第三季度 2026，USDL 26-1763：** 盘前档已只记：08:30 ET 印发，非农商业部门劳动生产率三季度 **+4.9%**（初步 **+3.6%**），单位劳动力成本 **−2.0%**。BLS 官网本档仍 403，未再取存档，不重写数字。季度修订稿、非 CPI / PPI / NFP 级，盘前已「只记不抬」，本档标续，不抬。
2. **续 · Atlanta Fed GDPNow：** 专页仍为 **3.1%**，Fourth-Quarter GDPNow Estimate for 2026:Q4，**Updated: December 01, 2026**，**Next update: December 08, 2026**。幻灯片 Last-Modified 仍为 **Tue, 01 Dec 2026 15:55:09 GMT**，模型表仍为 **Tue, 01 Dec 2026 16:13:58 GMT**。官网写的今日更新**尚未出现**，标续。
3. **只记不抬 · 财政部 OFAC「Operation Economic Outcast Targets Major Oil Network」：** 详情页时间 **2026-12-08T14:30:00Z = 09:30 ET**，[sb0706](https://home.treasury.gov/news/press-releases/sb0706/)。新闻列表本档相对盘前档新增可见「December 8, 2026 / Operation Economic Outcast Targets Major Oil Network」。正文：OFAC 制裁为伊朗非法石油贸易提供便利的全球航运网络（Baranskyi network），并另将两艘运输伊朗石化/石油的船舶列为被冻结财产。属 Economic Outcast 制裁系列的续篇（列表仍可见 12/02 相关条目），不是 CPI / NFP / FOMC 一类数据印发。原油报价相对周一大致持平（见下），只记不抬 major_macro。
4. **只记不抬 · 劳工部 401(k) 投资选择最终规则：** 新闻列表本档新增可见「December 8, 2026 / US Department of Labor finalizes landmark investment selection rule for 401(k) plan fiduciaries」，摘要称今日发布最终规则，扩大超过 9,000 万美国人的潜在退休投资选项。盘前档同页未见该条。详情页 `ebsa20261208` 本档 **403**，未能读详情正文。CNBC Top **08:47 ET**「401(k) alternative asset rule issued by Labor Department to ease litigation risk for employers」为媒体转述。属监管最终规则，不是全国月度宏观数据打印点，只记不抬。
5. **只记不抬 · 联邦公报与公众查阅：** 12/07 documents count 仍为 **102**；12/07 PI count 仍为 **106**。12/08 documents count **100**，与盘前相同。**12/08 PI：盘前档 count 0 → 本档 count 111**，`regular_filings_updated_at` **2026-12-08T08:45:00.000-05:00**（08:45 ET）。可见条目为例行通知/规则（许可证、国家公园、SRO 拟议规则、FAA、信息收集等；类型 Notice 87 / Rule 16 / Proposed Rule 8），**不是**重大宏观印发，只记不抬。
6. **续 · 联储 / FOMC：** 本窗 Fed RSS（press_all / monetary / speeches）过滤后 **0** 条。press_all 最新仍为 **Fri, 4 Dec 2026 21:30 GMT** First Bancorp；讲话最新仍为 **Mon, 30 Nov 2026** Bowman。12/08 货币/其他/执法/银行监管探测路径均为 **404**。Fed 12 月日历仍列 **FOMC 两日会议 December 8–9**，新闻发布会 **2:30 p.m.** 在 **9 日**。会议今天开始本身**不是**决议印发。CNBC Economy 09:32 ET「Fed survey: After a December hike…」为媒体调查，无对应官方新印发，只记不抬。
7. **续 · EIA NGS、H.4.1：** EIA 天然气库存仍为截至 November 27, 2026 当周，Released December 3, 2026，Next Release December 10, 2026；总量 **3,834** Bcf。`ir.eia.gov/ngs/ngs.html` Last-Modified 仍为 **Thu, 03 Dec 2026 14:36:41 GMT**。WPSR overview.pdf Last-Modified 仍为 **Wed, 02 Dec 2026 14:35:26 GMT**。H.4.1 现行页标题仍为 **December 03, 2026**。均标续。

指数与利率（不是持仓短推；对照周一 12/07 日K官方收）：
- 现金指数主采集约 **09:38 ET**：道指 **50,588.11**（约 **+0.33%**；周一收 50,420.61），标普 **7,252.40**（约 **+0.41%**；7,222.54），纳指 **23,982.06**（约 **+0.65%**；23,826.04）。
- 再核约 **09:42 ET**：道指 **50,554.71**（约 **+0.27%**），标普 **7,254.21**（约 **+0.44%**），纳指 **23,995.47**（约 **+0.71%**）。
- 期货主采集约 **09:28 ET**（开盘前）：YM=F **50,618**，ES=F **7,252.75**，NQ=F **26,597.75**。再核约 **09:32 ET**：YM=F **50,631**，ES=F **7,252.75**，NQ=F **26,634**。
- **^VIX** 主采集 **22.49**（09:23 ET），再核 **22.46**（09:25 ET）。周一 16:00 棒 **23.40**；Yahoo 周一 mon_daily / 16:14 盘后棒为 **23.26**。盘前引用收盘后区间再核周一收 23.42。**不要把这些 VIX 序列混成同一根官方收。** ^VIX3M 本档仍停在周一 16:00 **23.80**，未见周二棒。
- **^TNX** 主采集 **4.992**（09:23 ET），再核 **4.983**（09:27 ET；周一日常收 5.004）。
- WTI（CL=F）主采集 **81.57**（09:28 ET），再核 **81.64**（09:32 ET；周一日常收 81.59，周一 16:00 棒 81.25）。布伦特（BZ=F）主采集 **89.92**（09:28 ET），再核 **89.88**（09:32 ET；周一日常收 89.89，周一 16:00 棒 89.50）。黄金主采集 **3,806.8**（09:28 ET），再核 **3,804.6**（09:32 ET）。
- **价量单独不够抬。**

---

## 2. 持仓公司（本窗）

主采集约 09:38 ET 相对周一官方收；括号内为 09:41–09:42 ET 再核。价量单独不够抬。盘前已 SHORT 的 SPCX 8-K 不在本窗，本档标续。

- **IBKR（续）：** 本窗 EDGAR 无新申报。IR 首页与新闻稿列表可见正文与盘前档相同（二进制哈希不同，可见文本差 0）。月度经纪指标仍为 **December 1, 2026**。周二 RTH 主采集 **76.955**（09:38 ET，约 **+1.58%**），再核 **76.59**（09:41 ET，约 **+1.10%**）。再核所见日内高/低 **77.49 / 76.48**，成交量约 **13.0 万**。媒体 Google News 08:54 ET「BofA Adjusts Price Target on Interactive Brokers Group to $107 From $120」为券商目标价转述，无对应发行人 8-K/IR，只作线索。价量不够抬。
- **INTC（续）：** 本窗 EDGAR 无新申报。intc.com 新闻稿列表与盘前相同。intel.com 新闻室可见正文与盘前相同，最新可见仍为 **December 03, 2026** 条目。周二 RTH 主采集 **55.727**（09:38 ET，约 **+0.16%**），再核 **55.33**（09:41 ET，约 **−0.56%**）。再核所见日内高/低 **56.376 / 55.20**，成交量约 **684 万**。Yahoo 自身 `chg_pct` 不是周一官方收分母，不采用。价量单独不够抬。
- **NOK（续）：** 本窗 EDGAR 无新 6-K。威胁情报报告 JSON-LD `datePublished` 仍为 **2026-12-03T08:00:00+01:00**，`dateModified` 仍为 **2026-12-02T18:39:52+01:00**。新闻室可见正文与盘前相同。周二 RTH 主采集 **7.805**（09:38 ET，约 **+0.71%**），再核 **7.80**（09:42 ET，约 **+0.65%**）。再核所见日内高/低 **7.88 / 7.76**，成交量约 **354 万**。价量单独不够抬。
- **SPCX（续）：** 盘前已记、12/07 盘前已 SHORT 的 8-K Item 8.01（2026-12-07 07:28:24 ET，`0001628280-26-077534`）**不在本窗**，本档标续，不因同一申报再短推。SpaceX IR 首页与盘前哈希相同。Trump Account 官方 PDF Last-Modified 仍为 **Wed, 25 Nov 2026 19:15:25 GMT**。本窗媒体：Yahoo 09:21 ET「Market Chatter: SpaceX Plans LNG Supply Pipelines…」、09:10 ET Cathie Wood、Google News 09:05 ET 合并终止回顾。均无对应新的 IR/8-K，只作线索。周二 RTH 主采集 **130.14**（09:38 ET，约 **+1.51%**），再核 **130.53**（09:42 ET，约 **+1.82%**）。再核所见日内高/低 **131.077 / 127.99**，成交量约 **1,047 万**。价量单独不够抬。

**持仓四只本窗 EDGAR 申报 0；无新的持仓官方硬事件。**

---

## 3. 选股摘记（不构成持仓短推）

- 本窗 EDGAR 仅 JPM 例行 424B2 ×5：
  - 09:01 ET `0001213900-26-127476` PRICING SUPPLEMENT
  - 09:11 ET `0001213900-26-127480` PRELIMINARY PRICING SUPPLEMENT
  - 09:17 ET `0001193125-26-490309`
  - 09:30 ET `0001918704-26-038628` PRICING SUPPLEMENT
  - 09:31 ET `0001918704-26-038630` PRICING SUPPLEMENT
  只记不抬。盘前已记的 JNJ 8-K、JPM 8-K 5.02、AES EFFECT 等不在本窗，标续不重抬。
- **AES（选股只记，不是持仓）：** 本档 Yahoo 仍无周一/周二 1 分钟棒；不得把 2026-12-04 09:33 ET **15.04** 写成今日盘中现价。
- 选股再核约 09:41–09:42 ET，相对各自周一日常收（不是持仓短推）：下跌 SMR 约 **−3.70%**、NBIS 约 **−2.69%**、TSLA 约 **−2.66%**、BE 约 **−2.58%**、BEP 约 **−2.14%**、OKLO 约 **−2.00%**；上涨 MSFT 约 **+2.81%**、GFI 约 **+2.45%**、AMAT 约 **+2.35%**、META 约 **+2.16%**、UNH 约 **+2.12%**、NFLX 约 **+1.95%**。价量单独不够抬。

---

## 4. 推送判断

- material_new_holding_event = **false**（持仓四只本窗 EDGAR 0；SPCX 8-K 已在 12/07 盘前 SHORT，本窗无新的官方后续；IBKR / INTC / NOK 无本窗新的 8-K/6-K/IR 硬事件；开盘涨跌与媒体转述单独不够抬）
- major_macro = **false**（盘前已只记的 BLS 生产率修订标续；GDPNow 3.1% / Updated Dec 01 / Next Dec 08 尚未更新，续；FOMC 12/08–12/09 会议开始不是决议印发；本窗新见的财政部 OFAC 制裁续篇 09:30 ET 与劳工部 401(k) 最终规则为制裁/监管动作，不是 CPI/NFP/FOMC 级数据印发，只记不抬；12/08 PI 0→111 为例行通知，只记不抬）
- should_push_user = **false**（无新的持仓硬事件，亦无新的重大宏观 → **SILENT**，不短推，不发「无变化」填充）
- wake_parent = **false**
- 本档只做盘中新闻第一档。盘中提示（不构成额外短推）：今日 **FOMC 12/08–12/09** 两日会议进行中，决议与新闻发布会在 **12/09**；GDPNow 官网写今日更新，本档仍未出现；BLS 12/10 08:30 ET CPI。

---

### 数据源与方法备注

- 触发 2026-12-08T14:37:21.286Z ≈ 09:37:21 ET / 22:37:21 HKT，较 :34 约晚 201.286 秒，**OBS-036 勿改 cron**。
- Finnhub：本档无密钥文件，未跑 company-news / general / quote，不伪造计数。
- EDGAR 抽查（data.sec.gov，08:35–10:00 ET 12/08，受理时间转到 ET）：持仓 IBKR/INTC/NOK/SPCX **0** 条新申报。选股侧本窗仅 JPM 424B2 ×5。命中 5 条，读取 67/67，缺失 0、错误 0。
- 官方抓取主日志 **152** 行（200×74、404×42、403×33、500×2、400×1）；去重 URL **145**（200×72、404×42、403×28、500×2、400×1）。GDPNow 幻灯片/模型表头 Last-Modified 未变。SpaceX 官方 PDF Last-Modified 未变。
- 个股周二盘中以 1 分钟 includePrePost 的 RTH 棒为准；对照分母为周一 12/07 官方收 IBKR 75.76 / INTC 55.64 / NOK 7.75 / SPCX 128.20。不采用 Yahoo `chg_pct`。持仓股数为 10/10 快照。BRK.B 按 BRK-B，79/79。67 只中 66 只有周二 RTH 1 分钟棒。
- 未改 cron、未合并 main、未下单、密钥未写入仓库或报告。`intraday_runs` 记为 151。

生成：2026-12-08 约 22:45 HKT · #134 盘中新闻第一档（定时·部分降级·三台离线不硬连·持仓快照·关注暂不可用·选股本地副本未现场复核·无 Finnhub·EDGAR 67/67 持仓 0·SILENT）
