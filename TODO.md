# IBKR AI（合天）统一任务清单

> **单一真相源** · 更新日期：2026-12-13 · 基线版本：`v1.28.0`（覆盖 PR `#2`–`#99` 与 `ADR-0001`–`ADR-0025`；GitHub Open Issues 当前已清零）
> 项目台账与架构说明见 [PROJECT.md](PROJECT.md) · 需求看板见 [requirements/README.md](requirements/README.md) · 历史需求快照见 [requirements/STATUS.md](requirements/STATUS.md)

---

## 1. 立即可做（无需等开盘 / 无需拍板）

- [x] **补齐 `paper` 模式代码级 Flex 硬隔离（闭环 `7.1.1` 缺口）**：`config.py` 在 `paper` 模式下跳过 Keychain `flex-token` 注入与解析并强制置空 `flex_token`/`flex_query_id`；`engine_flex.py` 全面拦截自动/手动 Flex 同步、本地 `flex/last.xml` 回填与持久化 `flex.*` Query ID 读取；`routes_ledger.py` / `routes_traders.py` / AI 同步动作透出模拟盘拦截提示并禁止保存非空 Query ID，新增 `test_paper_flex_isolation.py` 全链路回归并同步更新脚本与活文档
- [x] **全链路版本管理体系落地（`v1.0.0`）**：确立仓库根目录 `VERSION` 单一真相源并同步 `pyproject.toml` / `__init__.py` / `CHANGELOG.md`，新增零依赖发版脚本 `scripts/release.py`（`check` / `current` / `bump` / `tag`）、运行时 `version_info.py`（透出 `/healthz`、`GET /api/version` 与快照）、底部状态栏版本徽标及 `#status` 可折叠更新日志卡片，并将版本校验与发版打标接入 `session-wrapup` 流水线
- [x] **实测 AI Tier-0 快车道与 Gemini 4 悬浮胶囊 / 受控只读工具**：2026-12-07 实盘 `8787` 只读面板 E2E 验收通过（`#ai-q` 发送 `NVDA 报价` 经 `Tier-0` 秒回实时买一/卖一、`#status` 审计卡片实时落盘 `local_quote_snapshot`，0 console error / 0 HTTP >= 400；MacBook 外放回声/自打断留待实机语音通话抽检；离线本地备选按需启动 `restart/engine/scripts/local_llm.sh`）
- [x] **批量关闭已落地 GitHub Issues**：2026-12-06 经峰哥确认关闭已落地历史 Issue（当前仓库 GitHub Open Issues 已清零，以下保留内部实测与决策追踪）
- [x] **未知 API 错误码治理与专业消息中心升级**：纳管 IB `2150` 良性衍生值码与 `2148` 保证金缓冲提醒（脱敏账户号、不触发 `api_health: degraded`、与引擎 `margin:*` 去重并自动退役历史 `api-unknown:*`）；升级消息中心（顶栏下方防遮挡、三级语义色条、分类筛选与标的直达）；4 个临界门禁文件（`ibapi_session.py`/`web/app.py`/`desk.js`/`order-ticket.js`）均已拆弹留足余量
- [x] **实盘限流配置对齐（`360/min`）与 `api_health` / 农场告警 / 盘前主价治理**：将 `engine.yaml` `pacing_per_min` 对齐至 `360`；纳管 IB `2151`/`2110`/`2107`/`2108`/`2119` 并在 `2104`/`2106`/`2107`/`2108`、`historicalDataEnd` 及重连时自动退役 `farm-down-*` 僵尸告警；前置全链路压制 `cancelHistoricalData` 迟到 `162`/`366` 回执；逐笔 `tickByTickAllLast` 同步刷新流活跃心跳；过滤场外 `FINRA`/`ADF` 盘外 Form-T 偏离 NBBO 异价大宗对主价与时段价的污染（逐笔列表完整保留）

## 2. 待美股开盘时段实测验收（周中）

