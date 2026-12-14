# ADR-0029：旺财云端原生音频直通（Gemini 4 Hydrogen Audio-to-Tool）与本地 4.5GB 侧车退役架构

- **状态**：`Accepted`
- **日期**：2026-12-14
- **决策者**：项目负责人（AI 辅助架构设计）
- **关联文档**：[ADR-0002](0002-physical-order-isolation-and-four-gate-safety.md) · [ADR-0004](0004-ai-copilot-gemini4-multimodal-dock.md) · [ADR-0006](0006-gemini-live-audioworklet-pipeline.md) · [ADR-0023](0023-ai-local-voice-wake-word.md) · [ADR-0026](0026-voice-sidecar-and-submit-fail-closed-hardening.md) · [ADR-0027](0027-voice-wake-oneshot-bubble-and-nonblocking-caption.md)

---

## 1. 背景与问题（Context）

实测发现旧版五级离线串联语音链路（`麦克风 → 18081 Qwen3-ASR-1.7B-4bit → 本地正则 parser.py → 18082 Qwen3.5-4B-Q4 → 传错别字上云`）存在三重结构性痛点：

1. **中英混说专有股名级联错听**：`18081` 4-bit 小模型缺少金融世界知识且此前仅注入纯代码缩写，容易把 `SpaceX`、`CoreWeave`、`Palantir`、`闪迪` 听成 `Space X`、`斯佩斯X`、`山地`；下游 `parser.py` `_find_symbol` 未查英文公司名且将 `Space X` 误截为 `SPACE`。
2. **本机资源重负担**：`18081`（1.7B MLX 权重 ~1.5GB）与 `18082`（`llama-server` Qwen3.5-4B-Q4 ~2.55GB RSS）合计常驻 ~4GB+ 统一内存。
3. **业务边界更新**：用户明确解除「命令语音不出本机」隐私限制，要求以最高股票专有名词识别准确率、最低链路损耗与最轻本机占用为第一目标；仅保留**报单物理隔离与下单前人工确认**作为唯一不可妥协安全底线。

---

## 2. 决策驱动因素与硬约束（Decision Drivers）

- **唯一安全红线不变**：严格遵守 [ADR-0002](0002-physical-order-isolation-and-four-gate-safety.md) 与 [ADR-0026](0026-voice-sidecar-and-submit-fail-closed-hardening.md)，报单唯一入口仍物理隔离在 `trading/submit.py`；新增 `voice_lexicon.py` 物理禁止导入 `trading.*`；语音仅可弹出 `prepare_order_preview` / `prepare_order_action_preview` / `confirm_card` 并在确认卡或核对弹窗待处理期间暂停语音唤醒。
- **一跳直通、零传话筒损耗**：唤醒词仍由本机 `3.3M sherpa-onnx` KWS 常驻负责（零误传背景噪音、零云端常驻开销），唤醒后录制的单句 `16kHz WAV` 及 `VoicePTT` 直接发送音频 1 跳直传 `Gemini 4 Hydrogen`（`/api/ai/stream` `inlineData`），一步完成股票实体校准、听写回显与 21 项受控工具调用。
- **本机 ~4GB+ 内存释放**：`18081` 守护进程默认以 `IBKR_LOCAL_STT_KWS_ONLY=1` 启动（不加载 1.7B MLX 权重），`18082` `Qwen3.5-4B` 侧车默认停用/卸载（仅显式设 `IBKR_ENABLE_LOCAL_INTENT=1` 才启）。
- **模块体积与兼容门禁**：遵守 `test_structural_unification.py` 全部单向行数棘轮（`ai-chat.js < 1930`、`ai-wake.js < 1350`、`ai-wake-audio.js < 600`、`gemini_stream.py < 400` 等）；保留 `18081/18082` 侧车鉴权脚本与显式离线回退路径，确保存量离线单测零回归。

---

## 3. 最终决策与实现契约（Decision Outcome）

