# 用 IBC 自动启动 IB Gateway

先在 MacBook 上把 Gateway 调通，再迁到 Mac mini 常驻。以后一直开着的是 Mac mini。MacBook 只用于这一步调试。

同一个 IBKR 账户同一时间只能有一台 Gateway 自启，否则会互相挤掉。开关是 `scripts/autostart.sh`：

- `off`：关掉这一台的自启，不删钥匙串。
- `on` 不带参数会拒绝，避免两台一起开。
- `on --confirm-other-off`：你已经在另一台执行过 `off`，才打开这一台并加载 launchd。

调试阶段：MacBook 开，Mac mini 关。迁移完成后反过来。手机 2FA 由峰哥本人确认。凭据各存本机钥匙串，不进仓库，也不在两台之间同步。

这次不做健康检查、Telegram 提醒、面板上的真实 Gateway 状态。不在云端登录。

## 第一步：MacBook 调试

自动按当前登录的 macOS 用户展开路径，不再写死旧用户名。合天连本机 `127.0.0.1:4001`。Mac mini 上的 Gateway 自启保持关闭；若还没装，就先不要在那边 `on`。

### 一键激活（推荐）

合入并同步主仓库后，确认另一台机器未同时开启同账户自启，然后在常驻目录执行：

```bash
bash ~/code/ibkrAI/restart/gateway/scripts/activate-local.sh --confirm-other-off
```

该脚本会先核验双机互斥确认与 `hold` 暂停状态，再自动完成 IBC 安装、机器配置写入、交互式钥匙串凭据录入（密文不回显，不进历史记录）、严格核验并优雅退出手动打开的旧 Gateway 进程（等待进程完全退出且端口释放）、启动前自愈校准 `~/Jts/jts.ini`（英文界面 + 清除内置代理），最后加载 `launchd` 守护并返回真实就绪退出码。如遇 `hold` 暂停，需重新录入凭据（加 `--reset-credentials`）或确认排查后加 `--clear-hold`。

> **手机扫码 Passkey 说明**：IB Gateway 10.54 若账号启用了 Passkey 二维码验证，首次冷启动及每周日 `15:00` 冷重启需在弹出窗口用手机扫一次二维码确认；周一至周六 `01:35 PM`（香港时间 13:35）的每日自动重启走会话令牌热重启，无需再次扫码。默认 `IBC_2FA_EXIT_INTERVAL_SECONDS=180` 留足扫码窗口，避免 60 秒误退已登录会话。

### 分步安装（手动排查用）

IB Gateway 用 IBKR 的离线版，装到 `~/Applications`。脚本不下载 Gateway，且启动时自动探测 `~/Applications` 中最高主版本（当前 `10.54`）并刷新支持目录缓存。

```bash
cd ~/code/ibkrAI/restart/gateway
bash scripts/install.sh
bash scripts/use-machine.sh macbook
```

### 存凭据

```bash
bash scripts/set-credentials.sh
```

按提示输入 IBKR 用户名和密码。密码不回显。写入的是这台 Mac 的登录钥匙串，服务名 `ibkr-gateway.ibc`。不会同步到 Mac mini。钥匙串若弹出访问确认，对 `/usr/bin/security` 选始终允许。

### 启动

```bash
bash scripts/install-launchd.sh
bash scripts/autostart.sh on --confirm-other-off
bash scripts/status.sh
```

`install-launchd.sh` 不加确认时只放 plist，不登录。`on` 不带 `--confirm-other-off` 会直接拒绝。`install-launchd.sh` 与 `activate-local.sh` 会拦截临时 worktree 路径，防止工作树清理后 `launchd` 失效。plist 在 `~/Library/LaunchAgents/com.fengge.ibkr-gateway.plist`。

### 手机 2FA

完整登录要峰哥在 IBKR App 上确认。看屏幕上的 Gateway，也看：

`~/Library/Application Support/ibkr-ibc/status/needs-2fa`

这个文件在的时候就是在等手机。确认成功后它会被删掉。每日自动重启通常不用再确认。周日冷重启要再确认。

这台会合盖、会睡眠，连接会被拆掉，那不是每日自动重启。唤醒后若进程还在且会话还在，可以接着用。进程没了且自启是开的，launchd 会再拉起，多半要再做一次 2FA。调试期间合盖之前最好先看完这一轮验收。

