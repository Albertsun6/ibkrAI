# IBKR AI · 重启版（美股监控方案）

本目录是 IBKR AI 项目的「重启版」：原名「AI 辅助炒股（重启）」的美股新闻提醒 / 监控方案。2026-10-03 峰哥决定把所有炒股策略项目并入本仓库 `Albertsun6/ibkrAI`，重启版放在 `restart/` 目录，和仓库根目录下的「旧方案」（Claude 云端 routine + IBKR 官方 MCP 只读巡检）分开。

现行运行的是 [`engine/`](engine/README.md)（合天）：本机 IB Gateway（实盘端口约 4001）和面板 `127.0.0.1:8787`。`macbook-kit/` 已归档，不是部署目标。报单默认关闭；只有环境变量 `IBKR_ENGINE_TRADING_ENABLED` 打开、本次确认已武装、并且 Gateway 未勾选 Read-Only API 时，`trading/submit.py` 才会 `placeOrder`。yaml 的 `trading.enabled` 加载器不读。一页说明见 [docs/现行架构.md](../docs/现行架构.md)。

> **说明：** 计划书中写的『旧仓库 ibkrAI 已搁置，本项目不使用』已作废：2026-10-03 起重启版并入本仓库 restart/ 目录；旧方案文件保持原位。

计划书和调研文件按原样迁入，没有改写，只做了入库脱敏（见文末「入库处理」）。文中提到的 `/workspace/ai-stock/...`、`~/ai-stock` 是迁入前的原路径，对应关系见下面的目录表。

## 这个项目是什么（摘自 plan-v1.16）

- **要解决的问题**：每天的美股新闻看不过来，股价波动时不知道原因，来不及在事情发生前做准备。第一版的核心是「事前提醒」：开盘前和重要事件前，把与持仓、大盘、相关板块有关的新闻收集起来，用 AI 分析可能的影响，按时推送给峰哥。收盘后复盘不是这一版的重点。
- **第一期范围**：需求表里的 6 项：1 每日新闻收集摘要、2 新闻影响分析（大盘、持仓、板块）、3 新闻源管理、4 异动解释、8 每日持仓体检、10 期权到期提醒。先做 MVP 两周试运行（1、2 完整版加 8、10 精简版，外加当天事件清单），通过后再补齐完整版。
- **不做**：A 股；港股只留一个低优先级的新股日历；不拼速度。
- **架构**：一台常开的本机（计划书写的是 Mac mini）上跑定时脚本，从免费新闻源和 IBKR 行情抓数据，去重打分后送进用 Claude Max 订阅登录的 Claude Code（Opus），由各简报技能写出简报和即时提醒再推送；本机网页设置页管持仓标签、下单上限、白名单、复核窗口和一键停止。不使用 API key。
- **下单**：计划书写的是默认全自动、带复核窗口和护栏（单笔 / 每日上限、白名单、一键停止、期权只用限价单），并且「先在模拟账户试跑，峰哥同意后再接实盘」。
- **计划书状态**：v1.16（2026-09-27），峰哥电话确认后待确认事项已全部确认（第 12 节）。

## 目录

