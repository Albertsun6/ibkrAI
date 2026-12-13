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
  - order-action-preview
  - safety
  - toctou
  - manual-order-isolation
---

# ADR-0007：AI 引擎既有挂单改撤预览（方案 A · 仅限引擎自建单）

> **一句结论**：在严格保持 [ADR-0001](0001-local-engine-and-ib-gateway-runtime.md)（`client_id=71` / `master_client_id=71`）与 [ADR-0002](0002-physical-order-isolation-and-four-gate-safety.md)（唯一报单口 `trading/submit.py`）不变的前提下，新增第 21 项受控工具 `prepare_order_action_preview` 与独立服务端 `OrderActionPreviewStore`（`apv_*`），仅对经正向归属证明的合天引擎自建挂单（含合天面板手填单与 AI 预览单）提供单笔改价（仅限 `LMT` / `STP LMT`）或整组撤单预览与防 TOCTOU 二次确认，物理隔离 TWS / IBKR App / 网页外部手工单，且绝不自动提交。

---

## 1. 背景与问题陈述（Context & Problem Statement）

[ADR-0002](0002-physical-order-isolation-and-four-gate-safety.md) 至 [ADR-0006](0006-gemini-live-audioworklet-pipeline.md) 已打通 AI 副驾「下单预览（`prepare_order_preview`）+ 前端 1 秒冷静确认窗（`OrderModal`）+ 挂单轨迹追溯（`order_history_trace`）」，但 AI 对**已报往 IB Gateway 的活动挂单**仍缺少受控改价与撤单预览通道：
1. **业务诉求**：操盘人在盘中通过文字或实时语音要求“把 NVDA 买单限价改到 149”或“把刚下的 AAPL 挂单撤了”时，需要由 AI 自动定位目标挂单、校验合规与穿盘口风险后在面板弹出只读核对窗，由本人点击确认完成。
2. **既有代码潜在风险**：经跨模型只读审校确认，当前挂单确认与执行链路存在多处直接扩权风险——`is_manual_order()` 未检查 `ib_order_id == 0`、`match_open_order()` 存在模糊匹配且按时间取最早一笔、`_manual_order_reject()` 读挂单异常时 fail-open、`confirm_cancel` / `confirm_amend` 缺少跨入口并发互斥锁、`cancel_confirmed_order` 令牌未绑定目标撤单订单集且部分失败状态不清、`amend_confirmed_order` 在子腿缺失时可能回退父单参数或以本地草稿字段覆盖 TWS 侧修改、且直接将 `"ai_preview"` 并入 `_TICKET_SOURCES` 会无声拆除 AI 侧 9 条订单类型门。
3. **外部手工单网关硬约束**：在非零 `client_id=71` 会话下，来自 TWS / IBKR App / 网页的外部手工挂单呈现 `order_id == 0`；IBKR 协议禁止非零 `client_id` 单笔修改或撤销 `clientId=0` 外部单，若强行改为 `client_id=0` 并调用 `reqOpenOrders()` 绑定，将与 `8787` 只读监控台及 `Read-Only API` 安全策略冲突并可能引起部分交易所队列顺位重排。

---

## 2. 决策驱动因素与硬约束（Decision Drivers）

- **方案 A 边界（项目所有者拍板）**：AI 改撤预览仅涵盖合天内部发起的引擎自建挂单（包括合天面板手填单与 AI 预览确认单），物理隔离 TWS / IBKR App / 网页外部手工单，维持 `client_id=71` 零网关绑定副作用（外部单仅维持由操盘人在面板手动触发「一键全撤 · 全账户」时统一清撤）。
- **物理无自动执行权（Deterministic > Prompt）**：`prepare_order_action_preview` 只签发 60 秒一次性服务端预览（`apv_*`），**绝不在预览阶段签发 `confirm_token`**，也绝不绕过 `trading/submit.py`；禁止将 `"ai_preview"` 静默并入 `_TICKET_SOURCES`（维持 `ai_preview` 受 9 条规则单型约束），`ticket_confirmation_error` 对 `"ai_preview"` 同步强制本人确认校验。
- **防 TOCTOU 与防并发覆盖**：预览与提交必须强制读到一致的活动挂单快照、全入口共享 `draft_id` 级并发互斥锁、并确保真实出站参数与预览冻结快照逐字段一致，防止半成交错配、子腿错位或覆盖 TWS 侧更改。
- **信任域边界声明**：旧 `/assistant/v1` 口头确认链路绕过面板 CSRF 与一次性 `confirm_token`（依赖调用方填写 `"可以"`），**明确不属于本 ADR 定义的 AI 副驾信任域**；`prepare_order_action_preview` 及其提交路由绝不接入 `/assistant/v1`。

