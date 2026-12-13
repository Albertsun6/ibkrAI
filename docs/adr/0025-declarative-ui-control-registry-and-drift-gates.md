---
status: Accepted
date: 2026-12-13
decision-makers:
  - 峰哥
supersedes: []
superseded-by: []
tags:
  - ai-copilot
  - ui-control
  - drift-gate
  - security
  - documentation
---

# ADR-0025：全站非下单界面操作统一声明式注册总线（`ui_control`）、三层防漂移门禁与「一源四用」手册/领航演进架构

> **一句结论**：在严守 [ADR-0002](0002-physical-order-isolation-and-four-gate-safety.md) `trading/submit.py` 唯一报单物理隔离与 [ADR-0022](0022-unified-order-preview-and-local-ai-toolset.md) 本地单轮 `≤ 9` 工具防幻觉上限的前提下，决定采用「后端单一真源注册表 `ai_ui_catalog.py` + 前端纯视图总线 `ai-ui-registry.js` + 物理隔离交易桥接 `ai-order-bridge.js` + 唯一纯视图工具 `ui_control` + 三层防漂移治理（原地声明 + 提交期 CI 双向门禁与存量控件 ID 快照 + 定期沙盒 E2E 巡检）」方案，放弃「为每个按钮注册独立 LLM 工具」、「靠纯定期脚本事后同步」与「外部 CDP/视觉模拟点击」方案。

---

## 1. 背景与问题陈述（Context & Problem Statement）

1. **界面操控覆盖存在断层**：既有 [ai-chat.js](../../restart/engine/src/ibkr_engine/web/static/ai-chat.js) 的 `applyUiAction` 仅硬编码少量零散界面动作，且与 `open_order_preview` / `open_order_ticket` / `open_order_action_preview` 交易预览事件混写在同一分发器中；日常高频使用的 5 套护眼主题、统一列表排序/筛选/列预设/多图网格、个股 7 大子页签与 K 线主副图指标、期权链过滤、报表/记账/新闻筛选与播报等均未纳入统一注册体系。
2. **上下文盲区与棘轮余量逼近上限**：前端 `currentContext()` 仅回传 `{ page, symbol }`；同时 `ai-chat.js` 在 `v1.26.0` 已达 `1926/1930` 行（余量仅 4 行）、`ai_tools_core.py` 已达 `1098/1120` 行，必须通过模块化拆分解耦。
3. **高频迭代防漂移与三期一源四用诉求**：界面控件高频增删改易导致注册表与真实页面脱节；同时三期规划基于同一份操作注册表自动产出图文手册、配音短视频教程与应用内 AI 实景领航，需在一期底座强制预留静态元数据字段以实现零返工衔接。

---

## 2. 决策驱动因素与硬约束（Decision Drivers）

- **安全 / 资金红线**：
  1. `placeOrder(`、`.transmit = True`、`reqGlobalCancel(` 物理唯一限制在 `trading/submit.py`；
  2. **纯视图与交易预览物理双轨隔离**：`ai-ui-registry.js` 零出现 `OrderHub`/`OrderModal`/`IbkrOrderTicket`/`order-ticket`，仅接收封闭白名单 `ui_control` 信封；交易预览与数据刷新事件由独立 `ai-order-bridge.js` 承接，并通过只读 `navigationGuard` 钩子在存在编辑中票据或打开核对弹窗时阻止冲突跨页导航；
  3. **零 SQLite 业务写盘 / 零 IBKR 写请求与副作用分级**：`ui_control` 零写入业务 SQLite、零发起 IBKR 写请求（跨页未知标的校验复用共享路由校验链，可能触发只读合约查询）；允许写入白名单客户端偏好 `localStorage` 键；具有导出下载或云端 TTS 外发副作用的动作单列 `ui_side_effect` 子标签并继承隐私与用户授权策略；
  4. **禁模拟点击与防注入**：`ai-ui-registry.js` 及所有注册 handler 严禁对任意选择器或 `highlight_target` 调用 `.click()`/`dispatchEvent()`，仅能调用模块显式 API；新增视图上下文字段经 `ai_ui_catalog.py` 闭合枚举白名单清洗，绝不进入 `routes_orders.py` 与语音下单冻结上下文。
