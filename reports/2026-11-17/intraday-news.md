# 盘中新闻 · 2026-11-17（#134 · 模式：盘中定时 · 部分降级）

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

## 盘中 · 2026-11-17 约 10:37 ET（23:37 HKT Tue Nov 17）· 定时 · 盘中新闻 · 第二档

模式：**盘中新闻 · 定时**（#134 · 部分降级；今日**第二档**盘中；slot=`second ~10:37 ET / 23:37 HKT`；触发 UTC `2026-11-17T15:37:18.803Z`；接第一档终点 ≈ **09:39 ET**；**OBS-038 同日第二档盘中旗标**（第一档已只记不抬的官方 G.17 十月工业产出与沃勒支付讲稿、盘前已只记不抬的零售销售 / 进口物价 / Musalem 讲稿、11/16 第一档已 SHORT 的商务部 BIS 临时最终规则 RIN 0694-AK50、英伟达 13F 与 SPCX/INTC/NOK 持仓媒体复述、NVDA 董事会出口管制监督委员会官网稿、NOK Fiber on the Go 盘前窗补记、SpaceX–Tesla 无 8-K 媒体、INTC 诉讼与 D270/HPC 续，一律标「续」，不把上档正文当本窗新发现）；OBS-036：相对 :34 档约 **+3 分钟**（触发 15:37:18.803Z ≈ 10:37:18 ET / 23:37:18 HKT），属排队延迟，只记**勿改 cron**；本窗条目均重新拉源判定；周二常规交易日；**美东冬令时 EST=UTC−5**）
时间窗（美东）：**2026-11-17 09:39 – 约 10:37 ET**（港时约 22:39 – 23:37 HKT；公开源 / Finnhub / EDGAR 过滤至约 10:50 ET）
行情状态：RTH 已开约 1 小时 7 分钟（触发时）。个股与股指 Yahoo Finance chart 取样约 **10:38 ET**（相对周一收盘；BRK.B 代码 404，其余 77/78 成功）；股指期货与油价约 **10:28 ET**，VIX / 10 年期约 **10:23 ET**；Finnhub 持仓报价约 **10:40 ET** 作交叉核对。相对第一档约 09:40 ET：标普 500 `^GSPC` 由 −0.25% 加深至约 **−0.81%**，纳指 `^IXIC` 由 −0.13% 加深至约 **−0.95%**，道指 `^DJI` 由 −0.66% 加深至约 **−1.00%**。持仓：IBKR 约 **$77.02（−1.80%）**（上档 $78.34 / −0.11%），日内低约 $76.95；INTC 约 **$53.79（−2.99%）**（上档 $54.26 / −2.13%），日内低约 $53.68；NOK 由微涨转为约 **$7.59（−1.30%）**（上档 $7.73 / +0.37%），日内低约 $7.58；SPCX 仍约 **$139.83（+1.80%）**（上档 $139.82 / +1.79%），日内高/低仍约 142.11 / 138.02。NVDA 约 **$152.10（−2.59%）**（上档 $155.56 / −0.37%），日内低约 $152.03。价量单独不够抬。