- [ ] **`8788` 模拟盘端到端复测 `#orders` 交互**：以独立目录 `~/.ibkr-engine-paper` 与端口 `8788` 启动模拟盘（严禁在 `8787` 实盘试单），待本机 `4002` Paper Gateway 开启后复测 `#orders` 改价/撤单、`whatIf` 两位小数显示及操作列防遮挡
- [x] **PR #33 全市场双轨扫描 L1 实盘验收与新 25 只主池点差刷新**：2026-12-08 美股盘中在活网关 `4001`（`serverVersion 226`）定位并修复 `usdMarketCapAbove` 被拒 `162` 问题，切换至官方 `marketCapAbove1e6`（百万美元精确向上取整）+ `stkTypes=exc:ETF`，补齐撤订限流重试防泄漏、`ok`/`partial`/`error` 状态分级与参数维度缓存、前端 `esc()` 报错透出及 `ADR-0014` §10 修订记录；独立只读 `client_id=97` 实测 4 路均 `done=True` 各 50 只纯正股/ADR 零 ETF，并通过升级后的 `refresh_existing_spreads.py` 完成全池 `46/46`（新吸纳 `25/25`、零残留估算、全部点差 `<= 0.23%`）盘中真实 IBKR 点差无损刷新（合并重启 `8787` 后做实盘页面终验）
- [x] **期权 Greeks（tick 13/83）持仓与期权链同源对齐（闭环 `#21`）**：已修复 `ibapi_session.py` 透传 `tickType` 至 `_on_option_greeks`，持仓页与期权链均以模型帧（`13/83`）优先且不被非模型帧或 `None` 覆盖；2026-12-07 美股常规时段实盘 `8787` 复核 `NVDA` 期权链 10 档（126–135，含 131 ATM）`Delta`/`Gamma`/`Theta`/`Vega`/`IV` 完整回填且离开后 `POST /api/options/chain/release` 零泄漏释放
- [x] **盘中采集真实点差并刷新 `stock_picks.json`（`#220`）**：`stock_picks.py` 已将 `BUCKET_ORDER`「银行」组调整至紧接「能源」组之后；`restart/screening/picks/refresh_existing_spreads.py` 已升级优先直采本机 IBKR `8787` 盘中实时 NBBO（规避 Yahoo 免费接口盘中失真宽点差、隔离租约自动释放），并于 `2026-12-07` 美股常规时段完成无损刷新（覆盖 `65/66` 只，仅退市股 `AES` 保留原值）

## 3. 已拍板事项与后续激活条件（2026-12-07 峰哥确认）

- [x] **首批自动挂单草稿规则（`#18`）**：已在 `restart/engine/config/order_rules.yaml` 预置当前 3 只核心实盘持仓（`ANT` `943990769` / `CRWV` `771759702` / `SNDK` `760250490`）真实合约禁用模板（`enabled: false`、`requires_owner_action: true`、零自动触发），留待峰哥按需填入触发价与 `owner_confirmed_at` 后激活
- [x] **运维推送与 Mac mini 迁移节奏（`#69`）**：2026-12-07 拍板维持当前 MacBook `launchd` 常驻与面板内告警提醒，暂不接入 Telegram 外部推送、暂不启用 IBC 自动重登，Mac mini 迁移延后至后续节点
- [x] **历史遗留项归档销账**：2026-12-07 拍板将 `#27` 归拢并入 `#18` 归档，取消并归档「找三十只股票」及 2026-09 旧盘前/盘中/收盘 routine 历史遗留项

## 4. 产品演进 Backlog（源自 12-04 评测报告与功能规格 WBS 拆解）

