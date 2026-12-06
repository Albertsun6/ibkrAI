---
status: Accepted
date: 2026-12-06
decision-makers:
  - 峰哥
supersedes: []
superseded-by: []
tags:
  - ai-copilot
  - gemini-live
  - audioworklet
  - websocket
  - security
  - detail-feed
---

# ADR-0006：Gemini Live AudioWorklet 全双工音频管线、WS 二进制协议与 `detail-200` 退避治理

> **一句结论**：部分演进并替代 [ADR-0004](0004-ai-copilot-gemini4-multimodal-dock.md) 中的实时语音前端采集/播放与桥接传输层——把主线程已废弃 `ScriptProcessorNode` 迁移至独立音频渲染线程的 `AudioWorklet` 双处理器（40ms 抗混叠 Int16LE 采集 + 24kHz 30s 环形预缓冲与 8ms 指数衰减去爆音播放）、升级 `/api/ai/live-ws` 原生二进制帧与 `contextWindowCompression`、修复上游 WebSocket 路径拼写缺陷与并发安全/DoS 边界，并同步完成 `detail_feed` code 200 长退避治理与归档时间格式修复。

---

## 1. 背景与问题陈述（Context & Problem Statement）

在 [ADR-0004](0004-ai-copilot-gemini4-multimodal-dock.md) 与 [ADR-0005](0005-ai-tier0-fastpath-and-readonly-tools.md) 落地后，实际排查与异构审校暴露出三类阻塞与体验隐患：

1. **P0 上游地址拼写错误与并发竞态**：`gemini_live.py` 中 `GEMINI_WS_BASE` 误拼为 `generativanguage`（少 `el`）导致实机无法握手；旧版将 `API Key` 拼进 URL 查询串且异常回传易泄密；`ai-chat.js` 在异步取票和 `getUserMedia` 返回期间没有会话代际令牌，`onclose`/`onerror` 回调与快速重拨竞态会杀掉新通话并泄漏麦克风轨道。
2. **主线程音频处理易卡顿爆音与协议缺口**：旧版使用已废弃的 `createScriptProcessor(4096, 1, 1)`，在看盘 K 线与大表刷新密集时抢占主线程；采用跳点重采样混叠失真、逐片 `AudioBufferSourceNode` 硬截断易“啪”响；JSON+Base64 双倍包膨胀；缺少 `audioStreamEnd` 静音刷新、`goAway` 提示与 `contextWindowCompression`（15 分钟上限）；且唯一读取循环内阻塞等待工具调用会拖慢 `interrupted` 打断响应。
3. **`8788` 隔离模拟盘真网关核验暴露两处高频问题**：`stock_picks.json` 中 `AES` 等无定义合约因 `detail_feed.py` 在 `send()` 后登记 `_by_req` 且未对 code 200 启用长退避，导致每 120 秒持续撞 IB `code=200`；另真网关 `reqCompletedOrders` 返回的 `"20261205 22:03:40 US/Eastern"` 被前端定长截取成 `"20261205 22:03:40 U"`。

---

## 2. 决策驱动因素与硬约束（Decision Drivers）

- **安全与资金隔离红线**：严格继承 [ADR-0002](0002-physical-order-isolation-and-four-gate-safety.md) 与 [ADR-0004](0004-ai-copilot-gemini4-multimodal-dock.md)，Live 工具目录与 `mcp_readonly.TOOLS`（20 项）严格一致，物理隔离 `trading/submit.py`，任何语音、工具和重连路径均不得自动报单。
- **传输层与业务层 DoS 防线**：显式收紧 Uvicorn `ws_max_size` 与 `ws_max_queue`、严格对齐二进制帧与旧 JSON 帧的校验边界（最大 PCM 帧 `65536` 字节、最大文本帧 `262144` 字节、超限返 `1009` 关闭码），并施加音频字节速率（128 KB/s，突发 192 KB）、控制消息速率（20/s，突发 40）与用户/全局会话并发上限（每用户 2 路、全局 4 路，超限关闭 `4429`）。
- **低延迟与抗抖动音质体验**：音频处理迁出主线程，保持 40ms（640 采样 @ 16kHz）小包零拷贝传输，60ms 预缓冲 + 短句 `drain` 冲刷 + 打断 8ms 指数衰减防爆音，同时兼容 Safari 用户手势唤醒与受限环境自动降级。
- **不破坏仓库门禁与向后兼容**：`/api/ai/live-ws` 默认保留旧 JSON 模式，显式传 `?audio=bin` 启用二进制；严守 `runtime.py < 2100`、`web/app.py < 480`、`desk.js < 3100`、`order-ticket.js < 1200` 及 `desk.css` 字体硬编码门禁。

