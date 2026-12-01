# 盘前新闻（持仓+选股+关注）· 2026-12-01 周二（常规完整交易日）

> 降级说明：ListMachines 约 21:39 HKT 再查：Mac mini（machineId 072d4fa3-…）**离线**，MacBook（machineId 6720f21c-…）**离线**，iPhone Duo 离线。**不要硬连**。合天引擎 Gateway 与 HMAC 助手脚本本档均未能现场读取。持仓股数沿用 **2026-10-10 05:07 HKT** 快照（IBKR 3.5761 / INTC 401 / NOK 11010 / SPCX 1，STK；无期权行）；**不能把读不到的实盘持仓当成已清仓**；快照后若有成交，股数可能不准。选股 64 只为本地副本（generated_at 2026-10-04T21:09:08+08:00，sha256 dad4b148699bfd8cf231ba7a05257e34f2fe761fb0edb6b197fbc082f4860a40，data_as_of 2026-10-02），**本档未现场复核**。Mac mini 35 只名单（sha256 76bec485…）**不用**。关注列表 **暂不可用**；不以 11/25 05:20 HKT 缓存（watch=NOK）当作本档已读，亦不计入新票。股票池去重 **67**（4 持仓 + 64 选股 − 重叠 SPCX）。Finnhub：**本档无密钥文件**（/tmp/finnhub_key.txt 不存在；三台离线，未从钥匙串恢复），**未跑** company-news / general / quote，不伪造计数。Yahoo 1 分钟 includePrePost（BRK.B 按 BRK-B）符号 **78/78**（GC=F 本档无有效价，不编造）。个股 regularMarketPrice 仍为周一官方收盘；本档**有**周二盘前 1 分钟成交（持仓四只均有），Yahoo preMarketPrice 字段多为空，**以周二 1 分钟盘前棒为准，不能把周一收盘或周一盘后 last 写成今日盘前**。指数现价仍停在周一官方收，无周二盘前 1 分钟棒。EDGAR **67/67**，命中 66，持仓 1（NOK 6-K，2027 年财务日历，例行，只记不抬）。官方页主脚本合计 **200×47、403×15、404×29、500×1**（含 Bowman 证词页 200）；另补 Nokia 官网三份稿均为 200、6-K 正文 200。CNBC 12/01 live / 日页本档 **404**（改用 RSS；11/30 live 页本档 200）。spacex.com / updates 本档 **403**，IR 列表 / press-releases / Trump Account 详情页 **404**，IR 首页 200（与上一档文本差仅在订阅表单校验/验证码报错，**不是新的 IR 稿**）。FCC 头条、DA-26-1273 PDF 与声明页本档均 **403**，不把 403 当成新节点。newsroom.intel.com 403；intel.com 新闻稿列表 200，可见最新仍为 11/23。Nokia 新闻室列表页 404，但具名稿可取。IBKR press 404。BLS 假期/就业日程、商务部新闻、普查页 403。BEA 新闻稿索引页仍 404。联邦公报 Public Inspection 带 [is] 的 12/01 路径仍为 500；available_on=2026-12-01（不带 [is]）为 200 且 **count=0**；available_on=2026-11-30 为 200、**count=50**（上一档区间为 46）。本窗无新的持仓硬事件、无新的重大官方宏观打印，故 **SILENT**。

