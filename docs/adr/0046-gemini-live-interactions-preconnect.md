# ADR-0046：Gemini Live 升级 Live Interactions API（`gemini-live-1`）与单活跃页签预连架构

- **状态**：`Accepted`
- **决策日期**：2027-01-02
- **关联模块**：AI 横切层（实时语音通道、`gemini_live_interactions.py`、`ai-live-preconnect.js`、`routes_ai.py`）
- **替代 / 被替代**：承接 [ADR-0002](0002-physical-order-isolation-and-four-gate-safety.md) · [ADR-0006](0006-gemini-live-audioworklet-pipeline.md) · [ADR-0029](0029-cloud-native-direct-audio-voice-and-sidecar-retirement.md)，演进替代旧 `BidiGenerateContent`（`gemini-4-live`）默认主路径（保留 `IBKR_ENGINE_GEMINI_LIVE_PROTOCOL=bidi` 回退开关）

---

## 一、背景与问题

旧版合天实时语音采用 `BidiGenerateContent` WebSocket（默认 `gemini-4-live`），每次点击通话或唤醒词命中后需串行完成「申请一次性票据 → 建本地 WS → 拼接提示词并连上游握手 → 收到 `ready` 再开麦」，冷启动存在明显等待。而 `BidiGenerateContent` 存在 120 秒无输入硬断线（WS `1008` / `409`，Ping/Pong 不重置计时），无法低成本常驻待命。

Google 官方新版 Live Interactions API（`v1beta`）配合 `gemini-live-1` 原生支持空闲自动挂起（不耗音频 Token、享 95% 隐式上下文缓存折扣）、在线最长 24 小时及断线 1 小时内按原 `interaction_id` 续连，已在真机脱敏冒烟中验证 `POST /v1beta/interactions`、`interaction.connect`、`interaction.update`（静默更新上下文）、`function_call`/`function_result` 与 `interaction.complete` 闭环。

---

## 二、决策内容

1. **协议升级与独立适配器（`restart/engine/src/ibkr_engine/gemini_live_interactions.py`）**：
   - 默认经服务端代理调用 `POST /v1beta/interactions`（`store=False`，`model="gemini-live-1"`，`generation_config.thinking_level="minimal"`，`speech_config=[{"voice": "Fola", "language": "zh-CN"}]`）并连接 `wss://generativelanguage.googleapis.com/v1beta/interactions/live`；API Key 永不下发前端。
   - 不引入新三方 SDK 依赖，继续复用 `httpx` + `websockets` + 系统代理；设置 `IBKR_ENGINE_GEMINI_LIVE_PROTOCOL=bidi` 可一键回退旧路径（回退时强制禁用 `standby`）。
   - 严禁将 Bidi 专用的 `scheduling="SILENT"` 混入 Interactions 适配器；运行期上下文通过 `interaction.update` 静默刷新 `system_instruction`，不触发多余语音播报。
2. **双态隔离与激活代次（防待命烧钱与迟到回调污染）**：
   - `standby` 待命态仅接受控制白名单（`activate`/`standby`/`ping`/`close`），物理丢弃一切上行音频/文本/上下文帧与迟到上游 `function_call`，保证待命 0 音频 Token 消耗。
   - 每次 `activate` 递增独立 `activation_gen` 并新建 `run_id`；工具执行前与 UI 事件投递前均校验代次与 `active` 状态；挂断回落 `standby` 时立即取消在途任务、`finish_run` 并清空事件队列。
   - 单会话自首次激活超 30 分钟后回落 `standby` 时主动发 `interaction.complete` 并轮换新 `interaction_id`，抑制历史音频复利膨胀。
3. **服务端原子租约与前端单活跃页签协调（`LiveLeaseRegistry` + `ai-live-preconnect.js`）**：
   - 服务端按 `connecting|standby|activating|active|closing` 全状态统计并发配额直至上游 WS 真实关闭；同用户最多 1 条 `standby`，新 `standby` 或 `active` 到来时原子驱逐旧 `standby` 并通过 `close_cb` 发送 `interaction.complete` 销毁上游会话，旧连接退出核对 `lease_id` 绝不误删新租约。
   - 前端通过 `BroadcastChannel`（兜底 `localStorage`）仅在唯一可见活跃页签建立 `standby` 预连（经 `/api/ai/live-ticket` 一次性票据强鉴权，待命期绝不开麦）；切后台超 5 分钟或关闭页面自动销毁。
4. **工具幂等与安全边界**：
   - 以 `(interaction_id, call_id)` 缓存 `in_flight` / `done` 状态，`interaction.requires_reconnection` 续连仅重放已完成结果，绝不重放未知状态的有副作用工具。
   - 保持 21 项受控工具物理隔离报单出口（绝不触碰 `trading/submit.py` 与 `papertrader/guard.py`）。

---

## 三、影响与验证

- 需同步维护 `docs/FLOW_MAP.md` 与 `docs/现行架构.md` 的 ADR 水位上限至 `ADR-0046`。
- 由 `restart/engine/tests/test_gemini_live_interactions.py` 覆盖待命音频拦截、激活代次隔离、原子租约驱逐、工具幂等、`requires_reconnection` 续连、30 分钟轮换、路由票据鉴权、`bidi` 回退及前端单活跃页签/5 分钟后台释放。
