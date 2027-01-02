# 合天核心主干调用链活地图（FLOW_MAP）

- **基线版本**：`v1.44.0` · **ADR 水位上限**：`ADR-0046` · **更新日期**：2027-01-02
- **定位与分工**：本页为跨模块主干调用链的 **L0 首读活地图**，仅记录「前端入口 -> 路由 -> 核心分发函数（`路径::符号`）-> 终态安全边界」与生效 ADR；严禁抄写具体阈值、超时或正则实现细节。单文件零件索引见 `.agents/CODE_MAP.md`，运行拓扑见 `docs/现行架构.md`，架构取舍见 `docs/adr/README.md`。
- **防漂移门禁**：`python3 scripts/code_index.py check-flows`（已接入 CI 单测，校验总行数 `<= 200`、全部 `路径::符号`/文件/路由真实存在，及本文与 `docs/现行架构.md` 的 ADR 水位上限等于 `docs/adr/` 最大编号）。

---

## 1. 语音与 AI 对话指令全链路

> 生效 ADR：`ADR-0002` · `ADR-0004` · `ADR-0005` · `ADR-0006` · `ADR-0009` · `ADR-0022` · `ADR-0023` · `ADR-0025` · `ADR-0026` · `ADR-0027` · `ADR-0029` · `ADR-0030` · `ADR-0031` · `ADR-0046`

### 1.1 四个前端入口
- **旺财常驻唤醒**：`restart/engine/src/ibkr_engine/web/static/ai-wake.js::window.DeskAIWake`（`restart/engine/src/ibkr_engine/web/static/ai-wake.js::start`） -> `POST /api/ai/wake-ticket` + `WEBSOCKET /api/ai/wake-ws` -> `restart/engine/src/ibkr_engine/web/routes_wake.py::register_wake_routes` -> `restart/engine/src/ibkr_engine/voice_wake.py::run_wake_ws_proxy`（前置回环门禁 `restart/engine/src/ibkr_engine/voice_wake.py::check_wake_loopback_request` + `restart/engine/src/ibkr_engine/voice_wake.py::WakeTicketBroker.consume_wake_ticket` 桥接本机 KWS-only）
- **全局按键 / 麦克风说话（PTT）**：`restart/engine/src/ibkr_engine/web/static/voice-ptt.js::window.VoicePTT`（`restart/engine/src/ibkr_engine/web/static/voice-ptt.js::start` / `restart/engine/src/ibkr_engine/web/static/voice-ptt.js::finish` / `restart/engine/src/ibkr_engine/web/static/voice-ptt.js::toggleTicketRecord`）
- **AI 悬浮命令胶囊（文字 / 贴图 / 音频直通）**：`restart/engine/src/ibkr_engine/web/static/ai-chat.js::window.DeskAI`（`restart/engine/src/ibkr_engine/web/static/ai-chat.js::sendPrompt` / `restart/engine/src/ibkr_engine/web/static/ai-chat.js::sendVoiceCommand` / `restart/engine/src/ibkr_engine/web/static/ai-chat.js::sendVoiceAudio`）
- **Gemini Live 全双工语音**：`restart/engine/src/ibkr_engine/web/static/ai-live-preconnect.js::window.DeskAILivePreconnect` + `restart/engine/src/ibkr_engine/web/static/ai-chat.js::startGeminiLive` + `restart/engine/src/ibkr_engine/web/static/ai-live-audio.js::window.DeskAILiveAudio`

