# IBKR AI 项目台账

- 项目名：IBKR AI
- 项目负责人：炒股小助（2026-10-03 起直接向峰哥汇报）
- 依据：2026-10-03 峰哥决定把所有炒股策略项目并入本仓库 `Albertsun6/ibkrAI`
- 铁律（全项目适用）：不下单、不动账户、Cursor 侧不授权 IBKR MCP。
- 铁律：合天面板业务页不加说明文案；说明只放帮助文档（见 `restart/engine/docs-pages.md`）。
- 统一任务清单（单一真相源）见 [TODO.md](TODO.md)。
- 合天 logo 定稿（峰哥 2026-10-05 选定 B 方案）见 [restart/brand/README.md](restart/brand/README.md)。

---

## A. AI 辅助炒股重启版（合天美股监控与投研工作台）

- **位置**：[`restart/engine`](restart/engine/README.md)（2026-12-03 已完整迁移至 `~/code/ibkrAI`）
- **负责人**：炒股小助
- **状态（2026-12-13 更新）**：已对齐基线版本 **`v1.28.0`**（PR `#233`–`#243` 及 PR `#2`–`#99` 已全部合入，`ADR-0001`–`ADR-0025` 完整归档，GitHub Open Issues 已清零）。现行系统通过本机 `launchd` 运行：主引擎 `com.fengge.ibkr-engine` 常驻 `http://127.0.0.1:8787`（live 模式，连 IB Gateway `4001`），本机语音栈由 `local_ai_stack.sh` 管理 `com.fengge.ibkr-local-stt`（`127.0.0.1:18081`，离线唤醒/ASR，`ADR-0023`）与按需启用的 `com.fengge.ibkr-local-intent`（`127.0.0.1:18082`，固定语音意图模型）；如需模拟盘试单，按手册以独立目录 `~/.ibkr-engine-paper` 与端口 `8788` 启动，绝不污染 `8787`。已完整落地全站非下单界面声明式注册总线 `ui_control`（20 项幂等动作）与 `--check/--e2e` 防漂移门禁（`ADR-0025`，三期暂缓）、报告/历史/记账「三并二」信息架构收敛与 10 表 `DeskTable` + 5 套主题色板（`ADR-0024`）、本机「旺财旺财」离线唤醒（`ADR-0023`）、统一委托预览与本地 AI 26 工具按域裁剪（全站 27 项受控工具，`ADR-0022`）、新闻全文分块神经 TTS 与 Gemini 情绪归因（`ADR-0021`）、47 只核心标的 SEC 结构化档案、全链路版本管理与自动快进升级回滚（`ADR-0018`）、公共 UI 组件库 `DeskUI`（`ADR-0019`）、实时股市突发新闻分级预警（`ADR-0020`）、TWS 手动单单笔受控绑定改撤（`ADR-0015`–`ADR-0017`）、全市场百亿高波双轨扫描与 45 只新版主池（`ADR-0014`）、美股 `23×5` 与 API 协议漂移自愈（`ADR-0010`）、IB Gateway 防死锁四层加固（`ADR-0011`）、只读面板 WebSocket Hub 与期权链真值目录（`ADR-0012` / `ADR-0013`）、全线 Gemini 4 悬浮 AI 副驾（`ADR-0004`–`ADR-0009`）及 `project-optimize` v2.1 十维 MECE 体检技能。
- **操作与架构文档**：
  - 完整操作与运维手册：[docs/合天操作手册.md](docs/合天操作手册.md) · [离线交互式网页手册](docs/hetian-manual.html)
  - 业务架构、ADR 与现行架构：[ADR 架构决策索引](docs/adr/README.md) · [ArchiMate 3.2 业务架构图](docs/hetian-business-archimate.html) · [现行架构说明](docs/现行架构.md) · [版本变更日志](CHANGELOG.md)
  - 全量实测与异构评审报告：[docs/reviews/合天全量评测与异构评审报告_2026-12-04.md](docs/reviews/合天全量评测与异构评审报告_2026-12-04.md)
  - 旧计划书 `restart/plan-v1.16.md` 与 `restart/macbook-kit/` 已归档（已被现行合天架构与《合天操作手册》覆盖，不再重写 v1.16）。
- **现行待办与拍板追踪**：统一以 [TODO.md](TODO.md) 为单一真相源（2026-12-07 已拍板归档 `#27` 并入 `#18` 挂单模板、维持 MacBook `launchd` 常驻、作废 `#50` 低波底仓并归档「找三十只股票」及 2026-09 旧 routine 遗留项）。

## B. 找三十只股票（已归档）

- **状态**：已于 2026-12-07 峰哥确认取消并归档（见 [TODO.md](TODO.md) 第 3 节；选股演进统一收敛至模块 1 大盘高波与全市场百亿双轨扫描）。

## C. ibkrAI 旧方案（只读保留路径）

- **位置**：仓库根目录现有路径，保持原位（云端 routine clone `main` 后会读这些路径）：`CLAUDE.md`、`USAGE.md`、`.claude/`、`prompts/`、`universe/`、`rules/`、`state/`、`reports/`、`tests/`、`decisions/`、`docs/`、`操作指令/`、`.gitignore`，以及 `claude/reports` 分支。
- **负责人**：炒股小助
- **状态**：2026-09 旧盘前/盘中/收盘 routine 遗留排查与 P1 回写已于 2026-12-07 归档销账；现行待办统一在 [TODO.md](TODO.md) 跟踪。
- **铁律**：不下单、不动账户、Cursor 侧不授权 IBKR MCP。
