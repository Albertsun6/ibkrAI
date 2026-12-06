⚠️ 已归档：不是部署目标。现行系统是 `restart/engine`（合天），见 [docs/现行架构.md](../../docs/现行架构.md)。本目录保留作历史改造版，请勿按这里部署。

# 美股监控（本机起步包）

给机主一个人用的美股新闻监控和下单助手。跑在家里常开的 Mac mini 上。第一期先做：定时简报、持仓相关打分、Claude Code 分析、护栏下的自动下单（默认模拟盘）。

分析只走您已经登录的 Claude Code（`claude -p`，模型 Opus），不使用 API key，也没有按量费用。下单只走 IBKR 官方接口（IB Gateway / TWS，或之后再换 Client Portal Gateway）。

## 能做什么

- 从免费 RSS 和 IBKR 新闻（连得上就用）收新闻，再读持仓和自选行情
- 去重，并按持仓、长期/波段标签、异动门槛打分
- 到点调用 Claude Code 写简报：隔夜、盘前开场、盘前主简报、宏观补充、开盘后、增量、体检、期权
- Claude 若给出结构化待执行订单，护栏检查后进入复核倒计时；您可取消或改单；无人干预则限价下单
- 网页：简报（1–5 分）、提醒、待执行订单、成交记录、设置
- Claude 用量按 5 小时窗口和按周统计调用次数与估算 token；到警告线通知，到硬顶暂停自动简报，手动仍可用

默认是**模拟盘**。实盘必须在设置里改模式，并再勾一次确认。

## 模拟演示（不需要 IBKR / Claude 账号）

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
PYTHONPATH=src pytest
PYTHONPATH=src python -m fengge.demo
PYTHONPATH=src python scripts/run_web.py
```

浏览器打开 http://127.0.0.1:48721

演示会：收一轮模拟资讯 → 模拟 Claude 出简报和一张 AAPL 买单 → 护栏放行 → 1 秒复核 → 模拟成交 → 写入日志。

## 本机正式跑

见 [SETUP.md](SETUP.md)。您自己安装 IB Gateway / TWS、Claude Code，并填白名单。电源脚本由您本人加 `sudo` 执行。

定时任务（香港时间，夏令时；冬令时自动晚一小时，按美东时间计算）：

| 任务 | 夏令时 | 冬令时 |
|---|---|---|
| 隔夜摘要 | 07:30 | 08:30 |
| 盘前开场 | 16:00 | 17:00 |
| 盘前主简报 | 20:00 | 21:00 |
| 宏观补充（见 `config/macro_calendar.yaml`） | 20:40 | 21:40 |
| 开盘后 | 22:00 | 23:00 |
| 增量 | 夜间 30–60 分钟；白天 60 分钟；无新内容不推 | 同上 |

```bash
bash scripts/install_launchd.sh
```

## 护栏（每次下单都重新读设置）

- 只交易您亲手加入的白名单（新买入的持仓也要您再加进去）
- 单笔默认 US$30,000；每日默认 US$60,000，买卖都算；期权按权利金
- 期权只允许限价单
- 一键停止：撤掉待复核订单并拦截新单
- 每次尝试写入 SQLite 和 `data/logs/audit.log`

## 目录

```
config/                 默认配置、宏观日历、假期
scripts/macos-power.sh  不睡眠 / 断电自启 / 更新改手动
scripts/run_web.py      本机网页
scripts/run_feed.py     手动跑一轮资讯+简报
scripts/run_scheduled.py launchd 入口
launchd/                定时 plist
.claude/commands/       简报短命令
.claude/skills/         对应技能
src/fengge/             程序
tests/                  护栏、排程、模拟端到端
```

简报是参考，不是投资建议。