| 路径 | 内容 | 当前状态 |
|---|---|---|
| `plan-v1.16.md` | 最新计划书 v1.16（2026-09-27） | 待确认事项已全部确认。第 11 节时间表（9/28–10/2 搭建、10/5 起试运行）已经过期。这是计划书，不是现行进程；现行是 `engine/`。 |
| `docs/macbook-setup-plan.md` | 峰哥 MacBook 搭建计划（精简版，2026-09-29） | 历史计划，针对已归档的 `macbook-kit/`。合天已在 MacBook 上运行，不要把「还没有在峰哥的 Mac 上执行过任何命令」读成现行事实。 |
| `docs/macbook-todo-list.md` | MacBook 搭建完整待办清单（2026-09-29 约 14:00） | 历史清单。9/29 暂停的是这份 `macbook-kit` 搭建，不是合天。三个拍板问题（推送用 Telegram、真实持仓用 Flex Web Service、模拟账户用独立用户名）当时没定。 |
| `docs/research-mvp-first.md` | 调研：MVP 先做盘前还是盘后（2026-09-27） | 完成，结论已用于计划书。 |
| `docs/news-source-compare.md` | 调研：免费 / 付费新闻源对比（2026-09-27） | 完成，结论已用于计划书。 |
| `starter-kit/kit/` | 原始 Mac mini 起步包 v1.16（只放源码） | 原样保留，作为改造基线，不再修改。 |
| `macbook-kit/` | 在起步包基础上为 MacBook 做的改造版（源码 + 测试 + launchd + 脚本） | **已归档，不是部署目标。** 代码已在 `main`，「未提交」作废。不要按这里部署。现行部署是 `engine/`。 |
| `history/` | 旧版计划书 v1、v1.1、v1.2、v1.3、v1.4、v1.5、v1.9，以及 v1.13 / v1.14 的待改清单 | 只供追溯，以 `plan-v1.16.md` 为准。 |
| `.claude/skills/us-stock-screening/` | 美股选股四步法 skill（定规则 → 量化初筛复用旧方案 F3 → AI 精读 → 峰哥拍板与跟踪衔接） | 随问面使用。放在 `restart/.claude/`，**不是**仓库根目录的 `.claude/`，云端 routine 不读它。 |
| `screening/` | 四步法产物（按日期分夹：规则卡、初筛表、一页摘要、对照表、最终名单） | 有 skill、尚无一次实跑产物。 |
| `gateway/` | 用 IBC 启动本机 IB Gateway。先在 MacBook上调试，再迁到 Mac mini 常驻。同一时间只开一台自启。钥匙串各存各的。 | 脚本和说明已写。现役是 MacBook 上的合天连本机 Gateway（约 4001）。Mac mini 的 IBC 自启保持关闭，直到峰哥决定迁移。 |

两个起步包里各有一份 `.claude/`（`commands/` 和 `skills/`，各 8 个简报技能：health、macro、options、overnight、postopen、premarket、preopen、update）。它们属于起步包本身，是在峰哥电脑上运行 Claude Code 时用的；**不是**仓库根目录的 `.claude/`，也**不是**本目录这份选股 skill，云端 routine 不读它们。两个起步包里都没有 `CLAUDE.md`。

## 和旧方案的关系

- 旧方案（仓库根目录的 `CLAUDE.md`、`.claude/`、`prompts/`、`universe/`、`rules/`、`state/`、`reports/`、`tests/`、`decisions/`、`docs/`、`USAGE.md`、`操作指令/` 等）保持原位，因为云端 routine clone `main` 后会读这些路径。重启版的文件都只放在 `restart/` 下面，不碰旧方案的文件。
- 选股 skill（`restart/.claude/skills/us-stock-screening/`）第 2 步按路径**引用**旧方案 F3（`.claude/skills/f3-screen/SKILL.md` 和 `universe/core.csv`），只读不改。监控方案与旧方案 routine 仍互不调用。以后要不要合并、怎么合并，由峰哥决定。

## 入库处理

- **没有入库的东西**：所有 `.html` / `.docx` 导出件、`out*/` 目录、zip 包、`macbook-rehearsal/` 演练产物（日志、数据库、样例持仓），`macbook-kit` 的 `.git/`、`data/*.db`、`data/holdings/`、各类缓存（`__pycache__`、`.pytest_cache`、`.venv`）。
- **脱敏**：IBKR 真实账户号在文档里改成 `U********`；在代码、测试和测试数据里统一换成占位符 `U00000000`（`macbook-kit/src/fengge/paper_only.py` 里有注释说明）。「只认 DU 开头的模拟账户」这条规则本来就会拒绝所有非 DU 账户，所以换成占位符不影响拒绝逻辑。调研文件里一个厂商的公开联系邮箱也删掉了。
- 测试数据和样稿里的持仓都是**样例**，不是峰哥的真实持仓。
- 仓库里不放任何密钥、口令、token、`.env`、`.mcp.json`。运行时需要的凭证（Telegram、Flex 等）按起步包的设计只放在本机的 `secrets/` 目录，权限 600，并且已被 `.gitignore` 排除。