### 验证 4001 和引擎

引擎这一步仍在 MacBook 上，`.env` 保持：

```
IBKR_ENGINE_IB_HOST=127.0.0.1
IBKR_ENGINE_IB_PORT=4001
```

```bash
bash scripts/status.sh
curl -sS http://127.0.0.1:8787/healthz
```

`status.sh` 应显示 `127.0.0.1:4001` 有程序在听。`/healthz` 不经过面板登录，看里面的 `"connected": true`。没有 true 之前不要做第二步。

### 验收清单

- `use-machine.sh macbook` 成功，`status.sh` 里的机器是 macbook。
- `status.sh` 显示钥匙串用户名和密码都已设置，终端里没有打出密码。
- `autostart.sh status` 显示本机自启为开；Mac mini 上是关，或那边还没安装。
- 手机 2FA 点过，`needs-2fa` 文件已经不在。
- `127.0.0.1:4001` 有程序在听。
- MacBook 上合天的 `/healthz` 里 `connected` 为 true。
- Read-Only API 仍是峰哥自己在 Gateway 里看过的那个勾选。脚本默认不改它。

## 第二步：迁到 Mac mini 常驻

MacBook 上的验收都过了再做。Mac mini 常开、不休眠。macOS 用户名仓库里没有记录，不猜测，用这台当时登录的用户。

### 停用 MacBook 的 Gateway 自启

在 MacBook 上：

```bash
cd /path/to/ibkrAI/restart/gateway
bash scripts/autostart.sh off
bash scripts/status.sh
```

应显示自启为关，并且 `127.0.0.1:4001` 不再由这个 Gateway 监听（若手动开着的进程还在，先自己关掉）。钥匙串留在 MacBook 上，不删除，也不要抄到 Mac mini。

### 在 Mac mini 上安装并写入钥匙串

```bash
cd /path/to/ibkrAI/restart/gateway
bash scripts/install.sh
bash scripts/use-machine.sh mac-mini
bash scripts/set-credentials.sh
bash scripts/install-launchd.sh
```

再输入一次用户名和密码。这是 Mac mini 自己的登录钥匙串，和 MacBook 那份不是同步的。

### 启用 Mac mini 的 launchd 自启

确认 MacBook 已经 `off` 之后：

```bash
bash scripts/autostart.sh on --confirm-other-off
bash scripts/status.sh
```

进程退出后至少隔 30 秒再拉起。断电后来电并自动登录图形界面之后也会再拉起，那次是完整登录，要再做手机 2FA。

### 引擎怎么连 Mac mini

**引擎也迁到 Mac mini**：本机 `.env` 继续写 `IBKR_ENGINE_IB_HOST=127.0.0.1` 和 `IBKR_ENGINE_IB_PORT=4001`。Gateway 的 Trusted IPs 只留 `127.0.0.1`。这是后面的常态。

**引擎还留在 MacBook**：Gateway 已经不在 MacBook 上听 4001，不能再连 `127.0.0.1`。只走 Tailscale，不要做路由器端口转发，不要把 4001 暴露到公网或办公室局域网。

1. 两台都在同一个 Tailscale 网里。在 MacBook 上执行 `tailscale ip -4`，记下这台的 Tailscale 地址。
2. 在 Mac mini 的 Gateway 里，API 的 Trusted IPs 保留 `127.0.0.1`，再只加上 MacBook 的那个 Tailscale 地址。不要写成 `0.0.0.0`，不要加上局域网网段。IBC 的 `TrustedTwsApiClientIPs` 在普通 Gateway（`FIX=no`）上不生效，所以这一项要峰哥在 Gateway 界面里改。脚本不改。`AcceptIncomingConnectionAction=reject` 会拒绝不在信任列表里的连接。
3. 只改 MacBook 上合天的本机 `.env`（这个文件不进仓库）：`IBKR_ENGINE_IB_HOST` 写成 Mac mini 的 Tailscale 地址或 MagicDNS 名字（例如 `<your-machine>.<tailnet>.ts.net`），`IBKR_ENGINE_IB_PORT` 仍是 `4001`。然后重启 MacBook 上的合天。
4. 在 MacBook 上 `curl -sS http://127.0.0.1:8787/healthz`，确认 `connected` 为 true。通的是 Tailscale 上的 4001，不是公网。

