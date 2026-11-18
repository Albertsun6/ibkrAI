# 盘中新闻 · 2026-11-18（#134 · 模式：盘中定时 · 第一档 · 部分降级）

数据时间（美东）：**2026-11-18 约 08:40 ET – 约 09:38 ET**（港时约 **21:40 – 22:38 HKT**；本档触发 **2026-11-18T14:38:36.935Z ≈ 09:38:36 ET / 22:38:36 HKT**，较 :34 目标约 **晚 4 分 37 秒**；与 OBS-036 同类，**仍是盘中第一档，勿改 cron**；**周三盘中第一档**，含 09:30 ET 开盘后约 8 分钟；**美东冬令时 EST=UTC−5**。上档盘前已覆盖 11/17 约 16:20 – 11/18 约 08:40 ET，那段已报项本档标「续」，勿再抬。）
行情状态：文中价位、涨跌幅为 Yahoo Finance 公开页 / Finnhub quote 口径，**非** Gateway 持仓估值。个股与股指 Yahoo chart 取样约 **09:40 ET**（相对周二收盘）；股指期货与油价约 **09:30 ET**，VIX / 10 年期约 **09:25 ET**；Finnhub 持仓报价约 **09:39–09:40 ET** 作交叉核对。
上次运行：`premarket_news` = 2026-11-18T13:35:40.062Z（11/18 盘前，**SILENT**，**本窗起点**）；`intraday_news` = 11/17 第六档 ~14:39 ET（SILENT）；`intraday_range` = 2026-11-18 05:00 HKT 收盘后区间（ok_degraded，基于 11/17 周二收盘、供 11/18 周三，**SILENT**）；11/16 盘中第一档 **SHORT**（商务部 BIS 临时最终规则 RIN 0694-AK50）

数据源状态：
- MacBook ✅ **在线**（`6720f21c-…`，约 22:38–22:40 HKT `ListMachines`）：合天引擎 **8787** 在听（Python PID 2692），HMAC 可读；IB Gateway **4001 未在听**，`status.connected=false`，`connectivity_state=disconnected`，`values_trustworthy=false`，`account_ready=false`，`/assistant/v1/positions=[]`。**不能把空持仓当成已清仓**。Mac mini ❌ **离线**（`072d4fa3-…`）→ **不要硬连**。持仓股数沿用 **2026-10-10 05:07 HKT** 快照（IBKR 3.5761 / INTC 401 / NOK 11010 / SPCX 1，STK；无期权行）；**快照后若有成交，股数可能不准**。
- 关注列表 ✅ **可读**（本档 MacBook HMAC `/assistant/v1/watchlist`；面板 follow 空，watch=NOK，NOK 已在持仓）。上次成功读取此前是 2026-11-12 21:37 HKT，口径相同。
- 选股：64 只，与 GitHub main / MacBook `restart/engine/config/stock_picks.json` 及上档盘前种子一致（sha256 `dad4b148…`，generated_at 2026-10-04）。宇宙去重 **67**。
- Finnhub ✅（盒子已有 `/tmp/finnhub_key.txt`，密钥未写入工作目录/仓库）：company-news **67/67**、fail 0（初拉后 6 只 429 已补拉成功：VST / WAL / WMT / WPM / XEL / XOM）；calls **101**；本窗命中 **22**；持仓窗内 **3**（SPCX 2 / INTC 1 / NOK 0 / IBKR 0；**genuine 发行人官方稿 0**，均为第三方媒体或误挂）；general **3**。源站公司新闻索引最晚约 **09:05 ET**，general 最晚约 **09:09 ET**，开盘后稍晚的 CNBC / 官网条目改由 RSS、新闻室与 WebFetch 补记。
- SEC EDGAR ✅ **67/67**（UA「ibkrAI research albert@example.com」；受理时间转 EST；INTC 首次 `submissions` 403，同 UA 重试后 200，本窗 0 条）：本窗命中 **3**，**持仓新申报 0**；JPM 例行 424B2 两份，AMZN 例行 144 一份，见下。
- 补充：CNBC / Fed RSS（Fed press_all / press_monetary 与讲稿 RSS 本窗无新货币政策声明或新讲稿；最新讲稿仍是 11/17 沃勒支付稿）、Yahoo Finance chart / 期货公开价（**BRK.B Yahoo 代码 404**，其余 **77/78** 成功）、Yahoo/Google News RSS、Federal Register 0694-AK50 API（本档仍 **0**）、持仓/选股官网新闻室、WebFetch / WebSearch。Exa 本档未用。`spacex.com/updates`、特斯拉 IR、部分英特尔 releases URL、IBKR 新闻页、商务部新闻、普查局指标页本档盒子 curl 为 **403** 或 Cloudflare；CNBC 11/18 live updates / 日页 URL **404**。BLS 首页 Access Denied。Nowcast 页仍为等待稍后发布的既有提示，未见新点。

股票池：持仓 4 + 选股 64 + 关注 1，去重 **67**（重叠：持仓∩选股 SPCX；关注已在持仓 NOK；本档关注列表可读，watch=NOK）。

---

## 1. 宏观

1. **联储 / 官方日历（本窗无新打印）**：董事会新闻稿 RSS、货币政策 RSS 与 2026 讲稿页本档均无 11/18 新稿（猜测的 `*20261118a.htm` 与 FOMC 纪要页均为官方 404）。讲稿页 Last Update 仍为 **November 17, 2026**。预告仍在：待售住房 **10:00 ET**、FOMC 纪要 **14:00 ET**，以及 Barr / Williams / Kashkari 等后续安排。**不预判未公布内容**。
2. **沃勒「更大幅度加息 / 更积极应对通胀」媒体复述（续，勿再抬）**：Google News / Reuters 等本窗仍在转述沃勒接受 CNBC 采访、主张更快收紧或可能需要多次加息。盘前档已核：这是媒体采访转述，本窗仍无新的官网讲稿或 FOMC 声明，**续、不抬**。
3. **住房开工与许可、零售销售等已报数据（续）**：普查局十月新住宅开工与许可已在盘前档核官方文本并**只记不抬**。零售销售媒体本窗有复述稿，官方打印已在前档记下，**续**。MBA 抵押贷款申请等若有今早 07:00 ET 官方系列，也落在盘前窗，本档不另抬。
4. **BIS IFR（续）**：联邦公报 API 检索 RIN **0694-AK50** 本档仍 **0**；11/18 当日公报条目未见该临时最终规则刊登。已在 11/16 第一档 **SHORT**，本档标 **续**。
5. **期指 / 现货 / 波动 / 利率 / 油价**（Yahoo）：开盘后约 09:40 ET，标普 500 `^GSPC` 约 **7336.73（−0.05%）**，纳指 `^IXIC` 约 **24384.12（+0.23%）**，道指 `^DJI` 约 **50497.61（−0.52%）**。期货约 09:30 ET：`ES=F` 约 **7369.25（+0.14%）**，`NQ=F` 约 **27222.25（+0.54%）**，`YM=F` 约 **50629（−0.37%）**。VIX 约 **24.33（−4.44%，09:25 ET）**。WTI `CL=F` 约 **$84.01（−0.76%）**，Brent `BZ=F` 约 **$90.07（−0.33%）**。10 年期美债收益率 `^TNX` 约 **5.085%（−0.35%）**。黄金期货 `GC=F` 约 **$3779.0（−2.20%）**。CNBC / Reuters 头条多为英伟达财报后纳指期货偏强、道指偏弱；价量单独不够另抬。

---

## 2. 公司（并集命中）

### 持仓

