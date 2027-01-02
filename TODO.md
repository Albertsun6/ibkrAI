# IBKR AI（合天）统一任务清单

> **单一真相源** · 更新日期：2027-01-02 · 基线版本 `v1.44.0+`（`ADR-0001`–`ADR-0046`），历史发布明细见 [CHANGELOG.md](CHANGELOG.md)（GitHub Open Issues 当前已清零）
> 项目台账与架构说明见 [PROJECT.md](PROJECT.md) · 需求看板见 [requirements/README.md](requirements/README.md) · 历史需求快照见 [requirements/STATUS.md](requirements/STATUS.md)

---

## 1. 立即可做（无需等开盘 / 无需拍板）

- [x] **个股道琼斯新闻按股只读轮询（`reqHistoricalNews`）**：道琼斯付费源（`DJ-N` / `DJ-RTPRO` / `DJ-RTG`）改走按股票只读轮询最新标题，按持仓与挂单优先、自选其次分批轮转，经 `historicalNewsEnd` 同轮汇入实时新闻流、消息提醒与单篇正文解读
- [ ] **自动交易断线重连后接着撤单、改价与单号让位**（在途分支 `feat/auto-on-wire`：补完断线半途写网线测试与异构评审后合入）
- [ ] **自动交易开场可选「立刻买 / 立刻卖」且止损跟随外移**（在途分支 `keep/rush-now`：按需补齐完整回归测试与评审后合入）
- [x] **全站面板写路由无条件 CSRF 收口（闭环 `7.2.1` 分层差异，PR `#104`）**：`guard_panel_write` / `csrf_headers_error` 默认 `strict_csrf=True` 并改用 UTF-8 bytes 常量时间比较防非 ASCII Header `500`，补齐 `/api/options/range-pricer` 与 `/logout` 守卫及前端请求头，新增运行时全写路由 + AST 路由级防漂移双门禁
- [x] **补齐 `paper` 模式代码级 Flex 硬隔离（闭环 `7.1.1` 缺口）**：`config.py` 在 `paper` 模式下跳过 Keychain `flex-token` 注入与解析并强制置空 `flex_token`/`flex_query_id`；`engine_flex.py` 全面拦截自动/手动 Flex 同步、本地 `flex/last.xml` 回填与持久化 `flex.*` Query ID 读取；`routes_ledger.py` / `routes_traders.py` / AI 同步动作透出模拟盘拦截提示并禁止保存非空 Query ID，新增 `test_paper_flex_isolation.py` 全链路回归并同步更新脚本与活文档
- [x] **全链路版本管理体系落地（`v1.0.0`）**：确立仓库根目录 `VERSION` 单一真相源并同步 `pyproject.toml` / `__init__.py` / `CHANGELOG.md`，新增零依赖发版脚本 `scripts/release.py`（`check` / `current` / `bump` / `tag`）、运行时 `version_info.py`（透出 `/healthz`、`GET /api/version` 与快照）、底部状态栏版本徽标及 `#status` 可折叠更新日志卡片，并将版本校验与发版打标接入 `session-wrapup` 流水线
- [x] **实测 AI Tier-0 快车道与 Gemini 4 悬浮胶囊 / 受控只读工具**：2026-12-07 实盘 `8787` 只读面板 E2E 验收通过（`#ai-q` 发送 `NVDA 报价` 经 `Tier-0` 秒回实时买一/卖一、`#status` 审计卡片实时落盘 `local_quote_snapshot`，0 console error / 0 HTTP >= 400；MacBook 外放回声/自打断留待实机语音通话抽检；离线本地备选按需启动 `restart/engine/scripts/local_llm.sh`）
- [x] **批量关闭已落地 GitHub Issues**：2026-12-06 经峰哥确认关闭已落地历史 Issue（当前仓库 GitHub Open Issues 已清零，以下保留内部实测与决策追踪）
- [x] **未知 API 错误码治理与专业消息中心升级**：纳管 IB `2150` 良性衍生值码与 `2148` 保证金缓冲提醒（脱敏账户号、不触发 `api_health: degraded`、与引擎 `margin:*` 去重并自动退役历史 `api-unknown:*`）；升级消息中心（顶栏下方防遮挡、三级语义色条、分类筛选与标的直达）；4 个临界门禁文件（`ibapi_session.py`/`web/app.py`/`desk.js`/`order-ticket.js`）均已拆弹留足余量
- [x] **实盘限流配置对齐（`360/min`）与 `api_health` / 农场告警 / 盘前主价治理**：将 `engine.yaml` `pacing_per_min` 对齐至 `360`；纳管 IB `2151`/`2110`/`2107`/`2108`/`2119` 并在 `2104`/`2106`/`2107`/`2108`、`historicalDataEnd` 及重连时自动退役 `farm-down-*` 僵尸告警；前置全链路压制 `cancelHistoricalData` 迟到 `162`/`366` 回执；逐笔 `tickByTickAllLast` 同步刷新流活跃心跳；过滤场外 `FINRA`/`ADF` 盘外 Form-T 偏离 NBBO 异价大宗对主价与时段价的污染（逐笔列表完整保留）

