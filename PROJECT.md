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
- **状态（2026-12-31 更新）**：当前版本看仓库根目录 `VERSION`，决策看 `docs/adr/`。现行系统通过本机 `launchd` 运行：主引擎 `com.fengge.ibkr-engine` 常驻 `http://127.0.0.1:8787`（实盘，连 IB Gateway `4001`；能下单，每笔由人确认，自动交易按用户启动的计划执行，见 `ADR-0038`、`ADR-0041`–`ADR-0043`），轻量唤醒守护 `com.fengge.ibkr-local-stt` 默认以 KWS-only 模式常驻 `127.0.0.1:18081`（配合云端流式转写快车道 `ADR-0029`/`ADR-0030`/`ADR-0031`；原 `18082` 本地意图侧车默认退役，按需回退）；模拟盘试单须经 `scripts/run-paper.sh` 以独立目录 `~/.ibkr-engine-paper` 与端口 `8788`（连 `4002`，代码级硬禁 Flex）启动，绝不污染 `8787`。完整功能清单与版本演进见 [功能规格书 WBS](docs/合天功能规格_WBS.md) 与 [CHANGELOG.md](CHANGELOG.md)。
- **操作与架构文档**：
  - 功能规格与操作手册：[功能规格书 WBS](docs/合天功能规格_WBS.md) · [合天操作手册](docs/合天操作手册.md) · [离线交互式网页规程（单源自动构建）](docs/hetian-manual.html)
  - 业务架构、ADR 与现行架构：[ADR 架构决策索引](docs/adr/README.md) · [ArchiMate 3.2 业务架构图](docs/hetian-business-archimate.html) · [现行架构说明](docs/现行架构.md) · [版本变更日志](CHANGELOG.md)
  - 全量实测与异构评审报告：[docs/reviews/合天全量评测与异构评审报告_2026-12-04.md](docs/reviews/合天全量评测与异构评审报告_2026-12-04.md)
  - 旧计划书 `restart/plan-v1.16.md` 与 `restart/macbook-kit/` 已归档（已被现行合天架构与《合天操作手册》覆盖，不再重写 v1.16）。
- **现行待办与拍板追踪**：统一以 [TODO.md](TODO.md) 为单一真相源（2026-12-07 已拍板归档 `#27` 并入 `#18` 挂单模板、维持 MacBook `launchd` 常驻、作废 `#50` 低波底仓并归档「找三十只股票」及 2026-09 旧 routine 遗留项）。

## B. 找三十只股票（已归档）

- **状态**：已于 2026-12-07 峰哥确认取消并归档（见 [TODO.md](TODO.md) 第 3 节；选股演进统一收敛至模块 1 大盘高波与全市场百亿双轨扫描）。

## C. ibkrAI 旧方案（只读保留路径）

- **位置**：仓库根目录现有路径，保持原位（云端 routine clone `main` 后会读这些路径）：`CLAUDE.md`、`USAGE.md`、`.claude/`、`prompts/`、`universe/`、`rules/`、`state/`、`reports/`、`tests/`、`decisions/`、`docs/`、`操作指令/`、`.gitignore`，以及 `claude/reports` 分支。
- **负责人**：炒股小助
- **状态**：外部「炒股小助」与云端 `claude/reports` 巡检已于 2026-12-19 停用退役（远端 `claude/reports` 已删除并由 GitHub Ruleset 硬阻断重建，`spcx open monitor` 已停用，合天本机 `/assistant/v1` 默认 `assistant.enabled: false` 返回 `403`）；现行待办统一在 [TODO.md](TODO.md) 跟踪。
- **铁律**：不下单、不动账户、Cursor 侧不授权 IBKR MCP。
