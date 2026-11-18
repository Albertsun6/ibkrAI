# 盘前新闻 · 2026-11-18（#134 · 模式：盘前定时 · 部分降级）

数据时间（美东）：**2026-11-17 约 16:20 ET – 2026-11-18 约 08:4x ET**（港时 11/18 约 05:20 – **约 21:3x HKT**；SUG-021 美东 **08:35** 档，本档触发 **2026-11-18T13:35:40.062Z ≈ 08:35:40 ET / 21:35:40 HKT**，较 08:35 目标约 **晚 40 秒**；与 OBS-036 同类，**仍是盘前档，timing exact / lateMinutes 约 0，勿改 cron**；**周三盘前**，距 09:30 ET 开盘约 54 分钟；**美东冬令时 EST=UTC−5**。上档区间已覆盖 11/17 **约 14:39–16:40 ET** 及周二收盘，那段已报项本档标「续」，勿再抬。本窗含周二盘后至周三 08:30 官方住房数据，以及选股英伟达财报 8-K（Accepted **16:20:51 ET**，上档区间取样约 16:05 ET 时尚未公布）。）
行情状态：本报告**主体不取价**（文中价位、涨跌幅均为所引媒体报道或 Yahoo Finance 公开页/期货口径，**非** Gateway 持仓估值）。个股 Yahoo chart 的 `regularMarketPrice` 仍是**周二 RTH 收盘锚点**（`preMarketPrice` 字段本档仍为空）；盘前价改用 1 分钟 K（`includePrePost`）约 **08:03–08:36 ET** 最后一笔，相对周二收盘计算涨跌。股指期货与油价取样约 **08:26–08:27 ET**，VIX / 10 年期约 **08:21–08:22 ET**。
上次运行：`intraday_range` = 2026-11-18 05:00 HKT 收盘后区间（ok_degraded，基于 11/17 周二收盘、供 11/18 周三，**SILENT**，**本窗起点**）；`intraday_news` = 11/17 第六档 ~14:39 ET（SILENT）；`premarket_news` = 2026-11-17T13:39:02.642Z（11/17 盘前，**SILENT**）；11/16 盘中第一档 **SHORT**（商务部 BIS 临时最终规则 RIN 0694-AK50）

