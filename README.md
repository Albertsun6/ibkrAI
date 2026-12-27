# IBKR AI

本仓库是 IBKR AI 项目的总仓库。2026-10-03 起，所有炒股策略项目并入这里，分成两个区。项目台账见 [PROJECT.md](PROJECT.md)，待办见 [TODO.md](TODO.md)。

## 现行系统（合天）

正在跑的是 [`restart/engine`](restart/engine/README.md)（合天）。一页说明见 [docs/现行架构.md](docs/现行架构.md)，完整操作手册见 [docs/合天操作手册.md](docs/合天操作手册.md)，架构决策索引见 [docs/adr/README.md](docs/adr/README.md)（`ADR-0001`–`ADR-0035`，当前版本 `v1.33.2`）。

- 本机 IB Gateway，实盘端口约 **4001**；面板只绑 `127.0.0.1:8787`；本机唤醒守护只绑 `127.0.0.1:18081`（默认 `IBKR_LOCAL_STT_KWS_ONLY=1` 离线 KWS，配合云端流式转写快车道 `ADR-0029`/`ADR-0030`/`ADR-0031`，原 `18082` 本地意图侧车默认退役）。
- 外部「炒股小助」与云端 `claude/reports` 巡检已停用退役，现行 `defaults/engine.yaml` 默认 `assistant.enabled: false` 关闭 `/assistant/v1` 外部助手入口（请求返回 `403`）。Cursor 侧 IBKR MCP 不用于读这份账户。
- **默认不调用 `placeOrder`。** 只有环境变量 `IBKR_ENGINE_TRADING_ENABLED` 为 `1` / `true` / `yes` / `on`、本次确认已武装守卫、并且 Gateway 未勾选 Read-Only API 时，才会调用原来的 `placeOrder`。`defaults/engine.yaml` 的 `trading.enabled` 加载器不读。

`docs/架构决策_2026-09-11.md` 里「不跑 Gateway」已退役（文件保留，文首有横幅）。`restart/macbook-kit` 已归档，不是部署目标。

## 两个区

### 旧方案（原位保留）

Claude 云端 routine + IBKR 官方 MCP 只读巡检，加随问面 skill F2–F7。下面这些顶层路径都属于旧方案，**保持原位、不移动、不改名**，因为云端 routine clone `main` 后直接读这些路径，挪走会让巡检失效：

- `CLAUDE.md`、`USAGE.md`、`.gitignore`
- `.claude/`（根目录的 skill）
- `prompts/`、`universe/`、`rules/`、`state/`、`reports/`、`tests/`、`decisions/`、`docs/`、`操作指令/`
- `claude/reports` 分支（routine 产出）
- 仓库不放 `.mcp.json` 的规定不变

旧方案原来的说明保留在本文件下半部分（「ibkrAI · 个人 AI 辅助美股交易（IBKR）」一节起）。

### 重启版（`restart/`）

原名「AI 辅助炒股（重启）」的美股监控方案。现行运行的是 [`restart/engine`](restart/engine/README.md)（合天）。计划书、调研、起步包和已归档的 MacBook 改造版也在 [`restart/`](restart/README.md) 下面。说明见 [restart/README.md](restart/README.md)。

---

# ibkrAI · 个人 AI 辅助美股交易（IBKR）

> 本节是 2026-09-11 旧方案原文，给仍 clone `main`、按这些路径读规则的 routine 留档。「只用官方 MCP、不跑 Gateway」已退役。合天的报单口径见上文「现行系统」：默认不调用 `placeOrder`，三把条件同时成立才会调用。

架构与功能的当时记录见 [docs/架构决策_2026-09-11.md](docs/架构决策_2026-09-11.md) 与 [docs/功能规格_v1_2026-09-11.md](docs/功能规格_v1_2026-09-11.md)。

旧方案一句话（已退役，勿当现行）：只用 IBKR 官方 MCP connector 接账户；云端 routine 做只读巡检并把报告推到 `claude/reports` 分支；随问面（手机 claude.ai、本机 Claude Code）做分析与起草。下单是否发生以合天 `trading/submit.py` 为准，不按这句判断。

## 目录

| 目录 | 用途 | 谁写 |
|---|---|---|
| `docs/` | 架构与规格决策 | 人 |
| `prompts/` | 三条 routine 的保存提示的版本化副本（routine 不读取本目录） | 人 |
| `.claude/skills/` | 随问面的六个 skill：F2 单标的、F3 选股、F4 大盘、F5 期权组合、F6 持仓动作、F7 账户层 | 人 |
| `universe/` | 选股候选池与常用合约 ID | 人 |
| `rules/` | v1 为空，规则以后加 | 人 |
| `reports/` | routine 产出的巡检报告（`claude/reports` 分支） | routine |
| `state/` | 持仓快照与 `last_run.json`（`claude/reports` 分支）。字段约定 B 见 [docs/last_run.md](docs/last_run.md) | routine |
| `tests/` | 上线前 9 条实测断言与结果 | 人 + 会话 |

## 分支约定

- `main`：受保护；只放人写的内容。
- `claude/reports`：routine 唯一可写分支；报告与状态按日期分文件，不覆盖。

## 许可证

[GPL-3.0](LICENSE)。
