# ADR-0030：股票语音下单流式极速快车道（Gemini 3.5 Transcribe Live + Tier-0）与单轮连接池架构

- **状态**：`Accepted`
- **日期**：2026-12-14
- **决策者**：项目负责人（AI 辅助架构设计）
- **关联文档**：[ADR-0002](0002-physical-order-isolation-and-four-gate-safety.md) · [ADR-0006](0006-gemini-live-audioworklet-pipeline.md) · [ADR-0023](0023-ai-local-voice-wake-word.md) · [ADR-0027](0027-voice-wake-oneshot-bubble-and-nonblocking-caption.md) · [ADR-0029](0029-cloud-native-direct-audio-voice-and-sidecar-retirement.md)

---

## 1. 背景与问题（Context）

[ADR-0029](0029-cloud-native-direct-audio-voice-and-sidecar-retirement.md) 将语音升级为 16kHz 音频直传 `Gemini 4 Hydrogen` 并释放了 ~4.35GB 本机内存，但实盘下单延迟测试暴露了四重结构性瓶颈（总耗时 `6.4s ~ 14.0s`）：

1. **说话期间零流式预传 + 固定静音盲等**：唤醒模式禁用动态断句后死等 `850ms`，且交易员在句中停顿思考价格（如「买 100 股 SpaceX，限价…」）易被提前截断。
2. **每轮冷建连开销**：`gemini_stream.py` 每轮新建 `httpx.Client` 重复 TCP/TLS 握手（`~500-800ms`），`auto` 模式含媒体时仍阻塞探测已退役的 `local_llm_status` / `codex_status`。
3. **重型 Agent 模型首轮推理**：27 个工具 JSON Schema（`24.7KB`）+ 词典 + 整段 WAV Base64 喂给 `gemini-4-hydrogen`（`thinkingLevel=LOW`），实测首轮 `5,485ms` 才触发 `prepare_order_preview`。
4. **第 2 轮重复传音频废话总结 + TTS 拖尾**：弹窗生成后又将整段 WAV Base64 重传第二遍生成确认语（线上日志实测空耗 `2.5s ~ 7.7s`），且弹窗弹出后仍等待 TTS 播报阻塞下一次连续下单。

---

## 2. 决策驱动因素与硬约束（Decision Drivers）

- **交易及时性与准确率并重**：按住说话松手约 `0.5s`、旺财唤醒说完约 `1.0s` 内弹出锁定核对窗；通过专有词声学偏置 + 实时字幕悬尾保护 + 确定性数字溯源与偏离校验保障零幻觉。
- **物理安全边界与隐私授权不退让**：严守 [ADR-0002](0002-physical-order-isolation-and-four-gate-safety.md)，`voice_live_stt.py` 物理禁导 `trading.*`，任何下单/改撤仍须人工点击锁定弹窗确认；服务端统一云端授权门禁 `is_cloud_voice_stream_allowed`，在关闭云端或纯本地模式时严禁任何上游建连、词表或音频外发。
- **本机轻量占用不变**：保持 `18081` 3.3M KWS-only（`~173MB`）与 `18082` 退役态。

---

## 3. 最终决策与实现契约（Decision Outcome）

