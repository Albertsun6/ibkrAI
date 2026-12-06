---
status: Superseded by ADR-0004
date: 2026-12-05
decision-makers:
  - 峰哥
supersedes: []
superseded-by:
  - docs/adr/0004-ai-copilot-gemini4-multimodal-dock.md
tags:
  - ai-copilot
  - auto-routing
  - mcp
  - voice
  - baseline
---

# ADR-0003：AI 操控副驾多引擎集成、17 项受控工具与 `Auto` 确定性路由基线

> **一句结论**：在面板右侧构建常驻可拖拽 AI 操控副驾，支持 `Auto` 智能路由及 4 档手动引擎（`Gemini 3 Flash`、`Gemini 3.5 Lite`、`Codex CLI`、`本地 llama.cpp`）与 3 种语音模式；所有引擎共享同一套 17 项受控工具契约（9 只读 + 8 受控操控），并通过确定性规则路由实现“简单只读/导航走本地最小白名单，交易/期权/分析/多意图锁云端”。

---

## 1. 背景与问题陈述（Context & Problem Statement）

合天交易看板汇聚了持仓、选股池、期权链、日内高低点测算（`Range Pricer`）、三栏账本与操作报告等大量界面模块。操作人员在盘中需要把“跨页面查数 → 测算合约 → 归集报告 / 填单预览”压缩为一句话交互，同时兼顾：
1. **简单指令的隐私与秒级成本**：如“打开持仓页”“看下 NVDA 现价”无需每次消耗云端 API 配额；
2. **复杂投研与交易预览的推理上限**：如期权区间测算、跨日配对改配、多步联动必须由高推理能力模型完成；
3. **本机订阅复用与全双工语音**：兼顾直连 Google AI Studio（含 Gemini Live 双向语音）与复用本机已登录 ChatGPT Codex CLI 订阅。

---

## 2. 决策驱动因素与硬约束（Decision Drivers）

- **工具权限隔离**：本地小模型（如 `Qwen3-8B`）仅可触及最小只读与切页工具集合，严禁在 `Auto` 下调用写操作、下单预览或高复杂期权分析。
- **多轮上下文防退化**：一旦多轮对话切入交易或复杂分析，后续“好的”“确认”等短句不能被误降级回本地空上下文。
- **本机闭环与回退可用性**：本地模型服务仅限回环地址（`127.0.0.1` / `localhost` / `::1`），且本地离线或首内容前出错必须自动无缝回退云端。
- **安全性继承**：所有受控操控工具必须遵守 `ADR-0002`（短期 `run_id + run_token` 绑定、新闻数据不可作为指令源、破坏性操作弹窗确认）。

---

## 3. 备选方案对比（Considered Options）

| 方案 | 核心思路 | 优点 | 缺点与风险 | 结论 |
|---|---|---|---|---|
| **方案 A：多引擎统一工具契约 + 确定性 `Auto` 规则路由（入选）** | 用 Python 确定性规则做分流（长度/白名单/云端关键词/多子句）+ 会话级 `pinned_cloud` + 本地 6 工具物理白名单；底层统一走 17 项受控工具网关 | 路由毫秒级零额外 LLM 成本；规则可单测覆盖、确定可控；支持本地离线自动回退云端 | 规则维护成本随指令丰富度上升；目前未接入前端上下文辅助消歧；会话历史仍各自孤立 | **采纳（基线）** |
| **方案 B：全量请求均走单一云端大模型** | 不引入本地模型与路由器，全部走 Gemini 或 Codex | 架构最简单、上下文天然统一 | 高频简单切页与查报价也产生云端延迟与配额消耗；无离线只读退路 | 否决 |
| **方案 C：引入独立小模型做意图分类器路由** | 先用一次模型分类再派发到目标模型 | 语义泛化强 | 每次请求增加额外推理开销与不确定性；本地离线时路由本身也会失效 | 暂不采用 |

---

## 4. 最终决策与理由（Decision Outcome）

当前已上线并作为后续优化起点的 AI 副驾基线架构由以下四部分组成：

1. **五档引擎选择器（前端 [ai-chat.js](../../restart/engine/src/ibkr_engine/web/static/ai-chat.js) + 后端 [routes_ai.py](../../restart/engine/src/ibkr_engine/web/routes_ai.py)）**：
   - `auto`（智能路由）、`gemini-3-flash-preview`（默认主力）、`gemini-3.5-flash-lite`（极速）、`codex`（通过 stdio JSON-RPC 调本机 Codex CLI）、`local-llm`（通过 OpenAI 兼容 HTTP 调回环 `127.0.0.1:18080/v1` 的 `llama-server`）。
2. **`Auto` 确定性路由规则（[ai_router.py](../../restart/engine/src/ibkr_engine/ai_router.py)）**：
   - **本地放行条件**（须全部满足）：`prompt` 去空长度 `≤ 60` 字 + `pinned_cloud=False` + 无中文硬云端词/英文交易词/期权描述正则/复合连动词/多子句（`< 2`）+ 命中简单只读/导航动词或名词 + 本地服务在线。
   - **本地物理白名单（6 项）**：`account_overview`、`open_orders`、`picks_and_watchlist`、`market_news`、`stock_decision_board`、`ui_navigate`。
   - **云端锁定与回退**：一旦路由至云端，返回 `pinned_cloud=true` 锁定本会话后续跟进短句不降级；若路由本地但在首条有效 SSE 内容/工具事件前报错，自动切换云端并锁云端继续流式输出。
