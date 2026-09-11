# ibkrAI · 个人 AI 辅助美股交易（IBKR）

架构与功能见 [docs/架构决策_2026-09-11.md](docs/架构决策_2026-09-11.md) 与 [docs/功能规格_v1_2026-09-11.md](docs/功能规格_v1_2026-09-11.md)。

一句话：只用 IBKR 官方 MCP connector 接账户，下单永远由本人在 IBKR 审批；云端 routine 做只读巡检并把报告推到 `claude/reports` 分支；随问面（手机 claude.ai、本机 Claude Code）做分析与起草。

## 目录

| 目录 | 用途 | 谁写 |
|---|---|---|
| `docs/` | 架构与规格决策 | 人 |
| `prompts/` | 三条 routine 的保存提示的版本化副本（routine 不读取本目录） | 人 |
| `.claude/skills/` | 随问面的分析 skill（F2 单标的、F4 大盘） | 人 |
| `universe/` | 选股候选池与常用合约 ID | 人 |
| `rules/` | v1 为空，规则以后加 | 人 |
| `reports/` | routine 产出的巡检报告（`claude/reports` 分支） | routine |
| `state/` | 持仓快照与 `last_run.json`（`claude/reports` 分支） | routine |
| `tests/` | 上线前 9 条实测断言与结果 | 人 + 会话 |

## 分支约定

- `main`：受保护；只放人写的内容。
- `claude/reports`：routine 唯一可写分支；报告与状态按日期分文件，不覆盖。
