# 美股监控 v1.16：峰哥 MacBook 搭建计划（精简版）

- 日期：2026-09-29（香港时间）。依据：plan-v1.16.md、research-mvp-first.md、news-source-compare.md，以及 Mac mini 起步包 v1.16（已下载到 /workspace/ai-stock/starter-kit/kit，逐个文件看过）。
- 目标机：MacBook Air (M3)，dev-macbook.local，用户 operator。峰哥的日常主力机：不动现有 App、项目、设置和进程。
- 本文件只是计划，还没有在峰哥的 Mac 上执行任何命令。等 测试协作者 确认后才动手。
- 旧仓库 Albertsun6/ibkrAI 不碰。所有新东西只放在 `~/ai-stock`。

## 1. 分步骤清单

| # | 做什么 | 谁做 | 耗时 |
|---|---|---|---|
| A | 在我的服务器上改好起步包（改动见第 5 节），跑通 pytest 和模拟演示。不碰 Mac | 我 | 2–3 小时 |
| 0 | 只读检查（第 4 节）。每条命令都会弹审批卡，峰哥点「批准」才执行 | 我远程；峰哥批准 | 5 分钟 |
| 1 | 建 `~/ai-stock`，拷入改好的起步包；装 uv 和 Python 3.12（放在用户目录，不用 sudo，也不装 Homebrew）；建 `.venv`，装依赖；在模拟模式下跑 pytest 和 demo | 我远程 | 20 分钟 |
| 2 | 装 Claude Code：`curl -fsSL https://claude.ai/install.sh \| bash`，装到 `~/.local/bin/claude`（不用 sudo） | 我远程 | 5 分钟 |
| 3 | **Claude Max 登录**：打开「终端」，输入 `cd ~/ai-stock && claude` → 选 Claude 订阅账号登录（不要选 API key / Console）→ 浏览器自动打开，用 Max 账号登录，点「授权」→ 回到终端看到欢迎界面后输入 `/status` 确认是 Max 订阅 → 输入 `/exit` 退出。之后我远程跑 `claude -p "只回复：ok" --model opus` 验证 | **峰哥** | 5 分钟 |
| 4 | **装 IB Gateway**：从 IBKR 官网下载 macOS 版 IB Gateway（Stable），双击安装包一路「下一步」（如果提示要装到「应用程序」，会要**管理员密码**） | **峰哥** | 10 分钟 |
| 5 | **IB Gateway 模拟账户登录**：打开 IB Gateway → 上方选「IB API」→ 选「**Paper Trading**」→ 输入用户名密码 → 手机 IBKR Mobile 弹出二次验证就点确认 → 登录后打开 Configure → Settings → API → Settings：Socket port 填 **4002**；勾「Allow connections from localhost only」；**不勾** Read-Only API（计划书要求有交易权限）；点 OK。窗口顶部应显示 DU 开头的模拟账号 | **峰哥** | 10 分钟 |
| 6 | 电源和系统更新（第 3 节）：峰哥在终端粘贴一行 sudo 命令，输入**管理员密码**；再在系统设置里关几个自动更新开关 | **峰哥**（我给好命令） | 10 分钟 |
| 7 | 推送渠道接通（第 6 节，按 测试协作者 选定的方案） | 我远程；峰哥按渠道做一两步 | 15–30 分钟 |
| 8 | 接上真 Claude 和模拟账户，手动跑一次 `premarket --force`，样稿先发 测试协作者 审 | 我远程 | 30 分钟 |
| 9 | 装 launchd 定时任务（`bash scripts/install_launchd.sh`）。macOS 会弹一条「已添加后台项目」通知，属正常 | 我远程 | 5 分钟 |
| 10 | 打开 http://127.0.0.1:48721 设置页：设登录口令，把允许交易的股票加进白名单，给持仓打「长期/波段」，核对上限和复核秒数 | **峰哥** | 15 分钟 |
| 11 | 10/2 非农日做一次完整彩排；10/5 起两周试运行 | 我；峰哥看样稿 | — |

合计：我在 Mac 上远程操作约 1.5–2 小时（另有 2–3 小时在我自己的服务器上改代码）；峰哥亲自操作约 1 小时。

权限弹窗：按现在的设计只会有「后台项目已添加」通知，以及 IB Gateway 第一次打开时的「从互联网下载的 App」确认。**不需要**完全磁盘访问（目录放在 `~/ai-stock`，不放「文稿」「桌面」）和辅助功能（不模拟键盘）。如果选 macOS 本机通知作为补充，会多一个「通知」授权。

## 2. 在他 Mac 上的改动清单（含回滚）

