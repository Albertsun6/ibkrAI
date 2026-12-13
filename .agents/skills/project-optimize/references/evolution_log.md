# `project-optimize` 技能自完善演进台账（`evolution_log.md`）

> 每次运行 `project-optimize` 结束后追加 1 条精简记录（≤ 5 行），持续沉淀新盲区、剔除误报并记录基线走势；条目超过 20 条时合并旧快照以防文件膨胀。

---

## 演进记录

### [2026-12-07] v1.0 技能初建（源于用户需求与多维最佳实践调研）
- **融合最佳实践**：结合 ISO/IEC 25010（维度完备）、GStack（角色并行对抗审稿）、Compound Engineering（防回退复利沉淀）、Superpowers（定量优先 + worktree 单主题闭环）与 Agent Skills 渐进式披露规范。
- **核心定制增强**：
  1. 将 **AI 维护友好度**升格为核心维度（监控 `>800`/`>1500` 行上下文超载文件、函数过长、类型覆盖率与索引/表格格式）。
  2. 显式纳入**前端交互、页面展示与视觉美学**（要求沙箱浏览器真机多视口实测，不空谈 CSS）。
  3. 实行**低风险隔离分支直改 + 高风险先报批**分级授权，并内建 Phase 4 自完善钩子。
- **待首轮体检校准项**：首次对 `ibkrAI` 跑全量 8 维审计后，记录各维初始评级与高误报规则校准结果。

### [2026-12-07] v1.1 首跑校准与 `/goal` 协同模式补充
- **误报剪枝**：首跑 `repo_pulse.py` 发现第三方 `vendor/ibapi-10.50.02` 与只读基准 `CLAUDE.md`/历史快照会污染“大文件拆分候选”与“文档漂移告警”，已剔除 `vendor` 并标出冻结基准/归档文档。
- **盲区补洞**：新增裸 `except:` 精确 `file:line` 定位；在 `SKILL.md` 补充 `/goal` 协同模式（先常规体检划定范围与验收门禁，再用 `/goal` 长程逐项清零）。

### [2026-12-07] v1.2 三模型联合评审加固（Gemini + Claude CLI + Codex CLI）
- **安全与门禁加固**：明确禁止云端 routine 调用、门禁仅允许单向收紧、维度 7 安全红线不可自豁免；将 `.mcp.json` 改为“存在即违规”+ `CLAUDE.md` 全态（未跟踪/暂存/分支提交）非 0 断言；拆分 `ibkr_profile.md` 三套报单白名单以精确对齐 `test_no_place_order.py`。
- **脚本精度修复（`repo_pulse.py`）**：脱敏 `summary.root` 消除 `USER_HOME_RE` 泄露；修复子目录 `--root` 热区空表（`git log --relative`）并按 `hotspot_score` 排序；排除 `docs/*.html` 离线手册与 `DeskCore.*` 薄封装误报；显式暴露 Python `SyntaxError` 位置；文档漂移覆盖 `docs/adr/*.md` 并改为仅计源码提交后排序截断。

### [2026-12-07] v1.3 通宵八维实战校准（`feat/overnight-optimize`）
- **误报剪枝（非安全维度 6）**：原规则将 `docs/adr/0001-local-engine-and-ib-gateway-runtime.md`~`0005-*.md` 标为 `⚠️` 文档漂移 → 新规则在 `repo_pulse.py` 与 `dimensions.md` 将编号 ADR 标为 `(ADR定稿)` 归档基准，仅对活索引 `docs/adr/README.md` 告警。
- **盲区补洞与沙箱避坑**：`repo_pulse.py` 新增「未标注 Python 函数 Top 5 文件」精准消缺视图；`ibkr_profile.md` 补充本地沙箱浏览器巡检免 `403` 组合参数（`IBKR_ENGINE_LOAD_DOTENV=0` + `IBKR_ENGINE_PANEL_AUTH=token` + `IBKR_ENGINE_TRADING_ENABLED=false`）。
- **实战基线走势**：全库 7 主题低风险原子优化一次过检（文档/死导入/类型标注/纯计算函数拆解/前端去重与 IME+Esc 栈/窄屏双主题 UI 修复/性能与 CSV 安全/单向收紧门禁），类型覆盖率提升且静态 JS 语法门禁扩至全量 36 文件。

