---
status: Accepted
date: 2026-12-04
decision-makers:
  - 峰哥
supersedes: []
superseded-by: []
tags:
  - safety
  - order-isolation
  - ai-guardrail
  - csrf
---

# ADR-0002：唯一报单入口物理隔离与 `prepare_order_preview` 四道安全门

> **一句结论**：将所有真实委托能力物理收口到唯一模块 `trading/submit.py`，并强制执行「环境变量锁 + 一次性确认与 `preview_id` 摘要锁 + Gateway Read-Only 硬件锁」三重门禁；AI 副驾与语音通道物理上永不拥有发单权，只能通过 `prepare_order_preview` 走 4 道安全门弹窗由操盘人手动确认提交。

> **2026-12-27 修订（[ADR-0038](0038-first-run-setup-wizard.md)，按用户决定）**：跟随账户的新安装去掉「环境变量锁」这一道，下单开关默认打开。剩下的关：账户核对、逐单确认凭证、风控检查、Gateway Read-Only、唯一出口 `submit.py`。环境变量写了 `false` 仍然强制关闭；老安装和写死账户模式的安装，三重锁不变。

> **2026-12-28 修订（[ADR-0041](0041-auto-trade-paper-execution.md)，用户同意）**：给自动交易多开一个出口，不逐单确认，只能往盈透模拟账户发。实盘和手动下单的规定不变

---

## 1. 背景与问题陈述（Context & Problem Statement）

本系统同时提供 Web 交易票据、策略草稿、期权区间选优以及自然语言/全双工语音 AI 副驾。随着 AI 可操控范围扩大（支持正股、单腿期权、条件单、括号单与区间方案下单），必须彻底杜绝以下三类高危风险：
1. **AI 幻觉或外部 Prompt Injection 越权下单**：例如市场新闻文本夹带恶意指令，诱导模型静默提交真实委托；
2. **TOCTOU（检查与提交之间被篡改）或重复点击/重放下单**：预览看到的参数与最终落库/报单参数不一致，或同一预览被重放多次；
3. **误撤改人工手工单**：在 TWS / IBKR App / 网页端亲自下的手动单被自动化接口或 AI 工具误撤或误改。

---

## 2. 决策驱动因素与硬约束（Decision Drivers）

- **零静默报单铁律**：除非交易开关打开（新安装默认打开，见 ADR-0038）并完成人工单次授权，系统在任何代码路径上均不得向券商发单。
- **不信任提示词约束（Deterministic > Prompt）**：安全边界不能靠模型“遵守系统提示词”保证，必须在架构、进程边界与静态测试层做到物理不可达。
- **人机责任清晰**：AI 只负责意图解析、行情测算与填单预览；最终资金责任必须停留在操盘人本人的显式确认动作。

---

## 3. 备选方案对比（Considered Options）

| 方案 | 核心思路 | 优点 | 缺点与风险 | 结论 |
|---|---|---|---|---|
| **方案 A：唯一 `submit.py` 物理隔离 + `SafeBroker` + `prepare_order_preview` 4 道安全门（入选）** | 底层 `placeOrder(`/`.transmit = True`/`reqGlobalCancel(` 仅存在于 `submit.py`；AI 仅生成服务端 SHA-256 锁定的 `preview_id` 弹出前端 1 秒冷静确认窗 | 确定性物理防线，不依赖 LLM 自律；pytest 静态 AST/正则扫描全仓守门；防 TOCTOU 与重放 | 下单交互需经过预览与 1 秒冷静弹窗，多一步人工点击 | **采纳** |
| **方案 B：仅靠 AI Prompt 规则与模型“请先向用户确认”** | AI 工具表直接暴露 `submit_order`，在 prompt 中约束先问用户 | 实现简单、对话轮次少 | 任何模型幻觉、参数填错或外部新闻注入都可能直接成交真实资金，红队已证伪 | 绝对禁止 |
| **方案 C：仅用 MCP 工具审批弹窗（Approve / Allow）** | 依赖客户端工具授权卡控制写工具 | 无须服务端改造成本 | 客户端批准后参数不可再验、易误点永久放行且脱离服务端时效与行情鲜度校验 | 否决 |

---

## 4. 最终决策与理由（Decision Outcome）

### 4.1 唯一报单口与三重报单安全锁
1. **代码物理隔离**：`placeOrder(`、`.transmit = True` 与 `reqGlobalCancel(` 在全仓库只允许出现在 `restart/engine/src/ibkr_engine/trading/submit.py`（`SafeBroker` 包装拦截所有非武装线程调用并抛出 `OrderSubmitForbidden`）。
2. **三重同时生效开关**：
   - **环境变量锁**：仅认 `IBKR_ENGINE_TRADING_ENABLED`（`1`/`true`/`yes`/`on`），`config/engine.yaml` 的 `trading.enabled` 加载器不读；没写时老安装为关，跟随账户的新安装为开；
   - **单次武装凭证锁**：经人工触发后由 `submit.py` 校验 `confirm_token` 并通过线程局部 `arm_submit(SubmitPermit)` 临时放行，结束即 `clear_submit()`；
   - **网关硬件开关**：IB Gateway / TWS `Read-Only API` 勾选时网关直接拒绝写请求（回 `error 321`）。
