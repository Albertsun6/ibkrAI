# [架构评估] ibkrAI 技术与数据结构评审（2026-10-05）

只读评估。没有改业务代码，没有合 `main`，没有读或写密钥。正文不出现账户号、令牌、钥匙串内容。

发布说明：本会话令牌调用 GitHub Issues 返回 403（`Resource not accessible by integration`），issue 没有创建。本文是同一份评估，放在 `claude/reports` 的 `reports/2026-10-05/architecture-review.md`。

评审基线：私有仓 `Albertsun6/ibkrAI` 远端 `main` @ `8ecee7ab`（2026-10-05，Merge PR #150 顶栏「更多」）。本会话工作区快照停在 #149，已对照 `git fetch` 后的 `origin/main`。报告分支 `claude/reports` 另有 2026-10-05 的盘中新闻与区间日报，与 `main` 上的合天代码不是同一份检出。

---

## 1. 现状架构（一页）

仓库里同时存在着两代产品。正在运行的是 `restart/engine`（给人看的名字是「合天」）。2026-09-11 那份「只用 Claude + IBKR 官方 MCP、不跑 Gateway」的决策仍然留在 `docs/`，但今日报告已经改走本机引擎的助手 API，不走 Cursor 侧 IBKR MCP。`PROJECT.md` 写明铁律：不下单、不动账户、Cursor 侧不授权 IBKR MCP。

```mermaid
flowchart TB
  subgraph mac [一台 Mac：现役是 MacBook，文档目标是 Mac mini]
    IBC[IBC + 钥匙串<br/>同一时间只允许一台自启]
    GW[IB Gateway 127.0.0.1:4001<br/>Read-Only API 由人勾选]
    ENG[ibkr-engine<br/>clientId = masterClientId = 71]
    DB[(SQLite WAL<br/>data/engine.db)]
    FILES[数据目录 JSON<br/>新闻译文 / news_push / 列配置 / K 线缓存]
    WEB[FastAPI 面板<br/>127.0.0.1:8787]
    IBC --> GW
    ENG -->|官方 ibapi<br/>白名单方法 + 40条/秒 + 120条/分钟| GW
    ENG --> DB
    ENG --> FILES
    ENG --> WEB
  end

  FG[峰哥浏览器] -->|tailscale serve<br/>要有 Tailscale-User-Login| WEB
  ASST[云端例程 / 炒股小助] -->|/assistant/v1<br/>Bearer 或 HMAC| WEB
  ENG -->|草稿类事件| GROK[Grok Bot webhook]
  ENG -->|连接 / 保证金等| HOOK[可选通用 webhook]
  RSS[公开 RSS / Finnhub / SEC 8-K] -->|面板打开新闻时拉取| ENG
  ASST -->|另起一套拉新闻和 Yahoo 日 K<br/>只写报告| GH[分支 claude/reports]
```

合天进程内的分层（代码和 `restart/engine/README.md` 一致）：

| 层 | 代码 | 做什么 |
|---|---|---|
| 连接 | `ib/ibapi_session.py`、`ib/allowlist.py`、`ib/pacing.py`、`ib/safe_client.py` | 只连本机；出站方法必须在白名单；`placeOrder` 默认抛错 |
| 信号 / 决策 | `signal/`、`decision/`、`config/order_rules.yaml` | 规则算出意向。现文件 `rules: []`，示例策略已停用 |
| 风险与状态 | `risk.py`、`state_machine.py` | 草稿状态机写入 SQLite；幂等键；出站事件按 `event_key` 去重 |
| 确认后报单 | `trading/submit.py` | 默认不报单。只有环境变量把交易开关打开，并且本次确认凭证武装了守卫，才会暂时调用原来的 `placeOrder` |
| 面板 | `web/app.py`、`web/templates/dashboard.html`、`web/static/` | 单页 hash 路由，SSE 推快照 |
| 新闻 | `news/` | 面板内聚源、匹配、规则/模型结论、译文缓存、`news_push.json` |

