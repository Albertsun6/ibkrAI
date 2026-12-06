---
status: Accepted
date: 2026-12-06
decision-makers:
  - 峰哥
supersedes:
  - docs/adr/0003-ai-copilot-multi-engine-and-auto-routing.md
superseded-by: []
tags:
  - ai-copilot
  - gemini-4
  - multimodal
  - floating-dock
  - security
---

# ADR-0004：AI 副驾全线 Gemini 4 原生多模态与底部悬浮命令胶囊架构

> **一句结论**：废止以“本地 `Qwen3-8B` Auto 分流 + 浏览器 STT 转写 + 右侧挤占第 4 列”为核心的旧交互路径，全面升级为 **全线 Gemini 4 云端优先原生多模态**（主力 `gemini-4-hydrogen` + 深度 `gemini-4-carbon` + 全双工语音 `gemini-4-live` / 回落 `gemini-3.8-live` + `Codex CLI` 跨厂商兜底）与 **底部悬浮命令胶囊 + 按需上浮结果卡 + `Option+Space` 原生音频 Push-to-Talk** 架构，并同步补齐 WebSocket 握手强鉴权、单源工具核与 SQLite 持久化审计。

---

## 1. 背景与问题陈述（Context & Problem Statement）

在 [ADR-0003](0003-ai-copilot-multi-engine-and-auto-routing.md) 落地后，实盘日常使用暴露出 5 类核心痛点与安全短板：
1. **布局侵入感强**：右侧停靠副驾叠加在“左导航 + 中间 K 线/T 型链 + 右侧长桥详情与下单票据”之上，横向挤占看盘与下单空间，窄屏下还会触发与交易票据互斥收起。
2. **伪流式与多链路维护沉重**：REST 仍使用阻塞式 `:generateContent`，本地 `llama-server` 8B 工具调用容错与 `Auto` 关键词路由器分散了主链路打磨精力；且浏览器 Web Speech STT 对中英混杂美股代码识别易错。
3. **双轨漂移与无记忆断层**：`mcp_readonly.py` 与 `gemini_live.py` 各自维护一套工具执行分支导致返回字段不一致；内存会话字典服务重启即失，跨模型切聊失去上下文。
4. **WebSocket 握手鉴权漏口**：`/api/ai/live-ws` 绕过了 HTTP `AuthMiddleware`，缺少升级前鉴权、同源 `Origin` 校检与一次性票据核销。
5. **语音盲区**：`Gemini Live` 实时语音收不到当前浏览页面和股票代码上下文。

---

## 2. 决策驱动因素与硬约束（Decision Drivers）

- **资金安全不退让**：严格遵守 [ADR-0002](0002-physical-order-isolation-and-four-gate-safety.md)，工具核物理隔离 `trading/submit.py`，任何文字、原生音频 PTT、Live 语音与 Codex 路径调用 `placeOrder` 恒为零。
- **看盘与票据零挤压**：常驻 AI 入口绝不侵占 K 线画布宽度，也不遮挡右侧下单票据与长桥详情。
- **原生多模态零中间转写层**：音频与截图以 `inlineData` 直喂 Gemini 4，避免浏览器 STT 听错中英混杂标的与行权价。
- **盘中极速响应**：开启真流式 SSE 逐字输出，首字延迟控制在 1 秒级。

---

## 3. 备选方案对比（Considered Options）

| 方案 | 核心思路 | 优点 | 缺点与风险 | 结论 |
|---|---|---|---|---|
| **方案 A：全线 Gemini 4 云端优先 + 底部悬浮胶囊（入选）** | 主力 `gemini-4-hydrogen`（`LOW` 思考）+ 深度 `gemini-4-carbon`（`MEDIUM`）+ `gemini-4-live`；底部 `44px` 悬浮命令胶囊 + 按需上浮卡 + `Option+Space` 原生音频直发；`Auto`/`local-llm` 收敛为高级折叠位 | 零中间语音转写误差；真流式低延迟；完全不挤 K 线与右侧下单票据；单源工具核与 SQLite 持久化彻底消灭漂移与失忆 | 依赖外网与 API Key；需严格把控上传体积、魔数校验、SSE `thoughtSignature` 拼接与 WS 握手鉴权 | **采纳** |
| **方案 B：继续强化本地 `Qwen3-8B` Auto 分流 + 右侧第 4 列** | 保留浏览器 STT、本地小模型主分流与右侧常驻分栏 | 本地只读不耗云端额度 | 维护五档模型与规则分流复杂度高；8B 易误判复杂句；右侧第四列持续挤压看盘与票据 | 替代废止 |
| **方案 C：顶部灵动岛 + 居中模态弹框** | 仅在顶栏放置胶囊，弹出居中对话遮罩 | 不占左右分栏 | 顶栏已排满 10 只关注胶囊；居中遮罩会遮挡 K 线中心与盘口 | 否决 |