## 2. 待美股开盘时段实测验收（周中）

- [x] **`8788` 模拟盘端到端复测 `#orders` 交互**：以独立目录 `~/.ibkr-engine-paper` 与端口 `8788` 启动模拟盘（严禁在 `8787` 实盘试单），待本机 `4002` Paper Gateway 开启后复测 `#orders` 改价/撤单、`whatIf` 两位小数显示及操作列防遮挡（2026-12-14 在 `8788 + 4002` 模拟盘完成端到端实测验收：`whatIf` 保证金/佣金两位小数、`#orders` 操作列防遮挡、`AAPL` `10.00→10.50` 改价追溯及撤单归档零残留全部通过，`0` console error）
- [x] **PR #33 全市场双轨扫描 L1 实盘验收与新 25 只主池点差刷新**：2026-12-08 美股盘中在活网关 `4001`（`serverVersion 226`）定位并修复 `usdMarketCapAbove` 被拒 `162` 问题，切换至官方 `marketCapAbove1e6`（百万美元精确向上取整）+ `stkTypes=exc:ETF`，补齐撤订限流重试防泄漏、`ok`/`partial`/`error` 状态分级与参数维度缓存、前端 `esc()` 报错透出及 `ADR-0014` §10 修订记录；独立只读 `client_id=97` 实测 4 路均 `done=True` 各 50 只纯正股/ADR 零 ETF，并通过升级后的 `refresh_existing_spreads.py` 完成全池 `46/46`（新吸纳 `25/25`、零残留估算、全部点差 `<= 0.23%`）盘中真实 IBKR 点差无损刷新（合并重启 `8787` 后做实盘页面终验）
- [x] **期权 Greeks（tick 13/83）持仓与期权链同源对齐（闭环 `#21`）**：已修复 `ibapi_session.py` 透传 `tickType` 至 `_on_option_greeks`，持仓页与期权链均以模型帧（`13/83`）优先且不被非模型帧或 `None` 覆盖；2026-12-07 美股常规时段实盘 `8787` 复核 `NVDA` 期权链 10 档（126–135，含 131 ATM）`Delta`/`Gamma`/`Theta`/`Vega`/`IV` 完整回填且离开后 `POST /api/options/chain/release` 零泄漏释放
- [x] **盘中采集真实点差并刷新 `stock_picks.json`（`#220`）**：`stock_picks.py` 已将 `BUCKET_ORDER`「银行」组调整至紧接「能源」组之后；`restart/screening/picks/refresh_existing_spreads.py` 已升级优先直采本机 IBKR `8787` 盘中实时 NBBO（规避 Yahoo 免费接口盘中失真宽点差、隔离租约自动释放），并于 `2026-12-07` 美股常规时段完成无损刷新（覆盖 `65/66` 只，仅退市股 `AES` 保留原值）

## 3. 已拍板事项与后续激活条件（2026-12-07 峰哥确认）

