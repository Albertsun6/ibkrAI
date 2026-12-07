# ibkrAI Code Map (AI Quick Index)

本索引专为 AI 会话快速定位模块、接口、数据库表与安全约束而维护，避免每次开会话全量扫描仓库。基线对齐：`2026-12-07`（覆盖 `ADR-0001`–`ADR-0012` 与 PR `#21`+）。

## 1. 安全边界与硬性守门（改动前必读）

- **唯一报单口**：`placeOrder(`、`.transmit = True`、`reqGlobalCancel(` **只能**出现在 `restart/engine/src/ibkr_engine/trading/submit.py`（见 `test_no_place_order.py`）。
- **受保护根目录文件**：严禁修改 `CLAUDE.md`；`.mcp.json` 永不进入本仓库。
- **行数上限守门**（`test_structural_unification.py` 硬门禁，仅允许单向收紧）：
  - `restart/engine/src/ibkr_engine/runtime.py` `< 2100` 行
  - `restart/engine/src/ibkr_engine/web/app.py` `< 480` 行
  - `restart/engine/src/ibkr_engine/web/static/desk.js` `< 1500` 行
  - `restart/engine/src/ibkr_engine/web/static/order-ticket.js` `< 1200` 行
  - `restart/engine/src/ibkr_engine/ib/ibapi_session.py` `< 1500` 行
  - `restart/engine/src/ibkr_engine/state_machine.py` `< 1150` 行
- **前端样式与转义**：
  - 所有 JS `esc()` 必须委托 `window.DeskCore.esc` 或将 `'` 转义为 `&#39;`
  - `restart/engine/src/ibkr_engine/web/static/desk.css` 禁止 `font-size: 11px` / `12px`，`font-size: 10px` 出现次数必须为 `1`
  - `restart/engine/src/ibkr_engine/web/static/` 目录下全部 `.js` 文件均须通过 `node --check`，HTML 引用的 `/static/*` 必须真实存在

## 2. 后端核心分层（`restart/engine/src/ibkr_engine/`）

### 2.1 引擎与下单安全层
- `restart/engine/src/ibkr_engine/runtime.py`：主引擎生命周期、风控状态机、连接重连与各子域代理方法
- `restart/engine/src/ibkr_engine/engine_snapshot.py` & `position_protection.py`：Web 面板快照组装与持仓在途平仓/保护覆盖状态计算（含 `over_covered` 告警）
- `restart/engine/src/ibkr_engine/engine_order_ticket.py`：正股/期权下单上下文、期权链 T 型报价、预览与提交编排
- `restart/engine/src/ibkr_engine/order_action_preview.py`：既有引擎挂单改价/撤单预览锁（`apv_*`，`ADR-0007` 仅限引擎自建单，防 TOCTOU 与并发重放）
- `restart/engine/src/ibkr_engine/option_range_pricer.py`：Range Pricer v2（`ADR-0008`）日内短周期三段 `tau`、BS IV 反解、双障碍概率、Top 5 选优纯算法
- `restart/engine/src/ibkr_engine/engine_options_range.py`：Range Pricer v2 期权扫链、5 分钟方案缓存与双向正股触发期权括号联单预览编排
- `restart/engine/src/ibkr_engine/order_ticket.py`：纯函数下单校验（价差、tick 取整、单/双附带括号与 OCA、平仓可平数量、条件单）
- `restart/engine/src/ibkr_engine/order_preview.py`：`OrderPreviewStore` 单次预览摘要锁（防 TOCTOU / 重放 / 过期）+ 同源与 `X-CSRF-Token` 守卫
- `restart/engine/src/ibkr_engine/order_history_store.py`：IB 回调时域差分记录（`order_change_log`）+ 4 源时间线与全生命周期归档查询
- `restart/engine/src/ibkr_engine/trading/submit.py`：唯一允许调用 `placeOrder` / `reqGlobalCancel` / 改撤单提交模块
- `restart/engine/src/ibkr_engine/trading/confirm_token.py`：一次性确认令牌签发与消费
- `restart/engine/src/ibkr_engine/state_machine.py` & `store_notices_events.py` & `store_ledger_reports.py` & `db.py`：草稿状态机（含 `oca_pair` 双腿聚合与崩溃对账）、通知/审计 Mixin、账本/日报 Mixin 与 SQLite 持久化表（`drafts`, `draft_transitions`, `submit_log`, `order_change_log`, `observed_executions`, `fill_notices`, `alarm_notices`, `panel_audit`, `daily_nav`, `daily_reports`）

