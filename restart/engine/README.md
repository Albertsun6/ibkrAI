# 合天

> **现行权威规程提示（`v1.43.1`）**：本文保留早期启动基线说明；最新全模块架构、双环境隔离与操作规程请以 [docs/现行架构.md](../../docs/现行架构.md)、[docs/合天功能规格_WBS.md](../../docs/合天功能规格_WBS.md) 与 [docs/合天操作手册.md](../../docs/合天操作手册.md) 为准。

> 名字：给人看的名字统一叫「合天」（峰哥 2026-10-05 定，旧称「炒股助手」「IBKR 引擎」），后台英文名**不变**：目录 `restart/engine`、MacBook 上的 `~/ibkr-engine`、后台服务 `com.fengge.ibkr-engine`、钥匙串项 `ibkr-engine.*`、命令 `ibkr-engine`、Python 包 `ibkr_engine`、环境变量 `IBKR_ENGINE_*`。

常驻目标是办公室 Mac mini 上的 Python 服务。现役进程在 MacBook 的 `~/code/ibkrAI/restart/engine`（数据目录 `restart/engine/data`；迁到 Mac mini 之前以 MacBook 为准，见仓库 [`docs/现行架构.md`](../../docs/现行架构.md) 与 [`docs/合天操作手册.md`](../../docs/合天操作手册.md)）。它连本机的 IB Gateway / TWS。

**老安装默认不向 IBKR 报单；新安装默认能下单，手动单每一笔都要本人确认**（ADR-0038）；自动交易每条计划确认一次，之后自己下单（ADR-0043）。环境变量 `IBKR_ENGINE_TRADING_ENABLED` 写成 `false` 时一律不能下单；老安装没写也算关。关着时，`placeOrder` 抛错，意向单停在 **待确认**。只有下面三件同时成立，`trading/submit.py` 才会调用原来的 `placeOrder`：交易开关已打开；本次确认通过守卫并已武装凭证；IB Gateway / TWS 没有勾选 **Read-Only API**（只读时网关拒绝写请求，合天不探测这一项）。yaml 的 `trading.enabled` 加载器不读，不能用来打开开关。

新安装跟着 Gateway 登录的账户走，自动识别实盘还是模拟盘，两种账户各记各的账本；认不出就不能下单、也不记账。老安装默认模拟盘（Gateway **4002** / TWS **7497**）；实盘是 Gateway **4001** / TWS **7496**。只有个人目录 `engine.yaml` 的 `account.mode` 和本机环境变量 `IBKR_ENGINE_ACCOUNT_MODE` **都**写成 `live` 才会连实盘端口。两把锁：

1. 软件锁：没有本人逐单确认，`placeOrder` 一律抛错。交易开关打开且本次确认武装凭证后，守卫会临时放行这一次调用。测试会 grep 整棵树，确认调用只出现在这条路径。
2. 网关锁：IB Gateway / TWS 的 **Read-Only API** 由人勾选。勾着时，即使软件放行，网关也不接受报单。合天不再发任何写请求去探测只读，因此通常收不到 321。面板顶上是灰色说明（请峰哥自查已勾选），不是红/黄告警；若 Gateway 自己回了 321，则显示「网关只读已确认（收到 321）」。未确认只读不会把连接标成降级，也不发报警。

面板顶栏不再放状态胶囊（包括 **真实**、访问方式、运行中、已连接）。这些在「状态」页。不再显示「真实·可下单」（旧称「真实账户·只读」/ LIVE 只读）。仓库里不写真实账户号。没有实时权限时持仓价标「延时」。收盘价、冻结价、中间价各自标注，不再把收盘价标成延时。

---

## 架构

```mermaid
flowchart TB
  subgraph macmini [Mac mini]
    GW[IB Gateway / TWS<br/>Read-Only API 由人勾选]
    ENG[ibkr-engine]
    DB[(SQLite WAL<br/>data/engine.db)]
    WEB[面板 127.0.0.1:8787]
    ENG -->|官方 ibapi 套接字<br/>placeOrder 默认关| GW
    ENG --> DB
    ENG --> WEB
  end
  SIG[信号层<br/>订阅行情 + 可插拔策略<br/>自带 EXAMPLE YAML] --> DEC[决策层<br/>算目标仓位 + 决策理由]
  DEC --> RISK[写草稿前的检查]
  RISK -->|通过| DRAFT[草稿 → 待确认]
  RISK -->|不通过| LOG[只记日志 / webhook<br/>不写草稿]
  DRAFT --> OBS[执行层观察<br/>峰哥在 IBKR 里报的单]
  OBS --> FILL[已报 → 部分成交 → 全成]
  WEB -->|暂停 / 恢复 / 否决<br/>确认后才可能报单，默认关| DRAFT
  ASSIST[炒股小助<br/>远端云电脑] -->|HTTPS 命令 API<br/>token 或 HMAC| WEB
  WEB -->|事件 webhook| ASSIST
  TS[tailscale serve<br/>内网 HTTPS] --> WEB
```

三层职责：

| 层 | 做什么 | 不做什么 |
|---|---|---|
| 信号层 | 订行情；策略接口可替换；自带一份标明 EXAMPLE 的 YAML | 不编峰哥的真实交易规则 |
| 决策层 | 用规则算目标仓位，产出带「决策理由」的意向单 | 不碰 IBKR 报单接口 |
| 执行层 | 连上 / 断线重连（退避）/ 心跳 / 节奏限制；把通过风险门的意向写成草稿；观察已经报出的单和成交，回写状态 | **默认不** `placeOrder`。三把条件见文首 |

订单状态（每次转移都立刻写入 SQLite WAL）：

`草稿 → 待确认 → 已报 → 部分成交 → 全成`，另有 `撤单`、`否决`、`过期`。

超过草稿 TTL 的待确认单进入「过期」，不补发。默认仍然不调用 `placeOrder`。账户由 **IB 香港（IB Hong Kong）** 托管。PDT 在过渡期是否适用待验证，代码里不做硬编码判断。

崩溃后从磁盘恢复。幂等键保证重启不重复写草稿、不重复发同一条事件报告。

单笔金额、单标的股数、单标的名义、当天亏损这四道上限已经取消，不换新数字。面板上也不再显示「日内熔断」。挡住下单的是峰哥对每一笔的确认。规则草稿仍有每天张数上限。

