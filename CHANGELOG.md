# 合天（ibkr-engine）更新日志

本文件遵循 [Keep a Changelog 1.1.0](https://keepachangelog.com/zh-CN/1.1.0/) 与 [Semantic Versioning 2.0.0](https://semver.org/lang/zh-CN/) 规范。

- 版本唯一真相源为仓库根目录 `VERSION`，同步约束 `restart/engine/pyproject.toml` 与 `restart/engine/src/ibkr_engine/__init__.py`。
- 可通过 `python3 scripts/release.py check` 校验版本一致性，通过 `bump` / `tag` 子命令执行规范发版与打标。

## [Unreleased]

### Added
- 自动交易的网格改成固定四格：图上五条线就是挂单的位置，下面两格先买后卖，上面两格先卖后买，到过止损价就全平、不再开格。「网格」和「防单边」都这样，事后模拟和模拟盘下单用同一套。
- 自动交易会模拟了：计划截止几分钟后，取这段时间的真实行情按所选策略走一遍，监控页写出每笔成交、盈亏，和你的高低点差了多少。不下单。要先装模拟程序（`restart/autotrade`，运行 `uv sync --locked`），没装时页面写「还不能模拟」。
- 报告页顶部加「收益率」：整个账户在所选日期里的收益率，转入转出不算在内；按归属、代码或时段筛选时不显示。
- 合天升级后，还开着的旧页面顶部会提示刷新，不再因为页面是旧版而报「前端未注册界面动作」。
- 个股右栏加「自动交易」一格（个股、选股、持仓、挂单页都有）：看这只股票的计划，点一行进监控页，返回时回到原来的页；「+ 新建」和自动交易页是同一个弹框，代码已填好
- 语音和 AI 助手能填自动交易：在个股页说「自动交易」就切到这只；说出股票、最高、最低和起止时间就填好弹框，由你点「保存」。缺哪样就问哪样，不会自己存
- `scripts/sync_facts.py`：说明文档里的版本号、页签、菜单、订单类型和默认值直接取自代码。升版本时自动更新，
  对不上时测试报错；新加了功能或菜单没写进手册也会报错。
- 「自动交易」页（原「高低点预测」，左侧主菜单进）：列表看全部计划，每条有固定编号（AT1、AT2……），可筛选、搜索；弹框新建和修改，填标的、最高、最低、开始、截止、股数，选区间、网格或防单边，马上看到挂单价位图和大约的赚亏；点一行进监控页，看倒计时、现价和离两头的距离。容差和止损在「设置」里调，只影响之后新建的。现在只有模拟这一种，而且模拟程序还没接上，不下单，也没有成交和盈亏；实盘没开放
  任何美股和 MNQ 都能建；开始前可改可删，开始即锁定。原来的整天预测并进这一套。
- 所有列表第一列都有固定编号（持仓 PS、挂单 OD、成交 EX、已平仓 CL、按日 DY、个股 SY、记账 JE、关注 WL、筛选器 SC、新闻 NW、日报 RP）：
  排序、筛选不变，改了不换号，删了不补号；列表、详情、导出是同一个号，AI 助手查成交、记账流水和日报时也是。以前的记录按时间从最早一条补号，和旧报告里的序号对不上
- 列名之间一直有分隔线，靠近时变粗变色，左右 16 像素都能抓住拖宽，双击贴合内容；历史归档、成交明细、新闻也能调列宽
- `docs/tutorial`：带旁白和字幕的教程视频，一条命令重录，画面带版本号。

### Changed
- 自动交易新建框：默认真下单那一档（实盘或模拟盘），不再默认「模拟」；标的默认上次提交的那只；开始默认「现在」，提交就开始；开始、截止都能下拉选整点半点，也能手改到分钟；最高不高于最低时马上提示；标的打完直接填别的也会显示价格，没行情时写「--」；价位图每条线都标出价格和数量。截止固定写「截止」，跨天标「+1」，旁边写一共多久；下面加布林带（5 分钟、1 小时、日线）供填价格时参考。
- 全站的数字和英文换成 Inter，负号不再特别长，数字上下对齐；字体装在合天里，不联网也能显示。中文字体不变。
- 持仓页「组合概览」加「持仓市值」：全部持仓加起来值多少；占比长条换成饼图；距强平和缓冲上下成对；页头已有总数，去掉重复的「持仓数」
- 组合概览：净值下面加近 30 天走势线（出入金那天画竖线），「缓冲」加余量条；窗口窄时不再把表格挤下去；持仓市值跟着价格更新
- 「超额流动性」改名「距强平」：离被盈透强制平仓还差多少钱
- 持仓页「平铺」「按标的」改名「逐笔」「合并」
- 列表页头统一成两行：第一行页名、总条数和按钮，第二行筛选、搜索和列设置
- 「自动交易」图上的两条止损线改名「卖空止损」「买多止损」

### Fixed
- 港币等非美元的出入金按盈透给的汇率换成美元再记，不再把港币金额直接当美元。
- 语音说「切到简洁看盘」「切到完整看盘」「退出简洁」真的会切换，以前报成功却没动
- 语音说「自动交易，最高多少，最低多少」不再被当成算期权
- 持仓页头的总数不再算进隐藏的未解禁股票
- 「自动交易」新建框：输完代码按 Tab，候选列表会收起
- 持仓、选股的多图切换按钮：进了多图后，图标和提示变成「列表」
- 表格调列宽：拖哪列就只变哪列，不再被撑满整行的规则摊回去；「关注/排序」和「操作」列也能换位置、调宽；「自动交易」列表的列设置会存到服务端
- 图表取不到新数据、还在用旧 K 线时，图上标明「旧数据 · 停在哪一刻」，原因看悬停提示；旧 K 线不再算短线技术评分，AI 助手读的也一样
- 面板「说明」页、操作手册、功能规格和引擎 README 改成和现在的界面、下单规则一致：左栏与顶栏、报告六个页签、个股七个页签、下单确认后直接发出、语音默认发到云端识别等


## [1.34.0] - 2026-12-27

### Added
- Mac 安装包：双击就装好，自带 Python 和依赖，不要管理员密码、git 或开发工具；开机登录后自动运行，打开就是首次配置向导；端口被占、断网、中途中断都有提示，重跑能接着装（ADR-0040）
- 安装版在页面上升级：先自动备份，新版本试运行正常才换上，不行自动退回旧版本和旧数据；从 git 运行的老安装不变
- 安装版的「备份与恢复」：每天自动备份、保留 14 份，可手动备份、恢复、存到别处换电脑用；备份里没有密钥
- 许可证：GPL-3.0（`LICENSE`），和用到的 `ibapi` 10.54 一致
- 使用说明 `docs/hetian-install.html`：安装、首次配置、升级、备份、换电脑、卸载、常见问题
- 新闻、选股、分账、AI 助手、语音、网格可以在「设置 → 功能」单独开关，立即生效；关掉后入口收起、后台不跑、接口拒绝，数据保留；老安装全部保持打开，新安装默认只开新闻和选股，首次配置向导多一步可跳过的功能选择（ADR-0039）
- 网页首次配置向导：新装第一次打开时引导配置 Gateway（可测试连接）、Read-Only API、时区、人员、Flex 与 AI 密钥，每步可跳过，之后从「设置」重新打开；老安装不弹（ADR-0038）
- 顶栏右上角「反馈」按钮：写好建议或问题后带到 GitHub 的新建 Issue 页，由本人提交；会附上版本和浏览器信息，内容里有像账户号的会拦下
- 首次配置向导可以填更多新闻源的密钥（Finnhub、Alpaca、Polygon、Benzinga，存好就用）和消息推送地址（重启后生效）；都可选，只存进钥匙串
- 新安装自动识别 Gateway 登录的是实盘还是模拟盘，顶栏醒目显示；两种账户各记各的账本，换账户登录会自动重启一次换账本；认不出时不能下单、也不记账
- 新安装默认能下单，不设下单开关：Gateway 勾着 Read-Only API 就发不出订单，每一笔仍要本人确认；老安装的下单开关不变
- 顶栏本地时间跟随所选时区，老安装仍显示香港
- 赠股：设置里填「代码 股数」后，券商赠送的股票及其分红再投资碎股不计入持仓盈亏与成交；自己买卖的同一股票照算，卖出赠股的净收款在记账页记「其他收入」
- 个人目录 `<数据目录>/user/`：个人设置、规则、名单与程序分离，升级不碰，随快照备份；老安装首次启动自动接管旧 `config/`（ADR-0037）
- 成交过了 3 个交易日仍不在 Flex 对账单里时标「待核」并提醒；Flex 令牌失效时在消息列表提醒
- 改归属动到别的行、持仓或会拆行时先列出影响范围与各人合计变化，确认后才保存；保存后 15 秒内可一键撤销，改前归属入库
- 导出的 HTML 报告新增「每一笔买卖」：逐笔列出开仓和平仓的配对与盈亏，点开看是哪几张单子、各用了多少股
- 每一笔已实现买卖有固定编号，面板「已实现明细」、详情页和导出报告同一笔同号，换日期或股票筛选不变
- 报告页新增「导出 HTML」：按当前日期、归属、代码把持仓、走势、按日、个股做成一个离线文件，数字与同筛选的 CSV 一致

### Changed
- 按日统计（页面和导出 HTML）：表头改成「成交单数」「平仓笔数」；当天没有平仓的，盈亏写「未平仓」而不是 0.00
- 程序默认改中性：没认出账户前按模拟盘处理、面板 `token` 模式、Gateway 时区跟随本机、空名单空规则；新建账本只有「我」一人且不分段，已有账本的人员、起始日与归属不变
- 界面与 AI 提示里的个人称呼改为中性词（「待确认」「重点关注」「手动改过」等）
- 报告「已实现」改为按平仓挂单逐单成行（同一挂单多笔成交合一，不同挂单不再按日合并），笔数 / 胜率 / 总盈利 / 总亏损随之按平仓挂单统计，总净盈亏不变

### Fixed
- 空单「买均价 / 卖均价」标反（含详情、CSV 与记账备注）；已实现佣金统一为开仓 + 平仓合计，与净盈亏口径一致
- 同一秒多笔成交按「平仓 → 反手 → 开仓」归类，不再误报期初缺口，也不再让此后仓位与盈亏错位
- 成交以 Flex 对账单为最终口径：确认后不再被 Gateway 重发覆盖；数量 / 价格不一致时以 Flex 为准并留审计记录
- 手动单经 Flex 确认后误标「补齐」，改为「已对账」
- 报告页代码框连续输入时不再丢焦点，第二个字母不会跑进全局搜索；中文输入法拼写途中不重画
- 详情页改归属后不再跳回列表；平仓单不再给出改了也不影响盈亏的归属下拉
- 与其他行共用开仓单的已实现行也能直接改归属（整张开仓单一起改）

## [1.33.2] - 2026-12-26

### Changed
- 报告工作台新增「按日」统计视图、累计/单日盈亏图、顶栏总量指标与 daily.csv 导出

## [1.33.1] - 2026-12-26

### Changed
- ADR-0036：整单归属统一、开仓驱动平仓分项核算、历史冲突显式待确认与期初缺口防膨胀加固

## [1.33.0] - 2026-12-21

### Added & Changed
- **Gemini Live 外放回声门控与防自打断加固**：新增 `createEchoGuard`（提示音自拾取遮罩 `360ms`、外放动态阈值与连续 3 帧近场人声打断判定、`280ms` 播后残响尾窗、服务端 `interrupted` 放行窗口及防静音超时误刷新），并将切回旺财待命冷却由 `200ms` 拉长至 `450ms`
- **核心大文件零行为变更棘轮瘦身与活文档对齐**：抽离 `engine_ticket_facade.py` 与 `web/middleware.py` 并压实 `desk-books.js` / `ai-chat.js` / `desk.js`，大幅拉开行数门禁余量；同步对齐 `docs/现行架构.md`、`docs/合天功能规格_WBS.md`、`TODO.md` 及 `docs/FLOW_MAP.md`
- **订单归属证明 `orderRef` 定锚与重启订单号水位动态对齐（PR `#135`）**：归属证明优先按 `orderRef` 定锚、同号多候选严格同腿 `(oid, perm_id)` 消歧与终态拒绝，并按候选号区间动态对齐重启订单号水位防再撞号
- **美股 24/7 `EARLY` 时段实盘契约收敛（`ADR-0035`，PR `#134`）**：实盘契约收敛为 `EARLY` 仅限 `DAY`，补齐前端 5 大联动并将 `#399` 提示归类为非阻断通知
- **AI 默认 7x24 时段对齐与核对弹窗跨轮原子改价改量（PR `#133`）**：默认 7x24 时段对齐，支持核对弹窗打开期间跨轮原子改价改量（`replace_ai_run` / `replace_preview_id`）与安全关闭联动
- **网关握手双向协议漂移告警与旧网关 24/7 预检防呆（PR `#132`）**：握手第 0 秒双向协议漂移告警、旧网关 24/7 预检防呆与拒单关闭按钮修复
- **唤醒词默认直连 Gemini Live 实时语音对话（v4，PR `#131`）**：将「旺财旺财」离线唤醒默认跳转目标切换至全双工 Gemini Live（支持 v4 配置迁移、隐私 Fail-Closed、跨 `ready` 预缓冲保真、设置弹层切换回单次流式转写快车道与 403 CSRF 自动重试）
- **24/7 只读历史 K 线 `EARLY` 双轨补盲（`ADR-0034`，PR `#130`）**：接入 IBKR `EARLY` 只读历史 K 线轨与时间桶续画，补齐美股周末与夜盘历史走势
- **跨时段现价元数据与图表十字线修复（PR `#129`）**：统一跨时段现价元数据与脱离徽标，修复十字线价格标签遮挡纵轴刻度
- **Proactive Audio 定向静默与能力单一真源（PR `#128`）**：启用 Gemini Live Proactive Audio 定向静默，完成 57 项能力单一真源自动注册与旺财气泡/胶囊闭环
- **旺财停顿断句与口语看股极速路由优化（PR `#127`）**：放宽旺财停顿断句、防尾音早退、精简 STT 词表并打通口语看股极速路由

## [1.32.1] - 2026-12-20

### Changed
- 修复语音流式转写完结协议超时报错、逐字母/前缀/裸股票代号打开个股及非缓存真股 IBKR 合约核验闭环，根治 WebRTC AGC 底噪 12s 假聆听失聪、点击报错气泡误退宠物模式与 KWS epoch 失步

## [1.32.0] - 2026-12-20

### Changed
- ADR-0033：报告页双入口挂单级人工匹配、预扣除剩余 FIFO 与多归属盈亏守恒核算

## [1.31.1] - 2026-12-19

### Security & Hardening
- **公开仓库隐私清理与外部「炒股小助」彻底退役**：删除远端 `origin/claude/reports` 分支并启用 GitHub Ruleset 阻断重建，停用 `spcx open monitor` 工作流；移除 `main` 残留的 4 份 2026-09-11 真实持仓样例/评审文件并脱敏 `order_rules.yaml` / `f5-judge-panel.js` / `tests/实测清单.md`，在 `test_no_secrets.py` 固化公开仓库防回流门禁；`config/engine.yaml` 默认关闭外部助手入口（`assistant.enabled: false`，`/assistant/v1/*` 返回 `403`）。
- **SQLite WAL 在线热备、隔离恢复演练与自动升级前 Fail-Closed 快照**：新增 `ibkr_engine.backup` 与 `scripts/backup_data.py`（`sqlite3.Connection.backup()` 截止时间受控热备、密钥硬排除、SHA-256 校验、防符号链接 `O_NOFOLLOW` 锁、`.restore_in_progress` 断电恢复保护与每日异步低峰备份）；`AutoUpdater.apply_upgrade` 合并前强制打 `pre-upgrade-*` 快照（Fail-Closed），冷启动回退后保留隔离记录与快照路径并补充隔离子进程冷启动回退兼容测试。
- **文档版本防漂移与独立依赖锁文件**：将根 `README.md` 版本号纳入 `scripts/release.py check/bump` 自动防漂移校验；新增 `restart/engine/requirements.lock` 与 `requirements-dev.lock` 并在干净虚拟环境验证可重复安装（不改动 `pyproject.toml` 依赖列表，兼容 `ADR-0018` 免 `pip` 自动升级）。

## [1.31.0] - 2026-12-19

### Changed
- ADR-0032：升级内置 TWS API 至 1054.01（MAX_CLIENT_VER=228，原生支持 Order.includeEarly Protobuf 146/147 及 <228 自动降级），对齐美股 23×5 与 IBKR 24/7 周末交易时段状态机、K 线防污染分桶与票据双勾选交互

## [1.30.0] - 2026-12-17

### Added & Changed
- **股票语音下单流式极速快车道与单轮连接池（ADR-0030，PR `#119`）**：接入 Gemini 3.5 Transcribe Live 流式专有词转写与 Tier-0 确定性股票下单快车道，并落地单轮连接池复用，在保持本地 KWS-only 零回涨的前提下显著压低语音下单端到端延迟。
- **旺财云端原生音频直通与 4.5GB 本地语音侧车退役（ADR-0029，PR `#117`）**：切换至 Gemini 4 Hydrogen 云端原生音频直通工具调用，正式退役本地 4.5GB 语音转写侧车，仅保留 3.3MB 轻量本地唤醒。
- **解锁括号与 OCA 关联单原地改数量及交易台体验升级（ADR-0028，PR `#116`）**：解除括号单与 OCA 关联单改量锁定，按 IBKR 原生单腿规则执行原地改数量并全链路保真 `oca_type`，同步落地 4 项交易台交互优化。
- **旺财气泡态「一事一毕」零吞字唤醒与三层智能语音闭环（ADR-0027，PR `#111`、`#114`、`#115`）**：实现气泡态一事一毕零吞字唤醒、非阻塞实时字幕与静默上云、三层唤醒断线自愈与菜单精简，以及左侧导航点击 AI 直接唤出旺财悬浮小宠物进入待命。
- **校准 `order_rules.yaml` 预置模板**：移除已失效标的的旧卖出模板防裸卖空误触，仅保留默认禁用模板（`enabled: false`）待网关恢复核准持仓与目标价后人工填参启用。

### Fixed & Security
- **跨面板挂单与快照即时一致性统一（PR `#118`）**：统一各交易面板间的挂单状态与快照即时同步，消除跨页签挂单状态滞后。
- **农场告警去重消警与草稿巡检静默修复**：`RequestMonitor.has_alarm` 拦截 `check_farm_alarms` 每 2 秒重复累加错误计数；未订阅港股时闲置 `hfarm` 不再误触发或阻塞美股 `2108`/`2104` 消警；`contractDetailsEnd` 与 `securityDefinitionOptionParameterEnd` 自动退役 `farm-down-2157`；`_issue_drafts` 在无生效规则时静默空跑（仍保留 `mark_pending_quotes_stale`）、有生效规则时改为状态边沿单次记录，消除每 2 秒日志刷屏。
- **Gemini 请求头传钥脱敏、Tool Schema 清洗与秘密扫描加固（PR `#112`、`#113`，汲取外部 PR `#31` 局部安全建议，致谢 `@wanshanjump`）**：`gemini_live.py` 与 `gemini_stream.py` 统一改用 `x-goog-api-key` 请求头传参并在报错日志显式抹除 `api_key` 明文；清洗 Gemini v1beta 非字符串工具枚举 Schema；`test_no_secrets.py` 优先使用 `git ls-files` 加速并在命中疑似账户号或私人家目录时脱敏输出。

### Removed & Changed
- **Batch 2 历史 MPA 模板与旧表单路由物理下线**：从 `web/routes_orders.py` 移除剩余 6 条历史路由（`GET /order-ticket` 与 `POST /actions/{veto,snooze,draft-fields,confirm,mark-placed}/{draft_id}`），物理清理孤儿前端文件 `order_ticket.html`、`draft-card.js`、`order-page.js` 及死 SSR 卡片/表格拼接代码，将 `#orders-global-cancel`（一键全撤）点击事件无损收口至 `order-hub.js`，并在 `test_structural_unification.py` 固化 Batch 2 `404` 退场与孤儿文件防回流门禁。

## [1.29.0] - 2026-12-14

### Added & Changed
- **全仓模块化防膨胀拆分与单向棘轮门禁（PR `#95`–`#99`）**：拆分 `ibapi_session`、`runtime`、`state_machine`、`ai-wake` 等核心大文件并接入 `IbapiBroker`/`Engine`/`EngineStore` Mixin 防重名动态反射门禁、单向行数棘轮及 `engine.db` 账本高频复合索引。

### Fixed & Security
- **`paper` 模式代码级硬禁用 Flex 隔离（闭环 `7.1.1`，PR `#103`）**：模拟盘跳过 Keychain `flex-token` 注入与解析，硬拦截自动/手动 Flex 同步、本地 `last.xml` 回填与非空 Query ID 写入，消除实盘对账串扰。
- **全站面板写路由无条件 CSRF 强校验收口（闭环 `7.2.1`，PR `#104`）**：`guard_panel_write` 与 `csrf_headers_error` 默认 `strict_csrf=True` 且改用 UTF-8 bytes 比较防非 ASCII Header `500`，补齐 `/api/options/range-pricer` 与 `/logout` 守卫及前端请求头，落地运行时全写路由 + AST 路由级绑定防漂移双门禁。

### Changed
- ADR-0026：18081/18082 语音侧车全端点 Fail-Closed 鉴权与 requirements-local-stt.txt、报单/改撤全链路 Fail-Closed 与未知结果自动对账（reconcile.py）、7 临界棘轮文件减负、记账/收益弹窗 Esc 栈及首批 20 条退役路由物理下线

## [1.28.0] - 2026-12-13

### Added & Changed
- **ADR-0025 全站非下单界面操作统一声明式注册总线（二期全量闭环，PR #93）**：补齐持仓页（`desk-books.js`）独立排序接入、跨页组件显式 `ready` 就绪信号，完成挂单筛选/报表深层/记账弹窗预填/状态设置卡片 4 大长尾域注册（全站 83 项控件中 42 项接入 / 41 项豁免，存量未分类控件 `78 -> 0` 清零），并落地 `scripts/audit_ai_ui_coverage.py --e2e` 定期沙盒巡检。

### Fixed
- **API 健康度状态码纳管与冷启动自愈**：`api_health.py` 与 `ibapi_session.py` 纳管 IB `165`（HMDS 连接成功通知静默放行，其余状态归类为 `connectivity/hint`）与 `10326`（禁改已有挂单 OCA 分组属性归类为 `exchange_rule_reject/warn`），冷启动自动清洗迁移历史 `unknown_new_code` 记录并退役 `api-unknown:165/10326` 告警，消除 `api_health: degraded` 误报。

## [1.27.0] - 2026-12-13

### Added
- **ADR-0025 全站非下单界面操作统一声明式注册总线（一期）**：新建后端单一真源 `ai_ui_catalog.py`（16 项高内聚幂等纯视图动作，预留三期图文/视频/领航元数据，统一打通 SSE / Codex / 本地 18080 按页裁剪 / Gemini 4 Live / Tier-0 / 18082 全 6 条通道与 `IBKR_AI_UI_CONTROL_ENABLED` 总开关）。
- **前端双轨物理隔离与 5 大高频域覆盖**：拆离纯视图总线 `ai-ui-registry.js`、独立交易桥接 `ai-order-bridge.js`（含真实交易编辑前置守卫、`action_instance_id` 幂等去重与跨标的代际中止）及 5 大域注册处理器 `ai-ui-handlers.js`（覆盖全局 5 套主题/布局/刷新、列表排序/列管理/多图网格/筛选/导出、个股 7 页签与 K 线主副图指标、期权链单双边过滤、报告/记账/新闻筛选与播报），`ai-chat.js` 瘦身至 1863 行。
- **提交期 4 项防漂移 CI 硬门禁**：新增 `scripts/audit_ai_ui_coverage.py`、`scripts/ai_ui_unclassified_baseline.json` 与 `test_ai_ui_control_registry.py`，覆盖前后端 Node 1:1 双向对齐、资金黑名单与禁模拟点击、元数据完备性及存量未分类控件 ID 快照防扩张。

## [1.26.0] - 2026-12-13

### Changed
- 旺财待命 ↔ Gemini 4 Live 全自动语音闭环：默认 Live 通话循环、end_live_session 语义挂断工具与防误触短口令双保险、跨 ready 零空档首句缓冲与双段提示音、告别播完排空 + 200ms 防回声冷却、90s 静音自动回退待命。

## [1.25.1] - 2026-12-13

- **AI 副驾全状态严格单行变形胶囊**：将底部唤醒监听、连续追问、自动避让、按住说话及 Gemini Live 实时通话全部收敛至 `#ai-composer-shell` 单行 44px 容器内原地切换，消除三层叠罗汉遮挡表格、悬浮态多行粘贴撑高及带附件进入通话多行并存问题，清除 `Worklet`、`直连 26 项受控工具`、`sherpa-onnx` 及端口号/本地路径等工程术语。
- **紧凑单行模型选择器与禁播报内部英文工具名**：移除模型按钮 `Auto` 中英叠词与下拉菜单双行工程副标题/端口号，离线「本地对话」按就绪态自动隐藏；后端统一 System Prompt 与前端流式字幕同步封禁并实时转译 `option_chain_lookup`、`option_range_strategy`、`manual_order` 等内部下划线标识符为自然中文业务词。

## [1.25.0] - 2026-12-13

- **顶栏 5 套护眼高对比度配色下拉菜单**：整合夜间深色、暖纸护眼（默认日间）、柔雾灰蓝、豆沙浅绿、纯净浅白至统一顶栏菜单并持久化记忆，全部日间方案达标 WCAG 2.1 AA/AAA，深色模式原样锁定，同步修复成交浮窗暗色文字与报告页菜单选中态对比度。
- **全时段走势图四时段彩色分区与标签**：修复折线/面积图与紧凑图下时段底色及标签缺失问题，为夜盘（暮靛紫）、盘前（晨琥珀）、盘中（聚光主底）、盘后（暮青蓝）提供四色分区及避让 OHLC 栏的顶部时段标签。

## [1.24.0] - 2026-12-13

### Added & Changed
- **报告与记账全页 `DeskTable` 全局统一与归属实时双向联动**：报告（`已实现` / `未实现` / `个股` / `成交明细`）与记账（`明细账`）5 张表格统一接入 `window.DeskTable` 与 `DESK_TABLE_PAGES` 后端持久化（支持表头排序、拖拽调序调宽及 `列设置` 弹窗）；「归属」字段合一后支持行内下拉、勾选批量及拆单/关联挂单逐笔归属修改（区分 `exec` / `close_leg` / `pos`），`position_overrides` 严格限定未配对未平切片，改动后在报告、详情页与记账明细账之间实时同步；成员管理仅保留在设置页（`#status`）。
- **新增「个股」盈亏排行图、汇总表与精确下钻**：报告新增 `个股` 页签与 `/api/reports/symbols.csv` 导出；顶部双向横向柱状图呈现盈利/亏损排行并支持「含未实现总盈亏 / 仅已实现」口径切换、悬停明细及点击柱条 `=<SYM>` 精确代码下钻；统一表格宽度与全站视觉规范。

## [1.23.2] - 2026-12-13

### Fixed
- **停盘常规收盘口径统一与跨日基准修复**：周末/节假日/日切/早收盘停盘期间，选股与持仓主列统一展示最近已完成交易日常规收盘价与当日涨跌，盘后价归入盘后列且严格对齐当日收盘基准（消除跨日错算与自减 `0.00%`）。
- **个股详情、右栏与持仓停盘显示补齐**：停盘状态统一标为「已休市」，校准陈旧盘前 `ext_last` 防倒退，右栏停盘免挂实时逐笔订阅并补齐买卖比彩条与持仓当日盈亏灰显。
- **夜盘/停盘切换选股页防跳动与防假闪烁**：跨页切回选股页保留热缓存，切去持仓/订单页保留 60 秒选股订阅宽限期，屏蔽静态收盘源切换与停盘态假红绿闪烁。

## [1.23.1] - 2026-12-13

### Fixed
- **大幅提升「旺财旺财」语音唤醒灵敏度与口语召回率**：`local_stt_server.py` 升级 18081 KWS 为受控 14 路径口语音变图（覆盖声调平化/变调、前后鼻音、平翘舌及 WebRTC 降噪起首弱半元音削弱）并调优三档灵敏度基线，实测多口音/弱起音召回率由 58.1% 升至 81.4%+ 且近音交易语料 0 误唤醒；同步校准词尾切点至 `+0.16s` 消除双元音尾音外泄。
- **修复词尾余音吞「我在」应答与聆听窗二次呼唤死锁**：`ai-wake.js` 引入 `hasPostWakeCommandSpeech` 区分短余音与真实连说（兼容延迟到达 `wake` 与跨到达时刻衰减余音）；聆听窗内二次喊唤醒词（含同音词）立即应答并重开聆听且严格透传追问只读限制（补槽态继续走静默重问）；缩短冷却盲区至 `650ms`、提升唤醒提示音清晰度并补齐离线 TTS 预热守门。
- **加固前后端唤醒前缀剥离安全守门**：`voice_wake.py` 与 `ai-wake.js` 同步支持同音叠词与半词残余剥离，并对半词前缀强制独立成句或分隔符守门，避免误剥「旺财科技的股价是多少」等正常查询。

## [1.23.0] - 2026-12-13

### Added & Fixed
- **语音/AI 副驾缺参连续追问补槽（`voice_slot_probing.py` + `voice_local_intent.py`）**：下单、平仓、期权、改撤与区间测算缺少股数/张数、限价/现价、标的、方向或期权三要素时，不再抛生硬红字报错中断，改为自然中文口语追问并按 `probe_id` 多轮增量补槽（带 actor 隔离、单调 TTL、单轮原话溯源、并发版本锁与原子消费、条件单 `conditions` 完整透传、追问中途查价与市价软提示），补齐后仍仅弹出受 1 秒驻留锁保护的 `OrderModal`/`ActionPreview` 核对窗。
- **旺财浮窗连续追问、静默自动重问 1 次与云端多轮续聊（`ai-wake.js` + `ai-chat.js` + `ai-wake.css`）**：小金气泡新增品牌态 `.is-probe` 常驻追问提示与本机离线语音发问，免唤醒连续聆听补槽（支持文字框输入联动补齐），首次静默未答自动轻声重问 1 次、连续 2 次无应答或说「算了/退下」自动清空回待命；本轮实际升云回答后支持追问窗多轮续聊（含单字答复），普通本地只读查询完结后的空闲追问窗仍严格维持 ADR-0023 只读门禁。

## [1.22.0] - 2026-12-12

### Changed
- ADR-0024 报告/历史/记账三合二重构（#returns 四视图与独立详情钻取、#trades 重定向兼容、#bookkeeping 可折叠总账/明细账同源联动、多归属管理与历史默认锁、Flex 分红/计息凭证对账及 17 项三方评审加固）

## [1.21.1] - 2026-12-12

### Fixed
- **修复「旺财旺财」跨进程唤醒词脑裂死锁**：`voice_wake.py` 建连 `18081` 时 URL 显式携带 `?keyword=...&sensitivity=...`，握手期间追踪浏览器最新目标词/灵敏度/epoch 并隔离未对齐前 PCM，首帧 `ready` 与目标不一致时自动下发 `config` 对齐后再发布 `ready`。
- **加固前端唤醒自愈与弹窗状态展示**：`ai-wake.js` 收到不匹配 `ready` 时保持启动中直至匹配 `config_ok` 到达；修复 `saveConfig` 403 CSRF 重试后误判失败的 Bug；配置弹窗右上角胶囊精确区分未开启/启动中/待激活/待命中/聆听中/转写中/处理中/已暂停，点击「保存」时在关闭态自动拉起收音。
- **沉淀双服务同步重启防复发规则**：在 `.agents/rules/branch-hygiene-and-evolution.md` 明确涉及 `local_stt*` 或语音唤醒协议变更时同步重启 `com.fengge.ibkr-local-stt`（`18081`）。

## [1.21.0] - 2026-12-12

### Added & Fixed
- **整合「旺财旺财」唤醒升级、Live 双向切换/拜拜挂断、全量本地查价与全界面语音操控**：默认唤醒词升级为「旺财旺财」，保留招财金元宝图标；支持语音打开/拜拜挂断 Gemini Live 并自动切回旺财待命；全量股票查价零上云且本地查价语音强制仅用本机离线语音（`localService === true`）；补齐 Gemini HTTP 400 自动洗库重试与并发历史版本推进守门。
- **修复跨浏览器/多标签唤醒抢占与错误条卡死**：区分自动启动（`preempt=0` 不打断已有收音页）与用户主动开启（`preempt=1` 驱逐旧后台连接发 `4409` 并静默退回休眠金元宝）；修复 `#ai-wake-bar` 在 `state === "off"` 下缺少 `.is-error` 红点与点击「结束/关闭」失灵卡死问题。
- **修复悬浮 AI 胶囊输入框挤压边框**：移除 `desk.css` 历史遗留独立 `#ai-q` 描边规则，将悬浮胶囊默认宽度由 `440px` 放宽至 `580px` 并补充 4 字「输入指令」占位提示。

## [1.20.2] - 2026-12-12

### Changed
- 小金默认打开待命（含麦克风权限预检与无手势解锁）并重设计为招财金元宝图标；美股停盘全站价格文字自动灰显；个股左栏主价放大 24px 且右栏大价还原 32px；核心指标「⚙ 字段」支持拖拽与 ↑↓ 自定义排序并持久化。

## [1.20.1] - 2026-12-12

### 修复与新增
- **修复语音唤醒标点前缀与智能路由联动报错**：前后端唤醒词前缀剥离兼容 ASR 字间标点/空格（如 `小金，小金，打开 Space X。`），补齐 `SpaceX -> SPCX` 别名映射；唤醒首轮分发自动联动底部引擎选择（选「智能路由 Auto / Gemini 4」时由后端按需升云，选「本地」时严格锁死本机，消除假离线报错），并固化唤醒网络异常绝不静默升云与升云沿用冻结上下文的安全防线。
- **新增右下角「小金」悬浮小宠物模式**：开启「小金小金」或关闭面板时自动缩为右下角 `52×52` 灵动青金悬浮小宠物（支持自由拖拽位置记忆、点击展开/一键缩回与成对 Esc 收起）；小宠物态下本地跳页与简短查询免弹大聊天窗，直接以侧边迷你气泡呈现结果。

## [1.20.0] - 2026-12-12

### Changed
- 新增 #ai-dock 本地常驻可定制语音唤醒（sherpa-onnx 3.3M，默认「小金小金」，支持一句连说智能快路径、8 秒只读追问窗与 Gemini 4 Live 切换，ADR-0023）

## [1.19.0] - 2026-12-12

### 新增
- **ADR-0022 全栈受控本地 AI 工具扩展（21 → 26）**：新增 `ai_local_tools.py`，补齐挂单级交易历史与美东最佳时间分析（`trades_and_time_analytics`）、多人记账与双人分账只读查询（`bookkeeping_and_subbook`）、多人记账/交易归属受控确认卡写操作（`manage_bookkeeping`）、纯本机内存下单预算与可买/可平估算（`order_budget_estimate`，零 `submit.py` / What-If 接触）及系统健康与行情线配额体检（`system_health_and_pacing`）。
- **本机优先防幻觉路由与 1:1 语音/文字指令库**：`ai_router.py` 开放 25 项日常工具至 `Auto` 本地路由（`engine_control` 排除在外）并按 5 域裁剪单轮 `<= 9` 工具 Schema；`ai_tier0.py` 扩展至 10 类 0ms 零幻觉直答；`ai_prompt_catalog.py` 与 `ai-prompts.js` 新增「🎙 本机可说」筛选（窄屏固定不裁剪）及 CI 1:1 覆盖守门。

### 统一与安全加固
- **下单预检与确认弹窗彻底合一**：新增 `order_ticket_unifier.py` 统一手动票据、语音解析（`/api/voice-order/parse`）与 AI 下单预览（`build_ai_order_preview` / `manage_draft`）的单源预检、受限来源五类无保护单/`flatten` 封禁、单次期权合约解析与实时 BBO 锁定；前端 `OrderHub` + `OrderModal` 在不覆盖忙碌弹窗的前提下镜像同步底层票据。
- **本地写操作零静默落盘与并发防阻塞**：本地模式所有写操作强制走一次性冻结确认卡（含自选清空冻结标的、成交提醒单事务冻结键、外币非法汇率拦截与 USD 汇率对齐、`/api/ai/confirm-proposal` 异步 `to_thread` 防阻塞）与审计留痕；`18082` 语音槽位新增数量/价格单位防对调与未识别标的不回退校验。

## [1.18.8] - 2026-12-12

### Changed
- 全站 7 类弹窗极简高标准重构（统一右上角 × 关闭、一体化票据卡、清理 8 类常规废话提醒）、顶栏新增美股 5 态实时时段胶囊（盘中/盘前/盘后/夜盘/停盘）并精简顶栏无用刷新/免密退出按钮、放大图表页与右栏右上角股票代码/简称/现价。

## [1.18.7] - 2026-12-12

### Added
- **AI 副驾悬浮窗自由拖动与八向自由缩放**（`ai-drag.js` / `ai-drag.css`）：
  - 支持展开态按住标题栏非按钮区或收起态按住 6 点抓手 `#ai-drag-grip` 自由拖动位置，支持八向（`n/s/e/w/nw/ne/sw/se`）自由拉伸宽高（收起态支持左右调宽），并自动钳位在视口内；
  - 将用户位置与尺寸记忆至 `localStorage["desk.aiPos"]` / `desk.aiSize`，支持视口变化自动重钳位、顶部空间不足时模型菜单向下自适应展开、双击缩放边角仅还原大小及双击标题栏/抓手一键复位右下角默认位置。

## [1.18.6] - 2026-12-12

### Fixed
- 修复 `desk-ui.css` 中 `#desk-detail-body > *` / `#s-detail-body > *` 的 ID 选择器权重（`(1,2,0)`）覆盖 `[data-lb-slot="tech"]` 等插槽规则（`(0,3,0)`）导致 `order: 20` 误生效的问题，改用 `:where(#desk-detail-body, #s-detail-body) > *` 降权至 `(0,2,0)`，确保右栏行情页签严格按「技术面涨跌评估 → 支撑阻力 · σ 波动带 → 核心指标 → 期权 Greeks」排序展示；同步补强 CSS 特异性回归单测。

## [1.18.5] - 2026-12-12

### Changed
- 盘中分钟/分时周期启用 `RSI(6)` 主导（70%）+ `RSI(14)` 趋势压舱共振（30%）双轨并行模型，右侧检视栏与个股「今日」页共振条同屏双显 `RSI(6)/14`（分钟）与 `RSI(14)/6`（日/周/月 K）。
- 重排全站右侧检视栏「行情」页签视觉顺序：顶栏下方优先展示「技术面涨跌评估」与「支撑阻力 · σ 波动带」，「核心指标」紧随其后下移（交易模式布局不受影响）。
- 全站默认图表周期由「分时（`intraday`）」切换为「1 分（`1min`）」（升级偏好契约 `ver=4`，旧默认刷新自动平滑迁移至 `1 分` 并完整保留后续手动切换，非分时周期下「指标」菜单置灰 `±1σ波动带` 并提示仅分时可用）。

### Fixed
- 修复分钟/分时周期冲高回落、连跌破 `MA5` 或高位收阴回吐时因滞后 `MA20` 与 `RSI` 绝对值未跌破中性线导致继续误判「多头趋势 / 收口上破」及虚高评分的缺陷（含同日 5 柱前瞻峰值截断、防抖滞回与空头降权单调保护；严格保持日/周/月 K 原有口径不变），并统一 `build_stock_push` 与 `build_stock_detail` 的 RTH 新鲜实时价准入契约。
- 打通持仓 `#positions` 与选股 `#picks` 右侧检视栏（`#desk-detail-body`）的 WebSocket `detail` 实时订阅并修复离场切回时的去重键重订漏洞，解决持仓/选股多图检视模式下活跃标的（如 `SNDK`）技术面数值不随实时成交刷新的问题。

## [1.18.4] - 2026-12-12

### Changed
- 修复盘中缺实时流及 1100/2103 农场降级时选股误显无日期收盘、错移昨收涨跌幅与 1102 孤儿流漏重订问题

## [1.18.3] - 2026-12-12

### Fixed
- 修复 WebSocket `stock` 实时帧（`ws_panel.py`）漏传 `technical` 字段及 `stock_push_fingerprint` 未追踪技术指标变化，导致盘中活跃标的（包括日 K 不足 20 根的次新股如 `ANT`）在 `1 分` 等分钟线上右侧 RSI/布林/防守位停留在初始值不随实时成交刷新的缺陷；同步放开 `build_stock_push` 在仅有分钟 K 线时即可推送分钟级技术评估。
- 修复选股 `#picks` 与持仓 `#positions`「多图」宫格模式下右侧检视栏（`#desk-detail-body`）技术评估卡锁死在日 K 的问题，多图模式自动跟随顶部周期切换，纯列表模式保持日 K 基准。
- 修复后台资料补全请求（`loadStockEnrich` / `loadStockAnalysis`）硬编码 `chart=day` / `rth=1` 导致劫持 WebSocket 活跃分钟视图或缓存键错配的问题，后端 `/api/stock/{symbol}` 同步补齐 `is_ws_detail_watching` 保护。
- 修复切换到在途拉取的分钟周期时右侧技术评估误回退显示 `日K` 的问题，改为 0ms 立即展示目标周期胶囊与加载状态，并在个股「今日」页多周期共振横条补充该分钟周期的 `RSI(14)`、`%B` 与防守位。

## [1.18.2] - 2026-12-12

### Changed
- 校准严格 T-1 美东交易日支撑阻力/昨高昨低对称 7 行梯队，并将右侧检视栏抽离为 DeskInspector 全局独立单一真源（统一默认行情、粘性页签跟随与跨页开合宽度同步）

## [1.18.1] - 2026-12-12

### Changed
- 个股详情右侧检视栏技术面评估卡跟随当前图表周期实时切换（覆盖 `分时`、`五日`、`1/2/3/5/10/15/30/60 分`、日/周/月 K），并保留 `日K` 基准分与共振锚点；列表页检视栏维持 `日K` 统一基准。
- 后端扩展 `1/2/3 分` 与 `分时` 纯 `RTH` 过滤与尾部截断实时技术评估，并在初始 HTTP 个股详情页合成当根 `RTH` 实时分钟柱，避免切周期后瞬时滞后或被并发 `day` 请求覆盖。

## [1.18.0] - 2026-12-12

### Changed
- 新增状态自适应技术分析与涨跌评估引擎（布林带/RSI/均线/MACD/多周期纯RTH共振），打通个股今日页、右侧380px检视栏、持仓/选股共享技术列与AI副驾只读工具

## [1.17.0] - 2026-12-12

### Changed
- 实时新闻摘要与完整全文分层、双阶段实效播报、无截断分段朗读与 Gemini 多空归因理由（ADR-0021）

## [1.16.5] - 2026-12-12

### Changed
- 统一交易票据与默认下单预设（order_presets.py / order-ticket.js / status-audit.js）：买卖默认选择改为 GTC（撤前有效）、正股盘外有效（outside_rth=True）与价格管理算法（use_price_mgmt_algo=True）。

## [1.16.4] - 2026-12-12

### Changed
- 持仓与选股页面配置化统一（DeskWorkbench / DESK_WORKBENCH_PROFILES），打通跨页共享字段目录并补齐持仓多图宫格（1/2/4/6/9 布局、正股期权同标的去重、分组翻页、拖拽换位与右侧共享详情联动）；修复窄屏多图工具栏折行。

## [1.16.3] - 2026-12-12

### Fixed
- 修复已提交活动挂单与括号单止盈/止损子腿改价被历史建单快照偏离（`guard.price_deviation`）永久锁死的缺陷；AI 改单预览改为仅在 60 秒确认窗口内校验相对预览时刻基准价的偏离，并兼容 IBKR 改写括号子腿 `oca_group` 为父单 `perm_id`。
- 修复 K 线挂单线与 `#orders` / 底表入口点击改单漏传关联单锁量元数据（`can_amend_qty` / `oca_group` / `parent_id` / `leg_role`）的问题，在 `OrderHub.amendOrder` 统一自动富化活动挂单属性，并在改单弹窗内常驻展示令牌阶段报错。
- 修复改单弹窗警告横幅左右内边距被选择器优先级覆盖导致的贴边裁切，并将弹窗头部子腿角色枚举映射为中文（`止盈`/`止损`/`主单`/`子单`）。

## [1.16.2] - 2026-12-11

### Changed
- 右栏 380px 最小锁宽与步进器样式隔离、括号单/OCA 主子层级与折叠、右栏当日成交收纳与移除底栏抽屉、支撑阻力行情流局部补丁防闪烁、1 分钟 5 日长桥折线对齐、消息展开窗收纳弹窗/播报开关及顶栏双色醒目美东/香港实时时间；修复 _news_on_connected 假时钟透传。

## [1.16.1] - 2026-12-11

### Fixed
- 接入 IB 原生成交时间戳（`tickString` 45/88）驱动单调配对与美东时段归属，对称丢弃迟到与越界未来时间戳及挂起旧价，并拦截 `_on_tape` / `_on_tape_hist` 异常未来时间戳污染当日成交流。
- 修复冻结/延时切实时（`md=1`）及详情流重开时的盘口、昨收快照与持仓非组合估值残留。
- 修正 `display_quote` 次日盘中与盘前涨跌分母优先采用已核验 `completed_rth_close`，单根日 K 兜底不自比报 `0.00%`，在线态严禁无提示回退多日过期日 K 缓存。
- 修复 `build_stock_push`、`desk-chart.js`、`desk-detail.js` 与 `desk-table.js` 跨时段/跨日篡改分时 K 线、周日夜盘日期错配及 `price_source="none"` / `stale_cache` 伪实时蓝线残留。

## [1.16.0] - 2026-12-11

### Changed
- 选股分组数量角标、持仓右栏默认行情单流直排（支撑阻力·σ波动带 + 期权 Greeks/Theta + 锁高逐笔 + 全日累计成交统计 + 两行重要资讯 + 简况）、挂单改名与两行紧凑顶栏及改单追溯时间线、个股图表右侧金额轴去百分比与悬停防闪烁。

## [1.15.3] - 2026-12-10

### Fixed
- 修复期权链只读 WS 推送（`option_chain_cached_quotes`）未续期 `_opt_pool_touched` 导致打开满 60 秒被 `_gc_option_chain_pool` 清池退订变成全表 `--` 的缺陷，并在 `build_option_chain_push` 增加缺失腿/跨档位移非阻塞自愈，同时提升单到期日合约目录超时至 `2.2s`。
- 消除前端 SPA 同标的重绘误释放期权池（`desk-stock-view.js`）及切页时 WS `syncView` 与异步 `sendBeacon` 竞态误杀问题，并补齐 `patchTableBody` 快路径对顶栏行情状态胶囊与快照时间的实时刷新。

### Changed
- 参考 IBKR 重构 T 型期权链（`desk-options.js` / `order-ticket.css` / `desk.css`）为 15 列 `table-layout: fixed` 对称固定网格：买价/卖价紧贴中央行权价脊柱、Call/Put 四象限实值（ITM）底色、正股现价 `2px` 蓝色水平分界线、行权价统一小数位对齐、单行内联参考价（`收/理`）及 `10档 / 16档` 一键切换，彻底消除列宽与行高跳动。

## [1.15.2] - 2026-12-10

### Fixed
- 持仓页（`#positions`）进场默认展开右侧个股详情面板（`#books-side`）并自动选中首条持仓（含异步快照到达后的补展），同时记住用户点击收起按钮或按 `Esc` 后的手动收起状态，订单页保持默认收起。
- 右侧详情头部买卖价条（`.dh-bbo`）锁定固定列宽（`minmax(7.5ch, auto)` / `minmax(9ch, auto)`）与不换行约束，并为 `.dp-l` 增加弹性占位，消除挂单量位数波动引起的左右跳动与挤压折行。
- 修复选股页（`#picks`）在切换个股详情后因 `destroyOtherTickets` 销毁旧下单实例而残留 `is-ticket-mode` 导致的右侧交易区黑屏问题，并在重进选股页切回「关注」分组时自动对齐首行选中态。

## [1.15.1] - 2026-12-10

### Added
- 为 `restart/engine/config/stock_dossiers.json` 中 20 只高权重核心标的（8 只既有实盘持仓/自选深度刷新 + 12 只实盘高频成交与主池 Top 10 全新建档：`MU`、`NOK`、`INTC`、`TSM`、`SKHY`、`NBIS`、`AMD`、`BE`、`DELL`、`AVGO`、`IONQ`、`GEV`）补齐定性多空客观事实（`≥3v3`）、胜负观察指标与 `2026-12` 至 `2027-05` 前瞻事件日历（含 `SNDK` `FY2027 Q1`、`NVDA` `FY2027 Q3`、`SPCX` `2026 Q3`、`IBKR` `2026 Q3/Q2` 最新 SEC XBRL 财务值及 `MU 2026-12-17` 已确认财报排雷）。
- 在 `restart/engine/tests/test_sec_edgar_dossier.py` 新增 20 只核心高权重档案完整性、全池 47 只 `period_end` 降序、`SNDK` 原始拆股前 EPS 防重复除权、`NOK`/`SKHY` 币种与 XBRL 提示承载及 `MU` 固定基准日 `urgent` 窗口回归门禁。

### Fixed
- 将金融企业专用总净营收标签 `RevenuesNetOfInterestExpense` 提至 `sec_edgar_dossier.py` `REVENUE_TAGS` 首位，防止 `IBKR` 刷新时被窄口径非利息收入冲刷。
- `sec_edgar_dossier.py` 新增 `_merge_curated_periods` 按 `(period_end, is_annual)` 逐期无损合并，修复 `merge_dossier(..., refresh_periods=True)` 整表替换导致人工拆股批注与招股书历史基准年丢失的问题。

## [1.15.0] - 2026-12-10

### Added
- 将 `stock_picks.json` 全部 46 只主池/观察池标的（连同原有 `IBKR` 共 47 只）批量扩面合入 `restart/engine/config/stock_dossiers.json`，保持既有 8 只人工校准档案字节级无损。
- `sec_edgar_dossier.py` 新增 `Accept-Encoding: gzip` 解压、请求级内层全局限速锁（`<= 5 req/s` 覆盖并发与重试）、HTTP `404` 免重试 `SecNotFoundError`、境外发行人 `20-F`/`40-F`/`F-1` 与独立 `ifrs-full` 科目表（按公司整体锁定单一会计准则，如 `TSM` `20-F · IFRS` 美元期与 `NBIS` `20-F/A`）、原生非美元币种（如 `NOK` `EUR`）严禁汇率折算护栏，以及 `resolve_ticker_meta` `.`/`-` 互转查表。
- `scripts/build_sec_dossiers.py` 新增 `--from-picks`、`--workers` 并发拉取、主线程确定性顺序写盘及缺失 CIK/拉取失败中止写盘门禁。

### Fixed
- 修复 `sec_edgar_dossier.py` 中年报比较期行沿用当年 `fy` 导致两年财报撞标 `FY2025 全年` 的缺陷，补齐 `6M`/`9M` 中期报告回退与年化逻辑，并加固 `merge_dossier` 在 `--refresh-periods` 下保护同表单同申报日人工批注与多期列表。
- 修复 `desk-analysis.js` 在 `sec_edgar_draft` 定量档案下「档案」页签留白问题（新增紧凑 `SEC 申报与定量底座` 卡片组），并将多期财务表头 `GAAP 净利润` 收敛为兼容双准则的 `净利润`。

## [1.14.0] - 2026-12-10

### Fixed
- 修复多人记账（`routes_bookkeeping.py`）、系统自升级（`auto_updater.py`）与 API 自愈（`routes_diagnostics.py`）因传入 `dict` 或误调不存在方法导致的审计日志静默丢失，并在 `store_notices_events.py:audit()` 内置 `dict`/`list` 自动 JSON 序列化。
- 将 `api_ledger_sync_flex`、`api_voice_order_transcribe`、`local_llm_status`、`codex_status` 阻塞 I/O 下沉至 `asyncio.to_thread`，消除异步事件循环卡顿；修复 `ai_actions.py`、`runtime.py`、`news/monitor.py` 核心链路异常静默吞错。

### Added
- 全站存量 33 条面板 JSON 写路由（`routes_traders.py`、`routes_ledger.py`、`routes_diagnostics.py`、`routes_options.py`、`routes_desk.py`）全部接入同源 CSRF 与 503 升级排空守卫（新增独立 `body_token` 兼容 5 处 `navigator.sendBeacon` 离页释放，排空期纯释放放行 `200`、新增订阅拦截 `503`），并同步完成全站 14 个前端 JS 适配与单测固化。
- `DeskUI` 新增公共错误态组件 `DeskUI.errorBlock`（接入 `bookkeeping.js`、`trades-history.js`、`ledger-time.js`）；补齐 `ai_actions.py` / `ai_tier0.py` 对 `trades` / `bookkeeping` / `screener` / `best_time` 路由覆盖；SQLite 增补 `idx_ocl_event_id` 与 `idx_submit_action_oid` 复合索引及 `amend_counts_by_order` `total_changes` 版本缓存；`project-optimize` 体检脚本升级至 v2.1 剪枝 4 类静态假阳性。

### Changed
- 重构 `#returns` 合并双顶栏为两行紧凑 `DeskUI` 顶栏（`ledger-time.js` 支持 `embedded` 模式），重构 `#screener` 为两行 `DeskUI` + 按需展开 `4×2` 高级区间网格；`desk-tokens.css` 增补符合 WCAG AA 对比度的告警色 Token 并清零 `order-ticket.css` 全部 `11px`/`12px` 与琥珀色 Hex 硬编码。
- 拆解 5 个濒临棘轮上限的核心文件并单向收紧结构门禁：`state_machine.py`（`1147→797` 行，抽离 `store_executions.py` 并纳入 Mixin 重名冲突守门）、`order_history_store.py`（`1397→1067` 行，抽离 `order_archive_query.py` 并分块批量预取 `drafts`/`submit_log`）、`desk-books.js`（`2238→2115` 行）、`order-ticket.js`（`1199→1077` 行）、`stock-detail.js`（`2139→1318` 行，抽离 `stock-detail-chart.js` 并保留 `StockDetail.chartSvg` 兼容入口）；`normalize_symbol` 与 `empty_detail_state` 下沉至 `models.py` 消除跨层反向导入。

## [1.13.0] - 2026-12-10

### Added
- 新增实时股市突发新闻付费优先→免费自动降级预警系统（`ADR-0020`）：IBKR 原生 `reqNewsProviders` / `tickNews` 窄接口（`ib/ibapi_news.py`，专用 `9_000_000+` 号段与连接 `epoch` 错误隔离，防 `354` 拒权误伤全站实盘行情）+ 外部常驻单写入者 `NewsMonitor`（`news/monitor.py`，自动识别 Benzinga/Polygon/Alpaca/Finnhub 付费密钥并平滑降级至 7×24 全球快讯/权威财经/SEC `8-K` 免费实时底座，含 HTTPS 域名白名单 SSRF 守卫、2MB 流式截断与 `ETag`/`304` 条件缓存）。
- 新增三维影响映射（宏观重磅冲击、当前持仓与未成交活跃挂单标的、核心产业链传导）与确定性 `S/A/B` 分级（本地规则锁定 S 级上限防 Prompt Injection），配合启动静默建水位、15 分钟事件指纹折叠冷却与同 URL 更正稿保留新正文。
- 盯盘工作台新增 WebSocket 秒级推送右上角实时预警弹窗（S 级 10s / A 级 5s 悬停暂停、点股票代码胶囊直达个股与右栏检视坞）、消息中心新增 `新闻` 分类页签、顶栏与 `#news` 页同步提供 `🔔 弹窗` / `🔊 播报` 双开关，`#news` 页升级为 `DeskUI` 两行紧凑顶栏与纯 DOM 零 `innerHTML` 渲染。

### Changed
- 升级 `window.DeskAITts`（`ai-tts.js` + `ai_tts.py`）为全站唯一自然神经女声播报底座（首选 Gemini 3.8 TTS `Aoede` 温润中文财经女声，自动回退 `edge-tts` `zh-CN-XiaoxiaoNeural` 晓晓原速神经女声），内置自动 CSRF 鉴权与 403 刷新、跨标签 `navigator.locks` + `BroadcastChannel` 原子认领、不打断队列、`VoicePTT`/`DeskAI` 录音通话避让及财经口语润色（`format_spoken_brief`），并修复本地路由回答误退浏览器机械音的问题。

## [1.12.0] - 2026-12-10

### Added
- 开放美股正股卖空开仓（`STK + SELL + LMT`）附带买回止盈/止损括号单（对齐 IBKR `Sell + Attach Orders`），并在预览与确认提交双阶段核验实时持仓（持多头或持仓未知自动拦截引导走 `OCA`），补齐裸空及借券/SSR 风险提示；前端将展示与提交载荷判定统一收敛至 `IbkrTicketV7.canAttachBracket`。
- 开放美股开盘集合竞价有效期 `At the Opening (OPG)`（支持 `LOO / MOO`），落实全通道硬互斥（禁盘外、括号子腿、OCA、条件、自适应算法、清场与 VWRA）、美东 `09:28` 截止与 `MOO` 跳空提醒，并兼容既有 `LMT + OPG` 改价。
- 主「订单」查看页（`#orders`）活动委托表与历史委托归档表新增「有效期」列（统一显示 `撤前有效 · 盘外` / `早盘+当日` / `开盘竞价` / `当日`），改单弹窗顶部补显 `· 盘外`；名词库 `glossary.json` 新增 `OPG` / `ERL` / `EPD` 中文映射并同步前端字典。

### Fixed
- 修复 `engine_snapshot.py` 将父单 `outside_rth=True` 误传染给仅盘中生效止损子腿的显示偏差；补齐 `order_history_store.py` 两条归档路径的 `tif` 输出（缺值显示 `--` 不伪造 `DAY`）；清理 `#status` 预设区过时矛盾副标题。
- 修复 `ib/safe_client.py` 两处 `clientId=0` 错误回调未调用 `parse_ib_error` 导致 `ibapi 10.50` 五参数回调误读 `errorTime` 吞掉拒单码的问题；收紧 `order_checks.py` 与 `submit.py` 对外部绑定负 `parentId`（`!= 0`）括号子单的禁改量守卫。

## [1.11.0] - 2026-12-10

### Added
- 新增全站图表统一配置中心 `window.DeskChartConfig`（`desk-chart-config.js`），实现选股/关注多图宫格（`#gridview`）与个股详情主图（`#vStock`）周期栏（含 `分时`/`5 日`/`更多 ▾`）、全时段/仅盘中及主副图指标/图型/持仓参考线/波动带/对数坐标的双向同步与原地无请求重绘；后端 `/api/stock/{symbol}` 新增 `chart_req=1` 隔离多图请求与主图订阅。

### Changed
- 统一全站实时报价数据源与全局 250ms（4Hz）定窗尾随合并推送节奏（500ms 快照上限 + 延迟补发，HTTP 兜底 2s），消除右栏与图表双轨延迟；图表蓝色最新价线全周期常驻并实时跟随最新价，向左查看历史越界时贴顶/贴底显示 `↑`/`↓` 提示而不压扁历史纵轴。

### Fixed
- 修复 AI Tier-0 与 `ui_navigate` 对英文公司名（如 `apple`/`tesla`/`google`）及不存在股票代码的误跳转问题，补齐中英文别名映射与已知标的前置拦截，并将 IB 错误码 `478` 归类分级、单标的 `200`/`478` 告警降级为轻量提示。

## [1.10.1] - 2026-12-10

### Changed
- 左侧导航栏底部入口由「系统」改名为「设置」并换装统一 1.5px 线框圆角六齿空心轴齿轮图标

## [1.10.0] - 2026-12-10

### Changed
- 新增 AI 收纳式指令库、能力同源门禁、自动朗读开关及语音气泡去重与句尾句号 Tier-0 修复

## [1.9.1] - 2026-12-10

### Changed
- 消息 5 秒自动收起（悬停暂停 + 美元佣金去冗余）、全局清除实盘/真实徽标并去重语音指令行、空格松手自动发送语音指令、接入 Gemini Aoede 自然女声 TTS（回退 edge-tts 晓晓）、修复 AI 语音查价路由与「山地→闪迪(SNDK)」同音映射

## [1.9.0] - 2026-12-10

### Changed
- 新增每次打开自动快进升级、三入口人工检测一键升级与五道交易安全回滚护栏 (ADR-0018)

## [1.8.0] - 2026-12-10

### Added
- **单笔独立委托原地改数量 + 改价与 0ms 挂单同步（`ADR-0017`）**：引擎单（`draft_id`）与 TWS 手动单（`clientId=0`, `perm_id`）单笔独立挂单开放原子级「数量 + 限价/触发价」修改，一次性确认令牌绑定原量/原已成/新量价，送单前在合约锁内二次核对 `new_total_qty > filled`（正整数），IBKR 异步拒单自动回滚 `draft.qty`；括号单与 OCA 关联单首版严格锁定数量防保护敞口错配；前端修复 `DeskInspector.ordersForSymbol` 旧快照遮蔽缺陷，改单后 0ms 乐观更新挂单条并触发权威刷新。
- **行情核心指标 2 列无截断 + 字段可配置**：将 `.qg-lb` 从 4 列改为自适应 2 列 4 轨道网格，剔除永久 `--` 无源占位行与冗余货币项，新增 `⚙ 字段` 配置面板与「恢复默认」（持久化 `desk.quoteFields.v1`）。
- **本机 AI 语音服务常驻守护与票据内麦克风录音**：`local_ai_stack.sh` 新增 `install-launchd` / `uninstall-launchd` 绑定主仓绝对路径常驻 `18081`（Qwen3-ASR）与 `18082`（Qwen3.5-4B）；交易票据 `🎙` 语音栏补齐本机录音按钮（`VoicePTT.toggleTicketRecord`，冻结切票 `epoch` 防串票、离线严格 Fail-Closed 不上云），并完成真实合成语音全链路沙盒 E2E 验证。

### Changed & Fixed
- **右侧检视坞默认「交易」分页与顶栏精简**：移除顶部 `#btn-quick-order`（`⚡ 交易`）及「行情」分页内 5 颗冗余交易按钮；右栏分段栏改为 `[交易 | 行情]`，首次打开及每次切票自动进入「交易」分页；头部盘口 `.dh-bbo` 升级为 3 列 CSS Grid（`subgrid` + `tabular-nums`）实现买卖价与标签严格垂直对齐。
- **统一 v7 风格「修改委托」弹窗**：对齐 `dir-buy`/`dir-sell` 顶边色与买卖按钮色、隐藏界面内部负单号（`-2`）、正股与期权统一提供 L1 `买一 / Mid / 卖一` 快捷填价与量价步进器。

## [1.7.0] - 2026-12-10

### Added
- **个股主图上下左右二维自由动图**：支持线性与对数纵轴 1:1 像素跟手平移（4px 死区扣除防跳变、锁定左轴宽度防横向抖动、对数极限平移钳位）、宽裕右侧留白、`ArrowUp`/`ArrowDown` 键盘微调及右下角 `自动纵轴 A` 一键复位按钮。
- **高对比度 K 线/分时买卖成交指示**：后端 `fills.py` 与 `stock_detail.py` 补充美东标准字段（`date_et`/`hm_et`/`hms_et`），按 `exec_id` 家族保留最高更正序号（`.01`/`.02`）并严格过滤期权；前端分钟线按美东左闭右开区间归属、日/周/月/季/年 K 按 `us_session` 自然周期分桶；图上绘制深翠绿 `#059669` 买 `↑` 与鲜明正红 `#DC2626` 卖 `↓` 白边光晕实心箭头，悬停弹出 100% 不透明纯白深墨字 `#c-fill-tip`（`z-index: 50`）卡片并在 `s-info` 抬头联动。
- **实盘级交互式挂单胶囊与 ±3% 边缘定位浮标**：新增高内聚模块 `desk-chart-trading.js`，将挂单胶囊置于平级独立浮层防 SSE 重绘断拖；±3% 近端挂单纳入首屏自动纵轴，更远挂单收为右上/右下可点击定位浮标 `▲/▼`；支持上下拖拽胶囊预览改价（含穿盘口提醒与 `Escape`/委托消失中止保护）并经 `OrderModal.openAmend`（新增 `nextLimitPrice`/`nextStopPrice` 预填）二次确认，点 `✕` 走 `OrderHub.cancelOrder`，十字线左侧 `+` 一键唤起右栏 `OrderHub.openTicket` 带入限价。

## [1.6.0] - 2026-12-10

### Added
- **IBKR 原生交易管理算法（PMA 价格管理算法 + 自适应限价 Adaptive）**：`STK`/`OPT` 含限价委托单默认启用 `价格管理算法`（`order.usePriceMgmtAlgo`，单笔可取消勾选且显式发 `0`，`平仓` `intent="flatten"` 默认 `False` 防止紧急平仓被 Warning `2161` 截价，支持 `#status` 默认预设）；`类型` 下拉在 `限价` 后新增 `自适应限价`（`耐心 | 正常 | 紧急` 三档紧迫度，前后端强互斥 `盘外`/`IOC`/`价格管理算法`/括号单/条件单）；`order_ack.py` 与 `ib_error_zh.py` 新增 Warning `2161` 非阻断分级与中文提示。
- **全站 TWS（`clientId=0`）手动单原位绑定改价（`ADR-0016`）**：通过临时独立 `clientId=0` 通道 `reqOpenOrders` 绑定并仅覆盖限价/触发价（`permId` + `conId` + 方向 + 数量 + `orderType` + `90s` 一次性确认令牌五重校验，物理调用严格收口于 `safe_client.py` 与 `trading/submit.py`），顶部置顶挂单、`#orders` 订单表与 `#stock/<SYM>` 底栏挂单同步放开 `改` 入口。

### Changed & Fixed
- **右侧 `InspectorDock` 二次精修与零卡顿切换**：分页重命名为 `行情 | 交易`，采用同标的 `IbkrOrderTicket` keep-alive 与 `DeskInspector.syncHeader` 分槽位增量 DOM 补丁消除切页卡顿与 1s 刷价吞点击；现价右侧改为红蓝双行可点选带价 `卖价 / 买价`，`持仓 · 成本 · 浮盈` 下移为通栏单行条；当标的挂单（`≥1` 笔）去除外层灰框与标题、裸行置顶常驻于 `行情 | 交易` 上方（`0` 笔自动零高折叠，票据内消除重复挂单块与正股持仓条），挂单操作键升级为确定性 `data-ord-key` 防快照重排串单。

## [1.5.0] - 2026-12-09

### Added
- **前端统一交互重构（Wave 0–3 全量落地）**：
  - **Wave 1 无遮挡右侧 `InspectorDock`**：持仓/选股/个股页统一在右侧检视坞内原位切换「行情·盘口 | 交易票据」（顶部常驻实时现价与 BBO 买卖一档，左侧图表/列表零黑幕遮罩，切票自动防串包联动）；人工改价接入实时价差 Diff 与 L1 穿盘口警示；新增 `desk-inspector.js` 与交易预设齿轮直达。
  - **Wave 2 L3 统一超级表格协议 & L2 单一关注真源**：统一选股表数值列默认降序与 `|abs|` 绝对值排序、订单页「历史归档 / 成交明细」表头三态排序与 `22px` 紧凑 `.b-btn`、收益归因表 `#lg-attr-tbl` 拖拽/调宽；新增全表右键上下文菜单（表头直达列设置，数据行精准保留期权/正股 `rowKey` 并支持收起态自动展开右栏原位下单）、`#positions`/`#orders` 键盘 `↑/↓/Enter` 联动、`Cmd+K` `>` 命令模式，并由 `DeskFollow` 强制同步唯一服务端关注真源。
  - **Wave 3 L1 单一壳层大合并 & L5 双通道反馈归一**：`#screener` 内聚进 `#picks` 选股工作区（左栏常亮且切回保留分组）；新增 `GET /api/reports/daily/{day_et}` 与 `#returns?tab=daily` 页内分栏日报阅读器（左键拦截 `/reports/{day}` 零跳出 SPA）；`#status/#risk/#pacing/#help` 顶部统一系统多页签栏；`#news` 升级零 `innerHTML` 原生筛选胶囊与方向键导航；`.dc-toast` 移至右上角（避开右下角 AI 胶囊与成交气泡）、`#stream-status` 移至左下角、顶栏右侧主题/铃铛控件统一为 `24×24`。

### Fixed
- **Wave 0 11 项高频交互缺陷清零**：修复全站输入框 `/` 与 `、` 吞字弹 `Cmd+K`、补齐 `Option+Space` 语音按键并禁止阅读页裸 `Space` 抢麦、隔离跨页键盘串台与来源页返回、修复订单成交分段 CSV 错导、修复选股/命令面板加关注不同步与只加不删、修复 Range Pricer 联单条件漏传、恢复报告页「净值曲线」与顶部 `#status-banners` 告警横幅、补齐模板静态资源 `?v={{ asset_v() }}`。

## [1.4.0] - 2026-12-09

### Added
- **全局提示词单一真源（SSOT）与运行时热配置设置面板**：新增 `prompts.json`（6 大业务域共 137 条精简标准提示词）与 `prompts.py`，接入 `scripts/sync_glossary.py`（SHA-256 哈希守门）同步至前端 `DeskGlossary.msg()`；新增按 `data_dir` 隔离的 `prompts_store.py`（原子落盘 `data/prompts_override.json`）、严格 CSRF 保护的 `web/routes_prompts.py` 与 `#status` 系统页「提示词与拒单翻译设置」面板（`prompts-admin.js`），支持在线热改提示词、脱敏收集未命中 IBKR 英文至「未译收件箱」一键补录包含词规则、在线试译预览，以及主控台与独立 `/order-ticket` 页双端 `modal.*` 热同步。
- **IBKR 常见拒单与警告全链路中文化**：新增 `trading/ib_error_zh.py`，覆盖 `201` 初始/维持保证金不足（含 `new total ... of` 与 `<br>` 变体精准差额计算）、现金不足、卖空无券、盘外碎股、`110` 最小价差、NBBO 价格带、`200/203/321`、`103/104/105`、`135/136/161/10147/10148` 及 `399/404/2109/10349` 警告；底层审计保留英文原文不动，通过 `SubmitOutcome.meta["err_kind"]` 透传结构化分类，用户自由改写中文译文不破坏业务分支。

### Changed & Fixed
- **确认弹窗全家族零冗余清理**：消除 `限价 LMT` 中英叠词、`1.00 USD` 后缀、Hero 卡下方重复 `有效期` 行、只读态第 3 重红框、`runWhatIf` 报错连续重复 3 遍与警告重复 2 遍缺陷；撤单/改价/策略/AI 改撤弹窗统一 `BUY/SELL/LMT` 为中文并删除改单窗常驻教学小字。
- **修复 `10000+` 订单错误码误过滤漏洞**：修复 `ibapi_whatif_contracts.py` 将 `10147/10148/10268` 等订单失败码按 `code >= 2000` 农场状态过滤丢弃的问题。

## [1.3.1] - 2026-12-09

### Fixed
- **股票交易 v7 交互与视觉 1:1 还原及全入口防缓存统一**：将 `OrderModal` 底栏严格收敛为 `取消` + `46px` 发光主确认键（`修改` 移至顶栏右上角），彻底移除核对单 `限价 LMT` 中英叠词、`USD`/`股` 后缀与重复 `有效期` 行，并将保证金试算收敛为紧凑一行摘要；抽屉端还原琥珀色独立 `平仓` 按钮（默认带入对手价、隐藏附加栏，切回 `买入`/`卖出` 自动复位默认 `100`）、等宽铺满 `100/200/300/500/最多` 与方向色实心高亮及下方保证金测算明细条（修复过期测算导致 `maxBusy` 卡死问题）、`30px` 品牌青边框 `盘外` 胶囊、居中附加按钮、双行内嵌 `挂单 (N)`（支持无草稿本引擎挂单与 `clientId=0` TWS 手动单全量安全撤单）；抽屉与 `/order-ticket` 默认展开，持仓页 `⚡ 交易` 默认带出首笔持仓，且 `dashboard.html` 全量 CSS 与交易脚本补齐 `?v={{ asset_v() }}` 防缓存。

## [1.3.0] - 2026-12-09

### Added
- **独立「平仓」模式与受控 `clientId=0` 单标的绑定代撤（ADR-0015）**：交易票据顶层方向升级为 `买入 | 卖出 | 平仓` 三态（`intent="flatten"` 锁死总持仓只读不可改数量）；在 `ib/safe_client.py` 唯一守卫内封装受 `SubmitPermit(action="bind_cancel", channel="panel")` 约束的短连接 `clientId=0` 单标的精准绑定代撤，平仓提交前按合约串行锁定全临界区（先全撤该票引擎单与 TWS 手动单 → 等终态 → 重读最新净持仓按 `min(锁定量, |最新持仓|)` 收敛防反手 → 发平仓单）；AI/语音通道服务端硬拦截 `flatten`。
- **买卖双向「最多」整单 What-If 校准**：新增严格 CSRF 保护的 `POST /api/order-ticket/max-qty`（支持选项 A 跨零轴反手拆分 `flatten_qty + open_qty`、2–3 次整单 `What-If` 安全垫校验、`3s` 缓存、`probe_step=1` 与禁空安全降级）；前端改价 0ms 本地联动重算并由 `formEpoch` 丢弃过期响应。
- **下单抽屉内嵌挂单与单笔 TWS 手动单撤单**：`GET /api/order-ticket/context` 与实时快照按合约同步本标的活动挂单（固定最大高度滚动零抖动），引擎单支持行内 `改`/`撤`，`TWS` 手动单支持行内 `撤`（走 `OrderModal` + 一次性 60s 令牌 + 严格 CSRF）。

### Changed
- **全站主题 Token 单真源与商业零冗余重构**：清除 `order-ticket.css` 全部基础变量重声明与重复暗色覆盖（100% 继承 `desk-tokens.css` 并加入全站 CSS Token 门禁）；废除 `data-compact="1"`，`/order-ticket` 同步加载 `theme_boot.html` 与 `desk.css`；移除 `[股]` 美元切换、`股`/`USD` 重复单位、类型英文叠词与附加副标题；正股数量步进改为 `±50`、快捷档改为 `100 / 200 / 300 / 500 / 最多`；有效期拆为 IBKR 原生 `TIF (DAY/GTC/GTD/IOC)` + 独立 `盘外` 复选框并强制校验 `MOC/LOC` 仅 `DAY` 与 `GTD` 美东未来时间；`OrderModal` 升级为 `4px` 顶部方向色条、大字委托看板与 `46px` 高主确认按钮。

## [1.2.0] - 2026-12-09

### Added
- **全局统一精简名词库 SSOT**：新增 `glossary.json`、`glossary.py`、`scripts/sync_glossary.py` 及 `DeskCore` 嵌入字典，收敛全站金融指标、委托状态/类型与页面操作术语并补充一致性回归测试。
- **交易票据资金与默认预设迁移**：交易票据上下文透传 `available_funds`；在 `#page-status` 新增 `#order-presets-box` 统一管理正股与期权默认下单预设。

### Changed
- **交易票据 v6 极简布局与交互重构**：移除实盘红标、顶部预设齿轮与只读黄条，正股隐藏「区间选权」；持仓摘要上移至买卖按钮上方；将「全时段」并入满宽 `有效期` 下拉框且正股限价默认 `DAY_EXT`；将「止盈止损」与「条件单」收至底部并内联保护限价缓冲编辑；底部操作按钮收敛为「试算」与「提交」，纯试算弹窗隐藏发单按钮。

### Fixed
- **单点「平仓」交互与后端安全门禁**：修复输入数量后点击「平仓」需二次点击的问题（数字输入仅原地刷新金额不重建 DOM，单次点击即刻重置为全额可平数量）；补齐后端 `IOC` 与盘外/触发单/括号单/条件单/OCA 互斥拦截、平仓 `LMT` 保留 `outside_rth=True` 与双边 OCA `stop_loss_limit` 方向校验；修复 `OrderHub.openPreviewFromServer` 门禁字段透传与轻量容器 `querySelectorAll` 兼容。

## [1.1.1] - 2026-12-08

### Changed
- **全站总额字段整数截断与右上角微圆点角标泛化**：在 `DeskCore` 统一收口 `fmtTruncMoneyParts` / `fmtTruncMoneyHtml`，持仓表（市值、总成本、未实现盈亏、当日盈亏及组合概览条）、实时成交（成交额、已实现盈亏）、详情抽屉持仓摘要、交易票据（持仓盈亏与预估金额）、双人分账报告及账户概览/风控卡统一采用「纯整数向零截断 + 右上角零宽微圆点角标 + `#tipx` 即时气泡完整金额」；持仓表默认开启并支持 `trunc_v=2` 存量配置平滑迁移，持仓数量保留完整碎股精度，单价与微额佣金保持两位小数。

### Fixed
- **浮点尾差、负零着色与悬停保活修复**：消除二进制浮点尾差导致的截断整数与气泡精确值矛盾；`(-1, 0)` 区间截断归中性色 `0` 不出红色 `-0`；拍平为单层 `<span>` 使 `patchTableBody` 实时行情刷新时原位复用节点并同步更新悬停中的 `#tipx` 气泡，同时修复底部行气泡视口裁切。

## [1.1.0] - 2026-12-08

### Added
- **页面下单交易完整闭环与纸盘物理隔离**：新增 `trading/order_ack.py` 与独立纸盘启动脚本 `restart/engine/scripts/run-paper.sh`（`:8788` / `:4002` / `client_id=72` / `~/.ibkr-engine-paper`）；`paper` 模式强制校验网关连接及 `managedAccounts` 全为 `DU/DF` 模拟账号，支持 `paper_allow_non_live_quote` 盘外延时行情预览与 `IBKR_ENGINE_DISABLE_KEYCHAIN=1` 凭证隔离。

### Fixed
- **IBKR `10.50.2` Protobuf 与回执路由修复**：修正股票合约空 `multiplier`、`Decimal` 数量与市价单 `_UNSET_DOUBLE` 序列化问题；实现 `whatIf` 快速失败、`reqId`/`orderId` 冲突隔离、`202` 撤单不误标拒单、`PreSubmitted -> 201` 宽限窗捕获与 `399`/`404`/超时保底 `SUBMITTED`。
- **状态机并发与账本防双算**：将 ACK 等待移出 `_CONFIRM_LOCK` 与订单行锁；新增 `record_pending_order_id` Write-Ahead 与前向恢复；`observe_execution` 按 `engine_client_id` 过滤并以 SQL `SUM(qty)` / `SUM(qty * price)` 汇总，消除 `orderStatus` + `execDetails` 双算。

### Changed
- **下单票据与弹窗交互升级**：展示 `模拟盘` / `实盘` 徽章、TIF 与购买力、快捷报价条及 `slPx` → `slLmt` 手改锁定；接入 `bus.subscribeSnapshot` 原地刷新报价；遇到 IB 拒单/错误保留确认窗并切为「`回票据修改`」；后端补齐 `child_outside_rth`、线程池卸荷及 `amend_reason`/`cancel_reason`。

## [1.0.3] - 2026-12-08

### Changed
- 固化五大前端交互稳定原则，消除全站列表吞点击、持仓刷新跳行、右侧详情滞后串标及异步竞态隐患

## [1.0.2] - 2026-12-08

### Changed
- 修复 8787 实盘告警自愈：纳管 IB 365、补齐瞬态消警通道与复发竞态、调整日切维护窗并修复选股单测

## [1.0.1] - 2026-12-08

### Fixed
- **L1 全市场 IBKR Scanner 实盘协议修复与健壮性加固（ADR-0014 §10）**：修复活网关 `serverVersion 226` 拒绝 `usdMarketCapAbove`（`162` 错误）的问题，切换至官方 `reqScannerParameters()` XML 实证字段 `marketCapAbove1e6`（十进制向上取整换算百万美元，最低 `"1"`）并叠加 `stkTypes=exc:ETF` 原生剔除 ETF、保留正股与 ADR；修复撤订被每秒限流拒绝时误标已撤导致槽位泄漏的风险（增加退避补撤与待撤上限阻断）；明确区分 `ok` / `partial` / `error` 状态与参数维度 5 秒缓存（全超时不再误报成功或覆写有效缓存）；前端 `#screener` 顶栏完整透出 `error` / `partial` / 缓存标记并对报错文本经 `esc()` 转义防 XSS。
- **盘中点差采样脚本防伪加固（`refresh_existing_spreads.py`）**：补齐 `math.isfinite` 拦截 `NaN`/`Inf`、每轮复核 RTH 常规交易时段与引擎连通性、当选股页占用 40 线额度时自动降级单标的只读详情订阅（`/api/stock/{sym}` + 立即 `DELETE /api/stock/watch`）补采、按每股实际有效采样次数标注来源，并独立记录 `spread_as_of` 不覆写全池基本面 `data_as_of`。

### Changed
- **新版 45+1 主池 100% 盘中真实 IBKR 点差无损刷新**：在美股常规盘中时段通过本机实盘 `8787` 完成 `stock_picks.json` 全文件 `46/46`（新吸纳 `25/25` 原估算标的 100% 替换、零残留估算、全部实测点差 `<= 0.23%`）无损刷新，成员、顺序、`NOK` 及非点差字段零漂移。

## [1.0.0] - 2026-12-08

### Added
- **全链路版本管理体系**：确立仓库根目录 `VERSION` 单一真相源，同步 `pyproject.toml` 与 `ibkr_engine.__version__`，新增 `CHANGELOG.md`、零依赖发版工具 `scripts/release.py`（`check` / `current` / `bump` / `tag`）、运行时元信息 `version_info.py`（`/healthz`、`GET /api/version` 及状态快照），并在底部状态栏与 `#status` 状态页展示紧凑版本徽标及可折叠更新日志。
- **模块 1 选股引擎与全市场百亿高波双轨扫描（ADR-0014，PR #33）**：上线 `picks_volatility.py`、`universe_scanner.py`、`scripts/build_largecap_universe.py` 与 `ib/ibapi_scanner.py`，实现 L0 全美股 `$10B+` 普通股与 ADR 去噪底池（899 只）与 L1 只读 IBKR 4 路瞬时雷达双轨合流、`#screener` 双数据源切换及一键 `+ 关注` 晋升。
- **模块 2 机会研判、`Range Pricer v2` 与期权真值目录（ADR-0008 / ADR-0013）**：落地日内短周期选权与双向正股触发期权括号联单（`option_range_pricer.py`）；落地期权链两阶段真值合约目录、按 `conId` 隔离的视口差分流、双层限流线数账本与今日 `±1σ` 一键带入测算。
- **SEC 结构化投研档案扩面（PR #32）**：新增 `sec_edgar_dossier.py` 与 `scripts/build_sec_dossiers.py`，将 `stock_dossiers.json` 扩展至 8 只核心持仓与关注标的。
- **实时总线、网关加固与统一工作台（ADR-0010 / ADR-0011 / ADR-0012）**：升级美股 `23×5` 全时段架构与 API 协议契约漂移自愈；落地 IB Gateway 防死锁四层加固、多标签页租约隔离与 L7 假死熔断；上线只读面板 WebSocket Hub（`ws_panel.py`）、统一表格引擎 `DeskTable`（持仓/选股/订单/筛选器/标的归因）与分级消息中心。
- **AI 副驾多模态与语音管线（ADR-0004 ~ ADR-0007 / ADR-0009）**：全线升级 Gemini 4 悬浮命令胶囊、Tier-0 确定性零模型快车道、21 项单源受控工具（含引擎既有挂单防 TOCTOU 改撤预览）、`AudioWorklet` 全双工二进制语音流、24GB 本机回环语音下单与 `#status` 工具/Auto 路由审计面板。
- **工程治理与代码定位引擎（PR #26 / PR #9）**：落地零依赖代码定位引擎 `scripts/code_index.py`（`locate` / `outline` / `impact` / `sync`）、`.agents/CODE_MAP.md` 自动同步、单向棘轮体积门禁与 `project-optimize` 八维体检体系。

### Changed
- **新版 45 只大盘高波主池无偏重构（PR #33）**：彻底取消历史留存/豁免特权，按统一大盘高波硬门槛重评原 64 只主表（留存 20 只、淘汰 44 只、吸纳 25 只新晋百亿高波龙头），重建 45 只常驻主池（保留只读 `watchlist` `NOK`）并同步剔除退市股 `AES`。
- **前后端公共底座去重（PR #24 / #26）**：抽离 `web/http_helpers.py` 与前端 `window.DeskCore` 公共层，拆解巨石模块并在 `panel-render.js` / `desk.js` / `runtime.py` 落实文件大小门禁。

### Fixed
- **上游 IB 错误码与逐笔流治理（PR #24 / #27 / #28 / #29）**：纳管 IB `2148` / `2150` / `2151` / `2110` / `2107` / `2108` / `2119` 与迟到 `162` / `366` 误报，自动退役 `farm-down-*` 与过时 `STREAM_SILENT_STALL` 僵尸告警，并过滤盘外 `FINRA` / `ADF` Form-T 偏离大宗污染。
- **期权 Greeks 保护与盘中真实点差刷新（PR #20 / #30）**：修复期权 Greeks 模型帧（`tick 13/83`）覆盖保护、WS Ping 饥饿与停机协程泄漏，并在美股盘中实盘刷新 `stock_picks.json` 真实 NBBO 买卖点差。
