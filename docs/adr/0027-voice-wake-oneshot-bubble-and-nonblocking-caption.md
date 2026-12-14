---
status: Accepted
date: 2026-12-14
decision-makers:
  - 峰哥
supersedes: []
superseded-by: []
tags:
  - ai-copilot
  - voice-wake
  - local-ai
  - ux
  - security
---

# ADR-0027：旺财气泡态「一事一毕」零吞字唤醒、非阻塞实时字幕与静默上云架构

> **一句结论**：在严格承接 [ADR-0023](0023-ai-local-voice-wake-word.md) 与 [ADR-0026](0026-voice-sidecar-and-submit-fail-closed-hardening.md) 安全边界的前提下，将气泡态（`petMode`）唤醒链路重构为「`0ms` 轻耳标音零静音防吞字 → `18081` 非阻塞 `partial=1` 滑窗实时字幕与三档动态断句 → 气泡双行就地静默上云 → 一事一毕即回 `standby`（多轮连续对话统一由『打开即时聊天』显式口令或手动按钮开启）」。

---

## 1. 背景与问题陈述（Context & Problem Statement）

实机盯盘高频使用旺财气泡态时，既有四段式批处理链路暴露出四项核心体验摩擦：
1. **唤醒应答静音吞字**：命中 `wake_hit` 后固定卡顿 `350ms`（`POST_WAKE_WINDOW_MS`），停顿时播放人声 TTS「我在」并施加强制静音窗口（最高 `1.6s + 180ms`），导致用户略微停顿后开口的前几个字被直接丢弃。
2. **盲录与固定 `1100ms` 截断**：录音期间气泡仅静默显示「正在聆听…」，无实时字幕；固定 `1100ms` 静音截断导致短指令白等 1.1 秒、报单价中途停顿思考 1.1 秒被提前腰斩；误唤醒无声需干等 `5.5s`。
3. **串行阻塞与静默上云强弹大框**：开放式投研问答先卡在本机 `18082` 4B 模型跑数秒得出 `unsupported_complex`；一旦上云（`escalate_cloud`）便强行调用 `setPetCollapsed(false, true)` 与 `showSheet(true)` 弹开 `#ai-mask` 大输入框遮挡主盘面，且在面板内显示持续倒计时。
4. **事后持续开麦与旧 `live` 越权**：默认 `followup_enabled=True` 与 `cloudFollowupActive` 导致单事办完后仍持续开麦 `8s`，易误收周围人声；历史遗留 `mode="live"` 配置还可能在气泡态直接由唤醒词拉起云端全双工音频传输。

---

## 2. 决策驱动因素与硬约束（Decision Drivers）

- **安全与隐私红线（不可妥协）**：
  - 严格遵守 [ADR-0002](0002-physical-order-isolation-and-four-gate-safety.md) 与 [ADR-0026](0026-voice-sidecar-and-submit-fail-closed-hardening.md)：`voice_wake.py`、`local_stt.py`、`local_stt_server.py` 物理禁止导入 `trading.*`；气泡态全面封堵唤醒词直通 Gemini Live 音频流（仅允许整句锚定且排除否定前缀的显式口令或手动点击启动独立 Live 会话，禁传授权前预录帧）。
  - **历史隐私配置保底**：`wake_config.json` 引入 `config_version: 2` 迁移仅将未升级的旧默认值（`followup_enabled` / `mode="live"`）迁为单事 `smart`（`followup_enabled=False`），**显式保存过 `allow_cloud_escalate=False` 的配置及底部纯离线通道（`local-fast` / `local-llm`）不得被静默覆写或放行上云**；原始音频 100% 仅走本机回环 `127.0.0.1:18081`。
  - **人工确认零盲区**：气泡态静默上云仅保留纯文本摘要与普通只读结果；一旦云端流式返回 `confirm_card`、`open_order_modal`、`open_order_action_preview` 或 `open_order_ticket`，必须立即自动展开面板/核对弹窗并暂停唤醒，严禁把待确认写操作藏在折叠抽屉中。
- **延迟与 `18081` 单锁无冲突**：
  - `local_stt_server.py` 为单 GPU 串行锁 `_INFER_SEM` 模型（24GB 统一内存禁止双份加载或并发 Metal 缓冲区）。前端 `AbortController` 无法中断已在 GPU 线程执行的推理，因此采取「正式请求 `_FULL_WAITING` 优先抢占 + `partial=1` 仅在空闲无等待时运行且硬截至最近 `2.5s`（`40000` 样本）」：锁忙或有正式请求排队时毫秒级直返 `busy` 让路，在物理硬件单模型内存约束下保障零排队积压并把极端首尾重叠加时收敛至单个 `2.5s` 短包窗口内。