### 1.2 流式转写与确定性快车道
- **流式专有词转写通道**：`restart/engine/src/ibkr_engine/web/static/voice-stream-stt.js::window.DeskAIVoiceStream`（`restart/engine/src/ibkr_engine/web/static/voice-stream-stt.js::beginTurn`） -> `POST /api/ai/live-ticket` + `WEBSOCKET /api/ai/transcribe-ws` -> `restart/engine/src/ibkr_engine/web/routes_ai.py::register_ai_routes` -> `restart/engine/src/ibkr_engine/voice_live_stt.py::run_voice_transcribe_ws`（前置云端授权门禁 `restart/engine/src/ibkr_engine/voice_live_stt.py::is_cloud_voice_stream_allowed`，故障回落 `restart/engine/src/ibkr_engine/voice_live_stt.py::transcribe_pcm_fast_fallback`）
- **单次转写与离线兜底**：`POST /api/voice-order/local-transcribe` / `POST /api/voice-order/local-dispatch` / `POST /api/voice-order/parse` -> `restart/engine/src/ibkr_engine/web/routes_orders.py::register_orders_routes`（云端快速转写 `restart/engine/src/ibkr_engine/voice_lexicon.py::transcribe_audio_via_gemini` 或本地回退）

### 1.3 Tier-0 / 多轮补槽 / 云端工具与 Live 分发
- **语音固定指令漏斗与补槽**：`restart/engine/src/ibkr_engine/voice_local_intent.py::dispatch_local_fixed_intent` -> `restart/engine/src/ibkr_engine/voice_intent_router.py::match_registered_intent_local` / `restart/engine/src/ibkr_engine/voice_intent_router.py::call_fast_cloud_intent_router` + `restart/engine/src/ibkr_engine/voice_order/parser.py::parse_voice_order` + `restart/engine/src/ibkr_engine/voice_slot_probing.py::VoiceProbeStore`（`restart/engine/src/ibkr_engine/voice_slot_probing.py::extract_initial_partial_draft` / `restart/engine/src/ibkr_engine/voice_slot_probing.py::extract_probe_turn_delta` / `restart/engine/src/ibkr_engine/voice_slot_probing.py::validate_and_merge_delta`）
- **文本 / 多模态 SSE 主通道**：`POST /api/ai/stream` -> 零模型快车道 `restart/engine/src/ibkr_engine/ai_tier0.py::match_tier0_command` -> `restart/engine/src/ibkr_engine/ai_tier0.py::stream_tier0_reply`；未命中经 `restart/engine/src/ibkr_engine/ai_router.py::route_ai_provider` 分发至 `restart/engine/src/ibkr_engine/gemini_stream.py::stream_gemini_ask`（音频词典信封 `restart/engine/src/ibkr_engine/voice_lexicon.py::AudioStreamEnvelope`）、`restart/engine/src/ibkr_engine/local_llm.py` 或 `restart/engine/src/ibkr_engine/codex_ai.py`
- **Live 全双工桥接**：`WEBSOCKET /api/ai/live-ws` -> `restart/engine/src/ibkr_engine/gemini_live.py::run_gemini_live_ws` -> `restart/engine/src/ibkr_engine/gemini_live_interactions.py::run_gemini_live_interactions_ws`（`IBKR_ENGINE_GEMINI_LIVE_PROTOCOL=bidi` 回退旧通道）
- **受控工具网关**：`restart/engine/src/ibkr_engine/ai_tools_core.py::exec_ai_tool` -> `restart/engine/src/ibkr_engine/ai_actions.py::AIActionBroker.dispatch`（纯视图动作经 `restart/engine/src/ibkr_engine/ai_ui_catalog.py::validate_and_authorize_ui_control` 交前端 `restart/engine/src/ibkr_engine/web/static/ai-ui-registry.js::window.DeskAIUIRegistry`；破坏性非下单动作走 `POST /api/ai/confirm-proposal`）

### 1.4 终态安全边界
- AI 与语音层物理禁导 `restart/engine/src/ibkr_engine/trading/submit.py`，严禁直接发单/改撤；交易类指令仅可签发只读预览（`restart/engine/src/ibkr_engine/ai_actions.py::build_ai_order_preview` / `restart/engine/src/ibkr_engine/order_action_preview.py::create_order_action_preview`），由 `restart/engine/src/ibkr_engine/web/static/ai-order-bridge.js::window.DeskAIOrderBridge` 唤起统一核对弹窗，人工确认后方可进入链路 2。

---

## 2. 下单 / 改撤预览与三重物理报单锁

