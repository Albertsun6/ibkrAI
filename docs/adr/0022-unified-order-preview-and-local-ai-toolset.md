---
status: Accepted
date: 2026-12-12
decision-makers:
  - 峰哥
supersedes:
  - ADR-0005 (仅局部演进替代 Auto 本地白名单 6 项只读工具限制)
  - ADR-0007 (仅局部演进替代 prepare_order_action_preview 禁止进入 AUTO_LOCAL_ALLOWED_TOOLS 的限制，改为确认弹窗 + 冻结确认卡强门禁)
superseded-by: []
tags:
  - ai-copilot
  - local-llm
  - voice-order
  - order-ticket
  - security
---

# ADR-0022：下单预检与确认页面单源合一、全栈本机受控工具（26 项）与防幻觉动态裁剪路由架构

> **一句结论**：在严守 `trading/submit.py` 唯一报单口物理隔离与「本地一切写操作强制走 `OrderModal` 核对弹窗或冻结快照 `confirm_card`」的前提下，将手动/内嵌语音/全局语音/AI 下单预检与前端票据核对体验彻底合一，并把日常 25 项受控工具按业务域动态裁剪（单轮 `≤ 9` 个 Schema）放开给本地模型（`18080` / `18082` / `Auto`），大幅减少上云并杜绝小模型多工具幻觉。

---

## 1. 背景与问题陈述（Context & Problem Statement）

1. **下单预检与确认入口重复且行为分裂**：`ai_actions.py:build_ai_order_preview`、`manage_draft(create)`、`engine_order_ticket.py:order_ticket_preview` 与 `parse_voice_order_ticket` 各自重复实现标的校验、期权合约解析、`price_mode` 盘口取价与保护腿字段归一化；同时 `parse_voice_order_ticket` 以 `source="voice_ticket", ai_initiated=False` 签发预览导致五类无保护单禁令未对齐，前端 AI/语音触发 `open_order_preview` 时仅弹出 `OrderModal` 而未同步底层 `OrderHub` 统一下单票据。
2. **本地模型能力缺口与被迫上云**：`ADR-0014`–`ADR-0021` 新增的挂单级交易历史（`#trades`）、美东最佳时间分析（`#returns?tab=best_time`）、独立多人记账（`#bookkeeping`）、双人分账子账本、行情线配额与 API 健康诊断尚未暴露为 AI 工具；且旧 `AUTO_LOCAL_ALLOWED_TOOLS` 仅放行 6 项只读/导航工具，导致日常期权链、区间选权、高波排行、自选管理、盈亏复盘与下单/改撤预览全部被迫上云。
3. **小模型多工具幻觉风险**：若将 26 项完整工具 Schema 一次性注入本地 4B/14B 模型上下文，会显著拉低工具调用准确率并诱发槽位错配（如数量与限价对调）。

---

## 2. 决策驱动因素与硬约束（Decision Drivers）

- **资金与安全红线**：`placeOrder(`、`.transmit = True`、`reqGlobalCancel(` 物理唯一限制在 `trading/submit.py`；受限来源（`ai_preview` / `voice` / `voice_ticket`）全程硬禁五类无保护单（`MKT`/`MOC`/`LOC`/`STP`/`TRAIL`）与 `flatten`；本地模型（`18080` / `18082` / `Auto->local`）所有非 `ui_navigate` 写操作 100% 强制走 `OrderModal` 或冻结参数 `confirm_card`，零静默写盘。
- **物理隔离估算红线**：AI 成本与购买力估算工具 `order_budget_estimate` 必须纯内存只读计算，严禁调用 `trading.submit.preview_what_if_detail` 或 `placeOrder(whatIf=True)`，真实券商 What-If 仅在用户眼前的 `OrderModal` 触发。
- **防幻觉与低延迟**：展示层「指令库」（`ai_prompt_catalog.py`）与模型推理层物理分离；`ai_router.py` 按业务域动态裁剪单轮工具 Schema `≤ 9` 个；`18082` 保持受限严格 JSON Schema 并新增数量/价格单位邻接防错位溯源。
- **可维护性与棘轮红线**：严守 `desk.js < 1500`、`order-ticket.js < 1080`、`ai-chat.js < 1930`、`ai_actions.py < 1140`、`ai_tools_core.py < 1120`、`engine_order_ticket.py < 1790`。

---

## 3. 备选方案对比（Considered Options）

| 方案 | 核心思路 | 优点 | 缺点与风险 | 结论 |
|---|---|---|---|---|
| **方案 A（入选）** | 抽离 `order_ticket_unifier.py` 单源预检 + `ai_local_tools.py` 补齐 26 项工具 + `AIActionBroker` 网关级冻结 `confirm_card` + `ai_router` 按域动态裁剪（`≤ 9` Schema）+ `OrderHub` 先检弹窗空闲再同步底层票据 | 彻底消除重复预检、零静默写盘、零接触 `submit.py`、小模型工具集精简防幻觉、不触发棘轮红线 | 需升级 `ADR-0005/0007` 对应路由单测为更强不变性断言 | **采纳** |
| **方案 B（否决）** | 全量 26 个工具一次性开放给 `18080` 且保持直接写盘 | 改动量最小 | 4B/14B 小模型多工具幻觉率高，且外部新闻 Prompt Injection 可静默篡改自选/记账 | 否决 |
| **方案 C（否决）** | 维持旧 `Auto` 6 工具只读白名单，仅合并下单预检代码 | 零路由策略变更 | 无法解决日常查数/自选/期权试算/下单预览高频上云痛点 | 否决 |

