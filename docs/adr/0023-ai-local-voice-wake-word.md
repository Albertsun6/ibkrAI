---
status: Accepted
date: 2026-12-12
decision-makers:
  - 峰哥
supersedes: []
superseded-by: []
tags:
  - ai-copilot
  - voice-wake
  - sherpa-onnx
  - local-ai
  - security
---

# ADR-0023：AI 入口本机常驻自定义语音唤醒（「小金小金」）架构

> **一句结论**：面向 24GB 统一内存本机部署，复用现有 `127.0.0.1:18081` 本地语音微服务与前端 `AudioWorklet` 管线，引入轻量 `sherpa-onnx` 3.3M 中文拼音关键词检测模型（`kws-zipformer-wenetspeech-3.3M-2024-01-01`）实现可开关、可热改唤醒词的本机常驻唤醒（支持停顿应答「我在」、一句连说精准 `end_sample` 裁切、8 秒只读追问窗与 Gemini 4 Live 接管），同时通过本机回环页硬门禁、独立 `wk_*` 票据池与 `fail-closed` 鉴权杜绝远端待机音频外泄与越权下单。

---

## 1. 背景与问题陈述（Context & Problem Statement）

既有 AI 悬浮胶囊（[ADR-0004](0004-ai-copilot-gemini4-multimodal-dock.md)、[ADR-0009](0009-local-stt-and-fixed-intent-voice-order.md)）已具备按住 `Space` 本地语音下单预览与 `✦` Gemini 4 Live 实时通话，但仍需手动按键或点击才能唤起；在高频盯盘场景下，需要免手喊唤醒词（默认「小金小金」）即可直接响应并执行查价、切页、投研或受控下单预览指令，同时绝不把常驻待机音频送上云端或突破交易安全红线。

---

## 2. 决策驱动因素与硬约束（Decision Drivers）

- **安全 / 资金与隐私红线**：
  - 严格遵守 [ADR-0002](0002-physical-order-isolation-and-four-gate-safety.md) 与 [ADR-0009](0009-local-stt-and-fixed-intent-voice-order.md)：`voice_wake.py`、`web/routes_wake.py`、`local_stt_server.py` 物理禁止导入 `trading.*`，任何唤醒/追问/Live 路径在人工鼠标点击 `OrderModal` 前对券商报单次数严格为 `0`。
  - **本机回环采集硬门禁（P0）**：远端经 Tailscale Serve 访问时麦克风位于远端设备，因此前后端同时拦截非回环 `Host`/`Origin` 及带 `Tailscale-User-Login`/`X-Forwarded-*` 头的请求，仅允许本机回环页（`127.0.0.1`/`localhost`/`::1`）启用唤醒。
  - **票据用途隔离与 `18081` `fail-closed`**：唤醒 WS 票据（`wk_*`）与 Gemini Live 票据池物理隔离，禁止交叉核销；`18081` `/v1/audio/wake-*` 端点强制校验非空 `local_ai.key`，WS 端点强制 `Origin` 为空（只接引擎内部代理）。
- **延迟 / 性能 / 资源约束**：
  - `sherpa-onnx` 3.3M 模型在单线程 CPU 实测 `RTF ≈ 0.010`（约 1% 单核占用，总进程内存约 `116 MB`），解码置于独立 `ThreadPoolExecutor(max_workers=1)` 与 MLX `_INFER_SEM` 隔离；16kHz 单声道 WAV 走直读快路径跳过 `ffmpeg` 子进程。
- **既有模块体积与门禁兼容性**：
  - 鉴于 `ai-chat.js`（棘轮上限 `1930`）、`ai_actions.py`（上限 `1140`）已贴近上限，新增唤醒逻辑独立拆离至 `voice_wake.py`、`web/routes_wake.py`、`web/static/ai-wake.js`、`web/static/ai-wake.css`；`ai-wake.css` 100% 继承 `desk-tokens.css`，零重声明主题 Token。

---

## 3. 备选方案对比（Considered Options）

| 方案 | 核心思路 | 优点 | 缺点与风险 | 结论 |
|---|---|---|---|---|
| **方案 A（入选）** | 复用 `18081` 挂载 `sherpa-onnx` 3.3M KWS + 引擎五道鉴权 WS 代理 + 复用 `AudioWorklet` | 免训练动态 `ppinyin` 改词；`RTF ≈ 0.01` 极低功耗；待机音频 100% 留本机；与现有 `18081` 生命周期统一 | 需为 `stt-venv` 增配 `sherpa-onnx`/`pypinyin`/`websockets` 与 32MB 模型包 | **采纳** |
| **方案 B（否决）** | 浏览器能量 VAD 切片轮询现有 `18081` Qwen3-ASR | 零新增模型依赖 | 环境人声高频抢占 MLX GPU，延迟 `0.8–1.5s` 且易切碎唤醒词 | 否决 |
| **方案 C（否决）** | 浏览器 `Web Speech API` 常驻转写 | 零本机内存 | 依赖云端服务器、Safari/Chrome 静默断连（ADR-0009 已否决） | 否决 |

---

## 4. 最终决策与理由（Decision Outcome）

