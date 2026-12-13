# ibkrAI（合天）专属优化画像（`ibkr_profile.md`）

> 本文件隔离 `ibkrAI` 项目的专属安全红线、架构门槛、前端审美标杆与验证命令，供 `project-optimize` 技能加载。

---

## 一、绝对安全与物理红线（触犯即 `P0` 阻断）

1. **唯一报单边界（对照 `restart/engine/tests/test_no_place_order.py` 三套精确白名单，静态扫描范围：`restart/engine/src/` 与 `tests/` 下 `.py` 文件）**：
   - `.transmit = True` / `transmit=True`：物理上**仅允许**出现在 `restart/engine/src/ibkr_engine/trading/submit.py`（连 `ib/fake.py` 与测试文件均禁止）。
   - `placeOrder(`：生产代码仅限 `trading/submit.py`（仅 `ib/fake.py` 抛错桩与 `test_no_place_order.py` 例外）。
   - `reqGlobalCancel(`：生产代码仅限 `trading/submit.py`（仅 `test_no_place_order.py`、`test_confirmed_submit.py`、`test_conditions_and_oca.py` 例外）。
2. **环境隔离**：
   - `8787` 为实盘守护服务（`com.fengge.ibkr-engine`），本机语音栈另含 `18081` 离线唤醒/ASR（`com.fengge.ibkr-local-stt`）与按需启用的 `18082` 固定意图模型（`com.fengge.ibkr-local-intent`）；浏览器巡检在 `8787` 上**绝对只读**，严禁点击提交、确认、改价或撤单；
   - 任何带交互写入的端到端试单/改撤验证必须使用独立目录与 `8788` 模拟盘/沙箱端口。
3. **受保护文件与 Routine 禁令**：
   - `.mcp.json` **永不进入本仓库**（存在即违规，防止未受控 MCP 工具绕过 S2 结构门）；严禁修改根目录 `CLAUDE.md`；
   - 本技能仅限人在场的本机交互会话使用，云端 routine 严禁调用任何写工具或修改 `docs/`、`rules/`、`.claude/`、`CLAUDE.md`；
   - 任何 AI 动作（`ai_actions.py` / `mcp_readonly.py`）必须经过 `OrderPreviewStore`（`preview_id` 防 TOCTOU/重放）与前端人工倒计时确认弹窗，绝不向模型暴露 `confirm_token`。
4. **前端与仓库脱敏守门**：全站 JS `esc()` 必须委托 `window.DeskCore.esc` 或转义单引号为 `&#39;`；CSV 导出须过公式注入转义；仓库内所有文本文件严禁写入个人本机家目录绝对路径（统一用 `~/` 或相对路径）、云端 Trigger/Session ID 或私人邮箱。

---

## 二、结构门禁与 AI 维护性热点（优先聚焦）

### 2.1 硬性自动化守门（来自 `test_structural_unification.py`）
- 索引同步与规则预算：`python3 scripts/code_index.py sync --check` 必须返回 0；`.agents/rules/*.md` 总行数 `< 160`
- 后端核心文件单向棘轮上限：`runtime.py < 2100`（当前棘轮 `< 1780`）、`web/app.py < 480`、`ib/ibapi_session.py < 1260`、`state_machine.py < 845`、`order_action_preview.py < 1685`，以及全量超千行后端模块均锁单向棘轮上限；`IbapiBroker.__bases__`（`≥ 8`）与 `Engine.__bases__`（`≥ 4`）均受动态 Mixin 防重名反射门禁守护
- 前端核心文件单向棘轮上限：`desk.js < 1390`、`order-ticket.js < 960`、`order-modal.js < 760`、`desk-table.js < 1155`、`ai-wake.js < 1350`，以及全量超千行前端模块（`list-table.js`、`desk-chart.js`、`desk-books.js`、`ai-chat.js`、`stock-detail.js` 等）均锁单向棘轮上限；同时受 `scripts/audit_ai_ui_coverage.py --check` 零未分类控件与 `FORBIDDEN_ORDER_JS_FILES` 禁挂 `data-ai-action` 硬门禁保护
- `restart/engine/src/ibkr_engine/web/static/desk.css` 禁止 `font-size: 11px`/`12px`，`font-size: 10px` 仅允许出现 `1` 次
- 首页主入口新增静态 `.js` 须同步加入 `dashboard.html` 与 `test_structural_unification.py` 的 `node --check` 列表；独立子页脚本与 AudioWorklet 按实际入口挂载，验收必须对 `web/static/*.js` 全量执行 `node --check`；所有 HTML 模板引用的 `/static/*` 文件必须在磁盘真实存在