---

## 3. 备选方案对比（Considered Options）

| 方案 | 核心思路 | 优点 | 缺点与风险 | 结论 |
|---|---|---|---|---|
| **方案 A：独立 `AudioWorklet` 双处理器 + 双协议 WS + 有界异步工具（入选）** | 独立 `ai-live-worklet.js` 与 `ai-live-audio.js`，点击同步解锁 `AudioContext`，`/api/ai/live-ws` 新增 `?audio=bin` 保持默认 JSON 兼容，并补齐握手中继校验与 `detail_feed` 先登记长退避 | 看盘主线程零音频阻塞；抗混叠降采样与环缓淡出消爆音；省约 33% 上下行体积；跨块和代际锁彻底防串话与断麦泄漏 | 新增 2 个独立前端文件与双模式测试矩阵 | **采纳** |
| **方案 B：仅调小主线程 `ScriptProcessorNode` 缓冲（1024/2048）并维持 JSON** | 不拆新文件，只把旧版 `4096` 改为 `2048` 并优化 JS 数组拷贝 | 改动极小 | 仍跑在主线程且仍属废弃 API；Safari/Chrome 高刷新掉帧爆音无解；无法用二进制直传 | 否决 |
| **方案 C：引入浏览器端 WebRTC / 外部第三方中继（LiveKit/Pipecat）** | 走 WebRTC SFU 绕开浏览器音频线程与 WS | 业界商用大平台方案 | 引入重型外置媒体服务与额外信令复杂度，违背合天本机单引擎轻量零外部服务原则 | 否决 |

---

## 4. 最终决策与理由（Decision Outcome）

### 4.1 后端 Live 协议与安全并发契约（`gemini_live.py`、`routes_ai.py`、`ai_actions.py`、`__main__.py`）
1. **端点、鉴权头与代理加固**：
   - 修复 `GEMINI_WS_BASE` 拼写为 `generativelanguage`；API Key 改经 `additional_headers={"x-goog-api-key": api_key}` 传递，禁止写入 URL 查询串；新增 `_redact_live_err` 对 `AIza*` 及凭据查询串全面脱敏。
   - `_resolve_external_proxy()` 仅在已安装 `python_socks` 时使用 `socks*` 代理，否则显式传入 `proxy=None` 避免 `websockets` 自动探测系统 SOCKS 代理报错。
2. **协议协商与双向限额**：
   - `/api/ai/live-ws` 在 `accept()` 前完成：面板门禁 → `_valid_ws_origin` → 查询参数 `audio` 校验（仅 `""`/`"json"`/`"bin"`，非法关 `4400`）→ 一次性票据核销。
   - Uvicorn 设置 `ws_max_size=262144`、`ws_max_queue=64`。`AIActionBroker` 维护 `acquire_live_session` / `release_live_session`（单身份最多 2 路、全局最多 4 路，超限发错后关 `4429`），并为 Live run 启用 `persistent=True` 豁免 600s 周期 GC。
   - **二进制与 JSON 等价校验**：无论二进制帧还是 JSON `audio.data`，统一校验解码后字节为偶数且 `2 <= len <= 65536`，超 `65536`（或文本超 `262144` 字节）立即关闭 `1009` 且绝不转发上游；奇数或非法 base64 静默丢弃；令牌桶限制音频 `131072 B/s`（突发 `196608`）与控制消息 `20/s`（突发 `40`）。
3. **握手、压缩降级、异步工具与生命周期**：
   - 握手总限时 `18s`、单步不超 `8s`，**正向判断**首帧含 `"setupComplete"` 键（兼容 `{}`）。仅当错误明确指向压缩配置不支持（如 `1007` 或含 `contextWindowCompression`/`slidingWindow`/`unknown name`）时才对**同一模型**降级不带 `contextWindowCompression` 重试一次；每次失败确保关闭上游 `gws`。
   - **非阻塞有界工具任务**：读取循环通过 `asyncio.Semaphore(4)` 创建异步任务处理 `toolCall`，支持 `toolCallCancellation` 取消，以 `gws_send_lock` 和 `ws_send_lock` 保证单写并发安全，避免慢工具阻塞 `interrupted` 和 `goAway`。
   - **本期边界明示**：本期转发 `goAway` 为用户提示“即将到达上游会话时长上限，断开后请重新点击通话”，**暂不在后端做 `sessionResumption` 自动无感重连**，避免跨断线重复触发副作用工具；断线时将非空 `turn_state`（限 `8000` 字）兜底落库。

