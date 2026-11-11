# 盘中新闻 · 2026-11-11（#134 · 模式：盘中定时 · 部分降级）

接上档盘前：`premarket_news` ≈ **2026-11-10 14:40 – 2026-11-11 约 08:45 ET**；报告 `reports/2026-11-11/premarket-news.md`（commit `d547ca9`；state tip `a86f596`；**SILENT** · 十月 CPI 已于 11/10 盘前 SHORT，本档不另抬；Hegseth 众议院 roll call 317 以 211–204 交付委员会已记、不升格；持仓四只本窗 EDGAR 0；Goolsbee PBS 访谈已附在 CPI 条下；CRWV 三季报为选股业绩；SINGULUS 供货合同无 SPCX 8-K；Flight 15 / Harrison / Qualcomm / Starbase / NFP / 选举 / NVDA 调查均为续）。本档为今日**第一档**盘中（新建 `intraday-news.md`）。

## 盘中 · 2026-11-11 约 09:35 ET（22:35 HKT Wed Nov 11）· 定时 · 盘中新闻 · 第一档

模式：**盘中新闻 · 定时**（#134 · 部分降级；今日**第一档**盘中；slot=`first ~09:35 ET / 22:35 HKT`；触发 UTC `2026-11-11T14:35:12.170Z`；接盘前终点 ≈ **08:45 ET**；**OBS-038 同日第一档盘中旗标**（盘前 **SILENT**：十月 CPI 已于 11/10 盘前 SHORT，本档一律标「续」，不把盘前正文当本窗新发现；Goolsbee / Waller / Logan / Paulson、非农、选举、Hegseth 表决结果、NVDA 董事会调查、Qualcomm、$40B、Starbase 约 $24B、Harrison 8-K、INTC 财报/Classiq、NOK Moody·激励计划、IBKR 10-Q、SINGULUS 供应商公告、Flight 15 周五窗口、油价/中东、Anthropic IPO、CRWV 选股三季报本档一律标「续」；开盘价量 / 芯片反弹 / 期指与 VIX 对 CoreWeave 业绩的即时反应 alone 不够再抬）；OBS-036：相对 :34 档**几乎卡点**（触发 14:35:12Z ≈ 09:35:12 ET，约 **+1 分钟**），只记**勿改 cron**；本窗条目均重新拉源判定；**退伍军人节**：纽交所/纳斯达克正常开市，债券市场休市，本日无美国宏观数据、无美联储讲者）
时间窗（美东）：**2026-11-11 08:45 – 约 09:35 ET**（港时约 21:45 – 22:35 HKT；公开源过滤至约 09:50 ET；EDGAR 过滤至约 10:00 ET；EST UTC−5）
行情状态：RTH 已开约 5 分钟（触发时）；Yahoo chart 股票取样约 **09:36 ET / 22:36 HKT**，股指期货约 **09:26 ET**，10 年期美债与 VIX 约 **09:21 ET**。Yahoo 未返回 `marketState` 字段，但成交量与日内高低说明已进入常规交易。开盘方向与盘前期指一致：纳指与标普走高、道指近乎平开，科技/芯片随 CoreWeave 三季报反弹；因债券市场休市，Yahoo `^TNX` 约 **4.998%**（成交量 0，高低同价）**不能当成常规现券场内成交**。