- [x] **首批自动挂单草稿规则（`#18`）**：已校准 `restart/engine/config/order_rules.yaml`，移除失效标的的旧卖出模板防裸卖空误触，仅保留默认禁用的虚构示例模板（`enabled: false`、`requires_owner_action: true`、零自动触发），由峰哥按需在本机配置真实合约、触发价与 `owner_confirmed_at` 激活
- [x] **运维推送与 Mac mini 迁移节奏（`#69`）**：2026-12-07 拍板维持当前 MacBook `launchd` 常驻与面板内告警提醒，暂不接入 Telegram 外部推送、暂不启用 IBC 自动重登，Mac mini 迁移延后至后续节点
- [x] **历史遗留项归档销账**：2026-12-07 拍板将 `#27` 归拢并入 `#18` 归档，取消并归档「找三十只股票」及 2026-09 旧盘前/盘中/收盘 routine 历史遗留项

## 4. 产品演进 Backlog（源自 12-04 评测报告与功能规格 WBS 拆解）

- [x] `[P1]` **模块 1「大盘高波」选股引擎与上表闭环**（[合天功能规格_WBS.md](docs/合天功能规格_WBS.md) `1.1.3` / `1.2.1` / `1.3.1`）：2026-12-06 已拍板市值硬下限 `≥ 100 亿美元`、作废 `#50` 分散底仓 15 只、本期仅筛本地池；已上线 `picks_volatility.py`（`20日ADR%`/`ATR%`/`rVol`/横截面 `RS`/52w `IV Rank` + `TSM` ADR 美元市值兜底 + 30 只手工股 Corwin-Schultz 兜底）、`ibapi_session.py` `tickGeneric(24)`/tick `106` 与 1Y IV 回填、前端 9 列上表与「大盘高波 / 期权看盘」列预设，以及 `#screener` 缺值穿透修复与「大盘高波 + 窄价差」预设
- [x] `[P1]` **状态页展示 AI 工具调用与 `Auto` 本地/云端路由审计日志摘要**：后端落盘 `auto_route` 路由审计并在 `GET /api/ai/audit` 返回聚合 `summary`（工具成功率/高频工具/通道轮次/`Auto` 本地云端分布与回退统计）；状态页 `#ai-audit-box` 支持「工具调用 / Auto 路由」双视图切换与自动刷新，并修复 `#page-status.is-active` 诊断详情未自动加载及历史 `STREAM_SILENT_STALL` 粘滞 `"watch"`、WS 停机协程泄漏问题
- [x] `[P1]` **SEC EDGAR 半自动投研档案生成脚本与核心持仓/关注池扩面**：新建 `sec_edgar_dossier.py` 与 `scripts/build_sec_dossiers.py`（纯标准库、缺数填 `null`、非破坏合并、禁词强校验），将 `stock_dossiers.json` 由 4 只扩面至 **8 只**（补齐 `CRWV`/`NVDA`/`GOOGL`/`TSLA`，覆盖全部实盘持仓与面板关注池）；同步从 `stock_picks.json` 剔除退市股 `AES`（全池 `65/65` 100% 有效盘中点差）
- [x] `[P2]` 盘中分时图叠加成交量均线（`VOL MA5 / MA20`）与自定义价格预警线
- [x] `[P2]` 三栏账本「标的归因」表在窄屏展开 AI 抽屉时支持自定义列隐藏（已接入 `DeskTable` `ledger_attr` 与紧凑预设）
- [x] `[P1]` **模块 `1.3.2` 全市场百亿高波双轨扫描与原 65 只主池无偏重构**（[ADR-0014](docs/adr/0014-full-market-largecap-highvol-scanner-and-unbiased-pool-reset.md)，PR `#33`）：新增 `universe_scanner.py`、`scripts/build_largecap_universe.py` 与 `ibapi_scanner.py` 4 路只读雷达（L0 899 只百亿底池 × L1 瞬时扫描 + 离线降级）；取消历史豁免特权重建 45 只新版常驻主池（留 20 汰 44 纳 25，保留只读 `watchlist` `NOK`）
- [x] `[P2]` **按五层 WBS 模板续写模块 3–8 功能规格并逐条查漏补缺**（2026-12-13 已完成 [合天功能规格_WBS.md](docs/合天功能规格_WBS.md) 模块 3 交易、模块 4 跟踪、模块 5 调仓、模块 6 报告及支撑域 7–8 全量 L1–L5 规格定稿与 `v1.28.0` 代码逐条对账：校准选股 52 列、持仓 4 套预设、47 只 SEC 档案与 6 类报单/改撤凭证契约，并登记 `paper` 模式代码级硬禁用 Flex 缺口及写路由 `strict_csrf` 分层差异（两项均已随 PR `#103` / `#104` 全量闭环））
- [x] `[P2]` **新版 45 只百亿高波主池 SEC 档案批量扩面**：`restart/engine/config/stock_dossiers.json` 已批量扩面至 **47 只**核心标的，完整覆盖 45 只新版大盘高波主池与实盘持仓/关注池

