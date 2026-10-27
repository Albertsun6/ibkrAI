# 盘前新闻 · 2026-10-27（#134 · 模式：盘前定时 · 部分降级）

数据时间（美东）：**2026-10-26 15:40 ET – 2026-10-27 约 09:40 ET**（港时 10/27 03:40 – 约 21:40 HKT；SUG-021 美东 08:35 档，本档队列延迟至约 **09:40 ET / 21:40 HKT** 触发，晚约 **65 分钟**，与 OBS-036 同类；**勿改 cron**；**周二，美股已于 09:30 ET 开盘**；隔夜含 10/26 盘后 Classiq）
行情状态：本报告**主体不取价**（文中价位、涨跌幅均为所引媒体报道或 Yahoo Finance 公开盘中页口径，**非** Gateway 持仓估值）。
上次运行：`intraday_news` = 2026-10-26T19:34:30Z ≈ 10/26 **15:34 ET**（第六档，**本窗起点 15:40 ET**）；`intraday_range` = 2026-10-27 05:15 HKT 收盘后区间（ok_degraded，基于 10/26 周一收盘，已短推 Classiq）；`premarket_news` = 2026-10-26T13:43:41Z（周一盘前）

数据源状态：
- MacBook ❌ **离线**（`6720f21c-…`）；Mac mini ✅ **在线**（`072d4fa3-…`）：引擎 **8787 HMAC 可读**（status / positions / watchlist 均可达），但 Gateway **disconnected**（connectivity_state=disconnected，account_ready=false），`GET /assistant/v1/positions` → **[]**（父代理 21:41 HKT 核实）
- Finnhub ❌（钥匙串仅在 MacBook；本轮 **跳过** company-news / general）
- SEC EDGAR ✅（盒子，submissions 粗筛；时间按 acceptance→ET）：自 10/26 **15:40 ET** 至约 10/27 **09:40 ET**，**67/67 读取成功**，miss 0；命中 **44**；非例行 **5**（AMAT 8-K；D/NEE 425×4）；**持仓 IBKR/INTC/NOK/SPCX 本窗无新申报**
- 公开 RSS ✅：CNBC Top（30）/ Economy（2）/ Markets（6）/ Tech（12）；Fed press_all **本窗 0 条**（FOMC **10/28** 前静默期）
- 补充 ✅：Yahoo Finance chart 公开价（持仓+部分选股，开盘后约 09:44 ET 取样）；Yahoo / Google News RSS；WebSearch（Classiq 后续、NOK 除息、SPCX BofA/Bernstein、宏观开盘）；Exa **429 跳过**
- 失败 / 降级：MacBook 离线 → 持仓沿用 **2026-10-10 05:07 HKT** 快照（快照后若有成交，股数可能不准）；Gateway 断 → positions 空；Finnhub 不可用；面板关注 follow=0（**关注列表暂不可用**；峰哥关注 watch=NOK 引擎 live 可读）；Exa 429

股票池（去重 67）：
| 来源 | 读取位置 | 状态 | 标的 |
|---|---|---|---|
| 持仓·股票 | Mac mini 8787 HMAC GET /assistant/v1/positions | ⚠️ Gateway disconnected → positions=[]；沿用 10/10 05:07 HKT 快照 | IBKR（3.5761）、INTC（401）、NOK（11,010）、SPCX（1） |
| 持仓·期权标的 | 同上 | 快照无期权行 | — |
| 选股 | GitHub main `restart/engine/config/stock_picks.json`（本档现拉 64） | ✅ 64 | NVDA AMD TSM AMAT MU SNDK LITE DELL NBIS CRWV MSFT META TSLA SPCX AAPL GOOGL JPM V BRK.B JNJ UNH MRK AMZN WMT XOM CVX CAT NFLX COST COP MPC ZION WAL LLY NEM AEM B AU GFI KGC WPM FNV RGLD SIG SII CEG VST TLN NRG NEE ETR BEP D AEP SO DUK XEL PCG AES OKLO SMR CCJ GEV BE |
| 关注·面板 | 引擎 watchlist follow / watchlist_panel.json | 空（follow=0）·**关注列表暂不可用** | — |
| 关注·峰哥 | 引擎 `/assistant/v1/watchlist` live | ✅ NOK | NOK |

标记：<span style="color:red">**【持仓】**</span> = 股票持仓；**【选股】/【关注】** = 名单命中。只列事实与来源，不写买卖建议。

---

## 1. 宏观