数据源状态：
- ❌ **MacBook 离线**（`6720f21c-…` ListMachines `connected=false`）
- ❌ **Mac mini 离线**（`072d4fa3-…` ListMachines `connected=false`）→ 默认现役 HMAC/Gateway **不可达**；**不要硬连**
- 持仓：无 live positions → 回退 **2026-10-10 05:07 HKT 快照**（明确标注）
- 选股：沿用 GitHub main `restart/engine/config/stock_picks.json` **64**（盘前档已核对，`generated_at` 2026-10-04）；universe unique **67**
- Finnhub ✅（盒子已有 `/tmp/finnhub_key.txt`，未把密钥拷出，本档未能从离线机器重取钥匙串）：company-news **67/67**、fail 0（初拉 66/67，WAL 一次 SSL 中断后已补拉成功，窗内 0；另有 429 补拉：VST / WMT / WPM / XEL）；calls **85**；本窗命中 **18**；持仓窗内 **3**（SPCX 3 / INTC 0 / IBKR 0 / NOK 0）；general **2**
- SEC EDGAR ✅：Accepted（ET）过滤本窗 **08:45 – 约 10:00 ET**，**67/67 读取成功**，本窗命中 **0**；**持仓四标的 0**
- 公开 RSS ✅：CNBC Top **9** / Economy **0** / Markets **0** / Tech **2**；**Fed press_all 0**、**press_monetary 0**
- 补充 ✅：Yahoo 个股 RSS、Google News RSS、Yahoo chart 报价；WebSearch（Reuters / Investing.com / Yahoo / BLS 11 月日历 / MNI / Kiplinger 开盘与退伍军人节日历；INTC 开盘走强为芯片板块跟涨，未见公司 8-K）
- 关注：本档两机离线，未能重读 `/assistant/v1/watchlist` → **关注列表暂不可用**（上次成功读取 11/10 05:11 HKT：面板 follow 空，watch=NOK；NOK 已在持仓）
- 失败 / 降级：MacBook、Mac mini 均离线 → 无 live positions；持仓快照回退；关注本档暂不可用。`BRK.B` Yahoo chart 404（应用 `BRK-B`）。Yahoo / Google News 中 AEP 一条连接中断，不影响股票池主计数。

股票池：去重 **67**（持仓 4 快照 + 选股 64 + 关注上次读取 NOK）。

| 来源 | 读取位置 | 状态 | 标的 |
|---|---|---|---|
| 持仓·股票 | MacBook、Mac mini 均离线；沿用 10/10 05:07 HKT 快照 | ⚠️ 快照 | IBKR（3.5761）、INTC（401）、NOK（11,010）、SPCX（1） |
| 选股 | GitHub main stock_picks.json（盘前已核 64） | ✅ 64 | （略，同盘前） |
| 关注·面板/峰哥 | 本档未能重读；上次成功读取 follow 空、watch=NOK | ⚠️ 暂不可用 | 上次：NOK |

标记：<span style="color:red">**【持仓】**</span> = 股票持仓；**【选股】/【关注】** = 名单命中。只列事实与来源，不写买卖建议。盘前已写、以及 11/10 已 SHORT 的十月 CPI 等已标续事件，本档一律标「续」。