账户模式要两把锁同时是 `live` 才连 4001：`engine.yaml` 的 `account.mode` 和 `IBKR_ENGINE_ACCOUNT_MODE`。缺一就回落 paper 端口。这是对的。

---

## 2. 模块划分是否合理

**主边界合理，适合单人、单进程、一台常开的 Mac。** Gateway、引擎、面板、助手 API 分得开：面板鉴权（Tailscale 头或登录 cookie）和助手鉴权（Bearer / HMAC）是两套，助手路由不走面板登录。下单守卫集中在 `safe_client.py`，白名单集中在 `constants.py` 的 `ALLOWED_ECLIENT_METHODS`。测试用 `FakeBroker`，云端不连真 TWS。

可以接受、但已经变厚的地方：

- `runtime.py` 约 2755 行：主循环、订阅、对账、日报、快照都在这里。
- `ib/ibapi_session.py` 约 2029 行：会话、持仓、成交、详情行情在一个文件。
- `web/app.py` 约 840 行：页面、下单动作、助手命令在一个 `create_app`。
- 前端 `list-table.js` 约 2638 行、`lists.py` 约 1589 行：列表交互已经是一块独立产品。

这是单进程服务长出来的形状，不是层与层互相穿透。现在拆文件的收益小于风险。下次改到哪一块，再把那一块从 `runtime.py` 挪出去即可。

**不合理的是仓库里还有两套没退休的旧实现，文档仍把它们写成现状：**

1. 根目录旧方案：`CLAUDE.md`、`prompts/routine-*.md`、`.claude/skills/f2`–`f7`、`docs/架构决策_2026-09-11.md`。决策原文是不建 Gateway。`claude/reports` 上 9 月 11–15 日的巡检走的是这条；9 月 16 日之后旧的盘前/盘中/收盘停了。
2. `restart/starter-kit` 与 `restart/macbook-kit`：简报技能和假 IB。`PROJECT.md` 仍写「改造版代码已写、未提交、未验证」。目录已经在 `main` 上，而真正在跑的是后来写的 `restart/engine`。
3. `restart/README.md` 仍写 MacBook 搭建从 9 月 29 日暂停。`claude/reports` 今日文件写的是 MacBook 上的 `~/ibkr-engine` 已在应答 `/assistant/v1/positions`。

三套并存时，云端代理会读到过期铁律（例如「引擎绝不报单」「巡检只走 MCP」），和现行代码不一致。

---

## 3. 数据结构、缓存、状态、配置

### 3.1 持久状态（SQLite WAL，`data/engine.db`，不入库）

`db.py` 的表边界清楚：

- 草稿与状态转移：`drafts`、`draft_transitions`（含幂等键）
- 出站去重：`outbound_events`
- 助手防重放：`replay_nonces`
- 面板审计：`panel_audit`
- 观察到的成交与消息：`observed_executions`、`fill_notices`、`alarm_notices`
- 净值与区间：`daily_nav`、`daily_cash_flow`、`daily_reports`
- 报单尝试：`submit_log`
- 小键值：`engine_meta`

账户号入库前走 `mask_account`：保留前 2 位和后 2 位，中间打星。成交表字段名是 `account_masked`。

草稿状态：`草稿 → 待峰哥确认 → 正在提交 → 已报 → 部分成交 → 全成`，另有撤单、否决、过期。非法转移不在 `ALLOWED_TRANSITIONS` 里。

### 3.2 数据目录里的文件缓存（不入库）

| 文件 | 谁写 | 作用 |
|---|---|---|
| `news_translations.json` | `news/translate.py` | 标题和摘要译文 |
| `news_push.json` | `news/push.py` 原子替换 | 重要新闻短文，给例程读。新闻页自己不发 Grok Bot |
| `list_columns.json` | 面板列配置 | 各列表的显示列和顺序 |
| `market_cache/<代码>.json` | `ib/detail_feed.py` | 分时 / K 线。日周月盘中 20 分钟内不重取，分钟线盘中 60 秒 |

