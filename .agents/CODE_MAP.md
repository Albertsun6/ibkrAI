# ibkrAI Code Map (AI Quick Index)

本索引采用**人机分区结构**：第 1 节保留不可从代码推断的安全红线与速查命令；第 2–7 节由 `scripts/code_index.py sync --write` 全自动确定性生成，并受 `test_structural_unification.py` 硬门禁守护零漂移。

## 1. 安全边界、硬性守门与极速定位命令（改动前必读）

- **报单口只有两处**：引擎的 `restart/engine/src/ibkr_engine/trading/submit.py`，和自动交易下单程序的 `restart/papertrader/src/papertrader/`（发单只经 `guard.py`，ADR-0041、ADR-0042）。`reqGlobalCancel(` 只许在前者。教学用的 `macbook-kit`、`starter-kit` 各有自己的客户端，不算在内。见 `test_no_place_order.py`、`papertrader/tests/test_guard.py`。
- **受保护根目录文件**：严禁修改 `CLAUDE.md`；`.mcp.json` 永不进入本仓库。
- **前后端公共底座（新增逻辑优先复用，禁复制样板）**：
  - 后端 Web 路由：`restart/engine/src/ibkr_engine/web/http_helpers.py`（`read_json_dict` / `require_json_dict` / `guard_panel_write` / `csv_attachment_response`）。
  - 前端基础底座：`restart/engine/src/ibkr_engine/web/static/desk-core.js`（`window.DeskCore`：`esc` / `cleanSymbol` / `apiJson` / `csrfToken` / `loadJson` / `saveJson` / `readScriptJson` / `toast` / `pushEsc`）。
- **前端样式与转义门禁**：
  - 所有 JS `esc()` 必须委托 `window.DeskCore.esc` 或将 `'` 转义为 `&#39;`。
  - `restart/engine/src/ibkr_engine/web/static/desk.css` 禁止 `font-size: 11px` / `12px`，`font-size: 10px` 出现次数必须为 `1`。
  - `web/static/*.js` 全量须通过 `node --check`，HTML 引用的 `/static/*` 必须真实存在。
- **极速定位与验收命令**：
  ```bash
  # 定位路由/表/符号、大文件行号大纲、影响面与最小单测、刷新本索引
  python3 scripts/code_index.py locate "<关键词/路由/表名>"
  python3 scripts/code_index.py outline <相对路径>
  python3 scripts/code_index.py impact <相对路径>
  python3 scripts/code_index.py sync --write

  # 全量门禁验收
  for f in restart/engine/src/ibkr_engine/web/static/*.js; do node --check "$f" || exit 1; done
  python3 scripts/code_index.py sync --check
  PYTHONPATH="$PWD/restart/engine/src" ~/code/ibkrAI/restart/engine/.venv/bin/pytest restart/engine/tests -q --tb=short
  ```

<!-- AUTO-GENERATED:START -->
<!-- 由 scripts/code_index.py sync --write 自动生成；请勿手改此区块 -->

## 2. 全仓统计快照（自动同步）

- 后端 Python：`253` 个业务模块（共 `111768` 行） · 前端静态 JS：`93` 个文件（共 `57606` 行）
- HTTP/WS 路由：`187` 条 · SQLite 表：`36` 张 · 自动化测试：`239` 个文件 · 架构 ADR：`46` 篇

## 3. 后端模块索引（按分层自动生成）