- **防小模型幻觉与低延迟**：
  - 严守 `ADR-0022` 单轮 `MAX_LOCAL_TOOLS_PER_TURN = 9`；一期收敛为 **16 个高内聚幂等 `action_id`**（覆盖 5 大高频域约 30 项操作），全通道枚举上限 `≤ 16`，本地 `18080` 按页进一步裁剪至 `6–10` 项；
  - `ui_navigate` 专责跨页路由，`ui_control` 专责页内状态与控件操控，CI 断言单语义零重叠；
  - 全局总开关 `IBKR_AI_UI_CONTROL_ENABLED` 由 `ai_ui_catalog` 统一判断，全 6 条通道（SSE / Codex / 本地 `18080` / Gemini 4 Live / `ai_tier0` / `18082`）共用执行期总校验器。
- **可维护性与防漂移约束**：
  - 遵循全部单向行数棘轮（`ai-chat.js` 降至 `~1845` 行，`ai_tools_core.py < 1120`）；
  - 借鉴 W3C/Chrome 社区草案阶段的 WebMCP 声明式页面能力注册思想（不依赖未定稿浏览器原生 API），配合合天既有 `test_structural_unification.py` 双向门禁与存量未分类控件 ID 快照，实现新增未分类控件零容忍。

---

## 3. 备选方案对比（Considered Options）

| 方案 | 核心思路 | 优点 | 缺点与风险 | 结论 |
|---|---|---|---|---|
| **方案 A（入选）** | 后端 `ai_ui_catalog.py` 单一真源 + 前端纯视图 `ai-ui-registry.js` 与交易桥接 `ai-order-bridge.js` 双轨隔离 + 唯一工具 `ui_control`（16 项高内聚幂等动作）+ 提交期 4 项 CI 硬门禁 + 二期定期沙盒 E2E 巡检 + 元数据预留「一源四用」 | 单轮工具稳守 `≤ 9`；`ai-chat.js` 显著瘦身；物理隔离资金边界；新增/删除控件在提交期零时间窗拦截；零返工支撑三期图文/视频/领航 | 一期需建总线与 4 项门禁，二期逐项清零存量长尾控件 | **采纳** |
| **方案 B（否决）** | 为全站 40–60 个页面操作分别注册独立 LLM 工具 | 模型无需二次拼装 `action_id` | 撞碎 `ADR-0022` `≤ 9` 工具红线，小模型幻觉激增 | 否决 |
| **方案 C（否决）** | 纯定期扫描 DOM 自动注册，或接外部 CDP / 视觉截屏模拟点击 | 理论上免前端注册 | 存在漂移时间窗且易误放开资金/确认按钮，CDP 延迟高且易受排版与新闻注入破坏 | 否决 |

---

## 4. 最终决策与理由（Decision Outcome）

1. **三期演进路线**：
   - **一期（本 ADR 立即实施）**：落地 `ai_ui_catalog.py`、`ai-ui-registry.js`、`ai-order-bridge.js`、`ui_control`（16 个幂等动作覆盖全局外壳与 5 套主题、统一列表与多图网格、个股 7 页签与 K 线周期指标、期权链过滤、报表/记账/新闻筛选与播报）、全 6 通道统一校验与总开关、4 项提交期 CI 硬门禁（含存量未分类控件 ID 快照）；
   - **二期（一期验收后推进）**：补齐挂单筛选/报表深层/记账弹窗预填/状态设置卡片 4 大长尾域，将存量未分类控件快照清零至 `∅`，并落地 `scripts/audit_ai_ui_coverage.py --e2e` 定期沙盒巡检；
   - **三期（纳入后期需求池，暂缓）**：依托一期预留的 `doc_title` / `highlight_target` / `narration_tpl`，在离线脱敏 Demo 沙盒上建设场景剧本引擎、自动图文手册、神经女声配音短视频（成品不进 Git）与应用内 AI 实景领航。
2. **双轨物理隔离与交易中守卫**：`ai-order-bridge.js` 独立承接 `open_order_*` / `refresh` / `range_strategy` / `select_op_id`，并向 `DeskAIUIRegistry` 注入只读 `navigationGuard` 钩子；`ai-ui-registry.js` 拒绝任何混入 `open_order_*` 的载荷，并维护 `action_instance_id` 幂等去重、页面代际号 `viewGen` 与组件 `ready` 等待状态机。
3. **跨页路由复用与统一总开关**：抽取 `ai_actions.resolve_and_validate_ui_navigation` 供 `ui_navigate` 与 `ai_ui_catalog` 共用，仅服务端生成 `navigate_first`；`IBKR_AI_UI_CONTROL_ENABLED=0` 由 `ai_ui_catalog.is_ui_control_enabled()` 统一控制 6 通道秒级回滚。

