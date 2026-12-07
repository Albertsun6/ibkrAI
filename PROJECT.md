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
- **状态（2026-12-07 更新）**：已对齐 `origin/main` 最新提交 `a551b66`+（PR `#233`–`#243` 及 PR `#2`–`#23` 已全部合入，`ADR-0001`–`ADR-0012` 完整归档，GitHub Open Issues 已清零）。现行系统通过本机 `launchd`（`com.fengge.ibkr-engine`）常驻运行在 `http://127.0.0.1:8787`（live 模式，连 IB Gateway `4001`）；如需模拟盘试单，按手册以独立目录 `~/.ibkr-engine-paper` 与端口 `8788` 启动，绝不污染 `8787`。已完整落地「大盘高波」选股引擎、美股 `23×5` 与 API 协议漂移自愈（`ADR-0010`）、IB Gateway 防死锁四层加固（`ADR-0011`）、只读面板 WebSocket Hub 与零轮询期权（`ADR-0012`）、选股/持仓/筛选器/账本统一 `DeskTable` 引擎、Range Pricer v2、本机回环语音下单（`ADR-0009`）、单/双附带括号单与全生命周期挂单归档、三栏交易账本与 Flex 追平、SEC 结构化投研档案、专业分级消息中心、底部悬浮 AI 副驾及 `project-optimize` 八维体检技能。
- **操作与架构文档**：
  - 完整操作与运维手册：[docs/合天操作手册.md](docs/合天操作手册.md) · [离线交互式网页手册](docs/hetian-manual.html)
  - 业务架构、ADR 与现行架构：[ADR 架构决策索引](docs/adr/README.md) · [ArchiMate 3.2 业务架构图](docs/hetian-business-archimate.html) · [现行架构说明](docs/现行架构.md)
  - 全量实测与异构评审报告：[docs/reviews/合天全量评测与异构评审报告_2026-12-04.md](docs/reviews/合天全量评测与异构评审报告_2026-12-04.md)
  - 旧计划书 `restart/plan-v1.16.md` 与 `restart/macbook-kit/` 已归档（已被现行合天架构与《合天操作手册》覆盖，不再重写 v1.16）。
- **待峰哥定的事**（完整待办与剩余 8 条 Open Issues 对账见 [TODO.md](TODO.md)）：
  - 首批真实挂单草稿规则（`restart/engine/config/order_rules.yaml` 目前 `rules: []` 空跑中，对应 `#18`）
  - 外部主动推送是否启用 Telegram、新 IBKR 账号后是否启用 IBC 自动重登，以及合天何时迁往办公室 Mac mini（对应 `#69`）
  - 历史遗留去留：`#27` 例程日志挂载去留、「找三十只股票」及旧方案 P1 回写 / 9-16 旧 routine 排查是否归档

## B. 找三十只股票

- **来源**：峰哥 2026-10-02 18:50 交代
- **负责人**：炒股小助（是否交股票小金执行待定）
- **状态**：未开始
- **执行流程**：见 [`restart/.claude/skills/us-stock-screening/SKILL.md`](restart/.claude/skills/us-stock-screening/SKILL.md)
- **待办**：
  - [ ] 等峰哥定下市场、方向、用途后开始
- **待峰哥定的事**：
  - 市场：
  - 方向：
  - 用途：

## C. ibkrAI 旧方案

- **位置**：仓库根目录现有路径，保持原位（云端 routine clone `main` 后会读这些路径）：`CLAUDE.md`、`USAGE.md`、`.claude/`、`prompts/`、`universe/`、`rules/`、`state/`、`reports/`、`tests/`、`decisions/`、`docs/`、`操作指令/`、`.gitignore`，以及 `claude/reports` 分支。
- **负责人**：炒股小助
- **状态**：旧的盘前 / 盘中 / 收盘巡检自 2026-09-16 04:40（香港时间）起没有新文件。`claude/reports` 并未整支停更：2026-10-05 仍有盘中新闻与区间日报，账户读取走合天 `/assistant/v1`。「引擎未提交 / 报告停更」不再当作现状。
- **待办**：
  - [ ] P1 文档回写（方案已备，待峰哥拍板）
  - [ ] 查明旧盘前 / 盘中 / 收盘 routine 自 2026-09-16 起无新文件的原因（需峰哥在 claude.ai routines 页查看）
- **待峰哥定的事**：
  - P1 文档回写方案是否执行
- **铁律**：不下单、不动账户、Cursor 侧不授权 IBKR MCP。