挂单草稿页可以打一句中文，生成限价或止损限价草稿。模型用本机 Cursor SDK，key 放环境变量 `IBKR_ENGINE_CURSOR_API_KEY` 或钥匙串 `ibkr-engine.cursor-api-key`，不要写进仓库。认不全而且模型不可用时，不出草稿。交易开关默认关着，点确认也不会报单。

新闻页（`#news`）只读，列表默认中文。公开 RSS 始终可拉；Finnhub 用 `IBKR_ENGINE_FINNHUB_API_KEY` 或钥匙串 `ibkr-engine.finnhub-api-key`。分析默认是规则，结论是中文。标题和摘要的翻译用 `IBKR_ENGINE_NEWS_LLM_API_KEY`（钥匙串 `ibkr-engine.news-llm-api-key`）、`IBKR_ENGINE_NEWS_LLM_BASE` 和 `IBKR_ENGINE_NEWS_LLM_MODEL`，不必另开 `IBKR_ENGINE_NEWS_LLM`。`IBKR_ENGINE_NEWS_TRANSLATE=0` 或翻译失败时仍显示英文，原文保留。译文缓存在数据目录 `news_translations.json`。分析和翻译合计每天最多调用模型 500 次，用 `IBKR_ENGINE_NEWS_AI_DAILY_MAX` 改；用完改用规则结论，美东第二天恢复。同一条连续失败 3 次停 6 小时。要让模型做利好利空再设 `IBKR_ENGINE_NEWS_LLM=1`。重要条目写在数据目录 `news_push.json`。这个文件给以后的例程读，新闻页自己不发 Grok Bot，也不下单。

---

## 目录

```
restart/engine/
  README.md
  pyproject.toml
  .env.example                 # 部署填空模板，密钥留空
  defaults/                    # 程序自带的中性默认值，升级会覆盖，不要改
    engine.yaml                # 模拟盘、面板只在本机
    order_rules.yaml           # 空规则
    stock_picks.json           # 空名单
  data/user/                   # 个人目录（不进 git），见下面「个人目录」
  config/
    example_strategy.yaml      # 示例策略，live 已停用（enabled: false）
    order_rules.template.yaml  # 带注释的规则模板
    company_names_zh.yaml      # 持仓页公司中文名。没有的显示「—」
    company_profiles.json      # 个股详情页公司概况（SEC EDGAR 公开数据），可选
    engine.yaml、order_rules.yaml、stock_picks.json、stock_dossiers.json、watchlist_panel.json
                               # 拆分前的旧文件，只给老安装首次升级时复制用，面板不再读
  src/ibkr_engine/
    ib/safe_client.py          # placeOrder 守卫（唯一允许定义该方法的地方）
    ib/ibapi_session.py        # 官方 ibapi，只观察
    ib/fake.py                 # 测试用假客户端
    signal/  decision/         # 信号层 / 决策层
    risk.py  state_machine.py  # 风险门 / 状态机
    runtime.py                 # 主循环
    web/                       # FastAPI 面板 + 命令 API
  deploy/
    launchd/                   # macOS 开机自启
    systemd/                   # Linux 可选
    tailscale/funnel.md        # 首选公网入口
    cloudflare/                # 附录，备选
  scripts/                     # install / uninstall / keychain / run
  tests/                       # 全部对着假 IB 跑
```

AI 和开发者先读仓库根目录的 [AGENTS.md](../../AGENTS.md)。

本目录是新方案。改这里的代码时，不动仓库根目录的 `CLAUDE.md` 铁律、`.claude/`、`prompts/`、`universe/`、`rules/`、`state/`、`reports/`、`tests/`、`decisions/`、`docs/`、`USAGE.md`、`操作指令/`，也不改 `restart/macbook-kit/`。

---

## 个人目录

自己的设置和名单放在 `<数据目录>/user/`，默认 `restart/engine/data/user/`。它不进 git，升级不碰；实盘和模拟盘的数据目录不同，各有一份。设计见 [ADR-0037](../../docs/adr/0037-personal-dir-and-neutral-defaults.md)。

| 文件 | 内容 | 没有时 |
|---|---|---|
| `engine.yaml` | 只写和 `defaults/engine.yaml` 不同的项 | 用程序默认 |
| `order_rules.yaml` | 挂单规则，字段见 `config/order_rules.template.yaml` | 空规则，不出草稿 |
| `stock_picks.json` | 选股名单 | 空名单 |
| `stock_dossiers.json` | 个股档案 | 不显示档案 |
| `watchlist_panel.json` | 面板「关注」，由面板写 | 空，第一次加关注时创建 |
| `.layout.json` | 首次启动写下的记录，不要改 | 有旧库时触发一次接管 |

优先级：命令行 > 环境变量（含 `.env`）> 个人目录 > 程序默认。用 `--config` 指定文件时，那份就是完整配置，不再叠加。

新装第一次打开面板会弹「首次配置向导」，不用改文件；以后在「设置 → 账户 → 首次配置向导」重新打开。向导不用选实盘还是模拟盘，也没有下单开关：账户自动识别，能不能下单看 Gateway 的 Read-Only API。

可选功能（ADR-0039）在「设置 → 功能」开关，存在 `user/engine.yaml` 的 `features:`，也可以用环境变量固定：`IBKR_ENGINE_FEATURE_NEWS`、`_PICKS`、`_OWNERS`、`_AI`、`_VOICE`、`_GRID`，值为 `1` 或 `0`。没写就是全开；只有新安装会写下默认值（开新闻、选股，其余关）。

手工连实盘：在 `user/engine.yaml` 写下面两行，再把 `.env` 的 `IBKR_ENGINE_ACCOUNT_MODE` 改成 `live`。只改一处仍是模拟盘。

```yaml
account:
  mode: live
```

老安装升级后第一次启动，会自动把 `config/` 里的旧设置复制过来，只补缺的文件，原文件不动。旧设置读不到时拒绝启动，不会悄悄换成默认值。

---

## 使用者必须自己做的事

这些不能交给脚本或云端会话：

