# 盘前新闻 · 2026-10-28（#134 · 模式：盘前定时 · 部分降级）

数据时间（美东）：**2026-10-27 15:40 ET – 2026-10-28 约 09:38 ET**（港时 10/28 03:40 – 约 21:38 HKT；SUG-021 美东 08:35 档，本档队列延迟至约 **09:38 ET / 21:38 HKT** 触发，晚约 **63 分钟**，与 OBS-036 同类；**勿改 cron**；**周三 FOMC day1，美股已于 09:30 ET 开盘**约 8 分钟；中间含 10/28 05:06 HKT 收盘后区间档）
行情状态：本报告**主体不取价**（文中价位、涨跌幅均为所引媒体报道或 Yahoo Finance 公开盘中页口径，**非** Gateway 持仓估值）。
上次运行：`intraday_news` = 2026-10-27T19:39:46Z ≈ 10/27 **15:39 ET**（第六档，**本窗起点 15:40 ET**）；`intraday_range` = 2026-10-28 05:06 HKT 收盘后区间（ok_degraded，基于 10/27 周二收盘，供周三 FOMC day1）；`premarket_news` = 2026-10-27T13:40:27Z（周二盘前）

数据源状态：
- MacBook ✅ **在线**（`6720f21c-…`），但无 `/tmp/asst_get.py`、Finnhub 钥匙串未找到；Mac mini ✅ **在线**（`072d4fa3-…`）：引擎 **8787 HMAC 可读**（status / positions / watchlist 均可达），但 Gateway **disconnected**（connectivity_state=disconnected，account_ready=false，port 4001），`GET /assistant/v1/positions` → **[]**（父代理 21:38–21:39 HKT 核实）
- Finnhub ❌（钥匙串未找到；本轮 **跳过** company-news / general）
- SEC EDGAR ✅（盒子，submissions 粗筛；时间按 acceptance→ET）：自 10/27 **15:40 ET** 至约 10/28 **09:38 ET**，**67/67 读取成功**，miss 0；命中 **52**；非例行/值得单列含 **V 8-K**、**AEP 8-K**、**GEV 8-K+10-Q**、**D/NEE 425**、**NEE 13D/A** 等；**持仓 IBKR/INTC/NOK/SPCX 本窗无新申报**
- 公开 RSS ✅：CNBC Top（29）/ Economy（0）/ Markets（6）/ Tech（10）；Fed press_all **本窗 0 条**（FOMC day1，**声明通常约 14:00 ET，本档时尚早未公布**）
- 补充 ✅：Yahoo Finance chart 公开价（持仓+部分选股/指数/油价，开盘后约 09:40–09:42 ET 取样）；Yahoo / Google News RSS；WebSearch（FOMC day1、Classiq 后续、SPCX/Apollo、NOK、油价）；Exa **未强制**（先验 429）
- 失败 / 降级：Gateway 断 → positions 空；持仓沿用 **2026-10-10 05:07 HKT** 快照（快照后若有成交，股数可能不准）；Finnhub 不可用；面板关注 follow=0（**关注列表暂不可用**；峰哥关注 watch=NOK 引擎 live 可读）；Exa 跳过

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

1. **周三开盘偏平、纳指略强**：Yahoo chart 约 09:40 ET 取样 — 道指约 **52,405（约 +0.05%）**、标普约 **7,732（约 +0.13%）**、纳指约 **26,532（约 +0.20%）**。盘前 Yahoo Live / Sharecast：道指期货约 **−0.2%**、标普期货约 **+0.1%**、纳指期货约 **+0.4%**。AP：早盘标普约 **+0.2%**、纳指约 **+0.4%**（媒体口径）。
2. **油价反弹**：Yahoo 期货约 WTI **$101.72（约 +1.8%）**、Brent **$111.25（约 +1.7%）**；CNBC / Reuters 报中东供应担忧与外交叙事并存（Houthi / 伊朗相关标题）。区间档曾约 CL≈100 / BZ≈109，本窗油价抬升。
3. **利率 / Fed（FOMC day1）**：两日会议 **10/27–10/28**；**声明通常约 14:00 ET**，本档 **09:38 ET 尚未公布** → **仅作日程预告，不算 major_macro**。Fed press_all 本窗 **0** 条。媒体普遍预期 **按兵不动**（目标区间约 **3.75%–4.00%**）；CME / Yahoo 口径盘前约 **九成** 定价本周不调息；关注主席记者会口径（CNBC Live「hawkish hold」叙事）。
4. **AI / 芯片情绪续**：SK Hynix 财报后存储/芯片情绪偏强（CNBC Tech）；Broadcom/Anthropic 融资叙事仍在；**MSFT / GOOGL** 等 Big Tech **今夜盘后**财报临近（Yahoo Live）。
5. **周二收盘回顾（区间日报）**：IBKR **$82.25（+2.1%）**、INTC **$93.74（+3.6%）**、NOK **$8.89（+2.9%）**、SPCX **$148.58（+1.1%）**（Yahoo；仓位风险参考合计约 **$7,863**）。
6. **日历**：FOMC 声明约 **14:00 ET**；**Intel 仍 10/29 盘后**；本周 hyperscaler 财报密集。

