# 盘中新闻 · 2026-11-19（#134 · 模式：盘中定时 · 第一档 · 部分降级 · SHORT）

数据时间（美东）：**2026-11-19 约 08:38 ET – 约 09:43 ET**（港时约 **21:38 – 22:43 HKT**；本档触发 **2026-11-19T14:43:33.102Z ≈ 09:43:33 ET / 22:43:33 HKT**，较 :34 目标约 **晚 9 分 33 秒**；与 OBS-036 同类，**仍是盘中第一档，timing exact / lateMinutes 约 9，勿改 cron**；**周四盘中第一档**，含 09:30 ET 开盘后约 13 分钟；**美东冬令时 EST=UTC−5**。上档盘前已覆盖 11/18 约 16:20 – 11/19 约 08:38 ET，那段已报项本档标「续」，勿再抬。）
行情状态：文中价位、涨跌幅为 Yahoo Finance 公开页 / Finnhub quote 口径，**非** Gateway 持仓估值。个股与股指 Yahoo chart 取样约 **09:47 ET**（相对周三收盘）；股指期货与油价约 **09:37 ET**，VIX / 10 年期约 **09:32 ET**；Finnhub 持仓报价约 **09:48 ET** 作交叉核对。
上次运行：`premarket_news` = 2026-11-19T13:38:26.350Z（11/19 盘前，**SHORT** · BIS IFR 联邦公报正式刊登并即日生效，**本窗起点**）；`intraday_news` = 11/18 第六档 ~14:40 ET（**SHORT** · FOMC 纪要）；第五档 **SHORT**（巴尔讲稿）；`intraday_range` = 2026-11-19 05:00 HKT 收盘后区间（ok_degraded，基于 11/18 周三收盘、供 11/19 周四，**SILENT**）

数据源状态：
- MacBook ✅ **在线**（`6720f21c-…`，约 22:45 HKT `ListMachines`）：合天引擎 **8787** 在听（Python PID 2692），`/tmp/asst_get.py` HMAC 可读；IB Gateway **4001 未在听**，`status.connected=false`，`connectivity_state=disconnected`，`values_trustworthy=false`，`account_ready=false`，`/assistant/v1/positions=[]`。**不能把空持仓当成已清仓**。Mac mini ❌ **离线**（`072d4fa3-…`）→ **不要硬连**。持仓股数沿用 **2026-10-10 05:07 HKT** 快照（IBKR 3.5761 / INTC 401 / NOK 11010 / SPCX 1，STK；无期权行）；**快照后若有成交，股数可能不准**。
- 关注列表 ✅ **可读**（本档 MacBook HMAC `/assistant/v1/watchlist`；面板 follow 空，watch=NOK，NOK 已在持仓）。
- 选股：64 只，与 MacBook `/Users/yongqian/ibkr-engine/config/stock_picks.json` 及上档盘前 / 05:00 区间种子一致（sha256 `dad4b148…`，generated_at 2026-10-04）。宇宙去重 **67**。
- Finnhub ✅（本档从 MacBook 钥匙串 `ibkr-engine.finnhub-api-key` 在该机前台拉取；盒子 `CopyToBox /tmp` 被拒，**密钥未写入工作目录/仓库**）：company-news **67/67**、fail 0、calls **81**（67 只 + general 1 + 持仓/对照报价 13，无 429 补拉）；本窗命中 **32**；持仓窗内 **4**（INTC 2 / SPCX 2 / NOK 0 / IBKR 0；**genuine 发行人官方稿 0**，均为第三方 Yahoo 或板块误挂）；general **3**。源站公司新闻索引最晚约 **08:57 ET**，general 最晚约 **09:27 ET**，开盘后稍晚的 CNBC / 官网条目改由 RSS、新闻室与官方页补记。
- SEC EDGAR ✅ **67/67**（UA「ibkrAI research albert@example.com」；受理时间转 EST）：本窗命中 **16**，**持仓新申报 0**；全部为选股侧例行 424B（GOOGL 424B5 一份、JPM 424B2/424B3 十五份），见下。
- 补充：CNBC / Fed RSS（press_all / press_monetary 本窗无新货币政策声明；讲稿 RSS 本窗新条目即杰斐逊稿，见宏观第 1 条）、Yahoo Finance chart / 期货公开价（**BRK.B Yahoo 代码 404**，其余 **77/78** 成功）、Yahoo/Google News RSS、联邦公报 / 商务部 BIS、持仓官网新闻室、Conference Board 领先指标页。Exa 本档未用。`spacex.com/updates`、商务部新闻、英特尔 releases / newsroom.intel.com、IBKR IR 主页本档盒子 curl 为 **403**；CNBC 11/19 live updates / 日页 / 初请页 URL **404**（11/18 live 页 200）。领先指标官方页写明下次发布为 **11/19 10:00 ET**，本窗结束时尚未到点，**不预判**。

股票池：持仓 4 + 选股 64 + 关注 1，去重 **67**（重叠：持仓∩选股 SPCX；关注已在持仓 NOK；本档关注列表可读，watch=NOK）。

---

## 1. 宏观