1. 先在 MacBook上用 [`../gateway/README.md`](../gateway/README.md) 的 IBC 把 Gateway 调通，再迁到 Mac mini 常驻。端口都是 **4001**。同一时间只开一台自启：调试时开 MacBook，迁完开 Mac mini。Read-Only API 仍由峰哥在 Gateway 里自己勾选，IBC 默认不改这一项。手机 2FA 仍由峰哥本人确认。
2. Configuration → API → Settings：打开套接字客户端，端口 **4001**（TWS 则 **7496**）。
3. **勾选 Read-Only API**。合天不会探测、也不会因未确认只读而报警；面板只留灰色说明请峰哥自查。软件锁始终有效。
4. **Master API client ID = 71**（峰哥 2026-10-05 已确认，和合天的 `account.client_id` / `IBKR_ENGINE_IB_CLIENT_ID` 相同，且不能是 0）。请在 Gateway → Configure → Settings → API → Settings 再核对一次仍是 71。这样网页、App、TWS 的手动单会通过 `openOrder` / `orderStatus` / `execDetails` 实时推到合天，面板在下一次 tick（默认 2 秒）的推送里就能看到，不必等对账。若这里不是 71，实时推送到不了本引擎，只能靠大约 30 秒一次的 `reqAllOpenOrders` 兜底。`/healthz` 的 `last_foreign_order_at` 是最近一次收到非本 client 订单或成交回调的 UTC 时间；空字符串表示还没收到，用来判断推送是否生效。代码读不到 Gateway 的加密配置，所以这一项只能由峰哥在界面上确认。
5. 选 paper 还是 live：默认是模拟盘。连实盘见上面「个人目录」。
6. 炒股小助仍要 token 或 HMAC。面板本身不登录：`token` 模式打开即进；部署用的 Tailscale 模式只认身份头，不必填面板 token。
7. `tailscale funnel reset`，再 `tailscale serve --bg 8787`。不要开 Funnel，不要开路由器端口。
8. **下单**：老安装默认不报单，新安装默认能下单，手动单每一笔都要本人确认（见文首）。面板「确认下单」只有在交易环境变量打开、本次确认武装守卫、且 Gateway 未勾 Read-Only API 时才会 `placeOrder`。yaml 的 `trading.enabled` 加载器不读。

---

## Mac 安装包（ADR-0040）

给不装 git 和开发工具的人用。使用说明见 [`docs/hetian-install.html`](../../docs/hetian-install.html)。打包（要联网和 uv，只写到 `restart/engine/dist/`，不发布）：

```bash
python3 scripts/build_mac_package.py
```

更新地址默认是本仓库的 GitHub Releases，可用 `--source` 换成别处；写成 `--source ""` 就不联网升级，要双击新安装包。程序装在 `~/Library/Application Support/Hetian/`，和下面从仓库运行的安装互不影响。改了安装、升级或备份的代码，先打一个不带更新地址的包，再在 Mac 上跑隔离实测：

```bash
python3 scripts/build_mac_package.py --source ""
python3 restart/engine/tests/mac_install/run_e2e.py restart/engine/dist /tmp/hetian-e2e
```

## Mac mini 安装

目标：macOS、Apple Silicon。需要 **Python 3.11+**（建议 3.12，python.org 或系统自带均可，不强制 Homebrew）。

```bash
cd /path/to/ibkrAI/restart/engine
bash scripts/install.sh
```

脚本会：建 venv、先装 `vendor/ibapi-10.54.01`（官方 TWS API 10.54.01 的 Python 客户端，PyPI 没有这个版本）、再装本包和测试依赖、复制 `.env.example` → `.env`、跑测试。来源、校验和、客户端版本见 [`vendor/PROVENANCE.md`](vendor/PROVENANCE.md)。然后：

```bash
# 密钥（任选其一）。面板不登录，不必设 panel-token。
# A) 编辑 .env，填 IBKR_ENGINE_ASSISTANT_TOKEN（或 HMAC）
# B) 钥匙串
bash scripts/keychain.sh set assistant-token   # 接着输入自己的长随机串，屏幕上不显示
bash scripts/keychain.sh set assistant-hmac    # 接着输入 HMAC 密钥

# 确认 .env 里：
#   IBKR_ENGINE_ACCOUNT_MODE=live
#   IBKR_ENGINE_IB_PORT=4001
#   IBKR_ENGINE_PANEL_AUTH=tailscale
#   IBKR_ENGINE_FLEX_QUERY_ID=（Client Portal 里那条 Activity Flex 的 Query ID）
#   IBKR_ENGINE_FLEX_TOKEN=（或钥匙串：bash scripts/keychain.sh set flex-token）

# 开机自启 + 崩溃自动拉起（LaunchAgent：RunAtLoad + KeepAlive，10 秒节流）
bash scripts/install-launchd.sh
```

卸掉：

```bash
bash scripts/uninstall.sh
```

### 已有机器升级 ibapi

部署会把 `restart/engine` 同步到现役目录，不覆盖 `.env`、`.venv`、`data`。不要重跑 `install.sh`。在现有虚拟环境里执行：

```bash
cd ~/ibkr-engine
.venv/bin/python -m pip install --upgrade "./vendor/ibapi-10.54.01"
.venv/bin/python -c "import ibapi; from ibapi.server_versions import MAX_CLIENT_VER; print(ibapi.__version__, MAX_CLIENT_VER)"
launchctl kickstart -k "gui/$(id -u)/com.fengge.ibkr-engine"
```

打印应为 `1054.1 228`。当初若是 `pip install -e .`，同步过来的源码在这一次 launchd 重启后生效。`ibapi` 装在 `.venv` 里，必须单独执行上面的 pip。`pip install -e .` 不会从 PyPI 再装 `ibapi`。launchd 只重启这一次。

Linux 备选：`deploy/systemd/ibkr-engine.service`。Mac mini 用 launchd，不用 systemd。

前台调试：`bash scripts/run.sh`。日志在 `data/logs/engine.log`，按自然日切割，默认留 30 天。

---

## 面板

