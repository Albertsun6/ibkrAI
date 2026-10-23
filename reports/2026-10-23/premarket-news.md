# 盘前新闻 · 2026-10-23（#134 · 模式：盘前定时 · 部分降级）

数据时间（美东）：**2026-10-22 15:40 ET – 2026-10-23 约 09:40 ET**（港时 10/23 03:40 – 约 21:40 HKT；SUG-021 美东 08:50 档，本档队列延迟至约 **09:40 ET / 21:40 HKT** 触发；**美股已于 09:30 ET 开盘**，周五）
行情状态：本报告**不取价**（文中价位、涨跌幅均为所引媒体报道或 Public.com 盘前页口径）。
上次运行：`intraday_news` = 2026-10-22T19:40:15Z ≈ 10/22 **15:40 ET**（第六档，**本窗起点 15:40 ET**）；`intraday_range` = 2026-10-23 05:11 HKT 收盘后区间（ok_degraded，已并入其隔夜/收盘要点）；`premarket_news` = 2026-10-22T13:32:32Z（昨盘前）

数据源状态：
- MacBook ❌ **离线**（`6720f21c-…` ListMachines connected=false，21:43 HKT）；Mac mini ✅ **在线**（`072d4fa3-…`）：引擎 **8787 HMAC 可读**（status / positions / watchlist 均 ok），但 Gateway **disconnected**（connectivity_state=disconnected，account_ready=false），`GET /assistant/v1/positions` → **[]**
- Finnhub ❌（钥匙串 `ibkr-engine.finnhub-api-key` 仅在 MacBook；本轮 **跳过** company-news / general）
- SEC EDGAR ✅（盒子，submissions 粗筛 + index 页 **Accepted（ET）** 精确过滤）：自 10/22 **15:40 ET** 起，**67/67 读取成功**，miss 0；命中 **32**（粗筛 57）；非例行 **4** 条 8-K（见 §2 末）；持仓 **SPCX** 有 10-Q / S-8
- 公开 RSS ✅：CNBC Top（28）/ Economy（0）/ Markets（4）/ Tech（12）；Fed press_all **本窗 0 条**（FOMC 10/28 前静默期）
- 补充 ✅：Yahoo Finance RSS（持仓+重要选股）、Google News RSS（SPCX/NOK/INTC/IBKR/TSM/Fed/oil/chips/TSLA/META）；WebSearch + Public.com 盘前页核对 NOK/SPCX/INTC/IBKR 盘前价与宏观硬数字
- 失败 / 降级：MacBook 离线 → 持仓沿用 **2026-10-10 05:07 HKT** 快照（快照后若有成交，股数可能不准）；Gateway 断 → positions 空；Finnhub 不可用；面板关注 follow=0（**关注列表暂不可用**；峰哥关注 watch=NOK 引擎 live 可读）

股票池（去重 67）：
| 来源 | 读取位置 | 状态 | 标的 |
|---|---|---|---|
| 持仓·股票 | Mac mini 8787 HMAC GET /assistant/v1/positions | ⚠️ Gateway disconnected → positions=[]；沿用 10/10 05:07 HKT 快照 | IBKR（3.5761）、INTC（401）、NOK（11,010）、SPCX（1） |
| 持仓·期权标的 | 同上 | 快照无期权行 | — |
| 选股 | `restart/engine/config/stock_picks.json`（与 main 同版副本；早间已核 64） | ✅ 64 | NVDA AMD TSM AMAT MU SNDK LITE DELL NBIS CRWV MSFT META TSLA SPCX AAPL GOOGL JPM V BRK.B JNJ UNH MRK AMZN WMT XOM CVX CAT NFLX COST COP MPC ZION WAL LLY NEM AEM B AU GFI KGC WPM FNV RGLD SIG SII CEG VST TLN NRG NEE ETR BEP D AEP SO DUK XEL PCG AES OKLO SMR CCJ GEV BE |
| 关注·面板 | 引擎 watchlist follow / watchlist_panel.json | 空（follow=0）·**关注列表暂不可用** | — |
| 关注·峰哥 | 引擎 `/assistant/v1/watchlist` live | ✅ NOK | NOK |

标记：<span style="color:red">**【持仓】**</span> = 股票持仓；**【选股】/【关注】** = 名单命中。只列事实与来源，不写买卖建议。

---

## 1. 宏观