---

## 3. 备选方案对比（Considered Options）

| 方案 | 核心思路 | 优点 | 缺点与风险 | 结论 |
|---|---|---|---|---|
| **方案 A：仅限引擎自建单 + 独立 `OrderActionPreviewStore` + 防 TOCTOU 闭环（入选）** | 维持 `client_id=71` 不变；要求正向证明引擎单归属（`client_id == 71` 且 `ib_order_id > 0` + 精确草稿/腿匹配），统一走 `apv_*` 60s 预览与 1s 冷静不可编辑核对窗，提交前重查实时挂单与盘口 | 零网关副作用、不触 `reqOpenOrders`、不影响 `8787` 只读安全锁、完整消除并发/TOCTOU/子腿错改隐患 | 无法由 AI 单笔改撤手机 App / TWS 外部手工单（需到 IBKR 原端或面板全撤） | **采纳** |
| **方案 B：交易态切 `client_id=0` 并启用 `reqOpenOrders` 全量接管外部手工单** | 交易开关开启时切 `client_id=0` 绑定外部单并逆向补建本地草稿 | 可单笔改撤手机 App / TWS 外部单 | 需同步推翻 ADR-0001/0002、有 `client_id=0` 独占冲突、`Read-Only` 弹 321 风险与交易所队列重排代价 | 暂不采用（见第 8 节重开条件） |
| **方案 C：直接把 `cancel_order` / `amend_order` 暴露给模型或并入 `_TICKET_SOURCES`** | 允许 LLM 直接传 `confirm_token` 或放开 AI 单型门并跳过二次弹窗 | 调用步数更少 | 违反物理无发单权铁律、Prompt Injection 可静默改撤成交并绕过人工风控 | 绝对禁止 |

---

## 4. 最终决策与理由（Decision Outcome）

### 4.1 共享风控与正向归属校验层（`trading/order_checks.py`）
将原本耦合在 `trading/submit.py` 中的纯规则与计划计算函数抽离至无发单权的共享模块 `trading/order_checks.py`，由预览端与提交端同源调用（杜绝双份口径漂移且满足 `test_no_place_order.py` 静态隔离）：
1. **正向引擎单归属证明（`prove_engine_order_draft`）**：
   - 必须同时满足 `client_id == cfg.ib_client_id`、`ib_order_id > 0`，且通过 `order_ref`、精确单号/括号字段在 `drafts` 中唯一确定 1 张草稿（严禁走 `match_open_order` 模糊合约/数量匹配）；校验无 `bracket_partial_sent` / `oca_partial_sent` / `reconcile_required`。
   - 任何模糊词（如 `latest`、`最新`、`刚才那单`）或无法唯一定位的同标的多笔活动挂单、多腿未指明腿/单号，一律拒绝或返回只读候选列表，绝不自动猜测。
   - 明确命中外部手工单（`client_id != engine_client_id`、`ib_order_id == 0` 或仅匹配手工单）时返回 `manual_order_forbidden`。
2. **Fail-Closed 挂单读检（`book_orders_strict`）**：
   - 未连接 IB Gateway、读取抛出异常、或内部 `_orders_snapshot is not None`（`reqAllOpenOrders` 正在同步中）一律拒绝预览和提交，绝不按陈旧缓存缩小撤单范围或放行未知状态。
   - **唯一识别键**：以 `perm_id` 为主、无 `perm_id` 时使用 `(client_id, ib_order_id)` 复合键，防止不同 `client_id` 撞号。