### 2.2 IB 接口、选股波动率与行情池（`restart/engine/src/ibkr_engine/ib/`）
- `restart/engine/src/ibkr_engine/ib/safe_client.py`：`SafeBroker` 只读包装（物理拦截 `placeOrder` / 写方法）
- `restart/engine/src/ibkr_engine/ib/ibapi_session.py` & `ibapi_portfolio.py` & `ibapi_orders_execs.py` & `ibapi_options_pool.py` & `ibapi_book_tape.py` & `ibapi_whatif_contracts.py`：`IbapiBroker` 主连接/回调路由与 5 个互斥业务 Mixin（持仓/盈亏、委托/成交、期权合约/双池、盘口/逐笔、What-If 与合约查询）
- `restart/engine/src/ibkr_engine/api_health.py` & `us_session.py`：API 协议契约漂移自愈、IB 状态码分类脱敏（含 `2148`/`2150` 纳管）与美股 `23×5` 交易时段判定（`ADR-0010`）
- `restart/engine/src/ibkr_engine/ib/detail_feed.py`：个股详情历史 K 线、`detail-200` 退避（`ADR-0006`）与权限冷却
- `restart/engine/src/ibkr_engine/ib/fake.py`：`FakeBroker` 隔离测试与沙箱桩实现
- `restart/engine/src/ibkr_engine/picks_market.py`：行情池切换规划、逐笔买卖方向推断（仅实时 `<1s` BBO）、错码过滤（含 `10190`）
- `restart/engine/src/ibkr_engine/picks_volatility.py`：「大盘高波」选股核心指标（20 日 ADR%/ATR%/rVol/横截面 RS/52w IV Rank 与 Corwin-Schultz 点差兜底）

### 2.3 Web 路由与页面目录（`restart/engine/src/ibkr_engine/web/`）
- `restart/engine/src/ibkr_engine/web/app.py`：FastAPI 工厂、纯 ASGI 鉴权与 `SelectiveGZipMiddleware`、核心 HTML / `/api/snapshot` / `/events`
- `restart/engine/src/ibkr_engine/web/routes_orders.py`：统一交易票据 `/api/order-ticket/*`（含 `action-preview` 改撤预览）、`/api/orders/history|archive|refresh|global-cancel`、`/api/voice-order/*` 与 `/actions/*`
- `restart/engine/src/ibkr_engine/web/routes_desk.py`：选股、详情、逐笔、自选、筛选配置、统一表格 `/api/desk-tables/*` 与期权链 `/api/options/*`
- `restart/engine/src/ibkr_engine/web/routes_options.py`：Range Pricer v2 `/api/options/range-pricer`、`/api/options/range-preview` 与期权链释放
- `restart/engine/src/ibkr_engine/web/routes_ai.py`：`/api/ai/status`、`/api/ai/stream`、`/api/ai/live-ticket`、`/api/ai/live-ws`、`/api/ai/act`、`/api/ai/confirm-proposal`
- `restart/engine/src/ibkr_engine/web/routes_ledger.py` & `restart/engine/src/ibkr_engine/web/routes_traders.py`：账本归因、操作报告、FIFO 配对改配与双人分账
- `restart/engine/src/ibkr_engine/web/ws_panel.py` & `routes_diagnostics.py`：只读面板 WebSocket Hub（`ADR-0012`）、API 健康诊断与自愈、新闻/消息中心及引擎停启路由

