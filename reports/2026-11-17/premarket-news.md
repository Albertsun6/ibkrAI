# 盘前新闻 · 2026-11-17（#134 · 模式：盘前定时 · 部分降级）

数据时间（美东）：**2026-11-16 约 16:20 ET – 2026-11-17 约 08:4x ET**（港时 11/17 约 05:20 – **约 21:3x HKT**；SUG-021 美东 **08:35** 档，本档触发 **2026-11-17T13:39:02.642Z ≈ 08:39:02 ET / 21:39:02 HKT**，较 08:35 目标约 **晚 4 分钟**；与 OBS-036 同类，**仍是盘前档，勿改 cron**；**周二盘前**，距 09:30 ET 开盘约 51 分钟；**美东冬令时 EST=UTC−5**。上档区间已覆盖 11/16 **约 14:43–16:20 ET** 及周一收盘，那段已报项本档标「续」，勿再抬。本窗含周一盘后至周二 08:30 官方数据与沃什之后的官网讲稿。）
行情状态：本报告**主体不取价**（文中价位、涨跌幅均为所引媒体报道或 Yahoo Finance 公开页/期货口径，**非** Gateway 持仓估值）。个股 Yahoo chart 的 `regularMarketPrice` 仍是**周一 RTH 收盘锚点**（`preMarketPrice` 字段本档仍为空）；盘前价改用 1 分钟 K（`includePrePost`）约 **08:08–08:41 ET** 最后一笔，相对周一收盘计算涨跌。股指期货与油价取样约 **08:31 ET**，VIX / 10 年期约 **08:26 ET**。
上次运行：`intraday_range` = 2026-11-17 05:00 HKT 收盘后区间（ok_degraded，基于 11/16 周一收盘、供 11/17 周二，**SILENT**，**本窗起点**）；`intraday_news` = 11/16 第六档 ~14:43 ET（SILENT）；`premarket_news` = 2026-11-16T13:31:27Z（11/16 盘前，**SILENT**）；11/16 盘中第一档 **SHORT**（商务部 BIS 临时最终规则 RIN 0694-AK50）