> 生效 ADR：`ADR-0002` · `ADR-0007` · `ADR-0008` · `ADR-0010` · `ADR-0015` · `ADR-0016` · `ADR-0017` · `ADR-0022` · `ADR-0026` · `ADR-0028` · `ADR-0032` · `ADR-0035` · `ADR-0038` · `ADR-0044`

### 2.1 前端入口与统一核对弹窗
- **新单与期权区间选优**：`restart/engine/src/ibkr_engine/web/static/order-ticket.js::window.IbkrOrderTicket` / `restart/engine/src/ibkr_engine/web/static/order-hub.js::window.OrderHub` / `restart/engine/src/ibkr_engine/web/static/desk-range-pricer.js::window.DeskRangePricer`
- **既有挂单改撤与一键全撤**：`restart/engine/src/ibkr_engine/web/static/desk-inspector.js::window.DeskInspector` / `restart/engine/src/ibkr_engine/web/static/desk-books.js::window.DeskBooks` -> 统一核对弹窗 `restart/engine/src/ibkr_engine/web/static/order-modal.js::window.OrderModal`（`restart/engine/src/ibkr_engine/web/static/order-modal.js::openPreview` / `restart/engine/src/ibkr_engine/web/static/order-modal.js::openActionPreview` / `restart/engine/src/ibkr_engine/web/static/order-modal.js::openCancel` / `restart/engine/src/ibkr_engine/web/static/order-modal.js::openAmend` / `restart/engine/src/ibkr_engine/web/static/order-modal.js::openGlobalCancel`）

### 2.2 预检冻结与一次性令牌阶段（无发单权）
- **单源新单预检**：`POST /api/order-ticket/preview`（期权选优 `POST /api/options/range-preview`，旁路试算 `POST /api/order-ticket/whatif` / `POST /api/order-ticket/max-qty`） -> `restart/engine/src/ibkr_engine/engine_order_ticket.py::order_ticket_preview` -> `restart/engine/src/ibkr_engine/order_ticket_unifier.py::normalize_unified_ticket_request` -> `restart/engine/src/ibkr_engine/order_ticket.py::prepare_ticket` -> `restart/engine/src/ibkr_engine/order_preview.py::OrderPreviewStore.issue`
- **AI 改撤只读预检**：`restart/engine/src/ibkr_engine/order_action_preview.py::create_order_action_preview` -> `restart/engine/src/ibkr_engine/order_action_preview.py::OrderActionPreviewStore.create`（前端读取 `GET /api/order-ticket/action-preview/{preview_id}`）
- **面板一次性确认令牌**：`POST /api/order-ticket/confirm-token/{draft_id}`、`POST /api/order-ticket/manual-order/{perm_id}/amend-token`、`POST /api/order-ticket/manual-order/{perm_id}/cancel-token`、`GET /api/orders/global-cancel-token`（`restart/engine/src/ibkr_engine/trading/confirm_token.py` / `restart/engine/src/ibkr_engine/trading/manual_amend.py::issue_manual_amend_token` / `restart/engine/src/ibkr_engine/trading/manual_amend.py::issue_manual_cancel_token`）

### 2.3 确认提交路由与防漂移守卫
- **新单提交与平仓清场**：`POST /api/order-ticket/commit` -> `restart/engine/src/ibkr_engine/engine_order_ticket.py::order_ticket_commit`（独立平仓前置清场 `restart/engine/src/ibkr_engine/trading/flatten_max.py::orchestrate_flatten_pre_submit`）
- **AI 改撤提交与防 TOCTOU**：`POST /api/order-ticket/action-preview/{preview_id}/commit` -> `restart/engine/src/ibkr_engine/order_action_preview.py::commit_order_action_preview`（提交前重查 `restart/engine/src/ibkr_engine/order_action_preview.py::_live_toctou_check`）
- **面板直接改撤与全撤**：`POST /api/order-ticket/order/{draft_id}/amend`、`POST /api/order-ticket/order/{draft_id}/cancel`、`POST /api/order-ticket/manual-order/{perm_id}/amend`、`POST /api/order-ticket/manual-order/{perm_id}/cancel`、`POST /api/orders/global-cancel`（全部写路由前置 `restart/engine/src/ibkr_engine/web/http_helpers.py::guard_panel_write` + `restart/engine/src/ibkr_engine/order_preview.py::csrf_headers_error`）