### [2026-12-10] v2.0 升级十维 MECE、架构合理性拓扑与深度定量体检（吸纳行业标杆 + Claude/Codex 双审）
- **十维 MECE 重构（永久稳定标签 `D1 [ARCH]`~`D10 [SEC]`）**：将原 8 维升格为 10 维，深化 `D1 [ARCH]`（架构设计合理性五拷问），独立升格 `D2 [QUALITY]`、`D3 [DEPS]`、`D4 [CONSIST]`、`D5 [COMPLETE]`、`D6 [TEST]`、`D7 [DOC]`，并将安全不可自豁免锁定至稳定标签 `D10 [SEC]` 防编号漂移。
- **定量脚本 `repo_pulse.py` 深度升级（Python 3.9+ 零依赖）**：新增 7 大模块——Tarjan SCC 循环依赖与 `Ca×Ce` 耦合中枢/分层越权、控制流深嵌套与宽泛静默吞错、按子工程最近清单归属的幽灵/僵尸依赖扫描、CSS Token 与配置散落一致性、桩函数与 `/static/*` 双向孤儿、Churn 热区零测试映射与弱断言/sleep 扫描、状态感知活文档分桶与 Markdown 本地死链扫描；修复 `--root` 缺失时 `stderr` 绝对路径泄露与重名文件显示混淆。
- **跨项目复用**：同步抽取通用版至全局 `~/.agents/skills/project-optimize/`，仓库版保留 `ibkr_profile.md` 专属画像。

### [2026-12-10] v2.1 十维实战首跑证伪与四类静态假阳性剪枝（`project_health_inspection`）
- **四类误报剪枝（零触碰 `D10 [SEC]`）**：① `_max_control_depth` 原规则将平级 `elif` 链递归计深（`web/pages/lists.py:1341 _cell()` 误报 19 层）→ 新规则对单元素 `If.orelse` 保持同层；② `analyze_architecture` 原规则未跳过 `if TYPE_CHECKING:` 且对 `from pkg import submod` 建包根边（`ibkr_engine/__init__.py:12` 诱发 26 节点伪环）→ 新规则跳过 `TYPE_CHECKING` 并仅对子模块建边；③ `analyze_test_health` 原规则未穿透同文件断言 helper（`test_frontend_interaction_stability.py:662` 误报 7 处弱断言）→ 新规则先扫本地 `assert` helper 集合；④ `analyze_consistency` 原规则统计全部 CSS 变量（旧 `app.css` 误报 123 处）→ 新规则仅报设计系统前缀重声明与跨文件重复自定义属性。
- **回归保护与跨项目同步**：新增 `test_health_inspection_guards.py` 锁定上述 4 类 AST 精度回归，同步修复 `auto_updater.py`/`routes_diagnostics.py`/`routes_bookkeeping.py` 3 处 `panel_audit` 静默丢失及 3 处异步路由主循环阻塞。

### [2026-12-14] v2.2 `v1.28.0` 全栈十维体检与五类静态误报剪枝（`feat/project-optimize-hygiene`）
- **五类误报剪枝（零触碰 `D10 [SEC]`）**：① `analyze_architecture` 原规则将函数内延迟导入并入 SCC（诱发 9 个伪冷启动环）→ 新规则按 `top_full_imports` 仅对顶层导入计 SCC；② `analyze_python_ast` 原规则未识别纯 import `try...except Exception:`（`chat/cursor_client.py:89` 误报 `cursor_sdk` 幽灵依赖）→ 新规则增加 `_is_pure_import_try`；③ `_discover_vendor_modules` 原规则仅扫根 `vendor/`（`scripts/verify_readonly.py:78` 误报 `ibapi`）→ 新规则扩展至子工程 `*/vendor` 与 `*/*/vendor`；④ `analyze_consistency` 原规则把跨归档子工程 `app.css` 普通变量计入 Token 重声明 → 新规则仅报设计系统前缀 `ds_prefix_re`；⑤ `_adr_is_settled` 原规则前 30 行无锚点子串匹配 `"draft"`（`docs/adr/0022:26` 正文 `manage_draft` 误报活文档漂移）→ 新规则锚定 `status:`/`状态:` 元数据行。
- **回归保护与跨项目同步**：在 `test_structural_unification.py` 新增顶层零循环导入与禁错 `meta[name="csrf-token"]` 门禁，在 `test_health_inspection_guards.py` 补齐 5 类误报剪枝与 `/api/options/range-pricer`、`/api/ai/act` 非阻塞断言，同步更新 `~/.agents/skills/project-optimize/scripts/repo_pulse.py`。