---

## 4. 最终决策与理由（Decision Outcome）

### 4.1 引擎策略与模型矩阵（全线 Gemini 4 云端优先）
1. **主引擎分层**：
   - **`gemini-4-hydrogen`（默认主力）**：`thinkingLevel="LOW"`，承担盘中日常看盘、期权区间测算、自选管理、原生音频 PTT 与图文提问。
   - **`gemini-4-carbon`（深度投研）**：`thinkingLevel="MEDIUM"`，承担 SEC 档案拆解、跨日多笔配对复盘与复杂推演。
   - **`gemini-4-live`（实时语音，兼容回落 `gemini-3.8-live`）**：承担 WebSocket 全双工双向语音通话，支持随时打断与异步非阻塞工具调用。
   - **`Codex CLI`（跨厂商兜底）**：复用本机 ChatGPT 订阅作长篇交叉核对与 Gemini 异常时跨厂商备用。
   - **高级折叠区**：保留 `auto` 与 `local-llm` 底层代码不删根，收纳在模型菜单「高级模式」折叠区。
2. **真流式与 `thoughtSignature` 契约**：
   - Gemini REST 从阻塞式 `:generateContent` 切换至 `:streamGenerateContent?alt=sse`，实时吐出 `delta` 分片；
   - 多轮函数调用严格按原序重组每步 `parts` 并原位保留 `thought` / `thoughtSignature`（含末尾空文本携带签名的分片），**切换模型或重启读取历史时自动剥离 `thoughtSignature`** 以防上游 HTTP 400；
   - 仅在首条有效输出或工具执行**之前**遇 `429`/`503`/`404` 才触发自动降级（`primary_mid` → `gemini-4-hydrogen` → `gemini-3.5-flash-lite`），避免重复执行工具。

### 4.2 非侵入式交互布局（`data-ai-layout="floating"`）
1. **底部悬浮命令胶囊（`#ai-dock`）**：`position: fixed` 居中悬停在底栏上方（常态约 `44px` 高），横向 100% 释放中间 K 线画布与右侧长桥/下单票据空间，窄屏下也不触发右侧详情互斥折叠。
2. **按需上浮结果卡（`#ai-sheet`）**：有消息或历史查询时从胶囊正上方上浮，支持 Markdown 表格渲染（`.ai-tbl`）、可点击标的胶囊（直跳 `#stock/代码`）、一键「宽阅 / 还原」切换及 `Esc` LIFO 逐层收起（取消录音 → 关菜单 → 收起结果卡 → 隐藏胶囊）。
3. **三大原生多模态入口**：
   - **文字 + 贴图**：`Cmd/Ctrl+J` 开关并聚焦；支持 `Cmd+V` 贴图或选图（单次最多 2 张，每张 `≤ 4MB`，仅限 `image/png` / `image/jpeg` / `image/webp`）。
   - **Push-to-Talk（原生音频直传）**：长按 `🎙` 钮或全局按住 **`Option + Space`**（屏蔽 macOS 输入框不换行空格，`< 250ms` 短触忽略，`Esc` 取消），用 `MediaRecorder` 采集原生音频（`≤ 10MB`，白名单 `webm/ogg/mp4/wav/mpeg/m4a`）直接经 `inlineData` 送 Gemini 4，彻底淘汰浏览器 Web Speech STT 中间层。
   - **Live 实时语音灵动条**：点击 `✦` 后原地转为实时通话条（动态声波 + 滚动字幕 + 静音/展开/挂断），随 `hashchange` 自动注入经白名单校验的当前页面与标的代码上下文。

### 4.3 单源工具核、SQLite 持久化与安全加固
1. **单源工具核（`ai_tools_core.py`）**：合并 HTTP MCP 与进程内执行分支，补齐 `account_overview` 的 `greeks`、`open_orders` 的 `fill_notices`、新闻时间与摘要；统一模块化 `build_system_prompt` 与 `sanitize_ui_context`（`page ∈ ALLOWED_PAGES` 且 `symbol` 符合 `SYM_RE` 防注入）。
2. **SQLite 三表持久化与审计（复用 `SerializedConnection` + RLock）**：在 `engine.db` 新增 `ai_sessions`、`ai_messages`、`ai_tool_audit`；仅在整轮结束后做短事务落盘（不在流式等待期间持锁），严格禁止存原始音频/图片 base64，强制脱敏账号，切模型自动读取最近 6 轮无签名文本摘要接力。
3. **WS 升级前强鉴权与媒体防线**：
   - 抽出基于 Starlette `HTTPConnection` 的公共门禁 `check_panel_connection_gate`，`/api/ai/live-ticket` 强校验面板权限 + 同源 + `X-CSRF-Token` 后签发 60s 一次性 ticket（绑定 `actor` 与 `origin`，禁止写入日志）；
   - `/api/ai/live-ws` 在 `accept()` 前校验面板鉴权 + `Origin`/`Sec-Fetch-Site` + 原子消费 ticket，失败一律 `close(4403)`（升级前返回 HTTP 403）；
   - `/api/ai/stream` 在读取 `request.body()` 前先按 `Content-Length` 截断超 `20MB` 请求（HTTP 413），解码后按真实字节数与文件头魔数校验音视频/图片格式（HTTP 400）。

