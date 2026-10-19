# 盘前新闻 · 2026-10-19（#134 · 模式：盘前定时 · 部分降级）

数据时间（美东）：**2026-10-16 15:43 ET – 2026-10-19 约 09:35 ET**（港时 10/17 03:43 – 约 21:35 HKT；SUG-021 美东 08:50 档，本档队列延迟至约 **09:35 ET / 21:35 HKT** 触发；**美股已于 09:30 ET 开盘**）
行情状态：本报告**不取价**。
上次运行：`premarket_news` = 2026-10-16T13:32:47Z ≈ 10/16 **09:32 ET**（ok_degraded）；`intraday_news` = 2026-10-16T19:43:00Z ≈ 10/16 **15:43 ET**（ok_degraded，**本窗起点**）；`intraday_range` = 2026-10-16T21:15:15Z（ok_degraded）

数据源状态：
- MacBook ❌ **离线**（`6720f21c-…` ListMachines connected=false）；Mac mini ✅ **在线**（`072d4fa3-…`）：引擎 **8787 HMAC 可读**，但 Gateway **disconnected**，`GET /assistant/v1/positions` → **[]**
- Finnhub ❌（钥匙串 `ibkr-engine.finnhub-api-key` 仅在 MacBook；Mac mini 无该条目；本轮 **跳过** company-news / general）
- SEC EDGAR ✅（盒子，submissions JSON）：自 10/16 **15:43 ET** 起，**67/67 全部读取成功**；命中 **65**；非例行 **COST 8-K（5.02,9.01）**；另有 TSLA DEF 14A / DEFA14A / ARS、NBIS Form 4、大量 **JPM 424B2** 与 SCHEDULE 13G/A；**持仓四标的本窗无新 EDGAR**
- 公开 RSS ✅：CNBC Top（29）/ Economy（4）/ Markets（4）/ Tech（14）；Fed press_all **本窗 0 条**（feed 可达但无新稿）
- 补充 ✅：Yahoo Finance RSS（持仓+重要选股）、Google News RSS（IBKR/INTC/NOK/SPCX/Fed/oil/chips）、WebSearch 核对 IBKR 财报后分析、NOK 10/22 共识、SPCX 赠股/10/20 财报、INTC JPM 上调、宏观 AI 信用
- 失败 / 降级：MacBook 离线 → 持仓沿用 **2026-10-10 05:07 HKT** 快照；Gateway 断 → positions 空；Finnhub 不可用；面板关注 follow=0（峰哥关注 watch=NOK 引擎 live 可读）

股票池（去重 67）：
| 来源 | 读取位置 | 状态 | 标的 |
|---|---|---|---|
| 持仓·股票 | Mac mini 8787 HMAC GET /assistant/v1/positions | ⚠️ Gateway disconnected → positions=[]；沿用 10/10 05:07 HKT 快照 | IBKR（3.5761）、INTC（401）、NOK（11,010）、SPCX（1） |
| 持仓·期权标的 | 同上 | 快照无期权行 | — |
| 选股 | `restart/engine/config/stock_picks.json`（本目录副本） | ✅ 64 | NVDA AMD TSM AMAT MU SNDK LITE DELL NBIS CRWV MSFT META TSLA SPCX AAPL GOOGL JPM V BRK.B JNJ UNH MRK AMZN WMT XOM CVX CAT NFLX COST COP MPC ZION WAL LLY NEM AEM B AU GFI KGC WPM FNV RGLD SIG SII CEG VST TLN NRG NEE ETR BEP D AEP SO DUK XEL PCG AES OKLO SMR CCJ GEV BE |
| 关注·面板 | 引擎 watchlist follow / watchlist_panel.json | 空（follow=0） | — |
| 关注·峰哥 | 引擎 `/assistant/v1/watchlist` live（watch=1） | ✅ NOK | NOK |

标记：<span style="color:red">**【持仓】**</span> = 股票持仓；**【选股】/【关注】** = 名单命中。只列事实与来源，不写买卖建议。

---

## 1. 宏观