1. **全量股票语音词典与流式回显信封（`voice_lexicon.py` + `gemini_stream.py`）**：
   - 新增 `voice_lexicon.py` 动态聚合「当前界面个股 + 实时持仓/挂单 + 自选与选股池 + `company_names_zh.yaml` 316 股中英名录与口语别名（含 `SPCX=太空探索技术公司/SpaceX/斯佩斯X`、`SNDK=闪迪/Sandisk/山地`、`CRWV=CoreWeave`、`PLTR=Palantir` 等）」。
   - 当 `/api/ai/stream` 收到纯原生音频（`audio` 非空且 `prompt` 为空）时，`gemini_stream.py` 从服务端读取可信唤醒词并注入词典协议；通过 `AudioStreamEnvelope` 流式解析首行 `〖听写：...〗` 下发 SSE `{"type": "heard", "text": ...}`（同步刷新气泡上行与 SQLite 历史用户文本）并剥离协议标签。
   - 精确判定控制意图：纯唤醒词/杂音输出 `{"type": "voice_ctrl", "action": "empty"}` 且不落库；退下/取消输出 `{"type": "voice_ctrl", "action": "stop"}` 且不落库；肯定整句「打开即时聊天/开启连续对话」（严格排除否定前缀）输出 `{"type": "ui_action", "live_dialog": "start"}`；下单缺参追问带 `〖追问补槽〗` 时剥离标记并下发 `{"type": "voice_ctrl", "action": "need_clarify"}` 触发同事务续听一轮补槽。
2. **单次快速云端转写与解析修复（`routes_orders.py` + `voice_order/parser.py` + `local_stt.py`）**：
   - `POST /api/voice-order/local-transcribe` 在非 `partial`、已配置 Gemini Key 且 `IBKR_VOICE_CLOUD_STT != 0` 时，直调 `transcribe_audio_via_gemini`（`thinkingLevel="MINIMAL"`, `temperature=0.0` + 同源 316 股词典），覆盖下单票据麦克风与 `VoicePTT` 粘贴模式；未配置 Gemini Key 时自动回退 `18081` 保持存量离线单测兼容。
   - 修复 `voice_order/parser.py` `_find_symbol` 优先匹配中英公司名与多词折叠别名（`SpaceX` / `Space X` / `斯佩斯X` → `SPCX`、`CoreWeave` → `CRWV`、`Palantir` → `PLTR`），并将英文委托动词纳入 `_SKIP_TICKERS`。
3. **本地 `18081` 仅唤醒模式与 `18082` 退役（`local_stt_server.py` + `local_stt.sh` + `local_ai_stack.sh`）**：
   - `local_stt_server.py` 新增 `IBKR_LOCAL_STT_KWS_ONLY` 开关（模块直接导入默认 `0` 兼容单测；`local_stt.sh` 守护默认 `1`）：启用后 `_warmup_on_boot()` 跳过 1.7B MLX 模型加载，仅预热 3.3M KWS；`/health` 返回 `kws_only: True`，`/v1/audio/transcriptions` 快速返回 HTTP `503`；全端点 Fail-Closed 鉴权保持不变。
   - `local_ai_stack.sh` 默认 `IBKR_ENABLE_LOCAL_INTENT=0`，`start`/`restart`/`install-launchd` 仅运行轻量 KWS 唤醒并停用/卸载 `18082` 4B 进程。
4. **配置升级与前端 1 跳直通（`voice_wake.py` + `ai-wake-audio.js` + `ai-chat.js` + `ai-wake.js` + `voice-ptt.js`）**：
   - `WAKE_CONFIG_VERSION = 3`：新增 `"cloud_direct_audio": True` 并默认 `"allow_cloud_escalate": True`（v1/v2 升级自动迁移为 `True`，v3 显式配置可覆盖），保留 `"followup_enabled": False` 一事一毕默认态。
   - 前端 `ai-wake.js` 在 `config.cloud_direct_audio === true` 且未切到 `local-fast`/`local-llm` 时，跳过 `18081` 快照轮询与 `/api/voice-order/local-transcribe`/`local-dispatch`，将 `16kHz WAV` Base64 直传 `DeskAI.sendVoiceAudio -> /api/ai/stream`；`voice-ptt.js` 直接发送模式同理 1 跳直传。

---

## 4. 影响与回滚（Consequences & Rollback）

- **正面影响**：消除 `SpaceX` 等中英混说专有股名多跳级联错听；本机常驻内存立减 ~4GB+；零新增云供应商 API Key。
- **代价与回滚**：命令识别依赖公网与 Gemini API 连通性；若需临时恢复纯离线链路，可将 `wake_config.json` 设 `cloud_direct_audio=false` 并以 `IBKR_LOCAL_STT_KWS_ONLY=0 IBKR_ENABLE_LOCAL_INTENT=1 bash restart/engine/scripts/local_ai_stack.sh restart` 一键切回。
