# SPCX 开盘监控

只读。计算盘前、开盘区间、VWAP 和若干阈值事件，把事实写成 `claude/reports` 上的 `reports/<美东日期>/spcx-open-monitor.md`。

不下单，不写挂单草稿，不调用引擎，不调用 IBKR。账户没有实时行情，MacBook 上的引擎也可能离线，所以这份例程在 GitHub Actions 里自己拉公开分钟线。

## 数据

- 分钟线：Yahoo Finance chart v8，`interval=1m`，`range=1d`，`includePrePost=true`。先请求 `query1`，失败再请求 `query2`。
- 昨收和 ATR：同一接口的日 K，`interval=1d`，`range=3mo`。昨收是美东会话日之前最后一根日 K 的收盘。分钟图上的 `previousClose` 不用，2026-10-06 盘前它停在更早的交易日，和 10-05 的日 K 收盘不一致。
- 行情状态写 `DELAYED`。Yahoo 不提供稳定的延时分钟数，报告里同时写运行时间和最新一根分钟 K 的时间。最新 K 线早于运行时间 3 分钟，记入「异常」；早于 15 分钟，整份报告算数据失败。
- 不需要 API 密钥。
- 盘前成交量：2026-10-05 这天，Yahoo 的 SPCX 盘前 1 分钟 K 线共 330 根，成交量全部是 0；同一天正规交易时段 390 根，成交量合计约 1.26 亿股。盘前「成交量」会写成 0，并在「异常」里说明。放量、VWAP 用正式开盘后的成交量。盘前高低和最新价不受影响。

## 指标

时钟是 `America/New_York`。

- **盘前**：04:00 到 09:30（不含 09:30 这根）的最高、最低、最后一根收盘、成交量，以及相对昨收的涨跌幅。
- **最新价**：最近一根分钟 K 的收盘，同样给出相对昨收的涨跌幅。
- **ORB**：正式开盘后前 5 分钟、前 15 分钟的最高价和最低价。窗口结束前不判定突破。突破看窗口结束后的**收盘价**：高于高点或低于低点。影线不算。
- **放量站上 ORB 高点**：窗口结束后，收盘价高于 ORB 高点，并且这根 K 线的成交量 ≥ 它前面 20 根一分钟 K 线均量的 2 倍。前面不足 20 根时不判定。
- **VWAP**：正式开盘之后。(高+低+收)/3 × 成交量，再除以累计成交量。成交量为 0 的 K 线不推进 VWAP。
- **回踩 VWAP**：先有收盘在 VWAP 之上；之后某根 K 线的最低价触及或跌破当时已经印出的 VWAP；当根收盘回到 VWAP 之上，或者先收在下方、之后某根再收回。
- **当天振幅 / ATR(14)**：从 04:00 到当前的最高减最低，除以 Wilder ATR。ATR 只用会话日之前已经走完的日 K。

## 触发条件（默认阈值）

数字在 `routines/spcx_open_monitor/config.yaml`。改文件再合并，下一次运行用新值。

| 事件 | 默认 | 去重 |
|---|---|---|
| N 分钟涨跌 | 5 分钟内收盘价变动绝对值 ≥ 1.0% | 同一个 5 分钟时钟桶、同一个方向，当天一次 |
| 单分钟放量 | 成交量 ≥ 前 20 根均量的 2.5 倍 | 每根 K 线一次 |
| 突破或跌破 ORB | 5 分钟、15 分钟各自的收盘价越过高点或低点 | 每个窗口、每个方向，当天一次 |
| 放量站上 ORB 高点 | 见上，倍数 2.0，回看 20 根 | 每根满足条件的 K 线一次 |
| 回踩 VWAP | 触及或跌破后收回 | 每根收回的 K 线一次 |
| 振幅 / ATR | 比值 ≥ 1.0 | 当天一次 |

这些默认值参照的是 SPCX 大约 4% 的日 ATR（2026-10-05 收盘后区间报告：收盘 171.09，ATR(14) 7.24）。5 分钟走掉 1% 大约是日 ATR 的四分之一。单分钟 2.5 倍是明显放量；站上 ORB 用 2 倍，因为方向本身已经是条件。振幅达到 1 倍 ATR，表示开盘后不久已经走出一个完整交易日的典型振幅。

数据不齐时不把事件放进「本次新触发」。报告标题以「巡检失败」开头，并列出缺失项。

## 去重和推送

去重状态在 `claude/reports` 的 `state/spcx_open_monitor_seen.json`，按美东日期分开。同一事件键只出现在「本次新触发」一次，之后留在「已记录事件」。

报告开头有一行注释：`<!-- spcx-open-monitor new_events=N status=... -->`。

仓库里的 Grok Bot webhook（钥匙串 `ibkr-engine.grokbot-webhook-url`，环境变量 `IBKR_ENGINE_GROKBOT_WEBHOOK_URL`）只服务于「IBKR 挂单草稿提醒」。本例程不向那个地址发任何东西。