1. **周二开盘偏强、纳指领涨**：Yahoo / AP / CNBC Live — 开盘后约道指近平（约 **52,365，约 +0.01%**）、标普约 **7,705（约 +0.37%）**、纳指约 **26,361（约 +0.73%）**（Yahoo chart 约 09:44 ET 取样）。盘前期货口径曾约道指期货 **+0.3%～+0.4%**、标普/纳指期货约 **+0.3%～+0.5%**（Reuters / Investing.com）。
2. **油价续软**：Yahoo 期货约 WTI **$100.89（约 −0.85%）**、Brent **$109.94（约 −0.72%）**；媒体仍报中东外交/调停叙事与航运风险并存（Reuters / WSJ Live）。
3. **利率 / Fed**：FOMC **两日会议已开、决议 10/28**；press_all 本窗 **0** 条。CNBC 调查称「本周不加息、后续或仍有加息预期」；CME 口径盘前约仅约 **10%** 定价本周加息（Yahoo Live）。
4. **AI / 融资叙事续**：Anthropic S-1 / IPO 叙事延续（CNBC Tech/Markets）；Meta 增发扩 AI 续（媒体称募资口径上修至约 **$97.5B**，Nvidia/AMD/Broadcom 等或参与至约 **$5B**，Reuters）；CNBC「Nvidia to invest $3 billion in Meta…」（05:07 ET，媒体口径）；neocloud / AI 债融资热度续（CNBC）。
5. **财报 / 公司日历**：Coca-Cola、UPS 上调指引（CNBC）；Boeing 收窄亏损、JetBlue 等参差（AP）；本周 hyperscaler **MSFT / GOOGL / AMZN** 等临近；**Intel 仍 10/29 盘后**。
6. **周一收盘回顾（区间日报）**：IBKR **$80.59**、INTC **$90.47**、NOK **$8.64**、SPCX **$146.90**（Yahoo；INTC Classiq 为盘后新闻、RTH 收盘未计入）。

## 2. 公司（与股票池求交）

### 持仓命中
1. <span style="color:red">**【持仓】INTC**</span>（快照 401 股）· **续：Classiq 并购**（区间档已 material_new 并短推）。官方 10/26 **16:30 ET** 宣布 definitive agreement；**官方未披露金额**；媒体约 **$2.2–$2.3B**；**2027H1** 交割预期、须监管批准；交割前独立运营。本窗 **无新官方金额披露、无新监管批准/条款变更硬事实** → 标「续」，**不算 material_new**。分析师侧：Needham 维持 Hold（Investing.com）；Wedbush「balanced setup」进 Q3（Seeking Alpha）；New Street 上调续（前档）。财报仍 **10/29 盘后**。Yahoo 约 09:44 ET 约 **$93.61（约 +3.47%）** vs 周一收 $90.47。本窗 **无新 EDGAR**。
2. <span style="color:red">**【持仓】SPCX**</span>（亦在选股；快照 1 股）· **续：Apollo ~$40B GPU 租赁 8-K + 约 3.28 亿股解禁可交易（周一起）**。本窗增量偏软：BofA 将 SpaceX 加入「US 1 List」顶级想法名单，并估算 Starlink 蜂窝站点 RAN 开支或至约 **$6B**、或惠及 Nokia/Ericsson（Yahoo/Stocktwits 转 The Fly，约盘前）；Bernstein 上调目标价 **$248→$268**、维持 Outperform，上调 2028 收入预测至约 **$424B**（Yahoo）；加州 Falcon 9 发射 27 颗 Starlink（Spaceflight Now / Space.com）。Apollo 承诺函与解禁日程无新硬变更。Yahoo 约 **$148.74（约 +1.25%）** vs 周一 $146.90。本窗 **无新 EDGAR**。
3. <span style="color:red">**【持仓】NOK**</span>（亦在关注；快照 11,010 股）· **今日除息（ADR 口径）**：Citi DR / MarketChameleon — US record **10/27**、gross 约 **$0.0337**/ADR、支付约 **11/10**；Helsinki 普通股 ex **10/26**、record **10/27**、€0.03、支付 **11/5**（Nokia IR）。**除息本身按例程规则通常不算 material_new**。BofA 在 SPCX 点评中提及 Starlink 地面 RAN 开支或惠及 Nokia（见上，续 AI-RAN 叙事）。LTTS 五年印度 R&D/ODC、IndeRes Sell→Reduce、Q3 后修复均为前档续。Yahoo 约 **$8.73（约 +1.5%）** vs 周一 $8.64（开盘后，含除息效应，未拆分）。本窗 **无新 EDGAR 6-K**。
4. <span style="color:red">**【持仓】IBKR**</span>（快照 3.5761 股）· 本窗无新公司级硬申报/重大头条；Google News 见 BMO 目标价相关转载（多家标注为较早调降至 **$100**、维持 Outperform，**不作本窗新硬事件**）。Yahoo 约 **$82.64（约 +2.54%）** vs 周一 $80.59。本窗 **无新 EDGAR**。