1. **周五开盘承压、油价再冲高**：CNBC 09:43 ET 称「Stocks open lower as oil tops $100 amid escalating Iran tensions」；盘前期货口径约道指期货 **−0.6%～−0.9%**、标普约 **−0.2%～−0.5%**、纳指 100 约 **平～−0.3%**（Business Insider / Investing.com / TradingKey，早盘不同时点）。周四收盘回顾（区间日报）：道指约 **52,868（约 +0.02%）**、标普约 **7,663（约 −1.21%）**、纳指约 **26,009（约 −2.60%）**（Yahoo / 区间报告）。
2. **油价**：CNBC 报道 Brent **突破约 $115**（周五约 +1.8% 至约 **$115.18**，称五个月/近六月高位口径不一）；WTI 约 **$101.56（约 +2%）**；Reuters 早盘 Brent 约 **$114.47**、WTI 约 **$100.84**。背景：胡塞相关袭击与沙特/中东紧张、美撤离驻沙特非紧急人员续报；特朗普据 CNBC 援引《国防生产法》推动石油生产与炼化（CNBC Top 05:44 ET）。
3. **利率 / 避险**：CNBC 09:13 ET「10-year Treasury yield drops back to 5% this week as investors seek cover from AI worries」；周四 10 年期曾回落至约 **4.95%～4.97%**（区间/Business Insider）。Fed **10/28** FOMC 前静默，press_all 本窗无新稿。
4. **AI / 芯片情绪**：周四纳指大跌、Lam/SOXX 重挫后，周五盘前部分芯片与存储出现反弹报道（SK Hynix 美股盘前约 +4%～+5%、NVDA/AMD/INTC 小幅回升等，TokenPost / TipRanks / TradingKey）；OpenAI 据 CNBC Tech 接近最高约 **$300 亿**融资、估值约 **$1.25 万亿**（CNBC 08:39 ET）。
5. **海外 / 其他**：Volvo Cars 盘中约 −26%（CNBC Top）；法国债市压力续（CNBC）；美运通裁员约 5%（CNBC 09:29 ET）。
6. **今日盘后与日历（与股票池交叠，日历/媒体口径）**：周四盘后已出 **NEM / BE** 8-K（见 EDGAR）；Intel 仍 **10/29 盘后**；FOMC **10/28**。

## 2. 公司（与股票池求交）

### 持仓命中
1. <span style="color:red">**【持仓】NOK**</span>（亦在关注；快照 11,010 股）· **续：10/22 三季报后首个完整美股交易日收盘约 $7.88（约 −14.8%）**（区间日报）。可比营收约 **€5.154B**、可比营业利润约 **€605M**、全年可比营业利润指引维持但 **FCF 转换率 55–75%→35–55%**、重组费用等要点见昨盘前/盘中档（一句续）。盘后/电话会侧：CEO Hotard 称供应链是「结构性成本上升而非仅短缺」、要求客户 12–18 个月能见度；AI&Cloud 订单环比约 €2.7B→€1.5B 被媒体强调为抛压主因之一（Stocktwits / XInvest / Kauppalehti）。**本窗盘前**：Public.com 09:30 ET 约 **$8.08（约 +2.54%）** vs 收盘 $7.88（盘中区间约 $8.08–$8.29）。Handelsbanken 据 AD HOC 提级至 Buy、目标维持 €10（Google News 04:54 ET）。**本窗无新 EDGAR 6-K**（昨 07:51 ET 6-K 已报）。
2. <span style="color:red">**【持仓】SPCX**</span>（亦在选股；快照 1 股）· **续：10/22 解禁首日收盘约 $144.75（约 −9.1%）**（至多约 13 亿股可卖≠卖出；下一批约 3.28 亿股 10/24 解禁、10/26 起可交易，Panke 424B4 表）。**本窗新申报**：EDGAR **10-Q** · 10/22 **16:03 ET** · AccNo `0001628280-26-066880`；**S-8** · 10/22 **16:24 ET** · AccNo `0001628280-26-066903`。**本窗新故事**：Bloomberg 等报道 SpaceX 洽谈获取至少约 **80,000** 个美国蜂窝基站（含 Crown Castle 等），市场解读为 Starlink Mobile/地面无线网络铺垫；塔类股盘前走强、运营商承压（Yahoo / Barron's / Bloomberg 摘要）。CNBC Tech：硅谷民主党人要求调查乌克兰 Starlink 限速；Tesla–SpaceX 合并讨论续居中心（CNBC 07:00 ET）；另有 Boring Co. 股权投资收益约 **$5.61 亿** 报道（CNBC 20:46 ET 10/22）。分析师侧：Barron's/CNBC Markets「SpaceX bear flips to big bull…70% gain」类标题（07:02 ET）。**盘前**：Public.com 09:30 ET 约 **$147.90（约 +2.18%）** vs $144.75。特朗普/Starshield 限速请求续（昨第六档已报）。
3. <span style="color:red">**【持仓】INTC**</span>（快照 401 股）· **续：10/22 收盘约 $85.49（约 −8.0%）**；**财报仍 10/29 盘后**（Intel IR / TipRanks）。本窗：芯片股盘前反弹报道中列 Intel（TokenPost 约 +2%、TipRanks 约 +1%、Public.com 09:30 ET 约 **$85.96（约 +0.55%）**）；TradingKey 称 FCC 于 10/22 给予一年豁免、允许继续运行特定 AGV 以免干扰美国半导体制造（是否主导涨幅待观察）。Wedbush 等对亚利桑那 fab 产能评论续见媒体。本窗 **无新 EDGAR**。
4. <span style="color:red">**【持仓】IBKR**</span>（快照 3.5761 股）· **续：10/22 收盘约 $82.28（约 −3.6%）**。本窗硬新闻有限：MarketBeat 10/23 汇总「Moderate Buy」、目标均价约 **$102.87**（共识整理稿）；Seeking Alpha 10/22 复盘 Q3 佣金增速放缓；10/21 官方稿「Autonomous Trading」仍在 FOW/媒体二次传播。**盘前**：Public.com 09:30 ET 约 **$81.15（约 −1.37%）**。本窗 **无新 EDGAR**。