- 地址：本机 `http://127.0.0.1:8787`。只绑回环。
- **部署鉴权（`web.panel_auth: tailscale`）**：不设登录页。只接受 `tailscale serve` 代到 127.0.0.1、并带 `Tailscale-User-Login` 的请求。缺头（Funnel、本机 curl）返回 403。可选 `web.tailscale_allowed_logins`。
- **代码默认 `token`**：打开首页和页面、接口即进。不看 cookie，不校验面板 token，没有登录页。用 `IBKR_ENGINE_PANEL_AUTH=token` 可覆盖部署默认。
- 能看：净值 / 超额流动性 / 保证金、当日盈亏金额和百分比、自存净值曲线、本周本月今年累计盈亏、持仓现价市值未实现（含期权到期日行权价方向乘数和占净值）、当前挂单（引擎单 / 手动单）、成交页（本地库里的历史成交，默认最近一个有成交的美股交易日，可改日期；日间/夜间在右上角消息旁边切换，全站共用）、保证金分级、Greeks 汇总、本地日报。
- 当日盈亏百分比口径：`dailyPnL ÷ (净值 − dailyPnL)`，近似上一交易日净值；当天出入金会偏差。面板每个数字旁标更新时间和口径（H04）。
- 持仓现价改走 `reqAccountUpdates` → `updatePortfolio`（一个订阅覆盖全部持仓，休市给收盘价），不再只靠示例策略的 AAPL/SPY 行情。
- 持仓页不再单列到期和乘数（这两列留在期权页）。代码旁是公司中文名，来自 `config/company_names_zh.yaml`（`engine.company_names_zh` 可改路径）。表里没有的显示「—」，不调用 `reqContractDetails`。未实现盈亏和百分比分成两列。未实现盈亏百分比 = 未实现盈亏 ÷ |averageCost × 数量|：IB 期权的 averageCost 已是每张成本（含乘数），不再乘乘数；分母取绝对值，空头同样亏为负、赚为正，和 IBKR 网页一致。总成本 = averageCost × 数量的绝对值，空头记负数（#118），这样每行和合计都满足 市值 − 总成本 = 未实现盈亏。表头可点排序。数据来源那行说明收在默认收起的「消息」里。断线、延时、节奏告警、熔断这些标签仍在顶栏。
- 净值曲线和历史盈亏来自 Flex 按日净值与本地面板每日快照的合并。面板区间：1 周 / 1 月 / 3 月 / 年初至今 / 1 年。不足标「数据不足」。
- Flex 报表（H01）：配置了 token + Query ID 后，合天会自动拉 Activity Flex（XML）。从未成功过则首次立刻补历史；之后默认每天美东 21:30 拉一次（`flex.fetch_after_et`，IBKR 日报表更新之后）。按日净值写入本地 SQLite，和面板当日快照合并（已有 live 行不覆盖）。历史收益金额 = ΔNAV − 出入金，百分比为剔除出入金后的日收益链式 TWR。令牌只从环境变量 / 钥匙串读。
- 保证金缓冲阈值默认黄 5% / 橙 2.5% / 红 1.25%（超额流动性 ÷ 净值）。黄线对齐 IBKR 大约 5% 的 Cushion。橙、红按一半往下排，建议，待峰哥定。写在 `risk.cushion_yellow / cushion_orange / cushion_red`。
- 提醒（保证金缓冲、成交、期权到期前 3 天）走现有 webhook，同一 `event_key` 不重发。本地日报收盘后生成 Markdown，面板可看，**不自动发送**。
- 能按：状态页上的「暂停运行」「恢复运行」、否决一张草稿。顶栏不放这个按钮。
- 顶栏从左到右是「合天」、导航、日间夜间、消息，然后美东时间和本地时间（时区在首次配置向导里选，老安装仍是香港）（12px，比导航 14px 略小），最右是盘段（盘前 / 盘中 / 盘后 / 夜盘 / 休市·周末 / 休市·假日 / 早收盘）。账户模式、连接、告警在「状态」页。live 是小灰标 **真实**，不再显示「真实·可下单」。访问方式（**Tailscale 内网免登录** 或 **内网直接打开**）也在状态页。
- 顶上灰色说明：未确认时写「每一笔都要你本人确认。网关 Read-Only API 无法自动确认，勾着就发不出订单」；若 Gateway **自己**回 error 321（中英文「只读模式」）则写「网关只读已确认（收到 321）」。合天**不会**再发绑定类请求去「探测」只读——`reqOpenOrders` / `reqAutoOpenOrders` 会让 Gateway 弹「API 客户端试图获取写权限」。未确认只读不标连接降级、不发报警。
- 无实时权限时状态页出现 **延时行情**，持仓现价旁标「延时」。行情类型默认请求冻结（2）：盘中仍是实时，收盘后是冻结数据；没有实时权限才切一次到延时冻结（4）。冻结不当作延时，也不当作下单用的实时参考价。现价列只显示一个主价格。盘外时市值和盈亏仍按盘外价计算。夜盘和盘前盘后都走同一条 SMART 行情，不再另订 OVERNIGHT（`ADR-0010`）。休市时市值和当日盈亏变灰。当日盈亏列说明在「说明」页：IB 口径和美东 23:55 重置；周末和假日显示上一交易日重置前的最后一笔。日涨跌% 是当日盈亏相对市值，不是价格涨跌幅。业务页不写「行情截至」「报价时间」这类说明。
- IB 订阅节奏：持仓 / PnL / 账户摘要 / `reqAccountUpdates` 每个连接只订一次。2 秒 tick 只跑状态机 / 风险 / 面板，不向 IB 发请求。心跳读配置 `heartbeat_sec`（默认 30）发 `reqCurrentTime`，2 倍间隔无回复判过期。对账默认 60 秒一次（可配 30–60，超出收到边界），只用 `reqAllOpenOrders` + `reqExecutions`（不绑定 client，不用 `reqOpenOrders` / `reqAutoOpenOrders`，clientId 不能是 0）。成交默认按时间增量（`ib.executions_full_replay: false`）：`ExecutionFilter.time` 用 `yyyymmdd-hh:mm:ss`，钟面是 `ib.gateway_timezone`（默认跟随这台电脑的时区，Gateway 按本机当地时间比较这个字段）。只拉上次见到的成交时间再往前 2 分钟之后的新成交；进程里还没有水位时，第一次只看 `executions_lookback_hours`（默认 24 小时）。配成 true 才恢复空过滤器的全量回放。1102（连接恢复、数据仍在）会立刻再拉一次未成交单。挂单页有「立即刷新」，5 秒内最多一次。手动单的实时回调不靠这次对账，对账只是兜底。期权 Greeks 额外 `reqMktData` 上限默认 12 路。出站预算 40 条/秒 + 360 条/分钟（分钟预算只算新开的行情订阅）。计数在 `/healthz` 和面板。
- 维护窗（美东）：每天 00:15–01:45、周六 00:00–02:00，外加可选的 Gateway 自重启窗口。窗内暂停心跳掉线判定、不刷断开告警；窗后重连并对账。周日约 01:00 ET 面板标「需要峰哥 2FA」，不当成故障风暴。
- 首页不再每 5 秒整页刷新。打开页面后浏览器连 `GET /api/stream`（SSE，只出不进）。合天每次 tick 后若账户 / 持仓 / 挂单 / 成交 / 保证金 / 草稿 / 提醒 / 连接状态有变化，才推一份全量快照；没变化不推，页面也不发请求。各页（账户概览 / 持仓 / 期权 / 挂单 / 成交 / 保证金提醒 / 收益曲线 / 日报）共用一条推送，表格内翻页会在推送后重建。成交存在本地库，新成交按 execId 写入，佣金回报到了再补上。
- `GET /api/snapshot` **仍保留**，给 curl 和其它程序用。
- 推送断开时右下角有灰色提示，并每 30 秒兜底拉一次 `/api/snapshot`。重连后服务器先补全量，避免页面停在旧数据。
- 推送通道只接受 GET，不读客户端消息，不能下单、改单、撤单。
- 每次按钮操作写入审计表；tailscale 模式下操作者是 `Tailscale-User-Login`。
- 炒股小助命令 API **仍要** Bearer / HMAC，和面板免登录无关。