1. **本机推理与安装栈（`local_stt_server.py` + `local_ai_stack.sh`）**：
   - 新增 `local_ai_stack.sh install-kws` 一键安装 `sherpa-onnx`、`pypinyin`、`websockets` 及 `sherpa-onnx-kws-zipformer-wenetspeech-3.3M-2024-01-01`（产物放 `~/.local/share/ibkr-local-ai/models/`，不入 Git）。
   - `local_stt_server.py` 新增 `GET /v1/audio/wake-status`、`POST /v1/audio/wake-validate`、`WS /v1/audio/wake-ws`，采用 `fail-closed` 密钥校验、三档灵敏度常量（`low: 1.2/0.35`、`mid: 1.5/0.25`、`high: 1.8/0.18`）与实时 `end_sample` 样本位置上报，并对 16kHz 单声道 WAV 提供免 `ffmpeg` 直读快路径。
2. **引擎代理与独立票据（`voice_wake.py` + `web/routes_wake.py`）**：
   - `GET/PUT /api/ai/wake-config` 原子持久化至 `data_dir/wake_config.json`，`POST /api/ai/wake-ticket` 与 `WS /api/ai/wake-ws` 强制五道鉴权（面板门禁 + 同源 Origin + 本机回环 Host/Origin + 独立 `wk_*` 票据 + 单用户 1 路/全局 2 路并发上限 `4429`）及二进制帧上限 `65536B`（`1009`）与速率桶保护。
3. **前端状态机与避让体系（`ai-wake.js` + `ai-wake.css` + `ai-chat.js` 最小完成回调）**：
   - 复用 `ai-live-worklet.js` `HetianCaptureProcessor`，维护按样本编号的环形缓冲；命中唤醒词后按 `350ms` 后窗分流「一句连说（仅裁切 `end_sample` 之后帧）」与「停顿应答（预缓存女声『我在』/WebAudio 降级提示音）」。
   - `paused` 为全局高优覆盖态，任一阶段遇 `#otMask.on`、TTS 播报（+300ms 冷却）、`VoicePTT`、手动 Live、多标签 `BroadcastChannel` 抢占或页面隐藏即立刻废弃 `wakeGen` 并中止在途请求；`8s` 追问窗默认仅放行只读/导航且默认 `allow_cloud_escalate=false`。

---

## 5. 影响、后果与风险缓解（Consequences）

- **正向收益**：盯盘全程免手喊「小金小金」直达看盘、投研与受控下单预览；支持一句连说、面板内热改中文唤醒词与一键切换 Gemini 4 Live 接管；待机零云端费用且零音频离机。
- **引入的新复杂度**：需维护 `18081` 内 KWS 专用工作线程与浏览器 `AudioContext` 手势解锁/后台暂停状态同步。
- **针对性缓解措施**：默认关闭、懒加载隔离（模型缺失时明确提示安装命令而不影响原有 `18081` Qwen3-ASR）；全量单测与 Node VM 状态机测试覆盖回声、切标、抢占与交叉票据边界。

---

## 6. 跨模型 / 异构评审结论

- **写前 Codex + Claude 并发双审（`triad_review.py plan-review`）**：检出 1 条 P0（远端 Tailscale 接入待机音频离机）与多项 P1/P2（票据隔离、`18081` fail-closed、`end_sample` 精准切分、`sendVoiceCommand` 完成信号、全局高优 `paused`、追问窗权限收缩、专用 KWS 线程与 `visibilitychange` 后台态），已全部纳入本实现与测试验收。

---

## 7. 可证伪的验证门禁（Verification & Gates）

- [x] `test_ai_wake_word.py` 全绿：AST 无 `trading.*` 物理隔离、配置原子读写、Tailscale 远端 P0 拦截、`wk_*` 与 Live 票据双向 `4403` 隔离、帧超限 `1009` 与并发 `4429`、`18081` `fail-closed` 与真实 3.3M 模型 `test_wavs` 命中、`FakeBroker` 零报单与 1 秒驻留锁、Node VM 全状态机（连说/切标/弹窗/后台/多标签抢占/追问门禁）。
- [x] 全仓 `node --check`、`scripts/code_index.py sync --check`、全量 `pytest` 及隔离沙盒真实浏览器视觉 E2E 全绿。
- [x] L 级写后并发双盲审（`triad_review.py dual`）与 `check-gate` 通过。

---

## 8. 重开条件（Reopen Triggers）

1. 若未来需求要求在远端 Tailscale 设备上也能免手唤醒（需将 `sherpa-onnx` 迁至浏览器端 WebAssembly 运行并引入 COOP/COEP 隔离头），则新开 ADR 评估浏览器端 WASM 推理方案。
2. 若在实机高频语音使用中发现单线程 CPU KWS 与 MLX ASR 产生可感知延迟劣化（`> 15%`），则将 KWS 拆分为独立轻量本地子进程。

---

## 9. 关联文档与代码指针

- 关联决策：[ADR-0002](0002-physical-order-isolation-and-four-gate-safety.md) · [ADR-0004](0004-ai-copilot-gemini4-multimodal-dock.md) · [ADR-0006](0006-gemini-live-audioworklet-pipeline.md) · [ADR-0009](0009-local-stt-and-fixed-intent-voice-order.md)
- 关键实现：`restart/engine/src/ibkr_engine/voice_wake.py`、`restart/engine/src/ibkr_engine/web/routes_wake.py`、`restart/engine/src/ibkr_engine/web/static/ai-wake.js`、`restart/engine/src/ibkr_engine/web/static/ai-wake.css`、`restart/engine/scripts/local_stt_server.py`、`restart/engine/scripts/local_ai_stack.sh`
- 关联测试：`restart/engine/tests/test_ai_wake_word.py`