### 4.2 前端 `AudioWorklet` 双处理器与代际隔离控制器
1. **`ai-live-worklet.js`（仅由 `audioWorklet.addModule()` 加载，不放 `<script>` 标签）**：
   - `HetianCaptureProcessor`：1 阶 DC 阻塞高通（`alpha=0.995`）→ 2 阶 Butterworth 抗混叠低通 → 跨块精确分数盒状积分重采样至 `16000 Hz`（零采样率漂移）→ 每 `640` 采样（40ms / 1280 字节 Int16LE）通过 `Transferable` 零拷贝送出，支持 `mute`（带 `epoch`）与 `stop`。
   - `HetianPlaybackProcessor`：`720000` 样本（30s @ 24kHz）环形缓冲，溢出时显式**丢弃最旧样本并上报 `overflowDropped`**；60ms（1440 样本）预缓冲 + 5ms 淡入；`turn_complete` 时发 `drain` 允许短句（如 40ms）立刻播完；`interrupted` 发 `clear` 同步清零缓冲并基于 `lastOut` 执行 ~8ms 指数衰减消除爆音；欠载后回退预缓冲等待态。
2. **`ai-live-audio.js`（`DeskAILiveAudio`）与 `ai-chat.js`**：
   - **用户手势同步解锁**：点击 `✦` 时同步创建 `AudioContext({ latencyHint: "interactive" })`（不强制 `16000` 采样率以兼容 Firefox）并立即 `resume()`。
   - **全周期代际令牌 `liveSession`**：从点击一刻起绑定唯一代际，所有异步回调与 `stopGeminiLive(targetSession)` 严格校对归属，旧会话滞后关闭事件或轨道返回绝不杀死新通话。
   - **严格静音顺序**：`setMuted(true)` 先在主线程同步提升 `muteEpoch` 并拦截后续旧帧，再通知 Worklet，最后仅触发一次 `audio_stream_end`。
   - **自动降级与原地电平更新**：`audioWorklet` 缺失或 `addModule` 失败时先拆除已建部分节点再无缝回退改进版 `ScriptProcessorNode(2048)` + `GainNode(0)` + 独立 `GainNode` 8ms 淡出队列；12Hz 电平更新仅修改固定 DOM 柱条 `transform`，绝不重绘按钮。

### 4.3 `detail-200` 长退避治理与归档时间戳修复
1. **`detail_feed.py` + `ibapi_session.py` + `pacing.py`**：
   - 全部 6 处请求发送改为**先登记 `_by_req` 与在途指针再调用 `send()`**，失败则仅在未被同步回调消耗时回滚；对称补充 `iv_bars_req` 60s 超时清理。
   - 统一识别中英文 `code=200`（`"no security definition"` / `"未找到该请求的证券定义"`）、pacing 与权限文案；对 `bars` / `xbar` / `ivbars` / `stream` 的 200 错误启用 `BACKOFF_CONTRACT_SEC`（3600s）长退避；仅当 `want()` 或 `on_contract_end` / `_finish_ovn_contract_locked` 有效修正 `con_id` 或主交易所时解除对应域退避（且隔离 SMART 与 OVERNIGHT）；`reset_requests()` 明确保留 `*_retry_at` 退避时间。
   - 通过 `on_error_with_label()` 在同一锁内原子带出 `SYM(kind)` 标签写入日志与 `pacing.py` 有界告警聚合（最多保留最近 6 个涉及标签）。
2. **归档时间戳修复**：`desk-books-orders.js` `fmtTimeShort()` 与 `desk-books.js` 匹配 IB `YYYYMMDD HH:MM:SS TZ` 格式为 `MM-DD HH:MM:SS`。

---

## 5. 影响、后果与风险缓解（Consequences）

- **正向收益**：彻底扫除主线程音频阻塞与爆音、修通 P0 Live 端点、降低上行/下行带宽约 33%、消除快挂重拨和静音后旧音频泄漏竞态、堵住 WS 无上限放大风险、并把 `detail-200` 重试噪音压降至每小时最多 1 次。
- **引入的新代价**：新增两个前端 JS 文件与双向二进制测试矩阵；开启 `contextWindowCompression` 对不支持的候选模型会多 1 次降级握手探测（已由 `18s` 总超时与失败即关连接兜底）。
- **缓解措施**：保留 `?audio=json` 默认兼容；将核心 DSP 抽象为纯函数供 Node VM 验证；按功能拆分模块使既有核心文件零膨胀。

---

## 6. 跨模型 / 异构评审结论（Claude + Codex 只读并发评审，2026-12-06）

