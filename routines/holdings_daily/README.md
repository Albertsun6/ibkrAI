# 持仓区间日报与新闻

只读。算收盘后的 ATR 区间，并收公开 RSS（可选 Finnhub）。不下单，不读 `.env`，不把钥匙写进仓库。

旧的「持仓区间日报与新闻」是云端例程里的一段模型会话，仓库里没有对应脚本，也没有 GitHub Actions。会话在工具报错时会直接停掉，连「巡检失败」稿都不推。

## 2026-10-09 两次失败

`claude/reports` 上没有 `reports/2026-10-09/`。最近两次例程时间是 2026-10-09 04:26 和 05:56（香港时间），都没有新提交。

上一份写出来的区间日报是 `reports/2026-10-08/intraday-range.md`（运行 2026-10-08 05:04 HKT）。标题已经是「巡检失败（部分）」：

- MacBook 离线，Grok Bot 桌面端没连上
- `GET /assistant/v1/positions` 这次读不到
- Mac mini 上的引擎在线，但没连上 Gateway（`connected=false`）
- 持仓股数沿用更早的快照

`state/last_run.json` 里 `last_attempt_intraday_range` 停在 `2026-10-07T21:04:50Z`，状态 `failed_partial_macbook_offline_carryover`。10-09 早上这两次没有把失败写回去。

本仓库改不了例程页面上的提示词和定时。脚本保证：Yahoo、RSS、持仓任何一路失败，仍然写出报告，并按 `scripts/update_last_run.py` 的约定 B 合并 `tasks.intraday_range` / `tasks.intraday_news`。缺数据时标题以「巡检失败」开头，不写「正常」。

## 目录日期

05:00 这一档在香港已经是第二天，美股交易日还是前一天。

- 香港时间中午以前：目录用香港日期，避免盖住前一天已经放在美东日期目录里的稿
- 标题里的「供某日」是刚收盘的美股交易日

所以 2026-10-09 05:10 HKT 跑出来的文件是 `reports/2026-10-09/intraday-range.md` 和 `intraday-news.md`，日 K 属于 2026-10-08。

## 峰哥还要改的地方

正式写 `claude/reports` 仍由 Grok Bot「持仓区间日报与新闻」例程负责。本仓库的 Actions 只跑 pytest，**不**定时 `--publish`，避免双写。以后若切到 Actions 写报告，须先关掉例程侧写盘。

1. 当前约定：例程继续写报告；Actions 不 publish。若以后改成 Actions 写盘，例程只留「读报告后推送」，两头不要同时写 `claude/reports`。
2. 持仓要读到，在 Actions 里配 secret，不要写进仓库、不要写进 `.env` 再提交：
   - `IBKR_ENGINE_ASSISTANT_URL`：合天助手根地址，例如 `https://<主机>/assistant/v1`。不要写账户号。
   - `IBKR_ENGINE_ASSISTANT_TOKEN`：Bearer。没配时报告仍写出选股区间，标题是「巡检失败（部分）」，`last_success` 不前进。
3. 公司新闻要 Finnhub 时，配 secret `FINNHUB_API_KEY`。没配就只收 CNBC 和美联储公开 RSS，并在「异常」里写明缺这一路。MacBook 钥匙串里的 key，Actions 读不到。
4. 本脚本不向 Grok Bot 发消息。推送仍由例程读报告后做。
