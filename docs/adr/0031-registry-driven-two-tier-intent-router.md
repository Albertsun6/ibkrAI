# ADR-0031：注册表驱动两级极速意图路由（Tier-0.5 + Tier-1 灰区极轻路由）

- **状态**：`Accepted`
- **日期**：2026-12-19
- **决策者**：项目负责人（AI 辅助架构设计）
- **关联文档**：[ADR-0002](0002-physical-order-isolation-and-four-gate-safety.md) · [ADR-0022](0022-unified-order-preview-and-local-ai-toolset.md) · [ADR-0025](0025-declarative-ui-control-registry-and-drift-gates.md) · [ADR-0029](0029-cloud-native-direct-audio-voice-and-sidecar-retirement.md) · [ADR-0030](0030-streaming-voice-order-fastlane-and-single-round-escalation.md)

---

## 1. 背景与问题（Context）

[ADR-0029](0029-cloud-native-direct-audio-voice-and-sidecar-retirement.md) 退役 `18082` 本地 `4B` 侧车释放了 ~4.35GB 本机内存后，系统的本地指令识别仅剩 `ai_tier0.py` 与 `ai_ui_catalog.py` 中约 21 条 `^...$` 严格整句正则。用户只要说得稍微口语化或带填充词（如「嗯帮我把界面换成护眼的暖色」「把持仓按盈亏排个序」「把苹果目前这笔挂单撤了」），指令就会绕过本地快车道直落远端重型 `Gemini 4 Hydrogen`（携带 27 工具 Schema + 历史，延迟 `2–3s`），或因 `partial` 非空被卡死拒单。

---

## 2. 决策驱动因素与硬约束（Decision Drivers）

- **零新增常驻进程与零重型 ML 依赖**：不重启 `18082`，不引入 PyTorch / ONNX / SentenceTransformers 等重型依赖。
- **物理安全与零幻觉底线（吸纳 Codex 写前审全部 P0/P1）**：
  1. `voice_intent_router.py` 物理禁导 `ibkr_engine.trading.*`，绝不触碰报单入口；
  2. 原话交易线索与 `safety.py` 安全门在原始未去噪文本上绝对优先，安全拒绝为不可降级终态，禁止去噪绕过或命中 UI 召回；
  3. 改撤单 `_trace_slots_or_error` 任意 `trace_err` 无条件拦截（移除旧 `and not slots.get("ib_order_id")` 漏洞）；无单号口语改撤复用 `order_action_preview` 正向归属证明与 `ambiguous` 拒猜，多笔引擎单进入冻结候选集选单追问；
  4. 统一云端授权门禁 `is_cloud_route_authorized`（正确解包 `is_cloud_voice_stream_allowed` tuple），`read_only`、纯本地、授权撤销或安全拒绝一律零外发；
  5. `export` / `tts_network` 副作用动作禁纯模糊直通；Fast Router 冻结 Top-5 候选集合并在服务端强校验返回值未越权，只读工具参数按 `mcp_readonly.TOOLS` `inputSchema` 白名单过滤。

---

## 3. 最终决策与实现契约（Decision Outcome）

1. **新增 `ibkr_engine/voice_intent_router.py`**：
   - **口语去噪（`clean_colloquial_utterance`）**：仅剥离填充词/礼貌前缀/停顿逗号，严格保留否定、疑问、选择与市价词。
   - **Tier-0.5 纯本地注册表召回（`recall_registered_intents` / `match_registered_intent_local`）**：直读 `UI_CONTROL_CATALOG`、`AI_PROMPT_CATALOG` 与 `mcp_readonly.TOOLS` 单一真源，构建内存 2-gram + 关键词 + 页面亲和加权索引；高置信闭合纯视图/指代页签切换纯本地执行，文字入口 `/api/ai/stream` 共用 `match_text_tier0_5_ui_control` 并写 `tier0_5_registry` 审计。
   - **口语无单号改撤（`extract_symbol_order_action`）**：交由现有 `engine.order_action_preview` 归属证明；多笔引擎单进 `order_action_select` 追问草稿（冻结 `candidate_ids`，拒绝候选外单号）。
   - **Tier-1 灰区极轻云端路由（`call_fast_cloud_intent_router`）**：仅在 `18082` 未就绪且授权通过时启，复用进程级 `httpx.AsyncClient` 热池调 `gemini-3.5-flash-lite`（`thinkingLevel="MINIMAL"`、`temperature=0.0`、`maxOutputTokens=256`、`1.8s` 超时、零历史、仅传 Top-5 候选）。
2. **接入与契约迁移**：
   - 将 `INTENT_JSON_SCHEMA` 迁入 `voice_intent_router.py` 共享导入，`voice_local_intent.py` 保持低于 `1880` 行棘轮，透传 `provider` 并收敛全部 `escalate_cloud` 出口经统一授权检查。
   - `voice_lexicon.py` 补充高频界面控制词（排序/多图/宫格/详情栏/暖纸/布林带/期权链/归档/财务/记一笔）。

---

## 4. 影响与回滚（Consequences & Rollback）

- **正面影响**：常见啰嗦口语界面操控与按股名撤改本地毫秒级闭环；灰区语义查询免载全量 27 工具 Schema 与历史；堵死 `ib_order_id` 绕过溯源与混合句安全门漏检。
- **一键回滚**：设置 `IBKR_VOICE_FAST_ROUTER=0` 秒级关闭灰区快速路由；设置 `IBKR_VOICE_REGISTRY_MATCH=0` 秒级退回原有硬正则路径，零数据迁移与表结构破坏。