### 引擎核心、状态机、选股与账本
- `restart/engine/src/ibkr_engine/__main__.py` (174L) — 合天引擎命令行启动入口与 Uvicorn 异步主循环装配。
- `restart/engine/src/ibkr_engine/account_cards.py` (300L) — 账户概览上可勾选的卡片。
- `restart/engine/src/ibkr_engine/account_ledger.py` (211L) — 新安装：模拟盘还是实盘跟着 Gateway 登录的账户走，两种账户各记各的账本（ADR-0038）。
- `restart/engine/src/ibkr_engine/alarm_notices.py` (132L) — 面板告警消息。和成交消息进同一个右上角列表。
- `restart/engine/src/ibkr_engine/analytics.py` (325L) — 自存每日净值上的百分比、回撤、夏普。不访问 IBKR。
- `restart/engine/src/ibkr_engine/api_health.py` (742L) — API 协议契约漂移与异常跟踪自愈模块（ADR-0010，纯只读追踪与安全自愈，绝不触碰报单边界）。
- `restart/engine/src/ibkr_engine/assistant_reads.py` (237L) — 助手只读：新闻短文、合并关注、缓存日 K。
- `restart/engine/src/ibkr_engine/atomic_json.py` (99L) — 统一 JSON 原子持久化与 CSV 安全转义基础设施。
- `restart/engine/src/ibkr_engine/auto_updater.py` (999L) — 合天双时机自动快进升级、原子交易排空闸门与冷启动回滚引擎（ADR-0018）。
- `restart/engine/src/ibkr_engine/backup.py` (1009L) — SQLite WAL 一致性在线热备、校验、滚动清理与隔离恢复演练（叶子模块，零报单写入口）。
- `restart/engine/src/ibkr_engine/bar_freshness.py` (46L) — 日 K 够不够拿来算列表涨幅。
- `restart/engine/src/ibkr_engine/bookkeeping.py` (1197L) — 统一财务记账总账/明细账引擎（ADR-0024 v11）：多归属零毁坏管理、唯一分润台账、同源总账与批量改归属。
- `restart/engine/src/ibkr_engine/borrow_ledger.py` (21L) — 借券费：盈透会改已经出过的借券费，同一天同一只股票以最新一次报表为准。
- `restart/engine/src/ibkr_engine/chart_math.py` (652L) — 走势图用的周期表和指标。只根据 IB 已经返回的 K 线计算，不访问外部行情。
- `restart/engine/src/ibkr_engine/clock.py` (49L) — 系统时钟与测试冻结时钟抽象（统一提供 UTC 与美东 ET 时间）。
- `restart/engine/src/ibkr_engine/company_names.py` (345L) — 股票代码到中文名、英文全名。只读本地对照表，不向 IB 查合约。
- `restart/engine/src/ibkr_engine/config.py` (573L) — 引擎配置加载器：合并程序默认、个人目录 engine.yaml、环境变量与 macOS Keychain 密钥，强制隔离实盘/模拟盘开关。
- `restart/engine/src/ibkr_engine/constants.py` (320L) — 安全边界与端口常量。改这里等于改铁律。
- `restart/engine/src/ibkr_engine/daily_backfill.py` (96L) — 选股、关注、持仓要补的日 K。
- `restart/engine/src/ibkr_engine/db.py` (974L) — SQLite WAL 数据库连接管理、Schema 建表与渐进式表结构迁移。
- `restart/engine/src/ibkr_engine/display_tz.py` (63L) — 顶栏本地时间的时区与显示名。只管显示，不影响成交时间换算（那是 ib.gateway_timezone）。
- `restart/engine/src/ibkr_engine/draft_card.py` (507L) — 挂单草稿卡片。一张卡片里放主单、止盈、止损，并标出数量、金额、最大亏损、字段来源。
- `restart/engine/src/ibkr_engine/engine_chat_draft.py` (385L) — 自然语言对话下单草稿与股票合约/参考价解析 Mixin（从 runtime.py 拆出）。
- `restart/engine/src/ibkr_engine/engine_flex.py` (491L) — Engine Flex 同步与调度协作模块（纯只读历史净值/出入金/成交拉取，不触发任何报单动作）。
- `restart/engine/src/ibkr_engine/engine_snapshot.py` (1033L) — Engine 状态快照、持仓/成交/挂单/草稿视图拼装与增量缓存协作模块（纯只读序列化，绝不报单）。
- `restart/engine/src/ibkr_engine/engine_snapshot_views.py` (224L) — 引擎快照只读视图序列化纯函数（从 engine_snapshot.py 抽离，零循环导入）。
- `restart/engine/src/ibkr_engine/engine_ticket_facade.py` (288L) — 合天主引擎票据、改撤预览、期权链与归档门面 Mixin（从 runtime.py 抽离）。
- `restart/engine/src/ibkr_engine/engine_ticket_queries.py` (202L) — 下单票据只读状态、持仓查询、可平数量与单腿期权快拍查询（叶子模块，从 engine_order_ticket.py 拆出）。
- `restart/engine/src/ibkr_engine/engine_watchlist.py` (701L) — Engine 关注列表、桌面行情线预算与选股报价协作模块（只读行情与本地待确认草稿，绝不报单）。
- `restart/engine/src/ibkr_engine/features.py` (138L) — 可选功能的开关（ADR-0039）。核心（持仓、挂单、报告、记账、手动下单）没有开关。
- `restart/engine/src/ibkr_engine/fill_notices.py` (97L) — 成交消息。一条消息对应一笔成交（按 execId 家族去重）。
- `restart/engine/src/ibkr_engine/fills.py` (291L) — 成交页用的字段。
- `restart/engine/src/ibkr_engine/flex.py` (836L) — H01 Flex Web Service v3：SendRequest → 轮询 GetStatement → 解析按日净值。
- `restart/engine/src/ibkr_engine/flex_confirm.py` (67L) — 成交的 Flex 确认状态：待结单 → 已对账 / 补齐；超期仍无对账单记录 → 待核。报告与面板告警共用同一判据。
- `restart/engine/src/ibkr_engine/gifted_stock.py` (149L) — 赠股：券商送的股票不是交易所得，不进交易盈亏；卖出所得记「其他收入」。
- `restart/engine/src/ibkr_engine/glossary.py` (234L) — 全局统一精简名词库（SSOT Glossary）只读加载器与映射查询接口。
- `restart/engine/src/ibkr_engine/grid/auto_trade.py` (445L) — 自动交易：记下标的、起止时间和预测的最高最低价，选一套策略、填股数，按设置算出容差和止损。
- `restart/engine/src/ibkr_engine/grid/backtest.py` (215L) — 用 1 分钟 K 线回放单日网格。
- `restart/engine/src/ibkr_engine/grid/bars_store.py` (120L) — 1 分钟 K 线的本地库。独立于 engine.db，删掉可以重新下载。
- `restart/engine/src/ibkr_engine/grid/download.py` (313L) — 从本机 IB Gateway 只读下载 1 分钟 K 线（TRADES，常规时段）。
- `restart/engine/src/ibkr_engine/grid/experiment.py` (286L) — 网格第 1 步的回测实验：前段选参数，后段只验证一次。
- `restart/engine/src/ibkr_engine/grid/paper.py` (324L) — 下单程序的开关和传话：到时间把它拉起来、读它写的状态、把用户点的按钮记给它。
- `restart/engine/src/ibkr_engine/grid/plan_bars.py` (175L) — 已截止计划那一段的 1 分钟 K 线：存在 <数据目录>/auto_trade_bars/，以后看这条计划都从这里画。
- `restart/engine/src/ibkr_engine/grid/simulate.py` (165L) — 自动交易的事后模拟：计划截止后取这段时间的真实行情，交给单独的模拟程序算，结果写进数据目录。
- `restart/engine/src/ibkr_engine/grid/strategy.py` (129L) — 单日网格的策略内核：纯状态机，不碰行情来源，也不下单。
- `restart/engine/src/ibkr_engine/grokbot.py` (221L) — Grok Bot 提醒。向可配置的 HTTPS webhook POST JSON。
- `restart/engine/src/ibkr_engine/ib_time.py` (133L) — 把 IB 回报里的时间字符串收成 UTC。
- `restart/engine/src/ibkr_engine/interest_ledger.py` (99L) — 融资利息：只认报表里真实扣款、入账的行（ADR-0024 2026-12-30 修订）。每日计提只留底，不算费用。
- `restart/engine/src/ibkr_engine/ledger.py` (229L) — 每日交易账本与绩效归因统计（纯只读聚合，不下单、不访问 IBKR）。
- `restart/engine/src/ibkr_engine/list_layout.py` (101L) — 持仓、期权、选股的列显示和顺序。
- `restart/engine/src/ibkr_engine/list_metrics.py` (863L) — 选股列表的长桥七列。
- `restart/engine/src/ibkr_engine/listfmt.py` (179L) — 列表页共用的数字、成本和新鲜度。服务端渲染与列配置都走这里。
- `restart/engine/src/ibkr_engine/logging_setup.py` (40L) — 按日轮转日志配置与底层 ibapi 噪音日志级别收敛。
- `restart/engine/src/ibkr_engine/lot_pairing.py` (567L) — 买卖配对核心引擎（全历史跨日 FIFO 自动配对 + 原子防冲突全局手动改配）。
- `restart/engine/src/ibkr_engine/manual_matching.py` (1736L) — 报告页人工匹配核心引擎（ADR-0033）：先扣除人工匹配股数、剩余股数跑标准 FIFO、联动重算净盈亏与工作台。
- `restart/engine/src/ibkr_engine/market_hours.py` (32L) — 交易时段。伦敦时间用时区库按 Europe/London 计算，不写死香港或美东偏移。
- `restart/engine/src/ibkr_engine/models.py` (394L) — 核心不可变领域数据模型（行情、持仓、委托、成交、账户盈亏与草稿信号）。
- `restart/engine/src/ibkr_engine/notify.py` (82L) — Webhook 告警投递器与未送达事件的重试冲刷逻辑。
- `restart/engine/src/ibkr_engine/orderd/__main__.py` (57L) — 启动下单程序。平时由合天拉起（keeper.py），合天停了它接着跑。
- `restart/engine/src/ibkr_engine/orderd/ask.py` (295L) — 开始自动交易前，请手动下单程序代问盈透：整条计划的保证金够不够。只问不发单，合天和自动交易程序共用。
- `restart/engine/src/ibkr_engine/orderd/bell.py` (46L) — 叫醒对方。只是提醒「去看表」，丢了也没事，两边另外都会定时看。
- `restart/engine/src/ibkr_engine/orderd/client.py` (253L) — 合天这边的接头：把确认过的整组单交给下单程序，等它回话。合天自己不发单。
- `restart/engine/src/ibkr_engine/orderd/codec.py` (42L) — 合约和订单存进指令表再原样取出来。只认 ibapi 自己的类，存的是它们的全部字段。
- `restart/engine/src/ibkr_engine/orderd/ids.py` (108L) — 跨程序领单号。手动和自动各跑各的，靠一个小文件错开单号。
- `restart/engine/src/ibkr_engine/orderd/keeper.py` (73L) — 合天这边：保证下单程序一直在跑。不在就拉起，连着拉不起来就越隔越久。
- `restart/engine/src/ibkr_engine/orderd/ledger.py` (322L) — 手动单的账：合天往里写指令，下单程序领走、逐张记、写回结果。
- `restart/engine/src/ibkr_engine/orderd/manual_wire.py` (275L) — 只给手动用的两样：一键全撤，和用 0 号改撤盈透软件里手动挂的单。自动交易不引用这个文件。
- `restart/engine/src/ibkr_engine/orderd/place.py` (91L) — 下单程序用到的文件放哪、现在该用哪份代码。合天和下单程序都从这里取，两边不会各说各的。
- `restart/engine/src/ibkr_engine/orderd/server.py` (575L) — 下单程序主体。一个线程做所有决定：领指令、发出、听回话、记账。
- `restart/engine/src/ibkr_engine/orderd/wire.py` (167L) — 公共发送层：手动和自动都从这里把单送到盈透。
- `restart/engine/src/ibkr_engine/owner_change.py` (227L) — 归属修改的影响预览、改前记录与撤销（ADR-0036 补充）：预览只在内存账本副本上试算，绝不写真账本。
- `restart/engine/src/ibkr_engine/owner_defaults.py` (72L) — 归属的默认值。新库只有「我」一个人；拆分前建的库继续用当年的两人默认（ADR-0037）。
- `restart/engine/src/ibkr_engine/packaged/archive.py` (249L) — 安装版的备份：整个数据目录打成一个 zip，拷到哪台电脑都能恢复。
- `restart/engine/src/ibkr_engine/packaged/boot.py` (244L) — 安装版的启动入口：run.sh 总是用「当前版本」的 Python 调它。
- `restart/engine/src/ibkr_engine/packaged/installer.py` (153L) — 安装的后半段：install.sh 把程序解开并核对好以后，用新版本自己的 Python 调它。
- `restart/engine/src/ibkr_engine/packaged/release.py` (123L) — 找新版本、下载、核对、解开。更新地址可配置，不依赖 git，也不写死任何仓库。
- `restart/engine/src/ibkr_engine/packaged/service.py` (71L) — 开机自启动。别处只用 start / stop / forget 三个动作，以后加 Windows、Linux 时在这里各加一个类。
- `restart/engine/src/ibkr_engine/packaged/updater.py` (193L) — 安装版的升级器：接口和 AutoUpdater 一样，所以页面、向导、账本切换都不用改。
- `restart/engine/src/ibkr_engine/personal.py` (244L) — 个人目录：把属于使用者本人的设置和名单，与程序自带的中性默认值分开（ADR-0037）。
- `restart/engine/src/ibkr_engine/picks_manual.py` (183L) — 选股页手动加进分组的股票。
- `restart/engine/src/ibkr_engine/picks_market.py` (886L) — 选股页行情：只订 SMART，离开页面退订。盘口另算，权限不够就空着。
- `restart/engine/src/ibkr_engine/picks_volatility.py` (607L) — 模块 1「选股 · 大盘高波」量化指标与交易摩擦纯计算引擎（WBS 1.1.3 / 1.1.2）。
- `restart/engine/src/ibkr_engine/pnl_reports.py` (1029L) — 盈亏报告、标的归因与命名操作报告核心引擎（严格只读、全精度计算、原币分加、严格按券商订单 ID 合并）。
- `restart/engine/src/ibkr_engine/position_lots.py` (101L) — 把券商持仓按未平的成交批次分给归属人，供报告的「未实现」用。金额都是持仓原币，换美元由报告做。
- `restart/engine/src/ibkr_engine/prompts.py` (142L) — 全局提示词单一真源（SSOT Prompts）只读加载、运行时热覆写与占位符格式化模块。
- `restart/engine/src/ibkr_engine/prompts_store.py` (395L) — 全局提示词与 IBKR 拒单自定义翻译运行时热存储（按 data_dir 隔离 + 原子写入 + 脱敏未译收件箱）。
- `restart/engine/src/ibkr_engine/quote_display.py` (454L) — 持仓页现价来源、盘外第二行、休市变灰、周末当日盈亏缓存。
- `restart/engine/src/ibkr_engine/risk.py` (55L) — 风险检查。金额、股数、当天亏损上限已按峰哥 2026-10-04 的决定取消，不换新数字。
- `restart/engine/src/ibkr_engine/row_numbers.py` (247L) — 列表编号：单据缩写加序号（CL12、OD3），全局一套，存在 row_numbers 表里。
- `restart/engine/src/ibkr_engine/runtime.py` (1633L) — 合天主引擎运行时：连接守护、风控状态机、快照与下单安全编排。
- `restart/engine/src/ibkr_engine/sec_edgar_dossier.py` (827L) — SEC EDGAR 半自动投研档案（stock_dossiers.json）拉取与无损合并工具。
- `restart/engine/src/ibkr_engine/secrets.py` (179L) — 从环境变量和 macOS 钥匙串读密钥。仓库里不放真实值。
- `restart/engine/src/ibkr_engine/session_bands.py` (300L) — 分时 / 五日 / 分钟 K 的四时段：夜盘、盘前、盘中、盘后。
- `restart/engine/src/ibkr_engine/setup_assist.py` (149L) — 首次配置向导里的旺财：把一句话（文字或录音）变成要填的框。只填，不保存（ADR-0038 5.6）。
- `restart/engine/src/ibkr_engine/setup_wizard.py` (314L) — 首次配置向导的后端（ADR-0038）：读现状、校验后写个人设置、存密钥。
- `restart/engine/src/ibkr_engine/share_qty.py` (13L) — 平仓的整股数量。
- `restart/engine/src/ibkr_engine/state_machine.py` (842L) — 草稿状态机与 SQLite 持久化存储（委托、成交、告警、净值与分账配置）。
- `restart/engine/src/ibkr_engine/stock_detail.py` (985L) — 个股详情页（#52 第一版，#81 走势图，#96 四时段）的数据拼装。只读：不发单、不改单、不撤单。
- `restart/engine/src/ibkr_engine/stock_detail_live.py` (348L) — 个股详情实时分时/K 线合入与 SSE event: stock 增量推送拼装（只读，从 stock_detail.py 拆出）。
- `restart/engine/src/ibkr_engine/stock_dossier.py` (664L) — 个股双层分析拼装：第一层自动定量估值/区间表现/同行对比 + 第二层 SEC 结构化投研档案。
- `restart/engine/src/ibkr_engine/stock_picks.py` (387L) — 读取选股 JSON，整理成面板能直接画的结构。
- `restart/engine/src/ibkr_engine/stock_splits.py` (117L) — 拆股、合股：报表里有拆股记录时，把拆股那天还拿着的旧成交换成拆股后的股数和价格。
- `restart/engine/src/ibkr_engine/store_executions.py` (402L) — EngineStore 成交回报观察、更正单去重与佣金回填 Mixin（从 state_machine.py 拆离）。
- `restart/engine/src/ibkr_engine/store_flex_vouchers.py` (451L) — EngineStore Flex 借券费、股息分红与利息凭证合并持久化 Mixin。
- `restart/engine/src/ibkr_engine/store_ledger_reports.py` (476L) — EngineStore 账本缓存版本、每日净值/出入金、每日报告、操作报告与手动批次配对 Mixin。
- `restart/engine/src/ibkr_engine/store_manual_matches.py` (240L) — 人工匹配组（manual_match_groups / manual_match_legs）SQLite 持久化 Mixin（ADR-0033…
- `restart/engine/src/ibkr_engine/store_notices_events.py` (398L) — EngineStore 告警通知、成交通知、事件投递、Nonce 与面板审计持久化 Mixin。
- `restart/engine/src/ibkr_engine/store_owner_ledger.py` (704L) — EngineStore 多人分账配置、v11 账本迁移、归属指派、规则历史与分润结算 Mixin。
- `restart/engine/src/ibkr_engine/store_owner_migration.py` (238L) — ADR-0024 (v11) 多归属账本幂等迁移、基线备份与旧结算只读冻结触发器（叶子模块，零循环导入）。
- `restart/engine/src/ibkr_engine/table_config.py` (210L) — 新版桌面端统一表格配置（持仓、选股、订单、筛选器、账本归因）。
- `restart/engine/src/ibkr_engine/tech_analysis.py` (1205L) — 状态自适应技术分析与涨跌评估纯计算引擎（布林带 · RSI · 均线趋势 · MACD/量能）。
- `restart/engine/src/ibkr_engine/trade_time_analytics.py` (922L) — 挂单级可折叠交易历史与美东时段最佳时间盈亏分析引擎（ADR-0019，严格只读纯计算）。
- `restart/engine/src/ibkr_engine/trader_daily_reports.py` (379L) — 多归属分账报告按日统计、区间交易量增强与 daily.csv 导出（ADR-0024）。
- `restart/engine/src/ibkr_engine/trader_reports.py` (1781L) — 多归属分账报告核心引擎（ADR-0024 v11）：整户 FIFO 先核算、多归属动态分账、借券/分红/利息同源对齐。
- `restart/engine/src/ibkr_engine/transfer.py` (161L) — 导出导入：把合天整个搬到另一台电脑，密钥也带上，用密码加密。
- `restart/engine/src/ibkr_engine/universe_scanner.py` (570L) — 模块 1.3.2 全市场百亿高波双轨扫描与无偏主池重评核心引擎（ADR-0014）。
- `restart/engine/src/ibkr_engine/us_session.py` (358L) — 最近一个美股交易日。
- `restart/engine/src/ibkr_engine/version_info.py` (189L) — 合天运行时版本元信息与更新日志只读解析器。
- `restart/engine/src/ibkr_engine/watchlist_panel.py` (265L) — 面板「关注」名单。和选股页的峰哥关注栏不是同一份数据。
- `restart/engine/src/ibkr_engine/watchlist_quote.py` (239L) — 关注页行情显示。对齐 #122 的来源标签，但不另订夜盘。
- `restart/engine/src/ibkr_engine/watchlist_search.py` (136L) — 关注页合约搜索。身份以 Gateway 返回的合约为准。

