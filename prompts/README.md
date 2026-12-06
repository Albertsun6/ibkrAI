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

## 待同步到线上的改动（下一次停用窗口一次做完）

磁盘副本此刻**故意**领先于线上 trigger。按运维铁律，改线上要先停用三条 routine、跑门禁探针确认 GATE_OK、改完复验再启用，所以改动先落仓库、攒到同一个窗口一次同步，不要分多次开窗口。

**2026-09-12 07:38–07:58 UTC 的窗口已同步过一轮**（四份提示全量同步、逐条 diff 验证一致、拒绝名单均为 10、三条 routine 已重新启用）。决策台账回填已随那一轮上线，不再是待同步项。下表只剩那一轮**之后**才写进仓库的改动。

| 文件 | 改了什么 | 对应缺口 |
|---|---|---|
| 四份提示全部 | 新增「维护窗口与告警分级」：设计时段内账户域降级＝1 档告警，时段外＝疑似维护、不告警 | IBKR 计划维护与真故障同形（2026-09-12 用户提出） |
| 四份提示全部 | 0d 的 sha256 要写死「哈希全名、字母序、每行一个」 | 两次探针分别哈希短名与全名，指纹不可比，0d 功能为零 |
| `routine-intraday.md` | 逐腿 IV 取值前先看 `option_midpoint_iv.isValid`，false 时丢弃 | 休市定格数据上该字段返回 −15.87 这种无意义值（2026-09-12 实测） |
| 四份提示全部 | 金丝雀加第四条断言：工具表只允许 IBKR 前缀 + 内置工具，出现其它 MCP server 要列出并判定 | 云端会话自带一个 github MCP server，现有三条断言只数 IBKR 工具，完全不核它 |
| `routine-premarket.md`、`routine-intraday.md`、`routine-close.md` | `last_run.json` 改约定 B：用 `scripts/update_last_run.py` 写 `tasks.<任务>`，禁止整文件覆盖，禁止再写顶层 `status` | #155 / #151。顶层 `failed` 仍是 2026-09-15 收盘，和后来的 `*_status: ok` 冲突 |

窗口当天的顺序：三条 routine `enabled=false` → 建 gate-probe trigger（模板见 `gate-probe-trigger.json`）→ run 探针确认 GATE_OK → 同步三条 trigger → 再 run 探针复验 → `enabled=true`。
同步完成后回来清空本表，并重跑一次 live-vs-repo diff 确认磁盘与线上一致。

