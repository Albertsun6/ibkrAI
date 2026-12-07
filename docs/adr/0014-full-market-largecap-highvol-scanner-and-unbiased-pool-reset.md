---
status: Accepted
date: 2026-12-08
decision-makers:
  - 峰哥
supersedes: []
superseded-by: []
tags:
  - screener
  - scanner
  - high-volatility
  - large-cap
  - universe
  - safety
---

# ADR-0014：模块 1.3.2 全市场百亿高波双轨扫描与主池无偏重构架构

> **一句结论**：针对旧主池受限于「S&P 500 ∪ Nasdaq-100 双指数盲区」与历史低波/已退市包袱、以及单靠 IBKR Scanner 或单靠离线批扫均触碰配额/实效瓶颈的问题，决定采用 **「L0 离线全美股百亿底池 × L1 盘中 IBKR 原生 Scanner 瞬时雷达双轨合流 + 打破旧 65 只默认保留权、全美股统一无偏重评主池 + `#screener` 双向切换与人工单向 `+ 关注` 晋升」** 架构，仅放行纯只读 `reqScannerSubscription` / `cancelScannerSubscription` 至 `ALLOWED_ECLIENT_METHODS`，放弃将 700+ 全市场标的直接灌入 `stock_picks.json` 常驻流。

---

## 1. 背景与问题陈述（Context & Problem Statement）

2026-12-08 对 WBS `1.3.2`（全市场大盘高波扫描扩展）开展行业标杆（Qullamaggie / SMB Capital / Tastytrade / IBKR TWS Workbench）调研与 Claude / Codex 异构只读评审，暴露出三项结构性问题：

1. **双指数盲区漏失最强高波大盘标的**：
   - 旧选股母池仅基于 `S&P 500 ∪ Nasdaq-100` 加 40 只手工 AI 股，导致大量市值 `≥ 100 亿美元`（`$10B+`）且 `20 日 ADR%` 显著高于 `3%` 的未入指成长龙头、次新大票与热门 ADR（如 `CRWV`、`RDDT`、`MSTR`、`RKLB`、`ASTS`、`ARM`）长期缺席候选视野。
2. **旧 65 只主池存在历史包袱与风格漂移**：
   - 原 `stock_picks.json`（64 只主表 + 1 只只读关注 `NOK`）混杂早期分散底仓与固定行业名单（如低波动公用事业/金矿配额），若不打散一视同仁按大盘高波标准重评，会让不达标低波票继续占据选股首页与 `40` 线实时行情预算。
3. **单一扫描路径的工程瓶颈与配额风险**：
   - **纯离线批扫**：无法感知盘中突发财报/新闻放量异动（`Stocks in Play`）；
   - **纯 IBKR `reqScannerSubscription`**：TWS API 单次硬上限 `50` 行（最多并发 10 路）、不返回买一卖一报价与历史日 K，也无法直接计算 `20 日 ADR%`；
   - **直接扩充常驻主池到 750 只**：若走现行 `/api/picks/scan`，会触发 750 只 `queue_daily_bars` + `queue_iv_bars`（1500 次 `reqHistoricalData`），瞬间击穿 `360/min` 限流与 `95` 线实时账本。

---

## 2. 决策驱动因素与硬约束（Decision Drivers）

- **安全与只读红线**：严守 [ADR-0002](0002-physical-order-isolation-and-four-gate-safety.md)，`placeOrder` / 报单入口物理唯一隔离在 `trading/submit.py`；仅向 `ALLOWED_ECLIENT_METHODS` 新增纯只读 `reqScannerSubscription` / `cancelScannerSubscription`，其余未用到的数据/扫描方法继续由 `MethodNotAllowed` 拦截。
- **配额与防误报约束**：承接 [ADR-0011](0011-ib-gateway-anti-deadlock-and-l7-freeze-guard.md) 与 [ADR-0013](0013-option-catalog-viewport-diff-stream-and-pacer-ledger.md)，盘中 Scanner 坚持**即扫即撤、0 常驻行情线占用、0 自动触发 `detail_feed` 历史拉取**；撤订时 IB 回报的 `error 162`（`API scanner subscription cancelled`）须像 `cancelHistoricalData` 一样纳入迟到撤单静默抑制，绝不污染 `api_health`。
- **数据诚信与去噪防误杀**：保留优质 ADR（如 `American Depositary Shares`）并禁止对证券名称做子串 `"unit"` 误杀（防止误剔 `UnitedHealth UNH`）；以 `5 日 ADR% ≥ 1.5%` 过滤现金要约收购横盘死水股；无损保留已有 IBKR 盘中实测点差；新晋标的若无公认中文名则 `name_zh` 保持 `""`，同步写入 `company_names_zh.yaml`。
- **与既有人工自选隔离**：顶层只读 `watchlist`（峰哥关注 `NOK`）与用户网页自选 `watchlist_panel.json`（WBS `1.1.4`）在主池重构与扫描过程中严格保持独立不被覆盖。