数据源状态：
- MacBook ❌ **离线**（`6720f21c-…`，约 21:36 HKT `ListMachines`）→ **不要硬连**。Mac mini ❌ **离线**（`072d4fa3-…`）→ **不要硬连**。持仓股数沿用 **2026-10-10 05:07 HKT** 快照（IBKR 3.5761 / INTC 401 / NOK 11010 / SPCX 1，STK；无期权行）；**不能当成已清仓**；**快照后若有成交，股数可能不准**。
- 关注列表 ❌ **暂不可用**（两机离线，无法 HMAC 读取 `/assistant/v1/watchlist`）；上次成功读取 **2026-11-12 21:37 HKT** 盘前档（MacBook HMAC；面板 follow 空，watch=NOK，NOK 已在持仓）。
- 选股：64 只，与 GitHub main `restart/engine/config/stock_picks.json` 及上档区间种子一致（sha256 `dad4b148…`，generated_at 2026-10-04）。宇宙去重 **67**。
- Finnhub ✅（盒子已有 `/tmp/finnhub_key.txt`，密钥未写入工作目录/仓库）：company-news **67/67**、fail 0（初拉后 7 只 429 已补拉成功：VST / WAL / WMT / WPM / XEL / XOM / ZION）；calls **102**；本窗命中 **592**；持仓窗内 **42**（SPCX 28 / INTC 14 / NOK 0 / IBKR 0；**genuine 发行人官方稿 0**，均为第三方媒体或板块误挂）；general **20**。源站公司新闻索引最晚约 **08:20 ET**，general 最晚约 **08:19 ET**，本档 08:30 官方新住宅开工与许可 **尚未进入** Finnhub 索引，改由普查局官方新闻稿 / PDF（WebFetch；盒子 curl 本档 403）补记。
- SEC EDGAR ✅ **67/67**（UA「ibkrAI research albert@example.com」；受理时间转 EST；本档先拉 `company_tickers.json` 遇 403，改用同一 UA 重试后 200，再按 CIK 拉取 submissions）：本窗命中 **79**，**持仓新申报 0**；选股侧非例行见下，含英伟达 **8-K Item 2.02/9.01**（Accepted **11/17 16:20:51 ET**）。
- 补充：CNBC / Fed RSS（Fed press_all / press_monetary 本窗无新货币政策声明；讲稿 RSS 仍为已报的沃勒支付稿等，**未见**本窗新的官网讲稿条目）、Yahoo Finance chart / 期货公开价（BRK.B Yahoo 代码 404，其余 77/78 成功）、Yahoo/Google News RSS（BIS 查询本档 429）、普查局 New Residential Construction 官方页与 [PDF](https://www.census.gov/construction/nrc/pdf/newresconst.pdf)（[CB26-187](https://www.census.gov/construction/nrc/current/index.html)，WebFetch 成功，盒子 curl 403）、英伟达官网新闻稿与 8-K（IR / EDGAR WebFetch 成功）、Federal Register 0694-AK50 API（本档仍 **0**）、WebSearch / WebFetch。Exa 本档未用。`spacex.com/updates` 本档盒子 curl 为 **403**。CNBC 11/18 live updates / day URL **404**。普查局部分栏目、BLS、commerce.gov、部分英特尔镜像与 IBKR IR / 特斯拉 IR 本档 403。英特尔 / 诺基亚新闻室盒子 curl 为 200，但页体主要为前端壳，未核到可引用的新官方更新正文。纽约联储 Nowcast 专页本档仍无新的可引用打印。

股票池：持仓 4 + 选股 64 + 关注 1，去重 **67**（重叠：持仓∩选股 SPCX；关注已在持仓 NOK；本档关注列表暂不可用，池仍按上次成功读取的 watch=NOK 计入）。

---

## 1. 宏观

1. **十月新住宅开工与许可（08:30 ET 已公布，官方已核，只记不抬）**：普查局与住房和城市发展部联合发布 Monthly New Residential Construction, October 2026（[CB26-187](https://www.census.gov/construction/nrc/current/index.html) / [官方 PDF](https://www.census.gov/construction/nrc/pdf/newresconst.pdf)，FOR RELEASE AT 8:30 AM EST, WEDNESDAY, NOVEMBER 18, 2026）。经季节调整年率：十月私人住房**开工** **1,309,000** 套，较修订后的九月 **1,191,000** **+9.9%（±16.8%）\***，较 2025 年 10 月 **1,273,000** **+2.8%（±16.5%）\***；单户开工 864,000，较修订后九月 831,000 **+4.0%（±9.0%）\***；五户及以上 433,000。十月**建筑许可** **1,295,000** 套，较修订后九月 **1,398,000** **−7.4%**，较 2025 年 10 月 **1,418,000** **−8.7%**；单户许可 772,000，较修订后九月 846,000 −8.7%；五户及以上许可 475,000。十月**竣工** **1,272,000** 套，较修订后九月 1,194,000 **+6.5%（±13.2%）\***，较 2025 年 10 月 1,419,000 **−10.4%（±11.6%）\***。官方脚注：凡写明「x%（±y%）\*」的，均为只反映抽样波动的 **90% 置信区间**；**若区间包含零，则变化在统计上不显著**。本档开工环比与同比、单户开工环比、竣工环比与同比的官方区间**均包含零**。许可叙事段落未附 ± 区间，不以第三方「共识」补算。下次：2026 年 12 月 17 日。公告还预告，2027 年 1 月数据将在 2027 年 2 月 18 日随样本重设一并发布，且将停止非许可地区的开工/在建/竣工估计（官方写现占比不足 1%）。今日 10:00 ET 的待售住房、14:00 ET 的 FOMC 纪要，本档不预判。——这是全国官方住房活动数据，但开工与竣工头条在官方置信区间内与零无法区分，且不是 CPI / PPI / NFP 口径；**不把住房开工与许可单独抬成 major_macro**。
2. **期指 / 波动 / 利率 / 油价**（Yahoo，约 08:21–08:27 ET）：标普 500 期货 `ES=F` 约 **7375–7376.25（+0.22%）**，纳指 100 期货 `NQ=F` 约 **27245.25（+0.63%）**，道指期货 `YM=F` 约 **50757–50761（−0.11%）**；VIX 约 **24.55（−3.57%，08:22 ET）**。WTI `CL=F` 约 **$83.91（−0.87%）**，Brent `BZ=F` 约 **$89.84（−0.59%）**。10 年期美债收益率 `^TNX` 约 **5.117%（+0.27%）**。黄金期货 `GC=F` 约 **3775（−2.31%）**。价量 alone 不够另抬。周二现货收盘已在区间档记下：标普 500 `^GSPC` **7340.53（−1.03%）**，纳指 `^IXIC` **24328.38（−0.74%）**，道指 `^DJI` **50759.42（−1.64%）**。
3. **沃勒「50 个基点」相关媒体（本窗无官网新稿，只记不抬）**：CNBC 约 08:32 ET 标题写联储理事 Waller 在采访中称央行或需以半点加息「shock people」。本档 Fed press_all / 讲稿 RSS **没有** 11/18 新的官网讲稿或货币政策声明；日历上今日官方打印是 **14:00 ET 的 FOMC 纪要**（以及之后的 Barr / Williams 等安排），不预判。沃勒 11/17 09:10 支付/代币化官网讲稿已在昨日第一档只记不抬；11/10 官网讲稿里关于 12 月 25/50 个基点的条件路径亦为前档已有文本。**不以媒体采访转述替代官网原文，不抬 major_macro**。
4. **BIS IFR / 联邦公报与已报宏观（续）**：Federal Register API 检索 RIN **0694-AK50** 本档仍 **0**；11/17 与 11/18 当日公报条目未见该临时最终规则刊登。已在 11/16 第一档 **SHORT**，本档标 **续**，勿再抬。G.17 十月工业产出、十一月 NAHB HMI、十月先行零售销售、BLS 进出口物价、Musalem 讲稿、沃勒 11/17 支付讲稿，均为 11/17 盘前或盘中前档已记、只记不抬。十月 PPI / CPI / NFP、帝国调查、杰斐逊 / 沃什讲稿均为续。纽约联储 Nowcast 专页本档仍无新的可引用打印。亚特兰大联储 GDPNow 页写 2026:Q4 估计 **3.4%**、Updated **November 17, 2026**、Next update **November 18, 2026**，精确发布时间未核进本窗，**不作为本窗新的官方宏观打印升格**。

---

## 2. 公司（并集命中）

### 持仓

1. **【持仓】SPCX** · 窗内 Finnhub **28** 条，**genuine 发行人官方稿 0**；本窗 EDGAR **0**。英伟达官方三季报新闻稿（见下条 8-K）把 **SpaceXSI** 写进 Vera Rubin / Vera CPU 合作名单：机架「coming online soon at SpaceXSI」、以及「the continued buildout of SpaceXSI’s infrastructure」，并写 Vera CPU 生态「joining AWS, Oracle Cloud Infrastructure and SpaceXSI」。这是**选股公司**的官方表述，**不是** SpaceX 发行人 8-K 或官网更新页可引用正文（本档 `spacex.com/updates` curl **403**）。既有 SpaceXAI / Vera 合作此前已有英伟达官方稿，本档只把财报里的新表述记下，**不升格为持仓硬事件**。媒体侧 $4B / $40B 芯片融资、SpaceX–Tesla 并购、Starshield 限速（含 Zelenskyy 相关稿）均为前档已记或已 SHORT 事项 → **续**，官网与本窗申报仍未核到新的发行人确认。Yahoo 1 分钟最后一笔约 **$142.55（相对周二收 $141.70 约 +0.60%，08:36 ET）**。→ **不够抬**。
2. **【持仓】INTC** · 窗内 Finnhub **14** 条，**genuine 0**；本窗 EDGAR **0**。条目多为英伟达财报后的芯片板块复述，以及「裁员 buzz」等未核到英特尔官方新闻室/8-K 的媒体标题，**不把媒体 buzz 写成已宣布的公司行动**。Yahoo 1 分钟最后一笔约 **$55.51（相对周二收 $55.17 约 +0.62%，08:36 ET）**。→ **不够抬**。
3. **【持仓】NOK** · 窗内 Finnhub **0** 条。本窗无新 8-K。诺基亚新闻室盒子 curl 为 200，页体主要为前端壳，未核到可引用的新官方更新正文。Yahoo 1 分钟最后一笔约 **$7.65（相对周二收 $7.59 约 +0.79%，08:36 ET）**。→ **不够抬**。
4. **【持仓】IBKR** · 窗内 Finnhub **0** 条。本窗无新 8-K。IBKR IR 本档 403，新闻稿页为 404。Yahoo 1 分钟最后一笔约 **$78.00（相对周二收 $76.46 约 +2.01%，08:03 ET**，最后一笔早于其余三只，盘前样本偏旧）。→ **不够抬**。

### 选股 / 关注命中（摘要）

5. **【选股】NVDA · 官方 8-K Item 2.02/9.01（新记，不升格持仓）**：Accepted **11/17 16:20:51 ET**（[0001045810-26-000088](https://www.sec.gov/Archives/edgar/data/1045810/000104581026000088/0001045810-26-000088-index.htm)），附新闻稿、临时 CEO 兼 CFO Colette Kress 的 [CFO Commentary](https://www.sec.gov/Archives/edgar/data/1045810/000104581026000088/q3fy27cfocommentary.htm) 与补充财务信息；官网新闻稿同题 [NVIDIA Announces Financial Results for Third Quarter Fiscal 2027](https://investor.nvidia.com/news/press-release-details/2026/NVIDIA-Announces-Financial-Results-for-Third-Quarter-Fiscal-2027/)。官方：截至 2026 年 10 月 25 日的财年第三季，营收 **$115.8 billion**，环比 **+20%**、同比 **+103%**；数据中心营收 **$107.6 billion**，环比 +21%、同比 **+110%**。GAAP / 非 GAAP 毛利率 **74.8% / 74.9%**；GAAP / 非 GAAP 稀释每股收益 **$2.70 / $2.68**。GAAP 营业利润 $77.5 billion，净利润 $65.3 billion。展望（官方写明本季多一周，且**不假设任何中国数据中心计算营收**）：财年第四季营收预计 **$130.0 billion ±3%**；GAAP 与非 GAAP 毛利率预计 **71.0%–72.0%**；GAAP / 非 GAAP 营业费用约 **$11.0 billion / $10.7 billion**。董事会在 2026 年 9 月批准回购授权增加 **$150 billion**（无到期日）；第三季以回购和现金股息向股东返还 $28.1 billion，季末剩余授权约 **$227.3 billion**。下次季度现金股息 $0.25，股权登记日 12 月 2 日、支付日 12 月 23 日。新闻稿还写 Vera Rubin NVL72「has shipped」，并点名 CoreWeave、Google Cloud、Microsoft Azure、OCI、Nebius 等已在运行，以及上文的 SpaceXSI。媒体中的「财年 2028 营收增长约 75%」**未出现在本档已核的官网新闻稿或 CFO Commentary 展望段**，本档不用。这是选股公司的例行/重要财报，**不是持仓发行人事件**，不抬持仓。Yahoo 1 分钟最后一笔约 **$160.27（相对周二收 $155.46 约 +3.10%，08:36 ET）**。
6. **【选股】AES · 官方 8-K Item 7.01/8.01/9.01（新记，不抬持仓）**：11/17 **17:24 ET** 新闻稿：已获得 FERC 最终批准，由 Global Infrastructure Partners（BlackRock 旗下）与 EQT Infrastructure VI 基金牵头、加州公共雇员退休系统与卡塔尔投资局共同参与的收购，官方写这是完成交易所需的最后一项需等待的监管批准；预计 **2026 年 12 月 2 日**交割，仍须满足或豁免其余交割条件；交割后普通股将停止在纽交所交易（[0001140361-26-044548](https://www.sec.gov/Archives/edgar/data/874761/000114036126044548/0001140361-26-044548-index.htm)）。11/18 **07:06 ET** 另报：董事会在 11/17 宣布，**以交割为前提**的 stub period 股息 **每股 $0.06369**，股权登记日为普通股在纽交所最后交易日（官方预期 **12 月 1 日**），支付日 **12 月 7 日**（[0001140361-26-044617](https://www.sec.gov/Archives/edgar/data/874761/000114036126044617/0001140361-26-044617-index.htm)）。
7. **【选股】OKLO · 官方 8-K Item 1.01/9.01（新记，不抬持仓）**：Accepted **11/17 16:35 ET**，最早事件日 11/11。全资子公司 Oklo Power SODI LLC 与 Centrus Energy Corp. 签订 HALEU 供应协议，为 Aurora 电站提供高丰度低浓铀与浓缩服务；在特定条件下，2029–2031 年交付按 take-or-pay 承诺购买指定数量；须向 Centrus 支付合计 **$35 million** 的两笔预付款（一笔按约定日期、一笔在 Centrus 达到指定商业里程碑时），预付款可抵未来采购。协议期限至 2039 年 12 月 31 日与双方购销义务完成之日二者较晚者，除非按约定提前终止（[0001849056-26-000055](https://www.sec.gov/Archives/edgar/data/1849056/000184905626000055/0001849056-26-000055-index.htm)）。
8. **【选股】其他 EDGAR**：BEP **6-K**（11/17 20:46 ET）提醒单位持有人就公司结构简化投票，注册持有人代理截止为 11 月 25 日下午 5 点（多伦多时间），会议 11 月 30 日中午（多伦多时间）；官方写已投票者几乎一致支持，但仍需达到全部已发行单位至少三分之二。TSLA **DEFA14A**（11/17 17:15 ET）为 2026 年股东年会补充征求材料（11/17 在 X 发布的 Tesla / Optimus 内容与 VoteTesla.com 更新），**不是** SpaceX 并购 8-K。NEE / D **425**（11/17 17:24 与 17:45 ET）为 NextEra–Dominion 交易的员工通讯：弗吉尼亚州公司委员会举证听证于 11/17 开始，官方写依法应在提交后 180 天内裁定、预计 2027 年 1 月 11 日前；南卡罗来纳听证定于 12 月 8 日开始。BRK.B **SCHEDULE 13D/A**（11/17 19:23 ET）为 Warren E. Buffett 就 Berkshire Class A 的收购声明修正（事件日 11/16），属投资人申报。例行：大量 JPM 424B2 / FWP，以及 AMD / META / AMZN / LITE 等 Form 4。均不抬持仓。
9. **【选股】价量摘要**（Yahoo 约 08:32–08:36 ET，相对周二收）：AMD 约 $513.02 / +1.91%；MU 约 $726.67 / +2.00%；TSM 约 $369.96 / +2.86%；AMAT 约 $357.22 / +2.29%（08:32 ET）；TSLA 约 $383.04 / +0.77%；META 约 $618.01 / −0.14%；MSFT 约 $504.54 / −0.34%；NBIS 约 $110.87 / +4.56%；CRWV 约 $51.71 / +3.64%；SNDK 约 $816.41 / +2.40%；LITE 约 $579.21 / +3.44%；DELL 约 $331.73 / +2.77%。新闻多为英伟达财报后的连锁复述与 Anthropic IPO 预热。关注列表本档**暂不可用**；上次成功读取 watch=NOK，见持仓条。

### SEC EDGAR（11/17 16:20 ET – 11/18 约 08:50 ET，67/67 读取成功，命中 79；时间取 submissions acceptance→EST）
- **持仓：IBKR / INTC / NOK / SPCX 本窗 0**
- **NVDA 8-K** 2.02/9.01 · 11/17 16:20 ET（三季报，见上）
- **OKLO 8-K** 1.01/9.01 · 11/17 16:35 ET（与 Centrus 的 HALEU 供应协议）
- **AES 8-K** 7.01/8.01/9.01 · 11/17 17:24 ET（FERC 最终批准，预计 12/2 交割）与 11/18 07:06 ET（stub period 股息）
- **TSLA DEFA14A** · 11/17 17:15 ET（年会补充材料）
- **NEE / D 425** · 11/17 17:24 与 17:45 ET
- **BEP 6-K** · 11/17 20:46 ET（结构简化投票提醒）
- **BRK.B SCHEDULE 13D/A** · 11/17 19:23 ET（Buffett 投资人申报修正）
- 例行：**JPM 424B2 / FWP**（多数）、**AMD / META / AMZN / LITE / SNDK / TSM / LLY / MPC / ZION / VST / ETR / OKLO / BE Form 4**

---

## 3. 盘中突发提示

- 仍为**盘前**（约 08:3x ET，周三常规交易日）：宏观侧硬事实是普查局已公布十月新住宅开工与许可；持仓侧本窗无新的公司 8-K 或官方声明。开盘后应以实际成交价为准（Yahoo 无 `preMarketPrice` 字段，盘前价来自 1 分钟盘前成交；IBKR 最后一笔停在 08:03 ET）。
- **SPCX / INTC / NOK / IBKR**：本窗无发行人 8-K。英伟达官方稿中的 SpaceXSI 表述不要写成 SpaceX 自己的 8-K。融资传闻、并购传闻与 Starshield 限速均为续。英特尔「裁员 buzz」未核到官方，不要当成已宣布事实。
- 今日尚待：待售住房（10:00 ET）；FOMC 纪要（14:00 ET）；以及 Barr / Williams / Kashkari 等后续安排。不预判未公布内容。

---

## 4. 推送判断

- `material_new_holding_event` = **false**（持仓四只本窗无发行人 8-K / 官方声明；EDGAR 持仓新申报 0；Finnhub 持仓窗内 42 条均为第三方媒体，genuine 0；英伟达财报与 SpaceXSI 表述是选股公司官方稿，不是持仓发行人事件；$4B/$40B 融资、SpaceX–Tesla、Starshield 均为续；INTC 裁员 buzz 未核到官方；IBKR / NOK 本窗无新闻。价量单独不够抬。）
- `major_macro` = **false**（住房开工与许可为官方全国住房数据，但开工/竣工头条的官方 90% 置信区间包含零，许可叙事未附区间，不按 CPI / PPI / NFP 口径抬；沃勒「50 个基点」为媒体采访转述，本窗无新的官网讲稿或 FOMC 声明；BIS IFR 联邦公报仍未刊登，已 SHORT 标续；G.17 / 零售销售 / 进口物价 / Musalem / NAHB / 沃勒支付讲稿为前档已记；Nowcast 仍缺；十月 PPI / CPI / NFP 已短推。英伟达财报不是宏观打印。）
- `should_push_user` = **false**（**SILENT**：无持仓硬事件且无重大宏观；不发「无变化」填充。）

---

生成：2026-11-18 21:4x HKT · #134 盘前新闻（定时·部分降级·MacBook与Mac mini均离线·持仓快照·关注暂不可用·Finnhub 67/67·EDGAR 67/67·SILENT·官方十月住房开工与许可及英伟达三季报只记不抬） · 只读
