# 选股产物

本目录只放「美股选股四步法」的产出，按日期分夹：`restart/screening/<YYYY-MM-DD>/`。

流程见 [`../.claude/skills/us-stock-screening/SKILL.md`](../.claude/skills/us-stock-screening/SKILL.md)。一页摘要模板见 [`../.claude/skills/us-stock-screening/one-pager.md`](../.claude/skills/us-stock-screening/one-pager.md)。

这里不放密钥、账户号、token。名单是候选/自选，不是持仓，也不自动写入旧方案 `universe/core.csv`。

## 选股脚本

`picks/`：引擎「选股」页的生成脚本（issue #50：AI 产业链 15 只 + 分散底仓 15 只 + 峰哥关注栏），输出 `restart/engine/config/stock_picks.json`。用法见 [`picks/README.md`](picks/README.md)。
