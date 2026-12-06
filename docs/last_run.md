# state/last_run.json 字段约定

约定 B，2026-10-05。跟踪 #155 / #151。

`state/last_run.json` 只在 `claude/reports` 分支。`main` 上这份说明和 `scripts/update_last_run.py` 规定以后怎么写、怎么读。

## 读哪一格

每个任务自己一条记录，放在 `tasks.<任务名>`。任务名用小写加下划线，和现有键一致：`premarket`、`intraday`、`close`、`premarket_news`、`intraday_news`、`intraday_range`、`spcx_open_monitor`（Actions 例程，#162）。

| 字段 | 含义 |
|---|---|
| `tasks.<任务>.status` | 该任务**最近一次尝试**的结果。常见值 `ok`、`failed`，也可以是 `ok_partial_edgar` 这种带原因的部分完成。 |
| `tasks.<任务>.last_attempt` | 最近一次尝试的 UTC 时间。 |
| `tasks.<任务>.last_success` | 最近一次不是 `failed` 的完成时间。失败不改这个时间。 |
| `tasks.<任务>.missing` | 最近一次尝试的缺失项。没有缺失就是 `[]`。 |
| `tasks.<任务>.previous_success` | 同一次运行先写成成功、随后因 push 失败退回时用的上一个成功时间。看「上次做成」用 `last_success`。 |

没有 `status` 就是当时没记下结果。不要补成 `ok`。

平铺键是镜像，给还在读旧字段的报告用：

| 平铺键 | 等于 |
|---|---|
| `<任务>` | `last_success`（没有成功过就没有这个键） |
| `<任务>_status` | 最近一次尝试的 `status` |
| `last_attempt_<任务>` | `last_attempt` |
| `last_attempt_<任务>_status` | 最近一次尝试的 `status` |
| `<任务>_missing` | `missing` |

`<任务>` 的时间和 `<任务>_status` 可以不是同一次运行：时间停在上次成功，状态已经是后来的 `failed`。对不上时以 `tasks` 里的两个时间为准。

`intraday_runs`、`intraday_expected`、`intraday_news_sources` 这类是任务附带的事实，留在顶层。它们不是总状态。新闻任务已经在用的 `<任务>_failed` 也留在顶层；migrate 时若 `tasks.<任务>.missing` 还空着，会把非空的 `<任务>_failed` 抄进去。

## 顶层 status 作废

顶层 `status` 和顶层 `missing` 不再使用。写入脚本每次都会删掉这两个键。

2026-09-15 收盘缺 VIX，当时把顶层写成了 `status: failed`。之后 `intraday_news`、`intraday_range`、`premarket_news` 只写了自己的 `*_status: ok`，没有动顶层。读顶层的人会把 10 月 5 日判成失败，读任务字段的人会判成成功。任务字段才是那次运行的结果。

## 写入

只许用 `scripts/update_last_run.py` 合并，禁止用只含本次任务的对象覆盖整个文件。

```bash
git fetch origin main
git show origin/main:scripts/update_last_run.py > /tmp/update_last_run.py
python3 /tmp/update_last_run.py --file state/last_run.json \
  --task intraday_news --status ok --at "2026-10-05T14:36:00Z"
```

失败时 `--status failed`，缺失项用可重复的 `--missing`。`failed` 不推进 `last_success`。push 退出码非 0 时，用**同一次**的 `--at` 再跑一遍 `--status failed`，脚本把刚才推进的成功时间退回去。

收盘的份数用 `--extra`，不要写进 `status`：

```bash
python3 /tmp/update_last_run.py --file state/last_run.json \
  --task close --status ok --at "2026-10-06T20:30:00Z" \
  --extra '{"intraday_runs":7,"intraday_expected":7}'
```

`--extra` 拒绝 `status`、`missing`、`tasks`。

routine 切到 `claude/reports` 之后工作区里通常没有这份脚本。`git show origin/main:scripts/update_last_run.py` 从 `main` 取出再跑。脚本还没进 `main` 时，按下面四条手写合并，效果与脚本相同：

1. 读入原文件，按键合并。
2. 只改 `tasks.<本任务>` 和上表里的平铺镜像。
3. `failed` 不推进 `<任务>` / `last_success`。
4. 删掉顶层 `status` 和顶层 `missing`。不改其它任务的键。

## 已有文件

`claude/reports` 上的 `state/last_run.json` 不在本 PR 里改，也不要 force-push 那个分支。

下一次 routine 用上面的命令写入时，脚本会先做 migrate：按任务名把旧顶层 `missing` 收进对应的 `tasks.<任务>.missing`（现有那条以 `close ` 开头，进入 `tasks.close`），然后删掉顶层 `status` 和顶层 `missing`。不要把顶层 `status` 改成 `ok` 就算修完。

想在下次 routine 之前改那份文件：从 `origin/claude/reports` 快进，只提交 `state/last_run.json`。

```bash
git fetch origin main
git show origin/main:scripts/update_last_run.py > /tmp/update_last_run.py
python3 /tmp/update_last_run.py --migrate --file state/last_run.json
```