---

## 入口：tailscale serve（推荐，内网）

完整步骤见 [`deploy/tailscale/README.md`](deploy/tailscale/README.md)。摘要：

```bash
tailscale funnel reset
tailscale serve --bg 8787
tailscale serve status
```

浏览器在 Tailscale 网内打开 `https://<your-machine>.<tailnet>.ts.net/`。
**不要**把 Funnel 和 `panel_auth=tailscale` 一起用。Funnel 不会加身份头，请求会 403。

### 附录：Cloudflare Tunnel / Tailscale Funnel（不推荐）

现在不用。面板没有登录页，改成 `token` 也不会给公网入口加锁。Cloudflare 说明仍在 `deploy/cloudflare/`。`deploy/tailscale/funnel.md` 只写「为什么不要开 Funnel」。

---

## 炒股小助命令 API

> 默认停用：`defaults/engine.yaml` 里 `assistant.enabled: false`，请求一律返回 `403`。设 `IBKR_ENGINE_ASSISTANT_ENABLED=1` 才会打开，下面说的是打开以后的规则。

只读查询是 `status`、`positions`、`orders`、`executions`、`pnl`、`drafts`，另有 `pause`、`resume`、`veto`。`confirm_and_submit` / `confirm_and_cancel` / `confirm_and_amend` 与面板确认走同一个 `trading/submit.py`：默认不报单，三把条件见文首。

鉴权二选一：

1. `Authorization: Bearer <IBKR_ENGINE_ASSISTANT_TOKEN>`
2. HMAC：头 `X-Engine-Timestamp`、`X-Engine-Nonce`、`X-Engine-Signature`  
   签名串：`{timestamp}\n{nonce}\n{METHOD}\n{path}\n{body}`，HMAC-SHA256，hex。  
   时间戳超出窗口或 nonce 用过会 401。

命令：`status`、`positions`、`orders`、`executions`、`pnl`、`drafts`、`pause`、`resume`、`veto`，默认不报单的 `confirm_and_submit` / `confirm_and_cancel` / `confirm_and_amend`，以及只读的 `news`、`watchlist`、`hist`。

`news`、`watchlist`、`hist` 只读，给例程用。说明和样例在 [`docs/assistant-reads.md`](docs/assistant-reads.md)。摘要：

- `news` 返回数据目录里已经写好的 `news_push.json`（与 `format_news_push` 同一份字段）。不拉取 Finnhub / SEC / RSS，不发 Grok Bot。文件还没有时 `cached` 为 false、`count` 为 0。
- `watchlist` 把面板关注（`watchlist_panel.json`，`#follow`，来源标签 `follow`）和选股页峰哥关注（`stock_picks.json` 顶层 `watchlist`，`#watch`，来源标签 `watch`）合成一份。去重键是 `symbol` + `sec_type`（缺省 STK；`BRK.B` 与 `BRK B` 算同一只）。两处都有的行 `sources` 为 `["follow", "watch"]`。不删除、不改写任何一份存储。选股主表 `stocks` 不并入。
- `hist` 只读 `market_cache/<代码>.json` 里详情页已经落下的日 K（`bars`，1 day / 1 Y）。不向 IB 发 `reqHistoricalData`，引擎里也不请求 Yahoo。`cached` 为 false、日 K 为空，或请求日期不在缓存跨度里时，`fallback` 为 `yahoo`：区间日报把 Yahoo 日 K 当作指定源。

```bash
curl -sS -X POST https://mac-mini.ts.net/assistant/v1/command \
  -H "Authorization: Bearer $IBKR_ENGINE_ASSISTANT_TOKEN" \
  -H "Content-Type: application/json" \
  -d '{"cmd":"news"}'

curl -sS -X POST https://mac-mini.ts.net/assistant/v1/command \
  -H "Authorization: Bearer $IBKR_ENGINE_ASSISTANT_TOKEN" \
  -H "Content-Type: application/json" \
  -d '{"cmd":"watchlist"}'

curl -sS "https://mac-mini.ts.net/assistant/v1/hist?symbol=AAPL&start=2026-09-01&end=2026-10-02" \
  -H "Authorization: Bearer $IBKR_ENGINE_ASSISTANT_TOKEN"
```

`GET /assistant/v1/news`、`GET /assistant/v1/watchlist`、`GET /assistant/v1/hist?symbol=AAPL` 与上面的 POST 命令同一套鉴权。

### curl 示例

把 `https://mac-mini.ts.net` 换成你的 Tailscale Serve 内网主机名（如 `https://<your-machine>.<tailnet>.ts.net`，严禁开启 Funnel 公网暴露）。