### 2.2 AI 上下文过载文件拆解候选（超千行大文件优先用 `code_index.py outline` 局部切片，重构须先拍板方案）
- 后端：`ib/ibapi_options_pool.py`（~1915 行）、`voice_local_intent.py`（~1838 行）、`ib/detail_feed.py`（~1821 行）、`trader_reports.py`（~1766 行）、`runtime.py`（~1705 行）、`web/pages/lists.py`（~1653 行）、`order_ticket.py`（~1652 行）、`order_action_preview.py`（~1644 行）；注：`trading/submit.py`（~1933 行）受唯一报单物理隔离红线保护，不做拆分
- 前端：`list-table.js`（~2643 行）、`desk-chart.js`（~2201 行）、`desk-books.js`（~2114 行）、`ai-chat.js`（~1885 行）、`desk.js`（~1358 行）、`ai-wake.js`（~1331 行）、`stock-detail.js`（~1318 行）、`desk.css`（>3000 行）
- 文档索引：`.agents/CODE_MAP.md` 已由 `scripts/code_index.py sync` 自动维护并受 `pytest` 门禁守护；变更后同步核验 `TODO.md`、`docs/合天操作手册.md` 与 `docs/adr/README.md`。

---

## 三、前端页面、交互与视觉美学专项基准

### 3.1 对标标杆与设计语言
- 对标：**Longbridge Pro**、**TradingView**、**富途牛牛桌面端**、**Koyfin**。
- 审美基调：**专业克制交易台**——高信息密度而不杂乱、**5 套主题色板 Token（`desk-tokens.css` 单一真源）**统一、数值等宽右对齐（`tabular-nums`）、缺值统一 `--`、多空红绿语义一致、业务页面零解释性散文废话。

### 3.2 右侧浏览器 E2E 必测路由与细节清单
只读视觉/布局巡检可在只读模式（`IBKR_ENGINE_TRADING_ENABLED=false`）或独立临时目录 + 模拟盘/沙箱端口（如 `8788` 或临时空闲端口，使用 `FakeBroker`，设 `IBKR_ENGINE_LOAD_DOTENV=0` + `IBKR_ENGINE_PANEL_AUTH=token` 避免本机浏览器缺 Tailscale 头报 `403`）下执行；在 `8787` 实盘页面上**严禁点击任何提交、确认、改价、撤单或状态变更按钮**。指派 `browser` subagent 按以下清单逐页巡检（截图 + Console + Network 检查）：
1. **必覆盖路由**：`#positions`、`#picks`、`#screener`、`#orders`（活动委托/历史归档/成交明细三页签）、`#returns`（5 页签：`已实现`/`未实现`/`个股`/`成交明细`/`时段`，含 `#trades` 重定向兼容）、`#bookkeeping`、`#stock/IBKR`（或关注池标的）、`#news`、`#status`、`#help`、独立页 `/order-ticket?symbol=AAPL` + AI 副驾抽屉 & `Shift+T` 交易抽屉。
2. **多视口检验**：常规宽屏（`1280px+`）与偏窄分栏（如 `1100px` 下展开右详情或 AI 抽屉）。
3. **重点抓取视觉瑕疵**：
   - Console error / HTTP `>= 400` 静态资源或接口报错；
   - 按钮文字竖向折行或被截断、表格横向溢出时冻结列透底（须用不透明背景 Token）；
   - 长字段（如公司简况/合约描述）撑宽表格导致数字列挤出视口；
   - 多图网格与分栏拖拽后画布留白/裁切、周期按钮挤压、气泡/角标被顶栏裁剪；
   - 飞出菜单未随点击/切页收起或遮挡操作列、`Esc` LIFO 栈顺序错乱、IME 组字误触 `/`、`、` 快捷键。

---

## 四、统一验收命令（Phase 3 必跑）

```bash
# 1. JS 语法、索引同步与 UI 控件防漂移门禁
for f in restart/engine/src/ibkr_engine/web/static/*.js; do node --check "$f" || exit 1; done
python3 scripts/code_index.py sync --check
python3 scripts/audit_ai_ui_coverage.py --check  # 涉及 UI 控件变更时加跑 --e2e

# 2. 全量单测与结构门禁（0 失败）
PYTHONPATH="$PWD/restart/engine/src" ~/code/ibkrAI/restart/engine/.venv/bin/pytest restart/engine/tests -q --tb=short

# 3. 严格校验 .mcp.json 永不入库且 CLAUDE.md 零改动（含未跟踪、暂存区与分支提交，违例即非 0 退出）
test ! -e .mcp.json && test -z "$(git ls-files .mcp.json)" && test -z "$(git status --porcelain -- CLAUDE.md)" && git diff --quiet origin/main...HEAD -- CLAUDE.md
```