### 2.4 终态安全边界（三重物理报单锁 + 唯一出口）
- 全仓唯一报单/改撤/全撤出口：`restart/engine/src/ibkr_engine/trading/submit.py`（`restart/engine/src/ibkr_engine/trading/submit.py::submit_confirmed_draft` / `restart/engine/src/ibkr_engine/trading/submit.py::amend_confirmed_order` / `restart/engine/src/ibkr_engine/trading/submit.py::cancel_confirmed_order` / `restart/engine/src/ibkr_engine/trading/submit.py::execute_panel_bind_amend` / `restart/engine/src/ibkr_engine/trading/submit.py::execute_panel_bind_cancel` / `restart/engine/src/ibkr_engine/trading/submit.py::global_cancel_confirmed`），未知回执收敛见 `restart/engine/src/ibkr_engine/trading/reconcile.py`。
- **三重锁同时满足方可放行**：① 交易开关开启（环境变量 `IBKR_ENGINE_TRADING_ENABLED`；没写时老安装为关、跟随账户的新安装为开，后者先过 `restart/engine/src/ibkr_engine/account_ledger.py::follow_guard_error` 核对账户与账本，`ADR-0038`）；② 一次性凭证核验通过，`restart/engine/src/ibkr_engine/trading/submit.py` 才把整组单交给下单程序（`restart/engine/src/ibkr_engine/orderd/client.py::OrderClient`）；合天自己的连接一直被 `restart/engine/src/ibkr_engine/ib/safe_client.py::SafeBroker` / `restart/engine/src/ibkr_engine/ib/safe_client.py::install_ibapi_guard` 拦着；③ 本机 IB Gateway 未勾选 Read-Only API。

### 2.5 下单程序（单独进程）
- **交出去**：`restart/engine/src/ibkr_engine/orderd/client.py::OrderClient` 写进 `restart/engine/src/ibkr_engine/orderd/ledger.py::Ledger`；合天这边由 `restart/engine/src/ibkr_engine/order_desk.py::OrderDesk` 收结果、拉挂单和成交。
- **发**：`restart/engine/src/ibkr_engine/orderd/server.py::Server` 领单、记账；`restart/engine/src/ibkr_engine/orderd/wire.py::WireClient` 是唯一碰盈透下单、撤单的地方；全撤和 0 号改撤在 `restart/engine/src/ibkr_engine/orderd/manual_wire.py`；单号在 `restart/engine/src/ibkr_engine/orderd/ids.py::OrderIds`。
- **看护**：`restart/engine/src/ibkr_engine/orderd/keeper.py`。

---

## 3. 行情订阅与面板 WS/SSE 推送

> 生效 ADR：`ADR-0001` · `ADR-0010` · `ADR-0011` · `ADR-0012` · `ADR-0013` · `ADR-0032` · `ADR-0034`

### 3.1 前端订阅与视口租约生命周期
- **面板只读 WS 主通道**：`restart/engine/src/ibkr_engine/web/static/panel-live.js::connect` -> `WEBSOCKET /api/ws/panel`（上行同步标签页可见性、桌面股票池、个股详情与期权视口租约） -> 渲染层 `restart/engine/src/ibkr_engine/web/static/panel-render.js` / `restart/engine/src/ibkr_engine/web/static/desk-options.js::window.DeskOptions`
- **SSE 降级与按需首屏**：`GET /api/stream`、`GET /api/snapshot`、`GET /api/stock/{symbol}`、`GET /api/options/chain`、`POST /api/picks/presence`、`POST /api/watchlist/presence`
- **切页释放**：`restart/engine/src/ibkr_engine/web/static/page-lifecycle.js` -> `DELETE /api/stock/watch` / `POST /api/options/chain/release`