- **Claude P0/P1/P2 全部吸收**：修复 `GEMINI_WS_BASE` P0 拼写、SOCKS 代理无 `python-socks` 保护、API Key 改走 `x-goog-api-key` 请求头与异常脱敏；全会话 `liveSession` 代际防重入与滞后回调互杀；正向校验 `setupComplete` + 精确 compression 降级 + 总超时；Uvicorn `ws_max_size=262144` + 帧与速率上限；30s 环缓满溢丢旧计数；点击同步建 `AudioContext`；`detail-200` 中文报文适配、多标的告警聚合及标签日志。
- **Codex P0/P1/P2 全部吸收**：`detail_feed.py` 全部发包改为先登记后 `send()` 防同步回调失效、`iv_bars_req` 超时清理、合约纠正解锁且隔离 SMART/OVERNIGHT、复用 `_unpack()`；二进制与 JSON 路径等价校验 + 限流 + `go_away` 文案克制 + 非阻塞有界工具执行 + `persistent` Live run 免误 GC；静音严格先主线程 epoch 拦截再发一次 `audio_stream_end`；跨块连续积分降采样与 40ms `drain` 短句支持；原地 DOM 更新 12Hz 电平条不重建按钮。

---

## 7. 可证伪的验证门禁（Verification & Gates）

- [x] `test_ai_live_audio_pipeline.py` 全绿（10 passed）：`detail-200` 同步/异步退避与合约解锁、归档时间戳格式化、Live 二进制/JSON 等价帧校验与速率/并发限流、慢工具不阻塞打断、Node VM 验证 `AudioWorklet` DSP 与会话代际/静音时序。
- [x] `test_structural_unification.py`、`test_ai_copilot_actions.py`、`test_ai_gemini4_multimodal.py`、`test_ai_tier0_and_tools.py`、`test_stock_detail.py`、`test_chart.py`、`test_no_place_order.py` 与全量 `pytest` 零失败。
- [x] 全站 `node --check` 零报错；行数与 CSS 门禁全过（`runtime.py = 1728 < 2100`、`web/app.py = 442 < 480`、`desk.js = 2792 < 3100`、`order-ticket.js = 1098 < 1200`、`desk.css` 无 `11px`/`12px` 且 `10px` 精确 1 处）。
- [x] 隔离沙箱真实 Chromium E2E 与静态头校验：`/static/ai-live-worklet.js` 与 `/static/ai-live-audio.js` 均返回 HTTP 200 及 `text/javascript; charset=utf-8`，底部 AI 悬浮胶囊与 `#orders` 历史归档渲染正常，Console 零报错、HTTP >=400 为零（MacBook 扬声器外放回声/自打断待实机通话抽检）。

---

## 8. 重开条件（Reopen Triggers）

1. 若后续决定为 Live 实时通话增加 `sessionResumption` 跨 10 分钟断线自动无感续接（需同步设计工具幂等与票据重签）。
2. 若在 Safari/MacBook 真实外放抽检中硬件 AEC 仍引发频繁自我打断，需要引入自适应噪声门限或 WebRTC/按键防自激策略。
3. 若未来为 `detail_feed` 接入盘中自动重新解析无定义标的（而非人工介入或盘后批量刷新）。

---

## 9. 关联文档与代码指针

- 演进基准：[ADR-0004](0004-ai-copilot-gemini4-multimodal-dock.md) · [ADR-0005](0005-ai-tier0-fastpath-and-readonly-tools.md) · [ADR-0002](0002-physical-order-isolation-and-four-gate-safety.md)
- 功能规格：[合天功能规格_WBS.md](../合天功能规格_WBS.md)
- 关键实现文件：`../../restart/engine/src/ibkr_engine/gemini_live.py`、`../../restart/engine/src/ibkr_engine/web/routes_ai.py`、`../../restart/engine/src/ibkr_engine/ai_actions.py`、`../../restart/engine/src/ibkr_engine/__main__.py`、`../../restart/engine/src/ibkr_engine/web/static/ai-live-worklet.js`、`../../restart/engine/src/ibkr_engine/web/static/ai-live-audio.js`、`../../restart/engine/src/ibkr_engine/web/static/ai-chat.js`、`../../restart/engine/src/ibkr_engine/ib/detail_feed.py`、`../../restart/engine/src/ibkr_engine/ib/ibapi_session.py`、`../../restart/engine/src/ibkr_engine/ib/pacing.py`
- 核心测试文件：`../../restart/engine/tests/test_ai_live_audio_pipeline.py`、`../../restart/engine/tests/test_ai_gemini4_multimodal.py`、`../../restart/engine/tests/test_ai_copilot_actions.py`、`../../restart/engine/tests/test_structural_unification.py`、`../../restart/engine/tests/test_stock_detail.py`