---

## 4. 最终决策与理由（Decision Outcome）

1. **单源下单预检与来源保真（`order_ticket_unifier.py`）**：统一接管手动、票据内嵌语音、全局语音与 AI 下单预检；单次预览内期权仅解析一次合约，`order_ticket_commit` 100% 保留独立重算与 `con_id`/可平仓量实时复核；`RESTRICTED_NON_MANUAL_SOURCES` 贯穿预检、回票据微调与提交全链路。
2. **21 → 26 项全栈受控工具（`ai_local_tools.py` + `mcp_readonly.py`）**：新增 `trades_and_time_analytics`、`bookkeeping_and_subbook`、`order_budget_estimate`（纯内存零接触 `submit.py`）、`system_health_and_pacing` 与 `manage_bookkeeping`（全引擎强制 `confirm_card` + `actor`/`ip` 审计）。
3. **网关级本地确认门禁**：`AIActionBroker.start_run(..., require_confirm_for_writes=True)` 对本地 `18080` / `Auto->local` / `18082` 全量开启，所有非导航状态写入冻结参数快照（含 `clear_watchlist` 冻结 `frozen_symbols`）转为一次性 `confirm_card`，`/api/ai/confirm-proposal` 经白名单执行器表校验 CSRF 与状态后落盘并记审计日志。
4. **局部演进替代 `ADR-0005` / `ADR-0007` 本地白名单条款**：`AUTO_LOCAL_ALLOWED_TOOLS` 扩展为日常 25 项工具（低频高敏 `engine_control` 继续排除出 `Auto` 与 `18082`），并通过 `select_local_tools_for_prompt` 按 5 大业务域动态裁剪单轮 `4–9` 个 Schema；多模态、`>160` 字、多动作复合写指令及主观深度分析词继续强制走云端并锁 `pinned_cloud=True`。
5. **前端统一票据/确认窗与 1:1 可说指令库**：`OrderHub.openPreviewFromServer` 先验证 `OrderModal` 可接收后，静默挂载底层统一票据（`skipEsc: true`，单 `preview_id`）并弹出顶层 `OrderModal` v7 核对确认窗；`ai_prompt_catalog.py` 与 `ai-prompts.js` 提供 1:1 双向门禁与「🎙 本机可说」筛选。

---

## 5. 影响、后果与风险缓解（Consequences）

- **正向收益**：日常查数、切页、自选、记账、期权测算与下单/改撤预览在本地完成，大幅降低云端调用成本与延迟；所有下单入口呈现完全一致的票据与确认窗；本地零静默写盘免疫外部新闻注入。
- **引入的新复杂度**：新增 `order_ticket_unifier.py` 与 `ai_local_tools.py` 两个模块，`confirm_proposal` 扩展为白名单执行器表。
- **针对性缓解措施**：全量单元测试覆盖新闻注入零写盘探针、数量/价格单位对调拦截、单 `preview_id` 生命周期与 `test_no_place_order.py` AST 隔离断言。

---

## 6. 跨模型 / 异构评审结论

- 写前经 `triad_review.py plan-review`（Codex + Claude 并发双审，103.5s）检出 4 项 P0 风险（语音来源丢失、`ADR-0007` 白名单冲突、网关未冻结确认卡、`whatif` 触达 `submit.py`）与 8 项 P1 边界，均已在本文第 2/4 节与 Spec 定稿中 100% 吸收闭环。

---

## 7. 可证伪的验证门禁（Verification & Gates）

- [ ] `test_no_place_order.py` 与 `test_ai_order_action_preview.py` AST 隔离全绿（`order_budget_estimate` 与全部 AI 模块零导入 `trading.submit`）。
- [ ] `test_ai_router.py` 验证单轮按域裁剪 `<= 9` 个 Schema、主观分析词强制走云端、本地写操作在新闻注入探针下零静默变更。
- [ ] `test_local_voice_order_e2e.py` 验证受限来源五类禁单、`18082` 单位防对调校验、以及 `OrderHub` + `OrderModal` 单 `preview_id` 联动。
- [ ] `test_structural_unification.py` 验证 26 项工具与 `ai_prompt_catalog.py` 双向 1:1 门禁、全部单向棘轮行数与 `code_index.py sync --check` 全绿。

---

## 8. 重开条件（Reopen Triggers）

1. 若实盘监测到本地 4B/14B 模型在 `<= 9` 工具 Schema 下的误调用率超过 5%，则收窄对应域工具集合或拆分更细子域；
2. 若未来引入多腿期权组合单（BAG），须新开 ADR 扩展 `order_ticket_unifier.py` 与 `OrderModal`。

---

## 9. 关联文档与代码指针

- 关联规格：[合天功能规格_WBS.md](../合天功能规格_WBS.md)
- 关键实现：`order_ticket_unifier.py`、`ai_local_tools.py`、`engine_order_ticket.py`、`ai_actions.py`、`ai_tools_core.py`、`mcp_readonly.py`、`ai_router.py`、`local_llm.py`、`voice_local_intent.py`、`ai_tier0.py`、`ai_prompt_catalog.py`、`web/static/order-hub.js`、`web/static/ai-prompts.js`
- 关联测试：`test_ai_router.py`、`test_ai_copilot_actions.py`、`test_local_voice_order_e2e.py`、`test_ai_order_action_preview.py`、`test_structural_unification.py`、`test_unify_local_ai_orders.py`