### 1. 宏观
1. **十月 CPI = 续（11/10 盘前已抬并短推，本档不另抬）**：BLS USDL-26-1685（季调整体环比 **+0.4%**、核心 **+0.3%**，均高过共识约 0.1 个百分点）已于 **11/10 盘前 SHORT**。本窗无新的官方通胀打印。[BLS 11 月日历](https://www.bls.gov/schedule/2026/11_sched_list.htm) 将 11/11 标为退伍军人节、本日无发布；周五 **11/13 08:30 ET** 十月 PPI 仍是日历项。CNBC 约 **09:24 ET**「Fed's Goolsbee calls inflation report 'borderline disturbing'…」是盘前已记的同一场 PBS 访谈再报（盘前约 08:16–08:29 ET 已附在 CPI 条下），与 Waller / Logan / Paulson 同属已公布读数的官员表态，**不单独再抬**。GNews 约 09:26–09:30 ET 把「加息押注」写成 CPI 后的市场复述，不是新 FOMC。→ **续，不另抬 major_macro**。
2. **开盘：纳指与标普走高、道指近乎持平；科技/芯片随 CoreWeave 业绩反弹（价量；不抬）**：Yahoo 约 **09:36 ET**：道指 **52165.77（−0.13%）**、标普 **7584.55（+0.85%）**、纳指 **25430.51（+1.45%）**。期货约 **09:26 ET**：YM=F **52426（+0.21%）**、ES=F **7616.75（+0.96%）**、NQ=F **28376.75（+1.95%）**，与盘前约 08:29 ET 样本（YM **52457 / +0.27%**、ES **7616.25 / +0.95%**、NQ **28378 / +1.95%**）方向和幅度接近。VIX 约 **09:21 ET** 报 **18.33（−5.81%）**。Reuters 约 08:52 ET、CNBC 约 09:32 ET 将走强主要归因于 CoreWeave 三季报后的 AI/科技反弹（见选股）。→ **开盘价量是盘前期指已给出的方向落地，alone 不够再抬 major_macro**。
3. **退伍军人节日历与债市休市（不抬）**：纽交所/纳斯达克正常开市；债券市场按 SIFMA 休市；BLS / MNI / Kiplinger 均称**本日无美国宏观数据、无美联储讲者、无国债拍卖**。Yahoo `^TNX` 约 **4.998（+0.30%）**，成交量 0、高低同价，与盘前约 08:24 ET 读数相同，**不能当成常规现券场内成交**。Fed Monetary / press_all 本窗 **0**。不是新 FOMC。下一次议息日历仍为 12 月 8–9 日。
4. **十月非农超预期 = 续（不另抬）**：已于 **11/06 盘前 SHORT**（+165k）。本窗无新的 BLS 就业报告。
5. **中期选举结果叙事 = 续（不另抬）**：已于 **11/04 盘前抬 major_macro 并 PUSH**。本窗 CNBC 约 **09:34 ET** 有 CoreWeave CEO 称中期选举后的「new political reality」不会放慢扩产，属选股业绩跟进，不是新的选举结果。Hegseth 弹劾决议已在盘前按众议院书记官 Roll Call 317（11/10 18:02 ET，211–204 动议交付委员会）记入、不升格；本窗 GNews 多为未投票议员名单等颜色稿。→ **续，不另抬**。
6. **英伟达董事会调查 CEO 黄仁勋（续；记入选股，不升格宏观）**：11/08 起已多次写入；独董声明留聘 Wachtell 已在 11/10 第六档补记。本窗是同题开盘反弹：CNBC 约 **09:35 ET**「Nvidia shares rebound… ahead of earnings」；Yahoo / Barron's / Fast Company 约 09:26–09:30 ET 写反弹与 Dan Ives 称若撤换黄仁勋或抹去约 **$1.2 万亿**市值的评论；另有约 09:15 ET「售芯片给黑名单中国大学」的报道跟进。Yahoo 约 **NVDA 173.87（+3.01%）**，成交约 **4303 万**，日内约 **172.50–174.93**（周二收约 **$168.80 / −5.53%**）。Baird 下调等盘前已旁注。→ **续（盘前已记入选股）；开盘价量与同题加深 alone 不够再抬；不升格 major_macro**。
7. **油价 / 中东（续；不抬）**：Yahoo 约 **09:26 ET**：WTI **87.06（+1.19%）**、Brent **92.63（+1.25%）**，略低于盘前约 08:29 ET 的 **87.37 / 92.97**，仍是盘前已写的反弹（伊朗核材料不外运、霍尔木兹航运风险等叙事）。Newsquawk 开盘综述提到伊朗官员放话若再遭袭击将打击更远美军基地，仍属同题跟进，**未见已落地的停火协议或新的大规模军事行动硬政策**。→ **同题价量，不够再抬**。
8. **Anthropic IPO 需求 / 估值传闻 = 续（不抬宏观）**：盘前已记定价区间约 $70–$78、或于 11/19 上市。本窗 Yahoo / Bloomberg 转述约 **08:56 ET** 称认购倍数超过可售股份，约 09:13 ET 有估值或升至约 **$1.5 万亿**的市场传闻。公司不在股票池，仅作 AI 板块背景；部分稿被误挂到 SPCX RSS。→ **续，不抬宏观**。

### 2. 公司（与股票池求交）

#### 持仓命中
1. <span style="color:red">**【持仓】SPCX**</span>（亦在选股；快照 1 股）· **续：Flight 15 日历再述 + 软稿/误挂；不够抬**。
   - **价量**：Yahoo 约 **143.24（+0.10%）** vs 周二收 **$143.09**；成交约 **1603 万**，日内约 **142.82–145.16**。
   - **媒体**：Finnhub/Yahoo 约 **08:50 ET**「Elon Musk Aims for Historic 'Double Catch' Friday」与盘前已写的 Flight 15 日历为同一件事（公司更新：周五 **11/13 17:45 ET** 在得州 Starbase 开启 75 分钟窗口，计划部署 26 颗 Starlink V3，并测试塔臂回收 Super Heavy V3 与上层级）→ **日历再述，不是新 8-K**。约 **08:45 ET**「Musk’s Companies Will Face Intense Democrat Scrutiny…」为中期选举后的分析软稿（亦挂 TSLA）。约 **08:56 ET** Anthropic IPO 需求稿、约 09:24 ET OpenAI 营收视频、约 09:00 ET Neo 任命稿为**误挂**。Qualcomm Dragonwing / Starbase 约 $24B / Harrison 8-K（11/06 16:15 ET）/ SINGULUS 供应商官网公告 = **续**。
   - **EDGAR**：本窗持仓 **0**。Finnhub 持仓窗内 **3**（上述日历再述、软稿与误挂）。→ **价量 / 日历再述 / 软稿 alone 不够再抬 material_new**。
2. <span style="color:red">**【持仓】INTC**</span>（快照 401 股）· **板块跟涨；无公司硬新闻；不够抬**。
   - **价量**：Yahoo 约 **61.515（+5.82%）** vs 周二收 **$58.13**；成交约 **1427 万**，日内约 **61.44–62.24**。
   - **媒体**：Finnhub company-news、Yahoo RSS、Google News 本窗 **0**。Investing.com / Yahoo 开盘综述把英特尔约 **+6%** 的盘前/开盘走强，写成 CoreWeave 上调指引后的芯片板块跟涨（同期 MU、AMD、AMAT、SNDK、TSM 亦走强），**未见英特尔 8-K、IR 成交稿或新的监管行动**。Q3 盘后财报 / Classiq = **续**。
   - **EDGAR**：本窗持仓 **0**。→ **开盘价量 + 板块跟涨不够再抬 material_new**。
3. <span style="color:red">**【持仓】NOK**</span>（亦在关注上次名单；快照 11,010 股）· **续：价量，无新稿**。
   - Yahoo 约 **8.445（+2.43%）** vs 周二收 **$8.245**；成交约 **844 万**，日内约 **8.425–8.529**。Yahoo RSS / Finnhub company-news / GNews 本窗 **0**。Moody / AI-RAN / 激励计划 6-K = **续**。无新 6-K/硬申报 → **价量 alone 不够抬**。
4. <span style="color:red">**【持仓】IBKR**</span>（快照 3.5761 股）· Yahoo 约 **80.14（+3.29%）** vs 周二收 **$77.59**；成交约 **33.8 万**，日内约 **79.68–80.81**。本窗 Yahoo/GNews/Finnhub **0**；10-Q / 十月经纪指标盘前已标续。未见新 8-K → **价量 alone 不够抬 material_new**。

#### 选股 / 关注命中（摘要）
5. **【选股】CRWV** · 盘前已写三季报 8-K（11/10 16:05 ET）及指引上调；本窗是开盘价量与管理层跟进。Yahoo 约 **54.536（+11.91%）**，成交约 **2666 万**，日内约 **53.81–57.40**（周二收 **$48.73**）。CNBC 约 **09:32–09:34 ET** 称纳指走强由 CoreWeave 领涨，并引 CEO 称中期选举后的政治环境不会放慢扩产。本窗**无新的 CRWV 申报**（EDGAR 本窗 0）。→ **选股业绩的开盘反应，不抬持仓、不升格宏观**。
6. **【选股】NVDA** · 开盘约 **+3.01%**（见宏观第 6 条）。调查、国会听证不确定性、Baird 下调与 Ives 评论均为同题；**不抬持仓 material，不升格 major_macro**。其他芯片/科技（Yahoo 约 09:36 ET）：AMD **+3.19%**、AMAT **+4.19%**、MU **+5.90%**、SNDK **+8.02%**、TSM **+4.01%**、QCOM **+2.04%**、SOXL **+12.11%**、MSFT **−0.16%**、META **+0.61%**、AMZN **+0.81%**、GOOGL **+1.38%**、AAPL **+0.85%**、TSLA **+2.64%**、GEV **+2.83%**、NBIS **+11.99%**。
7. **【选股】NBIS** · 开盘约 **+11.99%**，媒体多将其写成 CoreWeave 业绩后的同类云厂商联动；另有待公布的三季报日历项。本窗无新 8-K。
8. **【选股】DELL** · 约 09:00 ET 有阿拉巴马州高性能计算中心、以及与 KIOXIA 单机柜对象存储的产品公关，不是 8-K。
9. **【选股】MU / SNDK / AMAT / TSM** · 均为芯片板块跟涨与分析软稿（CoreWeave 后的存储/设备反弹；AMAT「产量翻倍」访谈为软稿）。TSMC 董事会 6-K 已在盘前补记。
10. **【选股】CVX / XOM / NEM** · 约 09:32 ET 有「通胀高于 3%、能源股息」软稿；NEM 约 08:56 ET「金矿股随金价反弹」为板块稿。XOM **+0.22%**、CVX **+0.17%**，与油价小幅反弹方向一致。
11. **关注**：本档列表**暂不可用**；NOK 见持仓条。

### SEC EDGAR（11/11 08:45 ET – 约 10:00 ET）
- 读取：**67/67** 成功；miss=0；err=0
- 本窗命中：**0**
- **持仓四标的（IBKR/INTC/NOK/SPCX）新申报：0**
- 盘前已列的申报 acceptance 均在本窗之前（CRWV 8-K、COST 8-K、LITE 425、SO S-3ASR、B 6-K、JPM 424B 等）→ **不重复计入本窗命中**

### 行情样本（Yahoo chart：股票约 09:36 ET；期货约 09:26 ET；TNX/VIX 约 09:21 ET）
| 标的 | 价格 | 涨跌% |
|------|------|------|
| IBKR | 80.14 | +3.29 |
| INTC | 61.515 | +5.82 |
| NOK | 8.445 | +2.43 |
| SPCX | 143.24 | +0.10 |
| ^DJI | 52165.77 | −0.13 |
| ^GSPC | 7584.55 | +0.85 |
| ^IXIC | 25430.506 | +1.45 |
| NVDA | 173.87 | +3.01 |
| CRWV | 54.536 | +11.91 |
| ^VIX | 18.33 | −5.81 |
| ^TNX | 4.998 | +0.30 |
| CL=F | 87.06 | +1.19 |
| BZ=F | 92.63 | +1.25 |

注：`^TNX` 在债市休市背景下只作参考（成交量 0）。YM=F **52426（+0.21%）**、ES=F **7616.75（+0.96%）**、NQ=F **28376.75（+1.95%）**。

### 判定
- `material_new_holding_event` = **false**（持仓四只本窗 EDGAR 0；无新 8-K / 成交确认 / 监管行动。SPCX 仅为 Flight 15 日历再述与软稿/误挂；INTC / IBKR / NOK 的开盘涨幅是价量或板块跟涨，不够抬）
- `major_macro` = **false**（本日无美国官方打印、无新 FOMC；十月 CPI 已于 11/10 盘前抬过并短推，Goolsbee 再报不另抬。NFP / 选举 / Hegseth 表决结果 / NVDA 调查 / 油价 / Anthropic IPO / CRWV 选股业绩的开盘价量均为续）
- 短推：**SILENT**（无新的持仓硬命中，亦无本窗新的重大宏观）

生成：2026-11-11 约 22:4x HKT · #134 盘中新闻（定时·第一档·部分降级·两机离线·持仓快照·关注暂不可用·Finnhub 67/67·EDGAR 67/67·SILENT） · 只读
