# 盘前新闻 · 2026-10-13（#134 · 模式：盘前定时 · 部分降级）

数据时间（美东）：**2026-10-12 15:49 ET – 2026-10-13 约 09:53 ET**（港时 10/13 03:49 – 约 21:53 HKT；例程 21:30 档，实际约 21:53 HKT 触发，美股已于 09:30 ET 开盘）
行情状态：本报告**不取价**。
上次运行：`intraday_news` = 2026-10-12 15:49 ET（ok_degraded，本窗起点）；`intraday_range` = 2026-10-12 21:12 UTC ≈ 10/13 05:12 HKT（ok_degraded）；`premarket_news` 上次 = 2026-10-12 14:09 UTC

数据源状态：
- MacBook ❌ **离线**（`connected:false`）；Mac mini ❌ **离线** → 无法读钥匙串 Finnhub、无法拉引擎持仓/本地选股
- Finnhub ❌ **不可用**（钥匙串 `ibkr-engine.finnhub-api-key` 不可达；本轮 0 次调用）
- SEC EDGAR ✅（盒子，submissions JSON）：10/12 15:49 ET 起申报，**67/67 全部读取成功**；非例行 8-K **4** 份
- 公开 RSS ✅：CNBC Top / Economy / Markets / Tech；Fed press_all（本窗 **0** 条）
- 补充 ✅：Yahoo Finance RSS（持仓+部分选股）、Google News RSS（SpaceX/NOK/INTC/IBKR/UNH/JNJ）、WebSearch 核对财报与交易事实
- 失败 / 降级：持仓非实时（沿用 **2026-10-10 05:07 HKT** 快照）；选股/关注来自上次快照 + GitHub main `restart/engine/config/stock_picks.json`；Finnhub 全缺

股票池（去重 67）：
| 来源 | 读取位置 | 状态 | 标的 |
|---|---|---|---|
| 持仓·股票 | 引擎 positions（本应 MacBook） | ⚠️ 机器离线，沿用 10/10 05:07 HKT 快照 | IBKR（3.5761）、INTC（401）、NOK（11,010）、SPCX（1） |
| 持仓·期权标的 | 同上 | 快照无期权行 | — |
| 选股 | GitHub main / 本地快照 `stock_picks.json` → `stocks` | 降级成功（64） | NVDA AMD TSM AMAT MU SNDK LITE DELL NBIS CRWV MSFT META TSLA SPCX AAPL GOOGL JPM V BRK.B JNJ UNH MRK AMZN WMT XOM CVX CAT NFLX COST COP MPC ZION WAL LLY NEM AEM B AU GFI KGC WPM FNV RGLD SIG SII CEG VST TLN NRG NEE ETR BEP D AEP SO DUK XEL PCG AES OKLO SMR CCJ GEV BE |
| 关注·面板 | `watchlist_panel.json` | 降级：空列表（机器离线无法刷新） | — |
| 关注·峰哥 | `stock_picks.json` → `watchlist` | 降级成功 | NOK |

标记：<span style="color:red">**【持仓】**</span> = 股票持仓；**【选股】/【关注】** = 名单命中。只列事实与来源，不写买卖建议。

---

## 1. 宏观

1. **大行财报日拉开**：摩根大通公布三季报（见公司段）；CNBC 同步直播高盛等银行季报讨论；道指因银行结果走强、存储/硬盘股承压（CNBC Markets / Yahoo 盘中稿）。
2. **存储/芯片抛售加深**：**美光、希捷、西部数据下挫**；CNBC 称「鲜为人知的中国芯片商」引发全球股灾式抛售；韩国 KOSPI 芯片相关走弱外溢（CNBC Tech / Yahoo）。
3. **IMF**：称 AI 热潮抵消部分战争冲击、全球放缓更温和，但警告韧性接近极限；另警告债市收益率可能「无序」飙升、债务与通胀风险上升；世行就业理事会呼吁「危机级」就业支持（CNBC Economy）。
4. **地缘**：报道称伊朗加固核设施、为中期选举后可能遭美打击做准备；中东空域/油市余波仍在（CNBC Top）。
5. **其他宏观观点**：Paul Tudor Jones 称 2027 年股市可能「非常艰难」；**Visa 获北京批准开展银行卡业务**（约 40 年合作后）；Anthropic 警告 AI 模型或很快能在家用设备间自我复制；Elon Musk 向共和党相关团体捐约 2.76 亿美元（中期选举最大已知捐赠者之一）（CNBC）。
6. **联储**：Fed press_all 本窗 **0** 条新稿。

## 2. 公司（与股票池求交）