### 3.2 服务端集线器与 IB 行情分池
- **WS 主集线器**：`restart/engine/src/ibkr_engine/web/ws_panel.py::register_ws_panel_routes` -> `restart/engine/src/ibkr_engine/web/ws_panel.py::PanelWsHub.handle_client_frame` / `restart/engine/src/ibkr_engine/web/ws_panel.py::PanelWsHub.pump_once`（经只读依赖束 `restart/engine/src/ibkr_engine/web/ws_panel.py::PanelWsDeps` 隔离写能力）
- **SSE 兜底集线器**：`restart/engine/src/ibkr_engine/web/app.py::create_app` -> `restart/engine/src/ibkr_engine/web/push.py::SnapshotHub`（`restart/engine/src/ibkr_engine/web/push.py::SnapshotHub.publish_if_changed` / `restart/engine/src/ibkr_engine/web/push.py::sse_event_iter`）
- **快照与租约调度**：`restart/engine/src/ibkr_engine/engine_snapshot.py::EngineSnapshotMixin.snapshot`、`restart/engine/src/ibkr_engine/engine_watchlist.py::EngineWatchlistMixin.set_desk_market_data`、`restart/engine/src/ibkr_engine/engine_option_chain.py::sync_option_chain_viewport` / `restart/engine/src/ibkr_engine/engine_option_chain.py::build_option_chain_push`
- **IB 只读会话与行情分池**：`restart/engine/src/ibkr_engine/ib/ibapi_session.py::IbapiBroker`（持仓净值 `restart/engine/src/ibkr_engine/ib/ibapi_portfolio.py`、详情多周期 `restart/engine/src/ibkr_engine/ib/detail_feed.py`、盘口逐笔 `restart/engine/src/ibkr_engine/ib/ibapi_book_tape.py`、期权双池 `restart/engine/src/ibkr_engine/ib/ibapi_options_pool.py::IbapiOptionsPoolMixin`）

### 3.3 终态安全边界
- 所有 IB 出站行情与合约查询受 `restart/engine/src/ibkr_engine/ib/pacing.py::RequestMonitor.admit` 双层限流与 `restart/engine/src/ibkr_engine/ib/gateway_freeze.py` L7 假死熔断保护；运行时由 `restart/engine/src/ibkr_engine/ib/allowlist.py` 与 `restart/engine/src/ibkr_engine/ib/safe_client.py::SafeBroker` 强制只读，绝不触发报单或绑定写权限请求。

---

## 4. 选股与统一财务记账总账

> 生效 ADR：`ADR-0014` · `ADR-0019` · `ADR-0024` · `ADR-0033` · `ADR-0036`

### 4.1 选股 · 全市场百亿高波双轨扫描
- **前端入口**：`restart/engine/src/ibkr_engine/web/static/desk.js::window.DeskPanel` + `restart/engine/src/ibkr_engine/web/static/desk-screener-data.js::window.DeskScreenerData`（`restart/engine/src/ibkr_engine/web/static/desk-screener-data.js::fetchUniverse` / `restart/engine/src/ibkr_engine/web/static/desk-screener-data.js::runUniverseRadarScan` / `restart/engine/src/ibkr_engine/web/static/desk-screener-data.js::loadMetrics`） + `restart/engine/src/ibkr_engine/web/static/desk-grid.js::window.DeskGrid`
- **路由与核心引擎**：`GET /api/picks/universe`、`POST /api/picks/universe-scan`、`POST /api/picks/scan`、`GET /api/picks/metrics`、`GET /api/picks/quotes`、`GET /api/positions/margin-pct`、`POST /api/positions/margin-pct/refresh` -> `restart/engine/src/ibkr_engine/web/routes_desk.py::register_desk_routes` -> `restart/engine/src/ibkr_engine/trading/margin_rates.py::MarginRateManager` / `restart/engine/src/ibkr_engine/universe_scanner.py::load_largecap_universe` / `restart/engine/src/ibkr_engine/universe_scanner.py::merge_universe_with_radar` / `restart/engine/src/ibkr_engine/universe_scanner.py::select_unbiased_master_picks` + `restart/engine/src/ibkr_engine/ib/ibapi_scanner.py::IbapiScannerMixin.scanner_snapshot` + `restart/engine/src/ibkr_engine/picks_volatility.py`

