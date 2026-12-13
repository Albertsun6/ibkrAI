# ibkrAI · 使用手册

> **历史归档提示（2026-09-11 旧云端 routine 方案留档）**：本文件为早期 Claude 云端 routine + 官方 MCP 巡检方案保留记录（供云端 routine 按原路径读取，正文不迁移）。现行在跑系统为合天（`restart/engine`，`v1.28.0`，`ADR-0001`–`ADR-0025`），实时操作与运维请以 [docs/合天操作手册.md](docs/合天操作手册.md) 与 [docs/现行架构.md](docs/现行架构.md) 为准。

> **最近更新：2026-09-11**（三条巡检 routine 上线并实跑；F3 选股、F5 期权组合 skill 实跑；结构门改为 routine 级 `disallowed_tools`；用户开通 usage credits）

> **网页版手册**：https://claude.ai/code/artifact/57464ee8-bc0c-4d3e-bf4b-5fe164aec9d9
> 适合在手机上读，内容更完整：每天自动发生什么、四个随问能力、从想法到下单、安全三层、运维日历、出问题怎么办。本文件是配置与运维的速查记录，两者内容一致，改动要同步。

面向你本人。模型侧约定在 [CLAUDE.md](CLAUDE.md)，设计决策在 [docs/](docs/)，实测证据在 [tests/实测清单.md](tests/实测清单.md)。

## 配置速查（谁配在哪）

| 功能 | 配置在哪 | 生效范围 |
|---|---|---|
| 盘前巡检 routine（美东 08:30 工作日） | claude.ai 云端，trigger `<REDACTED_TRIGGER_ID>`；提示副本 `prompts/routine-premarket.md` | 云端，电脑关机也跑 |
| 盘中巡检 routine（美东 10:00–16:00 每小时） | trigger `<REDACTED_TRIGGER_ID>`；副本 `prompts/routine-intraday.md` | 同上 |
| 收盘巡检 routine（美东 16:30 工作日） | trigger `<REDACTED_TRIGGER_ID>`；副本 `prompts/routine-close.md` | 同上 |
| routine 结构门（10 个写工具拒绝名单） | 每条 trigger 的 `session_context.disallowed_tools`；模板 `prompts/routine-config.json` | 只管 routine |
| 门禁探针 gate-probe（按需手动跑） | trigger `<REDACTED_TRIGGER_ID>`，提示 `prompts/routine-gate-probe.md`；当前 enabled=false | 改任何 trigger 前后各跑一次 |
| IBKR connector 工具权限（读组放行 / 写组需审批） | claude.ai → Customize → Connectors → Interactive Brokers | 聊天面与 Cowork；**对 routine 无效** |
| 巡检报告与状态 | GitHub `Albertsun6/ibkrAI` 的 `claude/reports` 分支：`reports/YYYY-MM-DD/`、`state/` | 只读查看 |
| 单标的分析 F2 | `.claude/skills/f2-single-name/` | 本项目随问 |
| 选股筛选 F3 | `.claude/skills/f3-screen/`；候选池 `universe/core.csv`，合约缓存 `universe/core-contracts.json` | 本项目随问 |
| 大盘概览 F4 | `.claude/skills/f4-market-overview/`；合约表 `universe/contracts.json` | 本项目随问 |
| 期权组合分析、建议与起草 F5 | `.claude/skills/f5-option-combo/`；评审面板 `.claude/workflows/f5-judge-panel.js` | 本项目随问 |
| 持仓动作层 F6（平仓/减仓/滚动/到期分支/股票与单腿起草） | `.claude/skills/f6-position-action/` | 本项目随问 |
| 账户层只读分析 F7（净 delta/集中度/覆盖/周复盘） | `.claude/skills/f7-portfolio/` | 本项目随问 |
| 浏览器操作交接 | `操作指令/NN-*.txt` | 粘贴给 Claude for Chrome |

## 怎么用

**看巡检**：手机上收推送（Claude App），摘要一行；全文在 GitHub `claude/reports` 分支。

**随问**：在这个目录打开 Claude Code，直接说：
- "分析一下 NVDA" → F2
- "帮我筛一下 IV 百分位高于 50% 的" → F3
- "看一下大盘" → F4
- "TSLA 想做个价差，看涨，10 月到期，最多亏 500" → F5 出候选；再说"给我建议"出建议；说"起草候选 N，限价 x.xx"才会起草
- "9/18 这三张怎么办" / "把 380/400 滚到 11 月" / "卖 100 股会不会破坏备兑" → F6
- "我账户现在什么情况" / "TSLA 净 delta 多少" / "这周复盘一下" → F7

**起草之后**：草稿不是订单。去 IBKR App 的 AI Instructions 页核对后自己提交；草稿 7 天过期；超过 24 小时没处理的一律 Reject。

## 运维铁律