- [x] `[P1]` **模块 1「大盘高波」选股引擎与上表闭环**（[合天功能规格_WBS.md](docs/合天功能规格_WBS.md) `1.1.3` / `1.2.1` / `1.3.1`）：2026-12-06 已拍板市值硬下限 `≥ 100 亿美元`、作废 `#50` 分散底仓 15 只、本期仅筛本地池；已上线 `picks_volatility.py`（`20日ADR%`/`ATR%`/`rVol`/横截面 `RS`/52w `IV Rank` + `TSM` ADR 美元市值兜底 + 30 只手工股 Corwin-Schultz 兜底）、`ibapi_session.py` `tickGeneric(24)`/tick `106` 与 1Y IV 回填、前端 9 列上表与「大盘高波 / 期权看盘」列预设，以及 `#screener` 缺值穿透修复与「大盘高波 + 窄价差」预设
- [x] `[P1]` **状态页展示 AI 工具调用与 `Auto` 本地/云端路由审计日志摘要**：后端落盘 `auto_route` 路由审计并在 `GET /api/ai/audit` 返回聚合 `summary`（工具成功率/高频工具/通道轮次/`Auto` 本地云端分布与回退统计）；状态页 `#ai-audit-box` 支持「工具调用 / Auto 路由」双视图切换与自动刷新，并修复 `#page-status.is-active` 诊断详情未自动加载及历史 `STREAM_SILENT_STALL` 粘滞 `"watch"`、WS 停机协程泄漏问题
- [x] `[P1]` **SEC EDGAR 半自动投研档案生成脚本与核心持仓/关注池扩面**：新建 `sec_edgar_dossier.py` 与 `scripts/build_sec_dossiers.py`（纯标准库、缺数填 `null`、非破坏合并、禁词强校验），将 `stock_dossiers.json` 由 4 只扩面至 **8 只**（补齐 `CRWV`/`NVDA`/`GOOGL`/`TSLA`，覆盖全部实盘持仓与面板关注池）；同步从 `stock_picks.json` 剔除退市股 `AES`（全池 `65/65` 100% 有效盘中点差）
- [x] `[P2]` 盘中分时图叠加成交量均线（`VOL MA5 / MA20`）与自定义价格预警线
- [x] `[P2]` 三栏账本「标的归因」表在窄屏展开 AI 抽屉时支持自定义列隐藏（已接入 `DeskTable` `ledger_attr` 与紧凑预设）
- [x] `[P1]` **模块 `1.3.2` 全市场百亿高波双轨扫描与原 65 只主池无偏重构**（[ADR-0014](docs/adr/0014-full-market-largecap-highvol-scanner-and-unbiased-pool-reset.md)，PR `#33`）：新增 `universe_scanner.py`、`scripts/build_largecap_universe.py` 与 `ibapi_scanner.py` 4 路只读雷达（L0 899 只百亿底池 × L1 瞬时扫描 + 离线降级）；取消历史豁免特权重建 45 只新版常驻主池（留 20 汰 44 纳 25，保留只读 `watchlist` `NOK`）
- [x] `[P2]` **按五层 WBS 模板续写模块 3–8 功能规格并逐条查漏补缺**（2026-12-13 已完成 [合天功能规格_WBS.md](docs/合天功能规格_WBS.md) 模块 3 交易、模块 4 跟踪、模块 5 调仓、模块 6 报告及支撑域 7–8 全量 L1–L5 规格定稿与 `v1.28.0` 代码逐条对账：校准选股 52 列、持仓 4 套预设、47 只 SEC 档案与 6 类报单/改撤凭证契约，并登记 `paper` 模式代码级硬禁用 Flex 缺口及写路由 `strict_csrf` 分层差异）
- [x] `[P2]` **新版 45 只百亿高波主池 SEC 档案批量扩面**：`restart/engine/config/stock_dossiers.json` 已批量扩面至 **47 只**核心标的，完整覆盖 45 只新版大盘高波主池与实盘持仓/关注池

## 5. 明确搁置 / 远期项

- `ADR-0025` 三期「一源四用」离线 Demo 剧本引擎、自动图文手册、配音短视频教程与应用内 AI 实景领航（2026-12-13 拍板暂缓，一/二期底座元数据已预留就绪）

- `#32` 网格交易（10-05 峰哥拍板以后再做，当前不实现）
- `#97` 多屏监控：5–6 块外接屏各开一只股票详情（标签：`状态:搁置`）
- `#50` 选股策略审查：补充 AI 相关股票（10-05 峰哥拍板先放不做）