## 5. 明确搁置 / 远期项

- `ADR-0025` 三期「一源四用」离线 Demo 剧本引擎、自动图文手册、配音短视频教程与应用内 AI 实景领航（2026-12-13 拍板暂缓，一/二期底座元数据已预留就绪）

- `#32` 网格交易（已做进自动交易，见 `ADR-0041`–`ADR-0043`）
- `#97` 多屏监控：5–6 块外接屏各开一只股票详情（标签：`状态:搁置`）
- `#50` 选股策略审查：补充 AI 相关股票（10-05 峰哥拍板先放不做）

---

## 6. 历史 GitHub Issues 追踪台账（GitHub Open Issues 已清零，以下保留内部事项追踪）

| Issue | 主题 | 落地状态与依据 | 当前状态 |
|---|---|---|---|
| `#27` | 助手代下单：逐笔报峰哥确认 | 面板/语音双确认下单与直连网关链路已随 PR #233–#242 落地；2026-12-07 拍板并入 `#18` 归档 | **已并入 `#18` 归档** |
| `#220` | 选股名单刷新与新加 5 只点差 | 已升级直采本机 IBKR `8787` 盘中实时 NBBO 并完成 `2026-12-07` 无损刷新，随后剔除退市股 `AES`（全池 `65/65` 完整有效） | **已完成** |
| `#21` | 期权 Greeks 开盘后复查 | 2026-12-07 美股常规时段实盘 `8787` 验证 `NVDA` 10 档期权链 `tick 13/83` Greeks 完整回填与零泄漏释放 | **已完成** |
| `#18` | 自动挂单第一阶段 | 草稿状态机与提醒已上线；2026-12-17 已移除清仓标的 `CRWV`/`SNDK`，`order_rules.yaml` 仅保留 `ANT` 真实 `con_id` 禁用模板待激活 | **已预置模板** |
| `#69` | 引擎常驻 + 健康检查 + Gateway 守护 | 本机 `launchd` 与 `/healthz` 已上线，2026-12-07 拍板维持 MacBook 常驻与面板提醒（Telegram/IBC/Mac mini 暂缓） | **已拍板维持现状** |
| `#32` | 网格交易 | 已做进自动交易（`ADR-0041`–`ADR-0043`） | **已上线** |
| `#97` | 多屏监控 | 标签已标 `状态:搁置` | **保留（搁置）** |
| `#50` | 选股策略审查 | 10-05 拍板先放不做 | **保留（搁置）** |

> 注：2026-12-06 已按峰哥确认关闭 9 条已落地历史 Issues：`#46`（PR #198/#237）、`#52`（PR #194/#221/#229/#234）、`#59`（PR #233/#240）、`#62`（PR #237）、`#134`（`f04e3ef`/PR #225）、`#163`（PR #187–#237，三期单列 Backlog）、`#217`、`#218`（PR #224）、`#219`（PR #226）。

---

## 7. 已完成里程碑索引（单一真源指针，不再重复流水账）

- **版本发布与 PR 变更明细**（`v1.0.0`–`v1.44.0`+）：见 [CHANGELOG.md](CHANGELOG.md)
- **架构演进与关键取舍记录**（`ADR-0001`–`ADR-0046`）：见 [docs/adr/README.md](docs/adr/README.md)
- **全系统 8 模块 + AI 横切 L1–L4 功能规格**：见 [docs/合天功能规格_WBS.md](docs/合天功能规格_WBS.md)
- **操作规程 SOP、离线网页全规程与架构图**：见 [docs/合天操作手册.md](docs/合天操作手册.md) · [docs/hetian-manual.html](docs/hetian-manual.html) · [docs/hetian-business-archimate.html](docs/hetian-business-archimate.html)