1. routine 出现审批卡片只按 **Deny（键 1 / Esc）**。卡片上的 **Always allow（键 2）是一键永久放行，绝不按**。正式 routine 本不该出现卡片，出现即事故。
2. **IBKR 重授权、Claude 客户端升级、改动任何 trigger 之后**：先把三条 routine 停掉，跑一次金丝雀确认报告开头是 `GATE_OK 24`，再启用。
3. **每周一次**：去 claude.ai 的 IBKR Tool permissions 页核一遍（读组全放行、写组全需审批），截图存 `tests/snapshots/`。该页没有变更历史，漂移只能靠复核发现。
4. **夏令时切换**：cron 按 UTC 写死了美东夏令时口径。**2026-11-01 冬令时起三条 cron 各加 1 小时**（盘前 `30 13`、盘中 `0 15-21`、收盘 `30 21`）；2027 年 3 月再改回。
5. 推送收到 `GATE_BREACH` 或"巡检失败"时，先看报告再动账户。

## 收到 GATE_BREACH 怎么办

金丝雀是 fail-closed 的：它一报警，那条 routine 立刻停止，当天该时段没有巡检。先分清两种原因。

| 推送里写的 | 含义 | 怎么做 |
|---|---|---|
| 多出写工具、或前缀不是 `Interactive-Brokers-IBKR` | **事故**。结构门失效 | 立刻把三条 routine 停用，不要按任何审批卡片，找我核 trigger 的 `disallowed_tools` |
| 疑似 connector 新增只读工具 | 可预期的维护事件，IBKR 升级了 | 更新 `universe/canary-baseline.json` 的名单与数量，再同步三份提示，跑一次门禁探针确认 |
| GATE_INCONCLUSIVE | 券商连接没连上，不是门坏了 | 先查 IBKR 授权是否被别处顶掉 |

## 维护窗口不是事故

IBKR 有计划维护，维护时的表现和真故障几乎一样：**行情照常返回**（缓存定格价），**账户域报错或返回空**。已公布的窗口是每日约当地时间 01:00 的重置（北美 01:00 美东、亚洲 01:00 香港）、周五晚间全区域重置、周六晚间 Web API 维护。

三条巡检的运行时段是**美东周一至周五 08:30–16:30**，与这些窗口都不重叠。所以：

| 什么时候出现账户域拿不到数据 | 系统怎么做 | 你怎么看 |
|---|---|---|
| 巡检的正常时段内 | 报「巡检失败 · 账户域不可用」，推 1 档告警 | 真异常，要看 |
| 手动补跑、周末、盘前盘后 | 报「巡检中止 · 疑似维护窗口」，**不推送** | 大概率只是维护，不用管 |

两种情况系统都不会写「无持仓」。2026-09-12 香港时间下午实测过一次：账户域四个接口报错、持仓接口返回空数组、行情一切正常，当时正是美东周六凌晨的维护时段。

## 别在其它 AI 平台授权 IBKR

IBKR 账户**一次只能连一个 AI 平台**，新授权会踢掉旧的。在 ChatGPT、Grok、Cursor 或另一个 Claude 账户上连一次 IBKR，
云端三条巡检当场失去账户访问，而它触发的正是唯一没验过的失败路径：报告到底会写「巡检失败」还是写成正常，目前没人知道。
真要在别处连，先把三条 routine 停用。

## 怎么撤

| 撤什么 | 怎么做 |
|---|---|
| 暂停巡检 | https://claude.ai/code/routines 里把对应 routine 的 Repeats 开关关掉；或让我用 RemoteTrigger 设 `enabled:false` |
| 删除 routine | 只能在 https://claude.ai/code/routines 页面删（API 不支持删除） |
| 断开券商 | IBKR Client Portal → Settings → Manage Third-Party Consents 撤销 Claude 授权 |
| 收回仓库权限 | GitHub → Settings → Applications → Claude → 仓库范围去掉 ibkrAI |
| 降回 GitHub 免费版 | github.com/settings/billing（降级后主分支保护会失效） |

## 成本

| 项 | 费用 |
|---|---|
| IBKR connector | 免费 |
| GitHub Pro（主分支保护需要） | 4 美元/月 |
| routine 运行 | Max 订阅每日 15 次内含；超出按 usage credits 计费（已开通）。三条 routine 每交易日共 9 次 |

## 已知限制

- routine 最小间隔 1 小时，巡检不是盯盘。价格类事件请在 IBKR App 里手建价格提醒。
- connector 建的价格提醒只在 IBKR Desktop 可见，不推手机。
- connector 没有保证金试算、没有逐腿希腊字母；个股的 `cumulative_perf_*` 字段基本取不到。
- **行情权限（2026-09-12 实测）**：美股股票、美股期权、VIX 全系列指数均为实时；**非美股上市标的仍是延迟**，VWRA 返回 `FROZEN_DELAYED` 且无买卖盘，而它占净值约四成。
- F5 起草路径里，组合腿的买卖符号已验证；**组合下单的 BUY/SELL 与限价正负号尚未实测**，第一次真起草时会回读票据逐字段核对。
- `get_account_orders` 只返回存续挂单，已成交的委托要看 `get_account_trades`。
