# ibkrAI Code Map (AI Quick Index)

本索引专为 AI 会话快速定位模块、接口、数据库表与安全约束而维护，避免每次开会话全量扫描仓库。

## 1. 安全边界与硬性守门（改动前必读）

- **唯一报单口**：`placeOrder(`、`.transmit = True`、`reqGlobalCancel(` **只能**出现在 `restart/engine/src/ibkr_engine/trading/submit.py`。
- **受保护根目录文件**：严禁修改 `CLAUDE.md` 与 `.mcp.json`。
- **行数上限守门**：
  - `restart/engine/src/ibkr_engine/runtime.py` < 2100 行
  - `restart/engine/src/ibkr_engine/web/app.py` < 650 行
  - `restart/engine/src/ibkr_engine/web/static/desk.js` < 3100 行
- **前端样式与转义**：
  - 所有 JS `esc()` 必须委托 `window.DeskCore.esc` 或将 `'` 转义为 `&#39;`
  - `restart/engine/src/ibkr_engine/web/static/desk.css` 禁止 `font-size: 11px` / `12px`，`font-size: 10px` 出现次数必须为 `1`
  - 新增静态 `.js` 文件须同步加入 `restart/engine/src/ibkr_engine/web/templates/dashboard.html` 与 `restart/engine/tests/test_structural_unification.py` 的 `node --check` 列表

## 2. 后端核心分层（`restart/engine/src/ibkr_engine/`）

### 2.1 引擎与下单安全层
- `restart/engine/src/ibkr_engine/runtime.py`：主引擎生命周期、风控状态机、连接重连与各子域代理方法
- `restart/engine/src/ibkr_engine/engine_snapshot.py`：Web 面板快照组装（持仓、挂单、成交、盈亏、告警）
- `restart/engine/src/ibkr_engine/engine_order_ticket.py`：正股/期权下单上下文、期权链 T 型报价、预览与提交编排
- `restart/engine/src/ibkr_engine/option_range_pricer.py`：股票日内高低点驱动的 BS IV 反解、路径概率与 Call/Put 净收益选优纯算法
- `restart/engine/src/ibkr_engine/engine_options_range.py`：日内高低点期权扫链、5 分钟方案缓存与预览/防重防偏离安全编排
- `restart/engine/src/ibkr_engine/order_ticket.py`：纯函数下单校验（价差、tick 取整、括号/OCA、平仓可平数量、条件单）
- `restart/engine/src/ibkr_engine/order_preview.py`：`OrderPreviewStore` 单次预览摘要锁（防 TOCTOU / 重放 / 过期）+ 同源与 `X-CSRF-Token` 守卫
- `restart/engine/src/ibkr_engine/order_history_store.py`：IB 回调时域差分记录（`order_change_log`）+ 4 源时间线与历史归档查询
- `restart/engine/src/ibkr_engine/trading/submit.py`：唯一允许调用 `placeOrder` / `reqGlobalCancel` / 改撤单提交模块
- `restart/engine/src/ibkr_engine/trading/confirm_token.py`：一次性确认令牌签发与消费
- `restart/engine/src/ibkr_engine/state_machine.py` & `restart/engine/src/ibkr_engine/db.py`：草稿状态机与 SQLite 持久化表（`drafts`, `draft_transitions`, `submit_log`, `order_change_log`, `observed_executions`, `fill_notices`, `alarm_notices`, `panel_audit`, `daily_nav`, `daily_reports`）

### 2.2 IB 接口与行情池（`restart/engine/src/ibkr_engine/ib/`）
- `restart/engine/src/ibkr_engine/ib/safe_client.py`：`SafeBroker` 只读包装（物理拦截 `placeOrder` / 写方法）
- `restart/engine/src/ibkr_engine/ib/ibapi_session.py`：`IbapiBroker`（报价、持仓、委托回调、期权合约解析与双行情池、逐笔成交 `tickByTickAllLast` + 回补）
- `restart/engine/src/ibkr_engine/ib/fake.py`：`FakeBroker` 隔离测试与沙箱桩实现
- `restart/engine/src/ibkr_engine/picks_market.py`：行情池切换规划、逐笔买卖方向推断（仅实时 <1s BBO）、错码过滤（含 `10190`）

### 2.3 Web 路由与页面目录（`restart/engine/src/ibkr_engine/web/`）
- `restart/engine/src/ibkr_engine/web/app.py`：FastAPI 工厂、静态 no-cache 中间件、核心 HTML / `/actions/*` 路由
- `restart/engine/src/ibkr_engine/web/routes_desk.py`：选股、详情、逐笔、统一表格、受控下单 `/api/order-ticket/*`、期权链 `/api/options/*`、挂单追溯 `/api/orders/history|archive`
- `restart/engine/src/ibkr_engine/web/routes_options.py`：日内高低点选优 `/api/options/range-pricer` 与受保护预览 `/api/options/range-preview`
- `restart/engine/src/ibkr_engine/web/routes_ai.py`：`/api/ai/status`、`/api/ai/stream`、`/api/ai/live-ws`、`/api/ai/act`、`/api/ai/confirm-proposal`
- `restart/engine/src/ibkr_engine/web/routes_ledger.py` & `restart/engine/src/ibkr_engine/web/routes_traders.py`：账本归因、操作报告、配对改配