### 下单安全、票据与期权
- `restart/engine/src/ibkr_engine/engine_option_chain.py` (348L) — 期权链 T 型报价视图、视口租约同步与纯内存推送模块（从 engine_order_ticket.py 拆出）。
- `restart/engine/src/ibkr_engine/engine_options_range.py` (680L) — 日内高低点期权选优、策略缓存与安全受控预览编排模块（从 runtime.py 拆出）。
- `restart/engine/src/ibkr_engine/engine_order_ticket.py` (1351L) — 下单票据、期权链、一键全撤与语音下单运行时辅助模块（从 runtime.py 拆出以保持 runtime.py < 2100 行）。
- `restart/engine/src/ibkr_engine/expected_range.py` (190L) — 今日预期范围。
- `restart/engine/src/ibkr_engine/option_range_pricer.py` (762L) — 日内高低点估算驱动的期权定价、路径概率与收益/稳健选优纯算法模块。
- `restart/engine/src/ibkr_engine/order_action_preview.py` (1682L) — AI 引擎既有挂单改撤预览状态机与防 TOCTOU 三道提交门禁（严格无发单权）。
- `restart/engine/src/ibkr_engine/order_algo.py` (108L) — IBKR 原生执行与价格管理算法（PMA / Adaptive）纯校验与核对单格式化模块。
- `restart/engine/src/ibkr_engine/order_archive_query.py` (433L) — 历史委托归档聚合查询与 CSV 导出模块（从 order_history_store.py 拆离，带分块批量预取）。
- `restart/engine/src/ibkr_engine/order_desk.py` (213L) — 合天和下单程序之间的事：看着它在跑，听它说单子怎么样了，听到变化就重新拉一份挂单和成交。
- `restart/engine/src/ibkr_engine/order_history_store.py` (1078L) — 订单变更追溯存储与聚合查询（回调差分记录、改单计数、4 源时间线与历史归档）。
- `restart/engine/src/ibkr_engine/order_page.py` (169L) — 下单页和紧凑草稿表。
- `restart/engine/src/ibkr_engine/order_policy.py` (373L) — 峰哥确认的 9 条挂单默认规则。只校验草稿，不下单。
- `restart/engine/src/ibkr_engine/order_presets.py` (222L) — 按资产类别（正股 STK / 期权 OPT）存储与校验默认下单预设参数。
- `restart/engine/src/ibkr_engine/order_preview.py` (1047L) — 服务端下单预览绑定与面板 CSRF 安全守卫（preview_id / digest / 同源 + CSRF token）。
- `restart/engine/src/ibkr_engine/order_ticket.py` (1689L) — 面板下单区核心校验与核对单组装（二期：直连 API · 全系条件单 · 持仓 OCA · 单腿期权与正股触发）。
- `restart/engine/src/ibkr_engine/order_ticket_unifier.py` (371L) — 单源下单预检与载荷归一化模块（ADR-0022）。
- `restart/engine/src/ibkr_engine/position_protection.py` (230L) — 持仓保护覆盖率纯计算模块（只读，不含任何报单逻辑）。
- `restart/engine/src/ibkr_engine/signal/order_rules.py` (433L) — 峰哥挂单规则（YAML）。没有 owner_confirmed_at 或未启用的规则不生效。
- `restart/engine/src/ibkr_engine/trading/bracket.py` (602L) — 括号单三条腿的订单号。主单、止盈、止损分开记，不能互相覆盖。
- `restart/engine/src/ibkr_engine/trading/conditions.py` (541L) — IBKR 服务器端 OrderCondition 校验、编译与中文摘要。
- `restart/engine/src/ibkr_engine/trading/confirm_id.py` (282L) — 一次确认只对准一张具体草稿或订单。
- `restart/engine/src/ibkr_engine/trading/confirm_token.py` (212L) — 面板确认用的一次性令牌。口头确认不走这里。
- `restart/engine/src/ibkr_engine/trading/flatten_gate.py` (117L) — 平仓确认的关口：先过只读检查，再撤单、收数量（ADR-0015 修订）。撤单本身在 flatten_max / submit。
- `restart/engine/src/ibkr_engine/trading/flatten_max.py` (698L) — v7 独立平仓全撤编排、单笔手动单撤单令牌与买卖双向「最多」整单 What-If 测算模块。
- `restart/engine/src/ibkr_engine/trading/handover.py` (194L) — 草稿和下单程序那份账对上号：发之前记下指令号，单号回来补进草稿，崩了凭指令号查回来。
- `restart/engine/src/ibkr_engine/trading/ib_error_zh.py` (289L) — IBKR 常见拒单与警告消息中文化（仅用于面向用户的展示层，不修改底层英文审计原文）。
- `restart/engine/src/ibkr_engine/trading/locks.py` (25L) — 按合约维度的进程内串行互斥锁（叶子模块，零业务依赖，用于打破循环依赖）。
- `restart/engine/src/ibkr_engine/trading/manual_amend.py` (478L) — ADR-0016：TWS 手动单（clientId=0）单笔受控绑定改价的一次性令牌与参数校验模块。
- `restart/engine/src/ibkr_engine/trading/margin_rates.py` (483L) — 持仓正股买卖双边保证金比例低频缓存与后台串行探测（复用 probe_most_sides，不触碰真实报单）。
- `restart/engine/src/ibkr_engine/trading/order_ack.py` (632L) — 订单回执分类、纸盘账号实名防呆与无锁状态确认。
- `restart/engine/src/ibkr_engine/trading/order_checks.py` (1184L) — 共享的委托归属证明、挂单快照 fail-closed 读取、并发锁、统一取整与出站核对（严禁包含报单/撤单调用）。
- `restart/engine/src/ibkr_engine/trading/reconcile.py` (631L) — 未知发送结果自动对账、预写记录原子清理与未决手动改单防重锁（严禁包含报单/撤单调用）。
- `restart/engine/src/ibkr_engine/trading/side_check.py` (171L) — 自动交易保证金试算与可买/可卖上限探测：仅做提示和展示，不锁按钮、不拦提交。
- `restart/engine/src/ibkr_engine/trading/submit.py` (1508L) — 双通道确认后的唯一报单入口。