3. **跨入口并发互斥与 `pending_action` 挂起态**：
   - 全站所有撤单/改单入口（面板按钮、表单接口与 AI 改撤提交）统一争抢 `try_acquire_draft_action(draft_id)` 互斥锁，抢锁失败返回 `409`；AI 改撤发出报文后标记该草稿进入 `pending_action`（参照 FIX `Pending Cancel/Replace`），直至 `open_orders()` 出现对应订单消失或状态/价量变化前禁止重复预览与重复提交。
4. **出站报文条款一致性与统一价格量化**：
   - 预览与提交统一通过 `quantize_order_price`（缺 `penny_pilot` 时保守按 `0.05` 取整，不盲按 `0.01`），仅对 `LMT` 与 `STP LMT` 开放 AI 改价（`MKT`/`MIT`/`STP`/`MOC`/`LOC`/`TRAIL` 一律禁止改价，仅可撤单）；`LMT` 拒绝传 `stop_price`。
   - `verify_amend_outbound_parity` 核对将要重建的 `OutboundOrder` 非价格条款（合约、方向、总数量、单型、TIF、OCA）是否与挂单一致，防止静默覆盖在 TWS 侧的改动或部分成交错配；若多腿改价时目标子腿本地定义缺失，直接拒绝而非回退父单参数。

### 4.2 独立改撤预览状态机（`order_action_preview.py`）与三道提交门禁
1. **`OrderActionPreviewStore`（`apv_*`）**：
   - TTL 固定 `60s`、上限 `256` 条，容量淘汰仅在插入时触发并优先清理终态与过期项（绝不淘汰 `committing` 记录）；`ai_initiated=True` 强制要求非空 `ai_run_id`，且与 `OrderPreviewStore` 共用 `ai_run_id` 占位互斥（同一轮对话最多 1 个活跃未消费预览）。
   - **秘密隔离**：返给 LLM 与工具审计的结果仅暴露脱敏短码 `preview_ref`（如 `apv_ab…yz12`），完整 `preview_id` 仅通过服务端 `ui_action` 推送给前端弹窗，防止同一宿主机受限文本环境凭工具返回自行拼接提交。
   - **穿盘口与偏离双检**：改价同时检测限价穿盘口（`BUY new_limit >= Ask` / `SELL new_limit <= Bid`）与止损触发价穿盘口（`BUY new_stop <= Ask` / `SELL new_stop >= Bid`），非实时/无盘口时明确标注「无法判断」而非「未穿盘口」；在预览端即提前执行 `vwra_block_reason` 与 `deviation_reason` 校验。
   - **撤单整组契约**：明确呈现按 `bracket_cancel_plan` 冻结的全部受影响 `affected_order_ids` 及各腿角色/限价；主单已成交撤保护腿时按钮标题显示「撤销止盈和止损」与对应单号。
2. **新增 3 个强门禁路由（`web/routes_orders.py`）**：
   - `GET /api/order-ticket/action-preview/{preview_id}`、`POST .../dismiss`、`POST .../commit`。
   - 两个 POST 路由强制走**无条件 `X-CSRF-Token` + 同源校验**（不再放行缺浏览器头与缺 Token 的请求）；`commit` 严格要求 `confirmed is True`（仅认 JSON 布尔值 `True`）且服务端停留 `>= 1.0s`。
   - **Commit 六步顺序**：(1) 鉴权/CSRF/布尔确认 → (2) 不消费预览的廉价只读预检（归属/TTL/1s 停留/连接/开关/`readonly.confirmed`/无 `pending_action`）→ (3) 抢 `draft_id` 并发锁 → (4) 原子 `pending -> committing` 认领 `apv_*` → (5) fail-closed 重查实盘挂单与盘口做 TOCTOU 与新穿盘口二次拦截 → (6) 内部签发一次性 `confirm_token`（含撤单目标订单集 `target_ids` 或改价 `order_id`）调用 `engine.confirm_cancel` / `engine.confirm_amend` 进入 `trading/submit.py`，并将终态结果幂等写回 `apv_*` 记录。

