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