### IB 接口与行情池 (`ib/`)
- `restart/engine/src/ibkr_engine/ib/allowlist.py` (62L) — 运行时强制：只允许只读观察用的 EClient 方法。
- `restart/engine/src/ibkr_engine/ib/decimals.py` (31L) — ibapi 10.x 把股数、成交量、盘口数量改成 Decimal。
- `restart/engine/src/ibkr_engine/ib/detail_cache.py` (332L) — 个股详情磁盘缓存读写、过期清理、只读日 K 加载与主上市合约筛选（从 detail_feed.py 抽离，零循环导入）。
- `restart/engine/src/ibkr_engine/ib/detail_feed.py` (1651L) — 个股详情页的按需数据（#52 第一版，#81 加上多周期，#96 分时四时段）。只读，不碰下单。
- `restart/engine/src/ibkr_engine/ib/fake.py` (833L) — 测试用假 IB 客户端。不连网、不报单。placeOrder 仍抛错。
- `restart/engine/src/ibkr_engine/ib/gateway_config.py` (60L) — 问 Gateway 的 API 设置里「Read-Only API」勾没勾。只读，不改设置。
- `restart/engine/src/ibkr_engine/ib/gateway_freeze.py` (189L) — IB Gateway L7 假死（TCP 通但 API 握手无响应）探针与无阻塞留证（ADR-0011）。
- `restart/engine/src/ibkr_engine/ib/gateway_probe.py` (123L) — 「测试连接」：只做一次握手，读到账户类型就断开。不订阅、不下单、不返回账号。
- `restart/engine/src/ibkr_engine/ib/ibapi_book_tape.py` (1254L) — IbapiBroker 合约搜索、关注/桌面行情池预算、深度与逐笔成交 Mixin（只读，不含报单边界）。
- `restart/engine/src/ibkr_engine/ib/ibapi_errors_alarms.py` (340L) — IbapiBroker IB 错误路由、农场告警与延时降级自愈 Mixin（从 ibapi_session.py 拆出）。
- `restart/engine/src/ibkr_engine/ib/ibapi_news.py` (456L) — IBKR TWS API 原生实时新闻窄接口 Mixin（ADR-0020，严格只读，绝不触碰报单边界）。
- `restart/engine/src/ibkr_engine/ib/ibapi_options_pool.py` (1924L) — IbapiBroker 期权链参数、合约解析与双行情池 Mixin（只读，不含报单边界）。
- `restart/engine/src/ibkr_engine/ib/ibapi_orders_execs.py` (740L) — IbapiBroker 委托观察、成交回报与对账 Mixin（只读回调，不含报单边界）。
- `restart/engine/src/ibkr_engine/ib/ibapi_portfolio.py` (1412L) — IbapiBroker 账户盈亏、净值摘要、Tick/夜盘行情与持仓重估 Mixin（只读，不含报单边界）。
- `restart/engine/src/ibkr_engine/ib/ibapi_scanner.py` (336L) — IBKR 原生 Scanner 只读快拍 Mixin（ADR-0014）。
- `restart/engine/src/ibkr_engine/ib/ibapi_session.py` (1256L) — 官方 ibapi 会话：流式订阅一次，几十秒对账一次。placeOrder 已被封死。
- `restart/engine/src/ibkr_engine/ib/ibapi_whatif_contracts.py` (516L) — IbapiBroker What-If 保证金预览、订单号分配与合约查询 Mixin。
- `restart/engine/src/ibkr_engine/ib/maintenance.py` (63L) — IBKR 北美日切 / 周末维护窗。时区 America/New_York。
- `restart/engine/src/ibkr_engine/ib/option_catalog.py` (179L) — 期权合约目录归并、ATM 向外成对排序与美股期权常规交易时段辅助模块（ADR-0013）。
- `restart/engine/src/ibkr_engine/ib/pacing.py` (308L) — 出站节奏：官方合计 50 条/秒，本引擎默认 40/秒硬顶 + 360/分钟新开行情保险丝（退订与心跳不占分钟新开预算）。
- `restart/engine/src/ibkr_engine/ib/protocol.py` (49L) — 券商只读 Broker 协议定义与合约规格数据结构。
- `restart/engine/src/ibkr_engine/ib/readonly.py` (134L) — 网关 Read-Only API 的说明。未确认只出灰色说明，不解除软件锁，也不探测。
- `restart/engine/src/ibkr_engine/ib/safe_client.py` (601L) — 向 IBKR 报单的守卫。