| 改动 | 内容 / 位置 | 回滚 |
|---|---|---|
| 项目目录 | `~/ai-stock`（代码、`.venv`、`data/` 数据库和日志） | 先卸 launchd，再 `rm -rf ~/ai-stock` |
| uv + Python 3.12 | `~/.local/bin/uv`，Python 放在 `~/.local/share/uv` | `uv python uninstall 3.12`；`rm ~/.local/bin/uv ~/.local/bin/uvx` |
| Claude Code（最新版，官方原生安装器） | `~/.local/bin/claude`、`~/.local/share/claude`、`~/.claude`；登录凭证在钥匙串 | `rm -f ~/.local/bin/claude; rm -rf ~/.local/share/claude`（如果峰哥原来就在用 Claude Code，就不删 `~/.claude`） |
| IB Gateway（IBKR 官网 Stable 版，自带 Java） | 安装器默认位置（通常在「应用程序」或 `~/Applications` 下的 IB Gateway 10.x） | 用安装目录里的 Uninstaller，或删掉该 App 和 `~/Jts` |
| launchd 任务 7 个 | `~/Library/LaunchAgents/com.fengge.{overnight,preopen,premarket,macro,postopen,increment,web}.plist` | `bash ~/ai-stock/scripts/install_launchd.sh --unload` |
| 电源设置 | 见第 3 节 | 见第 3 节 |
| 自动更新开关 | 见第 3 节 | 把开关打开 |

不装 Homebrew、Node 或全局 Python，不改 shell 配置文件（`~/.local/bin` 如果不在 PATH 里，脚本一律写绝对路径）。

## 3. 电源和系统更新（按计划书直接改；峰哥已知悉副作用）

改之前先把 `pmset -g custom` 的输出存到 `~/ai-stock/data/pmset-before.txt`，方便回滚。

| 设置 | 命令 / 路径 | 回滚 |
|---|---|---|
| 接电时不睡眠、不停硬盘 | `sudo pmset -c sleep 0 disksleep 0` | `sudo pmset -c sleep 1 disksleep 10`，或按备份值恢复 |
| 显示器照常关 | `sudo pmset -c displaysleep 10` | 按备份值恢复 |
| 用电池时 | 默认不改：电池耗尽前还是会睡，免得电池放到底。如果峰哥也要电池下不睡眠，改用 `-a` | — |
| 断电后自动开机 | 先看 `pmset -g cap` 里有没有 `autorestart`。有就执行 `sudo pmset -a autorestart 1`；没有就跳过并注明。据 Apple 社区讨论，Apple Silicon 笔记本上通常没有这一项。另外笔记本有电池，停电时本来就不会马上关机 | `sudo pmset -a autorestart 0` |
| 系统更新改手动 | 系统设置 → 通用 → 软件更新 → 「自动更新」旁边的 ⓘ：关掉「安装 macOS 更新」「从 App Store 安装应用程序更新」「安装安全响应和系统文件」（「检查更新」可以留着）。会要管理员密码 | 把开关打开 |
| 合盖 | 不做任何设置。合盖就会睡，靠第 7 节的补发和告警兜底 | — |

起步包 `macos-power.sh` 里的 `hibernatemode 0`、`standby 0`、`autopoweroff 0`、`womp`、`tcpkeepalive 0` 是给台式机用的，**在笔记本上不执行**。

## 4. 第 0 步只读检查（每条都要峰哥在审批卡上批准）

`sw_vers`；`uname -m`；`scutil --get LocalHostName`；`pmset -g`；`pmset -g custom`；`pmset -g cap`；`pmset -g sched`；`df -h ~`；`ls ~/ai-stock`（确认目录名没被占用）；`command -v brew python3 node java claude uv`；`python3 --version`；`ls /Applications ~/Applications | grep -i -E "gateway|tws|trader"`；`launchctl list | grep -i fengge`；`env | grep -c ANTHROPIC_API_KEY`（只看有没有，不看值；有的话 Claude Code 会优先用 API key，要和峰哥商量处理）。

## 5. 起步包：能直接用的和要改的

直接用：`.claude/commands` 和 `skills`（8 个简报技能）、`config/*.yaml`、护栏 `guard.py`（单笔 3 万、每日 6 万、买卖都算、期权按权利金、白名单、一键停止、期权只用限价单）、复核倒计时（股票默认 180 秒，当天到期期权默认 60 秒）、网页设置页和 1–5 分打分、`install_launchd.sh` 和 plist（路径用 `__PROJECT_ROOT__` 占位，没有写死 Mac mini 路径）。

要改：
1. **只连模拟账户，写死在代码里**（起步包现在做不到这一点：网页里可以切「实盘」，端口也能从 `settings.json` 改，而且没有账户号校验）：
   - 去掉网页上的「实盘」选项。代码忽略 `trading_mode`、`live_confirmed`、`ibkr_port` 的任何覆盖，永远按 paper 跑。
   - 端口只认 **4002**，其他端口（4001、7496、7497）一律拒绝连接。
   - 连上后读取 `managedAccounts()`：只要有一个账户不是 **DU** 开头，或者就是 **U**********，马上断开，停掉读取和下单，并推送告警。
   - 下单时显式填上这个 DU 账号。下单守卫发单前再核对一次账号和端口。
   - 补上对应的测试用例。IB Gateway 只用 Paper Trading 模式登录。试运行期间不装 IBC 自动登录，不在 Mac 上保存密码。
