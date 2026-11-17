# 盘中新闻 · 2026-11-17（#134 · 模式：盘中定时 · 第一档 · 部分降级）

数据时间（美东）：**2026-11-17 约 08:40 ET – 约 09:39 ET**（港时约 **21:40 – 22:39 HKT**；本档触发 **2026-11-17T14:39:00.162Z ≈ 09:39:00 ET / 22:39:00 HKT**，较 :34 目标约 **晚 5 分钟**；与 OBS-036 同类，**勿改 cron**；**周二盘中第一档**，含 09:30 ET 开盘后约 9 分钟；**美东冬令时 EST=UTC−5**。上档盘前已覆盖 11/16 约 16:20 – 11/17 约 08:40 ET，那段已报项本档标「续」，勿再抬。本窗含 09:15 ET 官方工业产出。）
行情状态：文中价位、涨跌幅为 Yahoo Finance 公开页 / Finnhub quote 口径，**非** Gateway 持仓估值。个股与股指 Yahoo chart 取样约 **09:40 ET**（相对周一收盘）；股指期货与油价约 **09:30 ET**，VIX / 10 年期约 **09:25 ET**；Finnhub 持仓报价约 **09:41 ET** 作交叉核对。
上次运行：`premarket_news` = 2026-11-17T13:39:02.642Z（11/17 盘前，**SILENT**，**本窗起点**）；`intraday_news` = 11/16 第六档 ~14:43 ET（SILENT）；`intraday_range` = 2026-11-17 05:00 HKT 收盘后区间（ok_degraded，**SILENT**）；11/16 盘中第一档 **SHORT**（商务部 BIS 临时最终规则 RIN 0694-AK50）

