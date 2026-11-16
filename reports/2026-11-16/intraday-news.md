# 盘中新闻 · 2026-11-16（#134 · 模式：盘中定时 · 部分降级）

## 盘中 · 2026-11-16 约 09:41 ET（22:41 HKT Mon Nov 16）· 定时 · 盘中新闻 · 第一档

数据时间（美东）：**2026-11-16 08:40 – 约 09:41 ET**（港时约 21:40 – 22:41 HKT；周一常规交易日；接盘前终点 ≈ **08:40 ET**；公开源 / Finnhub / EDGAR 过滤至约 09:45 ET；**美东冬令时 EST=UTC−5**）。触发 UTC `2026-11-16T14:41:24.946Z` ≈ **09:41:24 ET / 22:41:24 HKT**；相对 :34 档约 **+7 分钟**，属排队延迟，只记、**勿改 cron**（OBS-036）。**OBS-038 同日第一档盘中旗标**：盘前已记录、本档不另抬的包括——官方十一月帝国制造业调查（只记不抬）、杰斐逊官网讲稿、Nowcast 11/13 官方 2.933%、十一月金融稳定报告、十月 PPI / CPI / NFP / 中期选举、SPCX 13G/A 投资人修正、Starship 机械臂接住上级的媒体报道、SpaceX–Tesla 并购传闻（无 8-K）、英特尔股东诉讼媒体稿、沃尔玛任命 Creed 入董事会、英伟达 8-K 首席执行官更迭等，一律标「续」，不把盘前正文当本窗新发现。本窗条目均重新拉源判定。

行情状态：RTH 已开约 11 分钟（触发时）。Yahoo Finance chart 与个股 RSS 本档全部 **403**，现金股指 / 期货 / VIX / 10 年期收益率没有 Yahoo 取样。个股与 ETF 改用 Finnhub quote，取样约 **09:43 ET / 22:43 HKT**（相对周五收盘）：道指 ETF `DIA` 约 **$521.79（−0.26%）**，标普 ETF `SPY` 约 **$748.61（−0.76%）**，纳指 ETF `QQQ` 约 **$670.30（−1.41%）**。持仓：IBKR 约 **$80.26（−1.87%）**，INTC 约 **$56.50（−5.30%）**，NOK 约 **$7.92（−1.86%）**，SPCX 约 **$139.19（+0.06%）**。原油 ETF `USO` 约 **−2.21%**，只作 ETF 代理，不当作 WTI 点位。Finnhub 无可用的 VIX / 10 年期 / 原油期货代码（`^VIX` / `^TNX` 需订阅，`CL=F` 本档不可用）。CNBC 行情页标题写「国债收益率回落，等待主席沃什讲话」，本档没有可用的收益率点位，不以媒体标题替代报价。

上次运行：`premarket_news` = 2026-11-16T13:31:27.679Z（11/16 盘前，**SILENT**，**本窗起点**）；`intraday_news` = 11/13 第六档 ~14:38 ET（SILENT）；`intraday_range` = 2026-11-14 05:01 HKT 收盘后区间（ok_degraded，SILENT）。