### 选股 / 关注命中（摘要）
5. **【选股】AMAT** · **本窗非例行 8-K** Item **8.01** · 10/26 **16:34 ET** · AccNo `0001628280-26-067303`：加速购股协议增持 **Besi**，合并既有持股后约 **20%** 流通股；交割待 **HSR** 等待期结束。Yahoo 约 **$389.46（约 +0.5%）**。
6. **【选股】META** · AI 募资/增发叙事续；本窗 EDGAR **FWP** 10/27 **06:02 ET** + Form **144×2**（例行/发行相关）。Yahoo 约 **$624.68（约 −0.9%）**。
7. **【选股】NVDA / AMD / MU / CRWV / NBIS** · 开盘后芯片分化：Yahoo 约 NVDA **+0.8%**、AMD **+3.9%**、MU **+2.0%**；CRWV 约 **+6.3%**、NBIS 约 **+11.1%**（取样）。Nvidia–Meta 投资标题见 CNBC（媒体口径）。
8. **【选股】TSLA** · Barclays 等 SpaceX 合并叙事续；Yahoo 约 **+2.8%**。
9. **【选股】MSFT / AAPL / GOOGL** · MSFT 自愿买断约 6 万员工相关标题（CNBC Tech 10/26 晚）；本周财报临近。Yahoo 约 MSFT **−0.3%**、AAPL **近平**。
10. **【选股】D / NEE** · 本窗 **425** 各×2（10/26 **17:26 ET**，同一 AccNo 交叉，例行并购沟通文件口径）。
11. **【选股】JPM** · 本窗大量例行 **424B2 / FWP / 424B3**（过滤，不单列）。
12. **【选股】COST** · 本窗大量 Form **4**（例行内部人）。
13. **【关注】NOK** · 见持仓条。

### SEC EDGAR（10/26 15:40 ET – 10/27 约 09:40 ET，67/67 读取成功，命中 44；时间取 submissions acceptance→ET）
- **AMAT** **8-K** Item **8.01/9.01** · 10/26 16:34 ET · AccNo `0001628280-26-067303`（加速购股增持 Besi 至约 20%，待 HSR）
- **D / NEE** **425** · 10/26 17:26 ET · AccNo `0001104659-26-118872` / `…118871`
- **META** **FWP** · 10/27 06:02 ET；Form **144×2**
- 例行：**424B2 ×14**（多为 JPM）、**FWP ×3**、**424B3 ×1**、Form **4 ×17**（多为 COST）、**144 ×3**、**13F-HR ×1**（JNJ）
- **持仓：IBKR / INTC / NOK / SPCX 本窗无新申报**

## 3. 盘中突发提示

- **INTC**：Classiq 并购为**续**（无新金额/监管硬进展）；倒计时至 **10/29 盘后**；早盘相对周一收盘偏强（Yahoo 公开口径）。
- **SPCX**：Apollo/解禁为续；留意 BofA 榜单与 Bernstein 目标价上修的情绪交叉，以及 Starlink 发射/地面 RAN 叙事。
- **NOK**：**除息日**（ADR）；BofA 间接点到 RAN 受益口径；LTTS/AI-RAN 续。
- **IBKR**：本窗安静（无新 EDGAR）。
- 宏观：油价续软 + AI/Anthropic 情绪支撑风险偏好；**今夜/明日 FOMC（10/28）**；Big Tech 财报周。
- **Gateway/引擎 positions 仍空**：持仓为 10/10 快照；若已有成交，持仓段可能过时。
- Finnhub 本轮缺失，公司新闻以 EDGAR + 公开 RSS/Web 为主；Exa 429 已跳过；MacBook 上线后可补全 company-news。

---
来源：SEC EDGAR（submissions acceptance→ET）、AMAT 8-K 全文、CNBC RSS、Reuters/Investing.com/AP/Yahoo Live/WSJ Live、Yahoo Finance chart、Citi DR / MarketChameleon / Nokia IR（除息）、StockTwits/Yahoo（BofA/Bernstein SPCX）、Needham/Wedbush 标题、区间日报 reports/2026-10-27/intraday-range.md、周一盘前/盘中 reports/2026-10-26/*。Finnhub 本轮不可用（MacBook 离线）；Exa 429。只读，不下单，不含买卖建议。

## 推送判定
- `material_new_holding_event` = **false**（Classiq 无新硬进展标续；NOK 除息按例不算；SPCX/IBKR 无新公司硬申报）
- `major_macro` = **false**（FOMC 前夜静默 + 温和开盘，非突发系统性冲击）
- `should_push_user` = **false** → **SILENT**