面板本身仍然只绑各台自己的 `127.0.0.1:8787`，对外用已有的 `tailscale serve`。不要为了 Gateway 再开 Funnel。

## Gateway 会被设成什么样

| 项 | 行为 |
|---|---|
| API 端口 | `OverrideTwsApiPort=4001`（可用 `IBC_API_PORT` 改） |
| Read-Only API | 默认空，不改现有勾选 |
| ReadOnlyLogin | 固定 `no`。这是「要不要以免 2FA 的只读方式登录」，不是 API 那个勾选。固定 no，所以仍然要手机确认 |
| 受信任地址 | 见下一节 |
| 每日自动重启 | 默认本机时间 `01:35 PM`（`IBC_AUTO_RESTART_TIME`），冬夏令时全年落在合天每日维护窗（美东 00:15–01:45）内 |
| 启动前 `jts.ini` 校准 | `sanitize_jts_ini.py` 自动将 `[Logon] Locale` 校准为 `en`（IBC 3.24.2 仅识别英文按钮，不影响合天中文面板），并清除 `[Communication]` 中写死的 `HttpProxyHost`/`HttpProxyPort` 避免双层代理中断 SSL 握手（首次变更自动留存权限 `600` 的 `jts.ini.bak`） |
| 周日冷重启 | 默认本机 `15:00`（`IBC_COLD_RESTART_TIME`）。香港 15:00 始终晚于美东 01:00。这会完整退出再登录，需要 2FA |
| 自动登出 | 留空。IBC 规定两项都写时只保留自动重启 |
| 设置目录 | `~/Jts`。用 Gateway 原来的目录，避免丢掉已经保存的勾选 |
| 命令端口 | `0`，不打开 IBC 的 telnet 命令口 |

IBC 启动时会把 `IB Gateway <版本>.app` 改名为带 `-1` 的名字，避免 Gateway 不经过 IBC 自己重启。卸载脚本会在卸 launchd 时试着改回去。

## 只信任 127.0.0.1

IBC 3.24 的 `TrustedTwsApiClientIPs` **只在 `FIX=yes` 时生效**。我们跑的是普通 IB Gateway（`FIX=no`），所以这一项留空，不往里面加任何地址。IBC 说明里写了 `127.0.0.1` 始终允许连接。

另外把 `AcceptIncomingConnectionAction=reject`：不是受信任地址时弹出的连接确认会被拒绝，不会自动点接受。

请峰哥在 Gateway 里看一次：Configure → Settings → API → Trusted IPs，只留 `127.0.0.1`。`status.sh` 会读 `~/Jts/jts.ini` 的 `TrustedIPs=` 这一行并提示，但不会改文件。

## 2FA

- `ReloginAfterSecondFactorAuthenticationTimeout=yes`：手机没在 IBKR 的时限（默认 180 秒）内确认时，IBC 过几秒再发起一次登录。
- 人已经在手机上点了，但登录还没完成：再等 `SecondFactorAuthenticationExitInterval`（默认 60 秒）就退出。
- `IBC_2FA_TIMEOUT_ACTION=restart`：这种退出之后，IBC 自带的 `ibcstart.sh` 会马上再走一遍登录。若改成 `exit`，则由 launchd 隔 30 秒再拉起。

需要人确认时，脚本不会把 IBC 的原始行抄进自己的事件日志，只写固定的中文，例如「需要手机 IBKR App 确认登录（2FA）」。

钩子文件（以后做提醒时盯这个文件即可，本任务不发 Telegram）：

`~/Library/Application Support/ibkr-ibc/status/needs-2fa`

同目录还有 `needs-2fa.json`。登录完成或 API 端口已经在听之后，这两个文件会被删掉。

15 分钟内日志里出现 3 次整行 `Login failed`，或者出现「Too many failed login attempts」，会写下 `status/hold`，并 `launchctl disable` 再卸掉任务。只退出进程的话，KeepAlive 仍会把它拉起来，所以要先停用。这样就不会拿错误密码反复登录。处理完后：

```bash
bash scripts/status.sh --clear-hold
bash scripts/autostart.sh on --confirm-other-off
```

## 看状态和日志

```bash
bash scripts/status.sh
```