### 4.3 第 21 项受控工具与前端防掉包交互
- `mcp_readonly.py` 新增第 21 项工具 `prepare_order_action_preview`（入 `ACTION_TOOL_NAMES`，`readOnlyHint: False`）；严禁加入 `CORE_DIRECT_READONLY_TOOLS`、`TIER0_ALLOWED_TOOLS`、`AUTO_LOCAL_ALLOWED_TOOLS`，确保 Tier-0 与本地受限模型均物理无权触达。
- `order-modal.js` 新增独立 `openActionPreview`：不调用 `/api/order-ticket/whatif`、完全只读不可编辑的差异对照表、AI 高亮标、1 秒强制冷静期、默认焦点落在「取消」、弹窗已打开期间拒绝新 AI 弹窗静默覆盖当前待确认窗口、提交发出后若超时明确提示「结果未知，请核对订单工作台」且不恢复重复提交按钮；自由文本 `note` 独立转义截断标「AI 说明」。

---

## 5. 影响、后果与风险缓解（Consequences）

- **正向收益**：彻底补齐 AI 副驾对合天挂单「查—改—撤」的最后一块闭环，同时借共享模块 `order_checks.py` 修补了旧有改撤并发、子腿回退、MIT 禁改不一致与部分撤单状态模糊等结构性隐患。
- **引入的新代价与限制**：外部 TWS / IBKR App 手工单仍维持不可由 AI 单笔改撤；同一草稿改撤串行、同一 AI 轮次单弹窗互斥，需要前端弹窗开启时先处理完当前预览。
- **针对性缓解措施**：`manual_order_forbidden` 返回清晰的引导提示告知操盘人前往 IBKR 原端或面板「一键全撤」；`test_ai_order_action_preview.py` 锁定所有静态隔离、TOCTOU、并发锁、CSRF、出站完整报文核对与 Node VM 前端行为。

---

## 6. 跨模型 / 异构评审结论（Claude + Codex 只读并发评审，2026-12-06）

- **Claude P0/P1/P2 全部吸收**：
  - **P0-1**：放弃将 `"ai_preview"` 并入 `trading/submit.py::_TICKET_SOURCES`（防止无声放开 AI 正股 MKT/TRAIL/MOC 等类型门），仅收紧 `order_ticket.py::ticket_confirmation_error`；
  - **P0-2**：全改撤入口统一增加 `draft_id` 级非阻塞并发锁（409 拒）与 `pending_action` 挂起态防重发；
  - **P1/P2**：明确撤单整组语义并下沉 `trading/order_checks.py`、读写分离 fail-closed、`perm_id`+复合主键防 `orderId` 撞号、仅对 `LMT`/`STP LMT` 开放改价（含 `MIT`）、预览前置偏离检查、止损穿盘口检测与非实时不可判断提示、6 步 commit 顺序与幂等返回、无条件 CSRF + 1s 停留 + 隐去模型侧完整 `apv_*`、弹窗已开启禁被静默顶掉、跨 Store 互斥要求非空 `ai_run_id`、明确 `/assistant/v1` 不在信任域并完善审计日志。
- **Codex P0/P1/P2 全部吸收**：
  - **P0-1~4**：正向证明引擎单归属（禁模糊匹配）与区分命名空间、快照同步期间拒绝防陈旧缓存、逐腿冻结撤单目标并在 `submit.py` 强校验计划、禁子腿缺失回退父单与 `verify_amend_outbound_parity` 核对出站完整报文防覆盖 TWS 修改；
  - **P1-1~6**：严验 `confirmed is True` 布尔值、精细区分 `partial_rejected` 部分撤单失败与 `readonly` 未确认语义、统一 `quantize_order_price`（缺 `penny_pilot` 保守处理）消除与 `order_ticket` 的 `1.00 vs 1.02` 偏差、提交前重验新穿盘口风险、AI 工具执行边界与 `ai_initiated` 仅信服务端记录；
  - **P2**：容量淘汰仅在插入期执行且保 `committing`、Node VM 覆盖双击/Esc/遮罩/并发与防覆盖断言、同步更新 4 处工具总数 `21` 与手动 CSRF 路由断言。

---

## 7. 可证伪的验证门禁（Verification & Gates）