新闻内存缓存 180 秒，键是持仓和关注的代码集合（`news/service.py` 的 `CACHE_TTL_SEC`）。选股名单变化不会单独使缓存失效。CI / 测试用 `IBKR_ENGINE_NEWS_FIXTURE=1` 时不访问网络，读 `news/fixtures/headlines.json`。

面板推送：`GET /api/stream` 只出不进。指纹忽略每拍都变的心跳字段。断线后每 30 秒拉一次 `/api/snapshot`。

### 3.3 配置（入库，不含密钥）

`config/engine.yaml` 管模式、端口、节奏、保证金缓冲、草稿上限、Flex 时刻。密钥只走环境变量或 macOS 钥匙串（`secrets.py` 的 `KEYCHAIN_MAP`）。`.env.example` 的令牌行是空的。`trading.enabled: false` 写在 yaml 里，**加载器不读这个字段**。交易开关只看 `IBKR_ENGINE_TRADING_ENABLED` 是否为 `1/true/yes/on`。价格偏离百分比才从 yaml 读。

对账默认是代码里的 30 秒（`DEFAULT_RECONCILE_SEC`），yaml 也写 30。`.env.example` 注释仍写「默认 300」，和代码不一致。

选股是整文件 JSON（`stock_picks.json`），不向 Gateway 要行情。关注页另有 `watchlist_panel.json`（代码、secType、conid，上限 30）。选股页里还有一套「峰哥关注」（`#watch`）。两套关注不是同一张表。

### 3.4 今日实际数据流（和面板新闻不是同一条管道）

`claude/reports` 上 `reports/2026-10-05/intraday-news.md` 与 `intraday-range.md`：

- 持仓来自 MacBook 引擎 `GET /assistant/v1/positions`（HMAC），报告写明不经 IBKR MCP。
- 新闻由例程自己请求 Finnhub、SEC Atom、CNBC/Fed RSS，再写成 Markdown 推进 `claude/reports`。
- 区间日报要历史 K 线。助手命令表没有 hist，例程改用 Yahoo 日 K。关注列表助手也不提供，例程直接读本机 `~/ibkr-engine/config/*.json`。
- `state/last_run.json` 里旧字段 `status` 仍是 `failed`（9 月 15 日收盘缺 VIX），同时 `intraday_news_status` 和 `intraday_range_status` 已是 `ok`。读总状态的人会把今天判成失败。

面板内的 `NewsService` 只在有人打 `/api/news` 或 `/api/news/push` 时拉取，引擎主循环不调用它（`runtime.py` 无新闻调度）。所以「面板新闻」和「例程新闻」会各打一遍 Finnhub，结论格式也不共用。

本地日报是另一条：收盘后 `runtime._maybe_daily_report` 把 Markdown 写入 SQLite `daily_reports`，面板 `#reports` 能看，不自动外发。它和 `claude/reports` 里的区间日报不是同一个文件。

### 3.5 前端页面与消息

`origin/main` 顶栏（#145 / #150）：

- 常驻：账户概览、持仓、挂单、成交、挂单草稿、AI 草稿、下单、新闻、选股、关注。
- 「更多」：日报、收益曲线、保证金提醒、出站节奏、状态、说明。当前若停在这些页，按钮文案变成「更多 · 页名」。
- 不进导航、只走 hash：`#stock/<代码>` 个股详情，`#watch` 峰哥关注。`#options` 转到持仓，`#names` 转到说明。

业务页不放说明文案，说明集中在 `#help`（`docs-pages.md`）。这是对的，云端代理改页面时有测试可守。

消息（#148，`fill-notices.js`）：

- 铃铛 + 角标是消息中心，数据来自 `/api/fill-notices`。
- 新消息另起视口右上角提示，最多 3 条，按高度往下排，避免超出屏幕。
- 成交、报错、严重项只能手动关。普通提醒约 5 秒收起。关掉提示不等于标已读。
- 不发声音，不申请系统通知。

挂单草稿和 AI 草稿仍在顶栏，不在「更多」里。导航项比「只留八个业务页」多两格，这是 #145 的明确选择。

---

## 4. 密钥与安全

做得具体、能从代码核对的部分：