---

## 3. 备选方案对比（Considered Options）

| 方案 | 核心思路 | 优点 | 缺点与风险 | 结论 |
|---|---|---|---|---|
| **方案 A（入选）：L0 离线全美股百亿底池 × L1 盘中 IBKR 瞬时雷达 + 主池无偏重评** | 离线脚本用 `nasdaqtrader.com` + Nasdaq Screener + Yahoo v8 构建全美股百亿底池 `universe_largecap_hv.json` 并按同口径打散重评 `stock_picks.json`；盘中人工点击「全市场雷达」发 4 路即用即撤 Scanner 与 L0 内存 Join；池外标的通过 `+ 关注` 单向晋升 | 彻底消除双指数盲区与旧池包袱；兼顾 `20 日 ADR%`/`RS` 全量基准与盘中 `Stocks in Play` 异动；0 常驻流占用、不撞历史限流 | 需放行 2 个 Scanner 只读方法并做好 `162` 抑制、单飞冷却及双层股/优先股去噪 | **采纳** |
| **方案 B（否决）：纯离线 L0 批扫，不接 IBKR Scanner** | 仅定期跑离线脚本查全市场列表 | 不改 `ALLOWED_ECLIENT_METHODS` | 盘中抓不到突发财报/期权放量异动股，退化为隔夜静态表 | 否决 |
| **方案 C（否决）：直接把 750 只全放进 `stock_picks.json` 复用 `/api/picks/scan`** | 放大主池 JSON 至全美股百亿 | 无须区分视图 | 95% 标的 `deferred` 无报价，点扫描立刻触发 1500 次 `reqHistoricalData` 打爆配额 | 否决 |

---

## 4. 最终决策与理由（Decision Outcome）

1. **L0 全美股百亿底池（`universe_scanner.py` + `scripts/build_largecap_universe.py` → `config/universe_largecap_hv.json`）**：
   - 采用 `nasdaqtrader.com` 官方上市目录与 `Nasdaq Screener API` 识别全美股普通股与优质 ADR，通过正则单词边界 `\b(warrants?|rights?|units?|preferred|debentures?|notes\s+due|...)\b` 及 `^`/`$` 精确剔除 ETF/权证/优先股/债券（绝不误杀 `UnitedHealth` 等正常公司），并合并双层股权（`GOOGL`/`GOOG`、`BRK.B`/`BRK.A` 等）；
   - 统一复用 `picks_volatility.py` 口径计算 `adr20`、`adr5`（防收购死水锁）、`atr20`、`rs`（全百亿池横截面百分位）、`adv_usd`、`spread_pct`（旧池已有 `IBKR 盘中实时报价` 时无损保留）与十分位 `liq_score`（1–10）。
2. **彻底打破旧 65 只默认保留权，无偏重构主池（`config/stock_picks.json`）**：
   - 将旧 65 只主表标的与 L0 全美股百亿底池置于完全同等硬标准下评估（`mcap >= $10B`、`adr20 >= 3.0%`、`adr5 >= 1.5%`、`adv_usd >= $50M`、`liq_score >= 6`、`spread_pct <= 2.5%`），不达标者淘汰，全市场最优 Top ~45 只进入新版大盘高波主池（严格保留 `len(rows) > PICKS_LINE_BUDGET(40)` 使既有限流分页保持有效），同步生成 `restart/screening/picks/output/pool_reeval_report.md` 留存/淘汰对照审计清单；
   - 完整保留 `stock_picks.json` 顶层只读 `watchlist`（`NOK`）与独立的 `watchlist_panel.json`。
