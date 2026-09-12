# routine 提示（版本化副本）

这三份是保存在 claude.ai routine 配置里的提示的副本。**routine 不读取本目录**：把文件内容整段粘进 routine 的 Instructions。改提示先改这里再同步过去，提交信息注明日期。

| 文件 | 触发 | 说明 |
|---|---|---|
| `routine-premarket.md` | 美东 08:30 工作日 | 账户摘要、隔夜变动、7 天内到期、大盘段、现存草稿 |
| `routine-intraday.md` | 美东 10:00–16:00 每小时工作日 | 当日盈亏、期权价内外与 IV 变化、缓冲、本小时新增草稿 |
| `routine-close.md` | 美东 16:30 工作日 | 成交对账、持仓快照、明日到期、收盘大盘段 |

注意：routine 的时间按你本地时区（香港，无夏令时）录入，美东有夏令时，**每年 3 月与 11 月切换时要改两次**。夏令时 10:00 ET = 22:00 HKT；冬令时 = 23:00 HKT。

connector 白名单（已对齐线上配置）：三条 routine **只挂 IBKR 一个 connector**。仓库访问走 `session_context.sources` 的 git_repository，不是 connector；
通知走 routine 内置的 `PushNotification`，也不是 connector。照旧版文档字面去配会多挂两个 connector，直接放大已实测的暴露面（Gmail 29 个工具含 send_message、内置 github MCP 58 个工具含 delete_file）。

改提示、仓库、环境之后要复查一次 connector 数量；这一步并进 USAGE.md 运维铁律 2 的「停用 → 跑门禁探针 → 启用」流程，不单独另起。

改完提示后的验收步骤：用 RemoteTrigger get 回读线上 trigger，与本目录的副本做 diff，必须一致。磁盘副本一旦落后于线上，所有基于副本的审计都是假的。

`routine-config.json`：正式 routine 的创建模板（含 S2 拒绝名单与 cron 两套时区）。三份提示已加入步骤 0 金丝雀。
