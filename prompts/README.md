# routine 提示（版本化副本）

这三份是保存在 claude.ai routine 配置里的提示的副本。**routine 不读取本目录**：把文件内容整段粘进 routine 的 Instructions。改提示先改这里再同步过去，提交信息注明日期。

| 文件 | 触发 | 说明 |
|---|---|---|
| `routine-premarket.md` | 美东 08:30 工作日 | 账户摘要、隔夜变动、7 天内到期、大盘段、现存草稿 |
| `routine-intraday.md` | 美东 10:00–16:00 每小时工作日 | 当日盈亏、期权价内外与 IV 变化、缓冲、本小时新增草稿 |
| `routine-close.md` | 美东 16:30 工作日 | 成交对账、持仓快照、明日到期、收盘大盘段 |

注意：routine 的时间按你本地时区（香港，无夏令时）录入，美东有夏令时，**每年 3 月与 11 月切换时要改两次**。夏令时 10:00 ET = 22:00 HKT；冬令时 = 23:00 HKT。

connector 白名单：三条 routine 只保留 IBKR、GitHub（仓库访问）、一个通知 connector（若 6.4 测通）。其余逐项移除；改提示、仓库、环境后复查一次。

`routine-config.json`：正式 routine 的创建模板（含 S2 拒绝名单与 cron 两套时区）。三份提示已加入步骤 0 金丝雀。