- 仓库不提交 `.env`、`*.db`、`secrets/`、IBC `config.ini`。`restart/engine/.env.example` 令牌为空，有测试锁定这三行必须是空赋值。
- 钥匙串服务名 `ibkr-engine.<条目>`，环境变量优先，空则读钥匙串，只注入进程环境，不写回磁盘。
- 面板只绑 `127.0.0.1`。Tailscale 模式要求 TCP 对端是回环，并且带 `Tailscale-User-Login`。代码不读 `X-Forwarded-For`。uvicorn `proxy_headers=False`，避免把访客 IP 当成对端、把回环检查打穿。
- Funnel 与 `panel_auth=tailscale` 同时开时会打警告。Funnel 不加身份头。
- 助手 HMAC：时间窗（默认 300 秒）+ nonce 入库去重 + 常量时间比较。Bearer 与 HMAC 二选一，有 Bearer 就不再验 HMAC。限速默认每分钟 60 次。
- 启动时若缺面板令牌（token 模式）或缺助手令牌/HMAC，拒绝启动。测试可 `allow_missing_tokens`。
- `placeOrder` / `cancelOrder` 在 import 时打上补丁。`reqGlobalCancel` 不放行。`reqOpenOrders` / `reqAutoOpenOrders` 视为会触发 Gateway 写权限弹窗，不在白名单。未成交单用 `reqAllOpenOrders`。
- 口头确认必须带具体草稿号或订单号，「最新」直接拒绝；还要对上标的、方向、数量、订单类型、价格、有效期、预计金额。待确认超过 15 分钟作废。面板确认用一次性 token。
- 新闻错误文本会抹掉 `token=` / `api_key=` 和 `Bearer`。
- FastAPI 的 Swagger / ReDoc 关掉了。
- `test_no_secrets.py` 扫 `restart/engine` 里的 `U`/`DU` + 7–9 位数字和私钥头。本次阅读范围内看到的账户号都是占位符 `U00000000` / `DU00000000`。

缺口：

- `/healthz` 和 `/static` 在面板门之前放行。`/healthz` 不带账户号，但带连接、模式、client id、出站计数、`last_foreign_order_at`。Tailscale 把整个 8787 转进去之后，网内知道 URL 的人可以不带登录头读到这些。
- Bearer 没有 nonce。令牌泄露后，在限速内可以一直用，直到人去换钥匙串。远程例程更适合只用 HMAC。
- `mask_account` 留首尾各 2 字符。IB 账户号较短时，这仍是部分标识。
- 密钥扫描根目录是 `restart/engine`。`restart/macbook-kit/tests/fakes.py` 默认假账户 `DU1234567`，不在占位符集合里，现有测试扫不到。它是假账户，不是已提交的真实账户号。
- 助手命令除了只读的 `status/positions/orders/executions/pnl/drafts`，还有 `pause`、`resume`、`veto`，以及 `confirm_and_submit` / `confirm_and_cancel` / `confirm_and_amend`。后三个要求 `channel=voice`，并且交易开关关闭时 `submit.py` 会记一条拒绝、不调用 `placeOrder`。开关一旦打开，这组命令和面板确认走的是同一个提交函数。
- 仓库读不到 Mac 上的环境变量，也读不到 Gateway 是否勾了 Read-Only。软件锁和网关锁的现场状态不在 Git 里。

---

## 5. 发布、PR、云端代理

观察到的事实：

- `main` 的 `protected` 为 `true`。本令牌读分支保护规则返回 403，读 rulesets 得到空列表，因此不能在这里写「必须几人审批、必须哪些检查」。
- 仓库 Actions workflow 数量是 0。合天的 pytest 不在 GitHub 上跑。
- 合并方式三种都开着。`delete_branch_on_merge` 为 false。远端留着一大批已合并或未合并的 `cursor/*` 分支。
- 今天的面板改动（消息堆叠 #149、顶栏更多 #150）是 `cursor/<描述>-<后缀>` 分支开 PR，由人合并进 `main`。#149 合并时 `isDraft` 已是 false。
- 需求流程写在 `requirements/README.md`：issue 标签 + Project 看板，PR 不自动合并，下单类需求默认停在待讨论。本会话的 GitHub 令牌对 Issues API 返回 403（`Resource not accessible by integration`），和仓库代码是否写了流程是两件事。
- 云端例程按 `CLAUDE.md` 只写 `reports/` 与 `state/`，只推 `claude/reports`。这条今天仍在被使用（新闻、区间日报）。
- 合天安全网（白名单、假 IB、无密钥扫描）在开发者或云端代理自己跑 pytest 时生效，不在合并按钮前生效。