3. **L1 盘中 IBKR 原生 Scanner 瞬时雷达（`ib/ibapi_scanner.py` + `ibapi_session.py` + `constants.py` + `pacing.py`）**：
   - 仅放行 `reqScannerSubscription`（归入 `MARKET_REQ_METHODS`）与 `cancelScannerSubscription`（归入 `CANCEL_METHODS`）；
   - 每次人工点击触发最多 4 路互补扫描（`HOT_BY_VOLUME` / `TOP_PERC_GAIN` / `TOP_PERC_LOSE` / `OPT_VOLUME_MOST_ACTIVE`），`usdMarketCapAbove` 传实际美元 `"10000000000"`，带进程级单飞锁 + 5 秒冷却缓存；
   - 收到 `scannerDataEnd`、错误或 3 秒超时后保证幂等调用 `cancelScannerSubscription`；在 `_send()` 与 `on_ib_error()` 精准压制撤单回执 `162 API scanner subscription cancelled`。
4. **独立路由、AI 只读范围与 `#screener` 双向切换（`routes_desk.py` / `ai_tools_core.py` / `desk-grid.js`）**：
   - 新增只读 `GET /api/picks/universe` 与人工触发 `POST /api/picks/universe-scan`（Gateway 离线自动降级纯 L0；严禁调用 `detail_feed.queue_daily_bars` / `queue_iv_bars`）；
   - AI 工具 `picks_screener_rank` 新增 `scope="picks" | "universe"`（`universe` 仅只读 L0，不调扫描器）；
   - `#screener` 顶栏提供「当前主池 / 全市场百亿」切换与「全市场雷达」按钮、盘中异动/池外机会快滤，并修复 `addCheckedToWatch` 使其同步 `POST /api/watchlist` 落盘服务端 `watchlist_panel.json`。

---

## 5. 影响、后果与风险缓解（Consequences）

- **正向收益**：彻底打通「全美股百亿高波底池覆盖（消除双指数盲区）+ 盘中异动雷达捕捉 + 干净无偏大盘高波主池」，且实盘行情线与历史数据限流安全零退化。
- **引入的新复杂度或代价**：需维护一份离线全市场快照 `universe_largecap_hv.json` 与重评对照脚本；既有测试中写死旧版黄金 11 只/电力 18 只或禁止 `reqScannerSubscription` 的断言需同步演进为大盘高波契约门禁。
- **针对性缓解措施**：L0 下载采用按日分目录缓存 + 429 指数退避 + 原子替换；IBKR Scanner 单飞冷却防连点撞 10 路并发上限；所有只读与报单边界由静态 + 单测全量门禁兜底。

---

## 6. 跨模型 / 异构评审结论

2026-12-08 落地前并发执行 **Claude CLI（`--permission-mode plan`）** 与 **Codex CLI（read-only）** 异构复核，关键审查意见已全部吸收：
1. 在 `test_no_place_order.py` 与 `constants.py` 严格同步白名单门禁，仅放行 2 个扫描方法，其余未用方法保持拒绝；
2. 补齐 `cancelScannerSubscription` 引起的 `error 162` 静默压制、幂等撤单与单飞 5 秒冷却；
3. 严禁复用 `/api/picks/scan` 的全池历史 K 线排队列逻辑，`/api/picks/universe*` 与 AI `scope="universe"` 物理隔离 `detail_feed`；
4. 明确全美股重评同步保留 `stock_picks.json` 顶层 `watchlist`（`NOK`）、避免用 `"unit"` 子串误杀正常股票，并对已有 `IBKR 盘中实时报价` 实测点差做无损保留。

---

## 7. 可证伪的验证门禁（Verification & Gates）