---

## 5. 影响、后果与风险缓解（Consequences）

- **正向收益**：覆盖全站 5 大高频域约 85% 日常鼠标点击；`ai-chat.js` 降至 `~1845` 行解除棘轮压力；防漂移从人工记忆升级为提交期 CI 确定性阻断；三期教程/领航零返工。
- **引入的新复杂度**：新增 `ai_ui_catalog.py`、`ai-ui-registry.js`、`ai-order-bridge.js`、`scripts/audit_ai_ui_coverage.py` 与基线快照 JSON。
- **针对性缓解措施**：`window.__DESK_AI_UI_QUEUE` 预注册队列消除脚本加载序竞态；交易中前置守卫阻断跨页误关票据；Node 沙盒与 Python AST 门禁双保险守护资金红线。

---

## 6. 跨模型 / 异构评审结论

- 写前经 `triad_review.py plan-review`（`Codex + Claude` 并发只读源码核验，墙钟耗时 **`99.16s`**，基线 `origin/main` `f5f6abd6`），检出 **1 条 `P0`**（完整迁移 `applyUiAction` 会把 `open_order_*` 混入纯视图总线）、**9 条 `P1`**（交易中导航守卫、`ui_navigate`/`ui_control` 划界、复用服务端标的校验链、补齐 `gemini_live.py` 与全 6 通道统一开关、`18082` 全序列与幂等就绪状态机、副作用分级、`sanitize_ui_context` 不污染订单上下文与校准个股 7 页签）及 **5 条 `P2`**（存量控件 ID 快照锁死防绕过、动态渲染确认卡 Node 检验、禁 handler 调用 `.click()`、WebMCP 草案口径与 `test_ai_router` 同步），均已 100% 吸收并固化为本文架构条款与 CI 硬门禁。

---

## 7. 可证伪的验证门禁（Verification & Gates）

- [x] `test_ai_ui_control_registry.py` 全绿：16 项元数据完备、前后端 Node 1:1 双向对齐与零重注册、AST/Node 资金黑名单（零 `OrderHub`/`OrderModal`/`.click()`）与动态弹窗零 `data-ai-action`、交易中导航守卫、`action_instance_id` 去重、全 6 通道总开关与注入防线全绿。
- [x] `test_structural_unification.py` 与 `test_ai_router.py` 全绿：`PURE_UI_TOOL_NAMES` 与 `AUTO_LOCAL_ALLOWED_TOOLS=26` 同步、`ai-chat.js < 1930`、`ai_tools_core.py < 1120`、`scripts/audit_ai_ui_coverage.py --check` 新增未分类控件为 `∅`、`code_index.py sync --check` 零漂移。
- [x] 全量 `node --check`、全量 `pytest` 全绿，且经右栏沙盒浏览器 E2E 验真与 `triad_review.py dual` + `check-gate` 放行。

---

## 8. 重开条件（Reopen Triggers）

1. 若本地 4B/14B 模型在按页裁剪枚举（`6–10` 项）下的 `ui_control` 误调用率超过 **5%**，则进一步细拆域或下沉高频口令至 `ai_tier0.py`；
2. 若未来确需 AI 跨出合天操作外部第三方网站，须新开独立 ADR 评估外部受控代理，严禁复用本页内 `ui_control` 总线。

---

## 9. 关联文档与代码指针

- 承接 ADR：[ADR-0002](0002-physical-order-isolation-and-four-gate-safety.md) · [ADR-0005](0005-ai-tier0-fastpath-and-readonly-tools.md) · [ADR-0019](0019-desk-ui-kit-trades-time-analytics-and-bookkeeping.md) · [ADR-0022](0022-unified-order-preview-and-local-ai-toolset.md) · [ADR-0023](0023-ai-local-voice-wake-word.md) · [ADR-0024](0024-reports-history-bookkeeping-3to2-consolidation.md)
- 关键实现：`ai_ui_catalog.py`、`ai-ui-registry.js`、`ai-order-bridge.js`、`ai_actions.py`、`ai_tools_core.py`、`ai_router.py`、`ai_tier0.py`、`ai_prompt_catalog.py`、`mcp_readonly.py`、`local_llm.py`、`gemini_live.py`、`codex_ai.py`、`voice_local_intent.py`、`scripts/audit_ai_ui_coverage.py`
- 关联测试：`test_ai_ui_control_registry.py`、`test_structural_unification.py`、`test_ai_router.py`、`test_no_place_order.py`