3. **手工单物理隔离**：引擎固定使用非零 `client_id=71` / `master_client_id=71`，对来自 TWS / App / 网页的手工挂单只读展示，前端与 AI 接口一律拒绝改价与撤单。

### 4.2 AI 发起委托的 `prepare_order_preview` 四道安全门
任何经文字副驾、实时语音或 `Range Pricer` 发起的下单意图，必须走完 4 道门：
1. **Gate 1 · 只预览与风控前置**：`prepare_order_preview`（及 `preview_range_order`）绝不触发 `placeOrder`；期权禁用 `MKT/MOC/STP/TRAIL`，遇到调整合约等多合约歧义强制回传候选 `con_id` 消歧；区间选权额外检查实盘 `REALTIME`、正股偏离（默认 `≤ 1%`）与同合约同方向在途重复单拦截。
2. **Gate 2 · 服务端摘要锁**：`OrderPreviewStore` 对规范化票据计算 SHA-256 摘要并签发一次性 `prv_*`（180 秒 TTL、上限 256 条）。AI 侧只拿到 `preview_id` 与结构化摘要，绝不拿到 `confirm_token`。
3. **Gate 3 · 前端 1 秒冷静防误触弹窗**：前端收到 `open_order_preview` 后弹出核对窗，高亮「由 AI 发起 — 请逐项核对后再确认」，**「确认提交」强制锁定 1 秒倒计时**，默认焦点落在「取消」，并异步跑 `whatIf` 保证金试算；取消或 `Esc` 即吊销预览。
4. **Gate 4 · 服务端最终消费与破坏性确认卡**：点击「确认提交」调用 `/api/order-ticket/commit`，强制校验同源 + `X-CSRF-Token` + `confirmed=true` + 消费唯一 `preview_id`（防重放）；高破坏动作（删除整份操作报告、清空自选）则下发 `confirm_card` 走 `/api/ai/confirm-proposal` 人工批准。

---

## 5. 影响、后果与风险缓解（Consequences）

- **正向收益**：即使 LLM 完全被诱导或输出错误参数，物理隔离层与四道门仍能确保“零静默报单、参数不可篡改、非实时行情与大幅偏离必拦截”。
- **引入的代价**：AI 下单必须依赖前端在线弹窗点击，无法实现无人值守全自动实盘成交（符合当前单人风控要求）。
- **风险缓解**：通过 `test_no_place_order.py` 全仓静态扫描与 `test_ai_copilot_actions.py` 端到端安全断言将防线固化在 CI `engine pytest` 中。

---

## 6. 可证伪的验证门禁（Verification & Gates）

- [ ] `pytest` 中 `test_no_place_order.py` 全绿：`placeOrder(` 与 `.transmit = True` 未在 `trading/submit.py`（及测试白名单假桩）之外任何位置出现。
- [ ] `pytest` 中 `test_ai_copilot_actions.py` 全绿：覆盖 `run_token` 轮次隔离吊销、`confirm_card` 防重放、`prepare_order_preview` 绝不调用真实下单与防篡改断言。
- [ ] 未提供有效 `X-CSRF-Token` 或伪造 `Origin`/`Referer` 请求 `/api/order-ticket/commit` 与 `/api/ai/confirm-proposal` 被拦截拒绝。

---

## 7. 重开条件（Reopen Triggers）

1. 若未来明确需要启用无人值守全自动策略成交（且先在 8788 模拟盘完成充分实盘化验证），须新开 ADR 重新论证自动化风控限额、熔断器与审计机制，**不得悄悄绕过现有门禁**。

---

## 8. 关联文档与代码指针

- 门禁演进历史：[门禁裁决_workflow_2026-09-11.md](../门禁裁决_workflow_2026-09-11.md)
- 操作手册安全章：[合天操作手册.md](../合天操作手册.md#二安全红线与双环境隔离-sop)
- 核心代码：`../../restart/engine/src/ibkr_engine/trading/submit.py`、`../../restart/engine/src/ibkr_engine/ib/safe_client.py`、`../../restart/engine/src/ibkr_engine/order_preview.py`、`../../restart/engine/src/ibkr_engine/ai_actions.py`
- 核心测试：`../../restart/engine/tests/test_no_place_order.py`、`../../restart/engine/tests/test_ai_copilot_actions.py`