---

## 5. 影响、后果与风险缓解（Consequences）

- **正向收益**：首字流式延迟显著下降；K 线与右侧下单票据宽度零受损；音频理解准确率摆脱浏览器 STT 限制；重启和跨引擎切换不断档；WS 跨站漏洞与工具双轨漂移彻底清除。
- **引入的新代价**：底部悬浮胶囊会微遮屏幕最底端少量表格行，通过一键折叠（`Cmd+J` / `Esc`）与可收起结果卡缓解；上传音频/图片会占用一定网络上行带宽，通过前端 4MB/10MB 预检与后台严格限制缓解。

---

## 6. 跨模型 / 异构评审结论（Claude + Codex 只读并发评审，2026-12-06）

- **Claude P0/P1/P2 全部吸收**：抽出 `HTTPConnection` 公共鉴权；ticket 绑定签发时 Tailscale 登录与 Origin 且不落日志；`request.body()` 前先按 `Content-Length` 拦截并返回 413 + 真实解码魔数校验；`thoughtSignature` 按步完整重组且切模型剥离；三表复用 `SerializedConnection` 整轮短事务且禁存媒体与账号；`hashchange` 上下文经白名单防注入；拦截 macOS `Option+Space` 误输入；保留 `id="ai-mask"` 锚点兼容 `test_issue199.py` 并同步更新 `test_unified_desk_table.py` 与 `test_picks_reload_and_layout.py`。
- **Codex P0/P1/P2 全部吸收**：工具核绝不持有真实下单权并用 `FakeBroker` 验证三路 `placeOrder == []`；`/api/ai/live-ticket` 无 `Origin` 头时仍强验 `X-CSRF-Token`；并发复用同一 ticket 仅首次成功；SQLite 严禁跨网络流式持锁；严守 `desk.js < 3100`、`web/app.py < 650`、`desk.css` 字体硬编码门禁。

---

## 7. 可证伪的验证门禁（Verification & Gates）

- [ ] `test_ai_gemini4_multimodal.py` 全绿：真流式 `delta`、`thoughtSignature` 拼接与切模型剥离、413/400 魔数防御、三表无敏落盘与跨引擎恢复、三路 `FakeBroker` `placed_orders == []`、17 项工具名禁含 `confirm_*`/`placeOrder`。
- [ ] `test_ai_copilot_actions.py` 全绿：WS 无票/伪造票/跨站 Origin/未鉴权升级前均拒（403），并发双消费同一 ticket 仅一次成功。
- [ ] `test_no_place_order.py`、`test_ai_router.py`、`test_structural_unification.py`、`test_picks_reload_and_layout.py` 及全量 `pytest` 零失败。
- [ ] 沙箱浏览器视觉 E2E 实测确认：底部胶囊与上浮卡不遮挡主盘面与右侧票据，模型切换、收起/宽阅及 `Esc` 栈正常，Console 零报错。

---

## 8. 重开条件（Reopen Triggers）

1. 当需要进入第二期补全选股排行、挂单变更追溯、`AudioWorklet` 与 Tier-0 零模型瞬时指令且涉及协议/路由重构时；
2. 若 Google 调整 Gemini 4 系列模型 ID 或下线 `gemini-3.8-live`，或本地推理算力与需求变化需要重新将本地模型升回默认主链路时。

---

## 9. 关联文档与代码指针

- 被替代决策：[ADR-0003](0003-ai-copilot-multi-engine-and-auto-routing.md) · 安全红线：[ADR-0002](0002-physical-order-isolation-and-four-gate-safety.md)
- 功能规格：[合天功能规格_WBS.md](../合天功能规格_WBS.md)
- 后端模块：`../../restart/engine/src/ibkr_engine/ai_tools_core.py`、`../../restart/engine/src/ibkr_engine/web/routes_ai.py`、`../../restart/engine/src/ibkr_engine/gemini_live.py`、`../../restart/engine/src/ibkr_engine/ai_actions.py`、`../../restart/engine/src/ibkr_engine/db.py`、`../../restart/engine/src/ibkr_engine/web/app.py`
- 前端模块：`../../restart/engine/src/ibkr_engine/web/templates/dashboard.html`、`../../restart/engine/src/ibkr_engine/web/static/desk.css`、`../../restart/engine/src/ibkr_engine/web/static/ai-chat.js`
- 核心测试：`../../restart/engine/tests/test_ai_gemini4_multimodal.py`、`../../restart/engine/tests/test_ai_copilot_actions.py`
