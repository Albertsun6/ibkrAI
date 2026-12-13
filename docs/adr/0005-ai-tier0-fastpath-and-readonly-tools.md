---
status: Accepted
date: 2026-12-06
decision-makers:
  - 峰哥
supersedes: []
superseded-by:
  - ADR-0022 (本地白名单条款局部演进替代)
tags:
  - ai-copilot
  - tier-0
  - readonly-tools
  - stock-screening
  - security
---

# ADR-0005：AI 副驾二期 Tier-0 确定性快车道与只读工具扩展（17→20）

> **一句结论**：在保持 [ADR-0004](0004-ai-copilot-gemini4-multimodal-dock.md)“全线 Gemini 4 原生多模态 + 底部悬浮命令胶囊”主体链路与 [ADR-0002](0002-physical-order-isolation-and-four-gate-safety.md) 唯一报单入口物理隔离不变的前提下，在 `/api/ai/stream` 前置一层极薄的 **Tier-0 整句白名单确定性快车道**（`ai_tier0.py`），并将单源受控工具内核从 **17 项扩展至 20 项**（新增 3 项纯只读专业交易台工具：`picks_screener_rank`、`risk_and_alarms`、`order_history_trace`），引擎挂单改撤预览与 `AudioWorklet` 语音管线单独留待后续立项。

---

## 1. 背景与问题陈述（Context & Problem Statement）

[ADR-0004](0004-ai-copilot-gemini4-multimodal-dock.md) 与模块 1 大盘高波选股引擎上线后，日常看盘仍存在两处明显断层：
1. **极简口令往返云端耗时**：仅输入“打开持仓”“切到 NVDA”“NVDA 现价”“保证金告警”等无歧义固定短令时，也必须等待云端大模型推理并多轮回传，耗费 1–3 秒且受外部 API 波动影响。
2. **新数据面尚未接入 AI 工具核**：大盘高波 9 列指标（`20日ADR%`、`rVol`、`IV Rank`、`RS` 等）、`alarm_notices` 保证金告警台账与 `order_change_log` 挂单时域轨迹已存在于引擎，但 17 项旧工具只能查单股或静态列表，无法让 AI 跨池排行或完整追溯挂单生命周期。
3. **并行开发隔离诉求**：主仓库同时存在针对下单/挂单核心链路（`ai_actions.py`、`order_history_store.py`、`engine_snapshot.py`、`runtime.py` 等）的并行迭代，本次扩展必须做到物理路径与合并面零冲突。

---

## 2. 决策驱动因素与硬约束（Decision Drivers）

- **安全与资金隔离红线**：`ai_tier0.py` 与 3 项新增工具严禁导入 `trading.*`、`AIActionBroker`、`prepare_order_preview` 或 `manage_draft`，调用 `exec_ai_tool` 时强制锁定 `ai_broker=None` 与精确白名单；任何 `.py` 文件绝不触碰 `placeOrder` / `reqGlobalCancel`。
- **绝不误截胡原则**：Tier-0 宁可漏放给 Gemini 4，绝不强行拦截带分析、期权、否定、疑问或多意图的自然语言指令。
- **不触发额外行情订阅与账号脱敏**：查现价只读内存与本地缓存（绝不发 `reqMktData`），无本地数据时主动放行给模型；所有告警与订单自由文本出站前强制按字段白名单构造并脱敏账号、限制长度并声明不可信数据边界。
- **真实延迟口径**：本地内存导航、账户快照、告警与缓存现价热路径在毫秒级完成（`< 50ms` 级别）；`picks_screener_rank` 涉及全池指标读取与横截面计算，在磁盘冷缓存首次读取时会高于 50ms，不把零模型与全场景 `< 50ms` 混为一谈。

---

## 3. 备选方案对比（Considered Options）

| 方案 | 核心思路 | 优点 | 缺点与风险 | 结论 |
|---|---|---|---|---|
| **方案 A：前置整句白名单 Tier-0 + 3 项直连只读工具（入选）** | 在 `ai_tier0.py` 仅匹配 `<=36` 字整句纯只读/跳页口令；3 项新工具写死在 `ai_tools_core.py` 并从 `/api/ai/act` 以 `ai_broker=None` 直连执行 | 彻底零模型误截胡风险；`ai-chat.js` 零槽位污染；`/api/ai/act` 与 `ai_actions.py` 物理隔离免并行合并冲突 | 仅覆盖纯文本 `gemini-4-hydrogen` / `auto` 的固定口令，`gemini-4-carbon` 等深聊模式保持透传 | **采纳** |
| **方案 B：全模型复用 `ai_router` 关键词模糊切分 + 扩展 `AIActionBroker`** | 复用 `ai_router.py` 模糊关键词把普通问句截流本地并把新工具注册进 `ACTION_TOOL_NAMES` | 命中句式略多 | 易把“看看 NVDA 能不能买”误截胡为跳页；修改 `ai_actions.py` 与并行分支直接冲突 | 否决 |
| **方案 C：前端 JS 本地硬编码拦截请求** | 浏览器端直接拦截文本跳页，不走后端 `/api/ai/stream` | 不占 HTTP 请求 | 无法进 SQLite 会话历史与审计表，切回 Gemini 追问失去上下文记忆 | 否决 |