云端代理适合：面板文案、列表、导航、只读页面。仓库里已有对应测试（`test_nav_more.py`、`test_news_page.py`、`test_no_place_order.py` 等），单次改动面小。

云端代理不适合、也不该碰：Mac 上的 `.env`、钥匙串、Gateway 只读勾选、`IBKR_ENGINE_TRADING_ENABLED`、IBC 自启开关。这些不在 Git 里，代理改仓库也改变不了现场。代理若按过期的 `PROJECT.md` 或 9 月 11 日架构决策改代码，会和现行引擎对着干。

工作区快照会落后远端一两个 PR（本次就是 #149 对 #150）。评估和改页面之前要先 `git fetch`。

---

## 6. 做得好的点

1. **报单默认关，而且关的位置集中。** 环境变量不设就不报单；yaml 不能把开关打开；`reqGlobalCancel` 永远不放行；确认要具体单号和七项对照；15 分钟作废；重复确认不下一笔。
2. **Gateway 只读被当成产品约束，而不是注释。** 不调用会弹「要写权限」的绑定请求；未确认只读只在面板留灰色说明，不伪造「已探测」。Master API client ID 与引擎 client id 同为 71，手单才能实时推过来，30 秒 `reqAllOpenOrders` 只是兜底。
3. **出站预算写进运行时。** 40 条/秒、120 条/分钟，超了跳过快照并告警；心跳和对账分开；维护窗内不把掉线刷成故障；周日 2FA 单独标成要人确认。
4. **面板入口收得住。** 回环绑定、关掉转发头、Tailscale 身份头、助手签名与面板登录分离、审计表记操作者。
5. **密钥路径一致。** example 文件为空、gitignore、钥匙串映射、新闻日志打码、测试锁空令牌，同一套说法。
6. **前端有一条能执行的文案铁律。** 业务页只放数据和操作，说明进 `#help`。消息系统把「必须人看的成交/错误」和「几秒后消失的提示」分开，并限制同时只堆 3 条。
7. **状态进 SQLite WAL，报告进另一个分支。** 崩溃恢复和例程写报告不会抢 `main`。草稿幂等键和 webhook 的 `event_key` 避免重启重复发。
8. **测试对着假 IB。** 65 个 `test_*.py` 在 `restart/engine/tests`，不依赖本机 Gateway。新闻有 fixture 开关。

---

## 7. 风险与可完善

### P0

无。仓库里看不到「现在就会报单」或「密钥已经进 Git」的证据。

下面两件仓库看不见，需要峰哥在 Mac 上看一眼。若交易开关已经是 true，并且 Gateway 的 Read-Only 已取消，再把它们当成 P0：

- 本机 `IBKR_ENGINE_TRADING_ENABLED`
- IB Gateway → API → Settings 的 Read-Only API，以及 Master API client ID 是否仍是 71

### P1