---

## 6. 历史 GitHub Issues 追踪台账（GitHub Open Issues 已清零，以下保留内部事项追踪）

| Issue | 主题 | 落地状态与依据 | 当前状态 |
|---|---|---|---|
| `#27` | 助手代下单：逐笔报峰哥确认 | 面板/语音双确认下单与直连网关链路已随 PR #233–#242 落地；2026-12-07 拍板并入 `#18` 归档 | **已并入 `#18` 归档** |
| `#220` | 选股名单刷新与新加 5 只点差 | 已升级直采本机 IBKR `8787` 盘中实时 NBBO 并完成 `2026-12-07` 无损刷新，随后剔除退市股 `AES`（全池 `65/65` 完整有效） | **已完成** |
| `#21` | 期权 Greeks 开盘后复查 | 2026-12-07 美股常规时段实盘 `8787` 验证 `NVDA` 10 档期权链 `tick 13/83` Greeks 完整回填与零泄漏释放 | **已完成** |
| `#18` | 自动挂单第一阶段 | 草稿状态机与提醒已上线，`order_rules.yaml` 已预置 `ANT`/`CRWV`/`SNDK` 真实 `con_id` 禁用模板待激活 | **已预置模板** |
| `#69` | 引擎常驻 + 健康检查 + Gateway 守护 | 本机 `launchd` 与 `/healthz` 已上线，2026-12-07 拍板维持 MacBook 常驻与面板提醒（Telegram/IBC/Mac mini 暂缓） | **已拍板维持现状** |
| `#32` | 网格交易 | 明确以后再做 | **保留（搁置）** |
| `#97` | 多屏监控 | 标签已标 `状态:搁置` | **保留（搁置）** |
| `#50` | 选股策略审查 | 10-05 拍板先放不做 | **保留（搁置）** |

> 注：2026-12-06 已按峰哥确认关闭 9 条已落地历史 Issues：`#46`（PR #198/#237）、`#52`（PR #194/#221/#229/#234）、`#59`（PR #233/#240）、`#62`（PR #237）、`#134`（`f04e3ef`/PR #225）、`#163`（PR #187–#237，三期单列 Backlog）、`#217`、`#218`（PR #224）、`#219`（PR #226）。

---

## 7. 近期已完成里程碑（2026-12-04 ~ 12-13，已合入 `origin/main`）

- **语音唤醒、账本三并二收敛、声明式界面控制总线与定向 4 维健康清债（`v1.14.0`–`v1.28.0`，`ADR-0021`–`ADR-0025`，PR `#57`–`#99`）**：
  - `ADR-0021`：上线新闻全文分块神经 TTS 连续朗读与 Gemini 情绪归因
  - `ADR-0022`：落地统一委托预览契约与本地 AI 26 工具按域动态裁剪（单轮 `≤ 9` 工具防幻觉，全站共 27 项受控工具）
  - `ADR-0023`：落地本机离线唤醒词「旺财旺财」（`com.fengge.ibkr-local-stt` `127.0.0.1:18081`，Sherpa-ONNX KWS + Qwen3-ASR，待机音频零上云）
  - `ADR-0024`：完成报告/历史/记账「三并二」信息架构收敛（`#trades` 并入 `#returns?tab=fills` 成交明细页签并保留自动重定向，`#returns` 5 页签 `已实现/未实现/个股/成交明细/时段` + `#bookkeeping` 双账本，`DeskTable` 覆盖 10 张核心表）与 5 套护眼主题色板
  - `ADR-0025`（一/二期，`v1.26.0`–`v1.28.0`）：上线全站非下单界面声明式注册总线 `ui_control`（20 项幂等动作）、`ai-ui-registry.js`/`ai-order-bridge.js` 双轨物理隔离、存量未分类控件清零至 `0` 与 `audit_ai_ui_coverage.py --check/--e2e` 防漂移门禁；纳管 IB `165`/`10326` 消除 `api_health` 假降级；SEC 档案扩面至 47 只核心标的
  - 定向 4 维健康清债（PR `#95`–`#99`）：补齐 `ui_control` 同页改单守卫与 `--e2e` 真 DOM 断言、拆解 `ai-wake*.js` 与 `store_*` 账本热点并补齐 4 组 SQLite 复合索引、零行为拆解前后端 10 个贴线大文件、破除 15 节点循环依赖并收紧全仓单向棘轮与 5 条写路由 `strict_csrf=True` 门禁