1. **【持仓】SPCX** · Finnhub 本窗 2 条，**genuine 发行人官方稿 0**。09:05 ET Yahoo / Motley Fool 评论稿称 Anthropic 与 SpaceX 有总额至多 **$120.5 billion**、至 2029 年的算力合同，并写月费约 $3.1 billion、任一方可在 2027 年一季后提前 90 天退出（[Fool 11/18 08:45 ET](https://www.fool.com/investing/2026/11/18/anthropic-pay-spacex-120-billion-compute-ipo/)）。这是第三方解读，**不是** SpaceX 或 Anthropic 本窗可核到的发行人 8-K / 官网稿；`spacex.com/updates` 本档仍 403，EDGAR 持仓新申报 0。另一条 08:55 ET「Anthropic IPO 可能是陷阱」只是把 SpaceX 上市对比写进相关代码，**误挂**。既有 SpaceXSI / 融资传闻 / SpaceX–Tesla / Starshield 均为续。Yahoo 约 09:40 ET 报 **$143.20（+1.06%）**，日内高/低约 144.78 / 141.59。→ **不够抬**。
2. **【持仓】INTC** · Finnhub 本窗 1 条：24/7 Wall St. 08:47 ET 评论稿（[原文](https://247wallst.com/investing/2026/11/18/nvidia-just-cut-its-intel-stake-intel-is-down-40-in-a-month-wheres-the-stock-headed/)）复述英伟达 **11/16** 的 13F-HR：截至 9 月 30 日持有 161,082,488 股英特尔，较此前 214,776,632 股约减少 25%。该申报受理时间为 **11/16 11:35 ET**，已在本窗之前；英特尔本窗 submissions 重试后 **0** 条新申报，新闻室未见 11/18 新稿（页上「November 18, 2025」是去年旧闻）。裁员 buzz 仍未核到官方，**续**。Yahoo 约 09:40 ET 报 **$54.11（−1.92%）**，日内高/低约 56.00 / 53.53。→ **第三方复述旧 13F，不够抬**。
3. **【持仓】NOK** · Finnhub 本窗 0 条，本窗无新申报。盘前档写新闻室主要为前端壳、未核到可引用新稿；本档从官网列表补记一篇落在盘前窗的官方新闻稿：[《Nokia powers CMC Networks’ EMEA-R corridor, connecting key hubs across Europe, the Middle East and Africa》](https://www.nokia.com/newsroom/nokia-powers-cmc-networks-emea-r-corridor-connecting-key-hubs-across-europe-the-middle-east-and-africa/)，新闻室标注 **18 November 2026 | 09:00 AM Europe/Amsterdam**（约 **03:00 ET**，在本窗起点 08:40 ET 之前）。官方：Nokia 光传输（1830 Photonic Service Switch）支撑 CMC Networks 的 EMEA-R 走廊，连接约翰内斯堡、开普敦、吉达、马赛、法兰克福与伦敦六个核心节点，提供 1G / 10G / 100G IPLC 与以太网/一层服务。这是产品与批发网络合作稿，不是 8-K，也不是业绩或指引修订，**补记、不够抬**。Fiber on the Go 已在 11/17 第一档补记，**续**。Google News 一条 AlphaValue/Baader Europe 上调至买入，属卖方点评，不是官方。Yahoo 约 09:40 ET 报 **$7.51（−1.18%）**，日内高/低约 7.66 / 7.46。
4. **【持仓】IBKR** · Finnhub 本窗 0 条。Interactive Brokers 投资者关系页本档未见 11/18 官方稿；新闻页 curl 403。本窗无新 8-K。Yahoo 约 09:40 ET 报 **$76.52（+0.08%）**，日内高/低约 77.20 / 76.33。→ **无新硬事件**。

#### 选股 / 关注命中（摘要）

5. **【选股】NVDA** · 官方三季报 8-K 与 SpaceXSI 表述已在盘前档记下，**续**。董事会设立 National Security and Export Control Oversight Committee 的官网稿标注 November 17, 2026，已在 **11/17 第一档**补记，**续**。本档官网还出现产品博客 [《NVIDIA RTX Spark Compact Desktops Out Now》](https://blogs.nvidia.com/blog/rtx-spark-desktop-local-ai-available-now/)（November 18, 2026），属消费级桌面产品上市，不是财报或指引修订。CNBC 约 09:27 ET 称黄仁勋已同意出席参议院银行委员会，本档未核到国会或英伟达官方听证通知正文。Yahoo 约 09:40 ET 报 **$156.44（+0.63%）**，日内高/低约 159.70 / 155.85。选股产品稿与媒体听证转述 **只记不抬持仓**。
6. **【选股】其他**：WMT / COST 等窗内多为 Brandmovers 或债券收益率评论误挂；PCG / NEE / SO / DUK 共享同一篇加州野火规则评论；BE / GEV 共享 Bloom Energy 评论；GOOGL 一条为 Tiger Global 持仓复盘。未见持仓级官方硬事件。AMD 约 **$500.21（−0.64%）**，UNH 约 **$383.80（−1.53%）**，价量单独不够抬。关注列表本档可读，watch=NOK，见持仓条。

### SEC EDGAR（11/18 约 08:40 ET – 约 09:45 ET）

- **持仓：IBKR / INTC / NOK / SPCX 本窗 0**（INTC 最近一笔仍是 11/16 11:35 ET 的 13F-HR，不在本窗）
- **AMZN 144** · 11/18 09:38 ET（[index](https://www.sec.gov/Archives/edgar/data/1018724/000195917326008114/0001959173-26-008114-index.htm)），例行内部人拟售申报，不抬
- 例行：**JPM 424B2** 2 份

### 行情样本（Yahoo chart，约 09:40 ET；期货/VIX/TNX 约 09:25–09:30 ET；相对周二收盘。Finnhub 持仓报价约 09:39–09:40 ET：IBKR 76.35、INTC 53.68、NOK 7.48、SPCX 142.11，与 Yahoo 最后一笔略有差异）

| 标的 | 最新 | 涨跌幅 | 日内高/低 |
|------|------|--------|-----------|
| IBKR | 76.52 | +0.08% | 77.20 / 76.33 |
| INTC | 54.11 | −1.92% | 56.00 / 53.53 |
| NOK | 7.51 | −1.18% | 7.66 / 7.46 |
| SPCX | 143.20 | +1.06% | 144.78 / 141.59 |
| ^DJI | 50497.61 | −0.52% | 50637.70 / 50497.61 |
| ^GSPC | 7336.73 | −0.05% | 7367.68 / 7330.61 |
| ^IXIC | 24384.12 | +0.23% | 24534.02 / 24340.31 |
| NVDA | 156.44 | +0.63% | 159.70 / 155.85 |
| AMD | 500.21 | −0.64% | 519.80 / 496.06 |
| UNH | 383.80 | −1.53% | 387.53 / 383.33 |

### 结论与推送

- `material_new_holding_event` = **false**（持仓四只本窗无发行人 8-K / 新的业绩或指引修订；EDGAR 持仓新申报 0；Finnhub 持仓窗内 3 条均为第三方媒体，genuine 0；Motley Fool 的 $120.5B 算力合同未核到官方；英伟达减持英特尔是 11/16 13F 复述；NOK CMC Networks 走廊是盘前窗官网产品/合作稿补记，不够抬；IBKR 未见官网；价量单独不够抬。）
- `major_macro` = **false**（本窗无新的官方宏观打印或 FOMC 声明；住房开工与许可、零售销售、沃勒 CNBC 采访均为前档已记；BIS IFR 已 SHORT，联邦公报仍未刊登，标续；待售住房与 FOMC 纪要尚未到点，不预判。）
- `should_push_user` = **false**（**SILENT**：无持仓新硬事件，亦无新的重大宏观。）

---

生成：2026-11-18 22:4x HKT · #134 盘中新闻（定时·第一档·部分降级·MacBook在线但Gateway未连·持仓快照·关注列表可读·Finnhub 67/67·EDGAR 67/67·SILENT·NOK 官网走廊稿补记不抬） · 只读

## 盘中 · 2026-11-18 约 10:40 ET（23:40 HKT Wed Nov 18）· 定时 · 盘中新闻 · 第二档

模式：**盘中新闻 · 定时**（#134 · 部分降级；今日**第二档**盘中；slot=`second ~10:40 ET / 23:40 HKT`；触发 UTC `2026-11-18T15:40:20.273Z`；接第一档终点 ≈ **09:38 ET**；**OBS-038 同日第二档盘中旗标**（第一档已只记不抬的 Motley Fool $120.5B Anthropic–SpaceX 第三方算力解读、英伟达 11/16 13F 减持英特尔复述、NOK CMC Networks 盘前窗官网产品/合作稿、RTX Spark 产品博客、黄仁勋拟出席参议院银行委员会的媒体转述，以及盘前已记的住房开工与许可 / 零售销售 / 沃勒 CNBC 采访、11/16 第一档已 SHORT 的商务部 BIS 临时最终规则 RIN 0694-AK50，一律标「续」，不把上档正文当本窗新发现）；OBS-036：相对 :34 档约 **+6 分 20 秒**（触发 15:40:20.273Z ≈ 10:40:20 ET / 23:40:20 HKT），属排队延迟，只记**勿改 cron**；本窗条目均重新拉源判定；周三常规交易日；**美东冬令时 EST=UTC−5**）
时间窗（美东）：**2026-11-18 09:38 – 约 10:40 ET**（港时约 22:38 – 23:40 HKT；公开源 / Finnhub / EDGAR 过滤至约 10:45 ET）
行情状态：RTH 已开约 1 小时 10 分钟（触发时）。个股与股指 Yahoo Finance chart 取样约 **10:41–10:42 ET**（相对周二收盘；BRK.B 代码 404，其余 77/78 成功）；股指期货与油价约 **10:31–10:32 ET**，VIX / 10 年期约 **10:27 ET**；Finnhub 持仓报价约 **10:41 ET** 作交叉核对。相对第一档约 09:40 ET：标普 500 `^GSPC` 由 −0.05% 加深至约 **−0.46%**，纳指 `^IXIC` 由 +0.23% 转为约 **−0.06%**，道指 `^DJI` 由 −0.52% 加深至约 **−1.21%**。持仓：IBKR 约 **$75.96（−0.65%）**（上档 $76.52 / +0.08%），日内低约 $75.82；INTC 约 **$53.96（−2.20%）**（上档 $54.11 / −1.92%），日内低约 $53.44；NOK 约 **$7.55（−0.59%）**（上档 $7.51 / −1.18%），日内低约 $7.45；SPCX 约 **$144.09（+1.69%）**（上档 $143.20 / +1.06%），日内高/低约 146.31 / 141.22。NVDA 由微涨转为约 **$151.97（−2.24%）**（上档 $156.44 / +0.63%），日内低约 $151.96。选股里 CRWV 约 **$46.83（−6.14%）**、UNH 约 **$367.30（−5.74%）** 跌幅较大，见公司段。价量单独不够抬。

数据源状态：
- MacBook ✅ **在线**（`6720f21c-…`，约 23:40–23:42 HKT `ListMachines`）：合天引擎 **8787** 在听（Python PID 2692），HMAC 可读；IB Gateway **4001 未在听**，`status.connected=false`，`connectivity_state=disconnected`，`values_trustworthy=false`，`account_ready=false`，`/assistant/v1/positions=[]`。**不能把空持仓当成已清仓**。Mac mini ❌ **离线**（`072d4fa3-…`）→ **不要硬连**。持仓股数沿用 **2026-10-10 05:07 HKT** 快照（IBKR 3.5761 / INTC 401 / NOK 11010 / SPCX 1，STK；无期权行）；**快照后若有成交，股数可能不准**。
- 关注列表 ✅ **可读**（本档 MacBook HMAC `/assistant/v1/watchlist`；面板 follow 空，watch=NOK，NOK 已在持仓）。与上一档口径相同。
- 选股：64 只，与 GitHub main / MacBook `restart/engine/config/stock_picks.json` 及上档种子一致（sha256 `dad4b148…`，generated_at 2026-10-04）。宇宙去重 **67**。
- Finnhub ✅（盒子已有 `/tmp/finnhub_key.txt`，密钥未写入工作目录/仓库）：company-news **67/67**、fail 0（初拉后 6 只 429 已补拉成功：VST / WAL / WMT / WPM / XEL / XOM）；calls **101**；本窗公司新闻命中 **0**；持仓窗内 **0**（IBKR / INTC / NOK / SPCX 均为 0；**genuine 发行人官方稿 0**）；general **3**。源站公司新闻索引在 09:38–10:45 ET 窗口内无条目（`company_index_max` 空），general 最晚约 **09:57 ET**；10:00 ET 官方 NAR 待售住房与开盘后稍晚的 CNBC / 新闻室条目改由 RSS、官网与 WebFetch 补记。
- SEC EDGAR ✅ **67/67**（UA「ibkrAI research albert@example.com」；受理时间转 EST；本档无 403）：本窗命中 **7**，**持仓新申报 0**；JPM 例行 424B2 六份，AMZN 例行 144 一份，见下。
- 补充：CNBC / Fed RSS（Fed press_all / press_monetary 与讲稿 RSS 本窗仍无新货币政策声明或新讲稿；最新讲稿页 Last Update 仍是 11/17）、Yahoo Finance chart / 期货公开价（**BRK.B Yahoo 代码 404**，其余 **77/78** 成功）、Yahoo/Google News RSS、Federal Register 0694-AK50 API（本档仍 **0**）、持仓/选股官网新闻室、NAR 待售住房官方新闻稿与统计页。Exa 本档未用。`spacex.com/updates`、特斯拉 IR、部分英特尔 releases URL、商务部新闻、普查局与 BLS 指标页本档盒子 curl 为 **403** 或 Cloudflare；CNBC 11/18 live updates / 日页 URL **404**；联邦公报「今日」检索 403（RIN 专项检索 200、计数 0）。猜测的 FOMC 纪要页（`fomcminutes20261028.htm` / `20261029.htm`）与 `monetary20261118a.htm` 均为官方 **404**（14:00 ET 纪要尚未到点）。纽约联储 Nowcast 页未见新点。

## 1. 宏观

1. **全美待售住房（NAR Pending Home Sales，10:00 ET，已核官方，只记不抬）**：全国房地产经纪人协会于 10:00 ET 发布十月待售住房。[官方新闻稿](https://www.nar.realtor/newsroom/pending-home-sales-decreased-4-7-percent-october-2026) 日期为 WASHINGTON（November 18, 2026）；统计页标注 `2026-11-18T09:00:00-06:00`（即 10:00 ET）。官方：十月待售住房环比 **−4.7%**、同比 **−16.7%**；美国待售住房指数 **63.0**（2001 年平均=100）。四个主要地区环比、同比均下降：东北环比 −0.8%（指数 58.5，同比 −11.1%），中西环比 −2.7%（65.5，同比 −14.0%），南部环比 −6.3%（74.5，同比 −18.7%），西部环比 −6.9%（45.8，同比 −20.3%）。首席经济学家 Lawrence Yun 写：「October could mark the low point in contract signings for this housing cycle, as mortgage rates appear to have topped out」，并称「Two consecutive months of record-low pending contracts point to very sluggish fourth-quarter home sales closings, and annual existing-home sales could be the lowest since the mid-1990s」。这是行业协会领先指标，不是普查局 / BLS / 联储的官方政府打印，处理口径与此前 NAHB 营造商信心指数相同：**记入本窗，不作为重大宏观短推**。部分行情电讯另写市场预期约 −1.4%，该共识数字不是 NAR 官方文本，仅作背景、不作为依据。下一期（十一月数据）官方预告为 **2026-12-17 10:00 ET**。
2. **联储 / 官方日历（本窗无新打印）**：董事会新闻稿 RSS、货币政策 RSS 与 2026 讲稿页本档均无 11/18 新稿（猜测的 `*20261118a.htm` 与十月 FOMC 纪要页均为官方 404）。讲稿页 Last Update 仍为 **November 17, 2026**。FOMC 纪要仍预告 **14:00 ET**，**不预判未公布内容**。纽约联储 Nowcast 页未见新点。BIS IFR（RIN **0694-AK50**）联邦公报专项检索本档仍 **0**，标 **续**。
3. **住房开工与许可、零售销售、沃勒采访（续）**：普查局十月新住宅开工与许可、零售销售已在盘前档核官方并只记不抬；沃勒接受 CNBC 采访主张更快收紧的媒体复述已在盘前 / 第一档记下，本窗仍无新的官网讲稿或 FOMC 声明，**续、不抬**。
4. **其他公开宏观线索（不够抬）**：Finnhub general 本窗 3 条（09:57 ET CNBC 称技术故障引发抢购、Costco 受益；09:41 / 09:39 ET Reuters 中东战事稿），不是官方宏观打印。CNBC 另有 Target、Lowe's 财报与黄仁勋出席听证的媒体更新，见公司段；不单列为宏观抬升。
5. **期指 / 现货 / 波动 / 利率 / 油价**（Yahoo）：约 10:41–10:42 ET，标普 500 `^GSPC` 约 **7307.02（−0.46%）**，纳指 `^IXIC` 约 **24314.97（−0.06%）**，道指 `^DJI` 约 **50146.40（−1.21%）**。期货约 10:32 ET：`ES=F` 约 **7345.50（−0.18%）**，`NQ=F` 约 **27128（+0.19%）**，`YM=F` 约 **50355（−0.91%）**。VIX 约 **24.52（−3.69%，10:27 ET）**。WTI `CL=F` 约 **$83.11（−1.82%）**，Brent `BZ=F` 约 **$89.19（−1.31%）**。10 年期美债收益率 `^TNX` 约 **5.085%（−0.35%，10:27 ET）**。黄金期货 `GC=F` 约 **$3763.9（−2.60%）**。价量单独不够另抬。

## 2. 公司（并集命中）

### 持仓

1. **【持仓】SPCX** · Finnhub 本窗 0 条，本窗无新申报。`spacex.com/updates` 本档仍 403。Yahoo / Google News 窗内多为第三方：09:42 ET 称 SpaceX 的 X / xAI 与南非竞争委员会就反垄断争议达成协议，未见 SpaceX 或 xAI 本窗可核到的发行人 8-K / 官网稿；Motley Fool $120.5B 算力合同解读已在第一档记下，**续**。Yahoo 约 10:42 ET 报 **$144.09（+1.69%）**，日内高/低约 146.31 / 141.22。→ **无新硬事件，不够抬**。
2. **【持仓】INTC** · Finnhub 本窗 0 条，submissions 本窗 0 条新申报。英特尔新闻室未见 11/18/2026 新稿（页上「November 18, 2025」仍是去年旧闻）。Yahoo 10:10 ET 媒体稿称 CEO 重整中继续裁员，**未核到官方**，与此前裁员 buzz 一并标 **续**。11/16 13F 减持复述已在第一档记下，**续**。Yahoo 约 10:42 ET 报 **$53.96（−2.20%）**，日内高/低约 56.00 / 53.44。→ **不够抬**。
3. **【持仓】NOK** · Finnhub 本窗 0 条，本窗无新申报。新闻室列表仍可见盘前窗已补记的 CMC Networks EMEA-R 走廊稿（18 November 2026 | 09:00 AM Europe/Amsterdam，约 03:00 ET），以及 11/17 Fiber on the Go、11/16 与 ASUS 专利许可，均不在本窗，**续**。窗内 Yahoo RSS 多为全球路由器/光传输行业报告点名 Nokia，不是发行人官方稿。Yahoo 约 10:41 ET 报 **$7.55（−0.59%）**，日内高/低约 7.66 / 7.45。关注列表 watch=NOK，已在持仓。→ **无新硬事件**。
4. **【持仓】IBKR** · Finnhub 本窗 0 条。Interactive Brokers 投资者关系页与新闻页本档未见 11/18 官方稿。本窗无新 8-K。Yahoo 约 10:41 ET 报 **$75.96（−0.65%）**，日内高/低约 77.20 / 75.82。→ **无新硬事件**。

### 选股 / 关注

5. **【选股】NVDA** · 官方三季报 8-K、SpaceXSI 表述与 11/17 董事会出口管制监督委员会官网稿已在前档记下，**续**。产品博客 RTX Spark 已在第一档记下，**续**。CNBC 约 10:37 ET 称参议院银行委员会主席 Scott 表示黄仁勋已同意出席听证（第一档 09:27 ET 已有同类媒体转述）；本档仍未核到国会或英伟达官方听证通知正文，**只记不抬持仓**。Yahoo 约 10:41 ET 报 **$151.97（−2.24%）**，日内高/低约 159.70 / 151.96。
6. **【选股】CRWV / UNH 等**：CRWV Yahoo 约 10:41 ET 报 **$46.83（−6.14%）**，日内低约 $46.21；CNBC / Yahoo 称 CoreWeave、Iren、Nebius 在英伟达财报后下挫，属选股波动与第三方稿，不是持仓发行人事件。UNH 约 **$367.30（−5.74%）**，日内低约 $367.08；窗内 Yahoo 稿为基金持仓复盘与 CVS 展望，未见联合健康本窗官方硬事件。AMD 约 **$506.29（+0.57%）**，MU 约 **$698.51（−1.95%）**，AMZN 约 **$263.48（+2.17%）**。价量单独不够抬。关注列表本档可读，watch=NOK，见持仓条。

### SEC EDGAR（11/18 约 09:38 ET – 约 10:45 ET）

- 宇宙 67/67，本窗命中 7，**持仓新申报 0**。
- JPM：六份例行 424B2 定价/初步定价补充（09:49、10:10、10:13、10:35、10:38、10:40 ET），不抬。
- AMZN：一份例行 Form 144（09:38:51 ET），不抬。第一档窗内已有另一份 144，本档为后续例行申报。

### 行情样本（Yahoo chart，约 10:41–10:42 ET；期货/VIX/TNX 约 10:27–10:32 ET；相对周二收盘。Finnhub 持仓报价约 10:41 ET：IBKR 76.06、INTC 53.97、NOK 7.56、SPCX 144.12，与 Yahoo 最后一笔略有差异）

| 标的 | 最新 | 涨跌幅 | 日内高/低 |
|------|------|--------|-----------|
| IBKR | 75.96 | −0.65% | 77.20 / 75.82 |
| INTC | 53.96 | −2.20% | 56.00 / 53.44 |
| NOK | 7.55 | −0.59% | 7.66 / 7.45 |
| SPCX | 144.09 | +1.69% | 146.31 / 141.22 |
| ^DJI | 50146.40 | −1.21% | 50637.70 / 50132.10 |
| ^GSPC | 7307.02 | −0.46% | 7367.68 / 7303.22 |
| ^IXIC | 24314.97 | −0.06% | 24538.78 / 24268.03 |
| NVDA | 151.97 | −2.24% | 159.70 / 151.96 |
| AMD | 506.29 | +0.57% | 519.80 / 495.20 |
| UNH | 367.30 | −5.74% | 387.53 / 367.08 |
| CRWV | 46.83 | −6.14% | 51.07 / 46.21 |

### 结论与推送

- `material_new_holding_event` = **false**（持仓四只本窗无发行人 8-K / 新的业绩或指引修订；EDGAR 持仓新申报 0；Finnhub 持仓窗内 0、genuine 0；SPCX / INTC / NOK 的前档媒体或官网补记均为续；IBKR 未见官网；价量单独不够抬。）
- `major_macro` = **false**（NAR 十月待售住房已核官方文本，属行业协会领先指标，只记不抬；本窗无新的联储打印或 FOMC 声明；住房开工与许可、零售销售、沃勒采访为前档已记；BIS IFR 已 SHORT，联邦公报仍未刊登，标续；FOMC 纪要 14:00 ET 尚未到点，不预判。）
- `should_push_user` = **false**（**SILENT**：无持仓新硬事件，亦无新的重大宏观；不向峰哥短推「无变化」。）

---

生成：2026-11-18 23:4x HKT · #134 盘中新闻（定时·第二档·部分降级·MacBook在线但Gateway未连·持仓快照·关注列表可读·Finnhub 67/67·EDGAR 67/67·SILENT·NAR 待售住房只记不抬） · 只读

## 盘中 · 2026-11-18 约 11:42 ET（00:42 HKT Thu Nov 19）· 定时 · 盘中新闻 · 第三档

模式：**盘中新闻 · 定时**（#134 · 部分降级；今日**第三档**盘中；slot=`third ~11:42 ET / 00:42 HKT`；触发 UTC `2026-11-18T16:42:50.846Z`；接第二档终点 ≈ **10:40 ET**；**OBS-038 同日第三档盘中旗标**（第二档已只记不抬的 NAR 十月待售住房官方稿、第一档已记的 Motley Fool $120.5B Anthropic–SpaceX 第三方算力解读、英伟达 11/16 13F 减持英特尔复述、NOK CMC Networks 盘前窗官网产品/合作稿、RTX Spark 产品博客、黄仁勋拟出席参议院银行委员会的媒体转述，以及盘前已记的住房开工与许可 / 零售销售 / 沃勒 CNBC 采访、11/16 第一档已 SHORT 的商务部 BIS 临时最终规则 RIN 0694-AK50，一律标「续」，不把上档正文当本窗新发现）；OBS-036：相对 :34 档约 **+8 分 50 秒**（触发 16:42:50.846Z ≈ 11:42:50 ET / 00:42:50 HKT），属排队延迟，只记**勿改 cron**；本窗条目均重新拉源判定；周三常规交易日；**美东冬令时 EST=UTC−5**）
时间窗（美东）：**2026-11-18 10:40 – 约 11:42 ET**（港时约 23:40 HKT 11/18 – 00:42 HKT 11/19；公开源 / Finnhub / EDGAR 过滤至约 11:50 ET）
行情状态：RTH 已开约 2 小时 12 分钟（触发时）。个股与股指 Yahoo Finance chart 取样约 **11:44–11:45 ET**（相对周二收盘；BRK.B 代码 404，其余 77/78 成功）；股指期货与油价约 **11:34–11:35 ET**，VIX / 10 年期约 **11:29–11:30 ET**；Finnhub 持仓报价约 **11:45–11:47 ET** 作交叉核对。相对第二档约 10:41–10:42 ET：标普 500 `^GSPC` 由 −0.46% 加深至约 **−0.60%**，纳指 `^IXIC` 由 −0.06% 加深至约 **−0.27%**，道指 `^DJI` 仍约 **−1.21%**（约 50,143，较周二收盘大致下滑 600 点，与上档几乎持平）。持仓：IBKR 约 **$76.04（−0.54%）**（上档 $75.96 / −0.65%），日内低仍约 $75.82；INTC 约 **$53.88（−2.34%）**（上档 $53.96 / −2.20%），日内低仍约 $53.44；NOK 约 **$7.53（−0.72%）**（上档 $7.55 / −0.59%），日内低仍约 $7.45；SPCX 约 **$143.99（+1.62%）**（上档 $144.09 / +1.69%），日内高/低约 146.31 / 141.22。NVDA 约 **$151.57（−2.51%）**（上档 $151.97 / −2.24%），日内低约 $151.34。选股里 UNH 继续走弱至约 **$359.80（−7.67%）**（上档 $367.30 / −5.74%），日内低约 $359.01；CRWV 约 **$47.01（−5.77%）**（上档 $46.83 / −6.14%），略有收回。黄金期货 `GC=F` 约 **$3,740.9（−3.19%）**，选股黄金股（AU / AEM / GFI / KGC / NEM 等）跌幅靠前；WTI `CL=F` 约 **$82.53（−2.50%）**（上档约 $83.11 / −1.82%）。价量单独不够抬。

数据源状态：
- MacBook ✅ **在线**（`6720f21c-…`，约 00:43–00:45 HKT `ListMachines`）：合天引擎 **8787** 在听（Python PID 2692）。本档开始时 MacBook `/tmp/asst_get.py` 已不在，已按引擎 HMAC 规则在该机 `/tmp` 仅重建只读客户端（密钥仍只从钥匙串 `ibkr-engine.assistant-hmac` 读取，未写入工作目录或仓库），随后 HMAC 可读；IB Gateway **4001 未在听**，`status.connected=false`，`connectivity_state=disconnected`，`values_trustworthy=false`，`account_ready=false`，`account_mode=live`，`/assistant/v1/positions=[]`。**不能把空持仓当成已清仓**。Mac mini ❌ **离线**（`072d4fa3-…`）→ **不要硬连**。持仓股数沿用 **2026-10-10 05:07 HKT** 快照（IBKR 3.5761 / INTC 401 / NOK 11010 / SPCX 1，STK；无期权行）；**快照后若有成交，股数可能不准**。
- 关注列表 ✅ **可读**（本档 MacBook HMAC `/assistant/v1/watchlist`；面板 follow 空，watch=NOK，NOK 已在持仓）。与上一档口径相同。
- 选股：64 只，与 MacBook `/Users/yongqian/ibkr-engine/config/stock_picks.json` 及本日前两档种子一致（sha256 `dad4b148…`，generated_at 2026-10-04）。宇宙去重 **67**。
- Finnhub ✅（盒子已有 `/tmp/finnhub_key.txt`，密钥未写入工作目录/仓库）：company-news **67/67**、fail 0（初拉后 7 只 429 已补拉成功：VST / WAL / WMT / WPM / XEL / XOM / ZION）；calls **102**；本窗命中 **33**；持仓窗内 **5**（SPCX 4 / INTC 1 / NOK 0 / IBKR 0；**Finnhub 条均为第三方媒体或误挂，genuine 发行人官方稿 0**）；general **2**。源站公司新闻索引最晚约 **10:57 ET**，general 最晚约 **11:14 ET**，稍晚的 CNBC / 官网条目改由 RSS、新闻室与官方页补记。
- SEC EDGAR ✅ **67/67**（UA「ibkrAI research albert@example.com」；受理时间转 EST）：本窗命中 **7**，全部为 JPM 例行 424B2 定价补充，**持仓新申报 0**。
- 补充：CNBC / Fed RSS（Fed press_all / press_monetary 与讲稿 RSS 本窗无新货币政策声明或新讲稿；最新讲稿仍是 11/17 沃勒支付稿）、Yahoo Finance chart / 期货公开价（**BRK.B Yahoo 代码 404**，其余 **77/78** 成功）、Yahoo/Google News RSS、Federal Register 0694-AK50 API（本档仍 **0**）、持仓/选股官网新闻室、白宫新闻稿、EIA 官方概览 PDF。`spacex.com/updates`、特斯拉 IR、部分英特尔 releases URL、商务部新闻、普查局与 BLS 页本档盒子 curl 为 **403** 或被拦；CNBC 11/18 live updates / 日页 URL **404**。EIA `highlights.pdf` 正文仍是一周截止 **2026-09-11** 的旧稿，不用；本档改用 `ir.eia.gov/wpsr/overview.pdf` 表 1（Week Ending **11/13/2026**）。

### 宏观 / 官方

- **EIA 每周石油库存（官方概览表，补记）**：标准发布时间约 **10:30 ET 周三**，落在上档窗口边缘，上档未记，本档按官方 `overview.pdf` 表 1 补记，数据周截止 **2026-11-13**（单位百万桶）：商业原油（不含 SPR）**417.8**，较上周 **+3.4**（+0.8%）；汽油 **215.9**，**+5.2**（+2.5%）；馏分油 **104.9**，**+1.6**（+1.5%）；SPR **276.4**，**−3.2**；原油合计 **694.2**，仅 **+0.2**（SPR 下降大体对冲商业库存增加）。这是常规周度能源打印，不是联储或就业/CPI 类打印，**只记不抬**。第三方稿有把原油增幅写成约 5.28 百万桶的，与官方商业原油 +3.4 不符，以官方表为准。WTI 本档取样约 $82.53（−2.50%），不把价量单独归因于该表。
- **白宫官方稿（10:43:23 ET，本窗）**：标题 *“No Indication of a Cyberattack”: DNI Clayton and Secretary Rubio on Recent Tech Outages*（`datePublished` 2026-11-18T15:43:23Z）。国家情报总监 Clayton 与国家安全顾问 Rubio 称，未见协同网络攻击、国家支持活动或恶意行为者把近期多起技术中断串在一起；并称微软、联邦航空局、银行等事件是各自独立的系统补丁 / 升级中断。CNBC 约 11:28 ET 另有副总统 Vance 调整行程、政府坚称事件无关联的报道。属官方情况说明，不是宏观数据或联储打印，**只记不抬**。
- 联储：本窗 press_all / press_monetary 与讲稿 RSS **无新稿**；试探 11/18 货币政策声明 URL 与 10/28、10/29 纪要 URL 仍为 **404**。**FOMC 纪要仍定在 14:00 ET，尚未到点，不预判**。
- NAR 十月待售住房、住房开工与许可、零售销售、沃勒采访：上档已记，标**续**。BIS IFR（RIN 0694-AK50）已 SHORT，联邦公报检索仍为 **0**，标**续**。
- 其他媒体：CNBC 约 11:14 ET 称 Jeffries 赢得民主党众议院议长党内推选（仍待 1 月全院投票）；另有特朗普、习近平、普京在华会晤或周四三边会的评述，未核到本窗新的官方外交公报，不当作已证实的官方日程。

### 持仓与关注

- **INTC（持仓）**：英特尔新闻室 11/18 官网稿 *Microsoft and Intel expand Azure collaboration*（https://www.intel.com/content/www/us/en/newsroom/news/corporate/microsoft-azure-infrastructure-collaboration.html）。上档约 10:41 ET 抓取的新闻室首页**尚无此条**，本档可见。正文为微软与英特尔「今天宣布」扩大长期合作，推进 Azure 基础设施部分领域：微软是首家宣布将把 Intel Foundry **EMIB** 先进封装用于 Azure 自研芯片的公司；协议确认多年期 Xeon 供货（含下一代服务器 CPU，代号 Diamond Rapids），并扩大在 Azure 路线图与英特尔架构硬件上的合作；同时涉及 Xeon + CXL 内存效率、Intel QAT、机密计算（TDX）等，并给出 Azure M-series v4 / SQL 备份等性能对比数字。这是持仓发行人官网稿，但**不是 8-K，也未见业绩或指引修订**，按既有口径**只记不抬**。Yahoo 约 11:11–11:12 ET 有「据报再裁 IT 岗位 / 重组」类第三方稿，新闻室与本窗 EDGAR **均未见对应官方确认**，不当成已核实事件。INTC 本档约 $53.88（−2.34%），价量单独不够抬。
- **SPCX（持仓）**：本窗无 SpaceX 官网（`spacex.com/updates` 本档 403）。Finnhub / Yahoo 持仓窗内 4 条均为第三方：Citi 称建设移动网络需大量宏基站、Apollo 相关车辆采购英伟达芯片并发行资产支持证券的市场评述、民主党控制国会后「国有化」臆测、以及误挂的 13F / 其他股票稿。均非发行人官方稿，**不抬**。SPCX 本档约 $143.99（+1.62%），较上档略收。
- **IBKR、NOK（持仓；NOK 同时在关注）**：本窗无官网新稿，Finnhub / Yahoo / EDGAR 持仓新申报均为 0。NOK CMC Networks 走廊稿为前档已记，标**续**。价格见下表，价量单独不够抬。

### 选股（并集内，非持仓）

- **MSFT / NVDA**：英特尔官网稿同时涉及微软（选股）。NVDA 本档约 $151.57（−2.51%），CNBC 称开盘后对财报的反弹减弱、拖累部分 neo-cloud；黄仁勋拟出席参议院银行委员会、RTX Spark 产品博客均为前档已记，标**续**。另有评级下调、Anthropic IPO 等第三方标题，未核到发行人 8-K 或官方更正，不当作已核实事实。
- **UNH**：约 $359.80（−7.67%），跌幅较上档加深；本窗 Yahoo 仅挂到一条大盘稿，未见联合健康官网或 EDGAR 新稿，价量单独不够抬。
- **CRWV**：约 $47.01（−5.77%），较上档略收；本窗为第三方估值稿，不够抬。
- **AMZN**：约 $263.24（+2.07%）；EDGAR 本窗无新 144（前两档例行 144 已记）。黄金股随 `GC=F` 约 −3.19% 普遍大跌，未见本窗新的官方板块打印，只作行情记录。

### SEC EDGAR（本窗 10:40–11:50 ET）

- 宇宙 **67/67** 成功；命中 **7**，全部为 **JPM** 例行 **424B2**（定价 / 预定价补充，10:40–11:41 ET），不抬。
- **持仓四只新申报 0**。

### 行情样本（Yahoo chart，约 11:44–11:45 ET；期货/VIX/TNX 约 11:29–11:35 ET；相对周二收盘。Finnhub 持仓报价约 11:45–11:47 ET：IBKR 76.07、INTC 53.89、NOK 7.54、SPCX 144.00，与 Yahoo 最后一笔略有差异）

| 标的 | 最新 | 涨跌幅 | 日内高/低 |
|------|------|--------|-----------|
| IBKR | 76.04 | −0.54% | 77.20 / 75.82 |
| INTC | 53.88 | −2.34% | 56.00 / 53.44 |
| NOK | 7.53 | −0.72% | 7.66 / 7.45 |
| SPCX | 143.99 | +1.62% | 146.31 / 141.22 |
| ^DJI | 50142.85 | −1.21% | 50637.70 / 50029.35 |
| ^GSPC | 7296.56 | −0.60% | 7367.68 / 7285.76 |
| ^IXIC | 24262.96 | −0.27% | 24538.78 / 24235.01 |
| NVDA | 151.57 | −2.51% | 159.70 / 151.34 |
| AMD | 505.89 | +0.49% | 519.80 / 495.20 |
| UNH | 359.80 | −7.67% | 387.53 / 359.01 |
| CRWV | 47.01 | −5.77% | 51.07 / 46.21 |

### 结论与推送

- `material_new_holding_event` = **false**（持仓四只本窗无发行人 8-K / 新的业绩或指引修订；EDGAR 持仓新申报 0；Finnhub 持仓窗内 5 条均为第三方，genuine 0；英特尔 11/18 官网 Azure 合作稿已核、只记不抬；SPCX / NOK / IBKR 无官网新稿；媒体裁员传闻未获官方确认；价量单独不够抬。）
- `major_macro` = **false**（EIA 周度石油库存为官方表，属常规周度能源打印，因上档未记而补记，不抬；白宫 10:43 ET 技术中断说明为官方稿，不是宏观数据或联储打印，不抬；本窗无新的联储打印或 FOMC 声明；住房与零售、沃勒采访、NAR 待售住房为前档已记；BIS IFR 已 SHORT，联邦公报仍未刊登，标续；FOMC 纪要 14:00 ET 尚未到点，不预判。）
- `should_push_user` = **false**（**SILENT**：无持仓新硬事件，亦无新的重大宏观；不向峰哥短推「无变化」。）

---

生成：2026-11-19 00:5x HKT · #134 盘中新闻（定时·第三档·部分降级·MacBook在线但Gateway未连·持仓快照·关注列表可读·Finnhub 67/67·EDGAR 67/67·SILENT·INTC 官网 Azure 合作稿与 EIA 周报只记不抬） · 只读

## 盘中 · 2026-11-18 约 12:36 ET（01:36 HKT Thu Nov 19）· 定时 · 盘中新闻 · 第四档

模式：**盘中新闻 · 定时**（#134 · 部分降级；今日**第四档**盘中；slot=`fourth ~12:36 ET / 01:36 HKT`；触发 UTC `2026-11-18T17:36:02.000Z`；接第三档终点 ≈ **11:42 ET**；**OBS-038 同日第四档盘中旗标**（第三档已记的英特尔官网 Azure 合作稿、EIA 周度石油库存官方表、白宫 10:43 ET 技术中断说明，以及更早档的 Motley Fool $120.5B Anthropic–SpaceX 第三方算力解读、英伟达 11/16 13F 减持英特尔复述、NOK CMC Networks 盘前窗官网产品/合作稿、RTX Spark 产品博客、黄仁勋拟出席参议院银行委员会的媒体转述、NAR 十月待售住房、住房开工与许可、零售销售、沃勒采访，以及 11/16 第一档已 SHORT 的商务部 BIS 临时最终规则 RIN 0694-AK50，一律标「续」，不把上档正文当本窗新发现）；OBS-036：相对 :34 档约 **+2 分 2 秒**（触发 17:36:02.000Z ≈ 12:36:02 ET / 01:36:02 HKT），属排队延迟，只记**勿改 cron**；本窗条目均重新拉源判定；周三常规交易日；**美东冬令时 EST=UTC−5**）
时间窗（美东）：**2026-11-18 11:42 – 约 12:36 ET**（港时约 00:42 – 01:36 HKT 11/19；公开源 / Finnhub / EDGAR 过滤至约 12:45 ET）
行情状态：RTH 已开约 3 小时 6 分钟（触发时）。个股与股指 Yahoo Finance chart 取样约 **12:37 ET**（相对周二收盘；BRK.B 代码 404，其余 77/78 成功）；股指期货与油价约 **12:27 ET**，VIX / 10 年期约 **12:22 ET**；Finnhub 持仓报价约 **12:38 ET** 作交叉核对。相对第三档约 11:44–11:45 ET：标普 500 `^GSPC` 由 −0.60% 收回至约 **+0.02%**，纳指 `^IXIC` 由 −0.27% 转为约 **+0.55%**，道指 `^DJI` 由 −1.21% 收窄至约 **−0.74%**（约 50,384）。持仓：IBKR 约 **$76.55（+0.12%）**（上档 $76.04 / −0.54%），日内低下探至约 $75.63（上档低约 $75.82）；INTC 约 **$54.71（−0.83%）**（上档 $53.88 / −2.34%），日内低仍约 $53.44；NOK 约 **$7.615（+0.33%）**（上档 $7.53 / −0.72%），日内低仍约 $7.45；SPCX 约 **$144.59（+2.04%）**（上档 $143.99 / +1.62%），日内高/低约 146.31 / 141.22。NVDA 约 **$152.27（−2.06%）**（上档 $151.57 / −2.51%），日内低下探至约 $150.85。选股里 UNH 继续走弱至约 **$357.80（−8.18%）**（上档 $359.80 / −7.67%），日内低约 $352.87；CRWV 约 **$48.26（−3.27%）**（上档 $47.01 / −5.77%），有所收回；AMD 约 **$516.68（+2.64%）**，AMZN 约 **$266.22（+3.23%）**。黄金期货 `GC=F` 约 **$3,750.8（−2.93%）**；WTI `CL=F` 约 **$81.62（−3.58%）**（上档约 $82.53 / −2.50%），续跌。价量单独不够抬。

数据源状态：
- MacBook ✅ **在线**（`6720f21c-…`，约 01:36–01:38 HKT `ListMachines`）：合天引擎 **8787** 在听（Python PID 2692），`/tmp/asst_get.py` 仍在（上档已重建），HMAC 可读；IB Gateway **4001 未在听**，`status.connected=false`，`connectivity_state=disconnected`，`values_trustworthy=false`，`account_ready=false`，`account_mode=live`，`/assistant/v1/positions=[]`。**不能把空持仓当成已清仓**。Mac mini ❌ **离线**（`072d4fa3-…`）→ **不要硬连**。持仓股数沿用 **2026-10-10 05:07 HKT** 快照（IBKR 3.5761 / INTC 401 / NOK 11010 / SPCX 1，STK；无期权行）；**快照后若有成交，股数可能不准**。
- 关注列表 ✅ **可读**（本档 MacBook HMAC `/assistant/v1/watchlist`；面板 follow 空，watch=NOK，NOK 已在持仓）。与上一档口径相同。
- 选股：64 只，与 MacBook `/Users/yongqian/ibkr-engine/config/stock_picks.json` 及本日前三档种子一致（sha256 `dad4b148…`，generated_at 2026-10-04）。宇宙去重 **67**。
- Finnhub ✅（盒子已有 `/tmp/finnhub_key.txt`，密钥未写入工作目录/仓库）：company-news **67/67**、fail 0（初拉后 7 只 429 已补拉成功：VST / WAL / WMT / WPM / XEL / XOM / ZION）；calls **102**；本窗公司新闻命中 **0**；持仓窗内 **0**（**genuine 发行人官方稿 0**）；general **2**。源站公司新闻索引本窗无条目，general 最晚约 **12:02 ET**，稍晚或未进索引的 Yahoo / CNBC / 官网条目改由 RSS、新闻室与官方页补记。
- SEC EDGAR ✅ **67/67**（UA「ibkrAI research albert@example.com」；受理时间转 EST；PCG 首次 `submissions` 403，同 UA 重试后 200，本窗 0 条）：本窗命中 **2**，全部为 JPM 例行 424B2，**持仓新申报 0**。
- 补充：CNBC / Fed RSS（Fed press_all / press_monetary 与讲稿 RSS 本窗无新货币政策声明或新讲稿；最新讲稿仍是 11/17 沃勒支付稿）、Yahoo Finance chart / 期货公开价（**BRK.B Yahoo 代码 404**，其余 **77/78** 成功）、Yahoo/Google News RSS、Federal Register 0694-AK50 API（本档仍 **0**）、持仓/选股官网新闻室、白宫新闻稿、亚特兰大联储 GDPNow 评论页。`spacex.com/updates`、特斯拉 IR、部分英特尔 releases URL、商务部新闻、普查局与 BLS 页本档盒子 curl 为 **403** 或被拦；CNBC 11/18 live updates / 日页 URL **404**；试探 11/18 货币政策声明与 10/28、10/29 纪要 URL 仍为 **404**。

### 宏观 / 官方

- **亚特兰大联储 GDPNow（补记）**：专页与评论页现写 2026:Q4 实际 GDP 增长率（季调年率）估计 **3.2%**（Updated **November 18, 2026**，下次 **November 25, 2026**）。官方评论原文：*The GDPNow model estimate for real GDP growth (seasonally adjusted annual rate) in the fourth quarter of 2026 is 3.2 percent on November 18, down from 3.4 percent on November 17. After this morning’s housing starts release from the US Census Bureau, the nowcast of fourth-quarter real residential investment growth decreased from -3.3 percent to -7.9 percent.*（https://www.atlantafed.org/cqer/research/gdpnow ；评论页 https://www.atlantafed.org/en/research-and-data/data/gdpnow/current-and-past-gdpnow-commentaries）。盘前档当时专页仍是 **3.4%**、Updated **November 17**、Next update **November 18**，精确发布时间未核进盘前窗；本档核到评论写「今早住房开工之后」下调，住房开工已在盘前官方公布并只记不抬。第一至第三档盘中未记此次 3.4%→3.2% 修订，本档补记。GDPNow 页 FAQ 写明这**不是**亚特兰大联储、其主席、联邦储备系统或 FOMC 的官方预测，属模型 nowcast，下调 0.2 个百分点且原因已报过的住房开工，**只记不抬**。
- **白宫事实清单（10:51:02 ET，上档窗口补记）**：标题 *Fact Sheet: President Donald J. Trump Secures Historic Economic Deals for American Workers and Strengthens America’s Leadership in Asia*（`datePublished` 2026-11-18T15:51:02Z，https://www.whitehouse.gov/fact-sheets/2026/11/fact-sheet-president-donald-j-trump-secures-historic-economic-deals-for-american-workers-and-strengthens-americas-leadership-in-asia/）。正文称总统结束对菲律宾为期两天的国事访问及东盟峰会，宣布逾 **170 亿美元**商业协议与战略投资等（含向菲律宾航空出售最多 20 架波音 787 / GE 航空发动机约 120 亿美元等条目）。发布时间落在第三档 10:40–11:42 ET 窗口内，上档只记了 10:43 ET 技术中断说明、未记此条，本档补记。属政策/外交事实清单，不是宏观数据或联储打印，**只记不抬**。白宫 10:43 ET 技术中断说明为上档已记，标**续**。
- 联储：本窗 press_all / press_monetary 与讲稿 RSS **无新稿**。**FOMC 纪要仍定在 14:00 ET，尚未到点，不预判**。
- EIA 周度石油库存、NAR 十月待售住房、住房开工与许可、零售销售、沃勒采访：前档已记，标**续**。BIS IFR（RIN 0694-AK50）已 SHORT，联邦公报检索仍为 **0**，标**续**。
- 其他媒体：Finnhub general 约 11:54 ET 有 Cramer 盘面复盘、约 12:02 ET 有福特美国电池产线稿，均非官方宏观打印。CNBC 约 11:33–11:36 ET 另有英伟达第三方谨慎评论、Target 上调指引（不在并集）、技术中断相关零售评论等，不够抬。

### 持仓与关注

- **INTC（持仓）**：英特尔新闻室 11/18 官网稿 *Microsoft and Intel expand Azure collaboration* 为上档已核、只记不抬，标**续**。Yahoo 约 11:47 ET 出现同题转载，不是新的发行人 8-K 或指引修订。上档已记的「据报再裁 IT 岗位 / 重组」类第三方稿，新闻室与本窗 EDGAR **仍未见对应官方确认**，不当成已核实事件。INTC 本档约 $54.71（−0.83%），自前档低位有所收回，价量单独不够抬。
- **SPCX（持仓）**：本窗无 SpaceX 官网（`spacex.com/updates` 本档 403）。Finnhub 持仓窗内 0 条；Yahoo 本窗无新的发行人官方稿，其余为前档已见的第三方基站/融资/政治臆测或误挂。**不抬**。SPCX 本档约 $144.59（+2.04%）。
- **IBKR、NOK（持仓；NOK 同时在关注）**：本窗无官网新稿，Finnhub / Yahoo / EDGAR 持仓新申报均为 0。NOK 新闻室仍挂 CMC Networks 走廊稿（11/18 09:00 Europe/Amsterdam），为前档已记，标**续**。价格见下表，价量单独不够抬。

### 选股（并集内，非持仓）

- **MSFT / NVDA**：英特尔官网 Azure 合作稿同时涉及微软（选股），上档已记，标**续**。NVDA 本档约 $152.27（−2.06%），黄仁勋拟出席参议院银行委员会为前档已记，标**续**。CNBC 约 11:33 ET 有投资者对英伟达的第三方谨慎评论，不是发行人官方稿，不够抬。
- **UNH**：约 $357.80（−8.18%），跌幅较上档加深，日内低下探至约 $352.87；本窗未见联合健康官网或 EDGAR 新稿，价量单独不够抬。
- **CRWV**：约 $48.26（−3.27%），较上档收回；不够抬。
- **AMZN / AMD**：分别约 $266.22（+3.23%）、$516.68（+2.64%）；本窗无新的发行人官方稿或 8-K。黄金股仍随 `GC=F` 约 −2.93% 偏弱，未见本窗新的官方板块打印，只作行情记录。

### SEC EDGAR（本窗 11:42–12:45 ET）

- 宇宙 **67/67** 成功（PCG 首次 403，同 UA 重试后 200）；命中 **2**，全部为 **JPM** 例行 **424B2**（定价 / 预定价补充，11:51–11:52 ET），不抬。
- **持仓四只新申报 0**。

### 行情样本（Yahoo chart，约 12:37 ET；期货/VIX/TNX 约 12:22–12:27 ET；相对周二收盘。Finnhub 持仓报价约 12:38 ET：IBKR 76.57、INTC 54.70、NOK 7.61、SPCX 144.54，与 Yahoo 最后一笔略有差异）

| 标的 | 最新 | 涨跌幅 | 日内高/低 |
|------|------|--------|-----------|
| IBKR | 76.55 | +0.12% | 77.20 / 75.63 |
| INTC | 54.71 | −0.83% | 56.00 / 53.44 |
| NOK | 7.615 | +0.33% | 7.66 / 7.45 |
| SPCX | 144.59 | +2.04% | 146.31 / 141.22 |
| ^DJI | 50383.80 | −0.74% | 50637.70 / 50029.35 |
| ^GSPC | 7342.03 | +0.02% | 7367.68 / 7285.76 |
| ^IXIC | 24461.12 | +0.55% | 24538.78 / 24225.30 |
| NVDA | 152.27 | −2.06% | 159.70 / 150.85 |
| AMD | 516.68 | +2.64% | 523.53 / 495.20 |
| UNH | 357.80 | −8.18% | 387.53 / 352.87 |
| CRWV | 48.26 | −3.27% | 51.07 / 46.21 |

### 结论与推送

- `material_new_holding_event` = **false**（持仓四只本窗无发行人 8-K / 新的业绩或指引修订；EDGAR 持仓新申报 0；Finnhub 持仓窗内 0；英特尔 11/18 官网 Azure 合作稿为上档已核、只记不抬，本档 Yahoo 转载标续；SPCX / NOK / IBKR 无官网新稿；媒体裁员传闻仍未获官方确认；价量单独不够抬。）
- `major_macro` = **false**（GDPNow 3.4%→3.2% 为模型 nowcast 补记，官方写明不是联储或 FOMC 预测，且下调原因是已报过的住房开工，不抬；白宫 10:51 ET 亚洲行程事实清单为上档窗口补记，属政策/外交稿，不是宏观数据或联储打印，不抬；本窗无新的联储打印或 FOMC 声明；住房与零售、沃勒采访、NAR 待售住房、EIA 周报、白宫技术中断说明为前档已记；BIS IFR 已 SHORT，联邦公报仍未刊登，标续；FOMC 纪要 14:00 ET 尚未到点，不预判。）
- `should_push_user` = **false**（**SILENT**：无持仓新硬事件，亦无新的重大宏观；不向峰哥短推「无变化」。）

---

生成：2026-11-19 01:4x HKT · #134 盘中新闻（定时·第四档·部分降级·MacBook在线但Gateway未连·持仓快照·关注列表可读·Finnhub 67/67·EDGAR 67/67·SILENT·GDPNow 3.2%与白宫亚洲行程事实清单补记、只记不抬） · 只读

## 盘中 · 2026-11-18 约 13:34 ET（02:34 HKT Thu Nov 19）· 定时 · 盘中新闻 · 第五档

模式：**盘中新闻 · 定时**（#134 · 部分降级；今日**第五档**盘中；slot=`fifth ~13:34 ET / 02:34 HKT`；触发 UTC `2026-11-18T18:34:36.137Z`；接第四档终点 ≈ **12:36 ET**；**OBS-038 同日第五档盘中旗标**（第四档已记的亚特兰大联储 GDPNow 2026:Q4 3.4%→3.2% 模型补记、白宫 10:51 ET 亚洲行程事实清单补记，以及更早档的英特尔官网 Azure 合作稿、EIA 周度石油库存官方表、白宫 10:43 ET 技术中断说明、Motley Fool $120.5B Anthropic–SpaceX 第三方算力解读、英伟达 11/16 13F 减持英特尔复述、NOK CMC Networks 盘前窗官网产品/合作稿、RTX Spark 产品博客、黄仁勋拟出席参议院银行委员会的媒体转述、NAR 十月待售住房、住房开工与许可、零售销售、沃勒采访，以及 11/16 第一档已 SHORT 的商务部 BIS 临时最终规则 RIN 0694-AK50，一律标「续」，不把上档正文当本窗新发现）；OBS-036：相对 :34 档约 **+36 秒**（触发 18:34:36.137Z ≈ 13:34:36 ET / 02:34:36 HKT），属排队延迟，只记**勿改 cron**；本窗条目均重新拉源判定；周三常规交易日；**美东冬令时 EST=UTC−5**）
时间窗（美东）：**2026-11-18 12:36 – 约 13:34 ET**（港时约 01:36 – 02:34 HKT 11/19；公开源 / Finnhub / EDGAR 过滤至约 13:45 ET）
数据源（本档重拉）：
- 合天引擎：MacBook ✅ 在线（`6720f21c-…`，约 02:35 HKT `ListMachines`）：8787 在听（Python PID 2692），`/tmp/asst_get.py` 仍在，HMAC 可读；IB Gateway **4001 未在听**，`status.connected=false`，`connectivity_state=disconnected`，`values_trustworthy=false`，`account_ready=false`，`/assistant/v1/positions=[]`。**不能把空持仓当成已清仓**。Mac mini ❌ 离线（`072d4fa3-…`）→ **不要硬连**。持仓股数沿用 **2026-10-10 05:07 HKT** 快照（IBKR 3.5761 / INTC 401 / NOK 11010 / SPCX 1，STK；无期权行）。
- 关注列表 ✅ 可读（本档 MacBook HMAC `/assistant/v1/watchlist`；面板 follow 空，watch=NOK，NOK 已在持仓）。
- 选股：64 只，MacBook `stock_picks.json` sha256 `dad4b148…`、generated_at 2026-10-04，与今日第一至第四档种子一致。宇宙去重 **67**。
- Finnhub ✅（密钥只在盒子 `/tmp/finnhub_key.txt`，未写入工作目录/仓库）：company-news **67/67**、fail 0（初拉后 7 只 429 已补拉成功：VST / WAL / WMT / WPM / XEL / XOM / ZION）；calls **102**；本窗命中 **22**；持仓窗内 **2**（INTC 1 / SPCX 1 / NOK 0 / IBKR 0；**genuine 发行人官方稿 0**）；general **2**。源站公司新闻索引最晚约 **13:02 ET**，general 最晚约 **13:14 ET**，稍晚的 CNBC / 官网条目改由 RSS、新闻室与官方页补记。
- SEC EDGAR ✅ **67/67**（UA「ibkrAI research albert@example.com」；受理时间转 EST）：本窗命中 **5**，**持仓新申报 0**；均为 JPM 例行 424B2 / 424B3 / FWP，见下。
- 补充：CNBC / Fed RSS（Fed press_all / press_monetary 本窗无新货币政策新闻稿；讲话 RSS 本窗出现巴尔 13:35 ET 新稿，见下）、Yahoo Finance chart / 期货公开价（**BRK.B Yahoo 代码 404**，其余 **77/78** 成功）、Yahoo/Google News RSS、Federal Register 0694-AK50 API（本档仍 **0**）、持仓/选股官网新闻室。`spacex.com/updates`、特斯拉 IR、部分英特尔 releases URL、商务部新闻、普查局指标页、BLS 首页本档盒子 curl 为 **403** 或拦截；CNBC 11/18 live updates / 日页 URL **404**。猜测的其他 11/18 联储讲稿 URL（鲍威尔 / 威廉姆斯 / 沃什 / 杰斐逊 / 卡什卡里 / 沃勒 / 鲍曼）与 `monetary20261118a.htm`、`fomcminutes20261028.htm` / `…1029.htm` 均为官方 404。Exa 本档未用。
- 部分降级原因：持仓非实时（Gateway 未连）；Finnhub 公司新闻索引略早于窗末；若干官网/BLS/普查页 403；CNBC 当日直播页 404；BRK.B Yahoo 404。

### 宏观 / 官方

1. **联储理事巴尔官网讲稿（本窗新印发，抬为 major_macro）**：Michael S. Barr《Investing in America’s Underserved Communities》，在纽约联储会议 “Making Missing Markets: Catalyzing Capital and Igniting Innovation”（纽约）上的讲话（[官网](https://www.federalreserve.gov/newsevents/speech/barr20261118a.htm)）。Fed 讲话 RSS pubDate **Wed, 18 Nov 2026 18:35:00 GMT ≈ 13:35 ET**（相对本档触发 13:34:36 ET 约晚 24 秒，落在过滤上沿约 13:45 ET 之内；新闻与事件页 Last Update 为 **November 18, 2026**）。正文主体谈社区投资、公共—私人合作、NMTC / LIHTC / CRA 等，但开篇有一段经济展望。官方原文：Overall, the economy is strong, with low unemployment, solid consumer spending, and robust business investment. But inflation is too high, making it hard for American families to make ends meet. Many families are struggling. And that's why it is so important for the Fed to bring inflation back down to our target of 2 percent in a timely way. **If the economy evolves as I currently forecast, I expect it will be appropriate to raise rates further to achieve that goal on behalf of the American people.** Of course, I'll continue to monitor the incoming data, the evolving forecast, and the balance of risks in making that assessment. 脚注写明观点是他个人的，**不一定代表**联邦储备理事会或 FOMC 同事。这是本窗新出的官网讲稿，并写明了利率路径（若经济按他目前预测演变，认为还应进一步加息）；不同于 11/16 沃什开场讲话（明示非预测、无新的利率路径）和 11/17 沃勒支付/代币化讲稿（全文未见利率路径），也不是已记的沃勒 CNBC 采访转述。**抬为 major_macro**。FOMC 新闻稿本窗仍无新打印。
2. **FOMC 纪要仍未到点（不预判）**：猜测的 `fomcminutes20261028.htm` / `fomcminutes20261029.htm` 本档仍为官方 404；货币政策新闻稿猜测 URL 亦 404。日历此前预告仍是 **14:00 ET** 发布十月会议纪要，本窗结束时尚未到点，**不预判未公布内容**。
3. **GDPNow / 白宫事实清单与技术中断说明（续）**：亚特兰大联储 GDPNow 专页仍为 **2026:Q4 3.2%**，Updated: November 18, 2026；FAQ 仍写明不是亚特兰大联储或 FOMC 的官方预测。白宫简报室本窗无新条目，最新仍是 10:51 ET 亚洲行程事实清单与 10:43 ET 技术中断说明。二者均已在第四档补记，**续、不另抬**。
4. **BIS IFR、住房与零售、EIA 周报、沃勒采访（续）**：联邦公报 API 检索 RIN **0694-AK50** 本档仍 **0**。NAR 十月待售住房、住房开工与许可、零售销售、EIA 周度石油库存、沃勒采访转述均为前档已记。Google News 本窗有十月待售住房与美国库存增加后油价回落的媒体复述，**续**。纽约联储 Staff Nowcast 专页未见新点。
5. **期指 / 现货 / 波动 / 利率 / 油价**（Yahoo）：约 13:36 ET，标普 500 `^GSPC` 约 **7341.67（+0.02%）**，纳指 `^IXIC` 约 **24472.07（+0.59%）**，道指 `^DJI` 约 **50358.87（−0.79%）**。期货约 13:26 ET：`ES=F` 约 **7354.50（−0.06%）**，`NQ=F` 约 **27181.75（+0.39%）**，`YM=F` 约 **50387（−0.84%）**。VIX 约 **24.26（−4.71%，13:21 ET）**。WTI `CL=F` 约 **$81.79（−3.38%）**，Brent `BZ=F` 约 **$88.50（−2.07%）**。10 年期美债收益率 `^TNX` 约 **5.056%（−0.92%）**。黄金期货 `GC=F` 约 **$3741.9（−3.16%）**。CNBC 约 12:54 ET 头条写「道指下跌约 400 点、纳指反复，英伟达财报后的反弹消退」；约 13:32 ET 有众议院民主党议长选举结果的政治稿。价量与政治稿单独不够另抬。

### 持仓与关注

1. **【持仓】SPCX** · Finnhub 本窗 1 条，**genuine 发行人官方稿 0**。12:42 ET Yahoo 稿题为「Saudi Arabia’s Wealth Fund Has 80% of Its U.S. Stock Portfolio in SpaceX」，属第三方对主权基金美股组合集中度的解读，**不是** SpaceX 本窗可核到的发行人 8-K / 官网稿；`spacex.com/updates` 本档仍 403，EDGAR 持仓新申报 0。既有 Anthropic 算力合同第三方解读、SpaceXSI / 融资传闻 / SpaceX–Tesla / Starshield 均为续。Yahoo 约 13:36 ET 报 **$143.97（+1.60%）**，日内高/低约 146.31 / 141.22。→ **第三方组合解读，不够抬**。
2. **【持仓】INTC** · Finnhub 本窗 1 条：12:39 ET Yahoo《Is Nvidia's Margin Lead Over AMD Shrinking?》被挂到 INTC / AMD / NVDA，正文主题是英伟达与超微利润率，**不是**英特尔发行人稿，视为误挂或松散相关。Yahoo / Google News 约 13:21 ET「Microsoft, Intel Deepen Azure Partnership…」是对已核官网稿 [Microsoft and Intel expand Azure collaboration（November 18, 2026）](https://www.intel.com/content/www/us/en/newsroom/news/corporate/microsoft-azure-infrastructure-collaboration.html) 的转载，上档已记，**续、不另抬**。新闻室本窗未见更新的 11/18 第二篇官方稿。裁员 buzz 仍未核到官方，**续**。Yahoo 约 13:36 ET 报 **$54.43（−1.34%）**，日内高/低约 56.00 / 53.44。→ **无新的发行人硬事件**。
3. **【持仓】NOK** · Finnhub 本窗 0 条，本窗无新申报。新闻室最新仍是盘前窗已补记的 CMC Networks EMEA-R 走廊稿（18 November 2026 | 09:00 AM Europe/Amsterdam ≈ 03:00 ET），**续**。Yahoo 约 13:36 ET 报 **$7.585（−0.07%）**，日内高/低约 7.66 / 7.45。
4. **【持仓】IBKR** · Finnhub 本窗 0 条。投资者关系页本档未见 11/18 官方稿；新闻页 URL 404。本窗无新 8-K。Yahoo 约 13:36 ET 报 **$76.52（+0.08%）**，日内高/低约 77.20 / 75.63。→ **无新硬事件**。
5. 关注列表本档可读，watch=NOK，已在持仓，无额外关注标的。

### 选股（并集内，非持仓）

- **NVDA**：Yahoo 约 13:36 ET 报 **$151.98（−2.24%）**。本窗多为财报后评述、黄仁勋去留与听证会的媒体稿。CNBC 约 12:50 ET 再报黄仁勋已同意出席参议院银行委员会、13:11 ET 有关于临时 CEO Kress 与部分员工希望黄仁勋回归的稿、13:14 ET 刊出 Kress 接受 Cramer 采访全文——听证会转述今早已记，**续**；产品博客 RTX Spark、三季报 8-K 亦为续。选股媒体稿 **只记不抬持仓**。
- **UNH**：Yahoo 约 12:38 ET 称联合健康等保险股拖累道指，背景是 CMS 提出新的反欺诈规则；约 13:36 ET 报 **$355.45（−8.79%）**，日内高/低约 387.53 / 352.87。这是选股标的的政策/监管媒体稿与价量，不是持仓硬事件，**只记不抬持仓**。
- **AMZN**：Yahoo 约 13:36 ET 报 **$267.62（+3.77%）**。本窗可见物流扩张与假期展望等卖方/评论稿，未见本窗新的发行人 8-K。
- **AMD**：约 **$518.00（+2.90%）**。与 NVDA 利润率比较的第三方稿见上，不是官方。
- **XOM**：约 **$161.08（−3.67%）**，CNBC 约 13:23 ET 把埃克森美孚列入当日波动较大股票。油价走低见宏观价量，不是新的官方库存印发。
- 其他选股本窗 Finnhub / Yahoo RSS 多为评论、卖方目标价或误挂，不逐条抬。

### SEC EDGAR（本窗 12:36–13:45 ET）

- 读取 **67/67**，命中 **5**，**持仓新申报 0**。
- **JPM**（选股）：12:48–13:22 ET 五份例行 424B2 / 424B3 / FWP（预定价补充或 fact sheet），不抬。

### 行情样本（Yahoo chart，约 13:36 ET；期货/VIX/TNX 约 13:21–13:26 ET；相对周二收盘。Finnhub 持仓报价约 13:35 ET：IBKR 76.63、INTC 54.58、NOK 7.60、SPCX 144.16，与 Yahoo 最后一笔略有差异）

| 标的 | 最新 | 涨跌幅 | 日内高/低 |
|------|------|--------|-----------|
| IBKR | 76.52 | +0.08% | 77.20 / 75.63 |
| INTC | 54.43 | −1.34% | 56.00 / 53.44 |
| NOK | 7.585 | −0.07% | 7.66 / 7.45 |
| SPCX | 143.97 | +1.60% | 146.31 / 141.22 |
| ^DJI | 50358.87 | −0.79% | 50637.70 / 50029.35 |
| ^GSPC | 7341.67 | +0.02% | 7367.68 / 7285.76 |
| ^IXIC | 24472.07 | +0.59% | 24538.78 / 24225.30 |
| NVDA | 151.98 | −2.24% | 159.70 / 150.85 |
| AMD | 518.00 | +2.90% | 523.53 / 495.20 |
| UNH | 355.45 | −8.79% | 387.53 / 352.87 |
| AMZN | 267.62 | +3.77% | 267.89 / 259.63 |
| CRWV | 47.99 | −3.82% | 51.07 / 46.21 |

### 结论与推送

- `material_new_holding_event` = **false**（持仓四只本窗无发行人 8-K / 新的业绩或指引修订；EDGAR 持仓新申报 0；Finnhub 持仓窗内 2 条均为第三方或误挂，genuine 0；英特尔官网 Azure 合作稿为上档已核、本档转载标续；SPCX / NOK / IBKR 无官网新稿；价量单独不够抬。）
- `major_macro` = **true**（联储理事巴尔官网讲稿于约 13:35 ET 印发，正文写明若经济按他目前预测演变，认为还应进一步加息、以及时把通胀拉回 2%；这是本窗新的官方讲稿并含利率路径，抬为重大宏观。观点是他个人的，不是 FOMC 声明或理事会新闻稿。GDPNow、白宫事实清单、住房与零售、EIA 周报、BIS IFR、沃勒采访均为续；FOMC 纪要 14:00 ET 尚未到点，不预判。）
- `should_push_user` = **true**（**SHORT**：有重大宏观——巴尔官网讲稿中的进一步加息表述；持仓无新硬事件。向峰哥短推该官方表述，并注明个人观点、不是 FOMC 声明；两点后还有纪要。）

---

生成：2026-11-19 02:4x HKT · #134 盘中新闻（定时·第五档·部分降级·MacBook在线但Gateway未连·持仓快照·关注列表可读·Finnhub 67/67·EDGAR 67/67·SHORT·巴尔讲稿「进一步加息」官方表述） · 只读

## 盘中 · 2026-11-18 约 14:40 ET（03:40 HKT Thu Nov 19）· 定时 · 盘中新闻 · 第六档

模式：**盘中新闻 · 定时**（#134 · 部分降级；今日**第六档**盘中，亦为本轮 00–03 点档的最后一档；slot=`sixth ~14:40 ET / 03:40 HKT`；触发 UTC `2026-11-18T19:40:39.573Z`；接第五档终点 ≈ **13:34 ET**；**OBS-038 同日第六档盘中旗标**（第五档已 SHORT 的联储理事巴尔官网讲稿「进一步加息」个人观点，以及更早档已记的亚特兰大联储 GDPNow 2026:Q4 3.4%→3.2% 模型补记、白宫 10:51 ET 亚洲行程事实清单、白宫 10:43 ET 技术中断说明、英特尔官网 Azure 合作稿、EIA 周度石油库存官方表、Motley Fool $120.5B Anthropic–SpaceX 第三方算力解读、英伟达 11/16 13F 减持英特尔复述、NOK CMC Networks 盘前窗官网产品/合作稿、RTX Spark 产品博客、黄仁勋去留/临时 CEO Kress 与参议院银行委员会听证会的媒体转述、NAR 十月待售住房、住房开工与许可、零售销售、沃勒采访，以及 11/16 第一档已 SHORT 的商务部 BIS 临时最终规则 RIN 0694-AK50，一律标「续」，不把上档正文当本窗新发现）；OBS-036：相对 :34 档约 **+6 分 39 秒**（触发 19:40:39.573Z ≈ 14:40:39 ET / 03:40:39 HKT），属排队延迟，只记**勿改 cron**；本窗条目均重新拉源判定；周三常规交易日；**美东冬令时 EST=UTC−5**）
时间窗（美东）：**2026-11-18 13:34 – 约 14:40 ET**（港时约 02:34 – 03:40 HKT 11/19；公开源 / Finnhub / EDGAR 过滤至约 14:50 ET）
数据源（本档重拉）：
- 合天引擎：MacBook ✅ 在线（`6720f21c-…`，约 03:41 HKT `ListMachines`）：8787 在听（Python PID 2692），`/tmp/asst_get.py` 仍在，HMAC 可读；IB Gateway **4001 未在听**，`status.connected=false`，`connectivity_state=disconnected`，`values_trustworthy=false`，`account_ready=false`，`/assistant/v1/positions=[]`。**不能把空持仓当成已清仓**。Mac mini ❌ 离线（`072d4fa3-…`）→ **不要硬连**。持仓股数沿用 **2026-10-10 05:07 HKT** 快照（IBKR 3.5761 / INTC 401 / NOK 11010 / SPCX 1，STK；无期权行）。
- 关注列表 ✅ 可读（本档 MacBook HMAC `/assistant/v1/watchlist`；面板 follow 空，watch=NOK，NOK 已在持仓）。
- 选股：64 只，MacBook `stock_picks.json` sha256 `dad4b148…`、generated_at 2026-10-04，与今日第一至第五档种子一致。宇宙去重 **67**。
- Finnhub ✅（密钥只在盒子 `/tmp/finnhub_key.txt`，未写入工作目录/仓库）：company-news **67/67**、fail 0（初拉后 7 只 429 已补拉成功：VST / WAL / WMT / WPM / XEL / XOM / ZION）；calls **102**；本窗命中 **0**；持仓窗内 **0**（genuine 发行人官方稿 0）；general **5**。源站公司新闻索引本窗 **无** 落在 13:34–14:50 ET 的条目；general 最晚约 **14:09 ET**。14:00 ET 联储纪要及稍后 CNBC / 官网条目改由 RSS、新闻室与官方页补记。
- SEC EDGAR ✅ **67/67**（UA「ibkrAI research albert@example.com」；受理时间转 EST）：本窗命中 **2**，**持仓新申报 0**；均为 JPM 例行 424B2，见下。
- 补充：CNBC / Fed RSS（press_all 与 press_monetary 均在 **14:00 ET** 出现十月会议纪要新闻稿，见下）、Yahoo Finance chart / 期货公开价（**BRK.B Yahoo 代码 404**，其余 **77/78** 成功）、Yahoo/Google News RSS、持仓/选股官网新闻室。`spacex.com/updates`、特斯拉 IR、部分英特尔 releases URL、商务部新闻、普查局指标页、BLS 首页本档盒子 curl 为 **403** 或拦截；CNBC 11/18 live updates / 日页 URL **404**（部分盘中直播条目挂在 11/17 日页 URL 下）。联邦公报 API 检索 RIN 0694-AK50 本档返回错误页（Support Code 12），不能当作「0 条新文」。Exa 本档未用。
- 部分降级原因：持仓非实时（Gateway 未连）；Finnhub 公司新闻本窗 0 条（官方/RSS 作补充）；若干官网/BLS/普查页 403；CNBC 当日直播页 404；BRK.B Yahoo 404；联邦公报 AK50 检索失败。

### 宏观 / 官方

1. **FOMC 10 月 27–28 日会议纪要已发布（本窗新印发，抬为 major_macro）**：联邦储备理事会于美东 **2026-11-18 14:00**（Fed press_all / press_monetary RSS pubDate `Wed, 18 Nov 2026 19:00:00 GMT`；港时 03:00）发布《Minutes of the Federal Open Market Committee, October 27-28, 2026》（[新闻稿](https://www.federalreserve.gov/newsevents/pressreleases/monetary20261118a.htm)；[纪要 HTML](https://www.federalreserve.gov/monetarypolicy/fomcminutes20261028.htm)；[纪要 PDF](https://www.federalreserve.gov/monetarypolicy/files/fomcminutes20261028.pdf)）。新闻稿正文只写明按惯例在政策决定约三周后公布纪要，并提醒文中经济金融状况描述仅依据当时已有信息。日历页写明该纪要 Released November 18, 2026，Last Update 同日。上档猜测的 `fomcminutes20261028.htm` 与 `monetary20261118a.htm` 当时仍为 404，本档均为官方 200。**这是已召开会议的纪要，不是新的利率决议。**
   - **当时的政策行动（纪要复述 10 月 28 日已公布的决定）**：10 名委员赞成、2 名反对，维持联邦基金利率目标区间在 **3¾%–4%**，并重申维持充足准备金。赞成：Kevin Warsh、John C. Williams、Michael S. Barr、Michelle W. Bowman、Philip N. Jefferson、Neel Kashkari、Lorie K. Logan、Anna Paulson、Jerome H. Powell、Christopher J. Waller。反对：Lisa D. Cook、Beth M. Hammack，二人主张在该次会议把目标区间上调 **¼ 个百分点**。理事会随后一致决定维持准备金余额利率 **3.90%**（自 2026-10-29 起）和初级信贷利率 **4.0%**。下次例会：**2026-12-8 至 12-9**。
   - **纪要新披露的讨论（相对已公布声明）**：在该次会议的政策考虑中，**多数**委员支持维持目标区间；其中许多人提到再积累信息的好处，以便确定及时把通胀拉回 2% 所需的政策立场，并列举需要继续观察的因素：人工智能相关投资需求是否持续、融资条件演变、**9 月加息向经济的传导**，以及地缘局势。若干委员强调应看利率路径而不是单次会议行动。一些委员认为市场隐含的 12 月及次年收紧预期与其认为合适的路径大体一致，并视此为本次维持不变的风险缓冲。少数人虽支持维持，但认为决定接近临界。许多人强调需对外说清：维持区间并不意味着委员会放松了及时把通胀拉回 2% 的承诺。
   - **另有一些委员主张当场加 25 个基点**，强调通胀仍然过高、他们几乎看不到缓解迹象，并认为当时的政策立场还不够限制性；其中少数人警告，继续拖延可能让高通胀固化，或迫使以后更大幅度、更扰民的收紧。少数人表示，只要市场清楚理解后续仍可能进一步收紧，他们本来也可以接受本次不变。
   - **对随后数月政策路径的判断**：在通胀与就业的基线展望下，**几乎所有**委员都认为，为及时把通胀拉回 2%，**很可能适宜再采取上调目标区间的行动**，方向与 **9 月经济预测摘要（SEP）大体一致**。有两人提到，若接下来通胀数据不利，下次会议可以考虑一次加息 **超过 25 个基点**。少数人观察到通胀可能比预期更持久，那时或需转向更具限制性的立场。委员均强调未来决定取决于到来的数据、演变中的展望和风险平衡。
   - **经济与通胀讨论（摘录，均依据会议当时信息）**：委员承认通胀仍然偏高；绝大多数看到该展望的上行风险。多数人预期近期末通胀仍高、随后逐步向 2% 回落（关税价格效应减弱、能源贡献下降、人工智能扩张带来的压力缓和）。许多人把人工智能扩张视为重要的通胀风险来源；多数人提到更高成本可能更广、更持久地传导到消费和商业价格。就业被写成稳定、接近充分就业，上、下行风险大体平衡。经济活动总体仍在强劲扩张，但并不均匀：人工智能相关投资、制造业和数据中心建设较强，住房及其他对利率敏感的部门较弱。多数委员注意到自 9 月会议以来金融条件有所收紧（抵押贷款利率上升，部分高风险及人工智能相关借款人利差走阔、发行减少）。工作人员的通胀预测与 9 月会议时相近，预计明年总通胀会明显回落，2028 年通胀约 2%；对 2026 年经济活动的展望略强于 9 月预测；通胀风险偏向上行，就业与实际 GDP 增长的风险更平衡。
   - **金融稳定与人工智能（摘录）**：几乎所有委员都谈到了人工智能投资回报若令投资者失望时的风险。多数人观察到与人工智能相关的债务增长很快，且相当部分通过复杂、不透明的融资结构进行；少数人提到相关敞口正越来越集中于少数公司。工作人员判断，当前脆弱性对冲击的放大作用略高于通常水平，资产估值偏高和对冲基金杠杆是较突出的脆弱性，银行和家庭资产负债表则提供缓冲。
   - 以上均摘自官方纪要正文，**不是**对 12 月会议结果的预判，也不构成买卖建议。**抬为 major_macro**，并向峰哥短推要点。
2. **巴尔 13:35 ET 官网讲稿（续）**：第五档已核并 SHORT 的理事巴尔《Investing in America’s Underserved Communities》个人观点（「若经济按他目前预测演变，认为还应进一步加息」），本窗仍在官网，**续、不另抬**。该讲稿不是 FOMC 声明；本窗真正的新官方文件是上面的委员会纪要。
3. **GDPNow / 白宫条目（续）**：亚特兰大联储 GDPNow 专页仍为 **2026:Q4 3.2%**，Updated: November 18, 2026，Next update: November 25, 2026；FAQ 仍写明不是亚特兰大联储或 FOMC 的官方预测。白宫简报室可见 11/18 技术中断相关事实清单（DNI Clayton 与国务卿 Rubio「没有网络攻击迹象」）以及美国教育周总统贺词；技术中断主题与亚洲行程事实清单前档已记，**续、不另抬**。
4. **BIS IFR、住房与零售、EIA 周报、沃勒采访（续）**：联邦公报 API 检索 RIN **0694-AK50** 本档失败（错误页，不能当作 0）。NAR 十月待售住房、住房开工与许可、零售销售、EIA 周度石油库存、沃勒采访转述均为前档已记。Google News 本窗仍有待售住房与油价的媒体复述，**续**。纽约联储 Staff Nowcast 专页未见新点。
5. **期指 / 现货 / 波动 / 利率 / 油价**（Yahoo）：约 14:43 ET，标普 500 `^GSPC` 约 **7323.33（−0.23%）**（上档约 7341.67 / +0.02%），纳指 `^IXIC` 约 **24433.63（+0.43%）**（上档约 24472.07 / +0.59%），道指 `^DJI` 约 **50163.51（−1.17%）**（上档约 50358.87 / −0.79%）。期货约 14:33 ET：`ES=F` 约 **7341.75（−0.23%）**，`NQ=F` 约 **27171（+0.35%）**，`YM=F` 约 **50221（−1.17%）**。VIX 约 **24.28（−4.63%，14:28 ET）**。WTI `CL=F` 约 **$82.31（−2.76%）**，Brent `BZ=F` 约 **$89.06（−1.45%）**。10 年期美债收益率 `^TNX` 约 **5.068%（−0.69%，14:28 ET）**。黄金期货 `GC=F` 约 **$3725.4（−3.59%，14:33 ET）**。CNBC 约 14:34 ET 头条写「道指下跌约 600 点、纳指反复，英伟达财报后的反弹消退」，并有纪要的媒体转述（约 14:41 ET）。价量与媒体转述单独不够另抬；纪要本身已在第 1 条按官方文件抬。

### 持仓与关注

1. **【持仓】SPCX** · Finnhub 本窗 0 条，**genuine 发行人官方稿 0**。本窗无新申报。`spacex.com/updates` 本档仍 403。既有 Anthropic 算力合同第三方解读、SpaceXSI / 融资传闻 / SpaceX–Tesla / Starshield，以及上档沙特主权基金美股组合集中度的 Yahoo 第三方稿，均为续。CNBC / Google News 本窗可见 Anthropic IPO 与 SpaceX 上市对比的媒体稿，**不是**本窗可核到的发行人 8-K / 官网稿。Yahoo 约 14:43 ET 报 **$144.03（+1.64%）**（上档约 $143.97 / +1.60%），日内高/低约 146.31 / 141.22。→ **无新的发行人硬事件**。
2. **【持仓】INTC** · Finnhub 本窗 0 条。新闻室仍可见已核官网稿 [Microsoft and Intel expand Azure collaboration（November 18, 2026）](https://www.intel.com/content/www/us/en/newsroom/news/corporate/microsoft-azure-infrastructure-collaboration.html)，前档已记，**续、不另抬**；同日另有「2026 Intel AI Global Impact festival Winners」活动稿，属软性宣传，不够抬。裁员 buzz 仍未核到官方，**续**。Yahoo 约 14:43 ET 报 **$54.34（−1.50%）**（上档约 $54.43 / −1.34%），日内高/低约 56.00 / 53.44。→ **无新的发行人硬事件**。
3. **【持仓】NOK** · Finnhub 本窗 0 条，本窗无新申报。新闻室最新仍是盘前窗已补记的 CMC Networks EMEA-R 走廊稿（18 November 2026），**续**。Yahoo 约 14:43 ET 报 **$7.57（−0.26%）**（上档约 $7.585 / −0.07%），日内高/低约 7.66 / 7.45。
4. **【持仓】IBKR** · Finnhub 本窗 0 条。投资者关系页本档未见 11/18 官方稿（可见条目仍为 11/2 月度经纪指标与 10/15 三季报电话会）。本窗无新 8-K。Yahoo 约 14:43 ET 报 **$76.30（−0.21%）**（上档约 $76.52 / +0.08%），日内高/低约 77.20 / 75.63。→ **无新硬事件**。
5. 关注列表本档可读，watch=NOK，已在持仓，无额外关注标的。

### 选股（并集内，非持仓）

- **NVDA**：Yahoo 约 14:43 ET 报 **$151.15（−2.77%）**，日内高/低约 159.70 / 150.74（上档约 $151.98 / −2.24%，日内低约 150.85）。CNBC 约 14:21 ET 再报临时 CEO Kress 在黄仁勋离职后首次全体会议呼吁「往前走」；约 14:40 ET DealBook 峰会直播有 Altman 谈及黄仁勋的转述。听证会、临时 CEO 与去留媒体稿今早及第五档已记，**续**。英伟达新闻室本窗可见日期为 November 18, 2026 的条目仍是已记的 RTX Spark 产品稿，**未见**本窗新的发行人 8-K 或关于管理层变更的官网新闻稿。选股媒体稿 **只记不抬持仓**。
- **UNH**：Yahoo 约 14:43 ET 报 **$344.92（−11.49%）**（上档约 $355.45 / −8.79%），日内高/低约 387.53 / 342.46（上档日内低约 352.87）。CMS 反欺诈规则与保险股拖累道指的媒体背景前档已记，本窗是同一主题下的价量加深，**续、只记不抬持仓**。
- **AMD**：约 **$523.32（+3.96%）**（上档约 $518.00 / +2.90%）。未见本窗新的发行人官方稿。
- **AMZN**：约 **$267.46（+3.71%）**。本窗未见新的发行人 8-K。
- **CRWV**：约 **$47.68（−4.44%）**（上档约 $47.99 / −3.82%），价量，不是新的官方印发。
- **XOM / MPC**：XOM 约 **$160.97（−3.73%）**，MPC 约 **$370.46（−6.10%）**。油价走低见宏观价量，不是新的官方库存印发。
- 金矿股（AEM / NEM / WPM 等）随黄金期货约 −3.59% 同步走弱，属选股价量，不是持仓硬事件。
- 其他选股本窗 Finnhub 公司新闻为 0；Yahoo / CNBC 多为评论、峰会直播或误挂，不逐条抬。

### SEC EDGAR（本窗 13:34–14:50 ET）

- 读取 **67/67**，命中 **2**，**持仓新申报 0**。
- **JPM**（选股）：14:02 ET、14:04 ET 两份例行 424B2（定价补充 / 预定价补充），不抬。

### 行情样本（Yahoo chart，约 14:43 ET；期货约 14:33 ET；VIX / TNX 约 14:28 ET；相对周二收盘。Finnhub 持仓报价约 14:44 ET：IBKR 76.29、INTC 54.32、NOK 7.58、SPCX 143.98，与 Yahoo 最后一笔略有差异）

| 标的 | 最新 | 涨跌幅 | 日内高/低 |
|------|------|--------|-----------|
| IBKR | 76.30 | −0.21% | 77.20 / 75.63 |
| INTC | 54.34 | −1.50% | 56.00 / 53.44 |
| NOK | 7.57 | −0.26% | 7.66 / 7.45 |
| SPCX | 144.03 | +1.64% | 146.31 / 141.22 |
| ^DJI | 50163.51 | −1.17% | 50637.70 / 50029.35 |
| ^GSPC | 7323.33 | −0.23% | 7367.68 / 7285.76 |
| ^IXIC | 24433.63 | +0.43% | 24538.78 / 24225.30 |
| NVDA | 151.15 | −2.77% | 159.70 / 150.74 |
| AMD | 523.32 | +3.96% | 523.79 / 495.20 |
| UNH | 344.92 | −11.49% | 387.53 / 342.46 |
| AMZN | 267.46 | +3.71% | 267.97 / 259.63 |
| CRWV | 47.68 | −4.44% | 51.07 / 46.21 |

### 结论与推送

- `material_new_holding_event` = **false**（持仓四只本窗无发行人 8-K / 新的业绩或指引修订；EDGAR 持仓新申报 0；Finnhub 持仓窗内 0、genuine 0；英特尔官网 Azure 合作稿为前档已核、本档标续；SPCX / NOK / IBKR 无官网新稿；价量单独不够抬。）
- `major_macro` = **true**（联储于 14:00 ET 发布 10 月 27–28 日 FOMC 会议纪要：当时 10–2 维持 3.75%–4%；库克与哈马克主张当场加 25 个基点；几乎所有委员在基线情景下认为后续还需要再加息，方向与 9 月 SEP 大体一致；有两人提到若接下来通胀数据不利，12 月会议可考虑一次加超过 25 个基点。这是本窗新的官方纪要并含后续利率路径讨论，抬为重大宏观。巴尔个人讲稿、GDPNow、白宫事实清单、住房与零售、EIA 周报、BIS IFR、沃勒采访均为续。）
- `should_push_user` = **true**（**SHORT**：有重大宏观——FOMC 纪要中的表决与「后续很可能还要再加息」的委员会讨论；持仓无新硬事件。向峰哥短推官方要点，并注明这是已开会的纪要、不是新的利率决议。）

---

生成：2026-11-19 03:4x HKT · #134 盘中新闻（定时·第六档·部分降级·MacBook在线但Gateway未连·持仓快照·关注列表可读·Finnhub 67/67·EDGAR 67/67·SHORT·FOMC 10/27–28 纪要官方印发） · 只读