数据源状态：
- MacBook ❌ **离线**（`6720f21c-…`，约 21:39 HKT `ListMachines`）→ **不要硬连**。Mac mini ❌ **离线**（`072d4fa3-…`）→ **不要硬连**。持仓股数沿用 **2026-10-10 05:07 HKT** 快照（IBKR 3.5761 / INTC 401 / NOK 11010 / SPCX 1，STK；无期权行）；**不能当成已清仓**；**快照后若有成交，股数可能不准**。
- 关注列表 ❌ **暂不可用**（两机离线，无法 HMAC 读取 `/assistant/v1/watchlist`）；上次成功读取 **2026-11-12 21:37 HKT** 盘前档（MacBook HMAC；面板 follow 空，watch=NOK，NOK 已在持仓）。
- 选股：64 只，与 GitHub main `restart/engine/config/stock_picks.json` 及上档区间种子一致（sha256 `dad4b148…`，generated_at 2026-10-04）。宇宙去重 **67**。
- Finnhub ✅（盒子已有 `/tmp/finnhub_key.txt`，密钥未写入工作目录/仓库）：company-news **67/67**、fail 0（初拉后 7 只 429 已补拉成功：VST / WAL / WMT / WPM / XEL / XOM / ZION）；calls **102**；本窗命中 **530**；持仓窗内 **59**（SPCX 42 / INTC 15 / NOK 2 / IBKR 0；**genuine 发行人官方稿 0**，多为 13F 媒体复述或板块误挂）；general **25**。源站公司新闻索引最晚约 **07:00 ET**，general 最晚约 **08:15 ET**，本档 08:30 官方零售销售与进口价格指数、以及圣路易斯联储沃什之后的官网讲稿 **尚未进入** Finnhub 索引，改由普查局 PDF / BLS 官网（WebFetch；盒子 curl 403）/ 圣路易斯联储官网 PDF 补记。
- SEC EDGAR ✅ **67/67**（UA「ibkrAI research albert@example.com」；受理时间转 EST）：本窗命中 **45**，持仓新申报 **1**（SPCX **SCHEDULE 13G/A**，投资人申报，见下）；选股侧非例行见下，含英伟达 **13F-HR**（报告期 2026-09-30，Accepted 11/16 16:41 ET）。
- 补充：CNBC / Fed RSS（Fed press_all / press_monetary 本窗无新货币政策声明）、Yahoo Finance chart / 期货公开价（BRK.B Yahoo 代码 404，其余 77/78 成功）、Yahoo/Google News RSS、普查局 Advance MARTS 官方 PDF（盒子 curl 200，[CB26-181](https://www.census.gov/retail/marts/www/marts_current.pdf) / [销售页](https://www.census.gov/retail/sales.html)）、BLS 进口与出口价格指数官网（[USDL-26-1711](https://www.bls.gov/news.release/ximpim.nr0.htm)，盒子 curl 403，WebFetch 成功）、圣路易斯联储 Musalem 官网讲稿 PDF（盒子 curl 200）、Federal Register 0694-AK50 API（本档仍 **0**）、WebSearch / WebFetch。Exa 本档未用。`spacex.com/updates` 本档盒子 curl 为 **200**，但页体主要为前端壳，未核到可引用的新官方更新正文。CNBC 11/17 live updates URL **404**。

股票池：持仓 4 + 选股 64 + 关注 1，去重 **67**（重叠：持仓∩选股 SPCX；关注已在持仓 NOK；本档关注列表暂不可用，池仍按上次成功读取的 watch=NOK 计入）。

---

## 1. 宏观

1. **十月先行零售销售（08:30 ET 已公布，官方已核，只记不抬）**：美国普查局 Advance Monthly Sales for Retail and Food Services（[CB26-181](https://www.census.gov/retail/marts/www/marts_current.pdf)，FOR RELEASE AT 8:30 AM EST, TUESDAY, NOVEMBER 17, 2026）。经季节、假日与交易日调整、**未**调物价：十月零售与餐饮合计 **$748.2 billion**，较上月 **+0.2%（±0.4%）\***，较 2025 年 10 月 **+6.8%（±0.5%）**；2026 年 8–10 月合计较上年同期 **+6.4%（±0.5%）**。八月至九月环比**未修订**，仍为 **+0.8%（±0.2%）**。官方脚注：头条环比的 90% 置信区间**包含零**，「没有足够统计证据认定实际变化不同于零」。官方表 2 分项（同口径）：**不含机动车及配件 +0.6%** 环比 / **+8.1%** 同比；不含加油站 +0.1% / +4.9%；不含机动车及配件和加油站 +0.5% / +5.9%。机动车及配件经销商环比 **−1.6%**；加油站环比 **+1.5%**、同比 **+30.3%**。下次先行报告：2026 年 12 月 16 日 8:30 a.m. EST。工业产出（G.17）官方时间是 **09:15 ET**，本档不预判。——这是全国硬数据，但头条环比在官方置信区间内与零无法区分，且不是 CPI / PPI / NFP 口径；**不把零售销售单独抬成 major_macro**。不以第三方「共识」替代官网。
2. **十月进口与出口价格指数（08:30 ET 已公布，官方已核，只记不抬）**：劳工统计局 [USDL-26-1711](https://www.bls.gov/news.release/ximpim.nr0.htm)（embargoed until 8:30 a.m. ET Tuesday, November 17, 2026）。官方：十月美国**进口价格上涨 1.1%**，接在九月 +1.1% 之后；非燃料进口带动本月升幅。**出口价格上涨 1.1%**，前月为 **+2.4%**（已修订）。燃料进口 +3.6%（石油及石油产品 +3.7%，进口天然气 +5.1%）；非燃料进口 +0.8%。制成品中，**进口资本货物价格 +1.5%**，官方写明是该指数自 **1988 年 12 月按月发布以来最大升幅**，由计算机/外设/半导体、电气设备及工业与服务机械带动；进口汽车及零部件 +0.4%，不含汽车的消费品 +0.5%。因 2025 年 10 月拨款空窗未采集，部分序列**无法发布** 2026 年 10 月的十二个月涨跌。下次：2026 年 12 月 17 日 8:30 a.m. ET。——进口物价是官方通胀输入，但低于已短推的 CPI / PPI 主口径；资本货物分项的「1988 年以来最大」只记，**不单独抬成 major_macro**。
3. **圣路易斯联储主席 Musalem 官网讲稿（11/17，已核原文，只记不抬）**：Alberto G. Musalem《Remarks on the U.S. Economy and Monetary Policy》，阿根廷央行 2026 Money and Banking Conference，Buenos Aires，**Nov. 17, 2026**，稿面标明 **The text is as prepared for delivery**，并写明是**个人观点，不一定代表 FOMC 同事**（[官方 PDF](https://www.stlouisfed.org/-/media/project/frbstl/stlouisfed/musalem/2026/musalem-central-bank-of-argentina-remarks-17-nov-2026.pdf)）。官方要点：他认为未来 18 个月更可能的情形是，若不进一步收回货币宽松，通胀会明显持续高于 2%；因此「further removal of monetary policy accommodation will be necessary soon」，「The economy will likely require **several interest rate increases before the spring of 2027** to achieve price stability in a timely manner。」在该情形下，他预期到 2027 年春季前实际政策利率要稳在 **2%–2.5%**；他估计**当前实际政策利率处于 1%–1.5% 区间的下沿**。他同意主席沃什把近期加息称作「removing a dose of accommodation」，并写「current policy is not yet restraining inflation」。劳工市场：十月失业率 **4.1%**，他认为接近充分就业。通胀：九月 PCE 商品有上行动能、服务仍高于 3%；他还写，按 CPI / PPI 推算，十月 headline / core PCE **可能为 3.8% 与 3.2%**（这是他的推算，不是已公布的官方 PCE）。媒体「再加四次」或点名 12/1/3/4 月，**不是官网原文**，本档只用「several … before the spring of 2027」。——这是一位地区主席的个人路径判断，不是 FOMC 声明；按杰斐逊 / 沃什讲稿口径，**不抬 major_macro**。
4. **期指 / 波动 / 利率 / 油价**（Yahoo，约 08:26–08:31 ET）：标普 500 期货 `ES=F` 约 **7430.25（−0.12%）**，纳指 100 期货 `NQ=F` 约 **27358.75（+0.27%）**，道指期货 `YM=F` 约 **51278（−0.76%）**；VIX 约 **22.97（+0.26%，08:26 ET）**。WTI `CL=F` 约 **$86.95（+1.43%）**，Brent `BZ=F` 约 **$93.73（+1.40%）**。10 年期美债收益率 `^TNX` 约 **5.123%（+0.04%）**。价量 alone 不够另抬。周一现货收盘已在区间档记下：标普 500 `^GSPC` **7416.59（−1.92%）**，纳指 `^IXIC` **24509.76（−2.49%）**，道指 `^DJI` **51608.17（−1.41%）**，VIX 日线收 **23.64**。
5. **BIS IFR / 联邦公报（续）**：Federal Register API 检索 RIN **0694-AK50** 本档仍 **0**；11/17 当日公报条目未见该临时最终规则刊登。已在 11/16 第一档 **SHORT**，本档标 **续**，勿再抬。十月 PPI / CPI / NFP、帝国调查、杰斐逊讲稿均为续。

---

## 2. 公司（并集命中）

### 持仓

1. **【持仓】SPCX** · 本窗 Finnhub 42 条，genuine 发行人官方稿 **0**。硬事实是选股 **NVDA 13F-HR**（见下）把 SpaceX Class A 列为 9/30 持仓市值第一；媒体「Starship 接住」与 12/8 解禁、并购赔率为**续**。本窗持仓 EDGAR：**SCHEDULE 13G/A**，Accepted **11/16 16:31 ET**，报告人 **Antonio J. Gracias** / Valor 等实体，事件日 **09/30/2026**，Class A **457,614,684** 股、约 **5.5%**（分母援引发行人 10-Q：截至 2026-10-15 流通 Class A 8,246,541,218 股）；是投资人修正，不是发行人 8-K。Yahoo 1 分钟最后一笔约 **$138.09（相对周一收 $137.36 约 +0.53%，08:41 ET）**。spacex.com/updates 本档未核到可引用新官方正文。SpaceX–Tesla 仍无双方 8-K / 官方确认。→ **13G/A 与 13F 只记；续，不够抬**。
2. **【持仓】INTC** · 窗内 15 条，主体是英伟达 13F 后的媒体复述（「Intel 盘前下跌 / Nvidia 减持、SpaceX 升至第一大持仓」）及板块误挂，**无公司 8-K、无官网新声明**核到。Yahoo 1 分钟最后一笔约 **$54.65（相对周一收 $55.442 约 −1.43%，08:41 ET）**。诉讼与 D270 产品稿为续。→ **13F 影响只记；不够抬**。
3. **【持仓】NOK** · Finnhub 2 条，均为「Nvidia 削减诺基亚持仓」的媒体稿（related 分别挂 NOK / 亦误挂到 INTC、SPCX）。本窗无新的 NOK 申报、无官网新稿核到。Yahoo 1 分钟最后一笔约 **$7.76（相对周一收 $7.69 约 +0.91%，08:41 ET）**。ASUS / Gigafactory 为续。→ **13F 媒体只记；不够抬**。
4. **【持仓】IBKR** · 窗内 **0** 条。本窗无新 8-K。Yahoo 1 分钟最后一笔约 **$78.80（相对周一收 $78.43 约 +0.47%，08:08 ET**，最后一笔早于其余三只）。→ **不够抬**。

### 选股 / 关注命中（摘要）

5. **【选股】NVDA · 官方 13F-HR（新记，不升格）**：Accepted **11/16 16:41 ET**，报告期 **2026-09-30**，13F HOLDINGS REPORT，8 条、申报总市值约 **$48.331 billion**（[0001045810-26-000084](https://www.sec.gov/Archives/edgar/data/1045810/000104581026000084/0001045810-26-000084-index.htm)）。信息表官方数字（价值按申报原值、美元；股数为股）：**SPACE EXPLORATION TECHN CORP Class A 130,472,925 股，价值 $19,683,145,466**（八条里市值最高）；**INTEL CORP 161,082,488 股，价值 $19,366,947,532**；**NOKIA CORP sponsored ADR 72,859,751 股，价值 $738,797,875**；其余为 CoreWeave、Coherent、Synopsys、Nebius、Generate Biomedicines。这是季末快照，有最多约 45 天滞后，**不是今天的交易**。媒体「削减诺基亚一半以上」需要对照上一季 13F，本档未独立拉取上一份 13F，**不以媒体对照当作已核事实**。英伟达官方 8-K CEO 更迭已在 11/12 第一档 SHORT，本窗多为财报预热与「董事会不考虑黄仁勋回归」跟进；财报尚未公布，不预判。Yahoo 1 分钟最后一笔约 **$157.34（相对周一收 $156.14 约 +0.77%，08:41 ET）**。
6. **【选股】JPM · 官方 8-K Item 5.02（新记，不抬）**：Accepted **11/17 08:00 ET**，新闻稿同日：Bregje de Best（现任 CIB CFO）将在 **2027 年一季报披露之后**接任公司 CFO 并进入 Operating Committee；现任 Jeremy Barnum 届时改任 Vice Chairman，并同意留任至 2028 年初协助过渡；一季报与 2 月 Investor Day 仍由 Barnum 主持。选股管理层交接，不抬持仓。
7. **【选股】其他 EDGAR**：TSLA **DEFA14A**（11/16 17:15 ET）为 2026 年股东年会补充征求材料（11/14 致股东函与 VoteTesla 网站更新），**不是** SpaceX 并购 8-K。SIG **8-K 5.02/9.01**（07:01 ET）任命 Five Below CEO Winnie Park 为董事（11/16 生效）。FNV **6-K**（06:15 ET）转述巴拿马总统将与 First Quantum 就 Cobre Panamá 启动正式讨论。DUK **8-K 8.01/9.01**（06:01 ET）为 Duke Energy Carolinas 北卡费率案更新。NEE / D **425**（11/16 21:52 ET）为 NextEra 就 Dominion 交易的社交媒体与访谈誊本，属已进行中的并购沟通。BRK.B 多份 13G/13G/A 为投资人申报。例行：大量 JPM 424B2、以及 Form 4 / 144 等。均不抬持仓。
8. **【选股】价量摘要**（Yahoo 约 08:40–08:41 ET，相对周一收）：AMD 约 $511.87 / +1.51%；MU 约 $727.84 / +1.23%；TSM 约 $371.86 / −0.43%；AMAT 约 $354.33 / +1.16%；TSLA 约 $380.70 / +0.25%；META 约 $620.35 / −0.97%；MSFT 约 $514.65 / −0.64%。新闻多为上一日抛售复述、Anthropic IPO 预热与英伟达财报预览，无持仓级官方硬事件。关注列表本档**暂不可用**；上次成功读取 watch=NOK，见持仓条。

### SEC EDGAR（11/16 16:20 ET – 11/17 约 08:50 ET，67/67 读取成功，命中 45；时间取 submissions acceptance→EST）
- **持仓：SPCX SCHEDULE 13G/A** · 11/16 16:31 ET（Antonio J. Gracias / Valor 等，事件日 9/30；不是发行人 8-K）
- **持仓：IBKR / INTC / NOK 本窗 0**
- **NVDA 13F-HR** · 11/16 16:41 ET（报告期 9/30；SpaceX / Intel / Nokia 持仓见上）
- **JPM 8-K** 5.02 · 11/17 08:00 ET（CFO 交接，2027 年一季报后生效）
- **SIG 8-K** 5.02/9.01 · 11/17 07:01 ET（任命董事）
- **FNV 6-K** · 11/17 06:15 ET（Cobre Panamá 讨论更新）
- **DUK 8-K** 8.01/9.01 · 11/17 06:01 ET（北卡费率案）
- **TSLA DEFA14A** · 11/16 17:15 ET（年会补充材料）
- **NEE / D 425** · 11/16 21:52 ET
- 例行：**JPM 424B2**（多数）、**BRK.B 13G/13G/A 与 Form 4**、**OKLO / SMR Schedule 13G**、**AMD / AMZN / META / WMT / BE Form 4 或 144**

---

## 3. 盘中突发提示

- 仍为**盘前**（约 08:3x ET，周二常规交易日）：宏观侧硬事实是普查局已公布十月先行零售销售、BLS 已公布十月进出口物价、圣路易斯联储已挂出 Musalem 讲稿；持仓侧本窗无新的公司 8-K 或官方声明。开盘后应以实际成交价为准（Yahoo 无 `preMarketPrice` 字段，盘前价来自 1 分钟盘前成交）。
- **SPCX / INTC / NOK / IBKR**：本窗无发行人 8-K。英伟达 13F 是 9/30 快照，不要把它写成今日减持。SpaceX–Tesla 若出现 8-K 或双方官方确认，再评估是否另抬。
- 今日尚待：联储 **工业产出 / 产能利用率（09:15 ET）**；盘后市场在看英伟达财报与本周 Anthropic IPO 等，不预判未公布内容。本周晚些还有其他日程，不提前写入结论。

---

## 4. 推送判断

- `material_new_holding_event` = **false**（持仓四只本窗无发行人 8-K / 官方声明；SPCX 13G/A 为 Gracias/Valor 投资人申报修正；NVDA 13F 是选股公司的 9/30 持仓快照，不是持仓发行人事件；Starship / 解禁 / 并购传闻为续且官网更新页无新可引用正文；INTC 诉讼与 NOK 合作稿均为续；IBKR 本窗无新闻。价量单独不够抬。）
- `major_macro` = **false**（零售销售为官方全国硬数据，但头条 +0.2% 的官方置信区间包含零，不按 CPI / PPI / NFP 口径抬；进口物价为官方次级通胀输入，资本货物分项「1988 年以来最大」只记；Musalem 讲稿为地区主席个人观点，官网原文是「several interest rate increases before the spring of 2027」，不是 FOMC 声明；BIS IFR 联邦公报仍未刊登，已 SHORT 标续；十月 PPI / CPI / NFP 已短推。）
- `should_push_user` = **false**（**SILENT**：无持仓硬事件且无重大宏观；不发「无变化」填充。）

---

生成：2026-11-17 21:4x HKT · #134 盘前新闻（定时·部分降级·MacBook与Mac mini均离线·持仓快照·关注暂不可用·Finnhub 67/67·EDGAR 67/67·SILENT·官方十月零售销售与进出口物价及 Musalem 讲稿只记不抬） · 只读
