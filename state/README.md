# state/

这个目录在 `main` 上只有占位。`last_run.json` 和 `positions-YYYY-MM-DD.json` 由 routine 写在 `claude/reports` 分支。

## last_run.json

约定 B：每个任务的结果在 `tasks.<任务名>`。`status` 是该任务最近一次尝试，`last_success` 是上次非 `failed` 的完成时间。

顶层 `status` / `missing` 作废。2026-09-15 收盘留下的顶层 `failed` 不代表 `intraday_news` 或 `intraday_range`。

字段表、写入命令、以及怎么处理 `claude/reports` 上的旧文件，见 [docs/last_run.md](../docs/last_run.md)。写入用 `scripts/update_last_run.py`。