### 选股 / 关注命中（摘要）
5. **【选股】NEM** · 盘后业绩 **8-K Item 2.02, 9.01** · 10/22 **16:05 ET** · AccNo `0001164727-26-000041`；同日 **10-Q**。
6. **【选股】BE** · 盘后业绩 **8-K Item 2.02, 7.01, 9.01** · 10/22 **16:09 ET** · AccNo `0001628280-26-066890`；同日 **10-Q**。IBD 等称周五盘前因业绩走弱（媒体口径）。
7. **【选股】WMT** · **8-K Item 8.01, 9.01** · 10/23 **09:04 ET** · AccNo `0001193125-26-429539`（开盘前接受；内容以申报为准）。
8. **【选股】SO** · **8-K Item 5.03, 8.01, 9.01** · 10/22 **16:13 ET** · AccNo `0000092122-26-000065`。
9. **【选股】CRWV / NBIS / SNDK / MU / NVDA / AMD / LITE** · 周四重挫后周五盘前部分反弹报道；CRWV 有 Form 4×2（10/22 晚）；SK Hynix 取消 Solidigm IPO 计划（CNBC Tech）。
10. **【选股】META / TSLA** · 续：META 周四因 AI 开支/FCF 承压大跌（CNBC 称约 −7%）；TSLA capex 下调与 SpaceX 合并讨论续（CNBC）。本窗无新持仓级硬申报。
11. **【选股】XOM / CVX / COP / MPC** · 油价 >$100 / Brent ~$115 为板块背景；COP 有 Form 144（例行）。
12. **【关注】NOK** · 见持仓条。
13. 其他黄金组、电力/核能等本窗无新重大 8-K（除 SO/NEM/BE/WMT 如上）。

### SEC EDGAR（10/22 15:40 ET 起，67/67 读取成功，命中 32；时间取 index 页 Accepted）
- **SPCX** **10-Q** · 10/22 16:03 ET · AccNo `0001628280-26-066880`
- **SPCX** **S-8** · 10/22 16:24 ET · AccNo `0001628280-26-066903`
- **NEM** **8-K** Item **2.02, 9.01** · 10/22 16:05 ET · AccNo `0001164727-26-000041`
- **BE** **8-K** Item **2.02, 7.01, 9.01** · 10/22 16:09 ET · AccNo `0001628280-26-066890`
- **SO** **8-K** Item **5.03, 8.01, 9.01** · 10/22 16:13 ET · AccNo `0000092122-26-000065`
- **WMT** **8-K** Item **8.01, 9.01** · 10/23 09:04 ET · AccNo `0001193125-26-429539`
- 例行：**424B2 ×14** 等；Form **4** ×5（SNDK、CRWV×2、AAPL、OKLO）；**10-Q ×3**（SPCX、NEM、BE）；COP **144**；MRK **3/A**；LLY **3**；FWP / 424B3 等
- **持仓：SPCX 有 10-Q + S-8；IBKR / INTC / NOK 本窗无新申报**

## 3. 盘中突发提示

- **NOK**：财报后次日；盘前约 +2.5% 反弹报道，仍远低于财报前；留意分析师目标/评级调整与 AI 订单叙事续。
- **SPCX**：解禁次日；蜂窝基站/塔类交易传闻 + 10-Q/S-8 落地；10/26 起再有约 3.28 亿股可交易；Starshield/合并续。
- **INTC**：10/29 盘后财报；芯片股反弹与 FCC AGV 豁免媒体口径。
- **IBKR**：盘前偏弱；无新申报。
- 宏观：Brent ~$115、WTI >$100、开盘承压、10/28 FOMC 前静默；AI 融资/开支担忧续。
- **Gateway/引擎 positions 仍空**：持仓为 10/10 快照；若已有成交，持仓段可能过时。
- **区间可手动重跑**（完整 ATR 区间例程为 Tue–Sat 05:00 HKT）。
- Finnhub 本轮缺失，公司新闻以 EDGAR + 公开 RSS/Web 为主；MacBook 上线后可补全 company-news。

---
来源：SEC EDGAR（submissions + filing index）、Public.com 盘前页、CNBC RSS 与正文、Reuters、Bloomberg/Barron's/Yahoo Finance RSS、Google News RSS、Business Insider、Investing.com、TradingKey、TokenPost、TipRanks、Stocktwits、Kauppalehti、Panke unlocks.csv、MarketBeat、Seeking Alpha、IBKR 官方新闻稿、区间日报 reports/2026-10-23/intraday-range.md。Finnhub 本轮不可用（MacBook 离线）。只读，不下单，不含买卖建议。