2. **错过的简报要补发**：现在 `run_scheduled.py` 只在排定时间后 8 分钟内才跑，launchd 醒来后补触发时会被判定为 `not_due`，直接丢掉。改成：睡眠醒来后，只要还在有效期内（例如 20:00 的主简报在美股开盘前都有效），就补发，并在标题标「补发，原定 20:00」；过了有效期就只记一条「漏发」。
3. **心跳告警**：起步包里没有这部分。按计划书要从 Mac 外面检查心跳，超过 15 分钟没收到就提醒「提醒暂停」。服务怎么选待定，费用待确认。
4. **推送通道**：起步包只有网页、通用 webhook 和一个不会真发出去的邮件占位，没有 Fiona。要按第 6 节加通道。
5. `claude_bin` 改成绝对路径 `/Users/operator/.local/bin/claude`（launchd 的 PATH 里没有 `~/.local/bin`）。
6. 换一个 MacBook 版的 `macos-power.sh`（第 3 节），文案里的「Mac mini」改掉。
7. **持仓来源**：只连模拟账户的话，读到的是模拟仓，不是峰哥的真实持仓，持仓体检和期权到期提醒就对不上（见第 9 节问题 1）。

## 6. 推送渠道

- 原计划：计划书写的是通过 Grok Bot（Fiona）推送，峰哥用文字或语音回复打分。起步包实际只实现了网页「提醒」页和通用 webhook。
- 建议：
  1. **首选 Fiona**（和计划书一致）。前提是 Fiona 有给程序调用的接收入口（webhook 之类），有没有待确认。有的话把地址填进 webhook 通道，改一下消息格式就行。峰哥要做的：无，或者授权一次。
  2. **备选 Telegram bot**：峰哥在 Telegram 找 @BotFather，发 /newbot 建一个机器人，把 token 交给我，再给机器人发一句 /start。我加一个 telegram 通道，峰哥直接回数字就能打分。
  3. **兜底**：Mac 本机的设置页，外加 macOS 通知（要授权一次「通知」）。只在电脑前才看得到。
- 团队规则：搭建和彩排阶段的样稿、测试结果都先交 测试协作者，由她汇报给峰哥。正式试运行时简报是否直接推给峰哥，请 测试协作者 定。

## 7. 推送时间和睡眠应对

launchd 按香港时间排程，夏令时和冬令时各写一套时间点，脚本再按美东时间过滤：07:30 / 16:00 / 20:00 / 20:40（只在数据日）/ 22:00；增量检查夜间每 30–60 分钟、白天每 60 分钟；持仓大新闻即时提醒，不设静默时段。

- 接电、开盖：按第 3 节设置不会睡，任务正常准点跑。
- 合盖或电池下睡着：任务不会跑。按 launchd 的规则，醒来后会把错过的几次合并成一次补跑，再配合第 5 节第 2 点做补发或记「漏发」。心跳超过 15 分钟没收到就发「提醒暂停」。
- `pmset repeat wakeorpoweron` 每类只能设一个时间，合盖时即使唤醒也会很快再睡，所以不靠它。
- 复核倒计时和发单由网页进程负责，睡着时不会发单；醒来后已经过期的待执行订单一律作废，不补发。

## 8. 质量反馈和成本

- 打分：每份简报末尾请峰哥打 1–5 分。渠道支持回复的话，直接回一个数字（Fiona 或 Telegram）；也可以在设置页「简报」里点分数，存在本机 SQLite。
- 月成本（预算上限 US$500）：

| 项目 | 试运行（免费源） | 订 Benzinga 后 | 依据 |
|---|---|---|---|
| 新闻 | US$0 | US$35 | IBKR 官方价格页 |
| IBKR 行情 | US$0–15 | 同左 | 计划书 / IBKR 价格页。模拟账户能不能共享真实账户的行情订阅，待确认 |
| Claude | 用现有 Max 订阅，不另计 | 同左 | 计划书 |
| MacBook 电费 | 待确认 | 同左 | 计划书里的数字是按 Mac mini 算的 |
| 推送（Fiona / Telegram） | 待确认 | 同左 | — |
| 心跳服务 | 待确认 | 同左 | — |
| 合计 | 已知部分 US$0–15 | 已知部分 US$35–50 | 远低于 US$500 |

## 9. 待拍板（测试协作者 / 峰哥）

1. **持仓从哪来**：只连模拟账户，就读不到真实持仓。可选：a) 峰哥在设置页手动录入持仓，或定期导出 IBKR 报表放进目录；b) 在模拟账户里照着真实持仓建一份。建议选 a。
2. **推送渠道**：Fiona 有没有程序可调用的入口？没有的话，是否改用 Telegram？
3. **IBKR 登录冲突**：用主用户名登录模拟账户，会不会把峰哥自己的实盘 TWS 或手机踢下线，待确认。如果会，就要按计划书开第二用户名。
4. **电池模式**：只在接电时不睡眠（建议），还是电池下也不睡眠？