3. **17 项受控工具与短期网关（[mcp_readonly.py](../../restart/engine/src/ibkr_engine/mcp_readonly.py) + [ai_actions.py](../../restart/engine/src/ibkr_engine/ai_actions.py)）**：
   - **9 只读工具**：`account_overview`、`picks_and_watchlist`、`stock_decision_board`、`option_chain_lookup`、`option_range_strategy`、`market_news`、`open_orders`、`pnl_and_pairings`、`ops_and_daily_reports`。
   - **8 受控动作工具**：`ui_navigate`、`manage_watchlist`、`manage_op_report`、`manage_lot_pairing`、`manage_draft`、`prepare_order_preview`、`manage_notices_and_sync`、`engine_control`。
   - 每轮对话通过 `AIActionBroker.start_run()` 签发短期 `run_id + run_token`（300 秒内有效、结束即吊销），`/api/ai/act` 仅接受本机回环调用。
4. **三种语音交互链路（[gemini_live.py](../../restart/engine/src/ibkr_engine/gemini_live.py) + [ai-chat.js](../../restart/engine/src/ibkr_engine/web/static/ai-chat.js)）**：
   - 本地精炼 TTS 播报（取前 2 句 `≤ 115` 字）；
   - 浏览器原生 Web Speech STT + 半双工防回声 TTS 连续对讲（含中文美股简称映射，如「英伟达」→ `NVDA`）；
   - `Gemini 3.8 Live` WebSocket（`/api/ai/live-ws`）16kHz 上行 / 24kHz 下行全双工双向音频流与 `NON_BLOCKING` 工具调用，支持随时打断。

---

## 5. 影响、后果与已知现状局限（Consequences & Known Limitations）

- **正向收益**：统一了跨引擎工具集与 UI 联动事件（`ui_action` / `confirm_card`），且在本地空闲与复杂云端能力之间建立了确定性的安全隔离墙。
- **当前已观测到的局限（作为后续优化讨论基线）**：
  1. **页面上下文未参与路由与精细引导**：`route_ai_provider()` 当前忽略了 `context` 参数（`del context`）；同时部分中文美股别名映射仅放在前端语音 STT，文本与语音入口能力不完全对齐。
  2. **会话状态与云端锁定机制较粗**：`pinned_cloud` 一旦置位整轮无法在话题切换时释放；`auto_threads` 按 `local`/`gemini`/`codex` 各自独立保存，切换引擎时上下文不连续；`_GEMINI_THREADS` 与 `_LOCAL_THREADS` 仅驻留进程内存，引擎重启即全部丢失。
  3. **前端与代码注释存在局部历史漂移**：[mcp_readonly.py](../../restart/engine/src/ibkr_engine/mcp_readonly.py) 内部分组注释仍写“7 读 + 7 操控”，[gemini_live.py](../../restart/engine/src/ibkr_engine/gemini_live.py) 与 [ai-chat.js](../../restart/engine/src/ibkr_engine/web/static/ai-chat.js) 部分欢迎提示与实时语音状态条仍显示“14 项系统操控 / 双引擎”，而实际工具数为 17 项、引擎为 5 档。
  4. **功能规格待展开**：[合天功能规格_WBS.md](../合天功能规格_WBS.md) 中「AI 副驾与语音」尚未按 L1–L4 五层模板展开。

---

## 6. 可证伪的验证门禁（Verification & Gates）

- [ ] `restart/engine/tests/test_ai_router.py` 全绿：验证 `AUTO_LOCAL_ALLOWED_TOOLS` 严格受限、全部确定性路由分支、首包前异常回退云端与 CSRF 防护。
- [ ] `restart/engine/tests/test_ai_copilot_actions.py` 全绿：验证 `TOOLS` 数量（17 项）、`run_token` 吊销、破坏性提案确认卡防重放。
- [ ] `node --check restart/engine/src/ibkr_engine/web/static/ai-chat.js` 零语法错误。

---

## 7. 重开条件（Reopen Triggers）

本基线已触发重开讨论（目标沉淀为 `ADR-0004`），满足以下任一诉求时正式推进演进：
1. 需要重新定位 AI 副驾的角色边界、人机协同方式或扩展/收敛受控工具集；
2. 需要优化 `Auto` 路由准确率、上下文持久化/跨引擎继承、前端交互流或语音链路体验。

---

## 8. 关联文档与代码指针

- 能力定位参考：[合天功能规格_WBS.md](../合天功能规格_WBS.md) · [合天操作手册.md](../合天操作手册.md#四ai-操控副驾与全双工语音-sop)
- 后端模块：`../../restart/engine/src/ibkr_engine/web/routes_ai.py`、`../../restart/engine/src/ibkr_engine/ai_router.py`、`../../restart/engine/src/ibkr_engine/ai_actions.py`、`../../restart/engine/src/ibkr_engine/mcp_readonly.py`、`../../restart/engine/src/ibkr_engine/gemini_live.py`、`../../restart/engine/src/ibkr_engine/codex_ai.py`、`../../restart/engine/src/ibkr_engine/local_llm.py`
- 前端模块：`../../restart/engine/src/ibkr_engine/web/static/ai-chat.js`、`../../restart/engine/src/ibkr_engine/web/templates/dashboard.html`
- 测试门禁：`../../restart/engine/tests/test_ai_router.py`、`../../restart/engine/tests/test_ai_copilot_actions.py`