- [x] `test_ai_order_action_preview.py` 全绿：覆盖 AST 零导入 `submit.py` 静态隔离、外部手工单与 `ib_order_id=0` 硬拦截、模糊词/多笔/多腿严格消歧、`LMT`/`OPT`/`STP LMT` 量化取整与出站完整报文一致性、括号主单成交后仅撤子腿、独立 OCA 改撤、穿盘口与提交前新穿盘口拦截、TOCTOU 漂移/并发锁/幂等重试/`pending_action`、无条件 CSRF + 严格布尔 + 1s 停留 + `ai_preview` 单型门保持、以及 Node VM `OrderModal.openActionPreview` 交互。
- [x] `test_no_place_order.py`、`test_structural_unification.py`、`test_ai_copilot_actions.py`、`test_ai_tier0_and_tools.py`、`test_ai_gemini4_multimodal.py`、`test_ai_live_audio_pipeline.py`、`test_issue76_manual_orders.py`、`test_bracket_legs.py`、`test_confirmed_submit.py` 与全量 `pytest` 零失败。
- [x] 全站 `node --check` 零报错；行数与 CSS 门禁全过（`runtime.py < 2100`、`web/app.py < 480`、`desk.js < 3100`、`order-ticket.js < 1200`、`desk.css` 无 `11px`/`12px` 且 `10px` 精确 1 处）。
- [x] 隔离沙箱真实 Chromium 浏览器 E2E 验收通过：通过 AI 命令行/工具链路触发 `prepare_order_action_preview` 后界面弹出只读差异核对窗（1s 倒计时 + 默认焦点在取消 + 零 `/whatif` 调用 + 零 Console 错误 + 零非预期 HTTP >= 400 + 提交与取消闭环），截图留证。

---

## 8. 重开条件（Reopen Triggers）

1. 若操盘人明确要求让 AI 单笔改撤在 **IBKR 手机 App / TWS / 网页端下的外部手工单**（即启动方案 B），须新开 ADR 重新评估交易态 `client_id=0` + `reqOpenOrders` 绑定、只读监控台隔离、逆向补建草稿与交易所队列重排影响。
2. 若未来需要开放 AI 修改挂单数量（`qty`）或放开市价/追踪止损单（`MKT`/`TRAIL`）改单，须新开或修订 ADR 单独设计风险增量核验门。

---

## 9. 关联文档与代码指针

- 关联 ADR：[ADR-0001](0001-local-engine-and-ib-gateway-runtime.md) · [ADR-0002](0002-physical-order-isolation-and-four-gate-safety.md) · [ADR-0004](0004-ai-copilot-gemini4-multimodal-dock.md) · [ADR-0005](0005-ai-tier0-fastpath-and-readonly-tools.md)
- 功能规格：[合天功能规格_WBS.md](../合天功能规格_WBS.md)
- 关键实现文件：`../../restart/engine/src/ibkr_engine/trading/order_checks.py`、`../../restart/engine/src/ibkr_engine/order_action_preview.py`、`../../restart/engine/src/ibkr_engine/trading/submit.py`、`../../restart/engine/src/ibkr_engine/trading/confirm_token.py`、`../../restart/engine/src/ibkr_engine/order_ticket.py`、`../../restart/engine/src/ibkr_engine/runtime.py`、`../../restart/engine/src/ibkr_engine/mcp_readonly.py`、`../../restart/engine/src/ibkr_engine/ai_actions.py`、`../../restart/engine/src/ibkr_engine/ai_tools_core.py`、`../../restart/engine/src/ibkr_engine/web/routes_orders.py`、`../../restart/engine/src/ibkr_engine/web/static/order-modal.js`、`../../restart/engine/src/ibkr_engine/web/static/order-hub.js`、`../../restart/engine/src/ibkr_engine/web/static/ai-chat.js`
- 核心测试文件：`../../restart/engine/tests/test_ai_order_action_preview.py`、`../../restart/engine/tests/test_no_place_order.py`、`../../restart/engine/tests/test_structural_unification.py`、`../../restart/engine/tests/test_issue76_manual_orders.py`、`../../restart/engine/tests/test_bracket_legs.py`