```bash
# 状态
curl -sS -X POST https://mac-mini.ts.net/assistant/v1/command \
  -H "Authorization: Bearer $IBKR_ENGINE_ASSISTANT_TOKEN" \
  -H "Content-Type: application/json" \
  -d '{"cmd":"status"}'

# 持仓 / 未成交单 / 盈亏 / 草稿
curl -sS -X POST https://mac-mini.ts.net/assistant/v1/command \
  -H "Authorization: Bearer $IBKR_ENGINE_ASSISTANT_TOKEN" \
  -H "Content-Type: application/json" \
  -d '{"cmd":"positions"}'

curl -sS -X POST https://mac-mini.ts.net/assistant/v1/command \
  -H "Authorization: Bearer $IBKR_ENGINE_ASSISTANT_TOKEN" \
  -H "Content-Type: application/json" \
  -d '{"cmd":"orders"}'

curl -sS -X POST https://mac-mini.ts.net/assistant/v1/command \
  -H "Authorization: Bearer $IBKR_ENGINE_ASSISTANT_TOKEN" \
  -H "Content-Type: application/json" \
  -d '{"cmd":"pnl"}'

curl -sS -X POST https://mac-mini.ts.net/assistant/v1/command \
  -H "Authorization: Bearer $IBKR_ENGINE_ASSISTANT_TOKEN" \
  -H "Content-Type: application/json" \
  -d '{"cmd":"drafts"}'

# 暂停 / 恢复
curl -sS -X POST https://mac-mini.ts.net/assistant/v1/command \
  -H "Authorization: Bearer $IBKR_ENGINE_ASSISTANT_TOKEN" \
  -H "Content-Type: application/json" \
  -d '{"cmd":"pause"}'

# 否决一张草稿
curl -sS -X POST https://mac-mini.ts.net/assistant/v1/command \
  -H "Authorization: Bearer $IBKR_ENGINE_ASSISTANT_TOKEN" \
  -H "Content-Type: application/json" \
  -d '{"cmd":"veto","draft_id":"把面板上的草稿 id 贴这里"}'
```

HMAC 示例：

```bash
TS=$(date +%s)
NONCE=$(openssl rand -hex 16)
BODY='{"cmd":"status"}'
PATH_="/assistant/v1/command"
MSG=$(printf '%s\n%s\n%s\n%s\n%s' "$TS" "$NONCE" "POST" "$PATH_" "$BODY")
SIG=$(printf '%s' "$MSG" | openssl dgst -sha256 -hmac "$IBKR_ENGINE_ASSISTANT_HMAC_SECRET" | awk '{print $2}')

curl -sS -X POST "https://mac-mini.ts.net${PATH_}" \
  -H "X-Engine-Timestamp: $TS" \
  -H "X-Engine-Nonce: $NONCE" \
  -H "X-Engine-Signature: $SIG" \
  -H "Content-Type: application/json" \
  --data-binary "$BODY"
```

也提供 `GET /assistant/v1/status` 这类别名，鉴权方式相同。

### 出站 webhook

`.env` 里设 `IBKR_ENGINE_WEBHOOK_URL`（可选 `IBKR_ENGINE_WEBHOOK_SECRET`）。合天 POST JSON，**不带账户号**：

```json
{
  "event": "draft.pending_confirm",
  "draft_id": "...",
  "symbol": "AAPL",
  "side": "BUY",
  "qty": 10,
  "limit_price": 189.81,
  "reason": "【example_threshold / EXAMPLE-AAPL-BAND】…这是示例，不是真实交易规则。",
  "state": "待确认"
}
```

其它 `event`：`risk.gate_tripped`、`risk.circuit_breaker`、`connection.disconnected`、`connection.reconnected`、`engine.paused`、`engine.resumed`、`draft.vetoed`、`risk.margin_cushion`、`ib.execution`、`ib.option_expiry`。同一 `event_key` 重启后不重发。只读未确认不再发 webhook。

草稿提醒（`draft.pending_confirm`、`draft.expired`、`draft.matched`）走 **Grok Bot**，不走上面这个通用 webhook。见下一节。

### Grok Bot 提醒

向 `IBKR_ENGINE_GROKBOT_WEBHOOK_URL` POST JSON。密钥是 `IBKR_ENGINE_GROKBOT_WEBHOOK_KEY`。两者都可以放 macOS 钥匙串：`ibkr-engine.grokbot-webhook-url`、`ibkr-engine.grokbot-webhook-key`（`scripts/keychain.sh set grokbot-webhook-url '…'`）。

请求头默认 `Authorization: Bearer <key>`。头名用 `IBKR_ENGINE_GROKBOT_HEADER_NAME`，格式用 `IBKR_ENGINE_GROKBOT_HEADER_TEMPLATE`（默认 `Bearer {key}`）。URL 必须是 https。没配置就只记日志。失败会退避重试。同一草稿同一事件只推一次。

消息字段：`event`、`draft_id`、`rule_id`、`symbol`、`sec_type`、`option`（到期、行权价、权利、乘数）、`side`、`qty`、`order_type`、`limit_price`、`tif`、`outside_rth`、`notional`、`reason_zh`、`expires_at`、`panel_url`。不带账户号。

面板链接可用 `IBKR_ENGINE_PANEL_PUBLIC_URL`。不填则用本机面板地址加 `#drafts`。

炒股小助在 webhook 失败时可以拉 `GET /assistant/v1/pending-drafts`（鉴权与现有 HMAC / Bearer 命令接口相同），只返回待确认草稿。

### 挂单草稿（第一阶段）

- live 不加载示例策略。`config/example_strategy.yaml` 两条规则都是 `enabled: false`。
- 真实规则写在个人目录的 `order_rules.yaml`。没有 `owner_confirmed_at` 或不启用就不生效。当前默认没有启用的规则，合天空跑，面板显示「规则未启用」。字段见 `order_rules.template.yaml`。
- 草稿带 TIF、盘前盘后、期权合约、生成时 bid/ask/last/时间/是否延时、风控逐项、过期时间。
- 引擎单可以按 `orderRef`、订单号，或 `con_id` + 方向 + 数量 + 限价 + 时间窗对上草稿。手动单（clientId 不是本引擎）只在 `orderRef` 正好等于草稿号时显示对应关系，不参与模糊匹配，也不会把草稿订单号写成 0。期权和正股同名不会对上。对不上的挂单显示「无对应草稿」。挂单页有来源列。手动单可以在挂单页逐张改价、撤单，每次都要本人二次确认；助手接口动不了手动单。
- 每天最多 5 张草稿（`drafts.max_per_day`），同一规则有冷却（`drafts.cooldown_sec`）。
- 断线或行情超过 `drafts.quote_max_age_sec`（默认 120 秒）不出新草稿。MacBook 睡醒后，超过 TTL 的草稿作废，不补发。
- 待确认草稿并在挂单页（旧链接 `#drafts` 会跳到 `#orders`）：待确认、已提交可撤可改、今日已处理、规则列表。待确认可以否决、延后（不能超过创建后 15 分钟）、「我已下单」（只改本地状态）。已提交的单要再确认一次才能撤或改。新草稿、过期、观察到下单走现有 SSE 快照。
- 9 条默认挂单规则在出草稿时执行：只限价、期权按最小报价单位、默认 DAY、默认不勾盘前盘后、隔夜要显式打开、卡片带预览且保证金拿不到就写「拿不到」、不提供屏蔽预防性提示的开关、保护性止损用 STP LMT、VWRA 只在伦敦时段（`Europe/London`）的 LSE USD 线。