模式：**盘前新闻**（定时 Mon–Fri 美东 08:35，OBS-036 / SUG-021，峰哥 2026-10-25 定；timing exact / lateMinutes 0）· 运行时刻 2026-12-01 21:38 HKT / 08:38 ET
触发：2026-12-01T13:38:39.869Z ≈ 08:38:39 ET / 21:38:39 HKT，较 08:35 约晚 **3 分 40 秒**，仍在盘前卡点附近（SUG-021 约 08:37 ET、+2min 为已知延迟），**OBS-036 勿改 cron**。
窗口：11/30 约 **17:00 ET → 12/01 约 08:38/08:50 ET**（上一档收盘后区间 run1201e 新闻窗约终于 17:00 ET 11/30；触发 08:38:39 ET，抓取约 08:42 ET 起，脚本截止 08:50 ET；已报事项标续，不重抬）。
行情口径：**2026-12-01 周二为常规完整交易日，不是休市，也不是提前收盘日**。官方日历再核：[NYSE hours-calendars](https://www.nyse.com/markets/hours-calendars) 与 [Nasdaq 假期表](https://www.nasdaq.com/market-activity/stock-market-holiday-schedule) 页面文本哈希与 12/01 区间档相同：Thanksgiving **11/26** 休市；**11/27** 提前于 **1:00 p.m. ET** 收盘；表中无 11/30 或 12/01 假期。对照周一 2026-11-30 常规收盘（与区间档一致）：IBKR **79.05（+1.05%）**、INTC **59.20（+3.14%）**、NOK **7.91（+4.29%）**、SPCX **137.92（+3.24%）**。周一盘后 last（不是今日盘前）：IBKR 79.0283（18:06 ET）、INTC 59.08（19:59 ET）、NOK 7.92（19:58 ET）、SPCX 136.84（19:59 ET）。**周二盘前 1 分钟**（抓取约 08:42 ET）：IBKR **80.7669**（08:40 ET，相对周一收约 **+2.17%**）、INTC **60.22**（08:42 ET，约 **+1.72%**）、NOK **8.0493**（08:42 ET，约 **+1.76%**）、SPCX **138.8423**（08:42 ET，约 **+0.67%**）。指数现价仍停在周一官方收：道指 **50823.73（+0.10%）**，标普 500 **7344.73（+0.65%）**，纳斯达克综指 **24479.21（+1.45%）**，无周二盘前 1 分钟棒。股指期货用约 **08:32 ET 12/01** 的 regularMarketPrice（不以 11/30 23:58 ET 夜盘当成今日价）：YM=F **50899（+0.09%，prev 50851）**，ES=F **7384.00（+0.45%，prev 7351）**，NQ=F **27246.25（+0.54%，prev 27100.5）**。十年期美债收益率约 08:27 ET **5.000%**（相对 prev 4.923 约 **+1.56%**；周一官方收 4.923%）。WTI **84.85（+2.97%，prev 82.40）**、布伦特 **90.79（+3.22%，prev 87.96）**，约 08:32 ET；周一官方收 WTI 82.64、布伦特 88.19（区间档已注明布伦特日K质量，此处涨跌以 Yahoo prev 为准，不把修订前后的日线分母混用）。VIX 约 08:27 ET **20.90**（相对 prev 21.96 约 **−4.83%**；周一官方收 21.68）。期货 / VIX / 油价为隔夜波动，**不是周二股票日K，不够抬**。区间分析可按既有口径手动重跑，本档只做盘前新闻。

上一档：reports/2026-12-01/intraday-range.md 收盘后区间（基于 11/30 周一常规收盘·供 12/01 周二，**SILENT**；报告 commit 928cf5e；state body 0a01714；tip body a3e9a6a；tip 9973f43；tip record 9e072ec）。上一盘前：reports/2026-11-30/premarket-news.md **SILENT**（commit cccb5c8）。11/30 盘中第六档/末档：reports/2026-11-30/intraday-news.md **SILENT**（commit 157dfc4；window 13:35/13:38–约 14:38/14:39 ET，脚本截止 14:50 ET）。本窗已报事项标续，无新的抬升节点。

## 股票池（universe = 持仓 + 选股 + 关注，去重）

| 来源 | 读取位置 | 状态 | 数量 | 标的 |
|---|---|---|---:|---|
| 持仓 | Mac mini、MacBook 本档均离线，未读 Gateway / HMAC；沿用快照 2026-10-10 05:07 HKT（STK；无期权行）；空结果不当清仓、不硬连 | 降级·快照 | 4 | IBKR, INTC, NOK, SPCX |
| 选股 | 本地 64 只副本（sha256 dad4b148…，generated_at 2026-10-04），本档未现场复核 | 本地副本 | 64 | 见既有名单 |
| 关注 | 三台离线，HMAC 关注列表本档不可读；不以 11/25 05:20 HKT 缓存当作本档已读 | **暂不可用** | — | — |
| **去重合计** | — | — | **67** | 重叠：持仓∩选股 SPCX；关注不可用，不计入新票 |

---

## 1. 宏观（本窗；官方节点优先）

- **交易日历（官方再核，写入口径而非短推）**：[NYSE hours-calendars](https://www.nyse.com/markets/hours-calendars) 与 [Nasdaq 假期表](https://www.nasdaq.com/market-activity/stock-market-holiday-schedule) 再确认 Thursday, November 26, 2026 感恩节休市；Friday, November 27, 2026 提前于 1:00 p.m. ET 收盘（合资格期权 1:15 p.m.）。表中无 11/30 或 12/01 假期。今日为常规完整交易日，是已知日历，**不够抬**。
- **【标续，不重抬】美国经济分析局：10 月 PCE 与 2026 年三季度 GDP 第二次估值**。已在 11/25 盘前 SHORT。本档 PCE 官网稿 200；GDP 二次估值页本档 **404**（上一盘前曾 200），不把 404 当成新印发或撤回。未见本窗新印发。**续、不重抬**。
- **【标续，不重抬】亚特兰大联储 GDPNow**：官网专页仍给出 **2026:Q4 现估值 2.9%**，**Updated: November 25, 2026**，下次 **December 01, 2026**。去 token 后整页文本哈希与 11/30 第六档、12/01 区间档相同，**本档 08:38 ET 尚无新打印点**。这是模型现估值，不是联储或 FOMC 的官方预测。官网写明今日为下次更新日期，通常在制造业 ISM 等数据发布后数小时内更新；本档盘前快照未见新值。**标续、不重抬**。盘中若出现新打印点，可按既有口径重跑。
- **【本窗新官方节点，只记不抬】联储副主席 Bowman 监管证词**：理事会 speeches RSS 于 **11/30 17:00 ET** 刊出 [Testimony by Vice Chair for Supervision Bowman on supervision and regulation](https://www.federalreserve.gov/newsevents/testimony/bowman20261201a.htm)（页末 Last Update: December 01, 2026；证词页本档 200）。[12 月官方日历](https://www.federalreserve.gov/newsevents/2026-december.htm) 写明今日 **10:00 a.m.**，众议院金融服务委员会 Hearing on Oversight of Prudential Regulators。准备稿主题为监管现代化：社区银行与门槛、9/30 已定稿的压力测试规则、Starling 对 SVB 倒闭的第二份评估（稿称「昨天」发布，即 11/30）、监管职能重组、CAMELS / Regulation O、GENIUS Act 稳定币提案（9/24 已征求意见），并写「我们预计不久将完成 Basel III 提案与 GSIB 附加资本框架」。这是监管职能证词与已有规则/评估的进展说明，**不是利率决议、也不是新的宏观数据印发**；「不久将完成」是前瞻表述，不是已公布的最终规则。**只记、不抬 major_macro**。今日 10:00 ET 听证与问答尚未发生，列为盘中突发提示。
- **【标续，不重抬】USTR 11/25 官网稿**（14 个经济体 301、巴西 301、中美 Board of Trade 农业工作组）。本档新闻列表哈希与 12/01 区间档相同，可见最新仍为 11/25，**未见本窗新稿**。
- **联储官网**：本窗 Fed press_all / monetary RSS **0** 条；11/30 与 12/01 货币政策/其他/执法/bcreg 新闻稿探测均为 **404**。最新新闻稿仍为 11/25 门槛调整。讲稿/证词本窗仅上述 Bowman 一条。无新的重大官方宏观打印。
- **联邦公报**：12/01 公示 API **count=45**（42 Notice / 3 Proposed Rule；抽样为 FDIC 信息技术检查征求意见、SEC 自律组织通知、NAGPRA 清单、海岸警卫安全区、ATF 执照流程、NOAA 海岸带管理，以及选股侧 NRC 收到 Palisades SMR 建造许可申请等），**不是新的 PCE/利率决议类宏观印发**。11/30 仍为已见的 count=143。Public Inspection 12/01 **count=0**；11/30 available_on **count=50**（上一档区间 46），所列多为 12/01 将刊登的例行 Notice，不够抬。
- **白宫简报厅**：本窗可见 11/30 提名、假期出行/销售综述、第一夫人圣诞布置，以及 Protect America Critical Infrastructure 通稿。均为已有政策/综述页更新，**不是新的官方宏观数据印发**，只记不抬。
- **BLS / 普查 / ISM**：BLS 日程与普查经济指标页本档 **403**，未能用官网再核今日是否印发 ISM 制造业或 JOLTS。媒体日历写今日有制造业 ISM / JOLTS；ISM 官网 PMI 月度页本档 404。**本档 08:38 ET 未见可引用的官方新印发**。若开盘后印发，或 GDPNow 随后更新，盘中可重跑。
- **【标续，不重抬】联储 / CFPB / OCC：2027 年消费信贷与租赁门槛例行调整**（bcreg 11/25 新闻稿，11/30 联邦公报刊登）。已报。**续、不重抬**。

---

## 2. 公司（并集命中标红；持仓优先）

- **续 · SpaceX IR Trump Account**：已 SHORT。本档 IR 详情页 **404**；官方 PDF Last-Modified 仍为 **2026-11-25 19:15:25 GMT**。IR 首页 200，与上一档文本差仅在订阅表单校验/验证码报错，**不是新稿**。**续、不重抬**。
- **续 · FCC DA-26-1273 / Gomez 声明**：已 SHORT / 只记不抬。本档头条、PDF 与声明页均 **403**，不把 403 当成新节点。**续、不重抬**。
- **续 · 媒体所传 Tesla / SpaceX 并购**：本窗仍有第三方稿（估值/溢价/年底协议等）。未见发行人 8-K 或官网硬声明。**续、不重抬，也不把媒体金额当成事实**。
- **续 · 媒体：SpaceX 否认华盛顿邮报有关伊朗使用 Starlink 的报道**：已在 11/30 盘前只记不抬。本窗仍有转述。未见 8-K 或可引用的 SpaceX IR / 官网正文。**续、不重抬**。
- **【持仓·只记不抬】媒体：SpaceX 与 Bloom Energy / 轨道算力**：Yahoo / CNBC 等写 SpaceX 为 AI 数据中心选用 Bloom Energy 燃料电池（有稿称 4.3 GW）、以及 Nvidia 将于明年随 SpaceX 发射太空 GPU 系统。本档未见 SpaceX IR / 8-K。Bloom Energy（BE）在选股名单。**只记媒体标题，不把转述写成已核官方节点，不抬持仓硬事件**。
- **【持仓】SPCX**：本窗 **无 8-K**。官方已报稿与 PDF Last-Modified 未变。周一收 **137.92（+3.24%）**；周一盘后约 19:59 ET **136.84**；**周二盘前**约 08:42 ET **138.8423**（相对周一收约 **+0.67%**）。价量与媒体并购/否认/Bloom 稿不够抬。
- **【持仓】INTC**：本窗 **无 8-K**，持仓 EDGAR 除 NOK 外为 0。新闻稿列表 200，可见最新仍为 **Nov 23, 2026** Participate in Upcoming Investor Conferences；newsroom.intel.com 403。无新的官方稿。周一收 **59.20（+3.14%）**；周一盘后约 19:59 ET **59.08**；**周二盘前**约 08:42 ET **60.22**（约 **+1.72%**）。价量不够抬。
- **【持仓·只记不抬】NOK 6-K / 官网：2027 年财务日历**。[Form 6-K](https://www.sec.gov/Archives/edgar/data/924613/000110465926132970/tm2630981d1_6k.htm) 受理约 **12/01 06:00 ET**（与官网 [Stock Exchange Release，1 December 2026 at 8:00 EET](https://www.nokia.com/newsroom/nokia-corporations-financial-calendar-for-2027/) 一致）：Q4 及 2026 全年报告 **2027-01-28**，Q1 **2027-04-22**，Q2 / 半年报 **2027-07-22**，Q3 **2027-10-21**；2026 年年报计划于 **2027-03-01** 当周发布；2027 年股东大会计划 **2027-04-06**。这是例行财务日历，**不是业绩、指引或交易硬事件，只记、不抬**。
- **【持仓·只记不抬】NOK 官网商业稿（本窗，未另附 6-K）**：（1）[Nokia selected by Neysa to scale AI infrastructure in India](https://www.nokia.com/newsroom/nokia-selected-by-neysa-to-scale-ai-infrastructure-in-india/)（New Delhi，**01 December 2026 | 08:00 AM Europe/Amsterdam ≈ 02:00 ET**）：Neysa 选用 Nokia 为印度 AMD Instinct MI350X GPU 集群提供 AI 网络结构，稿称集群已在孟买运行。（2）[Nokia and NVIDIA validate AI-RAN with T-Mobile](https://www.nokia.com/newsroom/nokia-and-nvidia-validate-ai-ran-for-real-world-physical-ai-applications-with-t-mobile/)（Espoo，**01 December 2026 | 11:00 AM Europe/Amsterdam ≈ 05:00 ET**）：在洛杉矶 Dignity Health Sports Park、T-Mobile 网络上运行 Physical AI 应用（停车运营与 Serve Robotics）。均为商业/产品里程碑官网稿，**不是 8-K / 6-K 硬事件，只记、不抬**。Utility Connect 多年期合同已在 11/30 盘前只记，本档官网稿仍 200，**标续**。
- **【持仓】NOK**：除上述日历 6-K 与两份商业官网稿外，本窗无其他 8-K。关注列表本档暂不可用。周一收 **7.91（+4.29%）**；周一盘后约 19:58 ET **7.92**；**周二盘前**约 08:42 ET **8.0493**（约 **+1.76%**）。价量与例行日历/商业稿不够抬。
- **【持仓】IBKR**：本窗 **无 8-K**，持仓 EDGAR 0。IR 页可见最新仍为 **11/2** 月度经纪指标；press 页 404。未见本窗新官方稿。12/8 高盛会议预告维持已报口径（本档 events 页 404，未能再核列表）。周一收 **79.05（+1.05%）**；周一盘后约 18:06 ET **79.0283**；**周二盘前**约 08:40 ET **80.7669**（约 **+2.17%**）。价量不够抬。

---

## 3. 选股（摘记，不抬持仓）

- EDGAR 本窗 66 条，持仓 1 条为 NOK 例行 6-K（见上）；其余均为选股侧例行文件：JPM 424B2×49、424B3×2、FWP×1、DEFA14A×1（11/30 约 17:00–12/01 约 06:25 ET 定价/初步定价补充及 fact sheet 等）；GOOGL Form 4×6、SNDK Form 4×3、AAPL Form 4×1、XOM Form 4×1、TLN 144×1。不是持仓硬事件，不抬。
- **SMR（选股只记）**：联邦公报 12/01 刊登 NRC「SMR, LLC; Palisades SMR, LLC; Pioneer Units 1 and 2; Receipt of Construction Permit Application」。选股侧只记，不抬持仓。
- **NVDA / 芯片（选股只记）**：周二盘前约 08:42 ET **157.60**（相对周一收 152.55 约 **+3.31%**）。媒体写黄仁勋今日国会听证、以及「特朗普考虑美国政府入股 Nvidia」等转述，均无本窗可引用的官方印发，不抬（NVDA 不在持仓）。AMD 盘前约 439.23（+2.68%），MU 约 703.19（+1.84%），SNDK 约 90.30（+0.52%）。
- **BE / Bloom Energy（选股只记）**：媒体将盘前涨幅与「SpaceX 数据中心订单/许可」挂钩。无 SpaceX IR/8-K 可核，选股侧只记，不抬持仓。

---

## 4. 推送判断

- material_new_holding_event = **false**（持仓四只本窗无发行人 8-K / 可引用的官网新硬声明：NOK 6-K 为 2027 年财务日历，例行只记；Neysa 与 NVIDIA/T-Mobile AI-RAN 为商业/产品官网稿，未另附 6-K，只记不抬；Utility Connect 标续；SpaceX IR Trump Account 与 PDF Last-Modified 未变，已 SHORT，标续；FCC DA-26-1273 本档 403，标续；Tesla/SpaceX 并购、Starlink/伊朗否认、Bloom/轨道算力均为媒体转述，无 IR/8-K；INTC/IBKR 无新官方稿；周二盘前价量不够抬。）
- major_macro = **false**（十月 PCE 与第三季度 GDP 二次估值已 SHORT，标续；GDPNow 2.9% / Updated Nov 25 / Next Dec 01 已 SHORT，本档 08:38 ET 无新打印点；Bowman 10:00 ET 监管证词准备稿为监管进展说明，不是利率决议或宏观数据印发，只记不抬；11/30–12/01 理事会货币政策新闻稿探测为 404，press RSS 0 条；联邦公报 12/01 count=45 为例行 Notice/Proposed Rule，不是 PCE/利率类印发；USTR 301、bcreg 门槛调整标续；周二常规开市为已公布日历；期货、VIX 与油价隔夜波动、白宫综述稿不够抬。）
- should_push_user = **false**（无新的持仓硬事件、无新的重大官方宏观 → **SILENT**，不短推，不向峰哥发「无变化」。）
- wake_parent = **false**
- 盘中突发提示（不构成本档短推）：今日 **10:00 ET** Bowman 众议院听证与问答；媒体日历写今日或有制造业 ISM / JOLTS（BLS 日程页本档 403，未能官网再核）；GDPNow 官网写今日更新，或于相关数据后数小时内给出新打印点。若出现新的官方印发，可按既有口径手动重跑区间或盘中档。本档只做盘前新闻。

---

### 数据源与方法备注

- 触发 2026-12-01T13:38:39.869Z ≈ 08:38:39 ET / 21:38:39 HKT，较 08:35 约晚 3 分 40 秒，**OBS-036 勿改 cron**。
- Finnhub：本档无密钥文件，未跑 company-news / general / quote，不伪造计数。
- EDGAR 抽查（data.sec.gov，17:00 ET 11/30–08:50 ET 12/01，受理时间转到 ET）：持仓 IBKR/INTC/SPCX **0** 条新申报；NOK **1** 条 6-K（2027 年财务日历）。选股侧见上文例行 424B2/FWP/Form 4/144。命中 66 条，读取 67/67。
- 官方抓取主脚本合计 200×47、403×15、404×29、500×1；另补 Nokia 官网三份稿与 6-K 正文均为 200。SpaceX 官方 PDF Last-Modified 未变；GDPNow、NYSE、Nasdaq 假期页 200。Exa 未用。
- 个股周二盘前以 1 分钟 includePrePost 棒为准，不是周一收盘，也不是 IB Gateway 估值；持仓股数为 10/10 快照。BRK.B 按 BRK-B，78/78。GC=F 本档无有效价，不编造。
- PCE/GDP、GDPNow 2.9%、FCC DA-26-1273、SpaceX IR Trump Account、USTR 301、Gomez 声明、bcreg 门槛调整、NOK Utility Connect → 本档标续或维持只记，勿再抬。
- 只读，不下单，不写买卖建议。

---

生成：2026-12-01 约 21:50 HKT · #134 盘前新闻（定时·部分降级·三台离线·持仓快照·关注暂不可用·选股本地副本未现场复核·无 Finnhub·EDGAR 67/67·12/01 周二常规完整交易日·SILENT） · 只读
