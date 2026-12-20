---
status: Accepted
date: 2026-12-20
decision-makers:
  - 峰哥
supersedes: []
superseded-by: []
tags:
  - market-data
  - 24x7
  - early
  - historical-bars
---

# ADR-0034：24/7 只读历史 K 线 `exchange="EARLY"` 双轨补盲与时间桶续画架构

> **一句结论**：在严格保持下单出口、下单合约与 `reqMktData` 实时流 100% 为 `SMART` 单轨的前提下，仅在只读 `reqHistoricalData` 中新增 `exchange="EARLY"` 补盲轨，补齐美股工作日 `20:00–21:00 ET` 与周五 `20:00`–周日 `21:00 ET` 的 24/7 历史 K 线，并辅以双向限流配额保留与时间桶精确续画。

---

## 1. 背景与问题陈述（Context & Problem Statement）

2026-12-20 本机实测 IB Gateway（`serverVersion=228`、`ibapi 1054.1`）确认：
- `reqHistoricalData(exchange="SMART", useRTH=0)` 仅覆盖 `23×5`（周日 `21:00`–周五 `20:00 ET`），周末查看 `ANT` 等 24/7 活跃标的时，历史曲线停在周五 `19:59` 盘后，与周六/周日实时价之间出现明显断层；
- 退役的 `exchange="OVERNIGHT"` 在 `serverVersion=228` 下直接报错 `10375`（「API版本228及更高版本不支持“隔夜”交易所。请改为使用“先行”交易所。」）；
- `exchange="EARLY", useRTH=0`（支持直接携带 `conId` 与 `primaryExchange`）完整返回工作日 `20:00–21:00 ET`（每日 60 根）与周五 `20:00`–周日 `21:00 ET` 的 Bruce ATS 真实成交分钟 K 线（`ANT` 实测 `1 min` 返回 1,757 根、`SPCX` 1,759 根，`5 mins` / `15 mins` / `1 hour` 均完整返回，成交量单位与 `SMART` 同为股数，且与 `SMART` 零重叠衔接）；
- 不支持 `EARLY` 的标的（如 `VWRA`）在 `SMART` 合约 `validExchanges` 中不含 `EARLY`；周末无成交的 24/7 标的（如 `KO`）返回 `162` 无数据文案。

---

## 2. 决策驱动因素与硬约束（Decision Drivers）

- **安全 / 资金红线**：报单唯一出口 `trading/submit.py`、下单合约路由与 `reqMktData` 实时流订阅严禁使用 `EARLY`、`BRUCE` 或 `OVERNIGHT`，100% 维持 `SMART` 单轨不变（承接 `ADR-0002`、`ADR-0010`、`ADR-0032`）。
- **限流与主轨隔离**：双轨共享全局历史窗口（`HIST_WINDOW_MAX=50 / 600s`，`HIST_MAX_IN_FLIGHT=2`），不得因 `EARLY` 补盲挤占 `SMART` 主轨、日 K 或 IV 序列请求。
- **缓存与数据真实性**：旧 `|ovn`（`OVERNIGHT`）缓存必须定向隔离失效，无 `EARLY` 历史柱时严禁伪造跨日 K 线或覆盖上一交易时段柱体。
- **测试与行数门禁**：保持所有文件棘轮上限不变，通过 `code_index.py check-flows` 与全量 `pytest`。

---

## 3. 备选方案对比（Considered Options）

| 方案 | 核心思路 | 优点 | 缺点与风险 | 结论 |
|---|---|---|---|---|
| **方案 A（入选）** | 交易/实时流维持 `SMART` 单轨，仅只读 `reqHistoricalData` 按 `validExchanges` 补拉 `exchange="EARLY"` 独立 `|early` 轨并合入展示 | 完整呈现真实 24/7 历史 K 线与 `20:00–21:00` 过渡走势；零资金安全边界改动；双向限流与空结果隔离清晰 | 需维护 `|early` 独立缓存键、组合 `bars_rev` 与跨轨间隔 | **采纳** |
| **方案 B（否决）** | 仅展示 `SMART` 曲线 + 周末脱离现价徽标 | 零额外历史请求 | 周末长达 49 小时中间走势全部缺失，无法复盘周末波动与趋势 | 否决（体验不足） |
| **方案 C（否决）** | 用 `exchange="EARLY"` 替换全部 `SMART` 下单与实时订阅 | 形式统一 | 违反 `ADR-0010`/`ADR-0032` 路由铁律，且 `EARLY` 不覆盖盘前/盘中/盘后常规交易时段 | 否决 |

---

## 4. 最终决策与理由（Decision Outcome）

1. **合约能力前置过滤与缓存隔离**（`ib/detail_cache.py`、`ib/detail_feed.py`）：
   - `_contract_row` 持久化 `validExchanges` 字段（`valid_exchanges`）；`_supports_early_locked` 对非 USD 或 `valid_exchanges` 显式不含 `EARLY` 的标的直接跳过，不再发 `reqContractDetails(EARLY)`。
   - `|early` 使用独立缓存键 `f"{key}|early"`；`load_symbol_disk_cache` 定向丢弃旧 `|ovn` 残留，保留 `SMART` 与新 `|early` 缓存。
   - 仅在 `weekend_24_7` / `early` 时段对 `|early` 采用 `60s` 刷新 TTL，其余 `23×5` 常规时段按 `slow_ttl`（6 小时）静默休眠。