### 2.4 AI 副驾、Tier-0 快车道与实时语音（`ADR-0004`–`0007`）
- `restart/engine/src/ibkr_engine/ai_tier0.py`：Tier-0 确定性零模型快车道（高频导航与简单只读问答毫秒级本地直出，零 Token 消耗，`ADR-0005`）
- `restart/engine/src/ibkr_engine/ai_tools_core.py` & `restart/engine/src/ibkr_engine/mcp_readonly.py`：**21 项受控工具**（12 只读 + 9 受控动作，含 `picks_screener_rank`、`risk_and_alarms`、`order_history_trace`、`prepare_order_preview`、`prepare_order_action_preview`）
- `restart/engine/src/ibkr_engine/ai_actions.py`：`AIActionBroker` 短期运行令牌与前端事件派发（绝不返回 `confirm_token`）
- `restart/engine/src/ibkr_engine/gemini_live.py`：Google Gemini 4 原生多模态 REST & Live WebSocket 全双工二进制音频桥接（`ADR-0004` / `ADR-0006`）
- `restart/engine/src/ibkr_engine/ai_router.py` & `restart/engine/src/ibkr_engine/codex_ai.py` & `restart/engine/src/ibkr_engine/local_llm.py`：多引擎兼容层（Codex CLI、本地回环 `llama-server` 备选通道）

## 3. 前端模块（`restart/engine/src/ibkr_engine/web/static/` & `templates/`）

- `restart/engine/src/ibkr_engine/web/templates/dashboard.html`：单页主体骨架与脚本加载顺序
- `restart/engine/src/ibkr_engine/web/static/desk-core.js` & `desk-cmd.js` & `desk-stock-view.js`：全局 ESC LIFO 栈、`esc()` 与基础格式化工具、命令面板（`⌘K`）及个股页头部/快捷切票视图
- `restart/engine/src/ibkr_engine/web/static/desk-nav.js`：`position: fixed` 飞出菜单定位与导航快捷键绑定
- `restart/engine/src/ibkr_engine/web/static/desk-picks-data.js`：选股指标计算、列定义（`PICKS_SCHEMA`）与筛选状态
- `restart/engine/src/ibkr_engine/web/static/desk-longbridge.js`：长桥风格右侧详情（`逐笔` + `成交统计`、基本面、tab 按钮）
- `restart/engine/src/ibkr_engine/web/static/desk-chart.js`：分时/K 线交互图表（鼠标缩放、平移、画线测距、时间轴）
- `restart/engine/src/ibkr_engine/web/static/desk-books-orders.js`：挂单多选状态筛选 pills、计数角标、历史归档视图与 4 源时间线抽屉
- `restart/engine/src/ibkr_engine/web/static/desk-books.js`：持仓、挂单列表引擎与右侧共享详情/下单抽屉联动
- `restart/engine/src/ibkr_engine/web/static/order-hub.js` & `order-modal.js` & `order-ticket.js` & `order-ticket-opt.js`：全站统一交易总线（`Shift+T` 滑出抽屉、单实例票据、AI 1 秒冷静确认弹窗、`preview_id` / `apv_*` 摘要绑定）
- `restart/engine/src/ibkr_engine/web/static/desk-range-pricer.js`：Range Pricer v2 策略卡片（Top 5 候选、三套模式与双向正股触发括号联单预览）
- `restart/engine/src/ibkr_engine/web/static/ai-chat.js` & `ai-live-audio.js` & `ai-live-worklet.js`：底部悬浮 AI 命令胶囊（`ADR-0004`）、`AudioWorklet` 16kHz/24kHz 双工实时语音管线（`ADR-0006`）与预览确认联动

## 4. 架构、ADR、操作手册与工程技能（`docs/` & `.agents/`）

- `docs/adr/README.md`：架构决策记录总索引（已定稿 `ADR-0001`–`ADR-0012`，禁止原地改写历史 ADR 结论）
- `docs/合天功能规格_WBS.md` & `docs/hetian-function-board.html`：《合天全栈架构与业务操作规程 · 功能规格篇》（WBS × MECE 五层框架）
- `docs/合天操作手册.md` & `docs/hetian-manual.html`：《合天全栈架构与业务操作规程 · 操作手册篇》与纯离线交互式网页版全规程
- `docs/hetian-business-archimate.html`：ArchiMate 3.2 四层业务架构交互图
- `.agents/skills/project-optimize/SKILL.md`：八维全栈深度体检与自完善技能（附 `scripts/repo_pulse.py` 与 `references/ibkr_profile.md`）

## 5. 常用测试命令

```bash
for f in restart/engine/src/ibkr_engine/web/static/*.js; do node --check "$f" || exit 1; done
PYTHONPATH="$PWD/restart/engine/src" ~/code/ibkrAI/restart/engine/.venv/bin/pytest restart/engine/tests -q --tb=short
```