- **模块体积与代码门禁**：
  - 遵守 `test_structural_unification.py` 单向棘轮（`ai-wake.js < 1350`、`ai-chat.js < 1930`、`voice_local_intent.py < 1880` 等）与 `desk-tokens.css` 单一真源规范，将断句与滑窗快照逻辑独立拆入 `ai-wake-endpoint.js`（`< 200` 行）。

---

## 3. 备选方案对比（Considered Options）

| 方案 | 核心思路 | 优点 | 缺点与风险 | 结论 |
|---|---|---|---|---|
| **方案 A（入选）** | 轻耳标音零静音直录 + `18081` 非阻塞 `partial=1` 滑窗快照 + 气泡静默上云 + 一事一毕回 `standby` | 零吞字、边说边显字、绝不排队卡死正式转写、不乱弹大框遮盘面、交易与隐私边界完整可证伪 | 需新增 `ai-wake-endpoint.js` 状态机与 `18081` `partial=1` 非阻塞探测路径 | **采纳** |
| **方案 B（否决）** | 播 TTS「我在」期间开启浏览器 AEC + 高阈值硬打断（Barge-In） | 保留拟人声应答并可随时抢话 | 外放扬声器回声极易造成自激误唤醒或把自身唤醒词录进指令，违反 ADR-0023 `paused` 防自激约束 | 否决 |
| **方案 C（否决）** | 前端单纯靠 `AbortController` 定时打断 `local-transcribe` 实现伪流式 | 不改服务端接口 | 客户端中断无法释放 `_INFER_SEM` 线程锁，反而在尾包前造成队列拥堵并拖慢 PTT | 否决 |

---

## 4. 最终决策与理由（Decision Outcome）

1. **零吞字轻耳标音唤醒（`ai-wake-audio.js` + `ai-wake.js`）**：
   - 废除 `350ms` `awake` 停顿与 `/api/ai/tts`「我在」语音预热播报；命中 `wake_hit` **0ms 直入 `listening`**（立即接入 `wakeLocalEndSample` 后的环形缓冲帧，`captureMuteUntil = 0`）。
   - 若唤醒词后尚无人声，挂接 `120ms` 非阻塞检查（期间持续收录不丢帧）；仅当 `reply_enabled=True` 且确认停顿实际播放 `140ms` 纯正弦双频轻耳标音（`660→880Hz`）时，才设 `260ms` 高阈值回采排除窗口（`EARCON_BREAKTHROUGH_RMS`），关闭提示音时保留正常 `0.022` VAD 门限不误杀轻声短口令。
2. **`18081` 非阻塞 `partial=1` 快照与三档动态断句（`local_stt_server.py` + `routes_orders.py` + `ai-wake-endpoint.js`）**：
   - 服务端对 `partial=1` 在进入 `_INFER_SEM` 与实际推理前双重探测 `_INFER_SEM.locked()`、`_FULL_WAITING > 0` 与客户端断连，锁忙或有正式请求排队时直接返回 HTTP `200` `{"ok": false, "busy": true, "partial": true, "text": ""}`，并将快照音频裁剪至最近 `2.5s`（`40000` 样本）。
   - 前端每 `~700ms` 单飞最多发 `3` 次快照更新气泡上行实时字幕；断句支持完整短句 **`620ms`**、常规/耗尽 **`850ms`**、未完悬空半句（如「苹果限价」「帮我买」或数字连接词结尾）**`1650ms`**。
   - **严格只读白名单复用草稿**：`canReuseAsFinal` 仅放行匹配 `READONLY_NAV_ALLOW_RE`（确定性纯只读/导航短句）、总长 `≤2.5s` 且覆盖至最后人声帧后 `≥240ms` 的快照，其余一切语句（含「出掉」「short」「调高」「认购」及补槽、数字、否定词）强制执行完整 WAV 最终转写。
3. **气泡双行静默闭环与 Tier-0.5 快筛（`ai-wake-ui.js` + `ai-chat.js` + `voice_local_intent.py`）**：
   - `voice_local_intent.py` 在 Tier-0 本地查价/持仓/导航规则之后、`18082` 4B 之前新增 Tier-0.5 投研问答快筛：命中开放投研词且无交易/改撤/自选/UI 操控词时，`<5ms` 直返 `escalate_cloud`（纯离线引擎仍本地拦截）。
   - `sendVoiceCommand` / `sendPrompt` 透传 `quietBubble`：普通问答保持 `#ai-mask` 折叠，气泡以「上行识别原话 + 下行 ≤160 字摘要 + `⏹ 停播`/`展开` 按钮」展示并朗读（读完保留 `6s`，鼠标悬停暂停倒计时）；一旦流式事件出现确认卡或下单预览立即自动展开。
   - 外放 TTS 朗读期严守防自激约束，不开启语音唤醒打断，统一通过气泡 `⏹ 停播` 按钮或 `Esc` 键一键秒停回 `standby`。