**推送报告由 Grok Bot 例程读取后提醒峰哥。** 只提醒「本次新触发」里的条目。这一节是「（无）」时，只是行情快照更新。

## 运行时段

监控窗口是美东 **08:00–10:30**，含 10:30 这一分钟。周末和 `config.yaml` 里的纽交所全日休市日不跑。

| 制度 | 美东 | 香港 | 大约到哪一天 |
|---|---|---|---|
| 夏令时 | 08:00–10:30 EDT | 20:00–22:30 HKT | 2026-11-01 切换之前 |
| 冬令时 | 08:00–10:30 EST | 21:00–23:30 HKT | 2026-11-01 起 |

2026-11-01 是美国冬令时切换日。窗口用 `America/New_York` 判断，不用手改小时。

## 为什么用 GitHub Actions

旧的云端巡检是 claude.ai routine：每次运行是一段模型会话，挂的是 IBKR，而且 `claude/reports` 上的盘前/盘中/收盘例程从 2026-09-16 起停更。SPCX 开盘监控要在引擎离线时自己算分钟线，每 5 分钟一次。用 Actions 跑确定性脚本，不占用模型配额，也不依赖 MacBook。

定时表达式是 UTC `*/5 12-15 * * 1-5`（周一到周五，12:00–15:55，每 5 分钟）。这段同时盖住夏令时的 08:00–10:30 ET（12:00–14:30 UTC）和冬令时的 08:00–10:30 ET（13:00–15:30 UTC）。窗口外的启动不拉 Yahoo、不写报告。

粗算成本：每个交易日大约 48 次启动，每月大约 22 个交易日，约 1000 分钟。GitHub Pro 每月包含 3000 分钟。比每分钟跑一次少，也比每 5 分钟叫醒一次 Claude routine 便宜。

按 `#158` 的约定 B（见 [`docs/last_run.md`](../../docs/last_run.md)）合并，调用 `scripts/update_last_run.py` 的 `apply_update`，不整文件覆盖。权威记录是 `tasks.spcx_open_monitor`（`status`、`last_attempt`、`last_success`、`missing`），每次写入删掉顶层 `status` / `missing`。平铺键作为镜像照写：

- `spcx_open_monitor`：上次成功时间（UTC）。失败不改它。
- `spcx_open_monitor_status`
- `last_attempt_spcx_open_monitor`
- `last_attempt_spcx_open_monitor_status`
- `spcx_open_monitor_missing`

`git push` 失败时，报告标题以「发布失败」开头，这次不记入 `spcx_open_monitor`。能把失败稿推上去就推；推不上去时 Actions 以非 0 退出，远端保持推送前的文件。stderr 里的令牌会抹掉，不写入报告。

## 环境变量

没有必需密钥，也不要往仓库里放密钥。

| 变量 | 作用 |
|---|---|
| `SPCX_MONITOR_FORCE` | 设为 `1` / `true` / `yes` / `on` 时，窗口外也跑。给手动补跑用。 |
| `GITHUB_TOKEN` | Actions 自带。工作流用它推 `claude/reports`。不要写成仓库文件，不要配成额外的 Secret。 |

不读取 `IBKR_ENGINE_GROKBOT_WEBHOOK_URL`、`IBKR_ENGINE_GROKBOT_WEBHOOK_KEY`，也不读取其他 IBKR 密钥。

## 手动跑

在仓库根目录：

```bash
python3 -m pip install -r routines/spcx_open_monitor/requirements.txt
python3 -m routines.spcx_open_monitor --dry-run --force
```

`--dry-run` 只在终端打印报告，不推送。`--force` 或 `SPCX_MONITOR_FORCE=1` 用来在窗口外试跑。

确认输出没有问题之后，再推送到 `claude/reports`（会 fetch 该分支并提交报告，不切换你当前的分支，也不推 `main`）：

```bash
python3 -m routines.spcx_open_monitor --publish --force
```

指定时钟：

```bash
python3 -m routines.spcx_open_monitor --dry-run --now 2026-10-06T10:00:00-04:00 --force
```

单元测试（不访问网络）：

```bash
python3 -m pip install pytest
python3 -m pytest routines/spcx_open_monitor/tests -q
```

## 合并前后

合并进 `main` 之前，定时任务不会跑。GitHub 只对默认分支上的 workflow 做 schedule。

合并之后：

1. 确认仓库 Settings → Actions → General 允许 GitHub Actions。
2. 确认 `claude/reports` 没有拦住 `github-actions[bot]` 推送。这个分支不是 `main`，`main` 的保护规则不会挡它。
3. 不需要新增 GitHub Secret。
4. 想立刻看一次：Actions 页选择 “spcx open monitor” → Run workflow。窗口外要勾上 force。
5. 假期表写到 2027 年底。2028 年前要再对一次纽交所全日休市，否则假日上午会每 5 分钟写一份「巡检失败」。

推送提醒仍然要等读取 `claude/reports` 的 Grok Bot 例程去看「本次新触发」。本仓库没有另一条已经接好的开盘监控推送通道。