## 2. 公司（与股票池求交）

### 持仓命中
1. <span style="color:red">**【持仓】INTC**</span>（快照 401 股）· **续：Classiq 并购**（区间档已 material_new 并短推；盘前/盘中六档均标续）。官方 10/26 **16:30 ET** 宣布 definitive agreement；**官方未披露金额**；媒体约 **$2.3B**；**2027H1** 交割预期、须监管批准；交割前独立运营。本窗增量多为分析/评论（The Quantum Insider、EE Times、CTech 等），**无新官方金额披露、无新监管批准/条款变更硬事实** → 标「续」，**不算 material_new**。Intel×Oracle 多年代工/OCI 软稿亦标续。财报仍 **10/29 盘后**。Yahoo 约 **$94.33（约 +0.63%）** vs 周二收 $93.74。本窗 **无新 EDGAR**。
2. <span style="color:red">**【持仓】SPCX**</span>（亦在选股；快照 1 股）· **续：Apollo ~$40B GPU 租赁 8-K + 解禁/移动叙事**。本窗增量偏软：IBD/Yahoo 续写 Starlink Mobile 与 Verizon「需多年才能竞争」口径；Fitch 称约 **$40B GPU 租赁不影响评级**（Investing.com，续 Apollo）；CNBC「周三大分析师点评」名单含 SpaceX（媒体口径）。Apollo 承诺函与解禁日程 **无新硬变更**。Yahoo 约 **$145.30（约 −2.21%）** vs 周二收 $148.58。本窗 **无新 EDGAR**。
3. <span style="color:red">**【持仓】NOK**</span>（亦在关注；快照 11,010 股）· **续：LTTS 五年印度 R&D/ODC + AI-RAN**；**除息日 10/27（已过）**（ADR 口径，前档已报）。本窗无新公司级硬申报/重大合作变更；Seeking Alpha / Kalkine 等复盘 Q3/光学与 IP 展望属分析续写。BofA 在 SPCX 点评中提及 Starlink 地面 RAN 开支或惠及 Nokia（前档已记）。Yahoo 约 **$9.03（约 +1.5%）** vs 周二收约 $8.89。本窗 **无新 EDGAR 6-K**。
4. <span style="color:red">**【持仓】IBKR**</span>（快照 3.5761 股）· 本窗无新公司级硬申报；媒体见「IBKR Connector Earnings Insights」产品标题与 HOOD 财报对比转载（不作本窗新硬事件）。Yahoo 约 **$82.61（约 +0.43%）** vs 周二收 $82.25。本窗 **无新 EDGAR**。

