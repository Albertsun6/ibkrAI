# 下单程序

到了计划的开始时间，往盈透**模拟账户**自动挂单，跟进成交、止损和止盈，截止时平掉。规定见 [ADR-0041](../../docs/adr/0041-auto-trade-paper-execution.md)。

- **只连模拟盘**：端口 4002 或 7497，账号是模拟账号，客户端编号固定 75，差一样就不发单。
- **实盘**：规定见 [ADR-0042](../../docs/adr/0042-auto-trade-live-execution.md)。另有自己的端口、账号、编号 77 和账本，只做用户提交时逐条确认过的计划。
- **怎么启动**：不用启动。用户在页面上确认提交后，合天在开始前 15 分钟内把它拉起来；中途退出也会再拉起来接着管（[ADR-0043](../../docs/adr/0043-auto-trade-starts-by-itself.md)）。
- **怎么停**：每条计划的监控页上点「停止」或「平仓」。都做完两分钟后，程序自己退出。
- **没有单独安装**：用合天的 Python 环境，规则用 `restart/autotrade` 里的 `rules.py`，和事后模拟是同一份。
- **测试**：在 `restart/engine` 下运行 `.venv/bin/python -m pytest ../papertrader/tests`。全程用假的盈透，不连任何真的网关。

| 文件 | 做什么 |
|---|---|
| `guard.py` | 唯一的下单出口，每一单都在这里核对 |
| `live.py` | 实盘多加的核对 |
| `gateway.py` | 和盈透收发消息 |
| `trader.py` | 对账、行情、限额，决定什么时候停开新仓 |
| `afford.py` | 到点开始前请手动下单程序代问保证金，不够就不开始 |
| `runner.py` | 一条计划从挂单到收工 |
| `pnl.py` | 按成交算盈亏 |
| `store.py` | 记账，重启后接着管；把现状写给页面看 |
| `__main__.py` | 主循环 |

数据在合天数据目录的 `auto_trade/` 下：`paper.db` 是账，`paper_status.json` 是给页面看的现状，`paper.log` 是日志；实盘对应 `live.*`。