2. **双向节奏保护与主轨配额预留**（`ib/detail_feed.py`）：
   - `_symbol_hist_busy` 纳入 `iv_bars_req`；增加 `HIST_CROSS_RAIL_GAP_SEC = 1.0`（双向 `SMART <-> EARLY` 间隔）与 `HIST_EARLY_RESERVE = 10`（为 `SMART` / 日 K / IV 永久预留至少 10 个 600s 窗口名额）。
   - `|early` 的 `200` / `10375` 仅退避 `|early` 轨自身，绝不污染 `SMART` 退避或写入 `no_sec_def_at`；空回包与非权限/非 pacing 的 `162` 无数据清空旧 `|early` bars 与错误文案并落盘；`ibapi_errors_alarms.py` 经 `is_early_benign_detail_error` 结构化识别为 `kind="hint"`（权限/pacing `162` 保留 `alarm`）。
3. **时段细分标注、组合 `bars_rev` 与严格时间桶续画**（`session_bands.py`、`stock_detail.py`、`stock_detail_live.py`、`desk-chart.js`、`stock-detail-chart.js`）：
   - `merge_session_bars` 保持周末与 `20:00–21:00` 机器码 `session="overnight"`（兼容 `ADR-0032`），未传显式旧 `windows` 时细化 `session_zh` 为 `24/7·周末` / `24/7·夜盘`。
   - `_chart_block` 输出包含双轨时间戳、根数、状态与 `ovn_count`/`ovn_err` 的组合 `bars_rev`，确保 `EARLY` 后到、空结果或恢复均能触发 `ws_panel.py` / `push.py` 推送整图。
   - `live_chart_bar` 对 `use_rth=1` 强制 `kind == "rth"`，移除 `d5` 跨日放宽；前端 `applyLiveBucket` 基于报价 `last_ts` 校验时间桶与细分时段，同桶原地更新、跨桶（同交易日）追加临时柱、跨交易日无历史柱时严格拒绝篡改。

---

## 5. 影响、后果与风险缓解（Consequences）

- **正向收益**：周六/周日及工作日 `20:00–21:00` 分钟/分时/五日图表完整展现真实成交走势、独立 `24/7·周末` 区块标签及无缝实时续画。
- **引入的新复杂度**：新增一条低优只读历史轨与双轨组合版本号 `bars_rev`。
- **缓解措施**：全局配额保留 `HIST_EARLY_RESERVE=10`、常规时段 6 小时 TTL 休眠、结构化良性错误降级为 `hint`，且全部行为固化进 `pytest` 正反例回归。

---

## 6. 跨模型 / 异构评审结论

写前并发 `plan-review` 收到 Codex 6 项边界提示（双轨限流/配额隔离、跨日时间桶防误篡改旧柱、无 `EARLY` 成交防伪造柱、旧 `|ovn` 缓存与空回包清理、双轨组合 `bars_rev`、结构化 `|early` 错误降级与资金边界断言），已全部吸收进本次设计与实现；写后将执行 `triad_review.py review` 复核。

---

## 7. 可证伪的验证门禁（Verification & Gates）

- [ ] `trading/submit.py` 与 `reqMktData` 零出现 `EARLY` / `BRUCE` / `OVERNIGHT`；单测断言 `EARLY` 仅出现于只读 `reqHistoricalData`。
- [ ] `test_chart.py`、`test_session_bands.py`、`test_stock_detail.py`、`test_chart_pro_interactions.py` 及全量 `pytest` `0` 失败。
- [ ] 全部文件行数守门、`code_index.py check-flows`、JS `node --check` 全绿。
- [ ] 沙盒浏览器 E2E 视觉核验 `盘后` → `24/7·周末` 连续走势与尾端圆点对齐。

---

## 8. 重开条件（Reopen Triggers）

1. IBKR 将 `24/7` 历史分钟 K 线合入 `exchange="SMART"` 返回时，可评估撤除 `|early` 双轨回归单轨。
2. IBKR 新增 `EARLY` 之外的新历史交易所或变更 `serverVersion` 协议/限流阈值时。
3. `EARLY` 历史查询在活跃期引发持续 `162` pacing 告警超过阈值时。

---

## 9. 关联文档与代码指针

- 承接 ADR：[ADR-0002](0002-physical-order-isolation-and-four-gate-safety.md)、[ADR-0010](0010-us-equity-23x5-and-api-contract-watchdog.md)、[ADR-0032](0032-us-equity-24x7-weekend-trading-and-ibapi-1054.md)
- 关键实现：[detail_cache.py](../../restart/engine/src/ibkr_engine/ib/detail_cache.py)、[detail_feed.py](../../restart/engine/src/ibkr_engine/ib/detail_feed.py)、[ibapi_errors_alarms.py](../../restart/engine/src/ibkr_engine/ib/ibapi_errors_alarms.py)、[session_bands.py](../../restart/engine/src/ibkr_engine/session_bands.py)、[stock_detail.py](../../restart/engine/src/ibkr_engine/stock_detail.py)、[stock_detail_live.py](../../restart/engine/src/ibkr_engine/stock_detail_live.py)、[desk-chart.js](../../restart/engine/src/ibkr_engine/web/static/desk-chart.js)、[stock-detail-chart.js](../../restart/engine/src/ibkr_engine/web/static/stock-detail-chart.js)
- 关联测试：`test_chart.py`、`test_session_bands.py`、`test_stock_detail.py`、`test_chart_pro_interactions.py`