### 4.2 多归属分账报告与统一财务记账总账（v11）
- **前端入口**：分账报告 `restart/engine/src/ibkr_engine/web/static/ledger.js::window.LedgerPage`（`restart/engine/src/ibkr_engine/web/static/ledger.js::loadSubbook` / `restart/engine/src/ibkr_engine/web/static/ledger.js::applyBatchOwner`）、挂单级人工匹配 `restart/engine/src/ibkr_engine/web/static/ledger-matching.js::window.LedgerMatching`、总账/明细账 `restart/engine/src/ibkr_engine/web/static/bookkeeping.js::window.BookkeepingPage`（`restart/engine/src/ibkr_engine/web/static/bookkeeping.js::load` / `restart/engine/src/ibkr_engine/web/static/bookkeeping.js::submitAdd`）、归属管理 `restart/engine/src/ibkr_engine/web/static/owner-settings.js::window.OwnerSettings`
- **路由层**：`GET /api/reports/subbook`、`GET /api/reports/daily.csv`、`GET /api/reports/subbook.html`、`PUT /api/reports/traders/config`（`restart/engine/src/ibkr_engine/web/routes_traders.py::register_trader_routes`）；`GET /api/bookkeeping/summary`、`POST /api/bookkeeping/entries`、`POST /api/bookkeeping/entries/batch-owner`、`GET /api/reports/pnl-time`（`restart/engine/src/ibkr_engine/web/routes_bookkeeping.py::register_bookkeeping_routes`）；`POST /api/ledger/sync-fills`、`POST /api/ledger/sync-flex`、`POST /api/reports/pairings/{exec_id}`、`GET /api/reports/manual-matches`、`POST /api/reports/manual-matches`、`DELETE /api/reports/manual-matches/{match_id}`（`restart/engine/src/ibkr_engine/web/routes_ledger.py::register_ledger_routes`）
- **核心核算与落盘**：`restart/engine/src/ibkr_engine/trader_reports.py::build_subbook_report`（`restart/engine/src/ibkr_engine/manual_matching.py::simulate_contract_with_manual_groups` 先扣人工匹配股数、剩余跑整户跨日 FIFO `restart/engine/src/ibkr_engine/lot_pairing.py`，按日统计与交易量聚合由 `restart/engine/src/ibkr_engine/trader_daily_reports.py::enrich_cards_and_build_daily` 产出） -> `restart/engine/src/ibkr_engine/bookkeeping.py::build_bookkeeping_summary` / `restart/engine/src/ibkr_engine/bookkeeping.py::add_bookkeeping_entry` / `restart/engine/src/ibkr_engine/bookkeeping.py::batch_update_entry_owners`（同源汇总交易净盈亏、Flex 股息/借券/利息与分润，零重复扣减） -> `restart/engine/src/ibkr_engine/store_owner_ledger.py` / `restart/engine/src/ibkr_engine/store_manual_matches.py` / `restart/engine/src/ibkr_engine/store_executions.py` / `restart/engine/src/ibkr_engine/store_flex_vouchers.py` 持久化至 `restart/engine/src/ibkr_engine/db.py`（SQLite WAL）。

### 4.3 终态安全边界
- 选股扫描仅调只读 Scanner 快拍与本地离线底池缓存；记账、手动批次改配与 Flex 同步（`restart/engine/src/ibkr_engine/engine_flex.py`）仅读写本地 SQLite 账本与只读 Flex 报表，物理隔绝任何券商交易写接口。

---

## 5. 自动交易