- **单笔 `clientId=0` 受控改撤、自动快进升级、`DeskUI` 记账历史、实时新闻预警与统一神经女声（`v1.1.0`–`v1.13.0`，`ADR-0015`–`ADR-0020`）**：
  - `ADR-0020`（`v1.13.0`，PR `#55`）：上线实时股市突发新闻付费/免费自动降级阶梯（IBKR 原生新闻流 / Finnhub / RSS）、盯盘弹窗与全站统一自然女声朗读（Gemini `Aoede` / `edge-tts` 晓晓回退）
  - `ADR-0019`（PR `#51`–`#52`）：落地公共 UI 组件库 `DeskUI`（`desk-ui.js`/`desk-ui.css`，顶部 `≤ 2` 紧凑行）、挂单级可折叠交易历史（`#trades`）、美东最佳时间盈亏分析（`#returns?tab=best_time`）与独立多人记账工具（`#bookkeeping`）
  - `ADR-0018`：落地双时机自动快进升级引擎（`auto_updater.py`）、原子排空闸门（503 写保护）与冷启动崩溃自动回滚守卫
  - `ADR-0015`–`ADR-0017`（PR `#54` 等）：落地单标的独立平仓与 TWS 手动单（`clientId=0`）单笔一次性令牌受控绑定撤单/改价/原地改量、IBKR 原生执行算法（PMA / Adaptive）、正股卖空括号单、OPG 开盘竞价与本机语音常驻守护（`18081+18082`）
  - 工程治理（PR `#53`）：升级 `project-optimize` 至 v2.0/v2.1 十维 MECE 全栈体检与 AST 精度守门
- **全市场百亿高波双轨扫描、8 股投研档案与盘中点差校准（PR `#30`、`#32`–`#33`，`ADR-0014`）**：
  - `ADR-0014`（PR `#33`）：落地 `universe_scanner.py`、`scripts/build_largecap_universe.py` 与 `ibapi_scanner.py`（L0 899 只百亿底池 × L1 4 路只读 IBKR Scanner + 离线降级）；打破历史留存特权无偏重评原 64 只主池，留 20 汰 44 纳 25 重建 45 只新版大盘高波常驻主池
  - PR `#32`：新增 SEC EDGAR 半自动档案脚本 `sec_edgar_dossier.py` / `scripts/build_sec_dossiers.py`，将 `stock_dossiers.json` 扩面至 8 只（补齐 `CRWV`/`NVDA`/`GOOGL`/`TSLA`），持仓页标题精简单行并从主池剔除退市股 `AES`
  - PR `#30`：升级盘中直采 IBKR `8787` 实时 NBBO 刷新选股点差（`65/66` 无损刷新），调整银行分组展示顺序
- **AI 审计与代码定位引擎、期权链真值架构及消息中心升级（PR `#24`–`#29`，`ADR-0013`）**：
  - PR `#27`–`#29`：状态页上线 AI 工具调用与 `Auto` 路由审计摘要（`#ai-audit-box`），自动退役僵尸农场与过时 `STREAM_SILENT_STALL` 告警，修复 WS 停机协程泄漏、FINRA Form-T 异价污染，并将限流对齐至 `360/min`
  - PR `#26`：落地零依赖代码定位引擎 `scripts/code_index.py`（`locate` / `outline` / `impact` / `sync`）、自动同步 `.agents/CODE_MAP.md`、后端 `web/http_helpers.py` 与前端 `window.DeskCore` 公共底座去重，以及索引零漂移与大文件单向棘轮门禁
  - `ADR-0013`（PR `#25`）：落地期权链两阶段真值合约目录（`reqSecDefOptParams` + 单到期日 `reqContractDetails`）、按 `conId` 隔离的视口差分流与只读 WS 推送、`-1` 撤盘安全门及双层令牌桶限流（`360/min` 仅计新开）与 95 线原子账本
  - PR `#24`：纳管 IB `2148`/`2150` 与账户号脱敏、升级分级消息中心（顶栏下方防遮挡/三级色条/分类筛选）、临界文件瘦身及图表成交量均线与归因紧凑列增强