- [x] `constants.py` 仅放行 `reqScannerSubscription` / `cancelScannerSubscription`，`test_no_place_order.py` 验证其他方法仍抛 `MethodNotAllowed` 且 `placeOrder` 仍唯独隔离在 `trading/submit.py`；
- [ ] `test_full_market_scanner.py` 验证 L0 去噪防误杀（含 `UNH`/ADR/双层股/优先股）、`adr5` 死水锁、L1 `IbapiScannerMixin` 幂等撤单与 `162` 抑制、离线降级及 AI `scope="universe"` 只读隔离；
- [ ] `universe_largecap_hv.json` 真实构建通过，且无偏重构后 `stock_picks.json` 100% 满足大盘高波口径并同步一致 `company_names_zh.yaml`；
- [ ] `python3 scripts/code_index.py sync --write`、`node --check` 与 `restart/engine/tests` 全量 `pytest` 0 failed，且 `18789` 沙箱浏览器 E2E 实测通过。

---

## 8. 重开条件（Reopen Triggers）

1. 若 IB Gateway 升级或权益市场结构变化导致 `STK.US.MAJOR` + `usdMarketCapAbove` 参数失效，须重查 `reqScannerParameters` XML 并更新扫描模板；
2. 若 Nasdaq Screener API 或 Yahoo v8 长期不可用（覆盖率低于 `80%`），须切换至 FMP / Polygon / SEC + EOD 替代批量数据源；
3. 若未来决定为全美股选股提供盘中全量真实 NBBO 刷新，须另立 ADR 评估分时批采或第三方报价源，严禁直接突破 95 线常驻订阅上限。

---

## 9. 关联文档与代码指针

- 关联规格 / 手册：[合天功能规格_WBS.md](../合天功能规格_WBS.md)（模块 1 · `1.1.1` / `1.1.3` / `1.3.2`）
- 关键实现文件：`restart/engine/src/ibkr_engine/universe_scanner.py`、`restart/engine/src/ibkr_engine/ib/ibapi_scanner.py`、`scripts/build_largecap_universe.py`、`restart/engine/src/ibkr_engine/web/routes_desk.py`、`restart/engine/src/ibkr_engine/web/static/desk-grid.js`、`restart/engine/src/ibkr_engine/ai_tools_core.py`
- 关联测试文件：`restart/engine/tests/test_full_market_scanner.py`、`restart/engine/tests/test_no_place_order.py`、`restart/engine/tests/test_stock_picks.py`、`restart/engine/tests/test_picks_high_vol.py`

---

## 10. 协议参数实盘修订记录（2026-12-08）

依据 §8.1 重开条件，2026-12-08 美股盘中在实盘网关 `4001`（`serverVersion 226`）验收 L1 扫描时，发现原 `TagValue("usdMarketCapAbove", "10000000000")` 触发网关拒单 `162: Scanner filter usdMarketCapAbove is disabled.`。经直查活网关 `reqScannerParameters()` XML 实证并四路实测通过后，作如下增量修订（原 §1–§9 历史结论不改写）：

1. **有效过滤器模板**：`MKTCAP`（`access=allowed`）在 `STK.US.MAJOR` 上改为 `TagValue("marketCapAbove1e6", ...)`（单位：**百万美元**，由 `_format_mcap_millions()` 用十进制向上取整换算且最低 `"1"`，如 `$10B` → `"10000"`、`128.14 亿` → `"12814"`）；同时叠加 `TagValue("stkTypes", "exc:ETF")` 原生剔除 ETF 并保留美股正股与 ADR。
2. **撤订限流与状态分级**：`_cancel_scanner_idempotent()` 仅在 `_send("cancelScannerSubscription", req_id)` 返回 `True` 时标记已撤，否则短退避重试并纳入 `_pending_scanner_cancels` 待续撤、满 6 路暂缓新扫防撞 10 路上限；扫描结果明确区分 `ok` / `partial`（部分通道成功）/ `error`（全失败或全超时，绝不覆写缓存），冷却缓存键绑定有效参数。
3. **跨源市值口径说明**：IBKR Scanner 内部市值（含 ADR 折算）与 L0 Nasdaq Screener 口径在 `$10B` 门槛边缘允许存在少量单边可见差异，池外命中统一经 `is_excluded_security` 代码级兜底后再入 `radar_hit_count`。