数据源状态：
- MacBook ❌ **离线**（`6720f21c-8259-4c20-8b58-44e78fdb6418`），Mac mini ❌ **离线**（`072d4fa3-50eb-4a0a-9cbe-791dc8dec7e5`）→ **不要硬连**。持仓股数沿用 **2026-10-10 05:07 HKT** 快照（IBKR 3.5761 / INTC 401 / NOK 11010 / SPCX 1，STK；无期权行）；**快照后若有成交，股数可能不准**。空结果**不能当成已清仓**。
- 选股：64 只，与 GitHub main `restart/engine/config/stock_picks.json` 及上档种子一致（sha256 `dad4b148…`，generated_at 2026-10-04）。宇宙去重 **67**。
- 关注：**关注列表暂不可用**（本档两台机器均离线，无法 HMAC 读取 `/assistant/v1/watchlist`）；上次成功读取 **2026-11-12 21:37 HKT** 盘前档 MacBook HMAC，follow 空、watch=NOK（NOK 已在持仓）。
- Finnhub ✅（盒子已有 `/tmp/finnhub_key.txt`，密钥未写入工作目录/仓库）：company-news **67/67**、fail 0（初拉后 3 只 429 已补拉成功：SO / SPCX / TLN）；calls **90**；本窗公司新闻命中 **1**（JPM 2027 展望评论稿，见下）；持仓窗内 **0**（IBKR / INTC / NOK / SPCX 均为 0；**genuine 发行人官方稿 0**）；general **1**（10:00 ET CNBC 营造商信心稿，与官网 NAHB 打印交叉）。源站公司新闻索引最晚约 **10:13 ET**，general 最晚约 **10:00 ET**；10:00 ET 官方 NAHB 指数主要由官网新闻稿 / 指数页补记，Finnhub general 已收到对应 CNBC 稿。
- SEC EDGAR ✅：Accepted（ET）过滤本窗 **09:39 – 约 10:50 ET**，**67/67 读取成功**，本窗命中 **21**；**持仓四标的新申报 0**。全部为 JPM 例行 424B2 定价或预定价补充（约 09:40–10:32 ET）。
- 公开 RSS ✅：CNBC Top **8** / Economy **1** / Markets **1** / Tech **2**；Fed press_all **0** / Fed Monetary **0**。Yahoo Finance / Google News RSS 作交叉。CNBC 11/17 live updates URL 本档仍 **404**（部分头条链到 11/16 直播页）。
- 官网：NAHB / Wells Fargo 十一月 HMI [新闻稿](https://www.nahb.org/news-and-economics/press-releases/2026/11/builder-sentiment-continues-to-fall-on-affordability-concerns) 与[指数页](https://www.nahb.org/news-and-economics/housing-economics/indices/housing-market-index) 盒子 curl 均为 **200**，已核官方数字（见宏观）。联邦登记册 API RIN **0694-AK50** 本档仍 **0**；11/17 当日公报条目未见该临时最终规则刊登。联储日历 / 新闻稿 RSS 本窗无新的货币政策声明；沃勒今日讲稿仍为第一档已记文本。纽约联储 Nowcast 专页未见新打印。英特尔新闻室（intel.com/newsroom **200**；newsroom.intel.com 与 releases URL **403**）仍为 11/16 D270 / HPC 观点稿，未见 11/17 新稿。诺基亚新闻室首页 **403**，releases 页 **200**，置顶仍为已补记的 Fiber on the Go，未见本窗新官网稿。Interactive Brokers 投资人页 **200**、无 11/17 新稿，新闻页 **403**。英伟达新闻室置顶仍为第一档已记的 11/17 董事会出口管制监督委员会稿，未见听证相关公司声明。`spacex.com/updates` 本档盒子 curl **200**，页体主要为前端壳，未核到可引用的新官方更新正文。商务部新闻页 **403**。WebSearch / WebFetch 作交叉。Exa 本档未用。

股票池：持仓 4 + 选股 64 + 关注 1，去重 **67**（重叠：持仓∩选股 SPCX；关注已在持仓 NOK；本档关注列表暂不可用，池仍按上次成功读取的 watch=NOK 计入）。

### 1. 宏观

1. **十一月 NAHB / Wells Fargo 住房市场指数（10:00 ET 已公布，官方已核，只记不抬）**：全国住宅建筑商协会官方新闻稿[《Builder Sentiment Continues to Fall on Affordability Concerns》](https://www.nahb.org/news-and-economics/press-releases/2026/11/builder-sentiment-continues-to-fall-on-affordability-concerns)（Published Nov 17, 2026；正常发布时点为美东 **10:00**，见[发布日历](https://www.nahb.org/news-and-economics/housing-economics/indices/nahb-wells-fargo-housing-market-index-release-dates)），并与[指数页 Key Findings](https://www.nahb.org/news-and-economics/housing-economics/indices/housing-market-index) 交叉核对。官方：十一月新建单户住宅市场的营造商信心下降 **4** 点至 **25**，为 **2012 年 4 月**以来最低。三项分指数：当前销售条件下降 6 点至 **28**；未来六个月销售预期下降 2 点至 **30**；潜在买家看房量下降 2 点至 **16**（新闻稿写其为 15 年来最低，不含 2020 年疫情之初）。十一月有 **46%** 的营造商降价，为疫情后最高占比；平均降价幅度连续第八个月为 **6%**；**68%** 提供促销激励，亦为疫情后最高，并且是连续第 **20** 个月至少 60% 的营造商使用激励。三个月移动平均的地区指数：东北 34（−4）、中西部 35（−5）、南部 27（−3）、西部 23（−3）。主席 Bill Owens 与首席经济学家 Robert Dietz 的表述指向高抵押利率、能源与材料成本、劳动力短缺与买家观望，不是政府统计主口径，也不是新的政策声明。Finnhub general 与 CNBC 约 10:00 ET 的[同题稿](https://www.cnbc.com/2026/11/17/homebuilder-sentiment-plunges-to-14-year-low-leading-more-builders-to-drop-prices.html) 与官网数字一致。按今早零售销售、进口物价与 G.17 工业产出的口径，**不把这项行业协会情绪调查单独抬成 major_macro**。
2. **已报宏观（续，勿再抬）**：联储 G.17 十月工业产出（09:15 ET）与沃勒支付/代币化讲稿（09:10 ET）已在第一档核过并只记不抬。普查局十月先行零售销售、BLS 进口与出口价格指数、圣路易斯联储主席 Musalem 官网讲稿均为盘前已记、只记不抬。BIS IFR / 联邦公报检索 RIN **0694-AK50** 本档仍 **0**，11/17 当日公报条目未见该临时最终规则刊登；已在 11/16 第一档 **SHORT**，本档标 **续**。十月 PPI / CPI / NFP、帝国调查、杰斐逊 / 沃什讲稿、Nowcast 仍缺，均为续。
3. **Lisa Cook 律师信（第一档窗补记，不抬）**：CNBC [稿](https://www.cnbc.com/2026/11/17/lisa-cook-trump-fed-committee-hearing.html) 标注 Published **08:41 AM EST**（落在第一档 08:40–09:39 ET 窗口起点附近，第一档正文未写入，本档补记）。稿称联储理事 Lisa Cook 的律师 Abbe Lowell 在日期为周一、周二公开的信函中，向白宫法律顾问表示，特朗普设立的调查委员会程序不公，Cook **没有法律义务**出席；信中仍写若实施公正程序，Cook 仍可出席。这是人事/程序媒体转述，白宫简报室本档未见对应官方稿，也不是利率路径或政策声明。→ **补记、不抬**。
4. **期指 / 现货 / 波动 / 利率 / 油价**（Yahoo）：约 10:38 ET，标普 500 `^GSPC` 约 **7356.51（−0.81%）**，纳指 `^IXIC` 约 **24276.90（−0.95%）**，道指 `^DJI` 约 **51093.72（−1.00%）**。期货约 10:28 ET：`ES=F` 约 **7403.25（−0.48%）**，`NQ=F` 约 **27160（−0.46%）**，`YM=F` 约 **51286（−0.74%）**。VIX 约 **22.91（0.00%，10:23 ET）**。WTI `CL=F` 约 **$86.48（+0.89%）**，Brent `BZ=F` 约 **$93.13（+0.75%）**。10 年期美债收益率 `^TNX` 约 **5.141%（+0.39%）**。CNBC 头条写道指下跌、纳指在英伟达盘后财报前走弱，以及资金从科技股流出的评论稿；价量与资金流评论 alone 不够另抬。

### 2. 公司（与股票池求交）

#### 持仓命中

1. **【持仓】SPCX** · Finnhub 本窗 **0** 条。`spacex.com/updates` 仍无新的可引用正文。本窗无新申报。Yahoo 约 10:38 ET 报 **$139.83（+1.80%）**，日内高/低约 142.11 / 138.02。媒体仍在复述英伟达 13F 把 SpaceX 列为 9/30 持仓市值第一（盘前已记，是选股公司的季末快照，不是今日交易），以及 SpaceX–Tesla 并购传闻；仍无 8-K、无双方官方确认，**续**。→ **genuine 0；价量 alone 不够抬**。
2. **【持仓】INTC** · Finnhub 本窗 **0** 条；英特尔新闻室本档未见 11/17 新稿（D270 / HPC 观点稿为续）。本窗无新申报。Yahoo / Google News 多为「为何下跌」评论、13F 减持复述（盘前已记）以及误挂到其他标的的稿件，不是官方声明或 8-K。Yahoo 约 10:38 ET 报 **$53.79（−2.99%）**，日内高/低约 55.21 / 53.68。→ **诉讼与产品稿续；13F 影响只记；价量 alone 不够抬**。
3. **【持仓】NOK** · Finnhub 本窗 **0** 条，本窗无新申报。releases 页未见比 Fiber on the Go 更新的官网稿（该产品稿已在第一档补记，不够抬）。13F「削减诺基亚持仓」媒体为盘前已记，**续**。Yahoo 约 10:38 ET 报 **$7.59（−1.30%）**，日内高/低约 7.79 / 7.58。→ **无新硬事件**。
4. **【持仓】IBKR** · Finnhub 本窗 **0** 条。Interactive Brokers 投资者关系页本档未见 11/17 官方稿。本窗无新 8-K。Yahoo 约 10:38 ET 报 **$77.02（−1.80%）**，日内高/低约 79.01 / 76.95。→ **无新硬事件**。

#### 选股 / 关注命中（摘要）

5. **【选股】NVDA** · 第一档已补记的董事会 National Security and Export Control Oversight Committee 官网稿，**续**。本窗 CNBC 约 **10:10 AM EST** 刊[《Jensen Huang slated to appear before House panels Dec. 1；Nvidia lawyer due to testify Dec. 2》](https://www.cnbc.com/2026/11/17/nvidia-jensen-huang-house-committee.html)：众议院外交、情报与中国特设委员会主席声明，黄仁勋定于 **12 月 1 日**、总法律顾问 Tim Teter 定于 **12 月 2 日**出席相关委员会；英伟达新闻室本档未见对应公司声明。官方 8-K 首席执行官更迭已在 11/12 第一档 SHORT。媒体本窗多为今晚财报预热，**财报尚未公布，不预判**。Yahoo 约 10:38 ET 报 **$152.10（−2.59%）**。选股听证安排与财报预热 **只记不抬持仓**。
6. **【选股】JPM** · Finnhub 本窗 1 条为 Yahoo / Investing.com 的 2027 年展望评论，不是发行人官方稿。本窗 EDGAR 21 份全部为例行 424B2 定价或预定价补充。CFO 交接 8-K 已在盘前记下，**续**。Yahoo 约 10:38 ET 报 **$332.47（−1.70%）**。
7. **【选股】其他价量**：MU 约 **$686.07（−4.58%）**，SNDK 约 **$771.77（−4.61%）**，TSM 约 **$359.67（−3.69%）**，UNH 约 **$397.87（−3.44%）**（上档约 −4.86%，本窗未见对应官方稿）。均为板块价量，不够抬、也不升格持仓。AMD 约 $494.27 / −1.99%。关注列表本档**暂不可用**；上次成功读取 watch=NOK，见持仓条。

### SEC EDGAR（11/17 约 09:39 ET – 约 10:50 ET）

- 读取：**67/67** 成功；miss=0；err=0
- 本窗命中：**21**
- **持仓四标的（IBKR/INTC/NOK/SPCX）新申报：0**
- 非持仓：例行 **JPM 424B2** 21 份（约 09:40–10:32 ET 定价或预定价补充），不抬

### 行情样本（Yahoo chart，约 10:38 ET；期货/油价约 10:28 ET；VIX / TNX 约 10:23 ET；相对周一收盘。Finnhub 持仓报价约 10:40 ET：IBKR 77.21、INTC 53.84、NOK 7.60、SPCX 139.96，与 Yahoo 最后一笔略有差异）

| 标的 | 最新 | 涨跌幅 | 日内高/低 |
|------|------|--------|-----------|
| IBKR | 77.02 | −1.80% | 79.01 / 76.95 |
| INTC | 53.79 | −2.99% | 55.21 / 53.68 |
| NOK | 7.59 | −1.30% | 7.79 / 7.58 |
| SPCX | 139.83 | +1.80% | 142.11 / 138.02 |
| ^DJI | 51093.72 | −1.00% | 51463.53 / 51072.16 |
| ^GSPC | 7356.51 | −0.81% | 7415.37 / 7354.73 |
| ^IXIC | 24276.90 | −0.95% | 24547.66 / 24270.64 |
| NVDA | 152.10 | −2.59% | 157.46 / 152.03 |
| AMD | 494.27 | −1.99% | 511.85 / 493.46 |
| MU | 686.07 | −4.58% | 726.98 / 684.20 |
| UNH | 397.87 | −3.44% | 399.99 / 389.04 |

### 结论与推送

- `material_new_holding_event` = **false**（持仓四只本窗无发行人 8-K / 新的业绩或指引修订；Finnhub 持仓窗内 0；SPCX / INTC / NOK 的 13F 媒体为盘前已记；INTC 新闻室无 11/17 新稿；NOK Fiber on the Go 已在第一档补记；IBKR 未见官网；价量单独不够抬。）
- `major_macro` = **false**（NAHB 十一月 HMI 已核官方文本，属行业协会情绪调查，只记不抬；G.17 / 沃勒 / 零售销售 / 进口物价 / Musalem 为前档已记；BIS IFR 已 SHORT，联邦公报仍未刊登，标续；Lisa Cook 律师信为第一档窗补记，不抬。）
- `should_push_user` = **false**（**SILENT**：无持仓新硬事件，亦无新的重大宏观；不向峰哥短推「无变化」。）

---

生成：2026-11-17 23:4x HKT · #134 盘中新闻（定时·第二档·部分降级·MacBook与Mac mini均离线·持仓快照·关注暂不可用·Finnhub 67/67·EDGAR 67/67·SILENT·NAHB HMI 只记不抬） · 只读

## 盘中 · 2026-11-17 约 11:38 ET（00:38 HKT Wed Nov 18）· 定时 · 盘中新闻 · 第三档

模式：**盘中新闻 · 定时**（#134 · 部分降级；今日**第三档**盘中；slot=`third ~11:38 ET / 00:38 HKT`；触发 UTC `2026-11-17T16:38:38.213Z`；接第二档终点 ≈ **10:37 ET**；**OBS-038 同日第三档盘中旗标**（第二档已只记不抬的官方 NAHB / Wells Fargo 十一月 HMI、第一档已只记不抬的官方 G.17 十月工业产出与沃勒支付讲稿、盘前已只记不抬的零售销售 / 进口物价 / Musalem 讲稿、11/16 第一档已 SHORT 的商务部 BIS 临时最终规则 RIN 0694-AK50、Lisa Cook 律师信第一档窗补记、NVDA 董事会出口管制监督委员会官网稿与黄仁勋 12 月 1 日听证安排、今晚英伟达财报预热（当时尚未公布）、NOK Fiber on the Go 盘前窗补记、SpaceX–Tesla 无 8-K 媒体、SPCX $74B Updates / Starshield / Qualcomm 已 SHORT 标续、INTC 诉讼与 D270/HPC 及 SoftBank prepaid-forward 续，一律标「续」，不把上档正文当本窗新发现）；OBS-036：相对 :34 档约 **+4 分钟**（触发 16:38:38.213Z ≈ 11:38:38 ET / 00:38:38 HKT），属排队延迟，只记**勿改 cron**；本窗条目均重新拉源判定；周二常规交易日；**美东冬令时 EST=UTC−5**）
时间窗（美东）：**2026-11-17 10:37 – 约 11:38 ET**（港时约 23:37 11/17 – 00:38 11/18 HKT；公开源 / Finnhub / EDGAR 过滤至约 11:50 ET）
行情状态：RTH 已开约 2 小时 8 分钟（触发时）。个股与股指 Yahoo Finance chart 取样约 **11:40 ET**（相对周一收盘；BRK.B 代码 404，其余 77/78 成功）；股指期货与油价约 **11:30 ET**，VIX / 10 年期约 **11:25 ET**；Finnhub 持仓报价约 **11:41 ET** 作交叉核对。相对第二档约 10:38 ET：标普 500 `^GSPC` 由 −0.81% 加深至约 **−1.29%**，纳指 `^IXIC` 由 −0.95% 加深至约 **−1.36%**，道指 `^DJI` 由 −1.00% 加深至约 **−1.59%**（约 **50787.66**，相对周一收 51608.17 约 −820 点；Yahoo 日内低约 50685.51）。VIX 由 22.91（持平）升至约 **25.60（+11.74%）**。持仓：IBKR 约 **$76.20（−2.84%）**（上档 $77.02 / −1.80%），日内低约 $75.63；INTC 约 **$53.81（−2.94%）**（上档 $53.79 / −2.99%），日内低下探约 $52.42 后略回；NOK 约 **$7.535（−2.02%）**（上档 $7.59 / −1.30%），日内低约 $7.475；SPCX 约 **$140.43（+2.23%）**（上档 $139.83 / +1.80%），日内高/低约 142.11 / 137.39。NVDA 约 **$153.65（−1.59%）**（上档 $152.10 / −2.59%），自日内低约 $150.36 有所回升。价量单独不够抬。

数据源状态：
- MacBook ❌ **离线**（`6720f21c-8259-4c20-8b58-44e78fdb6418`），Mac mini ❌ **离线**（`072d4fa3-50eb-4a0a-9cbe-791dc8dec7e5`）→ **不要硬连**。持仓股数沿用 **2026-10-10 05:07 HKT** 快照（IBKR 3.5761 / INTC 401 / NOK 11010 / SPCX 1，STK；无期权行）；**快照后若有成交，股数可能不准**。空结果**不能当成已清仓**。
- 选股：64 只，与 GitHub main `restart/engine/config/stock_picks.json` 及上档种子一致（sha256 `dad4b148…`，generated_at 2026-10-04）。宇宙去重 **67**。
- 关注：**关注列表暂不可用**（本档两台机器均离线，无法 HMAC 读取 `/assistant/v1/watchlist`）；上次成功读取 **2026-11-12 21:37 HKT** 盘前档 MacBook HMAC，follow 空、watch=NOK（NOK 已在持仓）。
- Finnhub ✅（盒子已有 `/tmp/finnhub_key.txt`，密钥未写入工作目录/仓库）：company-news **67/67**、fail 0（初拉后 7 只 429 已补拉成功：VST / WAL / WMT / WPM / XEL / XOM / ZION）；calls **102**；本窗公司新闻命中 **34**；持仓窗内 **4**（SPCX 3 / INTC 1 / NOK 0 / IBKR 0；**genuine 发行人官方稿 0**，见持仓条）；general **1**（11:00 ET CNBC Kalshi / CFTC 稿，非股票池、亦非政策利率路径）。源站公司新闻索引最晚约 **11:03 ET**，general 最晚约 **11:00 ET**；本档 11:30 ET 前后的黄仁勋声明与 CNBC 直播「NSA 网络中断」报道 **尚未进入** Finnhub 索引，改由 CNBC 原文 / 直播页补记。
- SEC EDGAR ✅：Accepted（ET）过滤本窗 **10:37 – 约 11:50 ET**，**67/67 读取成功**，本窗命中 **7**；**持仓四标的新申报 0**。非持仓见下（JPM 例行 424B2、TLN Form 144、BRK.B 424B5）。
- 公开 RSS ✅：CNBC Top **8** / Economy **0** / Markets **0** / Tech **2**；Fed press_all **0** / Fed Monetary **0**。Yahoo Finance 作交叉。CNBC 11/17 live updates URL 本档仍 **404**；11/16 直播页本档 **200**，标题已更新为今日跌势，用作交叉。
- 官网：联邦登记册 API RIN **0694-AK50** 本档仍 **0**；11/17 当日公报条目未见该临时最终规则刊登，11/18 预刊检索亦为 **0**。联储日历 / 新闻稿 RSS 本窗无新的货币政策声明；沃勒今日讲稿仍为第一档已记文本（本档 `waller20261117a.htm` **200**）。本窗探测的 11/17 Powell / Warsh / Williams / Jefferson / Barr / Cook / Bowman / Musalem / Collins 讲稿页与 `monetary20261117a` 均为 **404**。纽约联储 Nowcast 专页未见新打印。英特尔新闻室（intel.com/newsroom **200**；newsroom.intel.com 与 releases URL **403**；intc.com 新闻稿页 **200**）仍无 11/17 新公司稿。诺基亚新闻室与 releases 页均为 **200**，置顶仍为已补记的 Fiber on the Go，未见本窗新官网稿。Interactive Brokers 投资人页与新闻页均为 **200**，无 11/17 新稿。英伟达新闻室置顶仍为第一档已记的董事会出口管制监督委员会稿，**未见**本窗黄仁勋个人书面声明的公司新闻稿。`spacex.com/updates` 本档盒子 curl **200**，页体主要为前端壳，未核到可引用的新官方更新正文。美国防部合同页（war.gov/News/Contracts）本档未见可引用的、与「约 9.85 亿美元发射合同」对应的当日官方合同公报。商务部新闻页 **403**。白宫简报室未见对应 NSA 中断或 Cook 听证会的官方稿。WebSearch 未另开。Exa 本档未用。

股票池：持仓 4 + 选股 64 + 关注 1，去重 **67**（重叠：持仓∩选股 SPCX；关注已在持仓 NOK；本档关注列表暂不可用，池仍按上次成功读取的 watch=NOK 计入）。

### 1. 宏观

1. **已报宏观（续，勿再抬）**：联储 G.17 十月工业产出（09:15 ET）与沃勒支付/代币化讲稿（09:10 ET）已在第一档核过并只记不抬。十一月 NAHB / Wells Fargo HMI（10:00 ET）已在第二档核过并只记不抬。普查局十月先行零售销售、BLS 进口与出口价格指数、圣路易斯联储主席 Musalem 官网讲稿均为盘前已记、只记不抬。BIS IFR / 联邦公报检索 RIN **0694-AK50** 本档仍 **0**，11/17 当日及 11/18 预刊均未见该临时最终规则刊登；已在 11/16 第一档 **SHORT**，本档标 **续**。十月 PPI / CPI / NFP、帝国调查、杰斐逊 / 沃什讲稿、Nowcast 仍缺，均为续。
2. **Lisa Cook 律师信跟进（续，不抬）**：CNBC [同一篇](https://www.cnbc.com/2026/11/17/lisa-cook-trump-fed-committee-hearing.html) 首发 Published **08:41 AM EST**（已在第二档作为第一档窗补记），本窗 RSS 约 **11:03 ET** 再出现，是文章更新（meta updated **11:03:38 ET**）。更新后表述为：律师 Abbe Lowell 给出「目前最明确的信号」，Cook **不会**出席白宫调查委员会听证会；信中仍写若实施公正程序，Cook 仍可出席。白宫简报室本档仍未见对应官方稿，也不是利率路径或政策声明。→ **续、不抬**。
3. **媒体报道的 NSA 机密网络中断（只记，不抬）**：CNBC [11/16 直播页今日更新](https://www.cnbc.com/2026/11/16/stock-market-today-live-updates.html)（Updated **11:41 AM EST**；本档 RSS 约 11:36 ET 收录）写道指下跌，并称交易员在关注 CNN 关于 NSA 网络中断的报道。直播正文写：CNN 援引六名知情人士称，NSA 使用的一套机密网络出现中断；消息源称**没有证据表明这是网络攻击**。CNBC 写该报道见诸后主要股指一度触及当日低点，交易员称这加重了对美国技术基础设施的担忧，但也写跌幅随后有所收窄；并把它与周末 FAA 停飞、上周微软 Outlook 故障及近期银行 App 故障并列。白宫简报室与本档官方源**未见**对应美方官方确认稿。这是未经本档官方核验的媒体转述，不是政策声明或政府统计主口径。→ **只记为盘面背景，不抬 major_macro**。
4. **美国失去麻疹消除认证（只记，不抬）**：CNBC [稿](https://www.cnbc.com/2026/11/17/us-measles-elimination-status.html) 标注 Published **11:09 AM EST**（updated 11:31 ET）。稿称泛美卫生组织（PAHO / 世卫组织区域机构）主任在专家组审议后，认定美国出现连续 12 个月的麻疹传播，正式失去麻疹消除地位。这是公共卫生认定，不是利率路径、通胀或金融监管声明。→ **只记、不抬**。
5. **特朗普亚洲行程媒体问答（只记，不抬）**：CNBC [稿](https://www.cnbc.com/2026/11/17/trump-iran-asia-trip-china.html) 约 **11:39 ET** 见 RSS。稿称总统已抵马尼拉；被问及 CNN 有关伊朗可能袭击华盛顿的报道时称，若遭袭击，伊朗将「付出前所未有的代价」，并称伊朗战争「非常接近完成」；CNBC 写其**尚未独立核实** CNN 那则情报报道。另被问及《金融时报》有关德意志银行误泄其税表的报道，称「我交了很多税」。被问及英伟达当日宣布的国家安全与出口管制监督委员会时称「这是一家伟大的公司。这是个好主意。」伊朗/霍尔木兹相关表态此前各档已记，**续**；新问答不是官方政策文本。→ **只记、不抬**。
6. **期指 / 现货 / 波动 / 利率 / 油价**（Yahoo）：约 11:40 ET，标普 500 `^GSPC` 约 **7321.24（−1.29%）**，纳指 `^IXIC` 约 **24176.13（−1.36%）**，道指 `^DJI` 约 **50787.66（−1.59%）**。期货约 11:30 ET：`ES=F` 约 **7348.25（−1.22%）**，`NQ=F` 约 **26921.75（−1.33%）**，`YM=F` 约 **50877（−1.53%）**。VIX 约 **25.60（+11.74%，11:25 ET）**。WTI `CL=F` 约 **$86.49（+0.90%）**，Brent `BZ=F` 约 **$93.18（+0.80%）**。10 年期美债收益率 `^TNX` 约 **5.107%（−0.27%）**。CNBC 直播把跌势与芯片股抛售、英伟达盘后财报前的谨慎，以及上述 NSA 媒体报道并列；价量与未获官方确认的中断报道 alone 不够另抬。

### 2. 公司（与股票池求交）

#### 持仓命中

1. **【持仓】SPCX** · Finnhub 本窗 **3** 条，均为 Yahoo 媒体，**不是** SpaceX 发行人官方稿，也不是本窗新 8-K。两条（约 10:52 / 11:03 ET）标题写 SpaceX、ULA、Blue Origin 获得合计近 **9.85 亿美元**发射合同增量，并夹带 Cathie Wood / David Tepper 调仓评论；本档检索美国防部合同页与 `spacex.com/updates`，**未见**可引用的对应官方合同公报或官网更新正文，金额与 SpaceX 分得份额未能在官方源核对，→ **媒体稿只记，不够抬**。第三条（约 10:46 ET，CRE Daily）复述已 SHORT 的 **$74B** 数据中心校园（亚利桑那约 $50B、Starbase 附近约 $24B）与两州选举后的监管/审批政治，→ **$74B Updates 续，不够抬**。SpaceX–Tesla 并购媒体仍无 8-K、无双方官方确认，**续**。Yahoo 约 11:40 ET 报 **$140.43（+2.23%）**，日内高/低约 142.11 / 137.39。→ **genuine 0；价量 alone 不够抬**。
2. **【持仓】INTC** · Finnhub 本窗 **1** 条：Yahoo 约 10:52 ET《SoftBank Had 64% of Its U.S. Stock Portfolio in Intel. It Has Since Halved》，是对 SoftBank 持股/prepaid-forward 的媒体复述，已在 **11/10 briefing** 及后续各档标续（约 $7.4B prepaid-forward），**不是**英特尔发行人新 8-K 或官网声明。英特尔新闻室本档仍无 11/17 新稿（D270 / HPC 为续）。本窗无新申报。Yahoo 约 11:40 ET 报 **$53.81（−2.94%）**，日内高/低约 55.21 / 52.42。→ **SoftBank 持股叙事续；诉讼与产品稿续；价量 alone 不够抬**。
3. **【持仓】NOK** · Finnhub 本窗 **0** 条，本窗无新申报。新闻室 / releases 页未见比 Fiber on the Go 更新的官网稿（该产品稿已在第一档补记，不够抬）。Yahoo 约 11:40 ET 报 **$7.535（−2.02%）**，日内高/低约 7.79 / 7.475。→ **无新硬事件**。
4. **【持仓】IBKR** · Finnhub 本窗 **0** 条。Interactive Brokers 投资者关系页本档未见 11/17 官方稿。本窗无新 8-K。Yahoo 约 11:40 ET 报 **$76.20（−2.84%）**，日内高/低约 79.01 / 75.63。→ **无新硬事件**。

#### 选股 / 关注命中（摘要）

5. **【选股】NVDA** · 第一档已记的董事会出口管制监督委员会官网稿、第二档已记的黄仁勋 **12 月 1 日**众议院听证安排，**续**。本窗新事实：CNBC [《Former Nvidia CEO Jensen Huang says he's open to returning in first statement since resignation》](https://www.cnbc.com/2026/11/17/nvidia-jensen-huang-statement.html)，Published **10:58 AM EST**、Updated **11:30 AM EST**。稿称这是黄仁勋上周辞任后的首份公开书面声明，由 CNBC 的 David Faber 获得。声明中他写「我给董事会制造了问题，我对此深感遗憾」，并「完全承担自己的错误」，承诺配合董事会独立调查；同时写「如果董事会认为我的回归符合股东、员工、公司和美国的最佳利益，我将荣幸响应这些呼吁，重新担任 CEO」。CNBC 并重申：周一已报道董事会**不考虑**请他回到 CEO 职位；公司已聘请 Wachtell Lipton 调查其行为是否损害国家安全或公司机密；财报电话会定于下午 **5:00 ET**，由财务长、现任临时 CEO Colette Kress 主持。英伟达新闻室本档**未见**转载或另发这份个人声明。官方 8-K 首席执行官更迭已在 11/12 第一档 **SHORT**。**财报尚未公布，不预判。** Yahoo 约 11:40 ET 报 **$153.65（−1.59%）**，相对上档 $152.10 / −2.59% 有所回升，日内低约 $150.36。选股个人声明与价量 **只记不抬持仓**。
6. **【选股】JPM** · Finnhub 本窗公司新闻无新的发行人官方稿。本窗 EDGAR 5 份全部为例行 424B2 定价或预定价补充（约 10:41–11:26 ET）。CFO 交接 8-K 已在盘前记下，**续**。Yahoo 约 11:40 ET 报 **$330.01（−2.43%）**。
7. **【选股】其他价量**：MU 约 **$688.33（−4.27%）**，SNDK 约 **$771.26（−4.68%）**，TSM 约 **$357.59（−4.25%）**，MSFT 约 **$499.31（−3.61%）**，UNH 约 **$397.75（−3.46%）**，AMD 约 **$490.72（−2.69%）**。均为板块价量，不够抬、也不升格持仓。关注列表本档**暂不可用**；上次成功读取 watch=NOK，见持仓条。

### SEC EDGAR（11/17 约 10:37 ET – 约 11:50 ET）

- 读取：**67/67** 成功；miss=0；err=0
- 本窗命中：**7**
- **持仓四标的（IBKR/INTC/NOK/SPCX）新申报：0**
- 非持仓：例行 **JPM 424B2** 5 份（约 10:41–11:26 ET 定价或预定价补充）；**TLN Form 144** 一份（10:57 ET）；**BRK.B 424B5** 一份（11:32 ET）。均不抬。

### 行情样本（Yahoo chart，约 11:40 ET；期货/油价约 11:30 ET；VIX / TNX 约 11:25 ET；相对周一收盘。Finnhub 持仓报价约 11:41 ET：IBKR 76.27、INTC 53.88、NOK 7.56、SPCX 140.54，与 Yahoo 最后一笔略有差异）

| 标的 | 最新 | 涨跌幅 | 日内高/低 |
|------|------|--------|-----------|
| IBKR | 76.20 | −2.84% | 79.01 / 75.63 |
| INTC | 53.81 | −2.94% | 55.21 / 52.42 |
| NOK | 7.535 | −2.02% | 7.79 / 7.475 |
| SPCX | 140.43 | +2.23% | 142.11 / 137.39 |
| ^DJI | 50787.66 | −1.59% | 51463.53 / 50685.51 |
| ^GSPC | 7321.24 | −1.29% | 7415.37 / 7288.34 |
| ^IXIC | 24176.13 | −1.36% | 24547.66 / 23989.09 |
| NVDA | 153.65 | −1.59% | 157.46 / 150.36 |
| AMD | 490.72 | −2.69% | 511.85 / 480.50 |
| MU | 688.33 | −4.27% | 726.98 / 666.88 |
| MSFT | 499.31 | −3.61% | 515.64 / 498.01 |
| UNH | 397.75 | −3.46% | 399.99 / 389.04 |

### 结论与推送

- `material_new_holding_event` = **false**（持仓四只本窗无发行人 8-K / 新的业绩或指引修订；Finnhub 持仓窗内 4 条均为 Yahoo 媒体，genuine 0；SPCX 约 $9.85 亿发射合同媒体稿未见官方合同公报，数据中心稿为 $74B 续；INTC SoftBank 持股叙事为既有续；NOK Fiber on the Go 已在第一档补记；IBKR 未见官网；价量单独不够抬。）
- `major_macro` = **false**（本窗无新的官方宏观打印或货币政策声明；G.17 / 沃勒 / NAHB / 零售销售 / 进口物价 / Musalem 为前档已记；BIS IFR 已 SHORT，联邦公报仍未刊登，标续；Lisa Cook 为既有律师信更新，不抬；CNN/CNBC 关于 NSA 网络中断的报道未经本档官方确认，不抬；麻疹消除认证与亚洲行程问答不是利率/监管主口径，不抬。）
- `should_push_user` = **false**（**SILENT**：无持仓新硬事件，亦无新的重大宏观；不向峰哥短推「无变化」。）

---

生成：2026-11-18 00:4x HKT · #134 盘中新闻（定时·第三档·部分降级·MacBook与Mac mini均离线·持仓快照·关注暂不可用·Finnhub 67/67·EDGAR 67/67·SILENT·黄仁勋声明与 NSA 媒体报道只记不抬） · 只读