### 选股 / 关注命中（摘要）
5. **【选股】V** · 本窗 **8-K** Item **2.02/8.01/9.01** · 10/27 **16:05 ET** · AccNo `0001403161-26-000126`：财年 Q4 净收入约 **$12.1B（约 +13%）**；GAAP 净利约 **$6.0B / $3.19**；non-GAAP 约 **$3.48**/股（公司稿）。
6. **【选股】AEP** · 本窗 **8-K** Item **2.02/9.01** · 10/28 **06:59 ET** · AccNo `0000004904-26-000069`：Q3 GAAP/operating EPS 约 **$2.18 / $2.23**；上修资本开支至约 **$100B**/五年；长期 operating earnings 增速展望约 **9%–11%**（2027–2031）（公司稿）。
7. **【选股】GEV** · 本窗 **8-K** Item **2.02/9.01** · 10/28 **06:16 ET** + **10-Q** · AccNo `0001996810-26-000162` / `…000163`：Q3 收入约 **$12.6B（约 +27%）**；订单约 **$29B**；上修 2026 指引（公司稿）。
8. **【选股】D / NEE** · 本窗 **425** · 10/27 **16:05 ET** · AccNo `0001104659-26-119156`（交叉，例行并购沟通文件口径）；NEE 另有 **SCHEDULE 13D/A** · 10/27 **18:41 ET**。
9. **【选股】MU / AMD / AMAT / NVDA** · 开盘后存储/芯片偏强：Yahoo 约 MU **+5.1%**、AMD **+1.4%**、AMAT **+2.5%**、NVDA **+0.6%**（取样）；SK Hynix 情绪外溢（CNBC）。
10. **【选股】MSFT / GOOGL / AMZN / META** · 今夜/本周财报临近；Yahoo 早盘约 GOOGL **+1.2%**、AMZN **+0.5%**、MSFT 近平、META 近平。
11. **【选股】TSLA** · SpaceX 合并叙事续；Yahoo 约 **−0.4%**。
12. **【选股】JPM** · 本窗大量例行 **424B2 ×25 + FWP ×1**（过滤，不单列）。
13. **【选股】GOOGL / COST / NFLX / PCG** · 本窗 Form **4**（例行内部人；GOOGL×6、COST×3 等）。
14. **【关注】NOK** · 见持仓条。

### SEC EDGAR（10/27 15:40 ET – 10/28 约 09:38 ET，67/67 读取成功，命中 52；时间取 submissions acceptance→ET）
- **V** **8-K** Item **2.02/8.01/9.01** · 10/27 16:05 ET · AccNo `0001403161-26-000126`（Q4/全年业绩）
- **AEP** **8-K** Item **2.02/9.01** · 10/28 06:59 ET · AccNo `0000004904-26-000069`（Q3 + 资本开支上修）
- **GEV** **8-K** Item **2.02/9.01** · 10/28 06:16 ET · AccNo `0001996810-26-000162`；**10-Q** · 10/28 06:19 ET · `…000163`
- **D / NEE** **425** · 10/27 16:05 ET · AccNo `0001104659-26-119156`；NEE **13D/A** · 10/27 18:41 ET
- 例行：**424B2 ×25**（多为 JPM）、**FWP ×1**、Form **4 ×11**（GOOGL/COST 等）、**SCHEDULE 13G/13G/A ×8**（TSM/SNDK/TSLA/XOM/MPC/FNV/NEE/BE 等）
- **持仓：IBKR / INTC / NOK / SPCX 本窗无新申报**

## 3. 盘中突发提示

- **INTC**：Classiq 并购为**续**（无新金额/监管硬进展）；倒计时至 **10/29 盘后**；早盘相对周二收盘小幅偏强（Yahoo 公开口径）。
- **SPCX**：Apollo/解禁为续；早盘相对周二收盘偏弱（Yahoo 约 −2%）；留意 FOMC 日波动与分析师名单情绪交叉。
- **NOK**：除息已过；LTTS/AI-RAN 续；早盘偏强（Yahoo）。
- **IBKR**：本窗安静（无新 EDGAR）。
- 宏观：**FOMC 声明约 14:00 ET（尚未公布）**；油价反弹；Big Tech 今夜财报。
- **Gateway/引擎 positions 仍空**：持仓为 10/10 快照；若已有成交，持仓段可能过时。
- Finnhub 本轮缺失，公司新闻以 EDGAR + 公开 RSS/Web 为主；Exa 未强制；MacBook 虽在线但无 Finnhub 钥匙串，仍无法补 company-news。

---
来源：SEC EDGAR（submissions acceptance→ET）、V/AEP/GEV 公司 8-K 稿、CNBC RSS、AP/Yahoo Live/Reuters/IBD/Investing.com、Yahoo Finance chart、区间日报 reports/2026-10-28/intraday-range.md、周二盘前/盘中 reports/2026-10-27/*。Finnhub 本轮不可用；Exa 跳过。只读，不下单，不含买卖建议。

## 推送判定
- `material_new_holding_event` = **false**（Classiq/Apollo/LTTS/NOK除息均为续；IBKR 无新公司硬申报）
- `major_macro` = **false**（FOMC 声明尚未公布；温和开盘 + 油价反弹，非突发系统性冲击）
- `should_push_user` = **false** → **SILENT**