> 生效 ADR：`ADR-0041` · `ADR-0042` · `ADR-0043`

### 5.1 提交与拉起
- **前端入口**：`restart/engine/src/ibkr_engine/web/static/auto-trade.js`（列表、监控页）、`restart/engine/src/ibkr_engine/web/static/auto-trade-form.js`（新建与确认框）、`restart/engine/src/ibkr_engine/web/static/auto-trade-run.js`（监控页内容与修改）、`restart/engine/src/ibkr_engine/web/static/auto-trade-pane.js`（个股右栏）
- **路由**：`GET /api/auto-trade/plans`、`POST /api/auto-trade/plans`、`POST /api/auto-trade/check`（确认框里用试算问盈透整条计划的保证金够不够，不发单，见 `restart/engine/src/ibkr_engine/trading/side_check.py::check_sides`；提交时服务器自己再问一次）、`POST /api/auto-trade/plans/cancel`、`POST /api/auto-trade/paper/act` -> `restart/engine/src/ibkr_engine/web/routes_auto_trade.py::register_auto_trade_routes`
- **确认与拉起**：`restart/engine/src/ibkr_engine/grid/paper.py::Live.approve` 记下确认过的那份；`restart/engine/src/ibkr_engine/runtime.py::Engine._wake_auto_trade` 每次心跳调 `restart/engine/src/ibkr_engine/grid/paper.py::Paper.wake`，快到点或有做到一半的就启动下单程序

### 5.1.1 已截止的图
- **路由**：`GET /api/auto-trade/bars` -> `restart/engine/src/ibkr_engine/web/routes_auto_trade.py::register_auto_trade_routes`，有存档读存档，没有就用看盘那边现有的 1 分钟线
- **存档**：`restart/engine/src/ibkr_engine/runtime.py::Engine._run_auto_trade_sim` 每次心跳调 `restart/engine/src/ibkr_engine/grid/plan_bars.py::BarKeeper.kick`，截止后约 18 分钟取一次，存到 `<数据目录>/auto_trade_bars/`；只读历史行情
- **画图**：`restart/engine/src/ibkr_engine/web/static/auto-trade.js`（`stockChart`） -> `restart/engine/src/ibkr_engine/web/static/desk-chart.js`（`drawChart`） -> `restart/engine/src/ibkr_engine/web/static/desk-chart-pnl.js`（起止线、盈亏曲线）

### 5.2 下单程序（单独进程）
- `restart/papertrader/src/papertrader/__main__.py`（`App.once`） -> `restart/papertrader/src/papertrader/trader.py`（`Trader.tick`） -> `restart/papertrader/src/papertrader/runner.py`（`Runner.sync`）（把计划要的单和手里有的单对齐，挂单规则来自 `restart/autotrade`） -> `restart/papertrader/src/papertrader/gateway.py`（`Gateway.place`）
- 到点开始前：`restart/papertrader/src/papertrader/afford.py`（`Gate.check`） 请手动下单程序代问保证金（`restart/engine/src/ibkr_engine/orderd/ask.py`（`ask`）），够了才开始；几条同时到点一条一条来。
- 断线重连后先由 `restart/papertrader/src/papertrader/trader.py`（`Trader.on_snapshot`） 对账，再接着管；`restart/papertrader/src/papertrader/back.py`（`check`） 查一遍成交、持仓、止损，存一条提醒给合天。
- 留仓：`restart/papertrader/src/papertrader/keep.py`（`step` 只撤单，`proved` 核对完才结束），重新查一轮在 `restart/papertrader/src/papertrader/gateway.py`（`Gateway.prove`）。

### 5.3 终态安全边界
- 唯一出口 `restart/papertrader/src/papertrader/guard.py`，实盘另经 `restart/papertrader/src/papertrader/live.py` 核对账户和确认过的计划。不经过链路 2 的 `restart/engine/src/ibkr_engine/trading/submit.py`，也不看 `IBKR_ENGINE_TRADING_ENABLED`。
- AI 与语音只能填表，不能提交、平仓或修改。
