---
status: Accepted
date: 2026-12-07
decision-makers:
  - 峰哥
supersedes: []
superseded-by: []
tags:
  - voice-order
  - local-ai
  - qwen3-asr
  - qwen3.5-4b
  - security
---

# ADR-0009：24GB 本机回环语音转写与固定指令本地分级下单架构

> **一句结论**：面向 24GB 统一内存生产机，采用本机回环常驻双轻模型（`127.0.0.1:18081` MLX `Qwen3-ASR-1.7B-4bit` + `127.0.0.1:18082` `llama-server` `Qwen3.5-4B-Q4_K_M` 关闭 thinking）配合前置确定性安全门禁与 AI 预览 1 秒服务端驻留锁实现全局 `Space` 按住说话与固定指令极速落单预览；拒绝将本地失败语音/下单静默转送云端，也拒绝跳过服务端摘要与鼠标确认的直接报单。

---

## 1. 背景与问题陈述（Context & Problem Statement）

既有语音与 AI 副驾存在三类痛点与风险：
1. **快捷键与悬浮布局**：旧版需按 `Option+Space` 且录制条上浮独立提示，顶部居中 AI 悬浮胶囊在看盘与 K 线场景容易遮挡曲线，多出冗余按钮（独立图片按钮、底部“播报”开关、“主力/深度”冗余角标）且历史菜单会被 `.ai-sheet` 裁剪；同时选股页右侧详情栏拖拽分隔条缺少 `bind()` 初始化，默认显示 44 列过宽，切换回选股未默认回到“关注”列表。
2. **云端语音往返耗时且隐私/幻觉风险不可控**：简单固定指令（开仓/平仓/改撤/切页/查仓）经云端长对话模型往返 2–5 秒且消耗配额，在 24GB 统一内存目标生产机上需将常驻本地 AI 总 RSS 严格控制在 `<= 4.8 GB` 且零持续 swapouts。
3. **跨模态交易安全边界加固**：需要确保全局裸 `Space` 在弹窗打开时绝不误触确认按钮，且后端无条件校验 `X-CSRF-Token`、AI 预览 1 秒驻留时间与原话参数溯源。

---

## 2. 决策驱动因素与硬约束（Decision Drivers）

- **安全 / 资金红线**：
  - `placeOrder(` / `.transmit = True` / `reqGlobalCancel(` 仍只允许存在于 `restart/engine/src/ibkr_engine/trading/submit.py`；`local_stt.py` 与 `voice_local_intent.py` 物理禁止导入 `trading.*`。
  - 语音失败或语义门禁拦截（否定/疑问/并列/多意图/缺数量/裸市价/非实时 L1 行情用「现价」）**必须 fail-closed 报错**，绝不静默把音频或拒绝下单升云或自动代填。
  - 服务端对 `ai_initiated=True` 预览严格实施单调时钟 `>= 1.0s` 消费锁（`OrderPreviewStore.consume()`），且浏览器端拒收 `e.detail === 0` 与 `Space`/`Enter` 键盘触发确认。
- **延迟 / 性能 / 稳定性要求**：
  - STT `18081` 采用 MLX 4-bit（实测 RSS `~1.70 GB`，单句中文+英文 Ticker 转写 `< 350ms`），热词仅注入合法股票代码，严禁混入 `买入`/`卖出` 等方向词。
  - 固定意图 LLM `18082` 与现有 `18080` 长对话物理隔离，固定 `--ctx-size 2048 -np 1 --reasoning off --reasoning-budget 0 --temp 0.0` 并关闭 `tools` 与历史会话，采用 `json_schema` 结构化槽位提取。
- **运维与体验约束**：
  - 所有本机服务仅监听 `127.0.0.1` 并校验证书级共享密钥 `~/.local/share/ibkr-local-ai/local_ai.key`；模型产物全部存放在 `~/.local/share/ibkr-local-ai/`，不入 Git。

---

## 3. 备选方案对比（Considered Options）

| 方案 | 核心思路 | 优点 | 缺点与风险 | 结论 |
|---|---|---|---|---|
| **方案 A（入选）** | 本机 `18081` Qwen3-ASR + `18082` Qwen3.5-4B + 确定性安全/溯源门禁 + `OrderPreviewStore` 锁 | 常驻总内存 `~4.4GB` 适配 24GB Mac；规则 `<5ms`、本地语义 `~1s`；全流程可审计、可离线上云分离 | 需维护独立进程脚本与 `llama-server`/MLX 适配 | **采纳** |
| **方案 B（否决）** | 继续全量原始音频直传云端 Gemini，或仅用浏览器 `Web Speech API` | 零本机内存占用 | 依赖外网延迟；Safari/Chromium `webkitSpeechRecognition` 稳定性差且专业 Ticker 识别率低 | 否决 |
| **方案 C（否决）** | 用单一 14B/32B 本地大模型同时承担闲聊与下单工具调用 | 单模型配置 | 超过 24GB 统一内存安全水位，易引发显著 swap 拖垮交易面板与 Gateway | 否决 |

---

## 4. 最终决策与理由（Decision Outcome）

