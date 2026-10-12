# 盘前新闻 · 2026-10-12（#134 · 模式：盘前定时 · 部分降级）

数据时间（美东）：**2026-10-09 15:48 ET – 2026-10-12 约 10:08 ET**（港时 10/10 03:48 – 10/12 约 22:08 HKT；例程 21:30 档，实际约 22:02 HKT 触发，美股已于 09:30 ET 开盘。今天是美国哥伦布日，股市照常交易，债市休市）
行情状态：本报告**不取价**。
上次运行：`intraday_news` = 2026-10-09 15:48 ET（ok，本窗起点）；`intraday_range` = 2026-10-10 05:08 HKT（ok）

数据源状态：
- MacBook ✅ 在线，合天引擎在跑；⚠️ **IB Gateway 未连接**：引擎 `connected=false`、`account_ready=false`，4001 端口无监听，最后心跳 **2026-10-11 14:19 HKT**；`GET /assistant/v1/positions`（HMAC）返回空列表 → **持仓沿用 2026-10-10 05:07 HKT 快照**
- `/tmp/asst_get.py` 再次丢失（MacBook 重启），已按引擎 HMAC 规则重建（头 `x-engine-timestamp/nonce/signature`，密钥从钥匙串 `ibkr-engine.assistant-hmac` 读）
- Finnhub ✅（MacBook 钥匙串 `ibkr-engine.finnhub-api-key`）：`news?category=general` / `merger` + `company-news` × 67，**69 次调用全部成功**（200=69，429=0）
- SEC EDGAR ✅（盒子，submissions JSON）：10/09 15:48 ET 起申报，**67/67 全部读取成功**
- 公开 RSS ✅：CNBC Top / Economy / Markets / Tech；Fed press_all（本窗 0 条）
- 失败 / 降级：持仓非实时（Gateway 离线）

股票池（去重 67）：
| 来源 | 读取位置 | 状态 | 标的 |
|---|---|---|---|
| 持仓·股票 | MacBook 引擎 `GET /assistant/v1/positions` | ⚠️ 实时为空（Gateway 离线），沿用 10/10 05:07 HKT 快照 | IBKR（3.5761）、INTC（401）、NOK（11,010）、SPCX（1） |
| 持仓·期权标的 | 同上 | 快照无期权行 | — |
| 选股 | `~/ibkr-engine/config/stock_picks.json` → `stocks` | 成功（64） | NVDA AMD TSM AMAT MU SNDK LITE DELL NBIS CRWV MSFT META TSLA SPCX AAPL GOOGL JPM V BRK.B JNJ UNH MRK AMZN WMT XOM CVX CAT NFLX COST COP MPC ZION WAL LLY NEM AEM B AU GFI KGC WPM FNV RGLD SIG SII CEG VST TLN NRG NEE ETR BEP D AEP SO DUK XEL PCG AES OKLO SMR CCJ GEV BE |
| 关注·面板 | `~/ibkr-engine/config/watchlist_panel.json` | 成功（当前为空） | — |
| 关注·峰哥 | `stock_picks.json` → `watchlist` | 成功 | NOK |

标记：<span style="color:red">**【持仓】**</span> = 股票持仓；**【选股】/【关注】** = 名单命中。只列事实与来源，不写买卖建议。

---

## 1. 宏观

1. **中东：胡塞武装袭击利雅得机场**（10/10 起，路透称致 12–13 人死亡，十年来对沙特最严重袭击；10/11 再袭致 1 死）；**美国 FAA 警告航司沙特空域风险**，利雅得上空航班清空；特朗普称会「考虑」与沙特联手打击胡塞；海湾股市普跌；美军称拦停一艘试图突破对伊朗封锁的货船（Reuters / CNBC）。
2. **伊朗与霍尔木兹**：伊朗称美方对其重开霍尔木兹提案的回应「不充分」，审阅后再答复（Reuters 10/11–10/12）。
3. **俄乌「能源停火」**：特朗普 10/11 宣布俄乌能源停火，泽连斯基周一称俄方仍在无人机袭击、违反停火；特朗普转向俄柴油保供，分析师认为对柴油价缓解有限（Reuters / CNBC）。
4. **美元与利率**：美元在约 18 个月高位附近；Bloomberg 称利率冲击在 AI 行情下方扩散；CNBC 称垃圾债利差走阔「亮黄灯」；**本周有通胀数据（CPI/PPI）和大行财报**。
5. **大行观点**：高盛上调股票与债券评级（盈利强、衰退风险低）；摩根大通策略师称三季度盈利增长正向 AI 以外扩散。
6. **开盘**：S&P 500 周一开盘基本持平，**美光领跌科技**（CNBC 实时稿约 09:53 ET）。
7. 其他：诺贝尔经济学奖授予 Robert E. Hall 与 Michael Woodford；印度 9 月 CPI 5.54% 超预期；IMF 警告 AI 冲击就业；中国黄金进口创纪录。
8. **并购**（Finnhub merger）：**亚马逊洽购 AI 初创 Decart（约 70 亿美元，WSJ）**；**英伟达洽购/加注 Reflection AI（FT）**；IonQ 13 亿美元全股票收购 Elisity；STERIS 21 亿美元收购 Xodus Medical；Salesforce 收购 Loops；星巴克否认收购 Chipotle。

## 2. 公司（与股票池求交）