1. **美联储副主席杰斐逊官网讲稿（09:25 ET 已挂出，本窗新官方文本，抬为 major_macro）**：盘前档探测 `jefferson20261119a.htm` 仍为 **404**，并按日历把 09:25 ET「Economic Shocks」讨论标为尚待、不预判。本档同一地址已为 **200**，讲稿 RSS `pubDate` 为 **Thu, 19 Nov 2026 14:25:00 GMT = 09:25:00 ET**，页底 Last Update：**November 19, 2026**。官方页：[Speech by Vice Chair Jefferson on economic shocks](https://www.federalreserve.gov/newsevents/speech/jefferson20261119a.htm) / [PDF](https://www.federalreserve.gov/newsevents/speech/files/jefferson20261119a.pdf)。标题 **《Monetary Policy amid Frequent and Complex Shocks》**；署名 Vice Chair Philip N. Jefferson；场合为国际货币基金组织与巴西央行会议 “A Quarter Century of Inflation Targeting in Latin America: Progress, Challenges, and the Road Ahead”，Brasilia。日历仍写 9:25 a.m. Discussion（虚拟）。脚注 1 写明：**文中观点是他个人的，不一定代表 FOMC 或美联储理事会同事**。正文要点（据官网全文）：近年冲击包括疫情、与地缘冲突相关的能源价格快速上升、贸易政策变化，以及技术突破；需区分需求冲击与供给冲击，并看冲击如何同时作用于充分就业与物价稳定双重使命。当冲击使产出缺口与通胀反向变动时存在权衡，**「与中东冲突相关的近期油价上涨」**是例子——能源价格冲击可能推高通胀、同时压制实际收入与需求。「当这一轮能源价格冲击发生时，美国通胀已经高于 2% 目标。如果通胀预期有脱锚风险，对通胀作出更强反应是必要的；如果物价压力受到控制，则审慎的做法可能是优先考虑就业的下行风险。」人工智能被写成供给与需求时点不同的冲击：需求侧，对技术的乐观正在推升数据中心、先进计算设备及相关产品的商业投资；供给侧，AI 可能自动化部分任务、增强另一些任务，从而提高生产率与潜在产出增速。**「目前，AI 建设正在对需求和通胀构成上行压力。未来，生产率提高可能在继续支持增长的同时对通胀构成下行压力。」** 结尾称能源、贸易与 AI 冲击同时展开，「对美国经济，我的目标是在保持稳固劳动力市场的同时恢复物价稳定。」这是副主席官网讲稿，**不是 FOMC 声明**（本窗货币政策 RSS 无新声明）；按与 11/18 第五档巴尔官网讲稿相同的口径，**抬为 major_macro 并短推**。
2. **BIS 临时最终规则 RIN 0694-AK50（续）**：联邦公报 11/19 正式刊登并即日生效，已在上档盘前 **SHORT**。本档联邦公报 API 仍能取到该条目，**续、不重抬**。
3. **初请失业金与费城联储制造业调查（续，只记不抬）**：劳工部初请 203,000、费城联储 11 月总体活动指数 20.9→6.3，已在盘前档核官方文本并只记不抬。本窗无新的官方修正打印，**续**。
4. **已 SHORT 的宏观（续）**：10 月 27–28 日 FOMC 纪要（11/18 第六档 SHORT）、巴尔 11/18 13:35 ET 官网讲稿（第五档 SHORT）、十月住房开工与许可 / 零售销售 / G.17 / EIA 周报 / GDPNow 3.2%（下次 11/25）/ Nowcast 仍无新的可引用打印 / 十月 PPI、CPI、NFP，一律标续。Fed press RSS 本窗 0 条新货币政策声明。GDPNow 页仍为 11/18 更新的 2026:Q4 **3.2%**，下次 **11/25**。
5. **今日尚待（不预判）**：Conference Board 美国领先指标官方页写明下次发布为 **2026-11-19 10:00 ET**，本窗结束时尚未到点。理事 Barr **14:15 ET** 在 FinRegLab 2026 AI Symposium 作人工智能讨论，讲稿页 `barr20261119a.htm` 本档仍 **404**。**不预判未公布内容**。
6. **期指 / 现货 / 波动 / 利率 / 油价**（Yahoo）：开盘后约 09:47 ET，标普 500 `^GSPC` 约 **7389.00（+0.89%）**，纳指 `^IXIC` 约 **24841.61（+1.69%）**，道指 `^DJI` 约 **50191.31（−0.01%）**。期货约 09:37 ET：`ES=F` 约 **7416.0（+1.03%）**，`NQ=F` 约 **27758.75（+2.10%）**，`YM=F` 约 **50335（+0.12%）**。VIX 约 **22.26（−9.36%，09:32 ET）**。WTI `CL=F` 约 **$83.76（+1.76%）**，Brent `BZ=F` 约 **$90.60（+1.60%）**。10 年期美债收益率 `^TNX` 约 **5.095%（+0.57%，09:32 ET）**。黄金期货 `GC=F` 约 **3711.7（−0.81%）**。CNBC 头条多为 Anthropic 上市首日与盘初涨跌榜；价量单独不够另抬。
7. **Anthropic 上市（媒体，只记不抬）**：CNBC 约 09:42 ET 等报道创始人敲钟、发行规模超过 810 亿美元。这是选股/市场事件与媒体数字，不是持仓发行人 8-K，也不是政府宏观打印；数字以发行文件与交易所披露为准，**不抬成 major_macro 或持仓硬事件**。盘前已记，本窗为开盘后续报。

---

## 2. 公司（并集命中）

### 持仓

1. **【持仓】INTC** · 本窗 **无 8-K、无新闻室新的 18A 客户官方稿**。英特尔官网新闻室仍可见 11/18 Microsoft Azure 合作稿与「AI Global Impact festival Winners」= **续**。Finnhub 持仓窗内 2 条，均为第三方 Yahoo（约 08:44 ET 芯片板块随 Anthropic 上市偏强；约 08:45 ET 「Even at $55… Do Not Buy」评论），**genuine 0**。Yahoo / Google News 本窗还有「foundry win / 18A」复述，仍是盘前已记的会议讲话媒体转述，不是本窗新闻室稿或 8-K，**续、不抬 material_new**。Yahoo 约 09:47 ET 报 **$59.08（+8.06%）**，日内高/低约 59.10 / 57.28；Finnhub 约 09:48 ET 报 58.88 / 前收 54.67（+7.70%）。价量 alone 不够抬。
2. **【持仓】SPCX** · 本窗 **无 8-K**。`spacex.com/updates` 本档盒子 curl **403**，无可引用新官方更新。Finnhub 持仓窗内 2 条（约 08:48 ET 马斯克再谈特斯拉–SpaceX 合并；约 08:54 ET 币安代币化 Anthropic 股票），均为第三方或误挂，**genuine 0**。马斯克合并相关媒体转述、已报的 $40B / Nvidia / Starshield / Qualcomm 等，均为 **续**。Yahoo 约 09:47 ET 报 **$143.53（+0.02%）**，日内高/低约 147.29 / 143.41；Finnhub 约 09:48 ET 报 143.59 / 前收 143.50（+0.06%）。价量 alone 不够抬。
3. **【持仓】NOK** · Finnhub 本窗 0 条，本窗无新申报。诺基亚新闻室本档 200，抽取文本未见可引用的 11/18–11/19 新官方稿。Yahoo 约 09:47 ET 报 **$7.78（+2.37%）**，日内高/低约 7.82 / 7.73；Finnhub 约 09:48 ET 报 7.79 / 前收 7.59（+2.64%）。价量 alone 不够抬。
4. **【持仓】IBKR** · Finnhub 本窗 0 条，本窗无新申报。IBKR 新闻页未见 11/18–11/19 新稿；IR 主页本档 403。Yahoo 约 09:47 ET 报 **$78.86（+3.15%）**，日内高/低约 79.04 / 78.12；Finnhub 约 09:48 ET 报 78.76 / 前收 76.45（+3.02%）。价量 alone 不够抬。

#### 选股 / 关注命中（摘要）

- **WMT（续）**：上调展望 / 三季报电商销售的媒体稿本窗仍在转发（Yahoo 约 08:39–09:34 ET）。盘前已记 CNBC 约 08:23 ET 报道，**续、不另抬**。Yahoo 约 09:47 ET 报 **$124.58（−2.19%）**。
- **Anthropic 上市相关**：大量挂在 NVDA / MSFT / WMT / SPCX 等第三方索引下，属市场与板块稿，不是持仓发行人官方声明。
- 关注列表本档可读，watch=NOK，无超出持仓的新关注代码。

### SEC EDGAR（11/19 约 08:38 ET – 约 09:55 ET）

读取 **67/67**，本窗命中 **16**，**持仓新申报 0**。全部为例行招股说明书补充：GOOGL **424B5** 一份（受理约 09:34 ET）；JPM **424B2 / 424B3** 十五份（约 08:52–09:40 ET，定价补充 / 初步定价补充）。无 8-K / 6-K / 10-Q / 新的持仓申报。

### 行情样本（Yahoo chart，约 09:47 ET；期货/油价约 09:37 ET；VIX / TNX 约 09:32 ET；相对周三收盘。Finnhub 持仓报价约 09:48 ET：IBKR 78.76、INTC 58.88、NOK 7.79、SPCX 143.59，与 Yahoo 最后一笔略有差异）

| 代码 | Yahoo | 涨跌 | 日内高/低 |
| --- | ---: | ---: | --- |
| IBKR | 78.86 | +3.15% | 79.04 / 78.12 |
| INTC | 59.08 | +8.06% | 59.10 / 57.28 |
| NOK | 7.78 | +2.37% | 7.82 / 7.73 |
| SPCX | 143.53 | +0.02% | 147.29 / 143.41 |
| NVDA | 157.20 | +4.13% | 158.13 / 152.55 |
| ^GSPC | 7389.00 | +0.89% | 7415.64 / 7373.77 |
| ^IXIC | 24841.61 | +1.69% | 24930.78 / 24775.70 |
| ^DJI | 50191.31 | −0.01% | 50454.81 / 50146.19 |

### 结论与推送

- `material_new_holding_event` = **false**（持仓四只本窗无发行人 8-K / 新的官网硬声明；EDGAR 持仓新申报 0；Finnhub 持仓窗内 4 条均为第三方媒体，genuine 0；INTC 18A 客户仍为前档已记的会议讲话媒体转述；Azure 官网稿已在前档记入；SPCX / NOK / IBKR 无新官方稿；价量单独不够抬。）
- `major_macro` = **true**（美联储副主席杰斐逊官网讲稿 `jefferson20261119a` 在本窗由盘前 404 转为 200，RSS 09:25 ET；个人观点，不是 FOMC 声明。BIS IFR、FOMC 纪要、巴尔讲稿已 SHORT 标续；初请失业金与费城联储已只记不抬；领先指标与 Barr 14:15 ET 讨论尚未公布，不预判。）
- 推送：**SHORT**（文字+语音）。本档部分降级原因见数据源状态（Gateway 未连、持仓快照、Mac mini 离线、Finnhub 公司新闻索引约停在 08:57 ET、部分官网 403、CNBC 11/19 live 页 404、Yahoo BRK.B 404）。

## 盘中 · 2026-11-19 约 10:35 ET（23:35 HKT Thu Nov 19）· 定时 · 盘中新闻 · 第二档 · 部分降级 · SILENT

数据时间（美东）：**2026-11-19 约 09:43 ET – 约 10:35 ET**（港时约 **22:43 – 23:35 HKT**；本档触发 **2026-11-19T15:35:53.143Z ≈ 10:35:53 ET / 23:35:53 HKT**，较 :34 目标约 **晚 1 分 53 秒**；与 OBS-036 同类，**仍是盘中第二档，timing exact / lateMinutes 约 2，勿改 cron**；**周四盘中第二档**；**美东冬令时 EST=UTC−5**。上档第一档已覆盖 11/19 约 08:38 – 约 09:43 ET，那段已报项本档标「续」，勿再抬。）
行情状态：文中价位、涨跌幅为 Yahoo Finance 公开页 / Finnhub quote 口径，**非** Gateway 持仓估值。个股与股指 Yahoo chart 取样约 **10:38 ET**（相对周三收盘）；股指期货与油价约 **10:26–10:28 ET**，VIX / 10 年期约 **10:23 ET**；Finnhub 持仓报价约 **10:40 ET** 作交叉核对。
上次运行：`intraday_news` = 11/19 第一档 ~09:43 ET（**SHORT** · 杰斐逊官网讲稿，**本窗起点**）；`premarket_news` = 2026-11-19T13:38:26.350Z（11/19 盘前，**SHORT** · BIS IFR 联邦公报正式刊登并即日生效）；`intraday_range` = 2026-11-19 05:00 HKT 收盘后区间（ok_degraded，基于 11/18 周三收盘、供 11/19 周四，**SILENT**）

数据源状态：
- MacBook ✅ **在线**（`6720f21c-…`，约 23:38 HKT `ListMachines`）：合天引擎 **8787** 在听（Python PID 2692），`/tmp/asst_get.py` HMAC 可读；IB Gateway **4001 未在听**，`status.connected=false`，`connectivity_state=disconnected`，`values_trustworthy=false`，`account_ready=false`，`/assistant/v1/positions=[]`。**不能把空持仓当成已清仓**。Mac mini ❌ **离线**（`072d4fa3-…`）→ **不要硬连**。持仓股数沿用 **2026-10-10 05:07 HKT** 快照（IBKR 3.5761 / INTC 401 / NOK 11010 / SPCX 1，STK；无期权行）；**快照后若有成交，股数可能不准**。
- 关注列表 ✅ **可读**（本档 MacBook HMAC `/assistant/v1/watchlist`；面板 follow 空，watch=NOK，NOK 已在持仓）。
- 选股：64 只，与 MacBook `/Users/yongqian/ibkr-engine/config/stock_picks.json` 及上档第一档 / 盘前 / 05:00 区间种子一致（sha256 `dad4b148…`，generated_at 2026-10-04）。宇宙去重 **67**。
- Finnhub ✅（本档从 MacBook 钥匙串 `ibkr-engine.finnhub-api-key` 在该机前台拉取；密钥未写入工作目录/仓库）：company-news **67/67**、fail 0、calls **81**（67 只 + general 1 + 持仓/对照报价 13，无 429 补拉）；本窗公司命中 **0**；持仓窗内 **0**（genuine 0）；general **1**。源站公司新闻索引本窗无条目（`company_index_max_et=None`），general 最晚约 **09:43 ET**（窗口起点一条路透），开盘后个股与宏观条目改由 Yahoo / CNBC RSS、新闻室与官方页补记。
- SEC EDGAR ✅ **67/67**（UA「ibkrAI research albert@example.com」；受理时间转 EST；读取至约 10:40 ET）：本窗命中 **7**，**持仓新申报 0**；全部为例行 424B / 144，见下。
- 补充：CNBC / Fed RSS（press_all / press_monetary / 讲稿本窗 **0** 条新货币政策声明或新讲稿；杰斐逊稿仍为上档已报条目）、Yahoo Finance chart / 期货公开价（**BRK.B Yahoo 代码 404**，其余 **77/78** 成功）、Yahoo/Google News RSS（Google News「Leading」查询本窗 0 条，改以 Conference Board 官网与新闻稿 PDF 为准）、联邦公报 / 商务部 BIS、持仓官网新闻室、Conference Board 领先指标官网与新闻稿 PDF。Exa 本档未用。`spacex.com/updates`、商务部新闻、英特尔 releases / newsroom.intel.com、IBKR 新闻页、特斯拉 IR、BLS 首页/日历本档盒子 curl 为 **403**；CNBC 11/19 live updates / 日页 / 初请页 URL **404**（11/18 live 页 200）；普查指标页 403；`dol.gov/ui/data.asp` 503（初请官方 PDF 上档已核，本窗无新的修正打印）。

股票池：持仓 4 + 选股 64 + 关注 1，去重 **67**（重叠：持仓∩选股 SPCX；关注已在持仓 NOK；本档关注列表可读，watch=NOK）。

---

## 1. 宏观

1. **Conference Board 美国领先经济指数（LEI）十月值已公布（10:00 ET 官方新闻稿，只记不抬）**：上档第一档写明官方页下次发布为 **2026-11-19 10:00 ET**，当时尚未到点、不预判。本档同一主题页已更新为 **Thursday, November 19, 2026**，标题 *The Conference Board Leading Economic Index® (LEI) for the US Declined in October*。官方页：[US Leading Indicators](https://www.conference-board.org/topics/us-leading-indicators)；新闻稿 PDF：[US LEI PRESS RELEASE- November 2026](https://www.conference-board.org/pdf_free/press/US%20LEI%20PRESS%20RELEASE-%20November%202026.pdf)（头页写明 **For Release 10:00 AM ET, November 19, 2026**）；技术注释 PDF：[US LEI Technical Notes - November 2026](https://www.conference-board.org/pdf_free/press/US%20LEI%20Technical%20Notes%20-%20November%202026.pdf)。新闻稿要点：美国 LEI 2026 年 10 月下降 **0.3%** 至 **99.3**（2016=100），9 月为持平；尽管如此，2026 年 4–10 月仍上升 **0.1%**，相对此前六个月（2025 年 10 月–2026 年 4 月）下降 0.6% 为小幅扭转。Conference Board 商业周期指标高级经理 Justyna Zabinska-La Monica 称，10 月下降**主要来自建筑许可减少**，许可数据为 2020 年 5 月疫情以来最弱；相对 9 月和一年前，各住宅类型和多数地区许可均降，唯一例外是中西部（相对 9 月略升，过去 12 个月 +8.1%）。此外，消费者对商业状况的预期、制造业平均工时、制造商非国防资本货物新订单也为负贡献；ISM® 新订单指数持平；这些弱势超过了其他分项的正贡献。技术注释写明：正贡献最大的是利差、Leading Credit Index™（倒转）和标普 500；六个月周期内 10 个分项中有 7 项上升，强项仍多于弱项；六个月增速约为年率 0.2%。**六个月增速仍为正**，新闻稿称这指向经济继续扩张，但越来越偏投资拉动、家庭需求偏弱。Conference Board 预期美国实际 GDP 2026 年同比增长 **2.3%**、2027 年 **2.1%**。同步指数（CEI）10 月持平于 **115.1**（9 月上修后为 +0.1%），4–10 月升 0.7%；滞后指数（LAG）10 月持平于 **121.3**（9 月上修后为 +0.7%）。技术注释结论：综合指数及其分项的当前表现「表明近月温和扩张应会持续」。新闻稿所附 3D 说明中的衰退信号线，需同时满足六个月扩散指数≤50 且六个月年化增速低于 **−4.3%**；本月六个月增速仍为正，**未写明已触发该衰退信号**。下次发布：**2026 年 12 月 18 日星期五 10:00 ET**。这是 Conference Board 民间综合领先指标的月度新闻稿，**不是** CPI / PPI / NFP 或 FOMC 声明；口径接近 11/18 第二档已核、只记不抬的 NAR 待售住房，也与本日前请失业金、费城联储调查的处理一致。**只记不抬，不单独抬成 major_macro。**
2. **美联储副主席杰斐逊官网讲稿（续）**：`jefferson20261119a.htm` 本档仍为 **200**，讲稿 RSS 仍是上档已报的 09:25 ET 条目，本窗无新的货币政策声明或新讲稿。**续、不重抬。** `barr20261119a.htm` 本档仍 **404**。
3. **BIS 临时最终规则 RIN 0694-AK50（续）**：联邦公报 11/19 正式刊登并即日生效，已在盘前档 **SHORT**。本档联邦公报 API 仍能取到该条目，**续、不重抬**。
4. **初请失业金与费城联储制造业调查（续，只记不抬）**：劳工部初请 203,000、费城联储 11 月总体活动指数 20.9→6.3，已在盘前档核官方文本并只记不抬。本窗无新的官方修正打印，**续**。
5. **已 SHORT 的宏观（续）**：10 月 27–28 日 FOMC 纪要（11/18 第六档 SHORT）、巴尔 11/18 13:35 ET 官网讲稿（第五档 SHORT）、杰斐逊本日前一档 SHORT，以及十月住房开工与许可 / 零售销售 / G.17 / EIA 周报 / GDPNow 3.2%（下次 11/25）/ Nowcast 仍无新的可引用打印 / 十月 PPI、CPI、NFP，一律标续。Fed press RSS 本窗 0 条新货币政策声明。
6. **今日尚待（不预判）**：理事 Barr **14:15 ET** 在 FinRegLab 2026 AI Symposium 作人工智能讨论，讲稿页 `barr20261119a.htm` 本档仍 **404**。**不预判未公布内容**。
7. **期指 / 现货 / 波动 / 利率 / 油价**（Yahoo）：约 10:38 ET，标普 500 `^GSPC` 约 **7284.83（−0.53%）**，纳指 `^IXIC` 约 **24383.80（−0.19%）**，道指 `^DJI` 约 **49713.41（−0.97%）**；相对上档约 09:47 ET 的开盘后高位（标普约 7389、+0.89%）明显回落，价量单独不够另抬。期货约 10:26–10:28 ET：`ES=F` 约 **7347.75（+0.10%）**，`NQ=F` 约 **27368.5（+0.67%）**，`YM=F` 约 **49989（−0.56%）**。VIX 约 **24.16（−1.63%，10:23 ET）**，日内高/低约 24.26 / 21.84（上档约 09:32 ET 曾报 22.26）。WTI `CL=F` 约 **$83.37（+1.29%）**，Brent `BZ=F` 约 **$90.10（+1.04%）**。10 年期美债收益率 `^TNX` 约 **5.078%（+0.24%，10:23 ET）**。黄金期货 `GC=F` 约 **3697.7（−1.18%）**。CNBC 本窗头条仍以 Anthropic 上市交易日为主；Google News / CNBC RSS 未见把 LEI 作为头条。
8. **其他只记不抬**：Finnhub general 窗口起点约 09:43 ET 有路透「West presses Iran at IAEA…」一条，属外交/核核查稿，不是美国政府宏观打印。财政部新闻稿列表本档可见 11/19 两条制裁标题（毒枭组织、东南亚电诈相关），页体为前端列表、未见可引用的精确发布时间，属执法制裁稿，不是货币政策或 CPI/NFP 口径。白宫简报列表可见 11/19 标注的亚洲经济协议事实清单，同样不是数据打印。以上**只记、不抬**。Anthropic 上市交易日媒体稿与上档口径相同，**续、不抬成 major_macro 或持仓硬事件**。

---

## 2. 公司（并集命中）

### 持仓

1. **【持仓】INTC** · 本窗 **无 8-K、无新闻室新的 18A 客户官方稿**。英特尔官网新闻室仍可见 11/18 Microsoft Azure 合作稿 = **续**。Finnhub 持仓窗内 **0** 条。Yahoo RSS 本窗仍在转发「first outside 18A customer / 股价盘初跳升」等第三方稿（约 09:43–10:15 ET），与盘前及第一档已记的会议讲话媒体转述为同一线索，**续、不抬 material_new**。Yahoo 约 10:38 ET 报 **$56.28（+2.94%）**，日内高/低约 59.44 / 56.19（上档约 09:47 ET 曾报 59.08、+8.06%，其后回落）；Finnhub 约 10:40 ET 报 56.29 / 前收 54.67（+2.96%）。价量 alone 不够抬。
2. **【持仓】SPCX** · 本窗 **无 8-K**。`spacex.com/updates` 本档盒子 curl **403**，无可引用新官方更新。Finnhub 持仓窗内 **0** 条。Yahoo / Google News 本窗仍有马斯克谈特斯拉–SpaceX 合并、Anthropic IPO 误挂等第三方稿，均为 **续**。Yahoo 约 10:38 ET 报 **$139.95（−2.47%）**，日内高/低约 147.29 / 139.42；Finnhub 约 10:40 ET 报 139.52 / 前收 143.50（−2.77%）。价量 alone 不够抬。
3. **【持仓】NOK** · Finnhub 本窗 0 条，本窗无新申报。诺基亚新闻室本档 200，抽取文本未见可引用的 11/18–11/19 新官方稿。Yahoo 约 10:38 ET 报 **$7.64（+0.66%）**，日内高/低约 7.85 / 7.64；Finnhub 约 10:40 ET 报 7.65 / 前收 7.59（+0.79%）。价量 alone 不够抬。
4. **【持仓】IBKR** · Finnhub 本窗 0 条，本窗无新申报。IBKR 新闻页本档 403；IR 主页 200，未见 11/18–11/19 新稿。Yahoo 约 10:38 ET 报 **$76.54（+0.11%）**，日内高/低约 79.08 / 76.48（上档约 09:47 ET 曾报 78.86、+3.15%）；Finnhub 约 10:40 ET 报 76.53 / 前收 76.45（+0.10%）。价量 alone 不够抬。

#### 选股 / 关注命中（摘要）

- **WMT（续）**：上调展望 / 三季报相关媒体稿本窗仍在转发；另有例行 Form 144（见 EDGAR）。Yahoo 约 10:38 ET 报 **$125.23（−1.68%）**。**续、不另抬**。
- **AMD**：Yahoo 约 10:38 ET 报 **$494.26（−6.77%）**，日内高/低约 555.01 / 494.00。本窗未见发行人 8-K 或官网硬声明；价量 alone 不够当作持仓或宏观硬事件。
- **Anthropic 上市相关**：CNBC / Yahoo 本窗继续报上市首日交易与定价，属市场与板块稿，不是持仓发行人官方声明。
- 关注列表本档可读，watch=NOK，无超出持仓的新关注代码。

### SEC EDGAR（11/19 约 09:43 ET – 约 10:40 ET）

读取 **67/67**，本窗命中 **7**，**持仓新申报 0**。全部为例行文件：JPM **424B2** 五份（受理约 09:49–10:32 ET，定价补充 / 初步定价补充）；OKLO **144** 一份（约 10:21 ET）；WMT **144** 一份（约 10:32 ET）。无 8-K / 6-K / 10-Q / 新的持仓申报。

### 行情样本（Yahoo chart，约 10:38 ET；期货/油价约 10:26–10:28 ET；VIX / TNX 约 10:23 ET；相对周三收盘。Finnhub 持仓报价约 10:40 ET：IBKR 76.53、INTC 56.29、NOK 7.65、SPCX 139.52，与 Yahoo 最后一笔略有差异）

| 代码 | Yahoo | 涨跌 | 日内高/低 |
| --- | ---: | ---: | --- |
| IBKR | 76.54 | +0.11% | 79.08 / 76.48 |
| INTC | 56.28 | +2.94% | 59.44 / 56.19 |
| NOK | 7.64 | +0.66% | 7.85 / 7.64 |
| SPCX | 139.95 | −2.47% | 147.29 / 139.42 |
| NVDA | 151.72 | +0.50% | 158.13 / 151.61 |
| AMD | 494.26 | −6.77% | 555.01 / 494.00 |
| ^GSPC | 7284.83 | −0.53% | 7415.64 / 7282.10 |
| ^IXIC | 24383.80 | −0.19% | 24939.62 / 24371.26 |
| ^DJI | 49713.41 | −0.97% | 50454.81 / 49701.45 |

### 结论与推送

- `material_new_holding_event` = **false**（持仓四只本窗无发行人 8-K / 新的官网硬声明；EDGAR 持仓新申报 0；Finnhub 持仓窗内 0、genuine 0；INTC 18A 客户仍为前档已记的会议讲话媒体转述；Azure 官网稿已在前档记入；SPCX / NOK / IBKR 无新官方稿；价量单独不够抬。）
- `major_macro` = **false**（Conference Board 十月 LEI 已核官方新闻稿与技术注释：10 月 −0.3% 至 99.3，六个月仍 +0.1%、未写明触发其自身衰退信号，委员会仍写近月温和扩张；属民间综合领先指标，不是 CPI / PPI / NFP 或 FOMC 声明，只记不抬。杰斐逊讲稿、BIS IFR、FOMC 纪要、巴尔讲稿已 SHORT 标续；初请失业金与费城联储已只记不抬；Barr 14:15 ET 讨论尚未公布，不预判。财政部制裁稿与白宫事实清单只记不抬。）
- `should_push_user` = **false**（**SILENT**：无持仓新硬事件，亦无新的重大宏观；不向峰哥短推「无变化」。）

---

生成：2026-11-19 23:4x HKT · #134 盘中新闻（定时·第二档·部分降级·MacBook在线但Gateway未连、Mac mini离线·持仓快照·关注可读·Finnhub 67/67·EDGAR 67/67·SILENT·Conference Board 十月 LEI 官方已核只记不抬） · 只读

## 盘中 · 2026-11-19 约 11:38 ET（00:38 HKT Fri Nov 20）· 定时 · 盘中新闻 · 第三档 · 部分降级 · SILENT

数据时间（美东）：**2026-11-19 约 10:35 ET – 约 11:38 ET**（港时约 **23:35 HKT – 00:38 HKT**；本档触发 **2026-11-19T16:38:30.299Z ≈ 11:38:30 ET / 00:38:30 HKT**，较 :34 目标约 **晚 4 分 30 秒**；与 OBS-036 同类，**仍是盘中第三档，timing exact / lateMinutes 约 4，勿改 cron**；**周四盘中第三档**；**美东冬令时 EST=UTC−5**。上档第二档已覆盖 11/19 约 09:43 – 约 10:35 ET，那段已报项本档标「续」，勿再抬。）
行情状态：文中价位、涨跌幅为 Yahoo Finance 公开页 / Finnhub quote 口径，**非** Gateway 持仓估值。个股与股指 Yahoo chart 取样约 **11:40 ET**（相对周三收盘）；股指期货与油价约 **11:30 ET**，VIX / 10 年期约 **11:25 ET**；Finnhub 持仓报价约 **11:42–11:43 ET** 作交叉核对。
上次运行：`intraday_news` = 11/19 第二档 ~10:35 ET（**SILENT** · Conference Board 十月 LEI 官方已核只记不抬，**本窗起点**）；第一档 ~09:43 ET（**SHORT** · 杰斐逊官网讲稿）；`premarket_news` = 2026-11-19T13:38:26.350Z（11/19 盘前，**SHORT** · BIS IFR 联邦公报正式刊登并即日生效）；`intraday_range` = 2026-11-19 05:00 HKT 收盘后区间（ok_degraded，基于 11/18 周三收盘、供 11/19 周四，**SILENT**）

数据源状态：
- MacBook ✅ **在线**（`6720f21c-…`，约 00:40 HKT `ListMachines`）：合天引擎 **8787** 在听（Python PID 2692），`/tmp/asst_get.py` HMAC 可读；IB Gateway **4001 未在听**，`status.connected=false`，`connectivity_state=disconnected`，`values_trustworthy=false`，`account_ready=false`，`/assistant/v1/positions=[]`。**不能把空持仓当成已清仓**。Mac mini ❌ **离线**（`072d4fa3-…`）→ **不要硬连**。持仓股数沿用 **2026-10-10 05:07 HKT** 快照（IBKR 3.5761 / INTC 401 / NOK 11010 / SPCX 1，STK；无期权行）；**快照后若有成交，股数可能不准**。
- 关注列表 ✅ **可读**（本档 MacBook HMAC `/assistant/v1/watchlist`；面板 follow 空，watch=NOK，NOK 已在持仓）。
- 选股：64 只，与 MacBook `/Users/yongqian/ibkr-engine/config/stock_picks.json` 及上档第二档 / 第一档 / 盘前 / 05:00 区间种子一致（sha256 `dad4b148…`，generated_at 2026-10-04）。宇宙去重 **67**。
- Finnhub ✅（本档从 MacBook 钥匙串 `ibkr-engine.finnhub-api-key` 在该机前台拉取；密钥未写入工作目录/仓库；跑完后已删除该机临时 key 文件）：company-news **67/67**、fail 0、calls **81**（67 只 + general 1 + 持仓/对照报价 13，无 429 补拉）；本窗公司命中 **41**；持仓窗内 **2**（INTC 1 / SPCX 1 / NOK 0 / IBKR 0；**genuine 发行人官方稿 0**，均为第三方 Yahoo）；general **1**。源站公司新闻索引最晚约 **10:55 ET**，general 最晚约 **11:15 ET**，稍后的 CNBC / 官网条目改由 RSS、新闻室与官方页补记。
- SEC EDGAR ✅ **67/67**（UA「ibkrAI research albert@example.com」；受理时间转 EST；读取至约 11:40 ET）：本窗命中 **12**，**持仓新申报 0**；全部为选股侧例行 424B（JPM 424B2 九份、424B3 三份），见下。
- 补充：CNBC / Fed RSS（press_monetary / 讲稿本窗 **0** 条新货币政策声明或新讲稿；press_all 本窗 1 条为 11:00 ET 执法/监管处分，见宏观）、Yahoo Finance chart / 期货公开价（**BRK.B Yahoo 代码 404**，其余 **77/78** 成功）、Yahoo/Google News RSS（Google News「INTC」查询本档 429，改以 Yahoo RSS 与官网新闻室为准）、联邦公报 / 商务部 BIS、持仓官网新闻室、白宫简报、Conference Board 领先指标页。Exa 本档未用。`spacex.com/updates`、商务部新闻、英特尔 releases / newsroom.intel.com、IBKR IR 主页、特斯拉 IR、BLS 首页/日历本档盒子 curl 为 **403**；IBKR 新闻页本档 HTTP 200 但抽出为站点 404 页；CNBC 11/19 live updates / 日页 / 初请页 URL **404**（11/18 live 页 200）；普查指标页 403；`dol.gov/ui/data.asp` 503。

股票池：持仓 4 + 选股 64 + 关注 1，去重 **67**（重叠：持仓∩选股 SPCX；关注已在持仓 NOK；本档关注列表可读，watch=NOK）。

---

## 1. 宏观

1. **美联储理事会执法处分稿（11:00 ET 官方新闻稿，只记不抬）**：Fed press_all RSS 本窗新条目为 [Federal Reserve Board issues enforcement action with former employee of First Security Bancorp](https://www.federalreserve.gov/newsevents/pressreleases/enforcement20261119a.htm)，页头写明 **For release at 11:00 a.m. EST**，Last Update：November 19, 2026。正文宣布对 First Security Bancorp 前雇员 Rush F. Harding III 执行同意禁止令（consent prohibition），事由为违反受信义务及 Regulation W。这是监督/执法处分，**不是**货币政策声明，也不是 CPI / PPI / NFP 或 FOMC 文本。货币政策 RSS 本窗仍为 0 条。**只记不抬。**
2. **白宫《U.S.-Russia-China Heads of State Declaration toward Peace》（补记官方文本，只记不抬）**：上档第二档只记了白宫简报列表上 11/19 的亚洲经济协议事实清单，**未点名**这份元首声明。本档白宫简报页可见官方条目：[U.S.-Russia-China Heads of State Declaration toward Peace](https://www.whitehouse.gov/briefings-statements/2026/11/u-s-russia-china-heads-of-state-declaration-toward-peace/)，日期 **November 19, 2026**。官网正文写：Donald J. Trump、Vladimir Putin 与 Xi Jinping 于 2026 年 11 月 19 日在深圳会面；美、俄元首感谢中方主办这次三边峰会；三方就当前国际形势深入交换意见，并承诺维护战略稳定与国际安全。声明四条：（1）作为联合国安理会常任理事国，承诺改革联合国，使其更有效应对全球挑战、符合国际和平与安全的根本使命；（2）三国计划增加成品油的生产与供应，并重申稳定能源流动的重要性；（3）强调国家同意原则与国家官员豁免，认为国际刑事法院及类似机构不得滥用管辖权；（4）重申核战争打不赢、也永远不应打，并将就降低核风险、防止核武器扩散开展对话。页上未见可引用的精确发布时间。CNBC 同题报道写明首发约 **3:42 AM EST**、本窗约 11:19 ET 作为更新条目进入 RSS，故事件本身在本窗开始前已发生，前两档未单独成条，本档按官方文本**补记**。这是外交/元首声明，不是数据打印，也不是 FOMC 或美联储货币政策声明；WTI 本窗仅约 +1.4%，价量单独不够另抬。**只记不抬，不单独抬成 major_macro。**
3. **Conference Board 十月 LEI（续，只记不抬）**：已在上档第二档核官方新闻稿（10 月 −0.3% 至 99.3，4–10 月仍 +0.1%，未写明触发其衰退信号，下次 **12/18 10:00 ET**）。本档主题页仍为同一篇 11/19 更新，**续、不重抬**。
4. **美联储副主席杰斐逊官网讲稿（续）**：`jefferson20261119a.htm` 本档仍为 **200**，讲稿 RSS 本窗无新条目。**续、不重抬。**
5. **BIS 临时最终规则 RIN 0694-AK50（续）**：联邦公报 11/19 正式刊登并即日生效，已在盘前档 **SHORT**。本档联邦公报当日列表仍可见该日其他例行条目，无新的该规则节点，**续、不重抬**。
6. **初请失业金与费城联储制造业调查（续，只记不抬）**：劳工部初请 203,000、费城联储 11 月总体活动指数 20.9→6.3，已在盘前档核官方文本并只记不抬。本窗无新的官方修正打印，**续**。
7. **已 SHORT 的宏观（续）**：10 月 27–28 日 FOMC 纪要（11/18 第六档 SHORT）、巴尔 11/18 13:35 ET 官网讲稿（第五档 SHORT）、杰斐逊本日第一档 SHORT，以及十月住房开工与许可 / 零售销售 / G.17 / EIA 周报 / GDPNow 3.2%（下次 11/25）/ Nowcast 仍无新的可引用打印 / 十月 PPI、CPI、NFP，一律标续。Fed press monetary RSS 本窗 0 条新货币政策声明。GDPNow 页仍为 11/18 更新的 2026:Q4 **3.2%**，下次 **11/25**。
8. **今日尚待（不预判）**：理事 Barr **14:15 ET** 在 FinRegLab 2026 AI Symposium 作人工智能讨论，讲稿页 `barr20261119a.htm` 本档仍 **404**；2026 讲稿目录仍只有已发布的杰斐逊 11/19 稿与巴尔 11/18 稿。**不预判未公布内容**。
9. **期指 / 现货 / 波动 / 利率 / 油价**（Yahoo）：约 11:40 ET，标普 500 `^GSPC` 约 **7327.15（+0.05%）**，纳指 `^IXIC` 约 **24574.71（+0.59%）**，道指 `^DJI` 约 **49814.70（−0.76%）**；相对上档约 10:38 ET（标普约 7284.83、−0.53%）有所回升，仍低于开盘后高位，价量单独不够另抬。期货约 11:30 ET：`ES=F` 约 **7334.25（−0.09%）**，`NQ=F` 约 **27338.25（+0.56%）**，`YM=F` 约 **49792（−0.96%）**。VIX 约 **25.24（+2.77%，11:25 ET）**，日内高/低约 26.39 / 21.84（上档约 10:23 ET 曾报 24.16、−1.63%）。WTI `CL=F` 约 **$83.44（+1.37%）**，Brent `BZ=F` 约 **$89.99（+0.92%）**。10 年期美债收益率 `^TNX` 约 **5.076%（+0.20%，11:25 ET）**。黄金期货 `GC=F` 约 **3681.4（−1.62%）**。CNBC 本窗头条包括 Anthropic 上市交易与 AMD 空头报告（见选股摘要）；价量单独不够另抬。
10. **其他只记不抬**：财政部新闻稿列表仍可见 11/19 两条制裁标题（毒枭组织、东南亚电诈相关），已在上档第二档只记，**续**。Finnhub general 本窗 1 条为 CNBC 约 11:15 ET「Amazon launches in-app push against Mamdani-backed delivery bill in New York City」，属选股/地方立法媒体稿，不是政府宏观打印。Anthropic 上市交易日媒体稿与前档口径相同，**续、不抬成 major_macro 或持仓硬事件**。

---

## 2. 公司（并集命中）

### 持仓

1. **【持仓】INTC** · 本窗 **无 8-K、无新闻室新的 18A 客户官方稿**。英特尔官网新闻室仍可见 11/18 Microsoft Azure 合作稿与「AI Global Impact festival Winners」，抽取未见 11/19 新稿 = **续**。Finnhub 持仓窗内 **1** 条，为第三方 Yahoo / Motley Fool（约 10:35 ET，「Not AMD. Not Intel. This Is the Chip Stock Wall Street Is Underestimating」），**genuine 0**。Yahoo RSS 本窗另有把英特尔与 AMD 空头报告对举的第三方稿（约 11:06 ET，称「Resilient Intel Remains Up 5%」），不是发行人新闻室或 8-K，**不抬 material_new**。Yahoo 约 11:40 ET 报 **$57.54（+5.25%）**，日内高/低约 59.44 / 55.94（上档约 10:38 ET 曾报 56.28、+2.94%，其后回升）；Finnhub 约 11:43 ET 报 57.63 / 前收 54.67（+5.41%）。价量 alone 不够抬。
2. **【持仓】SPCX** · 本窗 **无 8-K**。`spacex.com/updates` 本档盒子 curl **403**，无可引用新官方更新。Finnhub 持仓窗内 **1** 条，为第三方 Yahoo 把 Anthropic IPO 误挂到 SPCX（约 10:43 ET），**genuine 0**。Yahoo / Google News 本窗仍有马斯克谈特斯拉–SpaceX 合并报酬、Anthropic 上市误挂，以及一条与当前跌幅不符的旧债融资转述，均为 **续**，不是本窗官方更新。Yahoo 约 11:40 ET 报 **$140.40（−2.16%）**，日内高/低约 147.29 / 138.89；Finnhub 约 11:43 ET 报 140.41 / 前收 143.50（−2.15%）。价量 alone 不够抬。
3. **【持仓】NOK** · Finnhub 本窗 0 条，本窗无新申报。诺基亚新闻室本档 200，抽取文本未见可引用的 11/18–11/19 新官方稿。Yahoo RSS 本窗 1 条为欧洲 ADR 下跌综述，不是发行人稿。Yahoo 约 11:40 ET 报 **$7.735（+1.91%）**，日内高/低约 7.85 / 7.615；Finnhub 约 11:43 ET 报 7.75 / 前收 7.59（+2.11%）。价量 alone 不够抬。
4. **【持仓】IBKR** · Finnhub 本窗 0 条，本窗无新申报。IBKR IR 主页本档 403；新闻页 HTTP 200 但抽出为站点 404 页，未见可引用的 11/18–11/19 新稿。Yahoo 约 11:40 ET 报 **$76.93（+0.63%）**，日内高/低约 79.08 / 76.28（上档约 10:38 ET 曾报 76.54、+0.11%）；Finnhub 约 11:42 ET 报 76.95 / 前收 76.45（+0.65%）。价量 alone 不够抬。

#### 选股 / 关注命中（摘要）

- **AMD（选股，只记不抬）**：CNBC 约 **11:24 ET** 报道 [AMD falls on short-seller report of alleged China exposure](https://www.cnbc.com/2026/11/19/amd-falls-on-short-seller-report-of-alleged-china-exposure.html)：Hunterbrook Media 声称 AMD 固件仍出现在已被列入黑名单的中国服务器商 IEIT Systems 及相关实体，并称额外出口限制可能影响其地区销售；Hunterbrook 披露已对 AMD 建立空头仓位；CNBC 写明未独立核实，且 **AMD 当时未立即回复置评请求**。本窗未见发行人 8-K 或官网硬声明。Yahoo 约 11:40 ET 报 **$500.39（−5.61%）**，日内高/低约 555.01 / 470.56（上档约 10:38 ET 曾报 494.26、−6.77%）；Finnhub 约 11:43 ET 报 503.14 / 前收 530.14（−5.09%）。属选股侧空头报告与价量，**不是持仓硬事件，也不抬成 major_macro**。
- **WMT（续）**：上调展望 / 三季报相关媒体稿本窗仍在转发。Yahoo 约 11:40 ET 报 **$125.86（−1.18%）**。**续、不另抬**。
- **Anthropic 上市相关**：CNBC / Yahoo 本窗继续报上市首日交易与定价（例如约 11:33 ET「indicated at $110 per share, source says」），属市场与板块稿，不是持仓发行人官方声明。
- 关注列表本档可读，watch=NOK，无超出持仓的新关注代码。

### SEC EDGAR（11/19 约 10:35 ET – 约 11:40 ET）

读取 **67/67**，本窗命中 **12**，**持仓新申报 0**。全部为例行文件：JPM **424B2** 九份、**424B3** 三份（受理约 10:38–11:32 ET）。无 8-K / 6-K / 10-Q / 144 / 新的持仓申报。

### 行情样本（Yahoo chart，约 11:40 ET；期货/油价约 11:30 ET；VIX / TNX 约 11:25 ET；相对周三收盘。Finnhub 持仓报价约 11:42–11:43 ET：IBKR 76.95、INTC 57.63、NOK 7.75、SPCX 140.41，与 Yahoo 最后一笔略有差异）

| 代码 | Yahoo | 涨跌 | 日内高/低 |
| --- | ---: | ---: | --- |
| IBKR | 76.93 | +0.63% | 79.08 / 76.28 |
| INTC | 57.54 | +5.25% | 59.44 / 55.94 |
| NOK | 7.735 | +1.91% | 7.85 / 7.615 |
| SPCX | 140.40 | −2.16% | 147.29 / 138.89 |
| NVDA | 153.51 | +1.69% | 158.13 / 151.48 |
| AMD | 500.39 | −5.61% | 555.01 / 470.56 |
| ^GSPC | 7327.15 | +0.05% | 7415.64 / 7274.42 |
| ^IXIC | 24574.71 | +0.59% | 24939.62 / 24337.56 |
| ^DJI | 49814.70 | −0.76% | 50454.81 / 49633.26 |

### 结论与推送

- `material_new_holding_event` = **false**（持仓四只本窗无发行人 8-K / 新的官网硬声明；EDGAR 持仓新申报 0；Finnhub 持仓窗内 2 条均为第三方 Yahoo，genuine 0；INTC 18A 客户与 Azure 官网稿均为前档已记；SPCX / NOK / IBKR 无新官方稿；价量单独不够抬。）
- `major_macro` = **false**（美联储 11:00 ET 对 First Security Bancorp 前雇员的执法处分稿已核官方文本，属监督处分、不是货币政策或数据打印，只记不抬。白宫 11/19 《U.S.-Russia-China Heads of State Declaration toward Peace》按官网正文补记，属外交/元首声明，不是 CPI / PPI / NFP 或 FOMC 声明，只记不抬。十月 LEI、杰斐逊讲稿、BIS IFR、FOMC 纪要、巴尔 11/18 讲稿已在前档处理并标续；初请失业金与费城联储已只记不抬；Barr 14:15 ET 讨论尚未公布，不预判。AMD 空头报告为选股侧媒体事件，不抬成宏观或持仓硬事件。）
- `should_push_user` = **false**（**SILENT**：无持仓新硬事件，亦无新的重大宏观；不向峰哥短推「无变化」。）

---

生成：2026-11-20 00:5x HKT · #134 盘中新闻（定时·第三档·部分降级·MacBook在线但Gateway未连、Mac mini离线·持仓快照·关注可读·Finnhub 67/67·EDGAR 67/67·SILENT·Fed执法处分与白宫三边声明官方已核只记不抬） · 只读

## 盘中 · 2026-11-19 约 12:36 ET（01:36 HKT Fri Nov 20）· 定时 · 盘中新闻 · 第四档 · 部分降级 · SILENT

- 触发：`2026-11-19T17:36:38.837Z` ≈ **12:36:38 ET / 01:36:38 HKT**，较 :34 约晚 **2 分 38 秒**（OBS-036，timing exact / lateMinutes 约 2；仍是盘中第四档；**勿改 cron**）。
- 窗口：11/19 约 **11:38–12:36 ET**（上档第三档止于约 11:38 ET）。
- MacBook ✅ **在线**（`6720f21c-…`，约 01:37 HKT `ListMachines`）：合天引擎 **8787** 在听（Python PID 2692），`/tmp/asst_get.py` HMAC 可读；IB Gateway **4001 未在听**，`status.connected=false`，`connectivity_state=disconnected`，`values_trustworthy=false`，`account_ready=false`，`/assistant/v1/positions=[]`。**不能把空持仓当成已清仓**。Mac mini ❌ **离线**（`072d4fa3-…`）→ **不要硬连**。持仓股数沿用 **2026-10-10 05:07 HKT** 快照（IBKR 3.5761 / INTC 401 / NOK 11010 / SPCX 1，STK；无期权行）；**快照后若有成交，股数可能不准**。
- 关注列表 ✅ **可读**（本档 MacBook HMAC `/assistant/v1/watchlist`；面板 follow 空，watch=NOK，NOK 已在持仓）。
- Finnhub ✅（本档从 MacBook 钥匙串 `ibkr-engine.finnhub-api-key` 在该机前台拉取；盒子 `CopyToBox /tmp` 被拒，**密钥未写入工作目录/仓库**，拉取结束后已删除该机临时密钥文件）：company-news **67/67**、fail 0、calls **81**（67 只 + general 1 + 持仓/对照报价 13，无 429 补拉）；本窗命中 **0**；持仓窗内 **0**（IBKR 0 / INTC 0 / NOK 0 / SPCX 0；**genuine 发行人官方稿 0**）；general **2**（均为 CNBC Investing Club 评论，不作为依据、不转述建议）。源站公司新闻索引本窗无条目（`company_index_max_et=None`），general 最晚约 **12:15 ET**；本窗稍晚的 CNBC / 官网条目改由 RSS、新闻室与官方页补记。另在同一把钥匙串前台拉取了 Finnhub 报价对照（持仓约 12:40 ET）。
- EDGAR ✅ **67/67**（本窗 12 份，全部为 JPM 例行 424B2×11 + 424B3×1；持仓新申报 0）。
- 股票池：持仓 4 + 选股 64 + 关注 1，去重 **67**（重叠：持仓∩选股 SPCX；关注已在持仓 NOK；本档关注列表可读，watch=NOK）。
- 部分降级：Gateway 未连、持仓沿用 10/10 快照；Yahoo BRK.B **404**（77/78）；`spacex.com/updates`、commerce.gov、英特尔 releases / newsroom.intel.com、特斯拉 IR、BLS 首页/日历、Census 指标/新闻稿 **403**；`dol.gov/ui/data.asp` **503**；IBKR 新闻稿 URL HTTP 200 但正文是站点 404 页；CNBC 11/19 live updates / day URL **404**（11/18 live 页 200）；本窗探测的 11/19 后续联储讲稿地址除已挂出的 `jefferson20261119a` 外均为 404。

## 1. 宏观

1. **本窗无新的官方宏观打印（只记不抬）**：美联储 `press_all` 最新一条仍是 **11:00 ET** 对 First Security Bancorp 前雇员的执法处分稿（第三档已核官方文本并只记不抬）= **续**。货币政策 RSS 无新声明；FOMC 纪要仍为 11/18 已处理条目。本窗按地址探测 `powell/williams/warsh/kashkari/barr/bowman/waller` 的 11/19 讲稿页以及 `jefferson20261119b/c`、`monetary20261119a/b` 均为 **404**。已挂出的副主席杰斐逊讲稿 `jefferson20261119a`（09:25 ET）属第一档 SHORT = **续**。日历中的 **Barr 14:15 ET** 讨论页仍为 404，未到点、**不预判**。
2. **已处理宏观标续**：十月 LEI（第二档只记不抬）、BIS IFR、11/18 FOMC 纪要、巴尔 11/18 讲稿、初请失业金与费城联储制造业调查，均为 **续**。
3. **白宫三边声明（续，只记不抬）**：第三档已按官网正文补记《U.S.-Russia-China Heads of State Declaration toward Peace》。本窗 CNBC 约 **12:01 ET** 为同一声明的后续媒体转述（增加成品油供应、联合国改革等），不是新的政府数据打印或 FOMC 声明，**不另抬**。
4. **Anthropic 上市与盘中股指回落（媒体+价量，只记不抬）**：Anthropic 纳斯达克上市已在第一档按媒体报道只记不抬（不是持仓发行人 8-K，也不是政府宏观打印）。本窗 CNBC 约 12:32–12:35 ET 续报上市首日与「道指回落、获利回吐」等标题。Yahoo chart 约 **12:38 ET**（相对周三收盘）：道指 `^DJI` 约 **49458.24（−1.47%，约跌 740 点）**，日内高/低约 50454.81 / 49091.92；标普 500 `^GSPC` 约 **7254.78（−0.94%）**，高/低约 7415.64 / 7193.83；纳指 `^IXIC` 约 **24252.06（−0.73%）**，高/低约 24939.62 / 24005.47。VIX 约 **12:23 ET** 报 **26.66（+8.55%）**，日内高/低约 28.99 / 21.84。期货约 12:27–12:28 ET：`ES=F` 约 **7287.75（−0.72%）**，`NQ=F` 约 **27070.5（−0.43%）**，`YM=F` 约 **49601（−1.34%）**。价量与媒体数字单独不够抬成 major_macro。
5. **利率 / 油价 / 黄金**（Yahoo）：10 年期美债收益率 `^TNX` 约 12:23 ET 报 **5.066%（相对前值约 0.00%）**。WTI `CL=F` 约 12:28 ET 报 **$83.30（+1.20%）**，Brent `BZ=F` 约 12:27 ET 报 **$90.09（+1.03%）**。黄金期货 `GC=F` 约 12:28 ET 报 **3689.2（−1.41%）**。只记，不抬。

## 2. 公司（并集命中）

### 持仓

1. **【持仓】INTC** · 本窗 **无 8-K、无新闻室新的 18A 客户官方稿**。英特尔官网新闻室本档可见 11/19「Quantum Computing Explained」解释性稿，以及已报的 11/18 Microsoft Azure 合作稿与「AI Global Impact festival Winners」= **续**；该解释性稿不是 18A 客户或业绩硬声明，**不抬 material_new**。Yahoo / Google News 本窗大量「CEO 已签下 18A 首位外部客户 / Why Intel is gaining」复述，仍是盘前已记的会议讲话媒体转述，不是本窗新闻室稿或 8-K，**续、不抬**。另有律师事务所催收集体诉讼期限的公关稿，不是发行人申报。Finnhub 持仓窗内 **0**。Yahoo 约 12:38 ET 报 **$56.73（+3.77%）**，日内高/低约 59.44 / 54.85；Finnhub 约 12:40 ET 报 56.75 / 前收 54.67（+3.80%），高/低约 59.45 / 54.85。价量 alone 不够抬。
2. **【持仓】SPCX** · 本窗 **无 8-K**。`spacex.com/updates` 本档盒子 curl **403**，无可引用新官方更新。Finnhub 持仓窗内 **0**。Yahoo 本窗条目多为 Anthropic 上市对照或评论稿；另有马斯克手机服务相关媒体稿，均不是本窗官方更新。Google News 可见「2040 年将成为最大公司」预测稿，属意见，不作为依据。马斯克合并相关、已报的 $40B / Nvidia / Starshield / Qualcomm 等，均为 **续**。Yahoo 约 12:38 ET 报 **$136.96（−4.56%）**，日内高/低约 147.29 / 135.50；Finnhub 约 12:40 ET 报 136.87 / 前收 143.50（−4.62%），高/低约 147.29 / 135.50。价量 alone 不够抬。
3. **【持仓】NOK** · 本窗 **无 8-K、未核到官网新稿**（新闻室页为脚本型页面，本档未解析到可引用的新官方稿）。Finnhub 持仓窗内 **0**。Google News 约 11:44 ET「北欧-波罗的海 AI Gigafactory」为盘前已记的第三方「北欧 AI 工厂」评论 **续**；Yahoo 约 12:15 ET「2027 年 IP 与光网络最高约 30% 增长」为媒体转述，不是本窗官网稿，**不抬**。Yahoo 约 12:38 ET 报 **$7.585（−0.07%）**，日内高/低约 7.85 / 7.465；Finnhub 约 12:40 ET 报 7.60 / 前收 7.59（+0.13%），高/低约 7.85 / 7.465。不够抬。
4. **【持仓】IBKR** · 本窗 **无 8-K**。投资者关系页可打开，新闻稿 URL HTTP 200 但正文仍是站点 404 页，**未核到新官方稿**。Finnhub 持仓窗内 **0**。Yahoo / Google News 约 12:20 ET 仅有与 Coinbase 的第三方比较评论，不转述其中建议，**不抬**。Yahoo 约 12:38 ET 报 **$76.03（−0.55%）**，日内高/低约 79.08 / 74.65；Finnhub 约 12:40 ET 报 76.18 / 前收 76.45（−0.35%），高/低约 79.13 / 74.65。不够抬。

#### 选股 / 关注命中（摘要）

- **AMD**（选股）：第三档已记的 Hunterbrook 空头报告（指称对华敞口 / 出口管制疑虑）本窗 CNBC 约 11:53 ET、Yahoo 约 12:01–12:16 ET 续报；Yahoo 约 12:38 ET 报 **$488.97（−7.77%）**，日内高/低约 555.01 / 470.56。属选股侧媒体事件，**不抬成宏观或持仓硬事件**。
- **Anthropic 上市相关**：大量挂在 NVDA / SPCX / AMD / TSM 等第三方索引下，属市场与板块稿，不是持仓发行人官方声明。第一档已只记不抬，本窗为盘中后续。
- **NVDA**（选股）：CNBC 约 12:32 ET「法律敞口」等媒体稿，以及接班人相关报道，均非本窗官方新闻室稿；Yahoo 约 12:38 ET 报 **$149.77（−0.79%）**。只记。
- **JPM**（选股）：Yahoo 约 11:53 ET 有 Visa / Mastercard / JPMorgan 据报数据泄露、支付信息未受影响的媒体稿；EDGAR 本窗仅见例行定价补充（见下）。不是持仓。
- **UNH / NBIS**（选股）：Yahoo 约 12:38 ET 分别约 **−5.58% / −5.52%**，本窗未核到新的发行人官方硬声明，只在行情样本留价，不另抬。
- 关注列表仍为 watch=NOK（已在持仓），无新增关注代码。

### SEC EDGAR（11/19 约 11:38 ET – 约 12:40 ET）

读取 **67/67**，本窗命中 **12**，持仓 **0**。全部为 **JPM** 例行发行定价补充：424B2 ×11、424B3 ×1（约 11:45–12:37 ET）。不构成持仓硬事件。

### 行情样本（Yahoo chart，约 12:38 ET；期货/油价约 12:27–12:28 ET；VIX / TNX 约 12:23 ET；相对周三收盘。Finnhub 持仓报价约 12:40 ET：IBKR 76.18、INTC 56.75、NOK 7.60、SPCX 136.87，与 Yahoo 最后一笔略有差异）

| 标的 | 约 12:38 ET | 相对周三收盘 | 日内高/低 |
| --- | --- | --- | --- |
| IBKR | 76.03 | −0.55% | 79.08 / 74.65 |
| INTC | 56.73 | +3.77% | 59.44 / 54.85 |
| NOK | 7.585 | −0.07% | 7.85 / 7.465 |
| SPCX | 136.96 | −4.56% | 147.29 / 135.50 |
| ^DJI | 49458.24 | −1.47% | 50454.81 / 49091.92 |
| ^GSPC | 7254.78 | −0.94% | 7415.64 / 7193.83 |
| ^IXIC | 24252.06 | −0.73% | 24939.62 / 24005.47 |
| ^VIX | 26.66（12:23 ET） | +8.55% | 28.99 / 21.84 |
| NVDA | 149.77 | −0.79% | 158.13 / 147.82 |
| AMD | 488.97 | −7.77% | 555.01 / 470.56 |

只报事实，不构成买卖建议。

### 结论与推送

- `material_new_holding_event` = **false**（持仓四只本窗无发行人 8-K / 新的官网硬声明；EDGAR 持仓新申报 0；Finnhub 持仓窗内 0、genuine 0；INTC 新闻室 11/19 仅为解释性稿，18A 客户仍为前档已记的会议讲话媒体转述；Azure 官网稿已在前档记入；SPCX / NOK / IBKR 无新官方稿；价量单独不够抬。）
- `major_macro` = **false**（本窗无新的官方宏观打印或新挂出的理事会讲稿；11:00 ET 执法处分与白宫三边声明已在第三档只记不抬；杰斐逊讲稿已在第一档 SHORT；十月 LEI、BIS IFR、FOMC 纪要、巴尔 11/18 讲稿已处理并标续；初请失业金与费城联储已只记不抬；Anthropic 上市与股指/VIX 波动为媒体+价量，不抬；Barr 14:15 ET 讨论页仍 404，不预判。）
- `should_push_user` = **false**（**SILENT**：无持仓新硬事件，亦无新的重大宏观；不向峰哥短推「无变化」。）

生成：2026-11-20 01:4x HKT · #134 盘中新闻（定时·第四档·部分降级·MacBook在线但Gateway未连、Mac mini离线·持仓快照·关注可读·Finnhub 67/67·EDGAR 67/67·SILENT·无新官方宏观打印、持仓无新硬事件、Anthropic与股指波动只记不抬） · 只读

## 盘中 · 2026-11-19 约 13:41 ET（02:41 HKT Fri Nov 20）· 定时 · 盘中新闻 · 第五档 · 部分降级 · SILENT

- 触发：`2026-11-19T18:41:18.004Z` ≈ **13:41:18 ET / 02:41:18 HKT**，较 :34 约晚 **7 分 18 秒**（OBS-036，timing exact / lateMinutes 约 7；仍是盘中第五档；**勿改 cron**）。
- 窗口：11/19 约 **12:36–13:41 ET**（上档第四档止于约 12:36 ET）。
- MacBook ✅ **在线**（`6720f21c-…`，约 02:44 HKT `ListMachines`）：合天引擎 **8787** 在听（Python PID 2692），`/tmp/asst_get.py` HMAC 可读；IB Gateway **4001 未在听**，`status.connected=false`，`connectivity_state=disconnected`，`values_trustworthy=false`，`account_ready=false`，`/assistant/v1/positions=[]`。**不能把空持仓当成已清仓**。Mac mini ❌ **离线**（`072d4fa3-…`）→ **不要硬连**。持仓股数沿用 **2026-10-10 05:07 HKT** 快照（IBKR 3.5761 / INTC 401 / NOK 11010 / SPCX 1，STK；无期权行）；**快照后若有成交，股数可能不准**。
- 关注列表 ✅ **可读**（本档 MacBook HMAC `/assistant/v1/watchlist`；面板 follow 空，watch=NOK，NOK 已在持仓）。
- Finnhub ✅（本档从 MacBook 钥匙串 `ibkr-engine.finnhub-api-key` 在该机前台拉取；盒子 `CopyToBox /tmp` 被拒，**密钥未写入工作目录/仓库**，结果只回传 JSON；拉取结束后已删除该机临时密钥文件）：company-news **67/67**、fail 0、calls **81**（67 只 + general 1 + 持仓/对照报价 13，无 429 补拉）；本窗命中 **30**；持仓窗内 **6**（IBKR 0 / INTC 1 / NOK 0 / SPCX 5；**genuine 发行人官方稿 0**，均为 Yahoo 第三方媒体或误挂）；general **0**。源站公司新闻索引最晚约 **12:56 ET**（`company_index_max_et=11-19 12:56`），general 本窗无条目；稍晚的 CNBC / 官网条目改由 RSS、新闻室与官方页补记。另在同一把钥匙串前台拉取了 Finnhub 报价对照（持仓约 13:47 ET）。
- EDGAR ✅ **67/67**（本窗 14 份，全部为 JPM 例行 424B2；持仓新申报 0）。
- 股票池：持仓 4 + 选股 64 + 关注 1，去重 **67**（重叠：持仓∩选股 SPCX；关注已在持仓 NOK；本档关注列表可读，watch=NOK）。
- 部分降级：Gateway 未连、持仓沿用 10/10 快照；Yahoo BRK.B **404**（77/78）；`spacex.com/updates` **403**（正文为 Cloudflare 1009，香港 IP 被拒）；commerce.gov、英特尔 releases / newsroom.intel.com、特斯拉 IR、BLS 首页/日历、Census 指标/新闻稿 **403**；`dol.gov/ui/data.asp` **503**；纽约联储 Nowcast 本档拉取 **000**；IBKR 新闻稿 URL HTTP 200 但正文是站点 404 页；CNBC 11/19 live updates / day URL **404**（11/18 live 页 200，RSS 条目亦指向该页）；本窗探测的 11/19 后续联储讲稿地址除已挂出的 `jefferson20261119a` 外均为 404（含 `barr20261119a`、`cook20261119a`、`waller20261119a/b`）。

## 1. 宏观

1. **本窗无新的官方宏观打印或新挂出的理事会讲稿（只记不抬）**：美联储 `press_all` / 货币政策 RSS 无本窗新声明；FOMC 纪要仍为 11/18 已处理条目。已挂出的副主席杰斐逊讲稿 `jefferson20261119a`（约 09:25 ET）属第一档 SHORT = **续**（本窗 Google News 约 12:38 ET 为同一讲稿的媒体转述，不另抬）。本窗按地址探测 `powell/williams/warsh/kashkari/barr/bowman/waller/cook` 的 11/19 讲稿页以及 `jefferson20261119b/c`、`monetary20261119a/b` 均为 **404**。日历中的 **Barr 14:15 ET** 讨论页仍为 404，本窗止于约 13:41 ET、未到点、**不预判**。
2. **11:00 ET 执法处分稿的更正说明（续，只记不抬）**：第三档已核官网正文并只记不抬的 First Security Bancorp 前雇员 Rush F. Harding III 处分稿，本档再核 `enforcement20261119a.htm`，仍是同一篇 11:00 ET 稿。官网页脚注明：2026-11-19 曾把处分类型误写为 “Consent Prohibition”，已更正为 **Consent Cease-and-Desist Order**（同意停止令，不是禁止令）。这是已记条目的勘误，不是新的宏观打印或 FOMC 声明，**不另抬**。第三档若写过「同意禁止令」，以本档官网更正为准。
3. **已处理宏观标续**：十月 LEI（第二档只记不抬）、BIS IFR、11/18 FOMC 纪要、巴尔 11/18 讲稿、初请失业金与费城联储制造业调查，均为 **续**。本窗 Google News 约 13:34 ET「初请失业金增加 1,000」为上午官方打印的后续媒体复述，**不另抬**。
4. **白宫三边声明（续，只记不抬）**：第三档已按官网正文补记《U.S.-Russia-China Heads of State Declaration toward Peace》。本窗白宫简报室仍可见该声明，未见本窗新挂出的政府数据打印或 FOMC 级声明，**不另抬**。
5. **Anthropic 上市与盘中股指继续回落（媒体+价量，只记不抬）**：Anthropic 纳斯达克上市已在第一档按媒体报道只记不抬，第四档已记盘中股指/VIX 波动。本窗 CNBC 约 13:24–13:40 ET 续报上市首日（媒体称开盘约 $111.50、市值一度约 $2 万亿）以及「道指回落约 800 点、获利回吐」等标题；Reuters 等亦有对照 SpaceX 上市的媒体稿，不是持仓发行人官方声明。Yahoo chart 约 **13:44 ET**（相对周三收盘）：道指 `^DJI` 约 **49406.27（−1.58%，约跌 792 点）**，日内高/低约 50454.81 / 49091.92；标普 500 `^GSPC` 约 **7229.07（−1.29%）**，高/低约 7415.64 / 7193.83；纳指 `^IXIC` 约 **24098.48（−1.36%）**，高/低约 24939.62 / 24005.47。VIX 约 **13:29 ET** 报 **27.04（+10.10%）**，日内高/低约 28.99 / 21.84。期货约 13:34 ET：`ES=F` 约 **7264.5（−1.04%）**，`NQ=F` 约 **26904.75（−1.04%）**，`YM=F` 约 **49555（−1.43%）**。价量与媒体数字单独不够抬成 major_macro。
6. **利率 / 油价 / 黄金**（Yahoo）：10 年期美债收益率 `^TNX` 约 13:29 ET 报 **5.058%（−0.16%）**。WTI `CL=F` 约 13:34 ET 报 **$83.28（+1.18%）**，Brent `BZ=F` 约 13:33 ET 报 **$90.05（+0.99%）**。黄金期货 `GC=F` 约 13:34 ET 报 **3685.1（−1.52%）**。本窗国际媒体有「伊朗战事与原油」评论，与即期油价方向并不一致，属媒体意见，不作为官方依据，只记不抬。

## 2. 公司（并集命中）

### 持仓

1. **【持仓】INTC** · 本窗 **无 8-K、无新闻室新的 18A 客户官方稿**。英特尔官网新闻室本档仍可见 11/19「Quantum Computing Explained」解释性稿（`/content/www/us/en/newsroom/news/artificial-intelligence/quantum-computing-explained.html`），以及已报的 11/18 Microsoft Azure 合作稿与「AI Global Impact festival Winners」= **续**；该解释性稿不是 18A 客户或业绩硬声明，**不抬 material_new**。Google News 约 13:03 ET「Why Is Intel Stock Surging? First 18A-P Chip Customer…」仍是盘前已记的会议讲话媒体转述，不是本窗新闻室稿或 8-K，**续、不抬**。Finnhub 持仓窗内 **1** 条，为 Yahoo 误挂的 AMD 估值评论（「AMD Is Actually Cheap…」），**genuine 0**。Yahoo 约 13:44 ET 报 **$56.49（+3.33%）**，日内高/低约 59.44 / 54.85；Finnhub 约 13:47 ET 报 56.33 / 前收 54.67（+3.04%），高/低约 59.45 / 54.85。价量 alone 不够抬。
2. **【持仓】SPCX** · 本窗 **无 8-K**。`spacex.com/updates` 本档盒子 curl **403**（Cloudflare 1009，香港 IP 被拒），无可引用新官方更新。Finnhub 持仓窗内 **5** 条，均为 Yahoo 上 Anthropic 上市对照或评论稿（「Remember What Musk’s SpaceX Did After Its Debut」等），**genuine 发行人官方稿 0**。CNBC 约 **12:59 ET** 报道总统最新财务披露中，其账户曾在 9 月买入 Nvidia、Palantir 与 SpaceX，时点接近联邦合同与白宫往来；这是媒体对个人披露的转述，**不是 SpaceX 官方更新或 8-K**，只记不抬。已报的马斯克合并相关、$40B / Nvidia / Starshield / Qualcomm 等，均为 **续**。Yahoo 约 13:44 ET 报 **$137.89（−3.91%）**，日内高/低约 147.29 / 135.50；Finnhub 约 13:47 ET 报 137.88 / 前收 143.50（−3.92%），高/低约 147.29 / 135.50。价量 alone 不够抬。
3. **【持仓】NOK** · 本窗 **无 8-K、未核到官网新稿**（新闻室页为脚本型页面，本档未解析到可引用的新官方稿）。Finnhub 持仓窗内 **0**。Yahoo / Google News 本窗无新的诺基亚条目。Yahoo 约 13:44 ET 报 **$7.545（−0.59%）**，日内高/低约 7.85 / 7.465；Finnhub 约 13:47 ET 报 7.56 / 前收 7.59（−0.40%），高/低约 7.85 / 7.465。不够抬。
4. **【持仓】IBKR** · 本窗 **无 8-K**。投资者关系页可打开，新闻稿 URL HTTP 200 但正文仍是站点 404 页，**未核到新官方稿**。Finnhub 持仓窗内 **0**。Yahoo / Google News 本窗无新的 IBKR 条目。Yahoo 约 13:44 ET 报 **$76.07（−0.50%）**，日内高/低约 79.08 / 74.65；Finnhub 约 13:47 ET 报 76.08 / 前收 76.45（−0.48%），高/低约 79.13 / 74.65。不够抬。

#### 选股 / 关注命中（摘要）

- **AMD**（选股）：第三档已记的 Hunterbrook 空头报告（指称对华敞口 / 出口管制疑虑）本窗 CNBC 约 13:24 ET、Yahoo 约 12:43–13:35 ET 续报；Yahoo 约 13:44 ET 报 **$483.68（−8.76%）**，日内高/低约 555.01 / 470.56；Finnhub 约 13:47 ET 报 482.45（−9.00%）。属选股侧媒体事件，**不抬成宏观或持仓硬事件**。
- **Anthropic 上市相关**：大量挂在 NVDA / SPCX / AMD / AMZN 等第三方索引下，属市场与板块稿，不是持仓发行人官方声明。第一档已只记不抬，本窗为盘中后续。
- **NVDA**（选股）：本窗多为接班与 Anthropic 对照的媒体稿，非本窗官方新闻室稿；Yahoo 约 13:44 ET 报 **$148.68（−1.51%）**。只记。CNBC 12:59 ET 财务披露稿亦提及 9 月买入 Nvidia，同上，只记不抬。
- **AMZN**（选股）：CNBC 约 13:03–13:24 ET 有纽约外卖劳工法案与世界杯转播权竞标等媒体稿，不是持仓；Yahoo 约 13:44 ET 报 **$260.22（−2.81%）**。只记。
- **JPM**（选股）：EDGAR 本窗仅见例行定价补充（见下）。不是持仓。
- **UNH / NBIS**（选股）：Yahoo 约 13:44 ET 分别约 **−4.39% / −6.68%**，本窗未核到新的发行人官方硬声明，只在行情样本留价，不另抬。
- 关注列表仍为 watch=NOK（已在持仓），无新增关注代码。

### SEC EDGAR（11/19 约 12:36 ET – 约 13:45 ET）

读取 **67/67**，本窗命中 **14**，持仓 **0**。全部为 **JPM** 例行发行定价补充：424B2 ×14（约 12:37–13:32 ET；其中定价补充与初步定价补充均有）。不构成持仓硬事件。

### 行情样本（Yahoo chart，约 13:44 ET；期货/油价/黄金约 13:33–13:34 ET；VIX / TNX 约 13:29 ET；相对周三收盘。Finnhub 持仓报价约 13:47 ET：IBKR 76.08、INTC 56.33、NOK 7.56、SPCX 137.88，与 Yahoo 最后一笔略有差异）

| 标的 | 约 13:44 ET | 相对周三收盘 | 日内高/低 |
| --- | --- | --- | --- |
| IBKR | 76.07 | −0.50% | 79.08 / 74.65 |
| INTC | 56.49 | +3.33% | 59.44 / 54.85 |
| NOK | 7.545 | −0.59% | 7.85 / 7.465 |
| SPCX | 137.89 | −3.91% | 147.29 / 135.50 |
| ^DJI | 49406.27 | −1.58% | 50454.81 / 49091.92 |
| ^GSPC | 7229.07 | −1.29% | 7415.64 / 7193.83 |
| ^IXIC | 24098.48 | −1.36% | 24939.62 / 24005.47 |
| ^VIX | 27.04（13:29 ET） | +10.10% | 28.99 / 21.84 |
| NVDA | 148.68 | −1.51% | 158.13 / 147.82 |
| AMD | 483.68 | −8.76% | 555.01 / 470.56 |

只报事实，不构成买卖建议。

### 结论与推送

- `material_new_holding_event` = **false**（持仓四只本窗无发行人 8-K / 新的官网硬声明；EDGAR 持仓新申报 0；Finnhub 持仓窗内 6 条均为第三方媒体或误挂、genuine 0；INTC 新闻室 11/19 仍为解释性稿，18A 客户仍为前档已记的会议讲话媒体转述；Azure 官网稿已在前档记入；SPCX / NOK / IBKR 无新官方稿；CNBC 财务披露稿不是 SpaceX 官方更新；价量单独不够抬。）
- `major_macro` = **false**（本窗无新的官方宏观打印或新挂出的理事会讲稿；11:00 ET 执法处分已在第三档只记不抬，本档仅补记官网对处分类型的勘误；白宫三边声明已在第三档只记不抬；杰斐逊讲稿已在第一档 SHORT；十月 LEI、BIS IFR、FOMC 纪要、巴尔 11/18 讲稿已处理并标续；初请失业金与费城联储已只记不抬；Anthropic 上市与股指/VIX 波动为媒体+价量，不抬；Barr 14:15 ET 讨论页仍 404，不预判。）
- `should_push_user` = **false**（**SILENT**：无持仓新硬事件，亦无新的重大宏观；不向峰哥短推「无变化」。）

生成：2026-11-20 02:5x HKT · #134 盘中新闻（定时·第五档·部分降级·MacBook在线但Gateway未连、Mac mini离线·持仓快照·关注可读·Finnhub 67/67·EDGAR 67/67·SILENT·无新官方宏观打印、持仓无新硬事件、执法处分类型勘误与Anthropic/股指波动只记不抬） · 只读

## 盘中 · 2026-11-19 约 14:35 ET（03:35 HKT Fri Nov 20）· 定时 · 盘中新闻 · 第六档 · 部分降级 · SILENT

- 触发：`2026-11-19T19:35:10.019Z` ≈ **14:35:10 ET / 03:35:10 HKT**，较 :34 约晚 **1 分 10 秒**（OBS-036，timing exact / lateMinutes 约 1；仍是盘中第六档，也是本交易日盘中最后一档；**勿改 cron**）。
- 窗口：11/19 约 **13:41–14:35 ET**（上档第五档止于约 13:41 ET）。
- MacBook ✅ **在线**（`6720f21c-…`，约 03:37 HKT `ListMachines`）：合天引擎 **8787** 在听（Python PID 2692），`/tmp/asst_get.py` HMAC 可读；IB Gateway **4001 未在听**，`status.connected=false`，`connectivity_state=disconnected`，`values_trustworthy=false`，`account_ready=false`，`/assistant/v1/positions=[]`。**不能把空持仓当成已清仓**。Mac mini ❌ **离线**（`072d4fa3-…`）→ **不要硬连**。持仓股数沿用 **2026-10-10 05:07 HKT** 快照（IBKR 3.5761 / INTC 401 / NOK 11010 / SPCX 1，STK；无期权行）；**快照后若有成交，股数可能不准**。
- 关注列表 ✅ **可读**（本档 MacBook HMAC `/assistant/v1/watchlist`；面板 follow 空，watch=NOK，NOK 已在持仓）。
- Finnhub ✅（本档从 MacBook 钥匙串 `ibkr-engine.finnhub-api-key` 取出后，经允许目录 `CopyToBox` 到盒子 `/tmp` 再拉取；**密钥未写入工作目录/仓库**，拉取结束后删除临时文件）：company-news **67/67**、fail 0、calls **102**（67 只 + 7 只曾 429 后补拉成功 + general 1 + 持仓/对照报价 13）；本窗命中 **0**；持仓窗内 **0**（**genuine 发行人官方稿 0**）；general **2**。源站公司新闻索引本窗无条目（`company_index_max_et=null`），general 最晚约 **13:55 ET**；稍晚的 CNBC / Yahoo / 官网条目改由 RSS、新闻室与官方页补记。另在同一把钥匙串拉取了 Finnhub 报价对照（持仓约 14:39 ET）。
- EDGAR ✅ **67/67**（本窗 11 份，全部为 JPM 例行 424B2 / 424B3 / FWP；持仓新申报 0）。
- 股票池：持仓 4 + 选股 64 + 关注 1，去重 **67**（重叠：持仓∩选股 SPCX；关注已在持仓 NOK；本档关注列表可读，watch=NOK）。
- 部分降级：Gateway 未连、持仓沿用 10/10 快照；Yahoo BRK.B **404**（77/78）；`spacex.com/updates` **403**（Cloudflare 1009，香港 IP 被拒）；commerce.gov、英特尔 releases / newsroom.intel.com、特斯拉 IR、BLS 首页/日历、Census 指标/新闻稿 **403**；IBKR 新闻稿 URL HTTP 200 但正文是站点 404 页；CNBC 11/19 live updates / day URL **404**（11/18 live 页 200）；本窗探测的 11/19 后续联储讲稿地址除已挂出的 `jefferson20261119a` 与已记的 `enforcement20261119a` 外均为 404（含 `barr20261119a/b`、`cook20261119a`、`waller20261119a/b`）。Finnhub 公司新闻索引本窗落后于 Yahoo / CNBC RSS。

## 1. 宏观

1. **本窗无新的官方宏观打印或新挂出的理事会讲稿（只记不抬）**：美联储 `press_all` / 货币政策 RSS 无本窗新声明；FOMC 纪要仍为 11/18 已处理条目。已挂出的副主席杰斐逊讲稿 `jefferson20261119a`（约 09:25 ET）属第一档 SHORT = **续**。本窗按地址探测 `powell/williams/warsh/kashkari/barr/bowman/waller/cook/hammack/musalem/schmid` 的 11/19 讲稿页以及 `jefferson20261119b/c`、`monetary20261119a/b` 均为 **404**。日历与 11 月活动页显示，**Barr 在 FinRegLab 2026 AI Symposium 的讨论为 11/20（周五）下午 2:15 ET**，不是本窗；`barr20261119a.htm` / `barr20261119b.htm` 仍为 404。库克 11/19 12:15 p.m. 在智利央行年会的讲稿页 `cook20261119a.htm` 仍为 404。均 **不预判未公布内容**。
2. **已处理宏观标续**：11:00 ET 执法处分稿（第三档只记不抬，第五档已按官网更正为 Consent Cease-and-Desist Order / 同意停止令）、白宫三边声明《U.S.-Russia-China Heads of State Declaration toward Peace》（第三档只记不抬）、11/18 白宫亚洲经济协议事实清单（已在 11/18 盘中补记并只记不抬；本档简报室仍可见，日期条写 November 19，不另抬）、十月 LEI（第二档只记不抬）、BIS IFR、11/18 FOMC 纪要、巴尔 11/18 讲稿、初请失业金与费城联储制造业调查，均为 **续**。
3. **联邦公报补记：FinCEN 客户尽职调查拟议规则（只记不抬）**：今日《联邦公报》条目 [2026-23614](https://www.federalregister.gov/documents/2026/11/19/2026-23614/customer-due-diligence-requirements-for-covered-financial-institutions)（财政部 / FinCEN，类型为 **Proposed Rule**，不是最终规则）。摘要称拟加强 Customer Due Diligence Rule，使受覆盖金融机构收集足够信息核验法人客户受益所有人身份，并在评估风险相关时有权索取更多信息（包括与合法移民身份及就业授权有关的信息）；依据为行政令 14406。属 11/19 联邦公报刊登的拟议规则，通常在上午刊出，**不是本窗新打印，也不是 FOMC 或宏观数据稿**；前几档未记，本档补记，**不抬**。
4. **Anthropic 上市与盘中股指继续回落（媒体+价量，只记不抬）**：Anthropic 纳斯达克上市已在第一档按媒体报道只记不抬，第四、第五档已记盘中股指/VIX 波动。本窗 CNBC 约 14:18–14:31 ET 续报「道指下跌约 800–900 点、获利回吐」以及市值一度逾 2 万亿美元等媒体标题；Bloomberg「Stocks Fall as Anthropic Debut Not an AI All-Clear」等亦为市场稿，不是持仓发行人官方声明或政府宏观打印。Yahoo chart 约 **14:37 ET**（相对周三收盘）：道指 `^DJI` 约 **49393.32（−1.60%，约跌 805 点）**，日内高/低约 50454.81 / 49091.92；标普 500 `^GSPC` 约 **7229.10（−1.29%）**，高/低约 7415.64 / 7193.83；纳指 `^IXIC` 约 **24104.71（−1.33%）**，高/低约 24939.62 / 23989.61。VIX 约 **14:22 ET** 报 **27.58（+12.30%）**，日内高/低约 28.99 / 21.84。期货约 14:27 ET：`ES=F` 约 **7247.0（−1.27%）**，`NQ=F` 约 **26837.75（−1.28%）**，`YM=F` 约 **49451（−1.64%）**。价量与媒体数字单独不够抬成 major_macro。
5. **利率 / 油价 / 黄金**（Yahoo）：10 年期美债收益率 `^TNX` 约 14:22 ET 报 **5.064%（−0.04%）**。WTI `CL=F` 约 14:27 ET 报 **$82.52（+0.26%）**，Brent `BZ=F` 约 14:27 ET 报 **$89.47（+0.34%）**。黄金期货 `GC=F` 约 14:27 ET 报 **3679.3（−1.67%）**。本窗 Google News 仍有「伊朗战事与原油」评论，与即期油价小幅上涨并不自动对应，属媒体意见，不作为官方依据，只记不抬。

## 2. 公司（并集命中）

### 持仓

1. **【持仓】INTC** · 本窗 **无 8-K、无新闻室新的 18A 客户或业绩硬声明**。英特尔官网新闻室本档可见 11/19 新解释性稿「Intel and Microsoft: Building security for the AI PC, together」（`/content/www/us/en/newsroom/news/artificial-intelligence/microsoft-ai-pc-security.html`），正文讲 Intel vPro 与 Windows 11 Pro 在 AI PC / agentic 场景下的安全协作，是专题说明，**不是 18A 客户、产能或业绩硬声明，不抬 material_new**。已报的 11/19「Quantum Computing Explained」、11/18 Microsoft Azure 合作稿与「AI Global Impact festival Winners」= **续**。Finnhub 持仓窗内 **0**。Yahoo / Google News 本窗多为估值/工厂现金/Anthropic 对照等第三方稿，以及已报的 18A 会议讲话媒体转述，**续、不抬**。Yahoo 约 14:37 ET 报 **$56.41（+3.18%）**，日内高/低约 59.44 / 54.85；Finnhub 约 14:39 ET 报 56.24 / 前收 54.67（+2.87%），高/低约 59.45 / 54.85。价量 alone 不够抬。
2. **【持仓】SPCX** · 本窗 **无 8-K**。`spacex.com/updates` 本档盒子 curl **403**（Cloudflare 1009，香港 IP 被拒），无可引用新官方更新。Finnhub 持仓窗内 **0**。Yahoo 约 **14:30 ET** 转载「Cameron County rejects tax abatement for SpaceX’s $24B data center」。核公开地方报道：卡梅伦县委员于 **11/17（周二）** 以 3–2 否决为拟议的约 240 亿美元数据中心及天然气电厂安排 12 月听证会（从而未推进 10 年、100% 税收减免申请）；地方媒体随后引述 SpaceX **11/18（周三）** 的公开说明（称拟议安排本想通过 PILOT 提供更可预期的县收入，并表示期待继续与地方辖区讨论）。这是对本窗之前已发生的县议会程序表决与公司说明的媒体转述，**不是本窗新的 8-K 或 spacex.com 官方更新**，本流水线此前各档未记，本档补记，**只记不抬**。已报的总统财务披露中提及买入 SpaceX、马斯克合并相关、$40B / Nvidia / Starshield / Qualcomm 等，均为 **续**。Yahoo 约 14:37 ET 报 **$137.82（−3.96%）**，日内高/低约 147.29 / 135.50；Finnhub 约 14:39 ET 报 137.59 / 前收 143.50（−4.12%），高/低约 147.29 / 135.50。价量 alone 不够抬。
3. **【持仓】NOK** · 本窗 **无 8-K、未核到 11/19 新官方稿**。新闻室/稿件列表可见 11/18「Nokia powers CMC Networks’ EMEA-R corridor」等更早条目，不在本窗，不另抬。Finnhub 持仓窗内 **0**。Yahoo / Google News 本窗无新的诺基亚条目。Yahoo 约 14:37 ET 报 **$7.59（0.00%）**，日内高/低约 7.85 / 7.465；Finnhub 约 14:39 ET 报 7.58 / 前收 7.59（−0.13%），高/低约 7.85 / 7.465。不够抬。
4. **【持仓】IBKR** · 本窗 **无 8-K**。投资者关系页可打开，新闻稿 URL HTTP 200 但正文仍是站点 404 页，**未核到新官方稿**。Finnhub 持仓窗内 **0**。Yahoo / Google News 本窗无新的 IBKR 条目。Yahoo 约 14:36 ET 报 **$76.21（−0.31%）**，日内高/低约 79.08 / 74.65；Finnhub 约 14:39 ET 报 76.13 / 前收 76.45（−0.42%），高/低约 79.13 / 74.65。不够抬。

#### 选股 / 关注命中（摘要）

- **AMD**（选股）：第三档已记的 Hunterbrook 空头报告本窗仍有媒体续报；Yahoo 约 14:37 ET 报 **$490.18（−7.54%）**，日内高/低约 555.01 / 470.56；Finnhub 约 14:39 ET 报 488.84（−7.79%）。属选股侧媒体事件，**不抬成宏观或持仓硬事件**。
- **Anthropic 上市相关**：大量挂在 NVDA / SPCX / AMD / AMZN / GOOGL 等第三方索引下，属市场与板块稿，不是持仓发行人官方声明。第一档已只记不抬，本窗为盘中后续。
- **WMT**（选股）：CNBC 约 14:19 ET 报道沃尔玛上调展望、首席执行官表示将尽量保持低价；属选股侧业绩/展望媒体稿，不是持仓，只记不抬。Yahoo 约 14:37 ET 报 **$126.52（−0.66%）**。
- **AMZN**（选股）：CNBC 约 14:29 ET 报道亚马逊就纽约市外卖相关法案做应用内说明，属选股侧政策/媒体稿，只记。Yahoo 约 14:37 ET 报 **$259.43（−3.10%）**。
- **NVDA**（选股）：本窗多为 Anthropic 对照、财务披露与评论稿；新闻室可见 11/19 GeForce NOW 黑色星期五优惠博客，不是持仓硬声明。Yahoo 约 14:37 ET 报 **$148.54（−1.60%）**。只记。
- **JPM / V**（选股）：Yahoo 约 14:03 ET 有摩根大通、Visa、万事达披露第三方供应商网络事件的媒体稿；EDGAR 本窗仅见摩根大通例行定价补充（见下）。不是持仓。
- **UNH / NBIS**（选股）：Yahoo 约 14:37 ET 分别约 **−4.70% / −7.14%**，本窗未核到新的发行人官方硬声明，只在行情样本留价，不另抬。
- 关注列表仍为 watch=NOK（已在持仓），无新增关注代码。

### SEC EDGAR（11/19 约 13:41 ET – 约 14:40 ET）

读取 **67/67**，本窗命中 **11**，持仓 **0**。全部为 **JPM** 例行发行文件：424B2 ×9、424B3 ×1、FWP ×1（约 13:45–14:24 ET；定价补充、初步定价补充与 fact sheet 均有）。不构成持仓硬事件。

### 行情样本（Yahoo chart，持仓/股指约 14:36–14:37 ET；期货/油价/黄金约 14:27 ET；VIX / TNX 约 14:22 ET；相对周三收盘。Finnhub 持仓报价约 14:39 ET：IBKR 76.13、INTC 56.24、NOK 7.58、SPCX 137.59，与 Yahoo 最后一笔略有差异）

| 标的 | 约 14:37 ET | 相对周三收盘 | 日内高/低 |
| --- | --- | --- | --- |
| IBKR | 76.21 | −0.31% | 79.08 / 74.65 |
| INTC | 56.41 | +3.18% | 59.44 / 54.85 |
| NOK | 7.59 | 0.00% | 7.85 / 7.465 |
| SPCX | 137.82 | −3.96% | 147.29 / 135.50 |
| ^DJI | 49393.32 | −1.60% | 50454.81 / 49091.92 |
| ^GSPC | 7229.10 | −1.29% | 7415.64 / 7193.83 |
| ^IXIC | 24104.71 | −1.33% | 24939.62 / 23989.61 |
| ^VIX | 27.58（14:22 ET） | +12.30% | 28.99 / 21.84 |
| NVDA | 148.54 | −1.60% | 158.13 / 147.82 |
| AMD | 490.18 | −7.54% | 555.01 / 470.56 |

只报事实，不构成买卖建议。

### 结论与推送

- `material_new_holding_event` = **false**（持仓四只本窗无发行人 8-K / 新的官网硬声明；EDGAR 持仓新申报 0；Finnhub 持仓窗内 0；INTC 新闻室本窗「AI PC security」为解释性稿，18A 客户仍为前档已记的会议讲话媒体转述；Azure 官网稿已在前档记入；SPCX 卡梅伦县税收减免是 11/17 表决与 11/18 公司说明的媒体转述，不是本窗官方更新；NOK / IBKR 无新官方稿；价量单独不够抬。）
- `major_macro` = **false**（本窗无新的官方宏观打印或新挂出的理事会讲稿；杰斐逊讲稿已在第一档 SHORT；11:00 ET 执法处分、白宫三边声明、11/18 亚洲经济协议事实清单、十月 LEI、BIS IFR、FOMC 纪要、巴尔 11/18 讲稿已处理并标续；初请失业金与费城联储已只记不抬；FinCEN 客户尽职调查为今日联邦公报上的拟议规则，补记不抬；Anthropic 上市与股指/VIX 波动为媒体+价量，不抬；Barr 讨论按日历为 11/20 14:15 ET，库克讲稿页仍 404，不预判。）
- `should_push_user` = **false**（**SILENT**：无持仓新硬事件，亦无新的重大宏观；不向峰哥短推「无变化」。）

生成：2026-11-20 03:42 HKT · #134 盘中新闻（定时·第六档·部分降级·MacBook在线但Gateway未连、Mac mini离线·持仓快照·关注可读·Finnhub 67/67·EDGAR 67/67·SILENT·无新官方宏观打印、持仓无新硬事件、卡梅伦县税收媒体稿与英特尔解释性稿只记不抬） · 只读