### 持仓命中
1. <span style="color:red">**【持仓】SPCX**</span>（亦在选股；快照持 1 股）· **Bernstein 下调 AT&T 至 Market Perform**（目标价 25→24），理由是 SpaceX/Starlink 进军宽带与无线、加剧运营商定价与波动压力（CNBC 10/13）。周末至周一：Falcon 9 发射约 27 颗 Starlink；**SpaceX 同意就 AI 安全向纽约市议会作证**（此前收到传票）；T-Mobile 公开反驳 SpaceX「抢客户」叙事；Piper Sandler 因 SpaceX 竞争下调 AST SpaceMobile；Raymond James / Morningstar 等认为 Starlink 对运营商近端威胁被夸大（Google News / Stocktwits / Yahoo）。EDGAR 无 SPCX 新申报。
2. <span style="color:red">**【持仓】INTC**</span>（快照 401 股）· 芯片板块延续下跌：Broadcom/Intel CEO 警告 AI 融资紧缺的评论仍在发酵；Yahoo 稿称 Intel 自 9 月高点回撤约 20%；另有 OCP 2026 上 **Intel GPU D 系列 AI 推理芯片规格**、Crescent Island GPU 相关报道；CEO「中国 AI 模型够用」评论续写。**10/29 财报**临近。EDGAR 无新申报。
3. <span style="color:red">**【持仓】NOK**</span>（亦在关注；快照 11,010 股）· **诺基亚宣布将 Enterprise Campus Edge（ECE，私有无线/工业边缘，约 900 客户）出售给私募 AURELIUS**；预计 **2027 上半年交割**，对价未披露；公司称利于聚焦可差异化长期价值业务；多家称股价因该协议下跌（Nokia 新闻稿 / Reuters / Light Reading / Yahoo）。EDGAR 无新申报。
4. <span style="color:red">**【持仓】IBKR**</span>（3.5761 股）· Deutsche Bank 给予 **Buy、目标价 102 美元** 的报道（德语财经稿）；本窗无重大公司公告。EDGAR 无新申报。

### 选股 / 关注命中（摘要）
5. **【选股】JPM** · **三季报 8-K（Item 2.02）**：净利约 **152–153 亿美元**、稀释 EPS **5.57 美元**（同比约 +6%）；收入约 **501.7 亿美元**（+8%）；净利息收入约 **270 亿美元**（+13%）；另有证券投资净亏损相关调整口径（调整后约 158 亿 / EPS 5.75）；媒体称相对华尔街预期为错失；另发 Item 7.01 补充 8-K；大量 424B2 结构性票据定价补充（SEC EDGAR / 公司 IR / CNBC）。
6. **【选股】UNH** · **三季报 8-K（Item 2.02）**：利润约 41 亿美元量级报道、超预期并**上调全年利润展望**；管理层称控制医疗成本、转机推进（CNBC / Reuters / EDGAR）。
7. **【选股】JNJ** · **三季报 8-K（Item 2.02）**：业绩超预期；**考虑中 2027 年中剥离髋膝业务**；上调盈利指引，制药增长与 MedTech 分化（CNBC / Reuters / WSJ / EDGAR）。
8. **【选股】MU、SNDK** · 存储股领跌：CXMT/中国存储竞争叙事 + 亚洲芯片抛售；分析师亦有「CXMT 威胁被夸大」反方观点（CNBC / Yahoo）。
9. **【选股】MSFT、NVDA** · 微软下一代 **Maia 300** 自研 AI 芯片部署报道、降低对英伟达依赖叙事延续；英伟达中国份额受出口限制下跌至约 34% 等评论（Yahoo / CNBC）。
10. **【选股】AAPL** · 发布 **HomeView** 智能家庭枢纽（屏幕 + Siri AI）、新 Apple TV 4K 等；分析师通话中有 Apple 相关提及（CNBC）。
11. **【选股】META** · 发布 Muse Wonder 等 AI 模型、与 OpenAI 竞争叙事；CFO 称 AI 押注失败后果「很糟」（Yahoo）。
12. **【选股】AMD** · 与 Fermi 信贷支持协议推进德州 AI 基础设施项目，Fermi 股价急涨相关报道（Yahoo）。
13. **【选股】CRWV** · EDGAR **Form 144** 两份（10/13 08:21、08:34 ET）。
14. **【选股】TSM** · 财报前两日因存储恐慌下跌的评论稿；本周仍待财报（Yahoo）。
15. **【关注】NOK** · 见持仓条（ECE 出售）。
16. 其他选股（黄金组、电力/核能、能源 XOM/CVX/COP/MPC、WMT/COST/LLY 等）本窗以宏观/评论稿为主，无集中公司级硬新闻。

### SEC EDGAR（10/12 15:49 ET 起，67/67 读取成功）
- **JPM** **8-K** Item **2.02,9.01** · 10/13 06:30 ET · AccNo `0001628280-26-065582`（三季报）
- **JPM** **8-K** Item **7.01,9.01** · 10/13 09:38 ET · AccNo `0001628280-26-065616`
- **UNH** **8-K** Item **2.02,9.01** · 10/13 06:14 ET · AccNo `0000731766-26-000255`
- **JNJ** **8-K** Item **2.02,9.01** · 10/13 08:12 ET · AccNo `0000200406-26-000189`
- 例行：CRWV Form 144 ×2；JPM 等 424B2/424B3 约 33 份（结构性票据）
- **持仓四标的本窗无 EDGAR 命中**

## 3. 盘中突发提示

- 持仓硬新闻：**NOK 出售 ECE 给 AURELIUS**；**SPCX/Starlink 继续压制电信叙事（Bernstein 下调 AT&T）**；INTC 随芯片抛售；IBKR 仅评级目标价稿。
- 选股财报密集：**JPM / UNH / JNJ** 均已出 8-K；存储（MU/SNDK）与芯片抛售是开盘主线之一。
- **MacBook + Mac mini 均离线**：Finnhub 全缺；持仓仍为 10/10 快照，若此后有成交，持仓段可能过时；机器上线后可补 Finnhub 并重跑。
- 盘中新闻档（约 22:34 HKT / 10:34 ET 起）会继续接这个窗口。

---
来源：SEC EDGAR、CNBC RSS、Fed press RSS、Yahoo Finance RSS、Google News RSS、WebSearch（公司 IR / Reuters）。Finnhub 本轮不可用。只读，不下单，不含买卖建议。