1. **三套架构文档同时有效。** `docs/架构决策_2026-09-11.md` 否决 Gateway；`PROJECT.md` / `restart/README.md` 写引擎未提交、报告自 9 月 16 日停更；实际是合天在 MacBook 上应答，`claude/reports` 在 10 月 5 日还有新闻和区间日报。代理按旧文档改，会改错系统。
2. **「绝不报单」和代码两条说法。** README 开头和 `__main__.py` 的帮助文字写从不报单。`trading/submit.py` 在开关打开且凭证武装守卫后会调用原来的 `placeOrder`。yaml 里的 `trading.enabled: false` 不被加载。人若只读第一段，会低估这把环境变量。
3. **新闻和区间有两条管道。** 面板 `news/` 拉一次；例程自己再拉 Finnhub/SEC/RSS，并因助手没有 K 线和关注接口而改读 Yahoo 与本机 JSON。同一事实会有两份时间、两套匹配规则。`news_push.json` 还没成为例程的输入。
4. **`last_run.json` 的总 `status` 仍是 9 月 15 日的 `failed`。** 今日子任务已是 `ok`。按铁律「失败不许写正常」的人，和按子字段判断的人，会得到相反结论。
5. **`main` 有保护，但没有 Actions。** 白名单、报单守卫、无密钥扫描都不在合并前执行。云端代理的 pytest 若没在 PR 里跑，保护分支挡不住逻辑回归。
6. **助手 API 的写命令和只读查询同一前缀。** 只读例程持有的 HMAC，技术上也能调用 `pause` / `veto` / `confirm_and_*`。交易开关关上时提交会被拒绝，暂停和否决不受这把开关限制。

### P2

1. `/healthz` 不经面板登录。只暴露运行状态，仍建议只给本机或再套一层助手鉴权。
2. `.env.example` 写对账默认 300 秒，代码和 yaml 是 30 秒。
3. 密钥扫描不覆盖 `restart/macbook-kit`。假账户 `DU1234567` 在扫描范围外。
4. `mask_account` 保留首尾。面板和助手响应里的掩码仍能对上账户的头尾。
5. 关注有两套：面板 `watchlist_panel.json`（`#follow`）和选股文件里的峰哥关注（`#watch`）。例程要读两个文件才完整。
6. 已合并的 `cursor/*` 分支不删除，远端分支列表持续变长。
7. `runtime.py`、`ibapi_session.py`、`list-table.js` 继续加功能时，审查成本会先于正确性出问题。
8. 面板新闻缓存键不含选股名单。只改选股、不改持仓和关注时，180 秒内匹配用的是上一份宇宙。
9. 旧 `prompts/routine-*.md` 仍指示使用 IBKR MCP 写工具约束。那些 routine 若在 claude.ai 上被重新启用，会和「Cursor / 例程不授权 IBKR MCP、查账户走引擎」的现行做法并行。

---

## 8. 是否需要重构

**结论：局部补强。不建议现在做分期大重构，也不要推倒重写成新服务。**

合天的进程边界（本机 Gateway、回环面板、签名助手 API、SQLite、Git 只收报告）是清楚的，安全开关有测试。现在的故障来自文档和数据管道有两份，不是来自层与层的方向反了。把 `runtime.py` 整文件拆开、或把面板改成独立前端工程，不会消除双新闻管道，也不会给 `main` 加上测试。

可执行、仍然不改代码的建议（按顺序）：

1. **峰哥在 Mac 上确认两把现场锁**：`IBKR_ENGINE_TRADING_ENABLED` 未设或不是 true；Gateway Read-Only 仍勾着；Master API client ID 仍是 71；Mac mini 的 IBC 自启保持 off，直到决定迁移。同一账户不要两台 Gateway 同时自启。
2. **人写一页「现行架构」**，放在 `docs/`（routine 按铁律不改 `docs/`）。标明：查账户走合天 `/assistant/v1`；9 月 11 日决策里「不跑 Gateway」已退役；`macbook-kit` 归档、不以它为部署目标；`PROJECT.md` 里「未提交 / 报告停更」两句作废。
3. **例程改读引擎已经算好的新闻**（`GET /api/news/push` 要面板鉴权，更合适的是给助手加一个只读 `news` 命令，读 `news_push.json`）。区间日报要么助手增加只读历史 K 线，要么在报告里把 Yahoo 写成指定源，不要写成引擎失败后的临时替代。关注列表用一个只读命令吐出，避免例程去读本机 config 路径。
4. **给 `restart/engine` 加一个只跑 pytest 的 GitHub Actions**（假 IB，不连 4001，不读钥匙串）。`main` 保护若可以要求这个检查，再打开。在此之前，合并合天 PR 的人要看到测试输出。
5. **整理 `state/last_run.json` 的字段约定**：总 `status` 只表示最近一次任务，或改成按任务名各自一个状态。不要让 9 月 15 日的 `failed` 留在总字段里。
6. **文档首段改成与 `submit.py` 相同的句子**：默认不报单；只有环境变量打开交易开关、Gateway 取消只读、并且本次确认通过守卫，才会 `placeOrder`。yaml 的 `trading.enabled` 若继续留着，要在注释里写「加载器忽略此项」。
7. **下次碰到 `runtime.py` 时再拆**，按「订阅 / 对账 / 日报」挪函数，不单独立项重写。`macbook-kit` 在归档页写明之前不要再改。
8. **人合并后删掉对应 `cursor/*` 分支**，或打开 `delete_branch_on_merge`。与本次评估无关的功能 PR 不要夹带这项设置。