### 部署到 MacBook 时注意

1. 拉这个分支自己看，先不要合并。IB Gateway 继续勾 Read-Only API。软件锁不动。
2. 示例策略已停用。不要把 `engine.strategy_yaml` 指回 `example_strategy.yaml`，也不要在没和峰哥对过之前往 `order_rules.yaml` 里写 `enabled: true`。
3. Grok Bot 的 URL 和密钥放钥匙串或本机 `.env`，不要提交。没配之前合天只记日志，面板仍可用。
4. 合盖睡眠后，过期草稿会作废，不会补发睡着时错过的那一张。需要「到价就在」的单子，仍由峰哥自己在 IBKR 挂。
5. 重启方式沿用现有 launchd。数据还在 `data/engine.db`，旧草稿没有 `expires_at` 时按创建后 24 小时的匹配窗处理，不会被新代码直接删掉。

### 确认后下单（默认关闭）

面板「确认下单 / 确认撤单 / 确认改价」（再弹一次确认，弹窗里有标的、方向、数量、订单类型、价格、有效期、预计金额）和炒股小助命令 `confirm_and_submit` / `confirm_and_cancel` / `confirm_and_amend`（`channel=voice`，带具体草稿号或订单号、确认时间、峰哥原话摘要，以及和这张单一致的七项）最后都进同一个确认入口。一次确认只动一张单；「最新」这种说法会拒绝。待确认草稿超过 15 分钟作废。重复确认不会再下一笔。提交前重查 9 条默认规则和风控。现价相对草稿快照偏离超过 `trading.price_deviation_pct`（默认 1%）或行情过期，就拒绝并要求重新确认。先 whatIf，警告原文留下并推 Grok Bot，有警告就停下等峰哥再确认，不屏蔽预防性提示。然后才报单，`orderRef` 写草稿号，只允许 LMT 和规则里的 STP LMT。成交和挂单状态可以用助手命令 `orders`、`executions`、`drafts` 查。

改单、撤单同样要再确认。助手接口只能动合天自己提交的单；面板上可以逐张改撤手动单，也可以「全账户撤单」（`reqGlobalCancel`，要一次性令牌加二次确认）。AI 和助手都不能全撤。出入金、转账、账户权限接口不接。

老安装的 `IBKR_ENGINE_TRADING_ENABLED` 不设，或不是 `1` / `true` / `yes` / `on` 时，确认也不会报单；新安装不设就是打开。yaml 的 `trading.enabled` 加载器不读。老安装要在 Mac 上启用，峰哥本人先取消 IB Gateway 的 Read-Only API，再在本机环境变量设 `IBKR_ENGINE_TRADING_ENABLED=true`，并且本次确认要武装守卫。whatIf 如果没有同步结果，提交会拒绝，不会盲下。

---

## 选股页

面板导航最后一页叫 **选股**，路由是 `/picks`（也可以在总览里点「选股」或打开 `/#picks`）。只读本地 JSON，不向 IB Gateway 发请求，也不参与草稿、风控或下单。

数据文件是个人目录的 `stock_picks.json`。路径可在 `engine.stock_picks_json` 或环境变量 `IBKR_ENGINE_STOCK_PICKS_JSON` 里改。没有时是空名单；换名单时整文件替换即可。文件不在或 JSON 坏了，页面给出提示并返回 200，面板不会 500。

买卖点差 `spread_pct` 按百分数理解：`0.012` 显示成 `0.012%`。日均成交额显示成「亿美元」。流动性评分 8 分及以上用绿色；5 分及以下会标红「不符合规则」。

公司、总部、CEO 各分中文、英文两列。中文用 `name_zh`、`headquarters_zh`、`ceo_zh`；英文从 `name`、`ceo` 去掉括号里的中文（`headquarters` 本身已是英文）。「联席 CEO：名字」这类职务前缀留在中文列，英文列只留拉丁字母名字。这几列没填显示「—」，不编造。一行显示，太长用省略号，悬停和导出 CSV 是该格全文。英文三列带 `default_hidden`。市净率、股息率、5 日 / 10 日涨幅、近半年、年初至今、所属行业接在老板后面，缺值显示「--」。涨幅从 `market_cache` 日 K 算；市净率、股息率读 `fundamentals_cache.json`。`GET /api/picks/metrics` 给出同一套字段，给还没落地的新面板用。

「重点关注」不在选股主表里。选股页搜索栏有「重点关注」链接，打开 `#watch`（不进顶部导航）。关注页保留原来的代码、公司名称、AI 环节、是否入选、流动性评分、关注理由；代码链到个股详情页。

选股页不再有 ▸ 下拉展开：点代码或公司名进个股详情页（见下节），行的其他地方点了不做事。原来展开行里的日均成交额、日均成交股数、点差及来源、总部、入选理由、来源链接都挪到详情页「选股评分与入选理由」一块。

---

## 个股详情页

路由 `#stock/代码`（例如 `/#stock/AAPL`；`/stock/AAPL` 会跳转过去），浏览器前进后退可用，内容多了上下滚动。不在导航里，从各列表点代码进入：持仓、期权、挂单与成交、草稿、名称对照、选股页的代码（选股页公司名也可点）。期权行打开 `#stock/正股代码?s=options`，自动滚到「我的持仓 → 期权」。不在选股名单里的持仓股票（如 NOK）也能打开，没数据的块显示「暂无」。

六块：