---

## 4. 最终决策与理由（Decision Outcome）

### 4.1 Tier-0 确定性快车道（`ai_tier0.py`）
1. **触发前置条件**：在 `/api/ai/stream` 完成面板鉴权、CSRF、请求体大小与媒体校验之后、任何模型状态探测之前触发，且仅当 `not has_media`、`body.tier0 is not False` 且 `provider in {"gemini-4-hydrogen", "auto"}`。`gemini-4-carbon`（深度投研）、`codex`、`local-llm` 及多模态请求一律不截流，保持原模型语义一致。
2. **严格整句白名单与放行铁律**：
   - 长度 `> 36` 字、含句读/问号（`，,；;。！？!?`）、否定词（`不要`/`别`/`不是`/`not` 等）、疑问/评估/分析/交易/期权/复合连接词，一律放行返回 `None`；
   - **绝不从界面 `context["symbol"]` 猜测缺省标的**，必须用户明确说出代码；
   - 仅覆盖 5 类精确口令：`tier0_nav`（明确导航动词 + 精确页名/合法 ticker，物理排除 `place`/`drafts`/`ai-drafts` 下单草稿页）、`tier0_quote`（单标的本地现价，缺失时放行模型绝不编造或回「无」）、`tier0_account`（账户净值与保证金摘要）、`tier0_alarms`（保证金与系统告警）、`tier0_picks_rank`（大盘高波选股排行 Top 10）。
3. **会话归属、原子落盘与版本防竞态失效**：
   - 显式模式下沿用原 `session_id`/`thread_id`，`auto` 模式下沿用 `session_id` 或 `auto_threads.gemini`，绝不顶掉已有的 `gemini`/`codex` 会话；无会话时才新发 `gm_` 前缀 ID。
   - 新增 `ai_store.append_ai_turn` 在**单事务**中同时写入 `user` 与 `assistant` 记录，写库成功后再执行 `invalidate_gemini_thread(sid)` 递增 RAM 版本号并失效 `_GEMINI_THREADS`（写库失败则报错中止，不发伪成功或 `ui_action`）。
   - `gemini_live.py` 在回合开始读取版本号，结束写回 `_GEMINI_THREADS` 时核验版本未变化才写入，消除旧轮并发回填覆盖 Tier-0 历史的竞态；前端 `ai-chat.js` 收到 `target === "tier0"` 时保留既有 `activeAutoTarget` 与 `autoPinnedCloud`，不串槽、不掉云端锁定。

### 4.2 三项交易台纯只读工具扩展（17 → 20）
1. **`picks_screener_rank`**：在请求内深拷贝 `load_stock_picks` 后调用 `list_metrics.build_metrics(..., refresh=False)`，单次读取 `engine.broker.quotes()` 同源抽取 `lasts` 与 `quote_facts`，严格枚举校验 `preset` / `sort_by` / `order` 与 `limit (1..30)`；过滤绝不缺值穿透、排序剔除缺失指标并汇报 `missing_metric_count`、离线缺 IV 保持 `None` 并标注 `iv_source` 与 `price_source`。
2. **`risk_and_alarms`**：单次读取 `engine.snapshot()`，统一复用引擎已计算好的 `pnl` 与 `cushion_thresholds`（未连接或账户未就绪时显式标明 `margin.status` 为未知），汇总 `alarm_notices` 持久化告警与提示并拆分 `alarms`/`hints`，只暴露 `account_masked` 且所有文本经 `sanitize_ai_text` 脱敏防原始账号泄漏。
3. **`order_history_trace`**：按白名单字段返回活动挂单、`engine.order_history`、`engine.orders_archive(..., limit=limit+1)` 与 `order_change_log` 最近记录；当无单号直查 `order_change_log` 时先在 SQL `WHERE` 过滤 `symbol` 再按 `limit + 1` 截断，准确汇报 `truncated`。
4. **安全与单次审计接线**：3 项工具加入 `mcp_readonly.TOOLS`（均设 `readOnlyHint: True`，不加入 `ACTION_TOOL_NAMES`），通过 `_post_act` 经 `/api/ai/act` 分流到 `exec_ai_tool(..., ai_broker=None, allowed_tools=CORE_DIRECT_READONLY_TOOLS)` 并直接返回，确保双端复用且每次调用**恰好写入 1 条**工具审计日志。

---