1. **AI 信用压力主导周末→周一开盘叙事**：CNBC 称信用压力威胁 AI 牛市回撤，市场盯 **Oracle** 能否「hold the line」；**CoreWeave（CRWV）** 上周五抛售后，Goldman Sachs 周一称「not all neoclouds are equal」、建议买跌；CDS/债券收益率走高叙事延续（CNBC Top/Markets 10/19）。
2. **指数与「买跌」**：CNBC Live 称 Nasdaq 开盘后因投资者买回 AI 交易而上涨；盘前叙事为上周五 AI 抛售后周一逢低吸纳（CNBC Tech / Markets）。
3. **Fed / Warsh**：周末至周一继续围绕 **Kevin Warsh** 讲话后 **10 月加息押注回撤 vs 仍可能加息** 的分歧；Bloomberg/Yahoo 称黄金因加息押注降温走强（期货报道触及约 **$4,200** 量级）；BofA 等仍见 10 月加息可能（Investing.com / Barron's / MarketWatch）。
4. **油价回落**：制裁俄罗斯原油部分豁免/供应预期推高供应叙事，油价自高位回落（CNBC / WSJ / Reuters：WTI 回落至约 **$100** 下方量级报道；Brent/霍尔木兹通航仍被盯）。
5. **海外宏观**：中国三季度 GDP 增速约 **4.5%** 超预期（CNBC）；法国抗议/债务担忧压制巴黎股债与欧元；日本首相驳日元疲软批评（CNBC Top）。
6. **其他盘前焦点**：Musk **SpaceX 赠股**（见持仓）；Anthropic 将约 **5%** 股份拨入公益基金；JPMorgan 国防投资约 **$50 亿** 首批；Meta/Tesla 下周财报日程预告（CNBC）。

## 2. 公司（与股票池求交）

### 持仓命中
1. <span style="color:red">**【持仓】IBKR**</span>（快照 3.5761 股）· **10/15 盘后三季报已落地**（本窗为财报后消化）：GAAP 稀释 EPS **$0.69** / 调整后 **$0.67**；GAAP 净营收 **$1.91B**；股息 **$0.0875→$0.15**。媒体称周五收盘约 **−3.9%** 至约 **$82.69**（佣金率/交易结构讨论）。分析师：BMO 维持 Outperform、目标价 **$105→$100**（佣金逆风）；Barclays Overweight、目标 **$115→$117**（净利息收入超预期）；周末「估值偏高/长期要点」评论稿（Yahoo / Investing.com / Business Insider）。本窗 **无新 EDGAR**。
2. <span style="color:red">**【持仓】INTC**</span>（快照 401 股）· **周一盘前主线：JPMorgan 上调评级**，多家媒体报盘前约 **+4%** 量级（执行/AI 工作负载叙事；Barron's「卖出是好事」评论）。并行：**Kiryat Gat** 周三爆炸致死后续，周一当地再报疑似危化泄漏/员工就地避险（Ynet）；产出影响仍未披露；下季报媒体日程约 **10/29 AMC**。周末续有 TSMC 先进封装竞争/芯片周线抛售余波。本窗 **无新 EDGAR**。
3. <span style="color:red">**【持仓】NOK**</span>（亦在关注；快照 11,010 股）· **10/22** 三季报临近（芬兰时间约 08:00 / 分析师 webcast 同日）：FactSet 共识营收约 **€5.06B**、调整营业利润约 **€462M**（同比约 €448M）；市场盯 AI/云客户订单、光网络与 IP、组件供应与是否上调中长期指引（MarketScreener / Inderes / Kauppalehti）。媒体：重返欧洲 Stoxx 50 指数；上周五约 **7%** 抛售后「关键周」叙事（TradingKey / Stocktwits）。本窗 **无新 EDGAR**。
4. <span style="color:red">**【持仓】SPCX**</span>（亦在选股；快照 1 股）· **周一：Musk 称明年向「每个美国孩子」赠送一股 SpaceX**（「first of many」；机制/资格未披露；媒体按周五收盘约 **$146** 与约 7300 万未成年人粗算约 **$100 亿** 量级）（AP / CNBC / WSJ / TechCrunch）。公司 IR：**10/20（周二）盘后发三季报**，webcast **16:30 ET**。周末：Starshield/乌克兰限制与白宫否认续报；Tesla–SpaceX 合并投机评论仍在。本窗 **无 SPCX EDGAR**。