1. **流式专有词转写通道（`voice_live_stt.py` + `WEBSOCKET /api/ai/transcribe-ws` + `voice-stream-stt.js`）**：
   - 复用 `POST /api/ai/live-ticket`、`check_panel_connection_gate`、`_valid_ws_origin` 与 `ai_broker.consume_live_ticket` 四重鉴权，且全阶段（握手/`prewarm`/`start`/`commit`/降级）前置校验 `is_cloud_voice_stream_allowed`。
   - 上游对接 `models/gemini-3.5-transcribe-live`（`BidiGenerateContent`），注入精简 `customVocabulary`（仅含股票代码、中英简称与交易术语，不含持仓数量与金额，上限 96 条；支持环境变量 `IBKR_VOICE_VOCAB_HOT_ONLY=1` 仅用热股词表）。
   - **防串音一轮一连接 + 后台预热热池**：热池按 `(actor, vocab_hash)` 隔离（`IDLE_TTL_SEC=75s < 120s`、`MAX_AGE_SEC=480s < 10min`）；每轮消费 1 条干净预热连接并在完结或取消后立即关闭销毁，正常完结后异步预热下一条干净连接，彻底杜绝残余音节串入下一单。
   - **单轮唯一执行互斥与无缝兜底**：按 `turn_id` 强互斥，`commit` 至多派发一次，`cancel` 后禁止降级；上游 WS 异常或 `2.2s` 超时自动丢弃迟到上游帧，使用内存缓冲 PCM 回落热池 HTTP `gemini-3.5-transcribe:generateContent`。
2. **本地 `<5ms` 确定性订单/行情快车道（`voice_order/parser.py` + `voice_local_intent.py`）**：
   - `commit` 产出校准 `final` 文本后，在服务端同连接直接调用 `dispatch_local_fixed_intent`（严格透传鉴权 `actor`、独立 `run_id`、录音起始 `frozen_ctx`、`read_only` 与 `probe_id`）。
   - `parser.py` 仅在无实时价词素且唯一剩余独立正数时提取口语裸限价（如「买100股SPCX，142」-> `LMT 142.0`，双裸数字歧义拒猜），并在 `voice_local_intent.py` 中对裸数字推断限价叠加参考价 `±15%` 偏离保护；「现价/最新价/当前价」统一保留 `md_type==1` 实时 L1 BBO 强校验。
   - `18082` 未就绪时 `_call_local_intent_llm` 0ms 短路；无法由 Tier-0 覆盖的复杂自然语言指令按纯文本 `escalate_cloud` 升云（零音频重传）。
3. **进程级连接池与终态工具单轮短路（`gemini_history.py` + `gemini_stream.py` + `routes_ai.py`）**：
   - 进程级 `httpx.Client` 池按 `proxy_url` 分桶、每请求动态传入 `x-goog-api-key` 头（支持密钥轮换与连接异常驱逐重建）。
   - `gemini_stream.py` 在 `not read_only`、整批 `fcalls` 全部成功且均属终态预览/操控工具（`prepare_order_preview` / `prepare_order_action_preview` / `manage_watchlist` / `ui_navigate` / `ui_control`）并实际交付 UI 事件时单轮短路，直接输出确定性摘要并完整落盘与 `voice_env.finalize`，消除第 2 轮重复音频上传。
4. **前端实时字幕动态断句与弹窗零 TTS 拖尾（`ai-wake.js` + `voice-ptt.js` + `ai-chat.js`）**：
   - 旺财唤醒与 `VoicePTT` 边说边推 16kHz PCM；实时 `interim` 字幕仅更新显示并驱动 `EndpointMod.computeSilenceThresholdMs`（完整句 `620ms` 快断，悬尾停顿或修正词自动延展至 `1650ms`），派发严格等待 `final`。
   - 核对弹窗（`hasModal=true` 且非追问）弹出即以轻提示音收口，跳过 TTS 播报避免阻塞连续下单。

---

## 4. 影响与回滚（Consequences & Rollback）

- **正面影响**：按住说话松手至弹窗从 `~6s` 降至 `~0.5s`，旺财唤醒说完至弹窗从 `6.4~14s` 降至 `~1.0s`；复杂指令升云免除重复音频上传与冷 TLS 握手，耗时降至 `~2.0~2.6s`；本机内存维持 `~173MB`。
- **回滚方式**：设置 `IBKR_VOICE_STREAM_FASTLANE=0` 或在 `wake_config.json` 中设 `cloud_direct_audio=false` 即可一键回退至 ADR-0029 单次直传或纯离线链路，无数据格式破坏。
