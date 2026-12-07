# IBKR AI

## 在 Mac 上使用合天

已经拿到内测包的使用者，双击 `合天.app.zip` 解压，把 `合天.app` 拖到「应用程序」，再双击打开本机设置。桌面包面向 Apple Silicon（M 系列），已内置 Python、引擎和 IBKR API。连接券商前需另外安装并登录 TWS 或 IB Gateway。首次启动显示账户未绑定。连接表单预选 TWS 模拟盘和端口 7497，交易关闭。本地签名的包首次打开可能需要在 macOS 的「隐私与安全性」中单独允许。[使用与配置说明](restart/engine/deploy/macos/使用说明.md) · [逐项验收](restart/engine/deploy/macos/验收清单.md)

| 我想做什么 | 入口 |
| --- | --- |
| 使用 AI | 在「本机设置 → AI 助手」验证自己的 Gemini API 密钥，再选择是否允许账户分析。已有 Codex CLI 登录的用户可在交易台手动选择 Codex。[密钥、订阅和数据授权](restart/engine/deploy/macos/使用说明.md#使用-ai-助手) |
| 使用云备份或换机 | 客户用受邀邮箱收验证码，用另存的恢复码解密。运营方集中配置 Supabase、私有存储和发件邮箱。[运营配置示例与部署步骤](restart/engine/deploy/supabase/README.md) |
| 自己从源码打包 | 在 M 系列 Mac 安装原生 Python 3.12 和 macOS 命令行工具，克隆取得本版本后，在仓库根目录运行下列命令。[构建、离线依赖和运营包说明](restart/engine/deploy/macos/README.md) |
| 了解与旧版本的差异 | [部署对比与架构图](restart/engine/deploy/macos/变动说明.md) · [架构决策记录](docs/adr/README.md) |
| 查阅验收结果 | [0.2.4 上游整合与安装包](docs/reviews/Mac桌面0.2.4上游整合验收.md) · [0.2.3 设置页与升级](docs/reviews/Mac桌面0.2.3设置页验收.md) · [0.2.2 交易、AI 与换机](docs/reviews/Mac桌面0.2.2验收记录.md) |

```bash
bash restart/engine/scripts/build-mac.sh
```

产物是 `dist/合天.app.zip` 及同目录的 SHA-256 校验文件。默认构建可独立启动，无需云项目、邮箱、AI 密钥或 TWS 账号。运营方要让受邀用户开箱即用云备份，可从[空白云配置示例](restart/engine/config/desktop-cloud.example.json)准备本机文件，再显式运行 `bash restart/engine/scripts/build-mac.sh --with-cloud`。

### 哪些文件进入公开仓库

- **继续提交**引擎 YAML、挂单规则、自选和选股配置、通用机器配置、依赖锁和示例文件。修改公开规则时可照常提交。
- **真实部署值**放在被忽略的 `restart/engine/.env` 或 `restart/engine/.local/`。源码环境变量见 [.env.example](restart/engine/.env.example)。桌面用户的 Gemini 密钥和云登录凭据由本机钥匙串保管。发件邮箱及 SMTP 应用专用密码在 Supabase 控制台维护。客户邮箱、恢复码、账户数据库及导出的加密备份均留在 Git 之外。
- 提交前用 `git add` 选择要提交的文件，再执行 `python3 scripts/check_public_config.py` 和 `git diff --cached --stat`。检查读取暂存区，能发现强行加入的忽略文件、已知格式的密钥及误填在配置里的邮箱和密码。收到报告时先撤下对应文件或把值移到本机，再检查一次。已推送过的真实密钥需要在对应服务撤销并更换。[公开构建与凭据边界](docs/adr/0016-public-build-and-local-config.md)

开发者可在克隆后执行一次 `git config --local core.hooksPath .githooks`，让每次提交自动执行同一检查。若本项目已有其他提交钩子，请在原钩子里调用检查脚本，以保留原有检查。Git 还会单独记录提交作者邮箱；这个元数据由个人 Git 身份设置决定。

使用 Fork 开发时，`origin` 指向自己的 Fork，`upstream` 指向源仓库。功能分支通过本地回归后推到 `origin` 的同名分支，再从 Fork 向 `upstream` 提交 PR。

## 仓库原有部署

本仓库是 IBKR AI 项目的总仓库。2026-10-03 起，所有炒股策略项目并入这里，分成两个区。项目台账见 [PROJECT.md](PROJECT.md)，待办见 [TODO.md](TODO.md)。

## 现行系统（合天）

正在跑的是 [`restart/engine`](restart/engine/README.md)（合天）。一页说明见 [docs/现行架构.md](docs/现行架构.md)，完整操作手册见 [docs/合天操作手册.md](docs/合天操作手册.md)，架构决策索引见 [docs/adr/README.md](docs/adr/README.md)（`ADR-0001`–`ADR-0008`）。

- 本机 IB Gateway，实盘端口约 **4001**；面板只绑 `127.0.0.1:8787`。
- 账户读取走合天 `/assistant/v1`（Bearer 或 HMAC）。Cursor 侧 IBKR MCP 不用于读这份账户。
- **默认不调用 `placeOrder`。** 只有环境变量 `IBKR_ENGINE_TRADING_ENABLED` 为 `1` / `true` / `yes` / `on`、本次确认已武装守卫、并且 Gateway 未勾选 Read-Only API 时，才会调用原来的 `placeOrder`。`config/engine.yaml` 的 `trading.enabled` 加载器不读。

`docs/架构决策_2026-09-11.md` 里「不跑 Gateway」已退役（文件保留，文首有横幅）。`restart/macbook-kit` 已归档，不是部署目标。

## 两个区

### 旧方案（原位保留）

Claude 云端 routine + IBKR 官方 MCP 只读巡检，加随问面 skill F2–F7。下面这些顶层路径都属于旧方案，**保持原位、不移动、不改名**，因为云端 routine clone `main` 后直接读这些路径，挪走会让巡检失效：

- `CLAUDE.md`、`USAGE.md`、`.gitignore`
- `.claude/`（根目录的 skill）
- `prompts/`、`universe/`、`rules/`、`state/`、`reports/`、`tests/`、`decisions/`、`docs/`、`操作指令/`
- `claude/reports` 分支（routine 产出）
- 仓库不放 `.mcp.json` 的规定不变

旧方案原来的说明保留在本文件下半部分（「ibkrAI · 个人 AI 辅助美股交易（IBKR）」一节起）。

### 重启版（`restart/`）

原名「AI 辅助炒股（重启）」的美股监控方案。现行运行的是 [`restart/engine`](restart/engine/README.md)（合天）。计划书、调研、起步包和已归档的 MacBook 改造版也在 [`restart/`](restart/README.md) 下面。说明见 [restart/README.md](restart/README.md)。

---

# ibkrAI · 个人 AI 辅助美股交易（IBKR）

> 本节是 2026-09-11 旧方案原文，给仍 clone `main`、按这些路径读规则的 routine 留档。「只用官方 MCP、不跑 Gateway」已退役。合天的报单口径见上文「现行系统」：默认不调用 `placeOrder`，三把条件同时成立才会调用。

架构与功能的当时记录见 [docs/架构决策_2026-09-11.md](docs/架构决策_2026-09-11.md) 与 [docs/功能规格_v1_2026-09-11.md](docs/功能规格_v1_2026-09-11.md)。

旧方案一句话（已退役，勿当现行）：只用 IBKR 官方 MCP connector 接账户；云端 routine 做只读巡检并把报告推到 `claude/reports` 分支；随问面（手机 claude.ai、本机 Claude Code）做分析与起草。下单是否发生以合天 `trading/submit.py` 为准，不按这句判断。

## 目录

| 目录 | 用途 | 谁写 |
|---|---|---|
| `docs/` | 架构与规格决策 | 人 |
| `prompts/` | 三条 routine 的保存提示的版本化副本（routine 不读取本目录） | 人 |
| `.claude/skills/` | 随问面的六个 skill：F2 单标的、F3 选股、F4 大盘、F5 期权组合、F6 持仓动作、F7 账户层 | 人 |
| `universe/` | 选股候选池与常用合约 ID | 人 |
| `rules/` | v1 为空，规则以后加 | 人 |
| `reports/` | routine 产出的巡检报告（`claude/reports` 分支） | routine |
| `state/` | 持仓快照与 `last_run.json`（`claude/reports` 分支）。字段约定 B 见 [docs/last_run.md](docs/last_run.md) | routine |
| `tests/` | 上线前 9 条实测断言与结果 | 人 + 会话 |

## 分支约定

- `main`：受保护；只放人写的内容。
- `claude/reports`：routine 唯一可写分支；报告与状态按日期分文件，不覆盖。