4. **一事一毕与显式「打开即时聊天」（`voice_wake.py` + `ai-wake-audio.js` + `ai-wake.js`）**：
   - `WAKE_CONFIG_VERSION = 2`：新默认与 v1 旧盘自动迁移为 `followup_enabled=False`、`mode="smart"`（保留显式 `allow_cloud_escalate` 原值）。除 `need_clarify` 同事务缺参补槽外，单事办结待播报自然结束即回 `standby`（保留气泡结果卡片不清空）。
   - 扩充 `OPEN_LIVE_PHRASE_RE` 整句匹配「打开即时聊天 / 开启即时聊天 / 进入连续对话 / 语音通话」并严格排除「不要/关闭/退出」等否定前缀，命中后展开面板进 Gemini Live；挂断或结束自动收起回气泡 `standby`。

---

## 5. 影响、后果与风险缓解（Consequences）

- **正向收益**：气泡态唤醒首字零丢失、边说边显字、短句提速约 `480ms+`、报单价停顿防腰斩、开放问答免 4B 直达且不弹大框遮挡盘面、办完即闭麦回 `standby`。
- **引入的新复杂度**：需维护 `ai-wake-endpoint.js` 状态同步及 `wake_config.json` v1→v2 迁移规则。
- **针对性缓解措施**：`ai-wake-endpoint.js` 严格控制在 200 行内并登记棘轮表；所有 Node VM 沙盒测试与 `test_local_voice_order_e2e.py`、`test_ai_wake_word.py` 全覆盖。

---

## 6. 跨模型 / 异构评审结论

- **写前 Codex + Claude 并发双审（`plan-review`，89.9s）**：检出 1 条 P0（旧 `mode="live"` 绕过显式开启直接上传音频）及 5 条双模型共识 P1（耳标纯音回采污染 VAD、`AbortController` 无法释放 `18081` `_INFER_SEM` 单锁与草稿漏尾字、云端 `confirm_card` 隐藏在折叠抽屉、TTS 播报打断与 ADR-0023 防自激冲突、`allow_cloud_escalate` 迁移覆盖显式关闭配置），已全部在本架构与实施门禁中封堵。

---

## 7. 可证伪的验证门禁（Verification & Gates）

- [ ] `test_ai_wake_word.py` 全绿：AST 无 `trading.*` 隔离、`config_version=2` 保留显式 `False` 并迁出旧 `live`、0ms 轻耳标音零吞字与 `3.5s` 静默退场、动态断句 `620/850/1650ms`、交易指令禁复用草稿、气泡静默上云遇 `confirm_card` 自动展开、「打开即时聊天」整句与否定拦截、以及 `#114` 左侧 AI 唤出旺财回归全绿。
- [ ] `test_local_voice_order_e2e.py` 全绿：`partial=1` 锁忙非阻塞毫秒返回 `busy` 不阻塞正式转写、Tier-0.5 投研快筛跳过 `18082` 且不误伤 UI 操控词。
- [ ] `test_structural_unification.py`、`scripts/code_index.py sync --check`、`node --check` 及沙盒浏览器右侧界面实测截图全绿。

---

## 8. 重开条件（Reopen Triggers）

1. 若实机测试发现非阻塞 `partial=1` 仍因连续快问造成尾包命中锁忙概率超过 `20%`，则拆分独立轻量流式 ASR 子进程或下调快照触发上限。
2. 若未来引入硬件回声消除（AEC）专用链路要求支持扬声器外放期间语音打断 TTS，需另开 ADR 论证并补强防自激探针。

---

## 9. 关联文档与代码指针

- 关联决策：[ADR-0002](0002-physical-order-isolation-and-four-gate-safety.md) · [ADR-0009](0009-local-stt-and-fixed-intent-voice-order.md) · [ADR-0023](0023-ai-local-voice-wake-word.md) · [ADR-0026](0026-voice-sidecar-and-submit-fail-closed-hardening.md)
- 关键实现：`restart/engine/scripts/local_stt_server.py`、`restart/engine/src/ibkr_engine/local_stt.py`、`restart/engine/src/ibkr_engine/web/routes_orders.py`、`restart/engine/src/ibkr_engine/voice_wake.py`、`restart/engine/src/ibkr_engine/voice_local_intent.py`、`restart/engine/src/ibkr_engine/web/static/ai-wake-endpoint.js`、`restart/engine/src/ibkr_engine/web/static/ai-wake-audio.js`、`restart/engine/src/ibkr_engine/web/static/ai-wake-ui.js`、`restart/engine/src/ibkr_engine/web/static/ai-wake.js`、`restart/engine/src/ibkr_engine/web/static/ai-wake.css`、`restart/engine/src/ibkr_engine/web/static/ai-chat.js`
- 关联测试：`restart/engine/tests/test_ai_wake_word.py`、`restart/engine/tests/test_local_voice_order_e2e.py`、`restart/engine/tests/test_structural_unification.py`