## 5. 影响、后果与风险缓解（Consequences）

- **正向收益**：极简切页、现价与风险口令免去大模型往返延迟与配额消耗；AI 副驾首次具备按 `ADR%`/`rVol`/`IV Rank`/`RS` 横向选股排序、排查保证金告警及追溯改单轨迹的只读能力；完全绕开并行下单主链路修改面。
- **引入的新代价**：工具总数由 17 增至 20，需在 Gemini Live / REST 与 `mcp_readonly` 同步维护三套接口对齐；`test_ai_copilot_actions.py` / `test_ai_gemini4_multimodal.py` 需同步更新工具总数断言。
- **缓解措施**：以单源内核 `ai_tools_core.py` + `mcp_readonly.TOOLS` 统一驱动全引擎声明与执行；建立 `test_ai_tier0_and_tools.py` 锁定正反语料、源码隔离与并发版本号回归测试。

---

## 6. 跨模型 / 异构评审结论（Claude + Codex 只读并发评审，2026-12-06）

- **Claude P0/P1/P2 全部吸收**：3 项工具精确写入 `mcp_readonly.TOOLS`（排除出 `ACTION_TOOL_NAMES`）并在 `/api/ai/act` 以 `ai_broker=None` 直调 `exec_ai_tool`（去掉重复 `record_tool_audit`）；`ai_tier0.py` 静态隔离扫描、严禁 `context["symbol"]` 补位、排除下单页与否定/疑问句、无本地报价放行模型、`risk_and_alarms` 强制替换告警正文账号、`order_history_trace` 显式传 `limit`、新增 `ADR-0005`。
- **Codex P0/P1/P2 全部吸收**：前置校验放在面板鉴权/CSRF/媒体校验之后与模型探测之前；`ai-chat.js` 分离 `autoSessionId` 与槽位线程防止 `tier0` 污染 `codex`/`gemini` 槽位；`gemini_live.py` 增加 `_GEMINI_THREADS_LOCK` + 版本号防止并发旧轮回填覆盖；`ai_store.append_ai_turn` 单事务写整轮并在写库失败时报错中止；`picks_screener_rank` 深拷贝防污染缓存且缺值剔除/并列按代码排；3 项工具全字段白名单出站 + `untrusted_data_notice`。

---

## 7. 可证伪的验证门禁（Verification & Gates）

- [x] `test_ai_tier0_and_tools.py` 全绿：源码物理隔离扫描、≥100 句误截胡放行语料、无密钥/离线本地命中、CSRF/跨站/媒体门禁、并发版本号防覆盖、原子回滚、前端 Node VM 会话不串槽、3 项工具口径与账号脱敏全覆盖。
- [x] `test_ai_router.py`（未修改用例全绿）、`test_ai_copilot_actions.py`、`test_ai_gemini4_multimodal.py`、`test_no_place_order.py`、`test_structural_unification.py` 与全量 `pytest` 零失败。
- [x] 沙箱浏览器视觉 E2E 实测确认：输入“打开挂单”“保证金告警”“大盘高波排行”均触发 `⚡ Tier-0` 胶囊渲染、页面正常切换与数据呈现，Console 零报错、HTTP >=400 为零。

---

## 8. 重开条件（Reopen Triggers）

1. 当后续启动“引擎既有挂单改撤预览”工具（涉交易态受控写操作与手工单防线）或“Gemini Live `AudioWorklet` 音频管线重构”时，需新建 `ADR-0006` 单独裁决安全门与协议变更。
2. 若需调整 Tier-0 接入范围（例如扩展至 `gemini-4-carbon` 或增加新的可逆快捷写入命令），应重评并修订白名单安全门。

---

## 9. 关联文档与代码指针

- 前置决策：[ADR-0004](0004-ai-copilot-gemini4-multimodal-dock.md) · 安全红线：[ADR-0002](0002-physical-order-isolation-and-four-gate-safety.md)
- 功能规格：[合天功能规格_WBS.md](../合天功能规格_WBS.md)
- 关键实现文件：`../../restart/engine/src/ibkr_engine/ai_tier0.py`、`../../restart/engine/src/ibkr_engine/ai_tools_core.py`、`../../restart/engine/src/ibkr_engine/ai_store.py`、`../../restart/engine/src/ibkr_engine/mcp_readonly.py`、`../../restart/engine/src/ibkr_engine/gemini_live.py`、`../../restart/engine/src/ibkr_engine/web/routes_ai.py`、`../../restart/engine/src/ibkr_engine/web/static/ai-chat.js`
- 关联测试文件：`../../restart/engine/tests/test_ai_tier0_and_tools.py`、`../../restart/engine/tests/test_ai_router.py`、`../../restart/engine/tests/test_ai_gemini4_multimodal.py`、`../../restart/engine/tests/test_ai_copilot_actions.py`