### 持仓命中
1. <span style="color:red">**【持仓】SPCX**</span>（亦在选股；快照持 1 股）· 上周四 Grain 800 MHz 频谱交易（约 80 亿美元现金）余波持续：周五 **Verizon 创 2002 年来最差单日**、T-Mobile 跌超 13%、AT&T 重挫，塔类 AMT（+9.3%）、SBAC（+7%～15%）、CCI 大涨；周一澳新电信股也跟跌。**FCC 批准 1.5 万颗 Starlink 直连手机卫星**。周末/周一观点：某分析师看 **41% 上行**（Starlink Mobile 进军无线）；SA 有「Hold」「$8B 频谱掩盖 AI 故事」等评论；Bernstein 称 CCI「最大受益者」；**报道称 SpaceX 寻求约 400 亿美元债务融资购买英伟达 GPU**；报道称**特朗普在新太空政策公布前买入至多 500 万美元 SpaceX 债券**（白宫称无利益冲突）；**ARK 卖出 SPCX**；马斯克称频谱是「最后关键一块」、与 Reliance 安巴尼公开互怼；另有「频谱交易使 SpaceX 更接近与特斯拉合并」评论稿；CNBC 周一大行观点汇总把 SpaceX 列为首条（Yahoo / SA / Benzinga / CNBC / Finnhub）。
2. <span style="color:red">**【持仓】INTC**</span>（快照 401 股）· **CEO 陈立武与博通 CEO 警告「资本紧缩」可能成为 AI 最大瓶颈**（CNBC 10/12）；陈立武称中国 AI 模型用户增长快、看好量子计算；芯片股上周为一个月来最差一周，周一盘前涨跌互现；「马斯克给英特尔出了新难题」（Terafab 相关）评论；Intel 与 Anaconda 合作、AI 工具下载达 5 亿次；最高法院审理 Intel 401(k) 案。**10/29 财报**临近。EDGAR 无新申报。
3. <span style="color:red">**【持仓】NOK**</span>（亦在关注；快照 11,010 股）· **诺基亚发布 50G/25G/10G PON 灵活方案（AI-ready 光纤宽带，新闻稿 10/12）**；EDGAR 无新申报。
4. <span style="color:red">**【持仓】IBKR**</span>（3.5761 股）· Yahoo 估值评论稿（称或低估约 17%，提及预测市场 ETF）；EDGAR 无新申报。

### 选股 / 关注命中（摘要）
5. **【选股】MU、SNDK** · **长鑫存储（CXMT）新芯片进展引发「中国存储威胁」，美光、SK 海力士下跌**，美光领跌开盘（CNBC / Yahoo）。
6. **【选股】NVDA、MSFT** · **微软将更多依赖自研 Maia 芯片做 AI 推理、降低对英伟达依赖**（CNBC 10/12）；英伟达洽购 Reflection AI；OpenAI 年化收入口径（约 500 亿 vs 700 亿美元）争议延续；Nadella 呼吁 AI「紧急刹车」；政府禁止微软等 8 家公司赞助绿卡。
7. **【选股】AMZN** · 洽购 Decart（约 70 亿美元）；亚马逊、Meta 裁员与 AI 投入并行评论。
8. **【选股】TSM** · **10/15（周四）三季度财报**，预期利润增约 65%；ASML 同周财报。
9. **【选股】JPM** · **本周大行财报**（JPM、高盛等），期权市场定价较大波动；JPM 上调 Biogen 评级。
10. **【选股】AAPL** · 新 CEO 相关稿；SpaceX Starlink 手机被视为新威胁（Munster）。
11. **【选股】GOOGL** · Waymo 首次举债 50 亿美元；轨道 TPU 卫星测试；**CEG 获谷歌购电协议**、**VST 获政府资金**（Stocktwits 电力周报）。
12. **【选股】TSLA** · SpaceX–特斯拉合并猜测稿；马斯克要 Terafab 每年测 10 款芯片。
13. **【选股】CRWV、NBIS** · 新云股走弱（IREN/CoreWeave/Nebius 处熊市）；CoreWeave 印度 240MW 项目。
14. **【选股】BE** · **10/22 发布三季报**（公司公告）；**GEV** 10/28 财报前瞻。
15. **【选股】XOM、CVX、COP、MPC** · 中东局势、油市重心东移、柴油保供相关评论。
16. **【选股】黄金组（NEM、AEM、B、AU、GFI、KGC、WPM、FNV、RGLD、SIG、SII）** · 公司级新闻很少；宏观面有中国黄金进口创纪录、中东避险。
17. 其他选股（WMT、COST、LLY、UNH、MRK、V、BRK.B、JNJ、CAT、NFLX、ZION、WAL、电力/核能组）本窗以评论稿为主。
18. **【关注】NOK** · 见持仓条。

### SEC EDGAR（10/09 15:48 ET 起，67/67 读取成功）
- **XEL** **8-K**（Item 8.01 其他事项）· 10/09 20:50 ET · AccNo `0000072903-26-000175`
- 例行：DELL 6 份 Form 144（10/09 晚）、OKLO 1 份 Form 144；NVDA、NEE 各 1 份 Form 4；JPM 等 424B2 共 34 份（结构性票据）

## 3. 盘中突发提示

- 本窗**无持仓公司的 8-K / 重大公告**；持仓相关主要是 SPCX 频谱交易余波和 INTC CEO 言论。
- 今日关注：美光/存储板块因 CXMT 走弱；中东（沙特、霍尔木兹）对油价的影响；本周 CPI/PPI 与大行、台积电财报。
- **IB Gateway 离线**：持仓为 10/10 快照，若周五后有成交，本报告持仓段可能过时；Gateway 重新登录后可手动重跑区间。
- 盘中新闻档（22:34 起）会继续接这个窗口。

---
来源：Finnhub、SEC EDGAR、CNBC RSS、Fed press RSS、合天引擎（MacBook）。只读，不下单，不含买卖建议。