### 选股 / 关注命中（摘要）
5. **【选股】CRWV / NBIS** · Goldman「买 CoreWeave 跌」与 AI 信用叙事并列；NBIS 本窗 Form **4**（10/16、10/19）。
6. **【选股】NVDA / AMD / MU / AMAT / TSM / SNDK** · 芯片周线连跌后周一盘前回升叙事；AMD 与 INTC 同步约 **+4%** 盘前报道；TSM 营收指引余波与「更好 AI 芯片股」比较稿。
7. **【选股】TSLA** · EDGAR：**DEF 14A / DEFA14A / ARS**（10/19 清晨）；与 SpaceX 合并/Roadster 叙事续；下周财报预告。
8. **【选股】COST** · **8-K Item 5.02, 9.01** · 10/16 **20:52 ET** · AccNo `0000909832-26-000100`：批准财政 **2027** 高管奖金标准（销售/税前利润/环境社会指标档）。
9. **【选股】MSFT / META / AAPL / AMZN / GOOGL** · Anthropic 公益基金；数据中心建设争议；下周 Meta 等财报日程；Apple 折叠机定价讨论（CNBC Tech）。
10. **【选股】JPM** · 本窗大量例行 **424B2** 发行文件 + SCHEDULE **13G/A**；另有约 **$50 亿** 国防投资首批报道（CNBC）。
11. **【选股】XOM / CVX / COP / MPC** · 油价自高位回落宏观外溢；无集中新硬公告。
12. **【关注】NOK** · 见持仓条（10/22 财报共识与 AI 订单焦点）。
13. 其他（黄金组、电力/核能、银行 ZION/WAL、LLY/UNH 等）本窗以宏观/轮动评论为主，无集中新硬公告。

### SEC EDGAR（10/16 15:43 ET 起，67/67 读取成功，命中 65）
- **COST** **8-K** Item **5.02, 9.01** · 10/16 20:52 ET · AccNo `0000909832-26-000100`（FY2027 高管奖金标准）
- **TSLA** DEF 14A / DEFA14A×3 / ARS · 10/19 清晨
- **NBIS** Form **4** · 10/16、10/19
- **AAPL** Form **144** · 10/16
- 例行大量 **JPM 424B2**（含 10/19 开盘后）与 **SCHEDULE 13G/A**；另有 FWP 等
- **持仓：IBKR / INTC / NOK / SPCX 本窗均无新申报**

## 3. 盘中突发提示

- **SPCX**：盯 **10/20 盘后三季报 + 16:30 ET webcast**；赠股细节未披露，开盘后波动敏感。
- **NOK**：距 **10/22** 财报约 3 个交易日；共识与 AI 订单指引是焦点。
- **INTC**：JPM 上调开盘反应 vs Kiryat Gat 二次警报/产出未披露；**10/29** 季报仍远。
- **IBKR**：财报后分析师目标价分化（BMO 下调 / Barclays 上调），留意开盘后延续。
- 宏观：AI 信用（ORCL/CRWV）、Fed 10 月路径、油价回落仍是盘中敏感轴。
- **Gateway/引擎 positions 仍空**：持仓为 10/10 快照；若已有成交，持仓段可能过时。
- **区间可手动重跑**（完整 ATR 区间例程为 Tue–Sat 05:00 HKT）。
- Finnhub 本轮缺失，公司新闻以 EDGAR + 公开 RSS/Web 为主；MacBook 上线后可补全 company-news。

---
来源：SEC EDGAR、CNBC RSS、Yahoo Finance RSS、Google News RSS、WebSearch、Interactive Brokers IR、SpaceX IR、Costco 8-K、FactSet/MarketScreener（NOK 共识）。Finnhub 本轮不可用（MacBook 离线）。只读，不下单，不含买卖建议。