---

## 9. 附录：关键路径

| 路径 | 角色 |
|---|---|
| `restart/engine/README.md` | 合天现行说明（开头「从不报单」与后文「确认后下单」需对齐） |
| `restart/engine/src/ibkr_engine/__main__.py` | 进程入口；uvicorn 关闭 `proxy_headers` |
| `restart/engine/src/ibkr_engine/config.py` | 双锁 live、面板鉴权、交易开关只读环境变量 |
| `restart/engine/src/ibkr_engine/constants.py` | 报单黑名单、只读白名单、状态机、端口 |
| `restart/engine/src/ibkr_engine/secrets.py` | 环境变量与钥匙串 |
| `restart/engine/src/ibkr_engine/ib/safe_client.py` | `placeOrder` 守卫 |
| `restart/engine/src/ibkr_engine/ib/allowlist.py` | 运行时拒绝白名单外的 EClient 方法 |
| `restart/engine/src/ibkr_engine/ib/pacing.py` | 40/秒与 120/分钟 |
| `restart/engine/src/ibkr_engine/ib/ibapi_session.py` | Gateway 会话与详情缓存 |
| `restart/engine/src/ibkr_engine/runtime.py` | 主循环与本地日报 |
| `restart/engine/src/ibkr_engine/db.py` | SQLite 表 |
| `restart/engine/src/ibkr_engine/state_machine.py` | 草稿转移与出站事件 |
| `restart/engine/src/ibkr_engine/trading/submit.py` | 确认后才可能报单 |
| `restart/engine/src/ibkr_engine/web/app.py` | `/healthz`、面板、`/assistant/v1` |
| `restart/engine/src/ibkr_engine/web/auth.py` | Tailscale 回环检查、HMAC |
| `restart/engine/src/ibkr_engine/web/pages/catalog.py` | 页面目录 |
| `restart/engine/src/ibkr_engine/web/templates/dashboard.html` | 顶栏与「更多」（以 `8ecee7a` 为准） |
| `restart/engine/src/ibkr_engine/web/static/fill-notices.js` | 铃铛、角标、右上角堆叠 |
| `restart/engine/src/ibkr_engine/news/` | 面板新闻管道与 fixture |
| `restart/engine/config/engine.yaml` | 部署配置；`rules` 不在这里 |
| `restart/engine/config/order_rules.yaml` | `rules: []` |
| `restart/engine/.env.example` | 空密钥模板 |
| `restart/gateway/README.md` | IBC、一台自启、2FA |
| `restart/engine/tests/test_no_secrets.py` | 引擎目录密钥扫描 |
| `docs/架构决策_2026-09-11.md` | 旧决策，尚未标退役 |
| `PROJECT.md`、`TODO.md`、`restart/README.md` | 台账，其中「未提交 / 停更」已过期 |
| `CLAUDE.md` | 旧 routine 铁律；仍约束 `claude/reports` 的写法 |
| `requirements/README.md` | issue 与看板流程 |
| `claude/reports`：`reports/2026-10-05/intraday-news.md`、`intraday-range.md`、`state/last_run.json` | 今日例程产出；不在 `main` 工作区 |

评估人：云端只读架构评审。数据时间：2026-10-05（评审对照远端 `main` 与 `claude/reports`，不是行情快照）。