1. **顶部标题栏**：代码、中英文名、是否在选股名单 / 是否持有、连接状态，「← 返回」。
2. **当前行情**：用账户现有行情（reqMktData，不订任何付费数据），标明「实时 / 延时 / 冻结 / 无」。没连上时退回持仓里的市价或最近一根日 K 收盘价，并写明来源。
3. **走势图**：可在分时（价格线、均价线、昨收、成交量）、五日、日 K / 周 K / 月 K，以及 1/2/3/5/10/15/30/60 分钟 K 之间切换。日 K 仍默认显示近半年（约 126 根）。K 线可叠 MA、EMA、BOLL，副图可切 VOL、MACD、KDJ、RSI，这些都用 K 线自己算。十字线读开高低收和涨跌，能放大缩小、拖动平移。数据只用 IB reqHistoricalData（TRADES），按周期分开缓存在 `数据目录/market_cache/代码.json`。日 / 周 / 月：盘中 20 分钟、收盘后 6 小时内不重取；分钟线盘中 60 秒、收盘后同样 6 小时。没选中的周期不预取。同一代码 20 秒内不重复请求、10 分钟内最多 50 次、同时最多 2 个、同一只同时只挂一条、60 秒没回就取消；权限 / 频率错误自动退避（30 分钟 / 10 分钟），页面写明取不到，不换别的数据源。涨绿跌红，和面板盈亏同一套。

   分时、五日和分钟 K 默认四段画在一张图上。主要取数是一条 SMART、`useRTH=0` 的 `reqHistoricalData`，覆盖盘前、盘中、盘后和夜盘（`ADR-0010`）；Gateway 支持时再补一条 `exchange=EARLY` 的只读历史，补周末和工作日 20:00–21:00 那段（`ADR-0034`）。都走上面的缓存和频率预算，按时间合并，同一分钟去重。一个交易日从前一晚夜盘算到当天盘后。没有夜盘（合约详情失败、请求失败或没有数据）只画三段，页面不报错，说明里写「这只没有夜盘数据，只画盘前、盘中、盘后。」补盲那条失败不影响 SMART 那段。

   图上盘中沿用原来的背景，盘前和盘后浅灰，夜盘深一档并偏蓝。04:00、09:30、16:00、20:00 以及周日夜盘起点画细竖线，图顶标「夜盘 / 盘前 / 盘中 / 盘后」。十字线读数带时段名。昨收线用常规时段收盘价。均价线只累计盘中 09:30–16:00，盘前、盘后、夜盘不计入。

   「只看盘中」和分钟周期的「折线／K线」一起放在图上方，两个都生效。折线同样画四段底色和分界线。「只看盘中」打开后，分时、五日和分钟 K 只请求常规时段，不再要夜盘。选择记在浏览器 localStorage，键名 `ibkr-detail-rth-only`，刷新还在。分钟图的折线或 K 线记在 `ibkr-detail-min-style`。默认四段都开、分钟图是 K 线。日 K、周 K、月 K 始终只看常规时段。行情横条（收起后仍在）有夜盘或当时盘前、盘后的最新价，标明时段；取不到显示「—」。
4. **我的持仓**：正股、期权、挂单、今天成交、草稿。只看，没有任何下单、改单、撤单按钮。
5. **公司概况**：中英文名、总部中英文（中文标「译文」）、SEC 登记完整地址、CEO 中英文、行业、IB 行业分类和主交易所（reqContractDetails，缓存 7 天）、SEC 行业代码 / 财年 / 注册地 / CIK 链接、公司介绍。来源：`stock_picks.json`、`company_names_zh.yaml`、IB 合约资料、可选的 `config/company_profiles.json`（SEC EDGAR）。没有的项显示「暂无」。
6. **选股评分与入选理由**：板块、排名、流动性评分、日均成交额、日均成交股数、买卖点差、点差来源、总部、入选理由、来源链接；不在名单里就写「不在当前选股名单里。」。

只读：引擎只读白名单新增 `reqContractDetails`、`reqHistoricalData`、`cancelHistoricalData`，以及新闻三个（`reqNewsProviders` / `reqHistoricalNews` / `reqNewsArticle`，第一版没用到，为以后的新闻块预留）。详情页只在打开时每 5 秒拉一次 `/api/stock/代码`；页面关掉 90 秒后释放行情订阅，最多同时 3 个详情页行情流。

`config/company_profiles.json` 用 `SEC_USER_AGENT="名字 邮箱" python scripts/fetch_sec_profiles.py [代码 …]` 刷新（不给代码就取选股名单全部）。手填的 `headquarters_zh`、`ceo`、`ceo_zh`、`description` 不会被覆盖。SEC 要求 User-Agent 带联系方式，每秒不超过 10 次。

---

## 账户模式

新安装跟随 Gateway 登录的账户，不看下表的「模式」和「报单」两行（ADR-0038）。

| | 老安装默认 | 这次部署 |
|---|---|---|
| 模式 | paper（yaml 或 env 缺一项就回落） | live（两处都写 live） |
| Gateway 端口 | 4002 | **4001** |
| TWS 端口 | 7497 | **7496** |
| 面板字样 | PAPER 模拟 | **真实**（以前的「真实·可下单」字样已取消） |
| 报单 | 默认不调用 `placeOrder` | 默认不调用 `placeOrder`。环境变量打开、确认已武装、网关非只读时才会 |

`.env.example` 里账户模式和连接项默认是注释，新安装不用写；写了就以 `.env` 为准。不要把填好的 `.env` 提交进 Git。

---

## 测试

云端跑不到真 TWS。全部测试走 `FakeBroker`。

```bash
cd restart/engine
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements-dev.lock ./vendor/ibapi-10.54.01
.venv/bin/python -m pip install --no-deps -e .
.venv/bin/python -m pytest -q
```

会检查：`placeOrder` 只出现在守卫里、不调用 `reqOpenOrders` / `reqAutoOpenOrders`、EClient 允许名单、每 tick 不重订流、对账间隔、心跳读配置、1100/1101/1102、维护窗抑制、风险门、崩溃恢复、幂等、面板无提交按钮、命令 API 防重放、账户模式回落、密钥扫描。若本机有 `gitleaks` 也会跑。

只读探针（**不要**在合天运行时做 321 探测；合天从不调用 `reqOpenOrders` / `reqAutoOpenOrders`）。在已经打开只读 Gateway 的 **MacBook** 上对着 `127.0.0.1:4001` 跑几分钟：

```bash
cd restart/engine
bash scripts/verify-readonly.sh --host 127.0.0.1 --port 4001 --minutes 5 --client-id 71
```

脚本只连、只订流、对账 `reqAllOpenOrders` + `reqExecutions`，报告每方法计数和 321/322/100/1100–1102，然后干净退出。Mac mini 上如果没开 Gateway，不要在那边跑。

---

## 示例策略

`config/example_strategy.yaml` 只用来把「信号 → 决策 → 草稿」跑通。文件头和决策理由都写着：**这不是峰哥的真实交易规则。** 2026-10-04 起 live **不再加载**它，两条规则都是 `enabled: false`。自己的规则用 `<数据目录>/user/order_rules.yaml`，模板在 `order_rules.template.yaml`。