### 2.4 AI 副驾与本地模型
- `restart/engine/src/ibkr_engine/ai_router.py`：Auto 确定性智能路由器（≤60 字简单只读/导航走本地 6 工具白名单，交易/期权/分析/多意图锁云端并支持无流式前降级回退）
- `restart/engine/src/ibkr_engine/mcp_readonly.py`：17 个工具（9 只读含 `option_chain_lookup` 与 `option_range_strategy` + 8 受控动作含 `prepare_order_preview`）
- `restart/engine/src/ibkr_engine/ai_actions.py`：`AIActionBroker` 短期运行令牌与前端事件派发（绝不返回 `confirm_token`）
- `restart/engine/src/ibkr_engine/codex_ai.py`：本机 ChatGPT Codex CLI 流式桥接
- `restart/engine/src/ibkr_engine/gemini_live.py`：Google Gemini REST & Live WebSocket 双向语音桥接
- `restart/engine/src/ibkr_engine/local_llm.py` & `restart/engine/scripts/local_llm.sh`：本机 OpenAI 兼容 `llama-server` 客户端与启动脚本

## 3. 前端模块（`restart/engine/src/ibkr_engine/web/static/` & `templates/`）

- `restart/engine/src/ibkr_engine/web/templates/dashboard.html`：单页主体骨架与脚本加载顺序
- `restart/engine/src/ibkr_engine/web/static/desk-core.js`：全局 ESC 栈、`esc()` 与基础工具
- `restart/engine/src/ibkr_engine/web/static/desk-nav.js`：`position: fixed` 飞出菜单定位与导航快捷键绑定
- `restart/engine/src/ibkr_engine/web/static/desk-picks-data.js`：选股指标计算、列定义（`PICKS_SCHEMA`）与筛选状态
- `restart/engine/src/ibkr_engine/web/static/desk-longbridge.js`：长桥风格右侧详情（`逐笔` + `成交统计`、基本面、tab 按钮）
- `restart/engine/src/ibkr_engine/web/static/desk-chart.js`：分时/K 线交互图表（鼠标缩放、平移、时间轴）
- `restart/engine/src/ibkr_engine/web/static/desk-books-orders.js`：挂单多选状态筛选 pills、计数角标、历史归档视图与时间线抽屉
- `restart/engine/src/ibkr_engine/web/static/desk-books.js`：持仓、挂单列表引擎与右侧共享详情/下单抽屉联动
- `restart/engine/src/ibkr_engine/web/static/order-ticket.js` & `restart/engine/src/ibkr_engine/web/static/order-ticket-opt.js`：右侧统一交易票据（可切标的、待确认草稿选择器、显式「预览」按钮、`preview_id` 摘要绑定、AI 安全倒计时确认弹窗）
- `restart/engine/src/ibkr_engine/web/static/desk-range-pricer.js`：日内高低点期权策略卡片与受保护预览下单联动组件
- `restart/engine/src/ibkr_engine/web/static/ai-chat.js`：右侧 AI 副驾、模型切换（Gemini / Codex / 本地模型）与 `open_order_preview` 预览联动

## 4. 架构与操作手册（`docs/`）

- `docs/合天功能规格_WBS.md`：《合天全栈架构与业务操作规程 · 功能规格篇》（WBS × MECE 五层框架，模块 1 选股按「大盘高波」定稿）
- `docs/hetian-function-board.html`：纯离线功能架构看板（WBS × MECE 逐层确认）
- `docs/合天操作手册.md`：《合天全栈架构与业务操作规程 · 操作手册篇》（ArchiMate 8 模块 + AI 横切、三重锁与 8787/8788 隔离、逐页 SOP、快捷键与 FAQ）
- `docs/hetian-manual.html`：纯离线交互式网页版全规程（含 WBS 功能框架与操作 SOP、明暗主题、检索与一键复制命令）
- `docs/hetian-business-archimate.html`：ArchiMate 3.2 四层业务架构交互图（全景 / 纯业务 / AI 与安全纵深切换、节点点击追溯上下游）

## 5. 常用测试命令

```bash
for f in restart/engine/src/ibkr_engine/web/static/*.js; do node --check "$f" || exit 1; done
PYTHONPATH="$PWD/restart/engine/src" ~/code/ibkrAI/restart/engine/.venv/bin/pytest restart/engine/tests -q --tb=short
```