1. **三级固定指令漏斗（`voice_local_intent.py`）**：
   - `Tier 0`：前置语义门禁（阻断否定/疑问/并列/多动作/裸市价）→ `ai_tier0` 只读查询/切页、显式 `ib_order_id` 改撤预览（`apv_*`）、日内区间测算与确定性 `parse_voice_order`（关闭隐式默认股 fallback，仅认显式代码或“这只”+冻结 `context.symbol`；同音“现价 <数字>”认限价，无数字“现价”强制校验 `market_data_type == 1` 实时 BBO 买卖一转 `LMT`，禁止回退 `last`）。
   - `Tier 1`：回环 `127.0.0.1:18082` `Qwen3.5-4B` 无思考无工具 JSON Schema 槽位抽取，Python 层逐字段验证代码与数值必须在原话中可溯源，严禁幻觉猜数。
   - `Tier 2`：仅当被判定为非固定交易/查询类开放分析（`unsupported_complex`）且前端处于允许升云模式时提示/流转云端，失败音频与拒绝下单绝不升云。
2. **全局 `Space` 与原地波形条（`voice-ptt.js` + `ai-chat.js`）**：
   - 捕获阶段先拦截 `#otMask.on` 上的 `Space`；非输入区按住 `Space` 原地把胶囊输入区切换为 `× | 实时波形 | ■ | ↑`，松手（或点 `■`）经 `/api/voice-order/local-transcribe` 填入 `#ai-q` 并聚焦，点 `↑` 经 `/api/voice-order/local-dispatch` 直达 `OrderModal`。
3. **弹窗「回票据微调」闭环（`order-modal.js` + `order-hub.js` + `order-ticket.js`）**：
   - AI 预览窗展示原话与真实只读状态，点击「回票据微调」先 `await POST /api/order-ticket/preview-record/{pid}/dismiss` 释放服务端锁，再经 `OrderHub.openTicketFromPreview` -> `OrderTicket.applyCanonicalPayload` 回填完整正股/期权/括号/OCA/正股触发要素并保留 `aiInitiated: true`。

---

## 5. 影响、后果与风险缓解（Consequences）

- **正向收益**：看盘不挡图；高频简单指令毫秒至亚秒级响应且核心交易语音不离本机；下单确认具备原话溯源、只读提示、键盘防误触与微调闭环。
- **引入的新复杂度**：需维持本地两端口服务可用性及 `qwen3-asr-mlx` 4-bit `QuantizedEmbedding.as_linear` 兼容加载器。
- **针对性缓解措施**：提供 `restart/engine/scripts/local_ai_stack.sh` 一键启停与 `/api/ai/status` 实时探活；在 `local_stt_server.py` 封装量化加载适配并纳入回归验证。

---

## 6. 跨模型 / 异构评审结论（可选）

- **Claude 与 Codex 只读架构评审**：发现并已全部落地 8 项 P0 修复——服务端 `>= 1.0s` 单调时钟驻留锁、新增写/转写路由与AI提交/作废严格 CSRF + 布尔 `confirmed`、前置语义否定/疑问/多意图拦截与幻觉数值溯源、“现价”严格 `market_data_type == 1` L1 BBO 校验、AI 预览拒绝 `MKT/MOC/LOC/STP/TRAIL`、`ai_run_id` 与 `preview_ref` 脱敏、`Space` 捕获期封死 `#otMask.on` 与 `recGen` 防抢占及微调前先 `await /dismiss`。

---

## 7. 可证伪的验证门禁（Verification & Gates）

- [x] `local_stt.py`、`voice_local_intent.py` 通过 AST 无下单安全检查且 `pytest` 全套绿色。
- [x] `node --check` 全量前端静态脚本零语法错误，JS 结构行数与 CSS 字号门禁全绿。
- [x] `local_ai_stack.sh` 在本机实测 `18081` + `18082` 同时拉起：`18081` MLX Qwen3-ASR 实测推理延迟 `~295–324ms`（活跃峰值 `~1.70 GB`、闲置 `~77 MB`），`18082` `Qwen3.5-4B-Q4_K_M` 实测 JSON 抽取约 `63.9 tok/s`（`~2.96 GB` RSS），合计峰值 `<= 4.8 GB` 且 `Swapouts` 零增长。
- [x] `FakeBroker` 隔离沙盒端口（`18789`）真实 Chromium 端到端验证通过（`#picks` 7 列、`#orders` 9 列、`#splitD` 拖拽调宽、`#ai-mask` 右下角悬浮、原话核对与「回票据微调」闭环、`0` 报错），且 `127.0.0.1:8787` 生产进程未受扰动。

---

## 8. 重开条件（Reopen Triggers）

1. 本机实测 `18081 + 18082` 联合常驻物理 RSS 持续高于 `5.2 GB` 或在 `24GB` 机器出现持续换出（swapouts），则重开并将 STT 降级为 `Qwen3-ASR-0.6B-8bit` 或按需冷启。
2. `Qwen3.5-4B-Q4_K_M` 在现网口令基准中结构化抽取错误率或幻觉率高于预期且无法通过规则+溯源收敛，则重开评估更换同量化级别固定指令小模型。