| 文件 | 内容 |
|---|---|
| `~/Library/Application Support/ibkr-ibc/logs/ibc.log` | IBC 原始日志。脚本不往这里写密码 |
| `~/Library/Application Support/ibkr-ibc/logs/gateway-events.log` | 中文事件，含 2FA 和登录失败暂停 |
| `~/Library/Application Support/ibkr-ibc/logs/launchd.out.log` | launchd 标准输出 |
| `~/Library/Application Support/ibkr-ibc/logs/launchd.err.log` | launchd 标准错误 |
| `~/Library/Application Support/ibkr-ibc/status/state` | starting / needs-2fa / running / hold / exited |
| `~/Library/Application Support/ibkr-ibc/status/needs-2fa` | 正在等手机确认时才有 |

launchd：

```bash
launchctl print "gui/$(id -u)/com.fengge.ibkr-gateway"
```

`status.sh` 会说钥匙串里有没有用户名和密码，不会把值打出来，也不会把 `config.ini` 的内容打出来。

## 卸载

```bash
bash scripts/uninstall.sh
```

只卸 launchd 任务，并尽量把被 IBC 改名的 Gateway 应用改回原名。不删 `~/Jts`，不删 IB Gateway，不删钥匙串。

```bash
bash scripts/uninstall.sh --delete-credentials   # 再删钥匙串里的用户名和密码
bash scripts/uninstall.sh --purge-support        # 再删整个 Application Support/ibkr-ibc（含 config.ini）
```

两个参数可以一起用。

## 常见故障

**2FA 超时。** 事件日志里会有「2FA 超时，IBC 将重新发起登录」。看手机 IBKR App。`status/needs-2fa` 还在就表示仍在等确认。周日 15:00（本机时间）冷重启一定会再要一次确认。

**端口被占用。** 启动脚本发现 `4001` 已有程序在听就退出，不会去结束那个进程。常见情况是人手动开着 Gateway，或上次没退干净。`status.sh` 会尽量用 `lsof` 列出监听进程。先自己停掉那个进程，再让 launchd 拉起。脚本隔 30 秒会再试一次，所以旧进程还在时，日志里会反复出现「端口已被占用」。

**钥匙串是空的或密码错。** 在这一台上跑 `set-credentials.sh`。另一台的钥匙串不会跟着变。错密码会导致 `Login failed`，三次之后出现 `status/hold`，launchd 会被卸掉。改完密码再 `--clear-hold`，然后在确认另一台是 off 的情况下 `autostart.sh on --confirm-other-off`。

**两台互相挤下线。** 先在不该登录的那台 `autostart.sh off`，再在要用的那台 `autostart.sh on --confirm-other-off`。调试阶段只开 MacBook。迁完只开 Mac mini。

**找不到 jars。** `~/Applications/IB Gateway 10.xx/jars` 不存在。安装的是在线自动更新版，或主版本和 `ibc.env` 里的 `IBC_TWS_MAJOR_VERSION` 不一致。`install.sh` 若找到 jars 会把主版本写到支持目录，启动时优先用检测到的版本。

**launchd 里的任务马上退出。** 看 `launchd.err.log`。没登录图形界面、钥匙串弹窗没点允许、或 Gateway 没装，都会这样。

## 变量

共用的在 `ibc.env`。机器差异在 `machines/mac-mini.env` 和 `machines/macbook.env`，由 `use-machine.sh` 抄到本机 `machine.env`。已经导出到环境里的同名变量不会被文件覆盖。下载地址必须包含 `IBC_VERSION` 这一串。自动启动不写在这些文件里，只写在本机的 `autostart` 文件。

## 这次没在真机上验证的事

云端没有你的 Gateway，也没有登录任何 IBKR 账户。下面要等在 Mac mini 或 MacBook 上部署时看：

- 钥匙串弹窗和登录会话里 `security` 能不能无提示读出密码
- IBC 是否认你这台机器上的 Gateway 目录布局和主版本
- 2FA 对话框的真实日志行是否和 IBC 3.24.2 源码里的句子一致
- 每日自动重启和周日冷重启的时钟
- `4001` 在自动重启之后是否仍由这个 Gateway 监听
- Read-Only API 勾选是否和你在界面上看到的一致（脚本默认不改它）
- MacBook 合盖再打开后，进程还在还是被 launchd 重新拉起，以及那次要不要 2FA
- Mac mini 的实际 macOS 用户名（仓库里没有写死）