- **实时架构、网关防死锁与桌面表格大一统（PR `#12`–`#21`，`ADR-0009`–`ADR-0012`）**：
  - `ADR-0009`（PR `#12`–`#16`）：24GB 本机回环语音下单（`18081+18082`）、统一右侧交易抽屉、免填行权价复用与逐笔僵尸流治理
  - `ADR-0010`（PR `#17`）：美股 `23×5` 全时段架构升级（`us_session.py`）与 API 协议契约漂移自愈（`api_health.py`）
  - `ADR-0011`（PR `#18`）：IB Gateway 防死锁四层加固、多标签页租约隔离与 L7 假死熔断
  - `ADR-0012`（PR `#19`–`#21`）：只读面板 WebSocket Hub（`ws_panel.py`）、零轮询按需期权、消除 WS Ping 饥饿与选股/持仓统一表格引擎（`desk-table.js`）
- **AI 副驾全线演进与工程自完善（PR `#2`–`#9`，`ADR-0004`–`ADR-0008`）**：
  - `ADR-0004` / `ADR-0005`（PR `#3` / `#4`）：全线升级 Gemini 4 原生多模态与底部悬浮命令胶囊、上线 Tier-0 确定性零模型快车道、受控 MCP 工具扩充至 21 项（12 只读 + 9 受控动作）
  - `ADR-0006`（PR `#5`）：升级 Gemini Live `AudioWorklet` 全双工二进制音频管线并治理 `detail-200` 退避
  - `ADR-0007`（PR `#6`）：落地既有引擎挂单改撤预览锁（`order_action_preview.py`，仅限引擎自建单，防 TOCTOU 与并发重放）
  - 统一交易总线与括号联单（PR `#2` / `#7` / `#8`，`ADR-0008`）：落地单/双附带括号单与全生命周期订单归档、Range Pricer v2 日内短周期选权与双向正股触发期权括号联单
  - 工程治理（PR `#9`）：新增 `project-optimize` 八维全栈体检与自完善技能（含定量脚本 `repo_pulse.py`）
- **二期下单与期权底座（PR `#233` / `#234` / `#238` / `#240` / `#241`）**：1-RTT 直连 `ibapi 10.50.02`、全系条件单与持仓 `OCA`、单腿期权与 32 路期权链 T 型报价、日内高低点期权选优、语音下单、挂单历史 4 源时间线追溯、全路径表单/JSON CSRF 校验、`whatIf` 两位小数及 `#orders` 操作列防遮挡
- **统一桌面工作台与投研档案（PR `#235` / `#236` / `#237`）**：持仓与选股统一表格组件与列配置弹窗、多图网格硬刷新与尺寸同步修复、三栏交易账本与 Flex 追平、FIFO 配对、双层 SEC 投研档案（`ANT`/`SPCX`/`SNDK`/`IBKR`）
- **运维、工程规范与架构文档（PR `#239` / `#243`）**：`launchd` 常驻守护（`com.fengge.ibkr-engine`）、`session-wrapup` 与免手动建分支规范、《[合天操作手册](docs/合天操作手册.md)》、[离线交互式网页手册](docs/hetian-manual.html) 及 [ArchiMate 3.2 业务架构图](docs/hetian-business-archimate.html)（旧初稿 `restart/plan-v1.16.md` 已归档）