### Web 路由与页面 (`web/`)
- `restart/engine/src/ibkr_engine/web/app.py` (352L) — 合天 FastAPI Web 应用工厂、纯 ASGI 鉴权与选择性 GZip 中间件及核心根路由。
- `restart/engine/src/ibkr_engine/web/auth.py` (131L) — 面板 Tailscale/Token 访问门禁、助手 Bearer/HMAC 鉴权与请求速率限制器。
- `restart/engine/src/ibkr_engine/web/desk_boot.py` (144L) — 新面板列表的启动数据。只带代码、名称、分组，不带说明文字。
- `restart/engine/src/ibkr_engine/web/host_guard.py` (26L) — 面板只认自己的地址，挡住别人的域名。
- `restart/engine/src/ibkr_engine/web/http_helpers.py` (133L) — Web 路由层公共请求守卫、JSON 解析与 CSV 下载辅助模块。
- `restart/engine/src/ibkr_engine/web/middleware.py` (155L) — 合天 FastAPI 纯 ASGI 鉴权、连接门禁与选择性 GZip 中间件（从 web/app.py 抽离）。
- `restart/engine/src/ibkr_engine/web/pages/catalog.py` (43L) — 面板页面目录。kind 只有 list / summary / chart / doc 四种。
- `restart/engine/src/ibkr_engine/web/pages/lists.py` (1680L) — 统一列表：列配置只在这里定义。
- `restart/engine/src/ibkr_engine/web/pages/watchlist_view.py` (77L) — 关注页表格。服务端首屏和测试都读这段 HTML。实时刷新在 watchlist.js。
- `restart/engine/src/ibkr_engine/web/push.py` (394L) — 面板只读推送：SSE 集线器。
- `restart/engine/src/ibkr_engine/web/report_html.py` (134L) — 报告页「导出 HTML」：把当前筛选下的 build_subbook_report 结果渲染成单个离线文件。
- `restart/engine/src/ibkr_engine/web/routes_ai.py` (863L) — AI 副驾路由模块：WS 握手鉴权与一次性票据、Gemini 4 原生多模态真流式、会话审计与受控动作网关。
- `restart/engine/src/ibkr_engine/web/routes_assistant.py` (197L) — 外部炒股小助 /assistant/v1/* 受控命令路由模块（带 HMAC 防重放鉴权与速率限制）。
- `restart/engine/src/ibkr_engine/web/routes_auto_trade.py` (188L) — 自动交易页：记预测、选策略、改设置，给下单程序传话。这里不发单，也不碰订单与草稿。
- `restart/engine/src/ibkr_engine/web/routes_backup.py` (97L) — 安装版的备份与恢复接口（ADR-0040）。只有安装包装出来的才注册；写接口一律走 guard_panel_write。
- `restart/engine/src/ibkr_engine/web/routes_bookkeeping.py` (371L) — 统一总账/明细账、多归属管理、交易流水与时段分析路由模块（ADR-0024 v11）。
- `restart/engine/src/ibkr_engine/web/routes_desk.py` (529L) — 桌面工作台路由模块：个股详情、选股指标/报价/分组、统一表格列配置、自选关注与受控下单票据。
- `restart/engine/src/ibkr_engine/web/routes_diagnostics.py` (386L) — API 协议契约漂移诊断与安全自愈路由（ADR-0010）。
- `restart/engine/src/ibkr_engine/web/routes_ledger.py` (452L) — 交易账本、日报、区间盈亏报告、命名操作报告与跨日 FIFO 批次改配路由模块（纯只读与本地复盘标注）。
- `restart/engine/src/ibkr_engine/web/routes_options.py` (114L) — 日内高低点期权定量选优与受控预览子路由。
- `restart/engine/src/ibkr_engine/web/routes_orders.py` (818L) — 统一订单与交易安全路由模块（从 app.py 与 routes_desk.py 收口合并）。
- `restart/engine/src/ibkr_engine/web/routes_prompts.py` (207L) — 全局提示词与 IBKR 拒单自定义翻译受控配置路由。
- `restart/engine/src/ibkr_engine/web/routes_setup.py` (165L) — 首次配置向导接口。写接口一律走 guard_panel_write（面板门禁 + 同源 + CSRF）。
- `restart/engine/src/ibkr_engine/web/routes_traders.py` (215L) — 多归属分账报告（我 / 合作 / 成员）、归属切换、分账配置与分润台账路由模块（ADR-0024 v11）。
- `restart/engine/src/ibkr_engine/web/routes_transfer.py` (98L) — 导出导入接口（ADR-0040）。导出哪种安装都有；导入只有安装版有，因为换数据要由它的启动程序来做。
- `restart/engine/src/ibkr_engine/web/routes_wake.py` (152L) — AI 入口本地常驻语音唤醒 HTTP 配置、票据签发与 WS 安全代理路由模块。
- `restart/engine/src/ibkr_engine/web/tailscale.py` (60L) — 探测 Tailscale Funnel 是否开着。探测不到就当没开，只在文档里警告。
- `restart/engine/src/ibkr_engine/web/ws_panel.py` (960L) — 面板只读 WebSocket 推送集线器（ADR-0012）。

### AI 副驾、MCP 与语音
- `restart/engine/src/ibkr_engine/ai_actions.py` (1057L) — 合天全功能 AI 受控动作网关（严格物理隔离真实发单/撤单/改单，绑定短期 run_id 凭证 + 破坏性操作二次确认）。
- `restart/engine/src/ibkr_engine/ai_local_tools.py` (908L) — 本机全栈受控 AI 工具与冻结确认卡执行器（ADR-0022）。
- `restart/engine/src/ibkr_engine/ai_prompt_catalog.py` (544L) — AI 副驾「指令库」单一真源注册表（能力 ID 1:1 绑定 mcp_readonly.TOOLS 与 ai_tier0.TIER0_KIND…
- `restart/engine/src/ibkr_engine/ai_router.py` (389L) — AI 副驾确定性本地优先智能路由器（ADR-0022：按业务域动态裁剪 4–9 个受控工具防小模型幻觉，深度投研与多模态锁定云端）。
- `restart/engine/src/ibkr_engine/ai_store.py` (611L) — AI 副驾会话记忆与受控动作无敏审计持久化模块（复用 SerializedConnection 短事务）。
- `restart/engine/src/ibkr_engine/ai_tier0.py` (1094L) — AI 副驾 Tier-0 零模型确定性快车道。
- `restart/engine/src/ibkr_engine/ai_tools_core.py` (1110L) — 合天 AI 副驾单源受控工具内核、统一 System Prompt 与界面上下文防注入清洗模块。
- `restart/engine/src/ibkr_engine/ai_tts.py` (331L) — AI 副驾自然女声朗读合成器（首选 Gemini 3.8 Flash-Lite TTS `Aoede` 同源女声，失败回退 `edge-tts…
- `restart/engine/src/ibkr_engine/ai_ui_auto_trade.py` (109L) — 「自动交易」的界面动作（ADR-0025）：右栏切到这只股票，或把新建表单填好并弹出确认框。
- `restart/engine/src/ibkr_engine/ai_ui_catalog.py` (1094L) — 合天全站非下单界面操作单一真源注册表与统一校验网关（ADR-0025）。
- `restart/engine/src/ibkr_engine/ai_ui_transfer.py` (43L) — 「导出、导入」的界面动作（ADR-0025）：只打开窗口。密码和文件由用户自己填、自己点，不经过 AI。
- `restart/engine/src/ibkr_engine/codex_ai.py` (338L) — 本机 ChatGPT Codex CLI 流式全功能受控操控桥接器。
- `restart/engine/src/ibkr_engine/gemini_history.py` (223L) — Gemini 多轮会话历史清洗、成对工具滑窗与内存载荷压缩。
- `restart/engine/src/ibkr_engine/gemini_live.py` (931L) — Google AI Studio · Gemini 4 原生多模态流式对话与全双工实时语音桥接器。
- `restart/engine/src/ibkr_engine/gemini_live_interactions.py` (1091L) — Google AI Studio · Gemini Live 1（Live Interactions API v1beta）全双工桥接与单活跃…
- `restart/engine/src/ibkr_engine/gemini_live_policy.py` (140L) — Gemini Live 实时语音的话术与命中策略：股票名单、名词表、静默调度与「没做却说做了」核对（纯函数，不碰报单）。
- `restart/engine/src/ibkr_engine/gemini_stream.py` (388L) — Google AI Studio · Gemini 4 文本/多模态 SSE 流式问答子系统（从 gemini_live.py 拆出）。
- `restart/engine/src/ibkr_engine/local_llm.py` (309L) — 本机 OpenAI 兼容大模型客户端（对接 llama-server --jinja 等本地服务），输出与 Codex / Gemini 统一…
- `restart/engine/src/ibkr_engine/local_stt.py` (367L) — 本机回环语音转写客户端（仅连 127.0.0.1:18081 Qwen3-ASR / whisper-server，严禁静默上云）。
- `restart/engine/src/ibkr_engine/mcp_readonly.py` (847L) — 本机合天全功能受控 MCP 服务（JSON-RPC 2.0 over stdio，供 Codex CLI 按需调用）。
- `restart/engine/src/ibkr_engine/news/ai_budget.py` (117L) — 新闻 AI 的花费闸门：每天最多调用几次，同一条连着失败几次就先停。
- `restart/engine/src/ibkr_engine/voice_intent_router.py` (1071L) — 注册表驱动两级极速意图路由（Tier-0.5 纯本地语义/槽位召回 + Tier-1 灰区极轻云端结构化路由，ADR-0031）。
- `restart/engine/src/ibkr_engine/voice_lexicon.py` (526L) — 云端原生音频股票词典注入、流式听写回显信封与 Gemini 快速转写（ADR-0029）。
- `restart/engine/src/ibkr_engine/voice_live_stt.py` (925L) — 流式股票专有词转写（Gemini 3.5 Transcribe Live）与本地 <5ms 确定性快车道桥接（ADR-0030）。
- `restart/engine/src/ibkr_engine/voice_local_intent.py` (1879L) — 本地语音固定指令三级漏斗与安全拦截门（Tier-0 规则 -> Tier-1 18082 Qwen3.5-4B -> Tier-2 云端显式提…
- `restart/engine/src/ibkr_engine/voice_order/normalize.py` (175L) — 中文口语数字、金额、期权方向与日期规范化。
- `restart/engine/src/ibkr_engine/voice_order/parser.py` (761L) — 语音口令解析器：规则优先（<5ms）+ 可选沙盒模型兜底。
- `restart/engine/src/ibkr_engine/voice_order/safety.py` (92L) — 语音固定指令前置语义安全门禁与显式现价 BBO 标记（叶子模块，仅依赖 voice_order.normalize）。
- `restart/engine/src/ibkr_engine/voice_slot_probing.py` (1018L) — 本地语音/AI 多轮缺参追问与补槽状态机（纯内存 TTL 草稿池 + 增量槽位解析 + 单轮原话溯源）。
- `restart/engine/src/ibkr_engine/voice_wake.py` (799L) — AI 入口本地常驻语音唤醒配置、回环门禁、独立票据池与 18081 WS 安全代理。

### 分析、信号、新闻与对话子包
- `restart/engine/src/ibkr_engine/chat/checks.py` (261L) — 价格在不在参考价的正确一侧。限价单只提示可能马上成交，不因此拒绝。
- `restart/engine/src/ibkr_engine/chat/cursor_client.py` (137L) — 在本机调用 Cursor SDK。工作目录是空文件夹，不给读文件和跑命令的工具。
- `restart/engine/src/ibkr_engine/chat/parse.py` (402L) — 固定句式。认全了就不叫模型。认成别的订单类型就用中文拒绝。
- `restart/engine/src/ibkr_engine/chat/service.py` (335L) — 一句中文进，一张草稿数据或一句中文出。这个目录不负责报单。
- `restart/engine/src/ibkr_engine/decision/engine.py` (57L) — 策略信号到意向草稿的纯函数决策转换层（不触碰券商写接口）。
- `restart/engine/src/ibkr_engine/news/analyze.py` (928L) — 相关新闻的利好 / 利空 / 中性。
- `restart/engine/src/ibkr_engine/news/article.py` (444L) — 按需只读新闻完整正文提取器（ADR-0021）。
- `restart/engine/src/ibkr_engine/news/fetch.py` (547L) — 拉取公开新闻源。密钥只从环境变量或钥匙串读，不写进仓库。
- `restart/engine/src/ibkr_engine/news/items.py` (281L) — 新闻条目、去重、按时间倒序。
- `restart/engine/src/ibkr_engine/news/match.py` (244L) — 把标题和摘要对上持仓、关注、选股。
- `restart/engine/src/ibkr_engine/news/monitor.py` (753L) — 常驻单写入者实时股市新闻监控与分级降噪引擎（ADR-0020）。
- `restart/engine/src/ibkr_engine/news/parse.py` (312L) — 把 RSS、Atom、Finnhub JSON 收成同一条结构。不访问网络。
- `restart/engine/src/ibkr_engine/news/push.py` (123L) — 把重要新闻收成可推送的短文，并写到数据目录 ``news_push.json``。
- `restart/engine/src/ibkr_engine/news/service.py` (345L) — 合并、匹配、分析，带几分钟内存缓存。
- `restart/engine/src/ibkr_engine/news/translate.py` (466L) — 把标题和摘要译成简体中文。英文原文留在原字段。
- `restart/engine/src/ibkr_engine/signal/base.py` (19L)
- `restart/engine/src/ibkr_engine/signal/example_yaml.py` (85L) — 示例策略：读 YAML 规则。不是峰哥的真实交易规则。

## 4. 前端静态 JS 模块索引（`restart/engine/src/ibkr_engine/web/static/`）

- `restart/engine/src/ibkr_engine/web/static/ai-chat.js` (1890L) [`isSecureContext, requestAnimationFrame, DeskAI`] — 合天 AI 底部悬浮命令胶囊（全线 Gemini 4 原生多模态：文字/贴图 + Option+Space 原生音频直传 + Gemini 4…
- `restart/engine/src/ibkr_engine/web/static/ai-drag.js` (540L) [`removeEventListener, addEventListener, ResizeObserver`] — 合天 AI 副驾悬浮对话框自由拖拽、八向缩放与视口钳位控制器（双态可拖可缩、位置尺寸持久化、双击复位）。
- `restart/engine/src/ibkr_engine/web/static/ai-history.js` (134L) [`DeskAIHistory`] — 合天 AI 副驾引擎状态绿点与 SQLite 历史会话菜单控制器（window.DeskAIHistory）。
- `restart/engine/src/ibkr_engine/web/static/ai-live-audio.js` (1113L) [`DeskAILiveAudio`] — 合天 Gemini 4 Live 主线程音频控制器：优先 AudioWorklet 独立线程，异常或旧环境平滑降级；严格隔离代际与静音 epo…
- `restart/engine/src/ibkr_engine/web/static/ai-live-preconnect.js` (274L) [`DeskAILivePreconnect`] — Gemini Live 单活跃页签预连控制器（window.DeskAILivePreconnect）。
- `restart/engine/src/ibkr_engine/web/static/ai-live-worklet.js` (486L) — 合天 Gemini 4 Live 独立音频线程处理器（仅通过 AudioWorklet.addModule 加载，严禁当普通 script 引…
- `restart/engine/src/ibkr_engine/web/static/ai-order-bridge.js` (203L) [`DeskAIOrderBridge`] — 合天 AI 交易预览与数据刷新独立桥接层（window.DeskAIOrderBridge，ADR-0025）。
- `restart/engine/src/ibkr_engine/web/static/ai-prompts.js` (386L) [`DeskAIPrompts`] — 合天 AI 副驾「指令库」收纳抽屉（消费后端 ai_prompt_catalog 单一真源，支持分类过滤、/ 唤起与 send/fill 双模…
- `restart/engine/src/ibkr_engine/web/static/ai-tts.js` (625L) [`BroadcastChannel, DeskAITts`] — 合天全局统一自然女声朗读播放器（首选服务端 Gemini Aoede / edge-tts 晓晓神经女声，支持自动 CSRF、跨标签原子认领、…
- `restart/engine/src/ibkr_engine/web/static/ai-ui-handlers.js` (465L) [`_sTab`] — 合天全站 10 大业务域（21 项幂等纯视图动作）声明式处理器注册（ADR-0025 一二期全量）。
- `restart/engine/src/ibkr_engine/web/static/ai-ui-registry.js` (494L) [`DeskAIUIRegistry`] — 合天全站非下单纯视图声明式注册总线（window.DeskAIUIRegistry，ADR-0025）。
- `restart/engine/src/ibkr_engine/web/static/ai-wake-audio.js` (595L) [`AbortController, DeskAIWakeAudio`] — 合天 AI 语音唤醒音频管线与纯口令工具模块（window.DeskAIWakeAudio，ADR-0023）。
- `restart/engine/src/ibkr_engine/web/static/ai-wake-endpoint.js` (193L) [`DeskAIWakeEndpoint`] — 合天 AI 语音唤醒实时字幕快照与三档语义动态断句控制器（window.DeskAIWakeEndpoint，ADR-0027）。
- `restart/engine/src/ibkr_engine/web/static/ai-wake-ui.js` (674L) [`getComputedStyle, DeskAIWakeUI`] — 合天 AI 语音唤醒 DOM 挂载、旺财悬浮宠与声波视图模块（window.DeskAIWakeUI，ADR-0023）。
- `restart/engine/src/ibkr_engine/web/static/ai-wake.js` (1328L) [`isSecureContext, cancelAnimationFrame, requestAnimationFrame`] — 合天 AI 入口本地常驻语音唤醒控制器（默认「旺财旺财」，AudioWorklet + 18081 KWS-only 离线待机唤醒 + 唤醒后…
- `restart/engine/src/ibkr_engine/web/static/auto-trade-form.js` (565L) [`AutoTradeForm`] — 自动交易的表单：弹框里新建、修改、设置，也能嵌进个股右栏（openDock）只管新建。字段、默认值、算法、保存只有这一套。
- `restart/engine/src/ibkr_engine/web/static/auto-trade-guide.js` (81L) [`AutoTradeGuide`] — 自动交易的「策略」说明：左边一条一条，右边配图。数字用最近一条计划和现在的设置现算，和新建框同一套公式，不另写一份。
- `restart/engine/src/ibkr_engine/web/static/auto-trade-math.js` (133L) [`AutoTradeMath`] — 自动交易的算术：挂单价位、止损、赚约亏约。只算数，不碰页面，样稿和合天用同一套公式。
- `restart/engine/src/ibkr_engine/web/static/auto-trade-pane.js` (143L) [`AutoTradePane`] — 个股右栏的「自动交易」：和「挂单」一样，这一格永远是新建表单，标的就是当前这只。
- `restart/engine/src/ibkr_engine/web/static/auto-trade-run.js` (446L) [`AutoTradeRun`] — 自动交易真下单的部分（模拟盘，或实盘）：监控页上的真实挂单、成交、持仓，以及「停止」「留仓」「平仓」。到时间自动开始，不用启动（ADR-004…
- `restart/engine/src/ibkr_engine/web/static/auto-trade.js` (639L) [`AutoTradePage`] — 自动交易（#auto-trade）：列表页，点一行进监控页 #auto-trade/编号；新建、修改、设置的弹框在 auto-trade-fo…
- `restart/engine/src/ibkr_engine/web/static/auto-update.js` (490L) [`DeskUpdater, setTimeout`] — 合天自动升级与人工检测升级前端控制器（window.DeskUpdater）。
- `restart/engine/src/ibkr_engine/web/static/backup-settings.js` (69L) — 备份与恢复（ADR-0040）：只有安装包装出来的合天才有这一块。
- `restart/engine/src/ibkr_engine/web/static/bookkeeping.js` (735L) [`BookkeepingPage`] — 统一记账总账与明细账（#bookkeeping，ADR-0024 v11）：总账默认纯只读折叠汇总，明细账支持 + 记一笔弹窗与批量改归属。
- `restart/engine/src/ibkr_engine/web/static/dashboard.js` (487L) [`PanelPages`]
- `restart/engine/src/ibkr_engine/web/static/desk-analysis.js` (832L) [`_sTab, DeskAnalysis`] — 个股深度分析面板（今日/财务/估值/档案/简况）与底部交易/持仓/订单面板（window.DeskAnalysis）。
- `restart/engine/src/ibkr_engine/web/static/desk-books-orders.js` (840L) [`DeskOrdersHelper`] — 订单状态多选筛选、改单追溯时间线抽屉、历史归档与成交明细视图（window.DeskOrdersHelper）。
- `restart/engine/src/ibkr_engine/web/static/desk-books-overview.js` (526L) [`DeskBooksOverview`] — 持仓页顶部「组合概览 + 仓位分布条」（从 desk-books-orders.js 抽离，挂于 window.DeskBooksOvervi…
- `restart/engine/src/ibkr_engine/web/static/desk-books.js` (2124L) [`DeskBooks`] — 持仓与全生命周期订单工作台。与选股共用 window.DeskTable 统一表格引擎。
- `restart/engine/src/ibkr_engine/web/static/desk-chart-config.js` (349L) [`DeskChartConfig`] — 全站图表统一配置中心（window.DeskChartConfig）。
- `restart/engine/src/ibkr_engine/web/static/desk-chart-pnl.js` (74L) [`DeskChartPnl`] — 加在股票图上的两样（window.DeskChartPnl）：时间竖线、图下面的盈亏曲线。
- `restart/engine/src/ibkr_engine/web/static/desk-chart-trading.js` (1065L) [`DeskChartTrading`] — 个股主图交易交互层（window.DeskChartTrading）：
- `restart/engine/src/ibkr_engine/web/static/desk-chart.js` (2209L) [`DeskChartConfig, requestAnimationFrame, _sTab`] — 个股与多图交互式 K 线/分时 SVG 图表引擎（window.DeskChart）。
- `restart/engine/src/ibkr_engine/web/static/desk-cmd.js` (514L) [`DeskCmd`] — 命令面板（Cmd+K / /）、全局键盘导航与选股搜索建议（window.DeskCmd）。
- `restart/engine/src/ibkr_engine/web/static/desk-core.js` (961L) [`DeskCore, DeskGlossary, featureOn`] — 合天前端统一基础底座（window.DeskCore）。
- `restart/engine/src/ibkr_engine/web/static/desk-detail.js` (801L) [`DeskDetail`] — 桌面端右侧详情抽屉、分栏拖拽与个股深度资料异步加载模块。纯只读，绝不触发报单。
- `restart/engine/src/ibkr_engine/web/static/desk-follow.js` (342L) [`_sTab, DeskFollow`] — 桌面端关注快捷栏、星标切换、顺序调整与全局刷新协作模块。只读与关注列表写盘，绝不触发报单。
- `restart/engine/src/ibkr_engine/web/static/desk-grid.js` (1059L) [`fetch, DeskGrid`] — 多图宫格（1/2/4/6/9 联动与拖拽换位）及选股筛选器（#vScreener + DeskTable）（window.DeskGrid）。
- `restart/engine/src/ibkr_engine/web/static/desk-inspector.js` (1427L) [`fetch, _sTab, DeskInspector`] — 合天右侧统一无遮挡检视与内嵌交易坞（window.DeskInspector）及人工改价 Diff/穿盘口提示。
- `restart/engine/src/ibkr_engine/web/static/desk-logos.js` (96L) [`DeskLogos`] — 公司徽标与官网图标解析（window.DeskLogos）。
- `restart/engine/src/ibkr_engine/web/static/desk-longbridge.js` (982L) [`DeskLongbridge`] — 个股右边详情的长桥版式。只拼已经拿到的行情和财务缓存。
- `restart/engine/src/ibkr_engine/web/static/desk-margin.js` (252L) — 持仓正股买卖双边保证金比例列（window.DeskMargin）。
- `restart/engine/src/ibkr_engine/web/static/desk-nav.js` (733L) [`dispatchEvent, scrollTo, _bookForce`] — 侧栏导航、顶部导航按钮、快捷键与选股外围事件绑定（window.DeskNav）。
- `restart/engine/src/ibkr_engine/web/static/desk-options.js` (744L) [`addEventListener, _sTab, DeskOptions`]
- `restart/engine/src/ibkr_engine/web/static/desk-picks-data.js` (796L) [`DeskPicksData`] — 选股列表列定义、派生指标计算与表头排序工具（window.DeskPicksData）。
- `restart/engine/src/ibkr_engine/web/static/desk-range-pricer.js` (534L) [`DeskRangePricer`] — 日内高低点期权选优策略卡片、参数输入条与受保护预览联动。
- `restart/engine/src/ibkr_engine/web/static/desk-screener-data.js` (204L) [`_sTab, DeskScreenerData`] — 选股全市场雷达、指标拉取、自选同步与个股简洁看盘切换（window.DeskScreenerData，从 desk.js 拆出）。
- `restart/engine/src/ibkr_engine/web/static/desk-stock-view.js` (571L) [`_sTab, DeskStockView`] — 个股详情壳层编排与跨页共享右侧迷你详情（window.DeskStockView）。
- `restart/engine/src/ibkr_engine/web/static/desk-table-modal.js` (413L) [`DeskTableModal`] — 统一超级表格引擎：列配置弹窗与 CSV 导出模块（window.DeskTableModal，从 desk-table.js 拆出）。
- `restart/engine/src/ibkr_engine/web/static/desk-table.js` (1153L) [`DeskTable`] — 统一超级表格引擎：持仓（positions）、选股（picks）、挂单（orders）共用。
- `restart/engine/src/ibkr_engine/web/static/desk-tech.js` (384L) [`DeskTech`] — 状态自适应技术分析与涨跌评估前端渲染器（window.DeskTech）。
- `restart/engine/src/ibkr_engine/web/static/desk-ui-plan.js` (403L) — DeskUI 扩展（ADR-0019）：两行页头、左右开关、位置条、价位图、名值卡片、列宽贴合。全局规则，别的列表也用这里的。
- `restart/engine/src/ibkr_engine/web/static/desk-ui.js` (688L) [`DeskUI`] — 合天公共 UI 组件库（window.DeskUI，ADR-0019）：统一高密度紧凑顶栏（≤2行）、零常驻帮助、data-tip 悬停提示。
- `restart/engine/src/ibkr_engine/web/static/desk-workbench.js` (898L) [`DeskWorkbench`] — 持仓与选股统一工作台配置（列表 + 多图宫格 + 右侧共享详情）及跨页共享字段目录（window.DeskWorkbench）。
- `restart/engine/src/ibkr_engine/web/static/desk.js` (1285L) [`DeskPanel`] — 新面板：左侧图标栏、选股列表、详情栏、命令面板、AI 入口。
- `restart/engine/src/ibkr_engine/web/static/feature-settings.js` (63L) [`FeatureSettings`] — 功能开关（ADR-0039）：「设置 → 功能」的列表，和首次配置向导里的「要用哪些功能」共用。
- `restart/engine/src/ibkr_engine/web/static/feedback.js` (35L) [`Feedback`] — 顶栏右上角的「反馈」：把写好的内容带到 GitHub 的新建 Issue 页，由本人登录后提交。
- `restart/engine/src/ibkr_engine/web/static/fill-notices.js` (1042L) — 右上角消息。铃铛和列表面板是消息中心；新消息另起固定在视口右上角的一条条提示。
- `restart/engine/src/ibkr_engine/web/static/ledger-detail.js` (295L) [`LedgerDetail`] — 报告独立详情页（已实现/未实现）与成交明细弹窗（window.LedgerDetail，ADR-0024 v11）。
- `restart/engine/src/ibkr_engine/web/static/ledger-matching.js` (596L) [`LedgerMatching`] — 报告页挂单级人工匹配工作台弹窗（window.LedgerMatching，ADR-0033）：双入口唤起、自动按差额填量、解绑恢复 FIFO。
- `restart/engine/src/ibkr_engine/web/static/ledger-schemas.js` (257L) [`LedgerSchemas`] — 报告与记账统一 DeskTable 列定义与跨页渲染辅助（window.LedgerSchemas）。
- `restart/engine/src/ibkr_engine/web/static/ledger-time.js` (434L) [`LedgerTimeView`] — 报告页「最佳时间 & 盈亏分析」子模块（window.LedgerTimeView，ADR-0019）。100% 经由 window.Desk…
- `restart/engine/src/ibkr_engine/web/static/ledger.js` (1114L) [`LedgerPage, LedgerBoard`] — 多归属分账报告工作台（#returns，ADR-0024 v11）：已实现 / 未实现 / 个股 / 成交明细 / 时段，统一 DeskTab…
- `restart/engine/src/ibkr_engine/web/static/list-table.js` (2679L) [`ListTable`] — 统一列表：排序（含绝对值）、各页分开的排序状态、搜索、盈亏筛选、导出 CSV、分组、合计行、千分位、数量 / 成本金额 / 市值 / 未实现盈…
- `restart/engine/src/ibkr_engine/web/static/news-alerts.js` (257L) [`DeskNewsAlerts`] — 合天实时股市新闻预警前端控制器（window.DeskNewsAlerts，ADR-0020）：
- `restart/engine/src/ibkr_engine/web/static/news.js` (837L) [`NewsPage`] — 新闻页（ADR-0020）。100% 复用 window.DeskUI 紧凑两行顶栏，支持付费/免费源状态、S/A/B 分级筛选与统一自然女声…
- `restart/engine/src/ibkr_engine/web/static/order-follow-up.js` (27L) [`OrderFollowUp`] — 提交后说不清发没发出去时，确认框跟着核对结果变（window.OrderFollowUp）
- `restart/engine/src/ibkr_engine/web/static/order-hub.js` (561L) [`OrderHub`] — 合天全站统一交易调度总线与右侧滑出式下单抽屉（window.OrderHub）。
- `restart/engine/src/ibkr_engine/web/static/order-modal-views.js` (633L) [`OrderModalViews`] — 订单核对弹窗视图拼装与非预览类确认弹窗（window.OrderModalViews，从 order-ticket-v7.js 与 order…
- `restart/engine/src/ibkr_engine/web/static/order-modal.js` (759L) [`OrderModal`] — 合天全站统一订单核对与风控确认弹窗（window.OrderModal）。
- `restart/engine/src/ibkr_engine/web/static/order-ticket-form.js` (215L) [`IbkrTicketForm`] — 交易票据表单模板拼装、实时金额/止盈止损 DOM 刷新与语音解析（window.IbkrTicketForm，从 order-ticket.j…
- `restart/engine/src/ibkr_engine/web/static/order-ticket-opt.js` (639L) [`IbkrOptionTicket`]
- `restart/engine/src/ibkr_engine/web/static/order-ticket-v7.js` (497L) [`IbkrTicketV7`] — v7 股票交易票据精简视图、分离式有效期/盘外、内嵌挂单与高醒目弹窗辅助模块（window.IbkrTicketV7）。
- `restart/engine/src/ibkr_engine/web/static/order-ticket.js` (955L) [`_orderTicket, IbkrOrderTicket`] — 详情栏与滑出式全局下单抽屉统一交易票据（去草稿化：强制 preview → OrderModal 核对提交）。
- `restart/engine/src/ibkr_engine/web/static/owner-change.js` (149L) [`OwnerChange`] — 归属修改统一流程（报告页与记账页共用）：先预览影响，动到别处时确认，保存后可撤销。
- `restart/engine/src/ibkr_engine/web/static/owner-settings.js` (427L) [`OwnerSettings`] — 设置页 -> 归属管理与对账配置面板（#owner-settings-box，ADR-0024 v11）。
- `restart/engine/src/ibkr_engine/web/static/page-lifecycle.js` (378L) — 页面数据生命周期（C-13）。切页、关掉详情栏 / 多图 / 个股主页时释放这一页的数据。
- `restart/engine/src/ibkr_engine/web/static/panel-live.js` (509L) — 面板数据订阅：WebSocket 长连接主通道（/api/ws/panel） + SSE/快照兜底。
- `restart/engine/src/ibkr_engine/web/static/panel-render.js` (1116L) — 把快照画到 8 页面板。订阅层在 panel-live.js，分页在 dashboard.js。
- `restart/engine/src/ibkr_engine/web/static/prompts-admin.js` (359L) [`PromptsAdmin`] — 系统状态页：全局提示词热覆写与 IBKR 拒单自定义翻译管理面板（#prompts-admin-box）。
- `restart/engine/src/ibkr_engine/web/static/settings-page.js` (95L) [`SettingsPage`] — 设置页：左边六类，右边是这一类的框。框都在 #page-status 里，用 data-set 标明归哪一类；
- `restart/engine/src/ibkr_engine/web/static/setup-assist.js` (185L) [`SetupAssist`] — 向导里的旺财：说一句或打一句，它把框填上。它只填，保存要本人点或说「下一步」「确认」。
- `restart/engine/src/ibkr_engine/web/static/setup-wizard.js` (583L) [`SetupWizard`] — 首次配置向导（ADR-0038）。新安装第一次打开面板时出现；以后从「设置 → 账户 → 首次配置向导」重新打开。
- `restart/engine/src/ibkr_engine/web/static/status-audit.js` (716L)
- `restart/engine/src/ibkr_engine/web/static/stock-detail-chart.js` (999L) [`StockDetailChart`] — 个股详情与工作台共用 SVG K 线/分时图表引擎（从 stock-detail.js 拆离）。纯渲染，不发请求。
- `restart/engine/src/ibkr_engine/web/static/stock-detail.js` (1318L) [`StockDetail`] — 个股详情页（#52 / #81）。#stock/代码[?s=options]。只读：没有下单、改单、撤单。
- `restart/engine/src/ibkr_engine/web/static/theme.js` (228L) [`SiteTheme`] — 全站日间 / 夜间及多配色方案。挂在 <html data-theme="light|dark" data-palette="..."> 上，…
- `restart/engine/src/ibkr_engine/web/static/trades-history.js` (51L) [`TradesHistory`] — 兼容层（#trades -> #returns?tab=fills，ADR-0024 v11）：旧链接/函数统一转发至报告页「成交明细」。
- `restart/engine/src/ibkr_engine/web/static/transfer.js` (83L) [`HetianTransfer`] — 导出、导入：把合天整个搬到另一台电脑，密钥也带上。文件用密码加密。
- `restart/engine/src/ibkr_engine/web/static/voice-ptt.js` (727L) [`VoicePTT`] — 全局裸空格 / 麦克风 Push-to-Talk 语音输入条（默认云端流式转写快车道 + 离线回退 18081，严守人工确认报单边界，ADR-…
- `restart/engine/src/ibkr_engine/web/static/voice-stream-stt.js` (391L) [`DeskAIVoiceStream`] — 合天 AI 流式专有词转写客户端（window.DeskAIVoiceStream，ADR-0030）。
- `restart/engine/src/ibkr_engine/web/static/voice-strip.js` (141L) [`VoiceStrip`] — 按住空格说话的小条（window.VoiceStrip）：声波、听到的字、回答都在底下这一条里，读完自己收。大对话框开着时不用它。只显示，不碰…
- `restart/engine/src/ibkr_engine/web/static/watchlist.js` (809L) — 导航「关注」页。和选股「峰哥关注」（#watch）不是同一份名单。

## 5. HTTP / WebSocket 路由归属速查

- `restart/engine/src/ibkr_engine/web/app.py` (`6` 条)：`/`, `/api/snapshot`, `/api/stream`, `/healthz`, `/picks`, `/stock/{symbol}`
- `restart/engine/src/ibkr_engine/web/routes_ai.py` (`11` 条)：`/api/ai`
- `restart/engine/src/ibkr_engine/web/routes_assistant.py` (`4` 条)：`/assistant/v1`
- `restart/engine/src/ibkr_engine/web/routes_auto_trade.py` (`11` 条)：`/api/auto-trade`, `/auto-trade`, `/grid-forecast`
- `restart/engine/src/ibkr_engine/web/routes_backup.py` (`5` 条)：`/api/backups`
- `restart/engine/src/ibkr_engine/web/routes_bookkeeping.py` (`13` 条)：`/api/bookkeeping`, `/api/reports`
- `restart/engine/src/ibkr_engine/web/routes_desk.py` (`27` 条)：`/api/desk-tables`, `/api/list-columns`, `/api/picks`, `/api/positions`, `/api/row-numbers`, `/api/stock`, `/api/watchlist`
- `restart/engine/src/ibkr_engine/web/routes_diagnostics.py` (`19` 条)：`/actions/pause`, `/actions/resume`, `/api/diagnostics`, `/api/fill-notices`, `/api/market-lines`, `/api/news`, `/api/system`, `/api/version`
- `restart/engine/src/ibkr_engine/web/routes_ledger.py` (`23` 条)：`/api/ledger`, `/api/nav-history`, `/api/reports`, `/reports`, `/reports/{day_et}`
- `restart/engine/src/ibkr_engine/web/routes_options.py` (`4` 条)：`/api/options`
- `restart/engine/src/ibkr_engine/web/routes_orders.py` (`33` 条)：`/api/order-desk`, `/api/order-ticket`, `/api/orders`, `/api/voice-order`
- `restart/engine/src/ibkr_engine/web/routes_prompts.py` (`5` 条)：`/api/prompts`
- `restart/engine/src/ibkr_engine/web/routes_setup.py` (`10` 条)：`/api/setup`
- `restart/engine/src/ibkr_engine/web/routes_traders.py` (`9` 条)：`/api/reports`
- `restart/engine/src/ibkr_engine/web/routes_transfer.py` (`2` 条)：`/api/transfer`
- `restart/engine/src/ibkr_engine/web/routes_wake.py` (`4` 条)：`/api/ai`
- `restart/engine/src/ibkr_engine/web/ws_panel.py` (`1` 条)：`/api/ws`

## 6. SQLite 表定义与引用归属（`db.py`）

- `ai_messages` (`db.py:288`) → `ai_store.py`
- `ai_sessions` (`db.py:279`) → `ai_store.py`
- `ai_tool_audit` (`db.py:300`) → `ai_store.py`
- `alarm_notices` (`db.py:135`) → `store_notices_events.py`
- `bookkeeping_entries` (`db.py:324`) → `bookkeeping.py`, `owner_change.py`, `store_flex_vouchers.py`, `store_ledger_reports.py`, `store_owner_ledger.py`, `store_owner_migration.py`
- `bookkeeping_people` (`db.py:312`) → `bookkeeping.py`, `owner_change.py`, `store_ledger_reports.py`, `store_manual_matches.py`, `store_owner_ledger.py`, `store_owner_migration.py`
- `daily_cash_flow` (`db.py:161`) → `store_ledger_reports.py`
- `daily_nav` (`db.py:152`) → `store_ledger_reports.py`
- `daily_reports` (`db.py:167`) → `store_ledger_reports.py`
- `draft_transitions` (`db.py:52`) → `order_history_store.py`, `state_machine.py`, `reconcile.py`
- `drafts` (`db.py:21`) → `order_archive_query.py`, `order_history_store.py`, `state_machine.py`, `store_executions.py`, `bracket.py`, `handover.py`
- `engine_meta` (`db.py:84`) → `account_ledger.py`, `bookkeeping.py`, `owner_defaults.py`, `state_machine.py`, `store_ledger_reports.py`, `store_owner_ledger.py`
- `exec_trader_assignments` (`db.py:252`) → `bookkeeping.py`, `owner_change.py`, `store_ledger_reports.py`, `store_owner_ledger.py`, `store_owner_migration.py`
- `fill_notices` (`db.py:116`) → `store_notices_events.py`
- `flex_borrow_fees` (`db.py:267`) → `bookkeeping.py`, `borrow_ledger.py`, `store_flex_vouchers.py`, `store_ledger_reports.py`
- `flex_dividends` (`db.py:417`) → `bookkeeping.py`, `store_flex_vouchers.py`, `store_ledger_reports.py`
- `flex_interest_vouchers` (`db.py:439`) → `bookkeeping.py`, `interest_ledger.py`, `store_flex_vouchers.py`, `store_ledger_reports.py`
- `flex_splits` (`db.py:753`) → `stock_splits.py`
- `grid_window_forecasts` (`db.py:346`) → `auto_trade.py`
- `ledger_owner_assignments` (`db.py:379`) → `bookkeeping.py`, `borrow_ledger.py`, `interest_ledger.py`, `owner_change.py`, `store_flex_vouchers.py`, `store_ledger_reports.py`
- `manual_lot_pairings` (`db.py:217`) → `store_ledger_reports.py`
- `manual_match_groups` (`db.py:228`) → `bookkeeping.py`, `owner_change.py`, `store_executions.py`, `store_ledger_reports.py`, `store_manual_matches.py`
- `manual_match_legs` (`db.py:241`) → `store_ledger_reports.py`, `store_manual_matches.py`
- `observed_executions` (`db.py:89`) → `order_history_store.py`, `position_lots.py`, `stock_splits.py`, `store_executions.py`, `store_ledger_reports.py`, `store_owner_ledger.py`
- `op_report_fills` (`db.py:210`) → `store_ledger_reports.py`
- `op_reports` (`db.py:203`) → `store_ledger_reports.py`
- `order_change_log` (`db.py:186`) → `ai_tools_core.py`, `order_archive_query.py`, `order_history_store.py`, `row_numbers.py`
- `outbound_events` (`db.py:62`) → `store_notices_events.py`
- `owner_change_log` (`db.py:397`) → `owner_change.py`
- `owner_default_history` (`db.py:388`) → `bookkeeping.py`, `store_ledger_reports.py`, `store_owner_ledger.py`, `store_owner_migration.py`
- `owner_migration_log` (`db.py:405`) → `store_owner_migration.py`
- `panel_audit` (`db.py:75`) → `store_notices_events.py`, `reconcile.py`
- `replay_nonces` (`db.py:70`) → `store_notices_events.py`
- `row_numbers` (`db.py:371`) → `row_numbers.py`
- `submit_log` (`db.py:173`) → `order_archive_query.py`, `order_history_store.py`, `bracket.py`, `submit.py`
- `trader_settlements` (`db.py:258`) → `bookkeeping.py`, `store_ledger_reports.py`, `store_owner_migration.py`

## 7. 已登记 ADR 索引（`docs/adr/`）

- `docs/adr/0001-local-engine-and-ib-gateway-runtime.md` [Accepted] — ADR-0001：本地常驻引擎 `restart/engine` 与本机 IB Gateway 运行架构
- `docs/adr/0002-physical-order-isolation-and-four-gate-safety.md` [Accepted] — ADR-0002：唯一报单入口物理隔离与 `prepare_order_preview` 四道安全门
- `docs/adr/0003-ai-copilot-multi-engine-and-auto-routing.md` [Superseded by ADR-0004] — ADR-0003：AI 操控副驾多引擎集成、17 项受控工具与 `Auto` 确定性路由基线
- `docs/adr/0004-ai-copilot-gemini4-multimodal-dock.md` [Accepted] — ADR-0004：AI 副驾全线 Gemini 4 原生多模态与底部悬浮命令胶囊架构
- `docs/adr/0005-ai-tier0-fastpath-and-readonly-tools.md` [Accepted] — ADR-0005：AI 副驾二期 Tier-0 确定性快车道与只读工具扩展（17→20）
- `docs/adr/0006-gemini-live-audioworklet-pipeline.md` [Accepted] — ADR-0006：Gemini Live AudioWorklet 全双工音频管线、WS 二进制协议与 `detail-200` 退避治理
- `docs/adr/0007-ai-engine-order-action-preview.md` [Accepted] — ADR-0007：AI 引擎既有挂单改撤预览（方案 A · 仅限引擎自建单）
- `docs/adr/0008-range-pricer-v2-and-underlying-triggered-bracket.md` [Accepted] — ADR-0008：Range Pricer v2（日内短周期选权与双向正股触发期权括号联单）
- `docs/adr/0009-local-stt-and-fixed-intent-voice-order.md` [Accepted] — ADR-0009：24GB 本机回环语音转写与固定指令本地分级下单架构
- `docs/adr/0010-us-equity-23x5-and-api-contract-watchdog.md` [Accepted] — ADR-0010：美股 23×5 全时段统一架构、`SMART` 单轨收敛与 API 契约异常跟踪自愈
- `docs/adr/0011-ib-gateway-anti-deadlock-and-l7-freeze-guard.md` [Accepted] — ADR-0011：IB Gateway 防死锁四层加固、多标签页订阅隔离与 L7 假死熔断机制
- `docs/adr/0012-panel-readonly-websocket-and-ondemand-options.md` [Accepted] — ADR-0012：面板只读 WebSocket 长连接总控、期权零轮询按需快拍与 IB Gateway 10.53 加固
- `docs/adr/0013-option-catalog-viewport-diff-stream-and-pacer-ledger.md` [Accepted] — ADR-0013：期权链两阶段真值目录、视口差分流与双层限流线数账本
- `docs/adr/0014-full-market-largecap-highvol-scanner-and-unbiased-pool-reset.md` [Accepted] — ADR-0014：模块 1.3.2 全市场百亿高波双轨扫描与主池无偏重构架构
- `docs/adr/0015-single-symbol-flatten-bind-cancel-and-ticket-v7.md` [Accepted] — ADR-0015：单标的独立平仓 `clientId=0` 受控绑定代撤与交易票据 v7 统一架构
- `docs/adr/0016-client0-manual-bind-amend-and-execution-algos.md` [Accepted] — ADR-0016：TWS 手动单（`clientId=0`）受控绑定改价与 IBKR 原生执行算法（PMA / Adaptive）统一架构
- `docs/adr/0017-order-amend-qty-sync-and-local-voice-daemons.md` [Accepted] — ADR-0017：单笔委托原地改数量安全边界、0ms 挂单状态同步与本机语音常驻守护架构
- `docs/adr/0018-auto-upgrade-drain-gate-and-rollback-guard.md` [Accepted] — ADR-0018：合天双时机自动快进升级、原子排空闸门与冷启动回滚架构
- `docs/adr/0019-desk-ui-kit-trades-time-analytics-and-bookkeeping.md` [Accepted] — ADR-0019：公共 UI 组件库 `DeskUI`、极简挂单交易历史、美东最佳时间分析与独立多人记账架构
- `docs/adr/0020-realtime-news-ladder-and-unified-neural-tts.md` [Accepted] — ADR-0020：实时股市突发新闻付费/免费自动降级阶梯与全局统一自然神经语音架构
- `docs/adr/0021-news-fulltext-chunked-tts-and-gemini-sentiment-attribution.md` [Accepted] — ADR-0021：实时新闻摘要与全文分层、双阶段实效播报、分段无截断朗读与 Gemini 多空归因架构
- `docs/adr/0022-unified-order-preview-and-local-ai-toolset.md` [Accepted] — ADR-0022：下单预检与确认页面单源合一、全栈本机受控工具（26 项）与防幻觉动态裁剪路由架构
- `docs/adr/0023-ai-local-voice-wake-word.md` [Accepted] — ADR-0023：AI 入口本机常驻自定义语音唤醒（「小金小金」）架构
- `docs/adr/0024-reports-history-bookkeeping-3to2-consolidation.md` [Accepted] — ADR-0024：「报告 / 历史 / 记账」三合二收敛与统一归属核算架构（v11）
- `docs/adr/0025-declarative-ui-control-registry-and-drift-gates.md` [Accepted] — ADR-0025：全站非下单界面操作统一声明式注册总线（`ui_control`）、三层防漂移门禁与「一源四用」手册/领航演进架构
- `docs/adr/0026-voice-sidecar-and-submit-fail-closed-hardening.md` [Accepted] — ADR-0026：本机语音侧车全端点 Fail-Closed 鉴权、报单/改撤全链路未知结果收敛与退役路由分批下线
- `docs/adr/0027-voice-wake-oneshot-bubble-and-nonblocking-caption.md` [Accepted] — ADR-0027：旺财气泡态「一事一毕」零吞字唤醒、非阻塞实时字幕与静默上云架构
- `docs/adr/0028-ibkr-linked-order-qty-amend.md` [Accepted] — ADR-0028：解除括号与 OCA 关联单改量锁定，按 IBKR 原生单腿规则执行原地改数量
- `docs/adr/0029-cloud-native-direct-audio-voice-and-sidecar-retirement.md` [Accepted] — ADR-0029：旺财云端原生音频直通（Gemini 4 Hydrogen Audio-to-Tool）与本地 4.5GB 侧车退役架构
- `docs/adr/0030-streaming-voice-order-fastlane-and-single-round-escalation.md` [Accepted] — ADR-0030：股票语音下单流式极速快车道（Gemini 3.5 Transcribe Live + Tier-0）与单轮连接池架构
- `docs/adr/0031-registry-driven-two-tier-intent-router.md` [Accepted] — ADR-0031：注册表驱动两级极速意图路由（Tier-0.5 + Tier-1 灰区极轻路由）
- `docs/adr/0032-us-equity-24x7-weekend-trading-and-ibapi-1054.md` [Accepted] — ADR-0032：美股 24/7 周末全天候交易协议、`ibapi 1054.01` 升级与时段状态机重构
- `docs/adr/0033-reports-manual-lot-matching-and-residual-fifo.md` [Accepted] — ADR-0033：报告页挂单级人工匹配、预扣除剩余 FIFO 与多归属盈亏守恒核算架构
- `docs/adr/0034-24x7-early-readonly-historical-bars.md` [Accepted] — ADR-0034：24/7 只读历史 K 线 `exchange="EARLY"` 双轨补盲与时间桶续画架构
- `docs/adr/0035-us-equity-24x7-early-session-day-only-tif.md` [Accepted] — ADR-0035：美股 24/7 周末时段（`includeEarly`）实盘契约收敛为仅限 `DAY` 与前端双向互斥联动
- `docs/adr/0036-whole-order-unity-and-open-driven-close-attribution.md` [Accepted] — ADR-0036：原始挂单整单归属统一、开仓驱动平仓分项核算与期初缺口防膨胀加固
- `docs/adr/0037-personal-dir-and-neutral-defaults.md` [Accepted] — ADR-0037：个人目录与程序中性默认值分离
- `docs/adr/0038-first-run-setup-wizard.md` [Accepted] — ADR-0038：网页首次配置向导，账户自动识别，实盘与模拟盘分账本
- `docs/adr/0039-optional-features-on-demand.md` [Accepted] — ADR-0039：可选功能按需开关
- `docs/adr/0040-mac-package-install-upgrade-backup.md` [Accepted] — ADR-0040：Mac 安装包，自带升级、备份和退回
- `docs/adr/0041-auto-trade-paper-execution.md` [Accepted] — ADR-0041：自动交易在盈透模拟账户里自己下单
- `docs/adr/0042-auto-trade-live-execution.md` [Accepted] — ADR-0042：自动交易在实盘账户里自己下单
- `docs/adr/0043-auto-trade-starts-by-itself.md` [Accepted] — ADR-0043：自动交易提交后到时间自己开始
- `docs/adr/0044-orders-sent-by-separate-process.md` [Accepted] — ADR-0044：手动单由单独的下单程序发，合天只看不发
- `docs/adr/0045-auto-trade-24x7-ats-and-advisory-margin.md` [Accepted] — ADR-0045：自动交易放开正股 24/7 时段，保证金改为开框试算与仅提醒不拦
- `docs/adr/0046-gemini-live-interactions-preconnect.md` [Accepted] — ADR-0046：Gemini Live 升级 Live Interactions API（`gemini-live-1`）与单活跃页签预连架构

<!-- AUTO-GENERATED:END -->