数据源状态：
- MacBook ❌ **离线**（`6720f21c-…`，约 22:39 HKT `ListMachines`）→ **不要硬连**。Mac mini ❌ **离线**（`072d4fa3-…`）→ **不要硬连**。持仓股数沿用 **2026-10-10 05:07 HKT** 快照（IBKR 3.5761 / INTC 401 / NOK 11010 / SPCX 1，STK；无期权行）；**不能当成已清仓**；**快照后若有成交，股数可能不准**。
- 关注列表 ❌ **暂不可用**（两机离线，无法 HMAC 读取 `/assistant/v1/watchlist`）；上次成功读取 **2026-11-12 21:37 HKT** 盘前档（MacBook HMAC；面板 follow 空，watch=NOK，NOK 已在持仓）。
- 选股：64 只，与 GitHub main `restart/engine/config/stock_picks.json` 及上档盘前种子一致（sha256 `dad4b148…`，generated_at 2026-10-04）。宇宙去重 **67**。
- Finnhub ✅（盒子已有 `/tmp/finnhub_key.txt`，密钥未写入工作目录/仓库）：company-news **67/67**、fail 0（初拉后 7 只 429 已补拉成功：VST / WAL / WMT / WPM / XEL / XOM / ZION）；calls **102**；本窗命中 **15**；持仓窗内 **1**（SPCX 1 / INTC 0 / NOK 0 / IBKR 0；**genuine 发行人官方稿 0**，SPCX 为 Planet Labs 稿误挂）；general **1**。源站公司新闻索引最晚约 **08:50 ET**，general 最晚约 **09:00 ET**，本档 09:15 官方工业产出与沃勒 09:10 官网讲稿 **尚未进入** Finnhub 索引，改由联储 G.17 官方文本 / 讲稿页补记。
- SEC EDGAR ✅ **67/67**（UA「ibkrAI research albert@example.com」；受理时间转 EST）：本窗命中 **24**，持仓新申报 **0**；几乎全是 JPM 例行 424B2，另有 DUK **424B5** 一份，见下。
- 补充：CNBC / Fed RSS（Fed press_all / press_monetary 本窗无新货币政策声明；讲稿 RSS 收录沃勒 11/17 稿，pubDate 14:10 GMT ≈ **09:10 ET**）、Yahoo Finance chart / 期货公开价（BRK.B Yahoo 代码 404，其余 77/78 成功）、Yahoo/Google News RSS、联储 G.17 官网与 [g17.txt](https://www.federalreserve.gov/releases/g17/current/g17.txt) / [g17.pdf](https://www.federalreserve.gov/releases/g17/current/g17.pdf)（盒子 curl 200，For release at 9:15 a.m. EST）、沃勒官网讲稿（HTML + PDF 200）、Federal Register 0694-AK50 API（本档仍 **0**）、持仓/选股官网新闻室、WebSearch。Exa 本档未用。`spacex.com/updates` 本档盒子 curl 为 **200**，但页体主要为前端壳，未核到可引用的新官方更新正文。CNBC 11/17 live updates URL **404**。EIA 页本档 curl 未取到（000）；commerce.gov 与部分英特尔/特斯拉 IR 为 403。

股票池：持仓 4 + 选股 64 + 关注 1，去重 **67**（重叠：持仓∩选股 SPCX；关注已在持仓 NOK；本档关注列表暂不可用，池仍按上次成功读取的 watch=NOK 计入）。

---

## 1. 宏观

1. **十月工业产出与产能利用率（09:15 ET 已公布，官方已核，只记不抬）**：联储统计发布 [G.17 (419)](https://www.federalreserve.gov/releases/g17/current/default.htm)（[PDF](https://www.federalreserve.gov/releases/g17/current/g17.pdf) / [TXT](https://www.federalreserve.gov/releases/g17/current/g17.txt)），**For release at 9:15 a.m. (EST) November 17, 2026**。官方：十月工业产出（IP）下降 **0.4%**，接在九月上升 **0.7%** 之后。制造业产出上升 **0.3%**，采矿业下降 **0.8%**，公用事业指数下降 **4.3%**；不含机动车及零部件的制造业产出小降 **0.1%**。十月总 IP 为 2017 年平均的 **103.4%**，较上年同期高 **2.1%**。产能利用率降至 **76.4%**，比长期（1972–2025）均值低 **3.0** 个百分点。分项：消费品产出 −0.7%（耐用品中汽车产品 +3.0%，被非耐用品非能源与能源分项抵消）；工商业设备 +1.0%，国防与航天设备 +0.9%；建筑用品 −0.4%，商业用品 −0.3%；原材料 −0.7%（其中能源原材料 −2.2%）。制造业内部：耐用品 +0.5%，由机动车及零部件产出 **+4.4%** 带动；非耐用品持平。公用事业在九月 **+4.4%** 之后回落 4.3%，电力与天然气均下降。制造业产能利用率微升至 **76.0%**（比长期均值低 2.2 个百分点）；采矿业开工率降至 86.4%（仍比长期均值高 1.2 个百分点）；公用事业开工率降至 70.2%。官方摘要表：九月总指数由先前估计的 104.0 修订为 **103.8**，八月由 103.3 修订为 **103.1**；八月环比由先前 +0.1% 修订为 **−0.1%**，九月环比仍为 +0.7%。公告还写明，年度修订计划于 **2026 年 11 月 24 日** 发布，修订后指数基期将改为 **2022**。——这是全国官方活动数据，但头条走弱主要由公用事业对九月大升的回吐带动，制造业环比为正；它低于已短推的 CPI / PPI / NFP / FOMC 主口径，也不是新的政策声明。按今早零售销售与进口物价的口径，**不把 G.17 单独抬成 major_macro**。
2. **联储理事沃勒官网讲稿（09:10 ET 已见 RSS，官方已核，只记不抬）**：Christopher J. Waller《Considerations at the Intersection of Payments and Tokenized Markets》，The Clearing House Annual Conference 2026，纽约（[官网](https://www.federalreserve.gov/newsevents/speech/waller20261117a.htm) / [PDF](https://www.federalreserve.gov/newsevents/speech/files/waller20261117a.pdf)）。Fed 讲稿 RSS pubDate **Tue, 17 Nov 2026 14:10:00 GMT ≈ 09:10 ET**。正文谈支付与代币化：公私部门在支付中的分工、区块链/代币化/智能合约的定义、竞争与信任、以及美联储可继续提供核心支付结算基础设施并监测金融稳定风险。脚注写明观点是他个人的，**不一定代表**联邦储备理事会或 FOMC 同事。全文未见政策利率路径或通胀预测。——按杰斐逊 / 沃什 / 今早穆萨莱姆讲稿口径，**不抬 major_macro**。
3. **期指 / 现货 / 波动 / 利率 / 油价**（Yahoo）：开盘后约 09:40 ET，标普 500 `^GSPC` 约 **7397.90（−0.25%）**，纳指 `^IXIC` 约 **24478.88（−0.13%）**，道指 `^DJI` 约 **51269.35（−0.66%）**。期货约 09:30 ET：`ES=F` 约 **7420.50（−0.25%）**，`NQ=F` 约 **27303.25（+0.07%）**，`YM=F` 约 **51290（−0.74%）**。VIX 约 **22.84（−0.31%，09:25 ET）**。WTI `CL=F` 约 **$87.16（+1.68%）**，Brent `BZ=F` 约 **$93.76（+1.43%）**。10 年期美债收益率 `^TNX` 约 **5.149%（+0.55%）**。CNBC 头条写道指受家得宝等拖累、纳指在英伟达财报前大致走平；价量 alone 不够另抬。
4. **已报宏观（续，勿再抬）**：普查局十月先行零售销售、BLS 进口与出口价格指数、圣路易斯联储主席 Musalem 官网讲稿，均已在盘前档核过并**只记不抬**。BIS IFR / 联邦公报检索 RIN **0694-AK50** 本档仍 **0**，11/17 当日公报条目未见该临时最终规则刊登；已在 11/16 第一档 **SHORT**，本档标 **续**。十月 PPI / CPI / NFP、帝国调查、杰斐逊 / 沃什讲稿均为续。

---

## 2. 公司（并集命中）

### 持仓

1. **【持仓】SPCX** · Finnhub 本窗 1 条，为 Yahoo / 24/7 Wall St. 的 Planet Labs 稿误挂（把 SpaceX 上市后的股价对比写进相关代码），**不是** SpaceX 发行人官方稿。`spacex.com/updates` 仍无新的可引用正文。本窗无新申报。Yahoo 约 09:40 ET 报 **$139.82（+1.79%）**，日内高/低约 142.11 / 138.02。SpaceX–Tesla 并购媒体仍无 8-K、无双方官方确认，**续**。→ **genuine 0；价量 alone 不够抬**。
2. **【持仓】INTC** · Finnhub 本窗 0 条；英特尔新闻室本档未见 11/17 新稿（D270 / HPC 观点稿为续）。Yahoo 有转机催化剂、创始人卸任后演变、芯片板块回撤等评论稿，不是官方声明或 8-K。本窗无新申报。Yahoo 约 09:40 ET 报 **$54.26（−2.13%）**，日内高/低约 55.21 / 53.93。→ **诉讼与产品稿续；价量 alone 不够抬**。
3. **【持仓】NOK** · Finnhub 本窗 0 条，本窗无新申报。ASUS 专利许可 / AI Gigafactory Northern 官网稿已在 **11/16 第三档**记入，**续**。盘前档写「无官网新稿核到」，本档补记一篇落在盘前窗、当时未写入正文的官网稿：[《Nokia Fiber on the Go brings broadband to the next billion people and opens new growth markets for operators》](https://www.nokia.com/newsroom/nokia-fiber-on-the-go-brings-broadband-to-the-next-billion-people-and-opens-new-growth-markets-for-operators/)，标注 **17 November 2026 | 09:00 AM Europe/Amsterdam**（约 **03:00 ET**，在本窗起点 08:40 ET 之前）。官方：全球推出 Fiber on the Go，面向发展中市场的光纤宽带方案，结合灵活付费与 AI 自动化；已在南非与 fibertime 先部署，现有超过 **60 万** 条线路在网，下一步重点是非洲、拉美和亚洲。这是产品方案发布，不是 8-K，也不是业绩或指引修订，**补记、不够抬**。Yahoo 约 09:40 ET 报 **$7.73（+0.37%）**，日内高/低约 7.79 / 7.66。
4. **【持仓】IBKR** · Finnhub 本窗 0 条。Interactive Brokers 投资者关系 / 新闻页本档未见 11/17 官方稿。本窗无新 8-K。Yahoo 约 09:40 ET 报 **$78.34（−0.11%）**，日内高/低约 78.69 / 78.00。→ **无新硬事件**。

#### 选股 / 关注命中（摘要）

5. **【选股】NVDA** · 官方新闻稿（盘前档未记，本档补记，页上只标 **November 17, 2026**，未见精确时刻）：董事会新设常设的 National Security and Export Control Oversight Committee，监督国家安全政策、出口管制合规与全球贸易风险管理；现有 National Security Team 与 Global Trade Compliance Team 向该委员会及临时首席执行官 Colette Kress 汇报日常运营。主席为董事 Suzanne Nora Johnson，成员还有 Stephen C. Neal、John O. Dabiri，至少每季度开会，并将聘请外部法律、国家安全与贸易合规专家（[新闻稿](https://nvidianews.nvidia.com/news/nvidia-board-of-directors-establishes-national-security-and-export-control-oversight-committee)）。这是治理安排，不是新的政府规则，也不是财报。官方 8-K 首席执行官更迭已在 11/12 第一档 SHORT；媒体本窗多为今晚财报预热，**财报尚未公布，不预判**。Yahoo 约 09:40 ET 报 **$155.56（−0.37%）**。选股治理稿 **只记不抬持仓**。
6. **【选股】JPM** · 官方 8-K Item 5.02（CFO 交接，Accepted 11/17 **08:00 ET**）已在盘前档记下，**续**。本窗 EDGAR 多为例行 424B2 定价补充。Yahoo 约 09:40 ET 报 **$333.67（−1.37%）**。
7. **【选股】其他价量**：UNH 约 **$392.03（−4.86%）**，本档未见对应的官方稿（Yahoo 一条为 Molina 评论误挂），价量 alone 不够抬、也不升格持仓。LITE 约 +3.86%、GEV 约 +3.28%、NBIS 约 +2.95%，未见持仓级官方硬事件。AMD 约 $507.75 / +0.69%。关注列表本档**暂不可用**；上次成功读取 watch=NOK，见持仓条。

### SEC EDGAR（11/17 约 08:40 ET – 约 09:45 ET）

- **持仓：IBKR / INTC / NOK / SPCX 本窗 0**
- **DUK 424B5** · 11/17 08:43 ET（[index](https://www.sec.gov/Archives/edgar/data/1326160/000110465926128850/0001104659-26-128850-index.htm)），例行招股补充，不抬
- 例行：**JPM 424B2** 23 份（约 09:14–09:38 ET 定价或预定价补充）

### 行情样本（Yahoo chart，约 09:40 ET；期货/VIX/TNX 约 09:25–09:30 ET；相对周一收盘。Finnhub 持仓报价约 09:41 ET：IBKR 78.52、INTC 54.62、NOK 7.76、SPCX 140.44，与 Yahoo 最后一笔略有差异）

| 标的 | 最新 | 涨跌幅 | 日内高/低 |
|------|------|--------|-----------|
| IBKR | 78.34 | −0.11% | 78.69 / 78.00 |
| INTC | 54.26 | −2.13% | 55.21 / 53.93 |
| NOK | 7.73 | +0.37% | 7.79 / 7.66 |
| SPCX | 139.82 | +1.79% | 142.11 / 138.02 |
| ^DJI | 51269.35 | −0.66% | 51386.98 / 51183.68 |
| ^GSPC | 7397.90 | −0.25% | 7411.02 / 7393.82 |
| ^IXIC | 24478.88 | −0.13% | 24528.06 / 24437.82 |
| NVDA | 155.56 | −0.37% | 157.46 / 154.76 |
| AMD | 507.75 | +0.69% | 511.85 / 503.55 |
| UNH | 392.03 | −4.86% | 399.99 / 390.11 |

### 结论与推送

- `material_new_holding_event` = **false**（持仓四只本窗无发行人 8-K / 新的业绩或指引修订；SPCX 为 Planet Labs 误挂；INTC 新闻室无 11/17 新稿；NOK Fiber on the Go 是盘前窗官网产品稿补记，不够抬；IBKR 未见官网；价量单独不够抬。）
- `major_macro` = **false**（G.17 十月工业产出已核官方文本，只记不抬；沃勒讲稿为支付/代币化个人观点，不抬；零售销售 / 进口物价 / Musalem 为盘前已记；BIS IFR 已 SHORT，联邦公报仍未刊登，标续。）
- `should_push_user` = **false**（**SILENT**：无持仓新硬事件，亦无新的重大宏观。）

---

生成：2026-11-17 22:4x HKT · #134 盘中新闻（定时·第一档·部分降级·MacBook与Mac mini均离线·持仓快照·关注暂不可用·Finnhub 67/67·EDGAR 67/67·SILENT·G.17 与沃勒讲稿只记不抬） · 只读
