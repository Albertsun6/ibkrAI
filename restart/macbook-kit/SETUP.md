# 安装核对清单

这份清单给机主自己在 Mac mini（macOS，Apple Silicon）上勾。您已经决定：Claude Code、喂资料脚本、IB Gateway 由您本人安装。这里只写必须对齐的事项，不替您操作券商或 Anthropic 账号。

默认先用 **IBKR 模拟账户**。试运行结束、护栏和流程都看过，再考虑实盘。

---

## 1. IBKR 接口

任选一种官方入口（推荐先用 IB Gateway）：

1. **IB Gateway**（首选）或 **TWS**
   - 打开 API，**不要**勾「只读 API」（本系统有交易权限，但仍受本仓库护栏约束）
   - 先登录 **Paper** 模拟账户
   - 记下端口：Gateway 模拟常见 `4002`，TWS 模拟常见 `7497`；实盘 Gateway 常见 `4001`，TWS 实盘常见 `7496`
   - 本机 `config/default.yaml` 里 `ibkr_host` / `ibkr_port` 改成您的数字，或之后在网页设置里改（端口目前在 yaml）
2. **Client Portal Gateway**（备选）
   - 官方网页版接口。当前代码默认走 TWS API（`ib_async`）。若您改用 Client Portal，需要自己换连接层，不要用非官方通道

建议：在 IBKR 后台开一个**只给这台 Mac mini 用的第二用户名**，避免和您自己的 TWS / 手机互踢。第二用户名也要有交易权限。

账号号码不要写进简报或发给 Claude，只发股票代码、数量、期权要素。

## 2. Claude Code CLI

1. 按 Anthropic 当前文档安装 Claude Code 命令行（`claude` 能在终端里直接运行）
2. 用您的 **Claude Max** 账号在这台 Mac mini 上登录
3. 确认非交互可用：

```bash
claude -p "只回复：ok" --model opus
```

定时脚本调用的就是这种正常的 `claude -p`，并带上 `/overnight` 等短命令。不会模拟键盘，也不会做任何躲避检测的事。

仓库里的 `.claude/commands/` 和 `.claude/skills/` 请留在项目根目录，让 Claude Code 能读到。

## 3. Python 环境（喂资料脚本 + 网页）

在项目根目录：

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
```

先跑测试和模拟演示，确认本机 Python 没问题：

```bash
PYTHONPATH=src pytest
PYTHONPATH=src python -m fengge.demo
```

## 4. 启动网页

```bash
source .venv/bin/activate
PYTHONPATH=src python scripts/run_web.py
```

浏览器打开：http://127.0.0.1:48721

默认只绑在本机回环地址。外出请用您自己的加密远程方式连回家，不要把这个端口直接暴露到公网。

若希望开机后网页一直在，装 launchd（见下）。网页进程同时负责复核倒计时结束后发单，所以正式用的时候要让它保持运行。

## 5. 电源（您本人执行）

先看、不改：

```bash
sudo bash scripts/macos-power.sh --dry-run
```

确认无误再真正改（不睡眠、断电后来电开机、系统更新改手动）：

```bash
sudo bash scripts/macos-power.sh
```

装完在「系统设置 → 电池 / 能源」里看一眼。

## 6. 定时任务

```bash
bash scripts/install_launchd.sh
```

会装：07:30 / 16:00 / 20:00 / 20:40 / 22:00（以及冬令时对应的晚一小时）、每 30 分钟增量检查、以及网页保活。脚本按**美东时间**判断该不该跑；宏观补充只在 `config/macro_calendar.yaml` 列出的日期运行。

卸掉：`bash scripts/install_launchd.sh --unload`

改完宏观日历或假期文件，不用重装 plist。

## 7. 接到真实 IBKR / Claude

网页或 `data/settings.json` 里：

- `mock_ibkr`: `false`（并保证 Gateway/TWS 已登录）
- `mock_claude`: `false`（并保证 `claude` 已登录）

也可以临时：

```bash
PYTHONPATH=src python scripts/run_feed.py premarket --force --live-ibkr --live-claude --manual
```

---

## 您必须自己做的下一步

1. **登录 IBKR**：在 Mac mini 上打开 IB Gateway 或 TWS，先用模拟账户，打开 API。
2. **登录 Claude Code**：在同一台机器完成 `claude` 登录，并用上面的 `-p` 命令试一次。
3. **填白名单**：打开设置页，把允许自动交易的股票/ETF 亲手加进去。新买的持仓不会自动获得交易权。
4. **给持仓打标签**：长期 或 波段。没打的先按长期，并会提醒您去补。
5. **核对手动数字**：单笔上限、每日上限、复核秒数、异动门槛、Claude 用量警告/硬顶。改完立刻生效。
6. **先模拟、后实盘**：试运行结束、您自己同意之前，不要切实盘。切实盘必须：设置里选「实盘」**并且**勾选确认。只改其中一项，护栏仍会拦截。
7. **（建议）第二用户名**：避免和您自己的交易软件互踢。
8. **通知通道**：默认写在网页「提醒」里。若要 webhook 或邮件占位，在设置页改通道。邮件目前只是占位，不会真的发出去。

未完成 1–3 之前，系统可以在模拟模式下自己跑通；不会碰到您的真实资金，也不会调用您的 Claude 额度。