数据源状态：
- MacBook ❌ **离线**（`6720f21c-…`），Mac mini ❌ **离线**（`072d4fa3-…`）→ **不要硬连**。持仓股数沿用 **2026-10-10 05:07 HKT** 快照（IBKR 3.5761 / INTC 401 / NOK 11010 / SPCX 1，STK；无期权行）；**快照后若有成交，股数可能不准**。空结果**不能当成已清仓**。
- 选股：64 只，沿用现役 `stock_picks.json` 种子（sha256 `dad4b148…`，generated_at 2026-10-04）。宇宙去重 **67**。
- 关注：**关注列表暂不可用**（本档两台机器均离线，无法 HMAC 读取 `/assistant/v1/watchlist`）；上次成功读取 **2026-11-12 21:37 HKT** 盘前档 MacBook HMAC，follow 空、watch=NOK（NOK 已在持仓）。
- Finnhub ✅（盒子已有 `/tmp/finnhub_key.txt`，密钥未写入工作目录/仓库）：company-news **67/67**、fail 0（429 补拉成功：VST / WAL / WMT / WPM / XEL / XOM / ZION）；calls **125**（含 quote 与补拉）；本窗命中 **17**；持仓窗内 **2**（INTC 1 / SPCX 1 / IBKR 0 / NOK 0，均非发行人硬事件，见持仓）；general **2**（均为 CNBC 软稿，不是宏观打印）。源站公司新闻索引最晚约 **09:00 ET**，general 最晚约 **09:11 ET**；09:00 之后的开盘稿主要靠 CNBC RSS、Google News、官网与 EDGAR，尚未进入 Finnhub 索引。
- SEC EDGAR ✅：Accepted（ET）过滤本窗 **08:40 – 约 09:45 ET**，**67/67 读取成功**，本窗命中 **3**；**持仓四标的新申报 0**。非持仓见下。
- 公开 RSS ✅：CNBC Top **10** / Economy **0** / Markets **0** / Tech **3**；**Fed press_all 0**、**press_monetary 0**。Yahoo Finance 个股 RSS 本档全部 **403**；Google News RSS 可用。
- 补充：Finnhub quote（约 09:43 ET）；CNBC 开盘/板块稿与商务部报道（[Nvidia fallout](https://www.cnbc.com/2026/11/16/nvidia-commerce-china-lutnick.html)，刊出约 **08:47 ET**）；商务部 BIS 官网新闻稿与规则展示稿 RIN 0694-AK50（官方）；美联储理事会 2026 年讲话页与巴尔今日讲稿、新闻稿页、日历页；纽约联储讲话索引 / Nowcast 专页 / SCE 信贷获取页 / 11 月指标日历（本档未核到新的 Nowcast 打印，Q4 CSV 直链落到 404 页）；英特尔 / 诺基亚 / Interactive Brokers / 英伟达新闻室。`spacex.com/updates` 盒子 curl 为 **403**。CNBC 11/16 直播页 URL 本档 **404**。BLS 首页/日历本档 **403**（本窗无新的劳工数据打印，不依赖这两页）。WebSearch / WebFetch 作交叉。

| 来源 | 用法 | 本档 | 备注 |
|------|------|------|------|
| 持仓 | 两台离线 → 快照 | ⚠️ 4 只快照 | 空仓不当清仓；不硬连 |
| 选股 | stock_picks.json 64 | ✅ 64 | 与 main 种子 sha 一致 |
| 关注 | 两台离线，HMAC 不可读 | ⚠️ 暂不可用 | 上次成功 11/12 21:37 HKT，follow 空、watch=NOK |
| Finnhub | company-news 67 + general | ✅ 67/67 | calls 125；窗内 17；持仓 2（均非硬事件）；general 2；索引最晚约 09:00–09:11 ET |
| EDGAR | submissions 67 | ✅ 67/67 | 窗内 3；持仓申报 0 |
| CNBC / Fed RSS | 宏观与突发 | ✅ | Fed 本窗 0；Yahoo chart / 个股 RSS 403 |

### 1. 宏观

1. **商务部 BIS 临时最终规则：限制远程调用先进半导体（本窗官方已核，抬为 major_macro）**：美国商务部产业与安全局（BIS）官网新闻稿今日发布（[BIS Issues Rule Addressing Remote Access to American Super Intelligence Technology](https://www.bis.gov/press-release/bis-issues-rule-addressing-remote-access-american-super-intelligence-technology)；FOR IMMEDIATE RELEASE，November 16, 2026）。官方表述：BIS 发布一份临时最终规则（IFR），「由财政部和国安会授意起草」，针对先进超智能（SI）芯片和服务器的**远程访问**，防止通过位于第三国的数据中心远程计算安排来规避现有出口限制，并把远程访问保护与对敏感技术实物出运的现有管制对齐。规则展示稿（[RIN 0694-AK50](https://www.bis.gov/media/documents/rin-0694-ak50.pdf)《Addressing Remote Access to Advanced Semiconductors》）进一步写明四点：① 对向海外数据中心出口、再出口或境内转移设置新限制，若这些数据中心向总部在 Country Group D:5 或澳门的公司远程提供大量算力；数据中心、海外晶圆厂和芯片出口商须对客户（含 D:5 / 澳门的直接或间接所有权或控制）做尽职调查；商业推荐系统（如零售或社交媒体所用）不适用该许可要求。② 在现有先进半导体许可要求之外，向**印度尼西亚、马来西亚、新加坡、泰国或巴西**（以及商务部长经与国务卿或总统国家安全事务助理磋商后指定的其他国家）出口、再出口或境内转移先进半导体须取得许可；收货人为美国总部或其最终母公司总部在美国的公司、并满足一定申报要求的，可不适用该五国许可。③ 修订前端晶圆厂和封装厂在出口先进制程逻辑芯片时的推定规则，收窄可推翻推定的路径。④ **正式废止**落实拜登时期人工智能扩散规则（AI Diffusion Rule）的法规；展示稿写该规则「从未执行」，此次是把 BIS 2025 年 5 月已宣布的废止予以法规化。展示稿 `DATES` 写明：**生效日为联邦公报刊登日**，征求意见期为刊登后 60 天，具体日期在展示稿中尚未填入。CNBC 约 **08:47 ET** 刊出跟进稿（RSS 稍后更新至约 09:39 ET），将此事称为对英伟达首席执行官更迭的「首个美国政策回应」，并写英伟达、美光、英特尔、超微等人工智能相关股票在规则公布后下跌——媒体定性与盘中点位只作对照，**以官网新闻稿和规则展示稿为准**。这是本窗新出的官方部门规章，不是区域软调查，也不是已短推数据的开盘复述，**抬为 major_macro**。
2. **开盘价量（Finnhub ETF / 个股约 09:43 ET）**：见上文行情状态。纳指 ETF 明显弱于道指 ETF，半导体与 AI 基建股多数下跌（约 09:43 ET，相对周五收：MU 约 $730.70 / −6.12%；SNDK 约 $825.58 / −6.72%；LITE 约 $558.54 / −6.38%；NBIS 约 $109.58 / −5.44%；TSM 约 $383.64 / −3.78%；AMAT 约 $357.11 / −3.61%；DELL 约 $330.08 / −4.19%；AMD 约 $523.99 / −1.89%；NVDA 约 $162.04 / −0.50%；CRWV 约 $51.21 / −3.61%）。开盘叙事与商务部规则、英伟达本周财报/人事余波重叠，**价量 alone 不够另抬**。
3. **巴尔理事官网讲稿（本窗新出，只记不抬）**：理事会官网已发布理事 Michael S. Barr《Some Potential Financial Stability Implications of Artificial Intelligence》（ACM 人工智能与金融第七届年会，米兰；[官方稿](https://www.federalreserve.gov/newsevents/speech/barr20261116a.htm)，Last Update: November 16, 2026）。盘前档只看到日程、未见讲稿，本档已核到正文。讲稿主要转述周五已发布的《金融稳定报告》中关于人工智能投资热潮、超大规模厂商债务与表外义务、循环融资和交易「羊群」风险的讨论；他写明美联储理事「不以金融市场点位为目标」，并避免评论市场涨跌。全文未见新的利率路径、时点或终点指引，**不单独抬成 major_macro**（十一月金融稳定报告已在盘前记下、不抬）。
4. **【续·不另抬】十一月帝国制造业调查 / 十月 PPI / Nowcast**：帝国调查与十月 PPI 均已在盘前用官网核过并作出判断，本窗无新的官方修订或第二份印刷。本档未再核到新的官方 Nowcast CSV 打印（Q4 直链落到 404 页），不把上档已核的 2.933% 再抬。
5. **待公布、不预判**：纽约联储 SCE Credit Access 今日 **11:00 ET** 尚未到点。CNBC 行情页写市场在等主席沃什讲话，本档理事会新闻稿 RSS 无新货币政策声明，也未见沃什今日新讲稿；不预判未发表内容。本周还有英伟达财报（媒体口径周二盘后）和零售销售（周二）等，不提前写入结论。

### 2. 公司（与股票池求交）

#### 持仓命中

1. **【持仓】SPCX** · Finnhub 窗内 1 条，为雅虎稿《Rocket Lab Investors Need January Neutron…》，属竞品/误挂，不是 SpaceX 发行人声明。Google News 本窗多为上周五 Starship 机械臂接住上级的媒体复述（盘前已记，官网更新页本档仍 **403**）、以及「三星计划在得州晶圆厂为 SpaceX 生产卫星芯片」等媒体报道——后者未见公司 8-K 或 SpaceX / 三星官网交叉核到，**不够抬**。SpaceX–Tesla 并购洽谈本窗仍无官方确认。Yahoo 不可用；Finnhub 约 09:43 ET 报 **$139.19（+0.06%）**，盘中低见约 $136.91。→ **续 / 不够抬**。价量 alone 不够抬。
2. **【持仓】INTC** · Finnhub 窗内 1 条，为雅虎/Benzinga 股东诉讼稿（盘前已记为媒体报道、无公司稿），**续，不够抬**。英特尔新闻室今日有两篇官网稿，日期均为 November 16, 2026：产品说明《The case for Intel GPU D270 in high-performance computing》（[新闻室](https://www.intel.com/content/www/us/en/newsroom/news/data-center/why-intel-gpu-d270-belongs-in-the-hpc-conversation.html)，介绍 Xe 3P / 原生 FP64 与 160 GB 显存等规格）以及数据中心战略项目副总裁 Jeff McVeigh 的观点文章《HPC’s Next Chapter: Open, Heterogeneous and AI-Ready》（[观点](https://www.intel.com/content/www/us/en/newsroom/opinion/hpc-next-chapter-open-heterogeneous-ai-ready.html)，配合 Supercomputing 2026）。这是产品与观点稿，不是 8-K，也不是业绩或指引修订，**不够抬**。本窗无新申报。Finnhub 约 09:43 ET 报 **$56.50（−5.30%）**，盘中低见约 $55.57。→ 诉讼续、官网产品稿只记；价量 alone 不够抬。
3. **【持仓】NOK** · Finnhub 本窗 0 条；诺基亚新闻室本档未见 11/16 新稿；本窗无新申报。Finnhub 约 09:43 ET 报 **$7.92（−1.86%）**。→ **无新硬事件**。
4. **【持仓】IBKR** · Finnhub 本窗 0 条。Google News 有 FinanceFeeds 称 Interactive Brokers 向 9 个国家开放 Anthropic IPO，本档 Interactive Brokers 投资者关系 / 新闻页未见对应官方稿，**未核到、不够抬**。本窗无新 8-K。Finnhub 约 09:43 ET 报 **$80.26（−1.87%）**。→ **不够抬**。

#### 选股 / 关注命中（摘要）

5. **【选股】NVDA** · **续，不升格**：官方 8-K 首席执行官更迭已在 11/12 第一档 SHORT。本窗多为人事余波、员工/马斯克请愿黄仁勋回归的媒体稿，以及本周将出的财报预热（媒体口径周二盘后）；商务部规则对算力出口的影响记在宏观，不以英伟达单独升格。Finnhub 约 09:43 ET 报 **$162.04（−0.50%）**，盘中低见约 $158.11。财报尚未公布，不预判。
6. **【选股】AMD** · EDGAR 本窗 **8-K/A Item 3.02**，Accepted 约 **09:12 ET**（[index](https://www.sec.gov/Archives/edgar/data/2488/000119312526462340/0001193125-26-462340-index.htm)）。修订 9/28 原 8-K：收购 World Labs Technologies 已于 **11/13** 交割，向原股东发行合计 **14,978,322** 股普通股；交易对价此前披露约为 **82 亿美元**股票，股数按交割前十日成交量加权均价计算，当时未知。这是已披露收购的交割后股份定数修订，不是本窗新交易公告，**只记不抬**。
7. **【选股】JNJ** · 强生官网 / BusinessWire 宣布达成协议，收购 Ollin Biosciences：预付款 **22 亿美元**，另有监管和销售里程碑最高约 **11.25 亿美元**；预期 2026 年底前交割，尚待监管批准。公司还将与黑石生命科学达成开发资助协议，黑石将在多年内向强生支付合计 **7.5 亿美元**，用于资助 OLN324 的 III 期开发。CNBC 稿刊出约 **08:29 ET**（RSS 约 08:51 ET），时间落在盘前终点前后；盘前档未记，本档补记。选股并购入库，**不抬持仓**。
8. **【选股】MU / TSM / SNDK / NBIS / DELL 等**：开盘普遍偏弱，见宏观价量条；新闻多为英伟达人事/财报与商务部规则的板块跟进，无持仓级官方硬事件。WMT 任命 Creed 入董事会已在盘前用 8-K 记下，**续**。
9. 关注列表本档**暂不可用**；上次成功读取 watch=NOK，见持仓条。

### SEC EDGAR（11/16 08:40 ET – 约 09:45 ET）

- **持仓：IBKR / INTC / NOK / SPCX 本窗 0**
- **AMD 8-K/A** Item 3.02 · 11/16 09:12 ET（World Labs 交割后股份定数，见上）
- 例行：**JPM 424B2** 两份（09:23 ET 定价补充、09:38 ET 预定价补充）

### 行情样本（Finnhub quote，约 09:43 ET；相对周五收盘。Yahoo chart 本档 403，无现金股指 / 期货 / VIX / TNX 取样）

| 标的 | 最新 | 涨跌幅 | 日内高/低 |
|------|------|--------|-----------|
| IBKR | 80.26 | −1.87% | 80.83 / 79.50 |
| INTC | 56.50 | −5.30% | 57.03 / 55.57 |
| NOK | 7.92 | −1.86% | 7.93 / 7.83 |
| SPCX | 139.19 | +0.06% | 139.85 / 136.91 |
| DIA | 521.79 | −0.26% | 523.09 / 520.99 |
| SPY | 748.61 | −0.76% | 751.00 / 746.65 |
| QQQ | 670.30 | −1.41% | 672.93 / 666.60 |
| NVDA | 162.04 | −0.50% | 163.20 / 158.11 |
| AMD | 523.99 | −1.89% | 524.71 / 502.22 |
| USO | 142.37 | −2.21% | 144.02 / 142.01 |

### 结论与推送

- `material_new_holding_event` = **false**（持仓四只本窗无发行人 8-K / 官方声明；英特尔新闻室为产品与观点稿，不够抬；股东诉讼仍为媒体报道；SPCX 为 Starship 媒体续、竞品误挂与未核到的三星报道；IBKR Anthropic IPO 媒体稿未见官网；价量单独不够抬。）
- `major_macro` = **true**（商务部 BIS 今日发布临时最终规则，官方新闻稿 + RIN 0694-AK50 展示稿已核：限制向为 D:5 / 澳门总部公司远程提供大量算力的海外数据中心转移先进半导体，并对印尼、马来西亚、新加坡、泰国、巴西增设许可，同时正式废止人工智能扩散规则。生效日为联邦公报刊登日，展示稿尚未填具体日期。帝国调查 / PPI / 巴尔讲稿 / 价量均不另抬。）
- `should_push_user` = **true**（**SHORT**：重大宏观官方规章；持仓无新的公司硬事件。文字+语音短推峰哥。）

---

生成：2026-11-16 22:4x HKT · #134 盘中新闻（定时·第一档·部分降级·MacBook与Mac mini均离线·持仓快照·关注暂不可用·Finnhub 67/67·EDGAR 67/67·SHORT·BIS 临时最终规则抬为 major_macro） · 只读
